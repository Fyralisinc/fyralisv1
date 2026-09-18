"""Existing human API Evidence remains immutable and usable by native State review."""

import pytest

from fyralis.app.goal_declarations import ReviseGoalRequest
from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import GroundingAdmissionError, IssuedEvidence, StateEntryEpistemicForm
from fyralis.semantic_loop.admission import _admit_state_epistemic_form
from fyralis.semantic_loop.belief_reconciliation import reconciliation_request
from tests.goals.test_goal_clarifications import clarifications  # noqa: F401
from tests.goals.test_goal_declarations import declarations  # noqa: F401
from tests.support.providers_native_belief_search import native_turn


def assert_native_projection(app, reader, evidence_id, expected):
    original = app.evidence.get(reader.tenant_id, evidence_id, reader)
    assert "native_signal_type" not in dict(original.candidate.attributes)
    context = app.retrieval.bootstrap(
        reader.tenant_id,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("human-native-projection"),
            trigger_evidence_id=evidence_id,
        ),
    )
    hydrated = app.retrieval.hydrate_evidence(
        reader.tenant_id, reader, context.snapshot, (evidence_id,)
    )
    item = hydrated.evidence[0]
    assert item.signal_type == expected
    assert (
        next(e for e in context.visible_evidence if e.handle == item.handle).signal_type == expected
    )
    # Hydration issues the exact source packet; unrelated bootstrap fixtures need not be native.
    context = context.model_copy(
        update={
            "visible_evidence": hydrated.evidence,
            "resolved_objects": hydrated.objects,
            "source_context": hydrated.sources,
        }
    )
    turn = native_turn().model_copy(
        update={
            "context": context,
            "object_state_target_handles": (),
            "object_local_states": (),
            "model_evidence_handles": tuple(e.handle for e in context.visible_evidence),
        }
    )
    packet = reconciliation_request(turn, identity_pending=True)
    assert next(e for e in packet.evidence if e.handle == item.handle).signal_type == expected
    assert packet.signal_type_catalog_version == "signal-types-v10"
    basis = (IssuedEvidence(handle=item.handle, evidence_id=evidence_id),)
    assert (
        _admit_state_epistemic_form(
            lambda _: original,
            StateEntryEpistemicForm.ATTRIBUTED_REPORT,
            basis,
            "Human reports intent.",
        )
        == "Attributed report: Human reports intent."
    )
    with pytest.raises(GroundingAdmissionError, match="object_state_epistemic_overclaim"):
        _admit_state_epistemic_form(
            lambda _: original, StateEntryEpistemicForm.GOVERNING_FACT, basis, "Outcome achieved."
        )
    assert app.evidence.get(reader.tenant_id, evidence_id, reader) == original


@pytest.mark.parametrize("revise", [False, True])
def test_existing_declaration_format_native_projection_and_replay(declarations, revise):  # noqa: F811
    service, request, app, _tenant, reader, *_ = declarations
    receipt = service.create(reader, request)
    method = service.create
    if revise:
        request = ReviseGoalRequest(
            command_id="native-revision",
            goal_id=receipt.goal.goal_id,
            expected_version_id=receipt.goal.version_id,
            desired_state="Launch Atlas by October 15.",
        )
        method = service.revise
        receipt = method(reader, request)
    assert_native_projection(
        app, reader, receipt.evidence_id, "human_goal_declaration.event.content"
    )
    replay = method(reader, request)
    assert replay.replayed and replay.evidence_id == receipt.evidence_id
    assert replay.goal == receipt.goal


def test_existing_clarification_format_native_projection_and_replay(clarifications):  # noqa: F811
    app, provider, reader, _goal, _assessment, service, request = clarifications()
    count = provider.calls
    receipt = service.submit(reader, request)
    assert_native_projection(
        app, reader, receipt.evidence_id, "human_goal_clarification.event.content"
    )
    replay = service.submit(reader, request)
    assert replay.replayed and replay.evidence_id == receipt.evidence_id
    assert provider.calls == count
