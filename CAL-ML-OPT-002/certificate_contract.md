# CAL-ML-OPT-002 Certificate and Revision-Closure Contract

**Version:** 0.1.0  
**Status:** Normative conceptual contract; concrete JSON Schemas follow in implementation milestone CAL-ML-OPT-002-CONTRACTS.

## 1. Purpose

A certificate is evidence about one realized engineering state under declared assumptions. It is not a free-standing approval token.

A certificate MUST be bound to a complete, canonical, revision-specific dependency closure. A change to a relevant dependency MUST trigger inheritance analysis and, where validity is not established, staleness and recertification.

## 2. Realized state

For revision r:

X_r = (G_r, M_r, P_r, S_r)

- G_r: realized geometry, geometric maps, coordinates, units, and constraints.
- M_r: realized mesh, node coordinates, connectivity, element types, integration and metadata.
- P_r: materials, constitutive assumptions, loads, supports, boundary conditions, and physical units.
- S_r: solver identity/version, numerical method, discretization and execution configuration.

Each component MUST have a canonical representation or a canonical artifact digest. Requested parameters, learned sizing fields, and latent vectors are provenance/proposal inputs; they do not replace the realized state.

## 3. Certificate record

The conceptual certificate record is:

C_r = (I_r, H_r, E_r, B_r, A_r, Q_r, V_r, L_r)

where I_r is certificate identity, schema version, and revision identity; H_r is closure digest, digest algorithm, and canonicalization profile; E_r is independently checkable evidence and provenance; B_r is certified quantity bounds/intervals, units, norm, and estimator identity; A_r is assumptions, applicability envelope, and exclusions; Q_r is declared tolerances, slack allocation, consumption, and composition policy; V_r is checker identity, version, configuration, and result; L_r is lifecycle disposition and links to predecessor/superseding/revoking records.

A certificate record MUST NOT be interpreted as valid merely because it is syntactically well-formed or its digest matches.

## 4. Revision closure

The closure MUST cover every input that can affect the certified claim, including as applicable:

- realized geometry and geometric map;
- realized mesh coordinates, topology, element types, and relevant integration data;
- material and constitutive parameters;
- loads, supports, boundary conditions, and units;
- solver implementation/version and numerical method;
- discretization and execution settings that affect the claim;
- evidence artifacts and reference data;
- assumptions, constraint definitions, and applicable code-rule versions;
- checker and estimator versions where their identity affects reproducibility.

A dependency manifest MUST include component type, stable identifier, schema/version, canonical digest, and dependency relationships. The closure validator MUST check completeness against the certificate's declared claim and dependency policy. Merely hashing the manifest supplied by an untrusted producer is insufficient.

### 4.1 Digest

H_r = SHA256(Canonicalize(X_r, D_r))

where D_r is the validated dependency manifest.

The canonicalization profile MUST specify schema version and field ordering; numeric serialization including floating-point representation; units and unit normalization policy; treatment of null, absent, default, and optional values; array ordering semantics; text encoding and Unicode normalization; and treatment of external artifacts and their content digests.

The profile MUST be deterministic and covered by golden vectors. SHA-256 establishes content identity/integrity under its cryptographic assumptions; it does not prove truth, completeness, or correctness.

## 5. Evidence requirements

Each evidence item MUST record evidence type and schema version; payload digest and canonicalization profile; producer identity and version; input closure or source revision; units and quantity definition; assumptions and applicability envelope; generation provenance; and independent checker identity and result, where applicable.

The producer's own success flag, residual report, convergence status, or model confidence is not an independent certificate.

## 6. Lifecycle transitions

| Existing disposition | Event | New disposition | Rule |
|---|---|---|---|
| None | Fresh evidence verified for revision | RE_CERTIFIED | New certificate is issued |
| INHERITED | Relevant dependency unchanged and all validity conditions preserved | INHERITED | Record explicit inheritance decision |
| INHERITED | Relevant dependency changes without a proven preservation argument | STALE | Prior certificate cannot support PASS |
| RE_CERTIFIED | Relevant dependency changes | STALE | Re-evaluate affected claims |
| Any active disposition | Evidence contradicted or certificate revoked | WITHDRAWN | Preserve immutable history |
| STALE | New evidence independently verifies revised state | RE_CERTIFIED | Issue a new revision-bound certificate |

Lifecycle events MUST be append-only in the evidence history. A new certificate supersedes rather than mutates the old certificate.

## 7. Invalidation and dependency impact

A revision change MUST identify affected dependency nodes and downstream claims. Invalidation MUST be conservative:

- If a changed dependency is proven irrelevant to a particular claim under a verified dependency analysis, that certificate may remain eligible for inheritance.
- If relevance is unknown or preservation is unproven, mark the certificate STALE.
- If a contradiction or violated bound is established, record WITHDRAWN and return FAIL for the contradicted claim.
- If required information is unavailable, return ABSTAIN.

No automatic inheritance is permitted solely because the design revision is small, mesh connectivity is unchanged, or a solver converged.

## 8. Slack accounting

Slack MUST be explicit, typed, unit-aware, and tied to the certified claim. The contract MUST distinguish geometric/reconstruction tolerance; numerical error bound; structural admissibility margin; and cumulative revision budget.

Slack composition MUST be mathematically justified for the relevant quantities. Scalar addition is not generally valid for unlike norms, units, nonlinear dependencies, or correlated errors. The benchmark MUST NOT reset the slack budget at each revision unless a new certificate establishes a new budget.

When remaining slack cannot be established, CAL returns ABSTAIN. A proven violation returns FAIL.

## 9. CAL decision rule

CAL returns PASS only if closure completeness and digest match; realized-state identity matches the evidence; certificate assumptions apply; numerical bounds are verified; required engineering/formal contracts hold; declared slack remains satisfied; and lifecycle disposition is eligible (not STALE or WITHDRAWN).

A missing or unsupported obligation produces ABSTAIN. A proven false obligation or mismatch produces FAIL. No untrusted producer may override this decision.

## 10. Trust and limitations

The contract depends on the correctness of canonicalization, dependency completeness policy, checker implementation, mathematical assumptions, and trusted computing base. Those dependencies must be documented and tested. Hashes and signatures authenticate or bind records; they do not transform unverified numerical claims into mathematical proof.
