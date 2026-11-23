"""Original sources are searchable without manufacturing observed State."""

import pytest

from fyralis.foundation import ObjectId, TenantId
from fyralis.providers.learning_material import (
    LearningMaterialDelivery,
    material_context,
    material_entries,
)
from fyralis.retrieval import RetrievalError, anchors_from_contexts
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    batch_learning_hypothesis_requests,
    validate_learning_assessment_references,
)
from tests.retrieval.conftest import commit_evidence
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_unassimilated_sources_obey_access_snapshot_delivery_and_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    raw = commit_evidence(
        evidence_ledger,
        tenant,
        source="raw-source",
        item="visible",
        content="Rollback ownership quasar compatibility is explicitly unresolved.",
    )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="raw-secret",
        item="restricted",
        content="Rollback ownership restricted-secret-marker.",
        compartments=frozenset({"secret"}),
    )
    commit_evidence(
        evidence_ledger,
        TenantId("other-tenant"),
        source="other-source",
        item="other",
        content="Rollback ownership other-tenant-marker.",
    )
    model = ScientificModel(search_first=True)
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="raw-later",
        item="after-snapshot",
        content="Rollback ownership future-marker.",
    )
    sid = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    request = seed.model_copy(update={"seed_id": sid})
    outcome = learning_compat.run_next_seed(loop, request)
    assert outcome.disposition == "no_candidate"
    context = model.hypothesis_requests[-1]
    for trajectory in context.trajectories:
        for entry in trajectory.entries:
            assert {m.evidence_id for m in entry.source_metadata} == set(entry.source_lineage_ids)
            assert all(m.source_created_at is None for m in entry.source_metadata)
            assert all(m.source_updated_at is None for m in entry.source_metadata)
    assert context.source_search_enabled
    source = context.search_rounds[0].source_search
    assert source is not None and source.cutoff == seed.snapshot
    contents = " ".join(e.content for e in source.results.visible_evidence)
    assert "quasar compatibility" in contents
    assert all(
        x not in contents
        for x in (
            "restricted-secret-marker",
            "other-tenant-marker",
            "future-marker",
        )
    )
    assert all(
        "quasar compatibility" not in e.statement for e in material_entries(context).values()
    )
    assert material_context(context).source_searches == (source,)
    delivery = LearningMaterialDelivery()
    assert delivery.context(context).source_searches == (source,)
    assert delivery.context(context).source_searches == ()
    assert delivery.context(context).source_searches_update == "append"
    # Another question receives its own authorized source context, never borrowed authority.
    assert delivery.context(context.model_copy(update={"seed_id": "other"})).source_searches == (
        source,
    )
    assert LearningMaterialDelivery().context(context).source_searches == (source,)
    assert LearningHypothesisRequest.model_validate_json(context.model_dump_json()) == context
    assert batch_learning_hypothesis_requests((context,)).individual_requests() == (context,)
    # Recomputing the same search preserves its journal digest, not merely terminal replay.
    with connection_factory() as c:
        row = c.execute(
            "SELECT request_json FROM semantic_runs.searches "
            "WHERE tenant_id=%s AND semantic_run_id=%s AND search_ordinal=1",
            (str(tenant), sid),
        ).fetchone()[0]
    repeated = loop._execute_search(
        request,
        sid,
        1,
        1,
        context.search_rounds[0].questions,
        tuple(ObjectId(x) for x in row["focus_object_ids"]),
        source_search_enabled=True,
    )
    # The retrieval receipt excludes model rationale; the issued conversation retains it.
    assert repeated == context.search_rounds[0].model_copy(update={"rationale": None})
    assert material_context(context).search_rationales == (context.search_rounds[0].rationale,)
    # A subsequent Learning search must carry the actual prior source context.
    target = next(
        e
        for e in source.results.visible_evidence
        if e.source_locator == raw.candidate.source_locator
    )
    expanded = loop.search_question(
        request,
        sid,
        context,
        (f"Read {target.handle}",),
        (),
        attempt_number=1,
    )
    follow = expanded.search_rounds[-1]
    assert follow.source_search is not None
    assert target.handle in {e.handle for e in follow.source_search.results.visible_evidence}
    assert follow.source_search.request.anchors == anchors_from_contexts(source.results)
    # Original-source handles cannot masquerade as admitted observed State references.
    output = ScientificModel(investigate=True).test_learning_hypothesis(context)
    case = output.assessment.cases[0]
    invalid = case.observations[0].model_copy(
        update={
            "entry_version_id": str(source.results.visible_evidence[0].handle),
            "quote": source.results.visible_evidence[0].content,
        }
    )
    forged = output.model_copy(
        update={
            "assessment": output.assessment.model_copy(
                update={
                    "cases": (case.model_copy(update={"observations": (invalid,)}),),
                }
            )
        }
    )
    with pytest.raises(ValueError, match="unissued observation"):
        validate_learning_assessment_references(context, forged)
    evidence_ids, compartments = loop._inquiry_source_basis(
        request,
        tuple(e.entry_version_id for h in context.trajectories for e in h.entries),
        context,
    )
    assert raw.evidence_id in evidence_ids and compartments == ()
    calls = len(model.hypothesis_requests)
    assert learning_compat.run_next_seed(loop, request).replayed
    assert len(model.hypothesis_requests) == calls
    # A retained source result is not permission after access has changed.
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['secret'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(raw.evidence_id)),
        )
    with pytest.raises(RetrievalError):
        loop._authorize_source_searches(request, context)


def test_named_family_search_reports_limits_and_complete_read_replays(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    root = "jira://offline/DEMO-112"
    for i in range(3):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="issues",
            item=str(i),
            locator=root + (f"/comment/{i}" if i else ""),
            content=("Later closure and its qualifications. " * 150) + str(i),
        )
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        ScientificModel(),
        fallback_owner=True,
    )
    sid = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    request = seed.model_copy(update={"seed_id": sid})
    # Establish the durable attempt before exercising its Search journal.
    learning_compat.run_next_seed(loop, request)
    kwargs = dict(source_search_enabled=True, source_reads=("DEMO-112",))
    result = loop._execute_search(
        request, sid, 1, 1, ("Retrieve only Jira issue DEMO-112 and all comments",), (), **kwargs
    )
    source = result.source_search
    assert source is not None
    assert source.request.budget.max_characters == 8_000
    assert source.coverage_limitations.truncated
    page = loop._retrieval.read_source_page(
        request.tenant_id, request.principal, request.snapshot, "DEMO-112"
    )
    assert page.total_records == 3 and page.next_offset is None
    assert {root, root + "/comment/1", root + "/comment/2"} <= {
        e.source_locator for e in page.context.evidence
    }
    assert (
        loop._retrieval.read_source_page(
            request.tenant_id, request.principal, request.snapshot, "DEMO-112"
        )
        == page
    )
    assert (
        loop._execute_search(
            request,
            sid,
            1,
            1,
            ("Retrieve only Jira issue DEMO-112 and all comments",),
            (),
            **kwargs,
        )
        == result
    )
