"""Gateway binding under native SAP slots, custody, canonical and authorized app reads."""

import json
import subprocess
import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from fyralis.app.sap_b1_runtime import (
    build_sap_b1_evidence_worker_v1,
    build_sap_b1_raw_worker_v1,
)
from fyralis.app.sap_b1_source_composition import authority_digest
from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    InMemoryNormalizationBroker,
    RawDeliveryV1,
)
from fyralis.connectors.sap_b1 import acquisition
from fyralis.connectors.sap_b1.extraction_v2 import encode_native_extraction_v2
from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.service_layer import decode_page
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1ConfigV1, SapB1Failure
from fyralis.foundation import FrozenClock
from fyralis.gateway.contracts.shared import InstallationIdentity
from fyralis.gateway.contracts.source import SourceOperation
from fyralis.gateway.core import GatewayCore
from fyralis.gateway.registry import TrustedRegistry
from fyralis.ingestion.gateway_application import bind_sap_b1_source_executors

# Keep both historical source-upgrade witnesses in the current SAP source gate.
from tests.app.test_erp_synthetic_authority_postgres import (
    test_synthetic_guard_forward_migration_preserves_old_body_and_invoker as test_synthetic_guard_forward_migration_preserves_old_body_and_invoker,
)
from tests.app.test_sap_b1_resource_access_postgres import (
    test_resource_audit_forward_upgrade_and_reapply_preserves_old_events as test_resource_audit_forward_upgrade_and_reapply_preserves_old_events,
)
from tests.connectors.test_sap_b1_acquisition_postgres import NOW, Native
from tests.connectors.test_sap_b1_acquisition_postgres import native as native
from tests.connectors.test_sap_b1_real_contracts import profile
from tests.connectors.test_sap_b1_real_extraction import records
from tests.deployment.test_sap_b1_app_flow_postgres import assert_native_app_controls
from tests.deployment.test_sap_b1_demo import demo
from tests.deployment.test_sap_b1_runtime import local_boundaries as local_boundaries
from tests.support.sap_b1_native import QueueConsumer
from tests.support.sap_b1_simulator import fixture_records

RESOURCES = ("Items", "BusinessPartners", "Orders", "Invoices")


def test_retained_foreground_sync_calls_source_application_and_native_cycle_once(
    tmp_path, monkeypatch
):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from fyralis_sap_b1 import SapB1SourceAdapter

    from fyralis.connectors import SapB1CloudExecutorV1
    from fyralis.connectors.runtime import AcquisitionLaneV1, AcquisitionResourceV1
    from fyralis.gateway.ports.application import SourceApplicationPort
    from fyralis.ingestion.gateway_application import SapB1IngestionApplication
    from tests.support.sap_b1_native import config, installation

    # This assignment is also checked by the scoped strict production mypy gate.
    application: SourceApplicationPort[SapB1CloudExecutorV1] = SapB1IngestionApplication()
    assert application is not None
    root = tmp_path / "retained-sync"
    root.mkdir()
    selected, current = config(), installation()
    resource = AcquisitionResourceV1(
        tenant_id=current.tenant_id,
        source_instance_id=current.source_instance_id,
        connector_installation_id=current.connector_installation_id,
        installation_generation=1,
        resource_id="Items:live",
        lane=AcquisitionLaneV1.LIVE,
    )
    for key, value in {
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_ERP_TLS_CA": "/fabricated/ca.pem",
    }.items():
        monkeypatch.setenv(key, value)
    demo.write_json(
        root / "runtime-environment.json",
        {
            "FYRALIS_THINK_ENABLED": "false",
            "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
            "FYRALIS_ERP_TLS_CA": "/fabricated/ca.pem",
        },
    )
    demo.write_json(root / "private.json", {"database_dsn": "never-connected"})
    monkeypatch.setattr(
        demo,
        "demo_bindings",
        lambda _: (
            current,
            {
                (str(current.tenant_id), str(current.source_instance_id)): (selected,),
            },
        ),
    )
    monkeypatch.setattr(demo, "native_pipeline", lambda *args, **kwargs: nullcontext(object()))
    monkeypatch.setattr(
        "fyralis.connectors.runtime.S3RawObjectStore", lambda _: nullcontext(object())
    )
    monkeypatch.setattr(
        "fyralis.connectors.runtime.KafkaConfirmedPublisher",
        lambda _: SimpleNamespace(close=lambda: None),
    )
    fake_state = SimpleNamespace(
        registered_resources=lambda _: (resource,),
        cursor=lambda *args: SimpleNamespace(cycle_complete=False),
    )
    monkeypatch.setattr("fyralis.connectors.runtime.PostgresAcquisitionState", lambda _: fake_state)
    monkeypatch.setattr("tests.support.erp_synthetic.kafka_config", lambda: object())
    monkeypatch.setattr("tests.support.erp_synthetic.s3_config", lambda: object())
    monkeypatch.setattr("ssl.create_default_context", lambda **kwargs: None)
    calls = []
    monkeypatch.setattr(demo, "drain_sync_deliveries", lambda *args: calls.append("delivery"))
    monkeypatch.setattr(demo, "ground_pending", lambda *args: calls.append("grounding"))
    native_port_read = SapB1SourceAdapter.read

    def port_read(self, operation, check):
        calls.append("plugin")
        return native_port_read(self, operation, check)

    monkeypatch.setattr(SapB1SourceAdapter, "read", port_read)
    monkeypatch.setattr(
        acquisition,
        "read_page",
        lambda *args, **kwargs: decode_page(selected, b'{"value":[{"ItemCode":"literal"}]}'),
    )

    def native_cycle(self, **kwargs):
        calls.append("native-cycle")
        assert kwargs == {"resource_id": "Items:live", "start_new_cycle": False}
        assert self.fresh_page_reader is not None
        assert self.fresh_page_reader("", lambda: None).records == ({"ItemCode": "literal"},)
        return SimpleNamespace(cursor=SimpleNamespace(cycle_complete=True))

    monkeypatch.setattr(SapB1CloudExecutorV1, "process_one", native_cycle)
    result = demo.run_sync(root, cycles=1, interval_seconds=0)
    assert result["state"] == "complete" and result["cycles"] == result["pages"] == 1
    assert calls == ["delivery", "grounding", "native-cycle", "plugin", "delivery", "grounding"]
    assert not result["think_execution"] and not result["outbox_consumed"]


