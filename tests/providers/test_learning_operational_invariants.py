"""Operational oracles independent of the provider's helpful action policy."""

import asyncio
import json
import subprocess
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest
from jsonschema import Draft202012Validator

from fyralis.app import compose_runtime
from fyralis.app.capability_inquiries import HumanAnswer
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import FrozenClock, PrincipalId, RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.semantic_loop import InvestigationDecisionEffect, InvestigationDisposition
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest,
    LearningFrontierEntry,
)
from tests.capabilities.test_inquiry_loop import CONFIG, AnswerIntake, NoModel, observed
from tests.providers.test_learning_selection_preparation import _drive, _question
from tests.retrieval.conftest import principal, register_object
from tests.support.native_mcp import client


def test_unchanged_preparation_keeps_contract_without_resending_it():
    def actor(tools):
        first = tools["select_learning_questions"]({"result": {"seeds": []}})["prepared_question"]
        assert first["submission_schema"] and first["capability_publication_schema"]
        again = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert again["index"] == []
        assert "submission_schema" not in again
        assert "capability_publication_schema" not in again
        for name in (
            "question",
            "why_useful",
            "owners",
            "target",
            "inquiry",
            "truncated_history_ids",
            "remaining_search_rounds",
            "eligible_entry_version_ids",
        ):
            assert again[name] == first[name]

    _drive(actor, Mock(return_value=("seed",)), Mock(return_value=_question()))


def test_changed_applicable_contract_is_delivered_before_next_authoring():
    original = _question()
    current = [original.initial]
    question = replace(original, current=lambda: current[0])

    def actor(tools):
        first = tools["select_learning_questions"]({"result": {"seeds": []}})["prepared_question"]
        assert all(
            "capability_review" not in branch["required"]
            for branch in first["submission_schema"]["anyOf"]
        )
        # A host-side context change, not knowledge obtained through private model inputs.
        current[0] = original.initial.model_copy(update={"capability_review_required": True})
        changed = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert changed["submission_schema"] != first["submission_schema"]
        assert all(
            "capability_review" in branch["required"]
            for branch in changed["submission_schema"]["anyOf"]
        )
        assert "capability_publication_schema" not in changed
        again = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert "submission_schema" not in again

    _drive(actor, Mock(return_value=("seed",)), Mock(return_value=question))


def test_fresh_resumed_conversation_delivers_its_first_contract_again():
    def actor(tools):
        first = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert first["submission_schema"] and first["capability_publication_schema"]
        assert "submission_schema" not in tools["prepare_learning_question"]({"seed_id": "seed"})

    # Each call creates a fresh session-local delivery owner over the same saved question.
    for _ in range(2):
        _drive(actor, Mock(), Mock(return_value=_question()), resume_seed_ids=("seed",))


def test_publication_review_contract_is_not_resent_on_unchanged_prepare():
    question = replace(
        _question(), publication_review={"phase": "publication_review", "seed_id": "seed"}
    )

    def actor(tools):
        first = tools["select_learning_questions"]({"result": {"seeds": []}})["prepared_question"]
        assert first["submission_schema"]
        assert "submission_schema" not in tools["prepare_learning_question"]({"seed_id": "seed"})

    _drive(actor, Mock(return_value=("seed",)), Mock(return_value=question))


