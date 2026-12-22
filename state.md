# CAL — Project State

**As of:** 2026-12-22  
**Status:** Independent assurance repository; integration contract and implementation status require a fresh exact-head audit before release claims.

## Mission
CAL is the independent, deterministic assurance and evidence boundary. It is not a solver, agent framework, or engineering orchestrator.

## Decision semantics
- **PASS:** declared obligations and evidence pass for the bound scope.
- **FAIL:** a valid evaluated obligation fails.
- **ABSTAIN:** evidence is missing, stale, malformed, unauthorized, incompatible, or outside verified scope.
- Release precedence is fail-closed: ABSTAIN must never be promoted to PASS.

## Established architecture
Contracts/schemas; deterministic assurance core; authorization and human control; append-only evidence ledger; ASTT lifecycle state; cryptographic identity and attestations; formal and numerical verification.

## Current evidence boundary
Repository identity and README were inspected on 2026-12-22. This file does not assert a current CI pass, release tag, or completed integration without an exact-head workflow audit. CAL integration into Actus remains an acceptance milestone, not a demonstrated end-to-end result.

## Immediate blockers
1. Pin and publish versioned consumer-facing schemas/protocols.
2. Audit revision-transfer and dependency-closure exceptions.
3. Demonstrate stale-evidence rejection and lifecycle transitions.
4. Run adversarial and cross-implementation conformance tests.
5. Demonstrate reproducible Actus admission and verification.

## Update rule
Record commit SHA, workflow run, test command, evidence artifact and scope for every status promotion. Never infer PASS from a green producer workflow alone.