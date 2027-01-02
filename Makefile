# Local development and installation entry points.
.DEFAULT_GOAL := help

PYTHON ?= python3
BUILD_JOBS ?= 2
MODEL ?=
# Set to 0 to install the checkout as it is, without pulling.
UPDATE ?= 1
export PYTHON BUILD_JOBS MODEL

.PHONY: help install install-current install-dry-run update dev-deps syntax test check clean docs-deps docs-build docs-serve docs-clean release-build

help:
	@printf '%s\n' \
	  'make install          Clear the terminal, pull, then run the full installer' \
	  'make install-current  Run the full installer without pulling' \
	  'make install-dry-run  Preview installation without changes' \
	  'make update           Reinstall application, manpage and completion, skipping system packages' \
	  'make dev-deps         Install Python dependencies and pytest into PYTHON environment' \
	  'make syntax           Validate Bash and Python syntax' \
	  'make test             Run the regression suite' \
	  'make check            Run syntax checks and tests' \
	  'make clean            Remove local Python and pytest caches' \
	  'make docs-deps        Install MkDocs in .venv-docs' \
	  'make docs-build       Build documentation with strict checks' \
	  'make docs-serve       Preview documentation on loopback' \
	  'make docs-clean       Remove generated documentation site' \
	  'make release-build    Build versioned Debian and source tarball artifacts' \
	  '' \
	  'Overrides: PYTHON=python3.12 BUILD_JOBS=2 UPDATE=0 MODEL=small|balanced|/path/to/model.gguf' \
	  'Only make install pulls; run git pull --ff-only yourself before make update if desired.'

# Release archives have no Git checkout to pull. The application is a command-line
# tool without a background process, so nothing needs a restart.
install:
	@if [ -t 1 ]; then clear || true; fi
	@if [ "$(UPDATE)" = 1 ] && [ -e .git ]; then git pull --ff-only; fi
	@$(MAKE) --no-print-directory install-current

install-current install-dry-run update:
	@set -e; \
	set --; \
	if [ -n "$$MODEL" ]; then set -- "$$@" --model "$$MODEL"; fi; \
	case '$@' in \
	  install-dry-run) set -- "$$@" --dry-run ;; \
	  update) set -- "$$@" --skip-system ;; \
	esac; \
	bash install.sh "$$@"

dev-deps:
	"$$PYTHON" -m pip install -r requirements.txt pytest

syntax:
	bash -n install.sh
	bash -n scripts/build-release.sh
	"$$PYTHON" -m py_compile ytmusic-assistant ytmusic_download.py ytmusic_listening.py ytmusic_reports.py sync_mp3.py

test:
	"$$PYTHON" -m pytest -q

check: syntax test

docs-deps:
	"$$PYTHON" -m venv .venv-docs
	.venv-docs/bin/python -m pip install -r requirements-docs.txt

docs-build:
	@test -x .venv-docs/bin/python || { echo "Documentation environment missing; run make docs-deps first." >&2; exit 1; }
	.venv-docs/bin/python -m mkdocs build --strict

docs-serve:
	@test -x .venv-docs/bin/python || { echo "Documentation environment missing; run make docs-deps first." >&2; exit 1; }
	.venv-docs/bin/python -m mkdocs serve --dev-addr 127.0.0.1:8000

release-build:
	bash scripts/build-release.sh

docs-clean:
	rm -rf -- site/

clean:
	rm -rf -- __pycache__ tests/__pycache__ .pytest_cache