def test_source_port_refuses_unfenced_calls_and_closed_profile_corrects():
    from fyralis_sap_b1 import SapB1SourceAdapter, source_profile

    config = SapB1ConfigV1(
        service_root="https://fixture.invalid/b1s/v1", company_db="FIXTURE_ALPHA", resource="Items"
    )
    identity = InstallationIdentity("tenant", "installed", 1)
    calls = []

    def reader(cursor, check):
        check()
        calls.append(cursor)
        return decode_page(config, b'{"value":[{"ItemCode":"literal","ItemName":"Confirm"}]}')

    adapter = SapB1SourceAdapter(identity, "opaque-source", ((config, reader),))
    registry = TrustedRegistry()
    core = GatewayCore(registry)
    binding = registry.source(identity, adapter)
    forged = SourceOperation(identity, adapter.method, adapter.profile, {"cursor": ""})
    with pytest.raises(PermissionError, match="active native"):
        core.read(binding, forged, lambda: None)
    with pytest.raises(ValueError, match="Unsupported"):
        source_profile(object())
    with pytest.raises(ValueError, match="profiles differ"):
        SapB1SourceAdapter(identity, "opaque-source", ((config, reader), (config, reader)))
    with pytest.raises(ValueError, match="profiles differ"):
        SapB1SourceAdapter(
            identity,
            "opaque-source",
            ((config, reader), (config.model_copy(update={"company_db": "OTHER"}), reader)),
        )
    native_read = adapter.native_reader(core, binding, config)
    with pytest.raises(PermissionError, match="withdrawn"):
        native_read("", lambda: (_ for _ in ()).throw(PermissionError("withdrawn")))
    assert calls == []
    page = native_read("", lambda: None)
    assert page.records[0]["ItemName"] == "Confirm" and calls == [""]
    with pytest.raises(PermissionError, match="active native"):
        core.read(binding, forged, lambda: None)
    assert calls == [""]


