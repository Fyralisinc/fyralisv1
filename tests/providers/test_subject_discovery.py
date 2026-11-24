"""Subject choice precedes selective State loading; decisions here are scripted, not live."""

import asyncio
import json
import subprocess
from pathlib import Path

import jsonschema
import pytest

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import ObjectId, RunId
from fyralis.objects import IdentityModelOutput, ObjectKind
from fyralis.objects.discovery import IdentityCandidate
from fyralis.providers import CodexCliConfig, CodexCliProvider, ScriptedProvider
from fyralis.providers.codex_cli import _atomic_joint_target_payload, _native_joint_payload
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    GoalOperation,
    ReconciledBelief,
    ReconciledObject,
    RunCapability,
    reconciliation_request,
)
from fyralis.semantic_loop.runtime import _object_local_state_contexts
from tests.app.test_catalog_state_lookup_flow import _canonical_rows, _seed_state
from tests.providers.shared_identity_fixture import SharedFixture
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.semantic_loop.test_explicit_state_read_selection import read_case
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client

ANSWER = "At 11:10 UTC vibration was 4.2 mm/s; diagnosis and inspection remain unknown."
MAPPING = "Operations Log carries Testnet Delta machine observations; a reading is not a diagnosis."


def _projection(turn, request, state, handles, *, correction=False):
    current = turn.model_copy(
        update={
            "context": request.context,
            "object_state_target_handles": tuple(handles.values()),
            "object_local_states": _object_local_state_contexts(request, state),
            "model_evidence_handles": request.context.trigger.evidence_handles,
        }
    )
    projected = reconciliation_request(current, identity_pending=True)
    if correction:
        return _atomic_joint_target_payload(projected, {}, {"targets": []})
    # The real source/Goal cards can reference a catalog-only subject. Keep that explicit
    # here instead of accidentally relying on State selection to keep its identity visible.
    return _native_joint_payload(
        projected,
        source_cards=[{"known_subjects": [h.token for h in handles.values()]}],
    )


def test_catalog_subject_visibility_tracks_current_selection_and_reconstruction():
    turn, request, state, target, handles = read_case()
    original = request.model_dump_json()
    before = _projection(turn, request, state, handles)
    catalog = {row["handle"]: row for row in before["object_catalog"]}
    owner = handles[target.object_id].token
    assert catalog[owner]["state_context"] == "not_selected"
    assert owner not in {row["object"] for row in before["objects"]}
    assert "state_read" not in catalog[owner]
    correction_before = _projection(turn, request, state, handles, correction=True)
    assert (
        next(c for c in correction_before["issued_objects"] if c["object"]["token"] == owner)[
            "state_context"
        ]
        == "not_selected"
    )
    selected = {row["object"] for row in before["objects"]}
    assert selected and all(catalog[h]["state_context"] == "selected" for h in selected)

    request = request.model_copy(
        update={
            "state_read_selections": ((state.exposure.evidence[0].evidence_id, target.object_id),),
        }
    )
    after = _projection(turn, request, state, handles)
    (row,) = [row for row in after["objects"] if row["object"] == owner]
    assert row["state_read"]["status"] == "nonempty"
    assert row["state_read"]["total_entries"] == 40
    assert 0 < row["state_read"]["selected_entries"] <= 32
    assert not row["state_read"]["complete"]
    assert (
        next(c for c in after["object_catalog"] if c["handle"] == owner)["state_context"]
        == "selected"
    )
    correction_after = _projection(turn, request, state, handles, correction=True)
    assert (
        next(c for c in correction_after["issued_objects"] if c["object"]["token"] == owner)[
            "state_context"
        ]
        == "selected"
    )
    restored = type(request).model_validate_json(request.model_dump_json())
    assert _projection(turn, restored, state, handles) == after
    assert _projection(turn, restored, state, handles, correction=True) == correction_after
    assert _projection(turn, type(request).model_validate_json(original), state, handles) == before
    assert state.context.visible_evidence[0].bound_object_handles == (
        handles[ObjectId("protected")],
    )


