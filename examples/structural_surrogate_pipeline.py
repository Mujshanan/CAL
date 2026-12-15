"""Experimental structural-surrogate adapter for CAL's generic quantity gate.

VBI regime coordinates and GHRS-SCALE policy stay outside the domain-independent
CAL core.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Callable, Literal

from cal.quantity_gate import (
    QuantityAdmissibilityRequest,
    QuantityGateVerdict,
    QuantityWitness,
    evaluate_quantity_gate,
)


@dataclass
class GHRSScaleHorizonState:
    horizon_id: int = 0
    slack: float = 1.0
    cumulative_drift: float = 0.0
    slack_min: float = 0.10
    drift_max: float = 0.50
    anchor_step_id: str | None = None
    anchor_digest: str | None = None


@dataclass(frozen=True)
class RegimeCoordinates:
    speed_parameter_sv: float = 0.0
    mass_ratio: float = 0.0
    roughness_index: float = 0.0


@dataclass(frozen=True)
class PipelineStepSpec:
    step_id: str
    payload: dict[str, Any]
    required_quantities: tuple[str, ...]
    allowable_bounds: dict[str, float]
    units: dict[str, str]
    regime: RegimeCoordinates = field(default_factory=RegimeCoordinates)
    regime_ceiling_exceeded: bool = False
    contact_valid: bool = True


@dataclass(frozen=True)
class HorizonPolicy:
    """Experimental coefficients, not a derived GHRS-SCALE theorem."""

    u_slack: float = 0.08
    m_slack: float = 0.25
    v_slack: float = 0.35
    coupling_slack: float = 0.15
    u_drift: float = 0.08
    m_drift: float = 0.22
    v_drift: float = 0.28
    coupling_drift: float = 0.12


def _compute_horizon_deltas(
    normalized_errors: dict[str, float],
    regime: RegimeCoordinates,
    regime_ceiling_exceeded: bool,
    policy: HorizonPolicy,
) -> tuple[float, float]:
    coords = (regime.speed_parameter_sv, regime.mass_ratio, regime.roughness_index)
    if not all(math.isfinite(x) and x >= 0.0 for x in coords):
        raise ValueError("regime coordinates must be finite and nonnegative")
    policy_values = tuple(asdict(policy).values())
    if not all(math.isfinite(x) and x >= 0.0 for x in policy_values):
        raise ValueError("horizon policy coefficients must be finite and nonnegative")
    coupling_phi = min(1.5, 0.35 * coords[0] + 0.40 * coords[1] + 0.35 * coords[2])
    e_u, e_m, e_v = (
        normalized_errors.get("u", 0.0),
        normalized_errors.get("M", normalized_errors.get("N", 0.0)),
        normalized_errors.get("V", normalized_errors.get("R", 0.0)),
    )
    ceiling_slack = 0.20 if regime_ceiling_exceeded else 0.0
    ceiling_drift = 0.15 if regime_ceiling_exceeded else 0.0
    delta_slack = (
        policy.u_slack * e_u + policy.m_slack * e_m + policy.v_slack * e_v
        + policy.coupling_slack * coupling_phi + ceiling_slack
    )
    delta_drift = (
        policy.u_drift * e_u + policy.m_drift * e_m + policy.v_drift * e_v
        + policy.coupling_drift * coupling_phi + ceiling_drift
    )
    return delta_slack, delta_drift


def _canonical_hash(record: dict[str, Any]) -> str:
    body = {key: value for key, value in record.items() if key != "evidence_sha256"}
    raw = json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class JsonlEvidenceLog:
    """Single-writer hash-chained JSONL; not WORM or privileged-write protection."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.sequence, self.previous_hash = self._load_and_verify()

    def _load_and_verify(self) -> tuple[int, str]:
        if not self.path.exists():
            return 0, "0" * 64
        sequence, previous_hash = 0, "0" * 64
        with self.path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"invalid JSONL at line {line_number}") from exc
                if record.get("sequence") != sequence + 1:
                    raise ValueError(f"sequence break at line {line_number}")
                if record.get("previous_hash") != previous_hash:
                    raise ValueError(f"previous-hash mismatch at line {line_number}")
                if record.get("evidence_sha256") != _canonical_hash(record):
                    raise ValueError(f"digest mismatch at line {line_number}")
                sequence += 1
                previous_hash = record["evidence_sha256"]
        return sequence, previous_hash

    def append(self, entry: dict[str, Any]) -> dict[str, Any]:
        record = dict(entry)
        record["sequence"] = self.sequence + 1
        record["previous_hash"] = self.previous_hash
        record["evidence_sha256"] = _canonical_hash(record)
        encoded = json.dumps(
            record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
        descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(descriptor, "a", encoding="utf-8") as stream:
            stream.write(encoded + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        self.sequence += 1
        self.previous_hash = record["evidence_sha256"]
        return record


def verify_jsonl_evidence_log(path: str | Path) -> bool:
    JsonlEvidenceLog(path)
    return True


def run_gated_surrogate_pipeline(
    steps: list[PipelineStepSpec],
    surrogate_fn: Callable[[PipelineStepSpec], dict[str, Any]],
    reference_fn: Callable[[PipelineStepSpec], dict[str, Any]],
    *,
    evidence_mode: Literal["certificate", "reference_oracle"] = "certificate",
    initial_state: GHRSScaleHorizonState | None = None,
    horizon_policy: HorizonPolicy = HorizonPolicy(),
    evidence_log: JsonlEvidenceLog | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run fail-closed; certificate mode calls the reference solver only on fallback.

    The surrogate returns values and, in certificate mode, independently
    produced QuantityWitness objects under the witnesses key. Oracle mode
    computes benchmark witnesses from one cached reference solve per step.
    """
    state = GHRSScaleHorizonState(**asdict(initial_state)) if initial_state else GHRSScaleHorizonState()
    if not all(math.isfinite(x) for x in (
        state.slack, state.cumulative_drift, state.slack_min, state.drift_max
    )) or min(state.slack, state.cumulative_drift, state.slack_min, state.drift_max) < 0.0:
        raise ValueError("invalid initial GHRS-SCALE state")

    results: list[dict[str, Any]] = []
    entries: list[dict[str, Any]] = []

    for spec in steps:
        horizon_before = state.horizon_id
        slack_before, drift_before = state.slack, state.cumulative_drift
        surrogate_out: dict[str, Any] = {}
        reference_cache: dict[str, Any] | None = None
        reference_calls = 0
        reference_attempted = False
        reference_error: str | None = None
        surrogate_error: str | None = None

        def get_reference() -> dict[str, Any]:
            nonlocal reference_cache, reference_calls, reference_attempted, reference_error
            if not reference_attempted:
                reference_attempted = True
                reference_calls += 1
                try:
                    result = reference_fn(spec)
                    if not isinstance(result, dict):
                        raise TypeError("reference solver output must be a dictionary")
                    reference_cache = result
                except Exception as exc:
                    reference_error = f"{type(exc).__name__}: {exc}"
                    raise
            if reference_cache is None:
                raise RuntimeError(reference_error or "reference solver produced no result")
            return reference_cache

        if spec.contact_valid:
            try:
                raw_surrogate = surrogate_fn(spec)
                if not isinstance(raw_surrogate, dict):
                    raise TypeError("surrogate output must be a dictionary")
                surrogate_out = raw_surrogate
            except Exception as exc:  # noqa: BLE001 - fail closed at the user callback boundary
                surrogate_error = f"{type(exc).__name__}: {exc}"
        pred_values = surrogate_out.get("values", {})
        raw_witnesses = surrogate_out.get("witnesses", ())
        witnesses = list(raw_witnesses) if isinstance(raw_witnesses, (list, tuple)) else []
        if not isinstance(pred_values, dict):
            pred_values = {}
            witnesses = []

        oracle_reference_error: str | None = None
        if evidence_mode == "reference_oracle" and spec.contact_valid and surrogate_error is None:
            try:
                ref_values = get_reference().get("values", {})
                witnesses = []
                for q in spec.required_quantities:
                    if q in pred_values and q in ref_values and q in spec.allowable_bounds:
                        predicted, reference = float(pred_values[q]), float(ref_values[q])
                        witnesses.append(QuantityWitness(
                            quantity=q,
                            predicted_value=predicted,
                            abs_error=abs(predicted - reference),
                            allowable_bound=float(spec.allowable_bounds[q]),
                            unit=spec.units.get(q, ""),
                            evidence_id=f"oracle:{spec.step_id}:{q}",
                        ))
            except Exception as exc:  # noqa: BLE001 - record external solver failure
                oracle_reference_error = f"{type(exc).__name__}: {exc}"
        elif evidence_mode not in ("certificate", "reference_oracle"):
            raise ValueError(f"unsupported evidence_mode: {evidence_mode}")

        witness_types_valid = all(isinstance(w, QuantityWitness) for w in witnesses)
        gate: QuantityGateVerdict = (
            evaluate_quantity_gate(QuantityAdmissibilityRequest(
                step_id=spec.step_id,
                required_quantities=spec.required_quantities,
                witnesses=tuple(witnesses),
            ))
            if witness_types_valid
            else QuantityGateVerdict("ABSTAIN", reasons=("malformed_witness_object",))
        )
        # Bind every witness to the step contract and to the surrogate's actual output.
        contract_invalid = False
        try:
            for q in spec.required_quantities:
                bound = float(spec.allowable_bounds[q])
                if not math.isfinite(bound) or bound <= 0.0:
                    contract_invalid = True
        except (KeyError, TypeError, ValueError):
            contract_invalid = True

        witness_mismatch = False
        try:
            for witness in witnesses:
                q = witness.quantity
                if q not in spec.required_quantities:
                    witness_mismatch = True
                    continue
                if q in spec.required_quantities:
                    expected_bound = float(spec.allowable_bounds[q])
                    predicted = pred_values.get(q)
                    if (
                        float(witness.allowable_bound) != expected_bound
                        or witness.unit != spec.units.get(q, "")
                        or predicted is None
                        or not math.isclose(
                            float(witness.predicted_value), float(predicted),
                            rel_tol=1e-12, abs_tol=1e-15
                        )
                    ):
                        witness_mismatch = True
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            witness_mismatch = True

        if contract_invalid or witness_mismatch:
            gate = QuantityGateVerdict(
                "ABSTAIN",
                normalized_errors=gate.normalized_errors,
                failed_quantities=gate.failed_quantities,
                missing_quantities=gate.missing_quantities,
                reasons=("step_contract_or_witness_binding_mismatch",),
            )
        if not spec.contact_valid:
            raw_verdict, abstain_reason = "ABSTAIN", "invalid_contact_or_regime"
        elif surrogate_error is not None:
            raw_verdict, abstain_reason = "ABSTAIN", "surrogate_execution_failed"
        elif oracle_reference_error is not None:
            raw_verdict, abstain_reason = "ABSTAIN", "oracle_reference_failed"
        elif contract_invalid or witness_mismatch:
            raw_verdict, abstain_reason = "ABSTAIN", "step_contract_or_witness_binding_mismatch"
        else:
            raw_verdict, abstain_reason = gate.verdict, None

        try:
            delta_slack, delta_drift = _compute_horizon_deltas(
                gate.normalized_errors, spec.regime, spec.regime_ceiling_exceeded, horizon_policy
            )
        except (TypeError, ValueError):
            raw_verdict, abstain_reason = "ABSTAIN", "invalid_regime_coordinates"
            delta_slack, delta_drift = 0.0, 0.0
        projected_slack = max(0.0, slack_before - delta_slack)
        projected_drift = drift_before + delta_drift
        horizon_breached = (
            projected_drift > state.drift_max
            or projected_slack < state.slack_min
            or spec.regime_ceiling_exceeded
        )

        # Explicit precedence: ABSTAIN -> GHRS_RESET -> FAIL_BOUNDS -> PASS.
        if raw_verdict == "ABSTAIN":
            verdict = "ABSTAIN"
            state.slack, state.cumulative_drift = slack_before, drift_before
        elif horizon_breached:
            # Reset is pending until the reference re-anchor succeeds.
            verdict = "GHRS_RESET"
        elif raw_verdict == "FAIL_BOUNDS":
            verdict = "FAIL_BOUNDS"
            state.slack, state.cumulative_drift = projected_slack, projected_drift
        else:
            verdict = "PASS"
            state.slack, state.cumulative_drift = projected_slack, projected_drift

        solver_used = "surrogate" if verdict == "PASS" else "reference"
        final_output: dict[str, Any] = surrogate_out if verdict == "PASS" else {}
        fallback_status = "not_needed" if verdict == "PASS" else "pending"
        fallback_error = None
        reset_status = "not_requested"
        anchor_step_id_before = state.anchor_step_id
        anchor_digest_before = state.anchor_digest
        if verdict != "PASS":
            try:
                final_output = get_reference()
                fallback_status = "success"
                if verdict == "GHRS_RESET":
                    new_anchor_digest = _canonical_hash({
                        "step_id": spec.step_id,
                        "reference_output": final_output,
                    })
                    state.horizon_id = horizon_before + 1
                    state.slack, state.cumulative_drift = 1.0, 0.0
                    state.anchor_step_id = spec.step_id
                    state.anchor_digest = new_anchor_digest
                    reset_status = "reanchored"
            except Exception as exc:  # noqa: BLE001 - fallback failure is an explicit pipeline outcome
                solver_used, fallback_status = "none", "failed"
                fallback_error = f"{type(exc).__name__}: {exc}"
                final_output = {}
                if verdict == "GHRS_RESET":
                    reset_status = "failed"

        result = {
            "step_id": spec.step_id,
            "verdict": verdict,
            "solver_used": solver_used,
            "fallback_status": fallback_status,
            "horizon_id_before": horizon_before,
            "horizon_id_after": state.horizon_id,
            "reset_status": reset_status,
            "anchor_step_id": state.anchor_step_id,
            "anchor_digest": state.anchor_digest,
            "values": final_output.get("values", {}),
        }
        results.append(result)

        entry = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "step_id": spec.step_id,
            "verdict": verdict,
            "gate_raw_verdict": raw_verdict,
            "abstain_reason": abstain_reason,
            "solver_used": solver_used,
            "fallback_status": fallback_status,
            "fallback_error": fallback_error,
            "surrogate_error": surrogate_error,
            "oracle_reference_error": oracle_reference_error,
            "reference_call_count": reference_calls,
            "evidence_mode": evidence_mode,
            "horizon_id_before": horizon_before,
            "horizon_id_after": state.horizon_id,
            "reset_status": reset_status,
            "anchor_step_id_before": anchor_step_id_before,
            "anchor_step_id_after": state.anchor_step_id,
            "anchor_digest_before": anchor_digest_before,
            "anchor_digest_after": state.anchor_digest,
            "slack_before": slack_before,
            "slack_after": state.slack,
            "cumulative_drift_before": drift_before,
            "cumulative_drift_after": state.cumulative_drift,
            "delta_slack": delta_slack,
            "delta_drift": delta_drift,
            "missing_quantities": list(gate.missing_quantities),
            "failed_quantities": list(gate.failed_quantities),
            "normalized_errors": dict(gate.normalized_errors),
        }
        if evidence_log is not None:
            entry = evidence_log.append(entry)
        else:
            entry["sequence"] = len(entries) + 1
            entry["previous_hash"] = entries[-1]["evidence_sha256"] if entries else "0" * 64
            entry["evidence_sha256"] = _canonical_hash(entry)
        entries.append(entry)

    return results, entries


def two_member_truss_reference(payload: dict[str, Any]) -> dict[str, Any]:
    """Closed-form symmetric two-bar truss under a downward apex load."""
    span, rise, ea, load = (
        float(payload["span"]), float(payload["rise"]),
        float(payload["EA"]), float(payload["load"]),
    )
    length = math.hypot(span / 2.0, rise)
    sine = rise / length
    if min(span, rise, ea, load) <= 0.0 or not all(
        math.isfinite(x) for x in (span, rise, ea, load)
    ):
        raise ValueError("truss parameters and downward load must be finite and positive")
    return {"values": {
        "u": load * length / (2.0 * ea * sine * sine),
        "N": load / (2.0 * sine),
        "R": load / 2.0,
    }, "units": {"u": "m", "N": "N", "R": "N"}}


def make_two_member_truss_surrogate(
    relative_bias: dict[str, float] | None = None,
) -> Callable[[PipelineStepSpec], dict[str, Any]]:
    bias = relative_bias or {}

    def surrogate(spec: PipelineStepSpec) -> dict[str, Any]:
        reference = two_member_truss_reference(spec.payload)
        values = {
            key: value * (1.0 + float(bias.get(key, 0.0)))
            for key, value in reference["values"].items()
        }
        return {"values": values}

    return surrogate
