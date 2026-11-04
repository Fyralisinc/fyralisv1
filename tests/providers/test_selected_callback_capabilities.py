"""Selected provider paths keep callbacks and truthfully issue native capabilities."""

import asyncio
import itertools
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.providers import BudgetedModelAdapter, CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    NoChangeCall,
    ReconciliationSemanticModel,
    SemanticModelPreflightError,
    SemanticPhase,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.api import supports_model_callback
from fyralis.semantic_loop.runtime import SemanticLoop
from tests.support.native_mcp import client
from tests.support.providers_codex_cli import _request
from tests.support.providers_native_belief_search import native_turn

CAPABILITIES = ("investigation_lookup", "goal_lookup", "proposal_validation")
CALLBACKS = ("lookup_investigations", "lookup_goals", "validate_proposal")
MEANING = "The source-supported activity remains; compatibility and capacity remain unknown."


class Delegate:
    def __init__(self, flags):
        for name, enabled in zip(CAPABILITIES, flags, strict=True):
            setattr(self, "supports_" + name, enabled)
        self.received = []

    def supports_inline_search(self, request):
        return True

    def deliberate(self, request):
        raise AssertionError("Inline branch should retain its callbacks")

    def _receive(self, kwargs):
        expected = {
            name
            for name, capability in zip(CALLBACKS, CAPABILITIES, strict=True)
            if getattr(self, "supports_" + capability)
        }
        assert set(kwargs) == expected
        self.received.append(kwargs)
        for name, callback in kwargs.items():
            value = SemanticTurnResponse(calls=(NoChangeCall(reason=MEANING),))
            result = callback(value if name == "validate_proposal" else {"question": MEANING})
            assert result == (() if name == "validate_proposal" else {"meaning": MEANING})

    def deliberate_with_search(self, request, execute_search, current_turn, **kwargs):
        self._receive(kwargs)
        return SemanticTurnResponse(calls=(NoChangeCall(reason=MEANING),))

    def reconcile_beliefs_with_search(self, request, execute_search, current_turn, **kwargs):
        self._receive(kwargs)
        return BeliefReconciliationOutput(
            no_change_evidence_handles=(request.context.trigger.evidence_handle,)
        )


@pytest.mark.parametrize("flags", tuple(itertools.product((False, True), repeat=3)))
@pytest.mark.parametrize("opposite", [False, True])
@pytest.mark.parametrize("reconciliation", [False, True])
def test_selected_delegate_capabilities_and_callbacks_survive_both_adapter_layers(
    flags, opposite, reconciliation
):
    selected = Delegate(flags)
    other = Delegate(tuple(not x for x in flags) if opposite else flags)
    reconciler, fallback = (selected, other) if reconciliation else (other, selected)
    request = native_turn() if reconciliation else _request()
    model = ReconciliationSemanticModel(reconciler, fallback)
    budget = BudgetedModelAdapter(model, physical_call_limit=1)
    callbacks = {
        "lookup_investigations": lambda _: {"meaning": MEANING},
        "lookup_goals": lambda _: {"meaning": MEANING},
        "validate_proposal": lambda _: (),
    }
    for capability, expected in zip(CAPABILITIES, flags, strict=True):
        assert supports_model_callback(model, request, capability) is expected
        assert supports_model_callback(budget, request, capability) is expected
    result = budget.deliberate_with_search(request, lambda _: None, lambda: request, **callbacks)
    assert len(selected.received) == 1 and not other.received
    if not reconciliation:
        assert result.calls[0].reason == MEANING
    assert budget.remaining_calls == 0


def test_actual_codex_fallback_lookup_corrects_in_one_native_transport_without_false_validation():
    request = native_turn().model_copy(update={"phase": SemanticPhase.SEMANTIC_REPAIR})
    queries, invocations = [], []

    def lookup(query):
        queries.append(query)
        return {
            "items": [{"investigation_id": "existing-question", "question": MEANING}],
            "reference_authority": "reuse_only",
        }

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        invocations.append(prompt)

        async def drive():
            async with client(command, environment) as sdk:
                names = {tool.name for tool in (await sdk.list_tools()).tools}
                assert "lookup_investigations" in names
                assert "stage_state_changes" not in names
                bad = await sdk.call_tool("lookup_investigations", {"query": []})
                assert bad.is_error and not queries
                corrected = await sdk.call_tool(
                    "lookup_investigations", {"query": {"question": MEANING}}
                )
                assert not corrected.is_error
                assert corrected.structured_content["items"][0]["question"] == MEANING

        asyncio.run(drive())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"calls": [{"tool": "no_change", "reason": MEANING}]})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    fallback = CodexCliProvider(CodexCliConfig(), runner=runner, tool_runner=runner)
    with pytest.raises(
        SemanticModelPreflightError, match="generic_proposal_validation_unsupported"
    ):
        fallback.deliberate_with_search(
            request, lambda _: None, lambda: request, validate_proposal=lambda _: ()
        )
    assert not invocations
    adapter = ReconciliationSemanticModel(CodexCliProvider(CodexCliConfig()), fallback)
    assert supports_model_callback(adapter, request, "investigation_lookup")
    assert not supports_model_callback(adapter, request, "proposal_validation")
    assert supports_model_callback(adapter, native_turn(), "proposal_validation")
    assert fallback.supports_proposal_validation  # distinct native reconciliation still stages
    conversation = SimpleNamespace(
        turn=SimpleNamespace(
            request=request,
            execute_search=lambda _: None,
            current_turn=lambda: request,
            lookup_investigations=lookup,
            lookup_goals=None,
            validate_proposal=lambda _: pytest.fail(
                "Generic Codex must not promise unused validation"
            ),
        ),
        outcome=None,
    )

    def accept(response):
        conversation.outcome, conversation.turn = response, None

    def fail(error):
        raise error

    conversation.accept, conversation.fail = accept, fail
    runtime = object.__new__(SemanticLoop)
    runtime._model = BudgetedModelAdapter(adapter, physical_call_limit=1)
    result = runtime.finish_conversation(conversation)
    assert result.calls[0].reason == MEANING and len(invocations) == len(queries) == 1
