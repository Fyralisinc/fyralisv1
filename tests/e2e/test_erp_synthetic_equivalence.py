"""Matched semantic profiles: exact raw coordinates and complete normalized wire bytes.

Each node requires its own fresh native infrastructure invocation. These tests do not
compare normalized output after deleting lineage or export canonical business rows.
"""

from __future__ import annotations

import hashlib
import json
import os
import ssl
import time
import uuid
from collections import deque
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.app.erp_synthetic_poll_role import run_erp_synthetic_poll_role_v1
from fyralis.connectors.erp_synthetic import (
    ErpBoundsV1,
    ErpCloudExecutorV1,
    ErpProviderFailure,
    SyntheticCorpus,
    SyntheticErpService,
    read_page,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    PostgresAcquisitionState,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
)
from tests.support.erp_capacity import complete_native_workload, digest, retained_captures
from tests.support.erp_private_topology import PrivateErpTopology
from tests.support.erp_synthetic import ROOT, kafka_config, register, s3_config

COMPANIES = ("synthetic_company_a", "synthetic_company_b")
RESOURCES = ("inventory_movements", "invoices", "parties", "products")
REPOSITORY = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    not os.environ.get("FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"),
    reason="fresh isolated encrypted ERP infrastructure required; not qualification",
)


def publication_schedule(corpus):
    schedule = []
    for company in COMPANIES:
        pending = deque(RESOURCES)
        sequences = {resource: 0 for resource in RESOURCES}
        while pending:
            resource = pending.popleft()
            sequence = sequences[resource]
            entry = next(
                e
                for e in corpus.entries
                if (e["company_id"], e["resource_kind"], e["sequence"])
                == (company, resource, sequence)
            )
            schedule.append(
                {
                    "company_id": company,
                    "resource_kind": resource,
                    "sequence": sequence,
                    "capture_id": entry["capture_id"],
                    "captured_at": entry["captured_at"],
                }
            )
            sequences[resource] += 1
            if not entry["cycle_complete"]:
                pending.append(resource)
    assert len(schedule) == 28
    return schedule


def assert_fresh_raw_stream(config):
    from confluent_kafka import TopicPartition

    consumer = KafkaManualConsumer(
        config,
        topics=("fyralis.v1.raw.erp_synthetic",),
        group_id="erp-equivalence-fresh-" + uuid.uuid4().hex,
    )
    try:
        for partition in range(3):
            assert consumer._consumer.get_watermark_offsets(
                TopicPartition("fyralis.v1.raw.erp_synthetic", partition), timeout=5
            ) == (0, 0)
    finally:
        consumer.close()


def pins(corpus, installations):
    files = [
        "uv.lock",
        "pyproject.toml",
        "deploy/release/migrations.sha256",
        "deploy/release/database-access-v1.json",
        "deploy/local/erp-core/run.py",
        "src/fyralis/connectors/runtime/acquisition.py",
        "src/fyralis/connectors/runtime/custody.py",
        "src/fyralis/connectors/runtime/types.py",
        "src/fyralis/connectors/runtime/normalization.py",
        "src/fyralis/connectors/runtime/kafka.py",
        "src/fyralis/connectors/runtime/s3.py",
        "src/fyralis/connectors/erp_synthetic/acquisition.py",
        "src/fyralis/connectors/erp_synthetic/assignment.py",
        "src/fyralis/connectors/erp_synthetic/gateway.py",
        "src/fyralis/connectors/erp_synthetic/edge.py",
        "src/fyralis/connectors/erp_synthetic/spool.py",
        "src/fyralis/connectors/erp_synthetic/synthetic.py",
        "src/fyralis/connectors/erp_synthetic/normalization.py",
        "src/fyralis/ingestion/erp_synthetic.py",
        "src/fyralis/ingestion/types.py",
        "src/fyralis/ingestion/wire.py",
        "src/fyralis/ingestion/coordinator.py",
        "src/fyralis/evidence/postgres.py",
        "src/fyralis/app/erp_synthetic_authority.py",
        "src/fyralis/app/erp_synthetic_poll_role.py",
        "src/fyralis/app/worker.py",
        "src/fyralis/app/commands.py",
        "src/fyralis/app/authorization.py",
        "src/fyralis/app/raw_normalizer.py",
        "src/fyralis/app/evidence_coordinator.py",
        "src/fyralis/app/erp_synthetic_ingestion_capability.py",
        "tests/support/erp_capacity.py",
        "tests/support/erp_private_gateway_process.py",
        "tests/support/erp_private_topology.py",
        "tests/e2e/test_erp_synthetic_equivalence.py",
    ]
    return {
        "profile": "semantic",
        "companies": list(COMPANIES),
        "resources": list(RESOURCES),
        "topic_partitions": 3,
        "publication_order": "company-a-then-b/resource-fifo-round-robin-v1",
        "publication_schedule": publication_schedule(corpus),
        "publication_schedule_digest": digest(publication_schedule(corpus)),
        "manifest_sha256": hashlib.sha256(
            (ROOT / "semantic.manifest.json").read_bytes()
        ).hexdigest(),
        "page_schema_sha256": hashlib.sha256((ROOT / "page.schema.json").read_bytes()).hexdigest(),
        "installations": [
            {
                "tenant_id": str(i.tenant_id),
                "source_instance_id": str(i.source_instance_id),
                "connector_installation_id": i.connector_installation_id,
                "installation_generation": i.installation_generation,
                "authority_digest": i.authority_digest,
            }
            for i in installations
        ],
        "source_hashes": {
            name: hashlib.sha256((REPOSITORY / name).read_bytes()).hexdigest() for name in files
        },
    }


