from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import cast

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .mcp_types import (
    GrafanaMcpCycleManifestV1,
    GrafanaMcpInstallationAuthorityV1,
    GrafanaMcpPrincipalV1,
    GrafanaMcpRunResultV1,
    grafana_mcp_exchange_digest_v1,
)
from .normalization import (
    normalize_grafana_annotation_page_v1,
    normalize_grafana_configuration_page_v1,
)
from .types import (
    GrafanaAnnotationRevisionV1,
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaOperationalResourceRevisionV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
)


class GrafanaMcpShapeError(McpIngestionError):
    """A custodied Grafana MCP result does not match the qualified source profile."""


class GrafanaMcpIngestionV1:
    def __init__(
        self,
        authority: GrafanaMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
        verified_organization: tuple[int, str] | None = None,
    ) -> None:
        if not authority.source.enabled:
            raise ValueError("Grafana MCP ingestion requires enabled authority")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker
        expected_organization = (
            authority.source.expected_organization_id,
            authority.source.expected_organization_name,
        )
        if verified_organization is not None and verified_organization != expected_organization:
            raise ValueError("Grafana MCP verified organization does not match authority")
        self._verified_organization = verified_organization
        self._exchanges: list[McpCapturedExchangeV1] = []
        self._receipts: list[tuple[str, McpIngestionReceiptV1]] = []
        self._calls = 0

    async def ingest(
        self,
        *,
        observed_at: datetime,
        annotation_from_milliseconds: int,
        annotation_to_milliseconds: int,
        poll_revision: int,
    ) -> GrafanaMcpRunResultV1:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Grafana MCP observation time must be timezone-aware")
        if poll_revision < 1:
            raise ValueError("Grafana MCP poll revision must be positive")
        if (
            annotation_from_milliseconds < 0
            or annotation_to_milliseconds <= annotation_from_milliseconds
        ):
            raise ValueError("Grafana MCP annotation window must be increasing")

        catalog = await self._client.discover()
        self._validate_catalog(catalog)
        principal = _principal(
            await self._call(
                "user_info",
                {},
                resource_kind="grafana_mcp_principal",
                resource_id="current",
                observed_at=observed_at,
            ),
            self._authority,
            verified_organization=self._verified_organization,
        )

        pages: list[GrafanaRawPageV1] = []
        resources: list[GrafanaOperationalResourceRevisionV1] = []
        for uid in self._authority.source.selected_dashboard_uids:
            exchange = await self._call(
                "get_dashboard_by_uid",
                {"uid": uid},
                resource_kind="grafana_mcp_dashboard",
                resource_id=uid,
                observed_at=observed_at,
            )
            page = _dashboard_page(exchange, uid, self._authority)
            pages.append(page)
            resources.extend(
                normalize_grafana_configuration_page_v1(
                    self._authority.source, page, poll_revision=poll_revision
                )
            )

        for uid in self._authority.source.selected_alert_rule_uids:
            exchange = await self._call(
                "alerting_rules_read",
                {"operation": "get", "rule_uid": uid},
                resource_kind="grafana_mcp_alert_rule",
                resource_id=uid,
                observed_at=observed_at,
            )
            page = _alert_rule_page(exchange, uid, self._authority)
            pages.append(page)
            resources.extend(
                normalize_grafana_configuration_page_v1(
                    self._authority.source, page, poll_revision=poll_revision
                )
            )

        annotations: list[GrafanaAnnotationRevisionV1] = []
        for scope in self._authority.source.annotation_scopes:
            scope_pages = await self._annotation_pages(
                scope,
                from_milliseconds=annotation_from_milliseconds,
                to_milliseconds=annotation_to_milliseconds,
                observed_at=observed_at,
            )
            pages.extend(scope_pages)
            for page in scope_pages:
                annotations.extend(
                    normalize_grafana_annotation_page_v1(
                        self._authority.source, page, poll_revision=poll_revision
                    )
                )
        annotations = list(_deduplicate_annotations(tuple(annotations)))

        profile_digest = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        manifest = GrafanaMcpCycleManifestV1(
            installation_generation=self._authority.source.installation_generation,
            principal_login=principal.login,
            organization_id=principal.current_organization_id,
            tool_catalog_digest=catalog.digest,
            tool_profile_digest=profile_digest,
            exchange_digests=tuple(
                grafana_mcp_exchange_digest_v1(exchange) for exchange in self._exchanges
            ),
            dashboard_uids=self._authority.source.selected_dashboard_uids,
            alert_rule_uids=self._authority.source.selected_alert_rule_uids,
            annotation_ids=tuple(sorted({item.annotation_id for item in annotations})),
            complete=True,
        )
        return GrafanaMcpRunResultV1(
            catalog=catalog,
            principal=principal,
            manifest=manifest,
            derived_pages=tuple(pages),
            configuration_resources=tuple(resources),
            annotations=tuple(annotations),
            exchanges=tuple(self._exchanges),
            call_receipts=tuple(self._receipts),
        )

    def _validate_catalog(self, catalog: McpToolCatalogV1) -> None:
        try:
            profile = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        except ValueError as error:
            raise McpIngestionError("Grafana MCP catalog omitted a required tool") from error
        if profile != self._authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("Grafana MCP selected tool profile changed")

    async def _annotation_pages(
        self,
        scope: GrafanaAnnotationScopeV1,
        *,
        from_milliseconds: int,
        to_milliseconds: int,
        observed_at: datetime,
    ) -> tuple[GrafanaRawPageV1, ...]:
        limits = self._authority.source.limits
        if to_milliseconds - from_milliseconds > limits.max_annotation_slice_milliseconds:
            boundary = min(
                from_milliseconds + limits.max_annotation_slice_milliseconds, to_milliseconds
            )
            return (
                *await self._annotation_pages(
                    scope,
                    from_milliseconds=from_milliseconds,
                    to_milliseconds=boundary,
                    observed_at=observed_at,
                ),
                *await self._annotation_pages(
                    scope,
                    from_milliseconds=boundary,
                    to_milliseconds=to_milliseconds,
                    observed_at=observed_at,
                ),
            )
        arguments: dict[str, JsonValue] = {
            "from": from_milliseconds,
            "to": to_milliseconds,
            "limit": limits.annotation_page_size,
        }
        if scope.dashboard_uid is not None:
            arguments["dashboardUid"] = scope.dashboard_uid
        if scope.tags:
            arguments["tags"] = list(scope.tags)
        scope_id = grafana_annotation_scope_resource_id_v1(scope)
        exchange = await self._call(
            "get_annotations",
            arguments,
            resource_kind="grafana_mcp_annotation_window",
            resource_id=f"{scope_id}/{from_milliseconds}/{to_milliseconds}",
            observed_at=observed_at,
        )
        page = _annotation_page(
            exchange,
            scope,
            from_milliseconds=from_milliseconds,
            to_milliseconds=to_milliseconds,
            authority=self._authority,
        )
        if not page.saturated:
            return (page,)
        duration = to_milliseconds - from_milliseconds
        if duration < limits.minimum_annotation_slice_milliseconds * 2:
            raise McpIngestionError("Grafana MCP annotation minimum time slice remains saturated")
        midpoint = from_milliseconds + duration // 2
        return (
            *await self._annotation_pages(
                scope,
                from_milliseconds=from_milliseconds,
                to_milliseconds=midpoint,
                observed_at=observed_at,
            ),
            *await self._annotation_pages(
                scope,
                from_milliseconds=midpoint,
                to_milliseconds=to_milliseconds,
                observed_at=observed_at,
            ),
        )

    async def _call(
        self,
        tool_name: str,
        arguments: dict[str, JsonValue],
        *,
        resource_kind: str,
        resource_id: str,
        observed_at: datetime,
    ) -> McpCapturedExchangeV1:
        self._calls += 1
        if self._calls > self._authority.source.limits.max_requests:
            raise McpIngestionError("Grafana MCP request bound exceeded")
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self._authority.mcp,
                resource_kind=resource_kind,
                resource_id=resource_id,
                tool_name=tool_name,
                arguments=arguments,
                observed_at=observed_at,
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.grafana",
            tool_name=tool_name,
            arguments=arguments,
            observed_at=observed_at,
        )
        exchange = await execute_mcp_tool_call_v1(self._authority.mcp, plan, self._client)
        receipt = capture_mcp_exchange_v1(
            self._authority.mcp,
            plan,
            exchange,
            objects=self._objects,
            broker=self._broker,
        )
        self._exchanges.append(exchange)
        self._receipts.append((tool_name, receipt))
        return exchange