def test_contract_continuity_through_actual_native_sdk():
    """The actor obtains schemas from SDK responses; host input mutation is the oracle."""
    original = _question()
    current = [original.initial]
    question = replace(original, current=lambda: current[0])
    request = LearningDiscoveryRequest(
        learning_run_id="native-contract-continuity",
        frontier_entries=(
            LearningFrontierEntry(
                learning_sequence=1,
                entry_id="entry",
                entry_version_id="entry-0",
                object_id="project",
                object_name="Project",
                dimension="ownership",
                statement="Ownership remains temporary.",
            ),
        ),
    )

    class DeliveryProved(Exception):
        pass

    def no_contact(*args, **kwargs):
        raise AssertionError("No model or company transport")

    def driver(command, prompt, workspace, timeout, environment, abort):
        async def actor():
            async with client(command, environment) as sdk:
                chosen = await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
                assert not chosen.is_error, chosen
                first = chosen.structured_content["prepared_question"]
                seed_id = chosen.structured_content["seed_ids"][0]
                assert first["submission_schema"] and first["capability_publication_schema"]
                repeated = await sdk.call_tool("prepare_learning_question", {"seed_id": seed_id})
                assert not repeated.is_error, repeated
                assert "submission_schema" not in repeated.structured_content
                assert "capability_publication_schema" not in repeated.structured_content
                current[0] = original.initial.model_copy(
                    update={"capability_review_required": True}
                )
                changed = await sdk.call_tool("prepare_learning_question", {"seed_id": seed_id})
                assert not changed.is_error, changed
                assert all(
                    "capability_review" in branch["required"]
                    for branch in changed.structured_content["submission_schema"]["anyOf"]
                )
                assert "capability_publication_schema" not in changed.structured_content

        asyncio.run(actor())
        # Delivery-only proof ends before a semantic result; never fabricate completion.
        raise DeliveryProved

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex"),
        runner=no_contact,
        tool_runner=driver,
    )
    with pytest.raises(DeliveryProved):
        provider.run_learning_pass_with_tools(
            request, Mock(return_value=("seed",)), Mock(return_value=question)
        )


def test_accounting_distinguishes_context_work_from_reported_tokens():
    budget = ConversationBudget(calls=1, input_bytes=10000, input_tokens=1000)
    ordinal = budget.begin_call("12345", b"{}")
    for i, count in enumerate([20, 30], 1):
        budget.observe(
            {"event": "mcp_response_body", "physical_call_ordinal": ordinal, "bytes": count}
        )
        event = {
            "event": "cli_progress",
            "physical_call_ordinal": ordinal,
            "cli_event": "item.completed",
            "item_type": "mcp_tool_call",
            "tool_call_id": str(i),
        }
        budget.observe(event)
        budget.observe(event)  # Repeated diagnostic is not another sampling opportunity.
    work = budget.admission_status()["native_context_work"]
    assert work["delivered_context_bytes"] == 57
    assert work["cumulative_tool_context_bytes"] == 7 + 27 + 57
    assert work["completed_tool_operations"] == 2
    assert budget.snapshot()["input_tokens"] is None
    assert work["is_backend_token_usage"] is False


def test_recovered_question_without_publication_delivers_only_scientific_submission():
    question = replace(_question(), publish_capabilities=None)
    question.reject.side_effect = AssertionError("unavailable action used a correction")

    def actor(tools):
        first = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert first["submission_schema"]
        assert not first.get("capability_publication_schema")
        assert "submit_learning_result" in first["publication_instructions"]
        result = tools["publish_learning_capabilities"]({"seed_id": "seed", "publication": {}})
        assert result["status"] == "unavailable"
        assert "submit_learning_result" in result["instruction"]

    _drive(actor, Mock(), Mock(return_value=question), resume_seed_ids=("seed",))


