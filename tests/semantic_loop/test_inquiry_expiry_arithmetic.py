"""Supported inquiry progress must not overflow a narrower SQL parameter type."""

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigationDecisionEffect,
    InvestigationDisposition,
    PostgresInvestigationStore,
    PostgresRunJournal,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run


@pytest.mark.parametrize("cutoff,window", [(26_351, 10_000), (2_147_483_000, 1_000)])
def test_supported_progress_extends_expiry_across_parameter_integer_boundaries(
    connection_factory, instant, evidence_ledger, object_registry, tenant, cutoff, window
):
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "expiry-atlas")
    seed = commit_evidence(
        evidence_ledger, tenant, source="expiry-seed", item="status", content="Atlas waits."
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    initial = _run(retrieval, journal, tenant, viewer, seed, "expiry-open")
    opened = store.apply_effects(
        tenant,
        RunId("expiry-open"),
        (
            _open_effect(
                question="Why does Atlas wait?",
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need="A dated decision.",
            ),
        ),
        (),
        principal=viewer,
        snapshot=initial.snapshot,
        max_open=1_000,
        inactivity_window=window,
    )
    # Advance this disposable fixture's ledger counter without generating unrelated records.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.tenant_sequences SET last_evidence_sequence=%s WHERE tenant_id=%s",
            (cutoff - 1, str(tenant)),
        )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="expiry-progress",
        item="status",
        content="Atlas's replacement dependency narrows the remaining uncertainty.",
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)
    current = _run(retrieval, journal, tenant, viewer, trigger, "expiry-progress")
    assert current.snapshot.evidence_cutoff_sequence == cutoff
    effect = InvestigationDecisionEffect(
        effect_ordinal=1,
        investigation_id=opened.opened_investigation_ids[0],
        disposition=InvestigationDisposition.KEEP_OPEN,
        reason="The new dependency advances the original inquiry.",
        evidence_ids=(trigger.evidence_id,),
        matched_evidence_sequence=cutoff,
        working_state="The replacement changes the explanation; outcome remains unknown.",
        next_needed="The replacement's actual outcome.",
    )
    for _ in range(2):
        store.apply_effects(
            tenant,
            RunId("expiry-progress"),
            (),
            (effect,),
            principal=viewer,
            snapshot=current.snapshot,
            max_open=1_000,
            inactivity_window=window,
        )
    with connection_factory() as connection:
        row = connection.execute(
            "SELECT working_state,next_needed,expires_after_evidence_sequence,progress_count "
            "FROM semantic_runs.investigations WHERE investigation_id=%s",
            (effect.investigation_id,),
        ).fetchone()
    assert row == (effect.working_state, effect.next_needed, cutoff + window, 1)
