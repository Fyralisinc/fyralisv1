from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any, ClassVar
from urllib.error import HTTPError

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.hibob.native import (
    HiBobCheckpointV1,
    HiBobInstallationV1,
    HiBobRawNormalizerV1,
    HiBobReadOnlyClientV1,
    HiBobRejected,
    HiBobSelectedFieldV1,
    HiBobStepV1,
    authority_digest,
    capture_next,
    discover_employee_ids,
    discover_fields,
    hibob_reviewed_scope_ids_v1,
    normalize_people,
    replay_control,
    trusted_hibob_authority_v1,
)
from fyralis.connectors.hibob.webhook import capture_employee_wakeup
from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpError,
    SourceMalformedResponse,
)
from fyralis.connectors.runtime.custody import RawCustodyError
from fyralis.connectors.runtime.fakes import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    InMemoryRawOffsetStore,
)
from fyralis.connectors.runtime.normalization import (
    NormalizationDeliveryError,
    deliver_raw_message_v1,
)
from fyralis.connectors.runtime.types import RawDeliveryV1
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import ProducerVersionsV1, deserialize_normalized_envelope

FIXTURE = Path(__file__).parent / "fixtures/hibob/native_v1"
NOW = datetime(2026, 11, 6, tzinfo=UTC)
METADATA = (FIXTURE / "metadata.json").read_bytes()
PEOPLE = (FIXTURE / "people.json").read_bytes()
VERSIONS = ProducerVersionsV1(
    connector_version="hibob-native-v1",
    parser_version="hibob-profile-v1",
    normalizer_version="hibob-envelope-v1",
)


def authority(*, enabled: bool = False, batch_size: int = 50) -> HiBobInstallationV1:
    return HiBobInstallationV1(
        tenant_id=TenantId("tenant-test"),
        source_instance_id=SourceInstanceId("hibob:test"),
        connector_installation_id="install-test",
        installation_generation=1,
        company_id=123,
        company_binding_attestation="attestation:owner-company-binding",
        service_user_id="888",
        credential_reference="secret-ref:hibob/test",
        enabled=enabled,
        selected_employee_ids=("101", "102"),
        selected_fields=(
            HiBobSelectedFieldV1(id="root.firstName", category_id="root", type="text"),
            HiBobSelectedFieldV1(id="root.id", category_id="root", type="text"),
            HiBobSelectedFieldV1(id="work.department", category_id="work", type="list"),
        ),
        required_compartments=frozenset({"hr-private"}),
        batch_size=batch_size,
    )


def test_trusted_hibob_authority_preserves_selected_access_scope() -> None:
    trusted = trusted_hibob_authority_v1(authority(enabled=True))
    assert trusted.installation.active
    assert trusted.allowed_primary_references == ("101", "102")
    assert trusted.required_compartments == frozenset({"hr-private"})


def test_reviewed_scope_groups_exact_provider_derived_workforce() -> None:
    assert hibob_reviewed_scope_ids_v1(authority()) == (
        "employees:all-discovered",
        "field:root.firstName",
        "field:root.id",
        "field:work.department",
    )


class Checkpoints:
    def __init__(self, initial: HiBobCheckpointV1) -> None:
        self.current = initial
        self.fail = False

    def advance(self, previous: HiBobCheckpointV1, successor: HiBobCheckpointV1) -> None:
        if self.fail:
            raise RuntimeError("synthetic checkpoint crash")
        assert previous == self.current
        assert successor.next_batch == previous.next_batch + 1
        self.current = successor


class Client:
    def __init__(self, config: HiBobInstallationV1) -> None:
        self.authority_digest = authority_digest(config)
        self.calls: list[tuple[str, ...]] = []
        self.raw = PEOPLE
        self.metadata_raw = METADATA

    def metadata(self) -> bytes:
        self.calls.append(())
        return self.metadata_raw

    def people(self, config: HiBobInstallationV1, ids: tuple[str, ...]) -> bytes:
        self.calls.append(ids)
        if self.raw != PEOPLE:
            return self.raw
        return json.dumps(
            {
                "employees": [
                    item
                    for item in json.loads(self.raw)["employees"]
                    if item["/root/id"]["value"] in ids
                ]
            }
        ).encode()


