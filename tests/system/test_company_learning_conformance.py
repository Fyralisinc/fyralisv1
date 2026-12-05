"""A source-grounded scripted company lifecycle, not autonomous semantic qualification."""

import asyncio
import json
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from fyralis.answering import GoalNextNotReady, GoalNextResolveRequest
from fyralis.app import compose_runtime
from fyralis.app.capability_requests import CapabilityReplyCommand, CapabilityReviewCommand
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability
from fyralis.semantic_loop.capabilities import CapabilityReference
from fyralis.semantic_loop.capability_operations import (
    CapabilityNoteInput,
    CapabilityOperationCommand,
    CapabilityRequestConflict,
    CommitmentInput,
    CreateCapabilityRequest,
    ResourceWindow,
)
from scripts.qualify_learning_saved_flow import fingerprints
from tests.capabilities.test_inquiry_loop import (
    FIRST,
    SECOND,
    AnswerIntake,
    GoalReader,
    PlantLearning,
)
from tests.capabilities.test_inquiry_loop import postgres_database_url as postgres_database_url
from tests.capabilities.test_operations_service import OperationalIntake
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.retrieval.conftest import commit_evidence, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.native_mcp import client

# Only this explicitly named local Python reader is allowed after the fixture
# forbids all ordinary process dispatch. Model/company transports stay forbidden.
LOCAL_POPEN = subprocess.Popen
CONTRADICTION = (
    "Correction from Maya: CementCo has only 15 extra tonnes after existing commitments; "
    "the earlier 45-tonne report and 06:00 completion time are withdrawn. "
    "Maintenance completion, loading and transport are unconfirmed."
)


