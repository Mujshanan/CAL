# GATTS-CAP-CAL Interoperability Protocol v1

**Status:** proposed, reviewable contract. This document defines the boundary; it does not claim that a production transport or end-to-end service is implemented.

## Purpose

- **GATTS** orchestrates work: task decomposition, scheduling, budgets, retries, dependency tracking and stopping policy.
- **CAP** constructs and checks formal mathematical proof artifacts.
- **CAL** evaluates whether an evidence package is intact, current, authorized and admissible for a declared certification scope.

## Non-delegable responsibilities

| Operation | Owner |
|---|---|
| Choose next task, allocate resources, schedule retries | GATTS |
| Define formal proposition, construct proof artifact | CAP |
| Check proof term against its proposition | Lean kernel, invoked by CAP |
| Validate evidence identity, integrity, provenance and freshness | CAL |
| Apply certification policy and issue PASS/FAIL/ABSTAIN | CAL |
| Decide what work follows a CAL verdict | GATTS |

## Message flow

1. GATTS sends CAP a versioned ProofRequest.
2. CAP returns PROVED, NOT_ESTABLISHED or UNSUPPORTED.
3. GATTS packages the response, proof artifact reference, formalization identity, checker report and provenance as an EvidenceBundle.
4. CAL evaluates the bundle against a named policy and scope, returning PASS, FAIL or ABSTAIN with reason codes.
5. GATTS records the decision and schedules the next action.

This specifies message semantics only. Transport (in-process, file, HTTP, queue or sidecar) is a separate adapter and must not change these semantics.

## Identity and binding

Every request and evidence bundle binds protocol version; task and claim identifiers; immutable claim version; formalization identifier and revision digest; proof artifact digest and type, when present; Lean/toolchain version and checker report identity; producer and timestamps; and policy identifier/version.

A digest establishes content identity only when the bytes are independently obtained and hashed. A digest string does not authenticate a publisher, prove source correctness, or establish paper-to-formal correspondence. The formal proposition is not reconstructed from arbitrary serialized text: a request identifies a reviewed formalization artifact/revision that CAP resolves in its controlled environment.

## Outcome semantics

CAP outcomes:
- **PROVED:** a proof artifact has been checked against the exact formal proposition under the recorded Lean environment.
- **NOT_ESTABLISHED:** no accepted proof was produced. This is not a counterexample and not a mathematical FAIL.
- **UNSUPPORTED:** CAP cannot process the requested formalization or task.

CAL verdicts:
- **PASS:** all declared evidence and policy requirements passed for the specified scope.
- **FAIL:** an evaluated required condition failed.
- **ABSTAIN:** evidence is missing, stale, malformed, unauthenticated, ambiguous or otherwise insufficient.

A CAP NOT_ESTABLISHED or UNSUPPORTED response normally yields CAL ABSTAIN when proof is required. It must not become CAL FAIL unless a separate declared condition was evaluated and failed.

## Three separate correctness obligations

1. **Formal validity:** Lean checks that the proof term establishes the formal proposition.
2. **Formalization adequacy:** a reviewed correspondence argument establishes that the formal proposition represents the intended mathematical claim and assumptions.
3. **Evidence admissibility:** CAL checks identity, integrity, provenance, freshness, authorization and policy requirements.

Passing one does not imply passing the others. A valid Lean theorem may prove the wrong or incomplete proposition.

## State changes and invalidation

Changes to claim version, formalization revision, assumptions, source data, solver/checker version, proof artifact, policy or relevant execution configuration invalidate affected bindings. CAL decides whether evidence is inherited, requires re-certification, or is withdrawn. GATTS schedules recomputation. CAP does not decide whether external evidence remains fresh.

## Failure and retry ownership

- CAP reports outcome and structured reason; it does not run an unbounded retry loop.
- GATTS decides whether, when and how to retry within its resource budget.
- CAL does not retry proof construction; it reports why an evidence package did not meet policy.
- A timeout, missing artifact or transport error is not a mathematical counterexample.

## Versioning and conformance

Protocol version is independent of package release versions. Unknown major versions are rejected. Additive optional fields may be ignored only when explicitly marked optional. Unknown required fields, ambiguous identifiers and invalid state transitions fail closed. Breaking semantic changes require a new protocol major version and conformance vectors.

Implementations must test version mismatch; stale claim/formalization revisions; artifact digest mismatch; NOT_ESTABLISHED never interpreted as a counterexample; missing required proof maps to ABSTAIN; valid proof for a different proposition is rejected; CAL verdict bound to policy/evidence digests; changed assumptions invalidate evidence; and retries initiated by GATTS only.

## Non-goals of v1

No distributed transport, authentication infrastructure, key management, remote attestation, universal formalization registry, automatic paper-to-Lean equivalence, or universal mathematical decision procedure is implemented. This protocol makes no claim to solve any CMI problem.
