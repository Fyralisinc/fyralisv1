"""Native legacy composition -> gateway -> native code rollback, without new state writers."""

import json

from fyralis.app.gateway_runtime import bind_whatsapp_application
from fyralis.app.whatsapp_questions import WhatsAppQuestionWorkerV1
from tests.app.test_whatsapp_conversation_reset import harness
from tests.product.test_pilot_journey_boundaries import scene as scene
from tests.support.whatsapp_workspace_delivery import confirm_recorded_outputs


def test_legacy_pending_staged_ambiguous_adoption_and_native_rollback_keep_ids_bytes_and_single_owner(
    scene, connection_factory
):
    env = harness(scene, connection_factory)
    message = env.admit("legacy-pending-adoption", "What does Atlas need?")
    original = env.row(message)
    assert original["status"] == "received" and not scene.author.turns
    legacy = env.worker()  # Exact existing native composition, no gateway binding.
    claimed = legacy.store.claim(owner="quiescing-native-owner", limit=1)
    assert [row["event_id"] for row in claimed] == [message.event_id]

    def adopted_worker():
        store = env.links()
        binding = bind_whatsapp_application(
            env.app,
            env.principal,
            installation_id=message.installation_id,
            installation_generation=message.installation_generation,
            sender_reference="e" * 64,
        )
        binding.bind_delivery(store, env.publisher)
        return WhatsAppQuestionWorkerV1(
            store,
            env.app.questions,
            env.publisher,
            env.principal,
            clock=legacy.clock,
            application=binding,
            delivery=binding,
            trusted_sender_identity_digest="e" * 64,
        )

    candidate = adopted_worker()
    assert candidate.run_once(limit=1) == 0  # Native lease prevents competing writers.
    assert not env.publisher.outputs and not scene.author.turns
    legacy.store.release(claimed[0], owner="quiescing-native-owner")
    assert candidate.run_once(limit=1) == 1
    staged = env.row(message)
    assert staged["status"] == "reply_prepared"
    native_id = staged["product_ask_request_id"]
    bytes_before = json.dumps(staged["reply_payload"], sort_keys=True)
    calls = len(scene.author.turns)
    assert calls == 2

    # Code rollback uses the original native public worker/store against the
    # same schema, IDs and retained bytes. No state conversion or replayed Ask.
    assert env.worker().run_once(limit=1) == 1
    published = env.row(message)
    assert published["status"] == "reply_published"
    assert json.dumps(published["reply_payload"], sort_keys=True) == bytes_before
    assert len(scene.author.turns) == calls
    confirm_recorded_outputs(connection_factory, env.publisher, state="ambiguous")
    outputs = len(env.publisher.outputs)

    # Re-adoption retains physical uncertainty; neither new nor rollback code
    # recontacts the model or retries an unknown external send.
    assert adopted_worker().run_once(limit=1) == 0
    assert env.worker().run_once(limit=1) == 0
    env.admit("legacy-pending-adoption", "What does Atlas need?", at=message.received_at)
    assert adopted_worker().run_once(limit=1) == 0
    retained = env.row(message)
    for key in (
        "event_id",
        "product_ask_request_id",
        "body_digest",
        "principal_digest",
        "authority_cutoff_at",
        "workspace_context",
        "reply_payload",
    ):
        assert retained[key] == published[key]
    assert retained["product_ask_request_id"] == native_id
    assert len(env.publisher.outputs) == outputs and len(scene.author.turns) == calls
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT state FROM connector_runtime.whatsapp_gateway_ack_deliveries WHERE tenant_id=%s AND event_id=%s",
            (str(env.principal.tenant_id), message.event_id),
        ).fetchall() == [("ambiguous",)]
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.product_ask_requests WHERE tenant_id=%s AND request_id=%s",
            (str(env.principal.tenant_id), "product-ask:" + native_id),
        ).fetchone() == (1,)
    assert original["authority_cutoff_at"] == retained["authority_cutoff_at"]
