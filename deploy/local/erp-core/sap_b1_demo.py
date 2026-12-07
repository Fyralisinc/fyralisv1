#!/usr/bin/env python3
"""Retain a fabricated SAP B1 native topology for deliberate local inspection.

Private operator state lives outside the repository. No live SAP or model access.
The detached supervisor owns the existing run.py infrastructure context; stop is
cooperative and refuses database retirement while any external client remains.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import secrets
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
BASE = Path.home() / ".local/state/fyralis/sap-b1-demo"
RESOURCES = ("Items", "BusinessPartners", "Orders", "Invoices")
SUMMARY_SQL = """SELECT 'raw_capture_attempts' AS boundary, count(*) AS rows
FROM connector_runtime.raw_capture_attempts UNION ALL
SELECT 'evidence_items', count(*) FROM evidence.items UNION ALL
SELECT 'source_heads', count(*) FROM evidence.source_items UNION ALL
SELECT 'durable_pending_grounding', count(*) FROM ingestion.normalized_delivery_receipts
WHERE outcome = 'EVIDENCE_STORED_PENDING_GROUNDING'"""
LINEAGE_SQL = """SELECT r.evidence_id, i.source_instance_id, i.source_item_key,
r.stream_name, r.partition_id, r.offset_id, r.normalized_wire_digest,
r.raw_lineage, r.outcome, r.committed_at
FROM ingestion.normalized_delivery_receipts r
JOIN evidence.items i ON i.tenant_id=r.tenant_id AND i.evidence_id=r.evidence_id
ORDER BY r.stream_name, r.partition_id, r.offset_id LIMIT 128"""


def write_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as output:
        json.dump(value, output, indent=2, sort_keys=True, default=str)
        output.write("\n")
    temporary.chmod(0o600)
    temporary.replace(path)


def sync_runtime_environment(environment):
    """Carry the native transports' effective authentication into a cold foreground process."""
    aws_keys = (
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_DEFAULT_REGION",
        "AWS_EC2_METADATA_DISABLED",
        "AWS_CA_BUNDLE",
    )
    return {
        **{
            key: value
            for key, value in environment.items()
            if key.startswith(("FYRALIS_ERP_", "PGSSL"))
        },
        **{key: environment[key] for key in aws_keys},
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
    }


def load(path: Path) -> dict:
    from fyralis.app.sap_b1_runtime import _read_bounded_json

    return _read_bounded_json(str(path), limit=262144, private=True)


def state_directory(name: str) -> Path:
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,47}", name):
        raise ValueError("demo name must be a short lowercase identifier")
    root = BASE / name
    if root.is_symlink():
        raise ValueError("demo directory cannot be a symlink")
    return root


def custody_receipt_from_json(payload: dict):
    from fyralis.connectors.runtime.types import RawCustodyReceiptV3

    # PostgreSQL jsonb has JSON strings, while the native Contract is strict.
    return RawCustodyReceiptV3.model_validate_json(json.dumps(payload))


def expected_counts(counts: dict) -> bool:
    return dict(counts["rows"]) == {
        "raw_capture_attempts": 16,
        "evidence_items": 128,
        "source_heads": 128,
        "durable_pending_grounding": 128,
    }


def drop_owned_database(admin, database: str, oid: int) -> None:
    """Recheck exact identity and all clients; never disconnect clients or force DROP."""
    from psycopg import sql

    if not database.startswith("sap_b1_demo_"):
        raise ValueError("not an owned demo database")
    if admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone() != (
        oid,
    ):
        raise RuntimeError("owned database identity changed; retained")
    if admin.execute("SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (oid,)).fetchone() != (
        0,
    ):
        raise RuntimeError("owned database has active clients; retained")
    if admin.execute(
        "SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' "
        "AND pid<>pg_backend_pid()"
    ).fetchone() != (0,):
        raise RuntimeError("owned topology has active clients; retained")
    admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
    if admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone():
        raise RuntimeError("owned database still present")


def inspect_sql(private: dict, statement: str) -> dict:
    import psycopg

    # A dedicated nonsuperuser with SELECT only, plus one server-prepared statement
    # in a read-only transaction. Caller text never reaches a shell or admin session.
    with psycopg.connect(private["inspection_dsn"]) as connection:
        connection.read_only = True
        connection.execute("SET LOCAL statement_timeout='10s'")
        connection.execute("SET LOCAL fyralis.tenant_id='sap-demo-tenant'")
        cursor = connection.execute(statement, prepare=True)
        return {
            "columns": [column.name for column in cursor.description or ()],
            "rows": cursor.fetchmany(256) if cursor.description else [],
        }


