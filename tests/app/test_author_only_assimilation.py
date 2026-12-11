"""One native author owns meaning; mechanical admission/publication/recovery remain real."""

import asyncio
import json
import subprocess
from pathlib import Path

import jsonschema
import pytest
from psycopg.types.json import Jsonb

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    GoalOperation,
    RunCapability,
    SemanticModelPreflightError,
    reconciliation_request,
)
from fyralis.workflows.errors import AssimilationEventConflict
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client, short_context
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.semantic_loop_object_states import _start_run

SOURCE = "Deliver Project Lantern's launch plan. Maya reviews it. Capacity remains unknown."
ORIGINAL = "Project Lantern's launch plan is a distinct intended outcome; review is required."
ANSWER = "Project Lantern's capacity remains unknown."


class ForbiddenReviewer(CodexCliProvider):
    # An old external provider/plugin can still expose these. Runtime must ignore them.
    requires_core_goal_participation_review = True

    def review_core_goal_participation(self, *args, **kwargs):
        raise AssertionError("retired independent reviewer was invoked")


class OneNativeAuthor(ForbiddenReviewer):
    def __init__(self, *, correction=False):
        super().__init__(CodexCliConfig(), tool_runner=self.transport)
        self.contacts = 0
        self.correction = correction

    def propose_atomic_joint_batch(self, request, *args, **kwargs):
        self.context = short_context(
            reconciliation_request(request, identity_pending=True), args[0]
        )
        return super().propose_atomic_joint_batch(request, *args, **kwargs)

    def transport(self, command, prompt, workspace, timeout, environment, abort=None):
        self.contacts += 1
        assert self.contacts == 1, "one author contact must complete the workflow"
        assert "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt
        for feature in ("code_mode", "code_mode_only"):
            assert command[command.index(feature) - 1] == "--disable"
        context = self.context
        objects = {o.canonical_name: o.object.token for o in context.object_catalog}
        project, maya = objects["Project Lantern"], objects["Maya"]
        trigger = context.trigger_evidence_handles[0].token
        prior = context.goals[0] if self.correction else None
        proposal = {
            "identity_batch": None,
            "response": {
                "kind": "finalize",
                "objects": [
                    {
                        "object": project,
                        "beliefs": [
                            {
                                "decision": "current",
                                "stable_question": "Is capacity established?",
                                "current_answer": ANSWER,
                                "admission_path": "direct_durable",
                                "basis_evidence_handles": [trigger],
                                "contextual_objects": [],
                                "consequence": "Keep the unknown explicit.",
                            }
                        ],
                        "remove": [],
                    }
                ],
                "goal_updates": [
                    {
                        "operation": "revise" if prior else "add",
                        "goal": prior.handle.token if prior else None,
                        "owner": None if prior else project,
                        "desired_state": prior.desired_state
                        if prior
                        else "Deliver the launch plan.",
                        "standing": "declared",
                        "grounded_objects": [project],
                        "contextual_objects": [maya],
                        "basis_evidence": [trigger],
                        "inherit_prior_support": prior is not None,
                        "close_reason": None,
                        "reason": "The source establishes the launch plan and Maya's review role.",
                    }
                ],
                "open_investigations": [],
                "investigation_decisions": [],
            },
        }

        proposal["response"]["goal_updates"] = [
            {
                k: v
                for k, v in row.items()
                if v is not None
                and not (row["operation"] == "add" and k == "inherit_prior_support")
            }
            for row in proposal["response"]["goal_updates"]
        ]

        async def author():
            async with client(command, environment) as sdk:
                tools = {t.name for t in (await sdk.list_tools()).tools}
                assert "stage_state_changes" in tools
                assert "submit_core_goal_participation" not in tools
                reply = (
                    await assess_fixture_support(
                        sdk, await sdk.call_tool("stage_state_changes", {"submission": proposal})
                    )
                ).structured_content
                if self.correction:
                    assert not reply["settled"]
                    assert "before adding Person links" in str(reply)
                    basis = prior.basis_evidence[0].token
                    read = (
                        await sdk.call_tool(
                            "read_evidence",
                            {"reads": [{"evidence": basis, "part": "full"}]},
                        )
                    ).structured_content
                    assert read["reads"][0]["evidence"] == basis
                    reply = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "updates": [
                                            {
                                                "target": draft_choice(
                                                    reply, fields=("basis_evidence",)
                                                ),
                                                "fields": {"basis_evidence": [trigger, basis]},
                                            }
                                        ],
                                    }
                                },
                            ),
                        )
                    ).structured_content
                assert reply.get("settled"), json.dumps(
                    {k: v for k, v in reply.items() if k != "input_schema"}
                )
                if hasattr(self, "admission_calls"):
                    assert self.admission_calls() == 0, "draft tools must not rehearse writers"
                return {"result": {"done": True}}

        try:
            value = asyncio.run(author())
        except BaseException:
            if abort is not None:
                abort()
            raise
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(value, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(value))
        return subprocess.CompletedProcess(command, 0, "", "")


