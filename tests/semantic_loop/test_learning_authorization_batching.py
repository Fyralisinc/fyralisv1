"""Full native recursive provenance batches work without dropping original authority."""

from contextlib import suppress
from unittest.mock import patch

import pytest

from fyralis.retrieval import RetrievalHandleError
from fyralis.semantic_loop import SemanticRunConflict
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.fixture
def published_graph(connection_factory, instant, evidence_ledger, object_registry, tenant):
    originals = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            source="batch-provenance",
            item=str(i),
            locator=f"jira://offline/BATCH-{i}",
            content=f"Batch source {i} reports approval preparation; execution is unknown.",
        )
        for i in (1, 2)
    )

    class GraphModel(ScientificModel):
        def __init__(self):
            super().__init__()
            self.seed_count = 2
            self.contexts = []

        def run_learning_pass_with_tools(self, discovery, select, prepare, **kwargs):
            for index, seed_id in enumerate(select(self.discover_learning(discovery))):
                question = prepare(seed_id)
                question.search((f"Read jira://offline/BATCH-{index + 1}",))
                assert question.current().search_rounds[-1].source_search is not None
                prior = question.read_capabilities({"limit": 8})
                if index:
                    assert prior["capabilities"]
                context = question.current()
                publication = _publication(context)
                change = publication.changes[0]
                fallback = next(
                    o.object_id for o in context.owner_candidates if o.is_company_fallback
                )
                publication = publication.model_copy(
                    update={
                        "command_id": seed_id,
                        "changes": (
                            change.model_copy(
                                update={
                                    "provider_object_id": fallback,
                                    "definition": change.definition.model_copy(
                                        update={
                                            "name": f"Bounded preparation {index + 1}",
                                        }
                                    ),
                                }
                            ),
                        ),
                    }
                )
                question.explain("Reported preparation remains distinct from verified execution.")
                assert (
                    question.publish_capabilities(publication.model_dump(mode="json"))["status"]
                    == "published"
                )
                question.submit(self.test_learning_hypothesis(question.current()))
                self.contexts.append(question.current())

    model = GraphModel()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    outcome = loop.run_pass_with_tools(frontier, request)
    assert outcome.status == "completed" and len(model.contexts) == 2
    assert len(model.contexts[1].capability_context) >= 2
    return loop, frontier, request, model, originals


def test_recursive_native_context_uses_one_complete_source_and_state_union(published_graph):
    loop, _frontier, request, model, _originals = published_graph
    context = model.contexts[-1]
    before = context.model_dump_json()
    with (
        patch.object(
            loop._retrieval, "expose_historical", wraps=loop._retrieval.expose_historical
        ) as sources,
        patch.object(
            loop, "_check_learning_state_versions", wraps=loop._check_learning_state_versions
        ) as states,
    ):
        loop._authorize_resumed_learning_context(request, context, completed=True)
    assert sources.call_count == 1
    assert states.call_count == 1
    union = sources.call_args.args[2]
    observed = {
        item.handle.token
        for view in model.contexts
        for round_ in view.search_rounds
        if round_.source_search is not None
        for item in round_.source_search.results.visible_evidence
    }
    assert observed <= {item.handle.token for item in union.visible_evidence}
    assert context.model_dump_json() == before
    assert loop.capabilities._authorized.get() is None
    assert loop.capabilities._records.get() is None


def test_batch_failure_clears_tentative_inputs_then_real_read_and_cold_replay_succeed(
    published_graph,
):
    loop, frontier, request, model, _originals = published_graph
    context = model.contexts[-1]
    expected = loop.capabilities.get_many(request.principal, context.capability_writes)
    with loop.capabilities.authorization_boundary() as checked:
        checked.add("already-checked-before-nested-fault")
        with (
            patch.object(
                loop,
                "_check_learning_state_versions",
                side_effect=RuntimeError("batch check failed"),
            ),
            pytest.raises(RuntimeError, match="batch check failed"),
        ):
            loop._authorize_resumed_learning_context(request, context, completed=True)
        assert checked == set()
        assert loop.capabilities._records.get() == {}
        loop._authorize_resumed_learning_context(request, context, completed=True)
        assert checked
    assert loop.capabilities.get_many(request.principal, context.capability_writes) == expected

    class NoProvider(ScientificModel):
        def run_learning_pass_with_tools(self, *args, **kwargs):
            raise AssertionError("Cold replay cannot invoke a provider")

    cold = restart(loop, NoProvider())
    replay = cold.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.status == "completed"
    assert cold.capabilities.get_many(request.principal, context.capability_writes) == expected