@contextmanager
def native_pipeline(connect, installation, bindings, objects, publisher, group, *, observe=True):
    """Bind native workers; finite qualification can retain explicit delivery observations."""
    from types import SimpleNamespace

    from fyralis.app.sap_b1_ingestion_capability import sap_b1_broker_for_delivery_v1
    from fyralis.app.sap_b1_runtime import (
        build_sap_b1_evidence_worker_v1,
        build_sap_b1_raw_worker_v1,
    )
    from fyralis.connectors.runtime import KafkaManualConsumer, KafkaNormalizationBroker
    from tests.support.erp_capacity import RecordedConsumer
    from tests.support.erp_synthetic import kafka_config
    from tests.support.sap_b1_trace import NativeSapTrace

    config = kafka_config()
    with ExitStack() as stack:
        raw = KafkaManualConsumer(
            config, topics=("fyralis.v1.raw.sap_b1",), group_id=group + "-raw"
        )
        stack.callback(raw.close)
        canonical = KafkaManualConsumer(
            config,
            topics=("fyralis.v1.normalized.sap_b1", "fyralis.v1.control.sap_b1"),
            group_id=group + "-canonical",
            accepted_stages=("normalized", "control"),
        )
        stack.callback(canonical.close)
        trace = NativeSapTrace(connect, group) if observe else None
        raw_recorded = RecordedConsumer(raw) if observe else raw
        canonical_recorded = RecordedConsumer(canonical) if observe else canonical
        raw_worker = build_sap_b1_raw_worker_v1(
            bindings=bindings,
            consumer=raw_recorded,
            objects=objects,
            broker=KafkaNormalizationBroker(publisher),
            broker_for_delivery=lambda delivery: sap_b1_broker_for_delivery_v1(
                publisher, delivery, topic_partitions=config.topic_partitions
            ),
        )
        canonical_worker = build_sap_b1_evidence_worker_v1(
            connect=connect,
            authority_connect=connect,
            installations=(installation,),
            consumer=canonical_recorded,
            cluster_id="sap-b1-retained-demo",
            clock=lambda: datetime.now(UTC),
        )
        status = "complete"
        try:
            yield SimpleNamespace(
                raw_worker=trace.wrap_raw_worker(raw_worker, raw_recorded) if trace else raw_worker,
                canonical_worker=(
                    trace.wrap_canonical_worker(canonical_worker, canonical_recorded)
                    if trace
                    else canonical_worker
                ),
            )
        except BaseException:
            status = "failed"
            raise
        finally:
            if trace is not None:
                trace.persist(status)


def run_scan(root: Path, service, private: dict) -> dict:
    import hashlib

    import psycopg

    from fyralis.app.sap_b1_runtime import main as sap_main
    from fyralis.connectors.runtime import KafkaConfirmedPublisher, S3RawObjectStore
    from tests.e2e.test_sap_b1_backbone import configured_environment
    from tests.support.erp_synthetic import await_result, kafka_config, s3_config

    def connect():
        return psycopg.connect(private["database_dsn"])

    installation, bindings = demo_bindings(root)
    environment = configured_environment(private["database_dsn"])
    os.environ.update(environment)
    os.environ["FYRALIS_SAP_TRACE_DIRECTORY"] = str(root / "trace")
    captures = []
    with S3RawObjectStore(s3_config()) as objects:
        publisher = KafkaConfirmedPublisher(kafka_config())
        try:
            with native_pipeline(
                connect, installation, bindings, objects, publisher, "retained-" + root.name
            ) as pipeline:
                for resource in RESOURCES:
                    config_file = root / (resource + ".json")
                    for page in range(4):
                        if (
                            sap_main(
                                [
                                    "--role",
                                    "poll-backfill",
                                    "--config",
                                    str(config_file),
                                    "--credential-file",
                                    str(root / "credentials.json"),
                                    "--ca-file",
                                    os.environ["FYRALIS_ERP_TLS_CA"],
                                    "--once",
                                ]
                            )
                            != 0
                        ):
                            raise RuntimeError("configured SAP CLI failed")
                        with connect() as connection:
                            row = connection.execute(
                                "SELECT receipt_payload FROM connector_runtime.raw_capture_attempts "
                                "WHERE resource_id=%s AND cursor_version_before=%s AND status='complete'",
                                (resource, page),
                            ).fetchone()
                        if row is None:
                            raise RuntimeError("native custody receipt missing")
                        receipt = custody_receipt_from_json(row[0])
                        raw = objects.read(receipt.object_receipt.object_key)
                        expected = service.expected_page("FIXTURE_ALPHA", resource, skip=page * 8)
                        if (
                            raw != expected
                            or hashlib.sha256(raw).hexdigest() != receipt.page_digest
                        ):
                            raise RuntimeError("exact raw custody mismatch")
                        captures.append(receipt.model_dump(mode="json"))
                        normalized = await_result(pipeline.raw_worker.process_one)
                        if len(normalized.publish_receipts) != 8:
                            raise RuntimeError("unexpected native normalization count")
                        for _ in range(8):
                            if await_result(pipeline.canonical_worker.process_one).outcome != (
                                "EVIDENCE_STORED_PENDING_GROUNDING"
                            ):
                                raise RuntimeError("native canonical completion failed")
        finally:
            publisher.close()
    counts = inspect_sql(private, SUMMARY_SQL)
    if not expected_counts(counts):
        raise RuntimeError("native durable ledger counts differ")
    with connect() as connection:
        actual = [
            json.loads(row[0]) for row in connection.execute("SELECT content FROM evidence.items")
        ]
        expected = [
            record
            for resource in RESOURCES
            for record in service.records("FIXTURE_ALPHA", resource)
        ]
        if sorted(actual, key=lambda r: json.dumps(r, sort_keys=True)) != sorted(
            expected, key=lambda r: json.dumps(r, sort_keys=True)
        ):
            raise RuntimeError("native canonical contents differ")
    if len(service.contacts) != 48 or service.active_sessions:
        raise RuntimeError("unexpected provider lifecycle contacts or retained session")
    return {
        "pages": 16,
        "canonical_items": 128,
        "physical_contacts": 48,
        "sessions_remaining": 0,
        "resources": list(RESOURCES),
        "captures": captures,
        "counts": counts,
        "lineage": inspect_sql(private, LINEAGE_SQL),
        "claim": "fabricated-local-native-only-pending-grounding",
    }