def _case(connect, tenant, *, correction=False):
    app, ids, viewer = staged(
        connect,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset(
            {
                RunCapability.OBJECT_STATE,
                RunCapability.GOAL,
            }
        ),
    )
    project = register_object(app.objects, tenant, "Project Lantern", "author-only-project")
    maya = register_object(app.objects, tenant, "Maya", "author-only-maya", kind=ObjectKind.PERSON)
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (project, maya), viewer)
    if correction:
        ledger = _ledger(connect, tenant)
        occurrence = _occurrence(
            tenant,
            _entitlement(str(viewer.principal_id)),
            document_key="author-only-pursuit",
            blocks=(
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    native_block_id="scope",
                    text=ORIGINAL,
                ),
            ),
        )
        occurrence = occurrence.model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        )
        ledger.append_document_revision(normalize_document(occurrence), "author-only-original")
        basis = (
            ledger.document_manifest(
                tenant, occurrence.source_instance_id, occurrence.document_key, viewer
            )
            .sections[0]
            .evidence_id
        )
        original_source = app.evidence.get(tenant, basis, viewer)
        bind_objects(app.objects, original_source, (project,), viewer)
        started = _start_run(app.retrieval, app.journal, tenant, viewer, trigger, "prior-goal")
        app.goals.apply(
            tenant,
            RunId("prior-goal"),
            viewer,
            (
                GoalOperation(
                    goal_id="prior-goal",
                    operation="add",
                    ordinal=1,
                    expected_version=0,
                    owner_object_id=project.object_id,
                    desired_state="Deliver the launch plan.",
                    standing="declared",
                    grounded_object_ids=(project.object_id,),
                    operation_evidence_ids=(basis,),
                    supporting_evidence_ids=(basis,),
                    reason="Existing scoped pursuit.",
                    access_scope_digest=started.snapshot.access_scope_digest,
                ),
            ),
            expected_publication_sequence=0,
        )
    return app, ids, viewer, project, maya


def _rows(connect):
    with connect() as c:
        return {
            name: c.execute(
                f"SELECT to_jsonb(t) FROM {name} t ORDER BY to_jsonb(t)::text"
            ).fetchall()
            for name in (
                "semantic_runs.goal_versions",
                "semantic_runs.object_local_state_effects",
                "semantic_runs.object_local_state_entry_versions",
                "workflow_assimilation.batches",
                "workflow_assimilation.shared_identity_sessions",
                "evidence.route_outbox",
            )
        }


