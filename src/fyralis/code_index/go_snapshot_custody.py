"""Provider-free custody-to-admission issuer for disabled Go definition snapshots."""

import errno
import hashlib
import json
import os
import shutil
import stat
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator

from fyralis.code_index.go_definition_navigation import (
    GO_DEFINITION_ANALYZER_POLICY_SHA256_V1,
    GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1,
    GoDefinitionSnapshotAdmissionV1,
    GoDefinitionSnapshotIdentityV1,
    canonical_go_definition_snapshot_bytes_v1,
    derive_go_definition_snapshot_id_v1,
    validate_go_definition_authority_v1,
    validate_go_definition_generation_v1,
    validate_go_repository_full_name_v1,
)
from fyralis.code_index.gopls_process import workspace_tree_sha256_v1
from fyralis.code_index.types import (
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CommitSha,
    GenerationId,
    PositiveInteger,
    Sha256Hex,
    derive_code_index_generation_id_v1,
)
from fyralis.foundation import Contract

_MAX_UPSTREAM_RECEIPT_BYTES_V1 = 1_000_000


class GoSnapshotCustodyError(RuntimeError):
    pass


class GoRepositoryCustodyReceiptV1(Contract):
    """Content-free assertion emitted after an upstream Repository capture is verified."""

    schema_version: Literal[1] = 1
    generation_id: GenerationId
    provider_repository_id: PositiveInteger
    repository_full_name: str = Field(min_length=3, max_length=200)
    repository_commit_sha: CommitSha
    workspace_tree_policy_sha256: Sha256Hex
    workspace_tree_sha256: Sha256Hex
    upstream_custody_receipt_sha256: Sha256Hex

    @field_validator("repository_full_name")
    @classmethod
    def repository_name_is_canonical(cls, value: str) -> str:
        return validate_go_repository_full_name_v1(value)

    @field_validator("workspace_tree_policy_sha256")
    @classmethod
    def workspace_policy_is_qualified(cls, value: str) -> str:
        if value != GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1:
            raise ValueError("workspace-tree policy is outside the qualified matrix")
        return value


@dataclass(frozen=True)
class MaterializedGoDefinitionSnapshotV1:
    snapshot_id: str
    artifact_path: Path
    workspace_path: Path
    admission: GoDefinitionSnapshotAdmissionV1


