"""Synthetic floor-aware FFD sweep benchmark using CAL and GHRS-SCALE."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any

from examples.structural_surrogate_pipeline import (
    GHRSScaleHorizonState, PipelineStepSpec, RegimeCoordinates,
    run_gated_surrogate_pipeline,
)

_REQUIRED = ("drift", "moment", "axial", "derivative")


def _finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


@dataclass(frozen=True)
class ScreeningPrediction:
    mass_t: float
    mass_abs_error: float
    utilization: dict[str, float]
    utilization_abs_error: dict[str, float]
    model_id: str = "synthetic-screen-v1"
    envelope_id: str = "synthetic-envelope-v1"


@dataclass(frozen=True)
class FfdCandidate:
    candidate_id: str
    shape: float
    mass_index: float
    min_jacobian: float
    story_datums_monotonic: bool
    interface_continuous: bool
    required_geometry_inputs_present: bool
    prediction: ScreeningPrediction | None
    regime_ceiling_exceeded: bool = False


@dataclass
class SweepResult:
    geometry_rejected: list[str] = field(default_factory=list)
    geometry_reject_reasons: dict[str, str] = field(default_factory=dict)
    geometry_abstained: list[str] = field(default_factory=list)
    geometry_abstain_reasons: dict[str, str] = field(default_factory=dict)
    shortlist_ids: list[str] = field(default_factory=list)
    exact_evaluated_ids: list[str] = field(default_factory=list)
    cal_verdicts: dict[str, str] = field(default_factory=dict)
    screening_provenance: dict[str, dict[str, str]] = field(default_factory=dict)
    structural_failures: list[str] = field(default_factory=list)
    abstained: list[str] = field(default_factory=list)
    ghrs_resets: list[str] = field(default_factory=list)
    verified_pareto: list[tuple[str, float, float]] = field(default_factory=list)
    exhaustive_pareto: list[tuple[str, float, float]] = field(default_factory=list)
    shortlist_preserves_exact_front: bool = False
    reference_calls: int = 0
    exhaustive_reference_calls: int = 0
    evidence_entries: list[dict[str, Any]] = field(default_factory=list)


def geometry_gate(c: FfdCandidate) -> tuple[str, str | None]:
    if not c.required_geometry_inputs_present:
        return "ABSTAIN", "missing_geometry_witnesses"
    if not _finite_number(c.min_jacobian):
        return "ABSTAIN", "non_finite_jacobian"
    if c.min_jacobian <= 0:
        return "REJECT", "non_positive_jacobian"
    if not c.story_datums_monotonic:
        return "REJECT", "non_monotone_story_datums"
    if not c.interface_continuous:
        return "REJECT", "interface_discontinuity"
    if not _finite_number(c.shape) or not _finite_number(c.mass_index):
        return "ABSTAIN", "non_finite_geometry_parameter"
    return "PASS", None


def exact_reference(c: FfdCandidate) -> dict[str, Any]:
    """Synthetic reference response; replace with an independent FEM/Ritz solver."""
    s, m = c.shape, c.mass_index
    values = {
        "mass_t": 180.0 + 28.0 * m + 7.0 * s * s,
        "drift": 0.48 - 0.13 * s + 0.025 * m,
        "moment": 0.57 + 0.08 * s + 0.035 * m,
        "axial": 0.52 + 0.045 * (1.0 - s) + 0.025 * m,
        "derivative": 0.61 + 0.42 * s * s + 0.02 * m,
    }
    if not all(math.isfinite(v) for v in values.values()):
        raise ValueError("non_finite_reference_output")
    return {"values": values}


def _valid_prediction(p: ScreeningPrediction | None) -> bool:
    if p is None or not isinstance(p.utilization, dict) or not isinstance(p.utilization_abs_error, dict):
        return False
    if not _finite_number(p.mass_t) or not _finite_number(p.mass_abs_error):
        return False
    nums = [p.mass_t, p.mass_abs_error, *p.utilization.values(),
            *p.utilization_abs_error.values()]
    return (
        set(p.utilization) == set(_REQUIRED)
        and set(p.utilization_abs_error) == set(_REQUIRED)
        and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                and math.isfinite(v) for v in nums)
        and p.mass_t >= 0 and p.mass_abs_error >= 0
        and all(p.utilization[q] >= 0 and p.utilization_abs_error[q] >= 0
                for q in _REQUIRED)
        and isinstance(p.model_id, str) and bool(p.model_id.strip())
        and isinstance(p.envelope_id, str) and bool(p.envelope_id.strip())
    )


def _bounds(c: FfdCandidate) -> tuple[tuple[float, float], tuple[float, float]]:
    p = c.prediction
    assert p is not None
    mass = (p.mass_t - p.mass_abs_error, p.mass_t + p.mass_abs_error)
    util_lo = max(p.utilization[q] - p.utilization_abs_error[q] for q in _REQUIRED)
    util_hi = max(p.utilization[q] + p.utilization_abs_error[q] for q in _REQUIRED)
    return mass, (util_lo, util_hi)


def _robustly_dominates(a: FfdCandidate, b: FfdCandidate) -> bool:
    """Use upper bounds of A and lower bounds of B to establish safe dominance."""
    am, au = _bounds(a)
    bm, bu = _bounds(b)
    return am[1] <= bm[0] and au[1] <= bu[0] and (
        am[1] < bm[0] or au[1] < bu[0]
    )


def build_shortlist(
    candidates: list[FfdCandidate],
    near_boundary_lower: float = 0.80,
    near_boundary_upper: float = 1.10,
) -> list[FfdCandidate]:
    """Retain robust interval-front, near-boundary and unscorable candidates.

    There is no hard truncation: an arbitrary cap can remove a true Pareto point.
    """
    valid = [c for c in candidates if _valid_prediction(c.prediction)]
    keep = [
        c for c in candidates
        if not _valid_prediction(c.prediction) or c.regime_ceiling_exceeded
        or near_boundary_lower <= _bounds(c)[1][1] <= near_boundary_upper
        or _bounds(c)[1][0] <= 1.0 <= _bounds(c)[1][1]
    ]
    robust_front = [
        c for c in valid
        if not any(o.candidate_id != c.candidate_id and _robustly_dominates(o, c)
                   for o in valid)
    ]
    selected = {c.candidate_id: c for c in robust_front + keep}
    return [selected[k] for k in sorted(selected)]


def _is_dominated(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return a[0] <= b[0] and a[1] <= b[1] and (a[0] < b[0] or a[1] < b[1])


def pareto_front(points: list[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    front: list[tuple[str, float, float]] = []
    for item in sorted(points, key=lambda p: (p[1], p[2], p[0])):
        pt = (item[1], item[2])
        if any(_is_dominated((x, y), pt) for _, x, y in front):
            continue
        front = [(k, x, y) for k, x, y in front if not _is_dominated(pt, (x, y))]
        front.append(item)
    return sorted(front, key=lambda p: (p[1], p[2], p[0]))


def run_hybrid_ffd_sweep(
    candidates: list[FfdCandidate],
    *,
    screen_margin: float = 0.80,
    initial_ghrs_state: GHRSScaleHorizonState | None = None,
) -> SweepResult:
    if not _finite_number(screen_margin) or not 0.0 <= screen_margin <= 1.0:
        raise ValueError("screen_margin must be finite and between zero and one")
    result = SweepResult()
    valid: list[FfdCandidate] = []
    seen: set[str] = set()
    for c in candidates:
        if not c.candidate_id or c.candidate_id in seen:
            result.geometry_abstained.append(c.candidate_id or "<empty_id>")
            continue
        seen.add(c.candidate_id)
        status, reason = geometry_gate(c)
        if status == "REJECT":
            result.geometry_rejected.append(c.candidate_id)
            result.geometry_reject_reasons[c.candidate_id] = reason or "geometry_rejected"
        elif status == "ABSTAIN":
            result.geometry_abstained.append(c.candidate_id)
            result.geometry_abstain_reasons[c.candidate_id] = reason or "geometry_abstained"
        else:
            valid.append(c)

    shortlist = build_shortlist(valid, near_boundary_lower=screen_margin)
    result.shortlist_ids = [c.candidate_id for c in shortlist]
    result.screening_provenance = {
        c.candidate_id: {
            "model_id": c.prediction.model_id,
            "envelope_id": c.prediction.envelope_id,
        }
        for c in shortlist if _valid_prediction(c.prediction)
    }
    by_id = {c.candidate_id: c for c in shortlist}
    reference_cache: dict[str, dict[str, Any]] = {}

    specs = [
        PipelineStepSpec(
            step_id=c.candidate_id,
            payload={"shape": c.shape, "mass_index": c.mass_index},
            required_quantities=("mass_t", *_REQUIRED),
            # Numerical error tolerances, not structural capacities.
            allowable_bounds={"mass_t": 0.50, "drift": 0.025, "moment": 0.025,
                              "axial": 0.025, "derivative": 0.025},
            units={"mass_t": "t", "drift": "ratio", "moment": "ratio",
                   "axial": "ratio", "derivative": "ratio"},
            regime=RegimeCoordinates(),
            regime_ceiling_exceeded=c.regime_ceiling_exceeded,
            contact_valid=True,
        )
        for c in shortlist
    ]

    def surrogate(spec: PipelineStepSpec) -> dict[str, Any]:
        p = by_id[spec.step_id].prediction
        if not _valid_prediction(p):
            return {"values": {}}
        assert p is not None
        return {"values": {"mass_t": p.mass_t, **p.utilization}}

    def reference(spec: PipelineStepSpec) -> dict[str, Any]:
        cid = spec.step_id
        if cid not in reference_cache:
            reference_cache[cid] = exact_reference(by_id[cid])
        return reference_cache[cid]

    pipeline_results, entries = run_gated_surrogate_pipeline(
        specs, surrogate, reference, evidence_mode="reference_oracle",
        initial_state=initial_ghrs_state or GHRSScaleHorizonState(
            slack_min=0.0, drift_max=1.0e9
        ),
    )
    result.evidence_entries = entries
    result.reference_calls = sum(e["reference_call_count"] for e in entries)
    result.exact_evaluated_ids = sorted(reference_cache)

    verified: list[tuple[str, float, float]] = []
    for item in pipeline_results:
        cid, verdict = item["step_id"], item["verdict"]
        result.cal_verdicts[cid] = verdict
        if verdict == "ABSTAIN":
            result.abstained.append(cid)
        elif verdict == "GHRS_RESET":
            result.ghrs_resets.append(cid)
        elif verdict == "FAIL_BOUNDS":
            result.abstained.append(cid)
        if verdict != "PASS":
            continue
        exact = reference_cache.get(cid)
        if exact is None:
            result.abstained.append(cid)
            continue
        values = exact["values"]
        peak = max(values[q] for q in _REQUIRED)
        if peak > 1.0:
            result.structural_failures.append(cid)
        else:
            verified.append((cid, values["mass_t"], peak))
    result.verified_pareto = pareto_front(verified)

    # Separate exhaustive oracle baseline; not counted as screened-run solver work.
    exhaustive: list[tuple[str, float, float]] = []
    for c in valid:
        values = exact_reference(c)["values"]
        peak = max(values[q] for q in _REQUIRED)
        if peak <= 1.0:
            exhaustive.append((c.candidate_id, values["mass_t"], peak))
    result.exhaustive_reference_calls = len(valid)
    result.exhaustive_pareto = pareto_front(exhaustive)
    result.shortlist_preserves_exact_front = (
        {p[0] for p in result.exhaustive_pareto}
        <= {p[0] for p in result.verified_pareto}
    )
    return result
