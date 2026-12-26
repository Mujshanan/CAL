"""Regression tests for strict atlas JSON and retired legacy diagnostics."""
import json

import numpy as np
import pytest
from scipy.sparse import csr_matrix

from run_family_b_small_atlas import checked_symmetrize, json_safe, write_strict_json
from audit_family_b_atlas import _strict_json_dumps


def test_json_safe_preserves_python_and_numpy_booleans():
    value = {"python_true": True, "python_false": False,
             "numpy_true": np.bool_(True), "numpy_false": np.bool_(False),
             "integer": 1, "numpy_integer": np.int64(2)}
    safe = json_safe(value)
    assert safe == {"python_true": True, "python_false": False,
                    "numpy_true": True, "numpy_false": False,
                    "integer": 1, "numpy_integer": 2}
    assert all(type(safe[k]) is bool for k in
               ("python_true", "python_false", "numpy_true", "numpy_false"))


def test_json_safe_maps_nonfinite_values_to_null(tmp_path):
    path = tmp_path / "strict.json"
    write_strict_json(path, {"finite": 1.25, "nan": np.nan,
                             "positive_infinity": np.inf, "flag": True})
    parsed = json.loads(path.read_text())
    assert parsed == {"finite": 1.25, "nan": None,
                      "positive_infinity": None, "flag": True}
    assert "NaN" not in path.read_text()
    assert "Infinity" not in path.read_text()


def test_legacy_strict_json_handles_numpy_and_rejects_unmapped_nan():
    encoded = _strict_json_dumps({"flag": np.bool_(True), "bad": np.nan})
    assert json.loads(encoded) == {"flag": True, "bad": None}
    with pytest.raises(ValueError):
        json.dumps({"bad": float("nan")}, allow_nan=False)



def test_checked_symmetrize_accepts_roundoff_skew_and_reports_it():
    matrix = csr_matrix(np.array([[2.0, 1.0 + 1e-13],
                                  [1.0, 3.0]]))
    symmetric, relative_asymmetry = checked_symmetrize(matrix, "test matrix")
    assert relative_asymmetry < 1e-10
    np.testing.assert_allclose(symmetric.toarray(), symmetric.toarray().T, atol=0.0)


def test_checked_symmetrize_rejects_material_assembly_asymmetry():
    matrix = csr_matrix(np.array([[2.0, 1.2],
                                  [1.0, 3.0]]))
    with pytest.raises(ArithmeticError, match="assembly asymmetry"):
        checked_symmetrize(matrix, "bad test matrix")