def demo_bindings(root: Path):
    from fyralis.connectors.runtime import AcquisitionInstallationV1
    from fyralis.connectors.sap_b1.types import SapB1ConfigV1

    public = load(root / "approved.json")
    installation = AcquisitionInstallationV1.model_validate(public["installation"])
    configs = tuple(SapB1ConfigV1.model_validate(c) for c in public["configs"])
    return installation, {
        (str(installation.tenant_id), str(installation.source_instance_id)): configs
    }


def demo_principal(installation):
    from fyralis.foundation import PrincipalContext, PrincipalId
    from fyralis.ingestion.sap_b1 import sap_compartments

    return PrincipalContext(
        tenant_id=installation.tenant_id,
        principal_id=PrincipalId("sap-demo-local-service-reader"),
        compartments=sap_compartments(str(installation.source_instance_id)),
        policy_version=1,
    )


def grounding_inventory(connect, installation):
    """Read existing issued work only; writes belong to the native owners below."""
    with connect() as connection:
        return connection.execute(
            "SELECT grounding_work_id, evidence_id, current_state, "
            "source_grounding_policy_version FROM ingestion.grounding_readiness_work "
            "WHERE tenant_id=%s AND source_instance_id=%s ORDER BY grounding_work_id LIMIT 129",
            (installation.tenant_id, installation.source_instance_id),
        ).fetchall()


def handoff_inventory(connect, installation):
    """Observe native publication custody without claiming or consuming any route."""
    with connect() as connection:
        routes = connection.execute(
            "SELECT route.status, count(*), sum(route.attempts) "
            "FROM evidence.route_outbox route JOIN evidence.items item "
            "ON item.tenant_id=route.tenant_id AND item.evidence_id=route.evidence_id "
            "WHERE item.tenant_id=%s AND item.source_instance_id=%s "
            "GROUP BY route.status ORDER BY route.status",
            (installation.tenant_id, installation.source_instance_id),
        ).fetchall()
        runs = connection.execute(
            "SELECT count(*) FROM semantic_runs.runs WHERE tenant_id=%s",
            (installation.tenant_id,),
        ).fetchone()[0]
    return {
        "routes": [
            {"status": status, "count": count, "attempts": attempts}
            for status, count, attempts in routes
        ],
        "tenant_semantic_runs": runs,
    }


def ground_existing(connect, installation, *, clock=None):
    """Explicitly correct untouched legacy work, then ground and authorize; never execute."""
    from dataclasses import asdict

    from fyralis.app.authorization import AuthorizationCoordinator
    from fyralis.app.grounding import ExactGroundingWorker
    from fyralis.app.sap_b1_grounding import replan_unattempted_sap_b1_grounding_policy
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import SystemClock

    clock = clock or SystemClock()
    before = handoff_inventory(connect, installation)
    rows = grounding_inventory(connect, installation)
    if not rows or len(rows) > 128:
        raise ValueError("ground requires 1..128 existing scoped records")
    legacy = tuple(row[0] for row in rows if row[3] == "sap_b1-unconfigured-v1")
    replanned = ()
    if legacy:
        replanned = replan_unattempted_sap_b1_grounding_policy(
            connect,
            tenant_id=str(installation.tenant_id),
            source_instance_id=str(installation.source_instance_id),
            work_ids=legacy,
            requested_by="sap-demo-local-operator",
            reason="Explicit owner-authorized SAP resource grounding of retained evidence",
            now=clock.now(),
        )
    worker = ExactGroundingWorker(
        connect,
        EvidenceLedger(connect, clock=clock),
        clock=clock,
        max_workers=1,
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
    )
    batches = []
    # Fixed finite bound; existing completed work is replayed only by authorization.
    for _ in range(8):
        batch = worker.run_batch(
            worker_id="sap-demo-exact-grounding",
            limit=16,
            lease_until=clock.now() + timedelta(minutes=2),
        )
        batches.append(asdict(batch))
        if batch.identity_parked or batch.quarantined or batch.retryable_failure:
            raise RuntimeError("grounding requires explicit correction; native work retained")
        if batch.claimed < 16:
            break
    principal = demo_principal(installation)
    authorization = AuthorizationCoordinator(connect, clock=clock)
    decisions = []
    for work_id, _, state, _ in grounding_inventory(connect, installation):
        if state not in {
            "GROUNDING_COMPLETE_PENDING_AUTHORIZATION",
            "ACCESS_PARKED",
            "READY_FOR_THINK",
        }:
            raise RuntimeError("existing work did not complete native grounding")
        decision = authorization.evaluate(
            tenant_id=installation.tenant_id, grounding_work_id=work_id, principal=principal
        )
        if decision.decision != "READY_FOR_THINK":
            raise RuntimeError("native authorization requires explicit correction")
        decisions.append(decision.model_dump(mode="json"))
    after = handoff_inventory(connect, installation)
    if after["tenant_semantic_runs"] != before["tenant_semantic_runs"]:
        raise RuntimeError("unexpected semantic run change; native custody retained")
    return {
        "claim": "native-grounding-and-authorized-handoff-only-no-Think",
        "replanned_work_ids": list(replanned),
        "batches": batches,
        "decisions": decisions,
        "principal": principal.model_dump(mode="json"),
        "outbox_consumed": False,
        "observed_handoff": after,
    }