def profile_proof(stage, connect, installations, captures, objects, publisher, corpus, extra):
    expected = publication_schedule(corpus)
    by_capture = {capture.attempt.capture_id: capture for capture in captures}
    assert len(by_capture) == 28
    raw_coordinates = []
    for entry in expected:
        receipt = by_capture[entry["capture_id"]].receipt
        raw_coordinates.append(
            {
                "capture_id": entry["capture_id"],
                "partition": receipt.broker_receipt.partition,
                "offset": receipt.broker_receipt.offset,
                "raw_message_digest": receipt.raw_message_digest,
                "object_key": receipt.object_receipt.object_key,
                "object_digest": receipt.page_digest,
                "object_length": receipt.object_receipt.content_length,
            }
        )
    proof = complete_native_workload(
        connect,
        installations,
        captures,
        objects,
        publisher,
        profile="semantic",
        group="erp-equivalence-" + stage + "-" + uuid.uuid4().hex,
    )
    assert proof["raw_pages"] == proof["raw_objects"] == 28
    assert proof["snapshot_revisions"] == 18 and proof["normalized_outputs"] == 24
    assert proof["controls"] == proof["dlqs"] == 2
    assert proof["durable_outcomes"] == {
        "EVIDENCE_STORED_PENDING_GROUNDING": 18,
        "AUTHORITY_TRANSITION_COMPLETE": 6,
        "CONTROL_COMPLETE": 2,
    }
    assert len(proof["full_lineage_wire"]) == 28
    assert "canonical_material_rows" not in proof
    result = {
        "schema_version": "erp-semantic-profile-equivalence-v1",
        "stage": stage,
        **proof,
        "pins": pins(corpus, installations),
        "raw_coordinates": raw_coordinates,
        "raw_coordinate_digest": digest(raw_coordinates),
        "full_lineage_wire_digest": digest(proof["full_lineage_wire"]),
        "distinct_snapshot_items": 16,
        "access_transitions": 2,
        "item_lifecycle_transitions": 4,
        "canonical_claim": "durable-evidence-pending-grounding-only",
        **extra,
    }
    path = os.environ.get("FYRALIS_ERP_PROFILE_PROOF_RECEIPT")
    if path:
        Path(path).write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    return result


