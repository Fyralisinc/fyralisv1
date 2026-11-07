"""Atomic secret-free recovery state for machine-credential onboarding."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Annotated, Literal, TypeVar

from pydantic import Field, SecretStr

from fyralis.foundation import Contract

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
_Artifact = TypeVar("_Artifact", bound=Contract)


class MachineCredentialRecoveryRecordV1(Contract):  # type: ignore[misc]
    schema_version: Literal["machine-credential-recovery-v1"] = "machine-credential-recovery-v1"
    source_key: NonBlank
    connector_installation_id: NonBlank
    installation_generation: int = Field(ge=1)
    setup_values: tuple[tuple[NonBlank, str], ...]
    authority_reference: NonBlank
    discovered_scopes: tuple[tuple[NonBlank, NonBlank], ...]
    selected_scope_ids: tuple[NonBlank, ...] = ()
    canary_item_count: int | None = Field(default=None, ge=0)


class MachineCredentialRecoveryStoreV1:
    def __init__(self, path: Path) -> None:
        if not path.is_absolute():
            raise ValueError("machine recovery path must be absolute")
        self._path = path

    def load(self) -> MachineCredentialRecoveryRecordV1:
        try:
            if self._path.is_symlink() or self._path.stat().st_mode & 0o077:
                raise ValueError("machine recovery file is not protected")
            value = MachineCredentialRecoveryRecordV1.model_validate_json(
                self._path.read_bytes(), strict=True
            )
            if not isinstance(value, MachineCredentialRecoveryRecordV1):
                raise ValueError("machine recovery record type is invalid")
            return value
        except (OSError, ValueError) as error:
            raise ValueError(
                "machine onboarding recovery state is unavailable or invalid"
            ) from error

    def save(self, record: MachineCredentialRecoveryRecordV1) -> None:
        raw = (record.model_dump_json() + "\n").encode()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.parent.chmod(0o700)
        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{self._path.name}.", dir=self._path.parent
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, self._path)
            directory = os.open(self._path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


class MachineProviderArtifactStoreV1:
    """Separate protected files for reviewed disabled, active and canary contracts."""

    def __init__(self, *, disabled_path: Path, enabled_path: Path, canary_path: Path) -> None:
        paths = (disabled_path, enabled_path, canary_path)
        if (
            any(not path.is_absolute() for path in paths)
            or len({path.resolve() for path in paths}) != 3
        ):
            raise ValueError("machine provider artifact paths must be absolute and distinct")
        self._disabled_path, self._enabled_path, self._canary_path = paths

    def write_disabled(self, value: Contract) -> None:
        self._write(self._disabled_path, value)

    def write_enabled(self, value: Contract) -> None:
        self._write(self._enabled_path, value)

    def write_canary(self, value: Contract) -> None:
        self._write(self._canary_path, value)

    def load_disabled(self, model: type[_Artifact]) -> _Artifact:
        return self._load(self._disabled_path, model)

    def load_enabled(self, model: type[_Artifact]) -> _Artifact:
        return self._load(self._enabled_path, model)

    def load_canary(self, model: type[_Artifact]) -> _Artifact:
        return self._load(self._canary_path, model)

    @staticmethod
    def _load(path: Path, model: type[_Artifact]) -> _Artifact:
        try:
            if path.is_symlink() or path.stat().st_mode & 0o077:
                raise ValueError("machine provider artifact is not protected")
            value = model.model_validate_json(path.read_bytes(), strict=True)
            if not isinstance(value, model):
                raise ValueError("machine provider artifact type is invalid")
            return value
        except (OSError, ValueError) as error:
            raise ValueError("machine provider artifact is unavailable or invalid") from error

    @staticmethod
    def _write(path: Path, value: Contract) -> None:
        def contains_secret(item: object) -> bool:
            if isinstance(item, SecretStr):
                return True
            if isinstance(item, dict):
                return any(contains_secret(child) for child in item.values())
            if isinstance(item, (list, tuple, set, frozenset)):
                return any(contains_secret(child) for child in item)
            return False

        if contains_secret(value.model_dump(mode="python")):
            raise ValueError("machine provider artifacts cannot contain resolved secrets")
        raw = (value.model_dump_json() + "\n").encode()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.parent.chmod(0o700)
        descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


__all__ = [
    "MachineCredentialRecoveryRecordV1",
    "MachineCredentialRecoveryStoreV1",
    "MachineProviderArtifactStoreV1",
]
