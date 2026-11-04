from __future__ import annotations

import errno
import hashlib
import io
import json
import os
import shutil
import stat
import tarfile
import tempfile
import unicodedata
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import Field

from fyralis.app.code_index import CodeIndexSnapshotV1
from fyralis.code_index import (
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    derive_code_index_generation_id_v1,
)
from fyralis.connectors import S3CodeObjectStore
from fyralis.foundation import Contract


class GitHubCodeSnapshotError(RuntimeError):
    pass


class GitHubCodeSourceReceiptV1(Contract):
    """Content-free upstream assertion for one exact Repository tree."""

    schema_version: Literal["github-code-source-receipt-v1"] = "github-code-source-receipt-v1"
    installation_generation: int = Field(ge=1)
    provider_repository_id: int = Field(ge=1)
    repository_commit_sha: str = Field(pattern=r"^[a-f0-9]{40}$")
    workspace_tree_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    upstream_custody_digest: str = Field(pattern=r"^[a-f0-9]{64}$")


def github_mcp_code_source_receipt_v1(value: object) -> GitHubCodeSourceReceiptV1:
    """Adapt the qualified MCP source receipt into the existing custody contract."""
    from fyralis.connectors import GitHubMcpCodeSourceReceiptV1

    if not isinstance(value, GitHubMcpCodeSourceReceiptV1):
        raise TypeError("GitHub MCP code source receipt has the wrong contract")
    receipt = GitHubMcpCodeSourceReceiptV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )
    return GitHubCodeSourceReceiptV1(
        installation_generation=receipt.installation_generation,
        provider_repository_id=receipt.provider_repository_id,
        repository_commit_sha=receipt.repository_commit_sha,
        workspace_tree_digest=receipt.workspace_tree_digest,
        upstream_custody_digest=receipt.upstream_custody_digest,
    )


class GitHubCodeSnapshotCustodyV1:
    """Seal an exact local Git tree into immutable, generation-bound S3 custody."""

    def __init__(
        self,
        store: S3CodeObjectStore,
        *,
        authority_reader: Callable[[], CodeIndexAuthorityV1],
        maximum_files: int = 100_000,
        maximum_bytes: int = 2_000_000_000,
    ) -> None:
        if not 1 <= maximum_files <= 1_000_000 or not 1 <= maximum_bytes <= 10_000_000_000:
            raise ValueError("GitHub code snapshot bounds are invalid")
        self._store = store
        self._authority_reader = authority_reader
        self._maximum_files = maximum_files
        self._maximum_bytes = maximum_bytes

    def capture(
        self,
        root: Path,
        *,
        identity: CodeIndexGenerationIdentityV1,
        source_receipt: GitHubCodeSourceReceiptV1,
    ) -> CodeIndexSnapshotV1:
        identity = CodeIndexGenerationIdentityV1.model_validate(
            identity.model_dump(mode="python"), strict=True
        )
        root = _exact_directory(root, "code snapshot source")
        source_receipt = GitHubCodeSourceReceiptV1.model_validate(
            source_receipt.model_dump(mode="python"), strict=True
        )
        if (
            source_receipt.installation_generation != identity.installation_generation
            or source_receipt.provider_repository_id != identity.provider_repository_id
            or source_receipt.repository_commit_sha != identity.repository_commit_sha
        ):
            raise GitHubCodeSnapshotError("code source receipt does not match generation identity")
        self._assert_authority(identity)
        if (
            github_workspace_tree_digest_v1(
                root,
                maximum_files=self._maximum_files,
                maximum_bytes=self._maximum_bytes,
            )
            != source_receipt.workspace_tree_digest
        ):
            raise GitHubCodeSnapshotError("code source bytes do not match upstream receipt")
        archive = _canonical_archive(
            root, maximum_files=self._maximum_files, maximum_bytes=self._maximum_bytes
        )
        digest = hashlib.sha256(archive).hexdigest()
        generation_id = derive_code_index_generation_id_v1(identity)
        key = f"code/v1/{generation_id}/{digest}.tar"
        self._assert_authority(identity)
        if (
            github_workspace_tree_digest_v1(
                root,
                maximum_files=self._maximum_files,
                maximum_bytes=self._maximum_bytes,
            )
            != source_receipt.workspace_tree_digest
        ):
            raise GitHubCodeSnapshotError("code source changed during custody")
        receipt = self._store.put_if_absent(key, archive, digest)
        self._assert_authority(identity)
        if (
            receipt.object_key != key
            or receipt.content_digest != digest
            or receipt.content_length != len(archive)
        ):
            raise GitHubCodeSnapshotError("code snapshot custody receipt changed identity")
        return CodeIndexSnapshotV1(
            custody_key=key,
            custody_digest=digest,
            generation_id=generation_id,
        )

    def _assert_authority(self, identity: CodeIndexGenerationIdentityV1) -> None:
        authority = self._authority_reader()
        if (
            not authority.active
            or authority.tenant_id != identity.tenant_id
            or authority.source_instance_id != identity.source_instance_id
            or authority.installation_generation != identity.installation_generation
            or identity.provider_repository_id not in authority.allowed_repository_ids
        ):
            raise PermissionError("GitHub code snapshot is outside current authority")


