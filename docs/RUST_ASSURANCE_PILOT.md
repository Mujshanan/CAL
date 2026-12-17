# Rust assurance pilot — CAL verdict kernel

**Status:** prototype source and shared fixtures added on branch `research/rust-verdict-core-pilot`. No Rust compiler or Cargo was available in the implementation environment, so no local compile/test result is claimed. CI is the first executable validation gate.

## Semantic source

The Python reference is `src/cal/verdict.py::resolve_verdict`. It requires a non-empty mandatory-check set and exact equality between required check IDs and supplied outcome keys. Non-`CheckStatus` values and INDETERMINATE produce ABSTAIN; otherwise any VIOLATED produces FAIL; all-OK produces PASS.

The Rust kernel mirrors that rule over a sequence of check outcomes. Since sequences can represent duplicate records while Python's Mapping cannot, Rust rejects duplicate outcome IDs as ABSTAIN. The Python shared-fixture adapter also rejects duplicates before constructing its Mapping. This is a deliberate fail-closed boundary behavior, not a claim that the two input types are identical.

## Current files

- `rust/cal-verdict-core/`: no_std, dependency-free Rust decision kernel.
- `rust/cal-verdict-core/fixtures/verdict_cases.tsv`: eleven shared cases.
- `rust/cal-verdict-core/tests/shared_fixtures.rs`: Rust fixture consumer.
- `tests/test_rust_verdict_fixtures.py`: Python reference consumer.
- `.github/workflows/cal-rust-verdict-core.yml`: pinned Rust toolchain 1.85.0, Python 3.12, formatting, tests, and Clippy.

## Proof-obligation matrix

| ID | Property | Rust location | Executable evidence | Formal status |
| --- | --- | --- | --- | --- |
| V-01 | Empty required set cannot PASS | early guard in `resolve_verdict` | empty-set fixture | Not proved |
| V-02 | Missing mandatory check cannot PASS | required coverage loop | missing-check fixture | Not proved |
| V-03 | Unexpected outcome cannot PASS | exact-scope guard | extra-check fixture | Not proved |
| V-04 | Duplicate outcome cannot PASS | duplicate scan | duplicate fixture | Rust-specific boundary guard; not representable by Python Mapping |
| V-05 | Unknown/indeterminate status yields ABSTAIN | status match | unknown/indeterminate fixtures | Not proved |
| V-06 | ABSTAIN dominates FAIL | status scan before final FAIL | mixed violated/indeterminate fixture | Not proved |
| V-07 | Determinate violation yields FAIL | violation accumulator | violated fixture | Not proved |
| V-08 | Exact complete all-OK set yields PASS | final branch | all-OK fixture | Not proved |
| V-09 | Duplicate required IDs have set semantics | repeated required IDs are harmless | shared fixture and Rust unit test | Python reference fixture consumer |
| V-10 | Function is deterministic and total over typed inputs | pure function | compile/tests pending | Not proved |

## Aeneas pilot plan

Aeneas is not a Rust compiler replacement. The intended chain is:

1. Pin the Rust toolchain, Aeneas revision, Charon revision, and Lean backend dependency revision.
2. From the crate root, generate LLBC with Charon: `charon cargo --preset=aeneas --dest-file=cal_verdict_core.llbc`.
3. Translate LLBC to Lean with Aeneas: `aeneas -backend lean cal_verdict_core.llbc`.
4. Inspect the generated definitions and model any translation failures or opaque external operations.
5. State a Lean specification for the generated `resolve_verdict` function and prove V-01 through V-08.
6. Preserve generated source, tool revisions, Lean proof files, and logs as artifacts tied to the source commit and fixture version.

Aeneas targets a supported subset of safe, sequential Rust; unsupported constructs and external functions must be recorded rather than silently abstracted. This pilot uses safe sequential Rust and no unsafe code or concurrency, but actual Charon/Aeneas translation has not yet been run. The generated Lean model is evidence about the translated function under the toolchain's semantics; the source-to-LLBC-to-Lean chain and assumptions must be retained for the assurance case.

## Lean relationship

No CAL Lean project or theorem directly corresponding to `resolve_verdict` was identified in the inspected default-branch paths/search. Do not claim that existing MovingSpace, Contracta, CRT, or other Lean theorems prove this kernel. Those proofs remain in their owning repositories. The CAL-specific Lean spec and explicit correspondence are still required.

## CI and reproducibility

The crate has no dependencies and commits a minimal Cargo.lock. The workflow pins Rust 1.85.0 and Python 3.12. GitHub Action references currently use version tags rather than immutable commit SHAs; hardening those references is a separate supply-chain gate before treating this workflow as a high-assurance build pipeline.

## Explicit non-claims

- No successful Rust compile/test or CI result has yet been observed.
- No Aeneas translation or Lean proof has been run.
- No Kani, Miri, or Verus analysis has been run.
- No independent review has occurred.
- This prototype does not replace Python CAL or authorize production use.