class Run:
    def __init__(self, config: HiBobInstallationV1) -> None:
        self.config = config
        self.client = Client(config)
        self.objects = InMemoryRawObjectStore()
        self.broker = InMemoryRawBroker()
        self.initial = HiBobCheckpointV1(
            authority_digest=authority_digest(config),
            run_id="canary-1",
            captured_at=NOW,
        )
        self.checkpoints = Checkpoints(self.initial)

    def step(self, *, canary: bool = True) -> HiBobStepV1:
        return capture_next(
            self.config,
            self.checkpoints.current,
            client=self.client,
            objects=self.objects,
            reader=self.objects,
            broker=self.broker,
            checkpoints=self.checkpoints,
            current_authority=lambda: self.config,
            canary=canary,
        )


def test_disabled_scope_and_explicit_canary() -> None:
    config = authority()
    assert not config.enabled
    run = Run(config)
    with pytest.raises(HiBobRejected, match="disabled"):
        run.step(canary=False)
    assert not run.client.calls
    run.step()
    result = run.step()
    assert [person.employee_id for person in result.control.people] == ["101", "102"]
    assert not result.control.company_identity_verified
    assert not result.control.lifecycle_complete
    assert result.control.required_compartments == frozenset({"hr-private"})
    assert run.checkpoints.current.next_batch == 2
    with pytest.raises(HiBobRejected, match="already complete"):
        run.step()


def test_batched_search_has_no_fabricated_provider_cursor() -> None:
    run = Run(authority(batch_size=1))
    for _ in range(3):
        run.step()
    assert run.client.calls == [(), ("101",), ("102",)]
    assert run.objects.write_count == run.broker.publish_count == 3


@pytest.mark.parametrize("failure", ["objects", "broker", "checkpoint"])
def test_restart_recovers_sealed_bytes_before_network(failure: str) -> None:
    run = Run(authority())
    run.objects.fail_writes = failure == "objects"
    run.broker.fail_publishes = failure == "broker"
    run.checkpoints.fail = failure == "checkpoint"
    with pytest.raises((RawCustodyError, RuntimeError)):
        run.step()
    assert run.checkpoints.current == run.initial
    run.objects.fail_writes = run.broker.fail_publishes = run.checkpoints.fail = False
    run.client.metadata_raw = b'{"changed":true}'
    if failure == "objects":
        run.client.metadata_raw = METADATA
    run.step()
    assert len(run.client.calls) == (2 if failure == "objects" else 1)
    assert run.objects.write_count == run.broker.publish_count == 1


def test_replay_is_credential_free_deterministic_and_digest_verified() -> None:
    run = Run(authority())
    first = run.step()
    before_people = run.checkpoints.current
    result = run.step()
    raw = run.objects.read(result.custody.object_receipt.object_key)
    replay = replay_control(
        run.config, before_people, raw, expected_digest=result.custody.page_digest
    )
    assert replay == result.control
    assert first.control.disposition == "metadata_verified"
    with pytest.raises(HiBobRejected, match="digest mismatch"):
        replay_control(
            run.config, before_people, raw + b" ", expected_digest=result.custody.page_digest
        )
    changed = run.config.model_copy(update={"installation_generation": 2})
    with pytest.raises(HiBobRejected, match="authority mismatch"):
        replay_control(changed, before_people, raw, expected_digest=result.custody.page_digest)


@pytest.mark.parametrize(
    "raw",
    [
        b'{"employees":[]}',
        b'{"employees":[],"next_cursor":"unknown"}',
        b'{"employees":[],"employees":[]}',
        b'{"employees":[{"/root/id":{"value":"101"}}]}',
        b"not-json",
        b'{"employees":[{"/root/id":{"value":NaN}}]}',
    ],
)
def test_unknown_partial_and_malformed_raw_is_custodied_but_checkpoint_stops(raw: bytes) -> None:
    run = Run(authority())
    run.step()
    run.client.raw = raw
    with pytest.raises(HiBobRejected):
        run.step()
    assert run.checkpoints.current.next_batch == 1
    assert run.objects.write_count == run.broker.publish_count == 2


