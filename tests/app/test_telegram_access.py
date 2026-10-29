from __future__ import annotations

import json
from collections.abc import Callable
from datetime import timedelta

import psycopg
from psycopg import Connection

from fyralis.app.telegram_access import TelegramMessageAccessService, TelegramRetrievalFusionService
from fyralis.app.telegram_documents import TelegramMessageProjectionService
from fyralis.connectors import adapt_telegram_message_v1
from fyralis.connectors.telegram import (
    PostgresTelegramLifecycleState,
    TelegramChatKindV1,
    TelegramDialogAudienceV1,
    TelegramLifecycleDimensionV1,
    TelegramLifecycleMutationV1,
    TelegramLifecycleResourceV1,
    TelegramMessageLifecycleSnapshotV1,
    classify_telegram_message_page_v1,
    normalize_telegram_raw_page_v1,
    telegram_authority_digest_v1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry
from tests.connectors.test_telegram_normalization import _bundle, _configuration


def _principal(value: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id="tenant-synthetic", principal_id=PrincipalId(value), policy_version=1
    )


def _configuration_with_audience(*, second: bool = False):  # type: ignore[no-untyped-def]
    return _configuration(
        account_user_id=900000002 if second else 900000001,
        source_instance_id="telegram:synthetic:second" if second else "telegram:synthetic",
        connector_installation_id=(
            "telegram-installation-second" if second else "telegram-installation-synthetic"
        ),
        dialog_audiences=(
            TelegramDialogAudienceV1(
                chat_id=-100103,
                allowed_principal_ids=("principal:telegram-reader",),
            ),
        ),
    )


def _adapted(configuration):  # type: ignore[no-untyped-def]
    return adapt_telegram_message_v1(
        normalize_telegram_raw_page_v1(_bundle(configuration=configuration), configuration),
        7002,
        configuration,
        revision_order=1,
    )


def _active_lifecycle(adaptation, configuration):  # type: ignore[no-untyped-def]
    attributes = dict(adaptation.occurrence.attributes)
    topic = (
        None
        if adaptation.topic_reference_value is None
        else json.loads(adaptation.topic_reference_value)
    )
    return TelegramMessageLifecycleSnapshotV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        authority_digest=telegram_authority_digest_v1(configuration),
        account_user_id=configuration.expected_account_user_id,
        chat_id=int(attributes["telegram_chat_id"]),
        message_id=int(attributes["telegram_message_id"]),
        topic_root_message_id=None if topic is None else int(topic[3]),
        dialog_state="active",
        message_state="active",
        topic_state="unknown" if topic is not None else "not_applicable",
        media_state="available",
        migrated_to_chat_id=None,
        access_state="active",
    )


