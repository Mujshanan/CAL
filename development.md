# CAL — Development Roadmap

## P0 — Trust boundary
- [ ] Audit and close revision-transfer exceptions.
- [ ] Freeze versioned schemas and compatibility policy.
- [ ] Enforce bounded dependency closure and manifest limits.
- [ ] Ensure stale, unauthorized and malformed evidence yields ABSTAIN.
- [ ] Verify signature, digest and revision binding independently.

## P1 — Cross-runtime conformance
- [ ] Expand CRT/adversarial negative vectors.
- [ ] Make Python and Rust consume identical canonical fixtures.
- [ ] Add mutation, truncation, replay, substitution and dependency-overflow tests.
- [ ] Differentially test PASS / FAIL / ABSTAIN precedence.
- [ ] Publish exact-head CI and reproducible test instructions.

## P1 — Actus integration
- [ ] Pin CAL protocol/schema versions in Actus.
- [ ] Implement admission then post-execution verification.
- [ ] Test valid, invalid and indeterminate TRUSS-001 evidence.
- [ ] Prove revision change invalidates dependent evidence.

## P2 — Release engineering
- [ ] Document compatibility matrix and migration policy.
- [ ] Produce signed release artifacts and SBOM/provenance.
- [ ] Independent security review before production claims.

## Acceptance
A clean checkout reproduces the same scoped verdict from the same pinned inputs; no unverified path can produce PASS.