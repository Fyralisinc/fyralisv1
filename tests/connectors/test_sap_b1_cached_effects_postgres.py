"""Fresh native fences must precede effects from every registered SAP authority."""

import json
from dataclasses import replace

import pytest

from fyralis.app import sap_b1_authority as authority_owner
from fyralis.app.sap_b1_ingestion_capability import sap_b1_evidence_registration_v1
from fyralis.connectors.runtime import RawDeliveryV1, deserialize_raw_capture_message
from fyralis.connectors.sap_b1.extraction_v2 import encode_native_extraction_v2
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER, sap_b1_real_authority_digest
from fyralis.connectors.sap_b1.types import FINAL_CURSOR
from fyralis.evidence import EvidenceLedger
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.ingestion.outcomes import NormalizedDeliveryV1
from tests.connectors.test_sap_b1_acquisition_postgres import NOW, Native, alternate_executor
from tests.connectors.test_sap_b1_normalization import authority_and_descriptor
from tests.connectors.test_sap_b1_real_contracts import profile
from tests.connectors.test_sap_b1_real_extraction import records

pytest_plugins = ["tests.connectors.test_sap_b1_acquisition_postgres"]
pytestmark = pytest.mark.postgres
VERSIONS = ("service_layer", "database-v1", "di_api-v1", "database-v2", "di_api-v2")


@pytest.fixture(autouse=True)
def cached_database_identity(connection_factory):
    with connection_factory() as connection:
        name, oid = connection.execute(
            "SELECT datname,oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    print("CACHED_EFFECT_DATABASE " + json.dumps({"name": name, "oid": oid}))


def prepared(native, version):
    if version == "service_layer":
        native.raw = b'{"value":[{"ItemCode":"A","ItemName":"literal cached-authority probe"}]}'
        return native.executor()
    method, generation = version.rsplit("-", 1)
    if generation == "v1":
        return alternate_executor(native, method)[0]
    config = REAL_CONFIG_ADAPTER.validate_python(profile(method))
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": sap_b1_real_authority_digest(config),
            "credential_reference": config.credential_ref,
        }
    )
    native.advance_generation()
    page = encode_native_extraction_v2(config, records("Items"), "", FINAL_CURSOR, True)

    def read(before, check):
        check()
        assert before == ""
        native.calls.append("v2-page")
        return page

    return replace(native.executor(), config=config, alternate_page_reader=read)


def captured_delivery(native, executor, offset, *, observe=True):
    capture = executor.process_one(resource_id=native.resource.resource_id)
    raw = native.objects.read(capture.receipt.object_receipt.object_key)
    wire = native.broker.messages[-1]
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.sap_b1", partition=0, offset=offset, message=wire
    )
    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): (
            executor.config,
        )
    }
    output = SapB1RawNormalizerV1(bindings)(deserialize_raw_capture_message(wire), raw, delivery)[0]
    envelope = deserialize_normalized_envelope(output.payload)
    _, descriptor = authority_and_descriptor(envelope)
    EvidenceLedger(native.connect).register_source(descriptor)
    registration = sap_b1_evidence_registration_v1(
        native.connect,
        (native.installation,),
        authority_connect=native.connect,
        clock=lambda: NOW,
        bindings=bindings,
    )
    authority = registration.authority_loader(envelope.authority_assertion)
    if observe:
        registration.authority_observer(envelope, authority)
    canonical = NormalizedDeliveryV1(
        cluster_id="cached-native-effects",
        stream_name="fyralis.v1.normalized.sap_b1",
        partition=0,
        offset=offset,
        envelope_bytes=output.payload,
    )
    return registration, authority, descriptor, envelope, canonical