def test_cloud_semantic_profile(connection_factory):
    config = kafka_config()
    provision_ingestion_topics_v1(config)
    assert_fresh_raw_stream(config)
    installations = register(connection_factory, companies=COMPANIES)
    corpus = SyntheticCorpus(ROOT / "semantic.manifest.json")
    state = PostgresAcquisitionState(connection_factory)
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(
        os.environ["FYRALIS_ERP_TLS_SERVER_CERTIFICATE"], os.environ["FYRALIS_ERP_TLS_SERVER_KEY"]
    )
    trusted = ssl.create_default_context(cafile=os.environ["FYRALIS_ERP_TLS_CA"])
    captures = []
    observed = []
    started = time.monotonic()
    with (
        S3RawObjectStore(s3_config()) as objects,
        SyntheticErpService(corpus, ssl_context=server_context, initial_concurrency=1) as service,
    ):
        publisher = KafkaConfirmedPublisher(config)
        try:
            # A fabricated credential may resolve, but no HTTP authorization/body crosses an
            # untrusted TLS connection. This adapter-only negative reserves no ledger budget.
            resolved = []
            with pytest.raises(ErpProviderFailure):
                read_page(
                    endpoint=service.endpoint,
                    company_id=COMPANIES[0],
                    resource_kind=RESOURCES[0],
                    lane="live",
                    cursor_before=corpus.initial_cursor(COMPANIES[0], RESOURCES[0], "live"),
                    installation_generation=1,
                    resolve_credential=lambda: (
                        resolved.append(True) or "fabricated-" + COMPANIES[0]
                    ),
                    bounds=ErpBoundsV1(),
                    ssl_context=ssl.create_default_context(),
                )
            assert service.reads == 0 and len(resolved) == 1

            def capture_workload():
                for current in installations:
                    company = str(current.tenant_id)
                    executors = {
                        resource: ErpCloudExecutorV1(
                            state,
                            current,
                            company,
                            resource,
                            service.endpoint,
                            corpus,
                            lambda company=company: "fabricated-" + company,
                            objects,
                            objects,
                            publisher,
                            lambda: datetime.now(UTC),
                            provider_ssl_context=trusted,
                        )
                        for resource in RESOURCES
                    }
                    pending = deque(RESOURCES)
                    while pending:
                        resource = pending.popleft()
                        captured = executors[resource].process_one()
                        assert captured is not None
                        captures.append(captured)
                        observed.append(captured.attempt.capture_id)
                        if not captured.cursor.cycle_complete:
                            pending.append(resource)
                return tuple(captures)

            def readiness():
                publisher.check_ready(topics=("fyralis.v1.raw.erp_synthetic",))
                objects.check_ready()
                return True

            assert run_erp_synthetic_poll_role_v1(capture_workload, readiness=readiness) == tuple(
                captures
            )
            assert observed == [row["capture_id"] for row in publication_schedule(corpus)]
            assert service.reads == 28 and service.health()["initial_concurrency_barrier"] == 1
            retained = retained_captures(connection_factory, installations, "semantic")
            assert {item.attempt.capture_id for item in retained} == set(observed)
            profile_proof(
                "cloud",
                connection_factory,
                installations,
                retained,
                objects,
                publisher,
                corpus,
                {
                    "provider_reads": 28,
                    "acquisition_seconds": time.monotonic() - started,
                    "source_transport": "native-HTTPS-verified",
                    "qualification_poll_role": "poll-backfill",
                    "production_poll_registration": False,
                    "untrusted_source_CA_rejected": True,
                    "untrusted_CA_provider_HTTP_reads": 0,
                    "untrusted_CA_fabricated_credential_resolutions": 1,
                    "central_runtime": __import__("platform").python_version(),
                    "models_called": 0,
                },
            )
        finally:
            publisher.close()


def test_edge_semantic_profile(connection_factory, postgres_database_url, tmp_path):
    config = kafka_config()
    provision_ingestion_topics_v1(config)
    assert_fresh_raw_stream(config)
    installations = register(connection_factory, companies=COMPANIES)
    corpus = SyntheticCorpus(ROOT / "semantic.manifest.json")
    specs = [
        {
            "installation": current.model_dump(mode="json"),
            "company_id": str(current.tenant_id),
            "resource_kind": resource,
            "resource_id": resource,
        }
        for current in installations
        for resource in RESOURCES
    ]
    observed = []
    started = time.monotonic()
    with PrivateErpTopology(
        tmp_path / "semantic-private",
        postgres_database_url,
        "semantic",
        specs,
        initial_concurrency=1,
    ) as topology:
        for company in COMPANIES:
            worker = topology.create_worker(company, list(RESOURCES), 1, 14)
            topology.start_workers([worker])
            acknowledgements = topology.wait_workers([worker], timeout=60)
            assert len(acknowledgements) == 14
            observed.extend(ack["capture_id"] for ack in acknowledgements)
            assert not list((topology.workers[worker]["directory"] / "spool").glob("*.spool"))
        assert observed == [row["capture_id"] for row in publication_schedule(corpus)]
        assert topology.wait_provider_reads(28)["provider_reads"] == 28
        assert topology.provider_health()["initial_concurrency_barrier"] == 1
        retained = retained_captures(connection_factory, installations, "semantic")
        with S3RawObjectStore(s3_config()) as objects:
            publisher = KafkaConfirmedPublisher(config)
            try:
                profile_proof(
                    "edge",
                    connection_factory,
                    installations,
                    retained,
                    objects,
                    publisher,
                    corpus,
                    {
                        "provider_reads": 28,
                        "acquisition_seconds": time.monotonic() - started,
                        "private_topology": topology.receipt(),
                        "edge_events": {
                            data["company_id"]: topology.events(name)
                            for name, data in topology.workers.items()
                        },
                        "models_called": 0,
                    },
                )
            finally:
                publisher.close()
