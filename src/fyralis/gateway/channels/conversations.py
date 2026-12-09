"""Immutable scope/cutoff helpers shared by adapters without granting authority."""

import hashlib
import json
from datetime import datetime


def scoped_conversation_reference(channel: str, parts: tuple[str, ...]) -> str:
    """Retain the existing native WhatsApp framing; never merge phone-string histories."""
    return channel + ":" + hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def original_authority_cutoff(original_received_at: datetime, admitted_at: datetime) -> datetime:
    if original_received_at.utcoffset() is None or admitted_at.utcoffset() is None:
        raise ValueError("Authority clocks must be timezone-aware")
    return min(original_received_at, admitted_at)
