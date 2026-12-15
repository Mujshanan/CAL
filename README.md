# CAL — Certified Assurance Layer

**A deterministic assurance and evidence kernel for AI-assisted and automated engineering workflows.**

CAL sits between an execution environment and the decision to trust or release its outputs. It defines and enforces explicit contracts for admission, authorization, verification, evidence integrity and abstention. It is designed to work independently of Tessera and to be integrated by engineering platforms, agents and other controlled execution systems.

CAL is not an engineering solver, an AI agent framework or a substitute for professional engineering judgement.

## Core rule

> **Untrusted systems may propose and execute. CAL evaluates declared obligations and evidence. Missing or invalid assurance results in ABSTAIN, not assumed success.**

## Decision semantics

| Outcome | Meaning | Release consequence |
|---|---|---|
| **PASS** | The declared checks and evidence requirements were satisfied for the bound scope. | May proceed to the next explicitly authorized stage. |
| **FAIL** | A declared check was evaluated and did not pass. | Block release for that scope. |
| **ABSTAIN** | The result cannot be trusted or established (for example, missing, stale, malformed or unauthorized evidence). | Block release; require correction or independent review. |

A PASS is always scoped to a specific contract, inputs, implementation, policy, verifier and evidence set. It is not a universal claim that an engineering model is physically correct, safe or code-compliant.

## Intended architecture

- **Contracts and schemas** — typed, versioned declarations of inputs, outputs, assumptions and acceptance conditions.
- **Deterministic assurance core** — small, auditable decision logic with explicit fail-closed behavior.
- **Authorization and human control** — operation- and scope-bound permissions, explicit approval boundaries and recorded overrides.
- **Evidence ledger** — append-only, hash-linked records for admission, execution, verification and closure.
- **ASTT state management** — track whether evidence is inherited, re-certified or withdrawn when relevant state changes.
- **GHRS–SCALE assurance gates** — evaluate declared gates, margins and abstention conditions; prevent unsupported promotion.
- **Cryptographic trust governance** — content identity, signed attestations and controlled trust policy, when implemented and independently validated.
- **Formal and numerical verification** — Lean 4/Mathlib for selected mathematical contracts; independent numerical references and adversarial tests for executable implementations.

The intended implementation split is Lean 4/Mathlib for formal contracts and proofs, Rust for a small deterministic kernel, and Python for orchestration and adapters. These are architectural targets; do not infer that every component is already implemented on the default branch.

## Repository status

**The default branch is not yet a released or installable CAL assurance kernel.** It now contains the merged CAL-ML-OPT-002 research benchmark subproject, including executable Python/Rust contract primitives, schemas, exact-rational 1D certificate fixtures, T02 mesh-relocation lifecycle fixtures and dedicated CI (PR #18). This is a bounded benchmark implementation; it does not constitute the extracted CAL core or a production assurance service.

Current open work includes:
- Standalone CAL extraction and package/licensing foundation (#1, #2), with #2 still blocked from merging to `main`.
- Sparse FEM verification and Lean formal contracts (#8–#10).
- Graph assurance and sensitivity evidence contracts (#11, #13).
- Bounded agent execution and revision-bound engineering evidence (#14, #16).

PR #17's specification-only content was superseded and closed; its normative specification and shared schemas are included in merged PR #18. PR #6 and #12 have been merged into the separate `extraction/cal-0.19.0-apache` branch, not into `main`.

See the [PR reconciliation register](development/reconciliation.md) for the existing-work map and [the development workspace](development/README.md) for the dated roadmap and task tracker.

## Scope and non-goals

CAL aims to make assurance decisions explicit, reproducible and auditable. It does not:
- Replace specialist engineering solvers or independently validate every physical assumption.
- Turn AI-generated outputs into trusted results merely because an agent completed a workflow.
- Guarantee correctness outside the exact contracts and evidence evaluated.
- Claim production-grade isolation, tamper-proof storage, secure key custody, remote attestation or distributed consensus unless those controls are implemented and independently demonstrated.
- Replace the engineer's responsibility for model review, code interpretation and final approval.

## Development approach

1. Define the contract and threat model before implementation.
2. Keep the trusted computing base small and deterministic.
3. Bind every decision to canonical, versioned inputs and dependencies.
4. Separate mathematical proof, executable implementation and independent numerical validation.
5. Test positive, negative, stale, transplanted, malformed, non-convergent and adversarial cases.
6. Preserve PASS / FAIL / ABSTAIN semantics throughout adapters and integrations.
7. Reconcile existing pull requests before adding competing implementations.
8. Do not describe an open PR or research prototype as a released capability.

## Getting started

There is no supported installation or runtime command on the default branch yet. Start with the [development workspace](development/README.md), review the open implementation branches and their CI, and use the relevant PR branch only for the specific experiment or contract it contains. A reproducible install/build/test guide will be added when the extraction baseline is merged and the package/toolchain is established.

## Roadmap

- [2027–2028 development roadmap](development/roadmap-2027-2028.md)
- [Master schedule issue #27](https://github.com/Mujshanan/CAL/issues/27)
- [Existing-work reconciliation](development/reconciliation.md)

## License and contributions

No repository-wide license is currently declared on the default branch. Do not assume that CAL is licensed for unrestricted reuse. Proposed changes should be submitted through issues and pull requests with their threat-model implications, tests, proof status, limitations and evidence clearly documented.
