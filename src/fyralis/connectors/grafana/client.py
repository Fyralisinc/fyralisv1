from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Callable, Mapping

from fyralis.connectors.grafana.errors import (
    GrafanaAccessOrExistenceUnknown,
    GrafanaAcquisitionError,
    GrafanaAuthenticationError,
    GrafanaMalformedResponse,
)
from fyralis.connectors.grafana.types import (
    GrafanaAlertRuleReferenceV1,
    GrafanaApiProfileV1,
    GrafanaCapabilityV1,
    GrafanaDashboardReferenceV1,
    GrafanaFolderReferenceV1,
    GrafanaInstallationConfigV1,
    GrafanaResourceDiscoveryV1,
    GrafanaServerIdentityV1,
    grafana_authority_digest_v1,
)
from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)

_VERSION = re.compile(r"^(?P<major>[1-9][0-9]*)\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$")
_CAPABILITIES = (
    GrafanaCapabilityV1.ALERT_RULE_INVENTORY,
    GrafanaCapabilityV1.DASHBOARD_INVENTORY,
    GrafanaCapabilityV1.FOLDER_INVENTORY,
)


def _exact_object(
    value: object,
    *,
    required: frozenset[str],
    optional: frozenset[str] = frozenset(),
    label: str,
) -> dict[str, object]:
    if type(value) is not dict:
        raise GrafanaMalformedResponse(f"Grafana returned malformed {label}")
    keys = frozenset(value)
    if not required <= keys or not keys <= required | optional:
        raise GrafanaMalformedResponse(f"Grafana returned malformed {label}")
    return value


def _string(value: object, *, label: str, maximum: int = 4096) -> str:
    if type(value) is not str or not value.strip() or len(value) > maximum:
        raise GrafanaMalformedResponse(f"Grafana returned malformed {label}")
    return value


def _integer(value: object, *, label: str) -> int:
    if type(value) is not int or value < 1:
        raise GrafanaMalformedResponse(f"Grafana returned malformed {label}")
    return value


def _optional_string(value: object, *, label: str) -> str | None:
    if value is None:
        return None
    return _string(value, label=label)


def _deduplicate[T](values: list[T], *, identity: Callable[[T], str], label: str) -> tuple[T, ...]:
    result: list[T] = []
    seen: dict[str, T] = {}
    for value in values:
        uid = identity(value)
        previous = seen.get(uid)
        if previous is not None:
            if previous != value:
                raise GrafanaMalformedResponse(f"Grafana returned conflicting duplicate {label}")
            continue
        seen[uid] = value
        result.append(value)
    return tuple(result)


