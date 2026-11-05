from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime
from typing import Any, NoReturn, cast

import pytest

from fyralis.connectors.acquisition_ownership import SourceCapabilityOwnershipV1
from fyralis.connectors.fireflies import (
    FirefliesPrincipalV1,
    FirefliesTranscriptPageV1,
    FirefliesTranscriptReferenceV1,
)
from fyralis.connectors.fireflies.mcp_adoption import fireflies_mcp_source_ownership_v1
from fyralis.connectors.fireflies.mcp_onboarding_preview import (
    compose_fireflies_mcp_onboarding_preview_v1,
)
from fyralis.connectors.fireflies_documents import adapt_fireflies_meeting_v1
from tests.connectors.test_fireflies_mcp_ingestion import _authority

FROM = datetime(2026, 11, 2, tzinfo=UTC)
TO = datetime(2026, 11, 26, tzinfo=UTC)
LIVE_PROOF_DIGEST = hashlib.sha256(b"sanitized-live-fireflies-capability-receipt").hexdigest()


def _manifest() -> SourceCapabilityOwnershipV1:
    authority = _authority()
    return fireflies_mcp_source_ownership_v1(
        profile_digest=authority.mcp.expected_tool_profile_digest or "",
        proof_digest=LIVE_PROOF_DIGEST,
        proof_reference="qualification://fireflies/live-20261105",
    )


def _page(*, complete: bool = True) -> FirefliesTranscriptPageV1:
    raw = b"sanitized inventory"
    return FirefliesTranscriptPageV1(
        installation_generation=3,
        from_date=FROM,
        to_date=TO,
        request_skip=0,
        next_skip=None if complete else 1,
        complete=complete,
        transcripts=(
            FirefliesTranscriptReferenceV1(
                transcript_id="meeting-synthetic-001",
                created_at_milliseconds=int(
                    datetime(2026, 11, 3, tzinfo=UTC).timestamp() * 1000
                ),
            ),
        ),
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )


def _principal() -> FirefliesPrincipalV1:
    return FirefliesPrincipalV1(
        user_id="user-synthetic",
        name="Synthetic Operator",
        email="operator@example.invalid",
        is_admin=True,
    )


def test_disabled_composition_does_not_construct_or_call_mcp_loader() -> None:
    enabled = _authority()
    authority = enabled.model_copy(
        update={
            "source": enabled.source.model_copy(update={"enabled": False}),
            "mcp": enabled.mcp.model_copy(update={"enabled": False}),
        }
    )
    calls: list[str] = []

    def factory() -> NoReturn:
        calls.append("constructed")
        raise AssertionError("disabled composition constructed an MCP loader")

    service = compose_fireflies_mcp_onboarding_preview_v1(
        authority=authority,
        ownership=_manifest(),
        loader_factory=factory,
    )

    assert service.enabled is False
    assert asyncio.run(service.preview(from_date=FROM, to_date=TO)) is None
    assert calls == []


def test_invalid_ownership_fails_before_constructing_mcp_loader() -> None:
    manifest = _manifest()
    bad = manifest.model_copy(
        update={
            "capabilities": tuple(
                row.model_copy(update={"shadow_owner": None})
                if row.capability.value == "resource_discovery"
                else row
                for row in manifest.capabilities
            )
        }
    )
    calls: list[str] = []

    def factory() -> NoReturn:
        calls.append("constructed")
        raise AssertionError("invalid ownership constructed an MCP loader")

    with pytest.raises(ValueError, match="ownership boundary"):
        compose_fireflies_mcp_onboarding_preview_v1(
            authority=_authority(),
            ownership=bad,
            loader_factory=factory,
        )
    assert calls == []


def test_enabled_preview_is_bounded_content_free_and_calls_inventory_once() -> None:
    calls: list[tuple[datetime, datetime]] = []

    async def loader(
        from_date: datetime, to_date: datetime
    ) -> tuple[FirefliesPrincipalV1, FirefliesTranscriptPageV1]:
        calls.append((from_date, to_date))
        return _principal(), _page()

    service = compose_fireflies_mcp_onboarding_preview_v1(
        authority=_authority(),
        ownership=_manifest(),
        loader_factory=lambda: loader,
    )
    preview = asyncio.run(service.preview(from_date=FROM, to_date=TO))

    assert preview is not None
    assert calls == [(FROM, TO)]
    assert preview.complete is True
    assert preview.references == _page().transcripts
    assert preview.evidence_eligible is False
    assert preview.canonical_candidate_count == 0
    assert "content" not in preview.model_dump(mode="json")

    with pytest.raises(TypeError, match="exact meeting dossier"):
        adapt_fireflies_meeting_v1(preview, _authority().source, revision_order=0)  # type: ignore[arg-type]


def test_partial_inventory_remains_explicitly_incomplete_and_non_promotable() -> None:
    async def loader(
        from_date: datetime, to_date: datetime
    ) -> tuple[FirefliesPrincipalV1, FirefliesTranscriptPageV1]:
        return _principal(), _page(complete=False)

    service = compose_fireflies_mcp_onboarding_preview_v1(
        authority=_authority(),
        ownership=_manifest(),
        loader_factory=lambda: loader,
    )
    preview = asyncio.run(service.preview(from_date=FROM, to_date=TO))

    assert preview is not None
    assert preview.complete is False
    assert preview.evidence_eligible is False
    assert preview.canonical_candidate_count == 0


def test_preview_rejects_wrong_principal_window_and_content_run_shape() -> None:
    async def wrong_principal(
        from_date: datetime, to_date: datetime
    ) -> tuple[FirefliesPrincipalV1, FirefliesTranscriptPageV1]:
        return _principal().model_copy(update={"user_id": "other-user"}), _page()

    service = compose_fireflies_mcp_onboarding_preview_v1(
        authority=_authority(), ownership=_manifest(), loader_factory=lambda: wrong_principal
    )
    with pytest.raises(ValueError, match="principal"):
        asyncio.run(service.preview(from_date=FROM, to_date=TO))

    async def wrong_window(
        from_date: datetime, to_date: datetime
    ) -> tuple[FirefliesPrincipalV1, FirefliesTranscriptPageV1]:
        return _principal(), _page().model_copy(update={"to_date": TO.replace(day=25)})

    service = compose_fireflies_mcp_onboarding_preview_v1(
        authority=_authority(), ownership=_manifest(), loader_factory=lambda: wrong_window
    )
    with pytest.raises(ValueError, match="window"):
        asyncio.run(service.preview(from_date=FROM, to_date=TO))

    async def content_shape(from_date: datetime, to_date: datetime) -> object:
        return object()

    service = compose_fireflies_mcp_onboarding_preview_v1(
        authority=_authority(),
        ownership=_manifest(),
        loader_factory=cast(Any, lambda: content_shape),
    )
    with pytest.raises(TypeError, match="principal and inventory page"):
        asyncio.run(service.preview(from_date=FROM, to_date=TO))
