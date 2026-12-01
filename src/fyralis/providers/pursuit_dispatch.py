"""Explicit pursuit dispatch scope. Real transports must meter each physical request."""

import hashlib
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from threading import Lock
from typing import Any
from uuid import uuid4

from fyralis.foundation.pursuit_allowance import PursuitAllowanceView, PursuitDispatchDenied
from fyralis.providers.conversation_usage import http_usage, settled_http_usage


@dataclass(frozen=True)
class PursuitDispatch:
    pursuit_id: str
    reserve: Callable[[str, str], Any]
    settle: Callable[..., Any]
    allowance: Callable[[], Any]
    provider_free: bool
    # A real adapter must prove source-bound admission and complete physical egress interception.
    require_live_gate: Callable[[], None] | None = None
    allow_model_tools: bool = True


_scope: ContextVar[PursuitDispatch | None] = ContextVar("goal_pursuit_dispatch", default=None)
_single_contact_on_admission: ContextVar[bool] = ContextVar(
    "single_contact_on_admission", default=False
)


def current_dispatch() -> PursuitDispatch | None:
    return _scope.get()


def current_pursuit_id() -> str | None:
    scope = _scope.get()
    return None if scope is None else scope.pursuit_id


@contextmanager
def pursuit_dispatch(scope: PursuitDispatch) -> Iterator[None]:
    token = _scope.set(scope)
    try:
        if _single_contact_on_admission.get() and not scope.provider_free:
            deferred = _single_contact_on_admission.set(False)
            try:
                with one_provider_contact():
                    yield
            finally:
                _single_contact_on_admission.reset(deferred)
        else:
            yield
    finally:
        _scope.reset(token)


def allowance_view() -> PursuitAllowanceView | None:
    scope = _scope.get()
    if scope is None:
        return None
    allowance = scope.allowance()
    return PursuitAllowanceView(
        model_calls_remaining=allowance.model_limit - allowance.model_calls,
        tool_calls_remaining=allowance.tool_limit - allowance.tool_calls,
        deadline=allowance.deadline,
        current_request_reserved=bool(allowance.unsettled),
    )


@contextmanager
def one_provider_contact() -> Iterator[None]:
    """Allow one physical request from an isolated structured model invocation."""
    scope = _scope.get()
    if scope is None:
        token = _single_contact_on_admission.set(True)
        try:
            yield
        finally:
            _single_contact_on_admission.reset(token)
        return
    if scope.provider_free:
        yield
        return
    reserved = False
    lock = Lock()

    def reserve(request_id: str, kind: str) -> Any:
        nonlocal reserved
        if kind == "model":
            with lock:
                if reserved:
                    raise PursuitDispatchDenied(
                        "Structured Goal decision attempted another physical request", reason="model_limit",
                    )
                reserved = True
        return scope.reserve(request_id, kind)

    with pursuit_dispatch(replace(scope, reserve=reserve, allow_model_tools=False)):
        yield


@contextmanager
def physical_model_request() -> Iterator[None]:
    scope = _scope.get()
    if scope is None:
        yield
        return
    if not scope.provider_free:
        if scope.require_live_gate is None:
            raise PermissionError("Pursuit physical transport has no current native proof")
        scope.require_live_gate()
    request_id = "model:" + uuid4().hex
    scope.reserve(request_id, "model")
    try:
        yield
    except BaseException:
        scope.settle(request_id, known=scope.provider_free)
        raise
    else:
        scope.settle(request_id, known=True)


def model_call[T](invoke: Callable[[], T]) -> T:
    scope = _scope.get()
    if scope is None:
        return invoke()
    if not scope.provider_free:
        # Do not count a CLI invocation as one physical call. No live adapter is
        # implicitly trusted by installing Goal execution.
        if scope.require_live_gate is None:
            raise PermissionError(
                "Pursuit requires a qualified physical transport before model contact"
            )
        scope.require_live_gate()
        return (
            invoke()
        )  # The explicitly qualified transport calls physical_model_request per request.
    with physical_model_request():
        return invoke()


def reserve_tool(request_id: str) -> None:
    scope = _scope.get()
    if scope is not None:
        scope.reserve(request_id, "tool")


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
