"""Reference HTTP provider and durable remote witness-policy state (CAL-018).

The WSGI application is a protocol reference, not a hardened public service.
Deploy it behind authenticated TLS and an independently managed key boundary.
"""
from __future__ import annotations

import json
import math
import sqlite3
from contextlib import closing
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .anchoring import Ed25519Signer
from .contracts import canonical_json
from .provider_policy import (
    ProviderPolicyCommand,
    ProviderPolicyReceipt,
    verify_provider_command,
    verify_provider_receipt,
)
from .policy_store import PolicyStoreRejected
from .witness_policy import PolicyRejected, WitnessPolicy


def _receipt_from_dict(data: Mapping[str, Any]) -> ProviderPolicyReceipt:
    try:
        return ProviderPolicyReceipt(
            activation_id=data["activation_id"],
            epoch=data["epoch"],
            policy_digest=data["policy_digest"],
            command_digest=data["command_digest"],
            provider_id=data["provider_id"],
            key_id=data["key_id"],
            stage=data["stage"],
            signature=data["signature"],
        )
    except (KeyError, TypeError) as exc:
        raise PolicyStoreRejected(f"invalid provider receipt payload: {exc}") from exc


def _policy_from_payload(payload: Mapping[str, Any]) -> WitnessPolicy:
    return WitnessPolicy.create(
        epoch=payload["epoch"],
        providers=payload["providers"],
        threshold=payload["threshold"],
        predecessor_digest=payload.get("predecessor_digest"),
    )


