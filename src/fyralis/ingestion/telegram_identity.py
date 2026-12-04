"""Canonical identity and custody keys shared by Telegram normalization and ingestion."""

import hashlib
import json

from fyralis.ingestion.types import EvidenceSnapshotPayloadV1

TELEGRAM_MANAGED_CUSTODY_ATTRIBUTES_V2 = frozenset(
    {
        "telegram_authority_digest",
        "telegram_installation_generation",
        "telegram_connector_installation_id",
    }
)


def telegram_managed_digest_v2(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def telegram_managed_source_item_key_v2(account: int, chat: int, message: int) -> str:
    return "telegram:message:v2:" + telegram_managed_digest_v2([account, chat, message])


def telegram_managed_revision_key_v2(payload: EvidenceSnapshotPayloadV1) -> str:
    semantic = payload.model_dump(
        mode="json",
        exclude={
            "revision_key",
            "predecessor_revision_key",
            "revision_order",
            "attributes",
        },
    )
    semantic["attributes"] = sorted(
        (key, value)
        for key, value in payload.attributes
        if key not in TELEGRAM_MANAGED_CUSTODY_ATTRIBUTES_V2
    )
    return "telegram-message-v2:" + telegram_managed_digest_v2(semantic)
