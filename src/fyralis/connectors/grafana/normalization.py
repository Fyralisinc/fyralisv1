from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

from .errors import GrafanaMalformedResponse
from .types import (
    GrafanaAlertLifecycleV1,
    GrafanaAlertOccurrenceV1,
    GrafanaAlertRevisionDispositionV1,
    GrafanaAnnotationRevisionDispositionV1,
    GrafanaAnnotationRevisionV1,
    GrafanaApiProfileV1,
    GrafanaInstallationConfigV1,
    GrafanaOperationalResourceKindV1,
    GrafanaOperationalResourceRevisionV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaVerifiedWebhookV1,
    grafana_authority_digest_v1,
)


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _json(raw: bytes, *, expected_object: bool) -> dict[str, object] | list[object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise GrafanaMalformedResponse("Grafana normalized input is malformed JSON") from error
    expected = dict if expected_object else list
    if type(value) is not expected:
        raise GrafanaMalformedResponse("Grafana normalized input has the wrong JSON shape")
    return value


def _object(value: object, *, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise GrafanaMalformedResponse(f"Grafana {label} is malformed")
    return value


def _string(value: object, *, label: str, empty: bool = False) -> str:
    if type(value) is not str or (not empty and not value.strip()) or len(value) > 16_384:
        raise GrafanaMalformedResponse(f"Grafana {label} is malformed")
    return value


def _integer(value: object, *, label: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise GrafanaMalformedResponse(f"Grafana {label} is malformed")
    return value


def _strings(value: object, *, label: str) -> dict[str, str]:
    source = _object(value, label=label)
    result: dict[str, str] = {}
    for key, item in source.items():
        if type(key) is not str:
            raise GrafanaMalformedResponse(f"Grafana {label} is malformed")
        result[_string(key, label=label)] = _string(item, label=label, empty=True)
    return dict(sorted(result.items()))


def _optional_string(value: object, *, label: str) -> str | None:
    if value is None:
        return None
    return _string(value, label=label, empty=True)


def _time(value: object, *, label: str) -> str:
    raw = _string(value, label=label)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (OverflowError, ValueError) as error:
        raise GrafanaMalformedResponse(f"Grafana {label} is malformed") from error
    if parsed.tzinfo is None:
        raise GrafanaMalformedResponse(f"Grafana {label} lacks a timezone")
    return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _rule_uid(configuration: GrafanaInstallationConfigV1, generator_url: str) -> str:
    expected = urlsplit(configuration.base_url)
    parsed = urlsplit(generator_url)
    if (parsed.scheme, parsed.netloc) != (expected.scheme, expected.netloc):
        raise GrafanaMalformedResponse("Grafana alert generator URL is not same-origin")
    segments = [segment for segment in parsed.path.split("/") if segment]
    uid: str | None = None
    if len(segments) == 3 and segments[0] == "alerting" and segments[2] in {"edit", "view"}:
        uid = segments[1]
    elif (
        len(segments) == 4
        and segments[:2] == ["alerting", "grafana"]
        and segments[3] in {"edit", "view"}
    ):
        uid = segments[2]
    if uid is None or uid not in configuration.selected_alert_rule_uids:
        raise GrafanaMalformedResponse("Grafana alert rule UID is unresolved or unselected")
    return uid


def _dashboard_coordinates(
    configuration: GrafanaInstallationConfigV1,
    dashboard_url: str,
    panel_url: str,
) -> tuple[str | None, int | None]:
    expected = urlsplit(configuration.base_url)

    def dashboard_uid(url: str, *, label: str) -> str | None:
        if not url:
            return None
        parsed = urlsplit(url)
        if (parsed.scheme, parsed.netloc) != (expected.scheme, expected.netloc):
            raise GrafanaMalformedResponse(f"Grafana {label} is not same-origin")
        segments = [segment for segment in parsed.path.split("/") if segment]
        if len(segments) < 2 or segments[0] != "d":
            raise GrafanaMalformedResponse(f"Grafana {label} is malformed")
        uid = segments[1]
        if uid not in configuration.selected_dashboard_uids:
            raise GrafanaMalformedResponse(f"Grafana {label} dashboard is unselected")
        return uid

    dashboard = dashboard_uid(dashboard_url, label="dashboard URL")
    panel_dashboard = dashboard_uid(panel_url, label="panel URL")
    if dashboard is not None and panel_dashboard is not None and dashboard != panel_dashboard:
        raise GrafanaMalformedResponse("Grafana alert dashboard and panel URLs conflict")
    panel_id: int | None = None
    if panel_url:
        try:
            query = parse_qs(urlsplit(panel_url).query, strict_parsing=True)
        except ValueError as error:
            raise GrafanaMalformedResponse("Grafana alert panel URL query is malformed") from error
        values = query.get("viewPanel", [])
        if len(values) != 1 or not values[0].isdigit():
            raise GrafanaMalformedResponse("Grafana alert panel URL lacks an exact panel ID")
        panel_id = int(values[0])
    return dashboard or panel_dashboard, panel_id


def normalize_grafana_webhook_v1(
    configuration: GrafanaInstallationConfigV1,
    delivery: GrafanaVerifiedWebhookV1,
    *,
    delivery_revision: int,
) -> tuple[GrafanaAlertOccurrenceV1, ...]:
    if type(delivery) is not GrafanaVerifiedWebhookV1:
        raise TypeError("Grafana webhook normalization requires a verified delivery")
    if not configuration.webhook.enabled:
        raise GrafanaMalformedResponse("Grafana webhook normalization authority is disabled")
    if (
        delivery.installation_generation != configuration.installation_generation
        or delivery.authority_digest != grafana_authority_digest_v1(configuration)
    ):
        raise GrafanaMalformedResponse("Grafana webhook authority does not match installation")
    payload = _json(delivery.raw_body, expected_object=True)
    assert isinstance(payload, dict)
    organization_id = _integer(payload.get("orgId"), label="webhook organization", minimum=1)
    if organization_id != configuration.expected_organization_id:
        raise GrafanaMalformedResponse("Grafana webhook organization does not match authority")
    if payload.get("version") != "1":
        raise GrafanaMalformedResponse("Grafana webhook schema version is unsupported")
    if _integer(payload.get("truncatedAlerts"), label="truncated-alert count") != 0:
        raise GrafanaMalformedResponse("Grafana webhook delivery is truncated")
    alerts = payload.get("alerts")
    if type(alerts) is not list or not alerts:
        raise GrafanaMalformedResponse("Grafana webhook alerts are malformed")
    if type(delivery_revision) is not int or delivery_revision < 1:
        raise GrafanaMalformedResponse("Grafana delivery revision is malformed")
    result: list[GrafanaAlertOccurrenceV1] = []
    for raw_alert in alerts:
        alert = _object(raw_alert, label="webhook alert")
        lifecycle_text = _string(alert.get("status"), label="alert lifecycle")
        try:
            lifecycle = GrafanaAlertLifecycleV1(lifecycle_text)
        except ValueError as error:
            raise GrafanaMalformedResponse("Grafana alert lifecycle is unsupported") from error
        labels = _strings(alert.get("labels"), label="alert labels")
        annotations = _strings(alert.get("annotations"), label="alert annotations")
        starts_at = _time(alert.get("startsAt"), label="alert start time")
        ends_at = _time(alert.get("endsAt"), label="alert end time")
        fingerprint = _string(alert.get("fingerprint"), label="alert fingerprint")
        generator_url = _string(alert.get("generatorURL"), label="alert generator URL")
        rule_uid = _rule_uid(configuration, generator_url)
        dashboard_url = _string(alert.get("dashboardURL", ""), label="dashboard URL", empty=True)
        panel_url = _string(alert.get("panelURL", ""), label="panel URL", empty=True)
        dashboard_uid, panel_id = _dashboard_coordinates(configuration, dashboard_url, panel_url)
        coordinate = {
            "organization_id": organization_id,
            "rule_uid": rule_uid,
            "fingerprint": fingerprint,
            "starts_at": starts_at,
        }
        content = {
            "annotations": annotations,
            "dashboard_uid": dashboard_uid,
            "labels": labels,
            "panel_id": panel_id,
            "rule_uid": rule_uid,
        }
        content_digest = _digest(content)
        result.append(
            GrafanaAlertOccurrenceV1(
                organization_id=organization_id,
                rule_uid=rule_uid,
                fingerprint=fingerprint,
                starts_at=starts_at,
                occurrence_id=_digest(coordinate),
                lifecycle=lifecycle,
                ends_at=ends_at,
                labels=labels,
                annotations=annotations,
                generator_url=generator_url,
                dashboard_url=dashboard_url,
                panel_url=panel_url,
                dashboard_uid=dashboard_uid,
                panel_id=panel_id,
                delivery_revision=delivery_revision,
                content_digest=content_digest,
                semantic_revision_digest=_digest(
                    {
                        "content_digest": content_digest,
                        "ends_at": (
                            ends_at if lifecycle is GrafanaAlertLifecycleV1.RESOLVED else None
                        ),
                        "lifecycle": lifecycle,
                    }
                ),
            )
        )
    return tuple(result)


def classify_grafana_alert_revision_v1(
    current: GrafanaAlertOccurrenceV1,
    candidate: GrafanaAlertOccurrenceV1,
) -> GrafanaAlertRevisionDispositionV1:
    if current.occurrence_id != candidate.occurrence_id:
        raise ValueError("Grafana alert revisions describe different occurrences")
    if candidate.delivery_revision == current.delivery_revision:
        return (
            GrafanaAlertRevisionDispositionV1.DUPLICATE
            if candidate.semantic_revision_digest == current.semantic_revision_digest
            else GrafanaAlertRevisionDispositionV1.CONFLICT
        )
    if candidate.delivery_revision < current.delivery_revision:
        return GrafanaAlertRevisionDispositionV1.STALE
    if (
        current.lifecycle is GrafanaAlertLifecycleV1.RESOLVED
        and candidate.lifecycle is GrafanaAlertLifecycleV1.FIRING
    ):
        return GrafanaAlertRevisionDispositionV1.STALE
    if candidate.semantic_revision_digest == current.semantic_revision_digest:
        return GrafanaAlertRevisionDispositionV1.DUPLICATE
    return GrafanaAlertRevisionDispositionV1.ADVANCE


def _validate_page(
    configuration: GrafanaInstallationConfigV1,
    page: GrafanaRawPageV1,
    kind: GrafanaRawPageKindV1,
) -> None:
    if page.kind is not kind:
        raise TypeError(f"Grafana {kind.value} normalizer requires the matching raw page")
    if (
        page.installation_generation != configuration.installation_generation
        or page.authority_digest != grafana_authority_digest_v1(configuration)
    ):
        raise GrafanaMalformedResponse("Grafana raw page authority does not match installation")


def normalize_grafana_annotation_page_v1(
    configuration: GrafanaInstallationConfigV1,
    page: GrafanaRawPageV1,
    *,
    poll_revision: int,
) -> tuple[GrafanaAnnotationRevisionV1, ...]:
    _validate_page(configuration, page, GrafanaRawPageKindV1.ANNOTATIONS)
    if page.saturated:
        raise GrafanaMalformedResponse("Grafana saturated annotation page is not complete")
    payload = _json(page.raw_response, expected_object=False)
    assert isinstance(payload, list)
    if len(payload) != page.item_count:
        raise GrafanaMalformedResponse("Grafana annotation page count does not match custody")
    result: list[GrafanaAnnotationRevisionV1] = []
    for raw_item in payload:
        item = _object(raw_item, label="annotation")
        annotation_id = str(_integer(item.get("id"), label="annotation ID"))
        dashboard_uid = _optional_string(item.get("dashboardUID"), label="dashboard UID")
        if dashboard_uid is not None and dashboard_uid not in configuration.selected_dashboard_uids:
            raise GrafanaMalformedResponse("Grafana annotation dashboard is unselected")
        tags_raw = item.get("tags", [])
        if type(tags_raw) is not list:
            raise GrafanaMalformedResponse("Grafana annotation tags are malformed")
        tags = tuple(sorted({_string(tag, label="annotation tag") for tag in tags_raw}))
        time_value = _integer(item.get("time"), label="annotation time")
        time_end = _integer(item.get("timeEnd", time_value), label="annotation end time")
        content = {
            "alert_id": item.get("alertId"),
            "alert_name": item.get("alertName"),
            "dashboard_uid": dashboard_uid,
            "new_state": item.get("newState"),
            "panel_id": item.get("panelId"),
            "previous_state": item.get("prevState"),
            "tags": tags,
            "text": item.get("text"),
            "time_end_milliseconds": time_end,
            "time_milliseconds": time_value,
            "user_id": item.get("userId"),
            "user_name": item.get("userName"),
        }
        result.append(
            GrafanaAnnotationRevisionV1(
                organization_id=configuration.expected_organization_id,
                annotation_id=annotation_id,
                occurrence_id=_digest(
                    {
                        "annotation_id": annotation_id,
                        "organization_id": configuration.expected_organization_id,
                    }
                ),
                time_milliseconds=time_value,
                time_end_milliseconds=time_end,
                text=_string(item.get("text"), label="annotation text"),
                tags=tags,
                dashboard_uid=dashboard_uid,
                panel_id=(
                    None
                    if item.get("panelId") is None
                    else _integer(item.get("panelId"), label="annotation panel ID")
                ),
                user_id=(
                    None
                    if item.get("userId") is None
                    else _integer(item.get("userId"), label="annotation user ID")
                ),
                user_name=_optional_string(item.get("userName"), label="annotation user name"),
                alert_id=(
                    None
                    if item.get("alertId") is None
                    else _integer(item.get("alertId"), label="annotation alert ID")
                ),
                alert_name=_optional_string(item.get("alertName"), label="annotation alert name"),
                new_state=_optional_string(item.get("newState"), label="annotation new state"),
                previous_state=_optional_string(
                    item.get("prevState"), label="annotation previous state"
                ),
                poll_revision=poll_revision,
                content_digest=_digest(content),
            )
        )
    return tuple(result)


def classify_grafana_annotation_revision_v1(
    current: GrafanaAnnotationRevisionV1,
    candidate: GrafanaAnnotationRevisionV1,
) -> GrafanaAnnotationRevisionDispositionV1:
    if current.occurrence_id != candidate.occurrence_id:
        raise ValueError("Grafana annotation revisions describe different occurrences")
    if candidate.poll_revision == current.poll_revision:
        return (
            GrafanaAnnotationRevisionDispositionV1.DUPLICATE
            if candidate.content_digest == current.content_digest
            else GrafanaAnnotationRevisionDispositionV1.CONFLICT
        )
    if candidate.poll_revision < current.poll_revision:
        return GrafanaAnnotationRevisionDispositionV1.STALE
    if candidate.content_digest == current.content_digest:
        return GrafanaAnnotationRevisionDispositionV1.DUPLICATE
    return GrafanaAnnotationRevisionDispositionV1.ADVANCE


def normalize_grafana_configuration_page_v1(
    configuration: GrafanaInstallationConfigV1,
    page: GrafanaRawPageV1,
    *,
    poll_revision: int,
) -> tuple[GrafanaOperationalResourceRevisionV1, ...]:
    if page.kind is GrafanaRawPageKindV1.ANNOTATIONS:
        raise TypeError("Grafana configuration normalizer does not accept annotations")
    _validate_page(configuration, page, page.kind)
    app_page = (
        configuration.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1
        and page.kind is not GrafanaRawPageKindV1.ALERT_RULES
    )
    payload = _json(page.raw_response, expected_object=app_page)
    values = payload.get("items") if isinstance(payload, dict) else payload
    if type(values) is not list:
        raise GrafanaMalformedResponse("Grafana configuration page items are malformed")
    if len(values) != page.item_count:
        raise GrafanaMalformedResponse("Grafana configuration page count does not match custody")
    result: list[GrafanaOperationalResourceRevisionV1] = []
    for raw_item in values:
        item = _object(raw_item, label="configuration resource")
        if page.kind is GrafanaRawPageKindV1.ALERT_RULES:
            kind = GrafanaOperationalResourceKindV1.ALERT_RULE
            uid = _string(item.get("uid"), label="alert-rule UID")
            title = _string(item.get("title"), label="alert-rule title")
            folder_uid = _string(item.get("folderUID"), label="alert-rule folder UID")
            rule_group = _string(item.get("ruleGroup"), label="alert-rule group")
            labels = _strings(item.get("labels", {}), label="alert-rule labels")
            annotations = _strings(item.get("annotations", {}), label="alert-rule annotations")
            provider_detail = {
                key: item[key]
                for key in (
                    "annotations",
                    "condition",
                    "data",
                    "execErrState",
                    "for",
                    "isPaused",
                    "keepFiringFor",
                    "labels",
                    "noDataState",
                    "notification_settings",
                    "record",
                )
                if key in item
            }
            selected = uid in configuration.selected_alert_rule_uids
        elif configuration.api_profile is GrafanaApiProfileV1.APP_PLATFORM_V1:
            metadata = _object(item.get("metadata"), label="resource metadata")
            spec = _object(item.get("spec"), label="resource spec")
            uid = _string(metadata.get("name"), label="resource UID")
            title = _string(spec.get("title"), label="resource title")
            labels = {}
            annotations = {}
            rule_group = None
            if page.kind is GrafanaRawPageKindV1.FOLDERS:
                kind = GrafanaOperationalResourceKindV1.FOLDER
                folder_uid = None
                selected = uid in configuration.selected_folder_uids
            else:
                kind = GrafanaOperationalResourceKindV1.DASHBOARD
                metadata_annotations = _strings(
                    metadata.get("annotations", {}), label="dashboard metadata annotations"
                )
                folder_uid = metadata_annotations.get("grafana.app/folder")
                selected = uid in configuration.selected_dashboard_uids
            provider_detail = {
                "folder_uid": folder_uid,
                "spec": spec,
            }
        else:
            uid = _string(item.get("uid"), label="legacy resource UID")
            title = _string(item.get("title"), label="legacy resource title")
            labels = {}
            annotations = {}
            rule_group = None
            if page.kind is GrafanaRawPageKindV1.FOLDERS:
                kind = GrafanaOperationalResourceKindV1.FOLDER
                folder_uid = None
                selected = uid in configuration.selected_folder_uids
                provider_detail = {
                    "parent_uid": item.get("parentUid"),
                    "title": title,
                }
            else:
                kind = GrafanaOperationalResourceKindV1.DASHBOARD
                folder_uid = _optional_string(item.get("folderUid"), label="folder UID")
                selected = uid in configuration.selected_dashboard_uids
                provider_detail = {
                    "folder_uid": folder_uid,
                    "tags": item.get("tags", []),
                    "title": title,
                }
        if not selected:
            continue
        safe_content = {
            "annotations": annotations,
            "folder_uid": folder_uid,
            "kind": kind,
            "labels": labels,
            "rule_group": rule_group,
            "title": title,
            "uid": uid,
            "provider_detail_digest": _digest(provider_detail),
        }
        result.append(
            GrafanaOperationalResourceRevisionV1(
                organization_id=configuration.expected_organization_id,
                kind=kind,
                uid=uid,
                title=title,
                folder_uid=folder_uid,
                rule_group=rule_group,
                labels=labels,
                annotations=annotations,
                provider_detail_digest=_digest(provider_detail),
                poll_revision=poll_revision,
                content_digest=_digest(safe_content),
            )
        )
    return tuple(sorted(result, key=lambda resource: (resource.kind, resource.uid)))
