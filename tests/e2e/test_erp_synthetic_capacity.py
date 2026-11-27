"""Approved complete 512-record native workloads; run profiles on fresh backends."""

from __future__ import annotations

import json
import os
import resource
import ssl
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.app.erp_synthetic_poll_role import run_erp_synthetic_poll_role_v1
from fyralis.connectors.erp_synthetic.acquisition import ErpCloudExecutorV1
from fyralis.connectors.erp_synthetic.mixed import run_mixed_cloud_v1
from fyralis.connectors.erp_synthetic.synthetic import SyntheticCorpus, SyntheticErpService
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    PostgresAcquisitionState,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
)
from tests.support.erp_capacity import (
    CustodyIoObserver,
    complete_native_workload,
    retained_captures,
)
from tests.support.erp_private_topology import PrivateErpTopology
from tests.support.erp_synthetic import ROOT, kafka_config, register, s3_config

pytestmark = pytest.mark.skipif(
    not os.environ.get("FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"),
    reason="owned encrypted ERP topology required; not qualification",
)


def write_profile(proof):
    path = os.environ.get("FYRALIS_ERP_PROFILE_PROOF_RECEIPT")
    if path:
        target = Path(path)
        assert not target.exists(), "preserve historical profile receipts"
        target.write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")


def assert_profile(proof):
    assert proof["raw_pages"] == proof["raw_objects"] == 64
    assert proof["snapshot_revisions"] == proof["normalized_outputs"] == 512
    assert proof["durable_outcomes"] == {"EVIDENCE_STORED_PENDING_GROUNDING": 512}
    assert proof["controls"] == proof["dlqs"] == 0
    assert not any(proof["reconciliation_drift"].values())


