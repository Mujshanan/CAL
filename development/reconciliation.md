# CAL Existing Work Reconciliation

**Reviewed:** 2026-12-15  
This register distinguishes merged work, branch integrations and release gates. A passing CI run applies only to the exact commit and workflow that ran.

## C1–C2 — Kernel, architecture and contracts

- [PR #2](https://github.com/Mujshanan/CAL/pull/2) — original divergent extraction PR; closed as superseded after preserving its source branch and provenance.
- [PR #28](https://github.com/Mujshanan/CAL/pull/28) — clean current-mainline extraction integration; open as draft pending its own CI and code review.
- [PR #6](https://github.com/Mujshanan/CAL/pull/6) — agent-readiness docs; merged into the extraction branch.
- [PR #17](https://github.com/Mujshanan/CAL/pull/17) — duplicate specification-only work; closed as superseded.
- [PR #18](https://github.com/Mujshanan/CAL/pull/18) — executable CAL-ML-OPT-002 contracts; merged into `main` as `c838548a0197314bb23d7ba2cfb6308ee854d7ed`.

**Current integration:** `integration/cal-extraction-mainline-002` is based on main commit `06ef1c6b3f8014be2b61e039259d3fec9705694c` and adds the 66 inventoried extraction files without replacing the mainline README, CAL-ML-OPT-002 project, or development records. It includes the Python package, tests, package metadata, license, CI and migration documentation. It is an integration candidate, not yet merged.

## C3–C5 — Authorization, evidence lifecycle and isolation

The extraction candidate includes execution/evidence contracts, authorization, lifecycle, ledger, anchor service, witness/policy components and supervised runtime. Destination hardening adds typed-value checks, defensive mapping copies, bounded anchor HTTP reads, timeout validation and validated authorization-history restoration.

Tessera owns structural workflow execution and engineering acceptance. The CAL compatibility job is pinned to Tessera main commit `ec0c325eadd190c8de75ca355083efd720aea121`, which includes merged Tessera PRs #70–#73.

**Action:** Validate actual deployment controls separately: principal identity, scoped grants, detached approval, immutable overrides, ledger closure, crash recovery, sidecar supervision and fail-closed protocol. Passing adapter tests does not prove production isolation or host security.

## C6 — Formal, sensitivity and certificate assurance

- [PR #8](https://github.com/Mujshanan/CAL/pull/8) — sparse FEM golden-vector verifier.
- [PR #9](https://github.com/Mujshanan/CAL/pull/9) — Lean conditioning-bound implication.
- [PR #10](https://github.com/Mujshanan/CAL/pull/10) — coercivity and certificate-transfer invariants.
- [PR #12](https://github.com/Mujshanan/CAL/pull/12) — SBC-01 sensitivity evidence contract; merged into the extraction branch, now included in the integration candidate.
- [PR #13](https://github.com/Mujshanan/CAL/pull/13) — PEDAT-V04A certificate contract.

SBC-01 is a typed applicability and margin contract. It does not prove PEDAT-V04A, compute sensitivities or certify a structural design. MovingSpace remains the owner of mathematical sensitivity results and formal proofs.

**Action:** Reconcile PRs #8–#10 as a formal/numerical dependency stack. Map accepted results to ASTT state transitions and GHRS–SCALE gates without treating a contract implementation as a mathematical theorem.

## C7–C10 — Cryptographic trust, witnessing and independent deployment

The extraction candidate includes local ledger, anchoring and witness/provider abstractions. These do not establish provider independence, production key rotation/revocation, secure key custody, WORM storage or independent operational security.

**Action:** Specify trust roots, key lifecycle, canonical bytes, provider policy and deployment threat model before release. Resolve the package distribution-name mismatch and hash-lock the release dependency/build environment.

## Reconciliation rules

1. Inspect PR diffs, tests, CI and dependencies, not just titles.
2. Preserve the current mainline benchmark and development records.
3. Keep source snapshot provenance distinct from destination hardening changes.
4. Link accepted PRs to dated tasks and evidence.
5. Do not merge solely to reduce open-PR count.
6. Update phase status only after acceptance criteria are evidenced.
7. Do not release until ownership/provenance, security and package gates are reviewed.
