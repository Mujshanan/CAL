# P1 numerical contract review — 2026-12-23

**Branch:** `integration/selective-port-2026-12`  
**Scope:** mathematical and source-level review of `P1-BINARY64-OUTWARD-ENCLOSURE-CONTRACT-DRAFT-2026-12-23.md`  
**Status:** internal review findings only; not an independent external sign-off, not a proof certificate, and not authorization to restore PASS.

## 1. Core enclosure argument

The proposed one-neighbour expansion is mathematically sound under its stated assumptions.

Let (x\circ y) be an exact real basic operation and let (r=\operatorname{RN}(x\circ y)) be its correctly rounded binary64 result under round-to-nearest, ties-to-even. If (r) is finite, then:
[
\operatorname{nextDown}(r)\le x\circ y\le\operatorname{nextUp}(r).
]
This is conservative even when the operation is exact; in that case it is unnecessarily wide by one representable neighbour on each side. It also encloses correctly rounded subnormal results, provided gradual underflow is active.

For a row, if (s_i\) is accumulated using upward enclosures, then (s_i\ge\sum_{j\ne i}|a_{ij}|). Applying a downward enclosure to (a_{ii}-s_i) yields a valid lower Gershgorin endpoint; applying an upward enclosure to (a_{ii}+s_i) yields a valid upper endpoint. Taking the minimum lower endpoint and maximum upper endpoint preserves enclosure. With exact represented symmetry and (L>0), the resulting SPD and spectral condition-number implications are valid.

This review validates the mathematical implication conditional on the arithmetic and input assumptions. It does not establish that the production runtimes satisfy those assumptions.

## 2. Conditions that must be made executable

The contract must not rely on an undocumented assumption that the compiler/runtime always behaves as intended. Before implementation approval, make the following explicit:

- Python and Rust operations must use separate, correctly rounded binary64 basic operations; no fast-math, reassociation, contraction, or flush-to-zero/denormals-are-zero behavior in the certified path.
- Rust toolchain, target triple, target features, and build flags must be pinned and recorded. CI must inspect the actual release build configuration.
- Use a specified, tested next-representable implementation. Python can use `math.nextafter`; Rust should use a pinned stable `next_up`/equivalent or a separately reviewed bit-level implementation. Test both directions around positive/negative zero, subnormals, normal boundaries, and largest finite values.
- If the primitive result or the required adjacent endpoint is infinite/NaN, abstain. This conservative rule may reject some cases whose one-sided bound could otherwise be finite, but it does not create a false enclosure.
- The independent oracle must decode the binary64 operands to exact rationals and evaluate the exact operation. It must not share production rounding helpers.

## 3. Directed-operation audit

The proposed helpers have the correct direction for their stated uses:

- Upward addition for nonnegative row-sum accumulation.
- Downward subtraction for Gershgorin lower endpoints.
- Upward addition for Gershgorin upper endpoints.
- Upward division for a positive condition-number ratio.

The helper definitions should nevertheless state their input domains and reject nonfinite operands, not just nonfinite results. `div_up` must require finite (a\ge0) and finite (b>0). The Gershgorin construction must establish finite diagonal and row-sum inputs before each operation. Explicit stored zero off-diagonal entries may be skipped as an exact optimization; if retained, expanding zero additions remains conservative but can unnecessarily widen the row sum.

The certificate comparison (c_K\ge\operatorname{divUp}(c_U,c_L)) is directionally correct when (c_U\ge U>0) and (0<c_L\le L). All three certificate fields must be finite and their comparisons must be made as exact comparisons between represented binary64 values.

## 4. Blocking source-level issue: numerical FAIL paths remain active

The current Python and Rust implementations still calculate ordinary rounded Gershgorin bounds, residuals, backward error, and refinement comparisons before their final unconditional ABSTAIN.

Consequently, the verifier can still emit numerical FAIL outcomes such as:

- `NO_SUPPORTED_GERSHGORIN_SPD_CERTIFICATE`;
- `CONDITION_CERTIFICATE_NOT_CONSERVATIVE`;
- `CONDITION_NUMBER_BOUND_INVALID`;
- `BACKWARD_ERROR_EXCEEDS_POLICY`;
- `REFINEMENT_RESIDUAL_INCREASED`;
- `REFINEMENT_FINAL_RESIDUAL_MISMATCH`.

These are not all sound merely because the final PASS path is disabled. The ordinary floating-point calculations do not prove the corresponding exact-real predicate. For example, a rounded residual can cross a threshold in either direction; an ordinary Gershgorin lower bound can be rounded upward.