def _cold(connect):
    def forbidden(*args, **kwargs):
        raise AssertionError("cold recovery/replay must not contact a provider")

    provider = ForbiddenReviewer(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    app = compose_runtime(
        connect,
        provider,
        identity_model=provider,
        semantic_config=CONFIG,
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    return SharedIdentityBatchRunner(app, provider, CONFIG)


@pytest.mark.parametrize(
    "mode",
    ["ordinary", "mechanical_correction", "before_publication_fault", "after_publication_fault"],
)
def test_native_author_only_publication_and_cold_replay(
    connection_factory, tenant, monkeypatch, mode
):
    app, ids, viewer, project, maya = _case(
        connection_factory, tenant, correction=mode == "mechanical_correction"
    )
    prior = _rows(connection_factory)
    model = OneNativeAuthor(correction=mode == "mechanical_correction")

    def fault(phase):
        if phase == "after_state_commit" and mode == "before_publication_fault":
            raise RuntimeError("before-publication interruption")

    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
    probes = []
    exact_find, historical_find = runner.sessions.find, runner.sessions.find_any

    def exact_probe(*args):
        probes.append("exact")
        return exact_find(*args)

    def historical_probe(*args):
        probes.append("historical_batch")
        return historical_find(*args)

    monkeypatch.setattr(runner.sessions, "find", exact_probe)
    monkeypatch.setattr(runner.sessions, "find_any", historical_probe)
    admissions = []
    admit = runner._admit_atomic_native

    def counted_admission(*args, **kwargs):
        admissions.append(True)
        return admit(*args, **kwargs)

    monkeypatch.setattr(runner, "_admit_atomic_native", counted_admission)
    model.admission_calls = lambda: len(admissions)
    if mode == "after_publication_fault":

        def stop_after_commit(*args, **kwargs):
            counted_admission(*args, **kwargs)
            raise RuntimeError("after-publication interruption")

        runner._admit_atomic_native = stop_after_commit
    if mode.endswith("publication_fault"):
        with pytest.raises(RuntimeError, match="publication interruption"):
            runner.run(viewer, ids)
        if mode == "before_publication_fault":
            assert (
                _rows(connection_factory)["semantic_runs.goal_versions"]
                == prior["semantic_runs.goal_versions"]
            )
        result = _cold(connection_factory).run(viewer, ids)
    else:
        result = runner.run(viewer, ids)
    assert model.contacts == 1
    assert len(admissions) == 1, "one final canonical admission follows native drafting"
    assert probes == ["exact", "historical_batch"]
    assert result.acknowledged and result.batch.status.value == "complete"
    outcome = result.batch.terminal_outcome
    assert outcome.goal_receipt.versions[0].owner_object_id == project.object_id
    assert maya.object_id in outcome.goal_receipt.versions[0].contextual_object_ids
    assert outcome.object_state_receipt.updates[0].object_id == project.object_id
    with connection_factory() as c:
        assert c.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (ANSWER,)
    saved = runner.sessions.load(tenant, result.batch.batch_id)
    assert saved["request"]["contract"] == "shared-identity-batch-v35-single-admission"
    assert (
        saved["request"]["native_author_contract"] == "native-subject-state-v14-state-normalization"
    )
    assert "core_goal_participation_contract" not in saved["request"]
    assert "core_participation_review" not in saved["recovery"]["state_draft"]
    before = _rows(connection_factory)
    replay = _cold(connection_factory).run(viewer, ids)
    assert replay.acknowledged and replay.replayed
    assert replay.batch.batch_id == result.batch.batch_id
    assert _rows(connection_factory) == before


def _historical(
    connect,
    tenant,
    *,
    author_only=False,
    author_contract="native-subject-state-v2-author-only",
):
    with connect() as c:
        batch_id, spec, recovery = c.execute(
            "SELECT batch_id,request_json,recovery_json FROM "
            "workflow_assimilation.shared_identity_sessions WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()
        if author_only:
            spec["contract"] = "shared-identity-batch-v34-author-only"
            spec["native_author_contract"] = author_contract
        else:
            spec["contract"] = "shared-identity-batch-v33-acquisition-continuation"
            spec["native_author_contract"] = "native-subject-state-v1"
            spec["core_goal_participation_contract"] = (
                "core-goal-participation-v13-issued-identity-navigation"
            )
            # Raw old review is historical evidence; current runtime must not interpret it.
            recovery["state_draft"]["core_participation_review"] = {
                "contract": spec["core_goal_participation_contract"],
                "input_digest": "old-scope",
                "review": {"complete": True, "gaps": []},
            }
        c.execute(
            "UPDATE workflow_assimilation.shared_identity_sessions SET request_json=%s, "
            "recovery_json=%s WHERE tenant_id=%s AND batch_id=%s",
            (Jsonb(spec), Jsonb(recovery), str(tenant), batch_id),
        )
        return batch_id


@pytest.mark.parametrize(
    "author_only,author_contract",
    [
        (False, None),
        (True, "native-subject-state-v2-author-only"),
        (True, "native-subject-state-v3-scoped-goal-context"),
    ],
)
def test_historical_reviewed_completion_replays_without_any_provider(
    connection_factory, tenant, author_only, author_contract
):
    app, ids, viewer, _, _ = _case(connection_factory, tenant)
    model = OneNativeAuthor()
    done = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    batch_id = _historical(
        connection_factory,
        tenant,
        author_only=author_only,
        author_contract=author_contract,
    )
    before = _rows(connection_factory)
    replay = _cold(connection_factory).run(viewer, ids)
    assert replay.acknowledged and replay.replayed and replay.batch.batch_id == batch_id
    assert done.batch.batch_id == batch_id and model.contacts == 1
    assert _rows(connection_factory) == before


@pytest.mark.parametrize(
    "author_only,author_contract",
    [
        (False, None),
        (True, "native-subject-state-v2-author-only"),
        (True, "native-subject-state-v3-scoped-goal-context"),
    ],
)
def test_historical_reviewed_pending_requires_reassessment(
    connection_factory,
    tenant,
    author_only,
    author_contract,
):
    app, ids, viewer, _, _ = _case(connection_factory, tenant)
    model = OneNativeAuthor()

    def pending(phase):
        if phase == "after_state_commit":
            raise RuntimeError("pending old command")

    with pytest.raises(RuntimeError, match="pending old command"):
        SharedIdentityBatchRunner(app, model, CONFIG, fault=pending).run(viewer, ids)
    _historical(
        connection_factory,
        tenant,
        author_only=author_only,
        author_contract=author_contract,
    )
    before = _rows(connection_factory)
    with pytest.raises(
        SemanticModelPreflightError, match="author_only_contract_requires_reassessment"
    ):
        _cold(connection_factory).run(viewer, ids)
    assert _rows(connection_factory) == before and model.contacts == 1


def test_interrupted_source_decisions_reassesses_the_same_frozen_batch(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, ids, viewer, _, _ = _case(connection_factory, tenant)
    with connection_factory() as connection:
        routes = tuple(
            row[0]
            for row in connection.execute(
                "UPDATE evidence.route_outbox SET identity_ready=true WHERE tenant_id=%s "
                "AND evidence_id=%s AND semantic_route='assimilate' RETURNING event_id",
                (str(tenant), str(ids[0])),
            ).fetchall()
        )
    assert len(routes) == 1
    old = SharedIdentityBatchRunner(app, OneNativeAuthor(), CONFIG)

    def interrupt(*args):
        raise RuntimeError("interrupted before authoring")

    monkeypatch.setattr(old, "prepare_context", interrupt)
    with pytest.raises(RuntimeError, match="interrupted before authoring"):
        old.run(viewer, ids, route_event_ids=routes)
    with connection_factory() as connection:
        batch_id, original = connection.execute(
            "SELECT batch_id,request_json FROM workflow_assimilation.shared_identity_sessions "
            "WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()
        original.pop("native_author_contract")
        original["contract"] = "shared-identity-batch-v27-source-decisions"
        connection.execute(
            "UPDATE workflow_assimilation.shared_identity_sessions SET request_json=%s "
            "WHERE tenant_id=%s AND batch_id=%s",
            (Jsonb(original), str(tenant), batch_id),
        )
        connection.execute(
            "UPDATE workflow_assimilation.batches SET policy_id=%s WHERE tenant_id=%s "
            "AND batch_id=%s",
            (original["contract"], str(tenant), batch_id),
        )
    saved = old.sessions.load(tenant, batch_id)
    previous = old.app.assimilation_batches.get_batch(tenant, batch_id)
    cold = _cold(connection_factory)
    with pytest.raises(
        AssimilationEventConflict, match="changed membership, Principal, or configuration"
    ):
        cold.run(viewer, ids, route_event_ids=routes)
    prepared = cold.prepare_interrupted_reassessment(viewer, batch_id)
    assert prepared.members == previous.members
    assert prepared.current_attempt.attempt_number == 1
    assert cold.sessions.load(tenant, batch_id) is None
    assert cold.prepare_interrupted_reassessment(viewer, batch_id) == prepared
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT attempt_record->'shared_session'->'request_json' "
            "FROM workflow_assimilation.batch_interruptions WHERE batch_id=%s",
            (batch_id,),
        ).fetchall() == [(saved["request"],)]

    author = OneNativeAuthor()
    current = SharedIdentityBatchRunner(app, author, CONFIG)
    completed = current.run(viewer, ids, route_event_ids=routes)
    assert completed.batch.batch_id == batch_id and completed.batch.members == previous.members
    assert completed.batch.current_attempt.attempt_number == 2
    assert completed.acknowledged and author.contacts == 1
    replay = cold.run(viewer, ids, route_event_ids=routes)
    assert replay.replayed and replay.acknowledged and replay.batch == completed.batch


@pytest.mark.parametrize("usage_settled", [True, False, "input_reservation"])
def test_native_author_recovers_staged_draft_only_after_accounted_timeout(
    connection_factory,
    tenant,
    usage_settled,
):
    from fyralis.providers.codex_transport import CodexCliInputReservation, CodexCliTimeout

    app, ids, viewer, _, _ = _case(connection_factory, tenant)

    class InterruptedAuthor(OneNativeAuthor):
        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            if self.contacts == 0:
                super().transport(command, prompt, workspace, timeout, environment, abort)
                error = (
                    CodexCliInputReservation
                    if usage_settled == "input_reservation"
                    else CodexCliTimeout
                )
                failure = error("Author ended after native staging")
                failure.usage_settled = bool(usage_settled)
                raise failure
            self.contacts += 1
            assert self.contacts == 2
            assert "tool_output_token_limit=24000" in command
            assert "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN" not in prompt
            draft = json.loads(
                prompt.split("NATIVE DRAFT RECOVERY JSON BEGIN\n")[1].split(
                    "\nNATIVE DRAFT RECOVERY JSON END"
                )[0]
            )
            assert draft.get("settled", draft.get("feedback", {}).get("settled")) is True
            assert draft["submission"]["response"]["goal_updates"]
            response = Path(command[command.index("--output-last-message") + 1])
            response.write_text('{"result":{"done":true}}')
            return subprocess.CompletedProcess(command, 0, "", "")

    author = InterruptedAuthor()
    runner = SharedIdentityBatchRunner(app, author, CONFIG)
    if not usage_settled:
        with pytest.raises(CodexCliTimeout):
            runner.run(viewer, ids)
        assert author.contacts == 1
        assert _rows(connection_factory)["semantic_runs.goal_versions"] == []
        with connection_factory() as connection:
            assert connection.execute(
                "select b.status,b.current_attempt,s.recovery_json #>> "
                "'{state_draft,native_staging,feedback,settled}' from workflow_assimilation.batches b join "
                "workflow_assimilation.shared_identity_sessions s using(tenant_id,batch_id) "
                "where b.tenant_id=%s",
                (tenant,),
            ).fetchall() == [("retryable", 1, "true")]
        return
    completed = runner.run(viewer, ids)
    assert completed.acknowledged and completed.batch.status.value == "complete"
    assert completed.batch.current_attempt.attempt_number == 1 and author.contacts == 2
    cold = _cold(connection_factory).run(viewer, ids)
    assert cold.replayed and cold.batch == completed.batch
