from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime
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
    FigmaDiscoveredFolderV1,
    FigmaError,
    FigmaFolderDiscoveryV1,
    FigmaRawNormalizerV1,
    FigmaReadV1,
    FigmaRetryLater,
    FigmaWebhookClientV1,
    activate_figma_v1,
    capture_and_advance_figma_page_v1,
    capture_command,
    custody_figma_webhook_v1,
    decode_page,
    discover_figma_folders_v1,
    normalize_figma_page_v1,
    read_figma_canary_v1,
    reconcile_figma_roots_v1,
    trusted_figma_authority_v1,
)
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    InMemoryRawOffsetStore,
)
from fyralis.connectors.runtime.custody import RawCustodyError, capture_raw_page_v3
from fyralis.connectors.runtime.normalization import deliver_raw_message_v1
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.ingestion import (
    EvidenceSnapshotPayloadV1,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)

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
            "token_kind": "plan_access_token",
            "credential_expires_on": date(2030, 1, 1),
            "file_keys": ("Selected",),
            "selected_scopes": ("file_content:read",),
            "required_compartments": frozenset({"design"}),
            "enabled": enabled,
            **changes,
        }
    )


def test_trusted_figma_authority_requires_discovered_file_scope() -> None:
    trusted = trusted_figma_authority_v1(authority(enabled=True), accepted_file_keys=("Selected",))
    assert trusted.installation.active
    assert trusted.allowed_primary_references == ("Selected",)
    with pytest.raises(ValueError, match="accepted file keys"):
        trusted_figma_authority_v1(authority(enabled=True), accepted_file_keys=())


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


def test_folder_discovery_recurses_from_team_for_explicit_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opener = Mock()
    opener.open.side_effect = (
        response(
            b'{"name":"Atlas","folders":['
            b'{"id":"folder-a","name":"Product","parent_folder_id":null}]}'
        ),
        response(
            b'{"name":"Product","folders":['
            b'{"id":"folder-b","name":"Launch","parent_folder_id":"folder-a"}]}'
        ),
        response(b'{"name":"Launch","folders":[]}'),
    )
    monkeypatch.setattr("fyralis.connectors.figma.native.build_opener", lambda *_args: opener)

    result = discover_figma_folders_v1(
        SecretStr("token"),
        team_ids=("team-1",),
        folder_ids=(),
    )

    assert result == FigmaFolderDiscoveryV1(
        folders=(
            FigmaDiscoveredFolderV1(
                folder_id="folder-a", name="Product", parent_folder_id=None
            ),
            FigmaDiscoveredFolderV1(
                folder_id="folder-b", name="Launch", parent_folder_id="folder-a"
            ),
        )
    )
    requests = [call.args[0] for call in opener.open.call_args_list]
    assert [request.full_url for request in requests] == [
        "https://api.figma.com/v2/teams/team-1/folders",
        "https://api.figma.com/v2/folders/folder-a/folders",
        "https://api.figma.com/v2/folders/folder-b/folders",
    ]
    assert all(request.get_header("X-figma-token") == "token" for request in requests)


