"""Selective catalog-owner reads through actual MCP; decisions are provider-free."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

import jsonschema
import pytest

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider, ScriptedProvider
from fyralis.providers.codex_cli import _atomic_joint_target_payload, _native_joint_payload
from fyralis.providers.native_joint_wire import expand
from fyralis.semantic_loop import (
    GoalOperation,
    InlineSearchQuestions,
    RunCapability,
    reconciliation_request,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client, reference_choices
from tests.support.semantic_loop_object_states import _start_run

ANSWER = "The fullnode seems down; nobody has confirmed recovery."


def _proposal(request, owner):
    return {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [
                {
                    "object": owner,
                    "beliefs": [
                        {
                            "decision": "current",
                            "stable_question": "What is the latest fullnode incident report?",
                            "current_answer": ANSWER,
                            "admission_path": "direct_durable",
                            "basis_evidence_handles": [request.trigger_evidence_handles[0].token],
                            "contextual_objects": [],
                            "consequence": "Recovery remains unconfirmed.",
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


def _protected_basis(request, owner):
    return (
        next(o for o in request.objects if o.object.token == owner)
        .beliefs[0]
        .basis_evidence_handles[0]
        .token
    )


def _seed_state(app, tenant, viewer, owner, source, count, *, long=False, participants=()):
    run_id = "seed-" + owner.canonical_name.replace(" ", "-")
    context = _start_run(app.retrieval, app.journal, tenant, viewer, source, run_id)
    target = app.object_states.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    mutations = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=i + 1,
            operation="add",
            dimension=f"Recorded control {i:02}",
            entry_id=f"{run_id}-{i}",
            entry_version=1,
            entry_version_id=f"{run_id}-{i}-v1",
            statement=(
                f"{owner.canonical_name} retains baseline control {i:02}. "
                + ("Existing approved operating boundary stays in effect. " * 11 if long else "")
            ),
            basis_evidence_ids=(source.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            contextual_object_ids=tuple(item.object_id for item in participants),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for i in range(count)
    )
    app.object_states.apply_effects(
        tenant,
        RunId(run_id),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(source.evidence_id,),
                grounded_object_ids=(owner.object_id,),
                entry_mutations=mutations,
                active_entry_version_ids=tuple(m.entry_version_id for m in mutations),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="9" * 64,
                    model_evidence_ids=(source.evidence_id,),
                    trigger_evidence_ids=(source.evidence_id,),
                ),
            ),
        ),
    )
    return context, mutations


def _canonical_rows(connect):
    with connect() as connection:
        return {
            table: connection.execute(
                f"SELECT to_jsonb(t) FROM {table} t ORDER BY to_jsonb(t)::text"
            ).fetchall()
            for table in (
                "semantic_runs.object_local_state_entry_versions",
                "semantic_runs.object_local_state_effects",
                "semantic_runs.goal_versions",
                "objects.evidence_binding_decisions",
            )
        }


@pytest.mark.parametrize("interrupt", [False, True], ids=["ordinary", "publication-rollback"])
@pytest.mark.parametrize("entrypoint", ["author", "correction"])
def test_catalog_owner_lookup_preserves_account_under_protected_overflow_and_cold_replays(
    connection_factory, tenant, interrupt, entrypoint, monkeypatch, record_property
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Operations Log reports: " + ANSWER,),
        write_capabilities=frozenset(
            {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
        ),
    )
    protected = register_object(app.objects, tenant, "Operations Log", "protected-owner")
    target = register_object(app.objects, tenant, "Testnet Delta", "catalog-owner")
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (protected,), viewer)
    seeds = []
    for owner in (protected, target):
        evidence = commit_evidence(
            app.evidence,
            tenant,
            source="catalog-read-seed",
            item=str(owner.object_id),
            content=owner.canonical_name + " retains its verified baseline controls.",
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        )
        bind_objects(app.objects, evidence, (owner,), viewer)
        seeds.append(evidence)
    context, protected_entries = _seed_state(
        app, tenant, viewer, protected, seeds[0], 22, long=True
    )
    _, old_entries = _seed_state(app, tenant, viewer, target, seeds[1], 40)
    app.goals.apply(
        tenant,
        RunId("seed-Operations-Log"),
        viewer,
        (
            GoalOperation(
                goal_id="goal-monitor-network",
                operation="add",
                ordinal=1,
                expected_version=0,
                owner_object_id=protected.object_id,
                desired_state="Monitor network health without assuming incident resolution.",
                grounded_object_ids=(protected.object_id,),
                contextual_object_ids=(target.object_id,),
                operation_evidence_ids=(seeds[0].evidence_id,),
                supporting_evidence_ids=(seeds[0].evidence_id,),
                reason="Existing monitoring responsibility; no source identity assertion.",
                access_scope_digest=context.snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=0,
    )
    before = _canonical_rows(connection_factory)
    preparations = []
    setup_preparations = []
    setup_work = []
    advance_requests = []
    acquiring_protected = [False]
    original_prepare = app.semantic_loop._preview_identity_state

    def prepare(request):
        (setup_preparations if acquiring_protected[0] else preparations).append(request)
        return original_prepare(request)

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", prepare)
    original_advance = app.semantic_loop.advance_identity_context

    def advance(request, *args, **kwargs):
        advance_requests.append(request)
        return original_advance(request, *args, **kwargs)

    monkeypatch.setattr(app.semantic_loop, "advance_identity_context", advance)

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)
            self.contacts = []
            self.proof = {}

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            self.request = reconciliation_request(request, identity_pending=True)
            self.current = lambda: reconciliation_request(current(), identity_pending=True)
            if entrypoint == "correction":
                # Seed an unsettled original draft explicitly. A native author cannot
                # legitimately finalize that draft. This variant tests the separate
                # host-to-native-correction entrypoint; the author variant above it
                # exercises the actual author MCP tools.
                self.contacts.append("scripted-original-draft")
                names = {o.canonical_name: o.object.token for o in self.request.object_catalog}
                search(
                    InlineSearchQuestions(
                        questions=(
                            "evidence:" + _protected_basis(self.request, names["Operations Log"]),
                        )
                    )
                )
                return expand(_proposal(self.request, names["Testnet Delta"]))
            self.references = reference_choices(self.request, sources)
            self.request = self.shown(self.request)
            self.current = lambda: self.shown(
                reconciliation_request(current(), identity_pending=True)
            )
            return super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )

        def shown(self, request):
            self.references.issue(_native_joint_payload(request))
            return type(request).model_validate_json(
                json.dumps(self.references.display(request.model_dump(mode="json")))
            )

        def review_atomic_joint_proposal(self, request, previous, feedback, **kwargs):
            projected = reconciliation_request(request, identity_pending=True)
            self.references = reference_choices(projected)
            review = _atomic_joint_target_payload(projected, previous, feedback)
            self.references.issue(review["affected_source_evidence"])
            self.references.issue(review["issued_objects"])
            self.request = self.shown(projected)
            current = kwargs["current_turn"]
            self.current = lambda: self.shown(
                reconciliation_request(current(), identity_pending=True)
            )
            self.previous = self.references.display(previous)
            return super().review_atomic_joint_proposal(request, previous, feedback, **kwargs)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            author_mode = "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt
            correction_mode = "PROPOSAL_TARGET_REVIEW_JSON_BEGIN" in prompt
            if author_mode or correction_mode:
                self.contacts.append("author" if author_mode else "correction")
                names = {o.canonical_name: o.object.token for o in self.request.object_catalog}
                owner = names["Testnet Delta"]
                if author_mode:
                    native = json.loads(
                        prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1].split(
                            "\nBELIEF_RECONCILIATION_REQUEST_JSON_END", 1
                        )[0]
                    )
                    assert owner in {o["handle"] for o in native["object_catalog"]}
                    assert owner not in {o["object"] for o in native["objects"]}
                    proposal = _proposal(self.request, owner)
                    submission = proposal
                else:
                    selected = json.loads(
                        prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n", 1)[1].split(
                            "\nPROPOSAL_TARGET_REVIEW_JSON_END", 1
                        )[0]
                    )
                    (repair_target,) = selected["targets"]
                    assert repair_target["kind"] == "object_owner"
                    assert repair_target["current"] == owner
                    assert "outside the selected State targets" in selected["error"]["error"]
                    assert owner in {o["object"]["token"] for o in selected["issued_objects"]}
                    proposal = self.previous
                    submission = None
                unchanged = copy.deepcopy(proposal)

                async def author():
                    async with client(command, environment) as sdk:
                        if author_mode:
                            protected_basis = _protected_basis(
                                self.request, names["Operations Log"]
                            )
                            searched = await sdk.call_tool(
                                "search_memory", {"questions": ["evidence:" + protected_basis]}
                            )
                            assert not searched.is_error, searched
                        else:
                            tools = {tool.name for tool in (await sdk.list_tools()).tools}
                            enabled = json.loads(
                                next(
                                    arg.split("=", 1)[1]
                                    for arg in command
                                    if arg.startswith("mcp_servers.fyralis_search.enabled_tools=")
                                )
                            )
                            assert "lookup_objects" in tools and "lookup_objects" in enabled
                            assert "search_memory" not in enabled
                            rounds = self.current().remaining_search_rounds
                            unavailable = await sdk.call_tool(
                                "search_memory", {"questions": ["Unallowed correction search"]}
                            )
                            assert unavailable.is_error
                            assert self.current().remaining_search_rounds == rounds
                        # The current bounded initial packet contains 12/22 long
                        # entries. Establish the intended protected-overflow setup
                        # explicitly through native exact-question reads, without
                        # injecting retained handles or changing selection budgets.
                        acquiring_protected[0] = True
                        try:
                            for first in range(0, 22, 8):
                                questions = [
                                    f"Recorded control {i:02}"
                                    for i in range(first, min(first + 8, 22))
                                ]
                                before_setup = len(setup_preparations)
                                acquired = (
                                    await sdk.call_tool(
                                        "lookup_objects",
                                        {
                                            "lookup": {
                                                "sources": [
                                                    {
                                                        "source": "S1",
                                                        "names": ["Operations Log"],
                                                        "questions": questions,
                                                    }
                                                ],
                                            }
                                        },
                                    )
                                ).structured_content
                                assert "sources" in acquired, acquired
                                returned = acquired["sources"][0]["state_questions"]
                                assert [row["question"] for row in returned] == questions
                                assert all(
                                    len(row["matches"]) == 1
                                    and row["matches"][0]["object"] == names["Operations Log"]
                                    for row in returned
                                )
                                setup_work.append(
                                    {
                                        "questions": len(questions),
                                        "preparations": len(setup_preparations) - before_setup,
                                    }
                                )
                        finally:
                            acquiring_protected[0] = False
                        current = self.current()
                        assert owner not in {o.object.token for o in current.objects}, (
                            [
                                (o.canonical_name, o.write_scope, len(o.beliefs))
                                for o in current.objects
                            ],
                        )
                        protected_owner = next(
                            o for o in current.objects if o.object.token == names["Operations Log"]
                        )
                        assert len(protected_owner.beliefs) == 22
                        protected_chars = sum(
                            len(b.topic) + len(b.statement) for b in protected_owner.beliefs
                        )
                        assert protected_chars > 8000
                        rejected = await sdk.call_tool(
                            "stage_state_changes" if author_mode else "amend_state_changes",
                            {"submission": submission}
                            if author_mode
                            else {
                                "amendment": {"updates": []},
                            },
                        )
                        assert not rejected.is_error, rejected
                        feedback = rejected.structured_content
                        assert not feedback["settled"], feedback
                        assert "outside the selected State targets" in json.dumps(feedback), (
                            feedback
                        )
                        assert "lookup_objects" in json.dumps(feedback), feedback
                        looked_up = await sdk.call_tool(
                            "lookup_objects",
                            {"lookup": {"sources": [{"source": "S1", "names": ["Testnet Delta"]}]}},
                        )
                        assert not looked_up.is_error, looked_up
                        result = looked_up.structured_content
                        (read,) = [r for r in result["state_reads"] if r["object"] == owner]
                        assert read["status"] == "nonempty" and read["total_entries"] == 40
                        assert 0 < read["selected_entries"] <= 32 and not read["complete"]
                        (delivered,) = [
                            o
                            for o in result["context_delta"]["objects"]["upsert"]
                            if o["object"] == owner
                        ]
                        assert delivered["state_read"] == {
                            k: v for k, v in read.items() if k != "object"
                        }
                        assert len(delivered["current_beliefs"]) == read["selected_entries"]
                        assert (
                            sum(
                                len(b["stable_question"]) + len(b["current_answer"])
                                for b in delivered["current_beliefs"]
                            )
                            <= 8000
                        )
                        assert (
                            len(
                                next(
                                    o
                                    for o in self.current().objects
                                    if o.object.token == names["Operations Log"]
                                ).beliefs
                            )
                            == 22
                        )
                        preparation_count = len(preparations)
                        repeated = await sdk.call_tool(
                            "lookup_objects",
                            {"lookup": {"sources": [{"source": "S1", "names": ["Testnet Delta"]}]}},
                        )
                        assert not repeated.is_error
                        assert repeated.structured_content["state_reads"] == result["state_reads"]
                        assert len(preparations) == preparation_count
                        accepted = await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "updates": [],
                                    }
                                },
                            ),
                        )
                        assert not accepted.is_error, accepted
                        receipt = accepted.structured_content
                        assert receipt["settled"], receipt
                        assert proposal == unchanged and proposal["identity_batch"] is None
                        assert _canonical_rows(connection_factory) == before
                        self.proof = {
                            "protected_entries": 22,
                            "protected_characters": protected_chars,
                            "state_read": read,
                            "same_account": True,
                            "preparations": len(preparations),
                        }
                        return {"result": {"done": True}}

                result = asyncio.run(author())
            else:
                raise AssertionError("Catalog owner flow dispatched the retired core reviewer")
            jsonschema.validate(result, schema)
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()

    def forbidden(*args, **kwargs):
        raise AssertionError("Cold recovery/replay cannot call a provider")

    def cold_runner():
        cold_app = compose_runtime(
            connection_factory,
            ScriptedProvider(()),
            identity_model=NoModel(),
            semantic_config=CONFIG,
            normal_write_capabilities=frozenset(
                {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
            ),
        )
        return SharedIdentityBatchRunner(
            cold_app,
            CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden),
            CONFIG,
        )

    def fail_publication(stage):
        if stage == "after_state_commit":
            raise RuntimeError("interrupted catalog-owner publication")

    if interrupt:
        with pytest.raises(RuntimeError, match="interrupted catalog-owner publication"):
            SharedIdentityBatchRunner(app, model, CONFIG, fault=fail_publication).run(viewer, ids)
        assert _canonical_rows(connection_factory) == before
        assert model.contacts == (
            ["author"] if entrypoint == "author" else ["scripted-original-draft", "correction"]
        )
    result = (cold_runner() if interrupt else SharedIdentityBatchRunner(app, model, CONFIG)).run(
        viewer, ids
    )
    assert result.acknowledged
    assert model.contacts == (
        ["author"] if entrypoint == "author" else ["scripted-original-draft", "correction"]
    )
    record_property("catalog_setup_work", setup_work)
    record_property("catalog_original_phase_preparations", len(preparations))
    record_property("catalog_setup_preparations", len(setup_preparations))
    # The original phase's prior maximum remains enforced. Explicit setup
    # enables the existing incremental context path to reuse one preparation.
    assert len(preparations) <= {"author": 2, "correction": 3}[entrypoint]
    assert len(preparations) == {"author": 1, "correction": 2}[entrypoint]
    assert setup_work == [
        {"questions": 8, "preparations": 1},
        {"questions": 8, "preparations": 1},
        {"questions": 6, "preparations": 1},
    ]
    assert len(setup_preparations) == 3
    assert (
        len(preparations) + len(setup_preparations)
        == {
            "author": 4,
            "correction": 5,
        }[entrypoint]
    )
    record_property(
        "catalog_complete_operation_preparations", len(preparations) + len(setup_preparations)
    )
    assert all(request.principal == viewer for request in preparations)
    all_requests = [*preparations, *setup_preparations, *advance_requests]
    assert all(request.principal == viewer for request in all_requests)
    initial_request = preparations[0]
    assert all(
        request.tenant_id == tenant
        and request.capabilities == initial_request.capabilities
        and request.config == initial_request.config
        and request.context.snapshot.access_scope_digest
        == initial_request.context.snapshot.access_scope_digest
        for request in all_requests
    )
    expected_reads = {(ids[0], protected.object_id), (ids[0], target.object_id)}
    assert all(set(request.state_read_selections) <= expected_reads for request in all_requests)
    assert advance_requests
    assert set(advance_requests[-1].state_read_selections) == expected_reads
    assert any(
        (ids[0], target.object_id) in request.state_read_selections for request in all_requests
    )
    record_property("catalog_context_advances", len(advance_requests))
    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("catalog-owner-after"))
    current = (
        app.object_states.load(tenant, viewer, snapshot, (target.object_id,)).targets[0].current
    )
    assert current is not None and len(current.active_entries) == 41
    assert {e.entry_version_id for e in old_entries} <= {
        e.entry_version_id for e in current.active_entries
    }
    assert [e.statement for e in current.active_entries if e.statement == ANSWER] == [ANSWER]
    (published_account,) = [e for e in current.active_entries if e.statement == ANSWER]
    assert published_account.full_support_evidence_ids == ids
    protected_state = (
        app.object_states.load(tenant, viewer, snapshot, (protected.object_id,)).targets[0].current
    )
    assert protected_state is not None
    assert {e.entry_version_id for e in protected_state.active_entries} == {
        e.entry_version_id for e in protected_entries
    }
    after = _canonical_rows(connection_factory)
    assert all(
        row in after["semantic_runs.object_local_state_entry_versions"]
        for row in before["semantic_runs.object_local_state_entry_versions"]
    )
    assert (
        after["objects.evidence_binding_decisions"] == before["objects.evidence_binding_decisions"]
    )
    assert after["semantic_runs.goal_versions"] == before["semantic_runs.goal_versions"]

    cold = cold_runner()
    assert cold.run(viewer, ids).replayed
    assert cold.run(viewer, ids).replayed
    assert _canonical_rows(connection_factory) == after
    record_property("catalog_owner_handoff", model.proof)