class GrafanaReadOnlyClientV1:
    """Strict bounded GF1 discovery client; no custody or canonical writes."""

    def __init__(
        self,
        configuration: GrafanaInstallationConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._configuration = configuration
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=credential,
            limits=configuration.http_limits,
            default_headers={"X-Grafana-Org-Id": str(configuration.expected_organization_id)},
            request_budget=configuration.limits.max_requests,
            sleep=sleep,
        )

    def __repr__(self) -> str:
        return (
            "GrafanaReadOnlyClientV1("
            f"base_url={self._configuration.base_url!r}, credential=**********)"
        )

    def discover_selected_resources(self) -> GrafanaResourceDiscoveryV1:
        if not self._configuration.enabled:
            raise GrafanaAcquisitionError("Grafana connector is disabled")
        try:
            server = self._verify_server()
            if self._configuration.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1:
                folders, folder_pages = self._app_folders()
                dashboards, dashboard_pages = self._app_dashboards()
            else:
                folders, folder_pages = self._legacy_folders()
                dashboards, dashboard_pages = self._legacy_dashboards()
            alert_rules = self._alert_rules()
            self._verify_selection(folders, dashboards, alert_rules)
            return GrafanaResourceDiscoveryV1(
                server=server,
                authority_digest=grafana_authority_digest_v1(self._configuration),
                capabilities=_CAPABILITIES,
                capability_digest=self._capability_digest(server),
                folders=folders,
                dashboards=dashboards,
                alert_rules=alert_rules,
                pages=folder_pages + dashboard_pages,
            )
        except SourceAuthenticationError as error:
            raise GrafanaAuthenticationError("Grafana authentication failed") from error
        except SourceAccessOrExistenceUnknown as error:
            raise GrafanaAccessOrExistenceUnknown(
                "Grafana access or existence is unknown"
            ) from error
        except SourceMalformedResponse as error:
            raise GrafanaMalformedResponse("Grafana returned malformed JSON") from error
        except SourceHttpError as error:
            raise GrafanaAcquisitionError(str(error)) from error

    def _capability_digest(self, server: GrafanaServerIdentityV1) -> str:
        basis = {
            "api_profile": server.api_profile,
            "capabilities": _CAPABILITIES,
            "major_version": server.major_version,
            "version": server.version,
        }
        raw = json.dumps(basis, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(raw).hexdigest()

    def _verify_server(self) -> GrafanaServerIdentityV1:
        health = _exact_object(
            self._http.get("/api/health").payload,
            required=frozenset({"database", "version"}),
            optional=frozenset({"commit"}),
            label="health response",
        )
        version = _string(health["version"], label="server version", maximum=128)
        match = _VERSION.fullmatch(version)
        if match is None:
            raise GrafanaMalformedResponse("Grafana returned malformed server version")
        major = int(match.group("major"))
        if major != self._configuration.expected_major_version:
            raise GrafanaAcquisitionError("Grafana server version does not match installation")

        organization = _exact_object(
            self._http.get("/api/org/").payload,
            required=frozenset({"id", "name"}),
            label="organization response",
        )
        organization_id = _integer(organization["id"], label="organization ID")
        organization_name = _string(organization["name"], label="organization name")
        if (
            organization_id != self._configuration.expected_organization_id
            or organization_name != self._configuration.expected_organization_name
        ):
            raise GrafanaAcquisitionError("Grafana organization does not match installation")
        return GrafanaServerIdentityV1(
            version=version,
            major_version=major,
            organization_id=organization_id,
            organization_name=organization_name,
            api_profile=self._configuration.api_profile,
        )

    def _app_folders(self) -> tuple[tuple[GrafanaFolderReferenceV1, ...], int]:
        path = f"/apis/folder.grafana.app/v1/namespaces/{self._configuration.api_namespace}/folders"
        values, pages = self._app_pages(path, kind="FolderList", label="folder")
        parsed: list[GrafanaFolderReferenceV1] = []
        for value in values:
            item = _exact_object(
                value,
                required=frozenset({"apiVersion", "kind", "metadata", "spec"}),
                label="folder",
            )
            if item["kind"] != "Folder":
                raise GrafanaMalformedResponse("Grafana returned malformed folder")
            metadata = _exact_object(
                item["metadata"],
                required=frozenset({"name", "namespace"}),
                optional=frozenset(
                    {
                        "annotations",
                        "creationTimestamp",
                        "generation",
                        "labels",
                        "resourceVersion",
                        "uid",
                    }
                ),
                label="folder metadata",
            )
            spec = _exact_object(item["spec"], required=frozenset({"title"}), label="folder spec")
            parsed.append(
                GrafanaFolderReferenceV1(
                    uid=_string(metadata["name"], label="folder UID"),
                    title=_string(spec["title"], label="folder title"),
                )
            )
        if len(parsed) > self._configuration.limits.max_folders:
            raise GrafanaMalformedResponse("Grafana folder bound exceeded")
        return _deduplicate(parsed, identity=lambda item: item.uid, label="folder"), pages

    def _app_dashboards(self) -> tuple[tuple[GrafanaDashboardReferenceV1, ...], int]:
        path = (
            "/apis/dashboard.grafana.app/v1/namespaces/"
            f"{self._configuration.api_namespace}/dashboards"
        )
        values, pages = self._app_pages(path, kind="DashboardList", label="dashboard")
        parsed: list[GrafanaDashboardReferenceV1] = []
        for value in values:
            item = _exact_object(
                value,
                required=frozenset({"apiVersion", "kind", "metadata", "spec"}),
                label="dashboard",
            )
            if item["kind"] != "Dashboard":
                raise GrafanaMalformedResponse("Grafana returned malformed dashboard")
            metadata = _exact_object(
                item["metadata"],
                required=frozenset({"name", "namespace"}),
                optional=frozenset(
                    {
                        "annotations",
                        "creationTimestamp",
                        "generation",
                        "labels",
                        "resourceVersion",
                        "uid",
                    }
                ),
                label="dashboard metadata",
            )
            annotations = metadata.get("annotations", {})
            if type(annotations) is not dict or not all(
                type(key) is str and type(item) is str for key, item in annotations.items()
            ):
                raise GrafanaMalformedResponse("Grafana returned malformed dashboard annotations")
            spec = _exact_object(
                item["spec"],
                required=frozenset({"title", "uid"}),
                optional=frozenset(
                    {
                        "description",
                        "editable",
                        "elements",
                        "fiscalYearStartMonth",
                        "graphTooltip",
                        "id",
                        "links",
                        "liveNow",
                        "panels",
                        "preload",
                        "refresh",
                        "schemaVersion",
                        "tags",
                        "templating",
                        "time",
                        "timepicker",
                        "timezone",
                        "variables",
                        "version",
                        "weekStart",
                    }
                ),
                label="dashboard spec",
            )
            uid = _string(metadata["name"], label="dashboard UID")
            if _string(spec["uid"], label="dashboard spec UID") != uid:
                raise GrafanaMalformedResponse("Grafana returned conflicting dashboard UID")
            parsed.append(
                GrafanaDashboardReferenceV1(
                    uid=uid,
                    title=_string(spec["title"], label="dashboard title"),
                    folder_uid=_optional_string(
                        annotations.get("grafana.app/folder"), label="dashboard folder UID"
                    ),
                )
            )
        if len(parsed) > self._configuration.limits.max_dashboards:
            raise GrafanaMalformedResponse("Grafana dashboard bound exceeded")
        return _deduplicate(parsed, identity=lambda item: item.uid, label="dashboard"), pages

    def _app_pages(self, path: str, *, kind: str, label: str) -> tuple[list[object], int]:
        values: list[object] = []
        cursor: str | None = None
        seen: set[str] = set()
        for page in range(1, self._configuration.limits.max_pages + 1):
            query: dict[str, str | int] = {"limit": self._configuration.limits.page_size}
            if cursor is not None:
                query["continue"] = cursor
            payload = _exact_object(
                self._http.get(path, query=query).payload,
                required=frozenset({"apiVersion", "items", "kind", "metadata"}),
                label=f"{label} page",
            )
            if payload["kind"] != kind or type(payload["items"]) is not list:
                raise GrafanaMalformedResponse(f"Grafana returned malformed {label} page")
            if len(payload["items"]) > self._configuration.limits.page_size:
                raise GrafanaMalformedResponse(f"Grafana returned oversized {label} page")
            values.extend(payload["items"])
            metadata = _exact_object(
                payload["metadata"],
                required=frozenset(),
                optional=frozenset({"continue", "remainingItemCount", "resourceVersion"}),
                label=f"{label} page metadata",
            )
            cursor = _optional_string(metadata.get("continue"), label=f"{label} cursor")
            if cursor is None:
                return values, page
            if cursor in seen:
                raise GrafanaMalformedResponse(f"Grafana returned repeated {label} cursor")
            seen.add(cursor)
        raise GrafanaAcquisitionError(f"Grafana {label} page bound exhausted")

    def _legacy_folders(self) -> tuple[tuple[GrafanaFolderReferenceV1, ...], int]:
        values, pages = self._legacy_pages("/api/folders", {}, label="folder")
        parsed: list[GrafanaFolderReferenceV1] = []
        for value in values:
            item = _exact_object(
                value,
                required=frozenset({"id", "uid", "title", "url"}),
                optional=frozenset({"parentUid"}),
                label="legacy folder",
            )
            parsed.append(
                GrafanaFolderReferenceV1(
                    uid=_string(item["uid"], label="folder UID"),
                    title=_string(item["title"], label="folder title"),
                )
            )
        if len(parsed) > self._configuration.limits.max_folders:
            raise GrafanaMalformedResponse("Grafana folder bound exceeded")
        return _deduplicate(parsed, identity=lambda item: item.uid, label="folder"), pages

    def _legacy_dashboards(self) -> tuple[tuple[GrafanaDashboardReferenceV1, ...], int]:
        values, pages = self._legacy_pages("/api/search", {"type": "dash-db"}, label="dashboard")
        allowed = frozenset(
            {
                "folderId",
                "folderTitle",
                "folderUid",
                "folderUrl",
                "id",
                "isStarred",
                "slug",
                "sortMeta",
                "tags",
                "title",
                "type",
                "uid",
                "uri",
                "url",
            }
        )
        parsed: list[GrafanaDashboardReferenceV1] = []
        for value in values:
            item = _exact_object(
                value,
                required=frozenset({"title", "type", "uid"}),
                optional=allowed - {"title", "type", "uid"},
                label="legacy dashboard",
            )
            if item["type"] != "dash-db":
                raise GrafanaMalformedResponse("Grafana returned malformed legacy dashboard")
            parsed.append(
                GrafanaDashboardReferenceV1(
                    uid=_string(item["uid"], label="dashboard UID"),
                    title=_string(item["title"], label="dashboard title"),
                    folder_uid=_optional_string(item.get("folderUid"), label="folder UID"),
                )
            )
        if len(parsed) > self._configuration.limits.max_dashboards:
            raise GrafanaMalformedResponse("Grafana dashboard bound exceeded")
        return _deduplicate(parsed, identity=lambda item: item.uid, label="dashboard"), pages

    def _legacy_pages(
        self, path: str, fixed_query: Mapping[str, str | int], *, label: str
    ) -> tuple[list[object], int]:
        values: list[object] = []
        for page in range(1, self._configuration.limits.max_pages + 1):
            query = {
                "limit": self._configuration.limits.page_size,
                "page": page,
                **dict(fixed_query),
            }
            payload = self._http.get_array(path, query=query).payload
            if len(payload) > self._configuration.limits.page_size:
                raise GrafanaMalformedResponse(f"Grafana returned oversized {label} page")
            values.extend(payload)
            if len(payload) < self._configuration.limits.page_size:
                return values, page
        raise GrafanaAcquisitionError(f"Grafana {label} page bound exhausted")

    def _alert_rules(self) -> tuple[GrafanaAlertRuleReferenceV1, ...]:
        payload = self._http.get_array("/api/v1/provisioning/alert-rules").payload
        if len(payload) > self._configuration.limits.max_alert_rules:
            raise GrafanaMalformedResponse("Grafana alert-rule bound exceeded")
        required = frozenset(
            {
                "condition",
                "data",
                "execErrState",
                "folderUID",
                "for",
                "noDataState",
                "ruleGroup",
                "title",
                "uid",
            }
        )
        optional = frozenset(
            {
                "annotations",
                "id",
                "isPaused",
                "keepFiringFor",
                "labels",
                "notification_settings",
                "orgID",
                "provenance",
                "record",
                "updated",
            }
        )
        parsed: list[GrafanaAlertRuleReferenceV1] = []
        for value in payload:
            item = _exact_object(value, required=required, optional=optional, label="alert rule")
            parsed.append(
                GrafanaAlertRuleReferenceV1(
                    uid=_string(item["uid"], label="alert-rule UID"),
                    title=_string(item["title"], label="alert-rule title"),
                    folder_uid=_string(item["folderUID"], label="alert-rule folder UID"),
                    rule_group=_string(item["ruleGroup"], label="alert-rule group"),
                )
            )
        return _deduplicate(parsed, identity=lambda item: item.uid, label="alert rule")

    def _verify_selection(
        self,
        folders: tuple[GrafanaFolderReferenceV1, ...],
        dashboards: tuple[GrafanaDashboardReferenceV1, ...],
        rules: tuple[GrafanaAlertRuleReferenceV1, ...],
    ) -> None:
        available = {
            "folder": {item.uid for item in folders},
            "dashboard": {item.uid for item in dashboards},
            "alert rule": {item.uid for item in rules},
        }
        selected = {
            "folder": self._configuration.selected_folder_uids,
            "dashboard": self._configuration.selected_dashboard_uids,
            "alert rule": self._configuration.selected_alert_rule_uids,
        }
        for label, values in selected.items():
            missing = sorted(set(values) - available[label])
            if missing:
                raise GrafanaAcquisitionError(
                    f"Grafana selected {label} is not visible in current inventory"
                )
