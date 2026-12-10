# CAL Source Inventory and Extraction Gate 0.2

**Status:** audited; implementation transfer is gated pending ownership, contributor-attribution, and licence confirmation.

## Audited source baselines

The source material currently lives in the MovingSpace repository. The two relevant snapshots are:

- **Compatibility baseline:** `Mujshanan/MovingSpace@466d234358b5191636ee3a7625cbd2ec0891e88b` (CAL 0.10.0).
- **Feature-complete candidate baseline:** `Mujshanan/MovingSpace@87e64cb7e8f894528a3edb905e3d922a93c4bec6` (CAL 0.19.0).

These are source snapshots, not releases from the standalone CAL repository. The destination repository's initial package scaffold is not a substitute for either implementation.

## Confirmed compatibility boundary

The 0.10.0 package exports `ExternalAssuranceService` and `serve_stdio` from `cal.external_assurance`. The module defines protocol `cal.external-assurance/1` and has a dedicated test module, `tests/test_cal_external_assurance.py`.

The 0.19.0 package adds provider anchoring, multi-provider witnessing/recovery, provider policy, policy persistence, and anti-rollback backup functionality. Its `src/cal/__init__.py` does **not** export `ExternalAssuranceService`, and its source tree does not contain `src/cal/external_assurance.py` or `tests/test_cal_external_assurance.py`.

**Decision:** do not point Tessera at a 0.19-only package until a separately tested compatibility package/module is restored. Keep the existing Tessera 0.10.0 dependency unchanged during extraction.

## Source inventory

### 0.10.0 compatibility snapshot

- Package modules: `__init__.py`, `attestation.py`, `contracts.py`, `engine.py`, `external_assurance.py`, `governance.py`, `ledger.py`, `lifecycle.py`, `runtime.py`, `supervisor.py`.
- CAL tests: core, execution evidence, external assurance, governance, governance ledger, ledger, lifecycle, supervised engine, supervisor.
- CAL design notes: CAL-001 through CAL-010.
- Python requirement: >=3.11; no runtime dependencies declared in this snapshot.

### 0.19.0 candidate snapshot

- Package modules: `__init__.py`, `anchor_service.py`, `anchoring.py`, `attestation.py`, `contracts.py`, `engine.py`, `governance.py`, `ledger.py`, `lifecycle.py`, `multi_anchor.py`, `policy_store.py`, `provider_backup.py`, `provider_policy.py`, `provider_service.py`, `runtime.py`, `supervisor.py`, `witness_policy.py`, `witnessing.py`.
- CAL tests: anchor service, anchoring, core, execution evidence, governance, governance ledger, ledger, lifecycle, multi-anchor, policy store, provider backup, provider policy, provider service, supervised engine, supervisor, witness policy, witnessing.
- CAL design notes: CAL-001 through CAL-019.
- Python requirement: >=3.11; runtime dependency `cryptography>=42`.

The 0.19.0 package reuses several core modules byte-for-byte from the 0.10.0 snapshot (including attestation, contracts, ledger, lifecycle, runtime, and supervisor), while changing the package exports and governance/engine implementation. A clean extraction must preserve the exact selected source snapshot rather than combine files by filename alone.

## Files deliberately excluded

MovingSpace's mathematical research, formal Lean project, PEDAT work, structural mechanics, and non-CAL benchmarks remain owned by MovingSpace. They are not part of the CAL package extraction. Tessera-specific structural adapters and code-check logic remain in Tessera.

## Packaging and provenance observations

Both historical `pyproject.toml` files identify the package as `cal-certified-automation-loop`, use a pending/proprietary licence placeholder, and name the authors as `MovingSpace contributors`. The later snapshot adds `cryptography>=42`.

No licence is inferred by this inventory. The placeholder is not an open-source licence and is not sufficient authorization to redistribute the historical source under a new standalone package. Contributor attribution and the rights to transfer the implementation must be confirmed before copying source or tests into this public repository.

## Extraction sequence after the rights gate

1. Confirm the authorized copyright holder(s), contributor permissions, and selected licence.
2. Select 0.19.0 as the candidate current implementation only after reconciling its open feature branches and PRs; preserve 0.10.0 as a compatibility baseline.
3. Import the selected package modules, tests, relevant CAL design documents, and CI as a provenance-recorded snapshot. Record original paths, source commit, and blob SHA for every imported file.
4. Restore `cal.external_assurance` as a compatibility module from the 0.10.0 source, with explicit tests and a documented deprecation policy only if Tessera integration confirms it.
5. Re-run the complete test suite and lint in the standalone CAL repository; historical source CI is not destination validation.
6. Add a Tessera integration test against the standalone package before changing any Tessera dependency pin.
7. Only after review and successful CI should the draft extraction PR be considered for readiness. Do not merge it automatically.

## Current safety state

- No historical implementation source has been copied into CAL.
- No MovingSpace branch or PR has been modified, closed, or deleted.
- No Tessera source or dependency pin has been changed.
- No licence has been selected.