class CementLearning(PlantLearning):
    contradiction = False

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        if not self.contradiction:
            return super().run_learning_pass_with_tools(request, select, prepare, **options)
        self.calls += 1

        def driver(command, prompt, workspace, timeout, environment, abort):
            discovery = json.JSONDecoder().raw_decode(prompt.split("FROZEN FRONTIER\n", 1)[1])[0]

            async def actor():
                async with client(command, environment) as sdk:
                    chosen = (
                        await sdk.call_tool(
                            "select_learning_questions",
                            current_authored_arguments(
                                "select_learning_questions",
                                {
                                    "result": {
                                        "seeds": [
                                            {
                                                "ordinal": 1,
                                                "hypothesis": "Can reported remaining stock meet "
                                                "this order?",
                                                "why_useful": "The later planner correction "
                                                "changes feasibility.",
                                                "focus_object_ids": sorted(
                                                    {
                                                        row["object_id"]
                                                        for row in discovery["frontier_entries"]
                                                    }
                                                ),
                                                "source_entry_version_ids": [
                                                    row["entry_version_id"]
                                                    for row in discovery["frontier_entries"]
                                                ],
                                            }
                                        ],
                                    }
                                },
                            ),
                        )
                    ).structured_content
                    seed = chosen["seed_ids"][0]
                    context = chosen["prepared_question"]
                    entries = list(context.get("selected_entries", []))
                    ids = [row["entry_version_id"] for row in context["index"]]
                    for offset in range(0, len(ids), 6):
                        result = await sdk.call_tool(
                            "read_learning_material",
                            {
                                "seed_id": seed,
                                "entry_version_ids": ids[offset : offset + 6],
                            },
                        )
                        assert not result.is_error, result
                        entries.extend(result.structured_content["entries"])
                    correction = next(row for row in entries if CONTRADICTION in row["statement"])
                    catalog_result = await sdk.call_tool(
                        "read_learning_capabilities",
                        {"seed_id": seed, "query": {"query": "CementCo dispatch"}},
                    )
                    assert not catalog_result.is_error, catalog_result
                    catalog = catalog_result.structured_content
                    if catalog.get("capability_context_update") == "reuse":
                        exact = await sdk.call_tool(
                            "read_learning_capabilities",
                            {
                                "seed_id": seed,
                                "query": {"references": catalog["capability_references"]},
                            },
                        )
                        assert not exact.is_error, exact
                        catalog = exact.structured_content
                    target = max(
                        catalog["capability_choices"],
                        key=lambda key: catalog["capability_choices"][key]["version"],
                    )
                    episode = await sdk.call_tool(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed,
                            "explanation": "The later correction withdraws 45 tonnes and "
                            "06:00. Only 15 extra tonnes are reported against 45 needed. Generic "
                            "dispatch ability is distinct from available capacity and commitment.",
                            "publication": {
                                "changes": [
                                    {
                                        "key": "dispatch",
                                        "operation": "episode",
                                        "target": target,
                                        "episode": {
                                            "key": "corrected-stock",
                                            "summary": CONTRADICTION,
                                            "step_status": {"dispatch": "blocked"},
                                            "support": [
                                                {"entry_version_id": correction["entry_version_id"]}
                                            ],
                                        },
                                    }
                                ]
                            },
                        },
                    )
                    assert episode.structured_content["status"] == "published", episode
                    submission = {
                        "seed_id": seed,
                        "result": {
                            "decision": "no_candidate",
                            "reason": "Correct the request assessment without inventing a "
                            "scientific generalization or reporting physical fulfillment.",
                            "request_assessment": {
                                "status": "unsupported",
                                "summary": "Only 15 extra tonnes are reported; this request "
                                "needs 45. The earlier quantity and timing are withdrawn.",
                                "missing_conditions": [
                                    "30 additional tonnes",
                                    "Maintenance, loading and transport",
                                ],
                                "observations": [
                                    {
                                        "entry_version_id": correction["entry_version_id"],
                                        "quote": correction["statement"],
                                    }
                                ],
                            },
                        },
                    }
                    result = await sdk.call_tool("submit_learning_result", submission)
                    feedback = result.structured_content
                    assert (
                        feedback["status"] == "rejected" and feedback["remaining_corrections"] > 0
                    )
                    issue = next(
                        issue
                        for issue in feedback["issues"]
                        if issue["path"].endswith("/request_assessment/status")
                    )
                    assert issue["code"] == "enum" and "blocked" in issue["expected"], issue
                    submission["result"]["request_assessment"]["status"] = "blocked"
                    result = await sdk.call_tool("submit_learning_result", submission)
                    assert result.structured_content["status"] == "accepted", (
                        result.structured_content
                    )

            asyncio.run(asyncio.wait_for(actor(), timeout=30))
            abort()
            Path(command[command.index("--output-last-message") + 1]).write_text(
                '{"status":"completed"}'
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        CodexCliProvider(
            CodexCliConfig(executable="/providers-disabled/codex"), tool_runner=driver
        ).run_learning_pass_with_tools(request, select, prepare, **options)


class CementGoalReader(GoalReader):
    def deliberate(self, turn):
        result = super().deliberate(turn)
        if not any(
            episode.step_status.get("dispatch") == "blocked"
            for view in turn.capability_context
            for episode in view.record.episodes
        ):
            return result
        source = next(e for e in turn.context.visible_evidence if CONTRADICTION in e.content)
        call = result.calls[0]
        condition = call.goal_gap.conditions[0].model_copy(
            update={
                "status": "blocked",
                "summary": "Only 15 extra tonnes are reported against 45 "
                "needed. Earlier quantity and timing were withdrawn.",
                "basis_evidence": (source.handle,),
            }
        )
        return result.model_copy(
            update={
                "calls": (
                    call.model_copy(
                        update={
                            "segments": (
                                call.segments[0].model_copy(
                                    update={
                                        "text": condition.summary,
                                        "citation_handles": (source.handle,),
                                    }
                                ),
                            ),
                            "goal_gap": call.goal_gap.model_copy(
                                update={"conditions": (condition,)}
                            ),
                        }
                    ),
                )
            }
        )


def test_cement_company_learning_preserves_gaps_history_and_execution_fences(
    operations_env, monkeypatch, tmp_path, record_property
):
    e = operations_env
    learning = CementLearning()
    learning.record = e.learning.record
    model = CementGoalReader()
    app = compose_runtime(
        e.connection_factory,
        model,
        identity_model=NoModel(),
        scientific_learning_model=learning,
        semantic_config=CONFIG,
        clock=e.clock,
        normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        capability_operation_learning_principal=e.origin,
        capability_operation_authorizer=lambda p, o: (
            e.grants.get(str(p.principal_id)) if o == e.owner.object_id else None
        ),
        goal_declaration_authorizer=lambda p, o: GoalDeclarationGrant(
            actor_object_id=e.actors["Maya"].object_id
        ),
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_reader_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
    )
    learning.check_current = lambda: app.capabilities.get(
        e.origin,
        CapabilityReference(
            capability_id=learning.record.capability_id,
            version=learning.record.version,
        ),
    )
    request = app.capability_requests.create(
        e.origin,
        CreateCapabilityRequest(
            command_id="conformance-order",
            terms=e.terms,
        ),
    ).request
    goal = app.goal_declarations.create(
        e.origin,
        CreateGoalRequest(
            command_id="conformance-goal",
            owner_object_id=e.owner.object_id,
            desired_state="Dispatch 120 tonnes of CementCo cement tomorrow",
        ),
    ).goal
    first_gap = app.goal_gaps.refresh(e.origin, goal.goal_id, "conformance-initial-gap")
    before_gap = app.goal_gaps.get(e.origin, goal.goal_id).current_gap
    assert first_gap.status == "completed" and before_gap.freshness == "current"

    # Ordinary unrelated intake changes coverage, not authorization or saved meaning.
    commit_evidence(
        app.evidence,
        e.tenant,
        source="unrelated-paper",
        item="lunch-rota",
        content="The office lunch rota changes next week.",
    )
    stale = app.goal_gaps.get(e.origin, goal.goal_id).current_gap
    assert stale.freshness == "stale" and stale.answer == before_gap.answer
    with pytest.raises(GoalNextNotReady, match="needs_gap_refresh"):
        app.goal_next.prepare(
            e.origin,
            goal.goal_id,
            GoalNextResolveRequest(
                command_id="conformance-stale-next",
                expected_goal_version_id=goal.version_id,
                expected_gap_assessment_id=first_gap.assessment_id,
            ),
        )
    reviewed = app.capability_requests.assess(
        e.planner,
        request.request_id,
        CapabilityReviewCommand(
            command_id="conformance-initial-review",
            expected_version=request.version,
        ),
    ).request
    assert reviewed.status == "needs_information"
    assert reviewed.assessment.human_question.recipient_object_id == e.actors["Maya"].object_id
    assert reviewed.assessment.assessment.missing_conditions
    wrong = register_object(app.objects, e.tenant, "Maya", "other-Maya", kind=ObjectKind.PERSON)
    original_grant = e.grants[str(e.planner.principal_id)]
    e.grants[str(e.planner.principal_id)] = original_grant.model_copy(
        update={
            "actor_object_id": wrong.object_id,
        }
    )
    intake = AnswerIntake()
    runner = SharedIdentityBatchRunner(app, intake, CONFIG)
    answer = CapabilityReplyCommand(
        command_id="conformance-first",
        expected_version=reviewed.version,
        response_text=FIRST,
    )
    with pytest.raises(PermissionError, match="named recipient"):
        app.capability_requests.answer(e.planner, request.request_id, answer, runner=runner)
    e.grants[str(e.planner.principal_id)] = original_grant

    with e.connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (e.private.evidence_id,),
        )
    with pytest.raises((PermissionError, ValueError)):
        app.capability_requests.get(e.planner, request.request_id)
    inaccessible = app.goal_gaps.get(e.origin, goal.goal_id).current_gap
    assert inaccessible.freshness == "unavailable" and inaccessible.answer is None
    assert not app.goal_gaps.history(e.origin, goal.goal_id).assessments
    with e.connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (e.private.evidence_id,),
        )
    assert app.capability_requests.get(e.planner, request.request_id) == reviewed
    assert app.goal_gaps.get(e.origin, goal.goal_id).current_gap == stale
    with pytest.raises(CapabilityRequestConflict, match="reload"):
        app.capability_requests.answer(
            e.planner,
            request.request_id,
            answer.model_copy(
                update={
                    "expected_version": request.version,
                }
            ),
            runner=runner,
        )
    intake.no_state_change = True
    delayed = app.capability_requests.answer(
        e.planner,
        request.request_id,
        CapabilityReplyCommand(
            command_id="conformance-delayed",
            expected_version=reviewed.version,
            response_text="CementCo maintenance timing remains unknown; I will check.",
        ),
        runner=runner,
    ).request
    assert delayed.assessment.assessment.status == "unknown"
    assert delayed.assessment.assessment.capability.version == 1
    assert delayed.assessment.human_question is not None
    intake.no_state_change = False
    answer = answer.model_copy(update={"expected_version": delayed.version})
    partial = app.capability_requests.answer(e.planner, request.request_id, answer, runner=runner)
    assert partial.request.assessment.assessment.status == "unknown"
    assert partial.request.assessment.assessment.capability.version == 2
    assert partial.request.assessment.human_question is not None
    calls = (learning.calls, intake.calls)
    assert app.capability_requests.answer(
        e.planner, request.request_id, answer, runner=runner
    ).replayed
    assert calls == (learning.calls, intake.calls)
    complete = app.capability_requests.answer(
        e.planner,
        request.request_id,
        CapabilityReplyCommand(
            command_id="conformance-time",
            expected_version=partial.request.version,
            response_text=SECOND,
        ),
        runner=runner,
    ).request
    assert complete.assessment.assessment.status == "conditional"
    assert complete.assessment.assessment.capability.version == 3
    assert complete.assessment.assessment.missing_conditions == (
        "Loading and transport confirmation",
    )
    assert complete.status == "needs_information" and complete.commitment is None
    assert app.capabilities.get(e.origin, e.terms.capability).record.version == 1
    prior_record = app.capabilities.get(e.origin, complete.assessment.assessment.capability).record

    # The later source changes current feasibility without deleting the dated history.
    correction = app.capability_requests.operate(
        e.planner,
        request.request_id,
        CapabilityOperationCommand(
            command_id="conformance-correction",
            expected_version=complete.version,
            action="note",
            note=CapabilityNoteInput(
                text=CONTRADICTION, reference="Planner correction paper4", observed_at=e.instant
            ),
        ),
    ).request
    learning.contradiction = True
    corrected = app.capability_requests.learn(
        e.planner,
        request.request_id,
        CapabilityReviewCommand(
            command_id="conformance-contradiction",
            expected_version=correction.version,
            evidence_id=correction.evidence_ids[-1],
        ),
        runner=SharedIdentityBatchRunner(app, OperationalIntake(), CONFIG),
    ).request
    assert corrected.assessment.assessment.status == "blocked"
    assert corrected.assessment.assessment.capability.version == 4
    assert "15" in corrected.assessment.assessment.summary
    assert corrected.status == "needs_information"
    newest = app.capabilities.get(e.origin, corrected.assessment.assessment.capability).record
    assert newest.definition == prior_record.definition
    assert newest.episodes[-1].summary == CONTRADICTION
    assert newest.episodes[-1].step_status == {"dispatch": "blocked"}
    with pytest.raises(CapabilityRequestConflict):
        app.capability_requests.operate(
            e.planner,
            request.request_id,
            CapabilityOperationCommand(
                command_id="conformance-cannot-commit",
                expected_version=corrected.version,
                action="commit",
                commitment=CommitmentInput(
                    assessment_run_id=corrected.assessment.learning_run_id,
                    capability=corrected.assessment.assessment.capability,
                    promised_by=e.instant + timedelta(hours=20),
                    reservation_reference="Unapproved",
                    inventory_evidence_ids=(e.stock.evidence_id,),
                    resources=(
                        ResourceWindow(
                            resource_object_id=e.bay.object_id,
                            starts_at=e.instant + timedelta(hours=2),
                            ends_at=e.instant + timedelta(hours=3),
                        ),
                    ),
                ),
            ),
        )

    # Failure after human Evidence append rolls back its canonical request and source together.
    original_save = app.capability_requests._save
    note = CapabilityOperationCommand(
        command_id="conformance-atomic-note",
        expected_version=corrected.version,
        action="note",
        note=CapabilityNoteInput(
            text="Await corrected stock planning", reference="paper-note-4", observed_at=e.instant
        ),
    )
    before = fingerprints(e.connection_factory)

    def fail(*args, **kwargs):
        raise RuntimeError("controlled transaction failure")

    with monkeypatch.context() as mutation:
        mutation.setattr(app.capability_requests, "_save", fail)
        with pytest.raises(RuntimeError, match="controlled transaction"):
            app.capability_requests.operate(e.planner, request.request_id, note)
    assert fingerprints(e.connection_factory) == before
    final = app.capability_requests.operate(e.planner, request.request_id, note).request
    assert app.capability_requests.operate(e.planner, request.request_id, note).replayed
    assert app.capability_requests._save == original_save
    refreshed = app.goal_gaps.refresh(e.origin, goal.goal_id, "conformance-after-correction")
    current = app.goal_gaps.get(e.origin, goal.goal_id).current_gap
    assert refreshed.status == "completed" and current.freshness == "current"
    assert current.conditions[0].status == "blocked" and "15" in current.conditions[0].summary
    assert current.conditions[0].capability_uses[0].capability.version == 4
    assert app.goal_gaps.history(e.origin, goal.goal_id).assessments[-1].assessment_id == (
        first_gap.assessment_id
    )
    assert (
        app.capability_requests.get_version(e.planner, request.request_id, request.version)
        == request
    )
    history = app.capability_requests.history(e.planner, request.request_id)
    assert history[0] == request and history[-1] == final
    record_property(
        "cement_semantic_consequence",
        json.dumps(
            {
                "source_gold": [
                    "75 + 45 needed",
                    "timing unknown",
                    "06:00 reported",
                    "loading/transport unknown",
                    "45 withdrawn; only15 extra",
                ],
                "capability_versions": [1, 2, 3, 4],
                "current_assessment": "blocked",
                "goal_condition": "blocked",
                "physical_provider_calls": 0,
                "scripted_learning_contacts": learning.calls,
                "scripted_intake_contacts": intake.calls,
            }
        ),
    )
    with e.connection_factory() as connection:
        dsn = connection.info.dsn
        capabilities = [
            row[0]
            for row in connection.execute(
                "SELECT record FROM semantic_runs.capability_versions "
                "ORDER BY capability_id,version"
            )
        ]
    cold_inputs = tmp_path / "company-conformance-cold.json"
    cold_inputs.write_text(
        json.dumps(
            {
                "dsn": dsn,
                "origin": e.origin.model_dump(mode="json"),
                "planner": e.planner.model_dump(mode="json"),
                "instant": e.instant.isoformat(),
                "grants": {name: grant.model_dump(mode="json") for name, grant in e.grants.items()},
                "provider": str(e.owner.object_id),
                "request": final.model_dump(mode="json"),
                "request_history": [row.model_dump(mode="json") for row in history],
                "capabilities": capabilities,
                "goal_id": goal.goal_id,
                "goal_gap": current.model_dump(mode="json"),
                "goal_history": app.goal_gaps.history(e.origin, goal.goal_id).model_dump(
                    mode="json"
                ),
            }
        )
    )
    with monkeypatch.context() as local_python:
        local_python.setattr(subprocess, "Popen", LOCAL_POPEN)
        cold = subprocess.run(
            [
                sys.executable,
                "-m",
                "tests.support.company_learning_conformance_cold",
                str(cold_inputs),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=45,
            env={**os.environ, "PYTHONPATH": "src:.", "PYTHONDONTWRITEBYTECODE": "1"},
        )
    proof = json.loads(cold.stdout.splitlines()[-1])
    assert proof["passed"] and proof["providers"] == proof["writes"] == 0
    assert proof["unchanged_scopes"] >= 140
    record_property("company_learning_cold", json.dumps(proof))
