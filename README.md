# CAL — Certified Automation Loop

**Project:** open-source, headless Python verification and execution-assurance library  
**Status:** extraction development; not yet released  
**Package version:** 0.19.0 extraction candidate  
**License:** Apache-2.0

CAL is a domain-independent verification and execution-assurance library. It gives Python applications a consistent way to define requirements, authorize operations, identify executions, evaluate verification evidence, record provenance, and produce explicit outcomes.

CAL is designed to run without a graphical interface. It does not require Rhino, Grasshopper, a desktop application, a cloud service, or a particular engineering solver. Its core is a normal Python package.

## What CAL is — and is not

- **Is:** a reusable verification kernel for Python applications and automated workflows.
- **Is:** independent of the system that performs the underlying computation.
- **Is:** responsible for assurance contracts, verification protocol, evidence integrity, provenance, and execution records.
- **Is not:** a structural solver, FEM engine, optimization package, or engineering design application.
- **Is not:** a graphical workflow builder or a replacement for professional engineering judgment.
- **Does not claim:** that internally consistent evidence proves that the underlying model or result is physically correct.

## Intended integrations

- **Tessera** owns structural engineering workflows, structural models, solver dispatch, code checks, and engineering acceptance.
- **MovingSpace** owns numerical research, moving approximation spaces, PEDAT, sensitivity estimators, mathematical benchmarks, and formal proofs.
- **CAL** provides the shared, domain-independent verification and evidence layer.

Other Python applications should be able to use CAL without depending on Tessera or MovingSpace. Solver-specific and domain-specific integrations belong in adapters or separate packages, not in the CAL core.

## Current state

The standalone repository contains the selected CAL 0.19.0 source snapshot, the CAL 0.10.0 external-assurance compatibility module, the inventoried CAL test modules, and destination-specific packaging and CI.