def test_folder_discovery_rejects_inconsistent_parent_and_request_overrun(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opener = Mock()
    opener.open.return_value = response(
        b'{"name":"Atlas","folders":['
        b'{"id":"folder-a","name":"Product","parent_folder_id":"wrong"}]}'
    )
    monkeypatch.setattr("fyralis.connectors.figma.native.build_opener", lambda *_args: opener)
    with pytest.raises(FigmaError, match="inconsistent authority"):
        discover_figma_folders_v1(
            SecretStr("token"), team_ids=("team-1",), folder_ids=()
        )

    opener.open.return_value = response(
        b'{"name":"Atlas","folders":['
        b'{"id":"folder-a","name":"Product","parent_folder_id":null}]}'
    )
    with pytest.raises(FigmaError, match="request bound"):
        discover_figma_folders_v1(
            SecretStr("token"),
            team_ids=("team-1",),
            folder_ids=(),
            max_requests=1,
        )


def test_expired_token_stops_before_secret_or_network() -> None:
    loader = Mock()
    with pytest.raises(FigmaError, match="token expired"):
        FigmaClientV1(
            authority(enabled=True, credential_expires_on=date(2026, 11, 7)),
            loader,
        )
    loader.assert_not_called()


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


def test_trusted_raw_replay_produces_file_snapshot_with_exact_access() -> None:
    auth = authority(
        enabled=True,
        required_compartments=frozenset({"design", "product-private"}),
    )
    exact_read = read(cycle="c")
    page = decode_page(auth, exact_read, FILE)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = capture_raw_page_v3(
        capture_command(auth, page, captured_at=NOW),
        page,
        objects=objects,
        broker=broker,
    )
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    delivery = RawDeliveryV1(
        stream_name=message.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[0],
    )
    normalizer = FigmaRawNormalizerV1(
        auth,
        exact_read,
        producer_versions=ProducerVersionsV1(
            connector_version="figma-native-v1",
            parser_version="figma-rest-file-v1",
            normalizer_version="figma-file-snapshot-v1",
        ),
    )
    output = normalizer(message, objects.read(message.object_key), delivery)[0]
    assert output.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE
    assert output.stream_name == "fyralis.v1.normalized.figma"
    envelope = deserialize_normalized_envelope(output.payload)
    snapshot = envelope.root.payload
    assert isinstance(snapshot, EvidenceSnapshotPayloadV1)
    assert snapshot.source_item_key == "figma:file:Selected"
    assert snapshot.revision_key == "figma-version:7"
    assert snapshot.content == "Figma file: Design\n\nhello"
    assert snapshot.access_assertion.required_compartments == frozenset(
        {"design", "product-private"}
    )
    assert snapshot.primary_object_claim.relationship == "document_is_figma_file"
    assert snapshot.primary_object_claim.reference_namespace == "figma.file.key"
    assert snapshot.primary_object_claim.reference_value == "Selected"
    assert dict(snapshot.attributes)["figma_authority_digest"] == page.authority_digest
    assert envelope.root.raw_lineage.raw_object_key == message.object_key


def test_raw_replay_requires_exact_cycle_and_keeps_nonsemantic_pages_control_only() -> None:
    auth = authority(enabled=True)
    exact_read = read(cycle="c")
    page = decode_page(auth, exact_read, FILE)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = capture_raw_page_v3(
        capture_command(auth, page, captured_at=NOW),
        page,
        objects=objects,
        broker=broker,
    )
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    delivery = RawDeliveryV1(
        stream_name=message.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[0],
    )
    versions = ProducerVersionsV1(
        connector_version="figma-native-v1",
        parser_version="figma-rest-file-v1",
        normalizer_version="figma-file-snapshot-v1",
    )
    wrong_cycle = FigmaRawNormalizerV1(auth, read(cycle="d"), producer_versions=versions)
    with pytest.raises(FigmaError, match="replay context"):
        wrong_cycle(message, FILE, delivery)

    no_text = FILE.replace(b'"type":"TEXT",\n"characters":"hello"', b'"type":"FRAME"')
    no_text_page = decode_page(auth, read(cycle="e"), no_text)
    no_text_broker = InMemoryRawBroker()
    no_text_receipt = capture_raw_page_v3(
        capture_command(auth, no_text_page, captured_at=NOW),
        no_text_page,
        objects=objects,
        broker=no_text_broker,
    )
    no_text_message = deserialize_raw_capture_message_v3(no_text_broker.messages[0])
    no_text_delivery = RawDeliveryV1(
        stream_name=no_text_message.stream_name,
        partition=no_text_receipt.broker_receipt.partition,
        offset=no_text_receipt.broker_receipt.offset,
        message=no_text_broker.messages[0],
    )
    output = FigmaRawNormalizerV1(auth, read(cycle="e"), producer_versions=versions)(
        no_text_message, no_text, no_text_delivery
    )[0]
    assert output.kind is NormalizationOutputKindV1.CONTROL
    assert not json.loads(output.payload)["canonical_eligible"]


def test_shared_delivery_publishes_snapshot_before_committing_offset() -> None:
    auth = authority(enabled=True)
    exact_read = read(cycle="f")
    page = decode_page(auth, exact_read, FILE)
    objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    capture_raw_page_v3(
        capture_command(auth, page, captured_at=NOW),
        page,
        objects=objects,
        broker=raw_broker,
    )
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.figma",
        partition=2,
        offset=7,
        message=raw_broker.messages[0],
    )
    normalized_broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=normalized_broker,
        offsets=offsets,
        normalizer=FigmaRawNormalizerV1(
            auth,
            exact_read,
            producer_versions=ProducerVersionsV1(
                connector_version="figma-native-v1",
                parser_version="figma-rest-file-v1",
                normalizer_version="figma-file-snapshot-v1",
            ),
        ),
    )
    assert receipt.outcome == "normalized"
    assert offsets.committed(delivery.stream_name, delivery.partition) == delivery.offset
    assert len(normalized_broker.messages) == 1
    envelope = deserialize_normalized_envelope(normalized_broker.messages[0].payload)
    assert envelope.root.raw_lineage.partition == 2
    assert envelope.root.raw_lineage.offset == 7
    rejected_broker = InMemoryNormalizationBroker()
    rejected = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=rejected_broker,
        offsets=InMemoryRawOffsetStore(),
        normalizer=FigmaRawNormalizerV1(
            auth,
            read(cycle="0"),
            producer_versions=ProducerVersionsV1(
                connector_version="figma-native-v1",
                parser_version="figma-rest-file-v1",
                normalizer_version="figma-file-snapshot-v1",
            ),
        ),
    )
    assert rejected.outcome == "dlq"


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
    versions = ProducerVersionsV1(
        connector_version="figma-native-v1",
        parser_version="figma-rest-file-v1",
        normalizer_version="figma-file-snapshot-v1",
    )
    with pytest.raises(FigmaError, match="inventory custody"):
        FigmaRawNormalizerV1(auth, child, producer_versions=versions, project_inventory=replay)
    FigmaRawNormalizerV1(
        auth,
        child,
        producer_versions=versions,
        project_inventory=replay,
        inventory_custody=receipt,
    )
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
            "webhook_id": 22,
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
        raw.replace(b'"webhook_id": 22', b'"webhook_id": 23'),
        raw.replace(b'"file_key": "Selected"', b'"file_key": "Outside"')
        if event_type != "PING"
        else b"{}",
    ):
        with pytest.raises(FigmaError):
            custody_figma_webhook_v1(auth, bad, lambda _: SecretStr("passcode"), **kwargs)
    assert broker.publish_count == 1


