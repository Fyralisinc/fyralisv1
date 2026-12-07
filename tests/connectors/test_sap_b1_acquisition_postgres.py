"""Native SAP budget/correction/custody proofs; independent bytes, no provider calls.

Execution belongs to the master's scoped PostgreSQL harness. Fake protocol contacts
are counted separately from the durable native logical read slot.
"""

from __future__ import annotations

import hashlib
import json
import os
import ssl
import subprocess
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
)
from fyralis.connectors.runtime.custody import RawCustodyError
from fyralis.connectors.sap_b1 import acquisition
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1, sap_b1_authority_digest
from fyralis.connectors.sap_b1.service_layer import decode_page
from fyralis.connectors.sap_b1.types import (
    SapB1BoundsV1,
    SapB1ConfigV1,
    SapB1CredentialsV1,
    SapB1Failure,
    SapB1PageV1,
)
from fyralis.foundation import SourceInstanceId, TenantId
from tests.support.sap_b1_simulator import FIXTURE_ROOT

pytestmark = pytest.mark.postgres
NOW = datetime(2026, 11, 26, 8, tzinfo=UTC)


@dataclass
class Native:
    connect: Callable[[], Any]
    config: SapB1ConfigV1
    installation: AcquisitionInstallationV1
    resource: AcquisitionResourceV1
    state: PostgresAcquisitionState
    objects: InMemoryRawObjectStore = field(default_factory=InMemoryRawObjectStore)
    broker: InMemoryRawBroker = field(default_factory=InMemoryRawBroker)
    calls: list[str] = field(default_factory=list)
    raw: bytes = (FIXTURE_ROOT / "fixture_alpha-items-v1-page0.json").read_bytes()
    fault: str | None = None

    def executor(self) -> SapB1CloudExecutorV1:
        def credential(reference: str) -> SapB1CredentialsV1:
            assert reference == self.config.credential_ref
            self.calls.append("credential")
            return SapB1CredentialsV1(self.config.company_db, "fixture_reader", "fabricated-only")

        return SapB1CloudExecutorV1(
            state=PostgresAcquisitionState(self.connect),
            installation=self.installation,
            config=self.config,
            resolve_credential=credential,
            objects=self.objects,
            reader=self.objects,
            broker=self.broker,
            clock=lambda: NOW,
        )

    def advance_generation(self) -> None:
        self.installation = self.installation.model_copy(
            update={"installation_generation": self.installation.installation_generation + 1}
        )
        self.resource = self.resource.model_copy(
            update={"installation_generation": self.installation.installation_generation}
        )
        self.state.register_installation(self.installation, now=NOW)
        self.state.register_resource(self.resource, now=NOW)

    def cursor_version(self) -> int:
        return self.state.cursor(self.installation, self.resource).cursor_version

    def slot(self) -> int:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT provider_attempts_for_cursor FROM connector_runtime.ingestion_resources WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s AND installation_generation=%s AND resource_id=%s AND lane=%s",
                (
                    self.installation.tenant_id,
                    self.installation.source_instance_id,
                    self.installation.connector_installation_id,
                    self.installation.installation_generation,
                    self.resource.resource_id,
                    self.resource.lane.value,
                ),
            ).fetchone()
        assert row is not None
        return int(row[0])


@pytest.fixture
def native(connection_factory: Callable[[], Any], monkeypatch: pytest.MonkeyPatch) -> Native:
    config = SapB1ConfigV1(
        service_root="https://simulator.invalid/proxy/b1s/v1",
        company_db="FIXTURE_ALPHA",
        resource="Items",
    )
    installation = AcquisitionInstallationV1(
        tenant_id=TenantId("sap-native"),
        source_instance_id=SourceInstanceId("sap-native-opaque-source"),
        connector_installation_id="sap-" + uuid.uuid4().hex,
        installation_generation=1,
        source_type="sap_b1",
        authority_digest=sap_b1_authority_digest(config),
        credential_reference=config.credential_ref,
        enabled=True,
    )
    resource = AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=1,
        resource_id="Items:live",
        lane=AcquisitionLaneV1.LIVE,
    )
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=NOW)
    state.register_resource(resource, now=NOW)
    harness = Native(connection_factory, config, installation, resource, state)

    def read(
        config: SapB1ConfigV1,
        cursor: str,
        resolve: Callable[[str], SapB1CredentialsV1],
        context: ssl.SSLContext,
        bounds: SapB1BoundsV1,
        *,
        check_authority: Callable[[], None] = lambda: None,
    ) -> SapB1PageV1:
        assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
        check_authority()
        resolve(config.credential_ref)
        check_authority()
        harness.calls.append("provider")
        if harness.fault:
            raise SapB1Failure(harness.fault)
        return decode_page(
            config,
            harness.raw,
            bounds,
            physical_contacts=3,
            login_contacts=1,
            read_contacts=1,
            logout_contacts=1,
        )

    monkeypatch.setattr(acquisition, "read_page", read)
    return harness


