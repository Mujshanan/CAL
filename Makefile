.PHONY: help install test test-compat lint build wheel-test check

PYTHON ?= python

help:
	@printf "%s\n" \
	  "install      Install CAL in editable mode with development dependencies" \
	  "test         Run the complete pytest suite" \
	  "test-compat  Run legacy external-assurance and Tessera compatibility tests" \
	  "lint         Run Ruff over the repository" \
	  "build        Build the distributable wheel" \
	  "wheel-test   Build/install the wheel and run the complete test suite" \
	  "check        Run tests, lint, and wheel build"

install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTHON) -m pytest

test-compat:
	$(PYTHON) -m pytest tests/test_cal_external_assurance.py tests/test_cal_tessera_sidecar_compat.py

lint:
	ruff check .

build:
	$(PYTHON) -m pip install build
	$(PYTHON) -m build --wheel

wheel-test: build
	$(PYTHON) -m pip install --force-reinstall dist/*.whl
	$(PYTHON) -m pytest

check: test lint build
