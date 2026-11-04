from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from fyralis.connectors.github import (
    GitHubCollectionV1,
    GitHubMcpAcquisitionConfigV1,
    GitHubMcpCycleManifestV1,
    GitHubMcpCycleResourceV1,
    GitHubMcpExchangeBundleV1,
    GitHubMcpIdentityAliasV1,
    GitHubMcpObservationV1,
    GitHubMcpResourceClientV1,
    GitHubMcpSelectedRepositoryV1,
    github_acquisition_installation_v1,
    github_mcp_cycle_manifest_v1,
    github_mcp_exchange_and_actor_ids_v1,
    github_mcp_initial_work_resources_v1,
    github_mcp_native_page_v1,
    github_mcp_page_cursor_v1,
    normalize_github_resource_page_v1,
)
from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionCursorV1,
    AcquisitionLaneV1,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.connectors.test_github_acquisition_runtime import authority
from tests.connectors.test_github_normalization_adapter import trusted, versions

NOW = datetime(2026, 11, 3, 12, tzinfo=UTC)
TOOLS = (
    "get_commit",
    "get_file_contents",
    "get_repository_tree",
    "issue_read",
    "list_issues",
    "list_pull_requests",
    "pull_request_read",
    "search_users",
)


def _exchange(
    tool: str,
    arguments: dict[str, object],
    structured: object,
    *,
    collection: GitHubCollectionV1,
    parent: int | None = None,
) -> McpCapturedExchangeV1:
    resource_id = f"repository/501/{collection.value}/{parent or 'none'}"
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
            name=tool,
            input_schema={"type": "object"},
            output_schema={"type": "object"},
            annotations={"readOnlyHint": True},
        ),
        resource_kind=f"github_{collection.value}",
        resource_id=resource_id,
        arguments=arguments,
        result={"structuredContent": structured, "isError": False},
        observed_at=NOW,
    )


def _issue_exchange() -> McpCapturedExchangeV1:
    return _exchange(
        "list_issues",
        {"owner": "acme", "repo": "widgets", "state": "OPEN", "perPage": 50},
        {
            "issues": [
                {
                    "number": 17,
                    "title": "Retry uploads",
                    "body": "Keep retry state.",
                    "state": "OPEN",
                    "user": {"id": 44, "login": "octo"},
                    "labels": ["bug"],
                    "assignees": [],
                    "created_at": "2026-10-01T10:00:00Z",
                    "updated_at": "2026-10-02T10:00:00Z",
                }
            ],
            "totalCount": 1,
            "pageInfo": {"hasNextPage": False, "hasPreviousPage": False},
        },
        collection=GitHubCollectionV1.MCP_OPEN_ISSUES,
    )


def test_typed_issue_page_projects_v2_identity_and_cursor() -> None:
    exchange = _issue_exchange()
    raw = github_mcp_native_page_v1(
        exchange,
        repository_id=501,
        owner="acme",
        repository="widgets",
        collection=GitHubCollectionV1.MCP_OPEN_ISSUES,
        parent_number=None,
    )

    assert b'"_fyralis_mcp_identity":"501:17"' in raw
    assert b'"labels":[{"name":"bug"}]' in raw
    assert github_mcp_page_cursor_v1(exchange) == (None, True)


def test_mcp_exchange_replays_through_existing_evidence_normalizer() -> None:
    exchange = _issue_exchange()
    raw = exchange.serialize()
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        capture_id="1" * 32,
        captured_at=NOW,
        ingress_kind="mcp_tool_call",
        resource_kind=exchange.resource_kind,
        resource_id=exchange.resource_id,
        stream_name="fyralis.v1.raw.github",
        object_key="raw/v3/" + "2" * 64,
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )
    outputs = normalize_github_resource_page_v1(
        message,
        raw,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.github", partition=0, offset=1, message=b"message"
        ),
        authority=trusted(),
        producer_versions=versions(),
        normalized_at=NOW,
        mcp_repositories={501: ("acme", "widgets")},
    )

    envelopes = [deserialize_normalized_envelope(item.payload).root for item in outputs]
    assert {item.payload.source_item_key for item in envelopes} == {
        "issue-v2/501/17",
        "issue-v2/501/17/provider-lifecycle",
    }
    assert all(item.raw_lineage.ingress_kind == "mcp_tool_call" for item in envelopes)


