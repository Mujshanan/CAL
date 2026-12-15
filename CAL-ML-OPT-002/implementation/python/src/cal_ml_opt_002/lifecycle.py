"""Fail-closed certificate lifecycle and decision semantics."""

from __future__ import annotations

from enum import Enum
from typing import Iterable


class Disposition(str, Enum):
    INHERITED = "INHERITED"
    RE_CERTIFIED = "RE_CERTIFIED"
    STALE = "STALE"
    WITHDRAWN = "WITHDRAWN"


class Decision(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    ABSTAIN = "ABSTAIN"


def assess_revision(
    previous_digests: dict[str, str],
    current_digests: dict[str, str],
    certificate_dependencies: Iterable[str],
    *,
    proven_irrelevant_changes: Iterable[str] = (),
) -> Disposition:
    """Assess reuse; changed relevant or unexplained components make evidence stale.

    proven_irrelevant_changes is an explicit proof-result input, not a
    convenience flag. Production callers must source it from a verified
    preservation argument.
    """
    previous_ids = set(previous_digests)
    current_ids = set(current_digests)
    dependencies = set(certificate_dependencies)
    if not dependencies <= previous_ids or not dependencies <= current_ids:
        return Disposition.STALE

    changed = {
        component_id
        for component_id in previous_ids | current_ids
        if previous_digests.get(component_id) != current_digests.get(component_id)
    }
    if not changed:
        return Disposition.INHERITED
    if changed & dependencies:
        return Disposition.STALE

    explained = set(proven_irrelevant_changes)
    if changed <= explained:
        return Disposition.INHERITED
    return Disposition.STALE


def _decision(value: Decision | str) -> Decision | None:
    if isinstance(value, Decision):
        return value
    if isinstance(value, str):
        try:
            return Decision(value)
        except ValueError:
            return None
    return None


def decide(
    *,
    proven_violations: Iterable[str] = (),
    missing_or_unsupported: Iterable[str] = (),
    closure_digest_matches: bool | None = None,
    closure_complete: bool | None = None,
    disposition: Disposition | str = Disposition.STALE,
    checker_result: Decision | str = Decision.ABSTAIN,
) -> Decision:
    """Apply CAL semantics with tri-state evidence and fail-closed defaults."""
    violations = tuple(proven_violations)
    if violations:
        return Decision.FAIL

    try:
        lifecycle = disposition if isinstance(disposition, Disposition) else Disposition(disposition)
    except (TypeError, ValueError):
        return Decision.ABSTAIN

    # A normal revision transition makes the prior certificate STALE and
    # therefore ABSTAIN. A mismatch on a certificate still claimed active
    # for this revision is a transplant/closure contradiction and FAILS.
    if closure_digest_matches is False:
        if lifecycle in (Disposition.STALE, Disposition.WITHDRAWN):
            return Decision.ABSTAIN
        return Decision.FAIL

    if (
        tuple(missing_or_unsupported)
        or closure_digest_matches is not True
        or closure_complete is not True
    ):
        return Decision.ABSTAIN

    checked = _decision(checker_result)
    if lifecycle in (Disposition.STALE, Disposition.WITHDRAWN):
        return Decision.ABSTAIN
    if checked is Decision.FAIL:
        return Decision.FAIL
    if checked is not Decision.PASS:
        return Decision.ABSTAIN
    if lifecycle not in (Disposition.INHERITED, Disposition.RE_CERTIFIED):
        return Decision.ABSTAIN
    return Decision.PASS