def canonical_go_repository_custody_receipt_bytes_v1(
    receipt: GoRepositoryCustodyReceiptV1,
) -> bytes:
    receipt = _validated_receipt(receipt)
    return json.dumps(
        receipt.model_dump(mode="json"),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def materialize_go_definition_snapshot_v1(
    *,
    identity: CodeIndexGenerationIdentityV1,
    authority_reader: Callable[[], CodeIndexAuthorityV1],
    custody_receipt: GoRepositoryCustodyReceiptV1,
    upstream_custody_receipt: bytes,
    source_workspace: Path,
    artifact_store: Path,
) -> MaterializedGoDefinitionSnapshotV1:
    identity = validate_go_definition_generation_v1(identity)
    _assert_current_authority(identity, authority_reader)
    custody_receipt = _validated_receipt(custody_receipt)
    upstream_custody_receipt = _validated_upstream_receipt(upstream_custody_receipt)
    source_workspace = _canonical_directory(source_workspace, context="source workspace")
    artifact_store = _private_artifact_store(artifact_store)
    if (
        custody_receipt.generation_id != derive_code_index_generation_id_v1(identity)
        or custody_receipt.provider_repository_id != identity.provider_repository_id
        or custody_receipt.repository_commit_sha != identity.repository_commit_sha
    ):
        raise GoSnapshotCustodyError("custody receipt does not match generation identity")
    if (
        hashlib.sha256(upstream_custody_receipt).hexdigest()
        != custody_receipt.upstream_custody_receipt_sha256
    ):
        raise GoSnapshotCustodyError("upstream custody receipt digest does not match")
    source_digest = _workspace_digest(source_workspace)
    if source_digest != custody_receipt.workspace_tree_sha256:
        raise GoSnapshotCustodyError("source workspace digest does not match custody receipt")

    receipt_bytes = canonical_go_repository_custody_receipt_bytes_v1(custody_receipt)
    snapshot = GoDefinitionSnapshotIdentityV1(
        generation_id=custody_receipt.generation_id,
        provider_repository_id=custody_receipt.provider_repository_id,
        repository_full_name=custody_receipt.repository_full_name,
        repository_commit_sha=custody_receipt.repository_commit_sha,
        workspace_tree_policy_sha256=custody_receipt.workspace_tree_policy_sha256,
        workspace_tree_sha256=custody_receipt.workspace_tree_sha256,
        custody_receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
        analyzer_policy_sha256=GO_DEFINITION_ANALYZER_POLICY_SHA256_V1,
        position_encoding="utf16_code_unit",
    )
    snapshot_bytes = canonical_go_definition_snapshot_bytes_v1(snapshot)
    snapshot_id = derive_go_definition_snapshot_id_v1(snapshot)
    destination = artifact_store / snapshot_id
    result = MaterializedGoDefinitionSnapshotV1(
        snapshot_id=snapshot_id,
        artifact_path=destination,
        workspace_path=destination / "workspace",
        admission=GoDefinitionSnapshotAdmissionV1(active=True, snapshot=snapshot),
    )
    if destination.exists() or destination.is_symlink():
        _assert_current_authority(identity, authority_reader)
        _verify_existing_artifact(result, receipt_bytes, snapshot_bytes)
        _assert_current_authority(identity, authority_reader)
        return result

    temporary = Path(tempfile.mkdtemp(prefix=".go-snapshot-", dir=artifact_store))
    temporary.chmod(0o700)
    try:
        workspace = temporary / "workspace"
        shutil.copytree(source_workspace, workspace, symlinks=True)
        if _workspace_digest(source_workspace) != source_digest:
            raise GoSnapshotCustodyError("source workspace changed during materialization")
        if _workspace_digest(workspace) != source_digest:
            raise GoSnapshotCustodyError("materialized workspace digest does not match custody")
        _assert_current_authority(identity, authority_reader)
        _write_exact(temporary / "custody-receipt.json", receipt_bytes)
        _write_exact(temporary / "snapshot.json", snapshot_bytes)
        _sync_tree(temporary)
        _make_artifact_read_only(temporary)
        _sync_tree(temporary)
        _assert_current_authority(identity, authority_reader)
        try:
            temporary.rename(destination)
        except OSError as error:
            if error.errno not in {errno.EEXIST, errno.ENOTEMPTY}:
                raise
            _remove_tree(temporary)
            _verify_existing_artifact(result, receipt_bytes, snapshot_bytes)
            return result
        _sync_directory(artifact_store)
        _verify_existing_artifact(result, receipt_bytes, snapshot_bytes)
        _assert_current_authority(identity, authority_reader)
        return result
    except BaseException:
        if temporary.exists() or temporary.is_symlink():
            _remove_tree(temporary)
        raise


def _validated_receipt(value: GoRepositoryCustodyReceiptV1) -> GoRepositoryCustodyReceiptV1:
    if type(value) is not GoRepositoryCustodyReceiptV1:
        raise TypeError("Go snapshot custody requires an exact custody receipt")
    return GoRepositoryCustodyReceiptV1.model_validate(value.model_dump(mode="python"), strict=True)


def _assert_current_authority(
    identity: CodeIndexGenerationIdentityV1,
    authority_reader: Callable[[], CodeIndexAuthorityV1],
) -> None:
    if not callable(authority_reader):
        raise TypeError("Go snapshot custody requires an authority reader")
    validate_go_definition_authority_v1(identity, authority_reader())


def _validated_upstream_receipt(value: bytes) -> bytes:
    if type(value) is not bytes or not 0 < len(value) <= _MAX_UPSTREAM_RECEIPT_BYTES_V1:
        raise GoSnapshotCustodyError("upstream custody receipt bytes are outside bounds")
    return value


def _canonical_directory(path: Path, *, context: str) -> Path:
    if not isinstance(path, Path) or not path.is_absolute() or path.is_symlink():
        raise GoSnapshotCustodyError(f"{context} must be an absolute non-link directory")
    try:
        resolved = path.resolve(strict=True)
    except OSError as error:
        raise GoSnapshotCustodyError(f"{context} is unavailable") from error
    if resolved != path or not path.is_dir():
        raise GoSnapshotCustodyError(f"{context} must be an absolute non-link directory")
    return resolved


def _private_artifact_store(path: Path) -> Path:
    path = _canonical_directory(path, context="snapshot artifact store")
    details = path.stat(follow_symlinks=False)
    if stat.S_IMODE(details.st_mode) != 0o700 or details.st_uid != os.getuid():
        raise GoSnapshotCustodyError("snapshot artifact store must be caller-owned with mode 0700")
    return path


def _workspace_digest(path: Path) -> str:
    try:
        return workspace_tree_sha256_v1(path)
    except ValueError as error:
        raise GoSnapshotCustodyError(str(error)) from error


def _write_exact(path: Path, content: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _sync_tree(root: Path) -> None:
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().encode("utf-8")):
        if path.is_symlink():
            raise GoSnapshotCustodyError("materialized workspace must not contain a symbolic link")
        if path.is_file():
            with path.open("rb") as stream:
                os.fsync(stream.fileno())
    directories = [path for path in root.rglob("*") if path.is_dir()]
    for path in sorted(directories, key=lambda item: len(item.parts), reverse=True):
        _sync_directory(path)
    _sync_directory(root)


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _make_artifact_read_only(root: Path) -> None:
    entries = tuple(root.rglob("*"))
    for path in entries:
        if path.is_file():
            path.chmod(0o400)
    for path in sorted(
        (item for item in entries if item.is_dir()),
        key=lambda item: len(item.parts),
        reverse=True,
    ):
        path.chmod(0o500)
    root.chmod(0o500)


def _verify_existing_artifact(
    result: MaterializedGoDefinitionSnapshotV1,
    receipt_bytes: bytes,
    snapshot_bytes: bytes,
) -> None:
    root = result.artifact_path
    try:
        if root.is_symlink() or not root.is_dir():
            raise GoSnapshotCustodyError("existing snapshot artifact is not a directory")
        if {item.name for item in root.iterdir()} != {
            "custody-receipt.json",
            "snapshot.json",
            "workspace",
        }:
            raise GoSnapshotCustodyError("existing snapshot artifact inventory differs")
        if (root / "custody-receipt.json").read_bytes() != receipt_bytes:
            raise GoSnapshotCustodyError("existing snapshot artifact custody receipt differs")
        if (root / "snapshot.json").read_bytes() != snapshot_bytes:
            raise GoSnapshotCustodyError("existing snapshot artifact identity differs")
        if (
            _workspace_digest(result.workspace_path)
            != result.admission.snapshot.workspace_tree_sha256
        ):
            raise GoSnapshotCustodyError("existing snapshot artifact workspace differs")
        _verify_read_only_modes(root)
    except (OSError, UnicodeError) as error:
        raise GoSnapshotCustodyError("existing snapshot artifact is unreadable") from error


def _verify_read_only_modes(root: Path) -> None:
    if stat.S_IMODE(root.stat(follow_symlinks=False).st_mode) != 0o500:
        raise GoSnapshotCustodyError("existing snapshot artifact permissions differ")
    for path in root.rglob("*"):
        if path.is_symlink():
            raise GoSnapshotCustodyError("existing snapshot artifact contains a symbolic link")
        expected = 0o500 if path.is_dir() else 0o400
        if stat.S_IMODE(path.stat(follow_symlinks=False).st_mode) != expected:
            raise GoSnapshotCustodyError("existing snapshot artifact permissions differ")


def _remove_tree(root: Path) -> None:
    if root.is_symlink():
        root.unlink(missing_ok=True)
        return
    for directory, names, filenames in os.walk(root, topdown=True, followlinks=False):
        directory_path = Path(directory)
        directory_path.chmod(0o700)
        for name in names:
            child = directory_path / name
            if child.is_symlink():
                child.unlink(missing_ok=True)
        for name in filenames:
            child = directory_path / name
            if not child.is_symlink():
                child.chmod(0o600)
    shutil.rmtree(root)
