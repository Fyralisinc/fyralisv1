"""Expected source misses expose safe correction guidance through native MCP."""

import asyncio

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import TenantId
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.retrieval import RetrievalNotFound
from fyralis.semantic_loop import LearningSourceUnavailable
from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.test_learning_handoffs import search, snapshot


def _call(tools, calls, *, standalone=False):
    options = (
        {
            "learning_search": lambda questions, **kwargs: tools["search_state_history"](
                {"questions": questions, **kwargs}
            ),
            "submit_learning": lambda _: {"status": "accepted"},
        }
        if standalone
        else {"learning_pass_tools": tools}
    )
    with CodexSearchMcpServer(None, **options) as server:

        async def drive():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                return [await session.call_tool(name, payload) for name, payload in calls]

        return asyncio.run(drive())


def _learning_source_port(action):
    # This retrieval fixture intentionally bypasses the scientific-loop adapter.
    # Expose the same semantic expected-error port; providers do not own retrieval errors.
    try:
        return action()
    except RetrievalNotFound as error:
        raise LearningSourceUnavailable(str(error)) from error


@pytest.mark.parametrize("restriction", ["absent", "private", "future", "other_tenant"])
def test_source_miss_feedback_preserves_scope_and_allows_available_read(
    evidence_ledger, retrieval, tenant, restriction
):
    commit_evidence(
        evidence_ledger,
        tenant,
        source="feedback",
        item="visible",
        locator="jira://offline/VISIBLE-1",
        content="Complete available record.",
    )
    cutoff = snapshot(retrieval, tenant) if restriction == "future" else None
    if restriction != "absent":
        commit_evidence(
            evidence_ledger,
            TenantId("another") if restriction == "other_tenant" else tenant,
            source="feedback",
            item="hidden",
            locator="jira://offline/HIDDEN-2",
            content="Never exposed secret.",
            compartments=frozenset({"secret"}) if restriction == "private" else frozenset(),
        )
    cutoff = cutoff or snapshot(retrieval, tenant)

    def read(payload):
        return _learning_source_port(
            lambda: retrieval.read_source_page(
                tenant, principal(tenant), cutoff, payload["source_locator"]
            ).model_dump(mode="json")
        )

    def exact_search(payload):
        return _learning_source_port(
            lambda: search(
                retrieval,
                tenant,
                cutoff,
                "Inspect exact record",
                source_reads=(payload["questions"][0],),
            ).model_dump(mode="json")
        )

    responses = _call(
        {"read_learning_source": read, "search_state_history": exact_search},
        [
            (
                "read_learning_source",
                {"seed_id": "seed", "source_locator": "jira://offline/HIDDEN-2"},
            ),
            ("search_state_history", {"seed_id": "seed", "questions": ["jira://offline/HIDDEN-2"]}),
            (
                "read_learning_source",
                {"seed_id": "seed", "source_locator": "jira://offline/VISIBLE-1"},
            ),
        ],
    )
    missing, rejected_search, available = responses
    assert missing.is_error
    feedback = " ".join(item.text for item in missing.content)
    assert "source_unavailable_in_snapshot" in feedback and "authorized snapshot" in feedback
    assert "exact locator" in feedback and "evidence gap" in feedback
    assert "HIDDEN-2" not in feedback and "Never exposed" not in feedback
    assert rejected_search.is_error
    assert "source_unavailable_in_snapshot" in " ".join(
        item.text for item in rejected_search.content
    )
    assert not available.is_error
    assert available.structured_content["snapshot"] == cutoff.model_dump(mode="json")
    assert [item["content"] for item in available.structured_content["context"]["evidence"]] == [
        "Complete available record."
    ]


@pytest.mark.parametrize(
    "fault", [RuntimeError("internal fault"), PermissionError("access revoked")]
)
@pytest.mark.parametrize("standalone", [False, True])
def test_unexpected_and_authorization_faults_are_not_classified_as_source_misses(fault, standalone):
    def fail(_):
        raise fault

    name = "search_state_history" if standalone else "read_learning_source"
    payload = (
        {"questions": ["unavailable source"]}
        if standalone
        else {"seed_id": "seed", "source_locator": "jira://offline/ANY-1"}
    )
    (response,) = _call(
        {name: fail},
        [
            (name, payload),
        ],
        standalone=standalone,
    )
    assert response.is_error
    assert response.structured_content is None
    assert "source_unavailable_in_snapshot" not in " ".join(item.text for item in response.content)
