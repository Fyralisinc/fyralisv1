"""Focused synthetic scheduling/trace qualification; no provider/model dependencies."""

import hashlib
from datetime import timedelta
from itertools import product
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.connectors.erp_synthetic.normalization import normalize_erp_synthetic_raw_page_v1
from fyralis.connectors.erp_synthetic.scheduling import ErpCountersV1, capture_trace_v1
from fyralis.connectors.erp_synthetic.synthetic import SyntheticCorpus
from fyralis.connectors.runtime import (
    AcquisitionCaptureAttemptV1,
    AcquisitionCaptureResultV1,
    AcquisitionCursorV1,
    AcquisitionLaneV1,
    AcquisitionLeaseV1,
    DurableDeliveryReceiptV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deliver_raw_message_v1,
)
from tests.support.erp_synthetic import NOW, ROOT, QueueConsumer, installation


@pytest.fixture
def trace_input():
    current = installation()
    entry = next(
        e
        for e in SyntheticCorpus(ROOT / "semantic.manifest.json").entries
        if e["company_id"] == str(current.tenant_id)
        and e["resource_kind"] == "parties"
        and e["sequence"] == 0
    )
    command = RawCaptureCommandV3(
        tenant_id=current.tenant_id,
        source_instance_id=current.source_instance_id,
        connector_installation_id=current.connector_installation_id,
        installation_generation=1,
        capture_id=entry["capture_id"],
        captured_at=NOW,
        ingress_kind="erp_synthetic_poll",
        resource_kind="parties",
        resource_id="parties",
        stream_name="fyralis.v1.raw.erp_synthetic",
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    raw = (ROOT / entry["path"]).read_bytes()
    receipt = capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=1, raw_response=raw, raw_digest=hashlib.sha256(raw).hexdigest()
        ),
        objects=objects,
        broker=broker,
    )
    identity = current.model_dump(
        include={
            "tenant_id",
            "source_instance_id",
            "connector_installation_id",
            "installation_generation",
        }
    )
    lease = AcquisitionLeaseV1(
        **identity,
        resource_id="parties",
        lane=AcquisitionLaneV1.LIVE,
        owner_id="fabricated-worker",
        lease_token=SecretStr("MUST-NOT-APPEAR"),
        fencing_token=3,
        expires_at=NOW + timedelta(minutes=1),
    )
    result = AcquisitionCaptureResultV1(
        attempt=AcquisitionCaptureAttemptV1(
            **identity,
            resource_id="parties",
            lane=AcquisitionLaneV1.LIVE,
            capture_id=entry["capture_id"],
            page_digest=entry["raw_sha256"],
            cursor_before=entry["cursor_before"],
            cursor_after=entry["cursor_after"],
            cursor_version_before=0,
            cycle_complete=False,
            next_eligible_at=NOW,
            command_digest="a" * 64,
            status="complete",
            receipt=receipt,
        ),
        receipt=receipt,
        cursor=AcquisitionCursorV1(
            **identity,
            resource_id="parties",
            lane=AcquisitionLaneV1.LIVE,
            cursor_value=entry["cursor_after"],
            cursor_version=1,
            cycle_complete=False,
            next_eligible_at=NOW,
        ),
    )
    outputs = InMemoryNormalizationBroker()
    delivery = RawDeliveryV1(
        stream_name=receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[0],
    )
    normalization = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=outputs,
        offsets=QueueConsumer([]),
        normalizer=normalize_erp_synthetic_raw_page_v1,
    )
    published = normalization.publish_receipts[0]
    durable = DurableDeliveryReceiptV1(
        stream_name=published.stream_name,
        partition=published.partition,
        offset=published.offset,
        message_digest=published.message_digest,
        outcome="EVIDENCE_STORED_PENDING_GROUNDING",
    )
    return result, lease, normalization, durable


def test_trace_verifies_complete_content_free_coordinate_chain(trace_input):
    result, lease, normalization, durable = trace_input
    trace = capture_trace_v1(
        result, lease, normalization=normalization, durable_receipts=(durable,)
    )
    assert trace.lease_fencing_token == 3 and trace.raw_offset == 0
    assert trace.capture_id == result.receipt.capture_id
    assert trace.normalization.publish_receipts[0].message_digest == durable.message_digest
    wire = trace.model_dump_json()
    assert (
        "MUST-NOT-APPEAR" not in wire and "Fabricated Party" not in wire and "opaque:" not in wire
    )


