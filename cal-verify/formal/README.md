# CAL formal verification package

Lean 4 / Mathlib package for the mathematical contracts surrounding CAL-VERIFY.

## Pinned build

- Lean toolchain: `leanprover/lean4:v4.36.0`
- Mathlib: `v4.36.0`, resolved to the commit recorded in `lake-manifest.json`
- All eight transitive Mathlib dependencies are locked in the same manifest.

Run from this directory:

```sh
lake exe cache get
lake build
```

Do not run `lake update` during a verification build. Dependency changes require a reviewed manifest update.

## Proved results

- **Conditioning:** a supplied positive spectral enclosure implies positivity of the minimum eigenvalue and a conservative condition-number quotient bound.
- **Gershgorin/SPD:** for a real Hermitian matrix, strict row diagonal dominance with positive diagonal entries implies positive definiteness. A separate uniform quadratic-coercivity certificate also implies positive definiteness.
- **Artifact binding:** verification and recertification are tied to an exact artifact fingerprint; an old fingerprint cannot certify a changed artifact.
- **Identity and lifecycle:** abstract contracts for identity, evidence disposition, revision invalidation, structural manifests, and dependency completeness.
- **Dependency closure:** the inductively generated affected set is the least dependency-closed set containing the changed artifacts.
- **Finite worklist:** a fuel-bounded worklist is sound—every discovered vertex belongs to the mathematical closure. Completeness at fuel exhaustion and a proved fuel bound are not yet established.
- **CRT transition:** abstract one-hop transfer invariants, unchanged requirements, reviewer/issuer and authority/reviewer separation, positive bounded slack debit, slack conservation, and single-use certificate/decision identities in an abstract ledger state.

## Proof boundary

These theorems establish implications inside the Lean model under their stated hypotheses. They do **not** establish that:
- the Python or Rust implementations correctly implement these models;
- ordinary IEEE-754 arithmetic computes outward-rounded Gershgorin enclosures;
- SHA-256 or Ed25519 implementations are correct or keys are operationally trusted;
- producer and verifier implementations are operationally independent;
- the abstract single-use ledger transition is durably or atomically implemented by the Rust/sidecar boundary;
- a structural FEM model is physically adequate, code-compliant, or safe.

In particular, the conditioning theorem is conditional on a valid spectral enclosure. The Gershgorin theorem is a real-number theorem and is not a proof of the executable verifier's floating-point enclosure. The worklist theorem currently proves soundness, not completeness or a complexity bound. The CRT ledger theorem models state transitions, not durable ledger closure.

The CI workflow rejects `sorry` and `admit` in CAL-owned Lean source files, downloads the Mathlib cache, and builds the full package using the committed lockfile.
