# CAL-ARCH-001 — Component Architecture and Interface Boundaries

**Status:** approved logical architecture; reconciled implementation map (2026-12-16)  
**Applies to:** CAL 0.19.0 extraction candidate and subsequent compatible development  
**Baseline:** CAL `main` after extraction PR #28 and integrations #29–#31  
**Decision:** retain one CAL repository and define independently testable logical components before any broad package reorganization.

## 1. Purpose

This specification establishes ownership boundaries for the CAL component ecosystem. It maps the current mainline and open prototypes to those boundaries, identifies missing capabilities, and defines dependency and compatibility rules. The extraction candidate was reconciled into main by PR #28; the revision-bound engineering evidence contract, Tessera graph assurance adapter, and bounded agent-execution runtime were subsequently integrated by PRs #29–#31.

The seven components are logical architecture boundaries. They do **not** require seven Python distributions, seven repositories, or an immediate directory migration. The current `src/cal/` package remains the implementation baseline until a separate, tested refactor is approved.

## 2. Product and system boundary

CAL is a headless, domain-independent Python verification and execution-assurance library. It supplies reusable mechanisms for contracts, authorization, execution identity and lifecycle, verification orchestration, evidence integrity, provenance, attestation, checkpoints, witnessing, and recovery.

CAL does not become:
- a structural solver or FEM engine;
- a general optimization or mathematical research library;
- a surrogate-model training platform;
- an engineering workflow UI or generic visual orchestrator;
- a substitute for engineering code checks or qualified human approval;
- a security sandbox, WORM store, or proof that the underlying physical model is correct.

Tessera owns engineering workflow orchestration, structural models, solver dispatch, domain code checks, and user-facing review. MovingSpace owns numerical methods, moving-space FEM, sensitivity research, mathematical benchmarks, and formal proofs. External solvers remain responsible for their own numerical computations within their validated scope.

## 3. Approved logical components

### 3.1 CAL-CORE — assurance kernel

**Owns**
- common task, execution, verification, and verdict contracts;
- policy and authorization decisions;
- version and identity binding;
- common lifecycle state transitions;
- assurance orchestration and aggregation interfaces;
- fail-closed behavior for missing or invalid required evidence.

**Current implementation mapping**
- `src/cal/contracts.py`
- `src/cal/engine.py`
- `src/cal/governance.py`
- `src/cal/lifecycle.py`

**Boundary**
- CORE may depend on stable internal contracts and small standard-library utilities.
- CORE must not import Tessera, MovingSpace, OpenSeesPy, FEM libraries, ML frameworks, UI libraries, or provider-specific network clients.
- CORE defines the generic verification protocol; it does not implement every domain verifier.

### 3.2 CAL-EXEC — controlled execution

**Owns**
- execution admission and scoped authorization integration;
- execution identity, lifecycle, and receipts;
- supervised local process invocation;
- staged input/output bundle handling;
- timeout and interruption reporting;
- retry/recovery coordination interfaces.

**Current implementation mapping**
- `src/cal/supervisor.py`
- `src/cal/lifecycle.py`
- relevant execution contracts in `src/cal/contracts.py` and `src/cal/engine.py`

**Boundary**
- Process supervision is not an OS sandbox. Untrusted workloads require separately hardened isolation.
- EXEC records what was requested and executed; it does not certify the numerical or physical correctness of the result.
- Provider/network capabilities remain optional and must not be required to import or use the minimal execution contracts.

### 3.3 CAL-SURROGATE — surrogate admissibility and escalation

**Owns**
- generic contracts for prediction witnesses and allowable quantities;
- eligibility checks for surrogate-produced evidence;
- domain/applicability and uncertainty evidence interfaces;
- escalation/fallback decisions when evidence is missing, invalid, out of domain, or inconclusive;
- binding predictions and witnesses to a step contract and model identity;
- recording surrogate identity, version, validation scope, and evidence provenance.

**Existing prototype material**
- Draft PR #3: `src/cal/quantity_gate.py`, `examples/structural_surrogate_pipeline.py`, and `tests/test_gated_surrogate_pipeline.py`.
- Draft PR #5: FFD hybrid sweep example and tests.

These are prototype PRs, not part of the extraction baseline unless and until merged. PR #3's generic quantity gate is the strongest starting point. Its structural pipeline is an adapter/example, not the generic CAL core.