- The 0.19.0 implementation source is imported from MovingSpace commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6`.
- The compatibility module is imported from MovingSpace commit `466d234358b5191636ee3a7625cbd2ec0891e88b`.
- File-level source and destination blob identities are recorded in [the extraction provenance](docs/migration/EXTRACTION_PROVENANCE_0_19_0.md).
- The selected source inventory and dependency review are recorded in [the source and dependency audit](docs/migration/CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md).
- Current PR-head CI run [#74](https://github.com/Mujshanan/CAL/actions/runs/48325416910) passed on Python 3.11 and 3.12, including wheel build/install, tests, Ruff, and the read-only Tessera sidecar integration job. This run includes the restored CAL 0.10.0 regression suite and validated authorization-history restoration. A subsequent CI change adds CycloneDX runtime SBOM artifacts for both Python versions; that new step awaits its first successful run.
- The 17 inventoried CAL 0.19.0 test modules and the original CAL 0.10.0 sidecar regression suite are included, alongside destination compatibility and authorization-restoration tests. This is not a claim that every test or development artifact from every historical branch has been migrated.
- Tessera's dependency pin has not been changed. Its integration is tested against the CAL PR branch only.
- This branch is an extraction candidate, not a published release or production certification.

## Repository map

- `src/cal/` — Python package.
- `tests/` — CAL-owned tests and compatibility regression tests.
- `docs/architecture/` — architecture and ownership decisions.
- `docs/migration/` — source inventory, provenance, and migration gates.
- `.github/workflows/` — continuous integration.

## Design principles

1. Keep the core headless, Python-first, solver-independent, and dependency-light.
2. Keep domain-specific correctness checks in the owning application or verifier adapter.
3. Separate execution from verification; a producer's success flag is not independent verification.
4. Fail closed: missing, malformed, or insufficient evidence must never produce PASS.
5. Bind decisions to explicit requirements, versions, identities, and content-addressed evidence.
6. Preserve human authority for consequential engineering and operational approval.
7. Make trust limitations explicit: hashes and hash chains are tamper-evident mechanisms, not proof of correctness, WORM storage, or protection against privileged rewriting.
8. Keep optional network, remote-witness, and recovery capabilities separate.

## Candidate-bound evidence (experimental)

The current development branch adds two domain-independent primitives:

- `CandidateManifest` hashes a caller-declared set of source, data, configuration, environment, verifier, policy, and output components into a stable candidate identity.
- `EvidenceValidityEvaluator` compares a prior evidence reference with a new candidate and returns `VALID`, `STALE`, or `UNKNOWN`. Incomplete dependency closure, mismatched scope, or missing identity information fails closed.

Candidate inventories can optionally use the experimental AST-based Python dependency scanner described below. The host must still define and attest the bounded assurance scope before setting `dependency_closure_complete=True`. A hash proves byte identity, not authenticity, semantic correctness, or runtime dependency completeness. This API is experimental and is being exercised through the DVC integration benchmark; it is not yet a stable release contract.

## Development

Python 3.11+.

Install the development package and run the tests:

```bash
python -m pip install -e ".[dev]"
python -m pytest
ruff check src/cal tests
```

The CI matrix also builds a wheel, installs that wheel, and tests the installed distribution on Python 3.11 and 3.12. Passing CI is not a claim of production readiness or independent correctness certification.

## Governance and architecture

- [Candidate public API inventory](docs/API_REFERENCE_0_1.md)
- [Security model and threat boundaries](docs/SECURITY_MODEL_0_1.md)
- [Architecture and ownership](docs/architecture/BOUNDARIES_0_1.md)
- [Compatibility policy](docs/architecture/COMPATIBILITY_POLICY_0_1.md)
- [Extraction and provenance manifest](docs/migration/EXTRACTION_MANIFEST_0_1.md)
- [Source inventory](docs/migration/CAL_SOURCE_INVENTORY_0_2.md)
- [Source and dependency audit](docs/migration/CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md)
- [Branch lineage audit](docs/migration/CAL_BRANCH_LINEAGE_AUDIT_0_1.md)
- [Ownership and licensing gate](docs/migration/OWNERSHIP_AND_LICENSING_GATE.md)
- [Apache License 2.0](LICENSE)

## Historical implementation import

The imported source is a snapshot, not a history-preserving subtree migration. The historical test inventory has been imported selectively; the complete history and all historical design documents have not been migrated. See the provenance and ownership gates before considering a release.

## Static Python dependency discovery (experimental)

The experimental `cal.dependency_scan` module walks local Python imports from explicitly named entrypoints using the Python AST. It follows local modules transitively, includes package initializers, and can search explicit project-relative import roots. It classifies imports as local, Python standard-library, caller-allowlisted third-party, or unresolved; ambiguous local modules, unknown imports, wildcard imports, non-literal dynamic imports, syntax errors, and symlink escapes fail closed. `compare_dvc_dependencies` compares discovered local source files with DVC stage dependencies. The DVC experiment demonstrates both sides: an omitted imported helper is detected by CAL even when DVC reuses its cached output, while a declared helper is detected by DVC and CAL. The third-party allowlist is an assertion supplied by the caller, not proof that a package is installed. This remains a scoped static graph—not a complete runtime dependency proof. It does not discover data-file access, environment variables, native extensions, import hooks, computed file paths, network services, or dependencies loaded outside selected entrypoints. A clean scan must therefore be combined with a caller-defined bounded scope and other inventory controls before any candidate can be called complete.


## Escalation events and human approval (experimental)

The experimental `cal.escalation` module validates domain-agnostic escalation records, rejects malformed or unknown fields, prevents an existing escalation event from being silently weakened, and appends events to the CAL evidence ledger. Human approval is recorded as a separate ledger event and must match the exact candidate-manifest, evidence, and policy-manifest digests reviewed.

Structural rules such as FFD admissibility, drift thresholds, reset frequency, and solver budgets are intentionally not implemented in CAL. A host policy (for example, Tessera's structural workflow) evaluates those rules and submits a normalized event to CAL.

The event contract is defined in [the escalation JSON Schema](schemas/escalation-event.schema.json) and [the contract specification](docs/escalation-event-contract.md). The proposed structural example is [ESC-001](examples/engineering-escalation-001/ESC-001-policy.md).

Example API:

```python
from cal import (
    EscalationEvent,
    EvidenceLedger,
    append_escalation_event,
    HumanApproval,
    append_human_approval,
    validate_escalation_recovery,
)

ledger = EvidenceLedger("cal-evidence.sqlite")
# event_payload is produced by the host's versioned domain policy.
event = EscalationEvent(event_payload)
append_escalation_event(ledger, event)

approval = HumanApproval(
    escalation_event_id=event.event_id,
    candidate_manifest_sha256=candidate_hash,
    evidence_sha256=evidence_hash,
    policy_manifest_sha256=policy_hash,
    decision="ACCEPT",
    reviewer="reviewer-identity",
    timestamp="2026-12-10T12:00:00Z",
)
append_human_approval(
    ledger,
    run_id=event.run_id,
    approval=approval,
    candidate_manifest_sha256=candidate_hash,
    evidence_sha256=evidence_hash,
    policy_manifest_sha256=policy_hash,
)
```

A recovery event must reference the event it supersedes. CAL requires the prior event and an event-bound engineer approval to be recorded before accepting a recovery event. A hard-stop recovery requires `AUTHORIZE_RERUN`; it never edits or erases the original disposition.

This is an experimental contract, not a complete identity, authorization, digital-signature, or professional-licensure system. The caller must authenticate reviewers and authorize approval actions. The SQLite ledger is tamper-evident under its documented threat model, not WORM storage. Per-run event sequencing assumes a single writer; concurrent workflow hosts must serialize event creation.
