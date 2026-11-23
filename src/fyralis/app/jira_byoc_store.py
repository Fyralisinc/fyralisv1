"""Separate encrypted control-plane state; never uses the customer's ingestion database."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet


class EncryptedJiraBrokerStore:
    def __init__(self, path: Path, *, encryption_key: bytes) -> None:
        self._cipher = Fernet(encryption_key)
        self._path = path.absolute()
        if path.parent.is_symlink() or path.is_symlink():
            raise ValueError("Jira authorization store must not be a symlink")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.parent.stat().st_mode & 0o077:
            raise ValueError("Jira authorization directory must be private")
        descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        os.close(descriptor)
        if path.stat().st_mode & 0o077:
            raise ValueError("Jira authorization store must be private")
        with sqlite3.connect(path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), "
                "ciphertext BLOB NOT NULL)"
            )
            initial: dict[str, Any] = {
                "heads": {},
                "flows": {},
                "grants": {},
                "owners": {},
                "bindings": {},
            }
            connection.execute(
                "INSERT OR IGNORE INTO state VALUES(1,?)",
                (self._cipher.encrypt(json.dumps(initial).encode()),),
            )

    @contextmanager
    def transaction(self) -> Iterator[dict[str, Any]]:
        connection = sqlite3.connect(self._path, timeout=10)
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT ciphertext FROM state WHERE id=1").fetchone()
            if row is None:
                raise RuntimeError("Jira authorization state unavailable")
            state = json.loads(self._cipher.decrypt(row[0]))
            yield state
            connection.execute(
                "UPDATE state SET ciphertext=? WHERE id=1",
                (self._cipher.encrypt(json.dumps(state, separators=(",", ":")).encode()),),
            )
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def check_ready(self) -> bool:
        try:
            with sqlite3.connect(self._path.as_uri() + "?mode=ro", uri=True, timeout=2) as c:
                row = c.execute("SELECT ciphertext FROM state WHERE id=1").fetchone()
                value = json.loads(self._cipher.decrypt(row[0])) if row else None
            return isinstance(value, dict) and set(value) == {
                "heads",
                "flows",
                "grants",
                "owners",
                "bindings",
            }
        except Exception:
            return False
