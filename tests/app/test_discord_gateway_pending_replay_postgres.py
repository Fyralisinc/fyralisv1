"""Actual source publication-before-cursor race, retained raw consumer and exact recovery."""

from datetime import timedelta

import pytest

from fyralis.app.discord_gateway_ingestion import PersistedDiscordGatewayRawNormalizerV1
from fyralis.app.raw_normalizer import (
    RawNormalizerRegistrationV1,
    RawNormalizerWorker,
    StaticRawNormalizerRegistry,
)
from fyralis.connectors.http import SourceMalformedResponse
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.app.test_discord_gateway_ingestion_postgres import gateway, native
from tests.app.test_discord_gateway_runtime_postgres import dispatch
from tests.app.test_source_onboarding_discord_runtime import GUILD, _message
from tests.connectors.test_chat_native_transport import NOW


@pytest.mark.postgres
@pytest.mark.parametrize("stage", ["prepared", "custody_recorded"])
def test_gateway_pending_publication_holds_same_raw_consumer_then_exact_completion_succeeds(
    tmp_path, monkeypatch, stage
):
    with native(tmp_path) as n:
        g = gateway(n)
        method = "record_custody" if stage == "prepared" else "advance_cursor"
        original = getattr(n.state, method)

        def interrupt(*args, **kwargs):
            raise RuntimeError("synthetic after-publication before-cursor crash")

        monkeypatch.setattr(n.state, method, interrupt)
        with pytest.raises(RuntimeError, match="synthetic"):
            dispatch(
                g,
                {
                    "op": 0,
                    "t": "MESSAGE_CREATE",
                    "s": 2,
                    "d": {
                        **_message(timestamp=(NOW - timedelta(hours=1)).isoformat()),
                        "guild_id": GUILD,
                    },
                },
                0.2,
            )
        wire = n.raw_broker.messages[-1]
        message = deserialize_raw_capture_message(wire)
        with n.source() as c:
            assert c.execute(
                "SELECT status FROM connector_runtime.raw_capture_attempts WHERE capture_id=%s",
                (message.capture_id,),
            ).fetchone() == (stage,)

        class Retained:
            def __init__(self):
                self.delivery = RawDeliveryV1(
                    stream_name=message.stream_name, partition=0, offset=2, message=wire
                )
                self.position = 0
                self.commits = []

            def poll(self):
                return self.delivery if self.position == 0 else None

            def commit(self, receipt):
                self.commits.append(receipt)
                self.position += 1

            def retry_uncommitted(self, delivery):
                assert self.position == 0 and not self.commits and delivery == self.delivery

        consumer = Retained()
        broker = InMemoryNormalizationBroker()
        worker = RawNormalizerWorker(
            consumer=consumer,
            objects=n.objects,
            broker=broker,
            registry=StaticRawNormalizerRegistry(
                (
                    RawNormalizerRegistrationV1(
                        source="discord",
                        ingress_kinds=frozenset({"discord_gateway"}),
                        normalizer=PersistedDiscordGatewayRawNormalizerV1(
                            read_connect=n.source,
                            load_current=n.current,
                            credential_reference=n.installation.credential_reference,
                        ),
                    ),
                )
            ),
        )
        exact = consumer.delivery
        # A forged frame that merely names a known pending capture never gets a retry hold.
        for field, value in (
            ("tenant_id", "foreign"),
            ("installation_generation", 99),
            ("captured_at", message.captured_at + timedelta(microseconds=1)),
        ):
            forged = message.model_copy(update={field: value})
            forged_delivery = exact.model_copy(
                update={"message": forged.model_dump_json().encode()}
            )
            with pytest.raises(SourceMalformedResponse):
                worker.registry.resolve(exact).normalizer(
                    forged, n.objects.read(message.object_key), forged_delivery
                )
            assert consumer.position == 0 and not consumer.commits and not broker.messages
        consumer.delivery = exact
        assert worker.process_one() is None
        assert consumer.position == 0 and not consumer.commits and not broker.messages
        monkeypatch.setattr(n.state, method, original)
        g.recover(now=NOW + timedelta(seconds=1))
        # The same retained original delivery succeeds, even if source replay republished it.
        result = worker.process_one()
        assert result is not None and consumer.position == 1 and len(consumer.commits) == 1
        assert len(broker.messages) == 1
        output = broker.messages[0]
        assert output.stream_name == "fyralis.v1.normalized.discord"
        assert (
            deserialize_normalized_envelope(output.payload).root.normalized_at
            == message.captured_at
        )
        g.close(now=NOW + timedelta(seconds=2))
