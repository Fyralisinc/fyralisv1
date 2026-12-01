"""Known managed fencing never turns unknown authority or custody faults into acknowledgements."""

import pytest

from fyralis.app.notion_aggregate_worker import (
    NotionAggregateDeliveryStatusV1,
    NotionAggregateWorker,
    NotionInstallationFenced,
    NotionInstallationUnavailable,
    PostgresNotionAcquisitionInstallationLoader,
)
from fyralis.connectors.runtime import deserialize_raw_capture_message
from fyralis.ingestion import AuthorityAssertionV1
from tests.app.test_notion_aggregate_worker import _Capability, _Consumer, _delivery


def _raise(error):
    def fail(*_args):
        raise error

    return fail


@pytest.mark.parametrize(
    "kind,resource",
    [
        ("notion_page_metadata", "page/page-root/metadata"),
        ("notion_block_children", "page/page-root/depth/1/block/page-root"),
    ],
)
def test_managed_foreign_tenant_rejected_before_any_dependency_even_ignored_kinds(kind, resource):
    delivery = _delivery(resource_kind=kind, resource_id=resource)
    consumer = _Consumer(delivery)
    worker = NotionAggregateWorker(
        consumer,
        _raise(AssertionError("database accessed")),
        _Capability(),
        expected_tenant_id="different-configured-tenant",
    )
    with pytest.raises(NotionInstallationUnavailable, match="configured tenant"):
        worker.process_one()
    assert consumer.commits == []
    loader = PostgresNotionAcquisitionInstallationLoader(
        _raise(AssertionError("database accessed")),
        expected_tenant_id="different-configured-tenant",
    )
    message = deserialize_raw_capture_message(delivery.message)
    with pytest.raises(NotionInstallationUnavailable, match="configured tenant"):
        loader(
            AuthorityAssertionV1(
                tenant_id=message.tenant_id,
                source_instance_id=message.source_instance_id,
                connector_installation_id=message.connector_installation_id,
                installation_generation=message.installation_generation,
                source_type="notion",
            )
        )


def test_only_explicit_fence_with_verified_durable_receipt_can_ack():
    delivery = _delivery(
        resource_kind="notion_page_metadata", resource_id="page/page-root/metadata"
    )
    for error in (NotionInstallationUnavailable("unknown"), ValueError("malformed authority")):
        consumer = _Consumer(delivery)
        worker = NotionAggregateWorker(
            consumer,
            _raise(error),
            _Capability(),
            validate_fenced_delivery=_raise(AssertionError("receipt should not be read")),
        )
        with pytest.raises(type(error)):
            worker.process_one()
        assert consumer.commits == []
    consumer = _Consumer(delivery)
    worker = NotionAggregateWorker(
        consumer,
        _raise(NotionInstallationFenced("stale")),
        _Capability(),
        validate_fenced_delivery=_raise(ValueError("bad durable receipt")),
    )
    with pytest.raises(ValueError, match="bad durable receipt"):
        worker.process_one()
    assert consumer.commits == []
    verified = []
    capability = _Capability()
    consumer = _Consumer(delivery)
    worker = NotionAggregateWorker(
        consumer,
        _raise(NotionInstallationFenced("stale")),
        capability,
        validate_fenced_delivery=lambda raw, message: verified.append((raw, message.capture_id)),
    )
    assert worker.process_one().status is NotionAggregateDeliveryStatusV1.FENCED
    assert verified and capability.calls == []
    assert [item.outcome for item in consumer.commits] == ["NO_ROUTE_COMPLETE"]


def test_fenced_ack_failure_remains_retryable_after_restart():
    delivery = _delivery(
        resource_kind="notion_page_metadata", resource_id="page/page-root/metadata"
    )
    for fail_commit in (True, False):
        consumer = _Consumer(delivery, fail_commit=fail_commit)
        worker = NotionAggregateWorker(
            consumer,
            _raise(NotionInstallationFenced("inactive")),
            _Capability(),
            validate_fenced_delivery=lambda *_args: None,
        )
        if fail_commit:
            with pytest.raises(RuntimeError, match="acknowledgement failed"):
                worker.process_one()
            assert consumer.commits == []
        else:
            assert worker.process_one().status is NotionAggregateDeliveryStatusV1.FENCED
            assert len(consumer.commits) == 1


def test_concrete_managed_factory_binds_configured_tenant_before_database_or_objects(monkeypatch):
    from fyralis.app.commands import RuntimeRole
    from fyralis.app.ingestion_runtime import compose_concrete_notion_aggregate_role_process
    from tests.app.test_ingestion_concrete_runtime import (
        RUNTIME_CLOCK,
        _environment,
        _notion_aggregate_configuration,
    )

    delivery = _delivery(
        resource_kind="notion_block_children", resource_id="page/page-root/depth/1/block/page-root"
    )
    consumer = _Consumer(delivery)
    consumer.close = lambda: None
    consumer.check_ready = lambda: None

    class Database:
        def __init__(self, *_args, **kwargs):
            assert kwargs["tenant_id"] == _notion_aggregate_configuration().tenant_id

        def check_ready(self):
            pass

        def __call__(self):
            raise AssertionError("foreign delivery queried database")

    object_instances = []

    class Objects:
        def __init__(self, *_args):
            object_instances.append(self)

        def check_ready(self):
            pass

        def read(self, *_args):
            raise AssertionError("foreign delivery read raw body")

        def close(self):
            pass

    monkeypatch.setattr(
        "fyralis.app.ingestion_runtime.KafkaManualConsumer", lambda *_args, **_kwargs: consumer
    )
    monkeypatch.setattr("fyralis.app.ingestion_runtime.S3RawObjectStore", Objects)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.PostgresConnectionFactoryV1", Database)

    def loader(*args, **kwargs):
        # Legacy fenced PREPARED captures need this same verified raw reader after restart.
        assert kwargs["objects"] is object_instances[0]
        return PostgresNotionAcquisitionInstallationLoader(*args, **kwargs)

    monkeypatch.setattr(
        "fyralis.app.ingestion_runtime.PostgresNotionAcquisitionInstallationLoader", loader
    )
    capability = _Capability()
    capability.visibility_observer = None
    monkeypatch.setattr(
        "fyralis.app.ingestion_runtime.build_persisted_notion_aggregate_capability",
        lambda *_args, **_kwargs: capability,
    )
    process = compose_concrete_notion_aggregate_role_process(
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=True),
        configuration=_notion_aggregate_configuration(),
        raw_transport_password=lambda: "synthetic",
        database_url=lambda: "postgresql://synthetic@invalid/test",
        clock=RUNTIME_CLOCK,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    with pytest.raises(NotionInstallationUnavailable, match="configured tenant"):
        process.runtime.process_one()
    assert consumer.commits == [] and capability.calls == []
    process.run()