@pytest.mark.parametrize("denial", ["stale", "disabled", "paused", "resource_disabled"])
def test_denied_native_state_precedes_secret_and_provider(native: Native, denial: str) -> None:
    original = native.executor()
    if denial == "stale":
        native.advance_generation()
    elif denial == "disabled":
        native.state.register_installation(
            native.installation.model_copy(update={"enabled": False}), now=NOW
        )
    elif denial == "paused":
        native.state.set_paused(
            native.installation,
            paused=True,
            operator_id="test-operator",
            reason="explicit pause",
            now=NOW,
        )
    else:
        with native.connect() as connection:
            connection.execute(
                "UPDATE connector_runtime.ingestion_resources SET enabled=false WHERE connector_installation_id=%s",
                (native.installation.connector_installation_id,),
            )
    with pytest.raises(AcquisitionStateConflict):
        original.process_one(resource_id="Items:live")
    assert (
        native.calls == [] and native.objects.write_count == 0 and native.broker.publish_count == 0
    )


@pytest.mark.parametrize("failure", ["session_expired", "authorization_denied", "response_lost"])
def test_one_durable_slot_survives_restart_action_feedback_and_successor_correction(
    native: Native, failure: str
) -> None:
    executor = native.executor()
    if failure == "response_lost":

        def stop(stage: str) -> None:
            if stage == "response":
                raise RuntimeError("injected loss before preparation")

        executor.after_stage = stop
        expected: type[Exception] = RuntimeError
    else:
        native.fault = failure
        expected = SapB1Failure
    with pytest.raises(expected):
        executor.process_one(resource_id="Items:live")
    assert (
        native.calls == ["credential", "provider"]
        and native.slot() == 1
        and native.cursor_version() == 0
    )
    native.fault = None
    with pytest.raises(
        AcquisitionStateConflict,
        match="correct configuration/credentials and approve successor generation",
    ):
        native.executor().process_one(resource_id="Items:live")
    assert native.calls == ["credential", "provider"]
    with pytest.raises(AcquisitionStateConflict):
        native.state.reset_erp_provider_attempt_budget(
            native.installation,
            native.resource,
            operator_id="test-operator",
            reason="not authorized for SAP",
            now=NOW,
        )
    native.advance_generation()  # Explicit operator-approved correction; no budget reset privilege.
    result = native.executor().process_one(resource_id="Items:live")
    assert result is not None and result.cursor.cursor_version == 1
    assert result.receipt.object_receipt.content_digest == hashlib.sha256(native.raw).hexdigest()
    assert native.calls == ["credential", "provider", "credential", "provider"]
    assert native.slot() == 0 and native.objects.write_count == native.broker.publish_count == 1


def test_object_first_failure_recovers_from_immutable_bytes_without_new_contacts(
    native: Native,
) -> None:
    native.broker.fail_publishes = True
    with pytest.raises(RawCustodyError):
        native.executor().process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.slot() == 1
    assert native.objects.write_count == 1 and native.broker.publish_count == 0
    native.broker.fail_publishes = False
    result = native.executor().process_one(resource_id="Items:live")
    assert result is not None and result.cursor.cursor_version == 1
    command = native.state.capture_command(native.installation, result.attempt.capture_id)
    from fyralis.connectors.runtime.types import raw_object_key_v3

    assert isinstance(command, RawCaptureCommandV3)
    assert native.objects.read(raw_object_key_v3(command)) == native.raw
    assert native.calls == ["credential", "provider"]
    assert native.objects.write_count == native.broker.publish_count == 1 and native.slot() == 0


def test_changed_bytes_conflict_preserves_cursor_then_original_object_recovers(
    native: Native,
) -> None:
    native.broker.fail_publishes = True
    with pytest.raises(RawCustodyError):
        native.executor().process_one(resource_id="Items:live")
    native.broker.fail_publishes = False

    class ChangedReader:
        def read(self, key: str) -> bytes:
            original = native.objects.read(key)
            return original.replace(b'"UpdateDate":"2026-11-26"', b'"UpdateDate":"2026-11-27"')

    changed = replace(native.executor(), reader=ChangedReader())
    with pytest.raises(AcquisitionStateConflict, match="different content"):
        changed.process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.slot() == 1 and native.broker.publish_count == 0
    result = native.executor().process_one(resource_id="Items:live")
    assert result is not None and result.cursor.cursor_version == 1
    assert native.calls == ["credential", "provider"] and native.objects.write_count == 1


