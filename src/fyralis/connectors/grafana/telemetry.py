from __future__ import annotations

import hashlib
import json
import math
import threading
from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Literal, Protocol

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpClient,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import Contract, EvidenceId, PrincipalContext, TenantId

from .errors import GrafanaAcquisitionError, GrafanaMalformedResponse
from .lifecycle import GrafanaLifecycleResourceKindV1, GrafanaLifecycleStateV1
from .normalization import normalize_grafana_configuration_page_v1
from .types import (
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    grafana_authority_digest_v1,
)

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=16_384, pattern=r"\S")]
ProviderUid = Annotated[str, Field(min_length=1, max_length=2_048, pattern=r"\S")]
QueryReference = Annotated[str, Field(min_length=1, max_length=128, pattern=r"\S")]
CustodyReference = Annotated[str, Field(min_length=1, max_length=4_096, pattern=r"\S")]


class GrafanaDataSourcePolicyV1(Contract):
    uid: ProviderUid
    plugin_kind: Literal["prometheus_mimir"]
    required_compartments: Annotated[frozenset[NonBlank], Field(min_length=1)]


class GrafanaSavedQueryPageCustodyV1(Contract):
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    page_resource_id: ProviderUid
    custody_resource_id: CustodyReference
    raw_digest: Sha256Hex


class GrafanaTelemetryPolicyV1(Contract):
    enabled: bool = False
    credential_reference: EnvironmentSecretReferenceV1
    data_sources: Annotated[tuple[GrafanaDataSourcePolicyV1, ...], Field(max_length=1_000)] = ()
    max_window_seconds: Annotated[int, Field(ge=60, le=604_800)] = 7_200
    max_series: Annotated[int, Field(ge=1, le=10_000)] = 100
    max_points_per_series: Annotated[int, Field(ge=1, le=100_000)] = 2_000
    max_response_bytes: Annotated[int, Field(ge=1_024, le=67_108_864)] = 8_388_608
    max_concurrent_queries: Annotated[int, Field(ge=1, le=32)] = 2

    @field_validator("data_sources")
    @classmethod
    def data_sources_are_unique(
        cls, values: tuple[GrafanaDataSourcePolicyV1, ...]
    ) -> tuple[GrafanaDataSourcePolicyV1, ...]:
        if len({value.uid for value in values}) != len(values):
            raise ValueError("Grafana telemetry data-source policies must be unique")
        return tuple(sorted(values, key=lambda value: value.uid))


class GrafanaSavedQueryTemplateV1(Contract):
    tenant_id: TenantId
    source_instance_id: str
    connector_installation_id: str
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    organization_id: Annotated[int, Field(ge=1)]
    dashboard_uid: ProviderUid
    panel_id: Annotated[int, Field(ge=0)]
    ref_id: QueryReference
    data_source_uid: ProviderUid
    plugin_kind: Literal["prometheus_mimir"]
    expression: NonBlank
    poll_revision: Annotated[int, Field(ge=1)]
    raw_custody_reference: CustodyReference
    raw_digest: Sha256Hex
    dashboard_content_digest: Sha256Hex
    required_compartments: Annotated[frozenset[NonBlank], Field(min_length=1)]
    template_digest: Sha256Hex

    @model_validator(mode="after")
    def template_digest_is_exact(self) -> GrafanaSavedQueryTemplateV1:
        if "$" in self.expression:
            raise ValueError("Grafana saved query contains an unbound variable")
        if self.template_digest != _template_digest(self):
            raise ValueError("Grafana saved-query template digest does not match")
        return self


class GrafanaTelemetryQueryWindowV1(Contract):
    from_time: datetime
    to_time: datetime

    @model_validator(mode="after")
    def window_is_ordered(self) -> GrafanaTelemetryQueryWindowV1:
        if (
            self.from_time.tzinfo is None
            or self.from_time.utcoffset() is None
            or self.to_time.tzinfo is None
            or self.to_time.utcoffset() is None
            or self.to_time <= self.from_time
        ):
            raise ValueError("Grafana telemetry window is malformed")
        return self


class GrafanaTelemetryCustodyReceiptV1(Contract):
    request_custody_reference: NonBlank
    response_custody_reference: NonBlank
    request_digest: Sha256Hex
    response_digest: Sha256Hex


class GrafanaTelemetryCustody(Protocol):
    def store(
        self, *, request_bytes: bytes, response_bytes: bytes
    ) -> GrafanaTelemetryCustodyReceiptV1: ...


class GrafanaMetricSeriesV1(Contract):
    labels: tuple[tuple[str, str], ...]
    points: tuple[tuple[int, float], ...]


