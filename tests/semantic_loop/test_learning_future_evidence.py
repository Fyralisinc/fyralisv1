"""Learning questions survive unrelated intake; ordinary frontier expiry is unchanged."""

from fyralis.foundation import RunId
from fyralis.semantic_loop import learning_compat
from tests.retrieval.conftest import commit_evidence
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_learning_question_survives_expiry_boundary_and_unrelated_intake(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ScientificModel(investigate=True)
    loop, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    first = learning_compat.run_frontier_once(loop, frontier)
    original = seed.model_copy(update={"seed_id": first.seed_ids[0]})
    outcome = learning_compat.run_next_seed(loop, original)
    inquiry_id = outcome.investigation_ids[0]
    with connection_factory() as connection:
        # Move the sequence boundary rather than manufacture 10,001 irrelevant records.
        # Equal to creation is a valid legacy expiry boundary and is below the next intake.
        connection.execute(
            "UPDATE semantic_runs.investigations "
            "SET expires_after_evidence_sequence=created_evidence_sequence "
            "WHERE tenant_id=%s AND investigation_id=%s",
            (str(tenant), inquiry_id),
        )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="unrelated-intake",
        item="office-update",
        content="The office noticeboard was repainted.",
    )
    activation = loop._investigations.activate(
        tenant,
        seed.principal,
        RunId("unrelated-activation"),
        (trigger.evidence_id,),
        evidence_cutoff_sequence=trigger.evidence_sequence,
        max_results=3,
        inactivity_window=1,
    )
    assert activation.expired_investigation_ids == ()
    assert activation.records == ()
    assert activation.open_investigation_backlog == 1
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status,closed_by_run FROM semantic_runs.investigations "
            "WHERE tenant_id=%s AND investigation_id=%s",
            (str(tenant), inquiry_id),
        ).fetchone() == ("open", None)
    # Unchanged State does not cause another model pass just because the question is open.
    calls = (len(model.discovery_requests), len(model.hypothesis_requests))
    idle = learning_compat.run_frontier_once(
        loop, frontier.model_copy(update={"learning_run_id": RunId("still-waiting")})
    )
    assert idle.disposition == "no_work" and idle.provider_calls == 0
    assert learning_compat.run_next_seed(loop, original).replayed
    assert (len(model.discovery_requests), len(model.hypothesis_requests)) == calls
