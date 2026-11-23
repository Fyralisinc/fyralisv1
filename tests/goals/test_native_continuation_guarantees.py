"""The opaque continuation owns filters and reauthorizes its frozen page."""

import pytest

from tests.app.test_shared_context_reuse import owner_query, session_for
from tests.goals.test_goal_lookup_runtime import PagesThenWrite, seeded


def test_cursor_owns_scope_limit_and_unknown_cursor_preserves_receipts(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    session = session_for(app, request)
    first = session.turn()
    page = session.lookup_goals(owner_query(first))
    receipts = session.goal_lookups
    with pytest.raises(ValueError, match="cursor_not_issued"):
        session.lookup_goals({"cursor": "invented"})
    assert session.goal_lookups == receipts
    other = next(o.handle for o in first.context.resolved_objects if o.canonical_name == "Atlas")
    rest = session.lookup_goals(
        {"cursor": page["next_cursor"], "owner": other.model_dump(mode="json"), "limit": 1}
    )
    assert len(rest["goals"]) == 15 and rest["complete"]
    assert session.goal_lookups[-1].call.owner == session.goal_lookups[0].call.owner
    assert session.goal_lookups[-1].call.limit == 20
    # A cursor-only call follows the same host binding from its original page.
    repeated = session.lookup_goals({"cursor": page["next_cursor"]})
    assert repeated == rest
    assert len(session.goal_lookups) == 3


def test_staged_allowance_is_separate_and_saved_eighth_read_can_finish(
    connection_factory, monkeypatch
):
    from fyralis.semantic_loop import SemanticToolName, SemanticTurnResponse
    from fyralis.semantic_loop.goals import GoalLookupCall
    from tests.goals.test_goal_runtime import GoalProvider, prepare, request_for

    class Staged:
        def __init__(self):
            self.calls = 0

        def deliberate(self, turn):
            self.calls += 1
            if self.calls <= 8:
                owner = next(
                    o.handle for o in turn.context.resolved_objects if o.canonical_name == "Rook"
                )
                return SemanticTurnResponse(calls=(GoalLookupCall(owner=owner, limit=self.calls),))
            assert SemanticToolName.LOOKUP_GOALS not in turn.allowed_tools
            return GoalProvider(sibling_state=True).deliberate(turn)

    model = Staged()
    app, tenant, viewer, owner, atlas = prepare(connection_factory, model)
    request = request_for(app, tenant, viewer, owner, atlas, "staged-read-recovery")
    record = app.journal.record_goal_lookup
    fault = []

    def after_record(*args, **kwargs):
        record(*args, **kwargs)
        if args[-1].ordinal == 8 and not fault:
            fault.append(True)
            raise RuntimeError("lost eighth-read acknowledgment")

    monkeypatch.setattr(app.journal, "record_goal_lookup", after_record)
    with pytest.raises(RuntimeError, match="eighth-read"):
        app.semantic_loop.run(request)
    outcome = app.semantic_loop.run(request)
    with connection_factory() as connection:
        errors = connection.execute(
            "SELECT error_code FROM semantic_runs.attempts WHERE error_code IS NOT NULL"
        ).fetchall()
    assert outcome.error_code is None and model.calls == 9, errors
    assert outcome.goal_receipt and outcome.object_state_receipt
    assert app.semantic_loop.run(request).replayed
    assert model.calls == 9


def test_staged_ninth_new_read_cannot_borrow_saved_eighth_query(connection_factory):
    from fyralis.semantic_loop import SemanticTurnResponse
    from fyralis.semantic_loop.goals import GoalLookupCall
    from tests.goals.test_goal_runtime import prepare, request_for

    class ExceedsAllowance:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            owner = next(
                o.handle for o in turn.context.resolved_objects if o.canonical_name == "Rook"
            )
            # The ninth attempt repeats the saved query but is a new attempt.
            return SemanticTurnResponse(
                calls=(GoalLookupCall(owner=owner, limit=min(self.calls, 8)),)
            )

    model = ExceedsAllowance()
    app, tenant, viewer, owner, atlas = prepare(connection_factory, model)
    request = request_for(app, tenant, viewer, owner, atlas, "staged-limit")
    outcome = app.semantic_loop.run(request)
    assert outcome.error_code == "semantic_repair_exhausted"
    assert model.calls == 9
    with connection_factory() as connection:
        saved = connection.execute("SELECT goal_lookups FROM semantic_runs.runs").fetchone()[0]
    assert len(saved) == 8 and saved[-1]["ordinal"] == 8
    assert outcome.goal_receipt is None and outcome.object_state_receipt is None
    assert app.semantic_loop.run(request).replayed and model.calls == 9
