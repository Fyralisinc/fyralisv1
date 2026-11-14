"""Bounded native Bob reads and replay-derived candidates; never a canonical writer."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import time
from collections.abc import Callable
from datetime import date
from typing import Annotated, Literal, Protocol, cast

from pydantic import AwareDatetime, Field, SecretStr, model_validator

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime.acquisition import AcquisitionInstallationV1
from fyralis.connectors.runtime.custody import (
    RawBroker,
    RawObjectStore,
    capture_raw_page_v3,
)
from fyralis.connectors.runtime.normalization import RawObjectReader
from fyralis.connectors.runtime.s3 import RawObjectMissing
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureCommandV3,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    raw_object_key_v3,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    DOCUMENT_EVIDENCE_KIND_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedBoundedSourceAuthorityV1,
    TrustedSourceAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)

Text = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
EmployeeId = Annotated[str, Field(pattern=r"^[0-9]{1,40}$")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
FieldId = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$")]


class HiBobRejected(ValueError):
    """Content-free failure: never include provider bodies or credentials."""


class HiBobSelectedFieldV1(Contract):
    """Approved metadata binding; field prefixes are not permission categories."""

    id: FieldId
    category_id: Text
    type: Literal["text", "text-area", "list", "date", "number"]


class HiBobInstallationV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Text
    installation_generation: Annotated[int, Field(ge=1)]
    company_id: Annotated[int, Field(ge=1)]
    company_binding_attestation: Annotated[
        str, Field(pattern=r"^attestation:[A-Za-z0-9/_.-]{1,200}$")
    ]
    service_user_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,200}$")]
    credential_reference: Annotated[str, Field(pattern=r"^secret-ref:[A-Za-z0-9/_.-]{1,200}$")]
    enabled: bool = False
    selected_employee_ids: Annotated[tuple[EmployeeId, ...], Field(min_length=1, max_length=1000)]
    selected_fields: Annotated[tuple[HiBobSelectedFieldV1, ...], Field(min_length=1, max_length=16)]
    required_compartments: Annotated[frozenset[Text], Field(min_length=1)]
    batch_size: Annotated[int, Field(ge=1, le=200)] = 50
    http_limits: SourceHttpLimitsV1 = SourceHttpLimitsV1(
        minimum_request_interval_milliseconds=1250,
    )

    @model_validator(mode="after")
    def selected_scope(self) -> HiBobInstallationV1:
        if not self.tenant_id.strip() or not self.source_instance_id.strip():
            raise ValueError("HiBob authority identities cannot be blank")
        ids = self.selected_employee_ids
        fields = tuple(field.id for field in self.selected_fields)
        if ids != tuple(sorted(set(ids))) or fields != tuple(sorted(set(fields))):
            raise ValueError("HiBob selected IDs and fields must be sorted and unique")
        if "root.id" not in fields:
            raise ValueError("HiBob root.id must be selected")
        if next(field for field in self.selected_fields if field.id == "root.id").type != "text":
            raise ValueError("HiBob root.id must use text metadata")
        if self.http_limits.minimum_request_interval_milliseconds < 1250:
            raise ValueError("HiBob search requests must stay below 50 per minute")
        return self

    def acquisition_installation(self) -> AcquisitionInstallationV1:
        ledger_credential_reference = (
            "secret://native/" + self.credential_reference.removeprefix("secret-ref:")
        )
        return AcquisitionInstallationV1(
            tenant_id=self.tenant_id,
            source_instance_id=self.source_instance_id,
            connector_installation_id=self.connector_installation_id,
            installation_generation=self.installation_generation,
            source_type="hibob",
            authority_digest=authority_digest(self),
            credential_reference=ledger_credential_reference,
            enabled=self.enabled,
        )


def authority_digest(authority: HiBobInstallationV1) -> str:
    value = authority.model_dump(mode="json")
    value["required_compartments"] = sorted(authority.required_compartments)
    return hashlib.sha256(_canonical(value)).hexdigest()


def hibob_reviewed_scope_ids_v1(authority: HiBobInstallationV1) -> tuple[str, ...]:
    """Lifecycle scope issued for one exact provider-derived workforce authority."""

    return tuple(
        sorted(
            (
                "employees:all-discovered",
                *(f"field:{field.id}" for field in authority.selected_fields),
            )
        )
    )


def trusted_hibob_authority_v1(
    authority: HiBobInstallationV1,
) -> TrustedBoundedSourceAuthorityV1:
    return TrustedBoundedSourceAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=authority.enabled,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="hibob",
        ),
        authority_digest=authority_digest(authority),
        required_compartments=authority.required_compartments,
        allowed_primary_references=authority.selected_employee_ids,
        scope_attributes=(("hibob_company_id", str(authority.company_id)),),
    )


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


class HiBobReadOnlyClientV1:
    """Fixed provider origin and only the documented read-only search POST."""

    def __init__(
        self,
        authority: HiBobInstallationV1,
        token: SecretStr,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not token.get_secret_value() or any(c in token.get_secret_value() for c in "\r\n:"):
            raise HiBobRejected("HiBob service user token is malformed")
        self.authority_digest = authority_digest(authority)
        encoded = base64.b64encode(
            f"{authority.service_user_id}:{token.get_secret_value()}".encode()
        ).decode("ascii")
        self._http = SourceHttpClient(
            base_url="https://api.hibob.com",
            credential=SourceRuntimeCredentialV1(secret=SecretStr(encoded)),
            authorization_scheme="Basic",
            limits=authority.http_limits,
            request_budget=(
                1
                + (len(authority.selected_employee_ids) + authority.batch_size - 1)
                // authority.batch_size
            )
            * authority.http_limits.max_attempts,
            sleep=sleep,
        )

    def metadata(self) -> bytes:
        return self._http.get_bytes("/v1/company/people/fields").raw

    def people(self, authority: HiBobInstallationV1, ids: tuple[str, ...]) -> bytes:
        if authority_digest(authority) != self.authority_digest:
            raise HiBobRejected("HiBob client authority changed")
        if (
            not ids
            or len(ids) > authority.batch_size
            or not set(ids) <= set(authority.selected_employee_ids)
        ):
            raise HiBobRejected("HiBob read exceeds selected scope")
        return self._http.post_json_bytes(
            "/v1/people/search",
            {
                "fields": [field.id for field in authority.selected_fields],
                "filters": [{"fieldPath": "root.id", "operator": "equals", "values": list(ids)}],
                "showInactive": True,
            },
        ).raw

    def people_inventory(self, authority: HiBobInstallationV1) -> bytes:
        if authority_digest(authority) != self.authority_digest:
            raise HiBobRejected("HiBob client authority changed")
        return self._http.post_json_bytes(
            "/v1/people/search",
            {"fields": ["root.id"], "showInactive": True},
        ).raw


def _json(raw: bytes) -> object:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise HiBobRejected("HiBob duplicate JSON field")
            result[key] = value
        return result

    def constant(_: str) -> object:
        raise HiBobRejected("HiBob non-finite number")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, UnicodeDecodeError, RecursionError) as error:
        raise HiBobRejected("HiBob malformed JSON") from error


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise HiBobRejected("HiBob expected object")
    return value


class HiBobMetadataFieldV1(Contract):
    id: Text
    categoryId: Text
    type: Text
    categoryDisplayName: str | None = None
    category: str | None = None
    name: str | None = None
    description: str | None = None
    jsonPath: str | None = None
    typeData: dict[Literal["listId"], str] | None = None
    historical: bool | None = None


def verify_metadata(authority: HiBobInstallationV1, raw: bytes) -> None:
    value = _json(raw)
    if not isinstance(value, list) or len(value) > 10_000:
        raise HiBobRejected("HiBob metadata exceeds supported schema")
    try:
        fields = tuple(HiBobMetadataFieldV1.model_validate(item) for item in value)
    except ValueError as error:
        raise HiBobRejected("HiBob metadata exceeds supported schema") from error
    by_id = {field.id: field for field in fields}
    if len(by_id) != len(fields):
        raise HiBobRejected("HiBob duplicate metadata identity")
    for selected in authority.selected_fields:
        actual = by_id.get(selected.id)
        if actual is None or (actual.type, actual.categoryId) != (
            selected.type,
            selected.category_id,
        ):
            raise HiBobRejected("HiBob selected field metadata changed or is inaccessible")


def discover_fields(raw: bytes) -> tuple[HiBobSelectedFieldV1, ...]:
    value = _json(raw)
    if not isinstance(value, list) or len(value) > 10_000:
        raise HiBobRejected("HiBob metadata exceeds supported schema")
    try:
        fields = tuple(HiBobMetadataFieldV1.model_validate(item) for item in value)
    except ValueError as error:
        raise HiBobRejected("HiBob metadata exceeds supported schema") from error
    if len({field.id for field in fields}) != len(fields):
        raise HiBobRejected("HiBob duplicate metadata identity")
    supported: list[HiBobSelectedFieldV1] = []
    for field in fields:
        if field.type not in {"text", "text-area", "list", "date", "number"}:
            continue
        if field.id.partition(".")[0] != field.categoryId:
            continue
        try:
            supported.append(
                HiBobSelectedFieldV1(
                    id=field.id,
                    category_id=field.categoryId,
                    type=cast(
                        Literal["text", "text-area", "list", "date", "number"],
                        field.type,
                    ),
                )
            )
        except ValueError:
            # The current canonical profile supports simple category.field scalar paths only.
            continue
    result = tuple(sorted(supported, key=lambda item: item.id))
    if not result or "root.id" not in {field.id for field in result}:
        raise HiBobRejected("HiBob root.id metadata is unavailable")
    return result


def discover_employee_ids(raw: bytes, *, maximum: int = 1_000) -> tuple[str, ...]:
    if not 1 <= maximum <= 10_000:
        raise ValueError("HiBob employee discovery bound is invalid")
    payload = _object(_json(raw))
    if set(payload) != {"employees"} or not isinstance(payload["employees"], list):
        raise HiBobRejected("HiBob unknown employee inventory schema")
    employees = payload["employees"]
    if not employees or len(employees) > maximum:
        raise HiBobRejected("HiBob employee inventory is empty or exceeds its bound")
    identities: list[str] = []
    for item in employees:
        employee = _object(item)
        if set(employee) != {"/root/id"}:
            raise HiBobRejected("HiBob employee inventory returned unexpected fields")
        wrapper = _object(employee["/root/id"])
        if set(wrapper) != {"value"} or not isinstance(wrapper["value"], str):
            raise HiBobRejected("HiBob employee inventory identity is malformed")
        identity = wrapper["value"]
        if not identity.isascii() or not identity.isdecimal() or len(identity) > 40:
            raise HiBobRejected("HiBob employee inventory identity is malformed")
        identities.append(identity)
    result = tuple(sorted(identities))
    if len(result) != len(set(result)):
        raise HiBobRejected("HiBob employee inventory contains duplicate identity")
    return result


class HiBobPersonV1(Contract):
    employee_id: EmployeeId
    fields: tuple[tuple[str, str | int | float | None], ...]


def normalize_people(
    authority: HiBobInstallationV1, raw: bytes, ids: tuple[str, ...]
) -> tuple[HiBobPersonV1, ...]:
    payload = _object(_json(raw))
    if set(payload) != {"employees"} or not isinstance(payload["employees"], list):
        raise HiBobRejected("HiBob unknown search schema")
    employees = payload["employees"]
    if len(employees) > len(ids):
        raise HiBobRejected("HiBob returned too many employees")
    selected = {"/" + field.id.replace(".", "/"): field for field in authority.selected_fields}
    people: dict[str, HiBobPersonV1] = {}
    for item in employees:
        employee = _object(item)
        # This first qualified profile accepts only machine slash keys. Other official shapes
        # remain raw, parked for qualification; never guess their field semantics.
        if set(employee) != set(selected):
            raise HiBobRejected("HiBob field omitted or unsupported employee shape")
        values: list[tuple[str, str | int | float | None]] = []
        for key, field in selected.items():
            wrapper = _object(employee[key])
            if set(wrapper) != {"value"}:
                raise HiBobRejected("HiBob unsupported field wrapper")
            value = wrapper["value"]
            if value is not None:
                expected = (int, float) if field.type == "number" else (str,)
                if type(value) not in expected or (isinstance(value, str) and len(value) > 16_384):
                    raise HiBobRejected("HiBob unsupported field value")
                if isinstance(value, float) and not math.isfinite(value):
                    raise HiBobRejected("HiBob non-finite numeric field")
                if field.type == "date":
                    try:
                        if (
                            not isinstance(value, str)
                            or date.fromisoformat(value).isoformat() != value
                        ):
                            raise ValueError
                    except ValueError as error:
                        raise HiBobRejected("HiBob invalid date field") from error
            if value is not None and not isinstance(value, (str, int, float)):
                raise HiBobRejected("HiBob unsupported scalar")
            values.append((field.id, value))
        identity = dict(values)["root.id"]
        if not isinstance(identity, str) or identity not in ids or identity in people:
            raise HiBobRejected("HiBob duplicate or unselected employee identity")
        people[identity] = HiBobPersonV1(employee_id=identity, fields=tuple(sorted(values)))
    if set(people) != set(ids):
        raise HiBobRejected("HiBob selected inventory is incomplete; absence is not deletion")
    return tuple(people[key] for key in sorted(people))


class HiBobCheckpointV1(Contract):
    authority_digest: Digest
    run_id: Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,80}$")]
    captured_at: AwareDatetime
    next_batch: Annotated[int, Field(ge=0)] = 0


class HiBobCheckpointStore(Protocol):
    def advance(self, previous: HiBobCheckpointV1, successor: HiBobCheckpointV1) -> None: ...


class HiBobNativeReadPort(Protocol):
    authority_digest: str

    def metadata(self) -> bytes: ...

    def people(self, authority: HiBobInstallationV1, ids: tuple[str, ...]) -> bytes: ...


class _Page(Contract):
    installation_generation: int
    raw_response: bytes
    raw_digest: str


class HiBobControlV1(Contract):
    schema_version: Literal["hibob-native-control-v1"] = "hibob-native-control-v1"
    authority_digest: Digest
    raw_digest: Digest
    raw_object_key: str
    tenant_id: Text
    source_instance_id: Text
    connector_installation_id: Text
    installation_generation: int
    required_compartments: frozenset[Text]
    disposition: Literal["metadata_verified", "selected_people_pending_canonical_mapping"]
    people: tuple[HiBobPersonV1, ...] = ()
    lifecycle_complete: Literal[False] = False
    company_identity_verified: Literal[False] = False


class HiBobStepV1(Contract):
    checkpoint: HiBobCheckpointV1
    custody: RawCustodyReceiptV3
    control: HiBobControlV1


def _batch(authority: HiBobInstallationV1, index: int) -> tuple[str, ...]:
    start = (index - 1) * authority.batch_size
    return authority.selected_employee_ids[start : start + authority.batch_size]


def _command(authority: HiBobInstallationV1, checkpoint: HiBobCheckpointV1) -> RawCaptureCommandV3:
    identity = f"{checkpoint.authority_digest}:{checkpoint.run_id}:{checkpoint.next_batch}"
    return RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(identity.encode()).hexdigest()[:32],
        captured_at=checkpoint.captured_at,
        ingress_kind="native_poll",
        resource_kind="hibob_metadata" if checkpoint.next_batch == 0 else "hibob_people",
        resource_id="selected-people",
        stream_name="fyralis.v1.raw.hibob",
    )


def hibob_capture_command_v1(
    authority: HiBobInstallationV1, checkpoint: HiBobCheckpointV1
) -> RawCaptureCommandV3:
    """Return the exact restart-stable command for one metadata or people batch."""

    return _command(authority, checkpoint)


def hibob_batch_ids_v1(
    authority: HiBobInstallationV1, batch_index: int
) -> tuple[str, ...]:
    """Return the selected employee IDs in one bounded production batch."""

    return _batch(authority, batch_index)


def replay_control(
    authority: HiBobInstallationV1,
    checkpoint: HiBobCheckpointV1,
    raw: bytes,
    *,
    expected_digest: str,
) -> HiBobControlV1:
    if checkpoint.authority_digest != authority_digest(authority):
        raise HiBobRejected("HiBob replay authority mismatch")
    if len(raw) > authority.http_limits.max_response_bytes:
        raise HiBobRejected("HiBob replay byte bound exceeded")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_digest:
        raise HiBobRejected("HiBob replay custody digest mismatch")
    if checkpoint.next_batch == 0:
        verify_metadata(authority, raw)
        people: tuple[HiBobPersonV1, ...] = ()
    else:
        ids = _batch(authority, checkpoint.next_batch)
        if not ids:
            raise HiBobRejected("HiBob batch exceeds selected scope")
        people = normalize_people(authority, raw, ids)
    return HiBobControlV1(
        authority_digest=checkpoint.authority_digest,
        raw_digest=digest,
        raw_object_key=raw_object_key_v3(_command(authority, checkpoint)),
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        required_compartments=authority.required_compartments,
        disposition="selected_people_pending_canonical_mapping"
        if checkpoint.next_batch
        else "metadata_verified",
        people=people,
    )


def capture_next(
    authority: HiBobInstallationV1,
    checkpoint: HiBobCheckpointV1,
    *,
    client: HiBobNativeReadPort,
    objects: RawObjectStore,
    reader: RawObjectReader,
    broker: RawBroker,
    checkpoints: HiBobCheckpointStore,
    current_authority: Callable[[], HiBobInstallationV1],
    canary: bool = False,
) -> HiBobStepV1:
    """Resume sealed objects before network; publish confirmed before checkpoint CAS."""
    digest = authority_digest(authority)
    if (
        (not authority.enabled and not canary)
        or digest != checkpoint.authority_digest
        or client.authority_digest != digest
    ):
        raise HiBobRejected("HiBob disabled or mismatched acquisition authority")
    if authority_digest(current_authority()) != digest:
        raise HiBobRejected("HiBob installation generation or scope changed")
    command = _command(authority, checkpoint)
    ids = _batch(authority, checkpoint.next_batch) if checkpoint.next_batch else ()
    if checkpoint.next_batch and not ids:
        raise HiBobRejected("HiBob selected run is already complete")
    if checkpoint.next_batch:
        metadata_checkpoint = checkpoint.model_copy(update={"next_batch": 0})
        metadata = reader.read(raw_object_key_v3(_command(authority, metadata_checkpoint)))
        verify_metadata(authority, metadata)
    try:
        raw = reader.read(raw_object_key_v3(command))
    except (KeyError, RawObjectMissing):
        raw = client.people(authority, ids) if checkpoint.next_batch else client.metadata()
    if len(raw) > authority.http_limits.max_response_bytes:
        raise HiBobRejected("HiBob raw byte bound exceeded")
    page = _Page(
        installation_generation=authority.installation_generation,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    receipt = capture_raw_page_v3(command, page, objects=objects, broker=broker)
    control = replay_control(authority, checkpoint, raw, expected_digest=receipt.page_digest)
    if authority_digest(current_authority()) != digest:
        raise HiBobRejected("HiBob authority changed before checkpoint")
    successor = checkpoint.model_copy(update={"next_batch": checkpoint.next_batch + 1})
    checkpoints.advance(checkpoint, successor)
    return HiBobStepV1(checkpoint=successor, custody=receipt, control=control)


def control_output(control: HiBobControlV1) -> NormalizationOutputV1:
    value = control.model_dump(mode="json")
    value["required_compartments"] = sorted(control.required_compartments)
    payload = _canonical(value)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.control.hibob",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


class HiBobRawNormalizerV1:
    """Exact trusted-run adapter for the shared custody -> control/DLQ delivery seam."""

    def __init__(
        self,
        authority: HiBobInstallationV1,
        checkpoint: HiBobCheckpointV1,
        *,
        producer_versions: ProducerVersionsV1,
    ) -> None:
        self.authority = authority
        self.checkpoint = checkpoint
        self.producer_versions = producer_versions

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        expected = _command(self.authority, self.checkpoint)
        if not isinstance(message, RawCaptureMessageV3) or any(
            getattr(message, name) != value for name, value in expected.model_dump().items()
        ):
            raise HiBobRejected("HiBob raw normalization authority mismatch")
        if delivery.stream_name != message.stream_name:
            raise HiBobRejected("HiBob raw delivery stream mismatch")
        control = replay_control(
            self.authority,
            self.checkpoint,
            raw_page,
            expected_digest=message.object_content_digest,
        )
        if control.raw_object_key != message.object_key:
            raise HiBobRejected("HiBob raw object identity mismatch")
        if not control.people:
            return (control_output(control),)
        return tuple(
            _profile_snapshot_output(
                self.authority,
                person,
                message,
                delivery,
                producer_versions=self.producer_versions,
            )
            for person in control.people
        )


def _profile_snapshot_output(
    authority: HiBobInstallationV1,
    person: HiBobPersonV1,
    message: RawCaptureMessageV3,
    delivery: RawDeliveryV1,
    *,
    producer_versions: ProducerVersionsV1,
) -> NormalizationOutputV1:
    if not authority.enabled:
        raise HiBobRejected("disabled HiBob authority cannot produce canonical candidates")
    if person.employee_id not in authority.selected_employee_ids:
        raise HiBobRejected("HiBob profile escaped selected canonical scope")
    content = _canonical({"fields": dict(person.fields)}).decode("utf-8")
    revision_key = hashlib.sha256(content.encode("utf-8")).hexdigest()
    trusted = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="hibob",
    )
    command = derive_evidence_append_command_assertion_v1(
        trusted,
        source_item_key=person.employee_id,
        revision_key=revision_key,
    )
    envelope = NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="hibob",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=message.object_key,
                raw_content_digest_algorithm="sha256",
                raw_content_digest=message.object_content_digest,
                raw_topic=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                ingress_kind=message.ingress_kind,
                delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
            ),
            producer_versions=producer_versions,
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=message.captured_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=person.employee_id,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=None,
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=DOCUMENT_EVIDENCE_KIND_V1,
                content=content,
                source_created_at=None,
                source_updated_at=None,
                author_locator=None,
                source_locator=f"hibob:employee:{person.employee_id}",
                access_assertion=AccessAssertionV1(
                    tenant_id=authority.tenant_id,
                    required_compartments=authority.required_compartments,
                ),
                attributes=(
                    ("hibob_authority_digest", authority_digest(authority)),
                    ("hibob_company_id", str(authority.company_id)),
                ),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="document_is_hibob_employee_profile",
                    object_kind="document",
                    reference_namespace="hibob.employee.id",
                    reference_value=person.employee_id,
                ),
            ),
        )
    )
    payload = serialize_normalized_envelope_v1(envelope)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.hibob",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=command.command_basis_digest,
        payload=payload,
    )
