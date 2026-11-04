"""Provider-free native publication of a contextual recovery; not model-quality proof."""

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import RunCapability, reconciliation_request
from scripts.support.assimilation_fail_fast_cases import _seed_state
from tests.evidence.conftest import candidate
from tests.retrieval.conftest import register_object
from tests.retrieval.test_thread_context import message
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.objects_postgres_registry import _principal
from tests.support.providers_shared_identity_core import final


def test_native_context_prior_account_publication_and_cold_replay(connection_factory, tenant):
    app = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=CONFIG,
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    viewer = _principal(tenant)
    owner = register_object(
        app.objects, tenant, "Alpen Labs", "company", kind=ObjectKind.ORGANIZATION
    )
    config = CONFIG.model_copy(update={"company_state_owner_object_id": owner.object_id})
    message(app.evidence, tenant, "10", "Both OL and EE appear down. Multiple wallets are loaded.")
    cause = message(
        app.evidence,
        tenant,
        "20",
        "Both use the miner. I created multiple wallets and am reverting it.",
    )
    message(
        app.evidence,
        tenant,
        "30",
        "ee-fullnode-0 is behind; fullnode-2 is OK. Probably STR-3721. Restart it?",
    )
    _seed_state(
        app,
        tenant,
        viewer,
        owner.object_id,
        cause.evidence_id,
        [
            (
                "What caused the June 17 OL and EE miner outage?",
                "Multiple wallets were reported; reversion was underway. Recovery was unconfirmed.",
            )
        ],
        "prior-outage",
    )
    source = candidate(
        tenant,
        "chat",
        "recovery",
        "1",
        order=1,
        content="done, ee-fullnode-0 is back and caught up.",
    ).model_copy(
        update={
            "source_locator": "slack://export/infra/40",
            "attributes": (
                ("slack_thread_timestamp", "10"),
                ("native_signal_type", "slack.conversations.message.text"),
            ),
        }
    )
    trigger = app.evidence.append_for_identity(source, "recovery-held").evidence.evidence_id

    class Model:
        supports_identity_selectors = True
        supports_atomic_joint_submission = True
        calls = 0

        def propose_atomic_joint_batch(self, turn, sources, search, lookup, current, **kwargs):
            self.calls += 1
            request = reconciliation_request(turn, identity_pending=True)
            assert len(request.evidence) == 4
            assert len(request.trigger_evidence_handles) == 1
            account = next(
                item
                for item in request.objects
                if item.object.token == request.company_state_fallback_handle.token
            )
            assert any("Multiple wallets" in belief.statement for belief in account.beliefs)
            proposal = final(account.object.token)
            response = proposal["response"]
            response["goal_updates"] = []
            response.pop("investigation_assessment", None)
            response.pop("no_change_evidence_handles", None)
            response["objects"][0]["beliefs"][0].update(
                stable_question="What was reported about ee-fullnode-0 on June 17?",
                current_answer=(
                    "ee-fullnode-0 was reported back and caught up after the restart request. "
                    "The cause remains unconfirmed."
                ),
                basis_evidence_handles=[item.handle.token for item in request.evidence],
                contextual_objects=[],
            )
            response["objects"][0]["beliefs"].insert(
                0,
                {
                    "belief": account.beliefs[0].belief.token,
                    "inherit_prior_support": True,
                    "decision": "current",
                    "stable_question": account.beliefs[0].topic,
                    "current_answer": account.beliefs[0].statement,
                    "admission_path": "direct_durable",
                    "basis_evidence_handles": [
                        h.token for h in account.beliefs[0].basis_evidence_handles
                    ],
                    "consequence": "Retain the attributed outage explanation.",
                },
            )
            proposal["identity_batch"] = {"sources": [], "finish": True}
            return proposal

    model = Model()
    result = SharedIdentityBatchRunner(app, model, config).run(viewer, (trigger,))
    assert result.acknowledged
    assert len(result.batch.members) == 1
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("readback"),
            question="recovery",
        ),
    )
    target = app.object_states.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    entries = target.current.active_entries
    assert any("back and caught up" in entry.statement for entry in entries)
    assert any("Multiple wallets" in entry.statement for entry in entries)
    before = tuple(entry.entry_version_id for entry in entries)

    class Forbidden(Model):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            raise AssertionError("Replay must not call a provider")

    cold = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=config,
        normal_write_capabilities=app.normal_write_capabilities,
    )
    replay = SharedIdentityBatchRunner(cold, Forbidden(), config).run(viewer, (trigger,))
    assert replay.replayed and replay.acknowledged
    assert model.calls == 1
    after = cold.object_states.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    assert tuple(entry.entry_version_id for entry in after.current.active_entries) == before
