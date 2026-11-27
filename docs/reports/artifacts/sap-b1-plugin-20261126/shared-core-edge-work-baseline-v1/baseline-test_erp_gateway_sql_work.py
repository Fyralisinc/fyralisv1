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
        assert row["connections"] == 3
        assert row["statements"] == {
            "SELECT:ingestion_installations": 5,
            "SELECT:ingestion_resources": 3,
            "UPDATE:ingestion_resources": 1,
        }
        assert assignment.identity_digest() in mount.permits
        assert calls == [] and service.reads == 0 and executor.objects.write_count == 0
    finally:
        mount.close()
