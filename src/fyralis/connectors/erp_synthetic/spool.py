"""Single edge process's bounded AES-GCM spool, atomically replaced and fsynced."""

from __future__ import annotations

import fcntl
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, cast

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .assignment import (
    ErpAcknowledgementV1,
    ErpAssignmentV1,
    ErpCompletionV1,
    ErpFailureAcknowledgementV1,
)


class SpoolFull(Exception):
    pass


class EncryptedErpSpool:
    AAD = b"fyralis-erp-edge-spool-v1"

    def __init__(self, root: Path, key: bytes, *, max_bytes: int = 1048576, max_items: int = 16):
        if len(key) != 32 or not 1 <= max_bytes <= 1048576 or not 1 <= max_items <= 16:
            raise ValueError("invalid spool key or bounds")
        self.lock = threading.RLock()
        self.root = root
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(root, 0o700)
        self._owner = (root / ".owner").open("a+b")
        os.chmod(root / ".owner", 0o600)
        try:
            fcntl.flock(self._owner.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self._owner.close()
            raise ValueError("edge spool already has an active owner") from None
        self.cipher = AESGCM(key)
        self.max_bytes, self.max_items = max_bytes, max_items
        # A killed atomic writer leaves only uncommitted ciphertext temporary files.
        for path in root.glob("*.tmp"):
            path.unlink()
        self._sync()

    def _sync(self) -> None:
        descriptor = os.open(self.root, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _path(self, assignment: ErpAssignmentV1) -> Path:
        return self.root / f"{assignment.identity_digest()}.spool"

    def _load(self, path: Path) -> dict[str, Any]:
        sealed = path.read_bytes()
        try:
            return cast(
                dict[str, Any], json.loads(self.cipher.decrypt(sealed[:12], sealed[12:], self.AAD))
            )
        except Exception:
            # Preserve ciphertext for diagnosis; never include decrypted content/key.
            raise ValueError("spool authentication failed") from None

    def _write(self, path: Path, value: dict[str, Any]) -> None:
        nonce = os.urandom(12)
        sealed = nonce + self.cipher.encrypt(
            nonce, json.dumps(value, sort_keys=True, separators=(",", ":")).encode(), self.AAD
        )
        temporary = path.with_suffix(".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(sealed)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
            self._sync()
        finally:
            temporary.unlink(missing_ok=True)

    def reserve(self, assignment: ErpAssignmentV1) -> None:
        with self.lock:
            path = self._path(assignment)
            if path.exists():
                return
            files = list(self.root.glob("*.spool"))
            reserved = (
                4 * ((assignment.payload_limit + 2) // 3)
                + 2 * len(json.dumps(assignment.model_dump(mode="json")).encode())
                + 32768
            )
            used = sum(
                self._load(p)["reservation_bytes"]
                if self._load(p)["completion"] is None
                else p.stat().st_size
                for p in files
            )
            if len(files) >= self.max_items or used + reserved > self.max_bytes:
                raise SpoolFull("encrypted spool capacity reached")
            self._write(
                path,
                {
                    "assignment": assignment.model_dump(mode="json"),
                    "reservation_bytes": reserved,
                    "completion": None,
                },
            )

    def store(self, completion: ErpCompletionV1) -> None:
        with self.lock:
            completion.exact_bytes()
            path = self._path(completion.assignment)
            previous = self._load(path)
            value = completion.model_dump(mode="json")
            if previous["completion"] is not None and previous["completion"] != value:
                raise ValueError("spool capture identity conflict")
            previous["completion"] = value
            self._write(path, previous)
            if sum(p.stat().st_size for p in self.root.glob("*.spool")) > self.max_bytes:
                raise RuntimeError("spool reservation invariant failed")

    def pending(self) -> list[tuple[ErpAssignmentV1, ErpCompletionV1 | None]]:
        with self.lock:
            result = []
            for path in sorted(self.root.glob("*.spool")):
                value = self._load(path)
                assignment = ErpAssignmentV1.model_validate_json(json.dumps(value["assignment"]))
                completion = (
                    None
                    if value["completion"] is None
                    else ErpCompletionV1.model_validate_json(json.dumps(value["completion"]))
                )
                result.append((assignment, completion))
            return result

    def acknowledge(
        self, completion: ErpCompletionV1, acknowledgement: ErpAcknowledgementV1
    ) -> None:
        with self.lock:
            if not acknowledgement.matches(completion):
                raise ValueError("central acknowledgement does not match exact capture")
            path = self._path(completion.assignment)
            value = self._load(path)
            if value["completion"] != completion.model_dump(mode="json"):
                raise ValueError("spool acknowledgement identity differs")
            path.unlink()
            self._sync()

    def health(self) -> dict[str, int | float]:
        with self.lock:
            files = list(self.root.glob("*.spool"))
            return {
                "items": len(files),
                "bytes": sum(p.stat().st_size for p in files),
                "oldest_item_age_seconds": max(
                    0.0, time.time() - min(p.stat().st_mtime for p in files)
                )
                if files
                else 0.0,
            }

    def close(self) -> None:
        with self.lock:
            self._owner.close()

    def acknowledge_uncaptured_failure(
        self, assignment: ErpAssignmentV1, acknowledgement: ErpFailureAcknowledgementV1
    ) -> None:
        with self.lock:
            if acknowledgement.assignment_digest != assignment.identity_digest():
                raise ValueError("failure acknowledgement assignment differs")
            path = self._path(assignment)
            if self._load(path)["completion"] is not None:
                raise ValueError("captured bytes require a durable raw acknowledgement")
            path.unlink()
            self._sync()
