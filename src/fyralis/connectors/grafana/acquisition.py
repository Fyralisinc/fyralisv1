from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol

from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV2,
    RawObjectStore,
    capture_and_advance_raw_page_v2,
)

from .client import GrafanaReadOnlyClientV1
from .custody import grafana_raw_page_custody_bytes_v1
from .errors import GrafanaAcquisitionError
from .types import (
    GrafanaAnnotationScopeV1,
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    grafana_annotation_scope_resource_id_v1,
)


class GrafanaRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


class _GrafanaCustodyPage:
    def __init__(self, configuration: GrafanaInstallationConfigV1, page: GrafanaRawPageV1) -> None:
        self.installation_generation = configuration.installation_generation
        self.raw_response = grafana_raw_page_custody_bytes_v1(configuration, page)
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


def grafana_poll_resource_v1(
    installation: AcquisitionInstallationV1,
    *,
    resource_id: str,
    lane: AcquisitionLaneV1,
    range_start: datetime | None = None,
    range_end: datetime | None = None,
) -> AcquisitionResourceV1:
    if installation.source_type != "grafana":
        raise ValueError("Grafana resource requires a Grafana installation")
    if not resource_id.startswith(("folders:", "dashboards:", "alert_rules:", "annotation-scope:")):
        raise ValueError("Grafana resource kind is unsupported")
    return AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id=resource_id,
        lane=lane,
        range_start=range_start,
        range_end=range_end,
    )


