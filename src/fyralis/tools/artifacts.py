"""Immutable local artifact references; paths and access labels are server-owned."""

from typing import Annotated, Protocol

from pydantic import Field, model_validator

from fyralis.foundation import AccessLabel, Contract, PrincipalContext

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Name = Annotated[str, Field(min_length=1, max_length=200)]


class ArtifactRef(Contract):
    resource_id: Name
    artifact_id: Name
    logical_revision: Annotated[int, Field(ge=1)]
    sha256: Digest
    media_type: Annotated[str, Field(min_length=1, max_length=150)]
    byte_count: Annotated[int, Field(ge=0, le=16 * 1024 * 1024)]
    evidence_id: str | None = None
    payload_digest: Digest | None = None

    @model_validator(mode="after")
    def native_reference(self) -> "ArtifactRef":
        if bool(self.evidence_id) != bool(self.payload_digest):
            raise ValueError("A captured artifact pins both native Evidence and payload digest")
        return self


class ArtifactManifest(Contract):
    ref: ArtifactRef
    access: AccessLabel
    sources: tuple[ArtifactRef, ...] = Field(default=(), max_length=64)
    imported_path: str | None = None
    previous_revision: int | None = None
    command_digest: Digest
    intent_digest: Digest


class ArtifactPreview(Contract):
    ref: ArtifactRef
    text: str
    offset: int
    next_offset: int | None
    processing_complete: bool = True
    preview_complete: bool


class ArtifactOutput(Contract):
    artifacts: tuple[ArtifactRef, ...]
    processing_complete: bool = True
    summary_json: str = "{}"


class ArtifactIndex(Contract):
    resource_id: str
    artifacts: tuple[ArtifactRef, ...]
    next_offset: int | None
    complete: bool


class ArtifactStore(Protocol):
    def reference(
        self,
        principal: PrincipalContext,
        resource_id: str,
        artifact_id: str,
        revision: int | None = None,
    ) -> ArtifactRef: ...
    def index(
        self,
        principal: PrincipalContext,
        resource_id: str,
        offset: int = 0,
        limit: int = 100,
        *,
        query: str = "",
        later_created_artifacts: tuple[ArtifactRef, ...] = (),
    ) -> ArtifactIndex: ...
    def label(self, principal: PrincipalContext, resource_id: str) -> AccessLabel: ...
    def put(
        self,
        principal: PrincipalContext,
        command_id: str,
        resource_id: str,
        artifact_id: str,
        raw: bytes,
        media_type: str,
        *,
        expected_revision: int | None = None,
        sources: tuple[ArtifactRef, ...] = (),
        imported_path: str | None = None,
        evidence_id: str | None = None,
        payload_digest: str | None = None,
    ) -> ArtifactRef: ...
    def read(self, principal: PrincipalContext, ref: ArtifactRef) -> bytes: ...
    def manifest(self, principal: PrincipalContext, ref: ArtifactRef) -> ArtifactManifest: ...
    def head(
        self, principal: PrincipalContext, resource_id: str, artifact_id: str
    ) -> ArtifactRef | None: ...
    def is_current(self, principal: PrincipalContext, ref: ArtifactRef) -> bool: ...
    def preview(
        self, principal: PrincipalContext, ref: ArtifactRef, offset: int = 0, limit: int = 8000
    ) -> ArtifactPreview: ...
    def receipt(
        self, principal: PrincipalContext, resource_id: str, command_id: str
    ) -> ArtifactRef | None: ...
