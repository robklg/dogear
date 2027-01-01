# SPDX-License-Identifier: GPL-3.0-or-later
#
# Entry point for routine tasks, the same on macOS, on Linux and in CI.
# Written for GNU Make 3.81, the version macOS ships.

.DEFAULT_GOAL := help

# The git hooks and the doctor run on the system Python, before anything is installed.
PYTHON ?= python3
UV := uv run --locked --all-packages
NPM := npm --prefix web --silent
# The revision a change is compared with: its HTTP contract stays compatible,
# its migrations stay as they are, and the review flags start from it.
CONTRACT_BASE ?= main
# The commits that `make privacy-check` reads.
PRIVACY_RANGE ?= $(CONTRACT_BASE)..HEAD
# The targets of the Dockerfile. `make build` tags the image of each as dogear-<target>.
IMAGES := core-server worker browser-app
MIGRATIONS := server/adapters/src/dogear_adapters/postgres/migrations/versions
# The local PostgreSQL of compose.yaml and the local assessment worker.
# Set these to work against another instance.
export DOGEAR_DATABASE_URL ?= postgresql+psycopg://dogear:dogear@localhost:5432/dogear
export DOGEAR_WORKER_URL ?= http://localhost:8001
# The catalogue that a local core server asks for books: open_library, or none.
export DOGEAR_BOOK_CATALOGUE ?= open_library
# The catalogue that answers where that one finds nothing: google_books (it needs
# GOOGLE_BOOKS_API_KEY in the shell), or none.
export DOGEAR_FALLBACK_CATALOGUE ?= none
# The dictionary that unknown words are looked up in: fixed, which asks nobody,
# wiktionary (DOGEAR_DICTIONARY_CONTACT names a way to reach you), or none.
export DOGEAR_DICTIONARY ?= fixed

.PHONY: help setup hooks doctor generate format check check-fast lint types test-unit \
	test-contract test-flows contract-diff migration-diff review-flags privacy-check build \
	deploy-lint publish site release run lan-cert run-lan run-server run-worker run-web eval account export-kept db-up db-migrate db-reset db-down clean

# CI names a directory in REPORT. A test level then keeps there what its test
# runner prints, with the name and the outcome of each test: the behaviour
# report. Around a command, `keep` and `kept` print its output while they
# write it, so that a run that hangs shows how far it came. `sh` gives a
# pipeline the exit status of `tee`, so the status of the command travels
# through descriptor 3 and its output through descriptor 4.
REPORT ?=
ifneq ($(REPORT),)
PYTEST_NAMES := -r fEsxXp
VITEST_NAMES := -- --reporter=tree
keep = { { {
kept = 2>&1; echo $$? >&3; } | tee "$(REPORT)/$(1).txt" >&4; } 3>&1 \
	| { read status; exit $$status; }; } 4>&1
test-unit test-contract test-flows: | $(REPORT)
$(REPORT):
	mkdir -p "$@"
endif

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

# The generator writes an entry point and a README for services of its own
# naming. The composition root of the core server serves the app, so no file
# imports them, and they name classes that do not exist.
SERVER_UNUSED := main.py README.md

generate: ## Write the server interface, the client and the mock API from api/openapi.yaml
	$(UV) datamodel-codegen
	cd server/api/src/dogear_api/server && rm -f $(SERVER_UNUSED)
	$(NPM) run generate

format: ## Format the code and apply the safe lint fixes
	$(UV) ruff format .
	$(UV) ruff check --fix .

# CI also builds the container images, with `make build`.
check: check-fast test-contract contract-diff migration-diff test-flows privacy-check ## Run the privacy check and every check that CI requires, apart from the build of the images

# The Stop hook of tools/agent_guard.py runs these checks for a state of the
# working copy that has no record, so a run records its start and its end.
check-fast: ## Run the checks that need no container
	@$(PYTHON) -m tools.agent_guard started
	@if $(MAKE) --no-print-directory lint types test-unit; then \
		$(PYTHON) -m tools.agent_guard passed; \
	else \
		$(PYTHON) -m tools.agent_guard failed; exit 1; \
	fi