@pytest.mark.parametrize(
    "mutation", ["generation", "resource", "raw_digest", "output_digest", "duplicate_receipt"]
)
def test_trace_rejects_unrelated_or_duplicate_receipts(trace_input, mutation):
    result, lease, normalization, durable = trace_input
    durables = (durable,)
    if mutation == "generation":
        lease = lease.model_copy(update={"installation_generation": 2})
    elif mutation == "resource":
        lease = lease.model_copy(update={"resource_id": "products"})
    elif mutation == "raw_digest":
        normalization = normalization.model_copy(update={"raw_message_digest": "f" * 64})
    elif mutation == "output_digest":
        durable = durable.model_copy(update={"message_digest": "f" * 64})
        durables = (durable,)
    else:
        durables = (durable, durable)
    with pytest.raises(ValueError):
        capture_trace_v1(result, lease, normalization=normalization, durable_receipts=durables)


def test_metric_label_catalog_is_bounded_and_rejects_payload_identity():
    counters = ErpCountersV1()
    for resource, lane, outcome in product(
        ("parties", "products", "invoices", "inventory_movements"),
        ("live", "backfill"),
        (
            "captured",
            "retry_scheduled",
            "action_required",
            "deferred",
            "normalized",
            "control",
            "dlq",
            "canonical_complete",
        ),
    ):
        counters.record(resource, lane, outcome)
    assert len(counters.snapshot()) == 64
    with pytest.raises(ValueError):
        counters.record("synthetic_company_a", "live", "captured")
    with pytest.raises(ValueError):
        counters.record("parties", "live", "Fabricated Party")
    assert len(counters.snapshot()) == 64


@pytest.fixture
def budget_setup(connection_factory):
    from fyralis.connectors.erp_synthetic import (
        ErpBoundsV1,
        ErpCloudExecutorV1,
        SyntheticErpService,
    )
    from fyralis.connectors.runtime import PostgresAcquisitionState
    from tests.support.erp_synthetic import register

    current = register(connection_factory, ("synthetic_company_a",))[0]
    state = PostgresAcquisitionState(connection_factory)
    resource = state.registered_resource(
        current, resource_id="parties", lane=AcquisitionLaneV1.LIVE
    )
    corpus = SyntheticCorpus(ROOT / "semantic.manifest.json")
    clock = [NOW]
    with SyntheticErpService(corpus) as service:
        objects = InMemoryRawObjectStore()
        executor = ErpCloudExecutorV1(
            state,
            current,
            "synthetic_company_a",
            "parties",
            service.endpoint,
            corpus,
            lambda: "fabricated-synthetic_company_a",
            objects,
            objects,
            InMemoryRawBroker(),
            lambda: clock[0],
            bounds=ErpBoundsV1(timeout_seconds=0.03),
        )
        yield executor, resource, service, clock


def budget_count(connect, current):
    with connect() as connection:
        return connection.execute(
            "SELECT provider_attempts_for_cursor FROM connector_runtime.ingestion_resources WHERE tenant_id=%s AND resource_id='parties'",
            (current.tenant_id,),
        ).fetchone()[0]


def test_durable_reservation_concurrency_allows_only_three_and_pauses(
    budget_setup, connection_factory
):
    from concurrent.futures import ThreadPoolExecutor

    from fyralis.connectors.runtime import AcquisitionStateConflict

    executor, resource, service, _clock = budget_setup
    lease = executor.state.acquire_next_lease(
        executor.installation,
        owner_id="reservation-proof",
        now=NOW,
        ttl=timedelta(minutes=1),
        resource_id="parties",
    )

    def reserve(_):
        try:
            return executor.state.reserve_provider_attempt(
                executor.installation, lease, expected_cursor_version=0, now=NOW
            )
        except AcquisitionStateConflict:
            return None

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(reserve, range(6)))
    assert sorted(i for i in results if i is not None) == [1, 2, 3]
    assert budget_count(connection_factory, executor.installation) == 3 and service.reads == 0
    assert executor.state.operator_events(executor.installation)[-1].event_kind == "pause"
    assert executor.state.cursor(executor.installation, resource).cursor_version == 0


