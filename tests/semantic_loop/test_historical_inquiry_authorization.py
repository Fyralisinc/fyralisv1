"""Inquiry resolution changes freshness, not authorization to its frozen public history."""

import pytest

from fyralis.foundation import RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigationStoreConflict,
    PostgresInvestigationStore,
    PostgresRunJournal,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run


def test_historical_inquiry_survives_resolution_but_rechecks_access(
    connection_factory, evidence_ledger, object_registry, tenant
):
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "historical-inquiry")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="audit",
        item="seed",
        content="Atlas deployment completion remains uncertain.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    store = PostgresInvestigationStore(connection_factory)
    context = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        evidence,
        "historical-inquiry",
    )
    store.apply_effects(
        tenant,
        RunId("historical-inquiry"),
        (
            _open_effect(
                question="When did Atlas deploy?",
                seed_evidence_ids=(evidence.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need="A completion record.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=1000,
    )
    read = store.read_for_question(
        tenant,
        viewer,
        "Atlas deployment",
        (atlas.object_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=1,
        snapshot=context.snapshot,
    )
    assert len(read.question_read_receipts) == 1
    args = (tenant, viewer, read.question_read_receipts)
    options = dict(
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        snapshot=context.snapshot,
    )
    store.reauthorize_question_reads(*args, **options)
    with connection_factory() as c:
        c.execute(
            "UPDATE semantic_runs.investigations SET status='resolved', "
            "closed_by_run=created_by_run,closed_at=created_at,close_reason='resolved' "
            "WHERE tenant_id=%s",
            (str(tenant),),
        )
    with pytest.raises(InvestigationStoreConflict):
        store.reauthorize_question_reads(*args, **options)
    store.reauthorize_question_reads(*args, **options, historical=True)
    with connection_factory() as c:
        c.execute(
            "UPDATE semantic_runs.investigations SET state_access_compartments=ARRAY['secret'] "
            "WHERE tenant_id=%s",
            (str(tenant),),
        )
    with pytest.raises(InvestigationStoreConflict):
        store.reauthorize_question_reads(*args, **options, historical=True)
    with connection_factory() as c:
        c.execute(
            "UPDATE semantic_runs.investigations SET state_access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s",
            (str(tenant),),
        )
    hidden = read.question_read_receipts[0].model_copy(update={"evidence_ids": ("missing",)})
    with pytest.raises(InvestigationStoreConflict):
        store.reauthorize_question_reads(tenant, viewer, (hidden,), **options, historical=True)
