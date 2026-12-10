"""Bounded static discovery of local Python imports for candidate inventories.

The scanner classifies imports only within explicit project roots and a
caller-supplied external-package allowlist. It is not a proof of runtime
dependency closure: dynamic behavior, data files, native libraries, import
hooks, and external services remain outside its model.
"""
from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DependencyScanResult:
    entrypoints: tuple[str, ...]
    discovered_files: tuple[str, ...]
    unresolved_dynamic_imports: tuple[str, ...]
    syntax_errors: tuple[str, ...]
    unresolved_imports: tuple[str, ...] = ()
    local_imports: tuple[str, ...] = ()
    stdlib_imports: tuple[str, ...] = ()
    external_imports: tuple[str, ...] = ()

    @property
    def statically_resolved(self) -> bool:
        return not (
            self.unresolved_dynamic_imports
            or self.syntax_errors
            or self.unresolved_imports
        )


@dataclass(frozen=True)
class DVCDependencyComparison:
    discovered_files: tuple[str, ...]
    declared_dependencies: tuple[str, ...]
    missing_from_dvc: tuple[str, ...]
    extra_in_dvc: tuple[str, ...]
    scan_resolved: bool
    unresolved_imports: tuple[str, ...] = ()

    @property
    def dependencies_match(self) -> bool:
        return self.scan_resolved and not self.missing_from_dvc


def _module_files(roots: tuple[Path, ...], module: str) -> list[Path]:
    if not module:
        return []
    relative = Path(*module.split("."))
    found: set[Path] = set()
    for root in roots:
        for candidate in (
            root / relative.with_suffix(".py"),
            root / relative / "__init__.py",
        ):
            if not candidate.is_file():
                continue
            # Do not follow symlinked files or parent directories outside the
            # declared import root when constructing the source inventory.
            current = candidate
            unsafe = False
            while current != root and root in current.parents:
                if current.is_symlink():
                    unsafe = True
                    break
                current = current.parent
            resolved = candidate.resolve()
            if unsafe or (resolved != root and root not in resolved.parents):
                continue
            found.add(resolved)
    return sorted(found)


def _include_package_initializers(
    paths: list[Path], roots: tuple[Path, ...]
) -> list[Path]:
    """Include every regular package initializer between a module and its root."""
    included = set(paths)
    for path in paths:
        source_root = next(
            (root for root in roots if path == root or root in path.parents), None
        )
        if source_root is None:
            continue
        directory = path.parent
        while directory != source_root and source_root in directory.parents:
            initializer = directory / "__init__.py"
            if initializer.is_file() and not initializer.is_symlink():
                included.add(initializer.resolve())
            directory = directory.parent
    return sorted(included)


def _relative_module(node: ast.ImportFrom, current: Path, roots: tuple[Path, ...]) -> str:
    source_root = next((root for root in roots if current == root or root in current.parents), None)
    if source_root is None:
        return ""
    module_path = current.relative_to(source_root).with_suffix("")
    package_parts = list(module_path.parent.parts)
    if node.level:
        keep = len(package_parts) - node.level + 1
        if keep < 0:
            return ""
        package_parts = package_parts[:keep]
    if node.module:
        package_parts.extend(node.module.split("."))
    return ".".join(package_parts)


class _ImportVisitor(ast.NodeVisitor):
    def __init__(self, path: Path) -> None:
        self.path = path
        self.import_nodes: list[ast.AST] = []
        self.dynamic: list[str] = []
        self.importlib_names = {"importlib"}
        self.import_function_names = {"__import__"}

    def visit_Import(self, node: ast.Import) -> None:
        self.import_nodes.append(node)
        for alias in node.names:
            if alias.name == "importlib":
                self.importlib_names.add(alias.asname or "importlib")

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.import_nodes.append(node)
        if node.module == "importlib":
            self.import_function_names.update(
                alias.asname or alias.name
                for alias in node.names if alias.name == "import_module"
            )
        if any(alias.name == "*" for alias in node.names):
            self.dynamic.append(f"{self.path}:{node.lineno}: wildcard import")

    def visit_Call(self, node: ast.Call) -> None:
        function = node.func
        is_import_call = (
            isinstance(function, ast.Name) and function.id in self.import_function_names
        ) or (
            isinstance(function, ast.Attribute)
            and function.attr == "import_module"
            and isinstance(function.value, ast.Name)
            and function.value.id in self.importlib_names
        )
        if is_import_call:
            if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
                self.dynamic.append(f"{self.path}:{node.lineno}: non-literal dynamic import")
            else:
                self.import_nodes.append(
                    ast.Import(names=[ast.alias(name=node.args[0].value)])
                )
        self.generic_visit(node)


