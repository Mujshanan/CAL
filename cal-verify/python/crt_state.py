"""Pure deterministic CRT single-use transition; persistence remains a caller duty."""
from __future__ import annotations
import hashlib
import json
from dataclasses import dataclass
from typing import Any

_ZERO = "0" * 64

class TransitionRejected(ValueError):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason

@dataclass(frozen=True, slots=True)
class LedgerState:
    consumed_certificates: frozenset[str] = frozenset()
    consumed_decisions: frozenset[str] = frozenset()
    sequence: int = 0
    last_event_hash: str = _ZERO

@dataclass(frozen=True, slots=True)
class CommitReceipt:
    sequence: int
    certificate_hash: str
    decision_hash: str
    debit_units: int
    remaining_slack_units: int
    previous_event_hash: str
    event_hash: str

def _valid_hash(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(ch in "0123456789abcdef" for ch in value)

def _hash(value: dict[str, Any]) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def commit_transfer_once(
    state: LedgerState, eligibility: dict[str, Any], *,
    certificate_hash: str, decision_hash: str, debit_units: int, available_slack_units: int,
) -> tuple[LedgerState, CommitReceipt]:
    """Apply one single-use transition. This function does not persist or certify it."""
    if eligibility.get("eligibility") != "ELIGIBLE_FOR_LEDGER_COMMIT":
        raise TransitionRejected("TRANSFER_NOT_ELIGIBLE")
    if eligibility.get("decision_hash") != decision_hash:
        raise TransitionRejected("ELIGIBILITY_DECISION_BINDING_MISMATCH")
    if not _valid_hash(certificate_hash) or not _valid_hash(decision_hash):
        raise TransitionRejected("MALFORMED_SHA256_IDENTITY")
    if not _valid_hash(state.last_event_hash) or state.sequence < 0:
        raise TransitionRejected("INVALID_LEDGER_STATE")
    if certificate_hash in state.consumed_certificates:
        raise TransitionRejected("CERTIFICATE_ALREADY_CONSUMED")
    if decision_hash in state.consumed_decisions:
        raise TransitionRejected("DECISION_ALREADY_CONSUMED")
    if isinstance(debit_units, bool) or not isinstance(debit_units, int) or debit_units <= 0:
        raise TransitionRejected("POSITIVE_SLACK_DEBIT_REQUIRED")
    if isinstance(available_slack_units, bool) or not isinstance(available_slack_units, int) or debit_units > available_slack_units:
        raise TransitionRejected("SLACK_DEBIT_EXCEEDS_AVAILABLE")
    remaining = available_slack_units - debit_units
    if eligibility.get("remaining_slack_units") != remaining:
        raise TransitionRejected("ELIGIBILITY_SLACK_BINDING_MISMATCH")
    sequence = state.sequence + 1
    payload = {
        "sequence": sequence, "certificate_hash": certificate_hash,
        "decision_hash": decision_hash, "debit_units": debit_units,
        "remaining_slack_units": remaining, "previous_event_hash": state.last_event_hash,
    }
    event_hash = _hash(payload)
    next_state = LedgerState(
        state.consumed_certificates | {certificate_hash},
        state.consumed_decisions | {decision_hash}, sequence, event_hash,
    )
    receipt = CommitReceipt(
        sequence, certificate_hash, decision_hash, debit_units, remaining,
        state.last_event_hash, event_hash,
    )
    return next_state, receipt
