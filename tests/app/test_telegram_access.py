from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import psycopg
from psycopg import Connection

from fyralis.app.telegram_access import TelegramMessageAccessService, TelegramRetrievalFusionService
from fyralis.app.telegram_documents import TelegramMessageProjectionService
from fyralis.connectors import adapt_telegram_message_v1
from fyralis.connectors.telegram import (
    TelegramChatKindV1,
    TelegramDialogAudienceV1,
    normalize_telegram_raw_page_v1,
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
        observed_at=observed + timedelta(minutes=2),
        command_id="telegram-narrow-first-copy",
    )
    assert revoked.decision.access_state == "revoked"
    stale = access.apply_current(
        adaptations[0],
        configurations[0],
        session_authorized=True,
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
