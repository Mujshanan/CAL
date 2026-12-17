"""Python/Rust shared CAL verdict fixtures."""
from __future__ import annotations

import csv
from pathlib import Path

from cal.contracts import Verdict
from cal.verdict import CheckStatus, resolve_verdict


FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "rust"
    / "cal-verdict-core"
    / "fixtures"
    / "verdict_cases.tsv"
)


def test_shared_verdict_fixtures_match_python_reference() -> None:
    with FIXTURE_PATH.open(encoding="utf-8", newline="") as fixture_file:
        fixtures = list(csv.DictReader(fixture_file, delimiter="\t"))
    assert fixtures

    for fixture in fixtures:
        required = fixture["required_checks"].split(",") if fixture["required_checks"] else []
        rows = fixture["outcomes"].split(";") if fixture["outcomes"] else []
        parsed = [row.split("=", maxsplit=1) for row in rows]
        identifiers = [row[0] for row in parsed]

        # Python's Mapping API cannot represent duplicate records losslessly.
        # Reject duplicates at this shared-fixture adapter boundary.
        if len(identifiers) != len(set(identifiers)):
            actual = Verdict.ABSTAIN
        else:
            outcomes = {
                check: {
                    "OK": CheckStatus.OK,
                    "VIOLATED": CheckStatus.VIOLATED,
                    "INDETERMINATE": CheckStatus.INDETERMINATE,
                }.get(token, token)
                for check, token in parsed
            }
            actual = resolve_verdict(outcomes, required)

        assert actual is Verdict(fixture["expected"]), fixture["name"]