def ground_pending(connect, installation, *, clock=None, max_batches=128):
    """Bound normal native work; legacy replans and fault redrives stay operator-only."""
    from dataclasses import asdict

    from fyralis.app.authorization import AuthorizationCoordinator
    from fyralis.app.grounding import ExactGroundingWorker
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import SystemClock

    if not 1 <= max_batches <= 128:
        raise ValueError("grounding batch bound must be1..128")
    clock = clock or SystemClock()
    with connect() as connection:
        legacy = connection.execute(
            "SELECT 1 FROM ingestion.grounding_readiness_work "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND source_grounding_policy_version <> 'sap-b1-resource-v1' LIMIT 1",
            (installation.tenant_id, installation.source_instance_id),
        ).fetchone()
    if legacy:
        raise RuntimeError("legacy policy requires explicit operator ground correction")
    worker = ExactGroundingWorker(
        connect,
        EvidenceLedger(connect, clock=clock),
        clock=clock,
        max_workers=1,
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
    )
    batches = []
    for _ in range(max_batches):
        batch = worker.run_batch(
            worker_id="sap-demo-sync-grounding",
            limit=16,
            lease_until=clock.now() + timedelta(minutes=2),
        )
        batches.append(asdict(batch))
        if batch.identity_parked or batch.quarantined or batch.retryable_failure:
            raise RuntimeError("grounding requires explicit correction; native work retained")
        if batch.claimed < 16:
            break
    else:
        raise RuntimeError("grounding batch bound reached; resume retained native work")
    authorization = AuthorizationCoordinator(connect, clock=clock)
    principal = demo_principal(installation)
    decisions = []
    with connect() as connection:
        rows = connection.execute(
            "SELECT grounding_work_id FROM ingestion.grounding_readiness_work "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND current_state='GROUNDING_COMPLETE_PENDING_AUTHORIZATION' "
            "ORDER BY grounding_work_id LIMIT 2049",
            (installation.tenant_id, installation.source_instance_id),
        ).fetchall()
    if len(rows) > 2048:
        raise RuntimeError("authorization batch bound reached; resume retained native work")
    for (work_id,) in rows:
        decision = authorization.evaluate(
            tenant_id=installation.tenant_id,
            grounding_work_id=work_id,
            principal=principal,
        )
        if decision.decision != "READY_FOR_THINK":
            raise RuntimeError("native authorization requires explicit correction")
        decisions.append(decision.model_dump(mode="json"))
    with connect() as connection:
        unavailable = connection.execute(
            "SELECT 1 FROM evidence.source_items head "
            "LEFT JOIN ingestion.grounding_readiness_work work "
            "ON work.tenant_id=head.tenant_id AND work.evidence_id=head.current_head_evidence_id "
            "WHERE head.tenant_id=%s AND head.source_instance_id=%s "
            "AND head.current_head_evidence_id IS NOT NULL "
            "AND (work.current_state IS NULL OR work.current_state <> 'READY_FOR_THINK') LIMIT 1",
            (installation.tenant_id, installation.source_instance_id),
        ).fetchone()
    if unavailable:
        raise RuntimeError("current source head requires explicit grounding/access correction")
    return {"batches": batches, "decisions": decisions, "outbox_consumed": False}


def app_dispatcher(connect, installation, *, issued_ids, clock=None):
    """Use the same native original-read tool as the app, with a local service grant."""
    from fyralis.app.tool_bindings import evidence_tool
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import SystemClock
    from fyralis.tools import ToolConnection, ToolDispatcher, ToolGrant

    clock = clock or SystemClock()
    principal = demo_principal(installation)
    binding = evidence_tool(
        EvidenceLedger(connect, clock=clock),
        connection_id="sap-demo-native",
        issued_ids=frozenset(issued_ids),
    )
    connection = ToolConnection(
        connection_id="sap-demo-native",
        tenant_id=principal.tenant_id,
        provider="fyralis",
        actor_id=str(principal.principal_id),
        generation=1,
    )
    grant = ToolGrant(
        grant_id="sap-demo-local-read",
        issuer_id="sap-demo-local-operator",
        tenant_id=principal.tenant_id,
        principal_id=principal.principal_id,
        tool=binding.ref,
        connection_id=connection.connection_id,
        connection_generation=1,
        effect="read",
        resource_ids=frozenset(str(item) for item in issued_ids),
        valid_until=clock.now() + timedelta(minutes=2),
    )
    dispatcher = ToolDispatcher(
        connections=lambda _: connection,
        grants=lambda p, t: grant,
        clock=clock,
    )
    dispatcher.register(binding)
    return dispatcher, binding.ref, principal


