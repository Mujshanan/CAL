# CAL extraction manifest 0.1

**Status:** inventory and migration plan; no historical implementation copied by this PR.

## Source repositories

- Destination: [Mujshanan/CAL](https://github.com/Mujshanan/CAL)
- Historical development source: [Mujshanan/MovingSpace](https://github.com/Mujshanan/MovingSpace)
- Current consumer: [Mujshanan/Tessera](https://github.com/Mujshanan/Tessera)

## Baselines recorded during the read-only audit

| Item | Source reference | Meaning |
|---|---|---|
| CAL 0.10.0 | MovingSpace commit `466d234358b5191636ee3a7625cbd2ec0891e88b` | Historical package revision used by Tessera |
| CAL 0.19.0 | MovingSpace commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6` | Later implementation baseline; Python 3.11/3.12 CI passed |
| CAL-020 design | MovingSpace commit `cc6a2f8456109fc1d3e294c78b744b8ef5dccf57` | External execution admission design; not an implementation |
| Tessera integration | Tessera `main` at audit time | Uses historical CAL 0.10.0 sidecar interface |

These identifiers are provenance references, not a claim that the destination repository already contains those source trees.

## Candidate CAL-owned material

The MovingSpace CAL development stream includes CAL-specific package modules, tests, documentation, workflows and a sequence of draft pull requests. The source inventory must be enumerated at the selected baseline before migration. Candidate areas identified in the CAL-020 design include:

- contracts and canonical serialization;
- authorization and governance;
- artifact attestation;
- execution engine and verifier protocol;
- append-only evidence ledger and closure validation;
- checkpoint, witness, anchoring and recovery modules;
- external execution admission and sidecar protocol (where implemented).

Do not copy MovingSpace's mathematical research package, PEDAT proofs or numerical benchmarks into CAL.

## Migration method

1. Freeze and record the exact source commit and full source tree inventory.
2. Determine the canonical CAL baseline and reconcile later feature branches in dependency order.
3. Prefer history-preserving extraction where practical. If subtree/history extraction is not feasible through the available GitHub operations, use a documented snapshot import with source file paths, blob hashes, commit IDs and PR provenance.
4. Import CAL-owned tests and workflows with the code they validate.
5. Re-run tests in the destination repository; source CI success is not destination CI evidence.
6. Preserve the historical Tessera 0.10.0 integration through a compatibility adapter or explicitly versioned legacy extra.
7. Only after independent validation should Tessera and MovingSpace update their dependency pins.

## Explicit exclusions

- No deletion, renaming or rewriting of MovingSpace branches or pull requests.
- No changes to Tessera's current CAL pin or integration in this extraction foundation.
- No import of domain-specific structural mechanics or MovingSpace research mathematics.
- Do not infer the historical source's licence from repository visibility or metadata; review every imported component and preserve its applicable notices.
- CAL-owned work in this destination repository is selected for Apache-2.0, as recorded in the root LICENSE and ownership/licensing gate. This selection does not override third-party licences.

## Completion checklist

- [ ] Exact source tree and commit provenance captured.
- [ ] CAL-owned source files and tests classified.
- [ ] CAL 0.10.0 compatibility requirements mapped.
- [ ] CAL 0.19.0 dependency graph and feature status audited.
- [ ] Draft PR history reconciled without losing unique work.
- [x] Owner's contributor statement recorded; Apache-2.0 selected for CAL-owned work.
- [ ] Third-party source and dependency licence review completed.
- [ ] Implementation imported with provenance.
- [ ] Destination CI passes.
- [ ] Tessera compatibility integration passes.
- [ ] Release and migration notes reviewed.