def test_completed_live_cursor_idles_without_provider_and_refresh_admission_is_cursor_last(
    native: Native,
) -> None:
    native.raw = (FIXTURE_ROOT / "fixture_alpha-items-v1-page3.json").read_bytes()
    first = native.executor().process_one(resource_id="Items:live")
    assert first is not None and first.cursor.cycle_complete
    original = native.state.cursor(native.installation, native.resource)
    assert native.executor().process_one(resource_id="Items:live") is None
    assert native.calls == ["credential", "provider"]

    def stop(stage: str) -> None:
        if stage == "response":
            raise RuntimeError("new response not prepared")

    refresh = replace(native.executor(), after_stage=stop)
    with pytest.raises(RuntimeError, match="not prepared"):
        refresh.process_one(resource_id="Items:live", start_new_cycle=True)
    assert native.state.cursor(native.installation, native.resource) == original
    assert native.slot() == 1 and native.calls == [
        "credential",
        "provider",
        "credential",
        "provider",
    ]
    with pytest.raises(AcquisitionStateConflict, match="slot exhausted"):
        native.executor().process_one(resource_id="Items:live", start_new_cycle=True)
    assert native.state.cursor(native.installation, native.resource) == original


def test_completed_backfill_cannot_refresh_or_contact_provider(native: Native) -> None:
    native.resource = native.resource.model_copy(
        update={
            "resource_id": "Items:backfill",
            "lane": AcquisitionLaneV1.BACKFILL,
            "range_start": NOW - timedelta(days=1),
            "range_end": NOW,
        }
    )
    native.state.register_resource(native.resource, now=NOW)
    native.raw = (FIXTURE_ROOT / "fixture_alpha-items-v1-page3.json").read_bytes()
    result = native.executor().process_one(resource_id="Items:backfill")
    assert result is not None and result.cursor.cycle_complete
    before = native.state.cursor(native.installation, native.resource)
    assert native.executor().process_one(resource_id="Items:backfill") is None
    with pytest.raises(AcquisitionStateConflict, match="cursor changed"):
        native.executor().process_one(resource_id="Items:backfill", start_new_cycle=True)
    assert native.calls == ["credential", "provider"] and native.slot() == 0
    assert native.state.cursor(native.installation, native.resource) == before


def test_live_scans_have_independent_page_bounds_beyond_64_lifetime_pages(native: Native) -> None:
    """A fresh executor/state must not confuse durable lifetime version with scan size."""
    native.raw = (FIXTURE_ROOT / "fixture_alpha-items-v1-page3.json").read_bytes()
    captures: set[str] = set()
    for index in range(66):
        result = native.executor().process_one(resource_id="Items:live", start_new_cycle=index > 0)
        assert result is not None and result.cursor.cycle_complete
        captures.add(result.attempt.capture_id)
        assert native.state.cycle_page_count(native.installation, native.resource) == 0
    assert native.cursor_version() == 66 and len(captures) == 66
    assert native.objects.write_count == native.broker.publish_count == 66
    assert native.slot() == 0 and native.calls.count("provider") == 66


def test_scan_page_65_is_denied_after_native_restart_and_fresh_process(
    native: Native, postgres_database_url: str
) -> None:
    """The durable per-scan counter denies contact65 without resetting the slot."""
    native.raw = (FIXTURE_ROOT / "fixture_alpha-items-v1-page3.json").read_bytes()
    first = native.executor().process_one(resource_id="Items:live")
    assert first is not None and first.cursor.cycle_complete
    native.raw = (FIXTURE_ROOT / "fixture_alpha-items-v1-page0.json").read_bytes()
    for index in range(64):
        result = native.executor().process_one(resource_id="Items:live", start_new_cycle=index == 0)
        assert result is not None and not result.cursor.cycle_complete
    assert native.state.cycle_page_count(native.installation, native.resource) == 64
    with pytest.raises(AcquisitionStateConflict, match="snapshot page limit64"):
        native.executor().process_one(resource_id="Items:live")
    payload = json.dumps(
        {
            "installation": native.installation.model_dump(mode="json"),
            "config": native.config.model_dump(mode="json"),
            "now": NOW.isoformat(),
            "dsn": postgres_database_url,
        }
    )
    program = """
import json, sys
from datetime import datetime
import psycopg
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1, AcquisitionStateConflict, InMemoryRawBroker,
    InMemoryRawObjectStore, PostgresAcquisitionState,
)
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1
from fyralis.connectors.sap_b1.types import SapB1ConfigV1
data = json.loads(sys.stdin.read())
def forbidden(reference):
    raise AssertionError('page65 reached credentials')
objects = InMemoryRawObjectStore()
executor = SapB1CloudExecutorV1(
    state=PostgresAcquisitionState(lambda: psycopg.connect(data['dsn'])),
    installation=AcquisitionInstallationV1.model_validate(data['installation']),
    config=SapB1ConfigV1.model_validate(data['config']),
    resolve_credential=forbidden, objects=objects, reader=objects,
    broker=InMemoryRawBroker(), clock=lambda: datetime.fromisoformat(data['now']),
)
try:
    executor.process_one(resource_id='Items:live')
except AcquisitionStateConflict as error:
    assert 'snapshot page limit64' in str(error)
else:
    raise AssertionError('page65 admitted')
print('durable scan limit preserved')
"""
    child = subprocess.run(
        [sys.executable, "-c", program],
        input=payload,
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
        env={**os.environ, "PYTHONPATH": "src:."},
    )
    assert child.stdout.strip() == "durable scan limit preserved"
    assert native.cursor_version() == 65 and native.slot() == 0
    assert native.calls.count("provider") == 65
    assert native.objects.write_count == native.broker.publish_count == 65