@pytest.mark.parametrize("invalid", ["expired", "cursor", "authority"])
def test_invalid_reservation_consumes_no_slot(budget_setup, connection_factory, invalid):
    from fyralis.connectors.runtime import AcquisitionStateConflict

    executor, _resource, _service, _clock = budget_setup
    lease = executor.state.acquire_next_lease(
        executor.installation,
        owner_id="invalid-reservation",
        now=NOW,
        ttl=timedelta(seconds=1),
        resource_id="parties",
    )
    if invalid == "authority":
        with connection_factory() as connection:
            connection.execute(
                "UPDATE connector_runtime.ingestion_installations SET authority_digest=repeat('f',64)"
            )
    with pytest.raises(AcquisitionStateConflict):
        executor.state.reserve_provider_attempt(
            executor.installation,
            lease,
            expected_cursor_version=1 if invalid == "cursor" else 0,
            now=NOW + timedelta(seconds=2) if invalid == "expired" else NOW,
        )
    assert budget_count(connection_factory, executor.installation) == 0


def test_successful_cas_resets_but_completed_duplicate_preserves_next_cursor_budget(
    budget_setup, connection_factory
):
    executor, _resource, service, _clock = budget_setup
    result = executor.process_one()
    assert service.reads == 1 and budget_count(connection_factory, executor.installation) == 0
    lease = executor.state.acquire_next_lease(
        executor.installation,
        owner_id="next-cursor-reservation",
        now=NOW,
        ttl=timedelta(minutes=1),
        resource_id="parties",
    )
    assert (
        executor.state.reserve_provider_attempt(
            executor.installation, lease, expected_cursor_version=1, now=NOW
        )
        == 1
    )
    repeated = executor.state.advance_cursor(
        executor.installation, lease, result.attempt.capture_id, now=NOW
    )
    assert repeated.receipt == result.receipt and repeated.cursor.cursor_version == 1
    assert budget_count(connection_factory, executor.installation) == 1
    executor.state.release_lease(executor.installation, lease, now=NOW)
    assert (
        executor.process_one().cursor.cursor_version == 2
        and budget_count(connection_factory, executor.installation) == 0
    )


def restart_status(database_url):
    import json
    import os
    import subprocess
    import sys

    environment = os.environ.copy()
    environment["ERP_OWNED_TEST_DATABASE_URL"] = database_url
    script = """
import json,os,psycopg
from tests.support.erp_synthetic import installation,ROOT,NOW
from fyralis.connectors.erp_synthetic import ErpCloudExecutorV1,SyntheticCorpus
from fyralis.connectors.erp_synthetic.scheduling import ErpSchedulingPolicyV1
from fyralis.connectors.runtime import PostgresAcquisitionState,InMemoryRawObjectStore,InMemoryRawBroker
state=PostgresAcquisitionState(lambda:psycopg.connect(os.environ['ERP_OWNED_TEST_DATABASE_URL']))
objects=InMemoryRawObjectStore()
executor=ErpCloudExecutorV1(state,installation(),'synthetic_company_a','parties','http://127.0.0.1:1/page',SyntheticCorpus(ROOT/'semantic.manifest.json'),lambda:(_ for _ in ()).throw(AssertionError('paused restart must not resolve credential')),objects,objects,InMemoryRawBroker(),lambda:NOW)
print(json.dumps({'status':ErpSchedulingPolicyV1().step(executor).status}))
"""
    return json.loads(
        subprocess.run(
            [sys.executable, "-c", script],
            env=environment,
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        ).stdout
    )["status"]