class S3CodeSnapshotResolverV1:
    """Digest-verify and atomically materialize one immutable code archive."""

    def __init__(self, store: S3CodeObjectStore, *, cache_root: Path) -> None:
        self._store = store
        self._cache_root = _private_directory(cache_root, "code snapshot cache")

    def resolve(self, snapshot: CodeIndexSnapshotV1) -> Path:
        snapshot = CodeIndexSnapshotV1.model_validate(
            snapshot.model_dump(mode="python"), strict=True
        )
        if snapshot.generation_id is None:
            raise GitHubCodeSnapshotError("governed code snapshot lacks generation identity")
        expected_prefix = f"code/v1/{snapshot.generation_id}/"
        if not snapshot.custody_key.startswith(expected_prefix):
            raise GitHubCodeSnapshotError("code snapshot key does not match generation")
        artifact = self._cache_root / hashlib.sha256(snapshot.custody_key.encode()).hexdigest()
        workspace = artifact / "workspace"
        receipt_path = artifact / "receipt.json"
        expected_receipt = _receipt_bytes(snapshot)
        if artifact.exists() or artifact.is_symlink():
            _verify_materialized(artifact, workspace, receipt_path, expected_receipt, snapshot)
            return workspace

        archive = self._store.read_verified(
            snapshot.custody_key, expected_digest=snapshot.custody_digest
        )
        temporary = Path(tempfile.mkdtemp(prefix=".code-snapshot-", dir=self._cache_root))
        temporary.chmod(0o700)
        try:
            temporary_workspace = temporary / "workspace"
            temporary_workspace.mkdir(mode=0o700)
            _extract_archive(archive, temporary_workspace)
            _write_exact(temporary / "receipt.json", expected_receipt)
            _make_read_only(temporary)
            try:
                temporary.rename(artifact)
            except OSError as error:
                if error.errno not in {errno.EEXIST, errno.ENOTEMPTY}:
                    raise
                if temporary.exists():
                    shutil.rmtree(temporary)
                _verify_materialized(artifact, workspace, receipt_path, expected_receipt, snapshot)
                return workspace
            _verify_materialized(artifact, workspace, receipt_path, expected_receipt, snapshot)
            return workspace
        except BaseException:
            if temporary.exists():
                shutil.rmtree(temporary)
            raise