def test_metadata_category_change_stops_before_people_read() -> None:
    run = Run(authority())
    run.client.metadata_raw = METADATA.replace(b'"categoryId":"work"', b'"categoryId":"private"')
    with pytest.raises(HiBobRejected, match="metadata changed"):
        run.step()
    assert run.client.calls == [()]
    assert run.checkpoints.current.next_batch == 0
    assert run.objects.write_count == 1


def test_provider_inventory_derives_supported_fields_and_employee_ids() -> None:
    assert discover_fields(METADATA) == authority().selected_fields
    inventory = json.dumps(
        {
            "employees": [
                {"/root/id": {"value": "102"}},
                {"/root/id": {"value": "101"}},
            ]
        }
    ).encode()
    assert discover_employee_ids(inventory) == ("101", "102")


@pytest.mark.parametrize(
    "raw",
    [
        b'{"employees":[]}',
        b'{"employees":[{"/root/id":{"value":"101"},"/root/name":{"value":"A"}}]}',
        b'{"employees":[{"/root/id":{"value":"101"}},{"/root/id":{"value":"101"}}]}',
        b'{"employees":[{"/root/id":{"value":"not-numeric"}}]}',
        b'{"employees":[{"/root/id":{"value":"101"}}],"next":"unexpected"}',
    ],
)
def test_employee_inventory_rejects_incomplete_or_ambiguous_scope(raw: bytes) -> None:
    with pytest.raises(HiBobRejected):
        discover_employee_ids(raw)


def test_field_discovery_rejects_duplicate_or_missing_root_identity() -> None:
    duplicate = json.dumps([*json.loads(METADATA), json.loads(METADATA)[0]]).encode()
    with pytest.raises(HiBobRejected, match="duplicate"):
        discover_fields(duplicate)
    without_root = json.dumps(
        [item for item in json.loads(METADATA) if item["id"] != "root.id"]
    ).encode()
    with pytest.raises(HiBobRejected, match=r"root\.id"):
        discover_fields(without_root)


def test_field_discovery_omits_unsupported_or_category_mismatched_fields() -> None:
    metadata = json.loads(METADATA)
    metadata.extend(
        (
            {"id": "work.secret", "categoryId": "private", "type": "text"},
            {"id": "work.complex", "categoryId": "work", "type": "object"},
        )
    )
    assert discover_fields(json.dumps(metadata).encode()) == authority().selected_fields


def test_shared_delivery_controls_dlq_and_duplicate_delivery() -> None:
    run = Run(authority(enabled=True))
    run.step()
    checkpoint = run.checkpoints.current
    run.step()
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.hibob",
        partition=0,
        offset=1,
        message=run.broker.messages[1],
    )
    normalizer = HiBobRawNormalizerV1(run.config, checkpoint, producer_versions=VERSIONS)
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    for _ in range(2):
        receipt = deliver_raw_message_v1(
            delivery,
            objects=run.objects,
            broker=broker,
            offsets=offsets,
            normalizer=normalizer,
        )
        assert receipt.outcome == "normalized"
    assert broker.publish_count == 2
    envelope = deserialize_normalized_envelope(broker.messages[0].payload).root
    assert envelope.payload.access_assertion.required_compartments == frozenset({"hr-private"})
    assert envelope.payload.primary_object_claim.reference_namespace == "hibob.employee.id"
    assert (
        envelope.raw_lineage.raw_content_digest
        == hashlib.sha256(run.objects.read(envelope.raw_lineage.raw_object_key)).hexdigest()
    )
    assert dict(envelope.payload.attributes)["hibob_authority_digest"] == authority_digest(
        run.config
    )
    mismatch = HiBobRawNormalizerV1(run.config, run.initial, producer_versions=VERSIONS)
    receipt = deliver_raw_message_v1(
        delivery,
        objects=run.objects,
        broker=broker,
        offsets=InMemoryRawOffsetStore(),
        normalizer=mismatch,
    )
    assert receipt.outcome == "dlq"


