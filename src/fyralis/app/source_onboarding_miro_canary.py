"""Disabled Miro item sample: sealed local custody and current-parser preview only.

No broker, checkpoint store, database authority or canonical writer is accepted.
The caller supplies a distinct protected root for every explicit review attempt.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field

from fyralis.connectors import (
    MiroInstallationV1,
    MiroRejected,
    SourceHttpClient,
    SourceRuntimeCredentialV1,
    TrialCaptureAuthorityV1,
    TrialFileCustody,
    miro_provider_modified_at_v2,
    miro_snapshot_content_v1,
    verify_context,
)
from fyralis.connectors import (
    miro_authority_digest as authority_digest,
)
from fyralis.connectors import (
    parse_miro_json as _json,
)
from fyralis.foundation import Contract

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class MiroNormalizedPreviewV1(Contract):
    source_item_key: str
    resource_id: str
    content: str
    modified_at: datetime
    canonical_eligible: Literal[False] = False


class MiroPreviewCanaryReceiptV1(Contract):
    """An observed sample, never a completed production acquisition checkpoint."""

    schema_version: Literal["miro-preview-canary-v1"] = "miro-preview-canary-v1"
    authority_digest: Digest
    review_root: Path
    item_limit: Annotated[int, Field(ge=10, le=100)]
    sampled_board_id: str
    item_count: Annotated[int, Field(ge=1, le=100)]
    provider_has_more: bool
    capture_digest: Digest
    item_projection_digests: tuple[Digest, ...]


def capture_miro_onboarding_canary_v1(
    *,
    configuration: MiroInstallationV1,
    credential: SourceRuntimeCredentialV1,
    root: Path,
    current_configuration: Callable[[], MiroInstallationV1 | None],
    item_limit: int,
    credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    provider_free_base_url: str | None = None,
) -> MiroPreviewCanaryReceiptV1:
    if type(item_limit) is not int or not 10 <= item_limit <= 100:
        raise MiroRejected(
            "Miro item preview requires a reviewed limit of 10 to 100; "
            "correct the limit explicitly before retrying"
        )

    def check_current() -> None:
        if (
            configuration.enabled
            or not configuration.selected_board_ids
            or current_configuration() != configuration
        ):
            raise MiroRejected("Miro preview requires the exact current disabled reviewed scope")

    check_current()
    if not root.is_absolute():
        raise MiroRejected("Miro preview custody root must be absolute")
    origin = "https://api.miro.com"
    if provider_free_base_url is not None:
        parsed = urlsplit(provider_free_base_url)
        try:
            loopback = (
                parsed.hostname is not None and ipaddress.ip_address(parsed.hostname).is_loopback
            )
        except ValueError:
            loopback = False
        if (
            not loopback
            or parsed.scheme != "http"
            or parsed.port is None
            or parsed.username
            or parsed.password
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise MiroRejected("Miro provider-free origin must be an exact loopback HTTP origin")
        origin = provider_free_base_url
    board = configuration.selected_board_ids[0]
    page_size = min(configuration.page_size, item_limit, 50)
    custody = TrialFileCustody(root)
    context_digest = hashlib.sha256(
        json.dumps(
            {
                "configuration": configuration.model_dump(mode="json"),
                "review_root": str(root.resolve()),
                "item_limit": item_limit,
                "sampled_board_id": board,
                "page_size": page_size,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            configuration_digest=context_digest,
        )
    )
    if custody.is_sealed():
        custody.verify_sealed()
    client = SourceHttpClient(
        base_url=origin,
        credential=credential,
        limits=configuration.http_limits,
        request_budget=3 * configuration.http_limits.max_attempts,
        credential_refresh=credential_refresh,
    )
    resources = ("identity", f"board/{board}/metadata", f"board/{board}/sample")
    requests: tuple[tuple[str, dict[str, str | int]], ...] = (
        ("/v1/oauth-token", {}),
        (f"/v2/boards/{board}", {}),
        (f"/v2/boards/{board}/items", {"limit": page_size}),
    )
    for resource, (path, query) in zip(resources, requests, strict=True):
        check_current()
        checkpoint = custody.checkpoint("miro", resource)
        if not checkpoint.complete:
            raw = client.get(path, query=query).raw
            check_current()
            custody.commit_page(
                source_type="miro",
                resource_id=resource,
                cursor_before=None,
                cursor_after=None,
                complete=True,
                raw_response=raw,
            )  # This sampled response only.
        pages = custody.read_resource_pages("miro", resource)
        if len(pages) != 1:
            raise MiroRejected("Miro preview resource has unexpected page count")
        _receipt, raw = pages[0]
        if len(raw) > configuration.http_limits.max_response_bytes:
            raise MiroRejected("Miro preview response exceeds reviewed byte bound")
        if resource == "identity":
            verify_context(configuration, raw)
        elif resource.endswith("/metadata"):
            payload = _json(raw)
            team = payload.get("team")
            if (
                payload.get("id") != board
                or not isinstance(team, dict)
                or team.get("id") != configuration.team_id
            ):
                raise MiroRejected("Miro preview board escaped the selected team/board scope")
    return _sealed_preview_receipt(configuration, root, item_limit, custody, current_configuration)


def _sealed_preview_receipt(
    configuration: MiroInstallationV1,
    root: Path,
    item_limit: int,
    custody: TrialFileCustody,
    current_configuration: Callable[[], MiroInstallationV1 | None],
) -> MiroPreviewCanaryReceiptV1:
    board = configuration.selected_board_ids[0]
    page_size = min(configuration.page_size, item_limit, 50)
    resources = ("identity", f"board/{board}/metadata", f"board/{board}/sample")

    def check_current() -> None:
        if configuration.enabled or current_configuration() != configuration:
            raise MiroRejected(
                "Miro preview disabled authority changed; reconnect and review again"
            )

    check_current()
    for resource in resources:
        pages = custody.read_resource_pages("miro", resource)
        if len(pages) != 1 or pages[0][0].raw_length > configuration.http_limits.max_response_bytes:
            raise MiroRejected("Miro preview custody exceeds its reviewed response bounds")
    verify_context(configuration, custody.read_resource_pages("miro", resources[0])[0][1])
    metadata = _json(custody.read_resource_pages("miro", resources[1])[0][1])
    team = metadata.get("team")
    if (
        metadata.get("id") != board
        or not isinstance(team, dict)
        or team.get("id") != configuration.team_id
    ):
        raise MiroRejected("Miro preview board escaped selected team/board scope")
    _item_receipt, item_raw = custody.read_resource_pages("miro", resources[-1])[0]
    items = _json(item_raw).get("data")
    if not isinstance(items, list) or not 1 <= len(items) <= page_size:
        raise MiroRejected("Miro preview needs one nonempty item page within the reviewed bound")
    payload = _json(item_raw)
    if type(payload.get("size")) is not int or payload["size"] != len(items):
        raise MiroRejected("Miro preview item page size differs from its actual items")
    cursor = payload.get("cursor")
    if cursor is not None and (not isinstance(cursor, str) or not 1 <= len(cursor) <= 4096):
        raise MiroRejected("Miro preview item cursor is malformed")
    if cursor is None:
        links = payload.get("links")
        if links is not None and (not isinstance(links, dict) or links.get("next")):
            raise MiroRejected("Miro preview has a next link without a supported cursor")
        total = payload.get("total")
        if total is not None and (type(total) is not int or total > len(items)):
            raise MiroRejected("Miro preview item pagination is inconsistent")

    # These are pure parser projections, not native messages, checkpoints,
    # enabled authority or canonical-eligible envelopes. The production V2 writer
    # calls these exact content/revision functions behind its separate authority gates.
    projections: list[MiroNormalizedPreviewV1] = []
    preview_resources: tuple[tuple[Literal["board", "items"], str], ...] = (
        ("board", resources[1]),
        ("items", resources[2]),
    )
    for kind, resource in preview_resources:
        _raw_receipt, raw = custody.read_resource_pages("miro", resource)[0]
        records = miro_snapshot_content_v1(raw, kind=kind, board_id=board)
        parsed_items = tuple(
            MiroNormalizedPreviewV1(
                source_item_key=key,
                resource_id=identity,
                content=content,
                modified_at=miro_provider_modified_at_v2(raw, kind=kind, resource_id=identity),
            )
            for key, identity, content in records
        )
        if kind == "board" and len(parsed_items) != 1:
            raise MiroRejected("Miro preview board metadata did not normalize")
        if kind == "items":
            projections = list(parsed_items)
    if len(projections) != len(items):
        raise MiroRejected(
            "Miro preview contains unsupported or ambiguous items; correct the board and retry"
        )
    check_current()
    manifest = custody.seal("miro", resources)
    check_current()
    return MiroPreviewCanaryReceiptV1(
        authority_digest=authority_digest(configuration),
        review_root=root.resolve(),
        item_limit=item_limit,
        sampled_board_id=board,
        item_count=len(items),
        provider_has_more=_json(item_raw).get("cursor") is not None,
        capture_digest=manifest.capture_digest,
        item_projection_digests=tuple(
            hashlib.sha256(item.model_dump_json().encode()).hexdigest() for item in projections
        ),
    )


def verify_miro_preview_canary_v1(
    *,
    configuration: MiroInstallationV1,
    receipt: MiroPreviewCanaryReceiptV1,
    directory: Path,
    current_configuration: Callable[[], MiroInstallationV1 | None],
) -> None:
    try:
        receipt.review_root.resolve().relative_to(directory.resolve())
    except ValueError:
        raise MiroRejected(
            "Miro preview receipt escaped its protected generation directory"
        ) from None
    if (
        not receipt.review_root.is_absolute()
        or configuration.enabled
        or receipt.authority_digest != authority_digest(configuration)
    ):
        raise MiroRejected("Miro preview receipt differs from reviewed disabled authority")
    custody = TrialFileCustody(receipt.review_root)
    manifest = custody.verify_sealed()
    board = configuration.selected_board_ids[0]
    digest = hashlib.sha256(
        json.dumps(
            {
                "configuration": configuration.model_dump(mode="json"),
                "review_root": str(receipt.review_root.resolve()),
                "item_limit": receipt.item_limit,
                "sampled_board_id": board,
                "page_size": min(configuration.page_size, receipt.item_limit, 50),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    expected = TrialCaptureAuthorityV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        configuration_digest=digest,
    )
    if manifest.authority != expected or manifest.source_type != "miro":
        raise MiroRejected("Miro preview custody differs from exact review context")
    if (
        _sealed_preview_receipt(
            configuration, receipt.review_root, receipt.item_limit, custody, current_configuration
        )
        != receipt
    ):
        raise MiroRejected("Miro preview receipt does not match its sealed normalized sample")
