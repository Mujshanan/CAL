"""Revision-closure validation and digest verification."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

from .canonical import sha256_digest

_SHA256 = re.compile(r"^[a-f0-9]{64}$")
DEFAULT_REQUIRED_TYPES = frozenset({"geometry", "mesh", "physics", "solver"})


@dataclass(frozen=True)
class ClosureValidation:
    complete: bool
    errors: tuple[str, ...]
    component_ids: frozenset[str]
    component_digests: dict[str, str]

    @property
    def valid(self) -> bool:
        return self.complete and not self.errors


def closure_payload(closure: dict[str, Any]) -> dict[str, Any]:
    """Return the digest payload, excluding the self-referential digest field."""
    return {key: value for key, value in closure.items() if key != "closure_digest"}


def compute_closure_digest(closure: dict[str, Any]) -> str:
    return sha256_digest(closure_payload(closure))


def verify_closure_digest(closure: dict[str, Any]) -> bool:
    digest = closure.get("closure_digest")
    if not isinstance(digest, dict) or digest.get("algorithm") != "SHA-256":
        return False
    supplied = digest.get("value")
    return isinstance(supplied, str) and bool(_SHA256.fullmatch(supplied)) and (
        supplied == compute_closure_digest(closure)
    )


def validate_closure(
    closure: dict[str, Any],
    required_types: Iterable[str] = DEFAULT_REQUIRED_TYPES,
) -> ClosureValidation:
    errors: list[str] = []
    if closure.get("canonicalization_profile") != "CAL-CJSON-1":
        errors.append("unsupported canonicalization profile; expected CAL-CJSON-1")
    components = closure.get("components")
    dependencies = closure.get("dependencies")
    if not isinstance(components, list):
        return ClosureValidation(False, ("components must be an array",), frozenset(), {})
    if not isinstance(dependencies, list):
        return ClosureValidation(False, ("dependencies must be an array",), frozenset(), {})

    ids: set[str] = set()
    types: set[str] = set()
    digests: dict[str, str] = {}
    for index, component in enumerate(components):
        if not isinstance(component, dict):
            errors.append(f"components[{index}] must be an object")
            continue
        component_id = component.get("component_id")
        component_type = component.get("component_type")
        digest = component.get("canonical_digest")
        if not isinstance(component_id, str) or not component_id:
            errors.append(f"components[{index}] has an invalid component_id")
            continue
        if component_id in ids:
            errors.append(f"duplicate component_id: {component_id}")
        ids.add(component_id)
        if isinstance(component_type, str):
            types.add(component_type)
        else:
            errors.append(f"component {component_id} has an invalid component_type")
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            errors.append(f"component {component_id} has an invalid SHA-256 digest")
        else:
            digests[component_id] = digest

    missing_types = set(required_types) - types
    if missing_types:
        errors.append("missing required component types: " + ", ".join(sorted(missing_types)))

    adjacency: dict[str, list[str]] = {component_id: [] for component_id in ids}
    for index, edge in enumerate(dependencies):
        if not isinstance(edge, dict):
            errors.append(f"dependencies[{index}] must be an object")
            continue
        source = edge.get("from_component_id")
        target = edge.get("to_component_id")
        if source not in ids:
            errors.append(f"dependency source is absent: {source}")
        if target not in ids:
            errors.append(f"dependency target is absent: {target}")
        if source in ids and target in ids:
            adjacency[source].append(target)

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> None:
        if node in visiting:
            errors.append(f"dependency cycle detected at component: {node}")
            return
        if node in visited:
            return
        visiting.add(node)
        for child in adjacency[node]:
            visit(child)
        visiting.remove(node)
        visited.add(node)

    for node in sorted(adjacency):
        visit(node)

    try:
        digest_valid = verify_closure_digest(closure)
    except (TypeError, ValueError):
        digest_valid = False
    if not digest_valid:
        errors.append("closure digest is missing, malformed, or does not match CAL-CJSON-1 payload")

    return ClosureValidation(
        complete=not missing_types,
        errors=tuple(dict.fromkeys(errors)),
        component_ids=frozenset(ids),
        component_digests=digests,
    )