def test_cloud_approved_capacity_profile(connection_factory):
    started = time.monotonic()

    def clock():
        return datetime.now(UTC)

    config = kafka_config()
    provision_ingestion_topics_v1(config)
    corpus = SyntheticCorpus(ROOT / "capacity.manifest.json")
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(
        os.environ["FYRALIS_ERP_TLS_SERVER_CERTIFICATE"], os.environ["FYRALIS_ERP_TLS_SERVER_KEY"]
    )
    provider_context = ssl.create_default_context(cafile=os.environ["FYRALIS_ERP_TLS_CA"])
    with (
        S3RawObjectStore(s3_config()) as objects,
        SyntheticErpService(corpus, ssl_context=server_context, initial_concurrency=4) as service,
    ):
        publisher = KafkaConfirmedPublisher(config)
        try:
            installations = register(connection_factory, profile="capacity", now=clock())
            state = PostgresAcquisitionState(connection_factory)
            custody_io = CustodyIoObserver(objects, publisher)
            executors = tuple(
                ErpCloudExecutorV1(
                    state,
                    current,
                    str(current.tenant_id),
                    kind,
                    service.endpoint,
                    corpus,
                    lambda company=str(current.tenant_id): "fabricated-" + company,
                    custody_io,
                    objects,
                    custody_io,
                    clock,
                    resource_id=f"{kind}:{lane}",
                    provider_ssl_context=provider_context,
                )
                for current in installations
                for kind in ("parties", "products", "invoices", "inventory_movements")
                for lane in ("live", "backfill")
            )
            readiness_started = time.monotonic()
            operational_ready_at = None
            dependency_readiness_seconds = 0.0

            def readiness():
                nonlocal operational_ready_at, dependency_readiness_seconds
                objects.check_ready()
                publisher.check_ready(topics=("fyralis.v1.raw.erp_synthetic",))
                operational_ready_at = clock()
                dependency_readiness_seconds = time.monotonic() - readiness_started
                return True

            def capture():
                assert operational_ready_at is not None
                return run_mixed_cloud_v1(executors, operational_ready_at=operational_ready_at)

            captured = run_erp_synthetic_poll_role_v1(capture, readiness=readiness)
            assert not captured.conditions
            assert (
                len(captured.results) == 64 and captured.live_pages == captured.backfill_pages == 32
            )
            assert (
                captured.maximum_active_pages == 4 and captured.maximum_active_per_installation == 2
            )
            for company in ("synthetic_company_a", "synthetic_company_b"):
                admitted = [
                    event for event in captured.admission_events if event["company_id"] == company
                ]
                assert min(
                    datetime.fromisoformat(event["provider_admitted_at"])
                    for event in admitted
                    if event["lane"] == "backfill"
                ) < max(
                    datetime.fromisoformat(event["provider_admitted_at"])
                    for event in admitted
                    if event["lane"] == "live"
                )
            health = service.health()
            assert health["provider_reads"] == 64 and health["max_active_global"] == 4
            assert set(health["max_active_per_company"].values()) == {2}
            proof = complete_native_workload(
                connection_factory,
                installations,
                captured.results,
                objects,
                publisher,
                profile="capacity",
                group="erp-cloud-capacity-" + uuid.uuid4().hex,
                leases_by_capture={
                    result.attempt.capture_id: lease
                    for result, lease in zip(captured.results, captured.leases, strict=True)
                },
            )
            assert_profile(proof)
            proof.update(
                mode="cloud",
                operation_seconds=time.monotonic() - started,
                capture_seconds=captured.elapsed_seconds,
                dependency_readiness_seconds=dependency_readiness_seconds,
                operational_ready_at=operational_ready_at.isoformat(),
                raw_custody_io_observations=custody_io.spans,
                readiness_predicates=[
                    "native-S3-head-bucket",
                    "native-Kafka-verified-topic-client-metadata",
                ],
                record_throughput_per_second=512 / (time.monotonic() - started),
                provider_health=health,
                admission_events=list(captured.admission_events),
                maximum_live_scheduling_seconds=captured.maximum_live_scheduling_seconds,
                maximum_active_pages=captured.maximum_active_pages,
                maximum_active_per_installation=captured.maximum_active_per_installation,
                process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                operation_boundary="native setup/resource admission through all durable canonical receipts plus exact raw replay; owned infrastructure provisioning is separate",
                provider_transport="native-HTTPS-verified",
            )
            write_profile(proof)
            assert captured.maximum_live_scheduling_seconds <= 2
        finally:
            publisher.close()