@pytest.mark.parametrize("version", VERSIONS)
@pytest.mark.parametrize("withdrawal", ("pause", "resource", "generation"))
def test_cached_authority_cannot_publish_after_native_withdrawal_then_correction(
    native: Native, version, withdrawal, monkeypatch
):
    executor = prepared(native, version)
    registration, authority, descriptor, envelope, delivery = captured_delivery(native, executor, 0)
    if withdrawal == "pause":
        native.state.set_paused(
            native.installation,
            paused=True,
            operator_id="fixture",
            reason="cached probe pause",
            now=NOW,
        )
    elif withdrawal == "resource":
        authority_owner.set_sap_b1_collection_access_v1(
            native.connect,
            native.installation,
            resource="Items",
            enabled=False,
            operator_id="fixture",
            reason="cached probe withdrawal",
            now=NOW,
        )
    else:
        native.advance_generation()
    observer_metadata_attempts = []
    original = authority_owner.AuthorizationCoordinator

    def metadata_attempt(*args, **kwargs):
        observer_metadata_attempts.append("metadata-owner")
        raise AssertionError("cached observer reached metadata effects")

    monkeypatch.setattr(authority_owner, "AuthorizationCoordinator", metadata_attempt)
    try:
        authority_owner.observe_sap_b1_authority_v1(native.connect, envelope, authority)
        observer_denial = None
    except Exception as error:
        observer_denial = type(error).__name__
    monkeypatch.setattr(authority_owner, "AuthorizationCoordinator", original)
    try:
        outcome = registration.coordinator(delivery, authority, descriptor)
        coordinator_denial = getattr(outcome, "outcome", type(outcome).__name__)
    except Exception as error:
        coordinator_denial = type(error).__name__
    with native.connect() as connection:
        evidence = connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0]
    print(
        "CACHED_EFFECT_OBSERVATION "
        + json.dumps(
            {
                "version": version,
                "withdrawal": withdrawal,
                "observer_denial": observer_denial,
                "observer_metadata_attempts": observer_metadata_attempts,
                "coordinator_result": coordinator_denial,
                "evidence_rows": evidence,
            }
        )
    )
    assert evidence == 0
    assert observer_denial == "PermissionError" and observer_metadata_attempts == []
    assert coordinator_denial in ("PermissionError", "QUARANTINED")
    if withdrawal == "pause":
        native.state.set_paused(
            native.installation,
            paused=False,
            operator_id="fixture",
            reason="explicit corrected resume",
            now=NOW,
        )
    elif withdrawal == "resource":
        authority_owner.set_sap_b1_collection_access_v1(
            native.connect,
            native.installation,
            resource="Items",
            enabled=True,
            operator_id="fixture",
            reason="explicit corrected grant",
            now=NOW,
        )
    if withdrawal == "generation":
        fresh_executor = replace(executor, installation=native.installation)
        registration, authority, descriptor, envelope, delivery = captured_delivery(
            native, fresh_executor, 1
        )
    else:
        authority = registration.authority_loader(envelope.authority_assertion)
        registration.authority_observer(envelope, authority)
    corrected = registration.coordinator(delivery, authority, descriptor)
    assert corrected.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert registration.coordinator(delivery, authority, descriptor) == corrected
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)


