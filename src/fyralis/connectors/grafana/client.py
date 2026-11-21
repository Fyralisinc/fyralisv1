from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Callable, Iterator, Mapping

from fyralis.connectors.grafana.errors import (
    GrafanaAccessOrExistenceUnknown,
    GrafanaAcquisitionError,
    GrafanaAcquisitionUnavailable,
    GrafanaAuthenticationError,
    GrafanaMalformedResponse,
)
from fyralis.connectors.grafana.types import (
    GrafanaAlertRuleReferenceV1,
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaCapabilityV1,
    GrafanaDashboardReferenceV1,
    GrafanaFolderReferenceV1,
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaResourceDiscoveryV1,
    GrafanaServerIdentityV1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
)
from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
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

    @classmethod
    def discover_installation(
        cls,
        *,
        base_url: str,
        credential: SourceRuntimeCredentialV1,
        sleep: Callable[[float], None] = time.sleep,
    ) -> tuple[GrafanaServerIdentityV1, str]:
        """Discover the authenticated organization, supported profile and API namespace."""

        http = SourceHttpClient(
            base_url=base_url,
            credential=credential,
            limits=SourceHttpLimitsV1(),
            request_budget=3,
            sleep=sleep,
        )
        try:
            health = _exact_object(
                http.get("/api/health").payload,
                required=frozenset({"database", "version"}),
                optional=frozenset({"commit", "enterpriseCommit"}),
                label="health response",
            )
            version = _string(health["version"], label="server version", maximum=128)
            match = _VERSION.fullmatch(version)
            if match is None:
                raise GrafanaMalformedResponse("Grafana returned malformed server version")
            major = int(match.group("major"))
            if major == 11:
                profile = GrafanaApiProfileV1.LEGACY_V11
                namespace = "default"
            elif major in {12, 13}:
                profile = GrafanaApiProfileV1.APP_PLATFORM_V1
                settings = http.get("/api/frontend/settings").payload
                namespace = _string(
                    settings.get("namespace"), label="App Platform namespace", maximum=254
                )
            else:
                raise GrafanaAcquisitionError("Grafana server version is unsupported")

            organization = _exact_object(
                http.get("/api/org/").payload,
                required=frozenset({"id", "name"}),
                optional=frozenset({"address"}),
                label="organization response",
            )
            return (
                GrafanaServerIdentityV1(
                    version=version,
                    major_version=major,
                    organization_id=_integer(organization["id"], label="organization ID"),
                    organization_name=_string(organization["name"], label="organization name"),
                    api_profile=profile,
                ),
                namespace,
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
            raise GrafanaReadOnlyClientV1._safe_error(error) from error

    def discover_resources(self) -> GrafanaResourceDiscoveryV1:
        """Discover readable inventory before an operator chooses the exact scope."""

        return self._discover_resources(verify_selection=False)

    def discover_selected_resources(self) -> GrafanaResourceDiscoveryV1:
        return self._discover_resources(verify_selection=True)

    def _discover_resources(self, *, verify_selection: bool) -> GrafanaResourceDiscoveryV1:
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
            if verify_selection:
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
            raise GrafanaReadOnlyClientV1._safe_error(error) from error

    def verify_installation(self) -> GrafanaServerIdentityV1:
        """Verify the exact configured server version and organization without inventory reads."""
        self._require_enabled()
        try:
            return self._verify_server()
        except SourceHttpError as error:
            raise self._safe_error(error) from error

    def fetch_folder_page(self, *, cursor: str | None = None) -> GrafanaRawPageV1:
        """Fetch one exact folder inventory page without advancing durable state."""

        self._require_enabled()
        if self._configuration.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1:
            path = (
                "/apis/folder.grafana.app/v1/namespaces/"
                f"{self._configuration.api_namespace}/folders"
            )
            return self._fetch_app_raw_page(
                path,
                kind=GrafanaRawPageKindV1.FOLDERS,
                expected_kind="FolderList",
                cursor=cursor,
            )
        return self._fetch_legacy_raw_page(
            "/api/folders", kind=GrafanaRawPageKindV1.FOLDERS, cursor=cursor
        )

    def fetch_dashboard_page(self, *, cursor: str | None = None) -> GrafanaRawPageV1:
        """Fetch one exact dashboard inventory page without advancing durable state."""

        self._require_enabled()
        if self._configuration.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1:
            path = (
                "/apis/dashboard.grafana.app/v1/namespaces/"
                f"{self._configuration.api_namespace}/dashboards"
            )
            return self._fetch_app_raw_page(
                path,
                kind=GrafanaRawPageKindV1.DASHBOARDS,
                expected_kind="DashboardList",
                cursor=cursor,
            )
        return self._fetch_legacy_raw_page(
            "/api/search",
            kind=GrafanaRawPageKindV1.DASHBOARDS,
            cursor=cursor,
            fixed_query={"type": "dash-db"},
        )

    def fetch_alert_rule_page(self) -> GrafanaRawPageV1:
        """Fetch the bounded exact alert-rule snapshot exposed by Grafana."""

        self._require_enabled()
        try:
            response = self._http.get_array("/api/v1/provisioning/alert-rules")
        except SourceHttpError as error:
            raise self._safe_error(error) from error
        if len(response.payload) > self._configuration.limits.max_alert_rules:
            raise GrafanaMalformedResponse("Grafana alert-rule bound exceeded")
        return self._raw_page(
            kind=GrafanaRawPageKindV1.ALERT_RULES,
            resource_id="alert-rules",
            raw=response.raw,
            item_count=len(response.payload),
        )

    def fetch_selected_resource_page(
        self, *, kind: GrafanaRawPageKindV1, uid: str
    ) -> GrafanaRawPageV1:
        """Fetch one exact selected configuration resource without custoding its peers."""

        self._require_enabled()
        selected = {
            GrafanaRawPageKindV1.FOLDERS: self._configuration.selected_folder_uids,
            GrafanaRawPageKindV1.DASHBOARDS: self._configuration.selected_dashboard_uids,
            GrafanaRawPageKindV1.ALERT_RULES: self._configuration.selected_alert_rule_uids,
        }.get(kind)
        if selected is None or uid not in selected:
            raise GrafanaAcquisitionError("Grafana configuration resource is not selected")
        if kind is GrafanaRawPageKindV1.FOLDERS:
            path = (
                "/apis/folder.grafana.app/v1/namespaces/"
                f"{self._configuration.api_namespace}/folders/{uid}"
                if self._configuration.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1
                else f"/api/folders/{uid}"
            )
        elif kind is GrafanaRawPageKindV1.DASHBOARDS:
            path = (
                "/apis/dashboard.grafana.app/v1/namespaces/"
                f"{self._configuration.api_namespace}/dashboards/{uid}"
                if self._configuration.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1
                else f"/api/dashboards/uid/{uid}"
            )
        else:
            path = f"/api/v1/provisioning/alert-rules/{uid}"
        try:
            response = self._http.get(path)
        except SourceHttpError as error:
            raise self._safe_error(error) from error
        if type(response.payload) is not dict:
            raise GrafanaMalformedResponse("Grafana returned malformed selected resource")
        return self._raw_page(
            kind=kind,
            resource_id=f"{kind.value}:{uid}",
            raw=response.raw,
            item_count=1,
        )

    def fetch_annotation_page(
        self,
        scope: GrafanaAnnotationScopeV1,
        *,
        from_milliseconds: int,
        to_milliseconds: int,
    ) -> GrafanaRawPageV1:
        """Fetch one exact bounded annotation window and expose saturation explicitly."""

        self._require_enabled()
        if (
            type(scope) is not GrafanaAnnotationScopeV1
            or scope not in self._configuration.annotation_scopes
        ):
            raise GrafanaAcquisitionError("Grafana annotation scope is not selected")
        duration = to_milliseconds - from_milliseconds
        if (
            type(from_milliseconds) is not int
            or type(to_milliseconds) is not int
            or from_milliseconds < 0
            or duration < 1
            or duration > self._configuration.limits.max_annotation_slice_milliseconds
        ):
            raise GrafanaAcquisitionError("Grafana annotation time slice is outside bounds")
        query: dict[str, str | int | tuple[str, ...]] = {
            "from": from_milliseconds,
            "to": to_milliseconds,
            "limit": self._configuration.limits.annotation_page_size,
        }
        if scope.dashboard_uid is not None:
            query["dashboardUID"] = scope.dashboard_uid
        if scope.tags:
            query["tags"] = scope.tags
        try:
            response = self._http.get_array("/api/annotations", query=query)
        except SourceHttpError as error:
            raise self._safe_error(error) from error
        if len(response.payload) > self._configuration.limits.annotation_page_size:
            raise GrafanaMalformedResponse("Grafana returned oversized annotation page")
        return self._raw_page(
            kind=GrafanaRawPageKindV1.ANNOTATIONS,
            resource_id=grafana_annotation_scope_resource_id_v1(scope),
            raw=response.raw,
            item_count=len(response.payload),
            window_from_milliseconds=from_milliseconds,
            window_to_milliseconds=to_milliseconds,
            saturated=len(response.payload) == self._configuration.limits.annotation_page_size,
        )

    def iter_annotation_window(
        self,
        scope: GrafanaAnnotationScopeV1,
        *,
        from_milliseconds: int,
        to_milliseconds: int,
    ) -> Iterator[GrafanaRawPageV1]:
        """Yield every raw page needed to prove a window without silently accepting caps."""

        maximum = self._configuration.limits.max_annotation_slice_milliseconds
        if to_milliseconds - from_milliseconds > maximum:
            boundary = min(from_milliseconds + maximum, to_milliseconds)
            yield from self.iter_annotation_window(
                scope,
                from_milliseconds=from_milliseconds,
                to_milliseconds=boundary,
            )
            yield from self.iter_annotation_window(
                scope,
                from_milliseconds=boundary,
                to_milliseconds=to_milliseconds,
            )
            return
        page = self.fetch_annotation_page(
            scope,
            from_milliseconds=from_milliseconds,
            to_milliseconds=to_milliseconds,
        )
        yield page
        if not page.saturated:
            return
        duration = to_milliseconds - from_milliseconds
        minimum = self._configuration.limits.minimum_annotation_slice_milliseconds
        if duration < minimum * 2:
            raise GrafanaAcquisitionError("Grafana annotation minimum time slice remains saturated")
        midpoint = from_milliseconds + duration // 2
        yield from self.iter_annotation_window(
            scope,
            from_milliseconds=from_milliseconds,
            to_milliseconds=midpoint,
        )
        yield from self.iter_annotation_window(
            scope,
            from_milliseconds=midpoint,
            to_milliseconds=to_milliseconds,
        )

    def _fetch_app_raw_page(
        self,
        path: str,
        *,
        kind: GrafanaRawPageKindV1,
        expected_kind: str,
        cursor: str | None,
    ) -> GrafanaRawPageV1:
        query: dict[str, str | int] = {"limit": self._configuration.limits.page_size}
        if cursor is not None:
            query["continue"] = cursor
        try:
            response = self._http.get(path, query=query)
        except SourceHttpError as error:
            raise self._safe_error(error) from error
        payload = _exact_object(
            response.payload,
            required=frozenset({"apiVersion", "items", "kind", "metadata"}),
            label=f"{kind.value} page",
        )
        if payload["kind"] != expected_kind or type(payload["items"]) is not list:
            raise GrafanaMalformedResponse(f"Grafana returned malformed {kind.value} page")
        if len(payload["items"]) > self._configuration.limits.page_size:
            raise GrafanaMalformedResponse(f"Grafana returned oversized {kind.value} page")
        metadata = _exact_object(
            payload["metadata"],
            required=frozenset(),
            optional=frozenset({"continue", "remainingItemCount", "resourceVersion"}),
            label=f"{kind.value} page metadata",
        )
        next_cursor = _optional_string(metadata.get("continue"), label=f"{kind.value} cursor")
        if next_cursor is not None and next_cursor == cursor:
            raise GrafanaMalformedResponse(f"Grafana returned repeated {kind.value} cursor")
        return self._raw_page(
            kind=kind,
            resource_id=kind.value,
            raw=response.raw,
            item_count=len(payload["items"]),
            request_cursor=cursor,
            next_cursor=next_cursor,
        )

    def _fetch_legacy_raw_page(
        self,
        path: str,
        *,
        kind: GrafanaRawPageKindV1,
        cursor: str | None,
        fixed_query: Mapping[str, str | int] | None = None,
    ) -> GrafanaRawPageV1:
        if cursor is None:
            page_number = 1
        elif re.fullmatch(r"page:[1-9][0-9]*", cursor):
            page_number = int(cursor.removeprefix("page:"))
        else:
            raise GrafanaAcquisitionError("Grafana legacy page cursor is malformed")
        query = {
            "limit": self._configuration.limits.page_size,
            "page": page_number,
            **dict(fixed_query or {}),
        }
        try:
            response = self._http.get_array(path, query=query)
        except SourceHttpError as error:
            raise self._safe_error(error) from error
        if len(response.payload) > self._configuration.limits.page_size:
            raise GrafanaMalformedResponse(f"Grafana returned oversized {kind.value} page")
        next_cursor = (
            f"page:{page_number + 1}"
            if len(response.payload) == self._configuration.limits.page_size
            else None
        )
        return self._raw_page(
            kind=kind,
            resource_id=kind.value,
            raw=response.raw,
            item_count=len(response.payload),
            request_cursor=cursor,
            next_cursor=next_cursor,
        )

    def _raw_page(
        self,
        *,
        kind: GrafanaRawPageKindV1,
        resource_id: str,
        raw: bytes,
        item_count: int,
        request_cursor: str | None = None,
        next_cursor: str | None = None,
        window_from_milliseconds: int | None = None,
        window_to_milliseconds: int | None = None,
        saturated: bool = False,
    ) -> GrafanaRawPageV1:
        return GrafanaRawPageV1(
            installation_generation=self._configuration.installation_generation,
            authority_digest=grafana_authority_digest_v1(self._configuration),
            kind=kind,
            resource_id=resource_id,
            request_cursor=request_cursor,
            next_cursor=next_cursor,
            window_from_milliseconds=window_from_milliseconds,
            window_to_milliseconds=window_to_milliseconds,
            item_count=item_count,
            saturated=saturated,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        )

    def _require_enabled(self) -> None:
        if not self._configuration.enabled:
            raise GrafanaAcquisitionError("Grafana connector is disabled")

    @staticmethod
    def _safe_error(error: SourceHttpError) -> GrafanaAcquisitionError:
        if isinstance(error, SourceHttpUnavailable):
            return GrafanaAcquisitionUnavailable(
                "Grafana transport is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            )
        if isinstance(error, SourceAuthenticationError):
            return GrafanaAuthenticationError("Grafana authentication failed")
        if isinstance(error, SourceAccessOrExistenceUnknown):
            return GrafanaAccessOrExistenceUnknown("Grafana access or existence is unknown")
        if isinstance(error, SourceMalformedResponse):
            return GrafanaMalformedResponse("Grafana returned malformed JSON")
        return GrafanaAcquisitionError(str(error))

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
            optional=frozenset({"commit", "enterpriseCommit"}),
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
            optional=frozenset({"address"}),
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
                optional=frozenset({"status"}),
                label="folder",
            )
            if "status" in item and type(item["status"]) is not dict:
                raise GrafanaMalformedResponse("Grafana returned malformed folder status")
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
                        "managedFields",
                        "resourceVersion",
                        "uid",
                    }
                ),
                label="folder metadata",
            )
            spec = _exact_object(
                item["spec"],
                required=frozenset({"title"}),
                optional=frozenset({"description"}),
                label="folder spec",
            )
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
                optional=frozenset({"status"}),
                label="dashboard",
            )
            if "status" in item and type(item["status"]) is not dict:
                raise GrafanaMalformedResponse("Grafana returned malformed dashboard status")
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
                        "managedFields",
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
                required=frozenset({"title"}),
                optional=frozenset(
                    {
                        "annotations",
                        "description",
                        "editable",
                        "elements",
                        "fiscalYearStartMonth",
                        "graphTooltip",
                        "gnetId",
                        "id",
                        "links",
                        "liveNow",
                        "panels",
                        "preload",
                        "refresh",
                        "revision",
                        "schemaVersion",
                        "tags",
                        "templating",
                        "time",
                        "timepicker",
                        "timezone",
                        "type",
                        "uid",
                        "variables",
                        "version",
                        "weekStart",
                    }
                ),
                label="dashboard spec",
            )
            uid = _string(metadata["name"], label="dashboard UID")
            if "uid" in spec and _string(spec["uid"], label="dashboard spec UID") != uid:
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
                "keep_firing_for",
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
