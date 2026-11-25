"""Failure persistence and cleanup cannot replace the causal runtime failure."""

from types import SimpleNamespace

import pytest

from fyralis.foundation import FrozenClock
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticModelPreflightError,
)
from tests.semantic_loop.test_runtime_loop import _loop
from tests.support.semantic_loop_runtime_loop import _run_request, _seed_assimilation


@pytest.mark.parametrize("primary", [RuntimeError("provider"), KeyboardInterrupt("cancel")])
def test_finish_conversation_preserves_causal_error_when_fail_throw_also_fails(primary):
    secondary = PermissionError("failure receipt")

    class Model:
        def deliberate(self, request):
            raise primary

    class Conversation:
        turn = SimpleNamespace(execute_search=None, request=None)

        def fail(self, error):
            assert error is primary
            raise secondary

    with pytest.raises(type(primary)) as caught:
        SemanticLoop.finish_conversation(SimpleNamespace(_model=Model()), Conversation())
    assert caught.value is primary
    assert any("failure receipt" in note for note in primary.__notes__)


@pytest.mark.parametrize("unsupported_inline", [False, True])
def test_preflight_failure_survives_terminal_sink_fault_and_replays_without_provider(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    monkeypatch,
    unsupported_inline,
):
    retrieval = PostgresRetrieval(connection_factory)
    context, viewer, _ = _seed_assimilation(
        retrieval, evidence_ledger, object_registry, tenant, run_id="preflight-receipt-fault"
    )
    code = "inline_search_provider_unsupported" if unsupported_inline else "context_limit"
    primary = SemanticModelPreflightError(code)

    class Model:
        def preflight(self, request):
            if not unsupported_inline:
                raise primary

        def deliberate(self, request):
            raise AssertionError("Preflight forbids transport")

    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    loop = _loop(Model(), retrieval, evidence_ledger, object_registry, memory_ledger, journal)
    request = _run_request(tenant, viewer, context)
    if unsupported_inline:
        loop._object_state_store = PostgresObjectLocalStateStore(connection_factory)
        request = request.model_copy(
            update={
                "capabilities": frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
                "config": SemanticExecutionConfig(
                    prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
                    protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
                ),
            }
        )
    marker = journal.mark_terminal

    def fail_receipt(*args):
        raise PermissionError("receipt unavailable")

    monkeypatch.setattr(journal, "mark_terminal", fail_receipt)
    with pytest.raises(SemanticModelPreflightError) as caught:
        loop.run(request)
    if not unsupported_inline:
        assert caught.value is primary
    assert caught.value.error_code == code
    assert any("receipt unavailable" in note for note in caught.value.__notes__)
    with connection_factory() as c:
        row = c.execute(
            "SELECT semantic_calls,terminal_outcome FROM semantic_runs.runs "
            "WHERE semantic_run_id=%s",
            (str(request.semantic_run_id),),
        ).fetchone()
        assert row == (0, None)
    monkeypatch.setattr(journal, "mark_terminal", marker)
    with pytest.raises(SemanticModelPreflightError):
        loop.run(request)
    replay = loop.run(request)
    assert replay.replayed and replay.semantic_calls == 0 and replay.error_code == code
