from __future__ import annotations


import shutil

import pytest
from ruamel.yaml import YAML

from cal import (
    CandidateManifest,
    EvidenceReference,
    EvidenceValidity,
    EvidenceValidityEvaluator,
)
from examples.ml_dvc_cal_009.run_demo import (
    _candidate_evidence,
    _candidate_manifest,
    PROJECT_TEMPLATE,
    _run_dvc_repro,
)


def test_dvc_does_not_track_undeclared_import_but_cal_candidate_does(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(PROJECT_TEMPLATE, project)
    (project / "dvc.lock").unlink(missing_ok=True)
    _run_dvc_repro(project)

    lock_before = (project / "dvc.lock").read_bytes()
    lock = YAML(typ="safe").load(lock_before)
    locked_dependencies = {item["path"] for item in lock["stages"]["prepare"]["deps"]}
    assert "helper.py" not in locked_dependencies
    output_before = (project / "dataset.csv").read_bytes()
    previous = _candidate_manifest(project)
    evidence = _candidate_evidence(previous)

    helper = project / "helper.py"
    helper.write_text(
        '"""Changed helper implementation."""\n'
        "from pathlib import Path\n\n"
        "def read_source(path: Path) -> bytes:\n"
        "    return path.read_bytes() + b\"\\n# helper mutation\\n\"\n",
        encoding="utf-8",
    )

    repro = _run_dvc_repro(project)
    current = _candidate_manifest(project)
    validity = EvidenceValidityEvaluator().evaluate(evidence, previous, current)

    lock_after = (project / "dvc.lock").read_bytes()
    output_after = (project / "dataset.csv").read_bytes()
    combined_log = repro.stdout + repro.stderr

    assert lock_after == lock_before
    assert output_after == output_before
    assert "Running stage 'prepare'" not in combined_log
    assert "source:helper.py" in validity.changed_dependencies
    assert validity.status is EvidenceValidity.STALE


@pytest.mark.parametrize(
    "component_key",
    [
        "source:train.py",
        "source:helper.py",
        "data:dataset.csv",
        "config:pipeline.yaml",
        "environment:python",
        "verifier:verify.py",
        "policy:policy.json",
    ],
)
def test_any_declared_candidate_component_change_invalidates_prior_evidence(
    tmp_path, component_key
):
    component_names = {
        "source:train.py": "train.py",
        "source:helper.py": "helper.py",
        "data:dataset.csv": "dataset.csv",
        "config:pipeline.yaml": "pipeline.yaml",
        "environment:python": "python-version.txt",
        "verifier:verify.py": "verify.py",
        "policy:policy.json": "policy.json",
    }
    files = {}
    for key, filename in component_names.items():
        path = tmp_path / filename
        path.write_text(f"baseline:{key}\n", encoding="utf-8")
        files[key] = path

    previous = CandidateManifest.from_files(
        files, dependency_closure_complete=True, scope="ml-release-check"
    )
    evidence = EvidenceReference(
        candidate_id=previous.candidate_id,
        dependency_keys=tuple(sorted(previous.components)),
        dependency_closure_complete=True,
    )

    changed_path = files[component_key]
    changed_path.write_text(f"mutated:{component_key}\n", encoding="utf-8")
    current = CandidateManifest.from_files(
        files, dependency_closure_complete=True, scope="ml-release-check"
    )
    result = EvidenceValidityEvaluator().evaluate(evidence, previous, current)

    assert result.status is EvidenceValidity.STALE
    assert result.changed_dependencies == (component_key,)



def test_omitting_helper_from_cal_inventory_prevents_cal_from_detecting_it(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(PROJECT_TEMPLATE, project)
    (project / "dvc.lock").unlink(missing_ok=True)
    _run_dvc_repro(project)

    # This intentionally incomplete inventory excludes the imported helper.
    declared_files = {
        "source:prepare.py": project / "prepare.py",
        "data:raw.csv": project / "raw.csv",
        "pipeline:dvc.yaml": project / "dvc.yaml",
    }
    previous = CandidateManifest.from_files(
        declared_files,
        dependency_closure_complete=True,
        scope="deliberately-incomplete-example",
    )
    evidence = EvidenceReference(
        candidate_id=previous.candidate_id,
        dependency_keys=tuple(sorted(previous.components)),
        dependency_closure_complete=True,
    )

    helper = project / "helper.py"
    helper.write_text(
        helper.read_text(encoding="utf-8") + "\n# omitted from CAL inventory\n",
        encoding="utf-8",
    )
    current = CandidateManifest.from_files(
        declared_files,
        dependency_closure_complete=True,
        scope="deliberately-incomplete-example",
    )
    result = EvidenceValidityEvaluator().evaluate(evidence, previous, current)

    # This VALID result is intentionally unsafe: the host falsely asserted closure.
    assert result.status is EvidenceValidity.VALID
