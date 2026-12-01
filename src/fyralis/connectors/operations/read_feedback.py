"""Translate provider transport failures only at native read entry points."""

from collections.abc import Callable
from functools import wraps
from math import ceil

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpError,
    SourceMalformedResponse,
    SourceRateLimited,
    SourceTemporarilyUnavailable,
)
from fyralis.tools import ToolRejected


def with_source_read_feedback[T, **P](invoke: Callable[P, T]) -> Callable[P, T]:
    @wraps(invoke)
    def read(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return invoke(*args, **kwargs)
        except (SourceHttpError, ToolRejected) as failure:
            # Some connector helpers preserve a distinct rejection for write readback.
            # Recover its transport cause only at this read-only boundary.
            source = failure if isinstance(failure, SourceHttpError) else failure.__cause__
            feedback = _feedback(source)
            if feedback is None:
                raise
            raise feedback from None

    return read


def _feedback(error: BaseException | None) -> ToolRejected | None:
    if isinstance(error, (SourceRateLimited, SourceTemporarilyUnavailable)):
        code, detail = (
            ("rate_limited", "The provider rate-limited this read.")
            if isinstance(error, SourceRateLimited)
            else ("provider_unavailable", "The provider could not serve this read.")
        )
        guidance = (
            "Continue independent work and use the recorded retry time."
            if error.retry_after_seconds is not None
            else "Check the provider before retrying. No bounded retry time was supplied."
        )
        retry_after = None if error.retry_after_seconds is None else ceil(error.retry_after_seconds)
        return ToolRejected(code, f"{detail} {guidance}", retry_after_seconds=retry_after)
    if isinstance(error, SourceAuthenticationError):
        return ToolRejected(
            "connection_authentication_required", "Reconnect this provider account before retrying."
        )
    if isinstance(error, SourceAccessOrExistenceUnknown):
        return ToolRejected(
            "record_access_or_existence_unknown",
            "Check that this account can open the authorized record before retrying.",
        )
    if isinstance(error, SourceMalformedResponse):
        return ToolRejected(
            "provider_response_invalid", "Inspect the provider connection and response format."
        )
    return None
