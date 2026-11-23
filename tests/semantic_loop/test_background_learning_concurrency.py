import pytest

from fyralis.foundation import ObjectId
from fyralis.semantic_loop import learning_compat
from tests.support.observed_states import _append_connected_observed_states
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def _objects(connect, registry, tenant, principal):
    with connect() as c:
        rows = c.execute(
            "SELECT object_id,canonical_name FROM objects.objects WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall()
    objects = {name: registry.get(tenant, ObjectId(oid), principal) for oid, name in rows}
    return objects["Release Readiness Workflow"], tuple(
        objects[n] for n in ["Atlas", "Beacon", "Comet"]
    )


def _watermark(connect):
    with connect() as c:
        return c.execute(
            "SELECT max(learning_sequence) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()[0]


def test_frozen_frontier_and_histories_exclude_new_state_even_at_same_timestamp(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    model = ScientificModel(search_first=True)
    loop, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    watermark = _watermark(connection_factory)
    workflow, projects = _objects(connection_factory, object_registry, tenant, seed.principal)
    _append_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        seed.principal,
        workflow,
        projects,
        loop._object_states,
    )
    assert _watermark(connection_factory) > watermark
    result = learning_compat.run_frontier_once(
        loop, frontier.model_copy(update={"observed_through_sequence": watermark})
    )
    outcome = learning_compat.run_next_seed(
        loop,
        seed.model_copy(
            update={
                "observed_through_sequence": watermark,
                "seed_id": result.seed_ids[0],
            }
        ),
    )
    assert outcome.disposition == "no_candidate"
    with connection_factory() as c:
        valid = {
            row[0]
            for row in c.execute(
                "SELECT entry_version_id FROM semantic_runs.object_local_state_entry_versions "
                "WHERE learning_sequence<=%s",
                (watermark,),
            ).fetchall()
        }
    assert {e.entry_version_id for e in model.discovery_requests[0].frontier_entries} <= valid
    for request in model.hypothesis_requests:
        assert {e.entry_version_id for t in request.trajectories for e in t.entries} <= valid


@pytest.mark.parametrize("changed", [False, True])
def test_publication_checks_observed_dependencies_and_replays_without_calls(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
    changed,
):
    model = ScientificModel(
        write=True, contextualize_non_support=True, neutralize_first_non_support=True
    )
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    watermark = _watermark(connection_factory)
    workflow, projects = _objects(connection_factory, object_registry, tenant, seed.principal)
    original = model.test_learning_hypothesis

    def concurrent_assimilation(request):
        output = original(request)
        if changed:
            _append_connected_observed_states(
                connection_factory,
                instant,
                evidence_ledger,
                object_registry,
                tenant,
                seed.principal,
                workflow,
                projects,
                loop._object_states,
            )
        return output

    monkeypatch.setattr(model, "test_learning_hypothesis", concurrent_assimilation)
    result = learning_compat.run_frontier_once(
        loop, frontier.model_copy(update={"observed_through_sequence": watermark})
    )
    request = seed.model_copy(
        update={"observed_through_sequence": watermark, "seed_id": result.seed_ids[0]}
    )
    outcome = learning_compat.run_next_seed(loop, request)
    assert outcome.disposition == ("admission_rejected" if changed else "learned_belief")
    if changed:
        assert "changed before publication" in outcome.reason
    replay = learning_compat.run_next_seed(loop, request)
    assert replay.replayed
    assert len(model.hypothesis_requests) == 1
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == ((0 if changed else 1),)
