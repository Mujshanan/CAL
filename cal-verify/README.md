# CAL-VERIFY-001 — sparse FEM solve evidence verifier

A small, fail-closed Rust/Python verification core for sparse linear-system solve evidence. It is a subproject of the CAL repository, not a replacement for the broader CAL execution-governance kernel.

## Contract

`cal-verify/1` accepts a canonical CSR matrix K, right-hand side f, submitted solution u_tilde, numerical policy, matrix-bound conditioning certificate, refinement log, and provenance.

The initial supported certificate is `gershgorin-spd-v1`. The verifier independently checks symmetry and strict-diagonal-dominance Gershgorin bounds. This is a sufficient condition for positive definiteness, not a general SPD test. Unsupported matrices produce ABSTAIN.

Checks include CSR structure and finite values; symmetry; conservative eigenvalue and condition-number bounds; certificate-to-matrix binding; normwise backward error; contiguous, non-increasing refinement residuals; final residual agreement; and provenance input digest.

Both implementations use the same binary digest encoding: little-endian uint64 dimensions/indices and little-endian IEEE-754 binary64 values. This avoids cross-language JSON float formatting.

## Verdicts

- PASS: every check in this contract passed.
- FAIL: a supported, evaluable condition was demonstrably violated.
- ABSTAIN: evidence was missing, malformed, or outside the supported certificate domain.

PASS is limited to this contract. It does not establish physical-model correctness, general solver correctness, structural safety, or design-code compliance. Provenance fields are not digitally signed in this initial version. The Gershgorin check is not an interval-arithmetic proof.

## Frozen vectors

- `vectors/vectors.json` contains inputs only.
- `vectors/expected.json` contains frozen expected verdict/reason pairs.

Python tests check the Python implementation against the frozen outcomes. The parity runner checks Python and the compiled Rust binary against the same expected outcomes and each other.

## Run

```bash
python -m pytest cal-verify/tests -q
cargo build --release --manifest-path cal-verify/rust/Cargo.toml
python cal-verify/python/run_vectors.py --rust-binary cal-verify/rust/target/release/cal-verify
```

The CI workflow runs these checks on a clean Ubuntu runner. Do not describe cross-language parity as verified until that workflow passes.


## CAL-CRT-001 executable conformance

The CRT transfer guard now has a Python reference implementation and a shared adversarial catalogue consumed by Python and Rust tests. The catalogue covers forged authorization signatures, stale source state, certificate/decision tampering, missing reviewer trust pins, authority trust-pin substitution, changed requirements, self-approval attempts, and altered slack debits. Some mutations are intentionally rejected at an earlier hash/signature boundary; the issuer-field and requirements-field mutations do not yet exercise the downstream self-approval and requirements-specific reason branches. Those require separately re-signed, branch-targeted vectors.

`cal-verify/vectors/crt-state-v1.json` defines the pure single-use state transition. Python and Rust consume the same fixtures for successful commit preparation, certificate replay, decision replay, ineligible transfer, zero debit, slack exhaustion, and eligibility/decision mismatch.

The Python/Rust transition functions are pure and deterministic; they return a commit receipt and never emit final CAL PASS. The authoritative CAL EvidenceLedger now exposes append_crt_transfer_once(), which serializes competing writers with BEGIN IMMEDIATE, rejects consumed certificate or decision identities, appends the commit event to the existing hash chain, and re-checks ledger integrity before committing. It creates no parallel ledger or consumption table. The Rust sidecar still relies on its host adapter to call this CAL ledger boundary. A committed event is not release authorization: the caller must verify ledger closure and the required CAL decision before any release-stage transition.

Run the Python catalogue with `python -m pytest cal-verify/tests -q` and the Rust tests with `cargo test --manifest-path cal-verify/rust/Cargo.toml`.
