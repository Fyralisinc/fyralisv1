"""Provider-free proof of acquisition, explicit uncertainty and native correction."""

import asyncio
import copy
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import TenantId
from fyralis.objects import IdentityReviewReader, ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import IdentityReviewSession
from tests.app.test_learning_identity_review import _add, _app, _draft
from tests.support.objects_postgres_registry import _commit_evidence, _principal
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


def _snapshot(connect):
    """All application tables, including State, Goals, admission and durable queues."""
    with connect() as c:
        tables = c.execute(
            "SELECT table_schema,table_name FROM information_schema.tables "
            "WHERE table_type='BASE TABLE' "
            "AND table_schema NOT IN ('pg_catalog','information_schema') "
            "ORDER BY table_schema,table_name"
        ).fetchall()
        return {
            f"{schema}.{table}": c.execute(
                f'SELECT to_jsonb(t)::text FROM "{schema}"."{table}" t ORDER BY to_jsonb(t)::text'
            ).fetchall()
            for schema, table in tables
        }


def _session(app, connect, tenant):
    reader = IdentityReviewReader(connect, app.evidence, app.objects)
    principal = _principal(tenant)
    return IdentityReviewSession(
        principal, reader.read(principal), app.evidence, app.objects, reader
    )


def _pair(app, connect, tenant):
    for i, name in enumerate(("Lantern", "Project L")):
        _add(app, connect, tenant, name, f"{name} uses the same team and vendor.", f"item-{i}")


@pytest.mark.parametrize(
    "names,mapping,verdict",
    [
        (("Lantern", "Project L"), "Project L is the renamed Lantern project, ID PRJ-17.", "same"),
        (
            ("Alex Lee", "Alex Lee"),
            "Sales Alex Lee has ID E-17; engineering Alex Lee has ID E-42.",
            "distinct",
        ),
        (("Kochi", "oshi"), None, "unresolved"),
    ],
)
def test_worker_native_search_read_rejection_correction_and_acknowledgment(
    connection_factory, tenant, names, mapping, verdict
):
    calls, events = [], []

    def runner(command, prompt, workspace, timeout, environment, abort):
        calls.append(prompt)
        packet = json.loads(prompt.rsplit("\n", 1)[-1])
        config = dict(arg.split("=", 1) for arg in command if arg.startswith("mcp_servers."))
        prefix = "mcp_servers.fyralis_search"
        assert json.loads(config[prefix + ".enabled_tools"]) == [
            "search_identity_evidence",
            "read_identity_source",
            "submit_identity_review",
        ]
        token = environment[json.loads(config[prefix + ".bearer_token_env_var"])]

        async def exercise():
            async with (
                httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}) as client,
                streamable_http_client(
                    json.loads(config[prefix + ".url"]), http_client=client
                ) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                assert {t.name for t in (await sdk.list_tools()).tools} == {
                    "search_identity_evidence",
                    "read_identity_source",
                    "submit_identity_review",
                }
                override = await sdk.call_tool(
                    "search_identity_evidence",
                    {"pair": "P1", "query": "identitymemo", "tenant": "other"},
                )
                assert override.is_error
                found = (
                    await sdk.call_tool(
                        "search_identity_evidence", {"pair": "P1", "query": "identitymemo"}
                    )
                ).structured_content
                original = [{"source": s["handle"], "quote": s["text"]} for s in packet["sources"]]
                output = {
                    "decisions": [
                        {
                            "pair": "P1",
                            "verdict": verdict,
                            "reason": "Identity-specific source comparison."
                            if mapping
                            else (
                                "Shared team/vendor suggests continuity; "
                                "Kochi-to-oshi identity remains unconfirmed."
                            ),
                            "support": original,
                            "missing_evidence": None,
                        }
                    ]
                }
                if mapping:
                    assert len(found["sources"]) == 1
                    source = found["sources"][0]
                    assert source["handle"] not in {s["handle"] for s in packet["sources"]}
                    assert mapping not in source["text"]
                    assert source["searched_for_pairs"] == ["P1"]
                    output["decisions"][0]["support"].append(
                        {"source": source["handle"], "quote": mapping}
                    )
                    rejected = (
                        await sdk.call_tool("submit_identity_review", {"result": output})
                    ).structured_content
                    assert "read or correct it" in rejected["message"]
                    assert json.loads(rejected["message"])[0]["path"] == (
                        "/decisions/0/support/2/quote"
                    )
                    continuation = None
                    while True:
                        read = (
                            await sdk.call_tool(
                                "read_identity_source",
                                {
                                    "source": source["handle"],
                                    "continuation": continuation,
                                },
                            )
                        ).structured_content
                        continuation = read["continuation"]
                        if mapping in read["text"] or continuation is None:
                            break
                    assert mapping in read["text"]
                else:
                    assert found["sources"] == []
                    assert "not absence proof" in found["coverage"]
                    rejected = (
                        await sdk.call_tool("submit_identity_review", {"result": output})
                    ).structured_content
                    assert "specific missing_evidence" in rejected["message"]
                    output["decisions"][0]["missing_evidence"] = (
                        "An explicit Kochi-to-oshi mapping or distinct project identifiers."
                    )
                corrected = (
                    await sdk.call_tool("submit_identity_review", {"result": output})
                ).structured_content
                assert corrected["acknowledged"] is True

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text('{"completed":true}')
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(), tool_runner=runner, mcp_tool_result_sink=events.append
    )
    app = _app(connection_factory, provider)
    for i, name in enumerate(names):
        _add(
            app,
            connection_factory,
            tenant,
            name,
            f"{name} uses the same team and vendor.",
            f"item-{i}",
            kind=ObjectKind.PERSON if verdict == "distinct" else ObjectKind.PROJECT,
        )
    if mapping:
        _commit_evidence(
            app.evidence, tenant, "identitymemo\n" + "Background. " * 130 + mapping, "mapping"
        )
    before = _snapshot(connection_factory)
    result = app.learning_worker.review_identities(_principal(tenant))
    assert len(calls) == 1  # Injected native runner; no model or paid transport.
    assert result["contract"] == "learning-identity-review-v5-source-quotes"
    decision = result["decisions"][0]
    assert decision["verdict"] == verdict
    assert (decision["missing_evidence"] is not None) == (verdict == "unresolved")
    assert any(e.get("event") == "identity_review_search" for e in events)
    assert _snapshot(connection_factory) == before


