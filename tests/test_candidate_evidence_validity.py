import hashlib

import pytest

from cal import (
    CandidateManifest,
    EvidenceReference,
    EvidenceValidity,
    EvidenceValidityEvaluator,
)


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _candidate(code="code-v1", data="data-v1", config="config-v1", complete=True):
    return CandidateManifest(
        {
            "source:train.py": _digest(code),
            "data:train.csv": _digest(data),
            "config:run.json": _digest(config),
        },
        dependency_closure_complete=complete,
    )


def _evidence(candidate):
    return EvidenceReference(
        candidate_id=candidate.candidate_id,
        dependency_keys=("source:train.py", "data:train.csv", "config:run.json"),
        dependency_closure_complete=True,
    )


def test_candidate_identity_is_order_independent():
    left = CandidateManifest({"a": _digest("A"), "b": _digest("B")}, True)
    right = CandidateManifest({"b": _digest("B"), "a": _digest("A")}, True)
    assert left.candidate_id == right.candidate_id


def test_candidate_manifest_rejects_invalid_digest():
    with pytest.raises(ValueError, match="SHA-256"):
        CandidateManifest({"source:train.py": "not-a-digest"})


def test_candidate_manifest_hashes_files(tmp_path):
    source = tmp_path / "solver.py"
    source.write_text("print('candidate')", encoding="utf-8")
    manifest = CandidateManifest.from_files(
        {"source:solver.py": source}, dependency_closure_complete=True
    )
    assert manifest.components["source:solver.py"] == hashlib.sha256(
        source.read_bytes()
    ).hexdigest()


def test_unchanged_complete_dependencies_allow_evidence_reuse():
    previous = _candidate()
    current = _candidate()
    result = EvidenceValidityEvaluator().evaluate(_evidence(previous), previous, current)
    assert result.status is EvidenceValidity.VALID


def test_changed_training_code_makes_evidence_stale():
    previous = _candidate()
    current = _candidate(code="code-v2")
    result = EvidenceValidityEvaluator().evaluate(_evidence(previous), previous, current)
    assert result.status is EvidenceValidity.STALE
    assert result.changed_dependencies == ("source:train.py",)


def test_incomplete_dependency_closure_fails_closed_as_unknown():
    previous = _candidate(complete=False)
    current = _candidate(complete=False)
    result = EvidenceValidityEvaluator().evaluate(_evidence(previous), previous, current)
    assert result.status is EvidenceValidity.UNKNOWN


def test_missing_dependency_fails_closed_as_unknown():
    previous = _candidate()
    current = CandidateManifest(
        {"source:train.py": _digest("code-v1"), "data:train.csv": _digest("data-v1")},
        dependency_closure_complete=True,
    )
    result = EvidenceValidityEvaluator().evaluate(_evidence(previous), previous, current)
    assert result.status is EvidenceValidity.UNKNOWN
    assert "config:run.json" in result.changed_dependencies


def test_evidence_bound_to_wrong_previous_candidate_is_unknown():
    previous = _candidate()
    other = _candidate(code="different")
    result = EvidenceValidityEvaluator().evaluate(_evidence(other), previous, previous)
    assert result.status is EvidenceValidity.UNKNOWN


def test_new_component_in_candidate_invalidates_prior_evidence():
    previous = _candidate()
    evidence = _evidence(previous)
    current_components = dict(previous.components)
    current_components["source:helper.py"] = _digest("new-helper")
    current = CandidateManifest(current_components, dependency_closure_complete=True)
    result = EvidenceValidityEvaluator().evaluate(evidence, previous, current)
    assert result.status is EvidenceValidity.STALE
    assert result.changed_dependencies == ("source:helper.py",)


def test_changed_assurance_scope_is_unknown():
    previous = _candidate()
    evidence = _evidence(previous)
    current = CandidateManifest(
        dict(previous.components),
        dependency_closure_complete=True,
        scope="different-assurance-scope",
    )
    result = EvidenceValidityEvaluator().evaluate(evidence, previous, current)
    assert result.status is EvidenceValidity.UNKNOWN


def test_candidate_component_mapping_cannot_be_mutated():
    candidate = _candidate()
    with pytest.raises(TypeError):
        candidate.components["source:train.py"] = _digest("mutated")
