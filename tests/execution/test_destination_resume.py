"""Explicit destination correction cannot replay an unresolved or dispatched effect."""

import pytest

from fyralis.execution import WorkRunner
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import ToolFeedback, ToolResult
from tests.execution.test_runner import Script, frame
from tests.tools.test_dispatch import NOW, REF, P, request, setup


@pytest.mark.parametrize(
    "status,saved,reserved,invalidates",
    [
        ("rejected", False, False, True),
        ("rejected", True, False, False),
        ("uncertain", False, False, False),
        ("rejected", False, True, False),
    ],
)
def test_resume_only_invalidates_a_known_predispatch_destination_denial(
    monkeypatch,
    status,
    saved,
    reserved,
    invalidates,
):
    dispatcher, _, _ = setup()
    monkeypatch.setattr(dispatcher, "has_saved_action", lambda p, c: saved)
    result = ToolResult(
        command_id="denied",
        tool=REF,
        status=status,
        observed_at=NOW,
        access=AccessLabel(tenant_id=P.tenant_id),
        feedback=ToolFeedback(code="destination_denied", message="Review the destination."),
    )
    original = frame().model_copy(
        update={
            "status": "needs_attention",
            "tool_calls": 1,
            "results": (result,),
            "pending": request(command="reserved") if reserved else None,
            "phase": "tool_reserved" if reserved else "idle",
        }
    )
    runner = WorkRunner(dispatcher, Script([]), clock=FrozenClock(NOW))
    recovered = runner.resume_rejected_destination(P, original)
    assert recovered.results == original.results
    assert recovered.request == original.request
    assert recovered.tool_calls == 1 and recovered.model_calls == 0
    assert recovered.invalidated_commands == (("denied",) if invalidates else ())
