"""Retry owns exactly one original position and never acknowledges it by seeking."""

from types import SimpleNamespace

import pytest

from fyralis.connectors.runtime import KafkaAdapterError, KafkaManualConsumer
from tests.connectors.test_kafka_runtime import FakeConsumedMessage, FakeConsumer, _config

TOPIC = "fyralis.v1.raw.discord"


class SeekClient(FakeConsumer):
    def __init__(self):
        super().__init__()
        self.seeks = []
        self.on_seek = lambda: None

    def seek(self, partition):
        self.seeks.append((partition.topic, partition.partition, partition.offset))
        self.on_seek()


def pending():
    client = SeekClient()
    consumer = KafkaManualConsumer(
        _config(), topics=(TOPIC,), group_id="synthetic-retry-ownership", consumer=client
    )
    partition = SimpleNamespace(topic=TOPIC, partition=0)
    client.on_assign(client, [partition])
    client.messages.append(FakeConsumedMessage(topic=TOPIC, offset=7, value=b"original"))
    delivery = consumer.poll()
    assert delivery is not None
    return client, consumer, partition, delivery


@pytest.mark.parametrize(
    "change", ["closed", "revoked", "reassigned", "two-pending", "other-partition-pending"]
)
def test_retry_rejects_lost_ownership_or_more_than_one_outstanding_position_before_seek(change):
    client, consumer, partition, delivery = pending()
    if change == "closed":
        consumer.close()
    elif change in {"revoked", "reassigned"}:
        client.on_revoke(client, [partition])
        if change == "reassigned":
            client.on_assign(client, [partition])
    elif change == "two-pending":
        client.messages.append(FakeConsumedMessage(topic=TOPIC, offset=8, value=b"next"))
        assert consumer.poll() is not None
    else:
        client.on_assign(client, [SimpleNamespace(topic=TOPIC, partition=1)])
        other = FakeConsumedMessage(topic=TOPIC, offset=0, value=b"other-partition")
        other._partition = 1
        client.messages.append(other)
        assert consumer.poll() is not None
    before = consumer.metrics().pending_deliveries
    with pytest.raises(KafkaAdapterError):
        consumer.retry_uncommitted(delivery)
    assert not client.seeks and not client.commits
    assert consumer.metrics().pending_deliveries == before


@pytest.mark.parametrize("changed", [{"message": b"changed"}, {"offset": 8}, {"partition": 1}])
def test_retry_requires_exact_original_offset_partition_and_wire(changed):
    client, consumer, _, delivery = pending()
    with pytest.raises(KafkaAdapterError):
        consumer.retry_uncommitted(delivery.model_copy(update=changed))
    assert not client.seeks and not client.commits
    assert consumer.metrics().pending_deliveries == 1


def test_failed_native_seek_preserves_pending_position_without_acknowledgment():
    client, consumer, _, delivery = pending()

    def fail():
        raise RuntimeError("synthetic native seek unavailable")

    client.on_seek = fail
    with pytest.raises(KafkaAdapterError, match="retry seek failed"):
        consumer.retry_uncommitted(delivery)
    assert client.seeks == [(TOPIC, 0, 7)] and not client.commits
    assert consumer.metrics().pending_deliveries == 1
    # An explicit retry after transport correction can seek the same original position.
    client.on_seek = lambda: None
    consumer.retry_uncommitted(delivery)
    assert client.seeks == [(TOPIC, 0, 7), (TOPIC, 0, 7)]
    assert consumer.metrics().pending_deliveries == 0 and not client.commits


@pytest.mark.parametrize("reassign", [False, True])
def test_retry_rechecks_assignment_after_seek_and_never_acknowledges_revoked_work(reassign):
    client, consumer, partition, delivery = pending()

    def change_owner():
        client.on_revoke(client, [partition])
        if reassign:
            client.on_assign(client, [partition])

    client.on_seek = change_owner
    with pytest.raises(KafkaAdapterError):
        consumer.retry_uncommitted(delivery)
    assert client.seeks == [(TOPIC, 0, 7)] and not client.commits
    assert consumer.metrics().pending_deliveries == 0
