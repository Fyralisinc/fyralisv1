from __future__ import annotations

import hashlib
import hmac
import json
from typing import Annotated, Literal, cast

from pydantic import Field, model_validator

from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .types import (
    FirefliesInstallationConfigV1,
    FirefliesMeetingDossierV1,
    FirefliesTranscriptDiscoveryV1,
    fireflies_authority_digest_v1,
)

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
WebhookEvent = Literal["meeting.transcribed", "meeting.summarized", "meeting.bot_joined"]
HydrationTrigger = Literal["poll", "meeting.transcribed", "meeting.summarized"]
WebhookDisposition = Literal["hydrate", "duplicate", "stale", "ignored"]
RevisionDisposition = Literal[
    "new",
    "duplicate",
    "stale",
    "conflict",
    "transcript_changed",
    "analysis_changed",
    "metadata_changed",
]


class FirefliesWebhookEventV2(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    event: WebhookEvent
    meeting_id: NonBlank
    delivery_timestamp_milliseconds: Annotated[int, Field(ge=0)]
    client_reference_id: str | None
    reprocessed_at_milliseconds: Annotated[int, Field(ge=0)] | None
    raw_body: bytes
    body_digest: Sha256Hex
    event_identity_digest: Sha256Hex

    @model_validator(mode="after")
    def identity_digest_matches(self) -> FirefliesWebhookEventV2:
        if hashlib.sha256(self.raw_body).hexdigest() != self.body_digest:
            raise ValueError("Fireflies webhook body digest does not match")
        if self.event_identity_digest != _event_identity_digest(self):
            raise ValueError("Fireflies webhook event identity digest does not match")
        return self


class FirefliesWebhookCursorV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    event: WebhookEvent
    meeting_id: NonBlank
    initial_seen: bool
    latest_reprocessed_at_milliseconds: Annotated[int, Field(ge=0)] | None


class FirefliesWebhookDispositionV1(Contract):
    event: FirefliesWebhookEventV2
    disposition: WebhookDisposition
    cursor: FirefliesWebhookCursorV1 | None


class FirefliesHydrationPlanItemV1(Contract):
    transcript_id: NonBlank
    discovered_created_at_milliseconds: Annotated[int, Field(ge=0)] | None
    triggers: tuple[HydrationTrigger, ...]

    @model_validator(mode="after")
    def triggers_are_nonempty_unique_and_sorted(self) -> FirefliesHydrationPlanItemV1:
        if not self.triggers or tuple(sorted(set(self.triggers))) != self.triggers:
            raise ValueError("Fireflies hydration triggers must be nonempty, unique and sorted")
        return self


class FirefliesMeetingRevisionHeadV1(Contract):
    transcript_id: NonBlank
    reprocessed_at_milliseconds: Annotated[int, Field(ge=0)] | None
    transcript_revision_digest: Sha256Hex
    analysis_revision_digest: Sha256Hex | None
    dossier_digest: Sha256Hex

    @classmethod
    def from_dossier(
        cls,
        dossier: FirefliesMeetingDossierV1,
        *,
        reprocessed_at_milliseconds: int | None,
    ) -> FirefliesMeetingRevisionHeadV1:
        value = _dossier(dossier)
        return cls(
            transcript_id=value.transcript_id,
            reprocessed_at_milliseconds=reprocessed_at_milliseconds,
            transcript_revision_digest=value.transcript_revision_digest,
            analysis_revision_digest=value.analysis_revision_digest,
            dossier_digest=value.dossier_digest,
        )


class FirefliesMeetingRevisionDecisionV1(Contract):
    disposition: RevisionDisposition
    current: FirefliesMeetingRevisionHeadV1 | None
    candidate: FirefliesMeetingRevisionHeadV1


def verify_fireflies_webhook_v2(
    configuration: FirefliesInstallationConfigV1,
    raw_body: bytes,
    signature: str,
    signing_secret: SourceRuntimeCredentialV1,
) -> FirefliesWebhookEventV2:
    """Verify exact request bytes before parsing one strict Fireflies Webhooks V2 event."""

    authority = _configuration(configuration)
    if type(raw_body) is not bytes:
        raise TypeError("Fireflies webhook body must be exact bytes")
    if type(signing_secret) is not SourceRuntimeCredentialV1:
        raise TypeError("Fireflies webhook signing secret must be an exact runtime credential")
    if not authority.enabled or not authority.webhook_enabled:
        raise ValueError("Fireflies webhook is disabled")
    if authority.webhook_signing_secret_reference is None:
        raise ValueError("Fireflies webhook signing-secret reference is missing")
    expected = (
        "sha256="
        + hmac.new(
            signing_secret.secret.get_secret_value().encode(), raw_body, hashlib.sha256
        ).hexdigest()
    )
    if (
        type(signature) is not str
        or len(signature) != 71
        or not signature.startswith("sha256=")
        or not hmac.compare_digest(expected, signature)
    ):
        raise ValueError("Fireflies webhook signature is invalid")
    try:
        payload = json.loads(raw_body, object_pairs_hook=_unique_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Fireflies webhook schema is invalid") from error
    required = {"event", "timestamp", "meeting_id"}
    optional = {"client_reference_id", "reprocessed_at"}
    if (
        type(payload) is not dict
        or not required <= set(payload)
        or not set(payload) <= (required | optional)
    ):
        raise ValueError("Fireflies webhook schema is invalid")
    event = payload["event"]
    meeting_id = payload["meeting_id"]
    timestamp = payload["timestamp"]
    client_reference_id = payload.get("client_reference_id")
    reprocessed_at = payload.get("reprocessed_at")
    if event not in {"meeting.transcribed", "meeting.summarized", "meeting.bot_joined"}:
        raise ValueError("Fireflies webhook schema is invalid")
    if type(meeting_id) is not str or not meeting_id.strip() or len(meeting_id) > 4096:
        raise ValueError("Fireflies webhook schema is invalid")
    if type(timestamp) is not int or timestamp < 0:
        raise ValueError("Fireflies webhook schema is invalid")
    if client_reference_id is not None and (
        type(client_reference_id) is not str
        or not client_reference_id.strip()
        or len(client_reference_id) > 4096
    ):
        raise ValueError("Fireflies webhook schema is invalid")
    if reprocessed_at is not None and (type(reprocessed_at) is not int or reprocessed_at < 0):
        raise ValueError("Fireflies webhook schema is invalid")
    values = {
        "tenant_id": authority.tenant_id,
        "source_instance_id": authority.source_instance_id,
        "connector_installation_id": authority.connector_installation_id,
        "installation_generation": authority.installation_generation,
        "authority_digest": fireflies_webhook_authority_digest_v1(authority),
        "event": event,
        "meeting_id": meeting_id,
        "delivery_timestamp_milliseconds": timestamp,
        "client_reference_id": client_reference_id,
        "reprocessed_at_milliseconds": reprocessed_at,
        "raw_body": raw_body,
        "body_digest": hashlib.sha256(raw_body).hexdigest(),
    }
    identity = {
        key: values[key]
        for key in (
            "tenant_id",
            "source_instance_id",
            "connector_installation_id",
            "installation_generation",
            "event",
            "meeting_id",
            "client_reference_id",
            "reprocessed_at_milliseconds",
        )
    }
    return FirefliesWebhookEventV2(
        **values,
        event_identity_digest=_digest(identity),
    )


def classify_fireflies_webhook_v2(
    event: FirefliesWebhookEventV2,
    cursor: FirefliesWebhookCursorV1 | None,
) -> FirefliesWebhookDispositionV1:
    value = _event(event)
    if value.event == "meeting.bot_joined":
        return FirefliesWebhookDispositionV1(event=value, disposition="ignored", cursor=None)
    prior = None if cursor is None else _cursor(cursor)
    if prior is not None:
        if (
            prior.tenant_id != value.tenant_id
            or prior.source_instance_id != value.source_instance_id
            or prior.connector_installation_id != value.connector_installation_id
            or prior.installation_generation != value.installation_generation
            or prior.authority_digest != value.authority_digest
        ):
            raise ValueError("Fireflies webhook cursor generation or authority differs")
        if prior.event != value.event or prior.meeting_id != value.meeting_id:
            raise ValueError("Fireflies webhook cursor identity differs")
    marker = value.reprocessed_at_milliseconds
    if prior is None:
        return FirefliesWebhookDispositionV1(
            event=value,
            disposition="hydrate",
            cursor=_next_cursor(value, initial_seen=marker is None, marker=marker),
        )
    if marker is None:
        disposition: WebhookDisposition = (
            "stale" if prior.latest_reprocessed_at_milliseconds is not None else "duplicate"
        )
        return FirefliesWebhookDispositionV1(event=value, disposition=disposition, cursor=prior)
    previous_marker = prior.latest_reprocessed_at_milliseconds
    if previous_marker is not None and marker <= previous_marker:
        return FirefliesWebhookDispositionV1(
            event=value,
            disposition="duplicate" if marker == previous_marker else "stale",
            cursor=prior,
        )
    return FirefliesWebhookDispositionV1(
        event=value,
        disposition="hydrate",
        cursor=_next_cursor(value, initial_seen=prior.initial_seen, marker=marker),
    )


def fireflies_webhook_authority_digest_v1(
    configuration: FirefliesInstallationConfigV1,
) -> str:
    """Bind webhook behavior without changing the published FF1 acquisition digest."""

    authority = _configuration(configuration)
    return _digest(
        {
            "base_authority_digest": fireflies_authority_digest_v1(authority),
            "webhook_enabled": authority.webhook_enabled,
            "webhook_resend_on_change": authority.webhook_resend_on_change,
            "webhook_signing_secret_reference": (
                None
                if authority.webhook_signing_secret_reference is None
                else authority.webhook_signing_secret_reference.model_dump(mode="json")
            ),
        }
    )


def plan_fireflies_hydrations_v1(
    discovery: FirefliesTranscriptDiscoveryV1,
    webhooks: tuple[FirefliesWebhookDispositionV1, ...],
) -> tuple[FirefliesHydrationPlanItemV1, ...]:
    if type(discovery) is not FirefliesTranscriptDiscoveryV1:
        raise TypeError("Fireflies hydration planning requires an exact discovery")
    polled = FirefliesTranscriptDiscoveryV1.model_validate(
        discovery.model_dump(mode="python"), strict=True
    )
    candidates: dict[str, tuple[int | None, set[str]]] = {
        item.transcript_id: (item.created_at_milliseconds, {"poll"}) for item in polled.transcripts
    }
    for raw in webhooks:
        if type(raw) is not FirefliesWebhookDispositionV1:
            raise TypeError("Fireflies hydration planning requires exact webhook dispositions")
        item = FirefliesWebhookDispositionV1.model_validate(
            raw.model_dump(mode="python"), strict=True
        )
        if item.disposition != "hydrate" or item.event.event == "meeting.bot_joined":
            continue
        created, triggers = candidates.setdefault(item.event.meeting_id, (None, set()))
        triggers.add(item.event.event)
        candidates[item.event.meeting_id] = (created, triggers)
    return tuple(
        FirefliesHydrationPlanItemV1(
            transcript_id=transcript_id,
            discovered_created_at_milliseconds=created,
            triggers=cast(tuple[HydrationTrigger, ...], tuple(sorted(triggers))),
        )
        for transcript_id, (created, triggers) in sorted(candidates.items())
    )


def classify_fireflies_meeting_revision_v1(
    current: FirefliesMeetingRevisionHeadV1 | None,
    dossier: FirefliesMeetingDossierV1,
    *,
    reprocessed_at_milliseconds: int | None,
) -> FirefliesMeetingRevisionDecisionV1:
    candidate = FirefliesMeetingRevisionHeadV1.from_dossier(
        dossier,
        reprocessed_at_milliseconds=reprocessed_at_milliseconds,
    )
    prior = None
    if current is not None:
        if type(current) is not FirefliesMeetingRevisionHeadV1:
            raise TypeError("Fireflies revision comparison requires an exact current head")
        prior = FirefliesMeetingRevisionHeadV1.model_validate(
            current.model_dump(mode="python"), strict=True
        )
    if prior is None:
        return FirefliesMeetingRevisionDecisionV1(
            disposition="new", current=None, candidate=candidate
        )
    if prior.transcript_id != candidate.transcript_id:
        raise ValueError("Fireflies meeting revision transcript differs")
    previous_marker = prior.reprocessed_at_milliseconds
    marker = candidate.reprocessed_at_milliseconds
    same_semantics = (
        prior.transcript_revision_digest == candidate.transcript_revision_digest
        and prior.analysis_revision_digest == candidate.analysis_revision_digest
        and prior.dossier_digest == candidate.dossier_digest
    )
    disposition: RevisionDisposition
    if marker is not None and previous_marker is not None:
        if marker < previous_marker:
            disposition = "stale"
        elif marker == previous_marker:
            disposition = "duplicate" if same_semantics else "conflict"
        else:
            disposition = _changed_disposition(prior, candidate)
    elif marker is None and previous_marker is not None:
        disposition = "duplicate" if same_semantics else "conflict"
    else:
        disposition = "duplicate" if same_semantics else _changed_disposition(prior, candidate)
    return FirefliesMeetingRevisionDecisionV1(
        disposition=disposition,
        current=prior,
        candidate=candidate,
    )


def _changed_disposition(
    current: FirefliesMeetingRevisionHeadV1,
    candidate: FirefliesMeetingRevisionHeadV1,
) -> Literal["duplicate", "transcript_changed", "analysis_changed", "metadata_changed"]:
    if current.transcript_revision_digest != candidate.transcript_revision_digest:
        return "transcript_changed"
    if current.analysis_revision_digest != candidate.analysis_revision_digest:
        return "analysis_changed"
    if current.dossier_digest != candidate.dossier_digest:
        return "metadata_changed"
    return "duplicate"


def _next_cursor(
    event: FirefliesWebhookEventV2,
    *,
    initial_seen: bool,
    marker: int | None,
) -> FirefliesWebhookCursorV1:
    return FirefliesWebhookCursorV1(
        tenant_id=event.tenant_id,
        source_instance_id=event.source_instance_id,
        connector_installation_id=event.connector_installation_id,
        installation_generation=event.installation_generation,
        authority_digest=event.authority_digest,
        event=event.event,
        meeting_id=event.meeting_id,
        initial_seen=initial_seen,
        latest_reprocessed_at_milliseconds=marker,
    )


def _configuration(value: FirefliesInstallationConfigV1) -> FirefliesInstallationConfigV1:
    if type(value) is not FirefliesInstallationConfigV1:
        raise TypeError("Fireflies webhook requires an exact installation configuration")
    return FirefliesInstallationConfigV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _event(value: FirefliesWebhookEventV2) -> FirefliesWebhookEventV2:
    if type(value) is not FirefliesWebhookEventV2:
        raise TypeError("Fireflies webhook classification requires an exact event")
    return FirefliesWebhookEventV2.model_validate(value.model_dump(mode="python"), strict=True)


def _cursor(value: FirefliesWebhookCursorV1) -> FirefliesWebhookCursorV1:
    if type(value) is not FirefliesWebhookCursorV1:
        raise TypeError("Fireflies webhook classification requires an exact cursor")
    return FirefliesWebhookCursorV1.model_validate(value.model_dump(mode="python"), strict=True)


def _dossier(value: FirefliesMeetingDossierV1) -> FirefliesMeetingDossierV1:
    if type(value) is not FirefliesMeetingDossierV1:
        raise TypeError("Fireflies revision comparison requires an exact dossier")
    return FirefliesMeetingDossierV1.model_validate(value.model_dump(mode="python"), strict=True)


def _event_identity_digest(event: FirefliesWebhookEventV2) -> str:
    return _digest(
        {
            "tenant_id": event.tenant_id,
            "source_instance_id": event.source_instance_id,
            "connector_installation_id": event.connector_installation_id,
            "installation_generation": event.installation_generation,
            "event": event.event,
            "meeting_id": event.meeting_id,
            "client_reference_id": event.client_reference_id,
            "reprocessed_at_milliseconds": event.reprocessed_at_milliseconds,
        }
    )


def _digest(value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Fireflies webhook schema contains duplicate fields")
        result[key] = value
    return result
