# LSM Trilogy + AT-32-A — Normative Conformance Specification

**Document ID:** LSM-AT32A-SPEC-001  
**Status:** Normative draft (not production-certified)  
**Version:** 0.1.0  
**Applies to:** CAL verification boundary and consuming CRT release orchestration  
**Implementation targets:** Python reference, Rust verifier, Lean 4 contracts



**Normative amendment:** [AT-32-B-AMENDMENT-001](AT-32-B-AMENDMENT-001.md) supplements this specification with mandatory stage/within-stage ordering, the LSM-001 timestep ordering correction, and exact certificate reuse-key semantics. Where it explicitly amends these subjects, AT-32-B controls.

## 1. Governing rule

A projection without a validity certificate is a claim, not evidence. Trust references are resolved against verifier-pinned policy; caller- or store-supplied trust assertions MUST NOT elevate trust. Missing evidence yields ABSTAIN. Demonstrably false or contradictory evidence yields FAIL. Composition MUST preserve terminal FAIL and MUST NOT convert ABSTAIN into PASS.

Verdicts are exactly PASS, FAIL, or ABSTAIN. Every verdict MUST carry a stable reason code and a digest binding it to the canonical evidence envelope and verifier/policy versions.

### 1.1 Verdict semantics

- **PASS:** all obligations applicable to the declared scope were evaluated and satisfied.
- **FAIL:** at least one applicable obligation was evaluated and contradicted.
- **ABSTAIN:** a required obligation could not be evaluated because evidence, trust, scope, or supported-domain information was missing or unavailable.

For aggregation, FAIL dominates ABSTAIN, and ABSTAIN dominates PASS. A caller MUST NOT select aggregation precedence.

## 2. LSM-001-A — Witnessed projection with transport residual

### 2.1 Required signed fields

The signed payload MUST bind: source-state digest, projected-state digest, transport operator/version, residual definition and norm, residual value, threshold, units, timestep value, timestep units, and the attested timestep identity. Any source/projected state, operator, norm, threshold, unit, or timestep change invalidates the certificate.

### 2.2 Decision

Let r be the declared transport residual and tau the declared non-negative threshold. Both MUST be finite, and r MUST be non-negative.

1. Missing residual or required residual metadata: ABSTAIN / `no_transport_residual`.
2. Timestep identity or value differs from the attested value: FAIL / `timestep_mismatch`.
3. Non-finite or negative residual/threshold, or incompatible units: FAIL / `invalid_residual_domain`.
4. r > tau: FAIL / `transport_residual_above_threshold`.
5. Otherwise: PASS / `ok`.

The certificate is valid only for the exact attested step. It MUST NOT be reused for another timestep.

## 3. LSM-002-A — Spectral projection

### 3.1 Required signed fields

The signed payload MUST bind: signal digest and units; sample count; sampling frequency; declared maximum band frequency; required Nyquist margin; anti-alias filter identity, parameters, and application evidence; window identity and coefficients/version; coherent-gain correction; FFT convention and normalization; peak-bin selection; far-bin guard width; leakage metric identifier; leakage value and threshold.

### 3.2 Sampling and anti-alias requirements

The required sampling condition is:

`fs > 2 fmax (1 + margin)`

where fs and fmax are finite positive frequencies and margin is finite and non-negative. Violation is FAIL / `sampling_condition_violated`.

Anti-alias evidence MUST be present inside the signed payload and MUST bind to the actual signal acquisition path. Missing evidence is ABSTAIN / `no_anti_alias_evidence`; samples alone cannot establish that aliasing was prevented.

### 3.3 Window and coherent gain

Window type and exact definition/version MUST be declared. An absent or unsupported window declaration is FAIL / `undeclared_or_unsupported_window`. Coherent gain MUST be recorded and applied when reporting corrected component amplitudes. A missing or inconsistent correction is FAIL / `coherent_gain_mismatch`.

### 3.4 Leakage metric (fixed for version 0.1)

To preserve the supplied golden reference values, version 0.1 defines the metric as **peak-to-maximum-far-bin amplitude ratio**, not integrated spectral leakage:

`R_far = A_peak / max(A_k for |k-k_peak| > g)`

where g is the declared integer guard width (the supplied reference uses g=3), A_k is the non-negative, consistently normalized one-sided FFT magnitude, and the same window and normalization are used for numerator and denominator. The reported component amplitudes MUST additionally include coherent-gain correction. The metric identifier MUST be `peak_to_max_far_bin_amplitude_ratio_v1`.

