# CAL-ML-OPT-002-CONTRACTS — Implementation Contract

**Implementation baseline:** 0.1.0  
**Parent specification:** CAL-ML-OPT-002 v0.1.0

This milestone implements the first executable contract layer. It is not a solver certificate implementation and does not claim general structural verification.

## Canonicalization profile: CAL-CJSON-1

CAL-CJSON-1 is a restricted canonical JSON profile for revision-closure manifests:

- UTF-8 output, without a byte-order mark.
- Object keys and string values are normalized to Unicode NFC.
- Object keys are strings sorted by Unicode code-point order.
- Duplicate keys after NFC normalization are rejected.
- No insignificant whitespace.
- JSON null and booleans use lowercase JSON spellings.
- Integers use base-10 notation without leading zeroes (except zero), restricted to the interoperable range −2^63 through 2^64−1.
- Floating-point values are rejected. Non-integer quantities must be represented as schema-governed decimal strings with explicit units and a declared decimal grammar.
- Arrays preserve order.
- Unsupported values and non-string object keys are rejected.

This is not advertised as RFC 8785/JCS. The restricted profile avoids cross-runtime floating-point serialization ambiguity. Changing the profile requires a version change and new golden vectors.

SHA-256 is applied to the exact CAL-CJSON-1 UTF-8 bytes. A matching digest establishes identity of the canonicalized manifest; it does not establish completeness or truth.

## Implemented behavior

- Validate certificate, revision-closure, and run-manifest instances against checked-in JSON Schemas.
- Validate component identity, digest syntax, dependency references, acyclicity, and required component types.
- Compute and verify a closure digest over the closure object excluding its own digest field.
- Determine whether changed components affect a certificate's declared dependency set.
- Default to STALE unless unchanged dependencies or explicit irrelevance evidence justify inheritance.
- Return PASS only when required checks are complete and successful; missing or unsupported evidence yields ABSTAIN and proven contradictions yield FAIL. A normal revision transition marks the prior certificate STALE and ABSTAINS; a closure mismatch on a certificate still claimed active for the current revision FAILS.

## Deliberate limitations

- No primal-dual or flux-equilibration estimator is implemented.
- No FEM solver, mesher, FFD path checker, or interval Jacobian arithmetic is implemented.
- A Rust CAL-CJSON-1 implementation now passes the shared Python/Rust golden vectors and Unicode/float rejection tests. This is parity over the declared fixture set, not proof of complete cross-runtime conformance for every JSON edge case.
- The dependency-type policy is supplied by the caller; this library does not infer the physics of arbitrary solver workflows.
- A caller-supplied irrelevance assertion is not itself proof. Production inheritance requires a separately verified preservation argument; this package records that explicit input boundary only.

## Run

From this directory:

\`\`\`bash
python -m pip install -e ".[dev]"
pytest
\`\`\`
