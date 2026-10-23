"""A sibling publication must not require perfect later fuzzy-match coverage."""

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import PostgresInvestigationStore, PostgresRunJournal
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run


def test_delivered_novelty_review_survives_a_later_sibling_and_replays(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "lookup-race-owner")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="lookup-race",
        item="record",
        content="Atlas wallet and deployment readiness require different decisions.",
    )
    bind_objects(object_registry, evidence, (owner,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    contexts = {
        run: _run(retrieval, journal, tenant, viewer, evidence, run)
        for run in ("known-case", "wallet-case", "protocol-case")
    }

    def effect(question, need, reviewed=(), novelty=None):
        return _open_effect(
            question=question,
            resolution_need=need,
            seed_evidence_ids=(evidence.evidence_id,),
            focus_object_ids=(owner.object_id,),
            reviewed_investigation_ids=reviewed,
            novelty_reason=novelty,
        )

    def publish(run, opening, registry=store):
        return registry.apply_effects(
            tenant,
            RunId(run),
            (opening,),
            (),
            principal=viewer,
            snapshot=contexts[run].snapshot,
            max_open=1_000,
            inactivity_window=10_000,
        )

    known = publish(
        "known-case",
        effect("Which readiness waits depend on ownership review?", "Verify review ownership."),
    ).opened_investigation_ids[0]
    protocol = effect(
        "Which deployment requirements shape readiness review?",
        "Test protocol-isolation constraints.",
        (known,),
        "This needs protocol safety evidence rather than assignment of review ownership.",
    )
    # The host delivered this lookup before a sibling's acknowledged result published.
    page = store.search_open(
        tenant,
        viewer,
        protocol.question,
        protocol.resolution_need,
        protocol.focus_object_ids,
        evidence_cutoff_sequence=contexts["protocol-case"].snapshot.evidence_cutoff_sequence,
        snapshot=contexts["protocol-case"].snapshot,
    )
    assert [item.investigation_id for item in page.items] == [known]
    sibling = publish(
        "wallet-case",
        effect(
            "Which signing requirements shape the wallet readiness review?",
            "Compare wallet provider constraints.",
            (known,),
            "This asks about wallet-provider signing support rather than review ownership.",
        ),
    ).opened_investigation_ids[0]
    with pytest.raises(ValueError, match="lookup_investigations"):
        store.validate_opening(
            tenant,
            viewer,
            protocol.model_copy(update={"reviewed_investigation_ids": ()}),
            evidence_cutoff_sequence=contexts["protocol-case"].snapshot.evidence_cutoff_sequence,
            snapshot=contexts["protocol-case"].snapshot,
        )
    published = publish("protocol-case", protocol)
    assert len(published.opened_investigation_ids) == 1
    assert protocol.reviewed_investigation_ids == (known,)
    assert sibling not in protocol.reviewed_investigation_ids
    fresh = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    assert publish("protocol-case", protocol, fresh) == published
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (3,)
