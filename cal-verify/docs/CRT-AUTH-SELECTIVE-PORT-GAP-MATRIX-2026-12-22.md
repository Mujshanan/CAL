# Selective CAL CRT and authorization port gap matrix

**Date:** 2026-12-22  
**Baseline:** CAL current main `13bc959638c9bef7735c9d12da9accca204af5e2`  
**Audit PR:** [#54](https://github.com/Mujshanan/CAL/pull/54)  
**Purpose:** identify what historical PRs #10, #44 and #52 contribute beyond current main, and define safe reconciliation boundaries. This is an audit/design note, not authorization to port runtime code.

## Evidence baseline

On latest PR #54 head `693221bab94cac4f902a42f3c2e9d56e00a52ecc`:
- [Verifier CI run 51164554110](https://github.com/Mujshanan/CAL/actions/runs/51164554110) passed Python tests, Rust tests, release build and existing frozen-vector parity.
- [Formal CI run 51164554274](https://github.com/Mujshanan/CAL/actions/runs/51164554274) passed pinned Lean toolchain setup, Mathlib cache, admitted-proof scan and `lake build`.
- [Generic CI run 51164554108](https://github.com/Mujshanan/CAL/actions/runs/51164554108) passed Python 3.11, Python 3.12 and Tessera sidecar compatibility.
- These runs validate existing current-main code only. The audit PR changes documentation, not runtime implementation.

## P2 — CRT formal and cross-language conformance

| Historical #10 path | Current-main observation | Reconciliation action |
|---|---|---|
| `cal-verify/formal/CalVerifyFormal.lean` | Exists, imports Conditioning, Identity, DependencyGraph, DependencyCompleteness, StructuralManifest, RevisionInvalidation, EvidenceLifecycle and ArtifactBoundEvidence; no CRT imports. | Preserve current import root; add only reviewed imports after theorem review. |
| `cal-verify/formal/CalVerifyFormal/CRT.lean` | Not present in current-main import set/tree. | Review definitions, assumptions and theorem statements; port selectively. |
| `.../GershgorinSPD.lean` | Not present in current-main import set/tree. | Reconcile against current verifier's bounded Gershgorin certificate contract; do not claim floating-point enclosure soundness from real-number theorems. |
| `.../DependencyClosure.lean` and `DependencyClosure/Worklist.lean` | Not present in current-main import set/tree. | Review closure termination/completeness assumptions and align with current dependency graph and manifest semantics. |
| `cal-verify/rust/src/crt.rs` | Not present in current Rust verifier source. | Port only after defining canonical cross-language CRT schema and bounded parser behavior. |
| `cal-verify/tests/test_crt_vectors.py`, `crt-valid.json`, `crt-forged-authority.json` | No CRT-specific equivalents in current verifier vector set. | Add shared frozen positive/negative vectors consumed by both Python and Rust; include malformed, stale, forged and overflow cases. |
| `.github/workflows/cal-crt-parity.yml` | Current verifier workflow covers existing verifier vectors, not CRT-specific fixtures. | Add CRT parity as a separate job or workflow without weakening current path filters or pinned Lean policy. |

**P2 acceptance:** reviewed theorem assumptions; no admitted proofs; no unreviewed weakening of current schemas; Python/Rust parity on shared CRT vectors; and explicit separation of mathematical results from floating-point, hashing, parser and host-runtime obligations.

## P3 — lifecycle, ledger adapter and sandbox (#44)

| Historical #44 area | Current-main overlap | Reconciliation action |
|---|---|---|
| Python CRT state and transfer | No `cal-verify/python/crt_state.py` or `crt_transfer.py`. | Add as a bounded verifier-domain module only after state machine and transition invariants are reviewed. |
| Rust CRT state/conformance | No `crt_state.rs` or `crt_conformance.rs`. | Mirror canonical semantics and prove parity with Python fixtures. |
| `src/cal/crt_adapter.py`, `crt_sandbox.py` | Current main already has governance, ledger, engine and external-assurance APIs. | Adapt to current interfaces; do not replace whole modules from the historical branch. |
| `src/cal/ledger.py` | Current main has SQLite-backed append-only evidence ledger with explicit limitations. | Review schema compatibility, replay/idempotency, tamper evidence and migration; preserve existing event semantics. |
| Podman fixture and sandbox tests | Historical PR adds dedicated container fixture/tests. | Review rootless execution, network/filesystem restrictions, resource limits, image provenance, cleanup and host boundary. Container tests alone do not establish production hardening. |

**P3 acceptance:** state-transition and replay tests, crash/restart recovery, tamper and stale-transfer rejection, ledger migration/compatibility, and independent sandbox threat-model review.

## P4 — signed authorization (#52)

Historical #52 modifies `governance.py`, `ledger.py`, `engine.py` and `external_assurance.py`, all of which already exist on current main and have current-main contracts. It also adds signed-authorization and restore/execution-evidence tests.

Required approach:
1. Compare each historical change against the current-main API and port minimal changes, not whole-file replacements.
2. Bind signed authorization to canonical task, input, manifest, revision, run, action and scope.
3. Specify trust-anchor provisioning/distribution, key custody, rotation, revocation, compromise response and verifier identity.
4. Reject replay, substitution, stale authorization, scope expansion and ambiguous signer identity.
5. Test restart/restore and recovery paths, including unavailable trust material and partial ledger writes.
6. Preserve fail-closed behavior; no local fallback may emit PASS.

**P4 acceptance:** independently reviewed protocol and threat model, deterministic signature test vectors, negative replay/substitution/revocation tests, restart/recovery tests, and deployment obligations explicitly documented.

## Release blockers that remain

- P1: exact Rust toolchain pin and committed Cargo.lock are absent; independent numerical-contract review remains open.
- P2: historical CRT formal modules and CRT-specific Python/Rust parity have not been ported.
- P3/P4: lifecycle, sandbox and signed authorization require selective adaptation and review.
- Licensing/reuse permission must be resolved before source redistribution.
- CAL release provenance and immutable version/schema pins must precede Tessera/Actus adoption.

## Non-claims

Passing current-main verifier and Lean CI does not prove arbitrary FEM correctness, general SPD, floating-point enclosure soundness, solver convergence, engineering-model validity, cryptographic key custody, durable WORM storage, or production sandbox security. No production assurance or structural approval is implied.


## Additional formal and executable review observations

- The historical #10 Lean `TransferEligible` predicate states that cryptographic checks have already occurred outside Lean. It does not prove that the executable parser, hash construction or signature verifier enforces those assumptions. Preserve this boundary in claims and interfaces.
- The historical #10 dependency worklist theorem proves soundness of discovered nodes for any fuel value. Its own module documentation leaves exactness at exhaustion and a finite fuel bound as separate obligations. Do not treat the worklist as a fully proved least-closure implementation yet.
- The historical Gershgorin/SPD module documents a remaining quantitative bridge: deriving a uniform coercivity margin from row-wise diagonal-dominance margins. The current audit must not claim that stronger result until it is proved and built.
- Historical #44's pure CRT state transition explicitly leaves persistence to its caller. Atomic append-once semantics, crash recovery and ledger refinement therefore require separate tests and proof/review.
- Historical #52's signed authorization uses host-supplied trusted public-key mappings. This does not itself provide trust-anchor distribution, key custody, rotation, revocation or compromise recovery.

These observations are review gates, not findings that the historical code is defective. They prevent overclaiming and guide the selective port.