def test_cleanup_condition_survives_object_replay_commits_then_pauses_until_explicit_correction(
    native: Native, monkeypatch: pytest.MonkeyPatch
) -> None:
    original: Callable[..., SapB1PageV1] = acquisition.__dict__["read_page"]

    def cleanup_page(
        config: SapB1ConfigV1,
        cursor: str,
        resolve: Callable[[str], SapB1CredentialsV1],
        context: ssl.SSLContext,
        bounds: SapB1BoundsV1,
        *,
        check_authority: Callable[[], None] = lambda: None,
    ) -> SapB1PageV1:
        return replace(
            original(config, cursor, resolve, context, bounds, check_authority=check_authority),
            session_cleanup_required=True,
        )

    monkeypatch.setattr(acquisition, "read_page", cleanup_page)
    native.broker.fail_publishes = True
    with pytest.raises(RawCustodyError):
        native.executor().process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.objects.write_count == 1
    assert native.calls == ["credential", "provider"] and native.slot() == 1
    # Cold object decode has no session flag: only the native prepared condition can preserve it.
    assert not decode_page(native.config, native.raw).session_cleanup_required
    monkeypatch.setattr(acquisition, "read_page", original)
    native.broker.fail_publishes = False
    result = native.executor().process_one(resource_id="Items:live")
    assert result is not None and result.cursor.cursor_version == 1
    assert result.attempt.provider_condition == "sap_session_cleanup_required"
    assert native.calls == ["credential", "provider"]
    with native.connect() as connection:
        assert connection.execute(
            "SELECT paused FROM connector_runtime.ingestion_installations WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone() == (True,)
    with pytest.raises(AcquisitionStateConflict):
        native.executor().process_one(resource_id="Items:live")
    assert native.calls == ["credential", "provider"]
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="test-operator",
        reason="external SAP session cleanup completed",
        now=NOW,
    )
    native.raw = (FIXTURE_ROOT / "fixture_alpha-items-v1-page1.json").read_bytes()
    corrected = native.executor().process_one(resource_id="Items:live")
    assert corrected is not None and corrected.cursor.cursor_version == 2
    assert corrected.attempt.provider_condition is None
    assert native.calls == ["credential", "provider", "credential", "provider"]
    assert native.installation.installation_generation == 1
    assert native.objects.write_count == native.broker.publish_count == 2

    # A completed cleanup capture replay cannot clear a later cursor's reserved slot.
    before_duplicate = native.state.cursor(native.installation, native.resource)
    events = native.state.operator_events(native.installation)
    lease = native.state.acquire_next_lease(
        native.installation,
        owner_id="duplicate-proof",
        now=NOW,
        ttl=timedelta(seconds=60),
        resource_id="Items:live",
    )
    try:
        native.state.reserve_sap_b1_provider_attempt(
            native.installation, lease, expected_cursor_version=2, now=NOW
        )
        assert native.slot() == 1
        duplicate = native.state.advance_cursor(
            native.installation, lease, result.attempt.capture_id, now=NOW
        )
        assert duplicate.receipt == result.receipt
        assert duplicate.attempt.capture_id == result.attempt.capture_id
        assert duplicate.cursor == before_duplicate
        assert duplicate.cursor.cursor_version == 2 and native.slot() == 1
        assert native.state.operator_events(native.installation) == events
        assert native.calls == ["credential", "provider", "credential", "provider"]
    finally:
        native.state.release_lease(native.installation, lease, now=NOW)


