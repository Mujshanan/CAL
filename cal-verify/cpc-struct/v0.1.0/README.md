# CPC-STRUCT v0.1.0

Shared structural certificate-lifecycle conformance vectors for Python and Rust.

## Contents

- `fixtures.json`: 12 negative cases and 12 matched positive controls (24 total).
- `schema.json`: JSON Schema Draft 2020-12 for the fixture collection.
- `SHA256SUMS.json`: SHA-256 digests of the exact UTF-8 bytes of the fixture and schema files.

## Contract

Each case binds a claim, a successor change, the reuse route, the obligation under test, and the expected verifier verdict plus lifecycle action.

- Verdict: `PASS`, `FAIL`, or `ABSTAIN`.
- Lifecycle: `INHERIT`, `TRANSFORM`, `REVERIFY`, or `WITHDRAW`.
- Epistemic precedence: `ABSTAIN > FAIL > PASS`.

A known violation is `FAIL`; unresolved or incomplete evidence is `ABSTAIN`. Negative cases must never become `PASS` through defaulting missing fields or silently widening scope.

## Matched pairs

Each `PAIR-XX` contains one negative and one positive control for the same obligation. Positive controls prevent a vacuous implementation that rejects every reuse attempt.

| Pair | Obligation |
|---|---|
| 01 | Source revision provenance |
| 02 | Material/failure threshold |
| 03 | Interval uncertainty separation |
| 04 | Event chronology and provenance |
| 05 | Successor topology binding |
| 06 | Certified load envelope |
| 07 | Support/model transformation |
| 08 | Discretization error transfer |
| 09 | Solver-version qualification |
| 10 | Objective/admissible-set binding |
| 11 | Well-founded cyclic proof |
| 12 | Equivalent-assurance cost comparison |

## Run

From the repository root:

```bash
python -m pytest cal-verify/tests/test_cpc_struct_vectors.py -q
cargo test --manifest-path cal-verify/rust/Cargo.toml
```

Python and Rust consume the same `fixtures.json` and expected outcomes. Tests validate fixture structure, pair completeness, lifecycle/verdict consistency, and digests. They do not yet implement the physical, numerical, optimality, or economic verifiers represented by the cases.

## Interpretation limits

This is a contract/conformance suite, not a structural solver, code-compliance check, or proof that a particular engineering certificate is valid. Expected outcomes are normative oracles for the declared scenarios. Domain-specific verifiers must establish the stated facts independently before returning `PASS`.

Version 0.1.0 freezes fixture IDs and semantics. Any change to an expected verdict, lifecycle action, or scenario requires a versioned fixture update and new hashes.
