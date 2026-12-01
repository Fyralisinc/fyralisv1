"""Real authorized scope growth keeps prior graph/history work and exact fresh output."""

import copy

from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.app.test_created_identity_context import _creation_scenario
from tests.app.test_shared_context_reuse import session_for
from tests.retrieval.conftest import register_object


def test_scope_growth_traverses_only_new_frontier_and_keeps_unchanged_history(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, request, bootstrap, owner, _, support = _creation_scenario(connection_factory, tenant)
    related = register_object(app.objects, tenant, "Boreal", "workspace-related")
    independent = register_object(app.objects, tenant, "Ceramic", "workspace-independent")
    _seed_state(app, tenant, request.principal, related, support, 2, participants=(owner,))
    _seed_state(app, tenant, request.principal, independent, support, 2)
    request = request.model_copy(
        update={
            "context": app.retrieval.bootstrap(tenant, request.principal, bootstrap),
        }
    )
    traversals, history_reads = [], []
    discover, history = app.object_states.discover_referenced_active, app.object_states.load_history

    def discover_count(*args, **kwargs):
        traversals.append(tuple(args[3]))
        return discover(*args, **kwargs)

    def history_count(*args, **kwargs):
        history_reads.append(args[3].object_id)
        return history(*args, **kwargs)

    monkeypatch.setattr(app.object_states, "discover_referenced_active", discover_count)
    monkeypatch.setattr(app.object_states, "load_history", history_count)
    session = session_for(app, request)
    session.runner.identity_selectors = True
    session.turn()
    first = session._context_preparation[1]
    original = copy.deepcopy(first.state)
    assert first.state.state_graph[1] == {owner.object_id, related.object_id}
    assert history_reads == [owner.object_id]
    traversals.clear()
    history_reads.clear()

    # Promotion of an already reached owner needs no graph search at all.
    session.bootstrap = session.bootstrap.model_copy(update={"object_ids": (related.object_id,)})
    session._bootstrap_context = None
    promoted = session.turn()
    assert traversals == []
    assert history_reads == []  # A current-State root does not request historical State.
    assert first.state == original
    history_reads.clear()

    # An independent new root contributes exactly its own frontier.
    session.bootstrap = session.bootstrap.model_copy(
        update={
            "object_ids": (related.object_id, independent.object_id),
        }
    )
    session._bootstrap_context = None
    advanced = session.turn()
    assert traversals == [(independent.object_id,)]
    assert history_reads == []  # The batch originals are grounded only in Atlas.
    assert advanced != promoted
    reused = session._context_preparation[1]
    with app.database_scope.publication(repeatable_read=True):
        fresh = app.semantic_loop.prepare_identity_context(session.request())
        assert advanced == fresh.turn
        assert reused.state.object_state_snapshot == fresh.state.object_state_snapshot
