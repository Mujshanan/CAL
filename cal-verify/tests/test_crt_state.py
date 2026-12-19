from __future__ import annotations
import json
import sys
from pathlib import Path
import pytest
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "python"))
from crt_state import LedgerState, TransitionRejected, commit_transfer_once  # noqa: E402

def test_shared_crt_state_transition_catalogue():
    fixture = json.loads((ROOT / "vectors" / "crt-state-v1.json").read_text())
    assert fixture["schema_version"] == "cal-crt-state/1"
    for case in fixture["cases"]:
        initial = case["initial_state"]
        state = LedgerState(
            frozenset(initial["consumed_certificates"]),
            frozenset(initial["consumed_decisions"]),
            initial["sequence"], initial["last_event_hash"],
        )
        args = case["input"]
        if case["expected"]["status"] == "COMMITTED":
            next_state, receipt = commit_transfer_once(
                state, args["eligibility"], certificate_hash=args["certificate_hash"],
                decision_hash=args["decision_hash"], debit_units=args["debit_units"],
                available_slack_units=args["available_slack_units"],
            )
            assert receipt.sequence == case["expected"]["sequence"]
            assert receipt.remaining_slack_units == case["expected"]["remaining_slack_units"]
            assert receipt.event_hash == case["expected"]["event_hash"]
            assert args["certificate_hash"] in next_state.consumed_certificates
            assert args["decision_hash"] in next_state.consumed_decisions
        else:
            with pytest.raises(TransitionRejected) as exc:
                commit_transfer_once(
                    state, args["eligibility"], certificate_hash=args["certificate_hash"],
                    decision_hash=args["decision_hash"], debit_units=args["debit_units"],
                    available_slack_units=args["available_slack_units"],
                )
            assert exc.value.reason == case["expected"]["reason"], case["id"]
