from __future__ import annotations

import asyncio
import base64
import concurrent.futures
import hashlib
import json
import os
import threading
import time
import unicodedata
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, Literal, cast
from urllib.parse import quote

from pydantic import Field, JsonValue, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpInstallationAuthorityV1,
    McpResourceProtocolClient,
    McpToolCallPlanV1,
    capture_mcp_exchange_v1,
    execute_mcp_resource_read_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.mcp.types import McpIngestionReceiptV1
from fyralis.connectors.runtime import RawBroker, RawObjectStore
from fyralis.foundation import Contract

from .errors import GitHubAcquisitionConflict, GitHubAcquisitionError
from .mcp_ingestion import GitHubMcpSelectedRepositoryV1


class GitHubMcpExcludedFileV1(Contract):
    path: str = Field(min_length=1, max_length=4096)
    blob_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    byte_size: int = Field(ge=0)
    reason: Literal["oversize", "symlink", "submodule"]


class GitHubMcpSelectedFileV1(Contract):
    path: str = Field(min_length=1, max_length=4096)
    blob_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    byte_size: int = Field(ge=0)


class GitHubMcpCodeSourceReceiptV1(Contract):
    schema_version: Literal["github-mcp-code-source-receipt-v1"] = (
        "github-mcp-code-source-receipt-v1"
    )
    installation_generation: int = Field(ge=1)
    provider_repository_id: int = Field(ge=1)
    repository_commit_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    root_tree_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    workspace_tree_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    upstream_custody_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    selected_file_count: int = Field(ge=1)
    selected_byte_count: int = Field(ge=0)
    selected_files: tuple[GitHubMcpSelectedFileV1, ...]
    excluded_files: tuple[GitHubMcpExcludedFileV1, ...]

    @model_validator(mode="after")
    def inventory_is_complete(self) -> GitHubMcpCodeSourceReceiptV1:
        if self.selected_file_count != len(self.selected_files):
            raise ValueError("GitHub MCP selected-file count does not match manifest")
        if self.selected_byte_count != sum(item.byte_size for item in self.selected_files):
            raise ValueError("GitHub MCP selected byte count does not match manifest")
        selected_paths = tuple(item.path for item in self.selected_files)
        excluded_paths = tuple(item.path for item in self.excluded_files)
        if selected_paths != tuple(sorted(set(selected_paths))):
            raise ValueError("GitHub MCP selected-file manifest is not canonical")
        if excluded_paths != tuple(sorted(set(excluded_paths))):
            raise ValueError("GitHub MCP excluded-file manifest is not canonical")
        if set(selected_paths) & set(excluded_paths):
            raise ValueError("GitHub MCP file appears in selected and excluded inventory")
        return self


class GitHubMcpCodeMaterializationV1(Contract):
    workspace: str
    receipt: GitHubMcpCodeSourceReceiptV1
    exchanges: tuple[McpCapturedExchangeV1, ...] = Field(min_length=3)


