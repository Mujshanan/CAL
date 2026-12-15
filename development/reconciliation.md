# CAL Existing Work Reconciliation

**Reviewed:** 2026-12-15  
This is an initial PR-title/status-level mapping. Inspect actual diffs, tests, CI, dependencies and review state before merging or marking tasks complete.

## C1–C2 — Kernel, architecture and contracts
- [PR #2](https://github.com/Mujshanan/CAL/pull/2) — standalone extraction foundation.
- [PR #7](https://github.com/Mujshanan/CAL/pull/7) — component architecture and boundaries.
- [PR #11](https://github.com/Mujshanan/CAL/pull/11) — graph assurance adapter contract.
- [PR #14](https://github.com/Mujshanan/CAL/pull/14) — bounded agent execution contract.
- [PR #16](https://github.com/Mujshanan/CAL/pull/16) — revision-bound engineering evidence contract.
- [PR #18](https://github.com/Mujshanan/CAL/pull/18) — executable ML-OPT-002 contracts.

**Action:** Consolidate compatible schemas and runtime boundaries into one versioned contract set. Resolve package ownership and licensing rather than duplicating envelopes.

## C3–C5 — Authorization, evidence lifecycle and isolation
- PR #14 defines a bounded agent execution contract.
- PR #16 defines revision-bound engineering evidence.
- Tessera integration work includes [Tessera PR #23](https://github.com/Mujshanan/Tessera/pull/23), [#24](https://github.com/Mujshanan/Tessera/pull/24) and [#28](https://github.com/Mujshanan/Tessera/pull/28), covering CAL adapter binding, integration and admission boundary.

**Action:** Determine exactly which controls are implemented: principal identity, scoped grants, detached approval, immutable overrides, ledger closure, crash recovery, sidecar supervision and fail-closed protocol. Keep CAL independently deployable and coordinate protocol changes with Tessera.

## C6 — Formal, sensitivity and certificate assurance
- [PR #8](https://github.com/Mujshanan/CAL/pull/8) — sparse FEM golden-vector verifier.
- [PR #9](https://github.com/Mujshanan/CAL/pull/9) — Lean conditioning-bound implication.
- [PR #10](https://github.com/Mujshanan/CAL/pull/10) — coercivity and certificate-transfer invariants.
- [PR #12](https://github.com/Mujshanan/CAL/pull/12) — SBC sensitivity evidence contract.
- [PR #13](https://github.com/Mujshanan/CAL/pull/13) — PEDAT-V04A certificate contract.

**Action:** Preserve these as distinct mathematical/numerical assurance tracks. Map them explicitly to ASTT state transitions and GHRS–SCALE gates; do not assume a certificate contract automatically implements the full state governance mechanism.

## C7 — Cryptographic trust
The current open-PR inventory does not establish a complete signed-manifest lifecycle, Ed25519 key rotation/revocation or trust-root policy.

**Action:** Specify threat model, canonical bytes, signer identity, key lifecycle and revocation semantics before implementation.

## C8–C9 — Witnessing and provider policy
No current open CAL PR title establishes completed multi-provider witnessing or provider-policy distribution.

**Action:** Defer distributed provider infrastructure until single-provider evidence closure, reconstruction and integrity controls are accepted.

## C10 — Independent deployment
PRs #2 and #7 establish relevant extraction/architecture foundations, but independent production packaging is not demonstrated by their titles alone.

**Action:** Resolve licensing, package metadata, dependency ownership and a second-client integration before declaring independent deployment.

## Reconciliation rules
1. Inspect the PR diff and CI, not just the title.
2. Identify overlapping files/contracts before parallel implementation.
3. Link accepted PRs to task issues.
4. Split PRs that mix unrelated work.
5. Do not merge solely to reduce open-PR count.
6. Update phase status only after acceptance criteria are evidenced.
