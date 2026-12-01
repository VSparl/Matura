.PHONY: help test clean sandbox deps post build-x86 build-arm
.DEFAULT_GOAL := help

# How much space to leave for the commands in the help message
COMMAND_COL_WIDTH := 10

# Docker image build settings
IMAGE_NAME ?= algonaut:latest
IMAGE_X86_ARCHIVE ?= algonaut-x86.tar.gz
IMAGE_ARM_ARCHIVE ?= algonaut-arm.tar.gz
BUILD_CONTEXT ?= .
BUILDX_BUILDER ?= algonaut-multiarch

# Build the requested platform. A native build is loaded into the local Docker
# daemon. A cross-platform build is written to a compressed Docker archive in
# the project root instead, so it can be transferred without leaving a
# foreign-architecture image on the build host.
define build_for_arch
	@set -eu; \
	host_arch="$$(uname -m)"; \
	case "$$host_arch" in \
		x86_64|amd64) host_arch=x86 ;; \
		aarch64|arm64) host_arch=arm ;; \
		*) echo "Unsupported host architecture '$$host_arch'. Supported architectures are x86_64/amd64 and aarch64/arm64." >&2; exit 1 ;; \
	esac; \
	if [ "$$host_arch" = "$(1)" ]; then \
		echo "Building native $(1) image and loading it as $(IMAGE_NAME)..."; \
		docker buildx build --platform $(2) --tag "$(IMAGE_NAME)" --load "$(BUILD_CONTEXT)"; \
	else \
		archive="$(3)"; \
		tmp_dir="$$(mktemp -d)"; \
		trap 'rm -rf "$$tmp_dir"' EXIT; \
		echo "Cross-building $(1) image for transfer..."; \
		if ! docker buildx inspect "$(BUILDX_BUILDER)" >/dev/null 2>&1; then \
			echo "Creating buildx builder $(BUILDX_BUILDER)..."; \
			docker buildx create --name "$(BUILDX_BUILDER)" --driver docker-container >/dev/null; \
		fi; \
		docker buildx build --builder "$(BUILDX_BUILDER)" --platform $(2) --tag "$(IMAGE_NAME)" --output "type=docker,dest=$$tmp_dir/image.tar" "$(BUILD_CONTEXT)"; \
		gzip -c "$$tmp_dir/image.tar" > "$$tmp_dir/image.tar.gz"; \
		mv "$$tmp_dir/image.tar.gz" "$$archive"; \
		echo "Saved compressed image to $(CURDIR)/$$archive"; \
	fi
endef

help:
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-${COMMAND_COL_WIDTH}s\033[0m %s\n", $$1, $$2}'

init: deps patch  ## Initialise the repository, installing dependencies and applying patches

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

build-x86: ## Build the x86 image (or save it if the host is ARM)
	$(call build_for_arch,x86,linux/amd64,$(IMAGE_X86_ARCHIVE))

build-arm: ## Build the ARM image (or save it if the host is x86)
	$(call build_for_arch,arm,linux/arm64,$(IMAGE_ARM_ARCHIVE))

raspi-load: build-arm  ## Build the docker image and load it directly onto the Raspberry Pi Server
	@scp ./algonaut-arm.tar.gz raspi:~/
	@ssh raspi -t "docker load < algonaut-arm.tar.gz && rm algonaut-arm.tar.gz"
	@rm ./algonaut-arm.tar.gz

patch:  ## Apply coder shell allow/denylist capability patch
	@cp -f ./src/matura/patches/_capability.py "$$(python -c 'import pathlib, pydantic_ai_harness; print(pathlib.Path(pydantic_ai_harness.__file__).parent / "coder" / "_capability.py")')"
# cp -f ./src/matura/patches/_capability.py \
#         "$(python -c 'import pathlib, pydantic_ai_harness; print(pathlib.Path(pydantic_ai_harness.__file__).parent / "coder" / "_capability.py")')"