def test_current_audience_narrowing_and_visible_only_multi_account_fusion(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
) -> None:  # type: ignore[no-untyped-def]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    projection = TelegramMessageProjectionService(evidence, objects)
    access = TelegramMessageAccessService(evidence)
    fusion = TelegramRetrievalFusionService(evidence)
    configurations = (_configuration_with_audience(), _configuration_with_audience(second=True))
    adaptations = tuple(_adapted(item) for item in configurations)
    observed = adaptations[0].occurrence.source_updated_at
    assert observed is not None
    for configuration in configurations:
        evidence.register_source(
            SourceDescriptor(
                tenant_id="tenant-synthetic",
                source_instance_id=configuration.source_instance_id,
                descriptor_version=1,
                source_type="telegram",
                semantic_role="source-grounded Telegram message occurrence",
                authority_notes="provider-free exact Telegram custody",
                freshness_notes="current explicit dialog audience",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
    for index, (configuration, adaptation) in enumerate(
        zip(configurations, adaptations, strict=True)
    ):
        projection.project(
            adaptation,
            principal=_principal(adaptation.grounding_principal_id),
            command_id=f"telegram-project-{index}",
        )
        allowed = access.apply_current(
            adaptation,
            configuration,
            session_authorized=True,
            lifecycle_snapshot=_active_lifecycle(adaptation, configuration),
            observed_at=observed + timedelta(minutes=1),
            command_id=f"telegram-allow-{index}",
        )
        assert allowed.decision.allowed_principal_ids == ("principal:telegram-reader",)

    fused = fusion.select_visible(adaptations, principal=_principal("principal:telegram-reader"))
    assert len(fused.selected_document_keys) == 1
    assert len(fused.fused_groups) == 1
    assert (
        fusion.select_visible(
            adaptations, principal=_principal("principal:unauthorized")
        ).selected_document_keys
        == ()
    )

    narrowed = configurations[0].model_copy(update={"dialog_audiences": ()})
    revoked = access.apply_current(
        adaptations[0],
        narrowed,
        session_authorized=True,
        lifecycle_snapshot=_active_lifecycle(adaptations[0], narrowed),
        observed_at=observed + timedelta(minutes=2),
        command_id="telegram-narrow-first-copy",
    )
    assert revoked.decision.access_state == "revoked"
    stale = access.apply_current(
        adaptations[0],
        configurations[0],
        session_authorized=True,
        lifecycle_snapshot=_active_lifecycle(adaptations[0], configurations[0]),
        observed_at=observed + timedelta(minutes=1),
        command_id="telegram-stale-allow",
    )
    assert stale.decision.access_state == "allowed"
    assert not stale.entitlement.changed
    after = fusion.select_visible(adaptations, principal=_principal("principal:telegram-reader"))
    assert after.selected_document_keys == (adaptations[1].occurrence.document_key,)
    assert after.fused_groups == ()

    generation_revoked = access.apply_current(
        adaptations[0],
        configurations[0].model_copy(update={"installation_generation": 8}),
        session_authorized=True,
        lifecycle_snapshot=_active_lifecycle(
            adaptations[0], configurations[0].model_copy(update={"installation_generation": 8})
        ),
        observed_at=observed + timedelta(minutes=3),
        command_id="telegram-generation-revoked",
    )
    assert generation_revoked.decision.access_state == "revoked"

    private_configuration = _configuration(
        account_user_id=900000003,
        source_instance_id="telegram:synthetic:private",
        connector_installation_id="telegram-installation-private",
        dialog_kind=TelegramChatKindV1.PRIVATE,
        direct_message_consent=True,
    )
    private_adaptation = _adapted(private_configuration)
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id=private_configuration.source_instance_id,
            descriptor_version=1,
            source_type="telegram",
            semantic_role="source-grounded private Telegram message occurrence",
            authority_notes="explicit connected-account DM consent",
            freshness_notes="account-owner-only current access",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    projected_private = projection.project(
        private_adaptation,
        principal=_principal(private_adaptation.grounding_principal_id),
        command_id="telegram-project-private",
    )
    private_access = access.apply_current(
        private_adaptation,
        private_configuration,
        session_authorized=True,
        lifecycle_snapshot=_active_lifecycle(private_adaptation, private_configuration),
        observed_at=observed + timedelta(minutes=1),
        command_id="telegram-private-owner",
    )
    assert private_access.decision.allowed_principal_ids == ("principal:telegram-operator",)
    private_evidence = frozenset(
        item.evidence_id for item in projected_private.document.inserted_evidence
    )
    assert (
        evidence.visible_evidence_ids(
            "tenant-synthetic", private_evidence, _principal("principal:telegram-operator")
        )
        == private_evidence
    )
    assert (
        evidence.visible_evidence_ids(
            "tenant-synthetic", private_evidence, _principal("principal:telegram-reader")
        )
        == frozenset()
    )

    session_revoked = access.apply_current(
        private_adaptation,
        private_configuration,
        session_authorized=False,
        lifecycle_snapshot=_active_lifecycle(private_adaptation, private_configuration),
        observed_at=observed + timedelta(minutes=2),
        command_id="telegram-private-session-revoked",
    )
    assert session_revoked.decision.session_state == "revoked"
    assert session_revoked.decision.access_state == "revoked"

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_readiness WHERE tenant_id=%s",
            ("tenant-synthetic",),
        ).fetchone() == (0,)


def test_exact_lifecycle_deletion_revokes_a_previously_visible_message(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant,
) -> None:
    configuration = _configuration_with_audience()
    dossier = normalize_telegram_raw_page_v1(_bundle(configuration=configuration), configuration)
    adaptation = adapt_telegram_message_v1(dossier, 7002, configuration, revision_order=1)
    observed = adaptation.occurrence.source_updated_at
    assert observed is not None
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id=configuration.source_instance_id,
            descriptor_version=1,
            source_type="telegram",
            semantic_role="source-grounded Telegram message occurrence",
            authority_notes="provider-free exact Telegram custody",
            freshness_notes="current lifecycle-restricted dialog access",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    TelegramMessageProjectionService(evidence, objects).project(
        adaptation,
        principal=_principal(adaptation.grounding_principal_id),
        command_id="telegram-lifecycle-project",
    )
    lifecycle = PostgresTelegramLifecycleState(connection_factory)
    lifecycle.register_configuration(configuration, now=observed)
    for mutation in classify_telegram_message_page_v1(dossier, configuration, collection_version=1):
        lifecycle.apply(configuration, mutation, observed_at=observed)
    active = lifecycle.message_access_snapshot(
        configuration, chat_id=-100103, message_id=7002, topic_root_message_id=6900
    )
    service = TelegramMessageAccessService(evidence)
    allowed = service.apply_current(
        adaptation,
        configuration,
        session_authorized=True,
        lifecycle_snapshot=active,
        observed_at=observed + timedelta(minutes=1),
        command_id="telegram-lifecycle-allowed",
    )
    assert allowed.decision.lifecycle_state == "active"
    assert allowed.decision.access_state == "allowed"

    lifecycle.apply(
        configuration,
        TelegramLifecycleMutationV1(
            account_user_id=configuration.expected_account_user_id,
            resource_kind=TelegramLifecycleResourceV1.MESSAGE,
            chat_id=-100103,
            resource_id=7002,
            dimension=TelegramLifecycleDimensionV1.EXISTENCE,
            collection_version=2,
            lifecycle_state="deleted",
            basis="exact_update",
            fact_digest="d" * 64,
        ),
        observed_at=observed + timedelta(minutes=2),
    )
    deleted = lifecycle.message_access_snapshot(
        configuration, chat_id=-100103, message_id=7002, topic_root_message_id=6900
    )
    revoked = service.apply_current(
        adaptation,
        configuration,
        session_authorized=True,
        lifecycle_snapshot=deleted,
        observed_at=observed + timedelta(minutes=3),
        command_id="telegram-lifecycle-deleted",
    )
    assert revoked.decision.lifecycle_state == "restricted"
    assert revoked.decision.allowed_principal_ids == ()
    assert (
        evidence.document_manifest(
            adaptation.occurrence.tenant_id,
            adaptation.occurrence.source_instance_id,
            adaptation.occurrence.document_key,
            _principal("principal:telegram-reader"),
        )
        is None
    )
