from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote

import pytest

from fyralis.app.github_code_custody import github_mcp_code_source_receipt_v1
from fyralis.connectors.github import (
    GitHubAcquisitionConflict,
    GitHubMcpCodeMaterializerV1,
    GitHubMcpSelectedRepositoryV1,
    custody_github_mcp_code_materialization_v1,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore

NOW = datetime(2026, 11, 3, 12, tzinfo=UTC)
COMMIT = "a" * 40
README = b"fixture repository\n"
WORKER = b"def work():\n    return True\n"
LARGE = b"# exact large resource\n" + b"x" * 1_048_576


def _blob(content: bytes) -> str:
    return hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()


def _tree(entries: tuple[tuple[str, str, str, str], ...]) -> str:
    records = sorted(
        (
            (path + "/" if kind == "tree" else path).encode(),
            f"{mode.lstrip('0') if kind == 'tree' else mode} {path}\0".encode()
            + bytes.fromhex(sha),
        )
        for path, kind, mode, sha in entries
    )
    body = b"".join(record for _, record in records)
    return hashlib.sha1(f"tree {len(body)}\0".encode() + body).hexdigest()


SRC_TREE = _tree((("worker.py", "blob", "100644", _blob(WORKER)),))
ROOT_TREE = _tree(
    (
        ("README.md", "blob", "100644", _blob(README)),
        ("src", "tree", "040000", SRC_TREE),
        ("large.md", "blob", "100644", _blob(LARGE)),
        ("large.bin", "blob", "100644", "d" * 40),
    )
)


def _authority() -> McpInstallationAuthorityV1:
    return McpInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-a",
        source_instance_id="github:one",
        connector_installation_id="github-one",
        installation_generation=3,
        source_type="github",
        protocol_mode="modern",
        server_url="http://127.0.0.1:8081/mcp",
        credential_reference="secret://runtime/github-mcp",
        allowed_tool_names=("get_commit", "get_file_contents", "get_repository_tree"),
    )


@dataclass
class _Client:
    corrupt_worker: bool = False
    calls: list[tuple[str, dict[str, object]]] = field(default_factory=list)

    async def discover(self) -> McpToolCatalogV1:
        raise AssertionError("execute owns discovery")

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
                for name in _authority().allowed_tool_names
            ),
        )
        if tool_name == "get_commit":
            structured: object = {"sha": COMMIT, "html_url": "https://example.test/commit"}
        elif tool_name == "get_repository_tree":
            requested = arguments["tree_sha"]
            if requested == COMMIT:
                entries = [
                    {
                        "path": "README.md",
                        "type": "blob",
                        "mode": "100644",
                        "sha": _blob(README),
                        "size": len(README),
                    },
                    {"path": "src", "type": "tree", "mode": "040000", "sha": SRC_TREE},
                    {
                        "path": "large.md",
                        "type": "blob",
                        "mode": "100644",
                        "sha": _blob(LARGE),
                        "size": len(LARGE),
                    },
                    {
                        "path": "large.bin",
                        "type": "blob",
                        "mode": "100644",
                        "sha": "d" * 40,
                        "size": 100_000_001,
                    },
                ]
                sha = ROOT_TREE
            else:
                assert requested == SRC_TREE
                entries = [
                    {
                        "path": "worker.py",
                        "type": "blob",
                        "mode": "100644",
                        "sha": _blob(WORKER),
                        "size": len(WORKER),
                    }
                ]
                sha = SRC_TREE
            structured = {
                "sha": sha,
                "truncated": False,
                "tree": entries,
                "tree_sha": requested,
                "owner": "acme",
                "repo": "widgets",
                "recursive": False,
                "count": len(entries),
            }
        else:
            path = arguments["path"]
            content = README if path == "README.md" else WORKER
            if self.corrupt_worker and path == "src/worker.py":
                content = b"corrupt\n"
            structured = {
                "content": [
                    {"type": "text", "text": "success"},
                    {
                        "type": "resource",
                        "resource": {
                            "uri": f"repo://{path}",
                            "mimeType": "application/octet-stream",
                            "blob": base64.b64encode(content).decode(),
                        },
                    },
                ]
            }
        return McpExecutionV1(
            catalog=catalog,
            result={"structuredContent": structured, "isError": False},
        )

    async def read_resource(self, uri: str) -> McpExecutionV1:
        self.calls.append(("resources/read", {"uri": uri}))
        path = unquote(uri.split("/contents/", maxsplit=1)[1])
        content = LARGE if path == "large.md" else README if path == "README.md" else WORKER
        if self.corrupt_worker and path == "src/worker.py":
            content = b"corrupt\n"
        return McpExecutionV1(
            catalog=McpToolCatalogV1(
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
                    for name in _authority().allowed_tool_names
                ),
            ),
            result={
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/octet-stream",
                        "blob": base64.b64encode(content).decode(),
                    }
                ]
            },
        )