def read_existing_app(connect, installation, *, clock=None, after_evidence_id="", limit=128):
    """Cold, bounded native app reads; return exact original IDs/content to the operator."""
    from fyralis.app.tool_bindings import EvidenceReadOutput
    from fyralis.foundation import EvidenceId
    from fyralis.tools import ToolInvocation

    if not 1 <= limit <= 128:
        raise ValueError("app page limit must be1..128")
    with connect() as connection:
        rows = connection.execute(
            "SELECT current_head_evidence_id FROM evidence.source_items "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND current_head_evidence_id > %s ORDER BY current_head_evidence_id LIMIT %s",
            (installation.tenant_id, installation.source_instance_id, after_evidence_id, limit + 1),
        ).fetchall()
    more = len(rows) > limit
    ids = tuple(EvidenceId(row[0]) for row in rows[:limit])
    dispatcher, ref, principal = app_dispatcher(connect, installation, issued_ids=ids, clock=clock)
    originals = []
    for evidence_id in ids:
        result = dispatcher.invoke(
            principal,
            ToolInvocation(
                command_id="sap-demo-read-" + str(evidence_id),
                tool=ref,
                arguments_json=json.dumps({"resource_id": str(evidence_id)}),
            ),
        )
        if result.status != "completed":
            raise RuntimeError("native app read unavailable; ground/authorize or correct access")
        originals.append(
            EvidenceReadOutput.model_validate_json(result.data_json).evidence.model_dump(
                mode="json"
            )
        )
    return {
        "claim": "native-app-original-read-no-Think",
        "tool": ref.model_dump(mode="json"),
        "principal": principal.model_dump(mode="json"),
        "originals": originals,
        "next_after_evidence_id": str(ids[-1]) if more else None,
        "outbox_consumed": False,
        "observed_handoff": handoff_inventory(connect, installation),
    }


def drain_sync_deliveries(pipeline, connect, installation, objects, *, page_record_count=None):
    """Await exact latest native page receipts, never equate an empty poll with completion.

    Ordered resource affinity means the latest page's canonical completion also fences
    its earlier pages. At most four approved resources and eight records/page are read.
    """
    import hashlib

    from fyralis.connectors.sap_b1.normalization import canonical

    with connect() as connection:
        rows = connection.execute(
            "SELECT DISTINCT ON (resource_id, lane) capture_id, receipt_payload "
            "FROM connector_runtime.raw_capture_attempts "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND connector_installation_id=%s AND installation_generation=%s "
            "AND receipt_payload IS NOT NULL "
            "ORDER BY resource_id, lane, cursor_version_before DESC LIMIT 9",
            (
                installation.tenant_id,
                installation.source_instance_id,
                installation.connector_installation_id,
                installation.installation_generation,
            ),
        ).fetchall()
    if len(rows) > 8:
        raise RuntimeError("native sync resource drain bound exceeded")
    targets = []
    for capture_id, payload in rows:
        receipt = custody_receipt_from_json(payload)
        raw = objects.read(receipt.object_receipt.object_key)
        if hashlib.sha256(raw).hexdigest() != receipt.page_digest:
            raise RuntimeError("native sync raw receipt integrity differs")
        count = (
            len(json.loads(raw)["value"]) if page_record_count is None else page_record_count(raw)
        )
        if type(count) is not int or not 0 <= count <= 8:
            raise RuntimeError("native sync page record bound exceeded")
        control_digest = hashlib.sha256(
            canonical(
                {
                    "schema_version": "sap-b1-control-v1",
                    "reason": "empty_page",
                    "capture_id": capture_id,
                    "raw_digest": receipt.page_digest,
                }
            )
        ).hexdigest()
        targets.append((receipt.object_receipt.object_key, count, control_digest))
    counts = {"raw": 0, "canonical": 0}
    deadline = time.monotonic() + 60
    while True:
        for name, worker, limit in (
            ("raw", pipeline.raw_worker, 256),
            ("canonical", pipeline.canonical_worker, 2048),
        ):
            if counts[name] >= limit:
                raise RuntimeError("native delivery drain bound reached; resume retained offsets")
            result = worker.process_one()
            if result is not None:
                counts[name] += 1
                if name == "raw" and result.outcome not in {"normalized", "control"}:
                    raise RuntimeError(
                        "raw normalization requires explicit correction; receipt retained"
                    )
                if name == "canonical" and result.outcome not in {
                    "EVIDENCE_STORED_PENDING_GROUNDING",
                    "CONTROL_COMPLETE",
                }:
                    raise RuntimeError(
                        "native delivery requires explicit correction; receipt retained"
                    )
        complete = True
        with connect() as connection:
            for key, expected, control_digest in targets:
                if expected:
                    actual = connection.execute(
                        "SELECT count(DISTINCT evidence_id) FROM ingestion.normalized_delivery_receipts "
                        "WHERE tenant_id=%s "
                        "AND raw_lineage->>'raw_object_key'=%s "
                        "AND outcome='EVIDENCE_STORED_PENDING_GROUNDING'",
                        (installation.tenant_id, key),
                    ).fetchone()[0]
                    complete = complete and actual == expected
                else:
                    complete = (
                        complete
                        and connection.execute(
                            "SELECT 1 FROM ingestion.pipeline_delivery_receipts "
                            "WHERE payload_digest=%s AND outcome='CONTROL_COMPLETE' LIMIT 1",
                            (control_digest,),
                        ).fetchone()
                        is not None
                    )
        if complete:
            return counts
        if time.monotonic() >= deadline:
            raise RuntimeError("native delivery deadline reached; resume retained offsets")


