"""Signed, portable provider-state backups and fail-closed restore (CAL-019).

The manifest signature authenticates the backup statement. Anti-rollback on
restore additionally requires an independently retained manifest digest/sequence.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .anchoring import Ed25519Signer, _key_id
from .contracts import canonical_json, content_hash
from .provider_service import _policy_from_payload


class ProviderBackupRejected(ValueError):
    """A provider backup fails integrity, signature, identity or freshness checks."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


@dataclass(frozen=True, slots=True)
class ProviderBackupManifest:
    schema_version: int
    provider_id: str
    backup_sequence: int
    database_sha256: str
    active_policy_epoch: int
    active_policy_digest: str
    command_count: int
    previous_manifest_digest: str | None
    created_at: str
    key_id: str
    signature: str
    manifest_digest: str

    def unsigned_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "algorithm": "Ed25519",
            "provider_id": self.provider_id,
            "backup_sequence": self.backup_sequence,
            "database_sha256": self.database_sha256,
            "active_policy_epoch": self.active_policy_epoch,
            "active_policy_digest": self.active_policy_digest,
            "command_count": self.command_count,
            "previous_manifest_digest": self.previous_manifest_digest,
            "created_at": self.created_at,
            "key_id": self.key_id,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.unsigned_payload(), "signature": self.signature,
                "manifest_digest": self.manifest_digest}


def _inspect_database(path: Path, expected_provider_id: str | None = None) -> tuple[str, int, str, int]:
    if not path.is_file() or path.stat().st_size == 0:
        raise ProviderBackupRejected("provider database is missing or empty")
    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    try:
        with sqlite3.connect(uri, uri=True) as connection:
            check = connection.execute("PRAGMA integrity_check").fetchone()
            if not check or check[0] != "ok":
                raise ProviderBackupRejected("SQLite integrity_check failed")
            row = connection.execute(
                "SELECT provider_id, policy_json, policy_digest FROM provider_state WHERE singleton = 1"
            ).fetchone()
            if row is None:
                raise ProviderBackupRejected("provider policy state is missing")
            provider_id, policy_json, policy_digest = row
            if expected_provider_id is not None and provider_id != expected_provider_id:
                raise ProviderBackupRejected("provider database identity mismatch")
            policy = _policy_from_payload(json.loads(policy_json))
            if policy.digest != policy_digest:
                raise ProviderBackupRejected("provider policy payload/digest mismatch")
            count = connection.execute("SELECT COUNT(*) FROM provider_commands").fetchone()[0]
            return provider_id, policy.epoch, policy.digest, count
    except ProviderBackupRejected:
        raise
    except (sqlite3.Error, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ProviderBackupRejected(f"provider database could not be verified: {exc}") from exc


def create_provider_backup(
    database: str | Path,
    backup_path: str | Path,
    manifest_path: str | Path,
    *,
    provider_id: str,
    signer: Ed25519Signer,
    backup_sequence: int,
    previous_manifest_digest: str | None = None,
) -> ProviderBackupManifest:
    """Create a consistent SQLite snapshot and signed sidecar manifest.

    Output paths must be new. Sequence monotonicity is an operator/external
    anchor obligation; this function cannot prevent a signer from reusing a
    sequence after losing its external state.
    """
    source, target, manifest_file = Path(database), Path(backup_path), Path(manifest_path)
    if isinstance(backup_sequence, bool) or not isinstance(backup_sequence, int) or backup_sequence < 1:
        raise ValueError("backup_sequence must be a positive integer")
    if backup_sequence > 1 and not previous_manifest_digest:
        raise ValueError("non-genesis backup requires previous_manifest_digest")
    if previous_manifest_digest is not None and (
        len(previous_manifest_digest) != 64
        or any(c not in "0123456789abcdef" for c in previous_manifest_digest)
    ):
        raise ValueError("previous_manifest_digest must be a lowercase SHA-256 digest")
    if source.resolve() in (target.resolve(), manifest_file.resolve()):
        raise ValueError("backup outputs must differ from the source database")
    if target.resolve() == manifest_file.resolve():
        raise ValueError("backup database and manifest outputs must be different paths")
    if target.exists() or manifest_file.exists():
        raise FileExistsError("backup database and manifest paths must not already exist")
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest_file.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=".cal019-db-", dir=target.parent)
    os.close(fd)
    temporary_db = Path(temporary_name)
    try:
        with sqlite3.connect(f"file:{source.resolve().as_posix()}?mode=ro", uri=True) as src:
            with sqlite3.connect(temporary_db) as dst:
                src.backup(dst)
                dst.execute("PRAGMA integrity_check")
        provider, epoch, policy_digest, command_count = _inspect_database(temporary_db, provider_id)
        db_digest = _sha256(temporary_db)
        unsigned = {
            "schema_version": 1, "algorithm": "Ed25519",
            "provider_id": provider, "backup_sequence": backup_sequence,
            "database_sha256": db_digest, "active_policy_epoch": epoch,
            "active_policy_digest": policy_digest, "command_count": command_count,
            "previous_manifest_digest": previous_manifest_digest, "created_at": _now(),
            "key_id": signer.key_id,
        }
        signature = _b64(signer.sign(canonical_json(unsigned).encode("utf-8")))
        digest = content_hash({"manifest": unsigned, "signature": signature})
        manifest = ProviderBackupManifest(
            1, provider, backup_sequence, db_digest, epoch, policy_digest,
            command_count, previous_manifest_digest, unsigned["created_at"],
            signer.key_id, signature, digest,
        )
        # The database is published first; an interrupted pair is incomplete and unusable.
        with temporary_db.open("rb+") as stream:
            os.fsync(stream.fileno())
        os.replace(temporary_db, target)
        temp_manifest = manifest_file.with_name(manifest_file.name + ".tmp")
        with temp_manifest.open("x", encoding="utf-8") as stream:
            stream.write(canonical_json(manifest.to_dict()))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_manifest, manifest_file)
        return manifest
    finally:
        if temporary_db.exists():
            temporary_db.unlink()


