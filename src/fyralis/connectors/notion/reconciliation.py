from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, field_validator, model_validator

from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .types import NotionDataSourceAuthorityV1, NotionInstallationAuthorityV1

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NotionId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
_DATETIME_ADAPTER = TypeAdapter(datetime)


class NotionAuthorityRestrictionV1(Contract):
    schema_version: Literal["notion-authority-restriction-v1"] = "notion-authority-restriction-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    prior_installation_generation: int = Field(ge=1)
    current_installation_generation: int = Field(ge=1)
    prior_authority_digest: Sha256Hex
    current_authority_digest: Sha256Hex
    observed_at: datetime
    revoked_page_ids: tuple[NotionId, ...]
    policy_changed_page_ids: tuple[NotionId, ...]
    restriction_digest: Sha256Hex

    @field_validator("revoked_page_ids", "policy_changed_page_ids")
    @classmethod
    def page_ids_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if tuple(sorted(values)) != values or len(values) != len(set(values)):
            raise ValueError("Notion authority restriction pages must be unique and sorted")
        return values

    @model_validator(mode="after")
    def restriction_is_coherent(self) -> NotionAuthorityRestrictionV1:
        if self.observed_at.tzinfo is None:
            raise ValueError("Notion authority restriction time must be timezone-aware")
        if self.current_installation_generation < self.prior_installation_generation:
            raise ValueError("Notion authority generation cannot move backwards")
        if set(self.revoked_page_ids) & set(self.policy_changed_page_ids):
            raise ValueError("Notion authority restriction page sets cannot overlap")
        if self.restriction_digest != _digest(
            self.model_dump(mode="json", exclude={"restriction_digest"})
        ):
            raise ValueError("Notion authority restriction digest does not match")
        return self


class NotionDataSourceAuthorityRestrictionV1(Contract):
    schema_version: Literal["notion-data-source-authority-restriction-v1"] = (
        "notion-data-source-authority-restriction-v1"
    )
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    prior_installation_generation: int = Field(ge=1)
    current_installation_generation: int = Field(ge=1)
    prior_authority_digest: Sha256Hex
    current_authority_digest: Sha256Hex
    observed_at: datetime
    revoked_data_source_ids: tuple[NotionId, ...]
    policy_changed_data_source_ids: tuple[NotionId, ...]
    restriction_digest: Sha256Hex

    @field_validator("revoked_data_source_ids", "policy_changed_data_source_ids")
    @classmethod
    def data_source_ids_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if tuple(sorted(values)) != values or len(values) != len(set(values)):
            raise ValueError("Notion authority restriction data sources must be unique and sorted")
        return values

    @model_validator(mode="after")
    def restriction_is_coherent(self) -> NotionDataSourceAuthorityRestrictionV1:
        if self.observed_at.tzinfo is None:
            raise ValueError("Notion authority restriction time must be timezone-aware")
        if self.current_installation_generation < self.prior_installation_generation:
            raise ValueError("Notion authority generation cannot move backwards")
        if set(self.revoked_data_source_ids) & set(self.policy_changed_data_source_ids):
            raise ValueError("Notion authority restriction data-source sets cannot overlap")
        if self.restriction_digest != _digest(
            self.model_dump(mode="json", exclude={"restriction_digest"})
        ):
            raise ValueError("Notion authority restriction digest does not match")
        return self


