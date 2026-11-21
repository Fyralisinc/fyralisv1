"""Private bounded native jobs/profile previews; never production raw custody."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from fyralis.app.hr_source_authority import HRConfigurationV1, _digest
from fyralis.connectors.ashby.native import (
    AshbyAuthorityV1,
    AshbyClientV1,
    AshbyPositionV1,
    decode_jobs_page,
)
from fyralis.connectors.hibob.native import HiBobReadOnlyClientV1, normalize_people, verify_metadata
from fyralis.connectors.runtime import TrialCaptureAuthorityV1, TrialFileCustody
from fyralis.foundation import Contract

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class HRPreviewCanaryReceiptV1(Contract):
    schema_version: Literal["hr-preview-canary-v1"] = "hr-preview-canary-v1"
    source: Literal["ashby", "hibob"]
    review_root: Path
    configuration_digest: Digest
    item_limit: Annotated[int, Field(ge=1, le=100)]
    item_count: Annotated[int, Field(ge=1, le=100)]
    sampled_ids: tuple[str, ...]
    captured_at: datetime
    body_digest: Digest
    capture_digest: Digest
    canonical_eligible: Literal[False] = False


def sampled_hr_configuration_v1(
    configuration: HRConfigurationV1, item_limit: int
) -> HRConfigurationV1:
    if type(item_limit) is not int or not 1 <= item_limit <= 100:
        raise ValueError("HR body preview requires an explicit item limit of 1 to 100")
    if isinstance(configuration, AshbyAuthorityV1):
        return configuration.model_copy(
            update={"page_size": min(configuration.page_size, item_limit)}
        )
    bound = min(item_limit, configuration.batch_size)
    return configuration.model_copy(
        update={"selected_employee_ids": configuration.selected_employee_ids[:bound]}
    )


def _authority(
    configuration: HRConfigurationV1, item_limit: int, captured_at: datetime
) -> TrialCaptureAuthorityV1:
    return TrialCaptureAuthorityV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        configuration_digest=hashlib.sha256(
            json.dumps([_digest(configuration), item_limit, captured_at.isoformat()]).encode()
        ).hexdigest(),
    )


def _receipt(
    configuration: HRConfigurationV1, root: Path, item_limit: int, captured_at: datetime
) -> HRPreviewCanaryReceiptV1:
    custody = TrialFileCustody(root)
    manifest = custody.verify_sealed()
    source: Literal["ashby", "hibob"] = (
        "ashby" if isinstance(configuration, AshbyAuthorityV1) else "hibob"
    )
    if (
        manifest.authority != _authority(configuration, item_limit, captured_at)
        or manifest.source_type != source
    ):
        raise ValueError("HR preview differs from exact reviewed disabled authority")
    expected = ("body",) if source == "ashby" else ("body", "metadata")
    if manifest.resource_ids != expected:
        raise ValueError("HR preview does not contain the exact bounded body reads")
    sampled = sampled_hr_configuration_v1(configuration, item_limit)
    bodies = custody.read_resource_pages(source, "body")
    if len(bodies) != 1:
        raise ValueError("HR preview requires exactly one bounded body read")
    raw = bodies[0][1]
    if isinstance(sampled, AshbyAuthorityV1):
        page = decode_jobs_page(sampled, AshbyPositionV1(cycle_id="0" * 32), raw)
        ids = tuple(job.id for job in page.response.results)
        if len(ids) > sampled.page_size:
            raise ValueError("HR job body exceeds the reviewed preview item limit")
        content = [job.model_dump(mode="json") for job in page.response.results]
    else:
        metadata = custody.read_resource_pages(source, "metadata")
        if len(metadata) != 1:
            raise ValueError("HR preview requires exactly one metadata read")
        verify_metadata(sampled, metadata[0][1])
        people = normalize_people(sampled, raw, sampled.selected_employee_ids)
        ids = tuple(person.employee_id for person in people)
        content = [person.model_dump(mode="json") for person in people]
        if not any(
            value is not None and (not isinstance(value, str) or bool(value.strip()))
            for person in people
            for key, value in person.fields
            if key != "root.id"
        ):
            raise ValueError("No substantive HiBob body. Select and authorize a nonempty field.")
    if not ids or len(ids) > item_limit:
        raise ValueError("No nonempty HR body within the item limit. Correct scope and retry.")
    return HRPreviewCanaryReceiptV1(
        source=source,
        review_root=root,
        configuration_digest=manifest.authority.configuration_digest,
        item_limit=item_limit,
        item_count=len(ids),
        sampled_ids=ids,
        captured_at=captured_at,
        body_digest=hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest(),
        capture_digest=manifest.capture_digest,
    )


def capture_hr_preview_v1(
    *,
    configuration: HRConfigurationV1,
    client: AshbyClientV1 | HiBobReadOnlyClientV1,
    current_configuration: Callable[[], HRConfigurationV1],
    root: Path,
    item_limit: int,
    captured_at: datetime,
) -> HRPreviewCanaryReceiptV1:
    if configuration.enabled or current_configuration() != configuration:
        raise ValueError("HR preview requires exact current disabled reviewed authority")
    sampled = sampled_hr_configuration_v1(configuration, item_limit)
    source: Literal["ashby", "hibob"] = (
        "ashby" if isinstance(configuration, AshbyAuthorityV1) else "hibob"
    )
    custody = TrialFileCustody(root)
    custody.bind_authority(_authority(configuration, item_limit, captured_at))
    resources: tuple[str, ...] = ("body",)
    if isinstance(sampled, AshbyAuthorityV1):
        if not isinstance(client, AshbyClientV1):
            raise TypeError("Ashby preview requires its native client")
        raw = client.jobs_page(AshbyPositionV1(cycle_id="0" * 32)).raw_response
    else:
        if not isinstance(client, HiBobReadOnlyClientV1):
            raise TypeError("HiBob preview requires its native client")
        metadata = client.metadata()
        custody.commit_page(
            source_type=source,
            resource_id="metadata",
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=metadata,
        )
        verify_metadata(sampled, metadata)
        raw = client.people(sampled, sampled.selected_employee_ids)
        resources = ("body", "metadata")
    custody.commit_page(
        source_type=source,
        resource_id="body",
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=raw,
    )
    custody.seal(source, resources)
    if current_configuration() != configuration:
        raise ValueError("HR authority changed during private body preview")
    return _receipt(configuration, root, item_limit, captured_at)


def verify_hr_preview_v1(
    *,
    configuration: HRConfigurationV1,
    receipt: HRPreviewCanaryReceiptV1,
    directory: Path,
    current_configuration: Callable[[], HRConfigurationV1],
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
        raise ValueError("HR preview no longer matches protected current disabled review")
    if _receipt(configuration, root, receipt.item_limit, receipt.captured_at) != receipt:
        raise ValueError("HR sealed body preview changed; read and review again")
