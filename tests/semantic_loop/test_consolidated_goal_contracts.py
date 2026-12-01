"""The original Work and manufacturing Goal stamps identify different frozen turns."""

from types import SimpleNamespace

import pytest

from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    PostgresRunJournal,
    SemanticLoop,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_assessment import GoalAssessmentContext, GoalAssessmentSource
from fyralis.semantic_loop.goal_next import GoalNextAnswer
from fyralis.semantic_loop.payload import turn_request_digest
from tests.semantic_loop.test_native_goal_state_selection import request_and_state


def _goal_case(version, pursuit=False):
    stage = "next" if "next" in version else "gap"
    request, state = request_and_state(stage, noise=3)
    assessment = None
    if pursuit:
        assessment = GoalAssessmentContext(
            pursuit_id="pursuit",
            goal_id="goal",
            goal_version="gv1",
            assessment_only=version == "goal-gap-v13",
            execution_check=version == "goal-gap-v15",
            sources=(GoalAssessmentSource(evidence_id="evidence-1", role="goal_intent"),),
        )
    return request.model_copy(
        update={
            "config": request.config.model_copy(
                update={"prompt_version": f"state-first:{version}"}
            ),
            "goal_assessment_context": assessment,
        }
    ), state


# Taken from the unmodified manufacturing and Work checkouts for this exact shared
# synthetic scene. Persisted attempt receipts compare this digest before continuation.
@pytest.mark.parametrize(
    ("version", "pursuit", "expected"),
    (
        ("goal-gap-v14", False, "a6b817b94d7254faa006e9095af015220fdf5143e8d137216f5e00a8aacabee8"),
        (
            "goal-next-v16",
            False,
            "341f8817bc154c06c85b8f0f132ce63ae31134f6042448e3cd915a591f7ef23f",
        ),
        ("goal-gap-v13", True, "1b74e14927e4fa7cce289b98e75342ae4212f287811cacd885ae89343af4a583"),
        ("goal-gap-v14", True, "f6e976a0d116bc1648900e82cce0a9ed444a802871ffaaf94eef9811345e96bd"),
        ("goal-gap-v15", True, "c0348b06acd019f64eee4c9ad5a1862e155f37dc1c764a4da1410f130a3f8a98"),
        (
            "goal-next-v19",
            False,
            "462ecd4e4990c92865b37d8d7bac57fd3047147b023c8ae9806c4f6977f53460",
        ),
    ),
)
def test_incoming_goal_turn_reconstructs_original_attempt(version, pursuit, expected):
    request, state = _goal_case(version, pursuit)
    turn = SemanticLoop(None, None, None, None, None, None)._turn_request(request, state)
    assert turn_request_digest(turn) == expected
    assert turn.prompt_version == request.config.prompt_version
    assert "prompt_version" not in turn.model_dump(mode="json")


@pytest.mark.parametrize(
    ("version", "marker"),
    (
        ("goal-gap-v16", "Host Goal grounding contract: goal-gap-v16."),
        ("goal-next-v20", "Host structured Goal grounding: v2 (goal-next-v20)."),
    ),
)
def test_new_goal_contract_bounds_state_and_delivers_grounding(version, marker):
    request, state = _goal_case(version, pursuit="gap" in version)
    turn = SemanticLoop(None, None, None, None, None, None)._turn_request(request, state)
    assert turn.instructions.startswith(marker + "\n")
    assert turn.max_input_characters == 100_000
    assert set(turn.question_state_entry_version_ids) == {
        "state-entry-version-00",
        "state-entry-version-01",
    }
    assert "SOURCE CLAIM PRECISION" in turn.instructions


def test_restart_corrects_frozen_work_next_then_replays_without_another_call(connection_factory):
    request, state = _goal_case("goal-next-v19")
    state.object_state_snapshot = None
    journal = PostgresRunJournal(connection_factory)
    turns = []

    def correct(turn):
        turns.append(turn)
        assert turn.phase.value == "protocol_correction"
        assert (
            turn_request_digest(turn)
            == "9ce8242e8bd65f725defb751a074831ec675ca75901b316c0051c1d2292f6565"
        )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(AnswerSegment(text="No further recommendation.", factual=False),),
                    coverage_statement="No additional Goal action was proposed.",
                    goal_next=GoalNextAnswer(status="no_next"),
                ),
            )
        )

    # The exposure port issues the empty scene. The attempt, correction and replay
    # use the production PostgreSQL journal and semantic conversation.
    loop = SemanticLoop(
        SimpleNamespace(deliberate=correct),
        None,
        SimpleNamespace(expose=lambda *_: state.exposure),
        None,
        None,
        journal,
    )
    journal.begin_or_load(request)
    with journal.claim(request) as lease:
        first = journal.begin_attempt(request, lease, loop._turn_request(request, state))
        assert (
            first.request_digest
            == "cc826b7ea8c207a1e545f2c2f93a2bf5242876d183f954717460e5326df5a134"
        )
        journal.fail_attempt(request, lease, first.attempt_number, "protocol_schema_invalid[shape]")

    result = loop.run(request)
    assert result.disposition.value == "answered", result
    assert result.answer.goal_next.status == "no_next"
    assert (result.semantic_calls, result.protocol_corrections, len(turns)) == (2, 1, 1)
    assert loop.run(request).replayed
    assert len(turns) == 1
