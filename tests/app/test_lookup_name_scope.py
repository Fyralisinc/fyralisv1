"""Different semantic lookup names do not inherit one another's candidate pagination."""

import asyncio
import copy
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.connectors import normalize_document
from fyralis.foundation import SourceInstanceId
from fyralis.objects import MergeObjectsRequest
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.identity_wire import reconciliation_belief_upserts
from fyralis.semantic_loop import RunCapability
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.app.test_late_required_review_recovery import state_rows
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


def setup_lookup(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Atlas reports an operating capacity of eight jobs.",),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
    )
    atlas = register_object(app.objects, tenant, "Atlas", "lookup-name-atlas")
    mosaic = register_object(app.objects, tenant, "Mosaic service", "lookup-name-mosaic")
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (atlas,), viewer)
    _seed_state(app, tenant, viewer, mosaic, trigger, 1)
    return app, ids, viewer, atlas, mosaic


def recipe(session):
    return copy.deepcopy(
        (
            session.lookups,
            session.lookup_seen,
            session.candidate_selectors,
            session.issued,
            session._state_context_object_ids,
            session._lookup_state_reads,
            session.retained_state_entry_handles,
        )
    )


def persisted_recipe(connect, tenant, batch):
    with connect() as connection:
        return connection.execute(
            "SELECT lookups_json,recovery_json FROM workflow_assimilation.shared_identity_sessions "
            "WHERE tenant_id=%s AND batch_id=%s",
            (str(tenant), batch),
        ).fetchone()