class GrafanaTelemetrySnapshotV1(Contract):
    status: Literal["available", "parked"]
    parked_reason: (
        Literal["malformed_response", "series_limit_exceeded", "point_limit_exceeded"] | None
    )
    tenant_id: TenantId
    source_instance_id: str
    connector_installation_id: str
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    template_digest: Sha256Hex
    data_source_uid: NonBlank
    plugin_kind: Literal["prometheus_mimir"]
    window: GrafanaTelemetryQueryWindowV1
    observed_at: datetime
    evidence_ids: tuple[EvidenceId, ...]
    custody: GrafanaTelemetryCustodyReceiptV1
    series: tuple[GrafanaMetricSeriesV1, ...]

    @model_validator(mode="after")
    def status_matches_payload(self) -> GrafanaTelemetrySnapshotV1:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Grafana telemetry observation time must be timezone-aware")
        if (self.status == "available") != (self.parked_reason is None):
            raise ValueError("Grafana telemetry status and parked reason differ")
        if self.status == "parked" and self.series:
            raise ValueError("parked Grafana telemetry cannot expose partial series")
        return self


def normalize_grafana_saved_queries_v1(
    configuration: GrafanaInstallationConfigV1,
    page: GrafanaRawPageV1,
    page_custody: GrafanaSavedQueryPageCustodyV1,
    policy: GrafanaTelemetryPolicyV1,
    *,
    poll_revision: int,
) -> tuple[GrafanaSavedQueryTemplateV1, ...]:
    config = GrafanaInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    source = GrafanaRawPageV1.model_validate(page.model_dump(mode="python"), strict=True)
    custody = GrafanaSavedQueryPageCustodyV1.model_validate(
        page_custody.model_dump(mode="python"), strict=True
    )
    rules = GrafanaTelemetryPolicyV1.model_validate(policy.model_dump(mode="python"), strict=True)
    authority = grafana_authority_digest_v1(config)
    if (
        source.kind is not GrafanaRawPageKindV1.DASHBOARDS
        or source.installation_generation != config.installation_generation
        or source.authority_digest != authority
        or source.raw_digest != hashlib.sha256(source.raw_response).hexdigest()
        or custody.installation_generation != source.installation_generation
        or custody.authority_digest != source.authority_digest
        or custody.page_resource_id != source.resource_id
        or custody.raw_digest != source.raw_digest
        or poll_revision < 1
    ):
        raise GrafanaMalformedResponse("Grafana saved-query custody is not current")
    payload = _json_object(source.raw_response)
    items = payload.get("items")
    if type(items) is not list:
        raise GrafanaMalformedResponse("Grafana saved-query dashboard page is malformed")
    if _contains_secret_field(payload):
        raise GrafanaMalformedResponse("Grafana saved-query payload contains a secret field")
    data_sources = {item.uid: item for item in rules.data_sources}
    audiences = {
        item.resource_uid: item.required_compartments
        for item in config.resource_audiences
        if item.resource_kind == "dashboard"
    }
    dashboard_digests = {
        item.uid: item.content_digest
        for item in normalize_grafana_configuration_page_v1(
            config, source, poll_revision=poll_revision
        )
        if item.kind.value == "dashboard"
    }
    templates: list[GrafanaSavedQueryTemplateV1] = []
    for raw_item in items:
        item = _object(raw_item, "dashboard")
        metadata = _object(item.get("metadata"), "dashboard metadata")
        spec = _object(item.get("spec"), "dashboard spec")
        dashboard_uid = _text(metadata.get("name"), "dashboard UID")
        if dashboard_uid not in config.selected_dashboard_uids:
            continue
        compartments = audiences.get(dashboard_uid)
        if compartments is None:
            raise GrafanaMalformedResponse("Grafana saved-query dashboard lacks an audience")
        for panel in _panels(spec.get("panels", [])):
            panel_id = _integer(panel.get("id"), "panel ID")
            panel_source = _data_source(panel.get("datasource"))
            targets = panel.get("targets", [])
            if type(targets) is not list:
                raise GrafanaMalformedResponse("Grafana panel targets are malformed")
            for raw_target in targets:
                target = _object(raw_target, "query target")
                expression = _text(target.get("expr"), "Prometheus expression", maximum=16_384)
                if "$" in expression:
                    raise GrafanaMalformedResponse(
                        "Grafana saved query contains an unbound variable"
                    )
                ref_id = _text(target.get("refId"), "query reference", maximum=128)
                target_source = _data_source(target.get("datasource")) or panel_source
                if target_source is None or target_source[0] != "prometheus":
                    continue
                source_policy = data_sources.get(target_source[1])
                if source_policy is None:
                    raise GrafanaMalformedResponse("Grafana saved query data source is not allowed")
                provisional = GrafanaSavedQueryTemplateV1.model_construct(
                    tenant_id=config.tenant_id,
                    source_instance_id=str(config.source_instance_id),
                    connector_installation_id=config.connector_installation_id,
                    installation_generation=config.installation_generation,
                    authority_digest=authority,
                    organization_id=config.expected_organization_id,
                    dashboard_uid=dashboard_uid,
                    panel_id=panel_id,
                    ref_id=ref_id,
                    data_source_uid=source_policy.uid,
                    plugin_kind=source_policy.plugin_kind,
                    expression=expression,
                    poll_revision=poll_revision,
                    raw_custody_reference=custody.custody_resource_id,
                    raw_digest=source.raw_digest,
                    dashboard_content_digest=dashboard_digests[dashboard_uid],
                    required_compartments=(compartments | source_policy.required_compartments),
                    template_digest="0" * 64,
                )
                templates.append(
                    GrafanaSavedQueryTemplateV1(
                        tenant_id=config.tenant_id,
                        source_instance_id=str(config.source_instance_id),
                        connector_installation_id=config.connector_installation_id,
                        installation_generation=config.installation_generation,
                        authority_digest=authority,
                        organization_id=config.expected_organization_id,
                        dashboard_uid=dashboard_uid,
                        panel_id=panel_id,
                        ref_id=ref_id,
                        data_source_uid=source_policy.uid,
                        plugin_kind=source_policy.plugin_kind,
                        expression=expression,
                        poll_revision=poll_revision,
                        raw_custody_reference=custody.custody_resource_id,
                        raw_digest=source.raw_digest,
                        dashboard_content_digest=dashboard_digests[dashboard_uid],
                        required_compartments=(compartments | source_policy.required_compartments),
                        template_digest=_template_digest(provisional),
                    )
                )
    identities = {(item.dashboard_uid, item.panel_id, item.ref_id) for item in templates}
    if len(identities) != len(templates):
        raise GrafanaMalformedResponse("Grafana saved-query identity is duplicated")
    return tuple(
        sorted(templates, key=lambda item: (item.dashboard_uid, item.panel_id, item.ref_id))
    )


