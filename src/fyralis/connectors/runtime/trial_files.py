import fcntl
import hashlib
import json
import os
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from fyralis.foundation import Contract, SourceInstanceId, TenantId

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class TrialCustodyError(Exception):
    pass


class TrialCustodyConflict(TrialCustodyError):
    pass


class TrialCaptureAuthorityV1(Contract):
    schema_version: Literal["trial-capture-authority-v1"] = "trial-capture-authority-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Annotated[str, Field(min_length=1, max_length=1024)]
    installation_generation: Annotated[int, Field(ge=1)]
    configuration_digest: Sha256Hex


class TrialCheckpointV1(Contract):
    schema_version: Literal["trial-checkpoint-v1"] = "trial-checkpoint-v1"
    source_type: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")]
    resource_id: Annotated[str, Field(min_length=1, max_length=1024)]
    sequence: Annotated[int, Field(ge=0)] = 0
    cursor: Annotated[str, Field(min_length=1, max_length=4096)] | None = None
    complete: bool = False
    last_receipt_digest: Sha256Hex | None = None


class TrialRawReceiptV1(Contract):
    schema_version: Literal["trial-raw-receipt-v1"] = "trial-raw-receipt-v1"
    source_type: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,31}$")]
    resource_id: Annotated[str, Field(min_length=1, max_length=1024)]
    sequence: Annotated[int, Field(ge=1)]
    cursor_before: Annotated[str, Field(min_length=1, max_length=4096)] | None
    cursor_after: Annotated[str, Field(min_length=1, max_length=4096)] | None
    complete: bool
    raw_object_key: Annotated[str, Field(pattern=r"^raw/[a-f0-9]{64}\.json$")]
    raw_digest: Sha256Hex
    raw_length: Annotated[int, Field(ge=0)]


