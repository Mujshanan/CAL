"""Fail-closed sparse FEM solve evidence verifier (CAL-VERIFY-001)."""
from __future__ import annotations

import hashlib
import math
import struct
from typing import Any

SCHEMA_VERSION = "cal-verify/1"
_U64_MAX = (1 << 64) - 1
_U64_MAX = (1 << 64) - 1


class ContractError(ValueError):
    """Malformed or unsupported verification input."""


def _exact_keys(value: Any, required: set[str], allowed: set[str], name: str) -> None:
    if not isinstance(value, dict) or not required.issubset(value) or not set(value).issubset(allowed):
        raise ContractError(f"{name} has missing or unknown fields")


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{name} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise ContractError(f"{name} must be finite")
    return result


def _u64(value: int) -> bytes:
    return struct.pack("<Q", value)


def _f64(value: float) -> bytes:
    return struct.pack("<d", value)


def _parse_csr(matrix: dict[str, Any]) -> tuple[int, list[int], list[int], list[float]]:
    _exact_keys(matrix, {"n", "indptr", "indices", "data"}, {"n", "indptr", "indices", "data"}, "matrix")
    n = matrix.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1 or n > _U64_MAX:
        raise ContractError("matrix.n must be a positive integer")
    indptr, indices, data = matrix.get("indptr"), matrix.get("indices"), matrix.get("data")
    if not isinstance(indptr, list) or not isinstance(indices, list) or not isinstance(data, list):
        raise ContractError("CSR arrays must be lists")
    if len(indptr) != n + 1 or not indptr or indptr[0] != 0:
        raise ContractError("CSR indptr must have n+1 entries and start at zero")
    if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 or x > _U64_MAX for x in indptr + indices):
        raise ContractError("CSR indices must be integers")
    if indptr[-1] != len(indices) or len(indices) != len(data):
        raise ContractError("CSR terminal pointer and data lengths must agree")
    if any(a > b for a, b in zip(indptr, indptr[1:])):
        raise ContractError("CSR indptr must be nondecreasing")
    values = [_finite_number(x, f"matrix.data[{i}]") for i, x in enumerate(data)]
    for row in range(n):
        cols = indices[indptr[row]:indptr[row + 1]]
        if any(col < 0 or col >= n for col in cols):
            raise ContractError("CSR column index is out of range")
        if any(a >= b for a, b in zip(cols, cols[1:])):
            raise ContractError("CSR columns must be strictly increasing within each row")
    return n, indptr, indices, values


def _matrix_bytes(n: int, indptr: list[int], indices: list[int], data: list[float]) -> bytes:
    payload = bytearray(b"cal-verify-matrix-v1\0")
    payload += _u64(n) + _u64(len(data))
    for value in indptr:
        payload += _u64(value)
    for value in indices:
        payload += _u64(value)
    for value in data:
        payload += _f64(value)
    return bytes(payload)


def matrix_digest(matrix: dict[str, Any]) -> str:
    n, indptr, indices, data = _parse_csr(matrix)
    return hashlib.sha256(_matrix_bytes(n, indptr, indices, data)).hexdigest()


def input_digest(case: dict[str, Any]) -> str:
    n, indptr, indices, data = _parse_csr(case["matrix"])
    rhs = [_finite_number(x, "rhs") for x in case["rhs"]]
    solution = [_finite_number(x, "solution") for x in case["solution"]]
    policy = case["policy"]
    tol = _finite_number(policy["max_backward_error"], "policy.max_backward_error")
    symmetry_tol = _finite_number(policy.get("symmetry_tolerance", 1e-12), "policy.symmetry_tolerance")
    monotonic_slack = _finite_number(policy.get("refinement_monotonic_slack", 1e-12), "policy.refinement_monotonic_slack")
    log = case["refinement_log"]
    payload = bytearray(b"cal-verify-input-v1\0")
    payload += _matrix_bytes(n, indptr, indices, data)
    payload += _u64(len(rhs))
    for value in rhs + solution:
        payload += _f64(value)
    payload += _f64(tol) + _f64(symmetry_tol) + _f64(monotonic_slack)
    payload += _u64(len(log))
    for item in log:
        iteration = item["iteration"]
        if isinstance(iteration, bool) or not isinstance(iteration, int) or iteration < 0:
            raise ContractError("refinement iteration must be a nonnegative integer")
        payload += _u64(iteration)
        payload += _f64(_finite_number(item["residual_inf"], "refinement_log.residual_inf"))
    return hashlib.sha256(payload).hexdigest()


