# SPDX-License-Identifier: GPL-3.0-or-later
#
# Entry point for routine tasks, the same on macOS, on Linux and in CI.
# Written for GNU Make 3.81, the version macOS ships.

.DEFAULT_GOAL := help

# The git hooks and the doctor run on the system Python, before anything is installed.
PYTHON ?= python3
UV := uv run --locked --all-packages
NPM := npm --prefix web --silent
# The revision whose HTTP contract must stay compatible and whose migrations stay as they are.
CONTRACT_BASE ?= main
MIGRATIONS := server/adapters/src/dogear_adapters/postgres/migrations/versions
# The local PostgreSQL of compose.yaml and the local assessment worker.
# Set these to work against another instance.
export DOGEAR_DATABASE_URL ?= postgresql+psycopg://dogear:dogear@localhost:5432/dogear
export DOGEAR_WORKER_URL ?= http://localhost:8001

.PHONY: help setup hooks doctor generate format check check-fast lint types test-unit \
	test-contract test-flows contract-diff migration-diff run run-server run-worker run-web \
	account db-up db-migrate db-reset db-down clean

help: ## List the targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  make %-14s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# The browser of the flow tests is the headless Chromium of the pinned Playwright.
setup: hooks web/node_modules/.package-lock.json ## Install the pinned tools and dependencies, activate the git hooks
	uv sync --locked --all-packages
	$(PYTHON) -m tools.install_tools
	$(NPM) run install-browser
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

check: check-fast test-contract contract-diff migration-diff test-flows ## Run every check that CI requires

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
	$(UV) python -m tools.migration_lint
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

# Each run creates a database of its own on the local PostgreSQL and removes it.
test-contract: db-up ## Run the contract tests of each component, on PostgreSQL
	$(UV) pytest -q -m contract

# Each run starts the browser app, the core server and the worker on ports of
# its own, with a database of its own on the local PostgreSQL, and removes them.
test-flows: db-up ## Run the flow tests, in a browser on the whole app
	$(NPM) run test-flows

contract-diff: ## Report breaking changes of api/openapi.yaml against CONTRACT_BASE
	@base=$$(mktemp); trap 'rm -f "$$base"' EXIT; \
	if git show $(CONTRACT_BASE):api/openapi.yaml > "$$base" 2> /dev/null; then \
		.tools/bin/oasdiff breaking --fail-on ERR "$$base" api/openapi.yaml; \
	else \
		echo "$(CONTRACT_BASE) has no api/openapi.yaml; nothing to compare."; \
	fi

# An instance applies a migration once, so a change to it never reaches that
# instance. The comparison starts where this branch left CONTRACT_BASE: a
# migration that CONTRACT_BASE got since then is not a removed one.
migration-diff: ## Report a migration of CONTRACT_BASE that is changed, renamed or removed
	@if base=$$(git merge-base $(CONTRACT_BASE) HEAD 2> /dev/null); then \
		changed=$$(git diff --name-status --no-renames "$$base" -- $(MIGRATIONS) | grep -v '^A' || true); \
		if [ -n "$$changed" ]; then \
			echo "$$changed"; \
			echo "A migration of $(CONTRACT_BASE) is changed, renamed or removed. An instance that" \
				"applied it never runs it again: restore the file and write a new migration."; \
			exit 1; \
		fi; \
	else \
		echo "$(CONTRACT_BASE) does not exist; no migration to compare."; \
	fi

run: db-migrate ## Start PostgreSQL, the core server, the assessment worker and the browser app
	@$(MAKE) -j 3 run-server run-worker run-web MOCK_API=false

# A local instance is served without TLS, so its sign-in cookie is not marked Secure.
run-server:
	DOGEAR_INSECURE_COOKIE=1 $(UV) uvicorn dogear_api.composition:create_app --factory --reload --port 8000

# A local worker calls no model: the fixed provider gives every summary the same score.
run-worker:
	DOGEAR_LLM_PROVIDER=fixed $(UV) uvicorn dogear_worker.app:create_app --factory --reload --port 8001

account: db-migrate ## Create an account: make account NAME=bookworm ROLE=reader
	@$(UV) python -m dogear_api.cli create-account "$(NAME)" "$(ROLE)"

MOCK_API ?= true
run-web: ## Start the browser app alone, on the mock API
	VITE_MOCK_API=$(MOCK_API) $(NPM) run dev

db-up:
	docker compose up --detach --wait postgres

db-migrate: db-up ## Apply the migrations to the local database
	$(UV) python -m dogear_adapters.postgres.migrate

db-reset: ## Recreate the local database without its data
	docker compose down --volumes
	@$(MAKE) db-migrate

db-down: ## Stop PostgreSQL and keep its data
	docker compose down

clean: ## Remove build output, caches and installed dependencies
	rm -rf .venv .tools web/node_modules web/dist web/test-results .ruff_cache .import_linter_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
