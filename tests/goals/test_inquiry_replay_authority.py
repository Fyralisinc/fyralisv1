"""Frozen inquiry projections cannot bypass current original-document access on recovery."""

from datetime import UTC, datetime

import pytest

from fyralis.app import compose_runtime
from fyralis.foundation import RunId, SourceInstanceId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalBudget
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    InvestigationStoreConflict,
    NoChange,
    RunCapability,
    RunMode,
    SearchCall,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunOutcome,
    SemanticRunRequest,
    SemanticTurnResponse,
)
from tests.goals.test_goal_store import scenario as scenario
from tests.goals.test_inquiry_document_authority import protected as protected
from tests.support.retrieval_document_retrieval import _entitlement


def saved_request(protected, *, terminal=False):
    tenant, reader, document, _documents, store, _, trigger, retrieval, journal, _ = protected
    context = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("saved-private-frontier"),
            trigger_evidence_id=trigger.evidence_id,
            budget=RetrievalBudget(max_results=1, max_characters=2000),
        ),
    )
    # Isolate the saved inquiry authorization boundary: its private basis is not
    # otherwise present as a direct Evidence input on this resumed turn.
    trigger_item = next(
        item for item in context.visible_evidence if item.handle == context.trigger.evidence_handle
    )
    visible_handles = {
        trigger_item.handle,
        *(item.handle for item in context.resolved_objects),
        *(item.handle for item in context.source_context),
    }
    context = context.model_copy(
        update={
            "visible_evidence": (trigger_item,),
            "evidence_candidates": (trigger_item.handle,),
            "counterevidence_candidates": (),
            "why_retrieved": tuple(
                item for item in context.why_retrieved if item.handle in visible_handles
            ),
        }
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=RunId("saved-private-frontier"),
        principal=reader,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        context=context,
        config=SemanticExecutionConfig(
            prompt_version=STATE_ONLY_PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION,
        ),
    )
    journal.begin_or_load(request)
    assert document.evidence_id not in {
        item.evidence_id for item in retrieval.expose(tenant, reader, context).evidence
    }
    activation = store.activate(
        tenant,
        reader,
        request.semantic_run_id,
        (trigger.evidence_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=8,
        inactivity_window=200,
        snapshot=context.snapshot,
    )
    assert activation.records
    with journal.claim(request) as lease:
        journal.record_investigation_context(request, lease, activation)
        if terminal:
            journal.mark_terminal(
                request,
                lease,
                SemanticRunOutcome(
                    tenant_id=tenant,
                    semantic_run_id=request.semantic_run_id,
                    mode=RunMode.ASSIMILATE,
                    disposition=SemanticDisposition.COMPLETED_NO_CHANGE,
                    no_change=NoChange(reason="Already handled."),
                    semantic_calls=0,
                    searches=0,
                    repairs=0,
                ),
            )
    return request


def revoke(protected):
    tenant, _, _, documents, *_ = protected
    documents.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("another-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke-saved-inquiry",
    )


@pytest.mark.parametrize("terminal", [False, True])
def test_saved_inquiry_recovery_rechecks_full_original_support(
    connection_factory, protected, terminal
):
    request = saved_request(protected, terminal=terminal)
    revoke(protected)

    class Provider:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            raise AssertionError("Revoked saved inquiry reached provider")

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    with pytest.raises(InvestigationStoreConflict, match="activation is no longer authorized"):
        app.semantic_loop.run(request)
    assert provider.calls == 0


def test_inquiry_authorization_rechecked_between_provider_turns(connection_factory, protected):
    request = saved_request(protected)

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            assert self.calls == 1
            assert turn.activated_investigations
            revoke(protected)
            return SemanticTurnResponse(calls=(SearchCall(questions=("Atlas readiness?",)),))

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    with pytest.raises(InvestigationStoreConflict, match="activation is no longer authorized"):
        app.semantic_loop.run(request)
    assert provider.calls == 1
