# CAL Development

Working index for CAL's dated roadmap, task issues, existing PR reconciliation and release gates.

## Start here
- [2027–2028 roadmap](roadmap-2027-2028.md)
- [Existing work reconciliation](reconciliation.md)
- [Master schedule issue #27](https://github.com/Mujshanan/CAL/issues/27)

## Task tracking
| Work package | Issue |
|---|---|
| C1–C2 kernel and contracts | [#19](https://github.com/Mujshanan/CAL/issues/19) |
| C3 authorization and human control | [#20](https://github.com/Mujshanan/CAL/issues/20) |
| C4 durable evidence and recovery | [#21](https://github.com/Mujshanan/CAL/issues/21) |
| C5 sidecar and execution isolation | [#22](https://github.com/Mujshanan/CAL/issues/22) |
| C6 ASTT and GHRS–SCALE | [#23](https://github.com/Mujshanan/CAL/issues/23) |
| C7 cryptographic trust | [#24](https://github.com/Mujshanan/CAL/issues/24) |
| C8–C9 witnessing and provider policies | [#25](https://github.com/Mujshanan/CAL/issues/25) |
| C10 independent deployment | [#26](https://github.com/Mujshanan/CAL/issues/26) |

## Rules
1. Keep CAL independently buildable, testable and versioned.
2. Reconcile existing PRs before adding competing contracts or implementations.
3. Lean verifies declared mathematical/logical contracts; it does not replace independent numerical validation of engineering solvers.
4. Rust owns the small deterministic assurance kernel; Python owns orchestration/adapters.
5. Every decision must preserve explicit PASS / FAIL / ABSTAIN semantics.
6. Do not claim production security, sandboxing or remote attestation unless the corresponding controls are independently demonstrated.
