# AGENTS.md — CAL

## Project identity

CAL (Certified Assurance Layer) is a headless, domain-independent verification and evidence kernel. The authoritative CAL core is the Python package based on the CAL 0.19.0 source snapshot. `CAL-ML-OPT-002/` and `cal-verify/` are separate, bounded subprojects with their own Python/Rust and Python/Rust/Lean implementations; neither is the Rust implementation of the CAL core. `experiments/` contains research harnesses, not runtime dependencies.

Read `README.md` before making changes. Read the relevant architecture, security, compatibility and migration documents before changing trust boundaries, public interfaces, evidence formats or imported source.

## Authoritative implementation and boundaries

- `src/cal/` is the Python implementation of the extracted CAL package.
- `tests/` contains the current regression and compatibility suite.
- `CAL-ML-OPT-002/` is a separately versioned research benchmark; its Rust canonicalization crate is not the CAL core.
- `cal-verify/` is a separate, bounded numerical-evidence verifier; its Rust executable and Lean package are not replacements for `src/cal/`.
- `experiments/` contains research experiments and reference harnesses; they must not become core runtime dependencies.
- `schemas/` and subproject-local schema/vector directories own versioned contracts in their declared scopes.
- `docs/architecture/` defines responsibility allocation and compatibility policy.
- `docs/SECURITY_MODEL_0_1.md` defines current trust assumptions and residual risks.
- `docs/migration/` records extraction provenance, source inventory and ownership/licensing gates.
- Tessera owns structural models, solver dispatch, code checks and engineering acceptance.
- MovingSpace owns numerical research, moving-space mathematics, sensitivity estimators, benchmarks and formal proofs.
- CAL owns generic execution/verification contracts, authorization, lifecycle, evidence, provenance and assurance mechanisms.

Do not move domain-specific engineering logic into CAL core. Do not make CAL depend on Tessera or MovingSpace.

## Non-negotiable assurance rules

1. Execution success is not verification success. A producer's success flag must never be treated as independent verification.
2. Missing, malformed, unavailable or unverifiable evidence must not produce PASS.
3. The current engine returns ABSTAIN when execution fails, no verifier is supplied, or verifier execution raises an exception. Preserve these fail-closed paths.
4. Verifier implementations and external provider responses are trust boundaries. Validate returned types, identities, hashes, signatures and required evidence before accepting them.
5. Hashes, signatures and hash-chained ledgers establish specific integrity/authenticity properties; they do not prove physical correctness, provider independence, WORM immutability or host security.
6. Human engineering approval remains outside CAL wherever professional judgment or legal responsibility is required.

Do not invent a global PASS/FAIL/ABSTAIN precedence rule unless it is specified and implemented by an explicit contract. The current `Verdict` enum defines the three values; the engine delegates successful-run verdict selection to the supplied verifier.

## Frozen and controlled artifacts

- Preserve existing regression tests and their fixtures when changing implementation.
- Do not rewrite expected values merely to make a test pass.
- Treat any future versioned golden-vector corpus as a controlled contract artifact: changes require an explicit rationale, review and versioned update.
- The extracted package does not contain `tests/contract/golden_vectors/`, `specifications/CAL-GV-001.md` or `specifications/CAL-NP-001.md`. Do not create empty placeholders or claim those suites exist.
- Do not alter extraction source snapshots, provenance manifests or ownership/licensing records without updating the corresponding audit trail.
- Keep SBC-01's stated limitation explicit: it evaluates applicability evidence and margin obligations; it does not prove the sensitivity theorem or calculate engineering sensitivities.

## Development commands

Install development dependencies:

```bash
python -m pip install -e ".[dev]"
```

Run the core package suite and static checks:

```bash
make test
make lint
make check
```

For repository-wide Python/Rust conformance (installs the benchmark and experiment test dependencies):

```bash
make check-all
```

The Lean proof package is validated by the `formal-proof` CI job and `.github/workflows/cal-verify-formal.yml`; do not treat Python/Rust checks as proof validation.

Other targets:

- `make test-compat` — legacy external-assurance and Tessera sidecar compatibility tests.
- `make build` — build a wheel.
- `make wheel-test` — build and install the wheel, then run the core test suite.
- `make check-all` — run core, benchmark, numerical-verifier, research-experiment and Rust checks, plus lint and wheel build.

Equivalent direct commands are `python -m pytest`, `ruff check .` and `python -m build --wheel`. CI targets Python 3.11 and 3.12.

Never report a command as passing unless it was actually run and its exit status was successful. If a command cannot be run in the available environment, report that limitation.

## Change workflow for agents

1. Read this file and the relevant README/docs.
2. Inspect the implementation and existing tests before editing.
3. Identify whether the change affects public API, serialized evidence, security assumptions, compatibility or extraction provenance.
4. Make the smallest scoped change; do not reorganize modules or rename public interfaces as incidental cleanup.
5. Add or update tests without weakening existing assertions.
6. Run targeted tests, then the full suite and lint when feasible.
7. Report changed paths, exact commands, results and unresolved risks.

## Do not

- Keep `src/cal/` as the authoritative Python core unless a separately approved architecture decision and migration plan explicitly authorize a replacement; isolated Rust subprojects do not imply a dual-core CAL architecture.
- Do not treat CAL as a structural solver, FEM engine, optimizer, sandbox or substitute for engineering review.
- Do not silently change serialized formats, verdict semantics, authorization scopes or consumer compatibility.
- Do not change Tessera's dependency pin or repository as part of a CAL-only change.
- Do not publish or describe this extraction candidate as a released or production-certified package.