**Boundary**
- CAL governs whether prediction evidence is admissible; it does not train, tune, or own the surrogate model.
- A producer-supplied witness is not automatically independent or truthful. Its origin, method, binding, and trust assumptions must be verified or explicitly treated as untrusted.
- A surrogate PASS means only that the declared admissibility contract was satisfied. It is not a structural safety or code-compliance decision.
- Structural regime coordinates, FFD geometry policy, structural limits, and GHRS-SCALE domain coefficients remain in domain adapters or the owning engineering application unless separately generalized and justified.

### 3.4 CAL-VERIFY — independent evidence verification

**Owns**
- verifier interfaces and deterministic verification protocol;
- independent checks of submitted evidence and certificate structure;
- verification of model/input/output/provenance bindings;
- explicit obligation outcomes and reason codes;
- verifier identity, version, and independence declarations.

**Current implementation mapping**
- `src/cal/engine.py` supplies the generic `Verifier` abstraction and verification orchestration.
- `src/cal/graph_assurance.py` defines the Tessera graph-run binding/request adapter; it constructs verification requests but does not independently evaluate engineering outputs.
- `src/cal/agent_execution.py` supplies bounded agent policy/execution orchestration; it is not an OS sandbox or authenticated-agent identity provider.
- Existing attestation, ledger, witness, and recovery modules validate integrity and evidence structures, but they do not collectively constitute a universal independent numerical verifier.

**Gap**
- A separately specified, independently testable verifier boundary is still required.
- The initial numerical verifier should be a small, scoped package or adapter with its own tests. It must not be described as independently verifying structural correctness merely because it validates hashes, schemas, or producer-generated certificates.

**Boundary**
- Verification must be distinct from execution and evidence production.
- A producer's own success flag or self-reported residual is not independent verification.
- Domain-specific numerical checks may be implemented by a separately versioned verifier adapter; CAL core must remain solver-independent.

### 3.5 CAL-NP — numerical performance and evaluation policy

**Owns**
- numerical evaluation categories, metrics, tolerance declaration, and report schema;
- residual, equilibrium, reaction balance, reference agreement, convergence, conditioning diagnostics, refinement, and reproducibility evidence classifications;
- distinction between estimates, diagnostics, and mathematically justified certified bounds;
- benchmark result provenance and limitations.

**Current implementation mapping**
- No dedicated CAL-NP module or specification is established in the extraction baseline.
- Numerical benchmarks and solver implementations belong in MovingSpace or the relevant solver project. Draft PR #4 provides small structural screening examples, not a complete CAL-NP implementation.

**Boundary**
- CAL-NP evaluates numerical behavior; it does not own final assurance verdict aggregation.
- Numerical tolerances are declared by a versioned evaluation policy and must not be silently treated as universal constants.
- A small residual, a condition estimate, or benchmark agreement does not by itself prove a certified forward-error bound, physical validity, or code compliance.
- MovingSpace may produce benchmark evidence; CAL defines how such evidence is classified and bound to a policy.

### 3.6 CAL-EVIDENCE — provenance, attestation, and evidence lifecycle

**Owns**
- append/replay/verification of evidence records;
- artifact and runtime attestation;
- content identity and provenance binding;
- checkpointing, signatures, anchoring, witnessing, backup, and recovery;
- evidence closure and verification history.

**Current implementation mapping**
- `src/cal/ledger.py`
- `src/cal/engineering_evidence.py` (revision/run-bound engineering evidence package and verifier-check contract)
- `src/cal/attestation.py`
- `src/cal/runtime.py`
- `src/cal/anchoring.py`
- `src/cal/anchor_service.py`
- `src/cal/multi_anchor.py`
- `src/cal/witnessing.py`
- `src/cal/witness_policy.py`
- `src/cal/policy_store.py`
- `src/cal/provider_policy.py`
- `src/cal/provider_service.py`
- `src/cal/provider_backup.py`

**Boundary**
- Hashes establish content identity, not truth.
- Hash chains are tamper-evident within their threat model, not WORM storage or protection against privileged rewriting.
- Signatures establish integrity/attribution relative to configured trusted keys, not the correctness or independence of a witness.
- External anchors and provider integrations remain optional capabilities.

