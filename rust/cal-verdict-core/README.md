# CAL verdict core pilot

This crate is the first isolated Rust pilot for CAL's deterministic verdict and mandatory-check admission boundary.

## Scope

- Pure, deterministic decision function.
- No I/O, clocks, randomness, persistence, cryptography, networking, solver calls, or ambient authority.
- No runtime dependencies.
- Shared JSON fixtures are consumed by this crate and CAL's Python reference test.
- Unknown, missing, duplicate, extra, or indeterminate evidence fails closed to ABSTAIN.

## Run

From the repository root:

```bash
cargo test --manifest-path rust/cal-verdict-core/Cargo.toml
python -m pytest tests/test_rust_verdict_fixtures.py
```

## Assurance status

This is an implementation pilot, not a certified verifier. Serde is used only as a development dependency to load shared fixtures; the library itself is no_std and dependency-free. Aeneas translation, Lean correspondence, Kani checks, pinned CI execution, and independent review remain pending.

The function mirrors current Python cal.verdict.resolve_verdict behavior for mandatory-check coverage and verdict precedence, with an additional fail-closed guard for duplicate records at the sequence-input boundary. Any formal equivalence claim requires a separate explicit proof obligation.
