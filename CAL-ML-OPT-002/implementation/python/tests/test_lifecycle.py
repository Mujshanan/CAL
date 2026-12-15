from cal_ml_opt_002.lifecycle import Decision, Disposition, assess_revision, decide


def test_unchanged_dependencies_are_inherited():
    old = {"geometry": "a", "mesh": "b", "physics": "c"}
    assert assess_revision(old, dict(old), {"geometry", "mesh", "physics"}) is Disposition.INHERITED


def test_mesh_relocation_stales_mesh_dependent_certificate():
    old = {"geometry": "a", "mesh": "b", "physics": "c"}
    new = {"geometry": "a", "mesh": "d", "physics": "c"}
    assert assess_revision(old, new, {"mesh", "physics"}) is Disposition.STALE


def test_unexplained_change_is_stale_even_if_not_listed_as_dependency():
    old = {"geometry": "a", "mesh": "b", "physics": "c", "display": "x"}
    new = {**old, "display": "y"}
    assert assess_revision(old, new, {"geometry", "mesh", "physics"}) is Disposition.STALE


def test_proven_irrelevant_change_can_be_inherited():
    old = {"geometry": "a", "mesh": "b", "physics": "c", "display": "x"}
    new = {**old, "display": "y"}
    assert assess_revision(
        old, new, {"geometry", "mesh", "physics"},
        proven_irrelevant_changes={"display"},
    ) is Disposition.INHERITED


def test_proven_violation_dominates_missing_evidence():
    assert decide(
        proven_violations=["wrong boundary condition"],
        missing_or_unsupported=["missing flux"],
    ) is Decision.FAIL


def test_missing_evidence_abstains():
    assert decide(missing_or_unsupported=["no independent checker"]) is Decision.ABSTAIN


def test_stale_certificate_cannot_pass():
    assert decide(disposition=Disposition.STALE) is Decision.ABSTAIN


def test_digest_mismatch_on_active_certificate_fails_closed():
    assert decide(
        closure_digest_matches=False,
        disposition=Disposition.RE_CERTIFIED,
    ) is Decision.FAIL


def test_old_certificate_mismatch_after_revision_abstains():
    assert decide(
        closure_digest_matches=False,
        disposition=Disposition.STALE,
    ) is Decision.ABSTAIN


def test_only_complete_verified_certificate_passes():
    assert decide(
        closure_complete=True,
        closure_digest_matches=True,
        disposition=Disposition.RE_CERTIFIED,
        checker_result=Decision.PASS,
    ) is Decision.PASS


def test_decision_defaults_are_abstain_not_pass():
    assert decide() is Decision.ABSTAIN


def test_string_checker_result_is_parsed_safely():
    assert decide(
        closure_complete=True, closure_digest_matches=True,
        disposition="RE_CERTIFIED", checker_result="FAIL",
    ) is Decision.FAIL
    assert decide(
        closure_complete=True, closure_digest_matches=True,
        disposition="RE_CERTIFIED", checker_result="unknown",
    ) is Decision.ABSTAIN


def test_missing_declared_dependency_stales_certificate():
    old = {"geometry": "a", "mesh": "b", "physics": "c"}
    new = {"geometry": "a", "mesh": "b"}
    assert assess_revision(old, new, {"geometry", "mesh", "physics"}) is Disposition.STALE
