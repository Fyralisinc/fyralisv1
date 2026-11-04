"""Completed/partial original identities survive a later native question's absent view."""

from types import MethodType

import pytest

from fyralis.app.goal_reasoning import GoalReasoningSession
from fyralis.foundation import EvidenceId, HandleKind, PrincipalContext
from fyralis.retrieval import make_run_handle
from tests.providers.test_goal_reference_continuity import boundary, issued, read_all


@pytest.mark.parametrize("partial", [False, True])
def test_real_exact_acquisition_port_rebinds_prior_original_without_research(partial):
    body = "The original preserves its qualification. " * (600 if partial else 1)
    port, tools, after = boundary(body=body)
    old = issued(tools["read_goal_reasoning"]({"view": "restore"}))["handle"]
    first = tools["read_goal_source"]({"source": old, "offset": 0})
    if not partial:
        assert first["complete"]
    else:
        assert not first["complete"]
    canonical = EvidenceId("same-immutable-original")
    current = make_run_handle(
        after.context.tenant_id, after.context.snapshot, HandleKind.EVIDENCE, canonical
    )
    original = after.context.visible_evidence[0].model_copy(update={"handle": current})
    after = after.model_copy(
        update={
            "context": after.context.model_copy(update={"visible_evidence": (original,)}),
            "model_evidence_handles": (current,),
        }
    )
    port.identities[current.token] = canonical
    port.value = after.model_copy(
        update={
            "context": after.context.model_copy(update={"visible_evidence": ()}),
            "model_evidence_handles": (),
            "object_local_states": (),
        }
    )
    port.principal = PrincipalContext(
        tenant_id=after.context.tenant_id, principal_id="viewer", policy_version=1
    )
    port.turn.request = after
    port.turn.read_evidence = None
    acquisitions = []
    denied = [True]

    def exact(value):
        assert value == canonical
        if denied[0]:
            raise ValueError("Original permission was withdrawn")
        acquisitions.append(value)
        port.value = after

    port.turn.reacquire_evidence = exact
    port.acquire_original = MethodType(GoalReasoningSession.acquire_original, port)
    with pytest.raises(ValueError, match="issued original"):
        tools["read_goal_source"]({"source": "unissued-source"})
    with pytest.raises(ValueError, match="withdrawn"):
        tools["read_goal_source"]({"source": old})
    assert not acquisitions
    denied[0] = False
    offset = first["next_offset"] if partial else 0
    page = tools["read_goal_source"]({"source": old, "offset": offset})
    assert page["handle"] == current.token
    assert page["content"] == body[offset : offset + len(page["content"])]
    assert acquisitions == [canonical]
    assert page["context_update"]["evidence_reference_aliases"][old] == current.token
    if page["next_offset"] is not None:
        page = read_all(tools, page)
    assert page["complete"]
    assert port.authorizations[-1] == (current.token, True)


def test_changed_body_does_not_inherit_credit_then_explicit_current_read_completes():
    port, tools, after = boundary(mutation="body")
    old = issued(tools["read_goal_reasoning"]({}))["handle"]
    read_all(tools, issued(tools["read_goal_reasoning"]({})))
    canonical = EvidenceId("same-immutable-original")
    current = make_run_handle(
        after.context.tenant_id, after.context.snapshot, HandleKind.EVIDENCE, canonical
    )
    changed = after.context.visible_evidence[0].model_copy(update={"handle": current})
    after = after.model_copy(
        update={
            "context": after.context.model_copy(update={"visible_evidence": (changed,)}),
            "model_evidence_handles": (current,),
        }
    )
    port.identities[current.token] = canonical
    port.value = after.model_copy(
        update={
            "context": after.context.model_copy(update={"visible_evidence": ()}),
            "model_evidence_handles": (),
            "object_local_states": (),
        }
    )
    port.principal = PrincipalContext(
        tenant_id=after.context.tenant_id, principal_id="viewer", policy_version=1
    )
    port.turn.request, port.turn.read_evidence = after, None
    port.turn.reacquire_evidence = lambda value: setattr(port, "value", after)
    port.acquire_original = MethodType(GoalReasoningSession.acquire_original, port)
    with pytest.raises(ValueError, match="Prior original changed"):
        tools["read_goal_source"]({"source": old})
    packet = tools["read_goal_reasoning"]({"view": "restore"})
    card = issued(packet)
    assert card["read_through"] == 0 and not card["complete"]
    corrected = tools["read_goal_source"]({"source": current.token, "offset": 0})
    assert corrected["content"] == changed.content and corrected["complete"]