@dataclass
class GrafanaGovernedAcquisitionWorker:
    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    configuration: GrafanaInstallationConfigV1
    current_configuration: Callable[[], GrafanaInstallationConfigV1]
    client: GrafanaReadOnlyClientV1
    objects: GrafanaRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    live_poll_interval: timedelta = timedelta(minutes=5)
    live_overlap: timedelta = timedelta(minutes=15)
    failure_retry_interval: timedelta = timedelta(seconds=30)
    new_cycle_client: Callable[[], GrafanaReadOnlyClientV1] | None = None
    _cycle_clients: dict[tuple[str, AcquisitionLaneV1], tuple[int, GrafanaReadOnlyClientV1]] = (
        field(default_factory=dict, init=False, repr=False)
    )

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        _aware(now, "Grafana acquisition clock")
        if self.live_overlap <= timedelta(0) or self.live_poll_interval <= timedelta(0):
            raise ValueError("Grafana live polling bounds must be positive")
        try:
            lease = self.state.acquire_next_lease(
                self.installation,
                owner_id=self.owner_id,
                now=now,
                ttl=self.lease_ttl,
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise
        try:
            self._assert_current()
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            cursor = self.state.cursor(self.installation, resource)
            # Keep one budget for this durable resource cycle across pages, retries and
            # interleaved resources; renew only after its last cycle completed.
            if self.new_cycle_client is not None:
                key = (resource.resource_id, resource.lane)
                cycle = cursor.cursor_version - self.state.cycle_page_count(
                    self.installation, resource
                )
                saved = self._cycle_clients.get(key)
                if saved is None or saved[0] != cycle:
                    value = self.client if not self._cycle_clients else self.new_cycle_client()
                    self._cycle_clients[key] = (cycle, value)
                self.client = self._cycle_clients[key][1]
            page, cursor_after, cycle_complete = self._fetch(resource, cursor.cursor_value, now)
            self._assert_current()
            custody = _GrafanaCustodyPage(self.configuration, page)
            command = RawCaptureCommandV2(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=_capture_id(resource, cursor.cursor_version),
                ingress_kind="grafana_poll",
                resource_kind={
                    GrafanaRawPageKindV1.FOLDERS: "grafana_folder_page",
                    GrafanaRawPageKindV1.DASHBOARDS: "grafana_dashboard_page",
                    GrafanaRawPageKindV1.ALERT_RULES: "grafana_alert_rule_page",
                    GrafanaRawPageKindV1.ANNOTATIONS: "grafana_annotation_page",
                }[page.kind],
                resource_id=page.resource_id,
                stream_name="fyralis.v1.raw.grafana",
            )
            result = capture_and_advance_raw_page_v2(
                self.state,
                self.installation,
                lease,
                command,
                custody,
                cursor_after=cursor_after,
                cycle_complete=cycle_complete,
                next_eligible_at=(
                    now + self.live_poll_interval
                    if cycle_complete and resource.lane is AcquisitionLaneV1.LIVE
                    else now + timedelta(microseconds=1)
                ),
                objects=self.objects,
                broker=self.broker,
                now=now,
            )
            self._assert_current()
            return result
        except GrafanaAcquisitionError as error:
            retry_interval = self.failure_retry_interval
            if isinstance(error, SourceHttpUnavailable):
                retry_interval = max(retry_interval, timedelta(seconds=error.retry_after_seconds))
            self.state.defer_leased_resource(
                self.installation,
                lease,
                next_eligible_at=now + retry_interval,
                now=now,
            )
            raise
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _fetch(
        self,
        resource: AcquisitionResourceV1,
        cursor: str | None,
        now: datetime,
    ) -> tuple[GrafanaRawPageV1, str | None, bool]:
        selected_kinds = {
            "folders:": GrafanaRawPageKindV1.FOLDERS,
            "dashboards:": GrafanaRawPageKindV1.DASHBOARDS,
            "alert_rules:": GrafanaRawPageKindV1.ALERT_RULES,
        }
        for prefix, kind in selected_kinds.items():
            if not resource.resource_id.startswith(prefix):
                continue
            if cursor is not None:
                raise GrafanaAcquisitionError("Grafana selected-resource cursor is malformed")
            uid = resource.resource_id.removeprefix(prefix)
            return self.client.fetch_selected_resource_page(kind=kind, uid=uid), None, True
        scope = self._annotation_scope(resource.resource_id)
        intervals = _annotation_intervals(
            resource,
            cursor,
            now=now,
            live_overlap=self.live_overlap,
            maximum_slice=self.configuration.limits.max_annotation_slice_milliseconds,
        )
        start, end = intervals[0]
        page = self.client.fetch_annotation_page(
            scope,
            from_milliseconds=start,
            to_milliseconds=end,
        )
        remaining = list(intervals[1:])
        if page.saturated:
            minimum = self.configuration.limits.minimum_annotation_slice_milliseconds
            if end - start < minimum * 2:
                raise GrafanaAcquisitionError(
                    "Grafana annotation minimum time slice remains saturated"
                )
            midpoint = start + (end - start) // 2
            remaining = [(start, midpoint), (midpoint, end), *remaining]
        cursor_after = _encode_intervals(tuple(remaining)) if remaining else None
        return page, cursor_after, not remaining

    def _annotation_scope(self, resource_id: str) -> GrafanaAnnotationScopeV1:
        matches = tuple(
            scope
            for scope in self.configuration.annotation_scopes
            if grafana_annotation_scope_resource_id_v1(scope) == resource_id
        )
        if len(matches) != 1:
            raise GrafanaAcquisitionError("Grafana annotation resource is not selected")
        return matches[0]

    def _assert_current(self) -> None:
        if self.current_configuration() != self.configuration:
            raise GrafanaAcquisitionError(
                "Grafana installation authority changed during acquisition"
            )


def _annotation_intervals(
    resource: AcquisitionResourceV1,
    cursor: str | None,
    *,
    now: datetime,
    live_overlap: timedelta,
    maximum_slice: int,
) -> tuple[tuple[int, int], ...]:
    if cursor is not None:
        return _decode_intervals(cursor)
    if resource.lane is AcquisitionLaneV1.BACKFILL:
        assert resource.range_start is not None and resource.range_end is not None
        start = int(resource.range_start.astimezone(UTC).timestamp() * 1000)
        end = int(resource.range_end.astimezone(UTC).timestamp() * 1000)
    else:
        end = int(now.astimezone(UTC).timestamp() * 1000)
        start = int((now - live_overlap).astimezone(UTC).timestamp() * 1000)
    return tuple(
        (boundary, min(boundary + maximum_slice, end))
        for boundary in range(start, end, maximum_slice)
    )


def _encode_intervals(intervals: tuple[tuple[int, int], ...]) -> str:
    return json.dumps(intervals, separators=(",", ":"))


def _decode_intervals(value: str) -> tuple[tuple[int, int], ...]:
    try:
        raw = json.loads(value)
    except json.JSONDecodeError as error:
        raise GrafanaAcquisitionError("Grafana annotation cursor is malformed") from error
    if type(raw) is not list or not raw:
        raise GrafanaAcquisitionError("Grafana annotation cursor is malformed")
    result: list[tuple[int, int]] = []
    for item in raw:
        if (
            type(item) is not list
            or len(item) != 2
            or type(item[0]) is not int
            or type(item[1]) is not int
            or item[0] < 0
            or item[0] >= item[1]
        ):
            raise GrafanaAcquisitionError("Grafana annotation cursor is malformed")
        result.append((item[0], item[1]))
    return tuple(result)


def _capture_id(resource: AcquisitionResourceV1, cursor_version: int) -> str:
    value = json.dumps(
        {
            "generation": resource.installation_generation,
            "lane": resource.lane,
            "resource_id": resource.resource_id,
            "cursor_version": cursor_version,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(value).hexdigest()[:32]


def _aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")


__all__ = [
    "GrafanaGovernedAcquisitionWorker",
    "GrafanaRawCustody",
    "grafana_poll_resource_v1",
]