def test_prepared_authority_accepts_only_provider_ping() -> None:
    auth = authority(
        enabled=False, webhook_ids=("22",), webhook_passcode_reference="secret://figma/webhook"
    )
    ping = json.dumps(
        {
            "event_type": "PING",
            "timestamp": "2026-11-06T00:00:00Z",
            "webhook_id": 22,
            "passcode": "passcode",
        }
    ).encode()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    kwargs: CustodyKwargs = dict(captured_at=NOW, objects=objects, broker=broker)

    custody_figma_webhook_v1(auth, ping, lambda _: SecretStr("passcode"), **kwargs)
    custody_figma_webhook_v1(
        auth.model_copy(update={"enabled": True}),
        ping,
        lambda _: SecretStr("passcode"),
        **kwargs,
    )
    with pytest.raises(FigmaError, match="selected contract"):
        custody_figma_webhook_v1(
            auth,
            ping.replace(b'"PING"', b'"FILE_UPDATE"'),
            lambda _: SecretStr("passcode"),
            **kwargs,
        )

    assert objects.write_count == broker.publish_count == 1


def test_webhook_client_idempotently_prepares_then_activates_selected_context() -> None:
    prepared = {
        "id": 22,
        "event_type": "FILE_UPDATE",
        "context": "FILE",
        "context_id": "Selected",
        "endpoint": "https://fyralis.example/webhooks/figma",
        "status": "PAUSED",
        "description": "Fyralis figma-installation generation 1",
    }
    active = prepared | {"status": "ACTIVE"}
    native = FigmaWebhookClientV1(SecretStr("token"))
    native._opener = Mock()
    native._opener.open.side_effect = (
        response(b'{"webhooks":[],"pagination":{}}'),
        response(json.dumps(prepared).encode()),
        response(json.dumps(active).encode()),
    )

    subscriptions = native.ensure_paused(
        authority(),
        endpoint="https://fyralis.example/webhooks/figma",
        passcode=SecretStr("0123456789abcdef"),
    )
    assert subscriptions[0].webhook_id == "22"
    create = cast(Mock, native._opener).open.call_args_list[1].args[0]
    assert create.full_url == "https://api.figma.com/v2/webhooks"
    assert json.loads(create.data) == {
        "event_type": "FILE_UPDATE",
        "context": "file",
        "context_id": "Selected",
        "endpoint": "https://fyralis.example/webhooks/figma",
        "passcode": "0123456789abcdef",
        "status": "PAUSED",
        "description": "Fyralis figma-installation generation 1",
    }

    prepared_authority = authority(
        webhook_ids=("22",),
        webhook_passcode_reference="secret://figma/webhook",
    )
    native.activate(
        prepared_authority, endpoint="https://fyralis.example/webhooks/figma"
    )
    activate = cast(Mock, native._opener).open.call_args_list[2].args[0]
    assert activate.full_url == "https://api.figma.com/v2/webhooks/22"
    assert json.loads(activate.data) == {"status": "ACTIVE"}


