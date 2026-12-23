.PHONY: help install install-all test test-compat test-benchmark test-verifier test-rust test-experiments lint build wheel-test check check-all

PYTHON ?= python
PIP ?= $(PYTHON) -m pip
BENCHMARK_DIR := CAL-ML-OPT-002/implementation/python
BENCHMARK_RUST := CAL-ML-OPT-002/implementation/rust/Cargo.toml
VERIFIER_RUST := cal-verify/rust/Cargo.toml
VERIFIER_BINARY := cal-verify/rust/target/release/cal-verify

help:
	@printf "%s\n" \
	  "install          Install the authoritative CAL core and development dependencies" \
	  "install-all      Install dependencies for all Python subprojects and experiments" \
	  "test             Run the authoritative CAL core test suite" \
	  "test-compat      Run legacy external-assurance and Tessera compatibility tests" \
	  "test-benchmark   Run CAL-ML-OPT-002 Python contract tests" \
	  "test-verifier    Run CAL-VERIFY Python, Rust and frozen-vector parity checks" \
	  "test-rust        Run the CAL-ML-OPT-002 Rust contract tests" \
	  "test-experiments Run structural ML-004 research harness tests" \
	  "lint             Run Ruff over the repository" \
	  "build            Build the authoritative CAL core wheel" \
	  "wheel-test       Build/install the core wheel and run the core test suite" \
	  "check            Run core tests, lint and wheel build" \
	  "check-all        Run repository-wide Python/Rust checks, lint and wheel build"

install:
	$(PIP) install -e ".[dev]"

install-all: install
	$(PIP) install "jsonschema>=4.23,<5" "numpy==2.2.6"
	cd $(BENCHMARK_DIR) && $(PIP) install -e ".[dev]"

test:
	$(PYTHON) -m pytest

test-compat:
	$(PYTHON) -m pytest tests/test_cal_external_assurance.py tests/test_cal_tessera_sidecar_compat.py

test-benchmark:
	cd $(BENCHMARK_DIR) && $(PYTHON) -m pytest

test-verifier:
	$(PYTHON) -m pytest cal-verify/tests -q
	cargo test --manifest-path $(VERIFIER_RUST)
	cargo build --release --manifest-path $(VERIFIER_RUST)
	$(PYTHON) cal-verify/python/run_vectors.py --rust-binary $(VERIFIER_BINARY)

test-rust:
	cargo test --manifest-path $(BENCHMARK_RUST)

test-experiments:
	$(PYTHON) -m unittest discover -s experiments/structural_ml_cal_004 -p "test_*.py" -v

lint:
	ruff check .

build:
	$(PIP) install build
	$(PYTHON) -m build --wheel

wheel-test: build
	$(PIP) install --force-reinstall dist/*.whl
	$(PYTHON) -m pytest

check: test lint build

check-all: install-all test test-benchmark test-verifier test-rust test-experiments lint build
