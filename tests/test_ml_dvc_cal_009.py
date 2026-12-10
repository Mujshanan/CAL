import hashlib
import shutil
from ruamel.yaml import YAML
from cal import (
    CandidateManifest, EvidenceValidity, EvidenceValidityEvaluator, TaskSpec, Verdict,
)
from examples.ml_dvc_cal_009.adapter import summarize_dataset
from examples.ml_dvc_cal_009.run_demo import (
    PROJECT_TEMPLATE, _candidate_evidence, _candidate_manifest, _run_dvc_repro, run_demo,
)
from examples.ml_dvc_cal_009.verifier import DVCVerifier


def _load_lock(project):
    return YAML(typ="safe").load((project / "dvc.lock").read_text(encoding="utf-8"))


def _project_copy(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(PROJECT_TEMPLATE, project)
    (project / "dvc.lock").unlink(missing_ok=True)
    return project


def _task(project):
    return TaskSpec(
        task_id="dvc-cal-verifier-test",
        operation="inspect_dvc_dataset",
        inputs={
            "dvc_project": str(project),
            "stage": "prepare",
            "output_rel": "dataset.csv",
            "dependency_rel": "raw.csv",
        },
    )


def test_dvc_repro_executes_stage_and_binds_code_dependency(tmp_path):
    project = _project_copy(tmp_path)
    result = _run_dvc_repro(project)
    lock = _load_lock(project)
    dependency_paths = {item["path"] for item in lock["stages"]["prepare"]["deps"]}
    assert {"prepare.py", "raw.csv"} <= dependency_paths
    assert (project / "dataset.csv").is_file()
    assert "prepare" in result.stdout.lower() or "prepare" in result.stderr.lower()


def test_dvc_repro_invalidates_cache_when_stage_code_changes(tmp_path):
    project = _project_copy(tmp_path)
    _run_dvc_repro(project)
    before = _load_lock(project)
    before_hash = next(
        item["md5"] for item in before["stages"]["prepare"]["deps"]
        if item["path"] == "prepare.py"
    )
    script = project / "prepare.py"
    script.write_text(
        script.read_text(encoding="utf-8") + "\n# cache invalidation probe\n",
        encoding="utf-8",
    )
    result = _run_dvc_repro(project)
    after = _load_lock(project)
    after_hash = next(
        item["md5"] for item in after["stages"]["prepare"]["deps"]
        if item["path"] == "prepare.py"
    )
    assert after_hash != before_hash
    assert "Running stage" in result.stdout
    assert (project / "dataset.csv").read_bytes() == (project / "raw.csv").read_bytes()


def test_dvc_misses_undeclared_import_and_cal_refuses_incomplete_evidence(tmp_path):
    project = _project_copy(tmp_path)
    _run_dvc_repro(project)
    before_output = (project / "dataset.csv").read_bytes()
    previous = _candidate_manifest(project)
    evidence = _candidate_evidence(previous)

    helper = project / "helper.py"
    helper.write_text(
        "def transform_dataset(data: bytes) -> bytes:\n"
        "    return data.replace(b'0', b'0.0')\n",
        encoding="utf-8",
    )
    _run_dvc_repro(project)

    lock = _load_lock(project)
    dependency_paths = {item["path"] for item in lock["stages"]["prepare"]["deps"]}
    assert "helper.py" not in dependency_paths
    assert (project / "dataset.csv").read_bytes() == before_output
    assert b"0.0" not in (project / "dataset.csv").read_bytes()

    current = _candidate_manifest(project)
    result = EvidenceValidityEvaluator().evaluate(evidence, previous, current)
    assert previous.dependency_closure_complete is False
    assert current.dependency_closure_complete is False
    assert result.status is EvidenceValidity.UNKNOWN


def test_candidate_mutation_matrix_marks_all_assurance_layers_stale(tmp_path):
    project = _project_copy(tmp_path)
    pipeline = project / "dvc.yaml"
    pipeline.write_text(
        pipeline.read_text(encoding="utf-8").replace(
            '"deps": ["raw.csv", "prepare.py"]',
            '"deps": ["raw.csv", "prepare.py", "helper.py"]',
        ),
        encoding="utf-8",
    )
    _run_dvc_repro(project)
    previous = _candidate_manifest(project)
    evidence = _candidate_evidence(previous)
    changed_components = (
        "source:prepare.py",
        "source:helper.py",
        "data:raw.csv",
        "pipeline:dvc.yaml",
        "environment:python",
        "environment:dvc",
        "cal:verifier.py",
        "cal:policy.json",
        "cal:configuration.json",
    )
    for key in changed_components:
        mutated = dict(previous.components)
        mutated[key] = hashlib.sha256((key + ":changed").encode("utf-8")).hexdigest()
        current = CandidateManifest(
            mutated,
            dependency_closure_complete=True,
            scope=previous.scope,
        )
        result = EvidenceValidityEvaluator().evaluate(evidence, previous, current)
        assert result.status is EvidenceValidity.STALE, key
        assert key in result.changed_dependencies, key


def test_cal_marks_prior_evidence_stale_after_dvc_stage_code_change(tmp_path):
    project = _project_copy(tmp_path)
    pipeline = project / "dvc.yaml"
    pipeline.write_text(
        pipeline.read_text(encoding="utf-8").replace(
            '"deps": ["raw.csv", "prepare.py"]',
            '"deps": ["raw.csv", "prepare.py", "helper.py"]',
        ),
        encoding="utf-8",
    )
    _run_dvc_repro(project)
    previous = _candidate_manifest(project)
    evidence = _candidate_evidence(previous)
    script = project / "prepare.py"
    script.write_text(
        script.read_text(encoding="utf-8") + "\n# candidate identity change\n",
        encoding="utf-8",
    )
    _run_dvc_repro(project)
    current = _candidate_manifest(project)
    result = EvidenceValidityEvaluator().evaluate(evidence, previous, current)
    assert result.status is EvidenceValidity.STALE
    assert "source:prepare.py" in result.changed_dependencies


def test_dvc_lock_metadata_is_bound_to_cal_evidence(tmp_path):
    summary = run_demo(tmp_path)
    assert summary["execution_status"] == "SUCCEEDED"
    assert summary["verification_verdict"] == "PASS"
    assert summary["candidate_id"]
    assert summary["candidate_component_count"] >= 10
    assert summary["candidate_dependency_closure_complete"] is False
    assert summary["candidate_binding_valid"] is True
    assert summary["evidence_validity"] == "UNKNOWN"
    assert "cal.candidate.manifested" in summary["event_types"]
    assert "cal.evidence.validity" in summary["event_types"]
    assert summary["output"]["row_count"] == 4
    assert summary["output"]["class_counts"] == {"-1": 2, "1": 2}
    assert all(summary["verification_evidence"].values())
    assert summary["ledger_valid"] is True
    assert summary["run_closure_valid"] is True
    assert summary["incomplete_runs"] == 0
    assert set(summary["output"]["dependency_hashes"]) == {"raw.csv", "prepare.py"}


def test_dvc_verifier_rejects_tampered_reported_digest(tmp_path):
    project = _project_copy(tmp_path)
    _run_dvc_repro(project)
    task = _task(project)
    output = summarize_dataset(task.inputs)
    output["sha256"] = "0" * 64
    result = DVCVerifier().verify(task, output)
    assert result.verdict is Verdict.FAIL
    assert result.evidence["sha256_matches"] is False


def test_dvc_verifier_rejects_tampered_dataset_summary(tmp_path):
    project = _project_copy(tmp_path)
    _run_dvc_repro(project)
    task = _task(project)
    output = summarize_dataset(task.inputs)
    output["row_count"] = 400
    result = DVCVerifier().verify(task, output)
    assert result.verdict is Verdict.FAIL
    assert result.evidence["row_count_matches"] is False


def test_dvc_verifier_rejects_modified_materialized_file(tmp_path):
    project = _project_copy(tmp_path)
    _run_dvc_repro(project)
    task = _task(project)
    output = summarize_dataset(task.inputs)
    dataset = project / "dataset.csv"
    original = dataset.read_bytes()
    try:
        dataset.write_bytes(original + b"2,2,1\n")
        result = DVCVerifier().verify(task, output)
    finally:
        dataset.write_bytes(original)
    assert result.verdict is Verdict.FAIL
    assert result.evidence["dvc_output_md5_matches"] is False


def test_declared_import_invalidates_dvc_cache_and_cal_evidence(tmp_path):
    project = _project_copy(tmp_path)
    pipeline = project / "dvc.yaml"
    pipeline_text = pipeline.read_text(encoding="utf-8")
    pipeline.write_text(
        pipeline_text.replace(
            '"deps": ["raw.csv", "prepare.py"]',
            '"deps": ["raw.csv", "prepare.py", "helper.py"]',
        ),
        encoding="utf-8",
    )
    _run_dvc_repro(project)
    before_lock = _load_lock(project)
    before_helper_hash = next(
        item["md5"] for item in before_lock["stages"]["prepare"]["deps"]
        if item["path"] == "helper.py"
    )
    previous = _candidate_manifest(project)
    evidence = _candidate_evidence(previous)
    before_output = (project / "dataset.csv").read_bytes()

    helper = project / "helper.py"
    helper.write_text(
        helper.read_text(encoding="utf-8") + "\n# declared dependency changed\n",
        encoding="utf-8",
    )
    result = _run_dvc_repro(project)
    after_lock = _load_lock(project)
    after_helper_hash = next(
        item["md5"] for item in after_lock["stages"]["prepare"]["deps"]
        if item["path"] == "helper.py"
    )
    assert after_helper_hash != before_helper_hash
    assert "Running stage" in result.stdout
    assert (project / "dataset.csv").read_bytes() == before_output

    current = _candidate_manifest(project)
    validity = EvidenceValidityEvaluator().evaluate(evidence, previous, current)
    assert validity.status is EvidenceValidity.STALE
    assert "source:helper.py" in validity.changed_dependencies


from cal.dependency_scan import compare_dvc_dependencies, scan_python_imports


def test_static_scanner_finds_fixture_helper_missing_from_dvc_deps(tmp_path):
    project = _project_copy(tmp_path)
    scan = scan_python_imports(project, ["prepare.py"])
    comparison = compare_dvc_dependencies(scan, ["raw.csv", "prepare.py"])
    assert "helper.py" in comparison.missing_from_dvc
    assert comparison.scan_resolved is True
    assert comparison.dependencies_match is False


def test_static_scanner_matches_fixture_when_helper_is_declared(tmp_path):
    project = _project_copy(tmp_path)
    scan = scan_python_imports(project, ["prepare.py"])
    comparison = compare_dvc_dependencies(
        scan, ["raw.csv", "prepare.py", "helper.py"]
    )
    assert comparison.missing_from_dvc == ()
    assert comparison.dependencies_match is True
