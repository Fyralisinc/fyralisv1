from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import cast

from pydantic import SecretStr, ValidationError

from fyralis.connectors.grafana import (
    GrafanaAcquisitionError,
    GrafanaAnnotationRevisionV1,
    GrafanaAnnotationScopeV1,
    GrafanaInstallationConfigV1,
    GrafanaMalformedResponse,
    GrafanaOperationalResourceKindV1,
    GrafanaOperationalResourceRevisionV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaReadOnlyClientV1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
    grafana_raw_page_custody_bytes_v1,
    normalize_grafana_annotation_page_v1,
    normalize_grafana_configuration_page_v1,
    replay_grafana_raw_page_custody_v1,
)
from fyralis.connectors.http import SourceHttpError, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import TrialCaptureAuthorityV1, TrialCustodyError, TrialFileCustody

_SOURCE = "grafana"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, read-only Grafana live qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--annotation-from-milliseconds", type=int, required=True)
    parser.add_argument("--annotation-to-milliseconds", type=int, required=True)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _protected_file(path: Path, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError(f"{label} permissions are too broad")
    return resolved


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Grafana qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Grafana qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Grafana qualification output permissions are too broad")
    return resolved


def _configuration(path: Path) -> tuple[GrafanaInstallationConfigV1, bytes]:
    raw = _protected_file(path, "Grafana configuration").read_bytes()
    try:
        configuration = GrafanaInstallationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Grafana configuration is malformed") from error
    if not configuration.enabled:
        raise ValueError("Grafana configuration is disabled")
    return configuration, raw


def _write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError("Grafana qualification artifact contains different bytes")
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _capture_pages(
    custody: TrialFileCustody,
    configuration: GrafanaInstallationConfigV1,
    resource_id: str,
    fetch: Callable[[str | None], GrafanaRawPageV1],
) -> None:
    checkpoint = custody.checkpoint(_SOURCE, resource_id)
    while not checkpoint.complete:
        if checkpoint.sequence >= configuration.limits.max_pages:
            raise ValueError("Grafana inventory page bound exceeded")
        page = fetch(checkpoint.cursor)
        if page.request_cursor != checkpoint.cursor:
            raise ValueError("Grafana page cursor differs from durable checkpoint")
        custody.commit_page(
            source_type=_SOURCE,
            resource_id=resource_id,
            cursor_before=checkpoint.cursor,
            cursor_after=page.next_cursor,
            complete=page.next_cursor is None,
            raw_response=grafana_raw_page_custody_bytes_v1(configuration, page),
        )
        checkpoint = custody.checkpoint(_SOURCE, resource_id)


def _capture_single(
    custody: TrialFileCustody,
    configuration: GrafanaInstallationConfigV1,
    resource_id: str,
    fetch: Callable[[], GrafanaRawPageV1],
) -> None:
    if custody.checkpoint(_SOURCE, resource_id).complete:
        return
    page = fetch()
    custody.commit_page(
        source_type=_SOURCE,
        resource_id=resource_id,
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=grafana_raw_page_custody_bytes_v1(configuration, page),
    )


def _annotation_resource(scope_id: str, start: int, end: int) -> str:
    return f"{scope_id}:{start}:{end}"


def _annotation_tree(
    custody: TrialFileCustody,
    configuration: GrafanaInstallationConfigV1,
    scope: GrafanaAnnotationScopeV1,
    start: int,
    end: int,
    fetch: Callable[..., GrafanaRawPageV1] | None,
) -> tuple[str, ...]:
    maximum = configuration.limits.max_annotation_slice_milliseconds
    if end - start > maximum:
        boundary = min(start + maximum, end)
        return (
            *_annotation_tree(custody, configuration, scope, start, boundary, fetch),
            *_annotation_tree(custody, configuration, scope, boundary, end, fetch),
        )
    scope_id = grafana_annotation_scope_resource_id_v1(scope)
    resource_id = _annotation_resource(scope_id, start, end)
    checkpoint = custody.checkpoint(_SOURCE, resource_id)
    if not checkpoint.complete:
        if fetch is None:
            raise ValueError("Grafana replay annotation capture is incomplete")
        page = fetch(scope, from_milliseconds=start, to_milliseconds=end)
        if page.window_from_milliseconds != start or page.window_to_milliseconds != end:
            raise ValueError("Grafana annotation page window changed")
        custody.commit_page(
            source_type=_SOURCE,
            resource_id=resource_id,
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=grafana_raw_page_custody_bytes_v1(configuration, page),
        )
    pages = custody.read_resource_pages(_SOURCE, resource_id)
    if len(pages) != 1:
        raise ValueError("Grafana annotation custody is incomplete")
    page = replay_grafana_raw_page_custody_v1(pages[0][1], configuration)
    resources = [resource_id]
    if page.saturated:
        minimum = configuration.limits.minimum_annotation_slice_milliseconds
        if end - start < minimum * 2:
            raise ValueError("Grafana annotation minimum time slice remains saturated")
        midpoint = start + (end - start) // 2
        resources.extend(_annotation_tree(custody, configuration, scope, start, midpoint, fetch))
        resources.extend(_annotation_tree(custody, configuration, scope, midpoint, end, fetch))
    return tuple(resources)


def _page(
    custody: TrialFileCustody,
    configuration: GrafanaInstallationConfigV1,
    resource_id: str,
) -> Iterator[GrafanaRawPageV1]:
    for _, raw in custody.read_resource_pages(_SOURCE, resource_id):
        yield replay_grafana_raw_page_custody_v1(raw, configuration)


def _normalize(
    custody: TrialFileCustody,
    configuration: GrafanaInstallationConfigV1,
    resources: tuple[str, ...],
) -> dict[str, object]:
    configuration_revisions: list[GrafanaOperationalResourceRevisionV1] = []
    annotations: list[GrafanaAnnotationRevisionV1] = []
    revision = 0
    for resource in resources:
        for page in _page(custody, configuration, resource):
            revision += 1
            if page.kind is GrafanaRawPageKindV1.ANNOTATIONS:
                if not page.saturated:
                    annotations.extend(
                        normalize_grafana_annotation_page_v1(
                            configuration, page, poll_revision=revision
                        )
                    )
            else:
                configuration_revisions.extend(
                    normalize_grafana_configuration_page_v1(
                        configuration, page, poll_revision=revision
                    )
                )
    by_kind = {
        kind: tuple(item for item in configuration_revisions if item.kind is kind)
        for kind in GrafanaOperationalResourceKindV1
    }
    expected = {
        GrafanaOperationalResourceKindV1.FOLDER: set(configuration.selected_folder_uids),
        GrafanaOperationalResourceKindV1.DASHBOARD: set(configuration.selected_dashboard_uids),
        GrafanaOperationalResourceKindV1.ALERT_RULE: set(configuration.selected_alert_rule_uids),
    }
    for kind, values in by_kind.items():
        identities = tuple(item.uid for item in values)
        if len(identities) != len(set(identities)) or set(identities) != expected[kind]:
            raise ValueError(f"Grafana selected {kind.value} inventory is incomplete")
    basis = [
        *(item.model_dump(mode="json") for item in configuration_revisions),
        *(item.model_dump(mode="json") for item in annotations),
    ]
    return {
        "alert_rules": len(by_kind[GrafanaOperationalResourceKindV1.ALERT_RULE]),
        "annotations": len(annotations),
        "dashboards": len(by_kind[GrafanaOperationalResourceKindV1.DASHBOARD]),
        "folders": len(by_kind[GrafanaOperationalResourceKindV1.FOLDER]),
        "semantic_digest": hashlib.sha256(_canonical_bytes(basis)).hexdigest(),
    }


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, configuration_raw = _configuration(args.configuration)
    start = args.annotation_from_milliseconds
    end = args.annotation_to_milliseconds
    if start < 0 or start >= end:
        raise ValueError("Grafana annotation window is malformed")
    output = _external_directory(args.output_root)
    custody = TrialFileCustody(output / "capture")
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            configuration_digest=hashlib.sha256(configuration_raw).hexdigest(),
        )
    )
    resources = ["folders", "dashboards", "alert-rules"]
    if args.replay_only:
        manifest = custody.verify_sealed()
        resources = list(manifest.resource_ids)
    else:
        if not args.acknowledge_live_read:
            raise ValueError("live Grafana read was not acknowledged")
        secret = os.environ.get(configuration.credential_reference.variable_name)
        if not secret:
            raise ValueError("Grafana credential reference is unavailable")
        client = GrafanaReadOnlyClientV1(
            configuration, SourceRuntimeCredentialV1(secret=SecretStr(secret))
        )
        client.verify_installation()
        _capture_pages(
            custody,
            configuration,
            "folders",
            lambda cursor: client.fetch_folder_page(cursor=cursor),
        )
        _capture_pages(
            custody,
            configuration,
            "dashboards",
            lambda cursor: client.fetch_dashboard_page(cursor=cursor),
        )
        _capture_single(custody, configuration, "alert-rules", client.fetch_alert_rule_page)
        for scope in configuration.annotation_scopes:
            resources.extend(
                _annotation_tree(
                    custody,
                    configuration,
                    scope,
                    start,
                    end,
                    client.fetch_annotation_page,
                )
            )
        manifest = custody.seal(_SOURCE, tuple(resources))
    normalized = _normalize(custody, configuration, manifest.resource_ids)
    annotation_pages = sum(
        resource.startswith("annotation-scope:") for resource in manifest.resource_ids
    )
    annotation_leaf_pages = sum(
        not page.saturated
        for resource in manifest.resource_ids
        if resource.startswith("annotation-scope:")
        for page in _page(custody, configuration, resource)
    )
    receipt: dict[str, object] = {
        "schema_version": "grafana-live-qualification-v1",
        "authority": {
            "tenant_id": configuration.tenant_id,
            "source_instance_id": configuration.source_instance_id,
            "connector_installation_id": configuration.connector_installation_id,
            "installation_generation": configuration.installation_generation,
            "authority_digest": grafana_authority_digest_v1(configuration),
            "api_profile": configuration.api_profile.value,
            "expected_major_version": configuration.expected_major_version,
            "organization_id": configuration.expected_organization_id,
        },
        "annotation_window": {"from_milliseconds": start, "to_milliseconds": end},
        "capture": {
            "annotation_leaf_pages": annotation_leaf_pages,
            "annotation_pages": annotation_pages,
            "configuration_pages": sum(
                1
                for resource in ("folders", "dashboards", "alert-rules")
                for _ in custody.read_resource_pages(_SOURCE, resource)
            ),
            "raw_object_count": len(manifest.raw_object_digests),
        },
        "capture_digest": manifest.capture_digest,
        "normalized": normalized,
        "claims": {
            "database_write": False,
            "grafana_write": False,
            "model_egress": False,
            "production_qualified": False,
            "think_activation": False,
        },
    }
    _write_once(output / "qualification-receipt.json", _canonical_bytes(receipt))
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        GrafanaAcquisitionError,
        GrafanaMalformedResponse,
        SourceHttpError,
        TrialCustodyError,
        ValidationError,
        OSError,
        ValueError,
    ) as error:
        print(f"Grafana live qualification failed safely: {error}", file=sys.stderr)
        return 1
    normalized = cast(dict[str, object], receipt["normalized"])
    print(
        "Grafana live qualification sealed: "
        f"resources={normalized['folders']}/{normalized['dashboards']}/"
        f"{normalized['alert_rules']} annotations={normalized['annotations']} "
        "credential_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