def test_later_mapping_requires_new_review_and_can_resolve_previous_gap(connection_factory, tenant):
    app = _app(connection_factory)
    _pair(app, connection_factory, tenant)
    original = _session(app, connection_factory, tenant)
    assert original.search_evidence("P1", "identitymemo")["sources"] == []
    mapping = _commit_evidence(
        app.evidence,
        tenant,
        "identitymemo: Lantern was renamed Project L, ID PRJ-17.",
        "later-mapping",
    )
    assert original.search_evidence("P1", "identitymemo")["sources"] == []
    unresolved = _draft(original)
    unresolved["decisions"][0]["reason"] = (
        "Team continuity suggests sameness; no mapping was available at this review's ceiling."
    )
    assert original.submit(unresolved)["acknowledged"]
    old_result = copy.deepcopy(original.completed_result())
    assert "already acknowledged" in original.search_evidence("P1", "identitymemo")["message"]
    assert "already acknowledged" in original.submit(_draft(original, "same"))["message"]
    fresh = _session(app, connection_factory, tenant)
    acquired = fresh.search_evidence("P1", "identitymemo")["sources"][0]
    assert (
        fresh.population.evidence_sequence
        >= mapping.evidence_sequence
        > original.population.evidence_sequence
    )
    resolved = _draft(fresh, "same")
    resolved["decisions"][0]["support"].append(
        {"source": acquired["handle"], "quote": acquired["text"]}
    )
    assert fresh.submit(resolved)["acknowledged"]
    assert fresh.completed_result()["decisions"][0]["verdict"] == "same"
    assert original.completed_result() == old_result


def test_search_filters_authority_before_limit_and_fixes_evidence_ceiling(
    connection_factory, tenant
):
    app = _app(connection_factory)
    _pair(app, connection_factory, tenant)
    visible = [
        _commit_evidence(app.evidence, tenant, f"identitymemo public record {i}", f"visible-{i}")
        for i in range(5)
    ]
    for i in range(6):
        _commit_evidence(
            app.evidence,
            tenant,
            "identitymemo private",
            f"private-{i}",
            compartments=frozenset({"private"}),
        )
    _commit_evidence(app.evidence, TenantId("other-tenant"), "identitymemo other tenant", "other")
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _entitlement("someone-else"),
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text="identitymemo inaccessible document",
                native_block_id="identity",
            ),
        ),
    )
    ledger.append_document_revision(normalize_document(occurrence), "hidden-doc")
    review = _session(app, connection_factory, tenant)
    _commit_evidence(app.evidence, tenant, "identitymemo newer record", "too-new")
    sources = review.search_evidence("P1", "identitymemo")["sources"]
    assert len(sources) == 4
    assert {s["text"] for s in sources} == {s.candidate.content for s in visible[-4:]}
    assert all("public record" in s["text"] for s in sources)