class GrafanaPrometheusTelemetryClientV1:
    def __init__(
        self,
        configuration: GrafanaInstallationConfigV1,
        policy: GrafanaTelemetryPolicyV1,
        credential: SourceRuntimeCredentialV1,
        *,
        custody: GrafanaTelemetryCustody,
    ) -> None:
        self._configuration = GrafanaInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        self._policy = GrafanaTelemetryPolicyV1.model_validate(
            policy.model_dump(mode="python"), strict=True
        )
        limits = SourceHttpLimitsV1.model_validate(
            {
                **self._configuration.http_limits.model_dump(mode="python"),
                "max_response_bytes": self._policy.max_response_bytes,
            },
            strict=True,
        )
        self._http = SourceHttpClient(
            base_url=self._configuration.base_url,
            credential=credential,
            limits=limits,
            default_headers={"X-Grafana-Org-Id": str(self._configuration.expected_organization_id)},
        )
        self._custody = custody
        self._concurrency = threading.BoundedSemaphore(self._policy.max_concurrent_queries)

    def execute(
        self,
        template: GrafanaSavedQueryTemplateV1,
        *,
        current_dashboard_head: GrafanaLifecycleStateV1,
        window: GrafanaTelemetryQueryWindowV1,
        principal: PrincipalContext,
        evidence_ids: tuple[EvidenceId, ...],
        observed_at: datetime,
    ) -> GrafanaTelemetrySnapshotV1:
        query = GrafanaSavedQueryTemplateV1.model_validate(
            template.model_dump(mode="python"), strict=True
        )
        time_window = GrafanaTelemetryQueryWindowV1.model_validate(
            window.model_dump(mode="python"), strict=True
        )
        config = self._configuration
        if not config.enabled or not self._policy.enabled:
            raise GrafanaAcquisitionError("Grafana telemetry query profile is disabled")
        authority = grafana_authority_digest_v1(config)
        if (
            query.tenant_id != config.tenant_id
            or query.source_instance_id != config.source_instance_id
            or query.connector_installation_id != config.connector_installation_id
            or query.installation_generation != config.installation_generation
            or query.authority_digest != authority
        ):
            raise GrafanaAcquisitionError("Grafana telemetry template authority is not current")
        head = GrafanaLifecycleStateV1.model_validate(
            current_dashboard_head.model_dump(mode="python"), strict=True
        )
        if (
            head.tenant_id != config.tenant_id
            or head.source_instance_id != config.source_instance_id
            or head.connector_installation_id != config.connector_installation_id
            or head.installation_generation != config.installation_generation
            or head.resource_kind is not GrafanaLifecycleResourceKindV1.DASHBOARD
            or head.resource_id != query.dashboard_uid
            or head.collection_version != query.poll_revision
            or head.lifecycle_state != "active"
            or head.fact_digest != query.dashboard_content_digest
        ):
            raise GrafanaAcquisitionError("Grafana telemetry dashboard template is not current")
        source_policy = next(
            (item for item in self._policy.data_sources if item.uid == query.data_source_uid), None
        )
        if source_policy is None or source_policy.plugin_kind != query.plugin_kind:
            raise GrafanaAcquisitionError("Grafana telemetry data source is not allowed")
        dashboard_audience = next(
            (
                item.required_compartments
                for item in config.resource_audiences
                if item.resource_kind == "dashboard" and item.resource_uid == query.dashboard_uid
            ),
            None,
        )
        if (
            query.dashboard_uid not in config.selected_dashboard_uids
            or dashboard_audience is None
            or query.required_compartments
            != dashboard_audience | source_policy.required_compartments
        ):
            raise GrafanaAcquisitionError("Grafana telemetry template audience is not current")
        if principal.tenant_id != config.tenant_id or not (
            query.required_compartments <= principal.compartments
        ):
            raise GrafanaAcquisitionError("Grafana telemetry audience is not authorized")
        duration = (time_window.to_time - time_window.from_time).total_seconds()
        if duration > self._policy.max_window_seconds:
            raise GrafanaAcquisitionError("Grafana telemetry window exceeds the trusted bound")
        if (
            not evidence_ids
            or len(evidence_ids) > 16
            or len(set(evidence_ids)) != len(evidence_ids)
            or observed_at.tzinfo is None
            or observed_at.utcoffset() is None
        ):
            raise GrafanaAcquisitionError("Grafana telemetry request lineage is malformed")
        payload: dict[str, object] = {
            "from": str(int(time_window.from_time.timestamp() * 1000)),
            "to": str(int(time_window.to_time.timestamp() * 1000)),
            "queries": [
                {
                    "datasource": {"type": "prometheus", "uid": query.data_source_uid},
                    "expr": query.expression,
                    "maxDataPoints": self._policy.max_points_per_series,
                    "refId": query.ref_id,
                }
            ],
        }
        request_bytes = _json_bytes(payload)
        if not self._concurrency.acquire(blocking=False):
            raise GrafanaAcquisitionError("Grafana telemetry concurrency bound is exhausted")
        try:
            response = self._http.post_json_bytes("/api/ds/query", payload)
            custody = self._custody.store(request_bytes=request_bytes, response_bytes=response.raw)
        finally:
            self._concurrency.release()
        if (
            custody.request_digest != hashlib.sha256(request_bytes).hexdigest()
            or custody.response_digest != hashlib.sha256(response.raw).hexdigest()
        ):
            raise GrafanaAcquisitionError("Grafana telemetry custody receipt is inconsistent")
        series: tuple[GrafanaMetricSeriesV1, ...]
        parked_reason: (
            Literal["malformed_response", "series_limit_exceeded", "point_limit_exceeded"] | None
        )
        if response.content_type != "application/json":
            series, parked_reason = (), "malformed_response"
        else:
            series, parked_reason = _parse_series(
                response.raw,
                ref_id=query.ref_id,
                max_series=self._policy.max_series,
                max_points=self._policy.max_points_per_series,
                from_milliseconds=int(time_window.from_time.timestamp() * 1000),
                to_milliseconds=int(time_window.to_time.timestamp() * 1000),
            )
        return GrafanaTelemetrySnapshotV1(
            status="parked" if parked_reason is not None else "available",
            parked_reason=parked_reason,
            tenant_id=config.tenant_id,
            source_instance_id=str(config.source_instance_id),
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
            authority_digest=authority,
            template_digest=query.template_digest,
            data_source_uid=query.data_source_uid,
            plugin_kind=query.plugin_kind,
            window=time_window,
            observed_at=observed_at,
            evidence_ids=tuple(sorted(evidence_ids)),
            custody=custody,
            series=series if parked_reason is None else (),
        )