def test_batch_keeps_uncited_source_withdrawal_fresh_then_restores(
    published_graph, connection_factory
):
    loop, frontier, request, model, originals = published_graph
    context = model.contexts[-1]
    reference = loop.completed_input(frontier, request)
    expected = loop.capabilities.get_many(request.principal, context.capability_writes)
    source = originals[0]
    # These original source-search bodies are not the State quote used by either capability.
    assert all(str(source.evidence_id) not in view.record.model_dump_json() for view in expected)
    with connection_factory() as connection:
        previous = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(source.evidence_id)),
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['batch-source-withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(source.evidence_id)),
        )
    try:
        with pytest.raises((PermissionError, SemanticRunConflict, RetrievalHandleError)):
            loop.capabilities.get_many(request.principal, context.capability_writes)
        with pytest.raises((PermissionError, SemanticRunConflict, RetrievalHandleError)):
            loop.authorize_completed_input(request.principal, reference)
    finally:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=%s "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (previous, str(request.tenant_id), str(source.evidence_id)),
            )
    assert loop.capabilities.get_many(request.principal, context.capability_writes) == expected
    loop.authorize_completed_input(request.principal, reference)
    assert loop.run_pass_with_tools(frontier, request).replayed


def test_batch_scopes_principal_snapshot_and_historical_purpose(published_graph):
    from fyralis.foundation import RunId

    loop, _frontier, request, model, _originals = published_graph
    context = model.contexts[-1]
    with (
        patch.object(
            loop._retrieval, "expose_historical", wraps=loop._retrieval.expose_historical
        ) as historical,
        patch.object(loop._retrieval, "expose", wraps=loop._retrieval.expose) as current,
        loop.capabilities.authorization_boundary() as checked,
    ):
        loop._authorize_resumed_learning_context(request, context, completed=True)
        assert historical.call_count == 1 and current.call_count == 0
        loop._authorize_resumed_learning_context(request, context, completed=False)
        assert historical.call_count == 1 and current.call_count == 1
        other = request.model_copy(
            update={
                "principal": request.principal.model_copy(
                    update={"principal_id": "another-reader"}
                ),
            }
        )
        with pytest.raises(PermissionError):
            loop._authorize_resumed_learning_context(other, context, completed=True)
        assert checked == set() and loop.capabilities._records.get() == {}
        different_snapshot = request.model_copy(
            update={
                "snapshot": request.snapshot.model_copy(
                    update={"scope_id": RunId("other-snapshot")}
                ),
            }
        )
        with pytest.raises(SemanticRunConflict, match="snapshot"):
            loop._authorize_resumed_learning_context(different_snapshot, context, completed=True)
        assert checked == set() and loop.capabilities._records.get() == {}
        loop._authorize_resumed_learning_context(request, context, completed=True)
    assert loop.capabilities._authorized.get() is None
    assert loop.capabilities._records.get() is None


def test_caught_nested_failure_cannot_turn_a_tentative_batch_into_authority(published_graph):
    loop, _frontier, request, model, _originals = published_graph
    original = loop.capabilities.authorize_views
    injected = False

    def swallow_nested_failure(principal, views, **kwargs):
        nonlocal injected
        if not injected:
            injected = True
            with (
                patch.object(
                    loop,
                    "_capability_provider_ids",
                    side_effect=RuntimeError("nested collector fault"),
                ),
                suppress(RuntimeError),
            ):
                loop._authorize_resumed_learning_context(
                    request,
                    model.contexts[0],
                    completed=True,
                )
        return original(principal, views, **kwargs)

    with loop.capabilities.authorization_boundary() as checked:
        with (
            patch.object(loop.capabilities, "authorize_views", swallow_nested_failure),
            pytest.raises(SemanticRunConflict, match="authorization failed"),
        ):
            loop._authorize_resumed_learning_context(request, model.contexts[-1], completed=True)
        assert injected and checked == set()
        assert loop.capabilities._records.get() == {}
        assert loop._input_batch.get() is None
        loop._authorize_resumed_learning_context(request, model.contexts[-1], completed=True)
        assert checked
    assert loop._input_batch.get() is None
