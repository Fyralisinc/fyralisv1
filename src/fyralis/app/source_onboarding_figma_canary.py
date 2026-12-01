"""Disabled Figma file-body preview in protected local custody, never a raw broker."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors.figma import (
    FigmaAuthorityV1,
    FigmaClientV1,
    FigmaReadV1,
    capture_command,
    decode_page,
    normalize_figma_page_v1,
)
from fyralis.connectors.runtime import TrialCaptureAuthorityV1, TrialFileCustody
from fyralis.foundation import Contract

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class FigmaPreviewCanaryReceiptV1(Contract):
    schema_version: Literal["figma-preview-canary-v1"] = "figma-preview-canary-v1"
    review_root: Path
    configuration_digest: Digest
    root_read: FigmaReadV1
    sampled_file_key: str
    sample_name: Annotated[str, Field(min_length=1, max_length=320)]
    item_limit: Annotated[int, Field(ge=1, le=100)]
    item_count: Literal[1] = 1
    captured_at: datetime
    normalized_preview_digest: Digest
    capture_digest: Digest
    canonical_eligible: Literal[False] = False


def _authority(
    configuration: FigmaAuthorityV1, item_limit: int, read: FigmaReadV1, captured_at: datetime
) -> TrialCaptureAuthorityV1:
    return TrialCaptureAuthorityV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        configuration_digest=hashlib.sha256(
            json.dumps(
                [
                    configuration.model_dump_json(),
                    item_limit,
                    read.model_dump_json(),
                    captured_at.isoformat(),
                ]
            ).encode()
        ).hexdigest(),
    )


def capture_figma_preview_v1(
    *,
    configuration: FigmaAuthorityV1,
    make_client: Callable[[FigmaAuthorityV1], FigmaClientV1],
    current_configuration: Callable[[], FigmaAuthorityV1],
    root: Path,
    item_limit: int,
    cycle_id: str,
    captured_at: datetime,
) -> FigmaPreviewCanaryReceiptV1:
    if type(item_limit) is not int or not 1 <= item_limit <= 100:
        raise ValueError("Figma body preview requires an explicit item limit of 1 to 100")

    def check() -> None:
        if configuration.enabled or current_configuration() != configuration:
            raise ValueError("Figma preview requires the exact current disabled reviewed scope")

    check()
    root_read = FigmaReadV1(
        kind="file" if configuration.file_keys else "project",
        resource_id=configuration.file_keys[0]
        if configuration.file_keys
        else configuration.project_ids[0],
        cycle_id=cycle_id,
    )
    if root_read.kind == "project" and configuration.max_requests < 2:
        raise ValueError(
            "Figma folder body preview needs two approved requests; explicitly "
            "correct the limit or select an exact file"
        )
    custody = TrialFileCustody(root)
    custody.bind_authority(_authority(configuration, item_limit, root_read, captured_at))
    page = make_client(configuration.model_copy(update={"enabled": True})).read(root_read)
    check()
    custody.commit_page(
        source_type="figma",
        resource_id="root",
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=page.raw_response,
    )
    resources: tuple[str, ...] = ("root",)
    if root_read.kind == "project":
        if not page.file_keys:
            custody.seal("figma", resources)
            raise ValueError(
                "The selected Figma folder has no readable file body. Choose a "
                "nonempty folder or exact file and review again"
            )
        key = page.file_keys[0]
        # This RAM-only GET ceiling is derived exclusively from the sealed approved folder.
        # No installation, raw producer, grant or configured selection is changed.
        child_configuration = configuration.model_copy(
            update={"enabled": True, "file_keys": (key,), "max_requests": 1}
        )
        body = make_client(child_configuration).read(
            FigmaReadV1(kind="file", resource_id=key, cycle_id=cycle_id)
        )
        check()
        custody.commit_page(
            source_type="figma",
            resource_id="body",
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=body.raw_response,
        )
        resources = ("root", "body")
    custody.seal("figma", resources)
    return _receipt(configuration, custody, root, root_read, item_limit, captured_at)


def _receipt(
    configuration: FigmaAuthorityV1,
    custody: TrialFileCustody,
    root: Path,
    read: FigmaReadV1,
    item_limit: int,
    captured_at: datetime,
) -> FigmaPreviewCanaryReceiptV1:
    manifest = custody.verify_sealed()
    if (
        manifest.authority != _authority(configuration, item_limit, read, captured_at)
        or manifest.source_type != "figma"
    ):
        raise ValueError("Figma preview differs from reviewed disabled authority")
    expected = ("root",) if read.kind == "file" else ("body", "root")
    if manifest.resource_ids != expected:
        raise ValueError("Figma preview does not contain the exact selected root and file body")
    roots = custody.read_resource_pages("figma", "root")
    if len(roots) != 1:
        raise ValueError("Figma preview root exceeds one bounded read")
    page = decode_page(configuration, read, roots[0][1])
    inventory = None
    if read.kind == "project":
        if not page.file_keys:
            raise ValueError("Figma folder preview needs one readable child file body")
        inventory = page
        bodies = custody.read_resource_pages("figma", "body")
        if len(bodies) != 1:
            raise ValueError("Figma preview body exceeds one bounded read")
        read = FigmaReadV1(kind="file", resource_id=inventory.file_keys[0], cycle_id=read.cycle_id)
        page = decode_page(configuration, read, bodies[0][1], project_inventory=inventory)
    command = capture_command(
        configuration, page, captured_at=captured_at, project_inventory=inventory
    )
    output = normalize_figma_page_v1(configuration, page, command, project_inventory=inventory)
    payload = json.loads(page.raw_response)
    return FigmaPreviewCanaryReceiptV1(
        review_root=root,
        configuration_digest=manifest.authority.configuration_digest,
        root_read=inventory.read if inventory is not None else page.read,
        sampled_file_key=page.read.resource_id,
        sample_name=payload["name"][:320],
        item_limit=item_limit,
        captured_at=captured_at,
        normalized_preview_digest=hashlib.sha256(output.payload).hexdigest(),
        capture_digest=manifest.capture_digest,
    )


def verify_figma_preview_v1(
    *,
    configuration: FigmaAuthorityV1,
    receipt: FigmaPreviewCanaryReceiptV1,
    directory: Path,
    current_configuration: Callable[[], FigmaAuthorityV1],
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
        raise ValueError("Figma preview no longer matches protected current disabled review")
    if (
        _receipt(
            configuration,
            TrialFileCustody(root),
            root,
            receipt.root_read,
            receipt.item_limit,
            receipt.captured_at,
        )
        != receipt
    ):
        raise ValueError("Figma sealed body preview changed; reconnect and review again")
    if current_configuration() != configuration:
        raise ValueError("Figma authority changed during preview validation")