def run_sync(root, *, cycles=None, interval_seconds=5.0):
    """Explicit foreground sync; SIGINT/SIGTERM stop without touching native checkpoints."""
    import fcntl
    import signal
    import ssl

    import psycopg

    from fyralis.app.sap_b1_runtime import _read_bounded_json
    from fyralis.app.source_gateway_runtime import compose_sap_b1_source_sync
    from fyralis.connectors.runtime import (
        KafkaConfirmedPublisher,
        PostgresAcquisitionState,
        S3RawObjectStore,
    )
    from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1
    from fyralis.connectors.sap_b1.types import SapB1CredentialsV1
    from tests.support.erp_synthetic import kafka_config, s3_config

    if cycles is not None and cycles < 1:
        raise ValueError("sync cycles must be positive")
    if not 0 <= interval_seconds <= 3600:
        raise ValueError("sync interval must be0..3600 seconds")
    environment_path = root / "runtime-environment.json"
    if not environment_path.exists():
        raise ValueError(
            "sync requires a fresh demo supervisor; original inspection stays unchanged"
        )
    environment = load(environment_path)
    # Reject semantic settings before constructing any transport or database dependency.
    if any(
        str(environment.get(key, "false")).lower() != "false"
        for key in ("FYRALIS_THINK_ENABLED", "FYRALIS_ROUTE_RELEASE_ENABLED")
    ):
        raise ValueError("sync requires Think and route release disabled")
    os.environ.update(environment)
    private = load(root / "private.json")
    installation, bindings = demo_bindings(root)
    configs = bindings[(str(installation.tenant_id), str(installation.source_instance_id))]
    stopped = False

    def stop(signum, frame):
        nonlocal stopped
        stopped = True

    previous = {number: signal.signal(number, stop) for number in (signal.SIGINT, signal.SIGTERM)}
    count = 0
    pages = 0
    latest = None
    owns_lock = False
    try:
        with (root / "sync.lock").open("a") as lock:
            (root / "sync.lock").chmod(0o600)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                owns_lock = True
            except BlockingIOError:
                raise RuntimeError("another foreground sync owns this demo") from None

            def connect():
                return psycopg.connect(private["database_dsn"])

            def resolve(reference):
                value = _read_bounded_json(
                    str(root / "credentials.json"), limit=16384, private=True
                )
                if value["credential_reference"] != reference:
                    raise ValueError("SAP mounted credential binding differs")
                return SapB1CredentialsV1(value["CompanyDB"], value["UserName"], value["Password"])

            with ExitStack() as stack:
                objects = stack.enter_context(S3RawObjectStore(s3_config()))
                publisher = KafkaConfirmedPublisher(kafka_config())
                stack.callback(publisher.close)
                pipeline = stack.enter_context(
                    native_pipeline(
                        connect,
                        installation,
                        bindings,
                        objects,
                        publisher,
                        "retained-" + root.name,
                        observe=False,
                    )
                )
                executors = tuple(
                    SapB1CloudExecutorV1(
                        state=PostgresAcquisitionState(connect),
                        installation=installation,
                        config=config,
                        resolve_credential=resolve,
                        objects=objects,
                        reader=objects,
                        broker=publisher,
                        clock=lambda: datetime.now(UTC),
                        provider_ssl_context=ssl.create_default_context(
                            cafile=environment["FYRALIS_ERP_TLS_CA"]
                        ),
                    )
                    for config in configs
                )
                runner = compose_sap_b1_source_sync(
                    executors=executors,
                    deliver_pending=lambda: drain_sync_deliveries(
                        pipeline, connect, installation, objects
                    ),
                    ground_and_authorize=lambda: ground_pending(connect, installation),
                    shutdown_requested=lambda: stopped,
                )
                while not stopped and (cycles is None or count < cycles):
                    from dataclasses import asdict

                    result = runner.run_cycle()
                    count += 1
                    pages += result.pages
                    latest = asdict(result)
                    write_json(
                        root / "sync-proof.json",
                        {
                            "state": "stopped" if stopped else "cycle_complete",
                            "cycles": count,
                            "pages": pages,
                            "latest_cycle": latest,
                            "outbox_consumed": False,
                            "think_execution": False,
                        },
                    )
                    if cycles is not None and count >= cycles:
                        break
                    deadline = time.monotonic() + interval_seconds
                    while not stopped and time.monotonic() < deadline:
                        time.sleep(min(0.1, max(0, deadline - time.monotonic())))
    except Exception as error:
        failure = {
            "state": "action_required",
            "cycles": count,
            "pages": pages,
            "latest_cycle": latest,
            "error_type": type(error).__name__,
            "next_action": "Correct native source authority, credentials or grounding; explicitly rerun sync. Native checkpoints and provider budgets are retained.",
            "outbox_consumed": False,
            "think_execution": False,
        }
        if owns_lock:
            write_json(root / "sync-proof.json", failure)
        return failure
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)
    return {
        "state": "stopped" if stopped else "complete",
        "cycles": count,
        "pages": pages,
        "latest_cycle": latest,
        "outbox_consumed": False,
        "think_execution": False,
    }


