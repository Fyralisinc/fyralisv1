"""Provider-free reference transport checks; no assimilation workflow or model calls."""

import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.foundation import HandleKind, RunHandle
from fyralis.objects import ResolutionKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, ContextObject, ContextReference, ContextTrigger
from fyralis.semantic_loop import RunCapability, RunMode, SemanticToolName, SemanticTurnRequest
from fyralis.semantic_loop.types import merge_context_evidence
from tests.support.providers_codex_cli import _request


def question_request(kind):
    base = _request()
    alice = RunHandle(kind=HandleKind.OBJECT, token="alice")
    bob = RunHandle(kind=HandleKind.OBJECT, token="bob")
    handles = () if kind == "unresolved" else (alice,) if kind == "attributed" else (alice, bob)
    reference = ContextReference(
        text="They", start=0, end=4, resolution_kind=ResolutionKind(kind), object_handles=handles
    )
    evidence = base.context.visible_evidence[0].model_copy(
        update={
            "content": "They deployed.",
            "references": (reference,),
            "bound_object_handles": handles if kind == "resolved" else (),
        }
    )
    context = base.context.model_copy(
        update={
            "mode": BootstrapMode.ANSWER,
            "trigger": ContextTrigger(mode=BootstrapMode.ANSWER, question="Who deployed?"),
            "resolved_objects": tuple(
                ContextObject(handle=h, kind="person", canonical_name=h.token) for h in handles
            ),
            "visible_evidence": (evidence,),
        }
    )
    return SemanticTurnRequest.model_validate(
        base.model_copy(
            update={
                "mode": RunMode.QUESTION,
                "context": context,
                "capabilities": frozenset({RunCapability.ANSWER}),
                "allowed_tools": (SemanticToolName.ABSTAIN,),
                "object_dossiers": (),
                "remaining_search_rounds": 0,
            }
        ).model_dump()
    )


@pytest.mark.parametrize("kind", ["resolved", "ambiguous", "attributed", "unresolved"])
def test_question_physical_prompt_preserves_reference_and_catalog(kind):
    captured = []

    def runner(command, prompt, workspace, timeout):
        captured.append(prompt)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"calls":[{"tool":"abstain","reason":"Insufficient context."}]}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    request = question_request(kind)
    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    payload = provider.render_payload(request)
    row = payload["record_catalog"]["evidence"][0]
    expected_reference: dict[str, object] = {
        "text": "They",
        "start": 0,
        "end": 4,
        "resolution_kind": kind,
    }
    object_handles = [
        h.token for h in request.context.visible_evidence[0].references[0].object_handles
    ]
    if object_handles:
        expected_reference["object_handles"] = object_handles
    assert row["references"] == [expected_reference]
    assert {o["handle"] for o in payload["record_catalog"]["objects"]} == {
        h.token for h in request.context.visible_evidence[0].references[0].object_handles
    }
    assert row.get("bound_object_handles", []) == (["alice", "bob"] if kind == "resolved" else [])
    provider.deliberate(request)
    assert captured == [provider.render_prompt(request)]
    assert "ambiguous members are alternatives" in captured[0]
    assert "not the group or sole actor/owner" in captured[0]


def test_reconciliation_render_only_preserves_reference():
    from tests.support.providers_belief_reconciliation import ALICE
    from tests.support.providers_belief_reconciliation import _request as reconciliation_request

    request = reconciliation_request()
    evidence = request.evidence[0].model_copy(
        update={
            "references": (
                ContextReference(
                    text="Alice",
                    start=0,
                    end=5,
                    resolution_kind=ResolutionKind.ATTRIBUTED,
                    object_handles=(ALICE,),
                ),
            )
        }
    )
    request = type(request).model_validate(
        request.model_copy(update={"evidence": (evidence,)}).model_dump()
    )
    provider = CodexCliProvider(CodexCliConfig())
    payload = provider.render_belief_reconciliation_payload(request)
    assert payload["evidence"][0]["references"][0]["resolution_kind"] == "attributed"
    assert "not the group or sole actor/owner" in provider.render_belief_reconciliation_prompt(
        request
    )


def test_reference_closure_shape_and_monotonic_merge():
    request = question_request("ambiguous")
    packet = request.context
    with pytest.raises(ValidationError, match="Object"):
        type(packet).model_validate(packet.model_copy(update={"resolved_objects": ()}).model_dump())
    evidence = packet.visible_evidence[0]
    old = evidence.model_copy(update={"references": ()})
    assert merge_context_evidence(old, evidence) == evidence
    assert merge_context_evidence(evidence, old) == evidence
    other = evidence.model_copy(
        update={
            "references": (
                ContextReference(
                    text="They", start=0, end=4, resolution_kind=ResolutionKind.UNRESOLVED
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="conflicting reference"):
        merge_context_evidence(evidence, other)
    with pytest.raises(ValidationError):
        ContextReference(
            text="They", start=0, end=4, resolution_kind=ResolutionKind.AMBIGUOUS, object_handles=()
        )
    with pytest.raises(ValidationError):
        type(evidence).model_validate(
            evidence.model_copy(update={"content": "Them deployed."}).model_dump()
        )
