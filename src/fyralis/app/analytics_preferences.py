"""Personal monitoring and in-product follow-ups over authorized analytics findings."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field, TypeAdapter

from fyralis.foundation import Contract, PrincipalContext

AnalyticsPreferenceDomain = Literal["procurement", "inventory", "receivables"]
Identifier = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^\S+$")]
Unit = Annotated[str, Field(min_length=1, max_length=16, pattern=r"^[A-Za-z%][A-Za-z0-9/%_-]*$")]
Threshold = Annotated[str, Field(pattern=r"^[0-9]{1,20}(\.[0-9]{1,12})?$")]


class AnalyticsPreferenceConflict(ValueError):
    """A replay changed its payload or a newer preference revision already exists."""


class PreferenceFinding(Contract):
    finding_id: Identifier
    category: Identifier
    amount: Annotated[str, Field(pattern=r"^-?[0-9]{1,24}(\.[0-9]{1,16})?$")] | None = None
    unit: Unit | None = None
    status: Literal["open", "resolved"] = "open"


class _Command(Contract):
    command_id: Identifier
    expected_revision: Annotated[int, Field(ge=0)]


class _Watch(_Command):
    operation: Literal["watch"]
    preset: Identifier
    threshold: Threshold | None = None
    unit: Unit | None = None


class _Unwatch(_Command):
    operation: Literal["unwatch"]
    preset: Identifier


class _Note(_Command):
    operation: Literal["note"]
    finding_id: Identifier
    note: Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")] | None


class _Snooze(_Command):
    operation: Literal["snooze"]
    finding_id: Identifier
    until: AwareDatetime | None


class _Reminder(_Command):
    operation: Literal["remind"]
    finding_id: Identifier
    at: AwareDatetime | None


AnalyticsPreferenceCommand = Annotated[
    _Watch | _Unwatch | _Note | _Snooze | _Reminder, Field(discriminator="operation")
]
_COMMAND: TypeAdapter[AnalyticsPreferenceCommand] = TypeAdapter(AnalyticsPreferenceCommand)
_DOMAIN: TypeAdapter[AnalyticsPreferenceDomain] = TypeAdapter(AnalyticsPreferenceDomain)


class MonitoringPreset(Contract):
    preset: str
    label: str
    units: tuple[Unit, ...] = ()


class _WatchSetting(Contract):
    preset: str
    threshold: Threshold | None = None
    unit: Unit | None = None


class AnalyticsWatch(_WatchSetting):
    matching_findings: tuple[str, ...]


class _FindingSetting(Contract):
    finding_id: str
    note: str | None = None
    snoozed_until: AwareDatetime | None = None
    remind_at: AwareDatetime | None = None


class FindingPreference(_FindingSetting):
    due: bool


class AnalyticsPreferenceView(Contract):
    domain: AnalyticsPreferenceDomain
    revision: int
    presets: tuple[MonitoringPreset, ...]
    watchlist: tuple[AnalyticsWatch, ...]
    findings: tuple[FindingPreference, ...]


class _PreferenceState(Contract):
    watchlist: dict[str, _WatchSetting] = Field(default_factory=dict)
    findings: dict[str, _FindingSetting] = Field(default_factory=dict)


class _Preset(Contract):
    label: str
    categories: tuple[str, ...]
    units: tuple[Unit, ...] = ()


_PRESETS: dict[AnalyticsPreferenceDomain, dict[str, _Preset]] = {
    "procurement": {
        "price_variance": _Preset(
            label="Supplier price variance",
            categories=("price_increase", "price_decrease"),
            units=("%",),
        ),
        "volume_variance": _Preset(
            label="Purchase volume variance",
            categories=("volume_increase", "volume_decrease"),
            units=("%",),
        ),
    },
    "inventory": {
        "overdue_transfer": _Preset(
            label="Overdue transfers",
            categories=("overdue_transfer",),
            units=("t", "ea"),
        ),
        "route_discrepancy": _Preset(
            label="Transfer route discrepancies",
            categories=("route_discrepancy",),
        ),
        "transfer_discrepancy": _Preset(
            label="Transfer quantity discrepancies",
            categories=("transfer_discrepancy",),
            units=("t", "ea"),
        ),
    },
    "receivables": {
        "overdue_receivable": _Preset(
            label="Overdue receivables",
            categories=("overdue_receivable",),
        ),
        "credit_limit_exceeded": _Preset(
            label="Credit limit breaches",
            categories=("credit_limit_exceeded",),
        ),
    },
}


class AnalyticsPreferences:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Connection[Any]]],
        access: Callable[
            [PrincipalContext, AnalyticsPreferenceDomain], Iterable[PreferenceFinding]
        ],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._connect = connect
        self._access = access
        self._clock = clock

    @staticmethod
    def parse_command(body: bytes | str) -> AnalyticsPreferenceCommand:
        return _COMMAND.validate_json(body)

    def read(
        self, principal: PrincipalContext, domain: AnalyticsPreferenceDomain
    ) -> AnalyticsPreferenceView:
        domain = _DOMAIN.validate_python(domain)
        visible = {finding.finding_id: finding for finding in self._access(principal, domain)}
        scope = (principal.tenant_id, principal.principal_id, domain)
        with self._connect() as connection:
            self._set_scope(connection, scope)
            revision, state = self._head(connection, scope)
        return self._project(domain, revision, state, visible, self._clock())

    def change(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
        command: AnalyticsPreferenceCommand,
    ) -> AnalyticsPreferenceView:
        domain = _DOMAIN.validate_python(domain)
        visible = {finding.finding_id: finding for finding in self._access(principal, domain)}
        if isinstance(command, (_Watch, _Unwatch)):
            if command.preset not in _PRESETS[domain]:
                raise ValueError("Choose an approved monitoring preset for this workspace")
        elif command.finding_id not in visible:
            raise PermissionError("This finding is outside the current analytics grant")
        scope = (principal.tenant_id, principal.principal_id, domain)
        fingerprint = hashlib.sha256(command.model_dump_json().encode()).hexdigest()
        with self._connect() as connection:
            self._set_scope(connection, scope)
            # Serialize each principal/domain history so competing commands cannot lose updates.
            lock_key = json.dumps(("analytics-preferences", *scope), separators=(",", ":"))
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (lock_key,))
            revision, state = self._head(connection, scope)
            existing = connection.execute(
                """SELECT intent_digest FROM tool_execution.analytics_preference_events
                    WHERE tenant_id = %s AND principal_id = %s
                    AND domain = %s AND command_id = %s""",
                (*scope, command.command_id),
            ).fetchone()
            if existing is not None:
                if existing[0] != fingerprint:
                    raise AnalyticsPreferenceConflict(
                        "Command ID belongs to a different preference"
                    )
            else:
                if command.expected_revision != revision:
                    raise AnalyticsPreferenceConflict(
                        "Preferences changed. Refresh and apply the correction again."
                    )
                state = self._apply(domain, state, visible, command)
                revision += 1
                connection.execute(
                    """INSERT INTO tool_execution.analytics_preference_events
                       (tenant_id, principal_id, domain, revision, command_id, intent_digest,
                        preference_state, created_at)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        *scope,
                        revision,
                        command.command_id,
                        fingerprint,
                        Jsonb(state.model_dump(mode="json")),
                        self._clock(),
                    ),
                )
        return self._project(domain, revision, state, visible, self._clock())

    @staticmethod
    def _set_scope(connection: Connection[Any], scope: tuple[str, str, str]) -> None:
        connection.execute(
            """SELECT set_config('fyralis.tenant_id', %s, true),
                      set_config('fyralis.principal_id', %s, true)""",
            scope[:2],
        )

    @staticmethod
    def _head(
        connection: Connection[Any], scope: tuple[str, str, str]
    ) -> tuple[int, _PreferenceState]:
        row = connection.execute(
            """SELECT revision, preference_state FROM tool_execution.analytics_preference_events
                WHERE tenant_id = %s AND principal_id = %s AND domain = %s
                ORDER BY revision DESC LIMIT 1""",
            scope,
        ).fetchone()
        if row is None:
            return 0, _PreferenceState()
        return row[0], _PreferenceState.model_validate_json(json.dumps(row[1]))

    @staticmethod
    def _apply(
        domain: AnalyticsPreferenceDomain,
        state: _PreferenceState,
        visible: dict[str, PreferenceFinding],
        command: AnalyticsPreferenceCommand,
    ) -> _PreferenceState:
        if isinstance(command, _Unwatch):
            watchlist = {
                preset: item for preset, item in state.watchlist.items() if preset != command.preset
            }
            return _PreferenceState(watchlist=watchlist, findings=state.findings)
        if isinstance(command, _Watch):
            preset = _PRESETS[domain][command.preset]
            observed = AnalyticsPreferences._observed_units(preset, visible.values())
            choices = observed | set(preset.units)
            unit = None
            if command.threshold is not None:
                defaults = observed or choices
                unit = command.unit or (next(iter(defaults)) if len(defaults) == 1 else None)
                if unit is None or unit not in choices:
                    raise ValueError("Choose the threshold unit for this monitoring preset")
            watchlist = dict(state.watchlist)
            watchlist[command.preset] = _WatchSetting(
                preset=command.preset, threshold=command.threshold, unit=unit
            )
            return _PreferenceState(watchlist=watchlist, findings=state.findings)
        findings = dict(state.findings)
        current = findings.get(command.finding_id, _FindingSetting(finding_id=command.finding_id))
        note, snoozed_until, remind_at = current.note, current.snoozed_until, current.remind_at
        if isinstance(command, _Note):
            note = command.note.strip() if command.note else None
        elif isinstance(command, _Snooze):
            snoozed_until = command.until.astimezone(UTC) if command.until else None
        else:
            remind_at = command.at.astimezone(UTC) if command.at else None
        if note is None and snoozed_until is None and remind_at is None:
            findings.pop(command.finding_id, None)
        else:
            findings[command.finding_id] = _FindingSetting(
                finding_id=command.finding_id,
                note=note,
                snoozed_until=snoozed_until,
                remind_at=remind_at,
            )
        return _PreferenceState(watchlist=state.watchlist, findings=findings)

    @staticmethod
    def _observed_units(preset: _Preset, findings: Iterable[PreferenceFinding]) -> set[Unit]:
        return {
            finding.unit
            for finding in findings
            if finding.category in preset.categories
            and finding.unit is not None
            and finding.amount is not None
        }

    @staticmethod
    def _project(
        domain: AnalyticsPreferenceDomain,
        revision: int,
        state: _PreferenceState,
        visible: dict[str, PreferenceFinding],
        now: datetime,
    ) -> AnalyticsPreferenceView:
        preset_catalog = _PRESETS[domain]
        snoozed = {
            key
            for key, item in state.findings.items()
            if item.snoozed_until is not None and item.snoozed_until > now
        }
        watchlist = []
        for preset_key, setting in sorted(state.watchlist.items()):
            preset = preset_catalog[preset_key]
            minimum = Decimal(setting.threshold) if setting.threshold is not None else None
            matches = tuple(
                sorted(
                    finding.finding_id
                    for finding in visible.values()
                    if finding.status == "open"
                    and finding.category in preset.categories
                    and finding.finding_id not in snoozed
                    and (
                        minimum is None
                        or (
                            finding.unit == setting.unit
                            and finding.amount is not None
                            and abs(Decimal(finding.amount)) >= minimum
                        )
                    )
                )
            )
            watchlist.append(AnalyticsWatch(**setting.model_dump(), matching_findings=matches))
        return AnalyticsPreferenceView(
            domain=domain,
            revision=revision,
            presets=tuple(
                MonitoringPreset(
                    preset=key,
                    label=preset.label,
                    units=tuple(
                        sorted(
                            set(preset.units)
                            | AnalyticsPreferences._observed_units(preset, visible.values())
                        )
                    ),
                )
                for key, preset in preset_catalog.items()
            ),
            watchlist=tuple(watchlist),
            findings=tuple(
                FindingPreference(
                    **item.model_dump(),
                    due=item.remind_at is not None and item.remind_at <= now and key not in snoozed,
                )
                for key, item in sorted(state.findings.items())
                if key in visible
            ),
        )