def _canonical_archive(root: Path, *, maximum_files: int, maximum_bytes: int) -> bytes:
    files: list[tuple[str, bytes]] = []
    total = 0
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().encode()):
        if path.is_symlink():
            raise GitHubCodeSnapshotError("code snapshot cannot contain a symbolic link")
        if path.is_dir():
            continue
        if not path.is_file():
            raise GitHubCodeSnapshotError("code snapshot contains an unsupported file type")
        relative = path.relative_to(root).as_posix()
        if unicodedata.normalize("NFC", relative) != relative:
            raise GitHubCodeSnapshotError("code snapshot paths must be NFC-normalized")
        content = path.read_bytes()
        total += len(content)
        files.append((relative, content))
        if len(files) > maximum_files or total > maximum_bytes:
            raise GitHubCodeSnapshotError("code snapshot exceeds configured bounds")
    if not files:
        raise GitHubCodeSnapshotError("code snapshot cannot be empty")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for relative, content in files:
            info = tarfile.TarInfo(relative)
            info.size = len(content)
            info.mode = 0o644
            info.mtime = info.uid = info.gid = 0
            info.uname = info.gname = ""
            archive.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def github_workspace_tree_digest_v1(
    root: Path,
    *,
    maximum_files: int = 1_000_000,
    maximum_bytes: int = 10_000_000_000,
) -> str:
    root = _exact_directory(root, "code snapshot source")
    records: list[dict[str, object]] = []
    total_bytes = 0
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().encode()):
        if path.is_symlink():
            raise GitHubCodeSnapshotError("code snapshot cannot contain a symbolic link")
        if path.is_dir():
            if path.name == ".git":
                raise GitHubCodeSnapshotError("code snapshot cannot contain Git metadata")
            continue
        if not path.is_file():
            raise GitHubCodeSnapshotError("code snapshot contains an unsupported file type")
        relative = path.relative_to(root).as_posix()
        if unicodedata.normalize("NFC", relative) != relative:
            raise GitHubCodeSnapshotError("code snapshot paths must be NFC-normalized")
        if ".git" in PurePosixPath(relative).parts:
            raise GitHubCodeSnapshotError("code snapshot cannot contain Git metadata")
        content = path.read_bytes()
        total_bytes += len(content)
        if len(records) + 1 > maximum_files or total_bytes > maximum_bytes:
            raise GitHubCodeSnapshotError("code snapshot exceeds configured bounds")
        records.append(
            {
                "digest": hashlib.sha256(content).hexdigest(),
                "length": len(content),
                "path": relative,
            }
        )
    if not records:
        raise GitHubCodeSnapshotError("code snapshot cannot be empty")
    canonical = json.dumps(
        records, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(canonical).hexdigest()


def _extract_archive(archive: bytes, destination: Path) -> None:
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as source:
            members = source.getmembers()
            if not members:
                raise GitHubCodeSnapshotError("code snapshot archive is empty")
            for member in members:
                path = PurePosixPath(member.name)
                if (
                    not member.isfile()
                    or path.is_absolute()
                    or ".." in path.parts
                    or unicodedata.normalize("NFC", member.name) != member.name
                ):
                    raise GitHubCodeSnapshotError("code snapshot archive member is unsafe")
                target = destination.joinpath(*path.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                stream = source.extractfile(member)
                if stream is None:
                    raise GitHubCodeSnapshotError("code snapshot archive member is unreadable")
                _write_exact(target, stream.read())
    except tarfile.TarError as error:
        raise GitHubCodeSnapshotError("code snapshot archive is malformed") from error


def _receipt_bytes(snapshot: CodeIndexSnapshotV1) -> bytes:
    return json.dumps(
        snapshot.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _verify_materialized(
    artifact: Path,
    workspace: Path,
    receipt_path: Path,
    expected_receipt: bytes,
    snapshot: CodeIndexSnapshotV1,
) -> None:
    if artifact.is_symlink() or not artifact.is_dir() or not workspace.is_dir():
        raise GitHubCodeSnapshotError("materialized code snapshot shape differs")
    if receipt_path.read_bytes() != expected_receipt:
        raise GitHubCodeSnapshotError("materialized code snapshot receipt differs")
    if set(item.name for item in artifact.iterdir()) != {"receipt.json", "workspace"}:
        raise GitHubCodeSnapshotError("materialized code snapshot inventory differs")
    materialized_archive = _canonical_archive(
        workspace, maximum_files=1_000_000, maximum_bytes=10_000_000_000
    )
    if hashlib.sha256(materialized_archive).hexdigest() != snapshot.custody_digest:
        raise GitHubCodeSnapshotError("materialized code snapshot content differs")


def _write_exact(path: Path, content: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _make_read_only(root: Path) -> None:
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


def _exact_directory(path: Path, label: str) -> Path:
    if not isinstance(path, Path) or not path.is_absolute() or path.is_symlink():
        raise GitHubCodeSnapshotError(f"{label} must be an absolute non-link directory")
    resolved = path.resolve(strict=True)
    if resolved != path or not path.is_dir():
        raise GitHubCodeSnapshotError(f"{label} must be an absolute non-link directory")
    return path


def _private_directory(path: Path, label: str) -> Path:
    path = _exact_directory(path, label)
    details = path.stat(follow_symlinks=False)
    if stat.S_IMODE(details.st_mode) != 0o700 or details.st_uid != os.getuid():
        raise GitHubCodeSnapshotError(f"{label} must be caller-owned with mode 0700")
    return path