def test_native_identity_alias_continues_existing_biography() -> None:
    exchange = _issue_exchange()
    raw = exchange.serialize()
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        capture_id="3" * 32,
        captured_at=NOW,
        ingress_kind="mcp_tool_call",
        resource_kind=exchange.resource_kind,
        resource_id=exchange.resource_id,
        stream_name="fyralis.v1.raw.github",
        object_key="raw/v3/" + "4" * 64,
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )
    outputs = normalize_github_resource_page_v1(
        message,
        raw,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.github", partition=0, offset=2, message=b"message"
        ),
        authority=trusted(),
        producer_versions=versions(),
        normalized_at=NOW,
        mcp_repositories={501: ("acme", "widgets")},
        mcp_identity_aliases=(
            GitHubMcpIdentityAliasV1(
                repository_id=501,
                resource_kind="issue",
                resource_number=17,
                native_provider_resource_id=9917,
            ),
        ),
    )

    envelopes = [deserialize_normalized_envelope(item.payload).root for item in outputs]
    assert {item.payload.source_item_key for item in envelopes} == {
        "issue/9917",
        "issue/9917/provider-lifecycle",
    }


def test_repository_or_untyped_result_drift_fails_closed() -> None:
    exchange = _issue_exchange()
    with pytest.raises(McpIngestionError, match="repository"):
        github_mcp_native_page_v1(
            exchange,
            repository_id=501,
            owner="wrong",
            repository="widgets",
            collection=GitHubCollectionV1.MCP_OPEN_ISSUES,
            parent_number=None,
        )
    changed = exchange.model_copy(update={"result": {"content": []}})
    with pytest.raises(McpIngestionError, match="typed structured content"):
        github_mcp_native_page_v1(
            changed,
            repository_id=501,
            owner="acme",
            repository="widgets",
            collection=GitHubCollectionV1.MCP_OPEN_ISSUES,
            parent_number=None,
        )


def test_inline_review_comment_requires_permalink_and_resolved_actor_identity() -> None:
    exchange = _exchange(
        "pull_request_read",
        {
            "owner": "acme",
            "repo": "widgets",
            "pullNumber": 19,
            "method": "get_review_comments",
            "perPage": 50,
        },
        {
            "review_threads": [
                {
                    "id": "PRRT_1",
                    "comments": [
                        {
                            "body": "Handle the error.",
                            "path": "src/retry.py",
                            "line": 8,
                            "author": "octo",
                            "created_at": "2026-10-01T10:00:00Z",
                            "updated_at": "2026-10-01T10:00:00Z",
                            "html_url": "https://github.com/acme/widgets/pull/19#discussion_r8123",
                        }
                    ],
                    "total_count": 1,
                    "is_resolved": False,
                    "is_outdated": False,
                    "is_collapsed": False,
                }
            ],
            "totalCount": 1,
            "pageInfo": {"hasNextPage": False, "hasPreviousPage": False},
        },
        collection=GitHubCollectionV1.REVIEW_COMMENTS,
        parent=19,
    )
    with pytest.raises(McpIngestionError, match="author ID"):
        github_mcp_native_page_v1(
            exchange,
            repository_id=501,
            owner="acme",
            repository="widgets",
            collection=GitHubCollectionV1.REVIEW_COMMENTS,
            parent_number=19,
        )

    raw = github_mcp_native_page_v1(
        exchange,
        repository_id=501,
        owner="acme",
        repository="widgets",
        collection=GitHubCollectionV1.REVIEW_COMMENTS,
        parent_number=19,
        actor_ids_by_login={"octo": 44},
    )
    assert b'"id":8123' in raw
    assert b'"id":44' in raw