def test_webhook_client_reuses_exact_prepared_subscription_after_restart() -> None:
    existing = {
        "id": 22,
        "event_type": "FILE_UPDATE",
        "context": "FILE",
        "context_id": "Selected",
        "endpoint": "https://fyralis.example/webhooks/figma",
        "status": "PAUSED",
        "description": "Fyralis figma-installation generation 1",
    }
    native = FigmaWebhookClientV1(SecretStr("token"))
    native._opener = Mock()
    native._opener.open.return_value = response(
        json.dumps(
            {
                "webhooks": [
                    {
                        "id": "unrelated",
                        "event_type": "LIBRARY_PUBLISH",
                        "context": "TEAM",
                    },
                    existing,
                ],
                "pagination": {},
            }
        ).encode()
    )

    subscriptions = native.ensure_paused(
        authority(),
        endpoint="https://fyralis.example/webhooks/figma",
        passcode=SecretStr("0123456789abcdef"),
    )

    assert tuple(item.webhook_id for item in subscriptions) == ("22",)
    assert cast(Mock, native._opener).open.call_count == 1


def test_webhook_client_restart_safely_deletes_exact_bound_subscriptions() -> None:
    deleted = {
        "id": 23,
        "event_type": "FILE_UPDATE",
        "context": "FILE",
        "context_id": "Second",
        "endpoint": "https://fyralis.example/webhooks/figma",
        "status": "ACTIVE",
        "description": "Fyralis figma-installation generation 1",
    }
    native = FigmaWebhookClientV1(SecretStr("token"))
    native._opener = Mock()
    native._opener.open.side_effect = (
        HTTPError(
            "https://api.figma.com/v2/webhooks/22",
            404,
            "missing",
            Message(),
            io.BytesIO(b"private-body"),
        ),
        response(json.dumps(deleted).encode()),
    )
    bound = authority(
        enabled=True,
        file_keys=("Selected", "Second"),
        webhook_ids=("22", "23"),
        webhook_passcode_reference="secret://figma/webhook",
    )

    native.delete(bound, endpoint="https://fyralis.example/webhooks/figma")

    requests = [item.args[0] for item in cast(Mock, native._opener).open.call_args_list]
    assert [item.method for item in requests] == ["DELETE", "DELETE"]
    assert [item.full_url for item in requests] == [
        "https://api.figma.com/v2/webhooks/22",
        "https://api.figma.com/v2/webhooks/23",
    ]
