# ESC-001 — Deterministic Engineering Escalation Policy

Status: proposed domain-policy example, not a CAL core rule set.

This policy belongs in the structural engineering workflow layer. CAL receives the resulting normalized escalation events and verifies their evidence bindings; CAL does not implement the structural equations or decide professional acceptability.

## Rules

| Rule | Trigger | Immediate action | Required review |
|---|---|---|---|
| ESC-ABSTAIN | Any ABSTAIN: missing/unparseable witness, non-positive FFD Jacobian, story-datum monotonicity/interface continuity failure, or reference solver non-convergence | Halt affected candidate; pause batch where policy classifies the defect as batch-blocking; preserve reason/check ID and hashes | Inspect model/schema, geometry/datum, or solver convergence |
| ESC-RESET | GHRS_RESET; or at least 3 resets or reset fraction >= 0.15 in the defined run window | One successful re-anchor: flag review; repeated threshold: disable surrogate and pause batch | Review step size, surrogate domain coverage, and nonlinear/buckling sensitivity |
| ESC-NEAR-LIMIT | Exact or screened utilization >= 0.90; approved low-sensitivity check >= 0.95; drift ratio >= 0.85; or material demand jump under a small geometry perturbation | Force exact reference evaluation; retain review hold if exact result remains in review band | Review load combinations, detailing/ductility, and tolerance sensitivity |
| ESC-BUDGET | After warm-up of at least 25 candidates, fallback rate >= configured p_fb*; or solver-call/runtime budget exhausted | Switch to exact-only/capped mode as configured; stop at cap and emit partial results | Decide whether to authorize more budget, tighten search bounds, or accept partial shortlist |
| ESC-FAIL-BOUNDS | Baseline/incumbent fails a mandatory bound; or completed sweep has zero exact-reference PASS candidates | Stop optimization/shortlisting and export governing limit-state diagnostics | Reassess sizing, structural system/stiffness, and load/capacity assumptions |

## Precise definitions

Reset fraction is:

`reset_fraction = reset_count / evaluated_candidate_count`

The policy version must specify whether the window is the entire run or a bounded rolling window. The initial implementation should use the entire run to avoid ambiguity. A reset threshold is evaluated only when the denominator is non-zero.

The fallback-rate trigger is evaluated only after the configured warm-up count. The policy must define whether the comparison is inclusive (`>=`) and bind the value of `p_fb_star` to the policy manifest.

Near-limit screening is a request for exact evaluation, not a structural failure. A screened estimate cannot by itself establish a final FAIL. The exact result determines the computational disposition; the policy may still require engineer review.

The low-sensitivity 0.95 threshold is permitted only for checks explicitly listed in the versioned policy manifest. It cannot be assigned dynamically by an AI agent.

A zero-PASS campaign trigger is evaluated only after normal completion of the sweep. A budget-interrupted sweep is `INCOMPLETE`, not evidence that the feasible set is empty.

A candidate-level FAIL ordinarily rejects that candidate but does not stop the whole sweep. A baseline/incumbent failure is a separate campaign-level escalation.

## Severity and precedence

Computational disposition precedence is:

`ABSTAIN > GHRS_RESET > FAIL_BOUNDS > PASS`

Workflow severity is evaluated separately:

- `HARD_STOP`: unresolved ABSTAIN, repeated reset threshold, budget cap breach, baseline/incumbent mandatory failure, or completed sweep with zero exact PASS candidates.
- `SOFT_HOLD`: a single reset that re-anchors cleanly, or a PASS candidate that remains near-limit after exact evaluation.
- `INFO` / `CONTINUE`: routine verified processing within authorized scope.

The exact scope (candidate, run, or batch) is recorded in every event. A batch-wide stop must not be inferred from a candidate-only failure.

## Event example

The following is illustrative; replace all digest placeholders with real computed values before validation or persistence.

```json
{
  "schema_version": "1.0",
  "event_id": "ESC-000042",
  "sequence": 42,
  "occurred_at": "2026-12-10T11:00:00Z",
  "run_id": "sweep-2026-12-10-01",
  "candidate_id": "FFD-042",
  "scope": "CANDIDATE",
  "rule_id": "ESC-NEAR-LIMIT",
  "policy_id": "ESC-001",
  "policy_version": "1.0.0",
  "disposition": "PASS",
  "severity": "SOFT_HOLD",
  "workflow_action": "REQUIRE_ENGINEER_REVIEW",
  "candidate_manifest_sha256": "<64-character digest>",
  "policy_manifest_sha256": "<64-character digest>",
  "threshold_manifest_sha256": "<64-character digest>",
  "evidence_sha256": "<64-character digest>",
  "metrics": {
    "max_e_tilde": 0.94,
    "governing_check": "SLS_INTERSTORY_DRIFT",
    "p_fb": 0.18,
    "p_fb_star": 0.25,
    "ghrs_resets": 1
  },
  "reason_codes": ["NEAR_LIMIT_EXACT_CONFIRMED"],
  "required_action": "Review drift margin and detailing sensitivity before shortlist sign-off",
  "human_review": {
    "status": "PENDING",
    "decision": null,
    "reviewer": null,
    "timestamp": null,
    "approval_candidate_manifest_sha256": null
  },
  "supersedes_event_id": null
}
```

## Acceptance tests for the domain implementation

1. ABSTAIN cannot be downgraded to PASS by a later lower-precedence condition.
2. A single cleanly re-anchored reset does not silently continue as an unflagged candidate.
3. The third reset or 15% threshold disables surrogate screening and pauses the run.
4. Near-limit surrogate output forces exact evaluation; only exact output determines final computational disposition.
5. A low-sensitivity 0.95 threshold is accepted only when the check is in the signed/versioned policy.
6. A budget-interrupted campaign remains incomplete even if no PASS candidate has yet been found.
7. A candidate FAIL does not stop unrelated candidates unless it is the baseline/incumbent or a campaign rule is triggered.
8. Approval is candidate-manifest-bound and is invalidated by a changed candidate.
9. Threshold mutation without a new policy-manifest digest is rejected.