### 3.7 CAL-CONTRACT — versioned assurance semantics

**Owns**
- versioned schemas for requests, evidence, certificates, obligations, and verdict records;
- registered obligation and reason-code identifiers;
- PASS / FAIL / ABSTAIN aggregation semantics;
- canonical serialization and hash preimage specifications;
- frozen golden vectors and cross-implementation parity requirements.

**Current implementation mapping**
- Generic contracts and verdict types exist in `src/cal/contracts.py`.
- The candidate public API and compatibility policy are documented in `docs/API_REFERENCE_0_1.md` and `docs/architecture/COMPATIBILITY_POLICY_0_1.md`.
- No approved CAN-001 / GV-001 canonical binary protocol or frozen golden-vector suite is part of the extraction baseline.

**Gap**
- CAL-CAN-001 and CAL-GV-001 must be specified and reviewed before implementation is treated as stable.
- The contract must distinguish malformed protocol fixtures (test/CI rejection) from well-formed but untrusted runtime evidence (which normally produces ABSTAIN or a demonstrated FAIL according to the registered obligation).

**Boundary**
- Contract semantics are independent of solver tuning and benchmark outcomes.
- Golden vectors are immutable reviewed fixtures; the test runner must not regenerate expected outcomes from the implementation under test.
- Contract changes require explicit versioning and migration/re-evaluation rules for affected evidence.

## 4. Dependency rules

The intended dependency direction is:

```text
Tessera / external applications
       |       |       |
       v       v       v
 CAL-SURROGATE  CAL-EXEC  domain adapters
       \       |       /
        \      v      /
          CAL-CORE
             |
             v
     CAL-CONTRACT interfaces

CAL-VERIFY and CAL-EVIDENCE implement/consume the versioned contracts.
CAL-NP defines numerical evidence policy and schemas; benchmark execution may live outside CAL.
```

The diagram is conceptual. The enforceable rules are:

1. Domain applications and adapters may depend on released CAL public interfaces.
2. CAL core must not depend on Tessera or MovingSpace.
3. CAL must not import a structural solver, FEM framework, optimization engine, ML framework, or UI framework as a mandatory runtime dependency.
4. MovingSpace may call CAL contracts and verification interfaces; CAL must not import MovingSpace.
5. Tessera may orchestrate CAL and solver adapters; CAL must not import Tessera.
6. CAL-SURROGATE may use CAL-CORE, CAL-CONTRACT, and CAL-EVIDENCE interfaces. The generic gate must not depend on structural example code.
7. CAL-EXEC may emit evidence through CAL-EVIDENCE interfaces; evidence storage must not silently authorize execution.
8. CAL-VERIFY consumes declared inputs and evidence and emits verification results; it must not trust a producer's verdict as proof.
9. CAL-NP defines evidence classifications and policy metadata; it must not determine the final CAL verdict.
10. Optional provider, network, and recovery clients must remain optional imports.

## 5. Verdict and evidence semantics

The common terminal assurance outcomes remain:

- **PASS:** every mandatory obligation is verified as satisfied.
- **FAIL:** at least one mandatory obligation is demonstrably violated.
- **ABSTAIN:** no mandatory violation has been demonstrated, but one or more mandatory obligations remain unverified, unavailable, invalidly evidenced, or inconclusive.

An obligation may be NOT_EVALUATED; this is not itself a terminal verdict. Independent obligations should continue where safe and useful so that a demonstrated mandatory FAIL is not hidden by an earlier ABSTAIN.

Component-specific outcomes (for example a surrogate fallback request or an execution interruption) must be mapped explicitly to the common contract. They must not be silently relabelled PASS.

Evidence dispositions and state invalidation remain governed by ASTT. GHRS-SCALE remains a cross-cutting horizon/slack/escalation policy mechanism, not a duplicated implementation inside each component. Its coefficients and domain interpretations require separate empirical or mathematical justification; experimental parameters must not be represented as theorems.

## 6. Tessera and MovingSpace integration

### Tessera
- Continues to own workflow orchestration, engineering models, solver dispatch, structural code checks, visualization, and human review.
- Calls CAL through declared public interfaces or the existing compatibility adapter.
- Must not import CAL private internals or own the authoritative CAL verdict implementation.
- Its current legacy `cal.external_assurance/1` compatibility surface and dependency pin remain unchanged until a separate migration PR passes its regression and integration tests.