def _structured(exchange: McpCapturedExchangeV1, *, label: str) -> JsonValue:
    value = exchange.derived_structured_content
    if value is None:
        raise GrafanaMcpShapeError(f"Grafana MCP {label} has no qualified structured result")
    exact = exchange.result.get("structuredContent")
    if exact is not None and exact != value:
        raise GrafanaMcpShapeError(f"Grafana MCP {label} derived content disagrees with result")
    return value


def _object(exchange: McpCapturedExchangeV1, *, label: str) -> dict[str, object]:
    value = _structured(exchange, label=label)
    if type(value) is not dict:
        raise GrafanaMcpShapeError(f"Grafana MCP {label} is not a qualified object")
    return cast(dict[str, object], value)


def _principal(
    exchange: McpCapturedExchangeV1,
    authority: GrafanaMcpInstallationAuthorityV1,
    *,
    verified_organization: tuple[int, str] | None,
) -> GrafanaMcpPrincipalV1:
    value = _object(exchange, label="principal")
    required = {"login", "email", "name", "isGrafanaAdmin", "currentOrgId", "orgs"}
    if not required <= set(value) or not set(value) <= required | {"usage"}:
        raise GrafanaMcpShapeError("Grafana MCP principal has invalid fields")
    if value["login"] != authority.expected_principal_login:
        raise McpIngestionError("Grafana MCP authorized an unexpected principal")
    org_id = value["currentOrgId"]
    if org_id != authority.source.expected_organization_id:
        raise McpIngestionError("Grafana MCP authorized an unexpected organization")
    organizations = value["orgs"]
    if type(organizations) is list:
        matches = [
            org
            for org in cast(list[object], organizations)
            if type(org) is dict
            and org.get("orgId") == org_id
            and org.get("name") == authority.source.expected_organization_name
        ]
        if len(matches) != 1:
            raise McpIngestionError("Grafana MCP organization identity did not match authority")
    elif organizations is None:
        expected = (org_id, authority.source.expected_organization_name)
        if verified_organization != expected:
            raise McpIngestionError("Grafana MCP authorized an unexpected organization")
    else:
        raise McpIngestionError("Grafana MCP organization identity did not match authority")
    try:
        return GrafanaMcpPrincipalV1.model_validate(
            {
                "login": value["login"],
                "email": value["email"],
                "name": value["name"],
                "current_organization_id": org_id,
                "current_organization_name": authority.source.expected_organization_name,
            },
            strict=True,
        )
    except ValueError as error:
        raise GrafanaMcpShapeError("Grafana MCP principal has invalid values") from error


