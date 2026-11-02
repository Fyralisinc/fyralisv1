from __future__ import annotations

import hashlib
from datetime import timedelta

from fyralis.app.telegram_access import (
    TelegramConversationContextPolicyV1,
    TelegramConversationContextService,
    TelegramMediaAccessService,
    TelegramMessageAccessService,
)
from fyralis.app.telegram_documents import (
    TelegramMediaProjectionService,
    TelegramMessageProjectionService,
)
from fyralis.connectors import (
    TelegramMediaCaptureStateV1,
    TelegramMediaCaptureV1,
    adapt_telegram_media_v1,
    adapt_telegram_message_v1,
)
from fyralis.connectors.telegram import normalize_telegram_raw_page_v1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry
from tests.app.test_telegram_access import _active_lifecycle, _configuration_with_audience
from tests.connectors.test_telegram_normalization import _bundle, _provider


def _principal(value: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id="tenant-synthetic", principal_id=PrincipalId(value), policy_version=1
    )


def test_context_expands_only_after_visibility_and_keeps_media_under_parent(
    connection_factory, instant
) -> None:  # type: ignore[no-untyped-def]
    configuration = _configuration_with_audience()
    provider = _provider()
    provider["messages"][0]["media"][0].update(  # type: ignore[index,union-attr]
        {"file_name": "notes.txt", "mime_type": "text/plain"}
    )
    dossier = normalize_telegram_raw_page_v1(
        _bundle(provider, configuration=configuration), configuration
    )
    messages = tuple(
        adapt_telegram_message_v1(dossier, item.message_id, configuration, revision_order=1)
        for item in dossier.messages
    )
    anchor = next(item for item in messages if item.message_id == 7002)
    content = b"release child notes"
    media = adapt_telegram_media_v1(
        TelegramMediaCaptureV1(
            descriptor=anchor.media_descriptors[0],
            state=TelegramMediaCaptureStateV1.AVAILABLE,
            content=content,
            content_sha256=hashlib.sha256(content).hexdigest(),
        ),
        anchor,
        revision_order=1,
    )
    assert media.occurrence is not None

    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id=configuration.source_instance_id,
            descriptor_version=1,
            source_type="telegram",
            semantic_role="source-grounded Telegram occurrences",
            authority_notes="provider-free exact Telegram custody",
            freshness_notes="current explicit dialog audience",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    message_projection = TelegramMessageProjectionService(evidence, objects)
    message_access = TelegramMessageAccessService(evidence)
    observed = anchor.occurrence.source_updated_at
    assert observed is not None
    for index, item in enumerate(messages):
        message_projection.project(
            item,
            principal=_principal(item.grounding_principal_id),
            command_id=f"telegram-project-context-{index}",
        )
        message_access.apply_current(
            item,
            configuration,
            session_authorized=True,
            lifecycle_snapshot=_active_lifecycle(item, configuration),
            observed_at=observed + timedelta(minutes=1),
            command_id=f"telegram-access-context-{index}",
        )
    TelegramMediaProjectionService(evidence, objects).project(
        media,
        principal=_principal(media.grounding_principal_id),
        command_id="telegram-media-project-context",
    )
    anchor_decision = message_access.apply_current(
        anchor,
        configuration,
        session_authorized=True,
        lifecycle_snapshot=_active_lifecycle(anchor, configuration),
        observed_at=observed + timedelta(minutes=2),
        command_id="telegram-anchor-refresh-context",
    ).decision
    TelegramMediaAccessService(evidence).apply_current(
        media,
        anchor_decision,
        observed_at=observed + timedelta(minutes=2),
        command_id="telegram-media-access-context",
    )

    service = TelegramConversationContextService(evidence)
    visible = service.select_visible(
        anchor.occurrence.document_key,
        messages,
        (media,),
        principal=_principal("principal:telegram-reader"),
        policy=TelegramConversationContextPolicyV1(max_messages=2, neighborhood_radius=1),
    )
    assert visible is not None
    assert visible.anchor_document_key == anchor.occurrence.document_key
    assert visible.message_document_keys == (
        anchor.occurrence.document_key,
        next(item for item in messages if item.message_id == 7001).occurrence.document_key,
    )
    assert visible.media_document_keys == (media.occurrence.document_key,)
    assert (
        service.select_visible(
            anchor.occurrence.document_key,
            messages,
            (media,),
            principal=_principal("principal:unauthorized"),
        )
        is None
    )

    revoked_configuration = configuration.model_copy(update={"dialog_audiences": ()})
    revoked_parent = message_access.apply_current(
        anchor,
        revoked_configuration,
        session_authorized=True,
        lifecycle_snapshot=_active_lifecycle(anchor, revoked_configuration),
        observed_at=observed + timedelta(minutes=3),
        command_id="telegram-anchor-revoked-context",
    ).decision
    TelegramMediaAccessService(evidence).apply_current(
        media,
        revoked_parent,
        observed_at=observed + timedelta(minutes=3),
        command_id="telegram-media-revoked-context",
    )
    assert (
        evidence.document_manifest(
            media.occurrence.tenant_id,
            media.occurrence.source_instance_id,
            media.occurrence.document_key,
            _principal("principal:telegram-reader"),
        )
        is None
    )
    stale = TelegramMediaAccessService(evidence).apply_current(
        media,
        anchor_decision,
        observed_at=anchor_decision.observed_at,
        command_id="telegram-media-stale-allow-context",
    )
    assert not stale.entitlement.changed
    assert (
        evidence.document_manifest(
            media.occurrence.tenant_id,
            media.occurrence.source_instance_id,
            media.occurrence.document_key,
            _principal("principal:telegram-reader"),
        )
        is None
    )


def test_context_rejects_cross_parent_media_before_selection(connection_factory, instant) -> None:  # type: ignore[no-untyped-def]
    configuration = _configuration_with_audience()
    dossier = normalize_telegram_raw_page_v1(_bundle(configuration=configuration), configuration)
    messages = tuple(
        adapt_telegram_message_v1(dossier, item.message_id, configuration, revision_order=1)
        for item in dossier.messages
    )
    anchor = next(item for item in messages if item.message_id == 7002)
    service = TelegramConversationContextService(
        EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    )
    # No candidate is visible, so visibility filtering closes the context without inspecting
    # untrusted child relationships.
    assert (
        service.select_visible(
            anchor.occurrence.document_key,
            messages,
            (),
            principal=_principal("principal:unauthorized"),
        )
        is None
    )