### MovingSpace
- Continues to own FEM and moving-space numerical implementations, sensitivity methods, PEDAT, mathematical proofs, and benchmark execution.
- May provide solver outputs and numerical evaluation evidence to CAL.
- Must not become a dependency of CAL or move its numerical research implementation into the assurance kernel.

## 7. Current implementation inventory and status

| Capability | Baseline status | Target component | Next action |
|---|---|---|---|
| Generic task/verdict/verification contracts | Present | CORE / CONTRACT | Version and stabilize public semantics |
| Authorization and overrides | Present | CORE | Preserve and test API boundary |
| Lifecycle and supervised subprocess | Present | EXEC | Document limits; keep sandbox external |
| Evidence ledger and closure checks | Present | EVIDENCE | Preserve replay and tamper-detection tests |
| Artifact/runtime attestation | Present | EVIDENCE | Keep integrity claims bounded |
| Checkpoints, anchoring, witnesses, recovery | Present | EVIDENCE | Keep optional and independently tested |
| Generic quantity admissibility gate | Draft PR #3 | SURROGATE | Review witness trust, binding, and fail-closed cases |
| Structural surrogate orchestration | Draft PR #3 | Adapter/example | Keep domain-specific; do not place in generic core |
| FFD hybrid sweep | Draft PR #5 | Adapter/example / MovingSpace | Preserve as experimental domain workflow |
| Everyday structural screening | Draft PR #4 | MovingSpace / verifier examples | Do not call it a complete CAL-NP suite |
| Independent numerical verifier | CAL-VERIFY-001 merged; narrow Gershgorin-certified CSR domain | VERIFY | Expand supported domains only through independently specified contracts and proof/validation gates |
| Numerical evaluation policy | Partial evaluation contracts and experiment reports; no complete CAL-NP component | NP | Specify evidence classes and benchmark report requirements |
| Canonical binary encoding and frozen golden vectors | Not established in baseline | CONTRACT | Review CAN-001 and GV-001 before coding |
| ASTT / GHRS-SCALE integration | Partial prototypes; bounded agent runtime now integrated in `agent_execution.py` | Cross-cutting | Keep policy semantics versioned; independently review trusted runner and evidence verification |

Status labels refer to the inspected extraction baseline and identified draft PRs. A draft PR is not treated as merged baseline code.

## 8. Migration and implementation sequence

The sequence below is dependency-aware; it is not permission to perform a broad refactor in one change.

1. **Baseline and compatibility:** preserve the reconciled mainline source, public API inventory, CAL sidecar compatibility, and Tessera's dependency pin.
2. **Architecture mapping:** keep this document as the ownership reference; map each new module and PR to one owner. PRs #28–#31 are integrated; the remaining formal verifier/proof and benchmark prototypes remain separately gated.
3. **Contract foundation:** review CAL-CAN-001 primitive encodings, then implement Python reference encoding and tests; add a second implementation only when the first protocol is stable.
4. **Golden-vector governance:** define CAL-GV-001 fixture schema, expected outcomes, trusted manifest, review procedure, and read-only CI runner.
5. **Surrogate hardening:** review PR #3 as a prototype; separate generic quantity admissibility from structural orchestration; verify witness origin and independent production assumptions.
6. **Verification boundary:** define a narrow CAL-VERIFY interface and one independent reference check; do not claim universal or domain-level correctness.
7. **Numerical policy:** specify CAL-NP evidence classes and benchmark report requirements; execute structural benchmarks in MovingSpace or solver-specific repositories.
8. **Evidence integration:** bind execution, solver, surrogate, verifier, policy, and model identities into evidence records without conflating hashes with proof.
9. **ASTT / GHRS-SCALE integration:** define state transitions, invalidation, anchor reset, escalation, and abstention behavior as explicit versioned contracts.
10. **Consumer integration:** run CAL tests and Tessera compatibility tests on the candidate branch; change Tessera's pin only in a separate reviewed PR.

## 9. Change control and acceptance criteria

A component boundary may change only with:
- a documented reason and affected interfaces;
- an ownership and dependency impact review;
- compatibility impact analysis for Tessera and other consumers;
- tests covering the old and new behavior;
- explicit versioning for changed serialized contracts or verdict semantics.

