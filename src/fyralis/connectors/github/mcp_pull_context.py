from __future__ import annotations

import json
from datetime import datetime
from typing import cast

from pydantic import JsonValue

from fyralis.connectors.mcp import McpCapturedExchangeV1, McpIngestionError

from .acquisition import (
    GitHubPullCodeContextInspectionV1,
    normalize_github_pull_code_context_responses_v1,
)
from .mcp_code import GitHubMcpCodeSourceReceiptV1
from .mcp_ingestion import GitHubMcpSelectedRepositoryV1
from .types import GitHubInstallationAuthorityV1


def github_mcp_pull_code_inspection_v1(
    authority: GitHubInstallationAuthorityV1,
    *,
    repository: GitHubMcpSelectedRepositoryV1,
    pull_number: int,
    detail_exchange: McpCapturedExchangeV1,
    file_exchanges: tuple[McpCapturedExchangeV1, ...],
    base_source: GitHubMcpCodeSourceReceiptV1,
    head_source: GitHubMcpCodeSourceReceiptV1,
) -> GitHubPullCodeContextInspectionV1:
    """Project qualified MCP PR reads into the existing exact overlay context contract."""
    if pull_number < 1 or not file_exchanges:
        raise ValueError("GitHub MCP pull inspection requires a pull and file pages")
    _bound(detail_exchange, repository, "pull_request_read", "get", pull_number)
    pull = _object(_structured(detail_exchange), "pull detail")
    if pull.get("number") != pull_number:
        raise McpIngestionError("GitHub MCP pull detail changed pull number")
    base = _object(pull.get("base"), "pull base")
    head = _object(pull.get("head"), "pull head")
    base_repo = _object(base.get("repo"), "pull base repository")
    head_repo_value = head.get("repo")
    head_repo = (
        None if head_repo_value is None else _object(head_repo_value, "pull head repository")
    )
    full_name = f"{repository.owner}/{repository.name}"
    if base_repo.get("full_name") != full_name:
        raise McpIngestionError("GitHub MCP pull base is not the selected repository")
    base_sha = _sha(base.get("sha"), "base SHA")
    head_sha = _sha(head.get("sha"), "head SHA")
    if (
        base_source.provider_repository_id != repository.repository_id
        or head_source.provider_repository_id != repository.repository_id
        or base_source.repository_commit_sha != base_sha
        or head_source.repository_commit_sha != head_sha
    ):
        raise McpIngestionError("GitHub MCP pull trees do not match base/head commits")
    base_blobs = _blob_map(base_source)
    head_blobs = _blob_map(head_source)
    files: list[dict[str, object]] = []
    expected_page = 1
    for exchange in file_exchanges:
        _bound(exchange, repository, "pull_request_read", "get_files", pull_number)
        page = exchange.arguments.get("page", 1)
        if page != expected_page:
            raise McpIngestionError("GitHub MCP pull file pages are not contiguous")
        expected_page += 1
        for raw_file in _array(_structured(exchange), "pull files"):
            item = _object(raw_file, "pull file")
            path = _text(item.get("filename"), "pull file path")
            status = _text(item.get("status"), "pull file status")
            previous = item.get("previous_filename")
            blob_sha = base_blobs.get(path) if status == "removed" else head_blobs.get(path)
            if blob_sha is None:
                raise McpIngestionError("GitHub MCP pull file has no exact tree blob")
            files.append(
                {
                    "filename": path,
                    "previous_filename": previous,
                    "status": status,
                    "sha": blob_sha,
                    "additions": _nonnegative(item.get("additions", 0), "additions"),
                    "deletions": _nonnegative(item.get("deletions", 0), "deletions"),
                    "changes": _nonnegative(item.get("changes", 0), "changes"),
                }
            )
    changed_count = _nonnegative(pull.get("changed_files", len(files)), "changed files")
    if changed_count != len(files):
        raise McpIngestionError("GitHub MCP pull file coverage is incomplete")
    updated = _timestamp(pull.get("updated_at"), "pull updated time")
    surrogate = github_mcp_pull_surrogate_id_v1(repository.repository_id, pull_number)
    projected_pull = {
        "id": surrogate,
        "number": pull_number,
        "updated_at": updated.isoformat(),
        "base": {
            "ref": _text(base.get("ref"), "base ref"),
            "sha": base_sha,
            "repo": {"id": repository.repository_id},
        },
        "head": {
            "ref": _text(head.get("ref"), "head ref"),
            "sha": head_sha,
            "repo": (
                {"id": repository.repository_id}
                if head_repo is not None and head_repo.get("full_name") == full_name
                else None
            ),
        },
        "merged_commit_sha": None,
        "changed_files": changed_count,
    }
    raw_pull = _canonical(projected_pull)
    raw_files = _canonical(files)
    context = normalize_github_pull_code_context_responses_v1(
        authority,
        repository_id=repository.repository_id,
        pull_number=pull_number,
        raw_pull_response=raw_pull,
        raw_file_responses=(raw_files,),
    )
    return GitHubPullCodeContextInspectionV1(
        context=context,
        raw_pull_response=raw_pull,
        raw_pull_digest=_digest(raw_pull),
        raw_file_responses=(raw_files,),
        raw_file_digests=(_digest(raw_files),),
    )


