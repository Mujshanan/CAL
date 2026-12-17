"""LSM Trilogy + AT-32-A/B fixture decision layer.

This is a fixture-conformance implementation, not the cryptographic envelope
verifier or a production nonce store. AT-32 inputs here are intentionally
reduced decision records.
"""
from __future__ import annotations

import math
from typing import Any


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x))


def _result(verdict: str, reason: str) -> dict[str, str]:
    return {"verdict": verdict, "reason": reason}


def evaluate(contract: str, x: dict[str, Any]) -> dict[str, str]:
    if contract == "LSM-001-A":
        if x.get("dt") != x.get("dt_attested"):
            return _result("FAIL", "timestep_mismatch")
        r, t = x.get("residual"), x.get("threshold")
        if r is None:
            return _result("ABSTAIN", "no_transport_residual")
        if not _num(r) or not _num(t) or r < 0 or t < 0:
            return _result("FAIL", "invalid_residual_domain")
        if r > t:
            return _result("FAIL", "transport_residual_above_threshold")
        return _result("PASS", "ok")

    if contract == "LSM-002-A":
        f, fs, margin = x.get("f_max"), x.get("fs"), x.get("margin")
        if not all(_num(v) for v in (f, fs, margin)) or f <= 0 or fs <= 0 or margin < 0:
            return _result("FAIL", "invalid_sampling_domain")
        if fs <= 2 * f * (1 + margin):
            return _result("FAIL", "sampling_condition_violated")
        if x.get("filter_evidence") is not True:
            return _result("ABSTAIN", "no_anti_alias_evidence")
        if x.get("window") not in {"hann", "rectangular"}:
            return _result("FAIL", "undeclared_or_unsupported_window")
        ratio, threshold = x.get("leakage_ratio"), x.get("leakage_threshold")
        if not _num(ratio) or not _num(threshold) or ratio < 0 or threshold <= 0:
            return _result("ABSTAIN", "leakage_metric_undefined")
        if ratio < threshold:
            return _result("FAIL", "leakage_below_threshold")
        return _result("PASS", "ok")

    if contract == "LSM-003-A":
        mu, lo, hi = x.get("mu"), x.get("mu_min"), x.get("mu_max")
        if all(_num(v) for v in (mu, lo, hi)) and (mu < lo or mu > hi):
            return _result("ABSTAIN", "mu_out_of_declared_range")
        if x.get("independent_bound_violation") is True:
            return _result("FAIL", "residual_bound_violated")
        if x.get("grid_declared") is not True:
            return _result("FAIL", "verification_grid_undeclared")
        if x.get("est_residual") is None:
            return _result("ABSTAIN", "no_certified_residual_estimator")
        r, t = x.get("est_residual"), x.get("threshold")
        if not _num(r) or not _num(t) or r < 0 or t < 0:
            return _result("FAIL", "invalid_estimator_domain")
        if r > t:
            return _result("FAIL", "residual_bound_violated")
        if x.get("coverage_mode") == "continuous" and not x.get("coverage_certificate"):
            return _result("ABSTAIN", "continuous_coverage_unproved")
        return _result("PASS", "ok")

    if contract == "AT-32-A":
        if x.get("store_identity_matches") is False:
            return _result("FAIL", "store.store_identity_mismatch")
        if x.get("schema_matches") is False:
            return _result("FAIL", "store.schema_fingerprint_mismatch")
        if x.get("topology_matches") is False:
            return _result("FAIL", "store.topology_mismatch")
        if x.get("signer_known") is False:
            return _result("ABSTAIN", "signer.unknown_signer")
        if x.get("contract_authorized") is False:
            return _result("FAIL", "signer.unauthorized_contract")
        if x.get("signature_valid") is False:
            return _result("FAIL", "signer.bad_signature")
        if x.get("signature_valid") is None and x.get("signer_known") is False:
            return _result("ABSTAIN", "signer.unknown_signer")
        status = x.get("issued_at_status")
        if status == "stale":
            return _result("FAIL", "replay.stale_attestation")
        if status == "future":
            return _result("FAIL", "replay.future_attestation")
        if x.get("nonce_store_available") is False:
            return _result("ABSTAIN", "replay.nonce_store_unavailable")
        if x.get("nonce_initial") == "consumed":
            return _result("FAIL", "replay.nonce_already_consumed")
        if x.get("mrsc_available") is False:
            return _result("ABSTAIN", "store.mrsc_not_deployed")
        return _result("PASS", "ok")

    if contract == "CAL-CRT":
        gate = x.get("gate")
        if gate == "FAIL":
            return _result("REJECT", "gate_fail")
        if gate != "PASS":
            return _result("HOLD", "gate_not_pass")
        if x.get("network_unchanged_at_commit", x.get("network_unchanged")) is False:
            return _result("HOLD", "network_changed_at_commit")
        if x.get("cal_score", 0) < x.get("cal_threshold", 1):
            return _result("HOLD", "cal_below_threshold")
        return _result("FREEZE", "ok")

    if contract == "REUSE":
        if x.get("at32_admission") != "PASS":
            return {"action": "RUN_AT32_ADMISSION"}
        if x.get("key_cached") == x.get("key_current"):
            return {"action": "REUSE_CERTIFICATE_VERDICT"}
        return {"action": "CACHE_MISS_FULL_REVERIFY"}

    raise ValueError(f"unsupported contract: {contract}")