def test_review_comment_identity_bundle_replays_without_provider_access() -> None:
    primary = _exchange(
        "pull_request_read",
        {
            "owner": "acme",
            "repo": "widgets",
            "pullNumber": 19,
            "method": "get_review_comments",
            "perPage": 50,
        },
        {
            "review_threads": [
                {
                    "id": "PRRT_1",
                    "comments": [
                        {
                            "body": "Handle the error.",
                            "path": "src/retry.py",
                            "line": 8,
                            "author": "octo",
                            "created_at": "2026-10-01T10:00:00Z",
                            "updated_at": "2026-10-01T10:00:00Z",
                            "html_url": "https://github.com/acme/widgets/pull/19#discussion_r8123",
                        }
                    ],
                    "total_count": 1,
                    "is_resolved": False,
                    "is_outdated": False,
                    "is_collapsed": False,
                }
            ],
            "totalCount": 1,
            "pageInfo": {"hasNextPage": False, "hasPreviousPage": False},
        },
        collection=GitHubCollectionV1.REVIEW_COMMENTS,
        parent=19,
    )
    search = primary.model_copy(
        update={
            "tool_definition": McpToolDefinitionV1(
                name="search_users",
                input_schema={"type": "object"},
                output_schema={"type": "object"},
                annotations={"readOnlyHint": True},
            ),
            "resource_kind": "github_actor_identity",
            "resource_id": f"{primary.resource_id}/actor/octo",
            "arguments": {"query": '"octo" in:login', "page": 1, "perPage": 10},
            "result": {
                "structuredContent": {
                    "total_count": 1,
                    "incomplete_results": False,
                    "items": [{"id": 44, "login": "octo"}],
                },
                "isError": False,
            },
        }
    )
    raw = GitHubMcpExchangeBundleV1(primary=primary, supporting=(search,)).serialize()

    replay, identities = github_mcp_exchange_and_actor_ids_v1(raw)

    assert replay == primary
    assert identities == {"octo": 44}


def _authorities():
    github = authority().model_copy(update={"allowed_repository_ids": (501,)})
    mcp = McpInstallationAuthorityV1(
        enabled=True,
        tenant_id=github.tenant_id,
        source_instance_id=github.source_instance_id,
        connector_installation_id=github.connector_installation_id,
        installation_generation=github.installation_generation,
        source_type="github",
        protocol_mode="modern",
        server_url="http://127.0.0.1:8081/mcp",
        credential_reference="secret://runtime/github-mcp-local",
        allowed_tool_names=TOOLS,
    )
    return github, mcp


def _configuration() -> GitHubMcpAcquisitionConfigV1:
    github, mcp = _authorities()
    return GitHubMcpAcquisitionConfigV1(
        github_authority=github,
        mcp_authority=mcp,
        selected_repositories=(
            GitHubMcpSelectedRepositoryV1(repository_id=501, owner="acme", name="widgets"),
        ),
        page_size=50,
        max_pages=10,
    )


@dataclass
class _McpClient:
    calls: list[tuple[str, dict[str, object]]] = field(default_factory=list)

    async def discover(self) -> McpToolCatalogV1:
        raise AssertionError("execute owns catalog discovery")

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        catalog = McpToolCatalogV1(
            protocol_version="2026-07-28",
            server_name="github-mcp-server",
            server_version="2.0.2",
            tools=tuple(
                McpToolDefinitionV1(
                    name=name,
                    input_schema={"type": "object"},
                    output_schema={"type": "object"},
                    annotations={"readOnlyHint": True},
                )
                for name in TOOLS
            ),
        )
        structured = _issue_exchange().result["structuredContent"]
        return McpExecutionV1(
            catalog=catalog,
            result={"structuredContent": structured, "isError": False},
        )