@pytest.mark.parametrize("phase", ["read", "submit", "return"])
def test_acquired_document_entitlement_is_rechecked_at_every_boundary(
    connection_factory, tenant, phase
):
    app = _app(connection_factory)
    _pair(app, connection_factory, tenant)
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _entitlement("object-test"),
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text="identitymemo Lantern was renamed Project L.",
                native_block_id="identity",
            ),
        ),
    )
    ledger.append_document_revision(normalize_document(occurrence), "mapping-doc")
    review = _session(app, connection_factory, tenant)
    source = review.search_evidence("P1", "identitymemo")["sources"][0]
    output = _draft(review, "same")
    output["decisions"][0]["support"].append({"source": source["handle"], "quote": source["text"]})
    if phase == "return":
        assert review.submit(output)["acknowledged"]
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement("someone-else", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke-discovered",
    )
    if phase == "read":
        assert "access changed" in review.read_source(source["handle"], 0)["message"]
    elif phase == "submit":
        assert "access changed" in review.submit(output)["message"]
    else:
        with pytest.raises(ValueError, match="access changed"):
            review.completed_result()
    assert (
        _session(app, connection_factory, tenant).search_evidence("P1", "identitymemo")["sources"]
        == []
    )


def test_discovered_citations_are_pair_scoped_and_do_not_replace_object_support(
    connection_factory, tenant
):
    app = _app(connection_factory)
    _pair(app, connection_factory, tenant)
    _add(app, connection_factory, tenant, "Separate", "Separate exists.", "third")
    _commit_evidence(app.evidence, tenant, "identitymemo may map the first pair.", "mapping")
    review = _session(app, connection_factory, tenant)
    source = review.search_evidence("P1", "identitymemo")["sources"][0]
    output = _draft(review)
    output["decisions"][1]["support"] = [{"source": source["handle"], "quote": source["text"]}]
    assert "belonging to this pair" in review.submit(output)["message"]
    review.search_evidence("P2", "identitymemo")
    assert review.submit(output)["acknowledged"]
    fresh = _session(app, connection_factory, tenant)
    acquired = fresh.search_evidence("P1", "identitymemo")["sources"][0]
    settled = _draft(fresh)
    settled["decisions"][0].update(
        verdict="same",
        missing_evidence=None,
        support=[{"source": acquired["handle"], "quote": acquired["text"]}],
    )
    assert "both Objects" in fresh.submit(settled)["message"]
    settled["decisions"][0] = _draft(fresh, "same")["decisions"][0]
    assert fresh.submit(settled)["acknowledged"]


def test_search_limits_leave_room_for_explicit_unresolved_completion(connection_factory, tenant):
    app = _app(connection_factory)
    _pair(app, connection_factory, tenant)
    review = _session(app, connection_factory, tenant)
    assert "300 characters" in review.search_evidence("P1", "q" * 301)["message"]
    assert "issued P handle" in review.search_evidence("invented", "mapping")["message"]
    assert review.search_evidence("P1", "missingmapping")["sources"] == []
    assert review.search_evidence("P1", "missingmapping")["sources"] == []
    assert "Four identity searches exhausted" in review.search_evidence("P1", "mapping")["message"]
    output = _draft(review)
    output["decisions"][0]["missing_evidence"] = "  "
    assert "specific missing_evidence" in review.submit(output)["message"]
    output["decisions"][0]["missing_evidence"] = (
        "A project identity mapping or distinguishing identifiers."
    )
    assert review.submit(output)["acknowledged"]
    exhausted = _session(app, connection_factory, tenant)
    for _ in range(16):
        exhausted.search_evidence("P1", "missingmapping")
    assert exhausted.packet()["budget"]["total_calls_remaining"] == 2
    assert exhausted.submit(_draft(exhausted))["acknowledged"]


def test_settled_verdict_with_remaining_gap_can_correct_to_unresolved(connection_factory, tenant):
    app = _app(connection_factory)
    _pair(app, connection_factory, tenant)
    review = _session(app, connection_factory, tenant)
    output = _draft(review, "same")
    output["decisions"][0]["missing_evidence"] = "An explicit rename mapping."
    assert "use unresolved" in review.submit(output)["message"]
    output["decisions"][0]["verdict"] = "unresolved"
    assert review.submit(output)["acknowledged"]