def test_exact_tree_and_files_materialize_with_excluded_inventory(tmp_path: Path) -> None:
    authority = _authority()
    protocol = _Client()
    materializer = GitHubMcpCodeMaterializerV1(
        authority,
        protocol,
        current_authority=lambda: authority,
        clock=lambda: NOW,
    )
    destination = tmp_path / "workspace"

    result = materializer.materialize(
        GitHubMcpSelectedRepositoryV1(repository_id=501, owner="acme", name="widgets"),
        ref="main",
        destination=destination,
    )

    assert (destination / "README.md").read_bytes() == README
    assert (destination / "large.md").read_bytes() == LARGE
    assert (destination / "src" / "worker.py").read_bytes() == WORKER
    assert result.receipt.repository_commit_sha == COMMIT
    assert result.receipt.root_tree_sha == ROOT_TREE
    assert result.receipt.selected_file_count == 3
    assert [(item.path, item.reason) for item in result.receipt.excluded_files] == [
        ("large.bin", "oversize")
    ]
    assert len(result.exchanges) == 6
    assert all(exchange.result for exchange in result.exchanges)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    receipts = custody_github_mcp_code_materialization_v1(
        result, authority=authority, objects=objects, broker=broker
    )
    assert len(receipts) == len(result.exchanges)
    assert objects.write_count == len(result.exchanges)
    assert broker.publish_count == len(result.exchanges)
    existing = github_mcp_code_source_receipt_v1(result.receipt)
    assert existing.workspace_tree_digest == result.receipt.workspace_tree_digest
    assert existing.repository_commit_sha == COMMIT


def test_blob_identity_mismatch_fails_and_removes_partial_workspace(tmp_path: Path) -> None:
    authority = _authority()
    destination = tmp_path / "workspace"
    materializer = GitHubMcpCodeMaterializerV1(
        authority,
        _Client(corrupt_worker=True),
        current_authority=lambda: authority,
        clock=lambda: NOW,
    )

    with pytest.raises(GitHubAcquisitionConflict, match="exact tree identity"):
        materializer.materialize(
            GitHubMcpSelectedRepositoryV1(repository_id=501, owner="acme", name="widgets"),
            ref="main",
            destination=destination,
        )
    assert not destination.exists()


def test_custodied_exchange_cache_resumes_without_provider_refetch(tmp_path: Path) -> None:
    authority = _authority()
    protocol = _Client()
    custodied = []
    first = GitHubMcpCodeMaterializerV1(
        authority,
        protocol,
        current_authority=lambda: authority,
        clock=lambda: NOW,
        exchange_sink=custodied.append,
    ).materialize(
        GitHubMcpSelectedRepositoryV1(repository_id=501, owner="acme", name="widgets"),
        ref="main",
        destination=tmp_path / "first",
    )
    cached = {item.resource_id: item for item in custodied}
    resumed_protocol = _Client()
    resumed = GitHubMcpCodeMaterializerV1(
        authority,
        resumed_protocol,
        current_authority=lambda: authority,
        clock=lambda: NOW,
        cached_exchange=lambda resource_id, _tool, _arguments: cached.get(resource_id),
        exchange_sink=lambda _exchange: pytest.fail("cached exchange was custodied twice"),
    ).materialize(
        GitHubMcpSelectedRepositoryV1(repository_id=501, owner="acme", name="widgets"),
        ref="main",
        destination=tmp_path / "resumed",
    )

    assert resumed_protocol.calls == []
    assert resumed.receipt == first.receipt
    assert len(custodied) == len(first.exchanges)