class GitHubMcpCodeMaterializerV1:
    """Rebuild one exact commit workspace using only qualified stock MCP reads."""

    def __init__(
        self,
        authority: McpInstallationAuthorityV1,
        client: McpResourceProtocolClient,
        *,
        current_authority: Callable[[], McpInstallationAuthorityV1],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        maximum_files: int = 100_000,
        maximum_bytes: int = 2_000_000_000,
        maximum_selected_file_bytes: int = 100_000_000,
        maximum_attempts: int = 3,
        maximum_parallel_file_reads: int = 1,
        cached_exchange: Callable[
            [str, str, dict[str, JsonValue]], McpCapturedExchangeV1 | None
        ] = lambda _resource_id, _tool, _arguments: None,
        exchange_sink: Callable[[McpCapturedExchangeV1], None] = lambda _exchange: None,
        progress: Callable[[int, str], None] = lambda _count, _resource_id: None,
    ) -> None:
        if (
            authority.source_type != "github"
            or authority.protocol_mode != "modern"
            or not authority.enabled
        ):
            raise ValueError("GitHub MCP code materializer requires active GitHub authority")
        if not {
            "get_commit",
            "get_repository_tree",
            "get_file_contents",
        }.issubset(authority.allowed_tool_names):
            raise ValueError("GitHub MCP code materializer tools are not allowlisted")
        if (
            min(
                maximum_files,
                maximum_bytes,
                maximum_selected_file_bytes,
                maximum_attempts,
                maximum_parallel_file_reads,
            )
            < 1
        ):
            raise ValueError("GitHub MCP code materializer bounds must be positive")
        self._authority = authority
        self._client = client
        self._current_authority = current_authority
        self._clock = clock
        self._maximum_files = maximum_files
        self._maximum_bytes = maximum_bytes
        self._maximum_selected_file_bytes = maximum_selected_file_bytes
        self._maximum_attempts = maximum_attempts
        self._maximum_parallel_file_reads = maximum_parallel_file_reads
        self._cached_exchange = cached_exchange
        self._exchange_sink = exchange_sink
        self._progress = progress
        self._completed_calls = 0
        self._progress_lock = threading.Lock()

    def materialize(
        self,
        repository: GitHubMcpSelectedRepositoryV1,
        *,
        ref: str,
        destination: Path,
        refresh_ref: bool = False,
    ) -> GitHubMcpCodeMaterializationV1:
        self._assert_authority()
        if not ref or len(ref) > 4096:
            raise ValueError("GitHub MCP code ref is blank or too long")
        destination = _new_private_directory(destination)
        exchanges: list[McpCapturedExchangeV1] = []
        try:
            commit = self._call(
                "get_commit",
                {"owner": repository.owner, "repo": repository.name, "sha": ref, "detail": "none"},
                repository,
                resource_id=f"repository/{repository.repository_id}/commit/{ref}",
                use_cache=not refresh_ref,
            )
            exchanges.append(commit)
            commit_value = _structured_object(commit, "commit")
            commit_sha = _sha(commit_value.get("sha"), "commit SHA")

            root = self._call(
                "get_repository_tree",
                {
                    "owner": repository.owner,
                    "repo": repository.name,
                    "tree_sha": commit_sha,
                    "recursive": False,
                },
                repository,
                resource_id=f"repository/{repository.repository_id}/tree/{commit_sha}",
            )
            exchanges.append(root)
            root_value = _tree(root, repository)
            root_tree_sha = _git_tree_sha(root_value)
            pending: list[tuple[str, dict[str, JsonValue]]] = [("", root_value)]
            files: list[tuple[str, str, int]] = []
            excluded: list[GitHubMcpExcludedFileV1] = []
            while pending:
                prefix, tree = pending.pop(0)
                entries = _array(tree.get("tree"), "tree entries")
                for raw_entry in entries:
                    entry = _object(raw_entry, "tree entry")
                    relative = _path(entry.get("path"))
                    path = f"{prefix}/{relative}" if prefix else relative
                    object_type = _text(entry.get("type"), "tree entry type")
                    mode = _text(entry.get("mode"), "tree entry mode")
                    sha = _sha(entry.get("sha"), "tree entry SHA")
                    size_value = entry.get("size", 0)
                    if type(size_value) is not int or size_value < 0:
                        raise GitHubAcquisitionConflict("GitHub MCP tree entry size is malformed")
                    if object_type == "tree" and mode == "040000":
                        subtree = self._call(
                            "get_repository_tree",
                            {
                                "owner": repository.owner,
                                "repo": repository.name,
                                "tree_sha": sha,
                                "recursive": False,
                            },
                            repository,
                            resource_id=f"repository/{repository.repository_id}/tree/{sha}",
                        )
                        exchanges.append(subtree)
                        subtree_value = _tree(subtree, repository)
                        if _git_tree_sha(subtree_value) != sha:
                            raise GitHubAcquisitionConflict(
                                "GitHub MCP subtree bytes do not match parent identity"
                            )
                        pending.append((path, subtree_value))
                    elif object_type == "blob" and mode in {"100644", "100755"}:
                        if size_value > self._maximum_selected_file_bytes:
                            excluded.append(
                                GitHubMcpExcludedFileV1(
                                    path=path,
                                    blob_sha=sha,
                                    byte_size=size_value,
                                    reason="oversize",
                                )
                            )
                        else:
                            files.append((path, sha, size_value))
                    elif mode == "120000":
                        excluded.append(
                            GitHubMcpExcludedFileV1(
                                path=path, blob_sha=sha, byte_size=size_value, reason="symlink"
                            )
                        )
                    elif mode == "160000" or object_type == "commit":
                        excluded.append(
                            GitHubMcpExcludedFileV1(
                                path=path,
                                blob_sha=sha,
                                byte_size=size_value,
                                reason="submodule",
                            )
                        )
                    else:
                        raise GitHubAcquisitionConflict("GitHub MCP tree contains an unknown entry")
                    if len(files) + len(excluded) > self._maximum_files:
                        raise GitHubAcquisitionError("GitHub MCP tree exceeded the file bound")
            total = 0

            def fetch_file(
                specification: tuple[str, str, int],
            ) -> tuple[str, int, bytes, McpCapturedExchangeV1]:
                path, expected_sha, expected_size = specification
                if expected_size < 1024 * 1024:
                    resource_id = f"repository/{repository.repository_id}/file/{path}"
                    if len(resource_id) > 512:
                        resource_id = (
                            f"repository/{repository.repository_id}/file/"
                            f"{hashlib.sha256(path.encode()).hexdigest()}"
                        )
                    exchange = self._call(
                        "get_file_contents",
                        {
                            "owner": repository.owner,
                            "repo": repository.name,
                            "path": path,
                            "sha": commit_sha,
                        },
                        repository,
                        resource_id=resource_id,
                    )
                    content = _tool_file_bytes(exchange)
                else:
                    uri = (
                        f"repo://{quote(repository.owner, safe='')}/"
                        f"{quote(repository.name, safe='')}/sha/{commit_sha}/contents/"
                        f"{quote(path, safe='/')}"
                    )
                    exchange = self._read_resource(
                        uri,
                        repository,
                        resource_id=(
                            f"repository/{repository.repository_id}/resource/"
                            f"{hashlib.sha256(path.encode()).hexdigest()}"
                        ),
                    )
                    content = _resource_bytes(exchange)
                if len(content) != expected_size or _git_blob_sha(content) != expected_sha:
                    raise GitHubAcquisitionConflict(
                        f"GitHub MCP file bytes do not match exact tree identity: {path}"
                    )
                return path, expected_size, content, exchange

            with concurrent.futures.ThreadPoolExecutor(
                max_workers=self._maximum_parallel_file_reads,
                thread_name_prefix="github-mcp-file",
            ) as executor:
                fetched = executor.map(fetch_file, sorted(files))
                for path, expected_size, content, exchange in fetched:
                    total += len(content)
                    if len(content) != expected_size:
                        raise GitHubAcquisitionConflict(
                            "GitHub MCP file size changed after verification"
                        )
                    exchanges.append(exchange)
                    if total > self._maximum_bytes:
                        raise GitHubAcquisitionError("GitHub MCP snapshot exceeded the byte bound")
                    _write_file(destination, path, content)
            if not files:
                raise GitHubAcquisitionError("GitHub MCP snapshot has no selected files")
            self._assert_authority()
            workspace_digest = _workspace_digest(destination)
            aggregate = hashlib.sha256(
                b"".join(hashlib.sha256(item.serialize()).digest() for item in exchanges)
            ).hexdigest()
            receipt = GitHubMcpCodeSourceReceiptV1(
                installation_generation=self._authority.installation_generation,
                provider_repository_id=repository.repository_id,
                repository_commit_sha=commit_sha,
                root_tree_sha=root_tree_sha,
                workspace_tree_digest=workspace_digest,
                upstream_custody_digest=aggregate,
                selected_file_count=len(files),
                selected_byte_count=total,
                selected_files=tuple(
                    GitHubMcpSelectedFileV1(path=path, blob_sha=sha, byte_size=size)
                    for path, sha, size in sorted(files)
                ),
                excluded_files=tuple(sorted(excluded, key=lambda item: item.path)),
            )
            return GitHubMcpCodeMaterializationV1(
                workspace=str(destination), receipt=receipt, exchanges=tuple(exchanges)
            )
        except BaseException:
            _remove_new_directory(destination)
            raise

    def _call(
        self,
        tool: str,
        arguments: dict[str, JsonValue],
        repository: GitHubMcpSelectedRepositoryV1,
        *,
        resource_id: str,
        use_cache: bool = True,
    ) -> McpCapturedExchangeV1:
        cached = self._cached_exchange(resource_id, tool, arguments) if use_cache else None
        if cached is not None:
            self._validate_exchange(cached, tool, arguments, repository, resource_id)
            self._report_progress(resource_id)
            return cached
        observed_at = self._clock()
        if observed_at.tzinfo is None:
            raise GitHubAcquisitionError("GitHub MCP code observation time is timezone-naive")
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self._authority,
                resource_kind="github_code",
                resource_id=resource_id,
                tool_name=tool,
                arguments=arguments,
                observed_at=observed_at,
            ),
            resource_kind="github_code",
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.github",
            tool_name=tool,
            arguments=arguments,
            observed_at=observed_at,
        )
        for attempt in range(1, self._maximum_attempts + 1):
            try:
                exchange = _run(execute_mcp_tool_call_v1(self._authority, plan, self._client))
                break
            except Exception as error:
                if attempt == self._maximum_attempts:
                    raise GitHubAcquisitionError(
                        f"GitHub MCP tool call failed for {tool}: {resource_id}"
                    ) from error
                time.sleep(float(2 ** (attempt - 1)))
        self._validate_exchange(exchange, tool, arguments, repository, resource_id)
        self._exchange_sink(exchange)
        self._report_progress(resource_id)
        return exchange

    def _read_resource(
        self,
        uri: str,
        repository: GitHubMcpSelectedRepositoryV1,
        *,
        resource_id: str,
    ) -> McpCapturedExchangeV1:
        tool = "resources/read"
        arguments: dict[str, JsonValue] = {"uri": uri}
        cached = self._cached_exchange(resource_id, tool, arguments)
        if cached is not None:
            self._validate_exchange(cached, tool, arguments, repository, resource_id)
            self._report_progress(resource_id)
            return cached
        observed_at = self._clock()
        if observed_at.tzinfo is None:
            raise GitHubAcquisitionError("GitHub MCP code observation time is timezone-naive")
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self._authority,
                resource_kind="github_code",
                resource_id=resource_id,
                tool_name=tool,
                arguments=arguments,
                observed_at=observed_at,
            ),
            resource_kind="github_code",
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.github",
            tool_name=tool,
            arguments=arguments,
            observed_at=observed_at,
        )
        for attempt in range(1, self._maximum_attempts + 1):
            try:
                exchange = _run(execute_mcp_resource_read_v1(self._authority, plan, self._client))
                break
            except Exception as error:
                if attempt == self._maximum_attempts:
                    raise GitHubAcquisitionError(
                        f"GitHub MCP resource read failed for {uri}"
                    ) from error
                time.sleep(float(2 ** (attempt - 1)))
        self._validate_exchange(exchange, tool, arguments, repository, resource_id)
        self._exchange_sink(exchange)
        self._report_progress(resource_id)
        return exchange

    def _report_progress(self, resource_id: str) -> None:
        with self._progress_lock:
            self._completed_calls += 1
            self._progress(self._completed_calls, resource_id)

    def _validate_exchange(
        self,
        exchange: McpCapturedExchangeV1,
        tool: str,
        arguments: dict[str, JsonValue],
        repository: GitHubMcpSelectedRepositoryV1,
        resource_id: str,
    ) -> None:
        if (
            exchange.tenant_id != self._authority.tenant_id
            or exchange.source_instance_id != self._authority.source_instance_id
            or exchange.connector_installation_id != self._authority.connector_installation_id
            or exchange.installation_generation != self._authority.installation_generation
            or exchange.server_url != self._authority.server_url
            or (
                self._authority.expected_tool_profile_digest is not None
                and exchange.tool_profile_digest != self._authority.expected_tool_profile_digest
            )
            or exchange.resource_kind != "github_code"
            or exchange.resource_id != resource_id
            or exchange.tool_definition.name != tool
            or exchange.arguments != arguments
        ):
            raise GitHubAcquisitionConflict("GitHub MCP code exchange changed authority or call")
        if tool == "resources/read":
            uri = exchange.arguments.get("uri")
            expected_prefix = (
                f"repo://{quote(repository.owner, safe='')}/{quote(repository.name, safe='')}/sha/"
            )
            if type(uri) is not str or not uri.startswith(expected_prefix):
                raise GitHubAcquisitionConflict("GitHub MCP code resource changed repository")
        elif (
            exchange.arguments.get("owner") != repository.owner
            or exchange.arguments.get("repo") != repository.name
        ):
            raise GitHubAcquisitionConflict("GitHub MCP code tool changed repository")
        self._assert_authority()

    def _assert_authority(self) -> None:
        if self._current_authority() != self._authority:
            raise GitHubAcquisitionConflict("GitHub MCP code authority changed")


