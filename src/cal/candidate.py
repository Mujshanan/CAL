"""Content-addressed identity for a computational candidate.

Candidate identity records declared component digests. It does not establish
that the inventory is complete, authentic, or semantically correct.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from .contracts import content_hash


@dataclass(frozen=True, slots=True)
class CandidateManifest:
    """Immutable digest inventory for one named candidate assurance scope."""

    components: Mapping[str, str]
    dependency_closure_complete: bool = False
    scope: str = "declared-components"

    def __post_init__(self) -> None:
        copied = dict(self.components)
        if not copied:
            raise ValueError("candidate requires at least one component digest")
        for key, digest in copied.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("component keys must be non-empty strings")
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest)
            ):
                raise ValueError(f"component {key!r} must have a lowercase SHA-256 digest")
        if not isinstance(self.dependency_closure_complete, bool):
            raise TypeError("dependency_closure_complete must be boolean")
        if not isinstance(self.scope, str) or not self.scope.strip():
            raise ValueError("scope must be a non-empty string")
        object.__setattr__(self, "components", MappingProxyType(copied))

    @property
    def candidate_id(self) -> str:
        """Stable identity of this exact declared candidate manifest."""
        return content_hash({
            "schema_version": 1,
            "scope": self.scope,
            "components": dict(self.components),
            "dependency_closure_complete": self.dependency_closure_complete,
        })

    @classmethod
    def from_files(
        cls,
        files: Mapping[str, str | Path],
        *,
        dependency_closure_complete: bool = False,
        scope: str = "declared-components",
    ) -> "CandidateManifest":
        """Build a manifest by hashing regular files under caller-chosen component keys."""
        if not files:
            raise ValueError("files must contain at least one component")
        digests: dict[str, str] = {}
        for key, path in files.items():
            source = Path(path)
            if source.is_symlink() or not source.is_file():
                raise ValueError(f"component {key!r} must be a regular, non-symlink file")
            digests[key] = hashlib.sha256(source.read_bytes()).hexdigest()
        return cls(digests, dependency_closure_complete, scope)
