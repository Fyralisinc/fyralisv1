"""Presentation eligibility needs native channel evidence, never transport admission."""

from collections.abc import Callable
from datetime import datetime


def observed_before(
    *,
    published_at: datetime | None,
    cutoff: datetime | None,
    verify_native_receipt: Callable[[], bool],
) -> bool:
    return bool(
        published_at is not None
        and cutoff is not None
        and published_at.utcoffset() is not None
        and cutoff.utcoffset() is not None
        and published_at <= cutoff
        and verify_native_receipt()
    )
