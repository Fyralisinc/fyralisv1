from __future__ import annotations

import json
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
SourceType = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]


class AcquisitionCapabilityV1(StrEnum):
    CONNECTION = "connection"
    RESOURCE_DISCOVERY = "resource_discovery"
    HISTORICAL_BACKFILL = "historical_backfill"
    INCREMENTAL_SCAN = "incremental_scan"
    LIVE_WAKEUP = "live_wakeup"
    ITEM_HYDRATION = "item_hydration"
    ATTACHMENTS = "attachments"
    RECONCILIATION = "reconciliation"
    DELETION_REVOCATION = "deletion_revocation"
    FRESH_RETRIEVAL = "fresh_retrieval"
    CANONICAL_WRITER = "canonical_writer"


class AcquisitionOwnerV1(StrEnum):
    NATIVE = "native"
    MCP = "mcp"
    SHARED_PIPELINE = "shared_pipeline"
    UNSUPPORTED = "unsupported"


class QualificationLevelV1(StrEnum):
    PROVIDER_FREE = "provider_free"
    LIVE = "live"


class NativePathStatusV1(StrEnum):
    PRESERVED = "preserved"
    RETIRED = "retired"
    NOT_APPLICABLE = "not_applicable"


class CapabilityProfileBindingV1(Contract):
    service: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
    profile_digest: Sha256Hex


class CapabilityQualificationV1(Contract):
    """Immutable proof binding one owner to one source capability."""

    schema_version: Literal["capability-qualification-v1"] = "capability-qualification-v1"
    qualification_id: NonBlank
    source: SourceType
    capability: AcquisitionCapabilityV1
    owner: Literal[AcquisitionOwnerV1.MCP] = AcquisitionOwnerV1.MCP
    level: QualificationLevelV1
    profiles: Annotated[tuple[CapabilityProfileBindingV1, ...], Field(min_length=1)]
    parity_proven: bool = False
    proof_reference: NonBlank
    proof_digest: Sha256Hex

    @field_validator("profiles")
    @classmethod
    def profiles_are_unique_and_sorted(
        cls, values: tuple[CapabilityProfileBindingV1, ...]
    ) -> tuple[CapabilityProfileBindingV1, ...]:
        services = [value.service for value in values]
        if len(services) != len(set(services)):
            raise ValueError("qualification profile services must be unique")
        return tuple(sorted(values, key=lambda value: value.service))

    @model_validator(mode="after")
    def provider_free_proof_cannot_claim_parity(self) -> CapabilityQualificationV1:
        if self.level is QualificationLevelV1.PROVIDER_FREE and self.parity_proven:
            raise ValueError("provider-free qualification cannot claim live parity")
        return self


