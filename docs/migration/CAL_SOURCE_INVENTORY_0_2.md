# CAL Source Inventory and Extraction Gate 0.2

**Status:** source inventory and selected implementation imported into the standalone CAL draft PR; release and full provenance review remain gated.

## Audited source baselines

The historical source material lives in MovingSpace:

- **Compatibility baseline:** `Mujshanan/MovingSpace@466d234358b5191636ee3a7625cbd2ec0891e88b` (CAL 0.10.0).
- **Selected implementation baseline:** `Mujshanan/MovingSpace@87e64cb7e8f894528a3edb905e3d922a93c4bec6` (CAL 0.19.0).

These are source snapshots, not releases from the standalone CAL repository.

## Compatibility boundary

The 0.10.0 package contains `cal.external_assurance`, which implements protocol `cal.external-assurance/1` and is used by Tessera. The 0.19.0 source snapshot does not contain that module.

The standalone CAL extraction branch retains the 0.10.0 module as a separate compatibility surface and imports its original regression suite. It also adds a defensive, read-only `AuthorizationService.grants` property and a validated public `restore_events` method so the adapter no longer mutates the private `_events` list. The branch contains direct protocol and authorization-restoration regression tests, plus a read-only cross-repository CI job that runs the current Tessera CAL integration tests against the CAL PR head.

**Consumer protection:** Tessera's dependency pin and source remain unchanged. Passing the compatibility tests does not authorize a dependency migration; that requires a separate reviewed Tessera change.

## Source inventory

### 0.10.0 compatibility snapshot

- Package modules: `__init__.py`, `attestation.py`, `contracts.py`, `engine.py`, `external_assurance.py`, `governance.py`, `ledger.py`, `lifecycle.py`, `runtime.py`, `supervisor.py`.
- CAL tests: core, execution evidence, external assurance, governance, governance ledger, ledger, lifecycle, supervised engine, supervisor.

### 0.19.0 selected snapshot

- Package modules: 18 CAL-owned Python files under `src/cal/`.
- CAL tests: 17 inventoried CAL-specific test modules.
- Additional tests: original CAL 0.10.0 `test_cal_external_assurance.py` suite, destination Tessera sidecar protocol regression, and authorization-history restoration tests.
- Runtime dependency: `cryptography>=42`; Python requirement: >=3.11.

The exact source commit, tree SHA, package blob identities, and destination blob comparisons are recorded in `CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md` and `EXTRACTION_PROVENANCE_0_19_0.md`.

## Files deliberately excluded

MovingSpace's mathematical research, formal Lean project, PEDAT work, structural mechanics, and non-CAL benchmarks remain owned by MovingSpace. They are not part of the CAL package extraction. Tessera-specific structural adapters and code-check logic remain in Tessera.

The 19 historical CAL design documents, fixtures, generated assets, and diagrams have not been individually reviewed for third-party material or attribution and are excluded from this extraction.

## Packaging and provenance observations

The historical source package metadata used a pending/proprietary licence placeholder. The destination independently declares Apache-2.0 for CAL-owned work, as approved by the repository owner. This selection does not relicense third-party materials.

The initial static import review identified one runtime dependency and no vendored third-party Python package. It is not an exhaustive legal or provenance audit. See the ownership/licensing gate for remaining limitations.

## Current validation

The preceding implementation head passed wheel build/install, tests and Ruff on Python 3.11 and 3.12, plus the direct protocol regression and current Tessera CAL structural integration tests. The original 0.10.0 sidecar regression suite and validated authorization-restoration API were added afterward. A fresh CI run on the updated branch head is required before closing validation.

These checks validate only the tested branch state, not production readiness, domain correctness, or a Tessera dependency migration.

## Current safety state

- The selected 0.19.0 package and inventoried historical tests are present in the CAL draft PR.
- The 0.10.0 external-assurance module is retained separately and tested.
- No MovingSpace branch or PR has been modified, closed, or deleted.
- No Tessera source or dependency pin has been changed.
- Apache-2.0 is selected for CAL-owned destination work; full historical provenance and legal review remain open.
- The CAL extraction PR remains draft and unmerged.
