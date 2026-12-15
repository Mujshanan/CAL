from cal.contracts import Verdict
from cal.verdict import CheckStatus, resolve_verdict


def test_precedence_abstain_before_fail_before_pass():
    assert resolve_verdict(
        {"unknown": CheckStatus.INDETERMINATE, "limit": CheckStatus.VIOLATED},
        {"unknown", "limit"},
    ) is Verdict.ABSTAIN
    assert resolve_verdict(
        {"limit": CheckStatus.VIOLATED, "schema": CheckStatus.OK},
        {"limit", "schema"},
    ) is Verdict.FAIL
    assert resolve_verdict(
        {"limit": CheckStatus.OK, "schema": CheckStatus.OK},
        {"limit", "schema"},
    ) is Verdict.PASS


def test_empty_missing_extra_and_malformed_checks_abstain():
    assert resolve_verdict({}, set()) is Verdict.ABSTAIN
    assert resolve_verdict({}, {"required"}) is Verdict.ABSTAIN
    assert resolve_verdict(
        {"required": CheckStatus.OK, "unexpected": CheckStatus.OK},
        {"required"},
    ) is Verdict.ABSTAIN
    assert resolve_verdict({"required": "OK"}, {"required"}) is Verdict.ABSTAIN


def test_check_order_does_not_change_verdict():
    first = {"a": CheckStatus.OK, "b": CheckStatus.VIOLATED}
    second = {"b": CheckStatus.VIOLATED, "a": CheckStatus.OK}
    assert resolve_verdict(first, {"a", "b"}) is resolve_verdict(second, {"a", "b"})


def test_adding_indeterminate_cannot_improve_verdict():
    base = {"a": CheckStatus.VIOLATED}
    extended = {"a": CheckStatus.VIOLATED, "b": CheckStatus.INDETERMINATE}
    assert resolve_verdict(extended, {"a", "b"}) is Verdict.ABSTAIN
    assert resolve_verdict(extended, {"a", "b"}) is not Verdict.PASS
    assert resolve_verdict(base, {"a"}) is Verdict.FAIL
