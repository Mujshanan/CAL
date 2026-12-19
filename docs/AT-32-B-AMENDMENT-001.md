# AT-32-B — Precedence, Reuse Keys, and LSM-001 Ordering

**Document ID:** AT-32-B-AMENDMENT-001  
**Status:** Normative amendment draft to LSM-AT32A-SPEC-001  
**Version:** 0.1.0  
**Parent:** LSM-AT32A-SPEC-001@0.1.0  
**Scope:** Evaluation ordering, stage ordering, explicit precedence justifications, and exact certificate reuse.

## 1. Conformance and precedence

This amendment supplements the parent specification. If this amendment conflicts with the parent on evaluation order, LSM-001-A timestep handling, or reuse, this amendment controls. Other parent requirements remain in force.

### 1.1 Within-stage evaluation order

Within each authenticated stage, checks MUST be organized in this order:

1. **Structural checks:** establish whether the claim/certificate is well-formed and internally consistent. A structural impossibility is FAIL.
2. **Evidence-presence checks:** identify required evidence that is absent or unavailable. Missing evidence is ABSTAIN.
3. **Bound checks:** evaluate every bound that can be evaluated from available evidence. A demonstrated violation is FAIL.

This is an evaluation order, not permission to hide an independently established failure. Implementations MUST continue to evaluate bound checks that do not depend on missing evidence. The stage result is aggregated as follows:

- Any established FAIL => FAIL.
- Otherwise, any required missing evidence => ABSTAIN.
- Otherwise => PASS.

Thus a missing estimator cannot mask an independently demonstrated bound violation. A bound that depends on the missing estimator is not independently evaluable and cannot itself produce FAIL.

Reason-code selection MUST be deterministic. If multiple failures exist, select the first failure in the contract's declared structural/bound check order and retain all additional findings in the audit record. If no failure exists but multiple evidence gaps exist, select the first missing-evidence reason in declared field order and retain all gaps.

### 1.2 Out-of-domain query exception

After AT-32-A envelope admission (store, signer/authorization, signature and freshness/replay checks), evaluate whether the requested parameter/query lies inside the certificate's declared applicability domain **before evaluating certificate-specific structural, evidence, or numerical checks**.

An out-of-domain query returns ABSTAIN / `mu_out_of_declared_range`. This is a statement that the requested question is outside the certificate's scope, not a defect in the certificate. The query and scope decision MUST be retained in the audit record. This exception MUST NOT bypass AT-32-A authentication or expose trust-registry details to unauthenticated callers.

### 1.3 Cross-stage order

The AT-32-A order is mandatory:

1. Store identity and scope.
2. Signer trust, contract authorization, and signature verification.
3. Freshness and replay protection.
4. LSM applicability and certificate verification.
5. CAL/CRT composition and commit-time release check.

A stage MUST NOT execute if a prior stage has not returned PASS, except that the system may record a safe, non-sensitive diagnostic that does not disclose later-stage trust data. A prior FAIL terminates the admission attempt as REJECT; a prior ABSTAIN yields HOLD.

Within Stage 1, store identifier, schema fingerprint, and topology mismatches MUST be evaluated before MRSC availability. A mismatch returns the corresponding `store.*` FAIL and MUST NOT be masked by `store.mrsc_not_deployed` ABSTAIN.

Within Stage 2, caller-supplied trust assertions remain irrelevant. Unknown signer/trust-registry unavailability is ABSTAIN; known but unauthorized identity/contract, revoked key, or bad signature is FAIL. Signature verification MUST precede nonce consumption.

Within Stage 3, freshness MUST be evaluated only against authenticated signed timestamps. Nonce consumption occurs only after signature and freshness validation and MUST remain atomic and linearizable as specified by the parent.

## 2. Declared justifications

### 2.1 LSM-003 verification-grid identity

An undeclared verification grid is FAIL / `verification_grid_undeclared`: the grid is part of certificate identity and a certificate without a declared grid is structurally incomplete.

A missing residual estimator or unavailable estimator measurement is ABSTAIN / `no_certified_residual_estimator`: the estimator is an evidentiary measurement input, not the identity of the certificate.

### 2.2 MRSC after store identity

MRSC availability is evaluated only after store identity, schema, and topology have passed. A documented but unavailable multi-region capability MUST NOT conceal a false store identity or topology declaration.

## 3. Exact reuse keys

### 3.1 General rule

A cached certificate verdict may be reused only when the complete, typed reuse key is exactly equal to the key recomputed by the verifier for the current request. Equality MUST be evaluated over canonical typed values, not display strings, approximate floating-point comparisons, partial field matches, or caller-supplied cache labels.

