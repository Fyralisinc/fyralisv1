"""Bounded official REST reads; raw custody and typed controls, never Evidence."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Literal, Protocol

from pydantic import AwareDatetime, Field, SecretStr, model_validator

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.miro.errors import MiroAcquisitionUnavailable
from fyralis.connectors.runtime.custody import RawBroker, RawObjectStore, capture_raw_page_v3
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

Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9_=-]{1,200}$")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Text = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Kind = Literal["context", "discovery", "board", "items", "done"]


class MiroRejected(ValueError):
    """Safe failure without provider content or credentials."""


class MiroInstallationV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Text
    installation_generation: Annotated[int, Field(ge=1)]
    team_id: Id
    user_id: Id
    credential_reference: Annotated[str, Field(pattern=r"^secret-ref:[A-Za-z0-9/_.-]{1,200}$")]
    scopes: tuple[Literal["boards:read"], ...] = ("boards:read",)
    selected_board_ids: Annotated[tuple[Id, ...], Field(max_length=100)] = ()
    required_compartments: Annotated[frozenset[Text], Field(min_length=1)]
    enabled: bool = False
    page_size: Annotated[int, Field(ge=10, le=50)] = 50
    maximum_pages: Annotated[int, Field(ge=1, le=1000)] = 100
    maximum_items: Annotated[int, Field(ge=1, le=50_000)] = 5000
    http_limits: SourceHttpLimitsV1 = SourceHttpLimitsV1(
        minimum_request_interval_milliseconds=1000,
    )

    @model_validator(mode="after")
    def scope(self) -> MiroInstallationV1:
        if self.selected_board_ids != tuple(sorted(set(self.selected_board_ids))):
            raise ValueError("Miro selected boards must be sorted and unique")
        if self.scopes != ("boards:read",):
            raise ValueError("Miro requires exactly boards:read")
        if not self.tenant_id.strip() or not self.source_instance_id.strip():
            raise ValueError("Miro authority identities cannot be blank")
        if self.http_limits.minimum_request_interval_milliseconds < 1000:
            raise ValueError("Miro requests require at least one second spacing")
        return self


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def authority_digest(authority: MiroInstallationV1) -> str:
    value = authority.model_dump(mode="json")
    value["required_compartments"] = sorted(authority.required_compartments)
    return hashlib.sha256(_canonical(value)).hexdigest()


def trusted_miro_authority_v1(authority: MiroInstallationV1) -> TrustedBoundedSourceAuthorityV1:
    if not authority.selected_board_ids:
        raise ValueError("Miro canonical authority requires selected boards")
    return TrustedBoundedSourceAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=authority.enabled,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="miro",
        ),
        authority_digest=authority_digest(authority),
        required_compartments=authority.required_compartments,
        allowed_primary_references=authority.selected_board_ids,
        scope_attributes=(("miro_team_id", authority.team_id),),
    )


class MiroCheckpointV1(Contract):
    authority_digest: Digest
    run_id: Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,80}$")]
    captured_at: AwareDatetime
    kind: Kind = "context"
    page_number: Annotated[int, Field(ge=0)] = 0
    board_index: Annotated[int, Field(ge=0)] = 0
    offset: Annotated[int, Field(ge=0)] = 0
    cursor: Annotated[str | None, Field(max_length=4096)] = None
    seen_cursor_digests: tuple[Digest, ...] = ()
    item_count: Annotated[int, Field(ge=0)] = 0
    board_item_count: Annotated[int, Field(ge=0)] = 0


class MiroReadPort(Protocol):
    authority_digest: str

    def read(self, checkpoint: MiroCheckpointV1) -> bytes: ...


class MiroReadOnlyClientV1:
    def __init__(
        self,
        authority: MiroInstallationV1,
        token: SecretStr,
        *,
        sleep: Callable[[float], None] = time.sleep,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    ) -> None:
        if not token.get_secret_value() or any(c.isspace() for c in token.get_secret_value()):
            raise MiroRejected("Miro token is malformed")
        self.authority = authority
        self.authority_digest = authority_digest(authority)
        self._http = SourceHttpClient(
            base_url="https://api.miro.com",
            credential=SourceRuntimeCredentialV1(secret=token),
            limits=authority.http_limits,
            request_budget=authority.maximum_pages * authority.http_limits.max_attempts,
            sleep=sleep,
            credential_refresh=credential_refresh,
        )

    def read(self, checkpoint: MiroCheckpointV1) -> bytes:
        _validate_checkpoint(self.authority, checkpoint)
        query: dict[str, str | int] = {}
        if checkpoint.kind == "context":
            path = "/v1/oauth-token"
        elif checkpoint.kind == "discovery":
            path = "/v2/boards"
            query = {
                "team_id": self.authority.team_id,
                "offset": checkpoint.offset,
                "limit": self.authority.page_size,
                "sort": "alphabetically",
            }
        else:
            board = self.authority.selected_board_ids[checkpoint.board_index]
            path = f"/v2/boards/{board}"
            if checkpoint.kind == "items":
                path += "/items"
                query = {"limit": self.authority.page_size}
                if checkpoint.cursor is not None:
                    query["cursor"] = checkpoint.cursor
        try:
            return self._http.get(path, query=query).raw
        except SourceHttpUnavailable as error:
            raise MiroAcquisitionUnavailable(
                "Miro read retry limit exhausted",
                retry_after_seconds=error.retry_after_seconds,
            ) from error


def build_runtime_client(
    authority: MiroInstallationV1,
    resolve_secret: Callable[[str], SecretStr],
) -> MiroReadOnlyClientV1 | None:
    """Disabled runtime does not resolve credentials or construct an HTTP client."""
    if not authority.enabled:
        return None
    return MiroReadOnlyClientV1(authority, resolve_secret(authority.credential_reference))


def _validate_checkpoint(authority: MiroInstallationV1, checkpoint: MiroCheckpointV1) -> None:
    if checkpoint.authority_digest != authority_digest(authority):
        raise MiroRejected("Miro checkpoint authority mismatch")
    if checkpoint.kind == "done":
        raise MiroRejected("Miro run already complete")
    if checkpoint.page_number >= authority.maximum_pages:
        raise MiroRejected("Miro page budget exhausted; start an explicitly bounded new run")
    if checkpoint.kind in {"board", "items"} and checkpoint.board_index >= len(
        authority.selected_board_ids
    ):
        raise MiroRejected("Miro board checkpoint exceeds selected scope")
    if checkpoint.kind == "context" and checkpoint.page_number != 0:
        raise MiroRejected("Miro invalid context checkpoint")


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise MiroRejected("Miro expected JSON object")
    return value


def _json(raw: bytes) -> dict[str, object]:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise MiroRejected("Miro duplicate JSON field")
            result[key] = value
        return result

    def constant(_: str) -> object:
        raise MiroRejected("Miro non-finite JSON number")

    try:
        return _object(json.loads(raw, object_pairs_hook=pairs, parse_constant=constant))
    except (ValueError, UnicodeDecodeError, RecursionError) as error:
        raise MiroRejected("Miro malformed JSON") from error


def _id(value: object) -> str:
    import re

    if not isinstance(value, str) or re.fullmatch(r"[A-Za-z0-9_=-]{1,200}", value) is None:
        raise MiroRejected("Miro invalid resource identity")
    return value


def verify_context(authority: MiroInstallationV1, raw: bytes) -> None:
    payload = _json(raw)
    if (
        _object(payload.get("team")).get("id") != authority.team_id
        or _object(payload.get("user")).get("id") != authority.user_id
        or payload.get("scopes") != ["boards:read"]
    ):
        raise MiroRejected("Miro token team/user/read-only scope mismatch; correct the grant")


class MiroControlV1(Contract):
    schema_version: Literal["miro-native-control-v1"] = "miro-native-control-v1"
    authority_digest: Digest
    raw_digest: Digest
    raw_object_key: Text
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Text
    installation_generation: int
    team_id: Id
    board_id: Id | None
    required_compartments: frozenset[Text]
    disposition: Literal["context_verified", "visible_board_inventory", "pending_canonical_mapping"]
    resource_ids: tuple[Id, ...]
    lifecycle_complete: Literal[False] = False
    absence_is_deletion: Literal[False] = False
    webhooks_supported: Literal[False] = False


class MiroPageResultV1(Contract):
    checkpoint: MiroCheckpointV1
    control: MiroControlV1


class MiroStepV1(MiroPageResultV1):
    custody: RawCustodyReceiptV3


class MiroCheckpointStore(Protocol):
    def advance(self, previous: MiroCheckpointV1, successor: MiroCheckpointV1) -> None: ...


class _Page(Contract):
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def _command(authority: MiroInstallationV1, checkpoint: MiroCheckpointV1) -> RawCaptureCommandV3:
    identity = miro_checkpoint_resource_id_v1(checkpoint)
    return RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=identity[:32],
        captured_at=checkpoint.captured_at,
        ingress_kind="native_poll",
        resource_kind=f"miro_{checkpoint.kind}",
        resource_id=identity,
        stream_name="fyralis.v1.raw.miro",
    )


def miro_checkpoint_resource_id_v1(checkpoint: MiroCheckpointV1) -> str:
    return hashlib.sha256(_canonical(checkpoint.model_dump(mode="json"))).hexdigest()


def replay_control(
    authority: MiroInstallationV1,
    checkpoint: MiroCheckpointV1,
    raw: bytes,
    *,
    expected_digest: str,
) -> MiroPageResultV1:
    """Credential-free interpretation: unknown item semantics stay exclusively in raw custody."""
    _validate_checkpoint(authority, checkpoint)
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) > authority.http_limits.max_response_bytes or digest != expected_digest:
        raise MiroRejected("Miro raw bound or custody digest mismatch")
    payload = _json(raw)
    updates: dict[str, object] = {"page_number": checkpoint.page_number + 1}
    board_id = None
    ids: tuple[str, ...] = ()
    disposition: Literal["context_verified", "visible_board_inventory", "pending_canonical_mapping"]
    disposition = "pending_canonical_mapping"
    if checkpoint.kind == "context":
        verify_context(authority, raw)
        disposition = "context_verified"
        updates["kind"] = "discovery"
    elif checkpoint.kind == "board":
        board_id = authority.selected_board_ids[checkpoint.board_index]
        if (
            payload.get("id") != board_id
            or _object(payload.get("team")).get("id") != authority.team_id
        ):
            raise MiroRejected("Miro board escaped selected team/board scope")
        ids = (board_id,)
        updates["kind"] = "items"
    else:
        data = payload.get("data")
        if not isinstance(data, list) or len(data) > authority.page_size:
            raise MiroRejected("Miro invalid or oversized collection")
        records = [_object(item) for item in data]
        ids = tuple(sorted({_id(item.get("id")) for item in records}))
        count = checkpoint.item_count + len(data)
        if count > authority.maximum_items:
            raise MiroRejected("Miro item budget exhausted")
        updates["item_count"] = count
        if payload.get("size") != len(data) or type(payload.get("size")) is not int:
            raise MiroRejected("Miro collection size mismatch")
        if checkpoint.kind == "discovery":
            disposition = "visible_board_inventory"
            if any(_object(item.get("team")).get("id") != authority.team_id for item in records):
                raise MiroRejected("Miro inventory escaped selected team")
            total = payload.get("total")
            if type(total) is not int or total < checkpoint.offset + len(data):
                raise MiroRejected("Miro invalid board inventory total")
            if (
                payload.get("offset") != checkpoint.offset
                or payload.get("limit") != authority.page_size
            ):
                raise MiroRejected("Miro inventory pagination mismatch")
            if checkpoint.offset + len(data) < total:
                if not data:
                    raise MiroRejected("Miro inventory made no progress")
                updates["offset"] = checkpoint.offset + len(data)
            else:
                updates.update(kind="board" if authority.selected_board_ids else "done", offset=0)
        else:
            board_id = authority.selected_board_ids[checkpoint.board_index]
            board_count = checkpoint.board_item_count + len(data)
            updates["board_item_count"] = board_count
            cursor = payload.get("cursor")
            if cursor is not None:
                if not isinstance(cursor, str) or not 1 <= len(cursor) <= 4096 or not data:
                    raise MiroRejected("Miro invalid item cursor")
                cursor_digest = hashlib.sha256(cursor.encode()).hexdigest()
                if cursor_digest in checkpoint.seen_cursor_digests:
                    raise MiroRejected("Miro repeated item cursor; reconcile in a new run")
                updates.update(
                    cursor=cursor,
                    seen_cursor_digests=(
                        *checkpoint.seen_cursor_digests,
                        cursor_digest,
                    ),
                )
            else:
                links = payload.get("links")
                if links is not None and _object(links).get("next"):
                    raise MiroRejected("Miro next link without supported cursor")
                total = payload.get("total")
                if total is not None and (type(total) is not int or total > board_count):
                    raise MiroRejected("Miro incomplete item pagination; reconcile in a new run")
                index = checkpoint.board_index + 1
                updates.update(
                    kind="board" if index < len(authority.selected_board_ids) else "done",
                    board_index=index,
                    cursor=None,
                    seen_cursor_digests=(),
                    board_item_count=0,
                )
    successor = MiroCheckpointV1.model_validate({**checkpoint.model_dump(), **updates})
    control = MiroControlV1(
        authority_digest=checkpoint.authority_digest,
        raw_digest=digest,
        raw_object_key=raw_object_key_v3(_command(authority, checkpoint)),
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        team_id=authority.team_id,
        board_id=board_id,
        required_compartments=authority.required_compartments,
        disposition=disposition,
        resource_ids=ids,
    )
    return MiroPageResultV1(checkpoint=successor, control=control)


def capture_next(
    authority: MiroInstallationV1,
    checkpoint: MiroCheckpointV1,
    *,
    client: MiroReadPort,
    objects: RawObjectStore,
    reader: RawObjectReader,
    broker: RawBroker,
    checkpoints: MiroCheckpointStore,
    current_authority: Callable[[], MiroInstallationV1],
    canary: bool = False,
) -> MiroStepV1:
    _validate_checkpoint(authority, checkpoint)
    digest = authority_digest(authority)
    if (not authority.enabled and not canary) or client.authority_digest != digest:
        raise MiroRejected("Miro installation disabled or client authority mismatch")
    if canary and (
        authority.enabled
        or authority.maximum_pages > 1000
        or not 1 <= len(authority.selected_board_ids) <= 100
    ):
        raise MiroRejected(
            "Miro canary requires disabled explicit board scope within production bounds"
        )
    if authority_digest(current_authority()) != digest:
        raise MiroRejected("Miro current authority changed")
    if checkpoint.kind != "context":
        initial = MiroCheckpointV1(
            authority_digest=digest, run_id=checkpoint.run_id, captured_at=checkpoint.captured_at
        )
        verify_context(authority, reader.read(raw_object_key_v3(_command(authority, initial))))
    command = _command(authority, checkpoint)
    try:
        raw = reader.read(raw_object_key_v3(command))
    except (KeyError, RawObjectMissing):
        raw = client.read(checkpoint)
    if len(raw) > authority.http_limits.max_response_bytes:
        raise MiroRejected("Miro raw byte bound exceeded")
    receipt = capture_raw_page_v3(
        command,
        _Page(
            installation_generation=authority.installation_generation,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        objects=objects,
        broker=broker,
    )
    result = replay_control(authority, checkpoint, raw, expected_digest=receipt.page_digest)
    if authority_digest(current_authority()) != digest:
        raise MiroRejected("Miro authority changed before checkpoint")
    checkpoints.advance(checkpoint, result.checkpoint)
    return MiroStepV1(**result.model_dump(), custody=receipt)


def control_output(control: MiroControlV1) -> NormalizationOutputV1:
    value = control.model_dump(mode="json")
    value["required_compartments"] = sorted(control.required_compartments)
    payload = _canonical(value)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.control.miro",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


def _candidate_records(
    checkpoint: MiroCheckpointV1,
    raw: bytes,
    *,
    board_id: str,
) -> tuple[tuple[str, str, str], ...]:
    return miro_snapshot_content_v1(raw, kind=checkpoint.kind, board_id=board_id)


def miro_snapshot_content_v1(
    raw: bytes,
    *,
    kind: Kind,
    board_id: str,
) -> tuple[tuple[str, str, str], ...]:
    """Pure content projection used by native normalization and disabled previews.

    This parser supplies no authority, checkpoint progress, publication or eligibility.
    """
    payload = _json(raw)
    if kind == "board":
        board_id = _id(payload.get("id"))
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 4096:
            return ()
        return ((f"miro:board:{board_id}", board_id, f"Miro board\nName: {name}"),)
    if kind != "items":
        return ()
    data = payload.get("data")
    if not isinstance(data, list):
        return ()
    records: dict[str, tuple[str, str, str]] = {}
    for value in data:
        item = _object(value)
        item_id = _id(item.get("id"))
        item_type = item.get("type")
        item_data = item.get("data")
        if (
            not isinstance(item_type, str)
            or not item_type.strip()
            or len(item_type) > 200
            or not isinstance(item_data, dict)
        ):
            continue
        content = f"Miro board item\nType: {item_type}\nData: {_canonical(item_data).decode()}"
        record = (f"miro:board:{board_id}:item:{item_id}", item_id, content)
        if item_id in records and records[item_id] != record:
            raise MiroRejected("Miro conflicting duplicate item")
        records[item_id] = record
    return tuple(records[item_id] for item_id in sorted(records))


def _evidence_output(
    authority: MiroInstallationV1,
    checkpoint: MiroCheckpointV1,
    source_item_key: str,
    resource_id: str,
    content: str,
    *,
    message: RawCaptureMessageV3,
    delivery: RawDeliveryV1,
    modified_at: datetime | None = None,
) -> NormalizationOutputV1:
    if not authority.enabled or checkpoint.kind not in {"board", "items"}:
        raise MiroRejected("Miro canonical candidates require active selected-board authority")
    board_id = authority.selected_board_ids[checkpoint.board_index]
    semantic_digest = hashlib.sha256(
        _canonical(
            {
                "board_id": board_id,
                "content": content,
                "resource_id": resource_id,
                "source_item_key": source_item_key,
            }
        )
    ).hexdigest()
    provider_order = (
        None
        if modified_at is None
        else int(modified_at.timestamp()) * 1_000_000 + modified_at.microsecond
    )
    revision_key = (
        f"miro-native-v1:{semantic_digest}"
        if provider_order is None
        else f"miro-native-v2:{provider_order}:{semantic_digest}"
    )
    installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="miro",
    )
    command = derive_evidence_append_command_assertion_v1(
        installation,
        source_item_key=source_item_key,
        revision_key=revision_key,
    )
    is_board = checkpoint.kind == "board"
    envelope = NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="miro",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=message.object_key,
                raw_content_digest_algorithm="sha256",
                raw_content_digest=message.object_content_digest,
                raw_topic=message.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                ingress_kind=message.ingress_kind,
                delivery_id=None,
            ),
            producer_versions=ProducerVersionsV1(
                connector_version="miro-native-v1",
                parser_version="miro-rest-v1",
                normalizer_version="miro-evidence-v1"
                if modified_at is None
                else "miro-evidence-v2",
            ),
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=message.captured_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=provider_order,
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=DOCUMENT_EVIDENCE_KIND_V1,
                content=content,
                source_created_at=None,
                source_updated_at=modified_at,
                author_locator=None,
                source_locator=f"https://miro.com/app/board/{board_id}/",
                access_assertion=AccessAssertionV1(
                    tenant_id=authority.tenant_id,
                    required_compartments=authority.required_compartments,
                ),
                attributes=(
                    ("ingestion_access_mode", "miro_installation_compartments_v1"),
                    ("miro_authority_digest", authority_digest(authority)),
                    ("miro_board_id", board_id),
                    ("miro_resource_id", resource_id),
                    ("miro_team_id", authority.team_id),
                ),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship=(
                        "board_is_miro_board" if is_board else "item_belongs_to_miro_board"
                    ),
                    object_kind="other",
                    reference_namespace="miro.board.id",
                    reference_value=board_id,
                ),
            ),
        )
    )
    payload = serialize_normalized_envelope_v1(envelope)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.miro",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


class MiroRawNormalizerV1:
    def __init__(self, authority: MiroInstallationV1, checkpoint: MiroCheckpointV1) -> None:
        self.authority = authority
        self.checkpoint = checkpoint

    def _snapshot_output(
        self,
        source_item_key: str,
        resource_id: str,
        content: str,
        *,
        message: RawCaptureMessageV3,
        delivery: RawDeliveryV1,
        raw_page: bytes,
    ) -> NormalizationOutputV1:
        return _evidence_output(
            self.authority,
            self.checkpoint,
            source_item_key,
            resource_id,
            content,
            message=message,
            delivery=delivery,
        )

    def __call__(
        self,
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        command = _command(self.authority, self.checkpoint)
        if (
            not isinstance(message, RawCaptureMessageV3)
            or any(getattr(message, key) != value for key, value in command.model_dump().items())
            or delivery.stream_name != message.stream_name
        ):
            raise MiroRejected("Miro normalization authority or stream mismatch")
        result = replay_control(
            self.authority, self.checkpoint, raw_page, expected_digest=message.object_content_digest
        )
        if result.control.raw_object_key != message.object_key:
            raise MiroRejected("Miro normalization object mismatch")
        candidates = (
            tuple(
                self._snapshot_output(
                    source_item_key,
                    resource_id,
                    content,
                    message=message,
                    delivery=delivery,
                    raw_page=raw_page,
                )
                for source_item_key, resource_id, content in _candidate_records(
                    self.checkpoint,
                    raw_page,
                    board_id=self.authority.selected_board_ids[self.checkpoint.board_index],
                )
            )
            if self.authority.enabled and self.checkpoint.kind in {"board", "items"}
            else ()
        )
        return (*candidates, control_output(result.control))


def _provider_modified_at_v2(
    raw: bytes,
    checkpoint: MiroCheckpointV1,
    resource_id: str,
) -> datetime:
    return miro_provider_modified_at_v2(raw, kind=checkpoint.kind, resource_id=resource_id)


def miro_provider_modified_at_v2(raw: bytes, *, kind: Kind, resource_id: str) -> datetime:
    """Pure provider revision parsing shared by current snapshots and disabled previews."""
    # REST Board and item models carry optional modifiedAt. Absence cannot establish total order.
    # https://github.com/miroapp/api-clients/tree/main/packages/miro-api/model
    payload = _json(raw)
    if kind == "board":
        record = payload
    else:
        records = payload.get("data")
        if not isinstance(records, list):
            raise MiroRejected("Miro V2 snapshot requires its exact item response")
        matches = [
            item for item in records if isinstance(item, dict) and item.get("id") == resource_id
        ]
        if len(matches) != 1:
            raise MiroRejected("Miro V2 snapshot item identity is ambiguous")
        record = matches[0]
    value = record.get("modifiedAt")
    try:
        if not isinstance(value, str) or "T" not in value:
            raise ValueError("provider timestamp required")
        modified = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if modified.tzinfo is None or modified.utcoffset() is None:
            raise ValueError("provider timezone required")
    except ValueError:
        raise MiroRejected(
            "Miro snapshot needs a valid provider modifiedAt. Review this board/item response "
            "and retry a fresh canary; acquisition time is not a provider revision."
        ) from None
    return modified.astimezone(UTC)


class MiroRawNormalizerV2(MiroRawNormalizerV1):
    """Current writer: provider-ordered snapshots; explicit V1 remains historical replay only."""

    def _snapshot_output(
        self,
        source_item_key: str,
        resource_id: str,
        content: str,
        *,
        message: RawCaptureMessageV3,
        delivery: RawDeliveryV1,
        raw_page: bytes,
    ) -> NormalizationOutputV1:
        return _evidence_output(
            self.authority,
            self.checkpoint,
            source_item_key,
            resource_id,
            content,
            message=message,
            delivery=delivery,
            modified_at=miro_provider_modified_at_v2(
                raw_page, kind=self.checkpoint.kind, resource_id=resource_id
            ),
        )


class MiroCanaryReceiptV1(Contract):
    authority_digest: Digest
    completed_checkpoint: MiroCheckpointV1
    raw_digests: tuple[Digest, ...]


def _run_canary(
    authority: MiroInstallationV1,
    checkpoint: MiroCheckpointV1,
    *,
    client: MiroReadPort,
    objects: RawObjectStore,
    reader: RawObjectReader,
    broker: RawBroker,
    checkpoints: MiroCheckpointStore,
    current_authority: Callable[[], MiroInstallationV1],
    validate_versions: bool,
) -> MiroCanaryReceiptV1:
    if checkpoint.kind != "context":
        raise MiroRejected("Miro canary must start with token verification")
    digests: list[str] = []
    while True:
        result = capture_next(
            authority,
            checkpoint,
            client=client,
            objects=objects,
            reader=reader,
            broker=broker,
            checkpoints=checkpoints,
            current_authority=current_authority,
            canary=True,
        )
        if validate_versions and checkpoint.kind in {"board", "items"}:
            raw = reader.read(result.custody.object_receipt.object_key)
            for _, resource_id, _ in _candidate_records(
                checkpoint, raw, board_id=authority.selected_board_ids[checkpoint.board_index]
            ):
                _provider_modified_at_v2(raw, checkpoint, resource_id)
        digests.append(result.custody.page_digest)
        checkpoint = result.checkpoint
        if checkpoint.kind == "done":
            break
    return MiroCanaryReceiptV1(
        authority_digest=authority_digest(authority),
        completed_checkpoint=checkpoint,
        raw_digests=tuple(digests),
    )


def run_canary(
    authority: MiroInstallationV1,
    checkpoint: MiroCheckpointV1,
    *,
    client: MiroReadPort,
    objects: RawObjectStore,
    reader: RawObjectReader,
    broker: RawBroker,
    checkpoints: MiroCheckpointStore,
    current_authority: Callable[[], MiroInstallationV1],
) -> MiroCanaryReceiptV1:
    return _run_canary(
        authority,
        checkpoint,
        client=client,
        objects=objects,
        reader=reader,
        broker=broker,
        checkpoints=checkpoints,
        current_authority=current_authority,
        validate_versions=False,
    )


def run_canary_v2(
    authority: MiroInstallationV1,
    checkpoint: MiroCheckpointV1,
    *,
    client: MiroReadPort,
    objects: RawObjectStore,
    reader: RawObjectReader,
    broker: RawBroker,
    checkpoints: MiroCheckpointStore,
    current_authority: Callable[[], MiroInstallationV1],
) -> MiroCanaryReceiptV1:
    return _run_canary(
        authority,
        checkpoint,
        client=client,
        objects=objects,
        reader=reader,
        broker=broker,
        checkpoints=checkpoints,
        current_authority=current_authority,
        validate_versions=True,
    )


def activate(
    authority: MiroInstallationV1,
    receipt: MiroCanaryReceiptV1,
    *,
    explicitly_approved: bool,
    production_maximum_pages: int = 1000,
) -> MiroInstallationV1:
    if (
        not explicitly_approved
        or authority.enabled
        or receipt.authority_digest != authority_digest(authority)
        or receipt.completed_checkpoint.authority_digest != receipt.authority_digest
        or receipt.completed_checkpoint.kind != "done"
        or len(receipt.raw_digests) != receipt.completed_checkpoint.page_number
        or len(receipt.raw_digests) < 4
    ):
        raise MiroRejected("Miro activation needs explicit approval and matching completed canary")
    if not 11 <= production_maximum_pages <= 1000:
        raise MiroRejected("Miro production page bound must exceed the canary and remain bounded")
    return authority.model_copy(update={"enabled": True, "maximum_pages": production_maximum_pages})


def reject_webhook() -> None:
    raise MiroRejected(
        "Miro experimental webhooks retired 2025-12-05; use bounded REST reconciliation"
    )
