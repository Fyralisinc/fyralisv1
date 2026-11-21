"""Miro read transport failures, distinct from one-use OAuth and authority failures."""

import math

from fyralis.connectors.http import SourceHttpUnavailable


class MiroAcquisitionUnavailable(SourceHttpUnavailable):
    """A bounded, safe-to-retry GET outage with a validated provider wait."""

    def __init__(self, message: str, *, retry_after_seconds: float = 0) -> None:
        if (
            type(retry_after_seconds) not in {int, float}
            or not math.isfinite(retry_after_seconds)
            or retry_after_seconds < 0
        ):
            raise ValueError("Miro retry delay must be finite and nonnegative")
        super().__init__(message, retry_after_seconds=float(retry_after_seconds))
