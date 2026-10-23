"""Ordinary conversation lookup reaches host finalization, publication and replay."""

from fyralis.foundation import EvidenceId, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    InvestigateCall,
    RunCapability,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.types import RunMode, SemanticRunRequest
from tests.app.test_inquiry_update_handoff import scenario


def test_ordinary_lookup_refined_reuse_publishes_and_replays(connection_factory, tenant):
    app, _, viewer, inquiry_id = scenario(connection_factory, tenant)
    with connection_factory() as conn:
        evidence_id = conn.execute(
            "SELECT evidence_id FROM semantic_runs.investigation_seed_evidence "
            "WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone()[0]
    run_id = RunId("ordinary-host-delivery")
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run_id,
            trigger_evidence_id=EvidenceId(evidence_id),
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=run_id,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        context=context,
        config=SemanticExecutionConfig(
            prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        ),
    )
    with app.semantic_loop.conversation(request, external_provider=True) as conversation:
        step = conversation.turn
        page = step.lookup_investigations(
            {
                "question": "What establishes the delivery milestone?",
                "resolution_need": "A delivery milestone decision.",
            }
        )
        assert [i["investigation_id"] for i in page["items"]] == [inquiry_id]
        owner = next(
            o for o in step.request.context.resolved_objects if o.canonical_name == "Atlas"
        )
        opening = InvestigateCall(
            focus_objects=(owner.handle,),
            question="What fixes release timing?",
            resolution_need="An authorized launch date.",
            materiality="Coordination depends on a release date.",
            seed_evidence_handles=step.request.context.trigger.evidence_handles,
            reuse_investigation_id=inquiry_id,
            reviewed_investigation_ids=("forged-model-coverage",),
        )
        response = SemanticTurnResponse(calls=(opening,))
        assert step.validate_proposal(response) == ()
        conversation.accept(response)
        assert conversation.outcome is not None
        assert conversation.outcome.investigation_receipt.kept_open_investigation_ids == (
            inquiry_id,
        )
    # Completed journal replay must not call the stub provider or require lookup again.
    assert app.semantic_loop.run(request).replayed
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (1,)
        assert conn.execute(
            "SELECT disposition,investigation_id "
            "FROM semantic_runs.investigation_opening_admissions "
            "WHERE semantic_run_id=%s",
            (str(run_id),),
        ).fetchone() == ("reused", inquiry_id)
