"""Shared extracted laws preserve native framing and distinguish observation from publication."""

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from fyralis.gateway.channels.conversations import (
    original_authority_cutoff,
    scoped_conversation_reference,
)
from fyralis.gateway.channels.delivery import observed_before


def test_native_conversation_identity_retains_original_exact_framing_and_cutoff():
    parts = ("tenant", "installation", "2", "chat", "pairing", "principal")
    original = "whatsapp:" + hashlib.sha256(json.dumps(parts).encode()).hexdigest()
    assert scoped_conversation_reference("whatsapp", parts) == original
    for index in range(len(parts)):
        changed = tuple(
            value + "-other" if position == index else value for position, value in enumerate(parts)
        )
        assert scoped_conversation_reference("whatsapp", changed) != original
    assert scoped_conversation_reference("web", parts) != original
    now = datetime.now(UTC)
    assert original_authority_cutoff(now, now + timedelta(minutes=1)) == now
    assert original_authority_cutoff(now + timedelta(minutes=1), now) == now
    with pytest.raises(ValueError):
        original_authority_cutoff(now.replace(tzinfo=None), now)


def test_publication_without_exact_native_observation_never_acquires_implicit_authority():
    now = datetime.now(UTC)
    verified = []

    def receipt():
        verified.append(True)
        return True

    assert not observed_before(published_at=None, cutoff=now, verify_native_receipt=receipt)
    assert not observed_before(
        published_at=now + timedelta(microseconds=1), cutoff=now, verify_native_receipt=receipt
    )
    assert not verified
    assert not observed_before(published_at=now, cutoff=now, verify_native_receipt=lambda: False)
    assert observed_before(published_at=now, cutoff=now, verify_native_receipt=receipt)
    assert verified == [True]