def _raw_page(
    authority: GrafanaMcpInstallationAuthorityV1,
    *,
    kind: GrafanaRawPageKindV1,
    resource_id: str,
    payload: object,
    window_from_milliseconds: int | None = None,
    window_to_milliseconds: int | None = None,
    saturated: bool = False,
) -> GrafanaRawPageV1:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    count = (
        len(payload.get("items", [])) if type(payload) is dict else len(cast(list[object], payload))
    )
    return GrafanaRawPageV1(
        installation_generation=authority.source.installation_generation,
        authority_digest=grafana_authority_digest_v1(authority.source),
        kind=kind,
        resource_id=resource_id,
        window_from_milliseconds=window_from_milliseconds,
        window_to_milliseconds=window_to_milliseconds,
        item_count=count,
        saturated=saturated,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )


def _dashboard_page(
    exchange: McpCapturedExchangeV1,
    selected_uid: str,
    authority: GrafanaMcpInstallationAuthorityV1,
) -> GrafanaRawPageV1:
    value = _object(exchange, label="dashboard")
    if not {"dashboard", "isV2"} <= set(value) or not set(value) <= {
        "dashboard",
        "meta",
        "apiVersion",
        "isV2",
    }:
        raise GrafanaMcpShapeError("Grafana MCP dashboard has invalid fields")
    dashboard = value["dashboard"]
    meta = value.get("meta", {})
    is_v2 = value["isV2"]
    if type(dashboard) is not dict or type(meta) is not dict or type(is_v2) is not bool:
        raise GrafanaMcpShapeError("Grafana MCP dashboard has invalid values")
    embedded_uid = dashboard.get("uid")
    if embedded_uid is not None and embedded_uid != selected_uid:
        raise GrafanaMcpShapeError("Grafana MCP selected dashboard identity changed")
    if not is_v2 and embedded_uid != selected_uid:
        raise GrafanaMcpShapeError("Grafana MCP selected dashboard identity changed")
    folder_uid = meta.get("folderUid")
    if folder_uid is not None and type(folder_uid) is not str:
        raise GrafanaMcpShapeError("Grafana MCP dashboard folder is malformed")
    if authority.source.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1:
        payload: object = {
            "apiVersion": "dashboard.grafana.app/v1",
            "items": [
                {
                    "apiVersion": "dashboard.grafana.app/v1",
                    "kind": "Dashboard",
                    "metadata": {
                        "annotations": ({"grafana.app/folder": folder_uid} if folder_uid else {}),
                        "name": selected_uid,
                        "namespace": authority.source.api_namespace,
                    },
                    "spec": dashboard,
                }
            ],
            "kind": "DashboardList",
            "metadata": {},
        }
    else:
        title = dashboard.get("title")
        tags = dashboard.get("tags", [])
        payload = [
            {
                "folderUid": folder_uid,
                "tags": tags,
                "title": title,
                "type": "dash-db",
                "uid": selected_uid,
            }
        ]
    return _raw_page(
        authority,
        kind=GrafanaRawPageKindV1.DASHBOARDS,
        resource_id=selected_uid,
        payload=payload,
    )