def supervisor(root: Path) -> int:
    os.umask(0o077)
    import ssl

    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    from fyralis.connectors.runtime import (
        AcquisitionInstallationV1,
        AcquisitionLaneV1,
        AcquisitionResourceV1,
        PostgresAcquisitionState,
        provision_ingestion_topics_v1,
    )
    from fyralis.connectors.sap_b1.acquisition import sap_b1_authority_digest
    from fyralis.connectors.sap_b1.types import SapB1ConfigV1
    from fyralis.foundation import SourceInstanceId, TenantId
    from scripts.migrate import apply_migrations
    from scripts.qualify_sap_b1 import preflight
    from tests.support.erp_synthetic import kafka_config
    from tests.support.sap_b1_simulator import SapB1Simulator

    status = {"name": root.name, "state": "starting", "supervisor_pid": os.getpid()}
    write_json(root / "status.json", status)
    preflight()  # Fail before creating any owned infrastructure.
    spec = importlib.util.spec_from_file_location(
        "erp_demo_infra", Path(__file__).with_name("run.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    status = {"name": root.name, "state": "starting", "supervisor_pid": os.getpid()}
    write_json(root / "status.json", status)
    with ExitStack() as stack:
        environment, infrastructure = stack.enter_context(module.infrastructure())
        os.environ.update(environment)
        write_json(root / "runtime-environment.json", sync_runtime_environment(environment))
        database = "sap_b1_demo_" + secrets.token_hex(6)
        admin_dsn = environment["FYRALIS_TEST_ADMIN_DSN"]
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            oid = admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone()[0]
        database_dsn = make_conninfo(admin_dsn, dbname=database)
        inspection_password = secrets.token_hex(24)
        with psycopg.connect(database_dsn) as connection:
            apply_migrations(connection)
            connection.execute(
                sql.SQL("CREATE ROLE sap_demo_reader LOGIN PASSWORD {}").format(
                    sql.Literal(inspection_password)
                )
            )
            for schema in ("connector_runtime", "evidence", "ingestion"):
                connection.execute(
                    sql.SQL("GRANT USAGE ON SCHEMA {} TO sap_demo_reader").format(
                        sql.Identifier(schema)
                    )
                )
                connection.execute(
                    sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO sap_demo_reader").format(
                        sql.Identifier(schema)
                    )
                )
        private = {
            "database_dsn": database_dsn,
            "admin_dsn": admin_dsn,
            "inspection_dsn": make_conninfo(
                database_dsn, user="sap_demo_reader", password=inspection_password
            ),
            "database": database,
            "database_oid": oid,
        }
        write_json(root / "private.json", private)
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(
            environment["FYRALIS_ERP_TLS_SERVER_CERTIFICATE"],
            environment["FYRALIS_ERP_TLS_SERVER_KEY"],
        )
        service = stack.enter_context(
            SapB1Simulator(server, service_path="/proxy/b1s/v2", max_contacts=256)
        )
        configs = tuple(
            SapB1ConfigV1(service_root=service.service_root, company_db="FIXTURE_ALPHA", resource=r)
            for r in RESOURCES
        )
        installation = AcquisitionInstallationV1(
            tenant_id=TenantId("sap-demo-tenant"),
            source_instance_id=SourceInstanceId("sap-demo-source"),
            connector_installation_id="sap-demo-installation",
            installation_generation=1,
            source_type="sap_b1",
            authority_digest=sap_b1_authority_digest(configs[0]),
            credential_reference=configs[0].credential_ref,
            enabled=True,
        )
        state = PostgresAcquisitionState(lambda: psycopg.connect(database_dsn))
        now = datetime.now(UTC)
        state.register_installation(installation, now=now)
        public = {
            "installation": installation.model_dump(mode="json"),
            "configs": [c.model_dump(mode="json") for c in configs],
        }
        write_json(root / "approved.json", public)
        for config in configs:
            write_json(
                root / (config.resource + ".json"),
                {**public, "configs": [config.model_dump(mode="json")]},
            )
            state.register_resource(
                AcquisitionResourceV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    connector_installation_id=installation.connector_installation_id,
                    installation_generation=1,
                    resource_id=config.resource,
                    lane=AcquisitionLaneV1.LIVE,
                ),
                now=now,
            )
        write_json(
            root / "credentials.json",
            {"credential_reference": configs[0].credential_ref, **service.credentials()},
        )
        provision_ingestion_topics_v1(kafka_config())
        status.update(
            topology_owner=environment["FYRALIS_ERP_DOCKER_GATEWAY_NETWORK"].removesuffix(
                "-gateway"
            ),
            tls_lifetime_days=2,
            contact_history_limit=256,
            service_root=service.service_root,
            source_instance_id=str(installation.source_instance_id),
            resources=list(RESOURCES),
            state="ready",
            database=database,
            database_oid=oid,
            infrastructure=infrastructure,
            retained_for="current user inspection; explicit stop retires only this topology",
            scope="fabricated SAP B1 HTTPS / native TLS PostgreSQL / S3-KMS / mTLS Kafka",
        )
        write_json(root / "status.json", status)
        while True:
            if (root / "mutation.request").exists():
                request = load(root / "mutation.request")
                (root / "mutation.request").unlink()
                try:
                    if request["resource"] not in RESOURCES:
                        raise ValueError("unapproved fabricated resource")
                    service.replace_records(
                        "FIXTURE_ALPHA", request["resource"], request["records"]
                    )
                    mutation = {
                        "state": "mutated",
                        "resource": request["resource"],
                        "records": len(request["records"]),
                        "real_sap_write": False,
                    }
                except Exception as error:
                    mutation = {"state": "mutation_failed", "error_type": type(error).__name__}
                write_json(root / "mutation-proof.json", mutation)
            if (root / "run.request").exists() and status["state"] == "ready":
                (root / "run.request").unlink()
                status.update(state="running")
                write_json(root / "status.json", status)
                try:
                    proof = run_scan(root, service, private)
                    write_json(root / "proof.json", proof)
                    status.update(state="complete", proof="proof.json")
                except Exception as error:
                    # SDK/HTTP exceptions can carry credentials. Retain only their type.
                    status.update(state="failed", error_type=type(error).__name__)
                write_json(root / "status.json", status)
            if (root / "stop.request").exists():
                (root / "stop.request").unlink()
                try:
                    with psycopg.connect(admin_dsn, autocommit=True) as admin:
                        drop_owned_database(admin, database, oid)
                    status.pop("stop_refused", None)
                    status.pop("stop_error_type", None)
                    break
                except Exception as error:
                    status.update(stop_refused=True, stop_error_type=type(error).__name__)
                    write_json(root / "status.json", status)
            time.sleep(0.2)
    status.update(state="stopped", owned_database_absent=True, owned_topology_retired=True)
    write_json(root / "status.json", status)
    # Private operator files and compact proof survive; credentials no longer usable.
    return 0


