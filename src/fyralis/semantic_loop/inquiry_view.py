"""Current semantic view; canonical opening records and authorization witnesses stay raw."""

from collections.abc import Mapping
from typing import Any, Literal

from fyralis.foundation import Contract


def current_inquiry(value: Mapping[str, Any]) -> dict[str, Any]:
    """Present authorized content, keeping opening orientation explicitly historical.

    This is not an authorization boundary or a semantic rewrite. The model's existing
    account/remaining need take precedence; no progress falls back to opening text.
    Raw canonical models remain unchanged for historical replay and exact read receipts.
    """
    result = dict(value)
    opening = dict(result.get("opening", {}))
    for key in ("materiality", "resolution_need"):
        if key in result:
            opening[key] = result.pop(key)
    closed = result.get("status", "open") != "open"
    result["working_state"] = (
        ((result.get("closure_reason") or result.get("close_reason")) if closed else None)
        or result.get("working_state")
        or opening.get("materiality")
    )
    result["next_needed"] = (
        None if closed else result.get("next_needed") or opening.get("resolution_need")
    )
    if opening:
        result["opening"] = opening
    return result


class CurrentInquiry(Contract):
    """Derived authorized present meaning; never replaces an as-assessed receipt."""

    investigation_id: str
    status: Literal["open", "resolved", "rejected", "expired", "superseded", "unavailable"]
    question: str | None = None
    working_state: str | None = None
    next_needed: str | None = None
