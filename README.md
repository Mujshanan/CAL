# CAL — Certified Assurance Layer

**A deterministic assurance and evidence kernel for AI-assisted and automated engineering workflows.**

CAL sits between an execution environment and the decision to trust or release its outputs. It defines explicit contracts for admission, authorization, verification, evidence integrity and abstention. It is designed to operate independently of Tessera and to integrate with engineering platforms, agents and controlled execution systems.

CAL is not an engineering solver, an AI-agent framework, or a substitute for professional engineering judgement.

## Core rule

> **Untrusted systems may propose and execute. CAL evaluates declared obligations and evidence. Missing or invalid assurance results in ABSTAIN, not assumed success.**

## Decision semantics

| Outcome | Meaning | Release consequence |
|---|---|---|
| **PASS** | The declared checks and evidence requirements were satisfied for the bound scope. | May proceed to the next explicitly authorized stage. |
| **FAIL** | A declared check was evaluated and did not pass. | Block release for that scope. |
| **ABSTAIN** | The result cannot be trusted or established (for example, missing, stale, malformed or unauthorized evidence). | Block release; require correction or independent review. |

A PASS is scoped to a specific contract, inputs, implementation, policy, verifier and evidence set. It is not a universal claim that an engineering model is physically correct, safe or code-compliant.

## Intended architecture

- **Contracts and schemas** — typed, versioned declarations of inputs, outputs, assumptions and acceptance conditions.
- **Deterministic assurance core** — small, auditable decision logic with explicit fail-closed behavior.
- **Authorization and human control** — operation- and scope-bound permissions, explicit approval boundaries and recorded overrides.
- **Evidence ledger** — append-only, hash-linked records for admission, execution, verification and closure.
- **ASTT state management** — track whether evidence is inherited, re-certified or withdrawn when relevant state changes.
- **GHRS–SCALE assurance gates** — evaluate declared gates, margins and abstention conditions; prevent unsupported promotion.
- **Cryptographic trust governance** — content identity, signed attestations and controlled trust policy, subject to explicit implementation and independent validation.
- **Formal and numerical verification** — Lean 4/Mathlib for selected mathematical contracts; independent numerical references and adversarial tests for executable implementations.

The authoritative CAL runtime on `main` is the Python package under `src/cal/`. Lean 4/Mathlib is used in the separately scoped `cal-verify/formal/` proof package. Rust implementations under `CAL-ML-OPT-002/` and `cal-verify/` are bounded subproject implementations, not a Rust CAL core. No Python-to-Rust core migration is approved; any such change requires a separate architecture decision, compatibility plan and validated migration.

## Repository and integration status