**Required interim correction:** before further numerical arithmetic, ensure that no unsupported floating-point comparison can return a numerical FAIL. Preserve sound structural failures such as malformed CSR, exact-symmetry mismatch, unsupported schema, certificate-to-matrix digest mismatch, and provenance digest mismatch. For numerical predicates not yet enclosed, return ABSTAIN. An alternative is to keep them explicitly diagnostic but prevent them from influencing the verdict. Python and Rust must implement the same decision ordering and frozen vectors must be updated accordingly.

This is a distinct remediation from the eventual outward-enclosure implementation and should be completed before treating the current interim state as fully fail-closed.

## 5. Other open consistency items

- The current Python source declares `_U64_MAX` twice; remove the duplicate during a reviewed cleanup.
- The current Rust source contains a `computed_cond` value that is no longer used after the final ABSTAIN gate. Remove dead calculations rather than leaving misleading ordinary estimates.
- `cal-verify/rust/Cargo.toml` is the manifest path. No `cal-verify/rust/Cargo.lock` was found on the branch at review time.
- The workflow uses `dtolnay/rust-toolchain@stable`; pin an exact toolchain after the arithmetic implementation is selected.
- Rust `cargo test` currently has no unit tests according to the existing implementation review. Add unit tests for primitive enclosures as well as language-neutral frozen vectors.
- JSON number parsing and canonical binary64 hashing must be tested for equivalent Python/Rust interpretations, especially integers outside the exactly representable binary64 integer range and signed zero.

## 6. Acceptance status

| Gate | Status |
|---|---|
| Mathematical direction of one-neighbour enclosure | Conditional pass |
| IEEE/runtime/build assumptions verified on target | Open |
| Primitive exact-rational oracle | Open |
| Gershgorin enclosure implementation | Not implemented |
| Residual/backward-error interval contract | Open |
| Numerical FAIL paths made fail-closed | Open |
| Python/Rust primitive unit tests | Open |
| Independent external numerical review | Open |
| PASS restoration | Prohibited |

## 7. Recommendation

Proceed in two separate changes:

1. **Immediate containment:** eliminate unsupported numerical FAIL decisions while retaining sound structural validation and the current ABSTAIN boundary.
2. **Numerical certification:** implement the directed arithmetic contract, independent exact-rational oracle, adversarial test corpus, and fully enclosed residual/backward-error/refinement predicates. Obtain independent external review before any PASS path is enabled.

Issue #55 must remain open and P1 blocked until both changes and all acceptance gates are complete.


## 8. Follow-up source verification — 2026-12-23

This section supersedes the interim source-level finding in Section 4 and the corresponding acceptance rows in Section 6 where they describe the then-current branch state.

A fresh inspection of the current integration branch after the containment commits confirms:

- Python numerical comparisons that previously could return numerical `FAIL` now return `ABSTAIN / NUMERICAL_PREDICATE_NOT_CERTIFIED`.
- Rust numerical comparisons for certificate bounds, condition ratios, backward error, refinement monotonicity, and final-residual agreement likewise return `ABSTAIN / NUMERICAL_PREDICATE_NOT_CERTIFIED`.
- Unsupported Gershgorin numerical certification returns `ABSTAIN / GERSHGORIN_OUTWARD_ENCLOSURE_UNAVAILABLE`.
- Numerical diagnostic evidence is suppressed on these abstention paths.
- The remaining verifier `FAIL` paths are structural: exact represented symmetry mismatch, certificate-to-matrix identity mismatch, and provenance input-digest mismatch.

Therefore, the interim-containment gate described in Section 7 is now **implemented at source level** on the inspected branch. This does not certify the intermediate ordinary floating-point estimates; they remain unable to determine a numerical PASS or FAIL. The executable numerical certification gate remains blocked.

The earlier statements that numerical FAIL paths remain active, and that Rust has no unit tests, describe the pre-containment/pre-hardening state and must not be used as current branch status. Subsequent commits added Rust parser and exact-symmetry tests, signed-zero digest tests, and cross-language golden digest checks. Current CI evidence is recorded separately in the project status; this addendum does not replace a fresh CI run or an independent review.

Still open before any numerical PASS can be restored:
1. Implement and prove the outward-enclosure primitives under pinned runtime/build assumptions.
2. Enclose every residual, backward-error, refinement, and certificate comparison that can affect a verdict.
3. Complete independent exact-rational containment and cross-language tests for the production implementation.
4. Obtain independent numerical review of the final implementation and contract.