def _canonical_bytes(value: Contract) -> bytes:
    return json.dumps(
        value.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class TrialFileCustody:
    """Single-host trial custody with object -> receipt -> checkpoint ordering."""

    def __init__(
        self,
        root: Path,
        *,
        after_stage: Callable[[str], None] | None = None,
    ) -> None:
        if root.is_symlink():
            raise TrialCustodyError("trial capture root cannot be a symlink")
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._root.chmod(0o700)
        self._after_stage = after_stage or (lambda _: None)

    def bind_authority(self, authority: TrialCaptureAuthorityV1) -> None:
        path = self._root / "authority.json"
        expected = _canonical_bytes(authority)
        lock_path = self._root / "authority.lock"
        with lock_path.open("a+b") as lock:
            lock_path.chmod(0o600)
            fcntl.flock(lock, fcntl.LOCK_EX)
            if path.exists():
                if path.read_bytes() != expected:
                    raise TrialCustodyConflict("trial capture authority does not match")
                return
            _atomic_write(path, expected)

    def _resource_key(self, source_type: str, resource_id: str) -> str:
        return hashlib.sha256(f"{source_type}\0{resource_id}".encode()).hexdigest()

    def _checkpoint_path(self, source_type: str, resource_id: str) -> Path:
        return self._root / "checkpoints" / f"{self._resource_key(source_type, resource_id)}.json"

    def _receipt_path(self, source_type: str, resource_id: str, sequence: int) -> Path:
        return (
            self._root
            / "receipts"
            / self._resource_key(source_type, resource_id)
            / f"{sequence:012d}.json"
        )

    def checkpoint(self, source_type: str, resource_id: str) -> TrialCheckpointV1:
        path = self._checkpoint_path(source_type, resource_id)
        if not path.exists():
            return TrialCheckpointV1(source_type=source_type, resource_id=resource_id)
        try:
            checkpoint = TrialCheckpointV1.model_validate_json(path.read_bytes(), strict=True)
        except Exception as error:
            raise TrialCustodyConflict("trial checkpoint is malformed") from error
        if checkpoint.source_type != source_type or checkpoint.resource_id != resource_id:
            raise TrialCustodyConflict("trial checkpoint does not match its resource")
        return checkpoint

    def _read_receipt(self, path: Path) -> TrialRawReceiptV1:
        try:
            return TrialRawReceiptV1.model_validate_json(path.read_bytes(), strict=True)
        except Exception as error:
            raise TrialCustodyConflict("trial receipt is malformed") from error

    def read_resource_pages(
        self, source_type: str, resource_id: str
    ) -> tuple[tuple[TrialRawReceiptV1, bytes], ...]:
        return tuple(self.iter_resource_pages(source_type, resource_id))

    def iter_resource_pages(
        self, source_type: str, resource_id: str
    ) -> Iterator[tuple[TrialRawReceiptV1, bytes]]:
        checkpoint = self.checkpoint(source_type, resource_id)
        final_receipt: TrialRawReceiptV1 | None = None
        for sequence in range(1, checkpoint.sequence + 1):
            receipt = self._read_receipt(self._receipt_path(source_type, resource_id, sequence))
            if (
                receipt.source_type != source_type
                or receipt.resource_id != resource_id
                or receipt.sequence != sequence
            ):
                raise TrialCustodyConflict("trial receipt chain does not match its resource")
            raw = (self._root / receipt.raw_object_key).read_bytes()
            if hashlib.sha256(raw).hexdigest() != receipt.raw_digest:
                raise TrialCustodyConflict("raw object no longer matches its receipt")
            final_receipt = receipt
            yield receipt, raw
        if final_receipt is not None:
            final_digest = hashlib.sha256(_canonical_bytes(final_receipt)).hexdigest()
            if checkpoint.last_receipt_digest != final_digest:
                raise TrialCustodyConflict("trial checkpoint does not match its receipt chain")

    def commit_page(
        self,
        *,
        source_type: str,
        resource_id: str,
        cursor_before: str | None,
        cursor_after: str | None,
        complete: bool,
        raw_response: bytes,
    ) -> TrialRawReceiptV1:
        if not isinstance(raw_response, bytes):
            raise TypeError("raw response must be bytes")
        digest = hashlib.sha256(raw_response).hexdigest()
        object_key = f"raw/{digest}.json"
        lock_path = self._root / "locks" / f"{self._resource_key(source_type, resource_id)}.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.parent.chmod(0o700)
        with lock_path.open("a+b") as lock:
            lock_path.chmod(0o600)
            fcntl.flock(lock, fcntl.LOCK_EX)
            checkpoint = self.checkpoint(source_type, resource_id)
            expected = {
                "source_type": source_type,
                "resource_id": resource_id,
                "cursor_before": cursor_before,
                "cursor_after": cursor_after,
                "complete": complete,
                "raw_object_key": object_key,
                "raw_digest": digest,
                "raw_length": len(raw_response),
            }

            if checkpoint.sequence:
                last_path = self._receipt_path(source_type, resource_id, checkpoint.sequence)
                last = self._read_receipt(last_path)
                if last.cursor_before == cursor_before:
                    if all(getattr(last, name) == value for name, value in expected.items()):
                        return last
                    raise TrialCustodyConflict("same capture position contains a different page")
            if checkpoint.complete:
                raise TrialCustodyConflict("capture resource is already complete")
            if checkpoint.cursor != cursor_before:
                raise TrialCustodyConflict("capture cursor does not match durable checkpoint")

            sequence = checkpoint.sequence + 1
            receipt_path = self._receipt_path(source_type, resource_id, sequence)
            if receipt_path.exists():
                receipt = self._read_receipt(receipt_path)
                if not all(getattr(receipt, name) == value for name, value in expected.items()):
                    raise TrialCustodyConflict("pending receipt contains a different page")
            else:
                object_path = self._root / object_key
                if object_path.exists():
                    if object_path.read_bytes() != raw_response:
                        raise TrialCustodyConflict("raw object digest collision")
                else:
                    _atomic_write(object_path, raw_response)
                self._after_stage("raw_durable")
                receipt = TrialRawReceiptV1(
                    source_type=source_type,
                    resource_id=resource_id,
                    sequence=sequence,
                    cursor_before=cursor_before,
                    cursor_after=cursor_after,
                    complete=complete,
                    raw_object_key=object_key,
                    raw_digest=digest,
                    raw_length=len(raw_response),
                )
                _atomic_write(receipt_path, _canonical_bytes(receipt))
                self._after_stage("receipt_durable")

            receipt_digest = hashlib.sha256(_canonical_bytes(receipt)).hexdigest()
            advanced = TrialCheckpointV1(
                source_type=source_type,
                resource_id=resource_id,
                sequence=sequence,
                cursor=cursor_after,
                complete=complete,
                last_receipt_digest=receipt_digest,
            )
            _atomic_write(
                self._checkpoint_path(source_type, resource_id), _canonical_bytes(advanced)
            )
            self._after_stage("checkpoint_durable")
            return receipt
