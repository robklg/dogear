# SPDX-License-Identifier: GPL-3.0-or-later
#
# Entry point for routine tasks, the same on macOS, on Linux and in CI.
# Written for GNU Make 3.81, the version macOS ships.

.DEFAULT_GOAL := help

# The git hooks and the doctor run on the system Python, before anything is installed.
PYTHON ?= python3
UV := uv run --locked --all-packages
NPM := npm --prefix web --silent
# The revision whose HTTP contract must stay compatible.
CONTRACT_BASE ?= main

.PHONY: help setup hooks doctor generate format check check-fast lint types test-unit \
	test-contract contract-diff run run-server run-web db-up db-down clean

help: ## List the targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  make %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: hooks web/node_modules/.package-lock.json ## Install the pinned tools and dependencies, activate the git hooks
	uv sync --locked --all-packages
	$(PYTHON) -m tools.install_tools
	@$(PYTHON) -m tools.doctor

# First, so that the hooks are active even when an installation fails.
hooks:
	git config core.hooksPath tools/githooks

# npm writes this file after an installation, so it is newer than the lockfile
# while the installed packages are current.
web/node_modules/.package-lock.json: web/package-lock.json
	npm --prefix web ci --no-audit --no-fund

doctor: ## Report inactive safeguards and missing prerequisites
	@$(PYTHON) -m tools.doctor

generate: ## Write the server interface, the client and the mock API from api/openapi.yaml
	$(UV) datamodel-codegen
	$(NPM) run generate

format: ## Format the code and apply the safe lint fixes
	$(UV) ruff format .
	$(UV) ruff check --fix .

check: check-fast test-contract contract-diff ## Run every check that CI requires

check-fast: lint types test-unit ## Run the checks that need no container

# deptry: a package imports only what its own pyproject.toml declares, so the
# dependency list of a layer is its allowlist. A layer may declare a lower
# layer before it uses it, hence no check for unused dependencies (DEP002).
lint:
	$(UV) ruff format --check .
	$(UV) ruff check .
	$(UV) lint-imports
	@for package in server/*/; do \
		(cd "$$package" && $(UV) deptry --ignore DEP002 src) || exit 1; \
	done
	$(UV) python -m tools.context_lint
	$(UV) python -m tools.suppression_ratchet
	$(NPM) run contract-lint
	$(NPM) run lint
	$(NPM) run imports

# The generated code is part of the types: stale code hides a contract change.
types:
	$(UV) datamodel-codegen --check
	@out=$$(mktemp -d); trap 'rm -rf "$$out"' EXIT; \
	DOGEAR_GENERATED_OUTPUT="$$out" $(NPM) run generate > /dev/null \
	&& diff -r "$$out" web/src/api/generated \
	|| { echo "web/src/api/generated is stale; run: make generate"; exit 1; }
	$(UV) basedpyright
	$(NPM) run typecheck

test-unit: ## Run the unit tests
	$(UV) pytest -q -m unit
	$(NPM) run test

test-contract: ## Run the contract tests of each component
	$(UV) pytest -q -m contract

contract-diff: ## Report breaking changes of api/openapi.yaml against CONTRACT_BASE
	@base=$$(mktemp); trap 'rm -f "$$base"' EXIT; \
	if git show $(CONTRACT_BASE):api/openapi.yaml > "$$base" 2> /dev/null; then \
		.tools/bin/oasdiff breaking --fail-on ERR "$$base" api/openapi.yaml; \
	else \
		echo "$(CONTRACT_BASE) has no api/openapi.yaml; nothing to compare."; \
	fi

run: db-up ## Start PostgreSQL, the core server and the browser app
	@$(MAKE) -j 2 run-server run-web MOCK_API=false

run-server:
	$(UV) uvicorn dogear_api.composition:create_app --factory --reload --port 8000

MOCK_API ?= true
run-web: ## Start the browser app alone, on the mock API
	VITE_MOCK_API=$(MOCK_API) $(NPM) run dev

db-up:
	docker compose up --detach --wait postgres

db-down: ## Stop PostgreSQL and keep its data
	docker compose down

clean: ## Remove build output, caches and installed dependencies
	rm -rf .venv .tools web/node_modules web/dist .ruff_cache .import_linter_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
