from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest

from fyralis.connectors.mcp.runtime import (
    InMemoryMcpCycleStore,
    McpCycleConflict,
    McpCyclePlanV1,
    McpLanePolicyV1,
    McpPageCommitV1,
    McpRawCustodyReceiptV1,
    McpRetryExhausted,
    McpSourceV1,
    McpTerminalDispositionV1,
    PostgresMcpCycleStore,
    mcp_cycle_id_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    capture_raw_page_v3,
)

NOW = datetime(2026, 11, 4, 10, tzinfo=UTC)
AUTHORITY = "a" * 64


def _policy(**changes: object) -> McpLanePolicyV1:
    values: dict[str, object] = {
        "lane": "fast_refresh",
        "changed_interval": timedelta(minutes=2),
        "stable_interval": timedelta(minutes=15),
        "incomplete_interval": timedelta(seconds=20),
        "max_retry_after": timedelta(minutes=5),
        "retry_limit": 2,
    }
    values.update(changes)
    return McpLanePolicyV1(**values)


def _plan(**changes: object) -> McpCyclePlanV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-a",
        "source_instance_id": "jira:tenant-a",
        "connector_installation_id": "installation-a",
        "installation_generation": 3,
        "source": McpSourceV1.JIRA,
        "authority_digest": AUTHORITY,
        "opened_at": NOW,
        "lane_policy": _policy(),
        "resource_ids": ("project/OPS", "project/PLATFORM"),
        "reconciliation": True,
    }
    values.update(changes)
    values.setdefault(
        "cycle_id",
        mcp_cycle_id_v1(
            tenant_id=str(values["tenant_id"]),
            source_instance_id=str(values["source_instance_id"]),
            connector_installation_id=str(values["connector_installation_id"]),
            installation_generation=int(values["installation_generation"]),
            source=McpSourceV1(values["source"]),
            lane=str(values["lane_policy"].lane),  # type: ignore[union-attr]
            authority_digest=str(values["authority_digest"]),
            resource_ids=tuple(values["resource_ids"]),  # type: ignore[arg-type]
            opened_at=values["opened_at"],  # type: ignore[arg-type]
        ),
    )
    return McpCyclePlanV1(**values)


def _custody(
    capture: str, raw: bytes = b"page", *, resource_id: str = "placeholder"
) -> McpRawCustodyReceiptV1:
    digest = hashlib.sha256(raw).hexdigest()
    command = RawCaptureCommandV3(
        tenant_id="tenant-a",
        source_instance_id="jira:tenant-a",
        connector_installation_id="installation-a",
        installation_generation=3,
        capture_id=capture,
        captured_at=NOW,
        ingress_kind="mcp_tool_call",
        resource_kind="mcp_cycle_page",
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.jira",
    )

    class Page:
        installation_generation = 3
        raw_response = raw
        raw_digest = digest

    return McpRawCustodyReceiptV1(
        authority_digest=AUTHORITY,
        custody=capture_raw_page_v3(
            command,
            Page(),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        ),
    )


def _page(
    resource_id: str,
    capture: str,
    *,
    raw: bytes = b"page",
    cursor_before: str | None = None,
    cursor_after: str | None = None,
    cursor_version: int = 0,
    terminal: McpTerminalDispositionV1 | None = None,
    detail: str | None = None,
) -> McpPageCommitV1:
    return McpPageCommitV1(
        resource_id=resource_id,
        custody=_custody(capture, raw, resource_id=resource_id),
        page_digest=hashlib.sha256(raw).hexdigest(),
        cursor_before=cursor_before,
        cursor_after=cursor_after,
        expected_cursor_version=cursor_version,
        terminal_disposition=terminal,
        disposition_detail=detail,
    )


def test_contract_restricts_sources_and_keeps_lane_cadence_source_owned() -> None:
    assert {source.value for source in McpSourceV1} == {
        "aws",
        "figma",
        "github",
        "jira",
        "miro",
        "notion",
        "slack",
    }
    fast = _policy(changed_interval=timedelta(seconds=30))
    reconciliation = _policy(lane="complete_reconciliation", changed_interval=timedelta(hours=12))

    assert fast.changed_interval != reconciliation.changed_interval
    assert fast.lane != reconciliation.lane


def test_restart_recovers_expired_lease_and_exact_page_replay_is_idempotent() -> None:
    store = InMemoryMcpCycleStore()
    plan = _plan()
    store.start_cycle(plan, now=NOW)
    first = store.acquire_cycle(plan, owner_id="worker-1", now=NOW, ttl=timedelta(seconds=5))

    restarted = store.acquire_cycle(
        plan, owner_id="worker-2", now=NOW + timedelta(seconds=6), ttl=timedelta(minutes=1)
    )
    page = _page(
        "project/OPS",
        "1" * 32,
        cursor_after="next-page",
    )
    checkpoint = store.record_page(plan, restarted, page, now=NOW + timedelta(seconds=7))
    replay = store.record_page(plan, restarted, page, now=NOW + timedelta(seconds=8))

    assert restarted.fencing_token == first.fencing_token + 1
    assert checkpoint == replay
    assert checkpoint.cursor_value == "next-page"
    assert checkpoint.cursor_version == 1


