from __future__ import annotations

import pytest

from fyralis.app.telegram_native_authority import telegram_native_chat_authority_v1
from fyralis.connectors.telegram import TelegramAcquisitionError
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.ingestion.native_chat import adapt_native_chat_snapshot_v1
from fyralis.ingestion.types import AdaptedEvidenceCommandV1
from tests.app.test_native_chat_canonical_runtime import _semantic_output
from tests.app.test_source_activation_telegram import _active_lifecycle
from tests.connectors.test_telegram_normalization import _configuration


def test_reviewed_authority_accepts_actual_native_output_with_exact_internal_access() -> None:
    configuration, output = _semantic_output("telegram")
    lifecycle = _active_lifecycle(configuration)
    authority = telegram_native_chat_authority_v1(
        configuration, lifecycle.snapshot, session_reference="secret://telegram/session"
    )
    envelope = deserialize_normalized_envelope(output.payload)
    result = adapt_native_chat_snapshot_v1(
        envelope,
        authority=authority,
        active_descriptor=SourceDescriptor(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            source_type="telegram",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            descriptor_version=1,
            semantic_role="selected Telegram dialog",
            authority_notes="exact reviewed account/session/dialog generation",
            freshness_notes="bounded native custody",
        ),
    )
    assert isinstance(result, AdaptedEvidenceCommandV1)
    assert result.candidate.access.required_compartments == frozenset(
        {f"telegram:grounding:{authority.authority_digest}"}
    )


@pytest.mark.parametrize(
    "change",
    [
        {"authority_reference": "telegram-user://42"},
        {"selected_scope_ids": ("telegram-dialog://42",)},
        {"installation_generation": 8},
        {"secret_reference": None},
    ],
)
def test_reviewed_authority_rejects_changed_account_scope_generation_or_session(change) -> None:
    configuration = _configuration()
    lifecycle = _active_lifecycle(configuration)
    with pytest.raises(TelegramAcquisitionError, match="reviewed lifecycle"):
        telegram_native_chat_authority_v1(
            configuration,
            lifecycle.snapshot.model_copy(update=change),
            session_reference="secret://telegram/session",
        )


def test_reviewed_authority_rejects_disabled_configuration_and_paused_lifecycle() -> None:
    configuration = _configuration()
    lifecycle = _active_lifecycle(configuration)
    with pytest.raises(TelegramAcquisitionError, match="reviewed lifecycle"):
        telegram_native_chat_authority_v1(
            configuration.model_copy(update={"enabled": False}),
            lifecycle.snapshot,
            session_reference="secret://telegram/session",
        )
    lifecycle.pause(installation_generation=configuration.installation_generation)
    with pytest.raises(TelegramAcquisitionError, match="reviewed lifecycle"):
        telegram_native_chat_authority_v1(
            configuration, lifecycle.snapshot, session_reference="secret://telegram/session"
        )
