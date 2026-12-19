# SPDX-License-Identifier: GPL-3.0-or-later
#
# Entry point for routine tasks, the same on macOS, on Linux and in CI.
# Written for GNU Make 3.81, the version macOS ships.

.DEFAULT_GOAL := help

PYTHON ?= python3

.PHONY: help setup doctor check

help: ## List the targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  make %-8s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Activate the git hooks, then report what is still missing
	git config core.hooksPath tools/githooks
	@$(PYTHON) -m tools.doctor

doctor: ## Report inactive safeguards and missing prerequisites
	@$(PYTHON) -m tools.doctor

check: ## Run every check that CI requires
	$(PYTHON) -m unittest discover --start-directory tools/tests --top-level-directory .
