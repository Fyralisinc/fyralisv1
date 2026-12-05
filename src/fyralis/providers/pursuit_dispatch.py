"""Meter each physical pursuit request through the provider HTTP gateway."""

import hashlib
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fyralis.foundation import (
    PursuitDispatch,
    PursuitDispatchDenied,
    allowance_view,
    current_dispatch,
    current_pursuit_id,
    model_call,
    one_provider_contact,
    physical_model_request,
    pursuit_dispatch,
    reserve_tool,
)
from fyralis.providers.conversation_usage import http_usage, settled_http_usage

__all__ = [
    "PursuitDispatch",
    "PursuitGatewayAllowance",
    "allowance_view",
    "current_dispatch",
    "current_pursuit_id",
    "model_call",
    "one_provider_contact",
    "physical_model_request",
    "pursuit_dispatch",
    "reserve_tool",
]


class PursuitGatewayAllowance:
    """Use the existing HTTP gateway with one pursuit pool and explicit live authorization."""

    def __init__(
        self,
        scope: PursuitDispatch,
        *,
        model: str,
        record_response: Callable[[str, bytes], None],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        call_timeout: float = 120,
        host_reserve: Callable[[bytes], str] | None = None,
        host_finish: Callable[[str, bytes, int | None, str | None], None] | None = None,
    ):
        if scope.provider_free or scope.require_live_gate is None:
            raise PermissionError(
                "Physical transport requires explicit proof and spending authority"
            )
        scope.require_live_gate()
        remaining = (scope.allowance().deadline - now()).total_seconds()
        if call_timeout <= 0:
            raise ValueError("Live contact timeout must be positive")
        if remaining < call_timeout:
            raise PursuitDispatchDenied(
                "Pursuit has insufficient time for a complete contact window", reason="deadline"
            )
        self.scope, self.model, self.record_response = scope, model, record_response
        self.real_deadline = time.monotonic() + remaining
        self.call_timeout = call_timeout
        self.host_reserve, self.host_finish = host_reserve, host_finish
        self.host_contacts: dict[str, str] = {}
        self.closing = self.blocked = False
        self.events: list[dict[str, Any]] = []

    def _append(self, event: dict[str, Any]) -> None:
        self.events.append(event)

    def reserve(self, lane: str, inference: bool, raw: bytes) -> str:
        if self.closing or self.blocked:
            raise PursuitDispatchDenied("Pursuit transport is stopped", reason="stopped")
        assert self.scope.require_live_gate is not None
        self.scope.require_live_gate()
        if self.real_deadline - time.monotonic() < self.call_timeout:
            raise PursuitDispatchDenied(
                "Pursuit has insufficient time for a complete contact window", reason="deadline"
            )
        if not inference:
            raise PermissionError("Only physical inference uses this allowance")
        request_id = "http:" + uuid4().hex
        self.scope.reserve(request_id, "model")
        if self.host_reserve is not None:
            try:
                self.host_contacts[request_id] = self.host_reserve(raw)
            except BaseException:
                self.scope.settle(request_id, known=True, receipt={"provider_dispatched": False})
                self.blocked = True
                raise
        self._append(
            {
                "event": "reserved",
                "request_id": request_id,
                "lane": lane,
                "request_sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
        return request_id

    def finish(
        self, contact: str, inference: bool, raw: bytes, status: int | None, failure: str | None
    ) -> None:
        if self.host_finish is not None and contact in self.host_contacts:
            try:
                self.host_finish(self.host_contacts[contact], raw, status, failure)
            except BaseException:
                self.scope.settle(contact, known=False, receipt={"host_receipt_failed": True})
                self.blocked = True
                raise
        usage = http_usage(raw)
        receipt = {
            "http_status": status,
            "failure": failure,
            "usage": usage,
            "response_sha256": hashlib.sha256(raw).hexdigest(),
        }
        known = settled_http_usage(raw, status, failure) is not None
        try:
            self.record_response(contact, raw)
        except BaseException:
            self.blocked = True
            self.scope.settle(contact, known=False, receipt=receipt)
            raise
        self.scope.settle(contact, known=known, receipt=receipt)
        if not known or failure is not None:
            self.blocked = True
        self._append({"event": "settled", "request_id": contact, "known": known, **receipt})