def _parse_series(
    raw: bytes,
    *,
    ref_id: str,
    max_series: int,
    max_points: int,
    from_milliseconds: int,
    to_milliseconds: int,
) -> tuple[
    tuple[GrafanaMetricSeriesV1, ...],
    Literal["malformed_response", "series_limit_exceeded", "point_limit_exceeded"] | None,
]:
    try:
        payload = _json_object(raw)
        results = _object(payload.get("results"), "query results")
        if set(results) != {ref_id}:
            raise ValueError
        result = _object(results[ref_id], "query result")
        frames = result.get("frames")
        if type(frames) is not list:
            raise ValueError
        if len(frames) > max_series:
            return (), "series_limit_exceeded"
        series: list[GrafanaMetricSeriesV1] = []
        for raw_frame in frames:
            frame = _object(raw_frame, "query frame")
            schema = _object(frame.get("schema"), "query schema")
            fields = schema.get("fields")
            data = _object(frame.get("data"), "query data")
            values = data.get("values")
            if (
                type(fields) is not list
                or len(fields) != 2
                or type(values) is not list
                or len(values) != 2
            ):
                raise ValueError
            times, numbers = values
            if type(times) is not list or type(numbers) is not list or len(times) != len(numbers):
                raise ValueError
            if len(times) > max_points:
                return (), "point_limit_exceeded"
            time_field = _object(fields[0], "time field")
            value_field = _object(fields[1], "value field")
            if time_field.get("type") != "time" or value_field.get("type") != "number":
                raise ValueError
            raw_labels = value_field.get("labels", {})
            labels = _string_map(raw_labels, "series labels")
            points: list[tuple[int, float]] = []
            for timestamp, number in zip(times, numbers, strict=True):
                if (
                    type(timestamp) is not int
                    or not from_milliseconds <= timestamp <= to_milliseconds
                    or type(number) not in {int, float}
                ):
                    raise ValueError
                numeric = float(number)
                if not math.isfinite(numeric):
                    raise ValueError
                if points and timestamp <= points[-1][0]:
                    raise ValueError
                points.append((timestamp, numeric))
            series.append(
                GrafanaMetricSeriesV1(labels=tuple(sorted(labels.items())), points=tuple(points))
            )
        if len({item.labels for item in series}) != len(series):
            raise ValueError
        return tuple(sorted(series, key=lambda item: item.labels)), None
    except (GrafanaMalformedResponse, ValueError, TypeError, KeyError):
        return (), "malformed_response"