Implementations SHOULD derive a cache-key digest from the canonical encoding of the complete tuple using the production digest profile. The cache entry MUST also bind the verifier implementation/version, policy version, schema version, and canonicalization profile. Any missing key component, unsupported version, changed component, or unavailable cache metadata is a cache miss and requires full re-verification. There is no partial validity.

A cache hit MUST NOT bypass AT-32-A admission. AT-32-A gate results are never reusable across attestations, nonce values, audiences, or freshness windows. A cached signature-primitive result, if implemented, is not a cached gate verdict and MUST still be bound to the exact signed envelope, pinned registry version, and revocation state.

### 3.2 LSM-001-A reuse key

The complete LSM-001-A key MUST include:

- contract identifier and contract version;
- source-state digest and projected-state digest;
- transport operator identifier and version;
- residual definition, norm identifier, residual value, and residual units;
- threshold and threshold units;
- timestep value, timestep units, and attested timestep identity;
- producer identity and schema fingerprint.

### 3.3 LSM-002-A reuse key

The complete LSM-002-A key MUST include:

- contract identifier and contract version;
- signal digest, sample count, signal units;
- f_max, sampling frequency, Nyquist margin, and frequency units;
- anti-alias filter evidence digest, filter identity/version, and parameters;
- window identity/version and coefficient digest;
- coherent-gain value and correction convention;
- FFT convention, normalization, and one-sided/two-sided convention;
- peak-bin selection and far-bin guard width;
- leakage metric identifier, measured leakage value, and threshold;
- producer identity and schema fingerprint.

### 3.4 LSM-003-A reuse key

The complete LSM-003-A key MUST include:

- contract identifier and contract version;
- parameter-space/domain identity and units;
- queried parameter value and declared minimum/maximum;
- reduced-basis identity/digest;
- snapshot positions digest;
- estimator identity/version and estimator result;
- stability constant and stability-certificate digest;
- acceptance threshold;
- verification-grid identity, points/density digest;
- coverage mode and, for continuous coverage, coverage-certificate digest;
- producer identity and schema fingerprint.

### 3.5 Cache invalidation

A mismatch in any key field is a cache miss, not a partial certificate. The verifier MUST recompute the verdict from the current signed evidence. A cached PASS MUST never survive a change to any field listed above, verifier policy, trust registry/revocation state, or applicable verifier version.

## 4. LSM-001-A ordering correction

The attested timestep is a structural scope constraint and MUST be checked before residual evidence availability:

1. If the requested timestep identity or value differs from the attested timestep: FAIL / `timestep_mismatch`.
2. If the timestep matches but the residual or required residual evidence is missing: ABSTAIN / `no_transport_residual`.
3. If the residual is available and exceeds the threshold: FAIL / `transport_residual_above_threshold`.
4. Otherwise: PASS / `ok`.

The implementation MUST also reject invalid/non-finite residuals, thresholds, or incompatible units as structural/domain failures, using the parent specification's `invalid_residual_domain` reason. This check is performed before the numerical bound comparison.

Reference pseudocode:

```python
def judge_lsm001(residual, threshold, dt, dt_attested):
    if dt != dt_attested:
        return "FAIL", "timestep_mismatch"
    if residual is None:
        return "ABSTAIN", "no_transport_residual"
    if not finite_nonnegative(residual, threshold):
        return "FAIL", "invalid_residual_domain"
    if residual > threshold:
        return "FAIL", "transport_residual_above_threshold"
    return "PASS", "ok"
```

The domain helper above is normative in behavior: both values must be finite and non-negative, units must be compatible, and the threshold must satisfy the parent contract's declared constraints.

## 5. Mandatory AT-32-B regression fixtures

The shared fixture catalogue MUST include at least:

- timestep mismatch + missing residual => FAIL / `timestep_mismatch`;
- matching timestep + missing residual => ABSTAIN / `no_transport_residual`;
- matching timestep + residual above threshold => FAIL / `transport_residual_above_threshold`;
- missing estimator plus an independent bound violation => FAIL;
- out-of-domain query with otherwise malformed/missing certificate evidence => ABSTAIN / `mu_out_of_declared_range`, after AT-32-A admission;
- store identity mismatch plus MRSC unavailable => FAIL with the store identity reason;
- exact reuse-key equality => eligible for certificate cache reuse only after fresh AT-32-A admission;
- change to each individual reuse-key component => cache miss and full certificate re-verification;
- same AT-32-A nonce submitted concurrently => exactly one atomic consumption; no cached gate verdict may authorize the other submission.

## 6. Status

AT-32-B is a normative amendment draft. It does not claim implementation, fixture execution, Python/Rust parity, Lean proof, independent security review, or production certification. Those remain explicit acceptance gates.
