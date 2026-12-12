# SBC-01 — Sensitivity Evidence Applicability Contract

**Status:** implementation proposal; not a sensitivity theorem or engineering certificate.

## Purpose and ownership

SBC-01 determines whether a sensitivity certificate is applicable to a proposed engineering transition and whether its stated uncertainty fits within the available response margin. It does not calculate sensitivities, prove the underlying theorem, or replace a domain-specific verifier.

- MovingSpace produces mathematical sensitivity results, theorem references, assumptions and certified bounds.
- ASTT independently evaluates current-state and transition admissibility and evidence validity.
- CAL validates typed evidence references, evaluates mandatory checks and resolves the generic verdict.
- GHRS–SCALE consumes the resulting uncertainty and margin evidence for progression decisions.
- Tessera orchestrates the workflow and presents the trace.
- CRT continues to manage certificate lifecycle dispositions. SBC-01 does not create a parallel lifecycle.

## Identity binding

The certificate scope binds source and target engineering states, exact transition, parameter domain, FE-space family, mathematical assumptions, theorem, sensitivity bound and evidence version.

Each identity is a distinct Python type. The from-value constructor applies CAL canonical JSON encoding with a type-specific domain separator before SHA-256. The current encoder is CAL's documented deterministic Python JSON profile, not RFC 8785 JCS. Cross-language producers must use the same profile or a separately versioned canonicalization contract.

A digest proves content identity under the selected serialization. It does not prove truth, completeness, physical correctness or authorization. Theorem/bound and ASTT validation results must come from trusted validators, not user-supplied Boolean flags.

## Mandatory checks

The evaluator always emits one result for every CheckName member:

- Current/source/target state, transition, parameter domain, FE space and assumptions.
- ASTT transition validation plus exact bindings for source state, target state and transition.
- Theorem and bound artifact validation plus exact theorem and bound identity bindings.
- Provenance validation plus a binding to the complete certificate-envelope hash.
- Sensitivity-error threshold and prediction-margin checks.

Runtime constructors reject incorrectly typed identities, validation statuses, numerical claim types and check outcomes. Missing validator bindings remain indeterminate; mismatched bindings are violations.

The resolver abstains if any mandatory key is missing or an unexpected key is supplied. It then applies ABSTAIN before FAIL before PASS.

## Margin condition

For a scalar parameter-step norm and compatible response units:

parameter_step_norm * sensitivity_error_bound + nonlinear_remainder_bound + minimum_residual_margin <= available_margin

The nonlinear remainder must be independently justified over the complete proposed parameter segment. A first-derivative error bound alone does not bound the nonlinear response remainder. Vector-valued responses require an explicit norm and dual-norm contract; this scalar implementation must not be generalized by assumption.

## Outcome semantics

- VIOLATED: known identity mismatch, invalid validation result, excessive sensitivity error or insufficient margin.
- INDETERMINATE: missing validation, unavailable margin or invalid/non-finite numerical evidence.
- PASS: every mandatory check is present and OK. This means only that SBC-01 applicability and margin obligations passed; it is not structural approval.

## Limitations and release gates

- Typed references and local hashes do not implement digital signatures, external trust anchors or cross-language canonicalization.
- ValidationResult is an adapter boundary. Production integration must obtain it from ASTT and artifact/provenance validators.
- The scalar margin formula assumes compatible units and a certified parameter-step norm.
- This implementation does not verify the mathematical correctness of the sensitivity or remainder bound.
- Add tests for tampered identities, stale evidence versions, invalid artifacts, remeshing events, unsupported transport assumptions and multi-parameter norm contracts.
- Merge only after pinned Python CI and CAL regression suites pass.
