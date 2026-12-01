"""Existing invalidation writer retains work and history; controlled provider only."""

import pytest

from fyralis.semantic_loop import SemanticTurnResponse
from tests.goals.test_goal_runtime import GoalProvider, prepare, request_for


class CorrectMisclassifiedStep(GoalProvider):
    def deliberate(self, request):
        response = super().deliberate(request)
        calls = list(response.calls)
        if self.operation == "add":
            calls[-1] = calls[-1].model_copy(
                update={
                    "desired_state": "Rename Atlas's fee helper.",
                    "reason": "Historical erroneous promotion of an implementation step.",
                }
            )
            calls[0] = calls[0].model_copy(
                update={
                    "add": (
                        calls[0]
                        .add[0]
                        .model_copy(
                            update={
                                "dimension": "What implementation work remains in Atlas's fee model?",
                                "statement": "Rook's Atlas fee-model work includes renaming the fee helper.",
                            }
                        ),
                    ),
                }
            )
        else:
            calls[-1] = calls[-1].model_copy(
                update={
                    "close_reason": "invalidated",
                    "reason": (
                        "Original support establishes a helper rename within fee-model work, "
                        "not an independent pursuit. Preserve that implementation State."
                    ),
                }
            )
        return SemanticTurnResponse(calls=tuple(calls))


@pytest.mark.parametrize("interrupt", (False, True), ids=("publish", "recover"))
def test_invalidated_step_preserves_state_support_history_and_replays(
    connection_factory, interrupt
):
    model = CorrectMisclassifiedStep(sibling_state=True, inferred=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, model)
    source = "Rook's Atlas fee-model work includes renaming the fee helper."
    first = app.semantic_loop.run(request_for(app, tenant, viewer, owner, atlas, 1, source))
    original = first.goal_receipt.versions[0]
    with connection_factory() as c:
        state_before = c.execute(
            "SELECT entry_version_id,statement,basis_evidence_ids "
            "FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s ORDER BY entry_version_id",
            (str(tenant),),
        ).fetchall()
    model.operation = "close"
    model.sibling_state = False
    request = request_for(app, tenant, viewer, owner, atlas, 2, source)
    if interrupt:
        store = app.semantic_loop._goal_store

        class FailOnce:
            failed = False

            def __getattr__(self, name):
                return getattr(store, name)

            def apply(self, *args, **kwargs):
                if not self.failed:
                    self.failed = True
                    raise RuntimeError("selection correction interrupted before Goal write")
                return store.apply(*args, **kwargs)

        app.semantic_loop._goal_store = FailOnce()
        with pytest.raises(RuntimeError, match="selection correction interrupted"):
            app.semantic_loop.run(request)
    result = app.semantic_loop.run(request)
    corrected = result.goal_receipt.versions[0]
    assert corrected.goal_id == original.goal_id
    assert corrected.version == original.version + 1
    assert corrected.status == "closed"
    assert corrected.close_reason == "invalidated"
    assert corrected.standing == "inferred"
    assert corrected.desired_state == original.desired_state
    assert corrected.predecessor_version_id == original.version_id
    assert set(original.supporting_evidence_ids) <= set(corrected.supporting_evidence_ids)
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT entry_version_id,statement,basis_evidence_ids "
                "FROM semantic_runs.object_local_state_entry_versions "
                "WHERE tenant_id=%s ORDER BY entry_version_id",
                (str(tenant),),
            ).fetchall()
            == state_before
        )
        assert (
            c.execute(
                "SELECT count(*) FROM semantic_runs.goal_versions WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone()[0]
            == 2
        )
    assert app.semantic_loop.run(request).replayed
    assert len(model.requests) == 2
