"""Ordinary conversation values reach native common admission, correction and replay."""

from datetime import timedelta

import pytest

from fyralis.execution import WorkConflict
from fyralis.semantic_loop.types import MessageInterpretation
from tests.execution.test_conversation_controls import conversation, values
from tests.execution.test_grounding import admission_database as admission_database
from tests.execution.test_parameterized_preparation import CAP, installed
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P


def test_ordinary_ask_values_correct_into_bounded_native_maintenance_and_replay(admission_database):
    work, _, state, model, _ = installed(admission_database)
    work.prepare_intent_command = lambda p, command: command.model_copy(update={"selection": CAP})
    product = conversation(work)
    message = "Keep F-1 current until 2026-10-30."
    wrong = MessageInterpretation(
        work_outcome="Keep the current case verified",
        work_passage=message,
        work_kind="maintain_outcome",
        work_values={"case": "F-1", "count": 2, "ends_at": "2026-10-30"},
    )
    rejected = product.apply(*values(message, wrong, command="ask-bad-end"))
    assert rejected["work_proposal"]["status"] == "needs_clarification"
    assert "ends_at" in rejected["work_proposal"]["message"]
    end = (NOW + timedelta(minutes=30)).isoformat()
    message = "Keep F-1 current until " + end + "."
    corrected = MessageInterpretation(
        work_outcome="Keep the current case verified",
        work_passage=message,
        work_kind="maintain_outcome",
        work_values={"case": "F-1", "count": 2, "ends_at": end},
    )
    deferred = "Can you keep F-1 current when the reviewer approves, until " + end + "."
    blocked = product.apply(
        *values(
            deferred,
            corrected.model_copy(update={"work_passage": deferred}),
            command="ask-deferred-end",
        )
    )
    assert "work" not in blocked
    assert "start condition" in blocked["work_proposal"]["message"]
    args = values(message, corrected, command="ask-bounded-end")
    accepted = product.apply(*args)
    saved = work.read(P, "ask-bounded-end")
    assert saved.request.maintenance.format_version == 2
    assert (
        saved.request.maintenance.ends_at == NOW + timedelta(minutes=30) == saved.request.deadline
    )
    assert saved.request.max_model_calls == 8 and saved.request.resource_ids == frozenset({"F-1"})
    assert product.apply(*args) == accepted
    with pytest.raises(WorkConflict):
        work.prepare_intent(
            P,
            "ask-bounded-end",
            message,
            corrected.work_outcome,
            "maintain_outcome",
            values={**corrected.work_values, "count": 3},
        )
    assert not model.contexts and not state["calls"]


def test_build_tool_values_share_native_builder_and_cannot_override_host_authority(
    admission_database,
):
    work, _, state, model, _ = installed(admission_database)
    work.prepare_intent_command = lambda p, command: command.model_copy(update={"selection": CAP})
    product = conversation(work)
    message = "Build the helper for F-1."
    hostile = MessageInterpretation(
        work_outcome="Prepare the helper",
        work_passage=message,
        work_kind="build_tool",
        work_values={"case": "F-1", "count": 2, "max_model_calls": 999},
    )
    rejected = product.apply(*values(message, hostile, command="build-bad-values"))
    assert rejected["work_proposal"]["status"] == "needs_clarification"
    current = hostile.model_copy(update={"work_values": {"case": "F-1", "count": 2}})
    accepted = product.apply(*values(message, current, command="build-corrected-values"))
    assert accepted["work"]["request"]["max_model_calls"] == 8
    assert not model.contexts and not state["calls"]
