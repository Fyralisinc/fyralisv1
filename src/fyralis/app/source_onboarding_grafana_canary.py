"""Private exact-selected Grafana preview with truthful configuration/body classification."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors.grafana import (
    GrafanaInstallationConfigV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaReadOnlyClientV1,
    GrafanaServerIdentityV1,
    grafana_annotation_scope_resource_id_v1,
    normalize_grafana_annotation_page_v1,
)
from fyralis.connectors.runtime import TrialCaptureAuthorityV1, TrialFileCustody
from fyralis.foundation import Contract

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GrafanaPreviewCanaryReceiptV1(Contract):
    schema_version: Literal["grafana-preview-canary-v1"] = "grafana-preview-canary-v1"
    review_root: Path
    configuration_digest: Digest
    selected_scope_id: str
    sample_title: Annotated[str, Field(min_length=1, max_length=320)]
    item_limit: Annotated[int, Field(ge=1, le=100)]
    item_count: Annotated[int, Field(ge=0, le=100)]
    annotation_status: Literal["not_selected", "request_bound", "empty", "saturated", "verified"]
    captured_at: datetime
    capture_digest: Digest
    canonical_eligible: Literal[False] = False


def _authority(
    configuration: GrafanaInstallationConfigV1,
    scope_id: str,
    item_limit: int,
    captured_at: datetime,
) -> TrialCaptureAuthorityV1:
    return TrialCaptureAuthorityV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        configuration_digest=hashlib.sha256(
            json.dumps(
                [configuration.model_dump_json(), scope_id, item_limit, captured_at.isoformat()]
            ).encode()
        ).hexdigest(),
    )


def _selection(scope_id: str) -> tuple[GrafanaRawPageKindV1, str]:
    kind, uid = scope_id.split(":", 1)
    return {
        "dashboard": GrafanaRawPageKindV1.DASHBOARDS,
        "folder": GrafanaRawPageKindV1.FOLDERS,
        "alert": GrafanaRawPageKindV1.ALERT_RULES,
    }[kind], uid


def capture_grafana_preview_v1(
    *,
    configuration: GrafanaInstallationConfigV1,
    make_client: Callable[[GrafanaInstallationConfigV1], GrafanaReadOnlyClientV1],
    current_configuration: Callable[[], GrafanaInstallationConfigV1],
    root: Path,
    scope_id: str,
    item_limit: int,
    captured_at: datetime,
) -> GrafanaPreviewCanaryReceiptV1:
    if type(item_limit) is not int or not 1 <= item_limit <= 100:
        raise ValueError("Grafana preview requires an explicit item limit of 1 to 100")

    def check() -> None:
        if configuration.enabled or current_configuration() != configuration:
            raise ValueError("Grafana preview requires exact current disabled reviewed authority")

    check()
    active = configuration.model_copy(
        update={
            "enabled": True,
            "limits": configuration.limits.model_copy(
                update={
                    "annotation_page_size": min(
                        item_limit, configuration.limits.annotation_page_size
                    ),
                    "max_requests": min(
                        configuration.limits.max_requests,
                        4 * configuration.http_limits.max_attempts,
                    ),
                }
            ),
        }
    )
    client = make_client(active)
    server = client.verify_installation()
    check()
    custody = TrialFileCustody(root)
    custody.bind_authority(_authority(configuration, scope_id, item_limit, captured_at))
    custody.commit_page(
        source_type="grafana",
        resource_id="identity",
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=server.model_dump_json().encode(),
    )
    kind, uid = _selection(scope_id)
    page = client.fetch_selected_resource_page(kind=kind, uid=uid)
    check()
    custody.commit_page(
        source_type="grafana",
        resource_id="selected",
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=page.model_dump_json().encode(),
    )
    resources: tuple[str, ...] = ("identity", "selected")
    status: Literal["not_selected", "request_bound", "empty", "saturated", "verified"] = (
        "not_selected"
    )
    if kind is GrafanaRawPageKindV1.DASHBOARDS:
        scopes = tuple(
            scope for scope in configuration.annotation_scopes if scope.dashboard_uid == uid
        )
        if scopes:
            status = "request_bound"
            if active.limits.max_requests >= 4 * configuration.http_limits.max_attempts:
                end = int(captured_at.timestamp() * 1000)
                width = min(900_000, configuration.limits.max_annotation_slice_milliseconds)
                annotations = client.fetch_annotation_page(
                    scopes[0], from_milliseconds=end - width, to_milliseconds=end
                )
                check()
                custody.commit_page(
                    source_type="grafana",
                    resource_id="annotations",
                    cursor_before=None,
                    cursor_after=None,
                    complete=True,
                    raw_response=annotations.model_dump_json().encode(),
                )
                resources = (*resources, "annotations")
                status = (
                    "saturated"
                    if annotations.saturated
                    else "verified"
                    if annotations.item_count
                    else "empty"
                )
    custody.seal("grafana", resources)
    return _receipt(configuration, custody, root, scope_id, item_limit, captured_at, status)


def _receipt(
    configuration: GrafanaInstallationConfigV1,
    custody: TrialFileCustody,
    root: Path,
    scope_id: str,
    item_limit: int,
    captured_at: datetime,
    status: Literal["not_selected", "request_bound", "empty", "saturated", "verified"],
) -> GrafanaPreviewCanaryReceiptV1:
    manifest = custody.verify_sealed()
    if (
        manifest.authority != _authority(configuration, scope_id, item_limit, captured_at)
        or manifest.source_type != "grafana"
    ):
        raise ValueError("Grafana preview custody differs from disabled reviewed scope")
    identity_pages = custody.read_resource_pages("grafana", "identity")
    selected_pages = custody.read_resource_pages("grafana", "selected")
    if len(identity_pages) != 1 or len(selected_pages) != 1:
        raise ValueError("Grafana preview requires one exact identity and selected resource")
    server = GrafanaServerIdentityV1.model_validate_json(identity_pages[0][1], strict=True)
    if (
        server.organization_id,
        server.organization_name,
        server.major_version,
        server.api_profile,
    ) != (
        configuration.expected_organization_id,
        configuration.expected_organization_name,
        configuration.expected_major_version,
        configuration.api_profile,
    ):
        raise ValueError("Grafana private preview identity differs from reviewed organization")
    kind, uid = _selection(scope_id)
    page = GrafanaRawPageV1.model_validate_json(selected_pages[0][1], strict=True)
    if (
        page.item_count != 1
        or page.kind is not kind
        or page.resource_id != f"{kind.value}:{uid}"
        or page.installation_generation != configuration.installation_generation
    ):
        raise ValueError("Grafana preview did not read the exact selected resource")
    payload = json.loads(page.raw_response)
    meta = payload.get("metadata", {})
    dashboard = payload.get("dashboard", {})
    actual = (
        meta.get("name")
        if isinstance(meta, dict) and meta.get("name")
        else dashboard.get("uid")
        if isinstance(dashboard, dict) and dashboard.get("uid")
        else payload.get("uid")
    )
    if actual != uid:
        raise ValueError("Grafana preview returned a substituted selected resource")
    spec = payload.get("spec", {})
    title = spec.get("title") if isinstance(spec, dict) else None
    title = (
        title
        or (dashboard.get("title") if isinstance(dashboard, dict) else None)
        or payload.get("title")
        or uid
    )
    count = 0
    if "annotations" in manifest.resource_ids:
        annotation_pages = custody.read_resource_pages("grafana", "annotations")
        if len(annotation_pages) != 1:
            raise ValueError("Grafana preview annotation sample exceeds its one-page bound")
        annotations = GrafanaRawPageV1.model_validate_json(annotation_pages[0][1], strict=True)
        if annotations.item_count > min(item_limit, configuration.limits.annotation_page_size):
            raise ValueError("Grafana preview annotation count exceeds its reviewed bound")
        scopes = tuple(
            scope for scope in configuration.annotation_scopes if scope.dashboard_uid == uid
        )
        end = int(captured_at.timestamp() * 1000)
        width = min(900_000, configuration.limits.max_annotation_slice_milliseconds)
        if (
            kind is not GrafanaRawPageKindV1.DASHBOARDS
            or not scopes
            or annotations.resource_id != grafana_annotation_scope_resource_id_v1(scopes[0])
            or annotations.window_from_milliseconds != end - width
            or annotations.window_to_milliseconds != end
        ):
            raise ValueError(
                "Grafana annotation preview differs from the exact reviewed dashboard/window"
            )
        expected = (
            "saturated"
            if annotations.saturated
            else "verified"
            if annotations.item_count
            else "empty"
        )
        if status != expected:
            raise ValueError(
                "Grafana preview annotation classification differs from its sealed page"
            )
        if not annotations.saturated:
            count = len(
                normalize_grafana_annotation_page_v1(
                    configuration, annotations, poll_revision=int(captured_at.timestamp() * 1000)
                )
            )
    elif status not in {"not_selected", "request_bound"}:
        raise ValueError("Grafana preview is missing its claimed annotation body sample")
    return GrafanaPreviewCanaryReceiptV1(
        review_root=root,
        configuration_digest=manifest.authority.configuration_digest,
        selected_scope_id=scope_id,
        sample_title=str(title)[:320],
        item_limit=item_limit,
        item_count=count,
        annotation_status=status,
        captured_at=captured_at,
        capture_digest=manifest.capture_digest,
    )


def verify_grafana_preview_v1(
    *,
    configuration: GrafanaInstallationConfigV1,
    receipt: GrafanaPreviewCanaryReceiptV1,
    directory: Path,
    current_configuration: Callable[[], GrafanaInstallationConfigV1],
) -> None:
    root = receipt.review_root
    if (
        configuration.enabled
        or current_configuration() != configuration
        or not root.is_absolute()
        or root.is_symlink()
        or not root.is_dir()
        or root.stat().st_mode & 0o077
        or not root.resolve().is_relative_to(directory.resolve())
    ):
        raise ValueError("Grafana preview no longer matches protected current disabled review")
    if (
        _receipt(
            configuration,
            TrialFileCustody(root),
            root,
            receipt.selected_scope_id,
            receipt.item_limit,
            receipt.captured_at,
            receipt.annotation_status,
        )
        != receipt
    ):
        raise ValueError("Grafana sealed selected preview changed; reconnect and review again")
    if current_configuration() != configuration:
        raise ValueError("Grafana authority changed during preview validation")