def test_control_delivery_failure_cannot_commit_raw_offset() -> None:
    run = Run(authority())
    run.step()
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.hibob",
        partition=0,
        offset=0,
        message=run.broker.messages[0],
    )
    broker = InMemoryNormalizationBroker(fail_publishes=True)
    offsets = InMemoryRawOffsetStore()
    with pytest.raises(NormalizationDeliveryError):
        deliver_raw_message_v1(
            delivery,
            objects=run.objects,
            broker=broker,
            offsets=offsets,
            normalizer=HiBobRawNormalizerV1(run.config, run.initial, producer_versions=VERSIONS),
        )
    assert offsets.committed(delivery.stream_name, 0) is None
    broker.fail_publishes = False
    receipt = deliver_raw_message_v1(
        delivery,
        objects=run.objects,
        broker=broker,
        offsets=offsets,
        normalizer=HiBobRawNormalizerV1(run.config, run.initial, producer_versions=VERSIONS),
    )
    assert receipt.outcome == "control"
    assert offsets.committed(delivery.stream_name, 0) == 0


def test_scope_change_after_custody_prevents_checkpoint() -> None:
    run = Run(authority())
    observed = 0

    def current() -> HiBobInstallationV1:
        nonlocal observed
        observed += 1
        return (
            run.config
            if observed == 1
            else run.config.model_copy(
                update={"installation_generation": 2},
            )
        )

    with pytest.raises(HiBobRejected, match="changed before checkpoint"):
        capture_next(
            run.config,
            run.initial,
            client=run.client,
            objects=run.objects,
            reader=run.objects,
            broker=run.broker,
            checkpoints=run.checkpoints,
            current_authority=current,
            canary=True,
        )
    assert run.objects.write_count == run.broker.publish_count == 1
    assert run.checkpoints.current == run.initial


@pytest.mark.parametrize("number", [b"true", b"NaN", b"1e999"])
def test_numeric_fields_reject_booleans_and_nonfinite_values(number: bytes) -> None:
    config = authority()
    fields = tuple(
        field.model_copy(update={"type": "number"}) if field.id == "work.department" else field
        for field in config.selected_fields
    )
    numeric = config.model_copy(update={"selected_fields": fields})
    raw = PEOPLE.replace(b'"dept-1"', number).replace(b'"dept-2"', number)
    with pytest.raises(HiBobRejected):
        normalize_people(numeric, raw, numeric.selected_employee_ids)


def test_scope_generation_and_invalid_configuration() -> None:
    run = Run(authority())
    run.config = run.config.model_copy(update={"enabled": True})
    with pytest.raises(HiBobRejected, match="authority"):
        run.step()
    assert not run.client.calls
    updates: tuple[dict[str, object], ...] = (
        {"selected_employee_ids": ("102", "101")},
        {"selected_employee_ids": ("101", "101")},
        {"selected_fields": ()},
        {"credential_reference": "plain-secret"},
        {"required_compartments": frozenset()},
    )
    for update in updates:
        with pytest.raises(ValidationError):
            HiBobInstallationV1.model_validate({**authority().model_dump(), **update})


def test_shape_order_duplicates_and_unselected_id() -> None:
    config = authority()
    normalized = normalize_people(config, PEOPLE, config.selected_employee_ids)
    assert normalized[0].fields[0] == ("root.firstName", "Asha")
    for raw in (
        PEOPLE.replace(b'"102"', b'"999"'),
        PEOPLE.replace(b'"102"', b'"101"'),
        PEOPLE.replace(b'"dept-2"', b"123"),
    ):
        with pytest.raises(HiBobRejected):
            normalize_people(config, raw, config.selected_employee_ids)