A zero/undefined denominator, missing bins, non-finite values, or inconsistent FFT conventions is ABSTAIN / `leakage_metric_undefined`. The threshold MUST be finite and positive. R_far below the threshold is FAIL / `leakage_below_threshold`; R_far at or above threshold is PASS / `ok`. Thus the supplied rectangular reference (7.7) fails threshold 50 and Hann reference (101.6) passes threshold 50. These are fixture values, not universal window-performance guarantees.

An integrated-energy leakage metric, if later needed, MUST receive a new metric identifier and separate thresholds; it MUST NOT silently replace this definition.

## 4. LSM-003-A — Parametric reduced basis

### 4.1 Required signed fields

The payload MUST bind: parameter-space definition and units; closed validity interval or domain; reduced-basis identity; snapshot parameter positions; estimator identity/version; residual estimator value; stability constant and its derivation/certificate; acceptance threshold; verification-grid identity, points, and density; greedy-enrichment history; and the claimed coverage mode.

### 4.2 Decision

1. Parameter outside the declared domain: ABSTAIN / `mu_out_of_declared_range`. Extrapolation MUST NOT be silently accepted.
2. Missing/undeclared verification grid: FAIL / `verification_grid_undeclared`.
3. Missing estimator or stability certificate: ABSTAIN / `no_certified_residual_estimator`.
4. Invalid/non-finite/negative estimator, stability constant, or threshold: FAIL / `invalid_estimator_domain`.
5. Certified error bound exceeds threshold at any required verification point: FAIL / `residual_bound_violated`.
6. Otherwise: PASS / `ok`, scoped to the declared verification grid and coverage mode.

The accepted bound MUST use a certified estimator, e.g. `eta(mu) = C_stab * residual(mu)`, with a domain-appropriate certified stability constant. Comparing the reduced solution against a full-order solution is not an admissible substitute for the estimator.

### 4.3 Grid versus continuous-domain claims

Greedy enrichment until the estimator bound holds at every point of a finite verification grid supports only a **grid-scoped PASS**. It MUST NOT be described as a continuous-domain guarantee.

A continuous-domain PASS additionally requires a signed coverage certificate that proves the bound between grid points, for example via a certified Lipschitz constant and covering radius, interval enclosure, or another domain-valid proof. Missing coverage proof when continuous coverage is claimed yields ABSTAIN / `continuous_coverage_unproved`.

The supplied enrichment result (worst estimated residual 0.0607 to 0.0173 after adding a snapshot at mu=0.48) is a regression fixture only; it does not itself establish continuous-domain certification.

## 5. AT-32-A — Attestation admission gate

### 5.1 Trust-root rule

The verifier MUST resolve store identity, schema fingerprints, topology, signer keys, and contract authorization from verifier-local pinned policy. Caller assertions, payload-embedded trust roots, and trust data fetched from the untrusted store MUST NOT modify that policy.

### 5.2 Stage 1 — Store identity and scope

Required checks: pinned store identifier; schema fingerprint; declared topology; locally available MRSC policy where required.

- Missing manifest or unavailable required identity evidence: ABSTAIN with a `store.*` reason.
- Any store, schema, or topology mismatch: FAIL with a `store.*` reason.
- Local MRSC demand when no real multi-region deployment evidence exists: ABSTAIN / `store.mrsc_not_deployed`.

### 5.3 Stage 2 — Signer and contract authorization

The verifier MUST use a pinned registry binding producer identity, key identifier/public key, authorized contract identifiers, registry version/digest, validity interval, and revocation status.

- Unknown signer or unavailable trust registry: ABSTAIN with a `signer.*` reason.
- Known signer but unauthorized contract, revoked/invalid key, or bad signature: FAIL with a `signer.*` reason.
- Caller-supplied trust assertions MUST have no effect.

Production profile 1.0 MUST use Ed25519 signatures and SHA-256 digests over a versioned canonical payload. Demo MACs and digests MUST NOT be accepted in production. HMAC-SHA256 may be used only for explicitly scoped shared-secret deployments and MUST NOT be represented as asymmetric producer identity.

### 5.4 Canonical signed envelope

The envelope MUST identify its canonicalization profile/version and schema version. Canonicalization MUST reject duplicate object keys, invalid UTF-8, unsupported numeric values (NaN and infinities), and ambiguous encodings. Field names, types, units, and required/optional status MUST be schema-defined. The signature MUST cover every security-relevant field, including store/scope identity, signer/key identity, contract authorization target, issued-at, nonce, and all LSM evidence and thresholds.

