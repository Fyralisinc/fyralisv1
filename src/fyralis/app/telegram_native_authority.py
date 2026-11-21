"""Exact reviewed Telegram account/dialog authority for the native chat boundary."""

from __future__ import annotations

import json

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.telegram import (
    TelegramAcquisitionError,
    TelegramInstallationConfigV1,
    telegram_authority_digest_v1,
)
from fyralis.connectors.telegram.managed import telegram_managed_custody_compartment_v2
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    TrustedNativeChatAuthorityV1,
    TrustedNativeChatReferenceV1,
    TrustedSourceAuthorityV1,
)


def telegram_native_chat_authority_v1(
    configuration: TelegramInstallationConfigV1,
    snapshot: SourceConnectionSnapshotV1,
    *,
    session_reference: str,
) -> TrustedNativeChatAuthorityV1:
    """Bind current approved artifacts to internal grounding, never a tenant audience."""

    expected_secret = SourceSecretReferenceV1(secret_id=session_reference)
    if (
        not configuration.enabled
        or snapshot.connector_installation_id != configuration.connector_installation_id
        or snapshot.installation_generation != configuration.installation_generation
        or snapshot.secret_reference != expected_secret
        or snapshot.authority_reference
        != f"telegram-user://{configuration.expected_account_user_id}"
        or frozenset(snapshot.selected_scope_ids)
        != frozenset(f"telegram-dialog://{item.chat_id}" for item in configuration.selected_dialogs)
        or snapshot.state not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
    ):
        raise TelegramAcquisitionError(
            "Telegram activation artifact does not match reviewed lifecycle authority"
        )
    digest = telegram_authority_digest_v1(configuration)
    return TrustedNativeChatAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            source_type="telegram",
        ),
        authority_digest=digest,
        accepted_references=tuple(
            TrustedNativeChatReferenceV1(
                reference_namespace="telegram.dialog.identity.v1",
                reference_value=json.dumps(
                    [
                        configuration.installation_generation,
                        configuration.expected_account_user_id,
                        item.chat_id,
                    ],
                    separators=(",", ":"),
                ),
                access=AccessLabel(
                    tenant_id=configuration.tenant_id,
                    required_compartments=frozenset({f"telegram:grounding:{digest}"}),
                ),
            )
            for item in configuration.selected_dialogs
        ),
    )


__all__ = ["telegram_native_chat_authority_v1", "telegram_native_chat_authority_v2"]


def telegram_native_chat_authority_v2(
    configuration: TelegramInstallationConfigV1,
    snapshot: SourceConnectionSnapshotV1,
    *,
    session_reference: str,
) -> TrustedNativeChatAuthorityV1:
    reviewed = telegram_native_chat_authority_v1(
        configuration, snapshot, session_reference=session_reference
    )
    return reviewed.model_copy(
        update={
            "accepted_references": tuple(
                TrustedNativeChatReferenceV1(
                    reference_namespace="telegram.dialog.identity.v2",
                    reference_value=json.dumps(
                        [configuration.expected_account_user_id, item.chat_id],
                        separators=(",", ":"),
                    ),
                    access=AccessLabel(
                        tenant_id=configuration.tenant_id,
                        required_compartments=frozenset(
                            {telegram_managed_custody_compartment_v2(configuration, item.chat_id)}
                        ),
                    ),
                )
                for item in configuration.selected_dialogs
            )
        }
    )
