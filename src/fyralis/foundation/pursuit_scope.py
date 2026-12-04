"""Native pursuit dispatch scope and reservation callbacks shared across components."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from threading import Lock
from typing import Any
from uuid import uuid4

from fyralis.foundation.pursuit_allowance import PursuitAllowanceView, PursuitDispatchDenied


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
                        "Structured Goal decision attempted another physical request",
                        reason="model_limit",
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
