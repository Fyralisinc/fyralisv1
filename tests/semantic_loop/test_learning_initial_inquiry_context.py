"""A new inquiry's initial research survives restart and ordinary later State."""

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import EvidenceId, FrozenClock, RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider, ScriptedProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_material import material_context
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigateCall,
    PostgresInvestigationStore,
    PostgresRunJournal,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningSeedProposal,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.semantic_loop.test_coherent_company_loop import _append_completed_cases
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.observed_states import (
    _append_connected_observed_states,
    _seed_connected_observed_states,
)
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_runtime_loop import _run_request
from tests.support.semantic_loop_scientific_learning import ScientificModel


@pytest.mark.parametrize(
    "origin,lose_ack,cross_owner",
    [
        ("learning", False, False),
        ("intake", False, False),
        ("intake", True, False),
        ("intake", False, True),
    ],
)
def test_initial_account_reaches_resumed_question_and_progress_survives_restart(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    origin,
    lose_ack,
    cross_owner,
):
    explanation = (
        "Beginning: ownership and readiness are associated in the observed episodes. "
        + "Uncertainty: rollout scope, timing and independent causes remain unresolved. " * 40
        + "End: compare matched releases before concluding that ownership is causal."
    )
    next_evidence = "Compare dated readiness decisions and rollback owners in matched releases."
    updated_explanation = "Later cases preserve the association but still do not isolate causality."
    updated_next_evidence = "Inspect the approval trace for the newly observed release."

    class NotesModel(ScientificModel):
        def discover_learning(self, request):
            if not request.resumable_investigations:
                return super().discover_learning(request)
            self.discovery_requests.append(request)
            inquiry = request.resumable_investigations[0]
            sources = tuple(
                entry.entry_version_id
                for entry in request.frontier_entries
                if not cross_owner
                or (
                    entry.object_id not in inquiry.focus_object_ids
                    and not set(entry.grounded_object_ids) & set(inquiry.focus_object_ids)
                )
            )
            assert sources
            return LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=inquiry.question,
                        why_useful="New observed release State advances the existing question.",
                        focus_object_ids=inquiry.focus_object_ids,
                        source_entry_version_ids=sources,
                        resume_investigation_id=inquiry.investigation_id,
                    ),
                )
            )

        def test_learning_hypothesis(self, request):
            output = super().test_learning_hypothesis(request)
            assert output.proposal is not None
            resumed = request.investigation is not None
            return output.model_copy(
                update={
                    "reason": updated_explanation if resumed else explanation,
                    "proposal": output.proposal.model_copy(
                        update={
                            "resolution_test": updated_next_evidence if resumed else next_evidence
                        }
                    ),
                }
            )

    viewer, workflow, projects, store = _seed_connected_observed_states(
        connection_factory, instant, evidence_ledger, object_registry, tenant
    )

    def restart(model):
        return PostgresScientificLearningLoop(
            connection_factory,
            model,
            store,
            PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
            PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
            clock=FrozenClock(instant),
        )

    def requests(number):
        with connection_factory() as connection:
            evidence_id = connection.execute(
                "SELECT evidence_id FROM evidence.items ORDER BY evidence_sequence DESC LIMIT 1"
            ).fetchone()[0]
        context = PostgresRetrieval(connection_factory).bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(f"initial-notes-snapshot-{number}"),
                trigger_evidence_id=EvidenceId(evidence_id),
            ),
        )
        return (
            ScientificLearningFrontierRequest(
                tenant_id=tenant,
                principal=viewer,
                learning_scope="company",
                learning_run_id=RunId(f"initial-notes-frontier-{number}"),
            ),
            ScientificLearningSeedRequest(
                tenant_id=tenant,
                principal=viewer,
                learning_scope="company",
                snapshot=context.snapshot,
            ),
        )

    if origin == "learning":
        first_model = NotesModel(investigate=True)
        first = restart(first_model).run_pass_with_tools(*requests(1))
        inquiry_id = first.outcomes[0].investigation_ids[0]
        initial_reason = first.outcomes[0].reason
    else:
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="initial-inquiry-intake",
            item="readiness",
            content="Atlas and Beacon readiness waits may depend on rollback ownership.",
        )
        bind_objects(object_registry, evidence, projects[:2], viewer)
        retrieval = PostgresRetrieval(connection_factory)
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId("initial-inquiry-intake"),
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        handles = {item.canonical_name: item.handle for item in context.resolved_objects}
        intake_model = ScriptedProvider(
            (
                SemanticTurnResponse(
                    calls=(
                        InvestigateCall(
                            question=(
                                "Is missing rollback ownership associated with readiness waits?"
                            ),
                            materiality=explanation,
                            resolution_need=next_evidence,
                            focus_objects=tuple(
                                handles[project.canonical_name] for project in projects[:2]
                            ),
                            seed_evidence_handles=context.trigger.evidence_handles,
                        ),
                    )
                ),
            )
        )
        intake = SemanticLoop(
            intake_model,
            retrieval,
            retrieval,
            TrustedAdmission(evidence_ledger, object_registry),
            memory_ledger,
            PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
            PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
            store,
        ).run(
            _run_request(
                tenant, viewer, context, config=SemanticExecutionConfig(max_search_rounds=0)
            )
        )
        assert intake.investigation_receipt is not None
        inquiry_id = intake.investigation_receipt.opened_investigation_ids[0]
        initial_reason = explanation
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT count(*) FROM semantic_runs.learning_seeds"
            ).fetchone() == (0,)
            assert connection.execute(
                "SELECT mode FROM semantic_runs.runs WHERE semantic_run_id=%s",
                ("initial-inquiry-intake",),
            ).fetchone() == ("assimilate",)
    assert explanation in initial_reason and len(explanation) > 2_000
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT materiality,resolution_need,working_state,next_needed "
            "FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone() == (initial_reason, next_evidence, None, None)

    if cross_owner:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.tenant_sequences SET last_evidence_sequence=26350 "
                "WHERE tenant_id=%s",
                (str(tenant),),
            )
    _append_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        viewer,
        workflow,
        projects,
        store,
    )
    second_model = NotesModel(investigate=True)
    second_requests = requests(2)
    second_loop = restart(second_model)
    discovery = None
    sessions = 0
    completed_native_drivers = []
    prepared_questions = {}

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal sessions
        sessions += 1
        handles = LearningHandles()
        handles.issue(discovery.model_dump(mode="json"))
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                selected = await session.call_tool(
                    "select_learning_questions",
                    current_authored_arguments(
                        "select_learning_questions",
                        {
                            "result": handles.issue(
                                second_model.discover_learning(discovery).model_dump(mode="json")
                            )
                        },
                    ),
                )
                assert not selected.is_error, selected
                assert "seed_ids" in selected.structured_content, selected.structured_content
                seed_id = selected.structured_content["seed_ids"][0]
                assert len(prepared_questions) == 1
                canonical_seed_id = next(iter(prepared_questions))
                initial = selected.structured_content["prepared_question"]["inquiry"]
                assert initial["working_state"] == initial_reason
                assert initial["next_needed"] == next_evidence
                prepared = await session.call_tool(
                    "prepare_learning_question", {"seed_id": seed_id}
                )
                assert not prepared.is_error, prepared
                assert prepared.structured_content["inquiry"] == initial
                _, current = second_loop._load_learning_conversation(
                    second_requests[1], canonical_seed_id
                )
                entry_ids = sorted(
                    {
                        entry.entry_version_id
                        for case in current.trajectories
                        for entry in case.entries
                    }
                )
                for offset in range(0, len(entry_ids), 6):
                    read = await session.call_tool(
                        "read_learning_material",
                        {
                            "seed_id": seed_id,
                            "entry_version_ids": handles.issue(
                                {"entry_version_ids": entry_ids[offset : offset + 6]}
                            )["entry_version_ids"],
                        },
                    )
                    assert not read.is_error, read
                checkpoint = await session.call_tool(
                    "finish_learning_explanation",
                    {"seed_id": seed_id, "explanation": updated_explanation},
                )
                assert not checkpoint.is_error, checkpoint
                _, current = second_loop._load_learning_conversation(
                    second_requests[1], canonical_seed_id
                )
                output = second_model.test_learning_hypothesis(current)
                effect = handles.issue(native_effect(output, current))
                observation = effect["observations"][0]
                actual_quote = observation["quote"]
                observation["quote"] = "An invented causal result absent from this source."
                refused = await session.call_tool(
                    "submit_learning_result", {"seed_id": seed_id, "result": effect}
                )
                feedback = refused.structured_content
                assert feedback["code"] == "learning_quote_reassessment_required", refused
                assert feedback["remaining_repairs"] == 1
                assert feedback["quote_issues"][0]["path"] == "/observations/0/quote"
                assert feedback["quote_issues"][0]["source_statement"] == actual_quote
                _, retained = second_loop._load_learning_conversation(
                    second_requests[1], canonical_seed_id
                )
                assert retained.working_explanation == updated_explanation
                with connection_factory() as connection:
                    assert connection.execute(
                        "SELECT working_state,next_needed FROM semantic_runs.investigations "
                        "WHERE investigation_id=%s",
                        (inquiry_id,),
                    ).fetchone() == (None, None)
                observation["quote"] = actual_quote
                published = await session.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": seed_id,
                        "result": effect,
                    },
                )
                assert not published.is_error, published
                assert published.structured_content["status"] == "accepted", published

        asyncio.run(invoke())
        completed_native_drivers.append(True)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def drive(request, select, prepare):
        nonlocal discovery
        discovery = request
        assert inquiry_id in {item.investigation_id for item in request.resumable_investigations}, (
            "The existing inquiry was not issued to Learning for resumption"
        )

        def prepare_selected(canonical_seed_id):
            question = prepare(canonical_seed_id)
            prepared_questions[canonical_seed_id] = question
            return question

        provider.run_learning_pass_with_tools(request, select, prepare_selected)

    second_model.run_learning_pass_with_tools = drive
    second = second_loop.run_pass_with_tools(*second_requests)
    assert sessions == 1
    assert completed_native_drivers == [True]
    resumed = second_model.discovery_requests[0].resumable_investigations[0]
    assert resumed.investigation_id == inquiry_id
    assert resumed.working_state == initial_reason
    assert resumed.next_needed == next_evidence
    with connection_factory() as connection:
        if origin == "learning":
            focus = connection.execute(
                "SELECT seed_json->'focus_object_ids' FROM semantic_runs.learning_seeds "
                "WHERE seed_id=%s",
                (first.outcomes[0].seed_id,),
            ).fetchone()[0]
        else:
            focus = sorted(str(project.object_id) for project in projects[:2])
    assert list(resumed.focus_object_ids) == focus
    prepared = second_model.hypothesis_requests[0]
    assert prepared.investigation == resumed
    # The provider's model-facing material view preserves the full inquiry, not a preview.
    delivered = material_context(prepared).model_dump(mode="json")["inquiry"]
    assert delivered["working_state"] == initial_reason
    assert delivered["next_needed"] == next_evidence
    assert second.outcomes[0].investigation_ids == (inquiry_id,)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT materiality,resolution_need,working_state,next_needed "
            "FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone() == (
            initial_reason,
            next_evidence,
            second.outcomes[0].reason,
            updated_next_evidence,
        )
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations"
        ).fetchone() == (1,)

    replay_model = NotesModel(investigate=True)
    replay = restart(replay_model).run_pass_with_tools(*second_requests)
    assert replay.replayed and replay.outcomes == second.outcomes
    assert not replay_model.discovery_requests and not replay_model.hypothesis_requests

    if origin == "intake":
        _append_completed_cases(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            viewer,
            projects,
            store,
        )

        class SettlingModel(NotesModel):
            def test_learning_hypothesis(self, request):
                return ScientificModel.test_learning_hypothesis(self, request)

            def run_learning_pass_with_tools(self, request, select, prepare):
                output = self.discover_learning(request)
                bad_seed = output.seeds[0].model_copy(
                    update={"resume_investigation_id": "not-issued"}
                )
                with pytest.raises(ValueError, match="unissued"):
                    select(output.model_copy(update={"seeds": (bad_seed,)}))
                for seed_id in select(output):
                    question = prepare(seed_id)
                    result = self.test_learning_hypothesis(question.current())
                    assert result.decision == "search"
                    question.search(result.search_questions, rationale=result.reason)
                    result = self.test_learning_hypothesis(question.current())
                    assert question.explain is not None
                    question.explain(result.reason)
                    question.submit(result)

        settling_model = SettlingModel(write=True, search_first=True)
        closing_requests = requests(3)
        closing_loop = restart(settling_model)
        if lose_ack:
            decide = closing_loop._decide_inquiry

            def lose_acknowledgement(*args, **kwargs):
                decide(*args, **kwargs)
                raise RuntimeError("Lost acknowledgement after supported inquiry closure")

            with (
                patch.object(closing_loop, "_decide_inquiry", side_effect=lose_acknowledgement),
                pytest.raises(RuntimeError, match="Lost acknowledgement"),
            ):
                closing_loop.run_pass_with_tools(*closing_requests)
            recovery_model = NotesModel(investigate=True)
            closed = restart(recovery_model).run_pass_with_tools(*closing_requests)
            assert closed.replayed
            assert not recovery_model.discovery_requests and not recovery_model.hypothesis_requests
        else:
            closed = closing_loop.run_pass_with_tools(*closing_requests)
        assert closed.outcomes[0].disposition == "learned_belief", closed.outcomes[0].reason
        assert closed.outcomes[0].state_write is not None
        assert closed.outcomes[0].search_count == 1
        assert settling_model.hypothesis_requests[-1].investigation.working_state == (
            second.outcomes[0].reason
        )
        assert settling_model.hypothesis_requests[-1].investigation.next_needed == (
            updated_next_evidence
        )
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT status,created_by_run,focus_object_ids FROM semantic_runs.investigations "
                "WHERE investigation_id=%s",
                (inquiry_id,),
            ).fetchone() == (
                "resolved",
                "initial-inquiry-intake",
                sorted(str(project.object_id) for project in projects[:2]),
            )
            assert connection.execute(
                "SELECT count(*) FROM semantic_runs.learning_seeds WHERE seed_id=%s",
                ("initial-inquiry-intake",),
            ).fetchone() == (0,)
        final_model = NotesModel(investigate=True)
        final_replay = restart(final_model).run_pass_with_tools(*closing_requests)
        assert final_replay.replayed and final_replay.outcomes == closed.outcomes
        assert not final_model.discovery_requests and not final_model.hypothesis_requests