The verifier MUST compute the digest from the canonical bytes itself; it MUST NOT trust a caller-provided digest without recomputation. Changing any bound field MUST invalidate the signature/digest.

### 5.5 Stage 3 — Freshness and replay

The signed issued-at timestamp MUST fall within the verifier-pinned freshness window, including an explicit maximum future clock skew. Stale and future attestations are FAIL with `replay.stale_attestation` and `replay.future_attestation` respectively.

Nonce state MUST be scoped to the signer/key and attestation audience (at minimum), and nonce consumption MUST be atomic and linearizable. The required order is:

1. Validate envelope structure and canonical encoding.
2. Resolve pinned store/signer/contract policy.
3. Verify signature and all non-replay signed claims.
4. Check freshness.
5. Atomically compare-and-set the nonce from unused to consumed.
6. Only the process that wins the atomic transition may continue.

A bad signature MUST NOT burn a nonce. Concurrent valid submissions of the same nonce MUST yield exactly one successful consumption; all others FAIL / `replay.nonce_already_consumed`. If the verifier crashes after consumption, the nonce remains consumed (fail closed); recovery MUST use a new attestation/nonce rather than silently restoring the old nonce to unused. Nonce-store unavailability is ABSTAIN / `replay.nonce_store_unavailable`.

All AT-32-A reason codes MUST be stage-prefixed: `store.*`, `signer.*`, or `replay.*`.

## 6. CAL / CRT composition and release transition

The gate and CAL score are separate inputs. A CAL score MUST NOT compensate for AT-32-A failure.

- AT-32-A FAIL => REJECT, terminal for this admission attempt, regardless of CAL score.
- AT-32-A ABSTAIN => HOLD.
- AT-32-A PASS with CAL below its declared threshold => HOLD.
- AT-32-A PASS with a changed network/revision identity => HOLD.
- FREEZE is permitted only when AT-32-A is PASS, CAL meets threshold, and the network/revision identity is unchanged at the **commit point**.

The network identity MUST be checked atomically with the freeze transition (or under an equivalent compare-and-swap/transactional precondition). A check performed only before commit is insufficient. HOLD is remediable; REJECT is terminal for the current attestation/admission attempt. A new corrected attestation may begin a new attempt.

## 7. Cross-language conformance

Python and Rust MUST consume the same frozen input fixtures and produce identical:
- verdict;
- stable reason code;
- canonical evidence digest (where applicable);
- normalized scope and policy identifiers.

Lean 4 contracts MUST specify the same decision semantics and composition precedence. Lean proof artifacts are not runtime evidence that Python or Rust binaries implement the proved contract; executable refinement/conformance evidence is separately required.

The shared fixture catalogue MUST include positive, negative, missing-evidence, malformed-input, boundary, replay, concurrency, and crash-recovery cases. Tests MUST cover exact threshold equality, just-below/just-above boundaries, non-finite values, unit mismatch, changed timestep, unknown signer despite caller trust assertion, unauthorized contract, key revocation, bad signature without nonce burn, duplicate valid nonce, nonce-store outage, stale/future time, store/schema/topology mismatch, MRSC unavailable, grid-only versus continuous coverage, and atomic network-change-at-freeze.

## 8. Security and certification limitations

This specification does not claim a secure host, WORM storage, distributed consensus, real multi-region deployment, domain-independent reduced-basis stability constants, or production certification. MRSC remains ABSTAIN until a real multi-region deployment is independently evidenced. Application-specific LSM-003 stability and coverage certificates MUST be supplied and reviewed for each domain.

A successful unit or CI suite establishes only that the tested implementation passed the declared fixtures in that environment. Production promotion requires independent security review, cryptographic key-management review, concurrency/fault-injection testing, and application-domain numerical certification.

## 9. Acceptance gates

- **G0 — Specification:** this document reviewed and frozen as the normative contract.
- **G1 — Fixtures:** shared Python/Rust fixtures cover all mandatory cases and are versioned.
- **G2 — Implementations:** Python and Rust match every fixture, including reason codes and digests.
- **G3 — Formal contracts:** Lean definitions/theorems cover verdict precedence, LSM boundaries, AT-32 trust/freshness rules, and CAL/CRT composition.
- **G4 — Adversarial validation:** concurrency, crash recovery, replay, trust-pin substitution, canonicalization attacks, and network commit races pass.
- **G5 — Independent review:** security and numerical reviewers approve the scoped claims.
- **G6 — Production admission:** only after G0–G5; MRSC and application-specific certificates remain separately gated.

No gate is considered complete merely because its specification has been written.
