"""Sealed disabled Fireflies body preview; no production broker or canonical writer."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from fyralis.app.fireflies_documents import _FIREFLIES_TRANSCRIPT_POLICY_V1
from fyralis.connectors import normalize_document
from fyralis.connectors.fireflies import (
    FirefliesGraphQLClientV1,
    FirefliesInstallationConfigV1,
    normalize_fireflies_transcript_capture_v1,
)
from fyralis.connectors.fireflies.custody import (
    fireflies_discovery_capture_bytes_v1,
    fireflies_transcript_capture_bytes_v1,
    replay_fireflies_discovery_capture_v1,
)
from fyralis.connectors.fireflies_documents import adapt_fireflies_meeting_v1
from fyralis.connectors.runtime import TrialCaptureAuthorityV1, TrialFileCustody
from fyralis.foundation import Contract

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class FirefliesPreviewCanaryReceiptV1(Contract):
    schema_version: Literal["fireflies-preview-canary-v1"] = "fireflies-preview-canary-v1"
    review_root: Path
    configuration_digest: Digest
    item_limit: Annotated[int, Field(ge=1, le=100)]
    from_date: datetime
    to_date: datetime
    candidate_count: Annotated[int, Field(ge=1, le=50)]
    empty_count: Annotated[int, Field(ge=0, le=49)]
    item_count: Literal[1] = 1
    sample_title: Annotated[str, Field(min_length=1, max_length=320)]
    sentence_count: Annotated[int, Field(ge=1)]
    section_count: Annotated[int, Field(ge=1)]
    transcript_revision_digest: Digest
    capture_digest: Digest
    canonical_eligible: Literal[False] = False


def _configuration_digest(configuration: FirefliesInstallationConfigV1) -> str:
    return hashlib.sha256(configuration.model_dump_json().encode()).hexdigest()


def fireflies_canary_configuration_v1(
    configuration: FirefliesInstallationConfigV1, item_limit: int
) -> FirefliesInstallationConfigV1:
    if type(item_limit) is not int or not 1 <= item_limit <= 100:
        raise ValueError("Fireflies canary requires an explicit candidate limit of 1 to 100")
    candidates = min(item_limit, 50)
    budget = (2 + 2 * candidates) * configuration.http_limits.max_attempts
    return configuration.model_copy(
        update={
            "enabled": True,
            "limits": configuration.limits.model_copy(
                update={
                    "page_size": candidates,
                    "max_pages": 1,
                    "max_transcripts": candidates,
                    "max_requests": budget,
                }
            ),
        }
    )


def _authority(
    configuration: FirefliesInstallationConfigV1,
    item_limit: int,
    from_date: datetime,
    to_date: datetime,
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
                    from_date.isoformat(),
                    to_date.isoformat(),
                ]
            ).encode()
        ).hexdigest(),
    )


def _resource(transcript_id: str) -> str:
    return "transcript:" + hashlib.sha256(transcript_id.encode()).hexdigest()


def capture_fireflies_preview_v1(
    *,
    configuration: FirefliesInstallationConfigV1,
    client: FirefliesGraphQLClientV1,
    root: Path,
    item_limit: int,
    from_date: datetime,
    to_date: datetime,
    current_configuration: Callable[[], FirefliesInstallationConfigV1],
) -> FirefliesPreviewCanaryReceiptV1:
    active = fireflies_canary_configuration_v1(configuration, item_limit)

    def check() -> None:
        if configuration.enabled or current_configuration() != configuration:
            raise ValueError("Fireflies preview requires the exact current disabled reviewed scope")

    check()
    custody = TrialFileCustody(root)
    custody.bind_authority(_authority(configuration, item_limit, from_date, to_date))
    page = client.fetch_transcript_page(from_date=from_date, to_date=to_date, skip=0)
    check()
    custody.commit_page(
        source_type="fireflies",
        resource_id="index",
        cursor_before=None,
        cursor_after=None,
        complete=True,
        raw_response=fireflies_discovery_capture_bytes_v1(page, active),
    )
    resources = ["index"]
    found = False
    for reference in page.transcripts:
        check()
        hydration = client.hydrate_transcript(reference)
        check()
        raw = fireflies_transcript_capture_bytes_v1(hydration, active)
        resource = _resource(reference.transcript_id)
        custody.commit_page(
            source_type="fireflies",
            resource_id=resource,
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=raw,
        )
        resources.append(resource)
        dossier = normalize_fireflies_transcript_capture_v1(
            raw, approved_from_date=from_date, approved_to_date=to_date
        )
        if dossier.sentences:
            found = True
            break
    custody.seal("fireflies", tuple(resources))
    check()
    if not found:
        raise ValueError(
            "No readable nonempty human transcript was found in the reviewed candidate bound. "
            "Complete or share a transcript within the last 30 days, then run the canary again. "
            "If the candidate limit excludes it, change that limit explicitly before reconnecting."
        )
    return _receipt(configuration, root, item_limit, from_date, to_date, custody)


def _receipt(
    configuration: FirefliesInstallationConfigV1,
    root: Path,
    item_limit: int,
    from_date: datetime,
    to_date: datetime,
    custody: TrialFileCustody,
) -> FirefliesPreviewCanaryReceiptV1:
    manifest = custody.verify_sealed()
    if (
        manifest.authority != _authority(configuration, item_limit, from_date, to_date)
        or manifest.source_type != "fireflies"
    ):
        raise ValueError("Fireflies preview custody differs from reviewed disabled authority")
    active = fireflies_canary_configuration_v1(configuration, item_limit)
    index = custody.read_resource_pages("fireflies", "index")
    if len(index) != 1:
        raise ValueError("Fireflies preview index page count differs from its one-page bound")
    page = replay_fireflies_discovery_capture_v1(index[0][1], active)
    if page.from_date != from_date or page.to_date != to_date or page.request_skip != 0:
        raise ValueError("Fireflies preview discovery window differs from reviewed bound")
    count = len(manifest.resource_ids) - 1
    if not 1 <= count <= min(item_limit, 50, len(page.transcripts)):
        raise ValueError("Fireflies preview candidate count exceeds reviewed bounds")
    expected_resources = (
        "index",
        *(_resource(ref.transcript_id) for ref in page.transcripts[:count]),
    )
    if manifest.resource_ids != tuple(sorted(expected_resources)):
        raise ValueError("Fireflies preview candidate identities differ from its sealed index")
    for number, reference in enumerate(page.transcripts[:count]):
        pages = custody.read_resource_pages("fireflies", _resource(reference.transcript_id))
        if (
            len(pages) != 1
            or pages[0][0].raw_length > configuration.http_limits.max_response_bytes * 2
        ):
            raise ValueError("Fireflies preview body exceeds reviewed response bounds")
        dossier = normalize_fireflies_transcript_capture_v1(
            pages[0][1], approved_from_date=from_date, approved_to_date=to_date
        )
        if dossier.transcript_id != reference.transcript_id:
            raise ValueError("Fireflies preview body differs from discovered transcript identity")
        if number < count - 1:
            if dossier.sentences:
                raise ValueError("Fireflies preview exceeded its first verified body")
            continue
        if not dossier.sentences:
            raise ValueError("Fireflies preview needs a nonempty human transcript body")
        adaptation = adapt_fireflies_meeting_v1(dossier, active, revision_order=0)
        normalized = normalize_document(
            adaptation.occurrence, policy=_FIREFLIES_TRANSCRIPT_POLICY_V1
        )
        return FirefliesPreviewCanaryReceiptV1(
            review_root=root,
            configuration_digest=_configuration_digest(configuration),
            item_limit=item_limit,
            from_date=from_date,
            to_date=to_date,
            candidate_count=count,
            empty_count=count - 1,
            sample_title=dossier.header.title[:320],
            sentence_count=len(dossier.sentences),
            section_count=len(normalized.sections),
            transcript_revision_digest=dossier.transcript_revision_digest,
            capture_digest=manifest.capture_digest,
        )
    raise ValueError("Fireflies verified preview is unavailable")


def verify_fireflies_preview_v1(
    *,
    configuration: FirefliesInstallationConfigV1,
    receipt: FirefliesPreviewCanaryReceiptV1,
    directory: Path,
    current_configuration: Callable[[], FirefliesInstallationConfigV1],
) -> None:
    if configuration.enabled or current_configuration() != configuration:
        raise ValueError("Fireflies preview no longer matches the current disabled review")
    root = receipt.review_root
    if (
        not root.is_absolute()
        or root.is_symlink()
        or not root.is_dir()
        or root.stat().st_mode & 0o077
        or not root.resolve().is_relative_to(directory.resolve())
    ):
        raise ValueError("Fireflies preview directory is outside protected review custody")
    if (
        _receipt(
            configuration,
            root,
            receipt.item_limit,
            receipt.from_date,
            receipt.to_date,
            TrialFileCustody(root),
        )
        != receipt
    ):
        raise ValueError(
            "Fireflies sealed body preview changed; reconnect and review a fresh sample"
        )
    if current_configuration() != configuration:
        raise ValueError("Fireflies reviewed authority changed during preview verification")
