"""Failed native attempts retain Goal reads when saved later effects recover."""

import pytest

from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    GoalLookupCall,
    InlineSearchQuestions,
    NoChangeCall,
    SemanticDisposition,
    SemanticModelProtocolError,
    SemanticTurnResponse,
)
from tests.goals.test_goal_runtime import GoalProvider, prepare, request_for


class NativeLookupThenCorrection(GoalProvider):
    supports_goal_lookup = True

    def __init__(self, write, search_first):
        super().__init__(sibling_state=True)
        self.write = write
        self.search_first = search_first
        self.native_calls = 0
        self.lookup_calls = 0
        self.saved_lookup = None

    def supports_inline_search(self, turn):
        return turn.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION

    def deliberate(self, turn):
        raise AssertionError("native request must use the inline gateway")

    def deliberate_with_search(self, turn, execute_search, current_turn, lookup_goals=None):
        self.native_calls += 1
        if self.native_calls == 1:
            if self.search_first:
                execute_search(
                    InlineSearchQuestions(
                        questions=("What establishes Rook Atlas launch approval?",)
                    )
                )
                assert current_turn().search_results
            owner = next(
                o.handle for o in turn.context.resolved_objects if o.canonical_name == "Rook"
            )
            assert not turn.goal_lookup_results
            self.saved_lookup = lookup_goals(GoalLookupCall(owner=owner).model_dump(mode="json"))
            self.lookup_calls += 1
            assert self.saved_lookup["complete"]
            assert self.saved_lookup["publication_sequence"] == 0
            assert current_turn().goal_lookup_results == (self.saved_lookup,)
            raise SemanticModelProtocolError(("response:invalid_envelope",))
        assert self.native_calls == 2
        assert turn.goal_lookup_results == (self.saved_lookup,)
        assert bool(turn.search_results) == self.search_first
        assert turn.protocol_issues
        if self.write:
            return GoalProvider.deliberate(self, current_turn())
        return SemanticTurnResponse(calls=(NoChangeCall(reason="Declared intent is unchanged."),))


@pytest.mark.parametrize("search_first", (False, True), ids=("lookup-only", "search-then-lookup"))
@pytest.mark.parametrize("write", (False, True), ids=("no-change", "state-and-goal"))
def test_failed_native_lookup_attempt_replays_before_saved_terminal(
    connection_factory, monkeypatch, write, search_first
):
    provider = NativeLookupThenCorrection(write, search_first)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    request = request_for(app, tenant, viewer, owner, atlas, 1)
    request = request.model_copy(
        update={
            "config": request.config.model_copy(
                update={
                    "prompt_version": INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
                    "protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
                    "max_protocol_corrections": 1,
                }
            )
        }
    )
    mark_terminal = app.journal.mark_terminal
    terminal_attempts = []

    def interrupt_terminal(req, lease, outcome):
        terminal_attempts.append(outcome)
        if len(terminal_attempts) == 1:
            raise RuntimeError("injected interruption before terminal receipt")
        return mark_terminal(req, lease, outcome)

    monkeypatch.setattr(app.journal, "mark_terminal", interrupt_terminal)
    with pytest.raises(RuntimeError, match="before terminal receipt"):
        app.semantic_loop.run(request)
    assert provider.native_calls == 2
    assert provider.lookup_calls == 1
    with connection_factory() as connection:
        row = connection.execute(
            "SELECT goal_lookups, terminal_outcome FROM semantic_runs.runs "
            "WHERE tenant_id=%s AND semantic_run_id=%s",
            (str(tenant), str(request.semantic_run_id)),
        ).fetchone()
    assert row[1] is None
    assert len(row[0]) == 1
    assert row[0][0]["attempt_number"] == 1
    assert row[0][0]["snapshot"]["publication_sequence"] == 0
    # Publication and terminal journaling share one transaction. The interrupted
    # callback observed an unpublished candidate; neither Goal nor State committed.
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT (SELECT count(*) FROM semantic_runs.goal_versions), "
            "(SELECT count(*) FROM semantic_runs.object_local_state_effects)"
        ).fetchone() == (0, 0)
    recovered = app.semantic_loop.run(request)
    assert recovered.disposition == (
        SemanticDisposition.COMPLETED_WITH_WRITES
        if write
        else SemanticDisposition.COMPLETED_NO_CHANGE
    )
    assert recovered.protocol_corrections == 1
    assert recovered.semantic_calls == 2
    assert recovered.searches == int(search_first)
    assert provider.native_calls == 2
    assert provider.lookup_calls == 1
    published = terminal_attempts[0].goal_receipt
    if recovered.goal_receipt is not None and published is not None:
        for got, expected in zip(recovered.goal_receipt.versions, published.versions, strict=True):
            # PostgreSQL sequences are not rolled back, and the successful publication
            # has its own timestamp. The operation's complete meaning and identity match.
            assert (
                got.model_copy(
                    update={
                        "publication_sequence": expected.publication_sequence,
                        "created_at": expected.created_at,
                    }
                )
                == expected
            )
    else:
        assert recovered.goal_receipt == published
    assert recovered.object_state_receipt == terminal_attempts[0].object_state_receipt
    replay = app.semantic_loop.run(request)
    assert replay.replayed
    assert replay.goal_receipt == recovered.goal_receipt
    assert provider.native_calls == 2
    with connection_factory() as connection:
        counts = connection.execute(
            "SELECT (SELECT count(*) FROM semantic_runs.goal_versions), "
            "(SELECT count(*) FROM semantic_runs.object_local_state_effects)"
        ).fetchone()
    assert counts == ((1, 1) if write else (0, 0))
