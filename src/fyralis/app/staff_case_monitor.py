"""Operator controls on the native staff case subscription worker."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, Any, Literal, cast

from psycopg import Connection
from pydantic import AwareDatetime, Field, field_serializer

from fyralis.execution import CapabilityBindingRef
from fyralis.foundation import Contract, PrincipalContext

if TYPE_CHECKING:
    from fyralis.app.staff_cases import StaffCaseService, StaffCaseSubscription

MonitorAction = Literal["pause", "resume"]
MonitorState = Literal["active", "paused", "disabled", "degraded", "unknown"]
CommandId = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]


class MonitorConflict(ValueError):
    pass


class MonitorControl(Contract):
    action: MonitorAction
    expected_revision: int = Field(ge=0)
    command_id: CommandId


class MonitorEvent(Contract):
    revision: int = Field(gt=0)
    action: MonitorAction
    actor_id: str
    occurred_at: AwareDatetime

    @field_serializer("occurred_at", when_used="json")
    def serialize_time(self, value: datetime) -> datetime:
        return value.astimezone(UTC)


class MonitorRule(Contract):
    operation: str
    comparison: str
    threshold: str


class MonitorSettings(Contract):
    authoring_id: str
    method: CapabilityBindingRef
    ends_at: AwareDatetime
    follow_up_seconds: int | None
    max_cases: int
    max_runs: int
    source_resource_ids: tuple[str, ...]
    opening: MonitorRule
    settlement: MonitorRule
    run_now_available: Literal[False] = False
    next_check_at: None = None


class MonitorView(Contract):
    state: MonitorState
    revision: int = Field(ge=0)
    available_actions: tuple[MonitorAction, ...]
    last_checked_at: AwareDatetime | None
    last_successful_input_at: AwareDatetime | None
    settings: MonitorSettings
    activity: tuple[MonitorEvent, ...]


class MonitorCommandView(MonitorView):
    receipt: MonitorEvent


def admissions_paused(conn: Connection[Any], owner: tuple[str, str], subscription_id: str) -> bool:
    latest = conn.execute(
        "SELECT action FROM tool_execution.staff_case_monitor_commands "
        "WHERE tenant_id=%s AND principal_id=%s AND subscription_id=%s "
        "ORDER BY revision DESC LIMIT 1",
        (*owner, subscription_id),
    ).fetchone()
    return latest == ("pause",)


def record_monitor_check(
    conn: Connection[Any],
    owner: tuple[str, str],
    subscription_id: str,
    now: datetime,
    *,
    succeeded: bool,
) -> None:
    conn.execute(
        "UPDATE tool_execution.staff_case_subscriptions SET last_checked_at=%s, "
        "last_check_succeeded=%s, "
        "last_successful_input_at=CASE WHEN %s THEN %s ELSE last_successful_input_at END "
        "WHERE tenant_id=%s AND principal_id=%s AND subscription_id=%s",
        (now, succeeded, succeeded, now, *owner, subscription_id),
    )


def _activity(conn: Connection[Any], owner: tuple[str, str], sid: str) -> tuple[MonitorEvent, ...]:
    return tuple(
        MonitorEvent(revision=revision, action=action, actor_id=actor, occurred_at=occurred_at)
        for revision, action, actor, occurred_at in conn.execute(
            "SELECT revision,action,principal_id,occurred_at "
            "FROM tool_execution.staff_case_monitor_commands "
            "WHERE tenant_id=%s AND principal_id=%s AND subscription_id=%s "
            "ORDER BY revision DESC LIMIT 20",
            (*owner, sid),
        )
    )


def _view(
    cases: StaffCaseService,
    p: PrincipalContext,
    conn: Connection[Any],
    sid: str,
    spec: StaffCaseSubscription,
    pin: CapabilityBindingRef,
    hard_pause: bool,
    *,
    can_control: bool,
) -> MonitorView:
    owner = cases._owner(p)
    checked, successful_input, succeeded = cast(
        tuple[Any, ...],
        conn.execute(
            "SELECT last_checked_at,last_successful_input_at,last_check_succeeded "
            "FROM tool_execution.staff_case_subscriptions "
            "WHERE tenant_id=%s AND principal_id=%s AND subscription_id=%s",
            (*owner, sid),
        ).fetchone(),
    )
    activity = _activity(conn, owner, sid)
    paused = bool(activity and activity[0].action == "pause")
    expired = cases.host.clock.now() >= spec.ends_at
    actions: tuple[MonitorAction, ...] = ()
    if can_control and not (cases.host.saved_reads_only or expired or hard_pause):
        actions = ("resume",) if paused else ("pause",)
    if expired or cases.host.saved_reads_only:
        state: MonitorState = "disabled"
    elif hard_pause or paused:
        state = "paused"
    elif succeeded is None:
        state = "unknown"
    else:
        state = "active" if succeeded else "degraded"
    return MonitorView(
        state=state,
        revision=activity[0].revision if activity else 0,
        available_actions=actions,
        last_checked_at=checked,
        last_successful_input_at=successful_input,
        settings=MonitorSettings(
            authoring_id=spec.authoring_id,
            method=pin,
            ends_at=spec.ends_at,
            follow_up_seconds=spec.follow_up_seconds,
            max_cases=spec.max_cases,
            max_runs=spec.max_runs,
            source_resource_ids=tuple(
                sorted(
                    {
                        slot.source.resource_id
                        for rule in (spec.opening, spec.settlement)
                        for slot in rule.sources
                    }
                )
            ),
            opening=MonitorRule(
                operation=spec.opening.operation,
                comparison=spec.opening.comparison,
                threshold=spec.opening.threshold,
            ),
            settlement=MonitorRule(
                operation=spec.settlement.operation,
                comparison=spec.settlement.comparison,
                threshold=spec.settlement.threshold,
            ),
        ),
        activity=activity,
    )


def monitor_view(cases: StaffCaseService, p: PrincipalContext, sid: str) -> MonitorView:
    try:
        cases.authoring.operator(p, "author")
        can_control = True
    except PermissionError:
        can_control = False
    with cases._db(p) as conn:
        spec, pin, hard_pause = cases._subscription(conn, p, sid)
    try:
        cases._workspace_binding(p, spec, pin)
    except PermissionError:
        if spec.collections_promises is None:
            raise
        cases._workspace_binding(p, spec, pin, require_sales_report=False)
        can_control = False
    with cases._db(p) as conn:
        return _view(cases, p, conn, sid, spec, pin, hard_pause, can_control=can_control)


def control_monitor(
    cases: StaffCaseService, p: PrincipalContext, sid: str, command: MonitorControl
) -> MonitorCommandView:
    if cases.host.saved_reads_only:
        raise PermissionError("This installation permits saved reads only.")
    cases.authoring.operator(p, "author")
    owner = cases._owner(p)
    with cases._db(p) as conn:
        # This is the same subscription lock as reservation and native Work admission.
        spec, pin, hard_pause = cases._subscription(conn, p, sid, lock=True)
        cases._binding(p, spec, pin)
        current = _view(cases, p, conn, sid, spec, pin, hard_pause, can_control=True)
        previous = conn.execute(
            "SELECT revision,action,occurred_at FROM tool_execution.staff_case_monitor_commands "
            "WHERE tenant_id=%s AND principal_id=%s AND subscription_id=%s AND command_id=%s",
            (*owner, sid, command.command_id),
        ).fetchone()
        if previous is not None:
            revision, action, occurred_at = previous
            if (revision, action) != (command.expected_revision + 1, command.action):
                raise MonitorConflict("This command ID already records a different monitor change.")
        else:
            if command.expected_revision != current.revision:
                raise MonitorConflict(
                    "The monitor changed. Review its current settings to continue."
                )
            if command.action not in current.available_actions:
                raise MonitorConflict("This monitor change is no longer available.")
            if command.action == "resume":
                cases.require_unique_resume(conn, p, sid, spec, pin)
            revision, action, occurred_at = (
                current.revision + 1,
                command.action,
                cases.host.clock.now(),
            )
            conn.execute(
                "INSERT INTO tool_execution.staff_case_monitor_commands "
                "(tenant_id,principal_id,subscription_id,revision,command_id,action,occurred_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (*owner, sid, revision, command.command_id, action, occurred_at),
            )
            current = _view(cases, p, conn, sid, spec, pin, hard_pause, can_control=True)
        return MonitorCommandView(
            **current.model_dump(),
            receipt=MonitorEvent(
                revision=revision, action=action, actor_id=owner[1], occurred_at=occurred_at
            ),
        )