def github_mcp_pull_surrogate_id_v1(repository_id: int, pull_number: int) -> int:
    """Collision-free signed-BIGINT surrogate for the legacy downstream field."""
    if not 1 <= repository_id < 2**31 or not 1 <= pull_number < 2**31:
        raise ValueError("GitHub MCP pull identity exceeds the legacy surrogate bound")
    return (repository_id << 31) | pull_number


def _bound(
    exchange: McpCapturedExchangeV1,
    repository: GitHubMcpSelectedRepositoryV1,
    tool: str,
    method: str,
    pull_number: int,
) -> None:
    if (
        exchange.source_type != "github"
        or exchange.tool_definition.output_schema is None
        or exchange.tool_definition.name != tool
        or exchange.arguments.get("owner") != repository.owner
        or exchange.arguments.get("repo") != repository.name
        or exchange.arguments.get("method") != method
        or exchange.arguments.get("pullNumber") != pull_number
    ):
        raise McpIngestionError("GitHub MCP pull exchange is misbound")


def _blob_map(receipt: GitHubMcpCodeSourceReceiptV1) -> dict[str, str]:
    values = {item.path: item.blob_sha for item in receipt.selected_files}
    values.update(
        {item.path: item.blob_sha for item in receipt.excluded_files if item.reason == "oversize"}
    )
    return values


def _structured(exchange: McpCapturedExchangeV1) -> JsonValue:
    value = exchange.result.get("structuredContent")
    if value is None:
        value = exchange.derived_structured_content
    if value is None:
        raise McpIngestionError("GitHub MCP pull result omitted structured content")
    return value


def _object(value: object, label: str) -> dict[str, JsonValue]:
    if type(value) is not dict:
        raise McpIngestionError(f"GitHub MCP {label} is not an object")
    return cast(dict[str, JsonValue], value)


def _array(value: object, label: str) -> list[JsonValue]:
    if type(value) is not list:
        raise McpIngestionError(f"GitHub MCP {label} is not an array")
    return cast(list[JsonValue], value)


def _text(value: object, label: str) -> str:
    if type(value) is not str or not value:
        raise McpIngestionError(f"GitHub MCP {label} is malformed")
    return value


def _sha(value: object, label: str) -> str:
    text = _text(value, label)
    if len(text) != 40 or any(character not in "0123456789abcdef" for character in text):
        raise McpIngestionError(f"GitHub MCP {label} is malformed")
    return text


def _nonnegative(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise McpIngestionError(f"GitHub MCP {label} is malformed")
    return value


def _timestamp(value: object, label: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(_text(value, label))
    except ValueError as error:
        raise McpIngestionError(f"GitHub MCP {label} is malformed") from error
    if parsed.tzinfo is None:
        raise McpIngestionError(f"GitHub MCP {label} is timezone-naive")
    return parsed


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(value: bytes) -> str:
    import hashlib

    return hashlib.sha256(value).hexdigest()
