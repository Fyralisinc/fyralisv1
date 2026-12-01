"""Scoped inquiry identity through native admission, concurrency and replay."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigationCapacityExceeded,
    InvestigationStoreConflict,
    PostgresInvestigationStore,
    PostgresRunJournal,
)
from fyralis.semantic_loop.investigations import InvestigationReviewRequired
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run


def test_independent_scope_requires_review_then_publishes_and_exact_scope_reuses_concurrently(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    viewer = principal(tenant)
    a = register_object(object_registry, tenant, "Plant A", "scope-a")
    b = register_object(object_registry, tenant, "Plant B", "scope-b")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="scope",
        item="seed",
        content="Plant A and Plant B need independent booking confirmation.",
    )
    bind_objects(object_registry, source, (a, b), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    contexts = {
        name: _run(retrieval, journal, tenant, viewer, source, name)
        for name in ("first", "other-plant", "other-obligation", "race-a", "race-b", "capacity")
    }
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    effect = _open_effect(
        question="Is loading bay 1 available at 09:00?",
        seed_evidence_ids=(source.evidence_id,),
        focus_object_ids=(a.object_id,),
        resolution_need="Confirm Plant A booking for customer Alpha.",
    )

    def publish(name, value):
        return store.apply_effects(
            tenant,
            RunId(name),
            (value,),
            (),
            max_open=4,
            inactivity_window=100,
            principal=viewer,
            snapshot=contexts[name].snapshot,
        )

    first = publish("first", effect)
    first_id = first.opened_investigation_ids[0]
    independent = effect.model_copy(
        update={
            "focus_object_ids": (b.object_id,),
            "resolution_need": "Confirm Plant B booking for customer Beta.",
        }
    )
    with pytest.raises(ValueError, match="novelty"):
        store.validate_opening(
            tenant,
            viewer,
            independent,
            evidence_cutoff_sequence=contexts["other-plant"].snapshot.evidence_cutoff_sequence,
            snapshot=contexts["other-plant"].snapshot,
        )
    with pytest.raises(InvestigationReviewRequired, match="novelty"):
        publish("other-plant", independent)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations"
        ).fetchone() == (1,)
    independent = independent.model_copy(
        update={
            "reviewed_investigation_ids": (first_id,),
            "novelty_reason": "Independent plant and customer booking.",
        }
    )
    store.validate_opening(
        tenant,
        viewer,
        independent,
        evidence_cutoff_sequence=contexts["other-plant"].snapshot.evidence_cutoff_sequence,
        snapshot=contexts["other-plant"].snapshot,
    )
    second = publish("other-plant", independent)
    assert second.opened_investigation_ids and not second.deduplicated_investigation_ids
    assert publish("other-plant", independent) == second
    other_need = effect.model_copy(
        update={
            "resolution_need": "Confirm separate Plant A booking for customer Gamma.",
            "reviewed_investigation_ids": (first_id, *second.opened_investigation_ids),
            "novelty_reason": "Separate consequential customer booking "
            "despite the same plant label.",
        }
    )
    third = publish("other-obligation", other_need)
    assert third.opened_investigation_ids
    race_need = other_need.model_copy(
        update={
            "resolution_need": "Resolve independent Plant A customer Delta booking.",
            "reviewed_investigation_ids": (
                first_id,
                *second.opened_investigation_ids,
                *third.opened_investigation_ids,
            ),
        }
    )
    with ThreadPoolExecutor(max_workers=2) as executor:
        raced = list(executor.map(lambda name: publish(name, race_need), ("race-a", "race-b")))
    opened = [item for item in raced if item.opened_investigation_ids]
    reused = [item for item in raced if item.deduplicated_investigation_ids]
    assert len(opened) == len(reused) == 1
    assert reused[0].deduplicated_investigation_ids == opened[0].opened_investigation_ids
    with pytest.raises(InvestigationCapacityExceeded):
        publish(
            "capacity",
            race_need.model_copy(
                update={
                    "resolution_need": "Resolve independent customer Echo booking.",
                    "reviewed_investigation_ids": (
                        *race_need.reviewed_investigation_ids,
                        *opened[0].opened_investigation_ids,
                    ),
                }
            ),
        )
    cold = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    replay = cold.apply_effects(
        tenant,
        RunId("other-plant"),
        (independent,),
        (),
        max_open=4,
        inactivity_window=100,
        principal=viewer,
        snapshot=contexts["other-plant"].snapshot,
    )
    assert replay.opened_investigation_ids == second.opened_investigation_ids
    assert replay.open_investigation_backlog == 4
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id=%s", (str(tenant),)
        ).fetchone() == (4,)
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] WHERE evidence_id=%s",
            (str(source.evidence_id),),
        )
    with pytest.raises(InvestigationStoreConflict, match="unavailable"):
        publish("other-plant", independent)


def test_native_author_admission_distinguishes_focus_and_need_but_rejects_true_duplicate(
    evidence_ledger, object_registry, tenant
):
    from fyralis.semantic_loop import InvestigateCall, TrustedAdmission
    from tests.support.semantic_loop_trusted_admission import (
        _context,
        _evidence_handle,
        _object_handle,
    )

    a = register_object(object_registry, tenant, "Plant A", "author-scope-a")
    b = register_object(object_registry, tenant, "Plant B", "author-scope-b")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="author-scope",
        item="seed",
        content="Two plants have independent booking obligations.",
    )
    context = _context(
        tenant,
        object_registry,
        "author-scopes",
        evidence=(("e1", source),),
        objects=(("a", a.object_id), ("b", b.object_id)),
        bound_objects_by_evidence_token={"e1": (a.object_id, b.object_id)},
        trigger_evidence_token="e1",
    )
    call = InvestigateCall(
        focus_objects=(_object_handle("a"),),
        question="Is bay 1 free at 09:00?",
        materiality="A named customer's dispatch depends on this booking.",
        resolution_need="Resolve Plant A customer Alpha booking.",
        seed_evidence_handles=(_evidence_handle("e1"),),
    )
    other_focus = call.model_copy(update={"focus_objects": (_object_handle("b"),)})
    other_need = call.model_copy(
        update={"resolution_need": "Resolve Plant A customer Gamma booking."}
    )
    admission = TrustedAdmission(evidence_ledger, object_registry)
    effects = admission.bind_investigations((call, other_focus, other_need), context)
    assert len(effects) == 3
    assert effects[0].focus_object_ids != effects[1].focus_object_ids
    assert effects[0].resolution_need != effects[2].resolution_need
    with pytest.raises(ValueError, match="same investigation twice"):
        admission.bind_investigations((call, call), context)