def test_transient_budget_survives_restart_exhausts_and_explicit_correction_completes(
    budget_setup, connection_factory, postgres_database_url
):
    from fyralis.connectors.erp_synthetic.scheduling import ErpSchedulingPolicyV1

    executor, resource, service, clock = budget_setup
    service.fault = "outage"
    policy = ErpSchedulingPolicyV1()
    for ordinal, delay in ((1, 1), (2, 2), (3, 4)):
        outcome = policy.step(executor)
        assert outcome.condition.reserved_attempt == ordinal
        assert outcome.condition.next_eligible_at - clock[0] == timedelta(seconds=delay)
        assert outcome.status == ("action_required" if ordinal == 3 else "retry_scheduled")
        assert budget_count(connection_factory, executor.installation) == ordinal
        assert executor.state.cursor(executor.installation, resource).cursor_version == 0
        assert policy.step(executor).status == ("action_required" if ordinal == 3 else "deferred")
        assert service.reads == ordinal
        # A fresh scheduler has no local counter but native admissions remain authoritative.
        policy = ErpSchedulingPolicyV1()
        clock[0] += timedelta(seconds=delay)
    assert restart_status(postgres_database_url) == "action_required"
    service.fault = None
    executor.state.reset_erp_provider_attempt_budget(
        executor.installation,
        resource,
        operator_id="synthetic-test-operator",
        reason="explicit correction: fixture outage removed",
        now=clock[0],
    )
    outcome = policy.step(executor)
    assert outcome.status == "captured" and outcome.captured.cursor.cursor_version == 1
    assert service.reads == 4 and budget_count(connection_factory, executor.installation) == 0
    assert executor.state.operator_events(executor.installation)[-1].event_kind == "resume"


@pytest.mark.parametrize(
    "fault",
    ["rate_limit", "credential_expired", "malformed", "timeout", "terminal_denial", "outage"],
)
def test_each_typed_condition_corrects_through_native_custody(
    budget_setup, connection_factory, postgres_database_url, fault
):
    import os

    from fyralis.connectors.erp_synthetic.scheduling import ErpSchedulingPolicyV1
    from fyralis.connectors.runtime import (
        KafkaConfirmedPublisher,
        S3RawObjectStore,
        provision_ingestion_topics_v1,
    )
    from tests.support.erp_synthetic import kafka_config, s3_config

    if not os.environ.get("FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"):
        pytest.skip("isolated encrypted native infrastructure required; not qualification")
    executor, resource, service, clock = budget_setup
    config = kafka_config()
    provision_ingestion_topics_v1(config)
    with S3RawObjectStore(s3_config()) as objects:
        publisher = KafkaConfirmedPublisher(config)
        try:
            executor.objects = executor.reader = objects
            executor.broker = publisher
            policy = ErpSchedulingPolicyV1()
            service.fault = fault
            outcome = policy.step(executor)
            assert outcome.status in {"retry_scheduled", "action_required"}
            assert (
                service.reads == 1 and budget_count(connection_factory, executor.installation) == 1
            )
            assert executor.state.cursor(executor.installation, resource).cursor_version == 0
            if outcome.status == "action_required":
                assert restart_status(postgres_database_url) == "action_required"
            service.fault = None
            clock[0] = outcome.condition.next_eligible_at
            if outcome.status == "action_required":
                executor.state.reset_erp_provider_attempt_budget(
                    executor.installation,
                    resource,
                    operator_id="synthetic-test-operator",
                    reason=f"explicit correction: fabricated {fault} removed",
                    now=clock[0],
                )
            completed = policy.step(executor)
            assert completed.status == "captured" and completed.captured.cursor.cursor_version == 1
            assert (
                objects.read(completed.captured.receipt.object_receipt.object_key)
                == (ROOT / "semantic/synthetic_company_a/parties-000.json").read_bytes()
            )
            assert (
                completed.captured.receipt.broker_receipt.message_digest
                == completed.captured.receipt.raw_message_digest
            )
            assert (
                service.reads == 2 and budget_count(connection_factory, executor.installation) == 0
            )
            assert completed.trace.lease_fencing_token >= 1
            receipt_path = os.environ.get("FYRALIS_ERP_C15_PROOF_RECEIPT")
            if receipt_path:
                import json
                from pathlib import Path

                path = Path(receipt_path)
                proof = (
                    json.loads(path.read_text())
                    if path.exists()
                    else {"schema_version": "erp-c15-native-correction-v1", "cases": []}
                )
                proof["cases"].append(
                    {
                        "fixture_fault": fault,
                        "failure_kind": outcome.condition.failure_kind,
                        "condition": outcome.status,
                        "reserved_failure_attempt": outcome.condition.reserved_attempt,
                        "failed_cursor_unchanged": True,
                        "explicit_correction": True,
                        "completed_cursor_version": 1,
                        "provider_reads": service.reads,
                        "final_provider_attempts_for_cursor": 0,
                        "trace": completed.trace.model_dump(mode="json"),
                        "models_called": 0,
                    }
                )
                path.write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")
        finally:
            publisher.close()


