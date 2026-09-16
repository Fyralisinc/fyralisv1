import pytest

from fyralis.evidence import SignalTypeCatalogError, signal_type_definitions
from fyralis.foundation import HandleKind, RunHandle
from fyralis.retrieval import BootstrapMode, ContextTrigger
from fyralis.semantic_loop import (
    AbstainCall,
    AnswerCall,
    NoChangeCall,
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    RunCapability,
    RunMode,
    SemanticPhase,
    SemanticSignalType,
    SemanticToolName,
    SemanticTurnRequest,
    UpdateObjectStateCall,
)
from fyralis_evaluation.companyyear import ProviderFreeCorpusModel
from tests.support.providers_codex_cli import _request


def _state_request(
    signal_type: str | None,
    *,
    kind: str,
    existing: bool = False,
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
    turn = base.model_copy(
        update={
            "capabilities": frozenset({RunCapability.OBJECT_STATE}),
            "allowed_tools": (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.NO_CHANGE),
            "remaining_search_rounds": 0,
            "object_state_target_handles": (object_handle,),
            "object_local_states": (
                (ObjectLocalStateContext(object_handle=object_handle, entries=(entry,)),)
                if existing
                else ()
            ),
            "required_state_review_entry_handles": (entry.entry,) if existing else (),
            "signal_type_catalog_version": "signal-types-v3" if definitions else None,
            "signal_types": tuple(
                SemanticSignalType(
                    signal_type=item.signal_type,
                    description=item.description,
                    epistemic_ceiling=item.epistemic_ceiling.value,
                )
                for item in definitions
            ),
            "context": base.context.model_copy(
                update={
                    "resolved_objects": (
                        base.context.resolved_objects[0].model_copy(
                            update={"canonical_name": name}
                        ),
                    ),
                    "visible_evidence": (
                        base.context.visible_evidence[0].model_copy(
                            update={
                                "content": content,
                                "signal_type": signal_type,
                                "source_created_at": base.context.snapshot.frozen_at,
                            }
                        ),
                    ),
                }
            ),
        }
    )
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
@pytest.mark.parametrize(
    "signal_type",
    (
        None,
        "unknown.projection",
        "issue_tracker.issue.fields.description",
        "team_chat.events_api.message.event.text",
    ),
)
def test_provider_free_control_does_not_invent_origin_for_routine_reports(
    kind: str,
    signal_type: str | None,
) -> None:
    request = _state_request(signal_type, kind=kind)
    response = ProviderFreeCorpusModel(search_before_finalization=False).deliberate(request)
    assert len(response.calls) == 1
    assert isinstance(response.calls[0], NoChangeCall)


@pytest.mark.parametrize("kind", ("status", "cause"))
@pytest.mark.parametrize(
    "signal_type",
    (
        None,
        "unknown.projection",
        "issue_tracker.issue.fields.description",
        "team_chat.events_api.message.event.text",
    ),
)
def test_provider_free_control_leaves_existing_revisions_ungated_by_add_origin(
    kind: str,
    signal_type: str | None,
) -> None:
    request = _state_request(signal_type, kind=kind, existing=True)
    response = ProviderFreeCorpusModel(search_before_finalization=False).deliberate(request)
    assert len(response.calls) == 1
    call = response.calls[0]
    assert isinstance(call, UpdateObjectStateCall)
    assert call.add == ()
    assert len(call.revise) == 1
    assert call.revise[0].entry == request.object_local_states[0].entries[0].entry


def test_provider_free_exact_evidence_question_does_not_confuse_date_with_metric() -> None:
    base = _request()
    correct_handle = base.context.visible_evidence[0].handle
    wrong_handle = RunHandle(kind=HandleKind.EVIDENCE, token="date-collision")
    question = (
        'Which visible Evidence contains "Project 0BE61D is needs follow-up" and '
        '"Operational metric 14"?'
    )
    correct = base.context.visible_evidence[0].model_copy(
        update={
            "content": (
                "[Architecture decisions] Note on 2022-01-29: Project 0BE61D is "
                "needs follow-up. Operational metric 14."
            ),
            "source_locator": "synthetic://provider/correct",
        }
    )
    wrong = correct.model_copy(
        update={
            "handle": wrong_handle,
            "content": (
                "[Runbooks] Note on 2022-01-14: Project 0BE61D is needs follow-up. "
                "Operational metric 471."
            ),
            "source_locator": "synthetic://provider/wrong",
        }
    )
    state_entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="current-status"),
        dimension="execution status",
        statement="Project 0BE61D currently needs follow-up.",
        supporting_evidence_handles=(correct_handle,),
    )
    turn = base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "phase": SemanticPhase.FINALIZATION,
            "capabilities": frozenset({RunCapability.ANSWER}),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.ABSTAIN),
            "remaining_search_rounds": 0,
            "context": base.context.model_copy(
                update={
                    "mode": BootstrapMode.ANSWER,
                    "trigger": ContextTrigger(mode=BootstrapMode.ANSWER, question=question),
                    "visible_evidence": (wrong, correct),
                }
            ),
            "model_evidence_handles": (wrong_handle, correct_handle),
            "object_dossiers": (),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=(state_entry,),
                ),
            ),
        }
    )
    request = SemanticTurnRequest.model_validate(turn.model_dump())

    response = ProviderFreeCorpusModel(search_before_finalization=False).deliberate(request)

    assert len(response.calls) == 1
    call = response.calls[0]
    assert isinstance(call, AnswerCall)
    assert call.segments[0].citation_handles == (correct_handle,)
    assert "Operational metric 14" in call.segments[0].text

    no_exact_match = SemanticTurnRequest.model_validate(
        request.model_copy(
            update={
                "context": request.context.model_copy(update={"visible_evidence": (wrong,)}),
                "model_evidence_handles": (wrong_handle,),
                "object_local_states": (),
            }
        ).model_dump()
    )
    no_match_response = ProviderFreeCorpusModel(search_before_finalization=False).deliberate(
        no_exact_match
    )
    assert len(no_match_response.calls) == 1
    assert isinstance(no_match_response.calls[0], AbstainCall)
