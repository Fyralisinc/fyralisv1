"""Bounded native Git-object acquisition. No checkout execution or provider writes."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote

from .acquisition import (
    GitHubRuntimeCredentialV1,
    _assert_current_authority,
    _assert_enabled,
    _GitHubAcquisitionConfigurationV1,
    _GitHubReadOnlyClientV1,
    _object,
    _text,
)
from .errors import GitHubAcquisitionConflict, GitHubAcquisitionError, GitHubResponseTooLarge
from .types import GitHubCapabilityV1, GitHubInstallationAuthorityV1


@dataclass(frozen=True)
class GitHubNativeCodeSnapshotV1:
    tenant_id: str
    source_instance_id: str
    connector_installation_id: str
    repository_id: int
    installation_generation: int
    commit_sha: str
    tree_sha: str
    file_count: int
    byte_count: int
    upstream_custody_digest: str
    workspace_tree_digest: str


def capture_github_default_code_v1(
    configuration: _GitHubAcquisitionConfigurationV1,
    credential: GitHubRuntimeCredentialV1,
    *,
    repository_id: int,
    destination: Path,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
    seal_response: Callable[[str, bytes], str],
    maximum_files: int = 100_000,
    maximum_bytes: int = 2_000_000_000,
    maximum_file_bytes: int = 1_000_000,
    opener: Any | None = None,
) -> GitHubNativeCodeSnapshotV1:
    """Materialize a complete bounded tree; caller owns private staging and cleanup.

    Every exact response must be sealed by the caller before it contributes to a
    snapshot. The returned digest addresses a sealed response manifest. A failure
    leaves staging only: callers must never enqueue it. Symlinks/submodules, truncated
    trees and over-budget repositories fail explicitly rather than claim completeness.
    """
    _assert_enabled(configuration)
    authority = configuration.authority
    if repository_id not in authority.allowed_repository_ids or (
        GitHubCapabilityV1.CONTENTS not in authority.enabled_capabilities
    ):
        raise PermissionError("GitHub code requires approved repository contents access")
    if not (
        1 <= maximum_files <= 100_000
        and 1 <= maximum_bytes <= 2_000_000_000
        and 1 <= maximum_file_bytes <= 1_000_000
    ):
        raise ValueError("GitHub code capture bounds exceed the existing index limits")
    if (
        not destination.is_absolute()
        or destination.is_symlink()
        or not destination.is_dir()
        or any(destination.iterdir())
        or destination.stat().st_mode & 0o077
    ):
        raise ValueError("GitHub code staging must be an empty private absolute directory")
    client = _GitHubReadOnlyClientV1(configuration, credential, sleep=time.sleep, opener=opener)
    receipts: list[dict[str, str]] = []

    def get(path: str, query: dict[str, int] | None = None) -> dict[str, Any]:
        _assert_current_authority(authority, current_authority)
        raw, value = client.get(path, query or {})
        digest = hashlib.sha256(raw).hexdigest()
        if seal_response(path, raw) != digest:
            raise GitHubAcquisitionConflict("GitHub code response custody digest mismatch")
        receipts.append({"path": path, "digest": digest})
        _assert_current_authority(authority, current_authority)
        return _object(value, "code response")

    prefix = f"/repositories/{repository_id}"
    repository = get(prefix)
    owner = _object(repository.get("owner"), "repository owner")
    if (
        repository.get("id") != repository_id
        or owner.get("id") != authority.provider_account_id
        or str(owner.get("type")).casefold() != authority.provider_account_type.value
    ):
        raise GitHubAcquisitionConflict("GitHub code repository owner/identity changed")
    branch = _text(repository.get("default_branch"), "default branch")
    head = get(f"{prefix}/branches/{quote(branch, safe='')}")
    if head.get("name") != branch:
        raise GitHubAcquisitionConflict("GitHub code default branch identity changed")
    commit = _object(head.get("commit"), "branch commit")
    commit_sha = _text(commit.get("sha"), "commit SHA")
    tree_sha = _text(
        _object(_object(commit.get("commit"), "commit body").get("tree"), "commit tree").get("sha"),
        "tree SHA",
    )
    if any(re.fullmatch(r"[a-f0-9]{40}", sha) is None for sha in (commit_sha, tree_sha)):
        raise GitHubAcquisitionError("GitHub code commit/tree SHA is malformed")
    try:
        tree = get(f"{prefix}/git/trees/{tree_sha}", {"recursive": 1})
    except GitHubResponseTooLarge:
        # A large recursive response does not justify raising the byte ceiling.
        # Walk bounded nonrecursive trees under the SAME total request budget.
        pending = [("", tree_sha)]
        flat: list[dict[str, Any]] = []
        known_blobs: set[str] = set()
        while pending:
            directory, pending_sha = pending.pop()
            part = get(f"{prefix}/git/trees/{pending_sha}")
            if part.get("sha") != pending_sha or part.get("truncated") is not False:
                raise GitHubAcquisitionError(
                    "GitHub code subtree is inconsistent or truncated"
                ) from None
            children = part.get("tree")
            if not isinstance(children, list):
                raise GitHubAcquisitionError("GitHub code subtree entries are missing") from None
            for child in children:
                entry = dict(_object(child, "subtree entry"))
                name = _text(entry.get("path"), "subtree path")
                if name in {".", "..", ".git"} or "/" in name or "\\" in name:
                    raise GitHubAcquisitionError("GitHub code subtree path is unsafe") from None
                full_path = f"{directory}/{name}" if directory else name
                entry["path"] = full_path
                flat.append(entry)
                if entry.get("type") == "blob" and isinstance(entry.get("sha"), str):
                    known_blobs.add(str(entry["sha"]))
                    if len(known_blobs) + client._request_budget.used > configuration.max_requests:
                        raise GitHubAcquisitionError(
                            "GitHub code tree exceeds the approved request budget"
                        ) from None
                if len(flat) > configuration.max_resources:
                    raise GitHubAcquisitionError(
                        "GitHub code tree exceeds the resource budget"
                    ) from None
                if entry.get("type") == "tree":
                    child_sha = entry.get("sha")
                    if (
                        not isinstance(child_sha, str)
                        or re.fullmatch(r"[a-f0-9]{40}", child_sha) is None
                    ):
                        raise GitHubAcquisitionError(
                            "GitHub code subtree SHA is malformed"
                        ) from None
                    pending.append((full_path, child_sha))
        tree = {"sha": tree_sha, "truncated": False, "tree": flat}
    if tree.get("sha") != tree_sha or tree.get("truncated") is not False:
        raise GitHubAcquisitionError("GitHub code tree is inconsistent or truncated")
    entries = tree.get("tree")
    if not isinstance(entries, list):
        raise GitHubAcquisitionError("GitHub code tree entries are missing")
    files: list[tuple[str, str, int]] = []
    seen: set[str] = set()
    for value in entries:
        entry = _object(value, "tree entry")
        path = _text(entry.get("path"), "tree path")
        parts = PurePosixPath(path).parts
        if (
            path in seen
            or not parts
            or PurePosixPath(path).is_absolute()
            or any(part in {".", "..", ".git"} for part in parts)
            or "/".join(parts) != path
            or "\\" in path
            or "\x00" in path
            or unicodedata.normalize("NFC", path) != path
        ):
            raise GitHubAcquisitionError("GitHub code tree path is unsafe or repeated")
        seen.add(path)
        if entry.get("type") == "tree" and entry.get("mode") == "040000":
            continue
        if entry.get("type") != "blob" or entry.get("mode") not in {"100644", "100755"}:
            raise GitHubAcquisitionError("GitHub code symlink/submodule mode is unsupported")
        size, sha = entry.get("size"), entry.get("sha")
        if (
            type(size) is not int
            or not 0 <= size <= maximum_file_bytes
            or not isinstance(sha, str)
            or re.fullmatch(r"[a-f0-9]{40}", sha) is None
        ):
            raise GitHubAcquisitionError("GitHub code blob identity/size exceeds index bounds")
        files.append((path, sha, size))
    total = sum(item[2] for item in files)
    if not files or len(files) > maximum_files or total > maximum_bytes:
        raise GitHubAcquisitionError("GitHub code tree exceeds the approved snapshot bounds")
    # Include retries and a failed oversized response in the unchanged total budget.
    if len({sha for _, sha, _ in files}) + client._request_budget.used > configuration.max_requests:
        raise GitHubAcquisitionError("GitHub code tree exceeds the approved request budget")
    blobs: dict[str, Path] = {}
    records: list[dict[str, object]] = []
    for path, sha, size in sorted(files):
        if sha not in blobs:
            blob = get(f"{prefix}/git/blobs/{sha}")
            if (
                blob.get("sha") != sha
                or blob.get("size") != size
                or blob.get("encoding") != "base64"
            ):
                raise GitHubAcquisitionConflict("GitHub code blob response changed identity")
            try:
                encoded = (
                    _text(blob.get("content"), "blob content") if size else blob.get("content", "")
                )
                content = base64.b64decode("".join(encoded.split()), validate=True)
            except (ValueError, TypeError, AttributeError) as error:
                raise GitHubAcquisitionError("GitHub code blob encoding is invalid") from error
            actual = hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
            if len(content) != size or actual != sha:
                raise GitHubAcquisitionConflict("GitHub code blob bytes do not match Git identity")
        else:
            content = blobs[sha].read_bytes()
        if len(content) != size:
            raise GitHubAcquisitionConflict("GitHub repeated blob has inconsistent size")
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with target.open("xb") as stream:
            stream.write(content)
        target.chmod(0o600)
        records.append(
            {"path": path, "length": len(content), "digest": hashlib.sha256(content).hexdigest()}
        )
        blobs[sha] = target
    manifest = json.dumps(receipts, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(manifest).hexdigest()
    if seal_response(f"{prefix}/code-capture-manifest/{commit_sha}", manifest) != digest:
        raise GitHubAcquisitionConflict("GitHub code capture manifest custody mismatch")
    _assert_current_authority(authority, current_authority)
    return GitHubNativeCodeSnapshotV1(
        str(authority.tenant_id),
        str(authority.source_instance_id),
        authority.connector_installation_id,
        repository_id,
        authority.installation_generation,
        commit_sha,
        tree_sha,
        len(files),
        total,
        digest,
        hashlib.sha256(
            json.dumps(
                sorted(records, key=lambda item: str(item["path"]).encode()),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest(),
    )