@pytest.mark.parametrize(
    "mode",
    ["single", "batch", "no_recipient", "conditional", "superseded", "repair"],
)
def test_host_settlement_issues_only_grounded_people_and_their_state(
    connection_factory,
    instant,
    tenant,
    mode,
):
    contacts = []
    report = (
        "Alpha: Maya checks the release dashboard. It records completion but has no handoff date."
    )
    need = "Identify when the completed release was handed over."
    condition = (
        "Ask if the handoff receipt cannot be read directly."
        if mode in {"conditional", "superseded", "repair"}
        else need
    )
    reply_text = "Alpha: Our receiving team reported that the handoff happened on Friday."
    follow_up = False
    employee = principal(tenant).model_copy(update={"principal_id": PrincipalId("engineer")})
    count = 2 if mode == "batch" else 1

    def runner(command, prompt, workspace, timeout, environment=None, abort=None):
        assert not environment
        schema = Path(command[command.index("--output-schema") + 1]).read_text()
        assert len(prompt) + len(schema) <= provider.config.native_context_characters
        if "HOST LEARNING FRONTIER\n" in prompt:
            frontier = json.loads(prompt.split("HOST LEARNING FRONTIER\n", 1)[1])["frontier"]
            seeds = [
                {
                    "hypothesis": f"When is the handoff for {row['object_name']}?",
                    "why_useful": "An absent handoff date affects downstream readiness.",
                    "focus_object_ids": [row["object_id"]],
                    "source_entry_version_ids": [row["entry_version_id"]],
                }
                for row in frontier["frontier_entries"][:count]
            ]
            if follow_up:
                (inquiry,) = frontier["resumable_investigations"]
                seeds = [
                    {
                        "hypothesis": inquiry["question"],
                        "why_useful": "Check whether the attributed reply settles the handoff.",
                        "focus_object_ids": inquiry["focus_object_ids"],
                        "source_entry_version_ids": frontier["human_need"][
                            "source_entry_version_ids"
                        ],
                        "resume_investigation_id": inquiry["investigation_id"],
                    }
                ]
            contacts.append("frontier")
            response = {"selection_json": json.dumps({"seeds": seeds})}
        else:
            single = "HOST LEARNING INPUT\n" in prompt
            assert "A human_question is optional." in prompt
            assert "responsibility quote from their linked State." in prompt
            if single:
                packets = [json.loads(prompt.split("HOST LEARNING INPUT\n", 1)[1])]
            else:
                packets = json.loads(prompt.split("HOST LEARNING BATCH\n", 1)[1])["questions"]
            assert len(packets) == count
            contacts.append("single" if single else "batch")
            answers = []
            for packet in packets:
                entry = next(row for row in packet["state"] if row["kind"] == "observed")
                support = {
                    "entry_version_id": entry["entry_version_id"],
                    "quote": entry["statement"],
                }
                result = {
                    "decision": "no_candidate",
                    "reason": "The issued record provides no general conclusion.",
                    "capability_review": {
                        "disposition": "not_supported",
                        "reason": "An isolated record does not support a repeatable capability.",
                        "observations": [support],
                        "capabilities": [],
                    },
                }
                if mode != "no_recipient" and entry["statement"] == report:
                    (person,) = packet["question_recipients"]
                    assert person == {
                        "object_id": person["object_id"],
                        "object_name": "Maya",
                        "state_entry_version_ids": [entry["entry_version_id"]],
                    }
                    assert person["object_id"].startswith("O")
                    assert entry["entry_version_id"].startswith("S")
                    assert entry["object_id"] != person["object_id"]
                    result.update(
                        {
                            "decision": "investigation",
                            "observations": [support],
                            "next_needed": need,
                            "related_entry_version_ids": [entry["entry_version_id"]],
                            "novelty_reason": "No existing inquiry explains the missing date.",
                            "human_question": {
                                "question": "When was the completed release handed over?",
                                "condition": condition,
                                "recipient_object_id": person["object_id"],
                                "routing_reason": "Maya checks the release dashboard.",
                                "routing_observations": [support],
                                "value": {
                                    "expected_understanding": "The missing handoff date.",
                                    "why_it_matters": "Distinguish completion from readiness.",
                                    "why_ask_now": "The dashboard checker can confirm the date.",
                                },
                            },
                        }
                    )
                    if mode == "repair":
                        if len(contacts) == 2:
                            result["human_question"]["condition"] = "   "
                        else:
                            (issue,) = packet["feedback"]["issues"]
                            assert issue["path"] == "/result/human_question"
                            if len(contacts) == 3:
                                assert "nonblank" in issue["message"]
                                result["human_question"]["routing_observations"] = [
                                    {**support, "quote": "Maya signed the final dated receipt."},
                                ]
                            else:
                                assert "exact issued State quotes" in issue["message"]
                    if follow_up:
                        assert reply_text in json.dumps(packet["source_pages"])
                        assert packet["investigation"]["investigation_id"]
                        result.pop("human_question")
                        result.pop("novelty_reason")
                        result.update(
                            {
                                "next_needed": "Verify the Friday handoff in receiving records.",
                                "reuse_investigation_id": packet["investigation"][
                                    "investigation_id"
                                ],
                                "reason": "Maya reported Friday. Verify it in receiving records.",
                            }
                        )
                else:
                    assert packet["question_recipients"] == []
                    assert not any(
                        "human_question" in branch["properties"]
                        for branch in packet["result_contract"]["anyOf"]
                    )
                Draft202012Validator(packet["result_contract"]).validate(result)
                answers.append(
                    {
                        "seed_id": packet["seed_id"],
                        "explanation": "The current records distinguish completion and handoff.",
                        "result_json": json.dumps(result),
                    }
                )
            response = (
                {
                    "action": "result",
                    "explanation": answers[0]["explanation"],
                    "payload_json": answers[0]["result_json"],
                }
                if single
                else {"answers": answers}
            )
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(response))
        return subprocess.CompletedProcess(command, 0)

    maya = None

    def grant(viewer, owner):
        return GoalDeclarationGrant(actor_object_id=maya.object_id) if viewer == employee else None

    provider = CodexCliProvider(CodexCliConfig(), runner=runner, tool_runner=runner)
    app = compose_runtime(
        connection_factory,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=provider,
        semantic_config=CONFIG,
        capability_inquiry_authorizer=grant,
        clock=FrozenClock(instant),
    )
    origin = principal(tenant)
    alpha = register_object(app.objects, tenant, "Alpha", "alpha", kind=ObjectKind.ORGANIZATION)
    maya = register_object(app.objects, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    observed(app, origin, alpha, report, "first-handoff", (maya,) if mode != "no_recipient" else ())
    if mode == "batch":
        beta = register_object(app.objects, tenant, "Beta", "beta", kind=ObjectKind.ORGANIZATION)
        observed(app, origin, beta, "Beta's calendar has no confirmed date.", "second-handoff")
    outcome = app.human_inquiries.discover(origin, "release-handoff")
    assert outcome.status == "completed"
    expected = ["frontier", "batch" if mode == "batch" else "single"]
    assert contacts == ([*expected, "single", "single"] if mode == "repair" else expected)
    inbox = app.human_inquiries.inbox(employee)
    if mode == "no_recipient":
        assert not inbox
    else:
        (question,) = inbox
        assert question["question"] == "When was the completed release handed over?"
        issued = app.human_inquiries.get_question(employee, question["question_id"])
        assert issued.resolution_need == need
        assert issued.human_question.condition == condition
    if mode in {"single", "conditional"}:
        answer = HumanAnswer(
            command_id="handoff-reply",
            question_id=question["question_id"],
            response_text=reply_text,
        )
        with pytest.raises(PermissionError):
            app.human_inquiries.submit_answer(origin, answer)
        saved = app.human_inquiries.submit_answer(employee, answer)
        original = app.evidence.get(tenant, saved.evidence_id, employee)
        assert (
            original is not None and dict(original.candidate.attributes)["condition"] == condition
        )
        follow_up = True
        intake = AnswerIntake()
        intake.company_name = "Alpha"
        intake.no_state_change = True
        review = app.human_inquiries.process_answer(
            origin,
            saved.evidence_id,
            runner=SharedIdentityBatchRunner(app, intake, CONFIG),
        )
        assert review.result.status == "completed"
        assert review.investigation_id == question["investigation_id"]
        assert not app.human_inquiries.inbox(employee)
        assert contacts == ["frontier", "single", "frontier", "single"]
    if mode == "superseded":
        received, context = observed(
            app,
            origin,
            alpha,
            "Alpha recovered its dated receipt; reviewer identity is missing.",
            "later-receipt",
        )
        receipt = app.investigations.apply_effects(
            tenant,
            RunId("narrow-the-next-evidence-need"),
            (),
            (
                InvestigationDecisionEffect(
                    effect_ordinal=1,
                    investigation_id=issued.investigation_id,
                    disposition=InvestigationDisposition.KEEP_OPEN,
                    reason="A dated receipt arrived, and its reviewing authority remains unknown.",
                    evidence_ids=(received.evidence_id,),
                    matched_evidence_sequence=context.snapshot.evidence_cutoff_sequence,
                    working_state="Dated receipt present. Reviewer unknown.",
                    next_needed="Identify the person who reviewed the recovered receipt.",
                ),
            ),
            principal=origin,
            snapshot=context.snapshot,
            max_open=100,
            inactivity_window=100,
        )
        assert receipt.kept_open_investigation_ids == (issued.investigation_id,)
        assert not app.human_inquiries.inbox(employee)
        assert app.human_inquiries.card(employee, issued.question_id)["state"] == "superseded"
        assert app.human_inquiries.get_question(employee, issued.question_id) == issued
