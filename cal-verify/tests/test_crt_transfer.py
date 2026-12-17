from __future__ import annotations
import copy
import json
import sys
from pathlib import Path
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "python"))
from crt_transfer import check_transfer  # noqa: E402

def _mutate(value, mutation):
    target = value
    path = mutation["path"]
    for key in path[:-1]:
        target = target[key]
    if mutation["op"] == "set":
        target[path[-1]] = mutation["value"]
    elif mutation["op"] == "remove":
        del target[path[-1]]
    else:
        raise AssertionError(f"unknown mutation operation: {mutation['op']}")

def test_shared_crt_transfer_conformance_catalogue():
    base = json.loads((ROOT / "vectors" / "crt-valid.json").read_text())
    catalogue = json.loads((ROOT / "vectors" / "crt-transfer-catalogue.json").read_text())
    assert catalogue["schema_version"] == "cal-crt-conformance/1"
    assert check_transfer(base)["eligibility"] == "ELIGIBLE_FOR_LEDGER_COMMIT"
    for case in catalogue["cases"]:
        candidate = copy.deepcopy(base)
        for mutation in case["mutations"]:
            _mutate(candidate, mutation)
        observed = check_transfer(candidate)
        assert observed["eligibility"] == "ABSTAIN", case["id"]
        assert observed["reason"] == case["expected_reason"], case["id"]