def custody_github_mcp_code_materialization_v1(
    materialization: GitHubMcpCodeMaterializationV1,
    *,
    authority: McpInstallationAuthorityV1,
    objects: RawObjectStore,
    broker: RawBroker,
) -> tuple[McpIngestionReceiptV1, ...]:
    """Put every source exchange in raw custody before code snapshot promotion."""
    validated = GitHubMcpCodeMaterializationV1.model_validate(
        materialization.model_dump(mode="python"), strict=True
    )
    receipts = []
    for exchange in validated.exchanges:
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                authority,
                resource_kind=exchange.resource_kind,
                resource_id=exchange.resource_id,
                tool_name=exchange.tool_definition.name,
                arguments=exchange.arguments,
                observed_at=exchange.observed_at,
            ),
            resource_kind=exchange.resource_kind,
            resource_id=exchange.resource_id,
            raw_stream_name="fyralis.v1.raw.github",
            tool_name=exchange.tool_definition.name,
            arguments=exchange.arguments,
            observed_at=exchange.observed_at,
        )
        receipts.append(
            capture_mcp_exchange_v1(authority, plan, exchange, objects=objects, broker=broker)
        )
    return tuple(receipts)


def _tree(
    exchange: McpCapturedExchangeV1, repository: GitHubMcpSelectedRepositoryV1
) -> dict[str, JsonValue]:
    value = _structured_object(exchange, "repository tree")
    if (
        value.get("owner") != repository.owner
        or value.get("repo") != repository.name
        or value.get("recursive") is not False
        or value.get("truncated") is not False
    ):
        raise GitHubAcquisitionConflict("GitHub MCP tree is incomplete or misbound")
    count = value.get("count")
    entries = _array(value.get("tree"), "tree entries")
    if type(count) is not int or count != len(entries):
        raise GitHubAcquisitionConflict("GitHub MCP tree count does not match entries")
    return value