def _result(verdict: str, reason: str, evidence: dict[str, Any] | None) -> dict[str, Any]:
    return {"verdict": verdict, "reason": reason, "evidence": evidence or {}}


def verify(case: dict[str, Any]) -> dict[str, Any]:
    """Verify one sparse solve. Invalid or incomplete evidence returns ABSTAIN."""
    try:
        _exact_keys(
            case,
            {"schema_version", "matrix", "rhs", "solution", "policy", "conditioning_certificate", "refinement_log", "provenance"},
            {"schema_version", "matrix", "rhs", "solution", "policy", "conditioning_certificate", "refinement_log", "provenance"},
            "case",
        )
        if case.get("schema_version") != SCHEMA_VERSION:
            raise ContractError("unsupported schema_version")
        n, indptr, indices, data = _parse_csr(case.get("matrix"))
        rhs = [_finite_number(x, "rhs") for x in case.get("rhs", [])]
        solution = [_finite_number(x, "solution") for x in case.get("solution", [])]
        if len(rhs) != n or len(solution) != n:
            raise ContractError("rhs and solution must each have matrix dimension n")

        policy = case.get("policy")
        _exact_keys(
            policy,
            {"max_backward_error"},
            {"max_backward_error", "symmetry_tolerance", "refinement_monotonic_slack"},
            "policy",
        )
        max_backward_error = _finite_number(policy.get("max_backward_error"), "max_backward_error")
        if not 0 <= max_backward_error <= 1:
            raise ContractError("max_backward_error must be between zero and one")
        symmetry_tol = _finite_number(policy.get("symmetry_tolerance", 1e-12), "symmetry_tolerance")
        monotonic_slack = _finite_number(policy.get("refinement_monotonic_slack", 1e-12), "refinement_monotonic_slack")
        if not 0 <= symmetry_tol <= 1 or not 0 <= monotonic_slack <= 1:
            raise ContractError("policy tolerances must be between zero and one")

        rows: list[dict[int, float]] = []
        for row in range(n):
            rows.append({indices[k]: data[k] for k in range(indptr[row], indptr[row + 1])})
        for i in range(n):
            for j, value in rows[i].items():
                if value != rows[j].get(i, 0.0):
                    return _result("FAIL", "MATRIX_NOT_SYMMETRIC", None)

        lower = math.inf
        upper = -math.inf
        matrix_inf_norm = 0.0
        for i in range(n):
            diagonal = rows[i].get(i, 0.0)
            off_sum = sum(abs(v) for j, v in rows[i].items() if j != i)
            lower = min(lower, diagonal - off_sum)
            upper = max(upper, diagonal + off_sum)
            matrix_inf_norm = max(matrix_inf_norm, abs(diagonal) + off_sum)
        if not (lower > 0.0 and math.isfinite(upper)):
            return _result("ABSTAIN", "NO_SUPPORTED_GERSHGORIN_SPD_CERTIFICATE", None)

        certificate = case.get("conditioning_certificate")
        _exact_keys(
            certificate,
            {"kind", "matrix_sha256", "lambda_min_lower_bound", "lambda_max_upper_bound", "condition_number_upper_bound"},
            {"kind", "matrix_sha256", "lambda_min_lower_bound", "lambda_max_upper_bound", "condition_number_upper_bound"},
            "conditioning_certificate",
        )
        if certificate.get("kind") != "gershgorin-spd-v1":
            raise ContractError("unsupported conditioning certificate")
        actual_matrix_digest = hashlib.sha256(_matrix_bytes(n, indptr, indices, data)).hexdigest()
        if certificate.get("matrix_sha256") != actual_matrix_digest:
            return _result("FAIL", "CONDITION_CERTIFICATE_MATRIX_MISMATCH", None)
        cert_lower = _finite_number(certificate.get("lambda_min_lower_bound"), "certificate.lambda_min_lower_bound")
        cert_upper = _finite_number(certificate.get("lambda_max_upper_bound"), "certificate.lambda_max_upper_bound")
        cert_condition = _finite_number(certificate.get("condition_number_upper_bound"), "certificate.condition_number_upper_bound")
        computed_condition_bound = upper / lower
        if cert_lower <= 0 or cert_lower > lower or cert_upper < upper:
            return _result("FAIL", "CONDITION_CERTIFICATE_NOT_CONSERVATIVE", None)
        if cert_condition < cert_upper / cert_lower:
            return _result("FAIL", "CONDITION_NUMBER_BOUND_INVALID", None)

        residual = [
            sum(value * solution[j] for j, value in rows[i].items()) - rhs[i]
            for i in range(n)
        ]
        residual_inf = max(abs(x) for x in residual)
        rhs_inf = max(abs(x) for x in rhs)
        solution_inf = max(abs(x) for x in solution)
        denominator = matrix_inf_norm * solution_inf + rhs_inf
        if not all(math.isfinite(x) for x in (residual_inf, rhs_inf, solution_inf, matrix_inf_norm, denominator)):
            return _result("ABSTAIN", "NONFINITE_COMPUTED_QUANTITY", None)
        backward_error = residual_inf / denominator if denominator > 0 else (0.0 if residual_inf == 0 else math.inf)
        if not math.isfinite(backward_error):
            return _result("ABSTAIN", "NONFINITE_COMPUTED_QUANTITY", None)
        if backward_error > max_backward_error:
            return _result("FAIL", "BACKWARD_ERROR_EXCEEDS_POLICY", {
                "residual_inf": residual_inf,
                "backward_error": backward_error,
                "condition_number_upper_bound": cert_condition,
            })

        refinement_log = case.get("refinement_log")
        if not isinstance(refinement_log, list) or len(refinement_log) < 1:
            raise ContractError("refinement_log must contain at least one record")
        previous = math.inf
        last = None
        for expected_iteration, record in enumerate(refinement_log):
            _exact_keys(record, {"iteration", "residual_inf"}, {"iteration", "residual_inf"}, "refinement record")
            iteration = record.get("iteration")
            if isinstance(iteration, bool) or not isinstance(iteration, int) or iteration != expected_iteration:
                raise ContractError("refinement iterations must be contiguous and start at zero")
            current = _finite_number(record.get("residual_inf"), "refinement residual")
            if current < 0:
                raise ContractError("refinement residual must be nonnegative")
            if current > previous * (1.0 + monotonic_slack) + 1e-30:
                return _result("FAIL", "REFINEMENT_RESIDUAL_INCREASED", None)
            previous, last = current, current
        log_match_tol = max(1e-14, residual_inf * 1e-8)
        if last is None or abs(last - residual_inf) > log_match_tol:
            return _result("FAIL", "REFINEMENT_FINAL_RESIDUAL_MISMATCH", {
                "computed_residual_inf": residual_inf,
                "logged_residual_inf": last,
            })

        provenance = case.get("provenance")
        _exact_keys(
            provenance,
            {"solver_id", "solver_version", "run_id", "source_revision", "input_sha256"},
            {"solver_id", "solver_version", "run_id", "source_revision", "input_sha256"},
            "provenance",
        )
        for key in ("solver_id", "solver_version", "run_id", "source_revision"):
            if not isinstance(provenance.get(key), str) or not provenance[key].strip():
                raise ContractError(f"provenance.{key} must be a non-empty string")
        if provenance.get("input_sha256") != input_digest(case):
            return _result("FAIL", "PROVENANCE_INPUT_DIGEST_MISMATCH", None)

        return _result("ABSTAIN", "GERSHGORIN_OUTWARD_ENCLOSURE_UNAVAILABLE", None)

        return _result("PASS", "ALL_CHECKS_PASSED", {
            "matrix_sha256": actual_matrix_digest,
            "input_sha256": provenance["input_sha256"],
            "residual_inf": residual_inf,
            "backward_error": backward_error,
            "gershgorin_lambda_min_lower": lower,
            "gershgorin_lambda_max_upper": upper,
            "computed_condition_number_upper_bound": computed_condition_bound,
            "declared_condition_number_upper_bound": cert_condition,
        })
    except (ContractError, KeyError, TypeError, ValueError, OverflowError) as exc:
        return _result("ABSTAIN", "INVALID_OR_INCOMPLETE_EVIDENCE", {"detail": str(exc)})
