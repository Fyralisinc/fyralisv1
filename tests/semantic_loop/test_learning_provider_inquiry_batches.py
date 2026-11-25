"""Native recursive input validation batches provider and Inquiry requirements exactly."""

from unittest.mock import patch

import pytest

import fyralis.semantic_loop.scientific_learning as scientific
from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import PostgresInvestigationStore, PostgresRunJournal
from fyralis.semantic_loop.inquiry_lookup import InquiryLookupDelivery
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.semantic_loop.test_learning_authorization_batching import (
    published_graph as published_graph,
)


def test_completed_context_accepts_later_inquiry_progress_but_rechecks_its_access(
    graph_with_inquiry_inputs, connection_factory, instant, evidence_ledger, tenant
):
    from fyralis.semantic_loop import InvestigationDecisionEffect, InvestigationDisposition

    (loop, _frontier, request, _model, _originals), _source, ids, context = (
        graph_with_inquiry_inputs
    )
    later = commit_evidence(
        evidence_ledger,
        tenant,
        source="later-inquiry-progress",
        item="later",
        content="The approval was withdrawn; revised scope still needs confirmation.",
    )
    current = _run(
        loop._retrieval,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        tenant,
        request.principal,
        later,
        RunId("later-inquiry-progress"),
    )
    loop._investigations.apply_effects(
        tenant,
        RunId("later-inquiry-progress"),
        (),
        (
            InvestigationDecisionEffect(
                effect_ordinal=1,
                investigation_id=ids[0],
                disposition=InvestigationDisposition.KEEP_OPEN,
                reason="Later progress updates this inquiry.",
                evidence_ids=(later.evidence_id,),
                matched_evidence_sequence=later.evidence_sequence,
                working_state="The approval was withdrawn.",
                next_needed="Confirm revised scope.",
            ),
        ),
        principal=request.principal,
        snapshot=current.snapshot,
        max_open=1000,
        inactivity_window=10000,
    )
    loop._authorize_resumed_learning_context(request, context, completed=True)
    with pytest.raises(scientific.SemanticInputDenied, match=r"inquiry.*authorized"):
        loop._authorize_resumed_learning_context(request, context, completed=False)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE tenant_id=%s AND evidence_id=%s",
            (tenant, later.evidence_id),
        )
    with pytest.raises(scientific.SemanticInputDenied, match=r"inquiry.*authorized"):
        loop._authorize_resumed_learning_context(request, context, completed=True)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE tenant_id=%s AND evidence_id=%s",
            (tenant, later.evidence_id),
        )
    loop._authorize_resumed_learning_context(request, context, completed=True)


@pytest.fixture
def graph_with_inquiry_inputs(
    connection_factory, instant, evidence_ledger, object_registry, tenant, request
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Inquiry batch owner", "inquiry-batch-owner")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="inquiry-batch-input",
        item="independent-note",
        content=(
            "Inquiry batch owner needs authoritative confirmation of independent approval inputs."
        ),
    )
    bind_objects(object_registry, source, (owner,), viewer)
    run_id = RunId("inquiry-batch-open")
    context = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        tenant,
        viewer,
        source,
        run_id,
    )
    opened = PostgresInvestigationStore(
        connection_factory, clock=FrozenClock(instant)
    ).apply_effects(
        tenant,
        run_id,
        tuple(
            _open_effect(
                question=f"What independent approval confirms batch condition {index}?",
                resolution_need=f"The authoritative approval of batch condition {index}.",
                seed_evidence_ids=(source.evidence_id,),
                focus_object_ids=(owner.object_id,),
                effect_ordinal=index + 1,
            )
            for index in range(2)
        ),
        (),
        principal=viewer,
        snapshot=context.snapshot,
        max_open=1000,
        inactivity_window=10000,
    )
    assert len(opened.opened_investigation_ids) == 2
    graph = request.getfixturevalue("published_graph")
    assert graph[2].principal == viewer
    loop, _frontier, native_request, model, _originals = graph
    late_run = RunId("inquiry-batch-late-open")
    late_context = _run(
        loop._retrieval,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        tenant,
        viewer,
        source,
        late_run,
    )
    question = "What independent approval confirms the later batch condition?"
    resolution = "The authoritative approval of the later batch condition."
    later = loop._investigations.apply_effects(
        tenant,
        late_run,
        (
            _open_effect(
                question=question,
                resolution_need=resolution,
                seed_evidence_ids=(source.evidence_id,),
                focus_object_ids=(owner.object_id,),
                reviewed_investigation_ids=tuple(opened.opened_investigation_ids),
                novelty_reason="A separately stated condition needs its own approval.",
            ),
        ),
        (),
        principal=viewer,
        snapshot=late_context.snapshot,
        max_open=1000,
        inactivity_window=10000,
    )
    assert len(later.opened_investigation_ids) == 1
    page = loop._investigations.search_open(
        tenant,
        viewer,
        question,
        resolution,
        (owner.object_id,),
        evidence_cutoff_sequence=native_request.snapshot.evidence_cutoff_sequence,
        snapshot=native_request.snapshot,
    )
    ids = tuple(item.investigation_id for item in page.items)
    assert later.opened_investigation_ids[0] in ids
    # A current host read adds a visible lead after the older publications' input.
    # Exercise its actual recursive native authorization without republishing it.
    expanded = model.contexts[-1].model_copy(
        update={
            "capability_provider_object_ids": (
                *model.contexts[-1].capability_provider_object_ids,
                owner.object_id,
            ),
            "inquiry_lookup_deliveries": (
                InquiryLookupDelivery(
                    question=question,
                    resolution_need=resolution,
                    investigation_ids=ids,
                ),
            ),
        }
    )
    return graph, source, tuple((*opened.opened_investigation_ids, *ids)), expanded