def _resource_bytes(exchange: McpCapturedExchangeV1) -> bytes:
    resources = _array(exchange.result.get("contents"), "resource contents")
    if len(resources) != 1:
        raise GitHubAcquisitionConflict("GitHub MCP read did not return exactly one resource")
    resource = _object(resources[0], "resource content")
    if "blob" in resource:
        encoded = _text(resource.get("blob"), "file blob")
        try:
            return base64.b64decode(encoded, validate=True)
        except ValueError as error:
            raise GitHubAcquisitionConflict("GitHub MCP file blob is malformed") from error
    if "text" in resource and type(resource.get("text")) is str:
        return cast(str, resource["text"]).encode("utf-8")
    if "text" not in resource and "blob" not in resource:
        return b""
    raise GitHubAcquisitionConflict("GitHub MCP file bytes are unavailable")


def _tool_file_bytes(exchange: McpCapturedExchangeV1) -> bytes:
    structured = exchange.result.get("structuredContent")
    if structured is None:
        structured = exchange.derived_structured_content
    root = _object(structured, "file contents") if type(structured) is dict else exchange.result
    blocks = _array(root.get("content"), "file content blocks")
    resources = []
    for raw_block in blocks:
        block = _object(raw_block, "file content block")
        if block.get("type") == "resource":
            resources.append(_object(block.get("resource"), "file resource"))
        elif block.get("type") not in {"text", "resource_link"}:
            raise GitHubAcquisitionConflict("GitHub MCP file returned an unknown content block")
    if len(resources) != 1:
        raise GitHubAcquisitionConflict("GitHub MCP file did not return exactly one resource")
    resource = resources[0]
    if "blob" in resource:
        encoded = _text(resource.get("blob"), "file blob")
        try:
            return base64.b64decode(encoded, validate=True)
        except ValueError as error:
            raise GitHubAcquisitionConflict("GitHub MCP file blob is malformed") from error
    if "text" in resource and type(resource.get("text")) is str:
        return cast(str, resource["text"]).encode("utf-8")
    if "text" not in resource and "blob" not in resource:
        return b""
    raise GitHubAcquisitionConflict("GitHub MCP file bytes are unavailable")


