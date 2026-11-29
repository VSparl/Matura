.PHONY: help test clean sandbox deps post
.DEFAULT_GOAL := help

# How much space to leave for the commands in the help message
COMMAND_COL_WIDTH := 10

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-${COMMAND_COL_WIDTH}s\033[0m %s\n", $$1, $$2}'

test: ## Run all unit tests
	@echo "Running all tests in tests/..."
	@LOG_LEVEL="FATAL" ANALYTICS_CAPTURE_CONTENT=false .venv/bin/python -m unittest discover -s tests
	@echo "Done."

clean: ## Remove python build files
	@echo "Removing python build files..."
	@find . -type d -name __pycache__ -exec rm -rf {} +
	@find . -type f -name '*.py[co]' -delete
	@echo "Done."

sandbox: ## Clear the sandbox directory
	@echo "Clearing sandbox directory..."
	@rm -r ./sandbox
	@echo "Done."

deps: ## Install dependencies using `uv`
	@echo "Installing dependencies..."
	@uv sync

post: ## Reconciliate the analytics files of the last run
	@$(eval LAST_FOLDER := $(shell ls -td ~/programming/Matura/analytics/v1/*/ | head -1))
	@mv ./app.log $(LAST_FOLDER)
	@cp ./analytics/human_analysis.csv $(LAST_FOLDER)
	@python3 ./analytics/render_summary.py $(LAST_FOLDER)
	@nvim $(LAST_FOLDER)human_analysis.csv