class Response(io.BytesIO):
    headers: ClassVar[dict[str, str]] = {"Content-Type": "application/json"}


class Opener:
    def __init__(self, responses: list[bytes | HTTPError]) -> None:
        self.responses = responses
        self.requests: list[Any] = []

    def open(self, request: Any, *, timeout: int) -> Response:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, HTTPError):
            raise response
        return Response(response)


def http_error(status: int, retry: str = "0") -> HTTPError:
    headers = Message()
    headers["Retry-After"] = retry
    return HTTPError("https://api.hibob.com/v1/people/search", status, "secret-body", headers, None)


def test_official_auth_read_post_retry_and_fixed_origin() -> None:
    config = authority()
    sleeps: list[float] = []
    client = HiBobReadOnlyClientV1(config, SecretStr("test-secret"), sleep=sleeps.append)
    opener = Opener([http_error(429), http_error(503), PEOPLE])
    client._http._opener = opener  # type: ignore[assignment]
    assert client.people(config, ("101",)) == PEOPLE
    request = opener.requests[0]
    assert request.full_url == "https://api.hibob.com/v1/people/search"
    assert request.method == "POST"
    assert (
        request.get_header("Authorization")
        == "Basic " + base64.b64encode(b"888:test-secret").decode()
    )
    body = json.loads(request.data)
    assert body["filters"] == [{"fieldPath": "root.id", "operator": "equals", "values": ["101"]}]
    assert body["showInactive"] is True
    assert "test-secret" not in repr(client) + repr(client._http)
    assert len(opener.requests) == 3
    with pytest.raises(HiBobRejected, match="selected scope"):
        client.people(config, ("999",))


def test_employee_inventory_uses_lightweight_unfiltered_official_search() -> None:
    config = authority()
    inventory = b'{"employees":[{"/root/id":{"value":"101"}}]}'
    client = HiBobReadOnlyClientV1(config, SecretStr("test-secret"), sleep=lambda _: None)
    opener = Opener([inventory])
    client._http._opener = opener  # type: ignore[assignment]

    assert client.people_inventory(config) == inventory
    request = opener.requests[0]
    assert request.full_url == "https://api.hibob.com/v1/people/search"
    assert request.method == "POST"
    assert json.loads(request.data) == {"fields": ["root.id"], "showInactive": True}


@pytest.mark.parametrize(
    "status,error",
    [
        (401, SourceAuthenticationError),
        (403, SourceAccessOrExistenceUnknown),
        (404, SourceAccessOrExistenceUnknown),
        (410, SourceHttpError),
        (400, SourceHttpError),
    ],
)
def test_http_failures_are_content_free(status: int, error: type[Exception]) -> None:
    config = authority()
    client = HiBobReadOnlyClientV1(config, SecretStr("private-token"), sleep=lambda _: None)
    client._http._opener = Opener([http_error(status)])  # type: ignore[assignment]
    with pytest.raises(error) as caught:
        client.people(config, ("101",))
    assert "secret-body" not in str(caught.value) and "private-token" not in str(caught.value)


def test_retry_limit_and_oversized_response() -> None:
    config = authority()
    client = HiBobReadOnlyClientV1(config, SecretStr("test-token"), sleep=lambda _: None)
    client._http._opener = Opener([http_error(429)] * 3)  # type: ignore[assignment]
    with pytest.raises(SourceHttpError, match="retry limit"):
        client.metadata()
    client._http._opener = Opener([b"x" * (config.http_limits.max_response_bytes + 1)])  # type: ignore[assignment]
    with pytest.raises(SourceMalformedResponse, match="byte bound"):
        client.metadata()


def webhook_raw() -> bytes:
    return json.dumps(
        {
            "companyId": 123,
            "type": "employee.updated",
            "version": "v2",
            "triggeredBy": "system",
            "triggeredAt": "2026-11-06T00:00:00",
            "data": {"employeeId": "101", "fieldUpdates": [{"id": "work.department"}]},
        }
    ).encode()


