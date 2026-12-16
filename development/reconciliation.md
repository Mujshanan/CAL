# CAL Existing Work Reconciliation

**Reviewed:** 2026-12-15  
This register distinguishes merged work, branch integrations and release gates. A passing CI run applies only to the exact commit and workflow that ran.

## C1–C2 — Kernel, architecture and contracts

- [PR #2](https://github.com/Mujshanan/CAL/pull/2) — original divergent extraction PR; closed as superseded after preserving its source branch and provenance.
- [PR #28](https://github.com/Mujshanan/CAL/pull/28) — standalone CAL extraction integrated into `main` as `570eb53a159a90c89c702b7e32c77da3da02fca3`; PR-head CI passed.
- [PR #6](https://github.com/Mujshanan/CAL/pull/6) — agent-readiness docs; merged into the extraction branch and carried into `main` by PR #28.
- [PR #17](https://github.com/Mujshanan/CAL/pull/17) — duplicate specification-only work; closed as superseded.
- [PR #18](https://github.com/Mujshanan/CAL/pull/18) — executable CAL-ML-OPT-002 contracts; merged into `main` as `c838548a0197314bb23d7ba2cfb6308ee854d7ed`.

**Mainline result:** PR #28 was based on main commit `06ef1c6b3f8014be2b61e039259d3fec9705694c` and merged 66 inventoried extraction files without replacing the mainline README, CAL-ML-OPT-002 project or development records. Merge commit: `570eb53a159a90c89c702b7e32c77da3da02fca3`. PR-head CI run #49642830163 passed Python 3.11/3.12, wheel build/install, Ruff, SBOM and Tessera compatibility. Post-merge main CI run [#49643066831](https://github.com/Mujshanan/CAL/actions/runs/49643066831) completed successfully. Later commits in this register are documentation-only.

## C3–C5 — Authorization, evidence lifecycle and isolation

The integrated package includes execution/evidence contracts, authorization, lifecycle, ledger, anchor service, witness/policy components and supervised runtime. Destination hardening adds typed-value checks, defensive mapping copies, bounded anchor/provider HTTP reads, finite positive timeout validation and validated authorization-history restoration.

Tessera owns structural workflow execution and engineering acceptance. The CAL compatibility job is pinned to Tessera main commit `ec0c325eadd190c8de75ca355083efd720aea121`, which includes merged Tessera PRs #70–#73.

**Action:** Validate actual deployment controls separately: principal identity, scoped grants, detached approval, immutable overrides, ledger closure, crash recovery, sidecar supervision and fail-closed protocol. Passing adapter tests does not prove production isolation or host security.

## C6 — Formal, sensitivity and certificate assurance

- [PR #8](https://github.com/Mujshanan/CAL/pull/8) — sparse FEM golden-vector verifier.
- [PR #9](https://github.com/Mujshanan/CAL/pull/9) — Lean conditioning-bound implication.
- [PR #10](https://github.com/Mujshanan/CAL/pull/10) — coercivity and certificate-transfer invariants.
- [PR #12](https://github.com/Mujshanan/CAL/pull/12) — SBC-01 sensitivity evidence contract; merged into the extraction branch and carried into `main` by PR #28.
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


## C11–C13 — Engineering evidence, graph binding and bounded agent execution

- [PR #29](https://github.com/Mujshanan/CAL/pull/29) — revision-bound engineering evidence contract, JSON Schema v1, verifier-check binding, self-certification rejection and ABSTAIN > FAIL > PASS. Merged as `efc2d01ac55ca916d7ac5b30ca1aa51696732ef3`; PR CI #49646356155 and post-merge main CI #49646532545/#49646656572 passed.
- [PR #30](https://github.com/Mujshanan/CAL/pull/30) — Tessera graph assurance envelope over the existing `cal.external-assurance/1` protocol. Reconciliation added recursively immutable snapshots, node-manifest validation, exact result closure and strict return-code/output validation. Merged as `74126f5e71f67c875535c9495b96032aeb86af10`; final PR CI #49647432337 and post-merge main CI #49647576976/#49647606711 passed.
- [PR #31](https://github.com/Mujshanan/CAL/pull/31) — GHRS–SCALE bounded agent execution contract, budget/retry policy, deterministic enclosure reduction, pre-stamp checks, quarantine and retraining isolation. Reuses CAL's canonical `Verdict`, `canonical_json` and `content_hash`. Merged as `180fdc2d1348afd0d236b5ee1fd40a5dac5aff04`; PR CI #49647643385 and post-merge main CI #49647882577 passed.

**Boundary:** Tessera owns graph compilation, scheduling, adapters and solver dispatch. CAL binds and evaluates evidence through its registered verifier lifecycle. The agent runtime enforces local execution policy but does not cryptographically authenticate agents, prove solver correctness or replace EoR approval. `CERTIFIED` is a computational gate status only. The graph adapter still needs a full Tessera admit/execute/verify integration test before production deployment.

**Action:** Wire the engineering evidence contract into the registered verifier path, then implement the three-member truss vertical slice: Tessera IFC4 normalization → OpenSeesPy producer → independent direct-stiffness reference → revision-bound evidence package → CAL verdict. Require model identity, equilibrium, displacement parity, reaction parity and artifact provenance checks. Keep the verifier identity in the trusted deployment registry.


## CAL mainline reconciliation update — 2026-12-16

- PR #28: extraction core integrated; old PR #2 superseded.
- PR #29: revision-bound engineering evidence contract integrated.
- PR #30: immutable Tessera graph assurance adapter integrated after hardening nested snapshot immutability and validation.
- PR #31: bounded agent-execution contract integrated; canonical CAL Verdict and hashing reused.
- PR #33: seven-component architecture record reconciled with mainline.
- PR #34: CAL-VERIFY-001 sparse CSR verifier integrated; 13 frozen Python/Rust vectors pass. The contract is limited to symmetric strictly diagonally dominant CSR matrices and ordinary binary64 arithmetic. Cargo.lock and exact Rust toolchain pin remain pre-release gates.

Still separate draft work: PR #9 Lean formalization, PR #10 coercivity/CRT formalization and ledger-closure follow-up, PR #13 PEDAT-V04A bridge, and PR #15 synthetic ML screening benchmark. None is promoted to a production certification by the above merges.

- PR #37: CAL-VERIFY-FORMAL-001 Lean package merged with Lean 4.36.0, Mathlib v4.36.0, committed Lake manifest (Mathlib plus eight transitive dependencies), source-only no-sorry/no-admit scan, and passing full build.
- PR #38: CAL-004 five-seed synthetic structural ML screening benchmark merged under `experiments/`; remains an isolated research experiment, not a runtime verifier or engineering qualification.
- Superseded PRs #7, #8, #9, and #15 closed after reconciliation into PRs #33, #34, #37, and #38 respectively.
- Remaining open research gates: PR #10 (CRT/Coercivity follow-on; durable Rust/sidecar ledger closure and broader adversarial vectors outstanding) and PR #13 (PEDAT-V04A bridge; theorem/payload/witness reconciliation outstanding).