def test_advancement_requires_exact_raw_custody_and_conflicts_fail_closed() -> None:
    store = InMemoryMcpCycleStore()
    plan = _plan()
    store.start_cycle(plan, now=NOW)
    lease = store.acquire_cycle(plan, owner_id="worker", now=NOW, ttl=timedelta(minutes=1))

    wrong_bytes = _page("project/OPS", "2" * 32).model_copy(update={"page_digest": "b" * 64})
    with pytest.raises(McpCycleConflict, match="bytes"):
        store.record_page(plan, lease, wrong_bytes, now=NOW)

    wrong_authority = _page("project/OPS", "3" * 32).model_copy(
        update={"custody": _custody("3" * 32).model_copy(update={"authority_digest": "c" * 64})}
    )
    with pytest.raises(McpCycleConflict, match="authority"):
        store.record_page(plan, lease, wrong_authority, now=NOW)

    stored = _page("project/OPS", "4" * 32, cursor_after="one")
    store.record_page(plan, lease, stored, now=NOW)
    with pytest.raises(McpCycleConflict, match="capture"):
        store.record_page(
            plan,
            lease,
            _page("project/OPS", "4" * 32, raw=b"different", cursor_after="two"),
            now=NOW,
        )
    with pytest.raises(McpCycleConflict, match="cursor"):
        store.record_page(
            plan,
            lease,
            _page("project/OPS", "5" * 32, cursor_version=0),
            now=NOW,
        )


def test_partial_cycle_cannot_seal_or_authorize_reconciliation() -> None:
    store = InMemoryMcpCycleStore()
    plan = _plan()
    store.start_cycle(plan, now=NOW)
    lease = store.acquire_cycle(plan, owner_id="worker", now=NOW, ttl=timedelta(minutes=1))
    store.record_page(
        plan,
        lease,
        _page(
            "project/OPS",
            "6" * 32,
            terminal=McpTerminalDispositionV1.OBSERVED,
        ),
        now=NOW,
    )

    with pytest.raises(McpCycleConflict, match="partial"):
        store.seal_cycle(plan, lease, change_outcome="changed", now=NOW)


def test_sealed_coverage_receipt_is_exact_immutable_and_accounts_for_gaps() -> None:
    store = InMemoryMcpCycleStore()
    plan = _plan()
    store.start_cycle(plan, now=NOW)
    lease = store.acquire_cycle(plan, owner_id="worker", now=NOW, ttl=timedelta(minutes=1))
    store.record_page(
        plan,
        lease,
        _page(
            "project/OPS",
            "7" * 32,
            terminal=McpTerminalDispositionV1.OBSERVED,
        ),
        now=NOW,
    )
    store.record_page(
        plan,
        lease,
        _page(
            "project/PLATFORM",
            "8" * 32,
            terminal=McpTerminalDispositionV1.INACCESSIBLE,
            detail="provider denied the configured root",
        ),
        now=NOW,
    )

    receipt = store.seal_cycle(
        plan, lease, change_outcome="changed", now=NOW + timedelta(seconds=1)
    )
    replay = store.seal_cycle(
        plan, lease, change_outcome="changed", now=NOW + timedelta(minutes=10)
    )

    assert receipt == replay
    assert receipt.complete_within_mcp_boundary is True
    assert receipt.reconciliation_allowed is False
    assert receipt.next_eligible_at == NOW + timedelta(seconds=1, minutes=2)
    assert [(item.resource_id, item.disposition.value) for item in receipt.resources] == [
        ("project/OPS", "observed"),
        ("project/PLATFORM", "inaccessible"),
    ]
    assert receipt.receipt_digest == hashlib.sha256(receipt.canonical_payload()).hexdigest()


def test_change_outcome_selects_fast_or_quiet_source_policy_cadence() -> None:
    changed_store = InMemoryMcpCycleStore()
    changed_plan = _plan(resource_ids=("project/OPS",))
    changed_store.start_cycle(changed_plan, now=NOW)
    changed_lease = changed_store.acquire_cycle(
        changed_plan, owner_id="changed", now=NOW, ttl=timedelta(minutes=1)
    )
    changed_store.record_page(
        changed_plan,
        changed_lease,
        _page("project/OPS", "d" * 32, terminal=McpTerminalDispositionV1.OBSERVED),
        now=NOW,
    )
    changed = changed_store.seal_cycle(
        changed_plan, changed_lease, change_outcome="changed", now=NOW
    )

    stable_store = InMemoryMcpCycleStore()
    stable_plan = _plan(resource_ids=("project/OPS",))
    stable_store.start_cycle(stable_plan, now=NOW)
    stable_lease = stable_store.acquire_cycle(
        stable_plan, owner_id="stable", now=NOW, ttl=timedelta(minutes=1)
    )
    stable_store.record_page(
        stable_plan,
        stable_lease,
        _page("project/OPS", "e" * 32, terminal=McpTerminalDispositionV1.OBSERVED),
        now=NOW,
    )
    stable = stable_store.seal_cycle(stable_plan, stable_lease, change_outcome="stable", now=NOW)

    assert changed.change_outcome == "changed"
    assert changed.next_eligible_at == NOW + changed_plan.lane_policy.changed_interval
    assert stable.change_outcome == "stable"
    assert stable.next_eligible_at == NOW + stable_plan.lane_policy.stable_interval
    with pytest.raises(McpCycleConflict, match="outcome is immutable"):
        changed_store.seal_cycle(changed_plan, changed_lease, change_outcome="stable", now=NOW)


