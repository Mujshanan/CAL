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

Runtime constructors reject incorrectly typed identities, validation statuses, numerical claim types and check outcomes. The evaluator rejects raw, directly constructed EvidenceValidation objects and requires an AttestedEvidenceValidation produced by cryptographic verification. Missing validator bindings remain indeterminate; mismatched bindings are violations.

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

- Validator results are accepted only through Ed25519-signed attestations bound to validator identity, key fingerprint, policy version, exact subject digest, certificate-envelope hash and a validity interval.
- Trusted public keys and expected policy versions are host-provisioned inputs. CAL does not create a second validator registry; missing trust configuration or expired attestations abstain.
- Signature tampering, wrong authorized issuer, subject mismatch, certificate mismatch and policy mismatch are violations. A signed INVALID result is also a violation.
- The scalar margin formula assumes compatible units and a certified parameter-step norm.
- This implementation does not verify the mathematical correctness of the sensitivity or remainder bound.
- Attestation freshness is bounded by signed issued_at/expires_at timestamps and an injected verification clock; deployments must provision a trusted clock and current policy configuration.
- Ed25519 attestation authenticates the validator statement relative to a host-pinned key; it does not prove validator independence or correctness of the underlying theorem/calculation.
- Add tests for stale evidence versions, remeshing events, unsupported transport assumptions and multi-parameter norm contracts.
- Merge only after pinned Python CI and CAL regression suites pass.


## Role-specific validator authorization

Each attestation role is authorized independently. The verifier receives a host-provisioned mapping from role to validator identity to the exact permitted Ed25519 key IDs. A key trusted for ASTT transition validation is not thereby trusted for theorem, bound or provenance validation.

- Missing role policy is unavailable and causes ABSTAIN.
- A trusted validator/key presented for a role it is not authorized to perform is a violation and causes FAIL.
- A validator identity or key not present in the trust pins remains unavailable unless the key is known under a different validator identity, which is treated as issuer impersonation.
- Policy-version equality is checked after signature and role authorization.
- Trust pins and role grants must be loaded from the deployment's controlled policy configuration. This PR does not introduce a second durable registry or policy ledger.

## ASTT adapter boundary

The Python contract defines `ASTTTransitionRequest`, `ASTTTransitionValidationReport`, and the `ASTTTransitionValidator` protocol. The request binds source state, target state and transition. CAL's adapter signs the ASTT result only after confirming the report repeats those exact identities; a mismatched report is signed as INVALID. Adapter exceptions or missing results produce no attestation and therefore ABSTAIN.

**Integration status:** this repository branch contains no concrete ASTT implementation or deployed ASTT endpoint. The protocol is an integration contract, not evidence that ASTT is already connected. A production integration must call the real ASTT service, validate its authenticated response and keep the signing key inside a controlled CAL-side adapter/service. The signer must not be exposed to Tessera or arbitrary application code.
