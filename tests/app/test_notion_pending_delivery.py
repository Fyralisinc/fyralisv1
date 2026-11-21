"""The role idles on a held delivery; neither retry nor failed commit can poll past it."""

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateDeliveryStatusV1,
    NotionAggregateWorker,
    compose_notion_aggregate_role_process,
)
from fyralis.app.notion_visibility_observation import NotionCustodyPending
from tests.app.test_notion_aggregate_worker import _Capability, _Consumer, _delivery, _installation


class PendingObserver:
    def __init__(self):
        self.pending = True

    def validate_delivery(self, *_args, **_kwargs):
        if self.pending:
            raise NotionCustodyPending("known prepared receipt pending")

    def __call__(self, **_kwargs):
        return None


class Queue(_Consumer):
    def __init__(self, deliveries):
        super().__init__(deliveries[0])
        self.queue = list(deliveries)
        self.polls = 0

    def poll(self):
        self.polls += 1
        return self.queue.pop(0) if self.queue else None


def test_pending_holds_exact_delivery_then_successful_commit_allows_next_poll():
    first = _delivery(
        resource_kind="notion_page_metadata", resource_id="page/page-root/metadata", offset=4
    )
    second = _delivery(
        resource_kind="notion_page_metadata", resource_id="page/page-peer/metadata", offset=5
    )
    consumer = Queue([first, second])
    observer = PendingObserver()
    capability = _Capability()
    worker = NotionAggregateWorker(
        consumer, _installation, capability, visibility_observer=observer
    )
    assert worker.process_one().status is NotionAggregateDeliveryStatusV1.PENDING
    assert worker.process_one().status is NotionAggregateDeliveryStatusV1.PENDING
    assert consumer.polls == 1 and consumer.commits == [] and capability.calls == []
    observer.pending = False
    consumer.fail_commit = True
    with pytest.raises(RuntimeError, match="acknowledgement failed"):
        worker.process_one()
    assert consumer.polls == 1 and consumer.commits == []
    consumer.fail_commit = False
    assert worker.process_one().status is NotionAggregateDeliveryStatusV1.PROJECTED
    assert consumer.polls == 1 and [receipt.offset for receipt in consumer.commits] == [4]
    assert worker.process_one().status is NotionAggregateDeliveryStatusV1.PROJECTED
    assert consumer.polls == 2 and [receipt.offset for receipt in consumer.commits] == [4, 5]


def test_composed_pending_delivery_uses_existing_idle_wait_without_acknowledging():
    delivery = _delivery(
        resource_kind="notion_page_metadata", resource_id="page/page-root/metadata"
    )
    consumer = Queue([delivery])
    observer = PendingObserver()
    idle = []
    process = compose_notion_aggregate_role_process(
        {
            "FYRALIS_ROLE": RuntimeRole.EVIDENCE_COORDINATOR.value,
            "FYRALIS_RELEASE_VERSION": "0.1.0",
            "FYRALIS_ROLE_ENABLED": "true",
            "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
            "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
            "FYRALIS_THINK_ENABLED": "false",
            "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
        },
        consumer=consumer,
        installation_loader=_installation,
        capability=_Capability(),
        visibility_observer=observer,
        shutdown_requested=lambda: bool(idle),
        idle_wait=lambda: idle.append(True),
        readiness=lambda: True,
    )
    process.run()
    assert idle == [True] and consumer.polls == 1 and consumer.commits == []