def test_cold_source_import_needs_no_vendor_clients():
    root = Path(__file__).resolve().parents[2]
    script = "\n".join(
        [
            "import sys",
            f"sys.path[:0] = {[str(root / 'src'), str(root / 'plugins/sap_b1/python/src')]!r}",
            "import fyralis_sap_b1",
            "import fyralis.app.source_gateway_runtime",
            "import fyralis.app.sap_b1_runtime",
            "blocked = {'pyodbc', 'hdbcli', 'win32com', 'comtypes', 'clr'}",
            "assert not blocked.intersection(name.split('.')[0] for name in sys.modules)",
            f"assert fyralis_sap_b1.__file__.startswith({str(root / 'plugins/sap_b1/python/src')!r})",
        ]
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", script], cwd="/tmp", text=True, capture_output=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("method", ["service_layer", "database", "di_api"])
def test_configured_source_runtime_uses_selected_plugin_callback(
    tmp_path, monkeypatch, local_boundaries, method
):
    from fyralis_sap_b1 import SapB1SourceAdapter

    from fyralis.app import sap_b1_runtime as runtime
    from fyralis.app import sap_b1_source_composition as composition
    from fyralis.app.commands import RuntimeRole
    from tests.deployment.test_sap_b1_runtime import approved_file, environment, real_public_file

    if method == "service_layer":
        public, secret = approved_file(tmp_path)
    else:
        public = real_public_file(tmp_path, method)
        secret = tmp_path / "mounted-secret.json"
    seen = []
    original = SapB1SourceAdapter.read

    def plugin_read(self, operation, check):
        seen.append((operation.method, operation.native_operation.config.resource))
        result = original(self, operation, check)
        with pytest.raises(PermissionError, match="active native"):
            original(self, operation, check)
        return result

    monkeypatch.setattr(SapB1SourceAdapter, "read", plugin_read)

    def source(config, cursor, resolve, *, check_authority, **kwargs):
        check_authority()
        if method == "service_layer":
            return decode_page(config, b'{"value":[{"ItemCode":"literal"}]}')
        return encode_native_extraction_v2(config, records(config.resource), "", FINAL_CURSOR, True)

    monkeypatch.setattr(composition, "read_source_page", source)
    monkeypatch.setattr(
        acquisition,
        "read_page",
        lambda config, cursor, resolve, *args, check_authority: source(
            config, cursor, resolve, check_authority=check_authority
        ),
    )

    def capture(self, **kwargs):
        self._validate()
        assert self.fresh_page_reader is not None
        return self.fresh_page_reader("", lambda: None)

    monkeypatch.setattr(acquisition.SapB1CloudExecutorV1, "process_one", capture)
    adapter_file = tmp_path / "adapter.json"
    adapter_file.write_text("{}")  # Optional transport boundary above owns its explicit test fake.
    process = runtime.compose_configured_sap_b1_role_process(
        RuntimeRole.POLL_BACKFILL,
        environment(RuntimeRole.POLL_BACKFILL),
        config_path=str(public),
        credential_file=str(secret),
        ca_file=None,
        adapter_file=str(adapter_file),
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    try:
        count = 1 if method == "service_layer" else 4
        for _ in range(count):
            assert process.runtime.process_one().cycle_complete
        assert seen == [(method, resource) for resource in RESOURCES[:count]]
    finally:
        process.close()


@pytest.mark.postgres
@pytest.mark.parametrize("mutation", ["metadata", "trailing_bytes", "accounting"])
def test_service_layer_plugin_exact_bytes_and_explicit_successor_correction(
    native: Native, monkeypatch, mutation
):
    valid = decode_page(
        native.config, '{"value":[{"ItemCode":"literal","ItemName":"सामग्री"}]}'.encode()
    )
    calls = []
    corrected = False

    def read(*args, check_authority, **kwargs):
        check_authority()
        calls.append("page")
        if corrected:
            return valid
        if mutation == "metadata":
            return replace(valid, raw_digest="f" * 64, cursor_after="forged", cycle_complete=False)
        if mutation == "trailing_bytes":
            return replace(valid, raw_response=valid.raw_response + b"{}")
        return replace(
            valid, physical_contacts=4, login_contacts=1, read_contacts=2, logout_contacts=1
        )

    monkeypatch.setattr(acquisition, "read_page", read)
    (executor,) = bind_sap_b1_source_executors((native.executor(),))
    if mutation == "metadata":
        capture = executor.process_one(resource_id="Items:live")
        assert capture.cursor.cycle_complete
        assert capture.attempt.page_digest == valid.raw_digest
    else:
        with pytest.raises(SapB1Failure):
            executor.process_one(resource_id="Items:live")
        assert native.cursor_version() == 0 and native.slot() == 1
        assert native.objects.write_count == native.broker.publish_count == 0
        corrected = True
        with pytest.raises(AcquisitionStateConflict, match="approve successor generation"):
            executor.process_one(resource_id="Items:live")
        assert calls == ["page"]
        native.advance_generation()
        (successor,) = bind_sap_b1_source_executors((native.executor(),))
        capture = successor.process_one(resource_id="Items:live")
        assert capture.cursor.cycle_complete and capture.attempt.page_digest == valid.raw_digest
        assert calls == ["page", "page"]
    assert native.objects.write_count == native.broker.publish_count == 1


@pytest.mark.postgres
@pytest.mark.parametrize("method", ["service_layer", "database", "di_api"])
def test_source_plugin_four_resources_native_recovery_canonical_grounding_app(
    native: Native, method, monkeypatch
):
    if method == "service_layer":
        configs = tuple(native.config.model_copy(update={"resource": r}) for r in RESOURCES)
    else:
        configs = tuple(REAL_CONFIG_ADAPTER.validate_python(profile(method, r)) for r in RESOURCES)
        native.installation = native.installation.model_copy(
            update={
                "authority_digest": authority_digest(configs[0]),
                "credential_reference": configs[0].credential_ref,
            }
        )
        native.advance_generation()
    pages, executors = {}, []
    calls = []

    def forbidden(*_):
        raise AssertionError("retained receipt must not read provider, credentials or object")

    def sl_read(config, cursor, resolve, context, bounds, *, check_authority):
        check_authority()
        calls.append(config.resource)
        # Fake provider bytes pass through the existing exact Service Layer decoder.
        return decode_page(config, pages[config.resource].raw_response, bounds)

    monkeypatch.setattr(acquisition, "read_page", sl_read)
    for config in configs:
        resource = native.resource.model_copy(update={"resource_id": config.resource + ":live"})
        native.state.register_resource(resource, now=NOW)
        if method == "service_layer":
            raw = json.dumps(
                {"value": [fixture_records("FIXTURE_ALPHA", config.resource)[0]]},
                ensure_ascii=False,
            ).encode()
            pages[config.resource] = decode_page(config, raw)
        else:
            pages[config.resource] = encode_native_extraction_v2(
                config, records(config.resource), "", FINAL_CURSOR, True
            )

        def alternate(cursor, check, config=config):
            check()
            calls.append(config.resource)
            assert cursor == ""
            # Callback metadata cannot replace progress derived from retained bytes.
            return replace(pages[config.resource], cursor_after="forged", cycle_complete=False)

        executors.append(
            replace(
                native.executor(),
                config=config,
                resolve_credential=forbidden,
                alternate_page_reader=alternate if method != "service_layer" else None,
            )
        )
    bound = bind_sap_b1_source_executors(tuple(executors))
    with pytest.raises(ValueError, match="already bound"):
        bind_sap_b1_source_executors(bound)

    def crash(stage):
        if stage == "receipt_persisted":
            raise RuntimeError("gateway receipt crash")

    with pytest.raises(RuntimeError, match="gateway receipt crash"):
        replace(bound[0], after_stage=crash).process_one(resource_id="Items:live")
    assert calls == ["Items"]
    native.state.set_paused(
        native.installation, paused=True, operator_id="test", reason="withdraw", now=NOW
    )
    recovery = replace(
        bound[0],
        fresh_page_reader=forbidden,
        alternate_page_reader=forbidden,
        reader=type("NoRead", (), {"read": staticmethod(forbidden)})(),
        clock=lambda: NOW + timedelta(seconds=61),
    )
    with pytest.raises(AcquisitionStateConflict):
        recovery.process_one(resource_id="Items:live")
    native.state.set_paused(
        native.installation, paused=False, operator_id="test", reason="corrected", now=NOW
    )
    capture = recovery.process_one(resource_id="Items:live")
    assert capture.cursor.cycle_complete and capture.cursor.cursor_version == 1
    for executor in bound[1:]:
        result = executor.process_one(resource_id=executor.config.resource + ":live")
        assert result.cursor.cycle_complete and result.cursor.cursor_version == 1
    assert calls == list(RESOURCES)
    assert native.objects.write_count == native.broker.publish_count == 4

    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): configs
    }
    normalized = InMemoryNormalizationBroker()
    raw_consumer = QueueConsumer(
        [
            RawDeliveryV1(stream_name="fyralis.v1.raw.sap_b1", partition=0, offset=i, message=wire)
            for i, wire in enumerate(native.broker.messages)
        ]
    )
    raw_worker = build_sap_b1_raw_worker_v1(
        bindings=bindings,
        consumer=raw_consumer,
        objects=native.objects,
        broker=normalized,
        broker_for_delivery=lambda _: normalized,
    )
    assert len(raw_worker.run_bounded(max_messages=4)) == 4
    consumer = QueueConsumer(
        [
            RawDeliveryV1(
                stream_name=message.stream_name, partition=0, offset=i, message=message.payload
            )
            for i, message in enumerate(normalized.messages)
        ]
    )
    worker = build_sap_b1_evidence_worker_v1(
        connect=native.connect,
        authority_connect=native.connect,
        installations=(native.installation,),
        consumer=consumer,
        cluster_id="gateway-source-offline",
        clock=lambda: NOW,
        bindings=bindings,
    )
    count = sum(len(page.records) for page in pages.values())
    outcomes = worker.run_bounded(max_messages=count)
    assert len(outcomes) == count
    assert all(result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING" for result in outcomes)
    clock = FrozenClock(NOW)
    demo.ground_existing(native.connect, native.installation, clock=clock)
    originals = demo.read_existing_app(native.connect, native.installation, clock=clock)[
        "originals"
    ]
    assert len(originals) == count
    assert {dict(item["candidate"]["attributes"])["sap_b1_resource"] for item in originals} == set(
        RESOURCES
    )
    assert_native_app_controls(native.connect, native.installation, clock=clock)
    assert calls == list(RESOURCES)


def test_uncomposed_sap_adapter_requires_explicit_correction_then_durable_replay(native: Native):
    """No implicit connector import; the same exact normalized bytes can be corrected."""
    from fyralis.app.sap_b1_ingestion_capability import sap_b1_evidence_registration_v1
    from fyralis.connectors import (
        RawDeliveryV1,
        SapB1RawNormalizerV1,
        adapt_sap_b1_snapshot_v1,
        deserialize_raw_capture_message,
    )
    from fyralis.evidence import EvidenceLedger
    from fyralis.ingestion import (
        IngestionCoordinator,
        IngestionCoordinatorError,
        NormalizedDeliveryV1,
        deserialize_normalized_envelope,
    )
    from tests.connectors.test_sap_b1_acquisition_postgres import alternate_executor
    from tests.connectors.test_sap_b1_normalization import authority_and_descriptor

    executor, page = alternate_executor(native, "database")
    executor.process_one(resource_id="Items:live")
    raw = RawDeliveryV1(
        stream_name="fyralis.v1.raw.sap_b1",
        partition=0,
        offset=1,
        message=native.broker.messages[0],
    )
    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): (
            executor.config,
        )
    }
    outputs = SapB1RawNormalizerV1(bindings)(
        deserialize_raw_capture_message(raw.message), page.raw_response, raw
    )
    envelope = deserialize_normalized_envelope(outputs[0].payload)
    _, descriptor = authority_and_descriptor(envelope)
    ledger = EvidenceLedger(native.connect)
    ledger.register_source(descriptor)
    registration = sap_b1_evidence_registration_v1(
        native.connect,
        (native.installation,),
        authority_connect=native.connect,
        clock=lambda: NOW,
        bindings=bindings,
    )
    authority = registration.authority_loader(envelope.authority_assertion)
    registration.authority_observer(envelope, authority)
    delivery = NormalizedDeliveryV1(
        cluster_id="explicit-adapter-fixture",
        stream_name="fyralis.v1.normalized.sap_b1",
        partition=0,
        offset=1,
        envelope_bytes=outputs[0].payload,
    )
    coordinator = IngestionCoordinator(
        native.connect,
        ledger,
        clock=lambda: NOW,
        accepted_normalizer_version=envelope.producer_versions.normalizer_version,
    )
    with pytest.raises(IngestionCoordinatorError, match="SAP snapshot adapter is not composed"):
        coordinator.coordinate_sap_b1_v1(
            delivery, authority=authority, active_descriptor=descriptor
        )
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.normalized_delivery_receipts"
        ).fetchone() == (0,)
    corrected = IngestionCoordinator(
        native.connect,
        ledger,
        clock=lambda: NOW,
        accepted_normalizer_version=envelope.producer_versions.normalizer_version,
        sap_b1_adapter=adapt_sap_b1_snapshot_v1,
    )
    outcome = corrected.coordinate_sap_b1_v1(
        delivery, authority=authority, active_descriptor=descriptor
    )
    assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    # Reconstruct the actual composition, not a manually retained callback, for cold replay.
    recovered = sap_b1_evidence_registration_v1(
        native.connect,
        (native.installation,),
        authority_connect=native.connect,
        clock=lambda: NOW,
        bindings=bindings,
    )
    assert recovered.coordinator(delivery, authority, descriptor) == outcome
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.normalized_delivery_receipts"
        ).fetchone() == (1,)
