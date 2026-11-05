from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal, Protocol

from pydantic import AwareDatetime, Field, field_validator, model_validator

from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    QualificationLevelV1,
    SourceCapabilityOwnershipV1,
)
from fyralis.connectors.fireflies.mcp_types import FirefliesMcpInstallationAuthorityV1
from fyralis.connectors.fireflies.types import (
    FirefliesPrincipalV1,
    FirefliesTranscriptPageV1,
    FirefliesTranscriptReferenceV1,
)
from fyralis.foundation import Contract

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]


class FirefliesMcpOnboardingPreviewV1(Contract):
    """Content-free onboarding result that is structurally ineligible for Evidence."""

    schema_version: Literal["fireflies-mcp-onboarding-preview-v1"] = (
        "fireflies-mcp-onboarding-preview-v1"
    )
    installation_generation: Annotated[int, Field(ge=1)]
    principal_user_id: NonBlank
    from_date: AwareDatetime
    to_date: AwareDatetime
    references: tuple[FirefliesTranscriptReferenceV1, ...]
    complete: bool
    evidence_eligible: Literal[False] = False
    canonical_candidate_count: Literal[0] = 0

    @field_validator("references")
    @classmethod
    def references_are_unique_and_sorted(
        cls, values: tuple[FirefliesTranscriptReferenceV1, ...]
    ) -> tuple[FirefliesTranscriptReferenceV1, ...]:
        identities = [value.transcript_id for value in values]
        if len(identities) != len(set(identities)):
            raise ValueError("Fireflies MCP onboarding preview contains duplicate identities")
        return tuple(sorted(values, key=lambda value: value.transcript_id))

    @model_validator(mode="after")
    def inventory_is_bounded(self) -> FirefliesMcpOnboardingPreviewV1:
        if self.from_date >= self.to_date:
            raise ValueError("Fireflies MCP onboarding preview requires an ordered window")
        for reference in self.references:
            observed = datetime.fromtimestamp(
                reference.created_at_milliseconds / 1000,
                tz=self.from_date.tzinfo,
            )
            if not self.from_date <= observed < self.to_date:
                raise ValueError("Fireflies MCP onboarding identity is outside the preview window")
        return self


class FirefliesMcpInventoryLoader(Protocol):
    def __call__(
        self, from_date: datetime, to_date: datetime
    ) -> Awaitable[tuple[FirefliesPrincipalV1, FirefliesTranscriptPageV1]]: ...


FirefliesMcpInventoryLoaderFactory = Callable[[], FirefliesMcpInventoryLoader]


@dataclass(frozen=True)
class FirefliesMcpOnboardingPreviewServiceV1:
    enabled: bool
    _authority: FirefliesMcpInstallationAuthorityV1
    _loader: FirefliesMcpInventoryLoader | None = None

    async def preview(
        self, *, from_date: datetime, to_date: datetime
    ) -> FirefliesMcpOnboardingPreviewV1 | None:
        if not self.enabled:
            return None
        if self._loader is None:
            raise RuntimeError("enabled Fireflies MCP onboarding preview has no loader")
        loaded = await self._loader(from_date, to_date)
        if (
            type(loaded) is not tuple
            or len(loaded) != 2
            or type(loaded[0]) is not FirefliesPrincipalV1
            or type(loaded[1]) is not FirefliesTranscriptPageV1
        ):
            raise TypeError("Fireflies MCP preview loader must return principal and inventory page")
        principal, page = loaded
        source = self._authority.source
        if principal.user_id != source.expected_user_id:
            raise ValueError("Fireflies MCP onboarding principal differs from authority")
        if (
            page.installation_generation != source.installation_generation
            or page.from_date != from_date
            or page.to_date != to_date
        ):
            raise ValueError("Fireflies MCP onboarding inventory differs from requested window")
        return FirefliesMcpOnboardingPreviewV1(
            installation_generation=page.installation_generation,
            principal_user_id=principal.user_id,
            from_date=from_date,
            to_date=to_date,
            references=page.transcripts,
            complete=page.complete,
        )


def compose_fireflies_mcp_onboarding_preview_v1(
    *,
    authority: FirefliesMcpInstallationAuthorityV1,
    ownership: SourceCapabilityOwnershipV1,
    loader_factory: FirefliesMcpInventoryLoaderFactory,
) -> FirefliesMcpOnboardingPreviewServiceV1:
    """Compose only the qualified preview lane; no canonical writer is accepted here."""

    if ownership.source != "fireflies":
        raise ValueError("Fireflies MCP onboarding requires the Fireflies ownership manifest")
    connection = ownership.resolve(AcquisitionCapabilityV1.CONNECTION)
    discovery = ownership.resolve(AcquisitionCapabilityV1.RESOURCE_DISCOVERY)
    if (
        connection.active_owner is not AcquisitionOwnerV1.MCP
        or discovery.active_owner is not AcquisitionOwnerV1.NATIVE
        or discovery.shadow_owner is not AcquisitionOwnerV1.MCP
    ):
        raise ValueError("Fireflies MCP onboarding ownership boundary is not satisfied")
    for row in (connection, discovery):
        selected = next(
            (
                value
                for value in row.qualifications
                if value.qualification_id == row.selected_mcp_qualification_id
            ),
            None,
        )
        if (
            selected is None
            or selected.level is not QualificationLevelV1.LIVE
            or selected.profiles[0].profile_digest
            != authority.mcp.expected_tool_profile_digest
        ):
            raise ValueError("Fireflies MCP onboarding requires the selected live tool profile")
    if not authority.source.enabled:
        return FirefliesMcpOnboardingPreviewServiceV1(enabled=False, _authority=authority)
    return FirefliesMcpOnboardingPreviewServiceV1(
        enabled=True,
        _authority=authority,
        _loader=loader_factory(),
    )


__all__ = [
    "FirefliesMcpInventoryLoader",
    "FirefliesMcpInventoryLoaderFactory",
    "FirefliesMcpOnboardingPreviewServiceV1",
    "FirefliesMcpOnboardingPreviewV1",
    "compose_fireflies_mcp_onboarding_preview_v1",
]