def _json_object(raw: bytes) -> dict[str, object]:
    def pairs(values: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in values:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result

    try:
        value = json.loads(
            raw,
            object_pairs_hook=pairs,
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise GrafanaMalformedResponse("Grafana telemetry JSON is malformed") from error
    if type(value) is not dict:
        raise GrafanaMalformedResponse("Grafana telemetry JSON is not an object")
    return value


def _contains_secret_field(value: object) -> bool:
    forbidden = {
        "authorization",
        "basicauth",
        "httpheadername",
        "httpheadervalue",
        "password",
        "secret",
        "securejsondata",
        "token",
    }
    if type(value) is dict:
        return any(
            key.casefold() in forbidden or _contains_secret_field(item)
            for key, item in value.items()
        )
    if type(value) is list:
        return any(_contains_secret_field(item) for item in value)
    return False


def _panels(value: object) -> tuple[dict[str, object], ...]:
    if type(value) is not list:
        raise GrafanaMalformedResponse("Grafana dashboard panels are malformed")
    result: list[dict[str, object]] = []
    for item in value:
        panel = _object(item, "dashboard panel")
        result.append(panel)
        if "panels" in panel:
            result.extend(_panels(panel["panels"]))
    return tuple(result)


def _data_source(value: object) -> tuple[str, str] | None:
    if value is None:
        return None
    item = _object(value, "data source")
    return _text(item.get("type"), "data-source type"), _text(item.get("uid"), "data-source UID")


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise GrafanaMalformedResponse(f"Grafana {label} is malformed")
    return value


def _text(value: object, label: str, *, maximum: int = 4096) -> str:
    if (
        type(value) is not str
        or not value.strip()
        or len(value) > maximum
        or any(ord(c) < 32 for c in value)
    ):
        raise GrafanaMalformedResponse(f"Grafana {label} is malformed")
    return value


def _integer(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise GrafanaMalformedResponse(f"Grafana {label} is malformed")
    return value


def _string_map(value: object, label: str) -> dict[str, str]:
    if type(value) is not dict or not all(
        type(key) is str and type(item) is str for key, item in value.items()
    ):
        raise GrafanaMalformedResponse(f"Grafana {label} is malformed")
    return value


def _template_digest(template: GrafanaSavedQueryTemplateV1) -> str:
    return hashlib.sha256(
        _json_bytes(template.model_dump(mode="json", exclude={"template_digest"}))
    ).hexdigest()


def _json_bytes(value: Mapping[str, object] | object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