def test_edge_approved_capacity_outage_and_process_restart(
    connection_factory, postgres_database_url, tmp_path, monkeypatch
):
    monkeypatch.setenv("FYRALIS_ERP_SQL_WORK_OBSERVATION", "1")
    started = time.monotonic()
    wall_started = datetime.now(UTC)
    installations = register(connection_factory, profile="capacity", now=wall_started)
    resources = [
        f"{kind}:{lane}"
        for kind in ("parties", "products", "invoices", "inventory_movements")
        for lane in ("live", "backfill")
    ]
    specs = [
        {
            "installation": current.model_dump(mode="json"),
            "company_id": str(current.tenant_id),
            "resource_kind": rid.split(":")[0],
            "resource_id": rid,
        }
        for current in installations
        for rid in resources
    ]
    with PrivateErpTopology(
        tmp_path / "private-capacity",
        postgres_database_url,
        "capacity",
        specs,
        initial_concurrency=4,
        hold_completions=True,
    ) as topology:
        operational_ready = time.monotonic()
        with connection_factory() as connection:
            initial_eligibility = {
                (tenant, rid): eligible
                for tenant, rid, eligible in connection.execute(
                    "SELECT tenant_id,resource_id,next_eligible_at FROM connector_runtime.ingestion_resources"
                ).fetchall()
            }
        names = [
            topology.create_worker(str(current.tenant_id), resources, 2, 32)
            for current in installations
        ]
        topology.start_workers(names)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if all(
                sum(event["event"] == "spooled" for event in topology.events(name)) >= 2
                for name in names
            ):
                break
            time.sleep(0.05)
        else:
            raise AssertionError("both company workers failed to fsync accepted pages")
        initial_provider_health = topology.wait_provider_reads(4)
        before_reads = initial_provider_health["provider_reads"]
        assert before_reads == 4
        topology.kill_worker(names[0])
        topology.restart_worker(names[0])
        outage_control_started = time.monotonic()
        outage = topology.pause_gateway(30)
        assert 30 <= outage < 35
        restored = time.monotonic()
        topology.release_completions()
        acknowledgements = topology.wait_workers(names, timeout=60)
        drain = time.monotonic() - restored
        assert drain <= 60 and len(acknowledgements) == 64
        health = topology.wait_provider_reads(64)
        assert health["provider_reads"] == 64 and health["max_active_global"] == 4
        assert set(health["max_active_per_company"].values()) == {2}
        events = [event for name in names for event in topology.events(name)]
        assert all(
            event["spool"]["items"] <= 16 and event["spool"]["bytes"] <= 1048576 for event in events
        )
        assert max(event["spool"].get("oldest_item_age_seconds", 0) for event in events) >= 25
        # The approved spool bound applies to the complete two-company operation.
        # Sum conservative per-agent maxima, so unsampled cross-agent overlap cannot hide growth.
        per_agent_spool_peaks = {
            name: {
                "items": max(event["spool"]["items"] for event in topology.events(name)),
                "bytes": max(event["spool"]["bytes"] for event in topology.events(name)),
            }
            for name in names
        }
        aggregate_spool_peak_upper_bound = {
            field: sum(row[field] for row in per_agent_spool_peaks.values())
            for field in ("items", "bytes")
        }
        assert aggregate_spool_peak_upper_bound["items"] <= 16
        assert aggregate_spool_peak_upper_bound["bytes"] <= 1048576
        assert all(
            not list((topology.workers[name]["directory"] / "spool").glob("*.spool"))
            for name in names
        )
        captures = retained_captures(connection_factory, installations, "capacity")
        admissions = []
        for name in names:
            company = topology.workers[name]["company_id"]
            worker_events = topology.events(name)
            for rid in resources:
                provider_admissions = [
                    event
                    for event in worker_events
                    if event["event"] == "provider_admitted" and event["resource_id"] == rid
                ]
                ordered = sorted(
                    (
                        capture
                        for capture in captures
                        if str(capture.attempt.tenant_id) == company
                        and capture.attempt.resource_id == rid
                    ),
                    key=lambda item: item.attempt.cursor_version_before,
                )
                assert len(provider_admissions) == len(ordered) == 4
                for index, event in enumerate(provider_admissions):
                    eligible = (
                        initial_eligibility[company, rid]
                        if index == 0
                        else ordered[index - 1].attempt.next_eligible_at
                    )
                    eligible_monotonic = started + (eligible - wall_started).total_seconds()
                    available_eligible = max(eligible_monotonic, operational_ready)
                    if (
                        available_eligible < restored
                        and event["monotonic"] >= outage_control_started
                    ):
                        available_eligible = max(available_eligible, restored)
                    delay = max(0, event["monotonic"] - available_eligible)
                    admissions.append(
                        {
                            "company": company,
                            "resource_id": rid,
                            "lane": rid.split(":")[1],
                            "native_eligible_at": eligible.isoformat(),
                            "provider_admitted_monotonic": event["monotonic"],
                            "operational_eligible_monotonic": available_eligible,
                            "operational_scheduling_seconds": delay,
                            "total_native_eligible_age_seconds": max(
                                0, event["monotonic"] - eligible_monotonic
                            ),
                        }
                    )
        live_delay = max(
            event["operational_scheduling_seconds"]
            for event in admissions
            if event["lane"] == "live"
        )
        for company in ("synthetic_company_a", "synthetic_company_b"):
            admitted = [event for event in admissions if event["company"] == company]
            assert min(
                event["provider_admitted_monotonic"]
                for event in admitted
                if event["lane"] == "backfill"
            ) < max(
                event["provider_admitted_monotonic"]
                for event in admitted
                if event["lane"] == "live"
            )
        per_agent_peak_rss_kib = {
            name: max(event["process_peak_rss_kib"] for event in topology.events(name))
            for name in names
        }
        assert all(value > 0 for value in per_agent_peak_rss_kib.values())
        with S3RawObjectStore(s3_config()) as objects:
            publisher = KafkaConfirmedPublisher(kafka_config())
            try:
                proof = complete_native_workload(
                    connection_factory,
                    installations,
                    captures,
                    objects,
                    publisher,
                    profile="capacity",
                    group="erp-edge-capacity-" + uuid.uuid4().hex,
                )
            finally:
                publisher.close()
        assert_profile(proof)
        by_capture = {row["capture_id"]: row for row in acknowledgements}
        assert len(by_capture) == 64
        for trace in proof["traces"]:
            ack = by_capture[trace["capture_id"]]
            assert ack["installation_generation"] == trace["installation_generation"]
            assert (
                ack["raw_digest"] == trace["object_digest"]
                and ack["object_key"] == trace["object_key"]
            )
            assert ack["lease_fencing_token"] >= 1
            trace["lease_fencing_token"] = ack["lease_fencing_token"]
        proof.update(
            mode="edge",
            operation_seconds=time.monotonic() - started,
            actual_outage_seconds=outage,
            post_outage_spool_drain_seconds=drain,
            provider_health=health,
            initial_provider_health=initial_provider_health,
            per_agent_peak_rss_kib=per_agent_peak_rss_kib,
            aggregate_peak_rss_upper_bound_kib=sum(per_agent_peak_rss_kib.values()),
            topology=topology.receipt(),
            edge_process_killed_and_restarted=True,
            accepted_before_outage=before_reads,
            maximum_active_pages=health["max_active_global"],
            maximum_active_per_installation=max(health["max_active_per_company"].values()),
            edge_events=events,
            per_agent_spool_peaks=per_agent_spool_peaks,
            aggregate_spool_peak_upper_bound=aggregate_spool_peak_upper_bound,
            admission_events=admissions,
            maximum_live_scheduling_seconds=live_delay,
            startup_unavailable_seconds=operational_ready - started,
            gateway_unavailable_interval={
                "control_started_monotonic": outage_control_started,
                "confirmed_restored_monotonic": restored,
            },
            acknowledgements=acknowledgements,
            record_throughput_per_second=512 / (time.monotonic() - started),
            operation_boundary="owned private role setup/resource admission through 30s outage, same-artifact restart, raw ACK/spool drain, and every durable canonical outcome plus exact raw replay",
        )
        write_profile(proof)
        # Counts are observed at the native owner across the entire retained operation,
        # including the two completed upload retries after outage/restart.
        from collections import Counter

        work = proof["topology"]["native_sql_work_observation"]
        rows = work["routes"]
        assert work["observer_overhead_included"]
        assert Counter(row["route"] for row in rows) == {
            "issue": 64,
            "authorize": 64,
            "complete": 66,
        }
        assert all(row["status"] == "returned" for row in rows)
        assert Counter(
            (row["connections"], sum(row["statements"].values()))
            for row in rows
            if row["route"] == "issue"
        ) == {(2, 6): 64}
        assert all(
            row["connections"] == 2
            and row["statements"]
            == {
                "SELECT:ingestion_installations": 3,
                "SELECT:ingestion_resources": 2,
                "UPDATE:ingestion_resources": 1,
            }
            for row in rows
            if row["route"] == "authorize"
        )
        assert Counter(
            (row["connections"], sum(row["statements"].values()))
            for row in rows
            if row["route"] == "complete"
        ) == {(7, 23): 64, (2, 4): 2}
        assert sum(row["connections"] for row in rows) == 708
        assert sum(sum(row["statements"].values()) for row in rows) == 2248
        assert live_delay <= 2