def test_governed_mcp_client_plans_and_returns_exact_custody_exchange() -> None:
    configuration = _configuration()
    installation = github_acquisition_installation_v1(
        configuration.github_authority,
        authority_digest="b" * 64,
        credential_reference="secret://runtime/github-installation-token",
    )
    resources = github_mcp_initial_work_resources_v1(
        installation, configuration=configuration, as_of=NOW
    )
    resource = next(
        item for item in resources if item.resource_id == "repository/501/mcp_open_issues/none"
    )
    protocol = _McpClient()
    client = GitHubMcpResourceClientV1(
        configuration,
        protocol,
        current_github_authority=lambda: configuration.github_authority,
        current_mcp_authority=lambda: configuration.mcp_authority,
        clock=lambda: NOW,
    )

    page = client.fetch(resource, cursor=None)

    assert protocol.calls == [
        (
            "list_issues",
            {
                "owner": "acme",
                "repo": "widgets",
                "state": "OPEN",
                "orderBy": "UPDATED_AT",
                "direction": "ASC",
                "perPage": 50,
            },
        )
    ]
    assert page.ingress_kind == "mcp_tool_call"
    assert page.complete is True
    assert page.semantic_response is None
    assert McpCapturedExchangeV1.model_validate_json(page.raw_response, strict=True)
    semantic = client.replay_semantic_page(resource, page.raw_response)
    assert b'"_fyralis_mcp_identity":"501:17"' in semantic


def test_initial_mcp_plan_separates_issue_pr_open_backfill_and_live_cycles() -> None:
    configuration = _configuration()
    installation = github_acquisition_installation_v1(
        configuration.github_authority,
        authority_digest="b" * 64,
        credential_reference="secret://runtime/github-installation-token",
    )

    resources = github_mcp_initial_work_resources_v1(
        installation, configuration=configuration, as_of=NOW
    )

    assert len(resources) == 6
    assert sum(item.lane is AcquisitionLaneV1.BACKFILL for item in resources) == 2
    assert {item.resource_id.split("/")[2] for item in resources} == {
        "mcp_closed_issues",
        "mcp_closed_pull_requests",
        "mcp_open_issues",
        "mcp_open_pull_requests",
        "mcp_issues",
        "mcp_pull_requests",
    }


def test_complete_cycle_manifest_is_canonical_and_digest_stable() -> None:
    manifest = GitHubMcpCycleManifestV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        cycle_kind="open_inventory",
        capture_started_at=NOW,
        completed_at=NOW,
        resources=(
            GitHubMcpCycleResourceV1(
                resource_id="repository/501/mcp_open_issues/none",
                provider_repository_id=501,
                resource_kind="github_mcp_open_issues",
                final_capture_id="a" * 32,
                page_count=2,
                outcome="normalized",
            ),
            GitHubMcpCycleResourceV1(
                resource_id="repository/501/mcp_open_pull_requests/none",
                provider_repository_id=501,
                resource_kind="github_mcp_open_pull_requests",
                final_capture_id="b" * 32,
                page_count=1,
                outcome="normalized",
            ),
        ),
        status="complete",
    )

    assert manifest.digest == hashlib.sha256(manifest.serialize()).hexdigest()
    with pytest.raises(ValueError, match="unique and sorted"):
        GitHubMcpCycleManifestV1.model_validate(
            {
                **manifest.model_dump(mode="python"),
                "resources": tuple(reversed(manifest.resources)),
            },
            strict=True,
        )


def _cycle_result(resource_id: str, *, complete: bool = True) -> AcquisitionCaptureResultV1:
    capture_id = hashlib.md5(resource_id.encode(), usedforsecurity=False).hexdigest()
    receipt = RawCustodyReceiptV3.model_construct(
        capture_id=capture_id,
        resource_kind=f"github_{resource_id.split('/')[2]}",
        resource_id=resource_id,
        page_digest="d" * 64,
        object_receipt=type("ObjectReceipt", (), {"object_key": "raw/v3/" + "e" * 64})(),
    )
    cursor = AcquisitionCursorV1.model_construct(
        resource_id=resource_id,
        cursor_version=1,
        cycle_complete=complete,
    )
    return AcquisitionCaptureResultV1.model_construct(receipt=receipt, cursor=cursor)