The default branch now contains both the extracted CAL 0.19.0 Python core (merged through PR #28) and the separate CAL-ML-OPT-002 research benchmark (PR #18). The benchmark remains a bounded specification and implementation; it is not the Rust implementation of the CAL core or a production assurance service.

PR #28 integrated the standalone CAL package onto current mainline while preserving the CAL-ML-OPT-002 benchmark, development records and product identity. The merged package includes:

- The headless Python package under `src/cal/`, including execution contracts, authorization, evidence ledger, lifecycle, anchoring, witnessing and supervised runtime components.
- The legacy `cal.external_assurance` interface and regression coverage for existing Tessera compatibility.
- Destination hardening for typed execution/verification records, defensive JSON snapshots, bounded anchor/provider HTTP responses, finite positive timeout validation for anchor/provider clients and provider state storage, and validated authorization-history restoration.
- The SBC-01 typed sensitivity-evidence applicability contract. SBC-01 checks scope, validator attestations, provenance and margin obligations; it does **not** prove a sensitivity theorem or certify an engineering design.
- Package metadata, CI, a development Makefile, API/security/architecture documents and extraction provenance records.

The extraction is now merged into mainline, but it remains an unreleased development baseline. PR-head CI run [#49642830163](https://github.com/Mujshanan/CAL/actions/runs/49642830163) and post-merge main CI run [#49643066831](https://github.com/Mujshanan/CAL/actions/runs/49643066831) passed Python 3.11 and 3.12 tests, wheel build/install, Ruff, SBOM generation/upload and Tessera sidecar compatibility against pinned Tessera main. This is test evidence for the declared suite, not independent proof of security or engineering correctness.

## Ownership and release limitations

The owner has approved Apache-2.0 for CAL-owned destination work. The ownership statement is self-attested, not an independent legal audit. Historical documents, fixtures and generated assets outside the inventoried package snapshot were excluded; full historical source/documentation provenance and third-party content clearance remain incomplete.

The current package metadata retains the historical distribution name `cal-certified-automation-loop` while the repository product identity is Certified Assurance Layer. Resolve this naming mismatch before the first public package release; it is intentionally not changed as part of this extraction reconciliation.

No release, production security certification, secure-host guarantee, WORM storage guarantee, provider independence, remote attestation or distributed consensus is claimed. A successful CI run establishes only that the tested software and declared checks passed in that environment.


## Engineering evidence and agent/graph contracts

The mainline also includes three reconciled CAL integrations:

- [Engineering adapter evidence contract](docs/ENGINEERING-ADAPTER-CONTRACT-001.md) — revision/run-bound artifact identity and independently produced checks.
- [Tessera graph assurance boundary](docs/integrations/TESSERA_GRAPH_ASSURANCE_001.md) — typed graph-run binding over the existing external-assurance protocol; CAL does not execute graph nodes.
- `cal.agent_execution` — bounded role/operation policy, retry and budget accounting, deterministic enclosure verdicts, pre-stamp checks and malformed-record quarantine.

These modules reuse the existing evidence lifecycle. They do not make CAL a solver, authenticate external agents by themselves, prove engineering correctness or replace the EoR. A `CERTIFIED` agent-runtime artifact status means only that the configured computational gate passed; professional approval remains separate. The first end-to-end target remains the three-member truss vertical slice with independent direct-stiffness verification.

## Repository map and validation

The repository is one source-control home for independently scoped components, not one blended runtime:

| Path | Responsibility | Validation |
|---|---|---|
| `src/cal/`, `tests/` | Authoritative Python assurance core and compatibility suite | `make check` |
| `CAL-ML-OPT-002/` | Versioned adversarial certificate-lifecycle research benchmark | `make test-benchmark` and `make test-rust` |
| `cal-verify/` | Bounded sparse-solve evidence verifier, frozen vectors and formal contracts | `make test-verifier`; Lean proof CI |
| `experiments/` | Research-only reference and surrogate experiments | `make test-experiments` |
| `docs/`, `development/` | Architecture, security, provenance, compatibility and roadmap records | Documentation review |

Run `make check-all` for the repository-wide Python/Rust test suite, frozen-vector parity, research experiment tests, lint and core wheel build. It installs the benchmark and experiment dependencies. The pinned Lean proof package is validated separately by the `formal-proof` CI job. Dedicated subproject workflows remain in place for focused diagnostics.

## Development

Requires Python 3.11 or later.

On the current mainline, install the package and development dependencies:

```bash
python -m pip install -e ".[dev]"
```

| Command | Purpose |
|---|---|
| `make test` | Run the complete pytest suite |
| `make test-compat` | Run legacy external-assurance and Tessera sidecar tests |
| `make lint` | Run Ruff |
| `make build` | Build the wheel |
| `make wheel-test` | Build/install the wheel and run the suite |
| `make check` | Run core tests, lint and wheel build |
| `make check-all` | Run core and subproject Python/Rust checks, frozen-vector parity, experiment tests, lint and core wheel build |

CI targets Python 3.11 and 3.12, builds and installs a wheel, runs tests and Ruff, generates runtime SBOM artifacts, and runs the read-only Tessera sidecar integration test against a pinned Tessera revision.

## Architecture and development records

- [Candidate public API inventory](docs/API_REFERENCE_0_1.md)
- [Security model and trust boundaries](docs/SECURITY_MODEL_0_1.md)
- [Architecture and ownership boundaries](docs/architecture/BOUNDARIES_0_1.md)
- [Compatibility policy](docs/architecture/COMPATIBILITY_POLICY_0_1.md)
- [SBC-01 sensitivity evidence contract](docs/SBC-01_SENSITIVITY_EVIDENCE_CONTRACT.md)
- [CAL-ML-OPT-002 benchmark](CAL-ML-OPT-002/README.md)
- [Extraction provenance](docs/migration/EXTRACTION_PROVENANCE_0_19_0.md)
- [Ownership and licensing gate](docs/migration/OWNERSHIP_AND_LICENSING_GATE.md)
- [PR reconciliation register](development/reconciliation.md)
- [2027–2028 development roadmap](development/roadmap-2027-2028.md)

## Non-goals

CAL does not replace specialist engineering solvers, independently validate every physical assumption, turn AI-generated outputs into trusted results merely because an agent completed a workflow, or replace the engineer's responsibility for model review, code interpretation and final approval.


## Agent execution contract v1

The `cal.agent_execution` module adds a bounded runtime policy layer to the
existing CAL 0.19.0 kernel. It enforces:
- explicit agent role/operation allow-lists;
- immutable run, template, preset, threshold, and budget configuration;
- split/probe/local resource accounting;
- at most one retry for transient I/O, runner timeout, or malformed proposer output;
- no retry for deterministic engineering errors or terminal FAIL/ABSTAIN;
- finite-value validation and deterministic worst-case enclosure checks;
- ABSTAIN > FAIL > PASS aggregation;
- pre-stamp invariants, canonical SHA-256 manifest binding, and a separate quarantine record for malformed inputs;
- ABSTAIN/FAIL retraining isolation; and
- separate computational artifact status and EoR professional approval.

### Artifact-status precedence

The source contract's statements that every SHADOW row is `SHADOW_ONLY` and
every ABSTAIN/FAIL row is `DRAFT_UNVERIFIED` conflict for a single status field.
The runtime gives the mode-specific rule precedence:
- `shadow`: every artifact is `SHADOW_ONLY`; verdict and reason codes still route to triage.
- `certified_pilot`: ABSTAIN/FAIL are `DRAFT_UNVERIFIED`; only an approved-template
  PASS with a well-formed evidence digest may become `CERTIFIED`.

`CERTIFIED` means computational compliance with the pinned gate and recorded evidence.
It is not EoR approval, site approval, or permission to issue controlled documents.
The professional approval state remains independently `PENDING`, `APPROVED`, or
`REJECTED`.

The runtime binds canonical payloads with SHA-256. It does not authenticate agent
identities, independently prove solver correctness, validate the engineering adequacy
of enclosure bounds, or replace the EoR. Those responsibilities remain with host
identity services, independent verifiers, GHRS–SCALE's validated mathematical
contracts, and the EoR.


## GATTS and CAP interoperability

The proposed [GATTS-CAP-CAL Protocol v1](docs/integrations/GATTS_CAP_CAL_PROTOCOL_V1.md) defines the responsibility split, message flow and outcome semantics. Its [JSON Schema envelopes](docs/integrations/gatts-cap-cal-v1.schema.json) are draft contracts, not yet an implemented transport.