def test_effect_guard_and_fresh_scope_work_with_select_only_read_only_authority(native: Native):
    import uuid

    from psycopg import errors, sql

    from fyralis.connectors.runtime.acquisition import guard_acquisition_effects_v1

    role = "sap_effect_reader_" + uuid.uuid4().hex[:12]
    with native.connect() as connection:
        connection.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
        oid = connection.execute("SELECT oid FROM pg_roles WHERE rolname=%s", (role,)).fetchone()[0]
        connection.execute(
            sql.SQL("GRANT USAGE ON SCHEMA connector_runtime TO {}").format(sql.Identifier(role))
        )
        connection.execute(
            sql.SQL(
                "GRANT SELECT ON connector_runtime.ingestion_installations,connector_runtime.ingestion_resources TO {}"
            ).format(sql.Identifier(role))
        )
    print("CACHED_EFFECT_ROLE " + json.dumps({"name": role, "oid": oid}))

    def authority_connect():
        connection = native.connect()
        connection.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(role)))
        connection.execute(
            "SELECT set_config('fyralis.tenant_id', %s, false)",
            (str(native.installation.tenant_id),),
        )
        connection.commit()
        connection.read_only = True
        return connection

    try:
        with authority_connect() as connection:
            assert connection.execute(
                "SELECT current_user,has_table_privilege(current_user,'connector_runtime.ingestion_installations','SELECT'),has_table_privilege(current_user,'connector_runtime.ingestion_installations','UPDATE')"
            ).fetchone() == (role, True, False)
            assert connection.execute("SHOW transaction_read_only").fetchone() == ("on",)
        with guard_acquisition_effects_v1(authority_connect, native.installation):
            authority = authority_owner.current_sap_b1_authority_v1(
                authority_connect, native.installation
            )
            assert authority.allowed_resources == ("Items",)
        with (
            pytest.raises((errors.InsufficientPrivilege, errors.ReadOnlySqlTransaction)),
            authority_connect() as connection,
        ):
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET enabled=enabled"
            )
    finally:
        with native.connect() as connection:
            assert connection.execute(
                "SELECT oid FROM pg_roles WHERE rolname=%s", (role,)
            ).fetchone() == (oid,)
            connection.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
            assert (
                connection.execute("SELECT oid FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
                is None
            )


def test_queued_pause_waits_for_canonical_effect_then_queued_reader_rechecks(
    native: Native, monkeypatch
):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    from fyralis.connectors.runtime import PostgresAcquisitionState

    executor = prepared(native, "service_layer")
    registration, authority, descriptor, envelope, delivery = captured_delivery(native, executor, 0)
    entered, release = threading.Event(), threading.Event()
    writer_pids, reader_pids = [], []
    original_append = EvidenceLedger.append

    def append(self, *args, **kwargs):
        entered.set()
        assert release.wait(10), "bounded canonical barrier expired"
        return original_append(self, *args, **kwargs)

    monkeypatch.setattr(EvidenceLedger, "append", append)

    def timed_connection(pids):
        connection = native.connect()
        pids.append(connection.info.backend_pid)
        connection.execute("SET lock_timeout='5s'")
        connection.commit()
        return connection

    writer = PostgresAcquisitionState(lambda: timed_connection(writer_pids))
    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): (
            executor.config,
        )
    }
    second = sap_b1_evidence_registration_v1(
        native.connect,
        (native.installation,),
        authority_connect=lambda: timed_connection(reader_pids),
        clock=lambda: NOW,
        bindings=bindings,
    )

    def queued(pids):
        end = time.monotonic() + 4
        while time.monotonic() < end:
            if pids:
                with native.connect() as connection:
                    if connection.execute(
                        "SELECT 1 FROM pg_locks WHERE pid=%s AND locktype='advisory' AND NOT granted",
                        (pids[0],),
                    ).fetchone():
                        return
            time.sleep(0.01)
        raise AssertionError("expected actual queued advisory lock")

    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="sap-effect-proof") as pool:
        first = pool.submit(registration.coordinator, delivery, authority, descriptor)
        try:
            assert entered.wait(4), "canonical writer did not enter shared effect guard"
            paused = pool.submit(
                writer.set_paused,
                native.installation,
                paused=True,
                operator_id="fixture",
                reason="queued native pause",
                now=NOW,
            )
            queued(writer_pids)
            blocked = pool.submit(second.coordinator, delivery, authority, descriptor)
            queued(reader_pids)
            assert not paused.done() and not blocked.done()
        finally:
            release.set()
        assert first.result(timeout=6).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert paused.result(timeout=6) is None
        with pytest.raises(PermissionError):
            blocked.result(timeout=6)
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="fixture",
        reason="explicit corrected resume",
        now=NOW,
    )
    fresh = registration.authority_loader(envelope.authority_assertion)
    assert (
        registration.coordinator(delivery, fresh, descriptor).outcome
        == "EVIDENCE_STORED_PENDING_GROUNDING"
    )


def test_cleanup_pause_waits_for_existing_effect_guard_then_preserves_custody(
    native: Native, monkeypatch
):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    from fyralis.connectors import guard_acquisition_effects_v1
    from fyralis.connectors.runtime import PostgresAcquisitionState
    from fyralis.connectors.sap_b1 import acquisition

    native.raw = b'{"value":[{"ItemCode":"cleanup","ItemName":"literal retained page"}]}'
    original = acquisition.read_page

    def cleanup(*args, **kwargs):
        return replace(original(*args, **kwargs), session_cleanup_required=True)

    monkeypatch.setattr(acquisition, "read_page", cleanup)
    receipt_ready = threading.Event()
    pids = []

    def connect():
        connection = native.connect()
        pids.append(connection.info.backend_pid)
        return connection

    def stage(value):
        if value == "receipt_persisted":
            receipt_ready.set()

    executor = replace(
        native.executor(), state=PostgresAcquisitionState(connect), after_stage=stage
    )
    queued = False
    with ThreadPoolExecutor(max_workers=1) as pool:
        with guard_acquisition_effects_v1(native.connect, native.installation):
            future = pool.submit(executor.process_one, resource_id=native.resource.resource_id)
            assert receipt_ready.wait(4), "custody boundary did not complete"
            end = time.monotonic() + 2
            while time.monotonic() < end:
                with native.connect() as connection:
                    waiting = connection.execute(
                        "SELECT 1 FROM pg_locks WHERE pid=ANY(%s) AND locktype='advisory' AND NOT granted",
                        (pids,),
                    ).fetchone()
                if waiting:
                    queued = True
                    break
                if future.done():
                    break
                time.sleep(0.01)
            print(
                "CACHED_CLEANUP_OBSERVATION "
                + json.dumps(
                    {
                        "exclusive_writer_queued": queued,
                        "completed_while_shared_guard": future.done(),
                    }
                )
            )
        capture = future.result(timeout=5)
    assert queued, "cleanup pause bypassed the active publication effect guard"
    assert capture.cursor.cursor_version == 1
    assert capture.attempt.provider_condition == "sap_session_cleanup_required"
    assert native.objects.write_count == native.broker.publish_count == 1
    with native.connect() as connection:
        assert connection.execute(
            "SELECT paused FROM connector_runtime.ingestion_installations WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone() == (True,)
    before = list(native.calls)
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="fixture",
        reason="external session cleanup explicitly completed",
        now=NOW,
    )
    assert native.executor().process_one(resource_id=native.resource.resource_id) is None
    assert native.calls == before


