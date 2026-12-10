from cal.candidate import CandidateManifest
from cal.dependency_scan import scan_python_imports


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_candidate_cannot_claim_complete_when_imported_helper_is_missing_from_dvc(tmp_path):
    _write(tmp_path / "prepare.py", "from helper import transform\n")
    _write(tmp_path / "helper.py", "def transform(x): return x\n")
    _write(tmp_path / "raw.csv", "x,y\n1,2\n")
    scan = scan_python_imports(tmp_path, ["prepare.py"])

    candidate = CandidateManifest.from_dependency_scan(
        tmp_path,
        scan,
        ["raw.csv", "prepare.py"],
        additional_files={"data:raw.csv": tmp_path / "raw.csv"},
        scope="dvc-stage",
        scope_attested=True,
    )

    assert candidate.dependency_closure_complete is False
    assert "source:helper.py" in candidate.components


def test_candidate_can_claim_bounded_static_coverage_only_after_clean_scan_and_attestation(tmp_path):
    _write(tmp_path / "prepare.py", "from helper import transform\n")
    _write(tmp_path / "helper.py", "def transform(x): return x\n")
    _write(tmp_path / "raw.csv", "x,y\n1,2\n")
    scan = scan_python_imports(tmp_path, ["prepare.py"])

    candidate = CandidateManifest.from_dependency_scan(
        tmp_path,
        scan,
        ["raw.csv", "prepare.py", "helper.py"],
        additional_files={"data:raw.csv": tmp_path / "raw.csv"},
        scope="dvc-stage",
        scope_attested=True,
    )

    assert candidate.dependency_closure_complete is True
    assert set(candidate.components) == {
        "source:prepare.py", "source:helper.py", "data:raw.csv"
    }


def test_candidate_remains_incomplete_without_scope_attestation(tmp_path):
    _write(tmp_path / "prepare.py", "VALUE = 1\n")
    scan = scan_python_imports(tmp_path, ["prepare.py"])

    candidate = CandidateManifest.from_dependency_scan(
        tmp_path, scan, ["prepare.py"], scope="dvc-stage"
    )

    assert candidate.dependency_closure_complete is False


def test_candidate_remains_incomplete_for_unresolved_dynamic_import(tmp_path):
    _write(
        tmp_path / "prepare.py",
        "import importlib\nimportlib.import_module(resolve_name())\n",
    )
    scan = scan_python_imports(tmp_path, ["prepare.py"])

    candidate = CandidateManifest.from_dependency_scan(
        tmp_path, scan, ["prepare.py"], scope="dvc-stage", scope_attested=True
    )

    assert candidate.dependency_closure_complete is False


def test_candidate_remains_incomplete_for_unknown_import_even_with_scope_attestation(tmp_path):
    _write(tmp_path / "prepare.py", "import undeclared_external_package\\n")
    scan = scan_python_imports(tmp_path, ["prepare.py"])

    candidate = CandidateManifest.from_dependency_scan(
        tmp_path,
        scan,
        ["prepare.py"],
        scope="dvc-stage",
        scope_attested=True,
    )

    assert scan.statically_resolved is False
    assert candidate.dependency_closure_complete is False
