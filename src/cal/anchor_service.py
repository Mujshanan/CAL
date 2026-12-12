"""Independent SQLite-backed anchor service and pinned HTTPS client for CAL-012.

Deploy the service database and process separately from the CAL ledger host.
SQLite here is durable service state, not WORM storage.
"""
from __future__ import annotations

import argparse
import base64
import ipaddress
import json
import math
import os
import secrets
import sqlite3
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .ledger import EvidenceLedger
from .anchoring import (
    AnchorReceipt,
    Ed25519Signer,
    EvidenceExport,
    LedgerCheckpoint,
    _key_id,
    verify_anchor_receipt,
)
from .contracts import canonical_json


class AnchorRejected(ValueError):
    """A checkpoint violates trust, continuity, monotonicity or policy."""


class AnchorUnavailable(ConnectionError):
    """The external anchor could not be reached or did not return valid data."""


class RollbackDetected(AnchorRejected):
    """A recovery export is not exactly the latest independently anchored head."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _checkpoint_from_dict(data: Mapping[str, Any]) -> LedgerCheckpoint:
    return LedgerCheckpoint(
        schema_version=data["schema_version"],
        head_sequence=data["head_sequence"],
        head_hash=data["head_hash"],
        event_count=data["event_count"],
        issued_at=data["issued_at"],
        key_id=data["key_id"],
        signature=data["signature"],
        checkpoint_hash=data["checkpoint_hash"],
    )


def _receipt_from_dict(data: Mapping[str, Any]) -> AnchorReceipt:
    return AnchorReceipt(
        schema_version=data["schema_version"],
        provider_id=data["provider_id"],
        checkpoint_hash=data["checkpoint_hash"],
        head_sequence=data["head_sequence"],
        head_hash=data["head_hash"],
        anchored_at=data["anchored_at"],
        key_id=data["key_id"],
        signature=data["signature"],
    )


class AnchorStore:
    """One-ledger-stream anchor store; place its database on a separate host/account."""

    def __init__(self, path: str | Path, *, provider_id: str, signer: Ed25519Signer):
        if not provider_id.strip():
            raise ValueError("provider_id must not be empty")
        self.path = str(path)
        self.provider_id = provider_id
        self.signer = signer
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, timeout=10, isolation_level=None,
                                   check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA busy_timeout = 10000")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS anchor_records (
                head_sequence INTEGER PRIMARY KEY,
                checkpoint_hash TEXT NOT NULL UNIQUE,
                head_hash TEXT NOT NULL,
                checkpoint_json TEXT NOT NULL,
                receipt_json TEXT NOT NULL,
                retained_at TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS anchor_records_no_update
            BEFORE UPDATE ON anchor_records
            BEGIN SELECT RAISE(ABORT, 'anchor records are append-only'); END;
            CREATE TRIGGER IF NOT EXISTS anchor_records_no_delete
            BEFORE DELETE ON anchor_records
            BEGIN SELECT RAISE(ABORT, 'anchor records are append-only'); END;
        """)

    def close(self) -> None:
        self._db.close()

    def latest(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT checkpoint_json, receipt_json FROM anchor_records "
                "ORDER BY head_sequence DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        return {"checkpoint": json.loads(row["checkpoint_json"]),
                "receipt": json.loads(row["receipt_json"])}

    def get(self, checkpoint_hash: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT checkpoint_json, receipt_json FROM anchor_records "
                "WHERE checkpoint_hash = ?", (checkpoint_hash,)
            ).fetchone()
        if row is None:
            return None
        return {"checkpoint": json.loads(row["checkpoint_json"]),
                "receipt": json.loads(row["receipt_json"])}

    def publish_export(
        self,
        raw_export: bytes,
        *,
        trusted_signing_keys: Mapping[str, bytes],
        revoked_signing_key_ids: frozenset[str] = frozenset(),
    ) -> AnchorReceipt:
        verification = EvidenceExport.verify(raw_export, trusted_signing_keys)
        if not verification.valid:
            raise AnchorRejected("evidence export failed verification: " +
                                 "; ".join(verification.errors))
        try:
            document = json.loads(raw_export.decode("utf-8"))
            checkpoint_data = document["checkpoint"]
            checkpoint = _checkpoint_from_dict(checkpoint_data)
            events = document["events"]
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
            raise AnchorRejected(f"malformed evidence export: {exc}") from exc
        if checkpoint.key_id in revoked_signing_key_ids:
            raise AnchorRejected("checkpoint signing key is revoked or suspended")
        if checkpoint.head_sequence != len(events):
            raise AnchorRejected("checkpoint does not cover the complete exported history")
        if document.get("anchor_receipt") is not None:
            raise AnchorRejected("submit an export without an earlier anchor receipt")

        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                prior_receipt = self._db.execute(
                    "SELECT receipt_json, checkpoint_json FROM anchor_records WHERE checkpoint_hash = ?",
                    (checkpoint.checkpoint_hash,),
                ).fetchone()
                if prior_receipt is not None:
                    if prior_receipt["checkpoint_json"] != canonical_json(checkpoint.to_dict()):
                        raise AnchorRejected("checkpoint hash collision or inconsistent stored checkpoint")
                    self._db.execute("COMMIT")
                    return _receipt_from_dict(json.loads(prior_receipt["receipt_json"]))
                latest = self._db.execute(
                    "SELECT * FROM anchor_records ORDER BY head_sequence DESC LIMIT 1"
                ).fetchone()
                if latest is not None:
                    if checkpoint.head_sequence == latest["head_sequence"]:
                        if checkpoint.checkpoint_hash == latest["checkpoint_hash"]:
                            self._db.execute("COMMIT")
                            return _receipt_from_dict(json.loads(latest["receipt_json"]))
                        raise AnchorRejected("same sequence presented with a different checkpoint")
                    if checkpoint.head_sequence < latest["head_sequence"]:
                        raise AnchorRejected("stale checkpoint rejected; anchor head cannot move backwards")
                    prior_sequence = latest["head_sequence"]
                    if prior_sequence == 0:
                        expected_prior_hash = "0" * 64
                    else:
                        expected_prior_hash = events[prior_sequence - 1]["event_hash"]
                    if expected_prior_hash != latest["head_hash"]:
                        raise AnchorRejected("new export does not extend the previously anchored event chain")

                receipt = AnchorReceipt.create(checkpoint, self.provider_id, self.signer)
                checkpoint_json = canonical_json(checkpoint.to_dict())
                receipt_json = canonical_json(receipt.to_dict())
                self._db.execute(
                    "INSERT INTO anchor_records "
                    "(head_sequence, checkpoint_hash, head_hash, checkpoint_json, receipt_json, retained_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (checkpoint.head_sequence, checkpoint.checkpoint_hash, checkpoint.head_hash,
                     checkpoint_json, receipt_json, _utc_now()),
                )
                self._db.execute("COMMIT")
                return receipt
            except Exception:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise


