import pytest

from cal import (
    CandidateManifest,
    DependencyStatus,
    EvidenceValidityEvaluator,
    EvidenceValidityStatus,
)


def _candidate(**components):
    return CandidateManifest(components=components)


def test_manifest_digest_is_order_independent():
    first = CandidateManifest(components={"source": "a", "data": "b"})
    second = CandidateManifest(components={"data": "b", "source": "a"})
    assert first.digest == second.digest


def test_manifest_defensively_copies_component_mapping():
    components = {"source": "commit-a"}
    manifest = CandidateManifest(components=components)
    components["source"] = "commit-b"
    assert manifest.components["source"] == "commit-a"
    with pytest.raises(TypeError):
        manifest.components["source"] = "commit-c"


def test_manifest_round_trip():
    manifest = CandidateManifest(
        components={"source": "commit-a", "dataset": "sha256:abc"},
        dependency_status=DependencyStatus.COMPLETE,
    )
    assert CandidateManifest.from_dict(manifest.to_dict()) == manifest


def test_manifest_rejects_empty_or_invalid_component_identity():
    with pytest.raises(ValueError, match="component names"):
        CandidateManifest(components={" ": "digest"})
    with pytest.raises(ValueError, match="identity"):
        CandidateManifest(components={"source": ""})


def test_evidence_is_valid_when_all_required_identities_match():
    previous = _candidate(source="commit-a", data="sha256:data", verifier="v1")
    current = _candidate(source="commit-a", data="sha256:data", verifier="v1")
    decision = EvidenceValidityEvaluator().evaluate(previous, current)
    assert decision.status is EvidenceValidityStatus.VALID
    assert decision.reusable is True
    assert decision.changed_components == ()


@pytest.mark.parametrize("component", ["source", "data", "configuration", "environment", "verifier", "policy"])
def test_evidence_is_stale_when_a_required_component_changes(component):
    components = {
        "source": "commit-a",
        "data": "sha256:data-a",
        "configuration": "sha256:config-a",
        "environment": "sha256:env-a",
        "verifier": "verifier-v1",
        "policy": "policy-v1",
    }
    changed = dict(components)
    changed[component] = "changed"
    decision = EvidenceValidityEvaluator().evaluate(
        CandidateManifest(components=components),
        CandidateManifest(components=changed),
    )
    assert decision.status is EvidenceValidityStatus.STALE
    assert decision.reusable is False
    assert decision.changed_components == (component,)


@pytest.mark.parametrize("dependency_status", [DependencyStatus.INCOMPLETE, DependencyStatus.UNKNOWN])
def test_unconfirmed_dependency_closure_is_unknown(dependency_status):
    previous = CandidateManifest(
        components={"source": "commit-a"},
        dependency_status=DependencyStatus.COMPLETE,
    )
    current = CandidateManifest(
        components={"source": "commit-a"},
        dependency_status=dependency_status,
    )
    decision = EvidenceValidityEvaluator().evaluate(previous, current)
    assert decision.status is EvidenceValidityStatus.UNKNOWN
    assert decision.reusable is False


def test_missing_required_component_is_unknown():
    previous = _candidate(source="commit-a", verifier="v1")
    current = _candidate(source="commit-a")
    decision = EvidenceValidityEvaluator().evaluate(
        previous, current, required_components=["source", "verifier"]
    )
    assert decision.status is EvidenceValidityStatus.UNKNOWN
    assert decision.missing_components == ("verifier",)
    assert decision.reusable is False


def test_added_component_is_unknown_when_requirements_are_inferred():
    previous = _candidate(source="commit-a")
    current = _candidate(source="commit-a", imported_helper="sha256:helper")
    decision = EvidenceValidityEvaluator().evaluate(previous, current)
    assert decision.status is EvidenceValidityStatus.UNKNOWN
    assert decision.missing_components == ("imported_helper",)


def test_empty_requirement_set_is_unknown():
    decision = EvidenceValidityEvaluator().evaluate(
        CandidateManifest(components={}),
        CandidateManifest(components={}),
    )
    assert decision.status is EvidenceValidityStatus.UNKNOWN
    assert decision.reusable is False


def test_duplicate_required_components_are_rejected():
    manifest = _candidate(source="commit-a")
    with pytest.raises(ValueError, match="unique"):
        EvidenceValidityEvaluator().evaluate(
            manifest, manifest, required_components=["source", "source"]
        )