def scan_python_imports(
    project_root: str | Path,
    entrypoints: tuple[str, ...] | list[str],
    *,
    import_roots: tuple[str, ...] | list[str] | None = None,
    external_packages: tuple[str, ...] | list[str] = (),
) -> DependencyScanResult:
    """Discover local imports; unknown or ambiguous imports fail closed.

    import_roots are project-root-relative directories searched for local
    modules. external_packages is an explicit allowlist of top-level package
    names; it is not proof that those packages are installed at runtime.
    """
    root = Path(project_root).resolve()
    if not root.is_dir():
        raise ValueError("project_root must be an existing directory")
    normalized = tuple(sorted({Path(item).as_posix() for item in entrypoints}))
    if not normalized:
        raise ValueError("at least one Python entrypoint is required")

    root_names = import_roots if import_roots is not None else [""]
    roots: list[Path] = []
    for item in root_names:
        candidate = (root / item).resolve()
        if candidate != root and root not in candidate.parents:
            raise ValueError(f"import root escapes project_root: {item}")
        if not candidate.is_dir():
            raise ValueError(f"import root must be an existing directory: {item}")
        roots.append(candidate)
    search_roots = tuple(dict.fromkeys(roots))
    external = {name.split(".")[0] for name in external_packages}
    if any(not name or not name.isidentifier() for name in external):
        raise ValueError("external package names must be valid top-level identifiers")

    pending: list[Path] = []
    for item in normalized:
        path = root / item
        if path.is_symlink() or not path.is_file() or path.suffix != ".py":
            raise ValueError(f"entrypoint must be a regular .py file inside project_root: {item}")
        resolved = path.resolve()
        if root not in resolved.parents:
            raise ValueError(f"entrypoint escapes project_root: {item}")
        pending.append(resolved)

    visited: set[Path] = set()
    dynamic: set[str] = set()
    syntax_errors: set[str] = set()
    unresolved: set[str] = set()
    local_imports: set[str] = set()
    stdlib_imports: set[str] = set()
    external_imports: set[str] = set()

    def record_import(node: ast.AST, source: Path) -> None:
        location = f"{source.relative_to(root).as_posix()}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, ast.Import):
            names = [(alias.name, False) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = _relative_module(node, source, search_roots) if node.level else (node.module or "")
            if node.level and not base:
                unresolved.add(f"{location}: invalid relative import")
                return
            names = [(base, bool(node.level))]
        else:
            return

        for name, is_relative in names:
            local = _module_files(search_roots, name)
            if len(local) > 1:
                unresolved.add(f"{location}: ambiguous local import {name}")
                continue
            if local:
                local_imports.add(name)
                pending.extend(_include_package_initializers(local, search_roots))
                if isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        if alias.name == "*":
                            continue
                        submodule = f"{name}.{alias.name}" if name else alias.name
                        candidates = _module_files(search_roots, submodule)
                        if len(candidates) > 1:
                            unresolved.add(f"{location}: ambiguous local import {submodule}")
                        elif candidates:
                            local_imports.add(submodule)
                            pending.extend(
                                _include_package_initializers(candidates, search_roots)
                            )
                continue
            top = name.split(".")[0] if name else ""
            if not is_relative and top in sys.stdlib_module_names:
                stdlib_imports.add(name)
                continue
            if not is_relative and top in external:
                external_imports.add(name)
                continue
            unresolved.add(f"{location}: unresolved import {name or '<empty>'}")

    while pending:
        path = pending.pop()
        if path in visited:
            continue
        visited.add(path)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, UnicodeError, SyntaxError) as exc:
            syntax_errors.add(f"{path.relative_to(root).as_posix()}: {type(exc).__name__}")
            continue
        visitor = _ImportVisitor(path)
        for import_node in ast.walk(tree):
            if isinstance(import_node, ast.Import):
                for alias in import_node.names:
                    if alias.name == "importlib":
                        visitor.importlib_names.add(alias.asname or "importlib")
            elif isinstance(import_node, ast.ImportFrom) and import_node.module == "importlib":
                visitor.import_function_names.update(
                    alias.asname or alias.name
                    for alias in import_node.names
                    if alias.name == "import_module"
                )
        visitor.visit(tree)
        dynamic.update(visitor.dynamic)
        for node in visitor.import_nodes:
            record_import(node, path)

    return DependencyScanResult(
        entrypoints=normalized,
        discovered_files=tuple(sorted(path.relative_to(root).as_posix() for path in visited)),
        unresolved_dynamic_imports=tuple(sorted(dynamic)),
        syntax_errors=tuple(sorted(syntax_errors)),
        unresolved_imports=tuple(sorted(unresolved)),
        local_imports=tuple(sorted(local_imports)),
        stdlib_imports=tuple(sorted(stdlib_imports)),
        external_imports=tuple(sorted(external_imports)),
    )


def compare_dvc_dependencies(
    scan: DependencyScanResult, declared_dependencies: tuple[str, ...] | list[str]
) -> DVCDependencyComparison:
    """Compare discovered local source files with DVC stage dependencies."""
    declared = tuple(sorted({Path(item).as_posix() for item in declared_dependencies}))
    discovered = scan.discovered_files
    missing = tuple(sorted(set(discovered) - set(declared)))
    extra = tuple(sorted(set(declared) - set(discovered)))
    return DVCDependencyComparison(
        discovered_files=discovered,
        declared_dependencies=declared,
        missing_from_dvc=missing,
        extra_in_dvc=extra,
        scan_resolved=scan.statically_resolved,
        unresolved_imports=scan.unresolved_imports,
    )
