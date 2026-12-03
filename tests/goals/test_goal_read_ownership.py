"""Production Goal ports keep stable metadata separate from whole-turn refresh."""

from types import SimpleNamespace
from unittest.mock import Mock

from fyralis.app.goal_reasoning import GoalReasoningSession
from fyralis.foundation import EvidenceId, ObjectId
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import SemanticConversationTurn
from tests.providers.test_goal_gap_answer import request


def test_actual_reference_and_selective_authorization_ports_do_not_refresh_the_turn():
    from fyralis.foundation import HandleKind

    initial = request()
    answering = SimpleNamespace(
        reauthorize_original=Mock(return_value=EvidenceId("source")),
        reauthorize_objects=Mock(return_value={"object": ObjectId("canonical")}),
    )
    session = GoalReasoningSession.__new__(GoalReasoningSession)
    session._answering = answering
    session.principal = SimpleNamespace(tenant_id=initial.context.tenant_id)
    refresh = Mock(side_effect=AssertionError("Stable metadata must not refresh a whole turn"))
    for scope in ("assessment", "next"):
        turn = initial.model_copy(
            update={
                "context": initial.context.model_copy(
                    update={
                        "snapshot": initial.context.snapshot.model_copy(update={"scope_id": scope}),
                    }
                )
            }
        )
        session.turn = SemanticConversationTurn(turn, None, refresh)
        for index in range(86):
            identifier = ObjectId("known-" + str(index))
            assert session.object_reference(identifier) == make_run_handle(
                initial.context.tenant_id,
                turn.context.snapshot,
                HandleKind.OBJECT,
                identifier,
            )
        source = turn.context.visible_evidence[0]
        objects = turn.context.resolved_objects
        assert session.authorize_original(source) == "source"
        assert session.authorize_objects(objects) == {"object": "canonical"}
        answering.reauthorize_original.assert_called_with(session.principal, turn.context, source)
        answering.reauthorize_objects.assert_called_with(session.principal, turn.context, objects)
    assert refresh.call_count == 0
    assert answering.reauthorize_original.call_count == 2
    assert answering.reauthorize_objects.call_count == 2
