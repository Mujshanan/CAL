"""Domain-independent, fail-closed CAL verdict resolution."""
from __future__ import annotations

from collections.abc import Collection, Mapping
from enum import Enum
from typing import Hashable

from .contracts import Verdict


class CheckStatus(str, Enum):
    OK = "OK"
    VIOLATED = "VIOLATED"
    INDETERMINATE = "INDETERMINATE"


def resolve_verdict(
    outcomes: Mapping[Hashable, CheckStatus],
    required_checks: Collection[Hashable],
) -> Verdict:
    """Resolve complete mandatory checks using ABSTAIN > FAIL > PASS."""
    required = frozenset(required_checks)
    if not required or set(outcomes) != required:
        return Verdict.ABSTAIN
    statuses = tuple(outcomes.values())
    if any(not isinstance(status, CheckStatus) for status in statuses):
        return Verdict.ABSTAIN
    if CheckStatus.INDETERMINATE in statuses:
        return Verdict.ABSTAIN
    if CheckStatus.VIOLATED in statuses:
        return Verdict.FAIL
    return Verdict.PASS