This architecture document is accepted as implemented only when:
1. every existing source module and prototype has an owner;
2. prohibited dependency directions are checked or reviewed in CI;
3. public and legacy compatibility surfaces remain tested;
4. each component has a declared interface and test boundary;
5. gaps are tracked without describing prototypes as production capabilities.

## 10. Non-claims

This specification does not claim that:
- all seven logical components are implemented;
- PRs #3, #4, or #5 are merged or production-ready;
- CAL independently verifies structural safety or code compliance;
- surrogate witnesses are inherently independent or authenticated;
- GHRS-SCALE experimental coefficients are mathematically established;
- hashes, signatures, or evidence chains prove physical correctness;
- Tessera has migrated from its legacy CAL dependency;
- the extraction candidate is a released or production-certified package.

## 11. Related documents

- `docs/architecture/BOUNDARIES_0_1.md`
- `docs/architecture/COMPATIBILITY_POLICY_0_1.md`
- `docs/API_REFERENCE_0_1.md`
- `docs/SECURITY_MODEL_0_1.md`
- `docs/migration/CAL_COMPATIBILITY_MAP_0_1.md`
- `docs/migration/CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md`
- Draft PR #3: gated surrogate pipeline prototype
- Draft PR #4: everyday structural screening examples
- Draft PR #5: FFD hybrid sweep example

---
**Decision record:** CAL's approved target architecture is seven logical components in one CAL repository. Existing package modules are mapped to these boundaries without an immediate physical reorganization. Tessera and MovingSpace remain consumers/providers around the domain-independent CAL assurance layer.


## 12. Reconciliation note (2026-12-16)

The architecture has been reconciled with current mainline. PR #28 integrated the CAL 0.19.0 extraction without discarding the pre-existing ML-OPT-002 work. PR #29 added revision-bound engineering evidence contracts. PR #30 added the immutable Tessera graph-run assurance adapter. PR #31 added bounded agent-execution policy orchestration and reused the canonical `cal.contracts.Verdict` and hashing functions. These additions do not alter the ownership boundary: Tessera remains the engineering workflow/orchestration layer; MovingSpace remains the numerical-methods and proof-research layer; CAL remains the domain-independent assurance/evidence layer.

CAL-VERIFY-001 is now merged as a narrow Python/Rust sparse linear-system evidence verifier. Its conditional Lean formal package is also merged (PR #37), with a locked Lean 4.36.0 / Mathlib v4.36.0 dependency graph and passing no-sorry/no-admit and build CI. The coercivity/CRT extension (PR #10) and PEDAT bridge (PR #13) remain distinct draft work. The synthetic ML benchmark is merged as an isolated experiment (PR #38), not as a production numerical verifier. None of these draft states should be described as merged or production-certified.


### CAL-VERIFY-001 integration update (2026-12-16)

CAL-VERIFY-001 was integrated by PR #34. It supports only symmetric strictly diagonally dominant CSR matrices under the `gershgorin-spd-v1` sufficient certificate. Its Python and Rust implementations agree on 13 frozen vectors, including adversarial tests for non-conservative spectral bounds and unsigned-64-bit overflow. This is not a general sparse-SPD verifier and does not use directed-rounding interval arithmetic. A committed Cargo.lock and exact Rust toolchain pin remain release gates.


### Formal and experiment integration update (2026-12-16)

PR #37 adds conditional Lean theorems for spectral conditioning, artifact fingerprint binding, dependency completeness/closure, identity, evidence lifecycle, revision invalidation, and structural manifest contracts. Its proof scope is the Lean model and supplied hypotheses; it does not prove the Python/Rust implementation, IEEE-754 enclosure soundness, cryptographic primitives, operational independence, or physical FEM adequacy. CI uses a committed Lake manifest and passes the source-only placeholder scan and full build.

PR #38 adds the CAL-004 synthetic three-member truss benchmark under `experiments/structural_ml_cal_004/`. It is isolated from the runtime package. Its five-seed results are limited to the synthetic response envelope; exact deterministic checks and CAL produced identical numerical classifications, while CAL's added value was evidence/provenance integrity. The benchmark is not structural validation or design approval.