def verify_provider_backup(
    backup_path: str | Path,
    manifest_path: str | Path,
    *,
    trusted_backup_keys: Mapping[str, bytes],
    expected_provider_id: str | None = None,
) -> ProviderBackupManifest:
    backup, manifest_file = Path(backup_path), Path(manifest_path)
    try:
        data = json.loads(manifest_file.read_text(encoding="utf-8"))
        unsigned = {key: data[key] for key in (
            "schema_version", "algorithm", "provider_id", "backup_sequence",
            "database_sha256", "active_policy_epoch", "active_policy_digest",
            "command_count", "previous_manifest_digest", "created_at", "key_id")}
        public = trusted_backup_keys.get(str(unsigned["key_id"]))
        if unsigned["schema_version"] != 1 or unsigned["algorithm"] != "Ed25519":
            raise ProviderBackupRejected("unsupported backup manifest schema or algorithm")
        if (isinstance(unsigned["backup_sequence"], bool)
                or not isinstance(unsigned["backup_sequence"], int)
                or unsigned["backup_sequence"] < 1):
            raise ProviderBackupRejected("backup sequence must be a positive integer")
        if (isinstance(unsigned["active_policy_epoch"], bool)
                or not isinstance(unsigned["active_policy_epoch"], int)
                or unsigned["active_policy_epoch"] < 0):
            raise ProviderBackupRejected("active policy epoch must be a non-negative integer")
        if (isinstance(unsigned["command_count"], bool)
                or not isinstance(unsigned["command_count"], int)
                or unsigned["command_count"] < 0):
            raise ProviderBackupRejected("command count must be a non-negative integer")
        if (not isinstance(unsigned["provider_id"], str) or not unsigned["provider_id"].strip()
                or len(unsigned["database_sha256"]) != 64
                or any(c not in "0123456789abcdef" for c in unsigned["database_sha256"])):
            raise ProviderBackupRejected("backup provider identity or database digest is invalid")
        if public is None or len(public) != 32 or _key_id(public) != unsigned["key_id"]:
            raise ProviderBackupRejected("backup signing key is not trusted or has wrong fingerprint")
        Ed25519PublicKey.from_public_bytes(public).verify(
            base64.b64decode(data["signature"], validate=True),
            canonical_json(unsigned).encode("utf-8"),
        )
        digest = content_hash({"manifest": unsigned, "signature": data["signature"]})
        if digest != data["manifest_digest"]:
            raise ProviderBackupRejected("backup manifest digest mismatch")
        if expected_provider_id is not None and unsigned["provider_id"] != expected_provider_id:
            raise ProviderBackupRejected("backup manifest provider identity mismatch")
        if _sha256(backup) != unsigned["database_sha256"]:
            raise ProviderBackupRejected("backup database SHA-256 mismatch")
        provider, epoch, policy_digest, command_count = _inspect_database(
            backup, unsigned["provider_id"]
        )
        if (provider, epoch, policy_digest, command_count) != (
            unsigned["provider_id"], unsigned["active_policy_epoch"],
            unsigned["active_policy_digest"], unsigned["command_count"],
        ):
            raise ProviderBackupRejected("backup manifest does not match verified database state")
        return ProviderBackupManifest(
            1, provider, unsigned["backup_sequence"], unsigned["database_sha256"],
            epoch, policy_digest, command_count, unsigned["previous_manifest_digest"],
            unsigned["created_at"], unsigned["key_id"], data["signature"], digest,
        )
    except ProviderBackupRejected:
        raise
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError,
            InvalidSignature) as exc:
        raise ProviderBackupRejected(f"provider backup verification failed: {exc}") from exc


def restore_provider_backup(
    backup_path: str | Path,
    manifest_path: str | Path,
    destination: str | Path,
    *,
    trusted_backup_keys: Mapping[str, bytes],
    expected_manifest_digest: str,
    minimum_backup_sequence: int,
    expected_provider_id: str | None = None,
) -> ProviderBackupManifest:
    """Restore only the externally pinned latest backup; never overwrite a destination.

    expected_manifest_digest and minimum_backup_sequence must come from an
    independently retained monotonic authority, not from the backup package.
    """
    if (not isinstance(expected_manifest_digest, str) or len(expected_manifest_digest) != 64
            or any(c not in "0123456789abcdef" for c in expected_manifest_digest)):
        raise ValueError("a lowercase externally retained expected_manifest_digest is required")
    if (isinstance(minimum_backup_sequence, bool)
            or not isinstance(minimum_backup_sequence, int) or minimum_backup_sequence < 1):
        raise ValueError("minimum_backup_sequence must be a positive integer")
    manifest = verify_provider_backup(
        backup_path, manifest_path, trusted_backup_keys=trusted_backup_keys,
        expected_provider_id=expected_provider_id,
    )
    if manifest.backup_sequence < minimum_backup_sequence:
        raise ProviderBackupRejected("stale backup rejected by external minimum sequence")
    if manifest.manifest_digest != expected_manifest_digest:
        raise ProviderBackupRejected("backup is not the externally pinned latest manifest")
    target = Path(destination)
    if target.exists():
        raise FileExistsError("restore destination already exists; refusing to overwrite")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=".cal019-restore-", dir=target.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        with Path(backup_path).open("rb") as src, temporary.open("wb") as dst:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        _inspect_database(temporary, expected_provider_id)
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return manifest
