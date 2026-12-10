from cal.dependency_scan import compare_dvc_dependencies, scan_python_imports


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_discovers_transitive_local_imports_and_reports_missing_dvc_dependency(tmp_path):
    _write(tmp_path / "prepare.py", "from helper import transform\n")
    _write(tmp_path / "helper.py", "from nested.ops import run\ndef transform(x): return run(x)\n")
    _write(tmp_path / "nested" / "__init__.py", "")
    _write(tmp_path / "nested" / "ops.py", "def run(x): return x\n")

    scan = scan_python_imports(tmp_path, ["prepare.py"])
    comparison = compare_dvc_dependencies(scan, ["prepare.py", "raw.csv"])

    assert scan.discovered_files == (
        "helper.py", "nested/__init__.py", "nested/ops.py", "prepare.py"
    )
    assert comparison.missing_from_dvc == (
        "helper.py", "nested/__init__.py", "nested/ops.py"
    )
    assert comparison.scan_resolved is True
    assert comparison.dependencies_match is False


def test_declared_complete_local_import_graph_has_no_missing_dependencies(tmp_path):
    _write(tmp_path / "prepare.py", "from helper import transform\n")
    _write(tmp_path / "helper.py", "def transform(x): return x\n")

    scan = scan_python_imports(tmp_path, ["prepare.py"])
    comparison = compare_dvc_dependencies(scan, ["prepare.py", "helper.py"])

    assert comparison.missing_from_dvc == ()
    assert comparison.dependencies_match is True


def test_non_literal_dynamic_import_makes_static_scan_incomplete(tmp_path):
    _write(
        tmp_path / "prepare.py",
        "import importlib\nname = get_module_name()\nimportlib.import_module(name)\n",
    )

    scan = scan_python_imports(tmp_path, ["prepare.py"])
    comparison = compare_dvc_dependencies(scan, ["prepare.py"])

    assert scan.statically_resolved is False
    assert len(scan.unresolved_dynamic_imports) == 1
    assert comparison.scan_resolved is False
    assert comparison.dependencies_match is False


def test_literal_dynamic_import_is_resolved_within_project_scope(tmp_path):
    _write(tmp_path / "prepare.py", "import importlib\nimportlib.import_module('helper')\n")
    _write(tmp_path / "helper.py", "VALUE = 1\n")

    scan = scan_python_imports(tmp_path, ["prepare.py"])

    assert scan.discovered_files == ("helper.py", "prepare.py")
    assert scan.statically_resolved is True


def test_syntax_error_fails_closed(tmp_path):
    _write(tmp_path / "prepare.py", "def broken(:\n    pass\n")

    scan = scan_python_imports(tmp_path, ["prepare.py"])

    assert scan.statically_resolved is False
    assert scan.syntax_errors == ("prepare.py: SyntaxError",)


def test_aliased_dynamic_import_is_not_silently_treated_as_complete(tmp_path):
    _write(
        tmp_path / "prepare.py",
        "from importlib import import_module as load\n"
        "load(compute_module_name())\n",
    )

    scan = scan_python_imports(tmp_path, ["prepare.py"])

    assert scan.statically_resolved is False
    assert "non-literal dynamic import" in scan.unresolved_dynamic_imports[0]


def test_resolves_relative_imports_and_package_initializers(tmp_path):
    _write(tmp_path / "pkg" / "__init__.py", "from .entry import run\n")
    _write(tmp_path / "pkg" / "entry.py", "from . import helpers\nfrom ..shared import normalize\n")
    _write(tmp_path / "pkg" / "helpers.py", "VALUE = 1\n")
    _write(tmp_path / "shared.py", "def normalize(x): return x\n")

    scan = scan_python_imports(tmp_path, ["pkg/entry.py"])

    assert scan.discovered_files == (
        "pkg/__init__.py", "pkg/entry.py", "pkg/helpers.py", "shared.py"
    )
    assert scan.statically_resolved is True


def test_detects_aliased_importlib_dynamic_import(tmp_path):
    _write(
        tmp_path / "prepare.py",
        "import importlib as il\n"
        "il.import_module(resolve_name())\n",
    )

    scan = scan_python_imports(tmp_path, ["prepare.py"])

    assert scan.statically_resolved is False
    assert "non-literal dynamic import" in scan.unresolved_dynamic_imports[0]


