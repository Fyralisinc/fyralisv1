"""Regression checks for no-op identity and empty unfinished-source intent."""

import json

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.objects import ObjectKind, RegisterObjectRequest
from fyralis.providers import CodexCliConfig, IdentityWireBatchDecisions
from fyralis.semantic_loop import BeliefReconciliationOutput, reconciliation_request
from tests.providers.state_review_fixture import ScriptedReviewProvider
from tests.support.app_shared_identity_batch import CONFIG, staged


def _company_config(app, tenant):
    owner = app.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant, canonical_name="Test Company", kind=ObjectKind.ORGANIZATION
        ),
        "known:company",
    )
    return CONFIG.model_copy(update={"company_state_owner_object_id": owner.object.object_id})


@pytest.mark.parametrize("omit", (False, True))
def test_nullable_identity_is_finished_before_a_native_draft_settles(
    connection_factory, tenant, omit
):
    app, ids, viewer = staged(connection_factory, tenant, ("Thanks for the update.",))

    class NoIdentity(ScriptedReviewProvider):
        supports_identity_selectors = True
        calls = 0

        def _run_structured_stage(self, *, schema, **kwargs):
            self.calls += 1
            submission = {
                "identity_batch": None,
                "response": {
                    "kind": "finalize",
                    "objects": [],
                    "open_investigations": [],
                    "investigation_decisions": [],
                },
            }
            if omit:
                submission.pop("identity_batch")
            packet = self.scripted_review_tools["stage"](submission)
            assert packet["settled"], packet
            assert packet["identity_result"]["state_ready"]
            return json.dumps({"result": {"reviewed_draft": packet["draft_digest"]}}).encode()

    model = NoIdentity(CodexCliConfig())
    runner = SharedIdentityBatchRunner(app, model, _company_config(app, tenant))
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1


def test_rejected_wire_with_empty_sibling_intent_can_be_corrected(connection_factory, tenant):
    app, ids, viewer = staged(connection_factory, tenant, ("Lantern is mentioned.", "Thanks."))

    class CorrectWire:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            proposal = {
                "action": "match",
                "mention": {"text": "Lantern", "occurrence": 1},
                "targets": ["S1/C999"],
                "local_id": None,
                "name": None,
                "kind": None,
                "support": [],
                "reason": "Attempted resolution.",
                "author_fallback": False,
            }
            # Canonical route order can differ from the caller's order.
            ref = next(s["source"] for s in sources if s["trigger"]["evidence_id"] == ids[0])
            proposal["targets"] = [f"{ref}/C999"]
            packet = {
                "sources": [
                    {
                        "source": s["source"],
                        "decisions": {"proposals": [proposal] if s["source"] == ref else []},
                        "withdrawal_reason": None,
                    }
                    for s in sources
                ],
                "finish": True,
            }
            rejected = apply(IdentityWireBatchDecisions.model_validate_json(json.dumps(packet)))
            assert rejected["status"] == "rejected"
            omitted = json.loads(json.dumps(packet))
            for row in omitted["sources"]:
                row["decisions"]["proposals"] = []
            still_pending = apply(
                IdentityWireBatchDecisions.model_validate_json(json.dumps(omitted))
            )
            assert not still_pending["state_ready"]
            proposal.update(action="unresolved", targets=[], reason="No supported identity.")
            accepted = apply(IdentityWireBatchDecisions.model_validate_json(json.dumps(packet)))
            assert accepted["state_ready"], accepted
            return BeliefReconciliationOutput(
                objects=(),
                no_change_evidence_handles=reconciliation_request(
                    current()
                ).trigger_evidence_handles,
            )

    runner = SharedIdentityBatchRunner(app, CorrectWire(), _company_config(app, tenant))
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed
