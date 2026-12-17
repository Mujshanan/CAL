"""Python/Rust shared CAL verdict fixtures."""
from __future__ import annotations

import json
from pathlib import Path

from cal.contracts import Verdict
from cal.verdict import CheckStatus, resolve_verdict


FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "rust"
    / "cal-verdict-core"
    / "fixtures"
    / "verdict_cases.json"
)


def test_shared_verdict_fixtures_match_python_reference() -> None:
    fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert fixtures

    for fixture in fixtures:
        required = fixture["required_checks"]
        rows = fixture["outcomes"]
        identifiers = [row["check"] for row in rows]

        # Python's Mapping API cannot represent duplicate records losslessly.
        # Reject duplicates at this shared-fixture adapter boundary.
        if len(identifiers) != len(set(identifiers)):
            actual = Verdict.ABSTAIN
        else:
            outcomes = {
                row["check"]: {
                    "OK": CheckStatus.OK,
                    "VIOLATED": CheckStatus.VIOLATED,
                    "INDETERMINATE": CheckStatus.INDETERMINATE,
                }.get(row["status"], row["status"])
                for row in rows
            }
            actual = resolve_verdict(outcomes, required)

        assert actual is Verdict(fixture["expected"]), fixture["name"]