def test_identity_only_batch_lookup_does_not_advertise_a_state_read():
    with CodexSearchMcpServer(
        lambda _: None,
        identity_batch_tools={"lookup": lambda _: {"sources": []}},
    ) as server:
        command = (
            "mcp_servers.fyralis_search.url=" + json.dumps(server.url),
            "mcp_servers.fyralis_search.bearer_token_env_var="
            + json.dumps(server.token_environment_variable),
        )

        async def listed():
            async with client(command, {server.token_environment_variable: server.token}) as sdk:
                tool = next(t for t in (await sdk.list_tools()).tools if t.name == "lookup_objects")
                assert "state_reads" not in tool.description
                assert "context_delta" not in tool.description
                jsonschema.validate(
                    {
                        "lookup": {
                            "sources": [
                                {
                                    "source": "S1",
                                    "names": ["Testnet Delta"],
                                }
                            ]
                        }
                    },
                    tool.input_schema,
                )

        asyncio.run(listed())


@pytest.mark.parametrize("interrupt", [False, True], ids=["ordinary", "cold-publication-recovery"])
def test_channel_mapping_subject_read_stages_once_publishes_and_cold_replays(
    connection_factory,
    tenant,
    interrupt,
):
    capabilities = frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL})
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Operations Log reports: " + ANSWER,),
        write_capabilities=capabilities,
    )
    channel = register_object(app.objects, tenant, "Operations Log", "source-channel")
    machine = register_object(app.objects, tenant, "Testnet Delta", "real-subject")
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (channel,), viewer)
    seeds = []
    for owner, text in ((channel, MAPPING), (machine, "Testnet Delta retains baseline controls.")):
        source = commit_evidence(
            app.evidence,
            tenant,
            source="subject-mapping",
            item=str(owner.object_id),
            content=text,
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        )
        bind_objects(app.objects, source, (owner,), viewer)
        seeds.append(source)
    # Saturate the 32-entry initial envelope with directly bound channel State.
    # Short rows make the entry limit decisive, avoiding accidental spare-text admission.
    context, old_channel = _seed_state(app, tenant, viewer, channel, seeds[0], 40)
    _, old_machine = _seed_state(app, tenant, viewer, machine, seeds[1], 40)
    app.goals.apply(
        tenant,
        RunId("seed-Operations-Log"),
        viewer,
        (
            GoalOperation(
                goal_id="monitor-subject",
                operation="add",
                ordinal=1,
                expected_version=0,
                owner_object_id=channel.object_id,
                desired_state=MAPPING,
                grounded_object_ids=(channel.object_id,),
                contextual_object_ids=(machine.object_id,),
                operation_evidence_ids=(seeds[0].evidence_id,),
                supporting_evidence_ids=(seeds[0].evidence_id,),
                reason="Maintain the channel's monitoring coverage, not a machine diagnosis.",
                access_scope_digest=context.snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=0,
    )
    before = _canonical_rows(connection_factory)

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)
            self.contacts = []
            self.stages = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            self.request = reconciliation_request(request, identity_pending=True)
            self.current = lambda: reconciliation_request(current(), identity_pending=True)
            return super().propose_atomic_joint_batch(
                request,
                sources,
                search,
                lookup,
                current,
                **kwargs,
            )

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            if "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt:
                self.contacts.append("author")
                payload = json.loads(
                    prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1].split(
                        "\nBELIEF_RECONCILIATION_REQUEST_JSON_END", 1
                    )[0]
                )
                catalog = {row["canonical_name"]: row for row in payload["object_catalog"]}
                channel_ref, subject_ref = (
                    catalog[name]["handle"]
                    for name in (
                        "Operations Log",
                        "Testnet Delta",
                    )
                )
                assert catalog["Operations Log"]["state_context"] == "selected"
                assert catalog["Testnet Delta"]["state_context"] == "not_selected"
                assert subject_ref not in {row["object"] for row in payload["objects"]}
                channel_state = next(
                    row for row in payload["objects"] if row["object"] == channel_ref
                )
                mapping_ref = channel_state["current_beliefs"][0]["basis_evidence_handles"][0]

                async def write():
                    async with client(command, environment) as sdk:
                        tool = next(
                            t for t in (await sdk.list_tools()).tools if t.name == "lookup_objects"
                        )
                        assert (
                            "state_reads" in tool.description
                            and "context_delta" in tool.description
                        )
                        assert "exact" in tool.description.lower() and "S#" in tool.description
                        read = await sdk.call_tool(
                            "read_evidence",
                            {
                                "reads": [
                                    {
                                        "evidence": mapping_ref,
                                        "part": "full",
                                    }
                                ]
                            },
                        )
                        assert not read.is_error, read
                        (read_range,) = read.structured_content["reads"]
                        assert read_range["start"] == 0 and read_range["end"] == len(MAPPING)
                        assert MAPPING in json.dumps(read.structured_content) or (
                            read_range["already_read"] and MAPPING in json.dumps(payload)
                        )
                        looked = await sdk.call_tool(
                            "lookup_objects",
                            {
                                "lookup": {
                                    "sources": [
                                        {
                                            "source": "S1",
                                            "names": ["Testnet Delta"],
                                        }
                                    ]
                                }
                            },
                        )
                        assert not looked.is_error, looked
                        delta = looked.structured_content
                        state_read = next(
                            r for r in delta["state_reads"] if r["object"] == subject_ref
                        )
                        assert (
                            state_read["status"] == "nonempty" and state_read["total_entries"] == 40
                        )
                        assert (
                            0 < state_read["selected_entries"] <= 32 and not state_read["complete"]
                        )
                        assert (
                            next(
                                c
                                for c in delta["context_delta"]["object_catalog"]["upsert"]
                                if c["handle"] == subject_ref
                            )["state_context"]
                            == "selected"
                        )
                        updated = next(
                            o
                            for o in delta["context_delta"]["objects"]["upsert"]
                            if o["object"] == subject_ref
                        )
                        assert len(updated["current_beliefs"]) == state_read["selected_entries"]
                        assert (
                            sum(
                                len(b["stable_question"]) + len(b["current_answer"])
                                for b in updated["current_beliefs"]
                            )
                            <= 8000
                        )
                        now = _native_joint_payload(self.current())
                        assert (
                            next(
                                c
                                for c in now["object_catalog"]
                                if c["canonical_name"] == "Testnet Delta"
                            )["state_context"]
                            == "selected"
                        )
                        assert _canonical_rows(connection_factory) == before
                        proposal = {
                            "identity_batch": None,
                            "response": {
                                "kind": "finalize",
                                "objects": [
                                    {
                                        "object": subject_ref,
                                        "beliefs": [
                                            {
                                                "decision": "current",
                                                "stable_question": (
                                                    "What was observed at 11:10 UTC?"
                                                ),
                                                "current_answer": ANSWER,
                                                "admission_path": "direct_durable",
                                                "basis_evidence_handles": [
                                                    payload["trigger_evidence_handles"][0],
                                                    mapping_ref,
                                                ],
                                                "contextual_objects": [],
                                                "consequence": (
                                                    "The reading does not establish a diagnosis."
                                                ),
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
                        staged_result = await assess_fixture_support(
                            sdk,
                            await sdk.call_tool("stage_state_changes", {"submission": proposal}),
                        )
                        self.stages += 1
                        assert not staged_result.is_error, staged_result
                        assert staged_result.structured_content["settled"], staged_result
                        return {"result": {"done": True}}

                result = asyncio.run(write())
            else:
                raise AssertionError("Core assimilation cannot dispatch a reviewer contact")
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            jsonschema.validate(result, schema)
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()

    def cold_runner():
        def forbidden(*args, **kwargs):
            raise AssertionError("Cold subject recovery cannot call a model")

        cold = compose_runtime(
            connection_factory,
            ScriptedProvider(()),
            identity_model=NoModel(),
            semantic_config=CONFIG,
            normal_write_capabilities=capabilities,
        )
        return SharedIdentityBatchRunner(
            cold,
            CodexCliProvider(
                CodexCliConfig(),
                runner=forbidden,
                tool_runner=forbidden,
            ),
            CONFIG,
        )

    def fail_publication(stage):
        if stage == "after_state_commit":
            raise RuntimeError("interrupted subject publication")

    if interrupt:
        with pytest.raises(RuntimeError, match="interrupted subject publication"):
            SharedIdentityBatchRunner(app, model, CONFIG, fault=fail_publication).run(viewer, ids)
        assert _canonical_rows(connection_factory) == before
    result = (cold_runner() if interrupt else SharedIdentityBatchRunner(app, model, CONFIG)).run(
        viewer, ids
    )
    assert result.acknowledged and model.contacts == ["author"] and model.stages == 1
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("subject-after"))
    states = {
        t.object_id: t.current
        for t in app.object_states.load(
            tenant,
            viewer,
            snapshot,
            (channel.object_id, machine.object_id),
        ).targets
    }
    assert {e.entry_version_id for e in states[channel.object_id].active_entries} == {
        e.entry_version_id for e in old_channel
    }
    machine_entries = states[machine.object_id].active_entries
    assert {e.entry_version_id for e in old_machine} < {e.entry_version_id for e in machine_entries}
    (observed,) = [e for e in machine_entries if e.statement == ANSWER]
    assert set(observed.full_support_evidence_ids) == {ids[0], seeds[0].evidence_id}
    assert len(observed.full_support_evidence_ids) == 2
    after = _canonical_rows(connection_factory)
    assert (
        after["objects.evidence_binding_decisions"] == before["objects.evidence_binding_decisions"]
    )
    assert after["semantic_runs.goal_versions"] == before["semantic_runs.goal_versions"]
    assert cold_runner().run(viewer, ids).replayed
    assert _canonical_rows(connection_factory) == after


@pytest.mark.parametrize("uncertainty", ["unresolved", "ambiguous"])
def test_unknown_or_competing_subjects_retain_fact_without_automatic_identity_binding(uncertainty):
    fixture = SharedFixture("uncertain")
    fixture.context = fixture.context.model_copy(
        update={
            "candidates": tuple(
                IdentityCandidate(object_id=ObjectId(key), name=name, kind=ObjectKind.PROJECT)
                for key, name in (("C1", "East recovery project"), ("C2", "West recovery project"))
            )
        }
    )
    output = IdentityModelOutput.model_validate_json(
        json.dumps(
            {
                "proposals": [
                    {
                        "mention": {"text": "recovery work", "quote": fixture.context.trigger.text},
                        "action": uncertainty,
                        "targets": ["C1", "C2"] if uncertainty == "ambiguous" else [],
                        "local_id": None,
                        "name": None,
                        "kind": None,
                        "support": [],
                        "reason": (
                            "The source does not identify which continuing recovery project "
                            "it concerns."
                        ),
                        "author_fallback": False,
                    }
                ]
            }
        )
    )
    accepted = fixture.apply(output)
    assert accepted["local_to_object_handles"] == {}
    assert fixture.turn.context.visible_evidence[0].bound_object_handles == ()
    assert fixture.anchored.proposals[0].action == uncertainty
    assert fixture.anchored.proposals[0].targets == (
        ("C1", "C2") if uncertainty == "ambiguous" else ()
    )
    fallback = fixture.turn.company_state_fallback_handle
    assert fallback is not None
    fact = (
        "Recovery work needs a cancellation-safe checkpoint by August 7; its project is unresolved."
    )
    compiled = fixture.compile(
        BeliefReconciliationOutput(
            objects=(
                ReconciledObject(
                    object=fallback,
                    beliefs=(
                        ReconciledBelief(
                            belief=None,
                            topic="What checkpoint does the unidentified recovery work need?",
                            statement=fact,
                            admission_path="direct_durable",
                            consequence="Preserves the deadline without guessing a project.",
                            basis_evidence_handles=fixture.turn.context.trigger.evidence_handles,
                        ),
                    ),
                ),
            )
        )
    )
    (call,) = compiled.calls
    assert call.object == fallback and call.add[0].statement == fact
    assert call.add[0].basis_evidence_handles == fixture.turn.context.trigger.evidence_handles
