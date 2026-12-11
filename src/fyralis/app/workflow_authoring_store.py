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

from fyralis.app.workflow_qualification import InvoiceRowDifference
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
    qualification_source_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    qualification_trial_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    qualification_issue_error: str | None = Field(default=None, exclude_if=lambda v: v is None)
    qualification_case: bool = Field(default=False, exclude_if=lambda v: not v)
    qualification_expectation_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    qualification_expectation_json: str | None = Field(default=None, exclude_if=lambda v: v is None)
    qualification_invoice_labels_json: str | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    qualification_differences: tuple[InvoiceRowDifference, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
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
        if (self.qualification_expectation_id is None) != (
            self.qualification_expectation_json is None
        ):
            raise ValueError("Invoice qualification requires its signed immutable expectation")
        return self


def intent_digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


_ORIGIN_FIELDS = (
    "command",
    "policy_digest",
    "actor_object_id",
    "provider_object_id",
    "instruction_evidence_id",
)
_ORIGIN_PROJECTION = (
    "CASE WHEN o.revision IS NOT NULL THEN jsonb_build_object("
    + ",".join(f"'{key}',o.event_json->'{key}'" for key in _ORIGIN_FIELDS)
    + ") END"
)
_EVENTS_WITH_ORIGIN = """
    FROM tool_execution.workflow_authoring_events e
    LEFT JOIN tool_execution.workflow_authoring_events o
      ON o.tenant_id=e.tenant_id AND o.principal_id=e.principal_id
     AND o.authoring_id=e.authoring_id AND o.revision=1
"""
_SCOPED_EVENT = " WHERE e.tenant_id=%s AND e.principal_id=%s AND e.authoring_id=%s "
_COMPACT_EVENT_ORIGIN = _EVENTS_WITH_ORIGIN + " AND e.event_json ? 'origin_fields_digest'"
_FIND_COMMAND = (
    f"SELECT e.event_json,{_ORIGIN_PROJECTION},e.intent_digest"
    + _COMPACT_EVENT_ORIGIN
    + _SCOPED_EVENT
    + "AND e.command_id=%s"
)


def _compact_authoring_event(event: dict[str, Any], origin: dict[str, Any]) -> dict[str, Any]:
    repeated = {
        key
        for key in _ORIGIN_FIELDS
        if key in event and canonical_json(event[key]) == canonical_json(origin[key])
    }
    if not repeated:
        return event
    return {key: value for key, value in event.items() if key not in repeated} | {
        "origin_fields_digest": intent_digest(origin),
    }


class PostgresWorkflowAuthoringStore:
    def __init__(self, connect: Callable[[], Connection[Any]]):
        self.connect = connect

    @staticmethod
    def _decode(row: Any) -> AuthoringFrame:
        if row is None:
            raise AuthoringNotFound("The saved workflow is unavailable")
        event, origin = row[:2]
        if "origin_fields_digest" in event:
            if origin is None or intent_digest(origin) != event["origin_fields_digest"]:
                raise AuthoringConflict("Saved workflow differs from its original context")
            event = origin | {
                key: value for key, value in event.items() if key != "origin_fields_digest"
            }
        return AuthoringFrame.model_validate_json(json.dumps(event))

    def read(
        self, principal: PrincipalContext, authoring_id: str, *, revision: int | None = None
    ) -> AuthoringFrame:
        with self.connect() as conn:
            row = conn.execute(
                f"SELECT e.event_json,{_ORIGIN_PROJECTION}"
                + _COMPACT_EVENT_ORIGIN
                + _SCOPED_EVENT
                + ("AND e.revision=%s " if revision is not None else "")
                + "ORDER BY e.revision DESC LIMIT 1",
                (str(principal.tenant_id), str(principal.principal_id), authoring_id)
                + ((revision,) if revision is not None else ()),
            ).fetchone()
        return self._decode(row)

    def command(
        self, principal: PrincipalContext, authoring_id: str, command_id: str, digest: str
    ) -> AuthoringFrame | None:
        with self.connect() as conn:
            row = conn.execute(
                _FIND_COMMAND,
                (str(principal.tenant_id), str(principal.principal_id), authoring_id, command_id),
            ).fetchone()
        if row is None:
            return None
        if row[2] != digest:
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
        key = (str(principal.tenant_id), str(principal.principal_id), frame.authoring_id)
        with self.connect() as conn, conn.transaction():
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (
                    f"workflow-authoring:{principal.tenant_id}:{principal.principal_id}:{frame.authoring_id}",
                ),
            )
            prior = conn.execute(
                _FIND_COMMAND,
                (*key, command_id),
            ).fetchone()
            if prior is not None:
                if prior[2] != digest:
                    raise AuthoringConflict("A saved command cannot change its intent")
                return self._decode(prior)
            head = conn.execute(
                f"SELECT e.revision,{_ORIGIN_PROJECTION}"
                + _EVENTS_WITH_ORIGIN
                + _SCOPED_EVENT
                + "ORDER BY e.revision DESC LIMIT 1",
                key,
            ).fetchone()
            if (head[0] if head else 0) != expected_revision:
                raise AuthoringConflict(
                    "This workflow changed. Review the current plan before continuing."
                )
            if head is not None and head[1] is not None:
                encoded = _compact_authoring_event(encoded, head[1])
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
                f"SELECT e.event_json,{_ORIGIN_PROJECTION},e.principal_id"
                + _COMPACT_EVENT_ORIGIN
                + " WHERE e.tenant_id=%s AND e.capability_id=%s AND e.capability_version=%s "
                "AND e.phase='reusable' ORDER BY e.created_at DESC LIMIT 64",
                (str(principal.tenant_id), capability_id, version),
            ).fetchall()
        return tuple((row[2], self._decode(row)) for row in rows)

    def activations(
        self, principal: PrincipalContext, method: CapabilityBindingRef
    ) -> tuple[tuple[str, AuthoringFrame], ...]:
        """Trusted server lookup; callers still reauthorize every source for this recipient."""
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT e.event_json,{_ORIGIN_PROJECTION},e.principal_id"
                + _COMPACT_EVENT_ORIGIN
                + " WHERE e.tenant_id=%s AND e.capability_id=%s AND "
                "e.capability_version=%s AND e.binding_version=%s "
                "AND e.phase='reusable' ORDER BY e.created_at DESC LIMIT 64",
                (
                    str(principal.tenant_id),
                    method.capability_id,
                    method.capability_version,
                    method.binding_version,
                ),
            ).fetchall()
        return tuple((row[2], self._decode(row)) for row in rows)
