# CAL-VERIFY-001 current-main audit

**Audit date:** 2026-12-22  
**Base:** `13bc959638c9bef7735c9d12da9accca204af5e2`  
**Comparison source:** historical CAL #8 head `7d4aca86357215c417ff000f2cdb468087826eea`  
**Status:** P1 audit recorded; latest-head dedicated verifier and generic CI passed. Independent numerical-contract review and release reproducibility remain open.

## Findings

### Current-main implementation and scope

Current `main` already contains:
- Python verifier and vector runner;
- Rust verifier executable;
- versioned JSON contracts;
- separate frozen input and expected-outcome files;
- Python tests and cross-language vector runner;
- `.github/workflows/cal-verify.yml`.

The current README accurately narrows the supported certificate domain to `gershgorin-spd-v1`. Unsupported cases ABSTAIN. PASS is limited to the verifier contract and does not establish model correctness, general solver correctness, structural safety or code compliance. The README also states that ordinary IEEE-754 arithmetic is used, not directed-rounding interval arithmetic.

### Differences observed against #8

- Current README adds explicit warnings on conservative spectral-bound comparison, unsigned-64-bit range limits, and non-interval arithmetic.
- Current Python verifier adds an explicit `_U64_MAX` bound for matrix dimensions, CSR indices/pointers and refinement indices.
- Current frozen expected outcomes add negative cases for lower-bound overclaim, upper-bound underclaim, condition-number underclaim and unsigned-64-bit overflow.
- Current Rust source differs from the #8 snapshot; the exact-head CI run is required to establish that Python and Rust still agree on every current frozen vector.
- Current workflow pushes on `main`, uses pull-request path filters and `workflow_dispatch`; it currently selects Python 3.12 and the moving Rust `stable` channel.

A minor source hygiene issue is present in current `cal_verify.py`: `_U64_MAX` is assigned twice consecutively. This is redundant and not, by itself, a behavioral defect. It is recorded for cleanup only if maintainers accept a small code-quality patch.

### Release reproducibility gaps

The current verifier README itself says a committed Cargo lockfile and exact Rust toolchain pin are still required before release. Inspection confirms neither `cal-verify/rust/Cargo.lock` nor `cal-verify/rust/rust-toolchain.toml` exists at the audited head. Do not call the verifier release-reproducible until these are addressed and validated from a clean checkout.

### CI scope

The historical #8 workflow used a push filter for `feature/cal-verify-001`; current main uses `main`. Both define pull-request path filtering and the same core Python/Rust/vector steps. The generic baseline CI runs are not substitutes for this dedicated workflow.

## Required P1 validation on this branch

- [x] Dedicated `CAL-VERIFY-001` workflow passes on latest PR head `693221bab94cac4f902a42f3c2e9d56e00a52ecc` ([run 51164554110](https://github.com/Mujshanan/CAL/actions/runs/51164554110)).
- [x] Python test suite passes in the dedicated workflow on latest PR head.
- [x] Rust test and release build pass in the dedicated workflow on latest PR head.
- [x] Cross-language runner checks every current frozen vector against both implementations in the dedicated workflow.
- [ ] Vector IDs and expected outcomes are one-to-one; no vector is changed merely to hide a discrepancy.
- [ ] Independent review accepts canonical digest encoding, integer bounds, sparse CSR validation and the Gershgorin-only certificate scope.
- [ ] Cargo lockfile and exact Rust toolchain are added in a separate reviewed change, then clean-checkout reproducibility is verified.

## Decision

No verifier source, schema or expected vector is changed by this audit document. The current-main implementation is retained as the baseline. Automated P1 CI is green; P1 remains open pending independent numerical-contract review and release reproducibility.