def test_signed_webhook_is_only_a_selected_reconciliation_wakeup() -> None:
    config = authority(enabled=True)
    raw = webhook_raw()
    signature = base64.b64encode(hmac.digest(b"webhook-secret", raw, "sha512")).decode()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    for _ in range(2):
        wakeup = capture_employee_wakeup(
            config,
            raw,
            signature=signature,
            secret=SecretStr("webhook-secret"),
            received_at=NOW,
            objects=objects,
            broker=broker,
        )
        assert wakeup.action == "reconcile_selected_profile"
        assert wakeup.employee_id == "101"
    assert objects.write_count == broker.publish_count == 1
    later = capture_employee_wakeup(
        config,
        raw,
        signature=signature,
        secret=SecretStr("webhook-secret"),
        received_at=NOW + timedelta(seconds=1),
        objects=objects,
        broker=broker,
    )
    assert later.wakeup_id == wakeup.wakeup_id
    assert objects.write_count == broker.publish_count == 2
    for bad_raw, bad_signature in ((raw + b" ", signature), (raw, "bad")):
        with pytest.raises(HiBobRejected, match="signature"):
            capture_employee_wakeup(
                config,
                bad_raw,
                signature=bad_signature,
                secret=SecretStr("webhook-secret"),
                received_at=NOW + timedelta(seconds=1),
                objects=objects,
                broker=broker,
            )


@pytest.mark.parametrize(
    "replacement",
    [
        (b'"companyId": 123', b'"companyId": 999'),
        (b'"101"', b'"999"'),
        (b'"v2"', b'"v3"'),
        (b'"employee.updated"', b'"employee.deleted"'),
    ],
)
def test_signed_unsupported_webhook_fails_closed(replacement: tuple[bytes, bytes]) -> None:
    raw = webhook_raw().replace(*replacement)
    signature = base64.b64encode(hmac.digest(b"s", raw, "sha512")).decode()
    with pytest.raises(HiBobRejected):
        capture_employee_wakeup(
            authority(enabled=True),
            raw,
            signature=signature,
            secret=SecretStr("s"),
            received_at=NOW,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )


@pytest.mark.parametrize("event_type", ["employee.created", "employee.updated"])
def test_official_minimal_employee_wakeup_payload(event_type: str) -> None:
    event = json.loads(webhook_raw())
    event["type"] = event_type
    event["data"] = {"employeeId": "101"}
    raw = json.dumps(event).encode()
    signature = base64.b64encode(hmac.digest(b"s", raw, "sha512")).decode()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    wakeup = capture_employee_wakeup(
        authority(enabled=True),
        raw,
        signature=signature,
        secret=SecretStr("s"),
        received_at=NOW,
        objects=objects,
        broker=broker,
    )
    assert wakeup.action == "reconcile_selected_profile"
    assert wakeup.event_type == event_type
    assert objects.write_count == broker.publish_count == 1


@pytest.mark.parametrize(
    "event_type",
    [
        "employee.deleted",
        "employee.joined",
        "employee.left",
        "employee.activated",
        "employee.inactivated",
        "employee.temporaryLeave",
        "employee.access.revoked.immediately",
    ],
)
def test_official_but_unimplemented_lifecycle_events_are_not_custodied_as_wakeups(
    event_type: str,
) -> None:
    event = json.loads(webhook_raw())
    event["type"] = event_type
    event["data"] = {"employeeId": "101"}
    if event_type == "employee.deleted":
        event["data"]["email"] = "synthetic@example.invalid"
    raw = json.dumps(event).encode()
    signature = base64.b64encode(hmac.digest(b"s", raw, "sha512")).decode()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with pytest.raises(HiBobRejected, match="event unsupported"):
        capture_employee_wakeup(
            authority(enabled=True),
            raw,
            signature=signature,
            secret=SecretStr("s"),
            received_at=NOW,
            objects=objects,
            broker=broker,
        )
    assert objects.write_count == broker.publish_count == 0
