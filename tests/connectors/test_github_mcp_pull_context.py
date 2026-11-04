from __future__ import annotations

from datetime import UTC, datetime

from fyralis.connectors.github import (
    GitHubMcpCodeSourceReceiptV1,
    GitHubMcpSelectedFileV1,
    GitHubMcpSelectedRepositoryV1,
    github_mcp_pull_code_inspection_v1,
    github_mcp_pull_surrogate_id_v1,
)
from fyralis.connectors.mcp import McpCapturedExchangeV1, McpToolDefinitionV1
from tests.connectors.test_github_acquisition_runtime import authority

NOW = datetime(2026, 11, 3, 12, tzinfo=UTC)
BASE = "a" * 40
HEAD = "b" * 40


def _exchange(method: str, structured: object, *, page: int | None = None):
    arguments = {
        "owner": "acme",
        "repo": "widgets",
        "pullNumber": 19,
        "method": method,
        "perPage": 50,
    }
    if page is not None:
        arguments["page"] = page
    return McpCapturedExchangeV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        source_type="github",
        server_url="http://127.0.0.1:8081/mcp",
        protocol_version="2026-07-28",
        server_name="github-mcp-server",
        server_version="2.0.2",
        tool_catalog_digest="a" * 64,
        tool_profile_digest="b" * 64,
        tool_definition=McpToolDefinitionV1(
            name="pull_request_read",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
            annotations={"readOnlyHint": True},
        ),
        resource_kind="github_pull_code_context",
        resource_id="repository/501/pull/19",
        arguments=arguments,
        result={"structuredContent": structured, "isError": False},
        observed_at=NOW,
    )


def _source(commit: str, files: tuple[GitHubMcpSelectedFileV1, ...]):
    return GitHubMcpCodeSourceReceiptV1(
        installation_generation=7,
        provider_repository_id=501,
        repository_commit_sha=commit,
        root_tree_sha="c" * 40,
        workspace_tree_digest="d" * 64,
        upstream_custody_digest="e" * 64,
        selected_file_count=len(files),
        selected_byte_count=sum(item.byte_size for item in files),
        selected_files=files,
        excluded_files=(),
    )


def test_mcp_pr_context_derives_blob_ids_and_reuses_existing_overlay_contract() -> None:
    detail = _exchange(
        "get",
        {
            "number": 19,
            "updated_at": "2026-11-03T10:00:00Z",
            "changed_files": 2,
            "base": {
                "ref": "main",
                "sha": BASE,
                "repo": {"full_name": "acme/widgets"},
            },
            "head": {
                "ref": "feature",
                "sha": HEAD,
                "repo": {"full_name": "acme/widgets"},
            },
        },
    )
    files = _exchange(
        "get_files",
        [
            {
                "filename": "src/new.py",
                "previous_filename": "src/old.py",
                "status": "renamed",
                "additions": 2,
                "deletions": 1,
                "changes": 3,
            },
            {
                "filename": "src/gone.py",
                "status": "removed",
                "additions": 0,
                "deletions": 4,
                "changes": 4,
            },
        ],
        page=1,
    )
    base_source = _source(
        BASE,
        (
            GitHubMcpSelectedFileV1(path="src/gone.py", blob_sha="2" * 40, byte_size=4),
            GitHubMcpSelectedFileV1(path="src/old.py", blob_sha="1" * 40, byte_size=4),
        ),
    )
    head_source = _source(
        HEAD,
        (GitHubMcpSelectedFileV1(path="src/new.py", blob_sha="3" * 40, byte_size=5),),
    )

    inspection = github_mcp_pull_code_inspection_v1(
        authority(),
        repository=GitHubMcpSelectedRepositoryV1(repository_id=501, owner="acme", name="widgets"),
        pull_number=19,
        detail_exchange=detail,
        file_exchanges=(files,),
        base_source=base_source,
        head_source=head_source,
    )

    assert inspection.context.provider_pull_request_id == github_mcp_pull_surrogate_id_v1(501, 19)
    assert inspection.context.base.commit_sha == BASE
    assert inspection.context.head.commit_sha == HEAD
    assert [
        (item.path, item.previous_path, item.blob_sha) for item in inspection.context.changed_files
    ] == [
        ("src/gone.py", None, "2" * 40),
        ("src/new.py", "src/old.py", "3" * 40),
    ]