def restrictive_notion_authority_delta_v1(
    prior: NotionInstallationAuthorityV1,
    current: NotionInstallationAuthorityV1,
    *,
    observed_at: datetime,
) -> NotionAuthorityRestrictionV1:
    """Return only restrictions; broader current access never rewrites older stricter Evidence."""
    if (
        type(prior) is not NotionInstallationAuthorityV1
        or type(current) is not NotionInstallationAuthorityV1
    ):
        raise TypeError("Notion authority reconciliation requires exact authority contracts")
    before = NotionInstallationAuthorityV1.model_validate(
        prior.model_dump(mode="python"), strict=True
    )
    after = NotionInstallationAuthorityV1.model_validate(
        current.model_dump(mode="python"), strict=True
    )
    if (
        before.tenant_id != after.tenant_id
        or before.source_instance_id != after.source_instance_id
        or before.connector_installation_id != after.connector_installation_id
        or before.workspace_id != after.workspace_id
    ):
        raise ValueError("Notion authority restriction identities do not match")
    if after.installation_generation < before.installation_generation:
        raise ValueError("Notion authority generation cannot move backwards")
    prior_pages = {page.page_id: page for page in before.selected_pages}
    current_pages = {page.page_id: page for page in after.selected_pages}
    generation_changed = after.installation_generation != before.installation_generation
    if generation_changed or not after.enabled:
        revoked = set(prior_pages)
        policy_changed: set[str] = set()
    else:
        revoked = set(prior_pages) - set(current_pages)
        policy_changed = {
            page_id
            for page_id in set(prior_pages) & set(current_pages)
            if current_pages[page_id].access.required_compartments
            != prior_pages[page_id].access.required_compartments
            and not current_pages[page_id].access.required_compartments.issubset(
                prior_pages[page_id].access.required_compartments
            )
        }
    revoked_ids = tuple(sorted(revoked))
    policy_changed_ids = tuple(sorted(policy_changed))
    prior_digest = _digest(before.model_dump(mode="json"))
    current_digest = _digest(after.model_dump(mode="json"))
    canonical = {
        "schema_version": "notion-authority-restriction-v1",
        "tenant_id": str(before.tenant_id),
        "source_instance_id": str(before.source_instance_id),
        "connector_installation_id": before.connector_installation_id,
        "prior_installation_generation": before.installation_generation,
        "current_installation_generation": after.installation_generation,
        "prior_authority_digest": prior_digest,
        "current_authority_digest": current_digest,
        "observed_at": _DATETIME_ADAPTER.dump_python(observed_at, mode="json"),
        "revoked_page_ids": list(revoked_ids),
        "policy_changed_page_ids": list(policy_changed_ids),
    }
    return NotionAuthorityRestrictionV1(
        tenant_id=before.tenant_id,
        source_instance_id=before.source_instance_id,
        connector_installation_id=before.connector_installation_id,
        prior_installation_generation=before.installation_generation,
        current_installation_generation=after.installation_generation,
        prior_authority_digest=prior_digest,
        current_authority_digest=current_digest,
        observed_at=observed_at,
        revoked_page_ids=revoked_ids,
        policy_changed_page_ids=policy_changed_ids,
        restriction_digest=_digest(canonical),
    )


def restrictive_notion_data_source_authority_delta_v1(
    prior: NotionDataSourceAuthorityV1,
    current: NotionDataSourceAuthorityV1,
    *,
    observed_at: datetime,
) -> NotionDataSourceAuthorityRestrictionV1:
    """Return only restrictive data-source authority changes."""

    if (
        type(prior) is not NotionDataSourceAuthorityV1
        or type(current) is not NotionDataSourceAuthorityV1
    ):
        raise TypeError("Notion data-source reconciliation requires exact authority contracts")
    before = NotionDataSourceAuthorityV1.model_validate(
        prior.model_dump(mode="python"), strict=True
    )
    after = NotionDataSourceAuthorityV1.model_validate(
        current.model_dump(mode="python"), strict=True
    )
    if (
        before.tenant_id != after.tenant_id
        or before.source_instance_id != after.source_instance_id
        or before.connector_installation_id != after.connector_installation_id
        or before.workspace_id != after.workspace_id
    ):
        raise ValueError("Notion data-source authority restriction identities do not match")
    if after.installation_generation < before.installation_generation:
        raise ValueError("Notion authority generation cannot move backwards")
    prior_sources = {item.data_source_id: item for item in before.selected_data_sources}
    current_sources = {item.data_source_id: item for item in after.selected_data_sources}
    if after.installation_generation != before.installation_generation or not after.enabled:
        revoked = set(prior_sources)
        policy_changed: set[str] = set()
    else:
        revoked = set(prior_sources) - set(current_sources)
        policy_changed = {
            data_source_id
            for data_source_id in set(prior_sources) & set(current_sources)
            if current_sources[data_source_id].access.required_compartments
            != prior_sources[data_source_id].access.required_compartments
            and not current_sources[data_source_id].access.required_compartments.issubset(
                prior_sources[data_source_id].access.required_compartments
            )
        }
    revoked_ids = tuple(sorted(revoked))
    policy_changed_ids = tuple(sorted(policy_changed))
    prior_digest = _digest(before.model_dump(mode="json"))
    current_digest = _digest(after.model_dump(mode="json"))
    canonical = {
        "schema_version": "notion-data-source-authority-restriction-v1",
        "tenant_id": str(before.tenant_id),
        "source_instance_id": str(before.source_instance_id),
        "connector_installation_id": before.connector_installation_id,
        "prior_installation_generation": before.installation_generation,
        "current_installation_generation": after.installation_generation,
        "prior_authority_digest": prior_digest,
        "current_authority_digest": current_digest,
        "observed_at": _DATETIME_ADAPTER.dump_python(observed_at, mode="json"),
        "revoked_data_source_ids": list(revoked_ids),
        "policy_changed_data_source_ids": list(policy_changed_ids),
    }
    return NotionDataSourceAuthorityRestrictionV1(
        tenant_id=before.tenant_id,
        source_instance_id=before.source_instance_id,
        connector_installation_id=before.connector_installation_id,
        prior_installation_generation=before.installation_generation,
        current_installation_generation=after.installation_generation,
        prior_authority_digest=prior_digest,
        current_authority_digest=current_digest,
        observed_at=observed_at,
        revoked_data_source_ids=revoked_ids,
        policy_changed_data_source_ids=policy_changed_ids,
        restriction_digest=_digest(canonical),
    )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