def test_stale_exhaustion_and_failure_after_same_lease_cas_do_not_pause_next_cursor(
    budget_setup, connection_factory
):
    from fyralis.connectors.erp_synthetic import decode_page
    from fyralis.connectors.runtime import AcquisitionStateConflict

    executor, _resource, _service, _clock = budget_setup
    lease = executor.state.acquire_next_lease(
        executor.installation,
        owner_id="same-lease-cas",
        now=NOW,
        ttl=timedelta(minutes=1),
        resource_id="parties",
    )
    for expected in (1, 2, 3):
        assert (
            executor.state.reserve_provider_attempt(
                executor.installation, lease, expected_cursor_version=0, now=NOW
            )
            == expected
        )
    entry = executor.corpus.entry(
        "synthetic_company_a", "parties", "live", "opaque:synthetic_company_a:parties:000"
    )
    raw = (ROOT / entry["path"]).read_bytes()
    page = decode_page(
        raw,
        company_id="synthetic_company_a",
        resource_kind="parties",
        cursor_before=entry["cursor_before"],
        installation_generation=1,
        bounds=executor.bounds,
    )
    command = RawCaptureCommandV3(
        tenant_id=executor.installation.tenant_id,
        source_instance_id=executor.installation.source_instance_id,
        connector_installation_id=executor.installation.connector_installation_id,
        installation_generation=1,
        capture_id=entry["capture_id"],
        captured_at=NOW,
        ingress_kind="erp_synthetic_poll",
        resource_kind="parties",
        resource_id="parties",
        stream_name="fyralis.v1.raw.erp_synthetic",
    )
    assert (
        executor.complete(
            lease,
            command,
            page,
            cursor_after=entry["cursor_after"],
            cycle_complete=False,
            next_eligible_at=NOW,
        ).cursor.cursor_version
        == 1
    )
    with pytest.raises(AcquisitionStateConflict, match="cursor"):
        executor.state.reserve_provider_attempt(
            executor.installation, lease, expected_cursor_version=0, now=NOW
        )
    with pytest.raises(AcquisitionStateConflict, match="cursor attempt"):
        executor.state.apply_erp_provider_failure(
            executor.installation,
            lease,
            expected_cursor_version=0,
            expected_attempt_count=3,
            next_eligible_at=NOW + timedelta(seconds=4),
            action_required=True,
            rate_limited=False,
            reason="stale fabricated failure",
            now=NOW,
        )
    assert executor.state.operator_events(executor.installation) == ()
    assert budget_count(connection_factory, executor.installation) == 0
    assert (
        executor.state.reserve_provider_attempt(
            executor.installation, lease, expected_cursor_version=1, now=NOW
        )
        == 1
    )


def test_provider_budget_survives_fresh_process_reservations(
    budget_setup, connection_factory, postgres_database_url
):
    import json
    import os
    import subprocess
    import sys

    executor, resource, service, _clock = budget_setup
    lease = executor.state.acquire_next_lease(
        executor.installation,
        owner_id="fresh-process-budget",
        now=NOW,
        ttl=timedelta(minutes=1),
        resource_id="parties",
    )
    assert (
        executor.state.reserve_provider_attempt(
            executor.installation, lease, expected_cursor_version=0, now=NOW
        )
        == 1
    )
    environment = os.environ.copy()
    environment["ERP_OWNED_TEST_DATABASE_URL"] = postgres_database_url
    wire = lease.model_dump(mode="json")
    wire["lease_token"] = lease.lease_token.get_secret_value()
    environment["ERP_OWNED_TEST_LEASE"] = json.dumps(wire)
    script = """
import json,os,psycopg
from tests.support.erp_synthetic import installation,NOW
from fyralis.connectors.runtime import PostgresAcquisitionState,AcquisitionLeaseV1,AcquisitionStateConflict
state=PostgresAcquisitionState(lambda:psycopg.connect(os.environ['ERP_OWNED_TEST_DATABASE_URL']))
lease=AcquisitionLeaseV1.model_validate_json(os.environ['ERP_OWNED_TEST_LEASE'])
try: print(json.dumps({'reserved':state.reserve_provider_attempt(installation(),lease,expected_cursor_version=0,now=NOW)}))
except AcquisitionStateConflict: print(json.dumps({'action_required':True}))
"""

    def child():
        return json.loads(
            subprocess.run(
                [sys.executable, "-c", script],
                env=environment,
                capture_output=True,
                text=True,
                check=True,
                timeout=20,
            ).stdout
        )

    assert child() == {"reserved": 2}
    assert child() == {"reserved": 3}
    assert child() == {"action_required": True}
    assert budget_count(connection_factory, executor.installation) == 3 and service.reads == 0
    assert executor.state.cursor(executor.installation, resource).cursor_version == 0
    assert executor.state.operator_events(executor.installation)[-1].event_kind == "pause"


