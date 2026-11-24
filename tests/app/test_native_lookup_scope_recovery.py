"""Named State roots share issued authority across native consumers and cold recovery."""

import asyncio
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.foundation import HandleKind, RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider, ScriptedProvider
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import GoalOperation, RunCapability, reconciliation_request
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.semantic_loop.test_investigations import _open_effect
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client, reference_choices, short_context
from tests.support.semantic_loop_object_states import _start_run


def test_native_named_state_scope_reaches_goal_inquiry_original_and_cold_recovery(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Atlas incident recovery requires action.",),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    atlas = register_object(app.objects, tenant, "Atlas", "native-lookup-atlas")
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (atlas,), viewer)
    atlas_support = commit_evidence(
        app.evidence,
        tenant,
        source="native-atlas-support",
        item="baseline",
        content="Atlas retains its independently verified baseline controls.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, atlas_support, (atlas,), viewer)
    _seed_state(app, tenant, viewer, atlas, atlas_support, 3)
    boreal = register_object(app.objects, tenant, "Boreal", "native-lookup-boreal")
    cobalt = register_object(app.objects, tenant, "Cobalt", "native-lookup-cobalt")
    original_text = "Boreal retains its independently verified baseline controls."
    original = commit_evidence(
        app.evidence,
        tenant,
        source="native-lookup-support",
        item="boreal",
        content=original_text,
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, original, (boreal,), viewer)
    _seed_state(app, tenant, viewer, boreal, original, 7)
    context = _start_run(
        app.retrieval,
        app.journal,
        tenant,
        viewer,
        original,
        "native-lookup-focus-seed",
    )
    app.goals.apply(
        tenant,
        RunId("native-lookup-focus-seed"),
        viewer,
        (
            GoalOperation(
                goal_id="verify-boreal",
                operation="add",
                ordinal=1,
                expected_version=0,
                owner_object_id=boreal.object_id,
                desired_state="Verify Boreal baseline controls.",
                grounded_object_ids=(boreal.object_id,),
                operation_evidence_ids=(original.evidence_id,),
                supporting_evidence_ids=(original.evidence_id,),
                reason="Existing verification pursuit.",
                access_scope_digest=context.snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=0,
    )
    inquiry = app.investigations.apply_effects(
        tenant,
        RunId("native-lookup-focus-seed"),
        (
            _open_effect(
                question="What is Boreal's verified capacity?",
                resolution_need="A witnessed capacity measurement.",
                seed_evidence_ids=(original.evidence_id,),
                focus_object_ids=(boreal.object_id,),
            ),
        ),
        (),
        max_open=100,
        inactivity_window=5000,
    ).opened_investigation_ids[0]
    with connection_factory() as connection:
        bindings = connection.execute(
            "SELECT to_jsonb(t) FROM objects.evidence_binding_decisions t "
            "ORDER BY to_jsonb(t)::text",
        ).fetchall()
        prior_entries = connection.execute(
            "SELECT entry_version_id FROM semantic_runs.object_local_state_entry_versions",
        ).fetchall()
    assert len(prior_entries) == 10
    events = []
    inside_lookup = [False]
    recovery_writes = [0]
    lookup_failed = [False]
    original_lookup = _BatchSession.lookup
    original_save = _BatchSession.save_recovery

    def fail_after_state_recipe_write(session):
        original_save(session)
        if inside_lookup[0] and not lookup_failed[0]:
            recovery_writes[0] += 1
            if recovery_writes[0] == 2:
                assert {boreal.object_id, cobalt.object_id} <= set(
                    session._state_context_object_ids
                )
                assert {
                    (trigger.evidence_id, boreal.object_id),
                    (trigger.evidence_id, cobalt.object_id),
                } <= set(session._lookup_state_reads)
                lookup_failed[0] = True
                raise RuntimeError("injected lookup write rollback")

    def checked_lookup(session, lookup):
        before = (
            session.lookups.copy(),
            session.lookup_seen.copy(),
            {key: dict(value) for key, value in session.candidate_selectors.items()},
            session.issued.copy(),
            session._state_context_object_ids,
            session._lookup_state_reads.copy(),
        )
        with connection_factory() as connection:
            persisted = connection.execute(
                "SELECT lookups_json,recovery_json FROM "
                "workflow_assimilation.shared_identity_sessions WHERE tenant_id=%s AND batch_id=%s",
                (str(tenant), session.batch_id),
            ).fetchone()
        try:
            return original_lookup(session, lookup)
        except BaseException:
            assert (
                session.lookups,
                session.lookup_seen,
                session.candidate_selectors,
                session.issued,
                session._state_context_object_ids,
                session._lookup_state_reads,
            ) == before
            with connection_factory() as connection:
                assert (
                    connection.execute(
                        "SELECT lookups_json,recovery_json FROM "
                        "workflow_assimilation.shared_identity_sessions "
                        "WHERE tenant_id=%s AND batch_id=%s",
                        (str(tenant), session.batch_id),
                    ).fetchone()
                    == persisted
                )
            raise

    monkeypatch.setattr(_BatchSession, "save_recovery", fail_after_state_recipe_write)
    monkeypatch.setattr(_BatchSession, "lookup", checked_lookup)

    class Model(CodexCliProvider):
        def __init__(self, *, resumed=False):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)
            self.resumed = resumed

        def propose_atomic_joint_batch(self, turn, sources, *args, **kwargs):
            projected = reconciliation_request(turn, identity_pending=True)
            self.references = reference_choices(projected, sources)
            self.context = short_context(projected, sources)
            self.snapshot = turn.context.snapshot
            if not self.resumed:
                prior_owner = make_run_handle(
                    tenant,
                    turn.context.snapshot,
                    HandleKind.OBJECT,
                    str(boreal.object_id),
                )
                assert all(item.object_handle != prior_owner for item in turn.object_local_states)

            def forbidden(*args, **kwargs):
                raise AssertionError("Named State/Goal/inquiry/original reads rebuilt bootstrap")

            monkeypatch.setattr(app.retrieval, "bootstrap", forbidden)
            return super().propose_atomic_joint_batch(turn, sources, *args, **kwargs)

        def review_core_goal_participation(self, *args, **kwargs):
            raise AssertionError("Independent model reviewer is disabled")

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            assert "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt
            objects = {
                item.canonical_name: item.object.token for item in self.context.object_catalog
            }

            async def drive():
                async with client(command, environment) as sdk:
                    query = {
                        "lookup": {
                            "sources": [
                                {"source": "S1", "names": ["Boreal", "Cobalt"]},
                            ]
                        }
                    }
                    inside_lookup[0] = True
                    try:
                        looked = await sdk.call_tool("lookup_objects", query)
                        if not self.resumed:
                            assert lookup_failed[0] and looked.is_error, looked
                            events.append("lookup_explicit_retry")
                            looked = await sdk.call_tool("lookup_objects", query)
                    finally:
                        inside_lookup[0] = False
                    assert not looked.is_error, looked
                    catalog_delta = looked.structured_content.get("context_delta", {}).get(
                        "object_catalog", {}
                    )
                    objects.update(
                        {
                            row["canonical_name"]: row["handle"]
                            for row in catalog_delta.get("upsert", ())
                            if "canonical_name" in row
                        }
                    )
                    assert all(objects[name].startswith("R") for name in ("Boreal", "Cobalt"))
                    reads = {row["object"]: row for row in looked.structured_content["state_reads"]}
                    assert reads[objects["Boreal"]]["status"] == "nonempty"
                    assert reads[objects["Boreal"]]["total_entries"] == 7
                    assert reads[objects["Cobalt"]]["status"] == "empty"
                    assert reads[objects["Cobalt"]]["total_entries"] == 0
                    original_reference = None
                    for name in ("Boreal", "Cobalt"):
                        owner = objects[name]
                        goals = await sdk.call_tool("lookup_goals", {"query": {"owner": owner}})
                        assert not goals.is_error, goals
                        assert goals.structured_content.get("complete"), goals
                        if name == "Boreal":
                            (goal,) = goals.structured_content["goals"]
                            assert goal["desired_state"] == "Verify Boreal baseline controls."
                            original_reference = goal["basis_evidence"][0]["token"]
                        else:
                            assert goals.structured_content["goals"] == []
                        inquiries = await sdk.call_tool(
                            "lookup_investigations",
                            {
                                "query": {
                                    "question": "What is Boreal's verified capacity?",
                                    "resolution_need": "A witnessed capacity measurement.",
                                    "focus_objects": [owner],
                                }
                            },
                        )
                        assert not inquiries.is_error, inquiries
                        assert inquiries.structured_content["reference_authority"] == "reuse_only"
                        if name == "Boreal":
                            assert any(
                                item["question"] == "What is Boreal's verified capacity?"
                                for item in inquiries.structured_content["items"]
                            )
                    assert original_reference is not None
                    read = await sdk.call_tool(
                        "read_evidence",
                        {
                            "reads": [
                                {
                                    "evidence": original_reference,
                                    "start": 0,
                                    "end": len(original_text),
                                }
                            ]
                        },
                    )
                    assert not read.is_error, read
                    assert original_text in str(read.structured_content) or read.structured_content[
                        "reads"
                    ][0].get("already_read"), read
                    events.append("cold_scope_read" if self.resumed else "live_scope_read")
                    if not self.resumed:
                        return {"interrupted": True}
                    response = {
                        "identity_batch": None,
                        "response": {
                            "kind": "finalize",
                            "objects": [
                                {
                                    "object": objects["Atlas"],
                                    "beliefs": [
                                        {
                                            "decision": "current",
                                            "stable_question": "What action is pending at Atlas?",
                                            "current_answer": (
                                                "Atlas incident recovery requires action."
                                            ),
                                            "admission_path": "direct_durable",
                                            "basis_evidence_handles": [
                                                self.context.trigger_evidence_handles[0].token
                                            ],
                                            "contextual_objects": [],
                                            "consequence": "Preserve the architecture.",
                                        }
                                    ],
                                    "remove": [],
                                }
                            ],
                            "goal_updates": [],
                            "open_investigations": [],
                            "investigation_decisions": [],
                        },
                    }
                    receipt = await assess_fixture_support(
                        sdk, await sdk.call_tool("stage_state_changes", {"submission": response})
                    )
                    assert not receipt.is_error, receipt
                    assert receipt.structured_content["settled"], receipt
                    return {
                        "result": {"reviewed_draft": receipt.structured_content["draft_digest"]}
                    }

            result = asyncio.run(drive())
            if result.get("interrupted"):
                raise RuntimeError("interrupt after native named scope acquisition")
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    with pytest.raises(RuntimeError, match="interrupt after native named scope acquisition"):
        SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, (trigger.evidence_id,))
    with connection_factory() as connection:
        recovery = connection.execute(
            "SELECT recovery_json FROM workflow_assimilation.shared_identity_sessions",
        ).fetchone()[0]
        assert (
            {str(boreal.object_id), str(cobalt.object_id)}
            <= set(recovery["state_context_object_ids"])
            <= {str(atlas.object_id), str(boreal.object_id), str(cobalt.object_id)}
        )
        assert str(original.evidence_id) in recovery["document_read_evidence_ids"]
    app = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=CONFIG,
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    assert (
        SharedIdentityBatchRunner(app, Model(resumed=True), CONFIG)
        .run(
            viewer,
            (trigger.evidence_id,),
        )
        .acknowledged
    )
    assert events == ["lookup_explicit_retry", "live_scope_read", "cold_scope_read"]

    def forbidden(*args, **kwargs):
        raise AssertionError("Completed cold replay contacted a model")

    cold = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=CONFIG,
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    replay = SharedIdentityBatchRunner(
        cold,
        CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden),
        CONFIG,
    ).run(viewer, (trigger.evidence_id,))
    assert replay.replayed
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT to_jsonb(t) FROM objects.evidence_binding_decisions t "
                "ORDER BY to_jsonb(t)::text",
            ).fetchall()
            == bindings
        )
        current_entries = connection.execute(
            "SELECT entry_version_id FROM semantic_runs.object_local_state_entry_versions",
        ).fetchall()
        assert set(prior_entries) < set(current_entries) and len(current_entries) == 11
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions",
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT progress_count FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry,),
        ).fetchone() == (0,)
