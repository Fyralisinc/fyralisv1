"""Focused observer mechanics plus an unexecuted native admission count witness."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from fyralis.connectors.erp_synthetic.gateway import ErpGatewayMount
from fyralis.connectors.runtime import AcquisitionStateConflict
from tests.connectors.test_erp_acquisition_postgres import setup as setup
from tests.support.erp_gateway_sql_work import GatewaySqlWorkObserver


class FakeConnection:
    def __init__(self) -> None:
        self.transaction_marker = object()

    def __enter__(self) -> FakeConnection:
        return self

    def __exit__(self, *args: Any) -> None:
        pass

    def transaction(self) -> object:
        return self.transaction_marker

    def cursor(self) -> FakeConnection:
        return self

    def execute(self, *args: Any, **kwargs: Any) -> FakeConnection:
        return self


def test_counter_preserves_native_contexts_results_and_sanitizes_parameters(tmp_path: Path) -> None:
    native = FakeConnection()
    observer = GatewaySqlWorkObserver(lambda: native, tmp_path / "work.jsonl")

    def authorize() -> object:
        for index in range(3):
            with observer.connect() as connection:
                assert connection.transaction() is native.transaction_marker
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT * FROM connector_runtime.ingestion_installations WHERE id=%s",
                        ("DO-NOT-RETAIN",),
                    )
                    cursor.execute(
                        "SELECT * FROM connector_runtime.ingestion_resources WHERE id=%s",
                        ("DO-NOT-RETAIN",),
                    )
                    cursor.execute(
                        ("UPDATE" if index == 1 else "SELECT")
                        + " connector_runtime.ingestion_resources SET x=%s",
                        ("DO-NOT-RETAIN",),
                    )
        return native

    assert observer.route("authorize", authorize)() is native
    receipt = (tmp_path / "work.jsonl").read_text()
    row = json.loads(receipt)
    assert row["connections"] == 3 and sum(row["statements"].values()) == 9
    assert row["statements"]["UPDATE:ingestion_resources"] == 1
    assert row["status"] == "returned" and "DO-NOT-RETAIN" not in receipt
    assert "WHERE" not in receipt and "SET" not in receipt


def test_observer_preserves_original_exception_and_does_not_replace_result_on_write_failure(
    tmp_path: Path,
) -> None:
    observer = GatewaySqlWorkObserver(FakeConnection, tmp_path / "missing" / "work.jsonl")
    error = RuntimeError("native exception")

    def fail() -> None:
        raise error

    with pytest.raises(RuntimeError) as caught:
        observer.route("authorize", fail)()
    assert caught.value is error
    assert observer.route("issue", lambda: 42)() == 42


@pytest.mark.postgres
def test_native_authorize_work_baseline_and_forged_intent_nonspend(
    setup: Any, tmp_path: Path
) -> None:
    executor, _, service, calls = setup
    mount = ErpGatewayMount([executor], peer_companies={})
    assignment = mount.issue(company=executor.company_id, resource_id="parties")
    observer = GatewaySqlWorkObserver(executor.state._connect, tmp_path / "work.jsonl")
    executor.state._connect = observer.connect
    authorize = observer.route("authorize", mount.authorize)
    try:
        for update in (
            {"expires_at": assignment.expires_at + timedelta(hours=1)},
            {"cursor_version_before": 1},
        ):
            with pytest.raises((ValueError, AcquisitionStateConflict)):
                authorize(assignment.model_copy(update=update), company=executor.company_id)
            assert not mount.permits
            assert (
                executor.state.provider_attempt_count(
                    executor.installation, mount._lease(assignment), now=executor.clock()
                )
                == 0
            )
        authorize(assignment, company=executor.company_id)
        row = json.loads((tmp_path / "work.jsonl").read_text().splitlines()[-1])
        assert row["connections"] == 2
        assert row["statements"] == {
            "SELECT:ingestion_installations": 3,
            "SELECT:ingestion_resources": 2,
            "UPDATE:ingestion_resources": 1,
        }
        assert assignment.identity_digest() in mount.permits
        assert calls == [] and service.reads == 0 and executor.objects.write_count == 0
    finally:
        mount.close()


@pytest.mark.postgres
@pytest.mark.parametrize(
    "fault", ["forged_expiry", "forged_version", "opaque_cursor", "postlock_expiry"]
)
def test_native_assignment_guard_duties_do_not_spend_and_explicit_correction_completes(
    setup: Any, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    import base64

    from fyralis.connectors.erp_synthetic.assignment import ErpCompletionV1
    from fyralis.connectors.erp_synthetic.synthetic import read_page

    executor, resource, service, calls = setup
    mount = ErpGatewayMount([executor], peer_companies={})
    assignment = mount.issue(company=executor.company_id, resource_id="parties")
    now = executor.clock()
    checked = assignment
    original_lease_row = executor.state._lease_row
    if fault == "forged_expiry":
        checked = assignment.model_copy(
            update={"expires_at": assignment.expires_at + timedelta(seconds=1)}
        )
    elif fault == "forged_version":
        checked = assignment.model_copy(
            update={"cursor_version_before": assignment.cursor_version_before + 1}
        )
    elif fault == "opaque_cursor":
        with executor.state._connect() as connection:
            connection.execute(
                "UPDATE connector_runtime.ingestion_resources SET cursor_value=%s WHERE connector_installation_id=%s",
                ("opaque:wrong-current-position", executor.installation.connector_installation_id),
            )
    else:
        moments = [now]
        executor.clock = lambda: moments[0]

        def crossed_expiry(cursor: Any, lease: Any, *, for_update: bool) -> Any:
            row = original_lease_row(cursor, lease, for_update=for_update)
            if for_update:
                moments[0] = now + timedelta(seconds=61)
            return row

        monkeypatch.setattr(executor.state, "_lease_row", crossed_expiry)
    try:
        with pytest.raises((ValueError, AcquisitionStateConflict)):
            mount.authorize(checked, company=executor.company_id)
        assert not mount.permits and service.reads == 0 and calls == []
        monkeypatch.setattr(executor.state, "_lease_row", original_lease_row)
        executor.clock = lambda: now
        assert (
            executor.state.provider_attempt_count(
                executor.installation, mount._lease(assignment), now=now
            )
            == 0
        )
        if fault == "opaque_cursor":
            with executor.state._connect() as connection:
                connection.execute(
                    "UPDATE connector_runtime.ingestion_resources SET cursor_value=NULL WHERE connector_installation_id=%s",
                    (executor.installation.connector_installation_id,),
                )
        mount.authorize(assignment, company=executor.company_id)
        page = read_page(
            endpoint=service.endpoint,
            company_id=executor.company_id,
            resource_kind=executor.resource_kind,
            lane=assignment.lane,
            cursor_before=assignment.cursor_before,
            installation_generation=assignment.installation_generation,
            resolve_credential=executor.resolve_credential,
            bounds=executor.bounds,
        )
        completion = ErpCompletionV1(
            assignment=assignment,
            raw_base64=base64.b64encode(page.raw_response).decode(),
            raw_digest=page.raw_digest,
            raw_length=len(page.raw_response),
            cursor_after=page.envelope.cursor_after,
            cycle_complete=page.envelope.cycle_complete,
        )
        acknowledgement = mount.complete(completion, company=executor.company_id)
        assert acknowledgement.matches(completion)
        assert executor.state.cursor(executor.installation, resource).cursor_version == 1
        assert service.reads == 1 and calls == ["credential"]
        assert executor.objects.write_count == executor.broker.publish_count == 1
    finally:
        mount.close()


@pytest.mark.postgres
def test_native_cloud_reservation_default_keeps_original_sql_work(
    setup: Any, tmp_path: Path
) -> None:
    executor, _, service, calls = setup
    mount = ErpGatewayMount([executor], peer_companies={})
    assignment = mount.issue(company=executor.company_id, resource_id="parties")
    observer = GatewaySqlWorkObserver(executor.state._connect, tmp_path / "cloud.jsonl")
    executor.state._connect = observer.connect
    try:
        count = observer.route("authorize", executor.state.reserve_provider_attempt)(
            executor.installation,
            mount._lease(assignment),
            expected_cursor_version=assignment.cursor_version_before,
            now=executor.clock(),
        )
        row = json.loads((tmp_path / "cloud.jsonl").read_text())
        assert count == 1 and row["connections"] == 1
        assert row["statements"] == {
            "SELECT:ingestion_installations": 1,
            "SELECT:ingestion_resources": 1,
            "UPDATE:ingestion_resources": 1,
        }
        assert calls == [] and service.reads == 0
    finally:
        mount.close()
        executor.state.release_lease(
            executor.installation, mount._lease(assignment), now=executor.clock()
        )


def _actual_page_completion(executor: Any, service: Any, mount: Any, assignment: Any) -> Any:
    import base64

    from fyralis.connectors.erp_synthetic.assignment import ErpCompletionV1
    from fyralis.connectors.erp_synthetic.synthetic import read_page

    page = read_page(
        endpoint=service.endpoint,
        company_id=executor.company_id,
        resource_kind=executor.resource_kind,
        lane=assignment.lane,
        cursor_before=assignment.cursor_before,
        installation_generation=assignment.installation_generation,
        resolve_credential=executor.resolve_credential,
        bounds=executor.bounds,
    )
    return mount.complete(
        ErpCompletionV1(
            assignment=assignment,
            raw_base64=base64.b64encode(page.raw_response).decode(),
            raw_digest=page.raw_digest,
            raw_length=len(page.raw_response),
            cursor_after=page.envelope.cursor_after,
            cycle_complete=page.envelope.cycle_complete,
        ),
        company=executor.company_id,
    )


@pytest.mark.postgres
def test_actual_resource_lock_wait_expiry_spends_nothing_then_fresh_successor_completes(
    setup: Any,
) -> None:
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    executor, resource, service, calls = setup
    mount = ErpGatewayMount([executor], peer_companies={})
    assignment = mount.issue(company=executor.company_id, resource_id="parties")
    now = executor.clock()
    moments = [now]
    executor.clock = lambda: moments[0]
    connect = executor.state._connect
    opened = threading.Event()
    pids: list[int] = []

    def observed_connect() -> Any:
        connection = connect()
        pids.append(connection.info.backend_pid)
        opened.set()
        return connection

    executor.state._connect = observed_connect
    blocker = connect()
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        blocker.execute(
            "SELECT 1 FROM connector_runtime.ingestion_resources WHERE connector_installation_id=%s AND resource_id=%s FOR UPDATE",
            (executor.installation.connector_installation_id, "parties"),
        )
        future = pool.submit(mount.authorize, assignment, company=executor.company_id)
        assert opened.wait(3)
        blocked = False
        with connect() as observer:
            observer.autocommit = True
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                row = observer.execute(
                    "SELECT wait_event_type FROM pg_stat_activity WHERE pid=%s AND state='active'",
                    (pids[0],),
                ).fetchone()
                if row == ("Lock",):
                    blocked = True
                    break
                time.sleep(0.01)
        assert (
            blocked and not future.done()
        )  # Real PostgreSQL lock wait, not a pre-call fake expiry.
        moments[0] = now + timedelta(seconds=61)
        blocker.commit()
        with pytest.raises(AcquisitionStateConflict, match="expired"):
            future.result(timeout=5)
        executor.state._connect = connect
        assert (
            executor.state.provider_attempt_count(
                executor.installation, mount._lease(assignment), now=now
            )
            == 0
        )
        assert not mount.permits and calls == [] and service.reads == 0
        successor = executor.installation.model_copy(update={"installation_generation": 2})
        successor_resource = resource.model_copy(update={"installation_generation": 2})
        executor.state.register_installation(successor, now=moments[0])
        executor.state.register_resource(successor_resource, now=moments[0])
        executor.installation = successor
        corrected = mount.issue(company=executor.company_id, resource_id="parties")
        mount.authorize(corrected, company=executor.company_id)
        acknowledgement = _actual_page_completion(executor, service, mount, corrected)
        assert acknowledgement.capture_id == corrected.capture_id
        assert executor.state.cursor(successor, successor_resource).cursor_version == 1
        assert service.reads == 1 and calls == ["credential"]
    finally:
        blocker.rollback()
        blocker.close()
        pool.shutdown(wait=True)
        mount.close()


@pytest.mark.postgres
def test_coherent_wrong_opaque_page_choice_feedback_then_original_page_completes(
    setup: Any,
) -> None:
    from datetime import datetime

    executor, resource, service, calls = setup
    mount = ErpGatewayMount([executor], peer_companies={})
    try:
        first = mount.issue(company=executor.company_id, resource_id="parties")
        mount.authorize(first, company=executor.company_id)
        _actual_page_completion(executor, service, mount, first)
        second = mount.issue(company=executor.company_id, resource_id="parties")
        assert second.cursor_version_before == 1
        entry = next(
            e
            for e in executor.corpus.entries
            if e["company_id"] == executor.company_id
            and e["resource_kind"] == "parties"
            and e["sequence"] == 2
        )
        mistaken = second.model_copy(
            update={
                "cursor_before": entry["cursor_before"],
                "capture_id": entry["capture_id"],
                "captured_at": datetime.fromisoformat(entry["captured_at"].replace("Z", "+00:00")),
            }
        )
        # It is a coherent corpus page selection, but not this exact native opaque cursor.
        assert mount._executor(mistaken, executor.company_id) is executor
        with pytest.raises(AcquisitionStateConflict, match="cursor differs"):
            mount.authorize(mistaken, company=executor.company_id)
        assert (
            executor.state.provider_attempt_count(
                executor.installation, mount._lease(second), now=executor.clock()
            )
            == 0
        )
        assert service.reads == 1 and calls == ["credential"] and not mount.permits
        assert executor.state.cursor(executor.installation, resource).cursor_version == 1
        mount.authorize(second, company=executor.company_id)
        acknowledgement = _actual_page_completion(executor, service, mount, second)
        assert acknowledgement.capture_id == second.capture_id
        assert executor.state.cursor(executor.installation, resource).cursor_version == 2
        assert service.reads == 2 and calls == ["credential", "credential"]
    finally:
        mount.close()
