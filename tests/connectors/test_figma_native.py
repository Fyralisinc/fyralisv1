from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from email.message import Message
from types import SimpleNamespace
from typing import TypedDict, cast
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.figma.native import (
    FigmaAuthorityV1,
    FigmaClientV1,
    FigmaError,
    FigmaReadV1,
    FigmaRetryLater,
    activate_figma_v1,
    capture_and_advance_figma_page_v1,
    capture_command,
    custody_figma_webhook_v1,
    decode_page,
    normalize_figma_page_v1,
    read_figma_canary_v1,
    reconcile_figma_roots_v1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.connectors.runtime.custody import RawCustodyError, capture_raw_page_v3

NOW = datetime(2026, 11, 6, tzinfo=UTC)
FILE = b"""{ "name": "Design", "version": "7", "lastModified": "2026-11-06T00:00:00Z",
"editorType": "figma", "document": {"id":"0:0", "type":"DOCUMENT", "children":[
{"id":"0:1","type":"CANVAS","children":[{"id":"1:2","type":"TEXT",
"characters":"hello"}]}]}, "components":{},"styles":{},"schemaVersion":0}"""
PROJECT = b"""{"name":"Selected folder","files":[
{"key":"Discovered","name":"Child","last_modified":"2026-11-06T00:00:00Z"},
{"key":"Discovered","name":"Child","last_modified":"2026-11-06T00:00:00Z"}]}"""


class CustodyKwargs(TypedDict):
    captured_at: datetime
    objects: InMemoryRawObjectStore
    broker: InMemoryRawBroker


class CaptureKwargs(CustodyKwargs):
    now: datetime
    next_eligible_at: datetime


def authority(*, enabled: bool = False, **changes: object) -> FigmaAuthorityV1:
    return FigmaAuthorityV1.model_validate(
        {
            "tenant_id": "tenant-synthetic",
            "source_instance_id": "figma:synthetic",
            "connector_installation_id": "figma-installation",
            "installation_generation": 1,
            "organization_id": "organization-synthetic",
            "organization_attestation_reference": "attestation://admin-own-organization",
            "credential_reference": "secret://figma/synthetic",
            "file_keys": ("Selected",),
            "selected_scopes": ("file_content:read",),
            "required_compartments": frozenset({"design"}),
            "enabled": enabled,
            **changes,
        }
    )


def read(*, kind: str = "file", resource_id: str = "Selected", cycle: str = "a") -> FigmaReadV1:
    return FigmaReadV1.model_validate(
        {
            "kind": kind,
            "resource_id": resource_id,
            "cycle_id": cycle * 32,
        }
    )


def response(raw: bytes) -> Mock:
    result = Mock()
    result.__enter__ = Mock(return_value=SimpleNamespace(status=200, read=Mock(return_value=raw)))
    result.__exit__ = Mock(return_value=False)
    return result


def client(auth: FigmaAuthorityV1, raw: bytes = FILE) -> FigmaClientV1:
    result = FigmaClientV1(auth, lambda _: SecretStr("synthetic-token"))
    result._opener = Mock()
    result._opener.open.return_value = response(raw)
    return result


def test_disabled_authority_scopes_and_opaque_credential() -> None:
    loader = Mock()
    with pytest.raises(FigmaError, match="disabled"):
        FigmaClientV1(authority(), loader)
    loader.assert_not_called()
    for changes in (
        {"file_keys": (), "project_ids": ()},
        {"selected_scopes": ("files:read",)},
        {"selected_scopes": ("file_content:read", "folders:read")},
        {"file_keys": ("../escape",)},
        {"credential_reference": "literal-secret"},
        {"webhook_ids": ("22",)},
        {"file_keys": ("Selected", "Selected")},
    ):
        with pytest.raises(ValidationError):
            authority(**changes)


def test_native_request_full_file_read_no_depth_or_search_or_redirect() -> None:
    native = client(authority(enabled=True))
    page = native.read(read())
    request = cast(Mock, native._opener).open.call_args.args[0]
    assert request.full_url == "https://api.figma.com/v1/files/Selected"
    assert request.method == "GET" and request.data is None
    assert request.get_header("X-figma-token") == "synthetic-token"
    assert page.revision == "7"
    native = client(authority(enabled=True, max_requests=1))
    native.read(read())
    with pytest.raises(FigmaError, match="budget"):
        native.read(read())


def test_actionable_scope_correction_can_complete_native_boundary() -> None:
    native = client(authority(enabled=True))
    with pytest.raises(FigmaError, match="Select this file"):
        native.read(read(resource_id="Another"))
    cast(Mock, native._opener).open.assert_not_called()
    corrected = authority(file_keys=("Another",), installation_generation=2)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    with pytest.MonkeyPatch.context() as patch:
        opener = Mock()
        opener.open.return_value = response(FILE)
        patch.setattr("fyralis.connectors.figma.native.build_opener", lambda *_: opener)
        receipt = read_figma_canary_v1(
            corrected,
            lambda _: SecretStr("synthetic-token"),
            cycle_id="b" * 32,
            captured_at=NOW,
            objects=objects,
            broker=broker,
        )
    assert not corrected.enabled
    assert activate_figma_v1(corrected, receipt, operator_id="operator").enabled
    with pytest.raises(FigmaError):
        activate_figma_v1(authority(), receipt, operator_id="operator")


def test_exact_custody_duplicate_credential_free_replay_and_controls() -> None:
    auth = authority()
    page = decode_page(auth, read(), FILE)
    command = capture_command(auth, page, captured_at=NOW)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = capture_raw_page_v3(command, page, objects=objects, broker=broker)
    assert objects.read(receipt.object_receipt.object_key) == FILE
    assert capture_raw_page_v3(command, page, objects=objects, broker=broker) == receipt
    assert objects.write_count == broker.publish_count == 1
    replay = decode_page(auth, read(), objects.read(receipt.object_receipt.object_key))
    assert normalize_figma_page_v1(auth, page, command) == normalize_figma_page_v1(
        auth, replay, command
    )
    payload = json.loads(normalize_figma_page_v1(auth, replay, command).payload)
    assert not any(
        payload[field]
        for field in (
            "canonical_eligible",
            "workspace_complete",
            "absence_proves_deletion",
            "acl_verified",
        )
    )
    assert payload["required_compartments"] == ["design"]
    with pytest.raises(FigmaError):
        capture_command(auth, page.model_copy(update={"revision": "forged"}), captured_at=NOW)


def test_credential_free_replay_is_stable_across_process_hash_seeds() -> None:
    auth = authority(required_compartments=frozenset({"design", "engineering", "private"}))
    script = (
        "from datetime import datetime; "
        "from fyralis.connectors.figma.native import "
        "FigmaAuthorityV1,FigmaReadV1,decode_page,capture_command,normalize_figma_page_v1; "
        f"a=FigmaAuthorityV1.model_validate_json({auth.model_dump_json()!r}); "
        f"r=FigmaReadV1.model_validate_json({read().model_dump_json()!r}); "
        f"p=decode_page(a,r,{FILE!r}); "
        f"c=capture_command(a,p,captured_at=datetime.fromisoformat({NOW.isoformat()!r})); "
        "print(normalize_figma_page_v1(a,p,c).payload.hex())"
    )
    outputs = [
        subprocess.check_output(
            [sys.executable, "-c", script],
            env={"PATH": os.defpath, "PYTHONPATH": "src", "PYTHONHASHSEED": seed},
            timeout=20,
        )
        for seed in ("1", "2")
    ]
    assert outputs[0] == outputs[1]


def test_selected_project_discovery_custody_then_file_hydration_restart() -> None:
    auth = authority(
        enabled=True,
        project_ids=("123",),
        selected_scopes=("file_content:read", "folders:read"),
    )
    project_read = read(kind="project", resource_id="123")
    native = client(auth, PROJECT)
    inventory = native.read(project_read)
    assert cast(Mock, native._opener).open.call_args.args[0].full_url == (
        "https://api.figma.com/v2/folders/123/files"
    )
    assert inventory.file_keys == ("Discovered",)
    child = read(resource_id="Discovered")
    with pytest.raises(FigmaError, match="custodied"):
        native.read(child, project_inventory=inventory)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = capture_raw_page_v3(
        capture_command(auth, inventory, captured_at=NOW), inventory, objects=objects, broker=broker
    )
    replay = decode_page(auth, project_read, objects.read(receipt.object_receipt.object_key))
    restarted = client(auth)
    page = restarted.read(child, project_inventory=replay, inventory_custody=receipt)
    command = capture_command(auth, page, captured_at=NOW, project_inventory=replay)
    assert json.loads(
        normalize_figma_page_v1(auth, page, command, project_inventory=replay).payload
    )["file_keys"] == ["Discovered"]
    with pytest.raises(FigmaError, match="current-cycle"):
        restarted.read(
            read(resource_id="Discovered", cycle="b"),
            project_inventory=replay,
            inventory_custody=receipt,
        )
    with pytest.raises(FigmaError):
        restarted.read(
            read(resource_id="Unselected"), project_inventory=replay, inventory_custody=receipt
        )


def test_reconciliation_deduplicates_roots_then_captures_new_revision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    auth = authority(
        enabled=True,
        file_keys=("Discovered",),
        project_ids=("123",),
        selected_scopes=("file_content:read", "folders:read"),
    )
    opener = Mock()
    opener.open.side_effect = [response(PROJECT), response(FILE)]
    monkeypatch.setattr("fyralis.connectors.figma.native.build_opener", lambda *_: opener)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    run = reconcile_figma_roots_v1(
        auth,
        lambda _: SecretStr("token"),
        cycle_id="a" * 32,
        captured_at=NOW,
        objects=objects,
        broker=broker,
    )
    assert opener.open.call_count == 2 and len(run.receipts) == len(run.controls) == 2
    assert not run.workspace_complete and not run.absence_proves_deletion
    opener.open.side_effect = [response(PROJECT), response(FILE.replace(b'"7"', b'"8"'))]
    edited = reconcile_figma_roots_v1(
        auth,
        lambda _: SecretStr("token"),
        cycle_id="b" * 32,
        captured_at=NOW,
        objects=objects,
        broker=broker,
    )
    assert json.loads(edited.controls[-1].payload)["revision"] == "8"
    assert objects.read(run.receipts[-1].object_receipt.object_key) == FILE


def test_project_handoff_failure_stops_before_dependent_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    auth = authority(
        enabled=True, project_ids=("123",), selected_scopes=("file_content:read", "folders:read")
    )
    opener = Mock()
    opener.open.return_value = response(PROJECT)
    monkeypatch.setattr("fyralis.connectors.figma.native.build_opener", lambda *_: opener)
    with pytest.raises(RawCustodyError):
        reconcile_figma_roots_v1(
            auth,
            lambda _: SecretStr("token"),
            cycle_id="a" * 32,
            captured_at=NOW,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(fail_publishes=True),
        )
    assert opener.open.call_count == 1


@pytest.mark.parametrize(
    "raw",
    [
        b"{",
        b"[]",
        b'{"name":"a","name":"b"}',
        b'{"n":NaN}',
        b'{"n":1e999}',
        b"\xff",
        FILE.replace(b'"version": "7"', b'"version": null'),
        FILE.replace(b'"id":"1:2"', b'"id":"0:0"'),
        FILE.replace(b'"type":"DOCUMENT"', b'"type":"FRAME"'),
    ],
)
def test_malformed_and_ambiguous_provider_bytes(raw: bytes) -> None:
    with pytest.raises(FigmaError):
        decode_page(authority(), read(), raw)


def test_bounds_and_uninvented_pagination() -> None:
    with pytest.raises(FigmaError, match="item bound"):
        decode_page(authority(max_items=1), read(), FILE)
    with pytest.raises(FigmaError, match="byte bound"):
        decode_page(authority(max_response_bytes=1024), read(), b" " * 1025)
    auth = authority(project_ids=("123",), selected_scopes=("file_content:read", "folders:read"))
    with pytest.raises(FigmaError):
        decode_page(
            auth,
            read(kind="project", resource_id="123"),
            b'{"name":"folder","files":[],"next_cursor":"invented"}',
        )
    empty = decode_page(
        auth, read(kind="project", resource_id="123"), b'{"name":"folder","files":[]}'
    )
    command = capture_command(auth, empty, captured_at=NOW)
    assert not json.loads(normalize_figma_page_v1(auth, empty, command).payload)[
        "absence_proves_deletion"
    ]


@pytest.mark.parametrize("status", [301, 401, 403, 404, 429, 500])
def test_http_failures_preserve_checkpoint_and_hide_body(status: int) -> None:
    native = client(authority(enabled=True))
    cast(Mock, native._opener).open.side_effect = HTTPError(
        "https://api.figma.com", status, "synthetic-token", Message(), io.BytesIO(b"private-body")
    )
    expected = FigmaRetryLater if status >= 429 else FigmaError
    with pytest.raises(expected) as failure:
        native.read(read())
    assert "synthetic-token" not in str(failure.value) and "private-body" not in str(failure.value)
    assert cast(Mock, native._opener).open.call_count == 1


def test_transport_failure_bounded_without_retry() -> None:
    native = client(authority(enabled=True))
    cast(Mock, native._opener).open.side_effect = URLError("private-token")
    with pytest.raises(FigmaRetryLater):
        native.read(read())
    assert cast(Mock, native._opener).open.call_count == 1


def test_shared_handoff_cannot_checkpoint_before_custody_and_restarts() -> None:
    auth = authority(enabled=True)
    page = decode_page(auth, read(), FILE)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker(fail_publishes=True)
    state = Mock()
    state.resource_for_lease.return_value = SimpleNamespace(resource_id="Selected")
    state.prepare_capture.return_value = SimpleNamespace(status="prepared", receipt=None)
    kwargs: CaptureKwargs = dict(
        captured_at=NOW, now=NOW, next_eligible_at=NOW, objects=objects, broker=broker
    )
    with pytest.raises(RawCustodyError):
        capture_and_advance_figma_page_v1(state, auth, Mock(), page, **kwargs)
    state.record_custody.assert_not_called()
    state.advance_cursor.assert_not_called()
    assert objects.write_count == 1
    restored = decode_page(auth, read(), FILE)
    broker.fail_publishes = False
    capture_and_advance_figma_page_v1(state, auth, Mock(), restored, **kwargs)
    state.record_custody.assert_called_once()
    state.advance_cursor.assert_called_once()
    assert objects.write_count == broker.publish_count == 1
    assert state.prepare_capture.call_args.kwargs["cycle_complete"]
    checkpoint = FigmaReadV1.model_validate_json(
        state.prepare_capture.call_args.kwargs["cursor_after"]
    )
    assert checkpoint == page.read


@pytest.mark.parametrize(
    "event_type", ["PING", "FILE_UPDATE", "FILE_DELETE", "FILE_VERSION_UPDATE"]
)
def test_official_passcode_webhook_is_custodied_wakeup_only(event_type: str) -> None:
    auth = authority(
        enabled=True, webhook_ids=("22",), webhook_passcode_reference="secret://figma/webhook"
    )
    raw = json.dumps(
        {
            "event_type": event_type,
            "file_key": "Selected",
            "file_name": "Design",
            "timestamp": "2026-11-06T00:00:00Z",
            "webhook_id": "22",
            "passcode": "passcode",
        }
    ).encode()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    kwargs: CustodyKwargs = dict(captured_at=NOW, objects=objects, broker=broker)
    wakeup, receipt = custody_figma_webhook_v1(auth, raw, lambda _: SecretStr("passcode"), **kwargs)
    assert objects.read(receipt.object_receipt.object_key) == raw
    assert not wakeup.deletion_claim
    assert wakeup.action == ("ping" if event_type == "PING" else "reconcile_selected_roots")
    custody_figma_webhook_v1(auth, raw, lambda _: SecretStr("passcode"), **kwargs)
    assert objects.write_count == broker.publish_count == 1
    for bad in (
        raw.replace(b'"passcode": "passcode"', b'"passcode": "wrong"'),
        raw.replace(b'"webhook_id": "22"', b'"webhook_id": "23"'),
        raw.replace(b'"file_key": "Selected"', b'"file_key": "Outside"')
        if event_type != "PING"
        else b"{}",
    ):
        with pytest.raises(FigmaError):
            custody_figma_webhook_v1(auth, bad, lambda _: SecretStr("passcode"), **kwargs)
    assert broker.publish_count == 1
