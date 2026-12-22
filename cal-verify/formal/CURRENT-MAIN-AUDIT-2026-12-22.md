# CAL-VERIFY-FORMAL-001 current-main audit

**Audit date:** 2026-12-22  
**Current-main base:** `13bc959638c9bef7735c9d12da9accca204af5e2`  
**Historical CRT source:** CAL #10 head `feature/cal-verify-formal-002`  
**Status:** Existing formal package retained and latest-head CI passed; CRT additions still require selective review.

## Current-main package

Current main already contains a Lean 4 / Mathlib package under `cal-verify/formal/`:
- Lean toolchain pinned to `leanprover/lean4:v4.36.0`;
- committed `lake-manifest.json` pinning Mathlib and transitive Lake dependencies;
- `Conditioning`, `Identity`, `DependencyGraph`, `DependencyCompleteness`, `StructuralManifest`, `RevisionInvalidation`, `EvidenceLifecycle` and `ArtifactBoundEvidence` modules;
- `.github/workflows/cal-verify-formal.yml`, which installs the pinned toolchain, downloads the locked Mathlib cache, scans the CAL Lean package for `sorry` / `admit`, and runs `lake build`.

The current README carefully distinguishes conditional real-number results from obligations not proved: concrete Gershgorin enclosure construction, floating-point rounding soundness, SHA-256 binding, CSR parsing, solver convergence and physical-model correctness.

## Additional source in historical #10

The #10 branch contains additional material not present in current-main module inventory:
- `CRT.lean`: discrete one-hop certificate-transfer invariants and slack accounting;
- `GershgorinSPD.lean`: real-Hermitian matrix implications for coercivity and strict diagonal dominance;
- `DependencyClosure.lean`: least dependency-closed affected region;
- nested `DependencyClosure/` modules;
- Rust `crt.rs`, CRT-specific Python tests and frozen valid/forged-authority vectors;
- `.github/workflows/cal-crt-parity.yml`.

These are candidates for selective port, not an approved unit to copy wholesale.

## Formal-scope and workflow caveats

1. The CRT Lean module explicitly leaves SHA-256, Ed25519, authorization-service correctness, ledger durability and engineering-model validity outside its theorem scope. Keep those as executable/host assurance obligations; do not describe the Lean result as proving them.
2. The CRT formal structures model discrete transfer preconditions and consequences. Runtime evidence that those preconditions were actually checked remains an independent obligation.
3. The Gershgorin/SPD module proves mathematical implications under its matrix hypotheses. It does not by itself establish that the executable verifier parsed a matrix correctly or computed a sound floating-point enclosure.
4. The historical CRT workflow invokes `lake update` before building. Do not port that step into a reproducible verification workflow: current main already commits a Lake manifest and deliberately builds against the locked dependency graph.
5. The historical CRT workflow also uses a moving Rust `stable` channel. Keep the current toolchain reproducibility gap visible; do not confuse the pinned Lean toolchain with a pinned Rust toolchain.
6. The current formal workflow is path-filtered for pull requests. This audit file is placed under `cal-verify/formal/` so its PR run exercises the existing package build.

## Required P2 validation

- [x] `CAL-VERIFY-FORMAL-001` passes on latest PR head `693221bab94cac4f902a42f3c2e9d56e00a52ecc` ([run 51164554274](https://github.com/Mujshanan/CAL/actions/runs/51164554274)).
- [x] The committed Lean toolchain and Lake manifest are used without `lake update` in the successful workflow.
- [x] All current-main formal modules build in the successful workflow.
- [ ] CRT modules are reviewed for assumptions, state-transition semantics, and correspondence to the executable protocol before selective addition.
- [ ] No `sorry` or `admit` enters accepted theorem paths.
- [ ] Mathematical claims remain separate from SHA/signature correctness, runtime enforcement, ledger durability and engineering validity.
- [ ] CRT Python/Rust fixtures and negative vectors pass independently and in cross-language parity before P2 is accepted.

## Decision

No Lean source, toolchain, manifest, workflow, Rust source or CRT fixture is changed by this audit note. Preserve current-main formal infrastructure. Existing-package CI is green; P2 remains open until missing CRT modules, executable counterparts and cross-language fixtures are selectively integrated and reviewed.