def _alert_rule_page(
    exchange: McpCapturedExchangeV1,
    selected_uid: str,
    authority: GrafanaMcpInstallationAuthorityV1,
) -> GrafanaRawPageV1:
    value = _object(exchange, label="alert rule")
    required = {"uid", "title", "folder_uid", "rule_group"}
    if not required <= set(value) or value["uid"] != selected_uid:
        raise GrafanaMcpShapeError("Grafana MCP selected alert rule identity changed")
    mapping = {
        "condition": "condition",
        "data": "data",
        "exec_err_state": "execErrState",
        "for": "for",
        "is_paused": "isPaused",
        "keep_firing_for": "keepFiringFor",
        "labels": "labels",
        "no_data_state": "noDataState",
        "notification_settings": "notification_settings",
        "record": "record",
        "annotations": "annotations",
    }
    item = {
        "uid": value["uid"],
        "title": value["title"],
        "folderUID": value["folder_uid"],
        "ruleGroup": value["rule_group"],
        **{target: value[source] for source, target in mapping.items() if source in value},
    }
    return _raw_page(
        authority,
        kind=GrafanaRawPageKindV1.ALERT_RULES,
        resource_id=selected_uid,
        payload=[item],
    )


def _annotation_page(
    exchange: McpCapturedExchangeV1,
    scope: GrafanaAnnotationScopeV1,
    *,
    from_milliseconds: int,
    to_milliseconds: int,
    authority: GrafanaMcpInstallationAuthorityV1,
) -> GrafanaRawPageV1:
    value = _object(exchange, label="annotations")
    if set(value) != {"Payload"} or type(value["Payload"]) is not list:
        raise GrafanaMcpShapeError("Grafana MCP annotations have invalid fields")
    payload = cast(list[object], value["Payload"])
    required_tags = set(scope.tags)
    for item in payload:
        if type(item) is not dict:
            raise GrafanaMcpShapeError("Grafana MCP annotation item is malformed")
        if scope.dashboard_uid is not None and item.get("dashboardUID") != scope.dashboard_uid:
            raise GrafanaMcpShapeError("Grafana MCP annotation escaped its dashboard scope")
        tags = item.get("tags", [])
        if type(tags) is not list or any(type(tag) is not str for tag in tags):
            raise GrafanaMcpShapeError("Grafana MCP annotation tags are malformed")
        if not required_tags <= set(tags):
            raise GrafanaMcpShapeError("Grafana MCP annotation escaped its tag scope")
    return _raw_page(
        authority,
        kind=GrafanaRawPageKindV1.ANNOTATIONS,
        resource_id=grafana_annotation_scope_resource_id_v1(scope),
        payload=payload,
        window_from_milliseconds=from_milliseconds,
        window_to_milliseconds=to_milliseconds,
        saturated=len(payload) == authority.source.limits.annotation_page_size,
    )


def _deduplicate_annotations(
    annotations: tuple[GrafanaAnnotationRevisionV1, ...],
) -> tuple[GrafanaAnnotationRevisionV1, ...]:
    by_identity: dict[str, GrafanaAnnotationRevisionV1] = {}
    ordered: list[GrafanaAnnotationRevisionV1] = []
    for annotation in annotations:
        previous = by_identity.get(annotation.annotation_id)
        if previous is None:
            by_identity[annotation.annotation_id] = annotation
            ordered.append(annotation)
        elif previous.content_digest != annotation.content_digest:
            raise McpIngestionError("Grafana MCP annotation identity conflict")
    return tuple(ordered)


__all__ = ["GrafanaMcpIngestionV1", "GrafanaMcpShapeError"]