def test_recursive_native_provider_and_inquiry_requirements_have_one_fresh_batch(
    graph_with_inquiry_inputs,
):
    (loop, _frontier, request, _model, _originals), _source, inquiry_ids, context = (
        graph_with_inquiry_inputs
    )
    saved = context.model_dump_json()
    with (
        patch.object(
            loop,
            "_authorize_capability_provider_objects",
            wraps=loop._authorize_capability_provider_objects,
        ) as providers,
        patch.object(
            scientific, "_inquiry_writers_visible", wraps=scientific._inquiry_writers_visible
        ) as inquiries,
    ):
        loop._authorize_resumed_learning_context(request, context, completed=True)
    assert inquiries.call_count == 1
    assert providers.call_count == 1
    assert set(inquiry_ids) <= set(inquiries.call_args.args[3])
    assert context.model_dump_json() == saved
    assert loop.capabilities._authorized.get() is None
    assert loop.capabilities._records.get() is None
    assert loop._input_batch.get() is None


@pytest.mark.parametrize("kind", ["providers", "inquiries"])
def test_provider_or_inquiry_flush_fault_discards_tentative_authority_then_recovers(
    graph_with_inquiry_inputs, kind
):
    (loop, frontier, request, model, _originals), _source, _ids, context = graph_with_inquiry_inputs
    expected = loop.capabilities.get_many(request.principal, model.contexts[-1].capability_writes)
    target = loop if kind == "providers" else scientific
    name = (
        "_authorize_capability_provider_objects"
        if kind == "providers"
        else "_inquiry_writers_visible"
    )
    with loop.capabilities.authorization_boundary() as checked:
        checked.add("before-nested-flush")
        with (
            patch.object(target, name, side_effect=RuntimeError("fresh input flush failed")),
            pytest.raises(RuntimeError, match="fresh input flush failed"),
        ):
            loop._authorize_resumed_learning_context(request, context, completed=True)
        assert checked == set()
        assert loop.capabilities._records.get() == {}
        assert loop._input_batch.get() is None
        loop._authorize_resumed_learning_context(request, context, completed=True)
        assert checked
    assert (
        loop.capabilities.get_many(request.principal, model.contexts[-1].capability_writes)
        == expected
    )

    from tests.semantic_loop.test_learning_publication_pending import restart
    from tests.support.semantic_loop_scientific_learning import ScientificModel

    class NoProvider(ScientificModel):
        def run_learning_pass_with_tools(self, *args, **kwargs):
            raise AssertionError("Cold replay cannot call a provider")

    cold = restart(loop, NoProvider())
    replay = cold.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.status == "completed"
    assert (
        cold.capabilities.get_many(request.principal, model.contexts[-1].capability_writes)
        == expected
    )
