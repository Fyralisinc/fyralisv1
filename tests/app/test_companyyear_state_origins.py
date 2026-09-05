import pytest

from fyralis.app.companyyear import ProviderFreeCorpusModel
from fyralis.evidence import SignalTypeCatalogError, signal_type_definitions
from fyralis.semantic_loop import (
    NoChangeCall,
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    RunCapability,
    SemanticSignalType,
    SemanticToolName,
    SemanticTurnRequest,
    UpdateObjectStateCall,
)
from tests.providers.test_codex_cli import _request


def _state_request(
    signal_type: str | None, *, kind: str, existing: bool = False,
) -> SemanticTurnRequest:
    # Reuse a provider-free typed request fixture; no provider or database is invoked.
    base = _request()
    object_handle = base.context.resolved_objects[0].handle
    if kind == "status":
        name = "Project ABC123"
        content = f"{name} is blocked."
        dimension = "execution status"
    else:
        name = "Product ABC123"
        content = f"{name} disruption was initially attributed to network saturation."
        dimension = "availability incident cause attribution"
    try:
        definitions = () if signal_type is None else signal_type_definitions((signal_type,))
    except SignalTypeCatalogError:
        definitions = ()
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="existing-answer"),
        dimension=dimension,
        statement=f"{name} has an earlier current answer.",
    )
    turn = base.model_copy(update={
        "capabilities": frozenset({RunCapability.OBJECT_STATE}),
        "allowed_tools": (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.NO_CHANGE),
        "remaining_search_rounds": 0,
        "object_state_target_handles": (object_handle,),
        "object_local_states": (
            (ObjectLocalStateContext(object_handle=object_handle, entries=(entry,)),)
            if existing else ()
        ),
        "required_state_review_entry_handles": (entry.entry,) if existing else (),
        "signal_type_catalog_version": "signal-types-v3" if definitions else None,
        "signal_types": tuple(
            SemanticSignalType(
                signal_type=item.signal_type,
                description=item.description,
                epistemic_ceiling=item.epistemic_ceiling.value,

            ) for item in definitions
        ),
        "context": base.context.model_copy(update={
            "resolved_objects": (
                base.context.resolved_objects[0].model_copy(update={"canonical_name": name}),
            ),
            "visible_evidence": (
                base.context.visible_evidence[0].model_copy(update={
                    "content": content,
                    "signal_type": signal_type,
                    "source_created_at": base.context.snapshot.frozen_at,
                }),
            ),
        }),
    })
    return SemanticTurnRequest.model_validate(turn.model_dump())


@pytest.mark.parametrize("kind", ("status", "cause"))
def test_provider_free_control_declares_native_origin_for_governed_fixture(kind: str) -> None:
    request = _state_request("architecture_decisions.adr.decision", kind=kind)
    response = ProviderFreeCorpusModel(search_before_finalization=False).deliberate(request)
    assert len(response.calls) == 1
    call = response.calls[0]
    assert isinstance(call, UpdateObjectStateCall)

    assert call.add[0].basis_evidence_handles == request.context.trigger.evidence_handles


@pytest.mark.parametrize("kind", ("status", "cause"))
@pytest.mark.parametrize("signal_type", (
    None,
    "unknown.projection",
    "issue_tracker.issue.fields.description",
    "team_chat.events_api.message.event.text",
))
def test_provider_free_control_does_not_invent_origin_for_routine_reports(
    kind: str, signal_type: str | None,
) -> None:
    request = _state_request(signal_type, kind=kind)
    response = ProviderFreeCorpusModel(search_before_finalization=False).deliberate(request)
    assert len(response.calls) == 1
    assert isinstance(response.calls[0], NoChangeCall)


@pytest.mark.parametrize("kind", ("status", "cause"))
@pytest.mark.parametrize("signal_type", (
    None,
    "unknown.projection",
    "issue_tracker.issue.fields.description",
    "team_chat.events_api.message.event.text",
))
def test_provider_free_control_leaves_existing_revisions_ungated_by_add_origin(
    kind: str, signal_type: str | None,
) -> None:
    request = _state_request(signal_type, kind=kind, existing=True)
    response = ProviderFreeCorpusModel(search_before_finalization=False).deliberate(request)
    assert len(response.calls) == 1
    call = response.calls[0]
    assert isinstance(call, UpdateObjectStateCall)
    assert call.add == ()
    assert len(call.revise) == 1
    assert call.revise[0].entry == request.object_local_states[0].entries[0].entry