@pytest.mark.parametrize("version", ("service_layer", "database-v2"))
def test_worker_pause_after_canonical_before_observer_recovers_retained_delivery_to_app(
    native: Native, version, monkeypatch
):
    from fyralis.app.evidence_coordinator import (
        EvidenceCoordinatorWorker,
        PostgresPipelineDeliveryStore,
        StaticEvidenceCapabilityRegistry,
    )
    from fyralis.foundation import FrozenClock
    from tests.app.test_evidence_coordinator_worker import FakeConsumer
    from tests.deployment.test_sap_b1_demo import demo

    executor = prepared(native, version)
    registration, _authority, _descriptor, envelope, canonical = captured_delivery(
        native, executor, 0, observe=False
    )
    retained = RawDeliveryV1(
        stream_name=canonical.stream_name,
        partition=canonical.partition,
        offset=canonical.offset,
        message=canonical.envelope_bytes,
    )
    paused = []

    def commit_then_pause(*args):
        result = registration.coordinator(*args)
        if not paused:
            native.state.set_paused(
                native.installation,
                paused=True,
                operator_id="fixture",
                reason="pause after canonical receipt before observer",
                now=NOW,
            )
            paused.append(result)
        return result

    patched = replace(registration, coordinator=commit_then_pause)
    registry = StaticEvidenceCapabilityRegistry((patched,))
    first_consumer = FakeConsumer([retained])
    first = EvidenceCoordinatorWorker(
        first_consumer,
        registry,
        PostgresPipelineDeliveryStore(native.connect, clock=lambda: NOW),
        canonical.cluster_id,
    )
    with pytest.raises(PermissionError):
        first.process_one()
    assert first_consumer.commits == [] and len(paused) == 1
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.normalized_delivery_receipts WHERE evidence_id IS NOT NULL"
        ).fetchone() == (1,)
        for table in (
            "installation_authorization_heads",
            "scope_authorization_heads",
            "primary_lifecycle_heads",
            "item_lifecycle_heads",
        ):
            assert connection.execute("SELECT count(*) FROM ingestion." + table).fetchone() == (0,)
    calls = list(native.calls)

    def forbidden(*args, **kwargs):
        raise AssertionError(
            "canonical retained-delivery recovery cannot read source or raw objects"
        )

    monkeypatch.setattr(native.objects, "read", forbidden)
    from fyralis.connectors.sap_b1 import acquisition

    monkeypatch.setattr(acquisition, "read_page", forbidden)
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="fixture",
        reason="explicit corrected worker resume",
        now=NOW,
    )
    retry_consumer = FakeConsumer([retained])
    retry = EvidenceCoordinatorWorker(
        retry_consumer,
        registry,
        PostgresPipelineDeliveryStore(native.connect, clock=lambda: NOW),
        canonical.cluster_id,
    )
    recovered = retry.process_one()
    assert recovered == paused[0] and len(retry_consumer.commits) == 1
    assert native.calls == calls
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.normalized_delivery_receipts WHERE evidence_id IS NOT NULL"
        ).fetchone() == (1,)
    clock = FrozenClock(NOW)
    grounded = demo.ground_pending(native.connect, native.installation, clock=clock)
    app = demo.read_existing_app(native.connect, native.installation, clock=clock)
    assert len(grounded["decisions"]) == 1
    assert [o["candidate"]["content"] for o in app["originals"]] == [envelope.root.payload.content]
    assert app["outbox_consumed"] is False and app["observed_handoff"]["tenant_semantic_runs"] == 0
    assert native.calls == calls