class ProviderPolicyStateStore:
    """SQLite-backed provider state with durable command idempotency.

    A RECEIVED receipt is committed in one transaction. Activation and its
    ACTIVATED receipt are committed together in a second transaction. A crash
    between them is recoverable by replaying the identical command.
    """

    def __init__(
        self,
        database: str | Path,
        *,
        provider_id: str,
        signer: Ed25519Signer,
        initial_policy: WitnessPolicy | None = None,
        trusted_old_keys: Mapping[str, Mapping[str, bytes]],
        trusted_new_keys: Mapping[str, Mapping[str, bytes]],
        trusted_provider_keys_by_digest: Mapping[str, Mapping[str, Mapping[str, bytes]]] | None = None,
        timeout: float = 5.0,
    ) -> None:
        if not provider_id or not provider_id.strip():
            raise ValueError("provider_id is required")
        if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("database timeout must be a finite positive number")
        self.database = str(database)
        self.provider_id = provider_id
        self.signer = signer
        self.trusted_old_keys = trusted_old_keys
        self.trusted_new_keys = trusted_new_keys
        self.trusted_provider_keys_by_digest = trusted_provider_keys_by_digest or {}
        self.timeout = timeout
        if self.database == ":memory:":
            raise ValueError("provider state requires a file-backed SQLite database")
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS provider_state (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    provider_id TEXT NOT NULL,
                    policy_json TEXT NOT NULL,
                    policy_digest TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS provider_commands (
                    provider_id TEXT NOT NULL,
                    activation_id TEXT NOT NULL,
                    command_digest TEXT NOT NULL,
                    command_json TEXT NOT NULL,
                    stage TEXT NOT NULL CHECK (stage IN ('RECEIVED', 'ACTIVATED')),
                    receipt_json TEXT NOT NULL,
                    PRIMARY KEY (provider_id, activation_id)
                );
                """
            )
            row = connection.execute(
                "SELECT provider_id, policy_json, policy_digest FROM provider_state WHERE singleton = 1"
            ).fetchone()
            if row is None:
                if initial_policy is None:
                    raise PolicyStoreRejected("first provider startup requires an explicit trusted initial policy")
                connection.execute(
                    "INSERT INTO provider_state(singleton, provider_id, policy_json, policy_digest) VALUES(1, ?, ?, ?)",
                    (provider_id, canonical_json(initial_policy.payload()), initial_policy.digest),
                )
            else:
                if row[0] != provider_id:
                    raise PolicyStoreRejected("provider database belongs to a different provider identity")
                restored = _policy_from_payload(json.loads(row[1]))
                if restored.digest != row[2]:
                    raise PolicyStoreRejected("persisted provider policy digest does not match its payload")
                if initial_policy is not None and initial_policy.digest != restored.digest:
                    raise PolicyStoreRejected("supplied initial policy conflicts with durable provider state")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database, timeout=self.timeout, isolation_level=None)
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    @staticmethod
    def _load_policy(connection: sqlite3.Connection) -> WitnessPolicy:
        row = connection.execute(
            "SELECT policy_json, policy_digest FROM provider_state WHERE singleton = 1"
        ).fetchone()
        if row is None:
            raise PolicyStoreRejected("provider policy state is missing")
        policy = _policy_from_payload(json.loads(row[0]))
        if policy.digest != row[1]:
            raise PolicyStoreRejected("provider policy state failed digest verification")
        return policy

    def _verify_stored_command(self, row: tuple[Any, ...]) -> tuple[ProviderPolicyCommand, ProviderPolicyReceipt]:
        command = ProviderPolicyCommand.from_dict(json.loads(row[1]))
        if command.command_digest != row[0] or command.provider_id != self.provider_id:
            raise PolicyStoreRejected("durable provider command digest or identity mismatch")
        receipt = _receipt_from_dict(json.loads(row[3]))
        if receipt.stage != row[2]:
            raise PolicyStoreRejected("durable provider receipt stage conflicts with command state")
        policy = _policy_from_payload(command.policy_payload)
        trusted_keys = self.trusted_provider_keys_by_digest.get(policy.digest)
        if trusted_keys is None:
            trusted_keys = {}
            for source in (self.trusted_old_keys, self.trusted_new_keys):
                for provider, keys in source.items():
                    trusted_keys.setdefault(provider, {}).update(keys)
        verify_provider_receipt(
            receipt, policy=policy, trusted_provider_keys=trusted_keys, command=command
        )
        return command, receipt

    def receive(self, command: ProviderPolicyCommand | Mapping[str, Any]) -> ProviderPolicyReceipt:
        """Validate and durably record a command before acknowledging RECEIVED."""
        cmd = command if isinstance(command, ProviderPolicyCommand) else ProviderPolicyCommand.from_dict(command)
        cmd = ProviderPolicyCommand.from_dict(cmd.to_dict())
        if cmd.provider_id != self.provider_id:
            raise PolicyStoreRejected("provider command is addressed to a different provider")
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                existing = connection.execute(
                    "SELECT command_digest, command_json, stage, receipt_json FROM provider_commands WHERE provider_id = ? AND activation_id = ?",
                    (self.provider_id, cmd.activation_id),
                ).fetchone()
                if existing is not None:
                    if existing[0] != cmd.command_digest:
                        raise PolicyStoreRejected("activation ID already exists with a different command digest")
                    _, existing_receipt = self._verify_stored_command(existing)
                    connection.commit()
                    return existing_receipt
                previous = self._load_policy(connection)
                try:
                    verify_provider_command(
                        cmd,
                        previous_policy=previous,
                        provider_id=self.provider_id,
                        trusted_old_keys=self.trusted_old_keys,
                        trusted_new_keys=self.trusted_new_keys,
                    )
                except PolicyStoreRejected:
                    raise
                except PolicyRejected as exc:
                    raise PolicyStoreRejected(f"provider command proof rejected: {exc}") from exc
                receipt = ProviderPolicyReceipt.create(cmd, "RECEIVED", self.signer)
                connection.execute(
                    "INSERT INTO provider_commands(provider_id, activation_id, command_digest, command_json, stage, receipt_json) VALUES(?, ?, ?, ?, 'RECEIVED', ?)",
                    (
                        self.provider_id, cmd.activation_id, cmd.command_digest,
                        canonical_json(cmd.to_dict()), canonical_json(receipt.to_dict()),
                    ),
                )
                connection.commit()
                return receipt
            except Exception:
                connection.rollback()
                raise

    def activate(self, command: ProviderPolicyCommand | Mapping[str, Any]) -> ProviderPolicyReceipt:
        """Atomically install the policy and persist its signed ACTIVATED receipt."""
        cmd = command if isinstance(command, ProviderPolicyCommand) else ProviderPolicyCommand.from_dict(command)
        cmd = ProviderPolicyCommand.from_dict(cmd.to_dict())
        if cmd.provider_id != self.provider_id:
            raise PolicyStoreRejected("provider command is addressed to a different provider")
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    "SELECT command_digest, command_json, stage, receipt_json FROM provider_commands WHERE provider_id = ? AND activation_id = ?",
                    (self.provider_id, cmd.activation_id),
                ).fetchone()
                if row is None or row[0] != cmd.command_digest:
                    raise PolicyStoreRejected("provider activation requires the exact durably received command")
                persisted, stored_receipt = self._verify_stored_command(row)
                if row[2] == "ACTIVATED":
                    connection.commit()
                    return stored_receipt
                previous = self._load_policy(connection)
                try:
                    policy = verify_provider_command(
                        persisted,
                        previous_policy=previous,
                        provider_id=self.provider_id,
                        trusted_old_keys=self.trusted_old_keys,
                        trusted_new_keys=self.trusted_new_keys,
                    )
                except PolicyStoreRejected:
                    raise
                except PolicyRejected as exc:
                    raise PolicyStoreRejected(f"provider command proof rejected: {exc}") from exc
                receipt = ProviderPolicyReceipt.create(persisted, "ACTIVATED", self.signer)
                connection.execute(
                    "UPDATE provider_state SET policy_json = ?, policy_digest = ? WHERE singleton = 1",
                    (canonical_json(policy.payload()), policy.digest),
                )
                connection.execute(
                    "UPDATE provider_commands SET stage = 'ACTIVATED', receipt_json = ? WHERE provider_id = ? AND activation_id = ?",
                    (canonical_json(receipt.to_dict()), self.provider_id, cmd.activation_id),
                )
                connection.commit()
                return receipt
            except Exception:
                connection.rollback()
                raise

    def install(self, command: ProviderPolicyCommand | Mapping[str, Any]) -> ProviderPolicyReceipt:
        """Idempotent receive-then-activate operation."""
        self.receive(command)
        return self.activate(command)

    def get_receipt(
        self, activation_id: str, command_digest: str
    ) -> ProviderPolicyReceipt | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT command_digest, command_json, stage, receipt_json FROM provider_commands WHERE provider_id = ? AND activation_id = ?",
                (self.provider_id, activation_id),
            ).fetchone()
            if row is None or row[0] != command_digest:
                return None
            _, receipt = self._verify_stored_command(row)
            return receipt

    def status(self) -> dict[str, Any]:
        with closing(self._connect()) as connection:
            policy = self._load_policy(connection)
            rows = connection.execute(
                "SELECT command_digest, command_json, stage, receipt_json FROM provider_commands WHERE provider_id = ?",
                (self.provider_id,),
            ).fetchall()
            for row in rows:
                self._verify_stored_command(row)
        counts: dict[str, int] = {}
        for row in rows:
            counts[row[2]] = counts.get(row[2], 0) + 1
        return {
            "provider_id": self.provider_id,
            "active_epoch": policy.epoch,
            "active_policy_digest": policy.digest,
            "received_commands": counts.get("RECEIVED", 0),
            "activated_commands": counts.get("ACTIVATED", 0),
        }


class ProviderPolicyWSGIApp:
    """Small WSGI reference endpoint; place behind TLS and caller authentication."""

    max_body_bytes = 1_048_576

    def __init__(
        self,
        store: ProviderPolicyStateStore,
        *,
        authorize: Callable[[Mapping[str, Any]], bool] | None = None,
    ) -> None:
        self.store = store
        self.authorize = authorize

    @staticmethod
    def _reply(start_response: Callable[..., Any], status: HTTPStatus, payload: Mapping[str, Any]) -> list[bytes]:
        body = canonical_json(dict(payload)).encode("utf-8")
        start_response(
            f"{status.value} {status.phrase}",
            [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
        )
        return [body]

    def __call__(self, environ: Mapping[str, Any], start_response: Callable[..., Any]) -> list[bytes]:
        if self.authorize is not None and not self.authorize(environ):
            return self._reply(start_response, HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
        method = environ.get("REQUEST_METHOD", "GET").upper()
        parts = [part for part in str(environ.get("PATH_INFO", "")).split("/") if part]
        if len(parts) < 5 or parts[:2] != ["v1", "providers"]:
            return self._reply(start_response, HTTPStatus.NOT_FOUND, {"error": "not found"})
        provider_id = parts[2]
        if provider_id != self.store.provider_id:
            return self._reply(start_response, HTTPStatus.NOT_FOUND, {"error": "provider not found"})
        if method == "POST" and parts[3:] == ["policy", "install"]:
            try:
                raw_length = environ.get("CONTENT_LENGTH", "")
                length = int(raw_length) if raw_length else 0
                if length <= 0 or length > self.max_body_bytes:
                    return self._reply(start_response, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "invalid request size"})
                raw = environ["wsgi.input"].read(length)
                data = json.loads(raw.decode("utf-8"))
                command = ProviderPolicyCommand.from_dict(data)
                receipt = self.store.install(command)
                return self._reply(start_response, HTTPStatus.OK, receipt.to_dict())
            except PolicyStoreRejected as exc:
                return self._reply(start_response, HTTPStatus.CONFLICT, {"error": str(exc)})
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
                return self._reply(start_response, HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        if method == "GET" and len(parts) == 7 and parts[3:5] == ["policy", "receipts"]:
            activation_id, digest = parts[5], parts[6]
            receipt = self.store.get_receipt(activation_id, digest)
            if receipt is None:
                return self._reply(start_response, HTTPStatus.NOT_FOUND, {"error": "receipt not found"})
            return self._reply(start_response, HTTPStatus.OK, receipt.to_dict())
        if method not in ("GET", "POST"):
            return self._reply(start_response, HTTPStatus.METHOD_NOT_ALLOWED, {"error": "method not allowed"})
        return self._reply(start_response, HTTPStatus.NOT_FOUND, {"error": "not found"})


class HTTPProviderPolicyAdapter:
    """Concrete urllib-based CAL-017 adapter for a reference provider endpoint."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 5.0,
        headers: Mapping[str, str] | None = None,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("base_url must use http:// or https://")
        if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("HTTP timeout must be a finite positive number")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.headers = dict(headers or {})
        self.opener = opener or urlopen

    def _url(self, provider_id: str, suffix: str) -> str:
        return (
            f"{self.base_url}/v1/providers/{quote(provider_id, safe='')}/"
            f"policy/{suffix}"
        )

    def _send(self, request: Request) -> dict[str, Any]:
        with self.opener(request, timeout=self.timeout) as response:
            raw = response.read(65_537)
        if len(raw) > 65_536:
            raise PolicyStoreRejected("provider HTTP response exceeds 64 KiB")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PolicyStoreRejected("provider returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise PolicyStoreRejected("provider response must be a JSON object")
        if "error" in data:
            raise PolicyStoreRejected(str(data["error"]))
        return data

    def install_policy(self, command: ProviderPolicyCommand) -> ProviderPolicyReceipt:
        request = Request(
            self._url(command.provider_id, "install"),
            data=canonical_json(command.to_dict()).encode("utf-8"),
            headers={**self.headers, "Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        return _receipt_from_dict(self._send(request))

    def get_policy_receipt(self, command: ProviderPolicyCommand) -> ProviderPolicyReceipt | None:
        request = Request(
            self._url(
                command.provider_id,
                f"receipts/{quote(command.activation_id, safe='')}/{command.command_digest}",
            ),
            headers={**self.headers, "Accept": "application/json"},
            method="GET",
        )
        try:
            return _receipt_from_dict(self._send(request))
        except HTTPError as exc:
            if exc.code == HTTPStatus.NOT_FOUND:
                return None
            raise