def test_native_broad_then_new_exact_name_reads_state_after_rollback_and_publishes(
    connection_factory,
    tenant,
    monkeypatch,
    record_property,
):
    app, ids, viewer, atlas, mosaic = setup_lookup(connection_factory, tenant)
    before = state_rows(connection_factory)
    calls, inspected_sessions, failures = [], [], []
    active_lookup = [False]
    original_lookup, original_save = _BatchSession.lookup, _BatchSession.save_recovery

    def fail_after_scope_save(session):
        original_save(session)
        if (
            active_lookup[0]
            and not failures
            and mosaic.object_id in session._state_context_object_ids
        ):
            failures.append("after-scope-save")
            raise RuntimeError("injected exact-name scope rollback")

    def checked_lookup(session, query):
        if not inspected_sessions:
            inspected_sessions.append(session)
        old, durable = (
            recipe(session),
            persisted_recipe(connection_factory, tenant, session.batch_id),
        )
        exact = any(
            " ".join(name.split()).casefold() == "mosaic service"
            for item in query.sources
            for name in item.names
        )
        active_lookup[0] = exact
        try:
            return original_lookup(session, query)
        except RuntimeError:
            assert recipe(session) == old
            assert persisted_recipe(connection_factory, tenant, session.batch_id) == durable
            raise
        finally:
            active_lookup[0] = False

    monkeypatch.setattr(_BatchSession, "save_recovery", fail_after_scope_save)
    monkeypatch.setattr(_BatchSession, "lookup", checked_lookup)

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            calls.append("author")
            packet = json.loads(
                prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1].split(
                    "\nBELIEF_RECONCILIATION_REQUEST_JSON_END", 1
                )[0]
            )
            cards, _ = json.JSONDecoder().raw_decode(prompt.split("identity_sources=", 1)[1])
            source = cards[0]["source"]
            owner = next(
                row["handle"]
                for row in packet["object_catalog"]
                if row["canonical_name"] == "Atlas"
            )

            async def drive():
                async with client(command, environment) as sdk:
                    proposal = {
                        "identity_batch": None,
                        "response": {
                            "kind": "finalize",
                            "objects": [
                                {
                                    "object": owner,
                                    "beliefs": [
                                        {
                                            "decision": "current",
                                            "stable_question": "What is Atlas capacity?",
                                            "current_answer": (
                                                "Atlas reports an operating capacity of eight jobs."
                                            ),
                                            "admission_path": "direct_durable",
                                            "consequence": "Retains capacity.",
                                            "basis_evidence_handles": [
                                                packet["trigger_evidence_handles"][0]
                                            ],
                                            "contextual_objects": [],
                                        }
                                    ],
                                    "remove": [],
                                }
                            ],
                            "open_investigations": [],
                            "investigation_decisions": [],
                        },
                    }
                    accepted = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "stage_state_changes",
                                {
                                    "submission": proposal,
                                },
                            ),
                        )
                    ).structured_content
                    assert accepted["settled"], accepted
                    broad = (
                        await sdk.call_tool(
                            "lookup_objects",
                            {
                                "lookup": {
                                    "sources": [{"source": source, "names": ["Mosaic"]}],
                                }
                            },
                        )
                    ).structured_content
                    (candidate,) = broad["sources"][0]["candidates"]
                    assert candidate["name"] == "Mosaic service"
                    assert not broad["context_delta"].get("required_state_review_entry_handles")
                    exact_query = {
                        "lookup": {
                            "sources": [
                                {
                                    "source": source,
                                    "names": [candidate["name"]],
                                }
                            ]
                        }
                    }
                    # No exact-question workaround or model-authored page state is supplied.
                    first = await sdk.call_tool("lookup_objects", exact_query)
                    assert first.is_error and failures == ["after-scope-save"], first
                    exact = await sdk.call_tool("lookup_objects", exact_query)
                    assert not exact.is_error, exact
                    body = exact.structured_content
                    (again,) = body["sources"][0]["candidates"]
                    assert again["selector"] == candidate["selector"]
                    assert body["draft_status"]["settled"] is False
                    (required,) = body["draft_status"]["required_state_reviews"]
                    assert required["question"] == "Recorded control 00"
                    assert required["object"].startswith("R")
                    assert required["belief"].startswith("R")
                    assert any(
                        row["object"] == required["object"] and row["total_entries"] == 1
                        for row in body["state_reads"]
                    ), body["state_reads"]
                    assert any(
                        row["belief"] == required["belief"]
                        and row["stable_question"] == required["question"]
                        for owner in body["context_delta"]["objects"]["upsert"]
                        if owner["object"] == required["object"]
                        for row in reconciliation_belief_upserts(owner)
                    ), body["context_delta"]
                    # Same normalized query continues its own exhausted page; it must not
                    # reset just because the model changes case or whitespace.
                    before_repeat = recipe(inspected_sessions[0])[1:]
                    repeated = (
                        await sdk.call_tool(
                            "lookup_objects",
                            {
                                "lookup": {
                                    "sources": [
                                        {"source": source, "names": [" MOSAIC   SERVICE "]}
                                    ],
                                }
                            },
                        )
                    ).structured_content
                    assert repeated["sources"][0]["candidates"] == []
                    assert repeated["sources"][0]["more_candidates_available"] is False
                    assert recipe(inspected_sessions[0])[1:] == before_repeat
                    assert state_rows(connection_factory) == before
                    amended = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "additions": [
                                            {
                                                "target": draft_choice(
                                                    body["draft_status"],
                                                    kind="collection",
                                                    label="objects",
                                                ),
                                                "value": {
                                                    "object": required["object"],
                                                    "beliefs": [
                                                        {
                                                            "belief": required["belief"],
                                                            "decision": "unaffected",
                                                        }
                                                    ],
                                                    "remove": [],
                                                },
                                            }
                                        ],
                                    }
                                },
                            ),
                        )
                    ).structured_content
                    assert amended["settled"], amended
                    return {"result": {"done": True}}

            output = asyncio.run(drive())
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
            return subprocess.CompletedProcess(command, 0, "", "")

    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(),oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    runner = SharedIdentityBatchRunner(app, Model(), CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged and calls == ["author"]
    after = state_rows(connection_factory)
    assert all(row in after for row in before) and len(after) == len(before) + 1
    assert [row[0]["object_id"] for row in after if row not in before] == [str(atlas.object_id)]
    assert runner.run(viewer, ids).replayed and calls == ["author"]
    assert state_rows(connection_factory) == after


@pytest.mark.parametrize("authority_change", ["document-entitlement", "candidate-merge"])
def test_native_new_exact_name_preserves_current_authority_and_never_publishes(
    connection_factory,
    tenant,
    record_property,
    authority_change,
):
    app, ids, viewer, atlas, mosaic = setup_lookup(connection_factory, tenant)
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement(str(viewer.principal_id)))),
        "lookup-name-original-document",
    )
    before = state_rows(connection_factory)
    checked = []

    class Reader(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            cards, _ = json.JSONDecoder().raw_decode(prompt.split("identity_sources=", 1)[1])
            source = cards[0]["source"]

            async def drive():
                async with client(command, environment) as sdk:
                    broad = await sdk.call_tool(
                        "lookup_objects",
                        {
                            "lookup": {
                                "sources": [{"source": source, "names": ["Mosaic"]}],
                            }
                        },
                    )
                    assert (
                        not broad.is_error and broad.structured_content["sources"][0]["candidates"]
                    )
                    with connection_factory() as connection:
                        prior = connection.execute(
                            "SELECT lookups_json,recovery_json "
                            "FROM workflow_assimilation.shared_identity_sessions "
                            "WHERE tenant_id=%s",
                            (tenant,),
                        ).fetchone()
                    if authority_change == "document-entitlement":
                        ledger.append_document_entitlement(
                            tenant,
                            SourceInstanceId("knowledge-docs"),
                            "annual-plan",
                            _entitlement(
                                "other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)
                            ),
                            "lookup-name-revoked-document",
                        )
                    else:
                        app.objects.merge(
                            MergeObjectsRequest(
                                tenant_id=tenant,
                                source_object_id=mosaic.object_id,
                                target_object_id=atlas.object_id,
                                expected_object_registry_version=app.objects.object_registry_version(
                                    tenant
                                ),
                            ),
                            "lookup-name-candidate-no-longer-representative",
                        )
                    rejected = await sdk.call_tool(
                        "lookup_objects",
                        {
                            "lookup": {
                                "sources": [{"source": source, "names": ["Mosaic service"]}],
                            }
                        },
                    )
                    assert rejected.is_error, rejected
                    assert "draft_status" not in (rejected.structured_content or {})
                    if authority_change == "candidate-merge":
                        with connection_factory() as connection:
                            assert (
                                connection.execute(
                                    "SELECT lookups_json,recovery_json "
                                    "FROM workflow_assimilation.shared_identity_sessions "
                                    "WHERE tenant_id=%s",
                                    (tenant,),
                                ).fetchone()
                                == prior
                            )
                    assert state_rows(connection_factory) == before
                    checked.append(authority_change)

            asyncio.run(drive())
            raise RuntimeError("new exact-name authority denial verified")

    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(),oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    with pytest.raises(RuntimeError, match="new exact-name authority denial verified"):
        SharedIdentityBatchRunner(app, Reader(), CONFIG).run(viewer, ids)
    assert checked == [authority_change] and state_rows(connection_factory) == before