class CapabilityOwnershipV1(Contract):
    """One capability's sole active owner plus an optional non-writing shadow."""

    capability: AcquisitionCapabilityV1
    active_owner: AcquisitionOwnerV1
    shadow_owner: AcquisitionOwnerV1 | None = None
    qualifications: tuple[CapabilityQualificationV1, ...] = ()
    selected_mcp_qualification_id: NonBlank | None = None
    native_path_status: NativePathStatusV1
    native_retirement_approval: NonBlank | None = None

    @field_validator("qualifications")
    @classmethod
    def qualifications_are_unique(
        cls, values: tuple[CapabilityQualificationV1, ...]
    ) -> tuple[CapabilityQualificationV1, ...]:
        identities = [value.qualification_id for value in values]
        if len(identities) != len(set(identities)):
            raise ValueError("capability qualifications must be unique")
        return tuple(sorted(values, key=lambda value: value.qualification_id))

    @model_validator(mode="after")
    def ownership_is_safe(self) -> CapabilityOwnershipV1:
        if any(value.capability is not self.capability for value in self.qualifications):
            raise ValueError("qualification identity differs from capability ownership")

        if self.capability is AcquisitionCapabilityV1.CANONICAL_WRITER:
            if (
                self.active_owner is not AcquisitionOwnerV1.SHARED_PIPELINE
                or self.shadow_owner is not None
                or self.qualifications
                or self.selected_mcp_qualification_id is not None
                or self.native_path_status is not NativePathStatusV1.NOT_APPLICABLE
                or self.native_retirement_approval is not None
            ):
                raise ValueError("canonical writer must have one shared-pipeline owner")
            return self

        if self.shadow_owner is self.active_owner:
            raise ValueError("active and shadow acquisition owners must differ")
        if self.shadow_owner is not None and (
            self.active_owner is not AcquisitionOwnerV1.NATIVE
            or self.shadow_owner is not AcquisitionOwnerV1.MCP
        ):
            raise ValueError("only MCP may shadow an active native acquisition owner")

        if self.active_owner is AcquisitionOwnerV1.SHARED_PIPELINE:
            raise ValueError("shared pipeline may own only the canonical writer")
        if self.active_owner is AcquisitionOwnerV1.UNSUPPORTED:
            if (
                self.shadow_owner is not None
                or self.qualifications
                or self.selected_mcp_qualification_id is not None
                or self.native_path_status is not NativePathStatusV1.NOT_APPLICABLE
                or self.native_retirement_approval is not None
            ):
                raise ValueError("unsupported capability cannot have an acquisition path")
            return self
        mcp_qualified = tuple(
            value for value in self.qualifications if value.owner is AcquisitionOwnerV1.MCP
        )
        selected_mcp = next(
            (
                value
                for value in mcp_qualified
                if value.qualification_id == self.selected_mcp_qualification_id
            ),
            None,
        )
        mcp_selected = (
            self.active_owner is AcquisitionOwnerV1.MCP
            or self.shadow_owner is AcquisitionOwnerV1.MCP
        )
        if mcp_selected and selected_mcp is None:
            raise ValueError("MCP ownership requires one selected qualification")
        if not mcp_selected and self.selected_mcp_qualification_id is not None:
            raise ValueError("selected MCP qualification requires MCP ownership")
        if self.active_owner is AcquisitionOwnerV1.MCP and (
            selected_mcp is None or selected_mcp.level is not QualificationLevelV1.LIVE
        ):
            raise ValueError("active MCP owner requires live qualification")

        if self.active_owner is AcquisitionOwnerV1.NATIVE:
            if self.native_path_status is not NativePathStatusV1.PRESERVED:
                raise ValueError("active native owner must remain preserved")
            if self.native_retirement_approval is not None:
                raise ValueError("active native owner cannot have retirement approval")

        if (
            self.native_path_status is NativePathStatusV1.NOT_APPLICABLE
            and self.active_owner is not AcquisitionOwnerV1.MCP
        ):
            raise ValueError("native path may be not-applicable only for an MCP-only capability")

        if self.native_path_status is NativePathStatusV1.RETIRED:
            if self.native_retirement_approval is None:
                raise ValueError("native retirement requires named retirement approval")
            if (
                self.active_owner is not AcquisitionOwnerV1.MCP
                or selected_mcp is None
                or selected_mcp.level is not QualificationLevelV1.LIVE
                or not selected_mcp.parity_proven
            ):
                raise ValueError("native retirement requires an active live-parity MCP owner")
        elif self.native_retirement_approval is not None:
            raise ValueError("retirement approval is valid only for a retired native path")
        return self


class SourceCapabilityOwnershipV1(Contract):
    """Complete fail-closed acquisition ownership manifest for one source type."""

    schema_version: Literal["source-capability-ownership-v1"] = "source-capability-ownership-v1"
    source: SourceType
    capabilities: Annotated[tuple[CapabilityOwnershipV1, ...], Field(min_length=1)]

    @field_validator("capabilities")
    @classmethod
    def capability_matrix_is_complete(
        cls, values: tuple[CapabilityOwnershipV1, ...]
    ) -> tuple[CapabilityOwnershipV1, ...]:
        actual = [value.capability for value in values]
        if len(actual) != len(set(actual)) or set(actual) != set(AcquisitionCapabilityV1):
            raise ValueError("manifest requires exactly one ownership row for every capability")
        order = {capability: index for index, capability in enumerate(AcquisitionCapabilityV1)}
        return tuple(sorted(values, key=lambda value: order[value.capability]))

    @model_validator(mode="after")
    def qualification_sources_match_manifest(self) -> SourceCapabilityOwnershipV1:
        if any(
            qualification.source != self.source
            for capability in self.capabilities
            for qualification in capability.qualifications
        ):
            raise ValueError("qualification source differs from ownership manifest")
        return self

    def resolve(self, capability: AcquisitionCapabilityV1) -> CapabilityOwnershipV1:
        return next(value for value in self.capabilities if value.capability is capability)

    def serialize(self) -> bytes:
        return json.dumps(
            self.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