def wait_state(root: Path, expected: set[str], timeout: float) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if (root / "status.json").exists():
            status = load(root / "status.json")
            if status["state"] in expected or status.get("stop_refused"):
                return status
        time.sleep(0.2)
    raise RuntimeError("bounded demo command wait exceeded; inspect status")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "start",
            "run",
            "sync",
            "mutate",
            "ground",
            "app",
            "status",
            "sql",
            "stop",
            "_supervise",
        ),
    )
    parser.add_argument("--name", required=True)
    parser.add_argument(
        "--query", help="one read-only SQL statement; default is native boundary counts"
    )
    parser.add_argument(
        "--lineage", action="store_true", help="show actual typed durable lineage IDs"
    )
    parser.add_argument(
        "--cycles", type=int, help="finite foreground sync cycles; default until Ctrl-C"
    )
    parser.add_argument("--interval-seconds", type=float, default=5.0)
    parser.add_argument("--after-evidence-id", default="", help="next native app page cursor")
    parser.add_argument("--limit", type=int, default=128, help="native app page size1..128")
    parser.add_argument("--resource", choices=RESOURCES, default="Items")
    parser.add_argument(
        "--records-file", type=Path, help="fabricated local simulator replacement JSON array"
    )
    args = parser.parse_args()
    root = state_directory(args.name)
    if args.action == "_supervise":
        try:
            return supervisor(root)
        except Exception as error:
            status = load(root / "status.json") if (root / "status.json").exists() else {}
            status.update(state="startup_failed", error_type=type(error).__name__)
            write_json(root / "status.json", status)
            return 1
    if args.action == "start":
        BASE.mkdir(parents=True, exist_ok=True, mode=0o700)
        root.mkdir(mode=0o700)  # Existing names are never overwritten.
        with (root / "supervisor.log").open("x") as log:
            (root / "supervisor.log").chmod(0o600)
            subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "_supervise", "--name", args.name],
                cwd=REPO,
                env={**os.environ, "PYTHONPATH": "src:."},
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
        result = wait_state(root, {"ready", "failed", "startup_failed"}, 120)
    elif args.action == "run":
        if load(root / "status.json")["state"] != "ready":
            raise ValueError("run requires fresh ready demo; no implicit refresh or retry")
        write_json(root / "run.request", {})
        result = wait_state(root, {"complete", "failed"}, 300)
    elif args.action == "mutate":
        from fyralis.app.sap_b1_runtime import _read_bounded_json

        if args.records_file is None or not (root / "runtime-environment.json").exists():
            raise ValueError("mutation requires a fresh local demo and fabricated records file")
        records = _read_bounded_json(str(args.records_file), limit=65536)
        if not isinstance(records, list) or not 0 <= len(records) <= 512:
            raise ValueError("fabricated replacement requires0..512 records")
        (root / "mutation-proof.json").unlink(missing_ok=True)
        write_json(root / "mutation.request", {"resource": args.resource, "records": records})
        deadline = time.monotonic() + 10
        while not (root / "mutation-proof.json").exists():
            if time.monotonic() >= deadline:
                raise RuntimeError("local mutation wait exceeded; private request retained")
            time.sleep(0.1)
        result = load(root / "mutation-proof.json")
    elif args.action == "sync":
        if load(root / "status.json")["state"] not in {"ready", "complete"}:
            raise ValueError("sync requires a ready retained topology")
        result = run_sync(root, cycles=args.cycles, interval_seconds=args.interval_seconds)
    elif args.action == "stop":
        status = load(root / "status.json")
        status.pop("stop_refused", None)
        write_json(root / "status.json", status)
        write_json(root / "stop.request", {})
        result = wait_state(root, {"stopped"}, 60)
    elif args.action in {"ground", "app"}:
        import psycopg

        if load(root / "status.json")["state"] not in {"ready", "complete"}:
            raise ValueError("ground/app require a ready retained topology")
        private = load(root / "private.json")
        installation, _ = demo_bindings(root)

        def connect():
            return psycopg.connect(private["database_dsn"])

        operation = ground_existing if args.action == "ground" else read_existing_app
        result = operation(
            connect,
            installation,
            **(
                {"after_evidence_id": args.after_evidence_id, "limit": args.limit}
                if args.action == "app"
                else {}
            ),
        )
        write_json(root / (args.action + "-proof.json"), result)
    elif args.action == "sql":
        result = inspect_sql(
            load(root / "private.json"),
            args.query or (LINEAGE_SQL if args.lineage else SUMMARY_SQL),
        )
    else:
        result = load(root / "status.json")
        if (root / "sync-proof.json").exists():
            result["sync"] = load(root / "sync-proof.json")
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return int(
        result.get("state") in {"failed", "startup_failed", "mutation_failed", "action_required"}
        or result.get("stop_refused", False)
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(
            f"SAP demo command failed: {type(error).__name__}; private state retained",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
