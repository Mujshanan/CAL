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

## Reconciliation execution — 2026-12-15

### Merged

- [PR #18](https://github.com/Mujshanan/CAL/pull/18) merged into `main` as `c838548a0197314bb23d7ba2cfb6308ee854d7ed`. Its executable CAL-ML-OPT-002 contract implementation includes the specification, schemas, Python/Rust canonicalization and lifecycle components, 1D certificate fixture, T02 relocation fixture and dedicated CI. The exact-head workflow run 49617819992 passed.
- [PR #17](https://github.com/Mujshanan/CAL/pull/17) was closed as superseded by PR #18. Shared specification/schema files were compared: all shared files except README.md were byte-identical; PR #18 contains the expanded README and executable implementation.
- [PR #6](https://github.com/Mujshanan/CAL/pull/6) merged into the extraction branch `extraction/cal-0.19.0-apache` as `738311f0c3bce99654d7fc4c49a1405594c7510c`. This is not a merge to `main`.
- [PR #12](https://github.com/Mujshanan/CAL/pull/12) merged into that same extraction branch as `9270cf1d1894d3f76fdb9804f12e379a41f0fc67`. This is not a merge to `main`. Its SBC-01 contract keeps generic verdict resolution in `cal.verdict` and the sensitivity-specific contract in `cal.sbc01`.

### Blocked / deliberately not merged

- [PR #2](https://github.com/Mujshanan/CAL/pull/2) remains draft. It is the 0.19.0 extraction and package/licensing foundation, but its current head is not mergeable into `main`. Its own description requires independent review of the extraction diff, excluded historical assets and provenance/licensing, a hash-locked release environment, security review and final owner approval. Passing an earlier CI run does not clear these gates.
- [PR #10](https://github.com/Mujshanan/CAL/pull/10) remains draft and stacked on PR #9. No current-head workflow result was available in the audit. Its Lean/Rust CRT companion must be compiler- and parity-verified before the related MovingSpace revision-transfer work is promoted.
- PRs #11, #14 and #16 remain draft adapter, bounded-agent and evidence-contract work; reconcile their schemas and ownership before merging.
- PR #13 remains a documentation bridge only; PEDAT-V04A formal proof and schema freeze are still prerequisites.
- PR #8/#9 and remaining formal verification work must be reviewed as a dependency stack, not merged independently.

### Cross-repository status

- MovingSpace PR #72 (additional attested engineering dependency roles) merged into the CAL sidecar integration branch `integration/cal-sidecar-mainline-001` as `34b1c279ad22cc50aaed11cf73ebc9276cbc45cc`; its exact-head CI run 49167183183 passed. This is not a merge to MovingSpace `main`.
- MovingSpace PR #71 remains draft pending the CAL licensing decision and downstream review.
- MovingSpace PR #74 (signed CRT revision-transfer guard) remains draft. Although its recorded Python and Lean/Rust companion workflows passed on their respective tested commits, the complete current cross-language vectors, durable Rust ledger closure, production key lifecycle and end-to-end Tessera → CAL → release validation remain outstanding.
