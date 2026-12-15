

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