@pytest.mark.parametrize("expiry", ["after_resolver", "after_login", "after_get"])
def test_actual_protocol_rechecks_native_lease_before_every_contact_then_successor_corrects(
    native: Native, monkeypatch: pytest.MonkeyPatch, expiry: str
) -> None:
    from fyralis.connectors.sap_b1 import service_layer as protocol

    clock = [NOW]
    contacts: list[str] = []
    returned_pages: list[SapB1PageV1] = []
    inject_expiry = True

    def request(
        url: str,
        method: str,
        payload: bytes | None,
        headers: dict[str, str],
        connection: Any,
        bounds: SapB1BoundsV1,
        *,
        logout: bool = False,
    ) -> tuple[bytes, list[tuple[str, str]]]:
        operation = "Logout" if logout else "Login" if url.endswith("/Login") else "GET"
        contacts.append(operation)
        if inject_expiry and (
            (expiry == "after_login" and operation == "Login")
            or (expiry == "after_get" and operation == "GET")
        ):
            clock[0] = NOW + timedelta(seconds=61)
        if operation == "Login":
            return b"{}", [("Set-Cookie", "B1SESSION=opaque")]
        return (b"" if logout else native.raw), []

    monkeypatch.setattr(protocol, "_request", request)

    def read(
        config: SapB1ConfigV1,
        cursor: str,
        resolve: Callable[[str], SapB1CredentialsV1],
        context: ssl.SSLContext,
        bounds: SapB1BoundsV1,
        *,
        check_authority: Callable[[], None],
    ) -> SapB1PageV1:
        page = protocol.read_page(
            config, cursor, resolve, context, bounds, check_authority=check_authority
        )
        returned_pages.append(page)
        return page

    monkeypatch.setattr(acquisition, "read_page", read)
    executor = native.executor()
    original_resolve = executor.resolve_credential

    def resolve(reference: str) -> SapB1CredentialsV1:
        credential = original_resolve(reference)
        if inject_expiry and expiry == "after_resolver":
            clock[0] = NOW + timedelta(seconds=61)
        return credential

    executor = replace(executor, clock=lambda: clock[0], resolve_credential=resolve)
    with pytest.raises(AcquisitionStateConflict):
        executor.process_one(resource_id="Items:live")
    expected = {"after_resolver": [], "after_login": ["Login"], "after_get": ["Login", "GET"]}[
        expiry
    ]
    assert contacts == expected and native.calls == ["credential"]
    assert native.cursor_version() == 0 and native.slot() == 1
    assert native.objects.write_count == native.broker.publish_count == 0
    if expiry == "after_get":
        assert len(returned_pages) == 1
        assert returned_pages[0].raw_response == native.raw
        assert returned_pages[0].session_cleanup_required
        assert returned_pages[0].physical_contacts == 2 and returned_pages[0].logout_contacts == 0
    else:
        assert not returned_pages
    # No expiry bypass or reused failed slot: explicit approved successor gets fresh budget.
    clock[0] = NOW
    inject_expiry = False
    native.advance_generation()
    corrected = replace(native.executor(), clock=lambda: clock[0]).process_one(
        resource_id="Items:live"
    )
    assert corrected is not None and corrected.cursor.cursor_version == 1
    assert native.calls == ["credential", "credential"]
    assert contacts == [*expected, "Login", "GET", "Logout"]
    assert native.objects.write_count == native.broker.publish_count == 1
    assert native.slot() == 0 and not returned_pages[-1].session_cleanup_required


