"""Goal Search overlaps independent reads while preserving journal and failure order."""

from contextvars import ContextVar
from datetime import UTC, datetime
from threading import Event, get_ident
from types import SimpleNamespace

import pytest

from fyralis.foundation import ObjectId, RunId
from fyralis.retrieval import (
    BootstrapMode,
    CanonicalExposure,
    RetrievalError,
    RetrievalSnapshot,
    SearchAnchorSet,
)
from fyralis.semantic_loop import RunCapability, RunMode, SemanticExecutionConfig, runtime
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateConflict,
    ObjectLocalStateSnapshot,
    PostgresObjectLocalStateStore,
)


def _search_case(monkeypatch, *, fallback=None, failure=None):
    raw_started, state_started, state_finished = Event(), Event(), Event()
    events, state_calls = [], []
    marker = ContextVar("goal_search_test_marker", default=None)
    marker.set("current-request")
    snapshot = RetrievalSnapshot(
        scope_id=RunId("parallel-search"),
        frozen_at=datetime(2026, 11, 2, tzinfo=UTC),
        evidence_cutoff_sequence=1,
        semantic_cutoff_version=1,
        object_cutoff_version=1,
        binding_cutoff_sequence=1,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    context = SimpleNamespace(
        snapshot=snapshot,
        resolved_objects=(),
        trigger=SimpleNamespace(question="Assess the Goal"),
    )
    exposure = CanonicalExposure(snapshot=snapshot, evidence=(), objects=(), propositions=())
    request = SimpleNamespace(
        tenant_id="tenant",
        principal=object(),
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH}),
        context=context,
        question_actor_object_id=ObjectId("actor"),
        goal_next_context=None,
        goal_assessment_context=None,
        semantic_run_id=RunId("parallel-search"),
        config=SemanticExecutionConfig(
            goal_gap=fallback != "ordinary_question",
            prompt_version="native:goal-gap-v14",
            product_question=fallback == "product_question",
        ),
    )
    discovery = ObjectLocalStateSnapshot(access_scope_digest="0" * 64)
    caller = get_ident()
    parallel = fallback is None

    def raw_search(tenant, principal, search_request):
        events.append("raw")
        raw_started.set()
        if parallel:
            assert state_started.wait(2), "State search did not overlap raw Retrieval"
        if failure == "raw":
            raise RetrievalError("raw unavailable")
        return SimpleNamespace(request=search_request, results=context)

    def state_search(*args, **kwargs):
        events.append("state")
        state_started.set()
        assert raw_started.wait(2)
        state_calls.append((args, kwargs, get_ident(), marker.get()))
        state_finished.set()
        if failure in {"state", "raw"}:
            raise ObjectLocalStateConflict("State unavailable")
        return (discovery,)

    store = PostgresObjectLocalStateStore(
        lambda: pytest.fail("unexpected database connection"),
        embedding_transport=object() if fallback == "embeddings" else None,
    )
    store.search_many = state_search
    if fallback == "unsupported":
        store = SimpleNamespace(semantic_search_enabled=False, search_many=state_search)
    loop = object.__new__(runtime.SemanticLoop)
    loop._object_state_store = store
    loop._model = object()
    loop._publication_token = lambda: object() if fallback == "publication" else None
    loop._retriever = SimpleNamespace(search=raw_search)
    loop._exposure_resolver = SimpleNamespace(expose=lambda *args: exposure)
    loop._journal = SimpleNamespace(record_search=lambda *args, **kwargs: events.append("journal"))
    loop._expand_goal_scope = lambda *args: None

    def hydrate(*args):
        assert "journal" in events
        events.append("hydrate")
        return context

    loop._hydrate_discovered_state = hydrate
    monkeypatch.setattr(runtime, "_question_state_object_handles", lambda *args: ())
    monkeypatch.setattr(runtime, "_question_state_evidence_by_handle", lambda *args: {})
    monkeypatch.setattr(runtime, "_object_local_state_contexts", lambda *args: ())
    monkeypatch.setattr(
        runtime,
        "anchors_from_contexts",
        lambda *args: SearchAnchorSet(
            mode=BootstrapMode.ANSWER,
        ),
    )
    monkeypatch.setattr(runtime, "_search_progress_fingerprint", lambda *args: "same-result")
    state = runtime._ExecutionState(exposure=exposure, context=context)

    def execute():
        questions = (
            "evidence:issued"
            if fallback == "exact"
            else f"Goal dependency readiness {len(state.searches)}",
        )
        return loop._search(request, object(), state, 1, questions, {})

    return SimpleNamespace(
        execute=execute,
        state=state,
        events=events,
        calls=state_calls,
        request=request,
        discovery=discovery,
        finished=state_finished,
        caller=caller,
        context=context,
    )


def test_goal_search_overlaps_fresh_reads_with_sequential_result_parity(monkeypatch):
    parallel = _search_case(monkeypatch)
    assert parallel.execute() is None
    assert parallel.finished.is_set()
    assert parallel.events.index("journal") < parallel.events.index("hydrate")
    args, limits, thread, marker = parallel.calls[0]
    assert thread != parallel.caller
    assert marker == "current-request"
    assert args[:3] == (
        parallel.request.tenant_id,
        parallel.request.principal,
        parallel.request.context.snapshot,
    )
    assert limits["seed_object_ids"] == (ObjectId("actor"),)
    assert limits["embedding_discovery"] is True
    assert (limits["max_objects"], limits["max_entries"], limits["max_characters"]) == (
        128,
        256,
        100_000,
    )
    sequential = _search_case(monkeypatch, fallback="publication")
    assert sequential.execute() is None
    assert sequential.calls[0][2] == sequential.caller
    assert parallel.state.searches[0].request == sequential.state.searches[0].request
    assert parallel.state.object_state_snapshot == sequential.state.object_state_snapshot
    assert parallel.state.exposure == sequential.state.exposure
    # A new call passes the current principal and snapshot again; no cached authorization.
    parallel.request.principal = object()
    assert parallel.execute() is None
    assert parallel.calls[-1][0][1] is parallel.request.principal


@pytest.mark.parametrize(
    "case",
    [
        "raw",
        "state",
        "publication",
        "embeddings",
        "unsupported",
        "ordinary_question",
        "product_question",
        "exact",
    ],
)
def test_goal_search_preserves_failure_order_and_sequential_fallback(monkeypatch, case):
    failure = case if case in {"raw", "state"} else None
    proof = _search_case(monkeypatch, failure=failure, fallback=None if failure else case)
    if failure:
        with pytest.raises(runtime._RetryableResponse) as error:
            proof.execute()
        assert str(error.value) == (
            "retrieval_unavailable" if case == "raw" else "state_discovery_unavailable"
        )
        # Raw failure drains the State worker and discards its error.
        assert proof.finished.is_set()
        assert ("journal" in proof.events) is (case == "state")
        assert len(proof.state.searches) == (0 if case == "raw" else 1)
        assert "hydrate" not in proof.events
    else:
        assert proof.execute() is None
        if case == "exact":
            assert not proof.calls
        else:
            assert proof.calls[0][2] == proof.caller
            assert proof.events.index("journal") < proof.events.index("state")
