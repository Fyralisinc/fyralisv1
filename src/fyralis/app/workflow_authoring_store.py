"""One append-only operational journal for workflow review and recovery.

No model, tool, or publication runs under this journal's short native lock.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from fyralis.execution import (
    CapabilityBindingRef,
    PreparationCommand,
    PreparationFeedback,
    WorkflowCompilerFeedback,
    WorkflowDraft,
)
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, canonical_json


class AuthoringConflict(ValueError):
    pass


class AuthoringNotFound(LookupError):
    pass


class AuthoringFrame(Contract):
    format_version: Literal[1] = 1
    authoring_id: str
    revision: int = Field(ge=1)
    phase: Literal[
        "drafting",
        "needs_input",
        "review",
        "trial",
        "verification",
        "save_review",
        "promotion",
        "reusable",
        "blocked",
        "cancelled",
    ]
    command: PreparationCommand
    policy_digest: str
    actor_object_id: str
    provider_object_id: str
    instruction_evidence_id: str
    source_ids: tuple[str, ...] = ()
    artifacts: tuple[ArtifactRef, ...] = ()
    draft: WorkflowDraft | None = None
    draft_evidence_id: str | None = None
    review_digest: str | None = None
    question: str | None = None
    message: str = ""
    feedback: tuple[WorkflowCompilerFeedback, ...] = ()
    employee_message: str | None = None
    correction_scope: Literal["case", "method"] | None = None
    calls_reserved: int = Field(default=0, ge=0, le=100)
    repairs_reserved: int = Field(default=0, ge=0, le=6)
    stage_command_id: str | None = None
    stage_request_json: str | None = None
    stage_result_json: str | None = None
    pending_control_json: str | None = None
    applicability_checked: bool = False
    selection_only: bool = False
    approval_reference: str | None = None
    approval_revision: int | None = None
    trial_work_id: str | None = None
    teaching_evidence_id: str | None = None
    consent_evidence_id: str | None = None
    qualification_json: str | None = None
    published_capability_id: str | None = None
    published_capability_version: int | None = None
    method: CapabilityBindingRef | None = None
    preparation_feedback: PreparationFeedback | None = None
    binding_attempted: bool = Field(default=False, exclude_if=lambda value: not value)
    binding_pending: bool = Field(default=False, exclude_if=lambda value: not value)
    activation_source: str | None = None
    reuse_scope: str | None = None
    updated_at: datetime

    @model_validator(mode="after")
    def custody(self) -> AuthoringFrame:
        if self.phase == "reusable" and self.method is None:
            raise ValueError("An activation must pin an exact canonical method and binding")
        if self.phase == "review" and (
            self.draft is None or self.draft_evidence_id is None or self.review_digest is None
        ):
            raise ValueError("Review requires exact native proposal and terms custody")
        if (self.approval_reference is None) != (self.approval_revision is None):
            raise ValueError("Trial approval pins both the native reference and journal revision")
        return self


def intent_digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


class PostgresWorkflowAuthoringStore:
    def __init__(self, connect: Callable[[], Connection[Any]]):
        self.connect = connect

    @staticmethod
    def _decode(row: Any) -> AuthoringFrame:
        if row is None:
            raise AuthoringNotFound("The saved workflow is unavailable")
        frame = AuthoringFrame.model_validate_json(json.dumps(row[0]))
        return frame

    def read(
        self, principal: PrincipalContext, authoring_id: str, *, revision: int | None = None
    ) -> AuthoringFrame:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT event_json FROM tool_execution.workflow_authoring_events "
                "WHERE tenant_id=%s AND principal_id=%s AND authoring_id=%s "
                + ("AND revision=%s " if revision is not None else "")
                + "ORDER BY revision DESC LIMIT 1",
                (str(principal.tenant_id), str(principal.principal_id), authoring_id)
                + ((revision,) if revision is not None else ()),
            ).fetchone()
        return self._decode(row)

    def command(
        self, principal: PrincipalContext, authoring_id: str, command_id: str, digest: str
    ) -> AuthoringFrame | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT event_json,intent_digest FROM tool_execution.workflow_authoring_events "
                "WHERE tenant_id=%s AND principal_id=%s AND authoring_id=%s AND command_id=%s",
                (str(principal.tenant_id), str(principal.principal_id), authoring_id, command_id),
            ).fetchone()
        if row is None:
            return None
        if row[1] != digest:
            raise AuthoringConflict("That command already has a different saved instruction")
        return self._decode(row)

    def append(
        self,
        principal: PrincipalContext,
        frame: AuthoringFrame,
        *,
        expected_revision: int,
        command_id: str,
        digest: str,
    ) -> AuthoringFrame:
        if frame.revision != expected_revision + 1:
            raise ValueError("The next authoring event must have the next revision")
        encoded = frame.model_dump(mode="json")
        if len(canonical_json(encoded).encode()) > 2_000_000:
            raise ValueError("Narrow the saved teaching context")
        with self.connect() as conn, conn.transaction():
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (
                    f"workflow-authoring:{principal.tenant_id}:{principal.principal_id}:{frame.authoring_id}",
                ),
            )
            prior = conn.execute(
                "SELECT event_json,intent_digest FROM tool_execution.workflow_authoring_events "
                "WHERE tenant_id=%s AND principal_id=%s AND authoring_id=%s AND command_id=%s",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    frame.authoring_id,
                    command_id,
                ),
            ).fetchone()
            if prior is not None:
                if prior[1] != digest:
                    raise AuthoringConflict("A saved command cannot change its intent")
                return self._decode(prior)
            head = conn.execute(
                "SELECT revision FROM tool_execution.workflow_authoring_events "
                "WHERE tenant_id=%s AND principal_id=%s AND authoring_id=%s ORDER "
                "BY revision DESC LIMIT 1",
                (str(principal.tenant_id), str(principal.principal_id), frame.authoring_id),
            ).fetchone()
            if (head[0] if head else 0) != expected_revision:
                raise AuthoringConflict(
                    "This workflow changed. Review the current plan before continuing."
                )
            method = frame.method if frame.phase == "reusable" else None
            conn.execute(
                "INSERT INTO tool_execution.workflow_authoring_events "
                "(tenant_id,principal_id,authoring_id,revision,command_id,intent_"
                "digest,phase,event_json,created_at,capability_id,capability_vers"
                "ion,binding_version) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    frame.authoring_id,
                    frame.revision,
                    command_id,
                    digest,
                    frame.phase,
                    Jsonb(encoded),
                    frame.updated_at,
                    method.capability_id if method else None,
                    method.capability_version if method else None,
                    method.binding_version if method else None,
                ),
            )
        return frame

    def command_digest(
        self, principal: PrincipalContext, authoring_id: str, command_id: str
    ) -> str:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT intent_digest FROM "
                "tool_execution.workflow_authoring_events WHERE tenant_id=%s AND "
                "principal_id=%s AND authoring_id=%s AND command_id=%s",
                (str(principal.tenant_id), str(principal.principal_id), authoring_id, command_id),
            ).fetchone()
        if row is None:
            raise AuthoringNotFound("The reserved stage is unavailable")
        return str(row[0])

    def capability_activations(
        self, principal: PrincipalContext, capability_id: str, version: int
    ) -> tuple[tuple[str, AuthoringFrame], ...]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT principal_id,event_json FROM "
                "tool_execution.workflow_authoring_events WHERE tenant_id=%s AND "
                "capability_id=%s AND capability_version=%s AND phase='reusable' "
                "ORDER BY created_at DESC LIMIT 64",
                (str(principal.tenant_id), capability_id, version),
            ).fetchall()
        return tuple((row[0], self._decode((row[1],))) for row in rows)

    def activations(
        self, principal: PrincipalContext, method: CapabilityBindingRef
    ) -> tuple[tuple[str, AuthoringFrame], ...]:
        """Trusted server lookup; callers still reauthorize every source for this recipient."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT principal_id,event_json FROM tool_execution.workflow_authoring_events "
                "WHERE tenant_id=%s AND capability_id=%s AND "
                "capability_version=%s AND binding_version=%s "
                "AND phase='reusable' ORDER BY created_at DESC LIMIT 64",
                (
                    str(principal.tenant_id),
                    method.capability_id,
                    method.capability_version,
                    method.binding_version,
                ),
            ).fetchall()
        return tuple((row[0], self._decode((row[1],))) for row in rows)