def test_cycle_manifest_needs_terminal_normalization_evidence_and_reports_gaps() -> None:
    configuration = _configuration()
    installation = github_acquisition_installation_v1(
        configuration.github_authority,
        authority_digest="b" * 64,
        credential_reference="secret://runtime/github-installation-token",
    )
    expected = tuple(
        resource
        for resource in github_mcp_initial_work_resources_v1(
            installation, configuration=configuration, as_of=NOW
        )
        if resource.resource_id.endswith(("mcp_open_issues/none", "mcp_open_pull_requests/none"))
    )
    issue = _cycle_result("repository/501/mcp_open_issues/none")
    receipt = issue.receipt
    assert isinstance(receipt, RawCustodyReceiptV3)
    observation = GitHubMcpObservationV1(
        tenant_id=str(configuration.mcp_authority.tenant_id),
        source_instance_id=str(configuration.mcp_authority.source_instance_id),
        capture_id=receipt.capture_id,
        connector_installation_id=configuration.mcp_authority.connector_installation_id,
        installation_generation=configuration.mcp_authority.installation_generation,
        provider_repository_id=501,
        resource_kind=receipt.resource_kind,
        resource_id=receipt.resource_id,
        tool_name="list_issues",
        tool_catalog_digest="a" * 64,
        tool_profile_digest="b" * 64,
        exchange_digest=receipt.page_digest,
        raw_object_key=receipt.object_receipt.object_key,
        observed_at=NOW,
        normalization_status="normalized",
    )

    manifest = github_mcp_cycle_manifest_v1(
        configuration.mcp_authority,
        cycle_kind="open_inventory",
        capture_started_at=NOW,
        completed_at=NOW,
        expected_resources=expected,
        capture_results=(issue,),
        terminal_observations=(observation,),
    )

    assert manifest.status == "incomplete"
    assert [(item.resource_id, item.outcome) for item in manifest.resources] == [
        ("repository/501/mcp_open_issues/none", "normalized"),
        ("repository/501/mcp_open_pull_requests/none", "recovery_incomplete"),
    ]
    assert manifest.resources[1].detail == "resource has no completed custody result"


def test_cycle_manifest_seals_only_when_every_expected_resource_is_normalized() -> None:
    configuration = _configuration()
    installation = github_acquisition_installation_v1(
        configuration.github_authority,
        authority_digest="b" * 64,
        credential_reference="secret://runtime/github-installation-token",
    )
    expected = tuple(
        resource
        for resource in github_mcp_initial_work_resources_v1(
            installation, configuration=configuration, as_of=NOW
        )
        if resource.resource_id.endswith("mcp_open_issues/none")
    )
    result = _cycle_result(expected[0].resource_id)
    receipt = result.receipt
    assert isinstance(receipt, RawCustodyReceiptV3)
    observation = GitHubMcpObservationV1(
        tenant_id=str(configuration.mcp_authority.tenant_id),
        source_instance_id=str(configuration.mcp_authority.source_instance_id),
        capture_id=receipt.capture_id,
        connector_installation_id=configuration.mcp_authority.connector_installation_id,
        installation_generation=configuration.mcp_authority.installation_generation,
        provider_repository_id=501,
        resource_kind=receipt.resource_kind,
        resource_id=receipt.resource_id,
        tool_name="list_issues",
        tool_catalog_digest="a" * 64,
        tool_profile_digest="b" * 64,
        exchange_digest=receipt.page_digest,
        raw_object_key=receipt.object_receipt.object_key,
        observed_at=NOW,
        normalization_status="normalized",
    )

    manifest = github_mcp_cycle_manifest_v1(
        configuration.mcp_authority,
        cycle_kind="open_inventory",
        capture_started_at=NOW,
        completed_at=NOW,
        expected_resources=expected,
        capture_results=(result,),
        terminal_observations=(observation,),
    )

    assert manifest.status == "complete"
