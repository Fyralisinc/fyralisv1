"""One codec for bounded Goal original inputs and their native source-read consumer."""

import hashlib
from datetime import UTC
from typing import Annotated, Literal

from pydantic import Field, JsonValue

from fyralis.evidence import Evidence
from fyralis.execution import WorkConflict, WorkInput
from fyralis.execution.goal_pursuit import pursuit_digest
from fyralis.foundation import Contract
from fyralis.tools import ToolRef, canonical_json

Key = Annotated[str, Field(min_length=1, max_length=200)]


class OriginalReadRoute(Contract):
    pursuit_id: Key
    resource_id: Key
    source_tool: ToolRef


class OriginalReadManifest(Contract):
    next_run_id: Key
    original: dict[str, JsonValue]
    content_delivery: Literal["native_source_read"] = "native_source_read"
    content_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    content_characters: Annotated[int, Field(ge=1, le=64000)]
    read_route: OriginalReadRoute
    read_instruction: str = (
        "Read this complete original with the specified source tool and resource, using "
        "this Work input's key as source_input_key and its exact source locator. "
        "Confirm the pinned evidence ID, revision and content hash before using its "
        "instructions. This manifest is not evidence of a read."
    )


def original_source_input(
    next_run_id: str, original: Evidence, *, read_route: OriginalReadRoute | None = None
) -> WorkInput:
    content = canonical_json(
        {"next_run_id": next_run_id, "original": original.model_dump(mode="json")}
    )
    if len(content) > 64000:
        if read_route is None:
            raise WorkConflict(
                "Original exceeds the complete Work input limit; install an already "
                "authorized native company source route or narrow the intervention"
            )
        metadata = original.model_dump(mode="json", exclude={"candidate": {"content"}})
        # PostgreSQL may return the same instant with a different session offset. Native
        # source identity is stable across reopen; its manifest must be stable as well.
        metadata["recorded_at"] = original.recorded_at.astimezone(UTC).isoformat()
        for name in ("source_created_at", "source_updated_at"):
            value = getattr(original.candidate, name)
            if value is not None:
                metadata["candidate"][name] = value.astimezone(UTC).isoformat()
        manifest = OriginalReadManifest(
            next_run_id=next_run_id,
            original=metadata,
            content_sha256=hashlib.sha256(original.candidate.content.encode()).hexdigest(),
            content_characters=len(original.candidate.content),
            read_route=read_route,
        )
        content = canonical_json(manifest.model_dump(mode="json"))
        if len(content) > 64000:
            raise WorkConflict(
                "Original metadata exceeds the complete Work input limit; narrow the intervention"
            )
    return WorkInput(
        key="goal-original:" + pursuit_digest([next_run_id, str(original.evidence_id)]),
        kind="evidence",
        reference=str(original.evidence_id),
        version=str(original.candidate.revision_key),
        content_json=content,
        access=original.candidate.access,
    )
