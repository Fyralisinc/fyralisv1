"""Small semantic boundary for the explicitly bounded linked-device profile."""

from datetime import UTC, datetime

from fyralis.evidence import EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel

from .types import SignalNativeAuthorityV1, SignalNativeEventKindV1, SignalNativeObservationV1


def signal_evidence_candidate_v1(
    authority: SignalNativeAuthorityV1, observation: SignalNativeObservationV1
) -> EvidenceCandidate:
    if not authority.enabled or observation.account_aci != authority.account_aci:
        raise ValueError("Signal semantic observation escaped current account authority")
    if (
        observation.event_kind
        not in {
            SignalNativeEventKindV1.MESSAGE,
            SignalNativeEventKindV1.SENT_MESSAGE,
            SignalNativeEventKindV1.EDIT,
            SignalNativeEventKindV1.SENT_EDIT,
        }
        or observation.view_once
        or not observation.text
        or not observation.text.strip()
        or observation.message_timestamp is None
        or observation.source_aci is None
    ):
        raise ValueError("Signal observation is a control, not semantic message content")
    sent = observation.event_kind in {
        SignalNativeEventKindV1.SENT_MESSAGE,
        SignalNativeEventKindV1.SENT_EDIT,
    }
    author = authority.account_aci if sent else observation.source_aci
    identity_timestamp = observation.target_message_timestamp or observation.message_timestamp
    key = (
        f"account:{authority.account_aci}:{observation.conversation_id}:"
        f"author:{author}:message:{identity_timestamp}"
    )
    return EvidenceCandidate(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        source_item_key=key,
        revision_key=observation.bridge_event_digest,
        revision_order=observation.message_timestamp,
        kind=EvidenceKind.MESSAGE,
        content=observation.text,
        source_created_at=datetime.fromtimestamp(identity_timestamp / 1000, UTC),
        source_updated_at=datetime.fromtimestamp(observation.message_timestamp / 1000, UTC),
        author_locator=f"signal:aci:{author}",
        source_locator=f"signal:{key}",
        access=AccessLabel(
            tenant_id=authority.tenant_id,
            required_compartments=frozenset(
                {
                    f"signal:account:{authority.account_aci}:owner:{authority.account_owner_principal_id}"
                }
            ),
        ),
        attributes=tuple(
            sorted(
                {
                    "signal_account_aci": authority.account_aci,
                    "signal_authority_digest": authority.authority_digest,
                    "signal_conversation_id": observation.conversation_id,
                    "signal_event_kind": observation.event_kind.value,
                }.items()
            )
        ),
    )
