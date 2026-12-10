# Escalation Event Contract

Status: experimental contract, version 1.0.

## Purpose and boundary

The escalation event is a domain-agnostic CAL record describing why an automated workflow changed its permitted execution state. Structural engineering rules, thresholds, equations, and professional decisions remain in the domain policy and host workflow (for example, Tessera). CAL validates and records the event; it does not determine whether a structure is safe.

Schema: `schemas/escalation-event.schema.json`.

## Separate decision dimensions

Do not collapse computational disposition and workflow severity into one status.

- Disposition: `PASS`, `FAIL`, `ABSTAIN`, or `GHRS_RESET`.
- Severity: `INFO`, `SOFT_HOLD`, or `HARD_STOP`.
- Workflow action: the concrete permitted transition, such as `CONTINUE`, `REQUIRE_ENGINEER_REVIEW`, or `PAUSE_BATCH`.

A computational `PASS` can therefore coexist with `SOFT_HOLD`: the checks passed, but the candidate is not eligible for automatic selection.

## Event identity and evidence binding

Each event records:
- a unique `event_id` and monotonically increasing sequence within its run;
- run and candidate scope;
- policy ID/version and policy-manifest digest;
- candidate-manifest digest;
- evidence digest;
- optional threshold-manifest digest;
- domain-defined scalar metrics and reason codes;
- required action and human-review state.

The policy manifest must bind the exact rule definitions, thresholds, units, classification of low-sensitivity checks, reset window, warm-up rules, and budget limits. Threshold changes create a new policy/manifest identity; runtime mutation of a policy is prohibited.

The event digest should be computed over a canonical serialization profile specified by the host implementation. SHA-256 fields identify referenced content; they do not themselves establish that the content is true, complete, or physically correct.

## Precedence and state transition

The domain policy evaluates computational dispositions in this order:

1. `ABSTAIN`
2. `GHRS_RESET`
3. `FAIL` / `FAIL_BOUNDS`
4. `PASS`

Escalation triggers are evaluated independently and may increase workflow severity. In particular, a near-limit trigger can place a `PASS` candidate on soft hold.

Recommended mapping:
- Missing/unparseable witnesses, invalid geometry admissibility, failed datum/interface conditions, or reference-solver non-convergence: hard stop at candidate or batch scope according to policy.
- A single reset that re-anchors successfully: soft hold or review flag, with exact reference state recorded.
- Repeated reset threshold: disable surrogate screening and pause/stop the affected batch.
- Near-limit candidate: force exact evaluation; if still within the policy's review band, require engineer review.
- Budget cap: stop further evaluation, preserve partial verified results, and mark the campaign incomplete.
- Baseline/incumbent mandatory constraint failure: stop optimization pending investigation.
- Zero exact-pass candidates: campaign-level stop only after the sweep is complete.

A candidate-level `FAIL` does not by itself require stopping an otherwise valid sweep. Campaign-level conditions are evaluated at campaign scope.

## Human review and approval

A review decision is a separate event/state transition, not a computational disposition. Any approval must reference a previously recorded escalation event in the same run and bind to that event's exact candidate-manifest, evidence, and policy-manifest digests. An approval that references an unknown event or supplies hashes that differ from the recorded event is rejected. A later escalation for the same candidate supersedes approval of the earlier event; run- and batch-scoped approvals are similarly superseded by later events at the same scope. The host must obtain a new decision against the current event. A changed candidate, loading, material, solver configuration, acceptance criterion, or governing policy invalidates the previous approval unless a domain-specific recertification policy explicitly establishes continued validity.

An override may authorize a controlled rerun or resolve a workflow hold. It must not rewrite a failed mandatory check as `PASS` or silently bypass governing code/legal requirements.

## Interruption and recovery

A hard stop freezes the affected scope. Recovery requires a new event with `supersedes_event_id` referencing the prior event. CAL requires that the prior event and a matching engineer approval already exist in the same run ledger. A hard-stop recovery requires an `AUTHORIZE_RERUN` decision; a soft hold may be resolved by `ACCEPT` or `AUTHORIZE_RERUN`. The new event must retain the same run and scope (and the same candidate identity for candidate-scoped events). CAL rejects recovery attempts that bypass approval or target an event already superseded by a later event. Do not resume by silently clearing the prior escalation. Partial results must identify evaluated, unevaluated, and unresolved candidates.

## Storage and security qualification

An append-only application convention and hash-linked event history are useful tamper-evidence controls, but they do not make an ordinary database WORM storage. Signatures, trusted timestamps, key custody, access controls, and independent retention controls are separate deployment concerns.

## Validation requirements

An implementation claiming conformance should test:
- malformed hashes, missing required fields, unknown enum values, and invalid scope;
- `ABSTAIN` cannot be represented as a continuation; `GHRS_RESET` cannot be silently continued;
- PASS + SOFT_HOLD combinations;
- policy/threshold digest changes;
- event sequence and duplicate event IDs;
- approval rejection for unknown, mismatched, or superseded escalation events;
- hard-stop recovery only after a recorded, event-bound `AUTHORIZE_RERUN` approval, without erasing the original event;
- partial campaign results after budget interruption;
- separation between candidate failure and campaign failure.
