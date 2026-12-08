# Local development and installation entry points.
.DEFAULT_GOAL := help

PYTHON ?= python3
BUILD_JOBS ?= 2
MODEL ?=
export PYTHON BUILD_JOBS MODEL

.PHONY: help install install-dry-run update dev-deps syntax test check clean

help:
	@printf '%s\n' \
	  'make install          Install all dependencies, application and AI model' \
	  'make install-dry-run  Preview installation without changes' \
	  'make update           Reinstall from this checkout, skipping system packages' \
	  'make dev-deps         Install Python dependencies and pytest into PYTHON environment' \
	  'make syntax           Validate Bash and Python syntax' \
	  'make test             Run the regression suite' \
	  'make check            Run syntax checks and tests' \
	  'make clean            Remove local Python and pytest caches' \
	  '' \
	  'Overrides: PYTHON=python3.12 BUILD_JOBS=2 MODEL=small|balanced|/path/to/model.gguf' \
	  'Run git pull --ff-only yourself before make update if desired.'

install install-dry-run update:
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
	"$$PYTHON" -m py_compile ytmusic-assistant ytmusic_download.py

test:
	"$$PYTHON" -m pytest -q

check: syntax test

clean:
	rm -rf -- __pycache__ tests/__pycache__ .pytest_cache