@pytest.mark.parametrize("reader_failure", [KeyError, RuntimeError])
@pytest.mark.parametrize("cleanup_required", [False, True])
def test_receipt_persisted_recovery_skips_unavailable_raw_reader(
    native: Native,
    monkeypatch: pytest.MonkeyPatch,
    reader_failure: type[Exception],
    cleanup_required: bool,
) -> None:
    original: Callable[..., SapB1PageV1] = acquisition.__dict__["read_page"]

    def page(*args: Any, **kwargs: Any) -> SapB1PageV1:
        return replace(original(*args, **kwargs), session_cleanup_required=cleanup_required)

    monkeypatch.setattr(acquisition, "read_page", page)

    def stop(stage: str) -> None:
        if stage == "receipt_persisted":
            raise RuntimeError("injected loss before cursor CAS")

    with pytest.raises(RuntimeError, match="before cursor CAS"):
        replace(native.executor(), after_stage=stop).process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.slot() == 1
    with native.connect() as connection:
        capture_id = connection.execute(
            "SELECT capture_id FROM connector_runtime.raw_capture_attempts "
            "WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone()[0]
    recorded = native.state.capture_attempt(native.installation, capture_id)
    assert recorded.receipt is not None and recorded.status != "complete"
    reads: list[str] = []

    class UnavailableReader:
        def read(self, key: str) -> bytes:
            reads.append(key)
            raise reader_failure("original raw storage unavailable")

    recovered = replace(native.executor(), reader=UnavailableReader()).process_one(
        resource_id="Items:live"
    )
    assert recovered is not None and recovered.cursor.cursor_version == 1
    assert recovered.attempt.capture_id == capture_id and recovered.receipt == recorded.receipt
    assert recovered.attempt.provider_condition == recorded.provider_condition
    assert native.calls == ["credential", "provider"] and reads == []
    assert native.objects.write_count == native.broker.publish_count == 1 and native.slot() == 0
    with native.connect() as connection:
        assert connection.execute(
            "SELECT paused FROM connector_runtime.ingestion_installations "
            "WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone() == (cleanup_required,)
    if cleanup_required:
        with pytest.raises(AcquisitionStateConflict):
            native.executor().process_one(resource_id="Items:live")
        native.state.set_paused(
            native.installation,
            paused=False,
            operator_id="test-operator",
            reason="external SAP session cleanup completed",
            now=NOW,
        )
        native.raw = (FIXTURE_ROOT / "fixture_alpha-items-v1-page1.json").read_bytes()
        monkeypatch.setattr(acquisition, "read_page", original)
        corrected = native.executor().process_one(resource_id="Items:live")
        assert corrected is not None and corrected.cursor.cursor_version == 2
        assert native.calls == ["credential", "provider", "credential", "provider"]


@pytest.mark.parametrize("revocation", ["generation", "resource", "lease"])
def test_receipt_recovery_rechecks_current_fences_then_authorized_restore_succeeds(
    native: Native,
    revocation: str,
) -> None:
    def stop(stage: str) -> None:
        if stage == "receipt_persisted":
            raise RuntimeError("injected receipt crash")

    with pytest.raises(RuntimeError, match="receipt crash"):
        replace(native.executor(), after_stage=stop).process_one(resource_id="Items:live")
    executor = native.executor()
    original = executor.state.capture_attempt

    def withdraw(*args: Any, **kwargs: Any) -> Any:
        attempt = original(*args, **kwargs)
        if revocation == "generation":
            native.advance_generation()
        else:
            with native.connect() as connection:
                assignment = "enabled=false" if revocation == "resource" else "lease_expires_at=%s"
                values = () if revocation == "resource" else (NOW - timedelta(seconds=1),)
                connection.execute(
                    "UPDATE connector_runtime.ingestion_resources SET "
                    + assignment
                    + " WHERE connector_installation_id=%s",
                    (*values, native.installation.connector_installation_id),
                )
        return attempt

    executor.state.capture_attempt = withdraw  # type: ignore[method-assign]

    class NoRead:
        def read(self, key: str) -> bytes:
            raise AssertionError("receipt recovery must not fetch raw objects")

    executor.reader = NoRead()
    with pytest.raises(AcquisitionStateConflict):
        executor.process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.calls == ["credential", "provider"]
    assert native.objects.write_count == native.broker.publish_count == 1
    if revocation == "resource":
        # Fixture-only explicit restoration; register_resource forbids changing flags in place.
        with native.connect() as connection:
            connection.execute(
                "UPDATE connector_runtime.ingestion_resources SET enabled=true "
                "WHERE connector_installation_id=%s",
                (native.installation.connector_installation_id,),
            )
    recovered = replace(
        native.executor(), reader=NoRead(), clock=lambda: NOW + timedelta(seconds=61)
    ).process_one(resource_id="Items:live")
    assert recovered is not None and recovered.cursor.cursor_version == 1
    contacts = ["credential", "provider"] * (2 if revocation == "generation" else 1)
    assert native.calls == contacts and native.slot() == 0


def alternate_executor(native: Native, method: str, *, page_reader=None):
    from fyralis.connectors.sap_b1.alternate_types import (
        METHOD_CONFIG_ADAPTER,
        sap_b1_alternate_authority_digest,
    )
    from fyralis.connectors.sap_b1.extraction import encode_extraction
    from fyralis.connectors.sap_b1.types import FINAL_CURSOR
    from tests.connectors.test_sap_b1_alternate_contracts import profile, record

    config = METHOD_CONFIG_ADAPTER.validate_python(profile(method))
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": sap_b1_alternate_authority_digest(config),
            "credential_reference": config.credential_ref,
        }
    )
    native.advance_generation()
    page = encode_extraction(config, (record(),), "", FINAL_CURSOR, True)

    def read(before, check):
        check()
        native.calls.append("alternate")
        assert before == ""
        return page

    return replace(
        native.executor(), config=config, alternate_page_reader=page_reader or read
    ), page


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize("denial", ["digest", "credential", "resource", "generation", "paused"])
def test_alt02_exact_binding_denies_before_reader_then_corrected_native_capture(
    native: Native, method: str, denial: str
):
    executor, page = alternate_executor(native, method)
    denied = replace(executor)
    if denial == "digest":
        denied.installation = executor.installation.model_copy(
            update={"authority_digest": "f" * 64}
        )
    elif denial == "credential":
        denied.installation = executor.installation.model_copy(
            update={"credential_reference": "secret://foreign"}
        )
    elif denial == "generation":
        denied.installation = executor.installation.model_copy(
            update={"installation_generation": 1}
        )
    elif denial == "paused":
        native.state.set_paused(
            native.installation, paused=True, operator_id="fixture", reason="withheld", now=NOW
        )
    with pytest.raises(AcquisitionStateConflict):
        denied.process_one(resource_id="Orders" if denial == "resource" else "Items:live")
    assert native.calls == [] and native.cursor_version() == 0 and native.slot() == 0
    assert native.objects.write_count == native.broker.publish_count == 0
    if denial == "paused":
        native.state.set_paused(
            native.installation,
            paused=False,
            operator_id="fixture",
            reason="approved correction",
            now=NOW,
        )
    captured = executor.process_one(resource_id="Items:live")
    assert captured.cursor.cursor_version == 1 and captured.cursor.cycle_complete
    assert native.objects.read(captured.receipt.object_receipt.object_key) == page.raw_response
    assert captured.receipt.ingress_kind == "sap_b1_" + method + "_poll"
    assert native.calls == ["alternate"] and native.slot() == 0


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize("fault", ["foreign_config", "foreign_before", "forged_metadata"])
def test_alt02_exact_bytes_own_native_progress_not_callback_metadata(
    native: Native, method: str, fault: str
):
    from fyralis.connectors.sap_b1.extraction import encode_extraction, encode_key_cursor
    from fyralis.connectors.sap_b1.types import FINAL_CURSOR
    from tests.connectors.test_sap_b1_alternate_contracts import record

    executor, page = alternate_executor(native, method)
    if fault == "foreign_config":
        foreign = executor.config.model_copy(update={"stable_extract_id": "foreign:extract"})
        returned = encode_extraction(foreign, (record(),), "", FINAL_CURSOR, True)
    elif fault == "foreign_before":
        before = encode_key_cursor(executor.config, "I-000")
        returned = encode_extraction(executor.config, (record(),), before, FINAL_CURSOR, True)
    else:
        returned = replace(
            page, raw_digest="0" * 64, cursor_after="forged", cycle_complete=False, records=()
        )
    executor.alternate_page_reader = lambda before, check: returned
    if fault == "forged_metadata":
        captured = executor.process_one(resource_id="Items:live")
        assert captured.cursor.cycle_complete and captured.attempt.page_digest == page.raw_digest
    else:
        with pytest.raises(SapB1Failure, match="invalid_extraction"):
            executor.process_one(resource_id="Items:live")
        assert native.cursor_version() == 0 and native.slot() == 1
        assert native.objects.write_count == native.broker.publish_count == 0
        executor.alternate_page_reader = lambda before, check: page
        with pytest.raises(AcquisitionStateConflict, match="slot exhausted"):
            executor.process_one(resource_id="Items:live")
        # Explicit approved successor retains the old exhausted slot, never resets it.
        native.advance_generation()
        corrected = replace(executor, installation=native.installation).process_one(
            resource_id="Items:live"
        )
        assert corrected.cursor.cycle_complete and native.cursor_version() == 1


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alt02_handoff_fences_withdrawal_and_receipt_first_recovery(native: Native, method: str):
    executor, page = alternate_executor(native, method)

    def stop(stage):
        if stage == "receipt_persisted":
            raise RuntimeError("alternate receipt crash")

    with pytest.raises(RuntimeError, match="receipt crash"):
        replace(executor, after_stage=stop).process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.slot() == 1

    class NoRead:
        def read(self, key):
            raise AssertionError("receipt handoff cannot read source or objects")

    def no_source(before, check):
        raise AssertionError("receipt handoff cannot refetch source")

    native.state.set_paused(
        native.installation, paused=True, operator_id="fixture", reason="withdrawn", now=NOW
    )
    recovered = replace(executor, alternate_page_reader=no_source, reader=NoRead())
    with pytest.raises(AcquisitionStateConflict):
        recovered.process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.slot() == 1
    native.state.set_paused(
        native.installation, paused=False, operator_id="fixture", reason="approved restore", now=NOW
    )
    result = recovered.process_one(resource_id="Items:live")
    assert result.cursor.cycle_complete and result.attempt.page_digest == page.raw_digest
    assert native.calls == ["alternate"]
    assert native.objects.write_count == native.broker.publish_count == 1 and native.slot() == 0


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alt03_native_registration_rejects_unknown_then_exact_bytes_reach_canonical(
    native: Native, method: str
):
    from fyralis.app.sap_b1_ingestion_capability import sap_b1_evidence_registration_v1
    from fyralis.connectors.runtime import RawDeliveryV1, deserialize_raw_capture_message
    from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
    from fyralis.evidence import EvidenceLedger
    from fyralis.ingestion import deserialize_normalized_envelope, serialize_normalized_envelope_v1
    from fyralis.ingestion.outcomes import NormalizedDeliveryV1
    from fyralis.ingestion.sap_b1 import TrustedSapB1AlternateAuthorityV1
    from tests.connectors.test_sap_b1_normalization import authority_and_descriptor

    executor, page = alternate_executor(native, method)
    capture = executor.process_one(resource_id="Items:live")
    raw_delivery = RawDeliveryV1(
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
        deserialize_raw_capture_message(raw_delivery.message), page.raw_response, raw_delivery
    )
    envelope = deserialize_normalized_envelope(outputs[0].payload)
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
    assert isinstance(authority, TrustedSapB1AlternateAuthorityV1)
    assert authority.authority_digest == native.installation.authority_digest
    for offset, version_field, wrong, reason in [
        (2, "normalizer_version", "unknown-v99", "normalizer_version_mismatch"),
        (
            3,
            "parser_version",
            "sap-b1-page-v1",
            "adapter_rejected:native_signal_semantics_mismatch",
        ),
        (
            4,
            "connector_version",
            "sap-b1-capture-v1",
            "adapter_rejected:native_signal_semantics_mismatch",
        ),
    ]:
        forged = envelope.model_copy(
            update={
                "root": envelope.root.model_copy(
                    update={
                        "producer_versions": envelope.producer_versions.model_copy(
                            update={version_field: wrong}
                        )
                    }
                )
            }
        )
        outcome = registration.coordinator(
            NormalizedDeliveryV1(
                cluster_id="alternate-fixture",
                stream_name="fyralis.v1.normalized.sap_b1",
                partition=0,
                offset=offset,
                envelope_bytes=serialize_normalized_envelope_v1(forged),
            ),
            authority,
            descriptor,
        )
        assert outcome.outcome == "QUARANTINED" and outcome.reason == reason
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
    registration.authority_observer(envelope, authority)
    exact = NormalizedDeliveryV1(
        cluster_id="alternate-fixture",
        stream_name="fyralis.v1.normalized.sap_b1",
        partition=0,
        offset=5,
        envelope_bytes=outputs[0].payload,
    )
    outcome = registration.coordinator(exact, authority, descriptor)
    assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    repeated = registration.coordinator(exact, authority, descriptor)
    assert repeated == outcome
    from fyralis.app.sap_b1_runtime import build_sap_b1_evidence_worker_v1
    from tests.app.test_evidence_coordinator_worker import FakeConsumer

    consumer = FakeConsumer(
        [
            RawDeliveryV1(
                stream_name=exact.stream_name, partition=0, offset=6, message=outputs[0].payload
            )
        ]
    )
    worker = build_sap_b1_evidence_worker_v1(
        connect=native.connect,
        authority_connect=native.connect,
        installations=(native.installation,),
        consumer=consumer,
        cluster_id="alternate-fixture",
        clock=lambda: NOW,
        bindings=bindings,
    )
    assert worker.process_one().outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert len(consumer.commits) == 1
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        receipt = connection.execute(
            "SELECT raw_lineage,validated_authority FROM ingestion.normalized_delivery_receipts WHERE evidence_id=%s ORDER BY offset_id LIMIT 1",
            (str(outcome.evidence_id),),
        ).fetchone()
    assert receipt[0]["raw_content_digest"] == capture.attempt.page_digest
    assert receipt[1]["authority_digest"] == native.installation.authority_digest


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alt02_receipt_handoff_rejects_stored_other_method_before_any_reads(
    native: Native, method: str, monkeypatch
):
    executor, _ = alternate_executor(native, method)
    complete = acquisition.complete_erp_capture_v1

    def wrong_method(**kwargs):
        kwargs["command"] = kwargs["command"].model_copy(update={"ingress_kind": "sap_b1_poll"})
        return complete(**kwargs)

    def stop(stage):
        if stage == "receipt_persisted":
            raise RuntimeError("retained foreign method receipt")

    monkeypatch.setattr(acquisition, "complete_erp_capture_v1", wrong_method)
    with pytest.raises(RuntimeError, match="foreign method receipt"):
        replace(executor, after_stage=stop).process_one(resource_id="Items:live")
    monkeypatch.setattr(acquisition, "complete_erp_capture_v1", complete)
    with pytest.raises(AcquisitionStateConflict, match="prepared command binding differs"):
        executor.process_one(resource_id="Items:live")
    assert native.calls == ["alternate"] and native.cursor_version() == 0 and native.slot() == 1
    assert native.objects.write_count == native.broker.publish_count == 1
    native.advance_generation()
    corrected = replace(executor, installation=native.installation).process_one(
        resource_id="Items:live"
    )
    assert corrected.cursor.cycle_complete and native.calls == ["alternate", "alternate"]


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize(
    "accounting",
    [
        {"physical_contacts": True},
        {"physical_contacts": 99},
        {"physical_contacts": 1},
        {"logout_contacts": -1},
    ],
)
def test_alt02_invalid_physical_accounting_never_reaches_custody(
    native: Native, method: str, accounting
):
    executor, page = alternate_executor(native, method)
    executor.alternate_page_reader = lambda before, check: replace(page, **accounting)
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        executor.process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.slot() == 1
    assert native.objects.write_count == native.broker.publish_count == 0
    exhausted_generation = native.installation.installation_generation
    native.advance_generation()
    corrected_page = replace(
        page, physical_contacts=5, login_contacts=1, read_contacts=3, logout_contacts=1
    )
    corrected = replace(
        executor,
        installation=native.installation,
        alternate_page_reader=lambda before, check: corrected_page,
    ).process_one(resource_id="Items:live")
    assert corrected.cursor.cycle_complete and native.cursor_version() == 1
    assert corrected.attempt.page_digest == page.raw_digest and native.slot() == 0
    assert native.objects.write_count == native.broker.publish_count == 1
    with native.connect() as connection:
        retained_slot = connection.execute(
            "SELECT provider_attempts_for_cursor FROM connector_runtime.ingestion_resources "
            "WHERE connector_installation_id=%s AND installation_generation=%s",
            (native.installation.connector_installation_id, exhausted_generation),
        ).fetchone()
    assert retained_slot == (1,)
