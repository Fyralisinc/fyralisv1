#!/usr/bin/env python3
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.connectors import SyntheticRawEvent, normalize_synthetic
from fyralis.evidence import (
    AppendDisposition,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SemanticRoute,
    SourceDescriptor,
)
from fyralis.foundation import FrozenClock, SourceInstanceId, TenantId
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]


def _raw(
    tenant: TenantId,
    revision: str,
    order: int,
    *,
    predecessor: str | None = None,
) -> SyntheticRawEvent:
    return SyntheticRawEvent(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("i1-synthetic"),
        item_key="atlas-approval",
        revision_key=revision,
        predecessor_revision_key=predecessor,
        revision_order=order,
        kind=EvidenceKind.TICKET,
        text=f"Atlas approval state at {revision}.",
        author="synthetic:user",
        locator=f"synthetic://atlas-approval/{revision}",
        required_compartments=("atlas",),
        attributes=(("revision", revision),),
    )


def _run_i0() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_i0.py")], check=True)


def main() -> int:
    _run_i0()
    database = f"fyralis_i1_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("I1 requires a reachable local PostgreSQL server") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))

    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        instant = datetime(2026, 8, 9, 12, 0, tzinfo=UTC)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        ledger = EvidenceLedger(connect, clock=FrozenClock(instant))
        tenant = TenantId("i1-tenant")
        ledger.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=SourceInstanceId("i1-synthetic"),
                descriptor_version=1,
                source_type="synthetic",
                semantic_role="operational record",
                authority_notes="authoritative for this I1 fixture",
                freshness_notes="synchronous synthetic delivery",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
        first_candidate = normalize_synthetic(_raw(tenant, "r1", 1))
        first = ledger.append(first_candidate, "i1-first")
        duplicate = ledger.append(first_candidate, "i1-duplicate")
        advance = ledger.append(
            normalize_synthetic(_raw(tenant, "r2", 2, predecessor="r1")),
            "i1-advance",
        )
        late = ledger.append(
            normalize_synthetic(_raw(tenant, "r0", 0)),
            "i1-late",
        )

        assert first.disposition == AppendDisposition.INSERTED_INITIAL
        assert first.semantic_route == SemanticRoute.ASSIMILATE
        assert duplicate.disposition == AppendDisposition.DUPLICATE
        assert duplicate.semantic_route == SemanticRoute.NONE
        assert advance.disposition == AppendDisposition.INSERTED_HEAD_ADVANCE
        assert advance.semantic_route == SemanticRoute.RECONCILE
        assert late.disposition == AppendDisposition.INSERTED_HISTORICAL
        assert late.semantic_route == SemanticRoute.NONE
        assert late.evidence.historical_no_semantic_route

        events = ledger.claim_outbox(
            tenant,
            "i1-worker",
            10,
            instant + timedelta(minutes=1),
        )
        assert len(events) == 2
        assert {event.semantic_route for event in events} == {
            SemanticRoute.ASSIMILATE,
            SemanticRoute.RECONCILE,
        }
        for event in events:
            ledger.acknowledge_outbox(tenant, event.event_id, "i1-worker")

        head = ledger.head(tenant, SourceInstanceId("i1-synthetic"), "atlas-approval")
        assert head is not None and head.revision_key == "r2"
        with psycopg.connect(database_url) as connection:
            item_count = connection.execute("SELECT count(*) FROM evidence.items").fetchone()
            route_count = connection.execute(
                "SELECT count(*) FROM evidence.route_outbox"
            ).fetchone()
            assert item_count is not None and item_count[0] == 3
            assert route_count is not None and route_count[0] == 2
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )

    print("I1: PASS — normalized event, immutable Evidence, exclusive route, replay and history")
    print("I1 makes no Object, Memory, retrieval, model-quality or production claim.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