def test_resolves_from_package_subpackage_import(tmp_path):
    _write(tmp_path / "prepare.py", "from pkg.subpkg import helper\n")
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "subpkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "subpkg" / "helper.py", "VALUE = 1\n")

    scan = scan_python_imports(tmp_path, ["prepare.py"])

    assert scan.discovered_files == (
        "pkg/__init__.py",
        "pkg/subpkg/__init__.py",
        "pkg/subpkg/helper.py",
        "prepare.py",
    )
    assert scan.statically_resolved is True


def test_classifies_stdlib_and_allowlisted_external_imports_as_resolved(tmp_path):
    _write(tmp_path / "prepare.py", "import json\nimport numpy.linalg\n")
    scan = scan_python_imports(
        tmp_path, ["prepare.py"], external_packages=["numpy"]
    )

    assert scan.statically_resolved is True
    assert scan.unresolved_imports == ()
    assert scan.stdlib_imports == ("json",)
    assert scan.external_imports == ("numpy.linalg",)


def test_unknown_import_fails_closed_and_is_exposed_in_comparison(tmp_path):
    _write(tmp_path / "prepare.py", "import package_that_is_not_declared\n")

    scan = scan_python_imports(tmp_path, ["prepare.py"])
    comparison = compare_dvc_dependencies(scan, ["prepare.py"])

    assert scan.statically_resolved is False
    assert "unresolved import package_that_is_not_declared" in scan.unresolved_imports[0]
    assert comparison.scan_resolved is False
    assert comparison.dependencies_match is False
    assert comparison.unresolved_imports == scan.unresolved_imports


def test_ambiguous_local_import_across_roots_fails_closed(tmp_path):
    _write(tmp_path / "prepare.py", "import helper\n")
    _write(tmp_path / "src" / "helper.py", "VALUE = 'src'\n")
    _write(tmp_path / "vendor" / "helper.py", "VALUE = 'vendor'\n")

    scan = scan_python_imports(
        tmp_path,
        ["prepare.py"],
        import_roots=["src", "vendor"],
    )

    assert scan.statically_resolved is False
    assert "ambiguous local import helper" in scan.unresolved_imports[0]


def test_import_roots_find_transitive_local_modules(tmp_path):
    _write(tmp_path / "prepare.py", "from app.helpers import normalize\n")
    _write(tmp_path / "src" / "app" / "__init__.py", "")
    _write(tmp_path / "src" / "app" / "helpers.py", "def normalize(x): return x\n")

    scan = scan_python_imports(
        tmp_path, ["prepare.py"], import_roots=["src"]
    )

    assert "src/app/helpers.py" in scan.discovered_files
    assert scan.statically_resolved is True


def test_relative_import_that_escapes_package_root_fails_closed(tmp_path):
    _write(tmp_path / "pkg" / "__init__.py", "")
    _write(tmp_path / "pkg" / "entry.py", "from ...outside import value\n")

    scan = scan_python_imports(tmp_path, ["pkg/entry.py"])

    assert scan.statically_resolved is False
    assert "invalid relative import" in scan.unresolved_imports[0]


def test_package_initializer_can_be_a_scan_entrypoint(tmp_path):
    _write(tmp_path / "pkg" / "__init__.py", "from .api import run\n")
    _write(tmp_path / "pkg" / "api.py", "def run(): return 1\n")
    _write(tmp_path / "pkg" / "models" / "__init__.py", "from .item import Item\n")
    _write(tmp_path / "pkg" / "models" / "item.py", "class Item: pass\n")

    scan = scan_python_imports(tmp_path, ["pkg/__init__.py"])

    assert scan.discovered_files == (
        "pkg/__init__.py",
        "pkg/api.py",
    )
    assert scan.local_imports == ("pkg", "pkg.api")
    assert scan.statically_resolved is True


def test_local_import_through_symlinked_directory_is_not_followed(tmp_path):
    outside = tmp_path.parent / (tmp_path.name + "-outside")
    _write(outside / "helper.py", "VALUE = 1\n")
    (tmp_path / "linked").symlink_to(outside, target_is_directory=True)
    _write(tmp_path / "prepare.py", "import linked.helper\n")

    scan = scan_python_imports(tmp_path, ["prepare.py"])

    assert scan.statically_resolved is False
    assert "unresolved import linked.helper" in scan.unresolved_imports[0]
    assert not any("outside" in item for item in scan.discovered_files)