def test_rate_deferral_is_capped_and_retry_budget_fails_closed() -> None:
    store = InMemoryMcpCycleStore()
    plan = _plan(lane_policy=_policy(max_retry_after=timedelta(seconds=45), retry_limit=1))
    store.start_cycle(plan, now=NOW)
    lease = store.acquire_cycle(plan, owner_id="worker", now=NOW, ttl=timedelta(minutes=1))

    deferred = store.defer_rate_limit(plan, lease, retry_after=timedelta(hours=1), now=NOW)
    assert deferred.next_eligible_at == NOW + timedelta(seconds=45)
    recovered = store.acquire_cycle(
        plan,
        owner_id="worker-2",
        now=NOW + timedelta(seconds=45),
        ttl=timedelta(minutes=1),
    )
    with pytest.raises(McpRetryExhausted):
        store.defer_rate_limit(
            plan, recovered, retry_after=timedelta(seconds=1), now=NOW + timedelta(seconds=45)
        )


def test_successor_cycle_waits_for_source_policy_and_carries_durable_checkpoint() -> None:
    store = InMemoryMcpCycleStore()
    plan = _plan(resource_ids=("project/OPS",))
    store.start_cycle(plan, now=NOW)
    lease = store.acquire_cycle(plan, owner_id="worker", now=NOW, ttl=timedelta(minutes=1))
    store.record_page(
        plan,
        lease,
        _page(
            "project/OPS",
            "a" * 32,
            cursor_after="provider-cursor",
            terminal=McpTerminalDispositionV1.OBSERVED,
        ),
        now=NOW,
    )
    receipt = store.seal_cycle(plan, lease, change_outcome="changed", now=NOW)
    successor = _plan(
        opened_at=receipt.next_eligible_at - timedelta(seconds=1),
        resource_ids=("project/OPS",),
    )

    with pytest.raises(McpCycleConflict, match="not yet eligible"):
        store.start_cycle(successor, now=receipt.next_eligible_at - timedelta(seconds=1))

    store.start_cycle(successor, now=receipt.next_eligible_at)
    successor_lease = store.acquire_cycle(
        successor,
        owner_id="worker-2",
        now=receipt.next_eligible_at,
        ttl=timedelta(minutes=1),
    )
    checkpoint = store.record_page(
        successor,
        successor_lease,
        _page(
            "project/OPS",
            "b" * 32,
            cursor_before="provider-cursor",
            cursor_after="provider-cursor-2",
            cursor_version=1,
            terminal=McpTerminalDispositionV1.OBSERVED,
        ),
        now=receipt.next_eligible_at,
    )

    assert checkpoint.cursor_version == 2
    assert checkpoint.cursor_value == "provider-cursor-2"
    assert checkpoint.page_count == 1


@pytest.mark.postgres
def test_postgres_store_recovers_and_seals_after_new_process(
    postgres_database_url: str,
) -> None:
    migration = (
        Path(__file__).parents[2]
        / "migrations"
        / "connector_runtime"
        / "024_mcp_near_live_runtime.sql"
    ).read_text()
    with psycopg.connect(postgres_database_url) as connection:
        exists = connection.execute("SELECT to_regclass('connector_runtime.mcp_cycles')").fetchone()
        if exists is None or exists[0] is None:
            connection.execute(migration)
        connection.commit()

    def connect() -> psycopg.Connection[tuple[object, ...]]:
        return psycopg.connect(postgres_database_url)

    plan = _plan(resource_ids=("project/OPS",))
    first = PostgresMcpCycleStore(connect)
    first.start_cycle(plan, now=NOW)
    abandoned = first.acquire_cycle(plan, owner_id="worker-1", now=NOW, ttl=timedelta(seconds=5))

    restarted = PostgresMcpCycleStore(connect)
    lease = restarted.acquire_cycle(
        plan, owner_id="worker-2", now=NOW + timedelta(seconds=6), ttl=timedelta(minutes=1)
    )
    page = _page("project/OPS", "9" * 32, terminal=McpTerminalDispositionV1.OBSERVED)
    assert restarted.record_page(plan, lease, page, now=NOW + timedelta(seconds=7)) == (
        restarted.record_page(plan, lease, page, now=NOW + timedelta(seconds=8))
    )
    receipt = restarted.seal_cycle(
        plan, lease, change_outcome="changed", now=NOW + timedelta(seconds=9)
    )

    assert lease.fencing_token == abandoned.fencing_token + 1
    assert receipt.complete_within_mcp_boundary is True
