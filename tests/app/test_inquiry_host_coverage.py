"""Opening delivery is host-owned across the native catalog and lookup paths."""

import json

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_wire import learning_hypothesis_schema
from fyralis.semantic_loop import reconciliation_request
from tests.app.test_atomic_joint_validator import AtomicProposalModel
from tests.app.test_inquiry_update_handoff import scenario
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.providers_native_belief_search import native_turn


@pytest.mark.parametrize("lookup", [False, True])
@pytest.mark.parametrize("reuse", [False, True])
def test_host_delivery_publishes_and_replays_without_model_coverage(
    connection_factory, tenant, monkeypatch, lookup, reuse
):
    app, ids, viewer, inquiry_id = scenario(connection_factory, tenant)
    if lookup:
        monkeypatch.setattr(
            app.semantic_loop,
            "initial_investigation_catalog",
            lambda request: {"complete": False, "items": [], "total": 1},
        )

    class Model(AtomicProposalModel):
        def propose_atomic_joint_batch(self, request, sources, search, find, current, **kwargs):
            if lookup:
                page = kwargs["lookup_investigations"](
                    {
                        "question": "What establishes the delivery milestone?",
                        "resolution_need": "A delivery milestone decision.",
                    }
                )
                assert [item["investigation_id"] for item in page["items"]] == [inquiry_id]
            else:
                assert kwargs["initial_investigation_catalog"]["complete"]
            result = super().propose_atomic_joint_batch(
                request, sources, search, find, current, **kwargs
            )
            result["response"]["open_investigations"] = [
                {
                    "focus_objects": ["S1/N1"],
                    "question": "What fixes release timing?"
                    if reuse
                    else "Who owns acceptance of the delivery milestone?",
                    "resolution_need": "An authorized launch date."
                    if reuse
                    else "A delivery milestone acceptance owner decision.",
                    "materiality": "Launch coordination depends on the answer.",
                    "seed_evidence_handles": [
                        reconciliation_request(request, identity_pending=True)
                        .trigger_evidence_handles[0]
                        .token
                    ],
                    "novelty_reason": None
                    if reuse
                    else "An acceptance owner and a milestone date need different decisions.",
                    "reuse_investigation_id": inquiry_id if reuse else None,
                    # Old saved wire can decode; a model list never establishes coverage.
                    "reviewed_investigation_ids": ["forged-model-coverage"],
                }
            ]
            return result

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged and model.calls == 1
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (
            1 if reuse else 2,
        )
    assert runner.run(viewer, ids).replayed and model.calls == 1


def test_current_opening_and_learning_wires_have_no_model_coverage():
    from fyralis.providers.codex_cli import _call_schema
    from fyralis.semantic_loop import SemanticToolName, reconciliation_request

    turn = native_turn()
    provider = CodexCliProvider(CodexCliConfig())
    assert '"reviewed_investigation_ids"' not in json.dumps(
        provider.render_belief_reconciliation_schema(reconciliation_request(turn))
    )
    assert '"reviewed_investigation_ids"' not in json.dumps(
        _call_schema(turn, SemanticToolName.OPEN_INVESTIGATION)
    )
    assert '"reviewed_investigation_ids"' not in json.dumps(learning_hypothesis_schema())
