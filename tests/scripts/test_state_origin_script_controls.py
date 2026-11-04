from types import SimpleNamespace
from typing import Any, cast

import pytest
from pytest import MonkeyPatch

from fyralis.evidence import signal_type_definitions
from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import (
    NoChangeCall,
    ObjectLocalStateEntryHandle,
    SemanticSignalType,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)
from scripts import run_automatic_scientific_learning_live_canary as automatic
from scripts import run_chronological_automatic_learning_live_canary as chronological
from scripts import run_full_system_e2e_100 as full

PROJECT = RunHandle(kind=HandleKind.OBJECT, token="project")
VENDOR = RunHandle(kind=HandleKind.OBJECT, token="vendor")
EVIDENCE = RunHandle(kind=HandleKind.EVIDENCE, token="event")
ENTRY = ObjectLocalStateEntryHandle(token="existing")
RELATIONSHIP = (
    "Authoritative document: Project ABC123 is the coordination boundary. "
    "Vendor DEF456 owns one external dependency for Project ABC123. "
    "The primary dependency is Vendor DEF456."
)
EPISODE = (
    "An authoritative release-operations record says Project ABC123 completed standard "
    "release-readiness review and received approval immediately."
)
STATUS = (
    "An authoritative release-operations update records the standard release-readiness review. "
    "Current release-readiness status for Project ABC123: awaiting approval."
)


def _request(content: str, signal_type: str, *, existing: bool = False) -> SemanticTurnRequest:
    # Only the deterministic controls' read fields are needed; no runtime, DB or corpus is built.
    definitions = (
        () if signal_type == "unknown.record.body" else signal_type_definitions((signal_type,))
    )
    states = (
        (
            SimpleNamespace(
                object_handle=PROJECT,
                entries=(SimpleNamespace(entry=ENTRY, dimension=chronological.STATUS_DIMENSION),),
            ),
        )
        if existing
        else ()
    )
    return cast(
        SemanticTurnRequest,
        SimpleNamespace(
            mode=SimpleNamespace(value="assimilation"),
            phase=SimpleNamespace(value="initial"),
            search_results=(),
            remaining_search_rounds=0,
            required_state_review_entry_handles=(),
            object_local_states=states,
            signal_types=tuple(
                SemanticSignalType(
                    signal_type=item.signal_type,
                    description=item.description,
                    epistemic_ceiling=item.epistemic_ceiling.value,
                )
                for item in definitions
            ),
            context=SimpleNamespace(
                trigger=SimpleNamespace(evidence_handles=(EVIDENCE,)),
                visible_evidence=(
                    SimpleNamespace(
                        handle=EVIDENCE,
                        content=content,
                        signal_type=signal_type,
                        bound_object_handles=(PROJECT, VENDOR),
                    ),
                ),
                resolved_objects=(
                    SimpleNamespace(handle=PROJECT, canonical_name="Project ABC123"),
                    SimpleNamespace(handle=VENDOR, canonical_name="Vendor DEF456"),
                ),
            ),
        ),
    )


def _model(model_type: type[Any], monkeypatch: MonkeyPatch) -> Any:
    model = model_type()
    monkeypatch.setattr(
        model._read_model,
        "deliberate",
        lambda request: SemanticTurnResponse(calls=(NoChangeCall(reason="Evidence only."),)),
    )
    return model


@pytest.mark.parametrize(
    "signal_type", ("issue_tracker.issue.fields.description", "unknown.record.body")
)
@pytest.mark.parametrize(
    "model_type, content",
    (
        (full._ProviderFreeSemanticModel, RELATIONSHIP),
        (automatic._ProviderFreeSemanticModel, EPISODE),
        (chronological._ProviderFreeSemanticModel, STATUS),
    ),
)
def test_authoritative_prose_does_not_grant_origin_permission(
    model_type: type[Any],
    content: str,
    signal_type: str,
    monkeypatch: MonkeyPatch,
) -> None:
    response = _model(model_type, monkeypatch).deliberate(_request(content, signal_type))

    assert len(response.calls) == 1
    assert isinstance(response.calls[0], NoChangeCall)


def test_relational_description_does_not_become_an_assignment(
    monkeypatch: MonkeyPatch,
) -> None:
    response = _model(full._ProviderFreeSemanticModel, monkeypatch).deliberate(
        _request(RELATIONSHIP, "wiki.page_with_block_children.children")
    )

    assert len(response.calls) == 1
    assert isinstance(response.calls[0], NoChangeCall)


def test_relational_control_preserves_an_explicitly_approved_assignment(
    monkeypatch: MonkeyPatch,
) -> None:
    approved = RELATIONSHIP.replace("Authoritative document: ", "Approved dependency assignment: ")
    response = _model(full._ProviderFreeSemanticModel, monkeypatch).deliberate(
        _request(approved, "wiki.page_with_block_children.children")
    )

    assert len(response.calls) == 2
    for call in response.calls:
        assert isinstance(call, UpdateObjectStateCall)
        assert len(call.add) == 1
        addition = call.add[0]

        assert addition.epistemic_form == StateEntryEpistemicForm.ATTRIBUTED_REPORT
        assert addition.statement.startswith("The cited document records ")
        assert addition.basis_evidence_handles == (EVIDENCE,)


@pytest.mark.parametrize(
    "model_type, content",
    (
        (automatic._ProviderFreeSemanticModel, EPISODE),
        (chronological._ProviderFreeSemanticModel, STATUS),
    ),
)
def test_episode_controls_accept_native_fact_projection(
    model_type: type[Any],
    content: str,
    monkeypatch: MonkeyPatch,
) -> None:
    response = _model(model_type, monkeypatch).deliberate(
        _request(content, "monitoring.event.text")
    )

    assert len(response.calls) == 1
    call = response.calls[0]
    assert isinstance(call, UpdateObjectStateCall)
    assert call.object == PROJECT
    assert len(call.add) == 1

    assert call.add[0].basis_evidence_handles == (EVIDENCE,)


def test_chronological_existing_revision_does_not_require_add_permission(
    monkeypatch: MonkeyPatch,
) -> None:
    response = _model(chronological._ProviderFreeSemanticModel, monkeypatch).deliberate(
        _request(STATUS, "issue_tracker.issue.fields.description", existing=True)
    )

    assert len(response.calls) == 1
    call = response.calls[0]
    assert isinstance(call, UpdateObjectStateCall)
    assert call.add == ()
    assert len(call.revise) == 1
    assert call.revise[0].entry == ENTRY
    assert call.revise[0].statement == STATUS
    assert call.revise[0].basis_evidence_handles == (EVIDENCE,)
