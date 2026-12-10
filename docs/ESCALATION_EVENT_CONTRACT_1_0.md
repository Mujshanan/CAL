# Escalation event contract (CAL)

**Status:** Experimental contract, version 1.0  
**Scope:** Domain-neutral event representation and integrity digest.

## Boundary

CAL records a caller's escalation decision and binds it to input, policy,
candidate (when available), and evidence digests. CAL does **not** define
engineering rules, structural thresholds, solver behavior, or professional
approval criteria. Those remain in the integrating domain application
(e.g. Tessera's engineering policy layer).

## Event fields

- `run_id`, `event_id`, and monotonic `sequence` identify the run and event.
- `rule_id`, `policy_version`, and `policy_manifest_sha256` identify the
  rule and exact policy configuration used.
- `disposition` records the domain evaluator's disposition as a string.
- `severity` is `INFO`, `SOFT_HOLD`, or `HARD_STOP`.
- `workflow_action` records the requested pipeline action.
- `input_sha256` is mandatory, including when candidate parsing fails.
- `candidate_manifest_sha256` and `evidence_sha256` may be absent when the
  corresponding artifacts do not exist or could not be produced.
- `metrics` contains finite JSON-compatible measurements and identifiers.
- `human_review` records pending or completed review metadata.

## State semantics

A soft hold prevents automatic selection or approval of the affected item;
it does not necessarily stop independent candidates in the batch. A hard stop
halts the specified candidate or batch. The producer must choose the action
and scope explicitly; this contract does not infer them from severity.

An engineer's override is a separate, candidate-bound authorization event in
the host application. It cannot rewrite a failed mandatory acceptance check
as PASS or waive applicable law, code, or professional duties.

## Canonical digest

`EscalationEvent.canonical_bytes()` uses UTF-8 JSON with sorted keys, compact
separators, Unicode preserved, and non-finite numbers rejected. The
`event_sha256` property is SHA-256 over those bytes. This is CAL's current
serialization profile, **not** a claim of RFC 8785/JCS conformance.

A digest detects payload changes only when compared with a separately trusted
digest. It is not a digital signature, trusted timestamp, immutable/WORM
storage guarantee, or proof that the triggering rule was correct.

## Engineering policy mapping (outside CAL)

The following mapping is a proposed host-application policy, not CAL behavior:

| Rule | Typical severity | Typical action |
|---|---|---|
| ESC-ABSTAIN | HARD_STOP | HALT_CANDIDATE or HALT_BATCH |
| ESC-RESET, isolated | SOFT_HOLD | PAUSE_AND_REANCHOR |
| ESC-RESET, repeated | HARD_STOP | DISABLE_SURROGATE / HALT_BATCH |
| ESC-NEAR-LIMIT | SOFT_HOLD | REQUIRE_ENGINEER_REVIEW |
| ESC-BUDGET, warning | SOFT_HOLD | SWITCH_TO_EXACT_ONLY / EXPORT_PARTIAL_RESULTS |
| ESC-BUDGET, cap breach | HARD_STOP | HALT_BATCH / EXPORT_PARTIAL_RESULTS |
| ESC-FAIL-BOUNDS, ordinary candidate | INFO or domain rejection | Continue batch under host policy |
| ESC-FAIL-BOUNDS, failed baseline or zero exact PASS at completed sweep | HARD_STOP | HALT_BATCH |

The host policy must define whether a reset threshold is based on cumulative
run count or a rolling window, the denominator for reset rate, warm-up rules
for fallback-rate estimates, and the exact meaning of a completed sweep.

## Approval and invalidation

Approval is not a computational disposition. The host must bind any approval
to the exact candidate manifest, evidence digest, policy manifest, and review
identity. A change to any approval-critical input requires the host's
invalidation/re-certification policy to run. CAL's event record alone does not
establish engineering competence or legal authority.
