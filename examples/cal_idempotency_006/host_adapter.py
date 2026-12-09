"""A tiny external-system adapter that honors stable idempotency keys.

This models an external service that natively deduplicates requests. It does not
add idempotency guarantees to CAL itself.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any


class IdempotentExternalStore:
    """Persist one logical external effect per idempotency key."""

    def __init__(self, database: str | Path):
        self.database = str(database)
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS external_operations (
                    idempotency_key TEXT PRIMARY KEY,
                    result_json TEXT NOT NULL
                )
                """
            )

    def apply_once(self, idempotency_key: str, request: dict[str, Any]) -> dict[str, Any]:
        if not idempotency_key or not idempotency_key.strip():
            raise ValueError("idempotency_key must be non-empty")
        effect_id = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        result = {
            "effect_id": effect_id,
            "idempotency_key": idempotency_key,
            "status": "APPLIED",
            "request": request,
        }
        result_json = json.dumps(result, sort_keys=True, separators=(",", ":"))

        with sqlite3.connect(self.database, timeout=10.0) as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT result_json FROM external_operations WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                previous = json.loads(existing[0])
                if previous.get("request") != request:
                    raise ValueError(
                        "idempotency key was reused with a different request payload"
                    )
                connection.commit()
                return previous

            connection.execute(
                "INSERT INTO external_operations (idempotency_key, result_json) VALUES (?, ?)",
                (idempotency_key, result_json),
            )
            connection.commit()
        return result

    def operation_count(self) -> int:
        with sqlite3.connect(self.database) as connection:
            return int(
                connection.execute("SELECT COUNT(*) FROM external_operations").fetchone()[0]
            )

    def lookup(self, idempotency_key: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.database) as connection:
            row = connection.execute(
                "SELECT result_json FROM external_operations WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
        return json.loads(row[0]) if row is not None else None
