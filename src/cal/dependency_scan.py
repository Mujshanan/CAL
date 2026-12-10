"""Bounded static discovery of local Python imports for candidate inventories.

This scanner reports a scoped AST import graph. It is not a proof of runtime
dependency closure: dynamic behavior, data files, native libraries, import hooks,
and external services remain outside its model.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DependencyScanResult:
    entrypoints: tuple[str, ...]
    discovered_files: tuple[str, ...]
    unresolved_dynamic_imports: tuple[str, ...]
    syntax_errors: tuple[str, ...]

    @property
    def statically_resolved(self) -> bool:
        return not self.unresolved_dynamic_imports and not self.syntax_errors


@dataclass(frozen=True)
class DVCDependencyComparison:
    discovered_files: tuple[str, ...]
    declared_dependencies: tuple[str, ...]
    missing_from_dvc: tuple[str, ...]
    extra_in_dvc: tuple[str, ...]
    scan_resolved: bool

    @property
    def dependencies_match(self) -> bool:
        return self.scan_resolved and not self.missing_from_dvc


def _module_files(root: Path, module: str) -> list[Path]:
    if not module:
        return []
    relative = Path(*module.split("."))
    candidates = [root / relative.with_suffix(".py")]
    parts = relative.parts
    candidates.extend(
        root.joinpath(*parts[:index]) / "__init__.py"
        for index in range(1, len(parts))
    )
    candidates.append(root / relative / "__init__.py")
    return [
        candidate for candidate in candidates
        if candidate.is_file() and not candidate.is_symlink()
    ]


def _resolve_import(node: ast.AST, current: Path, root: Path) -> list[Path]:
    modules: list[str] = []
    if isinstance(node, ast.Import):
        modules.extend(alias.name for alias in node.names)
    elif isinstance(node, ast.ImportFrom):
        current_module = current.relative_to(root).with_suffix("")
        if current_module.name == "__init__":
            package_parts = list(current_module.parent.parts)
        else:
            package_parts = list(current_module.parts[:-1])
        if node.level:
            keep = max(0, len(package_parts) - node.level + 1)
            package_parts = package_parts[:keep]
        if node.module:
            modules.append(".".join(package_parts + node.module.split(".")))
        else:
            modules.append(".".join(package_parts))
        base = modules[-1]
        for alias in node.names:
            if alias.name != "*":
                modules.append(".".join(part for part in (base, alias.name) if part))
    resolved: set[Path] = set()
    for name in modules:
        resolved.update(_module_files(root, name))
    return sorted(resolved)


class _ImportVisitor(ast.NodeVisitor):
    def __init__(self, path: Path, root: Path) -> None:
        self.path = path
        self.root = root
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
    project_root: str | Path, entrypoints: tuple[str, ...] | list[str]
) -> DependencyScanResult:
    """Discover local .py imports reachable from explicitly scoped entrypoints."""
    root = Path(project_root).resolve()
    if not root.is_dir():
        raise ValueError("project_root must be an existing directory")
    normalized = tuple(sorted({Path(item).as_posix() for item in entrypoints}))
    if not normalized:
        raise ValueError("at least one Python entrypoint is required")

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
        visitor = _ImportVisitor(path, root)
        # Resolve import aliases before visiting calls so the result does not
        # depend on AST traversal order or on whether imports appear first.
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
            pending.extend(_resolve_import(node, path, root))

    return DependencyScanResult(
        entrypoints=normalized,
        discovered_files=tuple(sorted(path.relative_to(root).as_posix() for path in visited)),
        unresolved_dynamic_imports=tuple(sorted(dynamic)),
        syntax_errors=tuple(sorted(syntax_errors)),
    )


def compare_dvc_dependencies(
    scan: DependencyScanResult, declared_dependencies: tuple[str, ...] | list[str]
) -> DVCDependencyComparison:
    """Compare statically discovered local source files with DVC stage deps."""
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
    )