class AnchorHTTPClient:
    """HTTPS-only client with explicit provider-key pin and bearer authentication."""

    def __init__(
        self,
        base_url: str,
        *,
        provider_id: str,
        pinned_provider_public_key: bytes,
        bearer_token: str,
        additional_pinned_provider_public_keys: Mapping[str, bytes] | None = None,
        timeout: float = 10.0,
        opener: Any = urlopen,
    ):
        parsed = urlparse(base_url)
        if (parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password
                or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
            raise ValueError("anchor URL must be a clean HTTPS origin without embedded credentials")
        if len(pinned_provider_public_key) != 32:
            raise ValueError("pinned provider public key must be 32 bytes")
        if not provider_id.strip() or not bearer_token or "\r" in bearer_token or "\n" in bearer_token:
            raise ValueError("provider_id and a single-line bearer token are required")
        if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a finite positive number")
        self.base_url = base_url.rstrip("/")
        self.provider_id = provider_id
        self.pinned_provider_public_key = pinned_provider_public_key
        self.pinned_provider_key_id = _key_id(pinned_provider_public_key)
        keyring = dict(additional_pinned_provider_public_keys or {})
        keyring[self.pinned_provider_key_id] = pinned_provider_public_key
        for key_id, public_key in keyring.items():
            if not isinstance(public_key, bytes) or len(public_key) != 32 or _key_id(public_key) != key_id:
                raise ValueError("every additional provider pin must be a 32-byte key with its matching fingerprint")
        self.pinned_provider_public_keys = dict(keyring)
        self.bearer_token = bearer_token
        self.timeout = timeout
        self._opener = opener

    def _request(self, path: str, *, method: str = "GET",
                 body: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
        data = canonical_json(dict(body)).encode("utf-8") if body is not None else None
        request = Request(
            self.base_url + path, data=data, method=method,
            headers={"Authorization": f"Bearer {self.bearer_token}",
                     "Accept": "application/json", "Content-Type": "application/json"},
        )
        try:
            with self._opener(request, timeout=self.timeout) as response:
                payload = response.read(65_537)
                if len(payload) > 65_536:
                    raise AnchorUnavailable("anchor service response exceeds 64 KiB")
                if response.status == 404:
                    return None
                decoded = json.loads(payload.decode("utf-8"))
                if not isinstance(decoded, dict):
                    raise ValueError("anchor response must be a JSON object")
                return decoded
        except HTTPError as exc:
            if exc.code == 404:
                return None
            detail = exc.read(2048).decode("utf-8", errors="replace")
            raise AnchorRejected(f"anchor service returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise AnchorUnavailable(f"anchor service request failed: {exc}") from exc

    def publish_export(self, raw_export: bytes) -> AnchorReceipt:
        response = self._request(
            "/v1/checkpoints", method="POST",
            body={"evidence_export_b64": base64.b64encode(raw_export).decode("ascii")},
        )
        if response is None or "receipt" not in response:
            raise AnchorUnavailable("anchor service response omitted receipt")
        receipt = _receipt_from_dict(response["receipt"])
        checkpoint = _checkpoint_from_dict(response["checkpoint"])
        valid, errors = verify_anchor_receipt(
            receipt, checkpoint, self.pinned_provider_public_keys
        )
        if not valid or receipt.provider_id != self.provider_id:
            raise AnchorRejected("provider identity/signature check failed: " + "; ".join(errors))
        return receipt

    def latest(self) -> dict[str, Any] | None:
        response = self._request("/v1/latest")
        if response is None:
            return None
        checkpoint = _checkpoint_from_dict(response["checkpoint"])
        receipt = _receipt_from_dict(response["receipt"])
        valid, errors = verify_anchor_receipt(
            receipt, checkpoint, self.pinned_provider_public_keys
        )
        if not valid or receipt.provider_id != self.provider_id:
            raise AnchorRejected("latest anchor receipt failed verification: " + "; ".join(errors))
        return {"checkpoint": checkpoint.to_dict(), "receipt": receipt.to_dict()}

    def get(self, checkpoint_hash: str) -> dict[str, Any] | None:
        if len(checkpoint_hash) != 64 or any(
            character not in "0123456789abcdef" for character in checkpoint_hash
        ):
            raise ValueError("checkpoint_hash must be a lowercase SHA-256 digest")
        response = self._request("/v1/checkpoints/" + checkpoint_hash)
        if response is None:
            return None
        checkpoint = _checkpoint_from_dict(response["checkpoint"])
        receipt = _receipt_from_dict(response["receipt"])
        valid, errors = verify_anchor_receipt(
            receipt, checkpoint, self.pinned_provider_public_keys
        )
        if not valid or receipt.provider_id != self.provider_id:
            raise AnchorRejected("anchor receipt failed verification: " + "; ".join(errors))
        return {"checkpoint": checkpoint.to_dict(), "receipt": receipt.to_dict()}


def make_anchor_handler(
    store: AnchorStore,
    *,
    trusted_signing_keys: Mapping[str, bytes],
    bearer_token: str,
    revoked_signing_key_ids: frozenset[str] = frozenset(),
) -> type[BaseHTTPRequestHandler]:
    """Create a minimal handler; terminate TLS at a separately managed reverse proxy."""
    if not bearer_token:
        raise ValueError("bearer_token must not be empty")

    class Handler(BaseHTTPRequestHandler):
        server_version = "CALAnchor/0.12"

        def _send(self, status: int, body: Mapping[str, Any]) -> None:
            raw = canonical_json(dict(body)).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _authorized(self) -> bool:
            supplied = self.headers.get("Authorization", "")
            expected = f"Bearer {bearer_token}"
            if not secrets.compare_digest(supplied, expected):
                self._send(401, {"error": "unauthorized"})
                return False
            return True

        def do_GET(self) -> None:
            if not self._authorized():
                return
            if self.path == "/v1/latest":
                result = store.latest()
                self._send(200 if result else 404, result or {"error": "no checkpoints"})
                return
            prefix = "/v1/checkpoints/"
            if self.path.startswith(prefix):
                result = store.get(self.path[len(prefix):])
                self._send(200 if result else 404, result or {"error": "not found"})
                return
            self._send(404, {"error": "not found"})

        def do_POST(self) -> None:
            if not self._authorized():
                return
            if self.path != "/v1/checkpoints":
                self._send(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 64 * 1024 * 1024:
                    raise ValueError("request body length is invalid or exceeds 64 MiB")
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                encoded = body["evidence_export_b64"]
                raw = base64.b64decode(encoded, validate=True)
                receipt = store.publish_export(
                    raw, trusted_signing_keys=trusted_signing_keys,
                    revoked_signing_key_ids=revoked_signing_key_ids,
                )
                checkpoint = json.loads(raw.decode("utf-8"))["checkpoint"]
                self._send(200, {"checkpoint": checkpoint, "receipt": receipt.to_dict()})
            except AnchorRejected as exc:
                self._send(409, {"error": str(exc)})
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                self._send(400, {"error": str(exc)})
            except sqlite3.Error:
                self._send(500, {"error": "internal anchor service error"})

        def log_message(self, format: str, *args: Any) -> None:
            return

    return Handler


def serve_anchor_store(
    store: AnchorStore,
    *,
    host: str,
    port: int,
    trusted_signing_keys: Mapping[str, bytes],
    bearer_token: str,
    revoked_signing_key_ids: frozenset[str] = frozenset(),
) -> ThreadingHTTPServer:
    """Build a server for a TLS-terminating proxy; bind loopback/private interface only."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise ValueError("bind using an explicit loopback/private IP address") from exc
    if address.is_unspecified or not (address.is_loopback or address.is_private):
        raise ValueError("bind to loopback/private interface behind a TLS-terminating proxy")
    server = ThreadingHTTPServer(
        (host, port),
        make_anchor_handler(store, trusted_signing_keys=trusted_signing_keys,
                            bearer_token=bearer_token,
                            revoked_signing_key_ids=revoked_signing_key_ids),
    )
    return server


def verify_recovery_export(
    raw_export: bytes,
    anchor_client: AnchorHTTPClient,
    *,
    trusted_signing_keys: Mapping[str, bytes],
    revoked_signing_key_ids: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Accept only an export whose signed head exactly matches the latest external anchor."""
    try:
        document = json.loads(raw_export.decode("utf-8"))
        checkpoint = _checkpoint_from_dict(document["checkpoint"])
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise AnchorRejected(f"malformed recovery export: {exc}") from exc
    provider_keys = None
    if document.get("anchor_receipt") is not None:
        provider_keys = {
            anchor_client.pinned_provider_key_id: anchor_client.pinned_provider_public_key
        }
    verification = EvidenceExport.verify(
        raw_export, trusted_signing_keys, trusted_provider_keys=provider_keys
    )
    if not verification.valid:
        raise AnchorRejected("recovery export failed offline verification: " +
                             "; ".join(verification.errors))
    if verification.checkpoint_hash is None:
        raise AnchorRejected("recovery export has no checkpoint")
    if checkpoint.key_id in revoked_signing_key_ids:
        raise AnchorRejected("recovery export checkpoint signer is revoked or suspended")
    latest = anchor_client.latest()
    if latest is None:
        raise AnchorRejected("no independent anchor exists; recovery cannot establish trusted head")
    anchored_checkpoint = latest["checkpoint"]
    if (
        checkpoint.checkpoint_hash != anchored_checkpoint["checkpoint_hash"]
        or checkpoint.head_sequence != anchored_checkpoint["head_sequence"]
        or checkpoint.head_hash != anchored_checkpoint["head_hash"]
    ):
        raise RollbackDetected(
            "recovery export is not the latest independently anchored checkpoint; "
            "older, divergent and not-yet-anchored heads are rejected"
        )
    embedded_receipt = document.get("anchor_receipt")
    if embedded_receipt is not None and embedded_receipt != latest["receipt"]:
        raise AnchorRejected("exported anchor receipt does not match the latest retained provider receipt")
    valid, errors = verify_anchor_receipt(
        latest["receipt"], anchored_checkpoint,
        {anchor_client.pinned_provider_key_id: anchor_client.pinned_provider_public_key},
    )
    if not valid:
        raise AnchorRejected("retained external receipt is invalid: " + "; ".join(errors))
    return {"verification": verification, "checkpoint": checkpoint.to_dict(),
            "receipt": latest["receipt"]}


def main() -> None:
    """Run the reference service behind a TLS-terminating reverse proxy."""
    parser = argparse.ArgumentParser(description="Run a CAL independent evidence-anchor service")
    parser.add_argument("--database", required=True, help="separate durable SQLite database path")
    parser.add_argument("--provider-id", required=True)
    parser.add_argument("--signing-seed-file", required=True, help="32-byte raw or base64 Ed25519 seed")
    parser.add_argument("--trusted-keys-file", required=True, help="JSON map: key-id to base64 public key")
    parser.add_argument("--bearer-token-file", required=True)
    parser.add_argument("--revoked-keys-file", help="optional JSON array of revoked signer key IDs")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    seed_content = Path(args.signing_seed_file).read_bytes()
    if len(seed_content) != 32:
        try:
            seed_content = base64.b64decode(seed_content.strip(), validate=True)
        except ValueError as exc:
            raise SystemExit("signing seed file must contain 32 raw bytes or base64") from exc
    if len(seed_content) != 32:
        raise SystemExit("decoded Ed25519 signing seed must be exactly 32 bytes")
    token = Path(args.bearer_token_file).read_text(encoding="utf-8").strip()
    if not token:
        raise SystemExit("bearer token file is empty")
    encoded_keys = json.loads(Path(args.trusted_keys_file).read_text(encoding="utf-8"))
    trusted_keys = {key_id: base64.b64decode(value, validate=True)
                    for key_id, value in encoded_keys.items()}
    revoked = (frozenset(json.loads(Path(args.revoked_keys_file).read_text(encoding="utf-8")))
               if args.revoked_keys_file else frozenset())
    signer = Ed25519Signer.from_private_bytes(seed_content)
    store = AnchorStore(args.database, provider_id=args.provider_id, signer=signer)
    server = serve_anchor_store(
        store, host=args.host, port=args.port, trusted_signing_keys=trusted_keys,
        bearer_token=token, revoked_signing_key_ids=revoked,
    )
    try:
        server.serve_forever()
    finally:
        server.server_close()
        store.close()


@dataclass(frozen=True, slots=True)
class EvidenceRecoveryResult:
    destination: str
    event_count: int
    head_hash: str
    checkpoint_hash: str
    anchor_receipt: Mapping[str, Any]


def restore_evidence_export(
    raw_export: bytes,
    destination: str | Path,
    anchor_client: AnchorHTTPClient,
    *,
    trusted_signing_keys: Mapping[str, bytes],
    revoked_signing_key_ids: frozenset[str] = frozenset(),
) -> EvidenceRecoveryResult:
    """Verify against the independent latest anchor, then rebuild a fresh SQLite ledger.

    The destination must not already exist. Reconstruction occurs in a temporary
    database in the destination directory; it is published only after every event
    hash and the final ledger head have been rechecked.
    """
    accepted = verify_recovery_export(
        raw_export, anchor_client, trusted_signing_keys=trusted_signing_keys,
        revoked_signing_key_ids=revoked_signing_key_ids,
    )
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(f"recovery destination already exists: {target}")
    document = json.loads(raw_export.decode("utf-8"))
    events = document["events"]
    checkpoint = accepted["checkpoint"]
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.restore-", suffix=".sqlite", dir=target.parent
    )
    os.close(fd)
    try:
        with EvidenceLedger(temporary_name) as ledger:
            for expected, source_event in enumerate(events, start=1):
                restored = ledger.append(
                    event_type=source_event["event_type"],
                    aggregate_id=source_event["aggregate_id"],
                    payload=source_event["payload"],
                )
                if (
                    restored.sequence != expected
                    or restored.previous_hash != source_event["previous_hash"]
                    or restored.event_hash != source_event["event_hash"]
                ):
                    raise AnchorRejected(f"restored event hash mismatch at sequence {expected}")
            result = ledger.verify()
            if (
                not result.valid
                or result.event_count != checkpoint["head_sequence"]
                or result.last_hash != checkpoint["head_hash"]
            ):
                raise AnchorRejected("reconstructed ledger does not match the anchored checkpoint")
        # Hard-link publication is atomic and refuses to overwrite an existing destination.
        os.link(temporary_name, target)
        return EvidenceRecoveryResult(
            destination=str(target), event_count=len(events),
            head_hash=checkpoint["head_hash"], checkpoint_hash=checkpoint["checkpoint_hash"],
            anchor_receipt=dict(accepted["receipt"]),
        )
    finally:
        for suffix in ("", "-journal", "-wal", "-shm"):
            candidate = Path(temporary_name + suffix)
            if candidate.exists():
                candidate.unlink()


if __name__ == "__main__":
    main()