# deptry: a package imports only what its own pyproject.toml declares, so the
# dependency list of a layer is its allowlist. A layer may declare a lower
# layer before it uses it, hence no check for unused dependencies (DEP002).
# actionlint: the scripts of a workflow are checked by no other tool, so that
# the result is the same on every device.
lint:
	$(UV) ruff format --check .
	$(UV) ruff check .
	$(UV) lint-imports
	@for package in server/*/; do \
		(cd "$$package" && $(UV) deptry --ignore DEP002 src) || exit 1; \
	done
	$(UV) python -m tools.context_lint
	$(UV) python -m tools.configuration_lint
	$(UV) python -m tools.suppression_ratchet
	$(UV) python -m tools.migration_lint
	$(UV) python -m tools.codeowners
	.tools/bin/actionlint -shellcheck= -pyflakes=
	@$(MAKE) --no-print-directory deploy-lint
	$(NPM) run contract-lint
	$(NPM) run lint
	$(NPM) run imports

# The generated code is part of the types: stale code hides a contract change.
types:
	@mkdir -p .work; scratch=$$(mktemp -d .work/server.XXXXXX); trap 'rm -rf "$$scratch"' EXIT; \
	$(UV) datamodel-codegen --output "$$scratch/dogear_api/models.py" \
		--server-output "$$scratch/dogear_api/server" > "$$scratch/generator.log" 2>&1 \
	&& (cd "$$scratch/dogear_api/server" && rm -f $(SERVER_UNUSED)) \
	&& diff "$$scratch/dogear_api/models.py" server/api/src/dogear_api/models.py \
	&& diff -r -x __pycache__ "$$scratch/dogear_api/server" server/api/src/dogear_api/server \
	|| { cat "$$scratch/generator.log"; echo "The generated server code is stale; run: make generate"; exit 1; }
	@out=$$(mktemp -d); trap 'rm -rf "$$out"' EXIT; \
	DOGEAR_GENERATED_OUTPUT="$$out" $(NPM) run generate > /dev/null \
	&& diff -r "$$out" web/src/api/generated \
	|| { echo "web/src/api/generated is stale; run: make generate"; exit 1; }
	$(UV) basedpyright
	$(NPM) run typecheck

# A contract test and a flow test carry a guarantee of the project. A session
# that sees one fail reads what to do where it reads the failure. The Stop
# hook of tools/agent_guard.py says the same.
GUARANTEE := Change the code, and leave a test that existed before your change as it is. \
	When the code cannot pass it, stop and report to the person; \
	the requirement skill changes a behaviour that a test states.

test-unit: ## Run the unit tests
	$(keep) $(UV) pytest -q -m unit $(PYTEST_NAMES) $(call kept,unit-server)
	$(keep) $(NPM) run test $(VITEST_NAMES) $(call kept,unit-browser-app)

# Each run creates a database of its own on the local PostgreSQL and removes it.
test-contract: db-up ## Run the contract tests of each component, on PostgreSQL
	@$(keep) $(UV) pytest -q -m contract $(PYTEST_NAMES) $(call kept,contract) \
		|| { status=$$?; echo "A contract test fails. $(GUARANTEE)"; exit $$status; }

# Each run starts the browser app, the core server and the worker on ports of
# its own, with a database of its own on the local PostgreSQL, and removes them.
test-flows: db-up ## Run the flow tests, in a browser on the whole app
	@$(keep) $(NPM) run test-flows $(call kept,flows) \
		|| { status=$$?; echo "A flow test fails. $(GUARANTEE)"; exit $$status; }

# oasdiff reports the removal of an optional property of a response as
# information. The browser app reads such a property, so api/oasdiff-levels.txt
# makes the removal an error. A property or a code that a response gains is a
# warning: the browser app ignores a property that it does not know, and it is
# served with the core server. That file holds one check and its level on a
# line, with a tab between them, and no comment.
contract-diff: ## Report breaking changes of api/openapi.yaml against CONTRACT_BASE
	@base=$$(mktemp); trap 'rm -f "$$base"' EXIT; \
	if git show $(CONTRACT_BASE):api/openapi.yaml > "$$base" 2> /dev/null; then \
		.tools/bin/oasdiff breaking --fail-on ERR --severity-levels api/oasdiff-levels.txt \
			"$$base" api/openapi.yaml; \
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

# The tool of CONTRACT_BASE writes the report, so that a change to the tool
# does not write the report on itself. A base without the tool leaves the
# report to the tool of the change, and the report says so.
review-flags: ## Report what the maintainer reads first in the change since CONTRACT_BASE
	@copy=$$(mktemp -d); trap 'rm -rf "$$copy"' EXIT; \
	if git cat-file -e "$(CONTRACT_BASE):tools/review_flags.py" 2> /dev/null \
		&& git archive "$(CONTRACT_BASE)" tools | tar -x -f - -C "$$copy"; then \
		PYTHONPATH="$$copy" $(PYTHON) "$$copy/tools/review_flags.py" "$(CONTRACT_BASE)"; \
	else \
		echo "$(CONTRACT_BASE) has no tool for this report, so the tool of the change itself wrote it."; \
		echo; \
		$(PYTHON) -m tools.review_flags "$(CONTRACT_BASE)"; \
	fi

# The git hooks check a commit before it exists, and a push before it leaves
# the device. CI does not run this check: a push has published the commits by
# then. The form of the first line of each commit message is checked with them.
privacy-check: ## Check the commits since CONTRACT_BASE for personal information and the form of their messages
	@status=0; \
	$(PYTHON) -m tools.privacy_check range "$(PRIVACY_RANGE)" || status=1; \
	$(PYTHON) -m tools.commit_message range "$(PRIVACY_RANGE)" || status=1; \
	exit $$status

build: ## Build the container images of the core server, the worker and the browser app
	@for image in $(IMAGES); do \
		docker build --target "$$image" --tag "dogear-$$image" . || exit 1; \
	done

# The manifests of deploy/ as kustomize renders them, against the schemas of
# the current Kubernetes. kubeconform downloads a schema once and keeps it in
# .tools.
deploy-lint: ## Check the manifests of deploy/ against the schemas of Kubernetes
	@mkdir -p .tools/kubeconform-cache
	.tools/bin/kustomize build deploy > .tools/deploy.yaml
	.tools/bin/kubeconform -strict -summary -cache .tools/kubeconform-cache .tools/deploy.yaml

# A registry refuses a push now and then, so each image is pushed up to 5 times.
publish: ## Build each image and push it: make publish REGISTRY=ghcr.io/<owner> TAG=<commit> [SOURCE=<repository URL>]
	@test -n "$(REGISTRY)" -a -n "$(TAG)" || { echo "make publish needs REGISTRY and TAG" >&2; exit 2; }
	@for image in $(IMAGES); do \
		docker build --target "$$image" --tag "$(REGISTRY)/dogear-$$image:$(TAG)" \
			$(if $(SOURCE),--label "org.opencontainers.image.source=$(SOURCE)") . || exit 1; \
		attempt=1; \
		until docker push "$(REGISTRY)/dogear-$$image:$(TAG)"; do \
			test "$$attempt" -lt 5 || exit 1; \
			echo "The push of $$image failed, attempt $$attempt of 5." >&2; \
			sleep $$((attempt * 15)); \
			attempt=$$((attempt + 1)); \
		done; \
	done

# Zensical reads mkdocs.yml. The site loads nothing from another host.
site: ## Build the website of the guide of deploy/ into .work/site
	uv run --locked --only-group site zensical build --strict --clean --config-file mkdocs.yml
	cp web/public/icon.svg .work/site/icon.svg

release: ## Write this commit into a checkout of the deploy repository: make release DEPLOY_DIR=<path> REGISTRY=ghcr.io/<owner>
	$(PYTHON) -m tools.release "$(DEPLOY_DIR)" "$(REGISTRY)" $(IMAGES)

run: db-migrate ## Start PostgreSQL, the core server, the assessment worker and the browser app
	@$(MAKE) -j 3 run-server run-worker run-web MOCK_API=false

# A phone opens the camera only over HTTPS. mkcert signs the certificate with a
# root certificate that the person installs on the phone.
lan-cert: ## Write a certificate for the development app on the home network, with mkcert
	@command -v mkcert > /dev/null || { echo "mkcert is missing: brew install mkcert, then mkcert -install"; exit 1; }
	@command -v scutil > /dev/null || { echo "scutil is missing: this target needs macOS"; exit 1; }
	@mkdir -p .lan-tls; \
	address=$$(ipconfig getifaddr en0 2> /dev/null); \
	mkcert -cert-file .lan-tls/cert.pem -key-file .lan-tls/key.pem "$$(scutil --get LocalHostName).local" $$address localhost

# The browser app listens on all interfaces, over HTTPS; web/vite.config.ts reads the certificate from DOGEAR_LAN_TLS_DIR.
run-lan: db-migrate ## Start the whole app for a phone on the home network, over HTTPS (needs make lan-cert)
	@test -f .lan-tls/cert.pem || { echo "run make lan-cert first"; exit 1; }
	@echo "Open https://$$(scutil --get LocalHostName).local:5173 on the phone"
	@DOGEAR_LAN_TLS_DIR="$(CURDIR)/.lan-tls" $(MAKE) -j 3 run-server run-worker run-web MOCK_API=false

# A local instance is served without TLS, so its sign-in cookie is not marked Secure.
# KEEP_PHOTOS=on, or a number of days from 1 to 30, keeps each photo of pages and
# what a model returned for that long; `make export-kept` reads it.
KEEP_PHOTOS ?=
run-server:
	DOGEAR_INSECURE_COOKIE=1 DOGEAR_KEEP_PHOTOS="$(KEEP_PHOTOS)" $(UV) python -m dogear_api.serve --reload --port 8000

# A local worker calls no model by default: the fixed provider gives every
# summary the same score, the fixed recogniser reads one invented book and the
# fixed page reader one invented page. With LLM_PROVIDER=anthropic it assesses
# summaries and asks the questions, with RECOGNISER=anthropic it reads photos of
# books, and with PAGE_READER=anthropic photos of pages, with a real model. It
# then takes ANTHROPIC_API_KEY from the shell and refuses to start without it.
LLM_PROVIDER ?= fixed
RECOGNISER ?= fixed
PAGE_READER ?= fixed
run-worker:
	DOGEAR_LLM_PROVIDER=$(LLM_PROVIDER) DOGEAR_RECOGNISER=$(RECOGNISER) DOGEAR_PAGE_READER=$(PAGE_READER) $(UV) python -m dogear_worker.serve --reload --port 8001

# The evaluation of the models asks them for real, which costs money: it takes
# ANTHROPIC_API_KEY from the shell and is no part of `make check`. RUN continues
# a run, TEXTS names texts with commas, BUDGET bounds the cost in dollars. SET is
# `check` for the check of a summary, `memory` for the memory of a story, `breaks`
# for the check whether a text runs on from page to page, `questions` for whether
# a model writes a question of a stated kind (TEXTS then names texts or stories),
# `basic-questions` for whether a reader who followed a passage answers its basic
# questions from memory (TEXTS then names its passages),
# `words` for the explanations of unknown words (TEXTS then names its passages),
# `underlines` for whether a model finds pencil underlines on the photos of
# PHOTOS, a directory outside the repository or in .work/ with their key.json;
# `pages` for the reading of pages that are turned or cut, on the photos of
# PHOTOS with their pages.json, which needs macOS; `second-look` for the second
# look at a page that was called cut off, on the photos of PHOTOS with their
# page-edges.json, which needs macOS too; `dictionary-lookup` for the
# entries of the dictionary for its words, which asks no model, and `dictionary`
# for the explanations with and without those entries.
SET ?= check
RUN ?=
TEXTS ?=
PHOTOS ?=
BUDGET ?= 15
eval: ## Evaluate the models: make eval [SET=memory|breaks|questions|basic-questions|words|underlines|pages|second-look|dictionary-lookup|dictionary|story-notes|retellings|question-wording] [RUN=<name>] [TEXTS=<names>] [PHOTOS=<directory>] [BUDGET=15]
	$(UV) python -m evals --set "$(SET)" --run "$(RUN)" --texts "$(TEXTS)" --photos "$(PHOTOS)" --budget "$(BUDGET)"

account: db-migrate ## Create an account: make account NAME=bookworm ROLE=reader
	@$(UV) python -m dogear_api.cli create-account "$(NAME)" "$(ROLE)"

# The choices are set with `=`, so that a variable of the shell with one of
# these names chooses nothing. The status of a pipeline is that of its last
# command, so a failure of either side is written to descriptor 3. The command
# fails also when nothing is kept that matches.
READER =
BOOK =
DAY =
PAGE =
WORD =
SESSION =
PHOTO =
TO ?= .work
export-kept: ## Unpack what was kept of photos: make export-kept [READER=] [BOOK=] [DAY=] [PAGE=] [WORD=] [SESSION=] [PHOTO=] [TO=.work]
	@mkdir -p "$(TO)"
	@exec 4>&1; failed=$$( { { $(UV) python -m dogear_api.cli export-kept \
		$(if $(READER),--reader "$(READER)") $(if $(BOOK),--book "$(BOOK)") \
		$(if $(DAY),--day "$(DAY)") $(if $(PAGE),--page "$(PAGE)") \
		$(if $(WORD),--word "$(WORD)") $(if $(SESSION),--session "$(SESSION)") \
		$(if $(PHOTO),--photo "$(PHOTO)") || echo command >&3; } \
		| tar -x -C "$(TO)" >&4 || echo tar >&3; } 3>&1 ); test -z "$$failed"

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
