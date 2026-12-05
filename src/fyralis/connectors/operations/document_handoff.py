"""Read-only verification of source-preserving, human-owned local document handoffs."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Literal, Protocol, cast

from pydantic import Field, model_validator

from fyralis.connectors.operations.local_formats import DOCX, PDF, extract_document
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import (
    ArtifactRef,
    ArtifactStore,
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolResource,
)

DocumentFormat = Literal["markdown", "docx", "pdf"]
MEDIA = {"markdown": "text/markdown", "docx": DOCX, "pdf": PDF}


class DocumentHandoffInput(Contract):
    work_id: str = Field(
        min_length=1,
        max_length=200,
        description=(
            "At execution use request.command_id from the current Work frame. This identity is "
            "created by native trial approval, so a workflow proposal must not invent it "
            "or require "
            "a pre-existing Work ID. The verifier reads the confirmed owner from the authenticated "
            "workflow instruction (Owner: Name.), approved owner value, or current requester "
            "reply. "
            "This does not require a separate custody-writing tool."
        ),
    )
    source: ArtifactRef
    outputs: tuple[ArtifactRef, ...] = Field(
        min_length=1,
        max_length=3,
        description=(
            "Exact current saved outputs, one per required format. Each must preserve the entire "
            "extracted original text, include 'Confirmed owner: Name.' using that native confirmed "
            "owner, and retain exactly the original source as its artifact lineage. Candidate "
            "arguments cannot establish the owner or grade their own correctness."
        ),
    )
    required_formats: tuple[DocumentFormat, ...] = Field(
        default=("markdown", "docx", "pdf"), min_length=1, max_length=3
    )

    @model_validator(mode="after")
    def unique(self) -> DocumentHandoffInput:
        if len(set(self.required_formats)) != len(self.required_formats):
            raise ValueError("Required handoff formats must be unique")
        if len(set(self.outputs)) != len(self.outputs):
            raise ValueError("Saved handoff outputs must be unique")
        return self


class DocumentHandoffVerification(Contract):
    valid: bool
    owner: str | None
    checks: dict[str, bool]
    source_characters: int = Field(ge=0)
    source_sections: int = Field(ge=0)
    processing_complete: bool = True
    findings: tuple[str, ...]


class NativeWorkInput(Protocol):
    @property
    def key(self) -> str: ...

    @property
    def content_json(self) -> str: ...


class NativeWorkCustody(Protocol):
    @property
    def inputs(self) -> tuple[NativeWorkInput, ...]: ...

    @property
    def messages(self) -> tuple[str, ...]: ...


def _explicit_owner(passage: str) -> str | None:
    matches: list[str] = re.findall(
        r"(?:^|[.;\n])\s*Owner:\s*([^.;\n]{1,200})(?=[.;\n]|$)", passage
    )
    for value in reversed(matches):
        owner = value.strip()
        if owner.casefold() not in {"unknown", "unspecified", "tbd", "none"}:
            return owner
    return None


def _owner(principal: PrincipalContext, frame: NativeWorkCustody) -> str | None:
    owner = None
    approved_owner: str | None = None
    has_approved_owner = False
    for item in frame.inputs:
        if not item.key.startswith("workflow-authoring:"):
            continue
        try:
            source = json.loads(item.content_json)
        except (TypeError, ValueError):
            continue
        if (
            not isinstance(source, dict)
            or source.get("authenticated_principal_id") != str(principal.principal_id)
            or not source.get("actor_object_id")
        ):
            continue
        if source.get("kind") == "workflow_trial_approval":
            values = source.get("approved_values")
            candidate = values.get("owner") if isinstance(values, dict) else None
            if isinstance(candidate, str) and candidate.strip() and len(candidate) <= 200:
                approved_owner = _explicit_owner("Owner: " + candidate.strip() + ".")
                has_approved_owner = True
        elif source.get("kind") == "workflow_instruction":
            passage = source.get("message")
            if isinstance(passage, str) and "Owner:" in passage:
                owner = _explicit_owner(passage)
    if has_approved_owner:
        owner = approved_owner
    for message in frame.messages:
        if message.startswith(("Requester reply:", "Requester steer:")):
            passage = message.split(":", 1)[1].strip()
            if "Owner:" in passage:
                owner = _explicit_owner(passage)
    return owner


def document_handoff_bindings(
    connection_id: str,
    store: ArtifactStore,
    *,
    read_work: Callable[[PrincipalContext, str], NativeWorkCustody],
) -> tuple[ToolBinding, ...]:
    """Native reads supply owner authority; candidate arguments cannot grade their own owner."""

    def refs(value: DocumentHandoffInput) -> tuple[ArtifactRef, ...]:
        return (value.source, *value.outputs)

    def resources(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        value = cast(DocumentHandoffInput, value)
        return tuple(
            ToolResource(
                connection_id=connection_id,
                resource_id=ref.resource_id,
                role="input",
                revision=ref.sha256,
                label=store.manifest(ctx.principal, ref).access,
            )
            for ref in refs(value)
        )

    def invoke(ctx: ToolContext, value: Contract) -> DocumentHandoffVerification:
        value = cast(DocumentHandoffInput, value)
        frame = read_work(ctx.principal, value.work_id)
        owner = _owner(ctx.principal, frame)
        extracted = [
            extract_document(store.read(ctx.principal, ref), ref.media_type) for ref in refs(value)
        ]
        normalized = [
            " ".join("\n".join(section["text"] for section in sections).split())
            for sections in extracted
        ]
        original = normalized[0]
        expected_media = {MEDIA[name] for name in value.required_formats}
        checks = {
            "complete_original_content": bool(original)
            and all(original in text for text in normalized[1:]),
            "required_formats": len(value.outputs) == len(expected_media)
            and {ref.media_type for ref in value.outputs} == expected_media,
            "confirmed_owner": owner is not None
            and all("Confirmed owner: " + owner + "." in text for text in normalized[1:]),
            "source_lineage": all(
                store.manifest(ctx.principal, ref).sources == (value.source,)
                for ref in value.outputs
            ),
            "current_sources": all(store.is_current(ctx.principal, ref) for ref in refs(value)),
        }
        return DocumentHandoffVerification(
            valid=all(checks.values()),
            owner=owner,
            checks=checks,
            source_characters=len(original),
            source_sections=len(extracted[0]),
            findings=tuple(
                "Correct " + key.replace("_", " ") + " against the native source and review."
                for key, passed in checks.items()
                if not passed
            ),
        )

    def authorize(ctx: ToolContext, value: Contract, out: Contract) -> bool:
        value = cast(DocumentHandoffInput, value)
        read_work(ctx.principal, value.work_id)
        for ref in refs(value):
            store.read(ctx.principal, ref)
        return True

    def current(ctx: ToolContext, value: Contract, out: Contract) -> bool:
        value, out = cast(DocumentHandoffInput, value), cast(DocumentHandoffVerification, out)
        frame = read_work(ctx.principal, value.work_id)
        return out.owner == _owner(ctx.principal, frame) and all(
            store.is_current(ctx.principal, ref) for ref in refs(value)
        )

    return (
        ToolBinding(
            ToolRef(tool_id="document.verify_handoff", version=1),
            "Verify full original text, requested saved formats, source lineage/currentness "
            "and the owner confirmed in native human custody. /valid=true requires every check.",
            "read",
            connection_id,
            DocumentHandoffInput,
            DocumentHandoffVerification,
            resources,
            invoke,
            authorize_output=authorize,
            output_is_current=current,
            authoritative_output_currentness=True,
        ),
    )