def test_budget_migration_upgrades_seeded_prior_native_schema_idempotently(
    empty_postgres_database_url,
):
    # This is a real prior schema, not a rollback/drop of the candidate's column.
    from pathlib import Path

    import psycopg

    migrations = Path(__file__).parents[2] / "migrations" / "connector_runtime"
    with psycopg.connect(empty_postgres_database_url) as connection:
        connection.execute("CREATE SCHEMA connector_runtime")
        connection.execute((migrations / "002_ingestion_acquisition.sql").read_text())
        connection.execute(
            """INSERT INTO connector_runtime.ingestion_installations
            (tenant_id,source_instance_id,connector_installation_id,installation_generation,source_type,authority_digest,
            credential_reference,enabled,max_concurrent_leases,updated_at) VALUES
            ('synthetic_company_a','erp_synthetic:synthetic_company_a','prior-native',1,'erp_synthetic',%s,'secret://fabricated/prior',true,2,%s)""",
            ("a" * 64, NOW),
        )
        connection.execute(
            """INSERT INTO connector_runtime.ingestion_resources
            (tenant_id,source_instance_id,connector_installation_id,installation_generation,resource_id,lane,enabled,
            cursor_value,cursor_version,next_eligible_at,updated_at) VALUES
            ('synthetic_company_a','erp_synthetic:synthetic_company_a','prior-native',1,'parties','live',true,'retained-prior-cursor',7,%s,%s)""",
            (NOW, NOW),
        )
        for _ in range(2):
            connection.execute((migrations / "057_erp_provider_attempt_budget.sql").read_text())
        assert connection.execute(
            "SELECT cursor_value,cursor_version,provider_attempts_for_cursor FROM connector_runtime.ingestion_resources"
        ).fetchone() == ("retained-prior-cursor", 7, 0)
        with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
            connection.execute(
                "UPDATE connector_runtime.ingestion_resources SET provider_attempts_for_cursor=4"
            )
        assert connection.execute(
            "SELECT provider_attempts_for_cursor FROM connector_runtime.ingestion_resources"
        ).fetchone() == (0,)


def test_other_resource_reserves_while_same_installation_provider_guard_is_held(budget_setup):
    import threading

    executor, _resource, _service, _clock = budget_setup
    state = executor.state
    current = executor.installation
    first = state.acquire_next_lease(
        current,
        owner_id="held-resource-a",
        now=NOW,
        ttl=timedelta(minutes=1),
        resource_id="parties",
    )
    second = state.acquire_next_lease(
        current,
        owner_id="parallel-resource-b",
        now=NOW,
        ttl=timedelta(minutes=1),
        resource_id="products",
    )
    finished = threading.Event()
    results = []
    errors = []

    def reserve_second():
        try:
            results.append(
                state.reserve_provider_attempt(current, second, expected_cursor_version=0, now=NOW)
            )
        except Exception as error:
            errors.append(type(error).__name__)
        finally:
            finished.set()

    with state.guard_leased_io(current, first, clock=lambda: NOW):
        thread = threading.Thread(target=reserve_second)
        thread.start()
        assert finished.wait(1), "ordinary reservation blocked behind unrelated held provider guard"
        assert results == [1] and errors == []
    thread.join(3)
    state.release_lease(current, first, now=NOW)
    state.release_lease(current, second, now=NOW)