def _structured_object(exchange: McpCapturedExchangeV1, label: str) -> dict[str, JsonValue]:
    if exchange.tool_definition.output_schema is None:
        raise GitHubAcquisitionConflict(f"GitHub MCP {label} has no output schema")
    structured = exchange.result.get("structuredContent")
    if structured is None:
        structured = exchange.derived_structured_content
    return _object(structured, label)


def _workspace_digest(root: Path) -> str:
    records = []
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().encode()):
        if path.is_file():
            content = path.read_bytes()
            records.append(
                {
                    "digest": hashlib.sha256(content).hexdigest(),
                    "length": len(content),
                    "path": path.relative_to(root).as_posix(),
                }
            )
    canonical = json.dumps(
        records, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(canonical).hexdigest()


def _new_private_directory(path: Path) -> Path:
    if not path.is_absolute() or path.exists() or path.is_symlink():
        raise ValueError("GitHub MCP workspace must be a new absolute path")
    path.mkdir(mode=0o700, parents=False)
    return path


def _remove_new_directory(root: Path) -> None:
    if not root.exists() or root.is_symlink():
        return
    for path in sorted(root.rglob("*"), key=lambda item: len(item.parts), reverse=True):
        if path.is_file():
            path.unlink()
        elif path.is_dir():
            path.rmdir()
    root.rmdir()


def _write_file(root: Path, relative: str, content: bytes) -> None:
    path = _path(relative)
    target = root.joinpath(*PurePosixPath(path).parts)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _path(value: object) -> str:
    text = _text(value, "repository path")
    path = PurePosixPath(text)
    if (
        path.is_absolute()
        or "\\" in text
        or "\x00" in text
        or any(part in {"", ".", "..", ".git"} for part in path.parts)
        or unicodedata.normalize("NFC", text) != text
    ):
        raise GitHubAcquisitionConflict("GitHub MCP repository path is unsafe")
    return text


def _git_blob_sha(content: bytes) -> str:
    return hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()


def _git_tree_sha(tree: dict[str, JsonValue]) -> str:
    encoded_entries: list[tuple[bytes, bytes]] = []
    for raw_entry in _array(tree.get("tree"), "tree entries"):
        entry = _object(raw_entry, "tree entry")
        path = _path(entry.get("path"))
        mode = _text(entry.get("mode"), "tree entry mode")
        object_type = _text(entry.get("type"), "tree entry type")
        sha = _sha(entry.get("sha"), "tree entry SHA")
        sort_name = (path + "/" if object_type == "tree" else path).encode("utf-8")
        object_mode = mode.lstrip("0") if object_type == "tree" else mode
        record = f"{object_mode} {path}\0".encode() + bytes.fromhex(sha)
        encoded_entries.append((sort_name, record))
    body = b"".join(record for _, record in sorted(encoded_entries))
    return hashlib.sha1(f"tree {len(body)}\0".encode() + body).hexdigest()


def _sha(value: object, label: str) -> str:
    text = _text(value, label)
    if len(text) != 40 or any(character not in "0123456789abcdef" for character in text):
        raise GitHubAcquisitionConflict(f"GitHub MCP {label} is malformed")
    return text


def _text(value: object, label: str) -> str:
    if type(value) is not str or not value:
        raise GitHubAcquisitionConflict(f"GitHub MCP {label} is blank or malformed")
    return value


def _object(value: object, label: str) -> dict[str, JsonValue]:
    if type(value) is not dict:
        raise GitHubAcquisitionConflict(f"GitHub MCP {label} is not an object")
    return cast(dict[str, JsonValue], value)


def _array(value: object, label: str) -> list[JsonValue]:
    if type(value) is not list:
        raise GitHubAcquisitionConflict(f"GitHub MCP {label} is not an array")
    return cast(list[JsonValue], value)


def _run(
    coroutine: Coroutine[Any, Any, McpCapturedExchangeV1],
) -> McpCapturedExchangeV1:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    raise GitHubAcquisitionError("synchronous GitHub MCP code worker cannot run in an event loop")
