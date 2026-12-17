import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from lsm_at32 import evaluate

ROOT = Path(__file__).resolve().parents[1]


def test_lsm_at32_golden_fixture_decisions():
    catalogue = json.loads((ROOT / "vectors" / "lsm_at32a_golden.json").read_text(encoding="utf-8"))
    fixtures = catalogue["fixtures"]
    assert len(fixtures) == 34
    assert len({f["id"] for f in fixtures}) == len(fixtures)
    for fixture in fixtures:
        observed = evaluate(fixture["contract"], fixture["input"])
        expected = fixture["expected"]
        if "action" in expected:
            assert observed == expected, fixture["id"]
        else:
            assert observed == {"verdict": expected["verdict"], "reason": expected["reason"]}, fixture["id"]