## 9. Build-environment pinning and lockfile — 2026-12-23

The build-environment prerequisite in Section 8 has now been implemented on the integration branch:

- Rust manifest: `cal-verify/rust/Cargo.toml`.
- Committed dependency lock: `cal-verify/rust/Cargo.lock` (Cargo lock format v4; 22 package records including the local crate).
- Rust compiler: `1.100.1`, commit `20ddd0171`, asserted by CI.
- Host target: `x86_64-unknown-linux-gnu`, asserted by CI.
- Runner image label: `ubuntu-24.04`.
- GitHub Actions dependencies are pinned to immutable commit SHAs for checkout, setup-python, and dtolnay/rust-toolchain.
- Rust test and release-build commands use `--locked`, so CI fails rather than silently resolving a different dependency graph.

Validation on commit `57b44453ac4d5c316d55b9d3a33620656ee77f16`:
- CAL-VERIFY-001 run `51411853952`: success; pinned compiler/target assertion, Python tests, Rust tests, release build, and 14 frozen cross-language vectors passed.
- General CI run `51411854180`: success; Python 3.11 and 3.12 jobs and Tessera CAL sidecar compatibility passed.

These pins reduce toolchain and dependency drift. The `ubuntu-24.04` runner label is still a managed image, not a bit-for-bit immutable VM image; target features and floating-point execution behavior still require explicit conformance tests. This build pinning does not prove IEEE-754 runtime assumptions or authorize numerical PASS.


## 10. Primitive candidate conformance corpus — 2026-12-23

A shared fixture was added at `cal-verify/vectors/binary64-primitive-vectors.json` with 20 cases covering addition, subtraction, and nonnegative-over-positive division. It includes exact/half-ULP results, cancellation to zero, negative values, subnormal accumulation/underflow, overflow, and unsupported division domains.

- Python test-only candidate arithmetic is checked against `Fraction.from_float` exact-rational targets for each fixture. A deterministic 2,500-pair random corpus additionally checks the one-sided enclosure direction for addition, subtraction, and in-domain division.
- Rust test-only candidate primitives consume the same fixture and assert identical binary64 endpoint bits. They are compiled only under `cfg(test)` and are not called by the verifier.
- On commit `248f87ae673b2ebcba64312f887434276a1b1798`, CAL-VERIFY-001 run `51412621101` passed: Python test suite (34 tests), Rust unit tests (8 tests), release build, and 14 frozen verifier vectors. General CI run `51412621038` passed Python 3.11/3.12 and Tessera sidecar compatibility.

**Scope limitation:** these are candidate/test-only helpers, not the production numerical path. The shared fixture plus exact-rational Python oracle validates curated bitwise parity and the randomized Python candidate direction; it does not prove all Rust runtime behavior, all IEEE/compiler assumptions, or residual/backward-error enclosures. No numerical PASS path has been enabled.


## 11. Production primitive modules and expanded fixture — 2026-12-23

The candidate primitives have been moved into importable/compiled modules:

- Python: `cal-verify/python/binary64_outward.py`.
- Rust: `cal-verify/rust/src/binary64_outward.rs`.

Both expose next-representable finite endpoints and the directed candidates `add_up`, `sub_down`, and `div_up`. They reject non-finite operands, rounded results, or required endpoints; division additionally requires a finite nonnegative numerator and finite positive denominator. Rust helper functions are kept out of inlining in this initial implementation.

The shared fixture now has 27 cases, including signed zero, NaN/infinity operands, endpoint overflow, cancellation, and subnormal cases. Python's exact-rational oracle imports the Python module directly and also checks 2,500 deterministic random finite operand pairs. Rust unit tests consume the same fixture and call the Rust module directly.

CI on commit `6240eaa2a7397cc96df40a0af1a33cc34f3b95aa` passed:
- CAL-VERIFY-001 run `51413196061`: Python tests, Rust unit tests, release build, and frozen verifier-vector parity.
- General CI run `51413196615`: Python 3.11, Python 3.12, and Tessera sidecar compatibility.

**Critical boundary:** the helper modules are now ordinary source modules, but `verify` does not call them. They cannot affect any verdict yet. The tests establish the proposed primitive semantics on the pinned CI environment for the tested corpus; they do not prove all platform/compiler assumptions, full Gershgorin row enclosure, condition comparison, or residual/backward-error/refinement enclosures. Numerical PASS remains disabled.
