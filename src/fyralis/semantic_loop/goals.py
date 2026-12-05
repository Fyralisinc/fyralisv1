"""Declared pursuits: compact contracts, scoped admission and immutable version receipts."""

import hashlib
import json
from datetime import datetime
from decimal import Decimal
from operator import ge, gt, le, lt
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, JsonValue, model_validator

from fyralis.foundation import (
    Contract,
    EvidenceId,
    HandleKind,
    ObjectId,
    RunHandle,
    RunId,
    SourceInstanceId,
    TenantId,
)

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
GoalCloseReason = Literal["achieved", "abandoned", "superseded", "invalidated", "unmet"]


class GoalHandle(Contract):
    token: NonEmpty


class GoalLookupCall(Contract):
    tool: Literal["lookup_goals"] = "lookup_goals"
    owner: RunHandle | None = None
    objects: tuple[RunHandle, ...] = ()
    goal: GoalHandle | None = None
    cursor: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    limit: Annotated[int, Field(ge=1, le=32)] = 16
    query: Annotated[str, Field(max_length=512)] = Field(
        default="", exclude_if=lambda value: not value
    )
    status: Literal["active", "closed"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def coherent(self) -> "GoalLookupCall":
        if self.goal is not None:
            if self.owner is not None or self.objects or self.query or self.status is not None:
                raise ValueError("Goal history lookup cannot mix catalog scopes or filters")
        elif self.owner is None and not self.objects and self.cursor is None:
            raise ValueError("Goal catalog lookup requires issued owner or Objects")
        if any(
            h.kind != HandleKind.OBJECT
            for h in (*self.objects, *((self.owner,) if self.owner else ()))
        ):
            raise ValueError("Goal lookup scopes require Object handles")
        if len(self.objects) != len(set(self.objects)):
            raise ValueError("Goal lookup Objects must be unique")
        return self


class GoalContext(Contract):
    superseded_by: GoalHandle | None = Field(default=None, exclude_if=lambda v: v is None)
    handle: GoalHandle
    owner: RunHandle
    desired_state: Annotated[str, Field(min_length=1, max_length=4000)]
    standing: Literal["declared", "inferred"] = "declared"
    status: Literal["active", "closed"] = "active"
    close_reason: GoalCloseReason | None = None
    grounded_objects: tuple[RunHandle, ...] = ()
    contextual_objects: tuple[RunHandle, ...] = ()
    basis_evidence: tuple[RunHandle, ...] = ()
    version: Annotated[int, Field(ge=1)]


class GoalUpdateCall(Contract):
    tool: Literal["update_goal"] = "update_goal"
    operation: Literal["add", "revise", "close", "reopen"]
    owner: RunHandle | None = None
    goal: GoalHandle | None = None
    desired_state: Annotated[str, Field(min_length=1, max_length=4000)] | None = None
    standing: Literal["declared", "inferred"] = "declared"
    grounded_objects: Annotated[tuple[RunHandle, ...], Field(max_length=32)] = ()
    contextual_objects: Annotated[tuple[RunHandle, ...], Field(max_length=32)] = ()
    basis_evidence: Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=64)]
    inherit_prior_support: bool = False
    close_reason: GoalCloseReason | None = None
    reason: Annotated[str, Field(min_length=1, max_length=1000)]

    @model_validator(mode="after")
    def coherent(self) -> "GoalUpdateCall":
        if self.operation == "add":
            if self.owner is None or self.goal is not None or self.desired_state is None:
                raise ValueError("Goal ADD requires owner and desired state, without existing Goal")
            if self.inherit_prior_support:
                raise ValueError("Goal ADD cannot inherit support")
        elif self.goal is None or self.owner is not None:
            raise ValueError("existing Goal operation requires Goal handle and preserves owner")
        if self.operation == "revise" and self.desired_state is None:
            raise ValueError("Goal REVISE requires desired state")
        if self.operation in {"close", "reopen"} and (
            self.desired_state is not None or self.grounded_objects or self.contextual_objects
        ):
            raise ValueError("close/reopen preserve the pursuit")
        if (self.close_reason is not None) != (self.operation == "close"):
            raise ValueError("only CLOSE requires a close reason")
        if self.owner is not None and self.owner.kind != HandleKind.OBJECT:
            raise ValueError("Goal owner requires Object handle")
        if any(h.kind != HandleKind.OBJECT for h in self.grounded_objects):
            raise ValueError("Goal grounding requires Object handles")
        if any(h.kind != HandleKind.OBJECT for h in self.contextual_objects):
            raise ValueError("Goal contextual participants require Object handles")
        if any(h.kind != HandleKind.EVIDENCE for h in self.basis_evidence):
            raise ValueError("Goal support requires Evidence handles")
        for values in (self.grounded_objects, self.contextual_objects, self.basis_evidence):
            if len(values) != len(set(values)):
                raise ValueError("Goal references must be unique")
        if self.desired_state is not None and not self.desired_state.strip():
            raise ValueError("Goal desired state cannot be blank")
        return self


class GoalRejection(Contract):
    error_code: NonEmpty
    proposal_digest: Digest


class GoalWorkProof(Contract):
    """An approved effect whose independent native Work check proves this condition."""

    write_tool_id: NonEmpty
    write_tool_version: Annotated[int, Field(ge=1)]
    connection_id: NonEmpty
    resource_id: NonEmpty
    arguments: dict[str, JsonValue] = Field(max_length=64)
    learned_arguments: tuple[NonEmpty, ...] = Field(
        default=(),
        max_length=32,
        exclude_if=lambda values: not values,
    )

    @model_validator(mode="after")
    def argument_names(self) -> "GoalWorkProof":
        names = set(self.learned_arguments)
        if (
            (not self.arguments and not names)
            or len(names) != len(self.learned_arguments)
            or names & self.arguments.keys()
        ):
            raise ValueError(
                "Specify fixed arguments and distinct names for arguments learned during Work"
            )
        json.dumps(self.arguments, allow_nan=False)
        return self


class GoalWorkReadProof(Contract):
    """An exact result from an independent checked native Work read."""

    read_tool_id: NonEmpty
    read_tool_version: Annotated[int, Field(ge=1)]
    connection_id: NonEmpty
    resource_id: NonEmpty
    fields: dict[
        Annotated[str, Field(max_length=500, pattern=r"^(?:/(?:[^~/]|~[01])*)+$")],
        JsonValue,
    ] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def json_values(self) -> "GoalWorkReadProof":
        json.dumps(self.fields, allow_nan=False)
        return self


class GoalMeasurementBound(Contract):
    path: Annotated[str, Field(max_length=500, pattern=r"^(?:/(?:[^~/]|~[01])*)+$")]
    relation: Literal["at_least", "at_most", "above", "below"]
    value: Annotated[Decimal, Field(allow_inf_nan=False)]

    def accepts(self, actual: object) -> bool:
        if type(actual) not in (int, float, Decimal):
            return False
        measured = Decimal(str(actual))
        return measured.is_finite() and {
            "at_least": ge,
            "at_most": le,
            "above": gt,
            "below": lt,
        }[self.relation](measured, self.value)


class GoalSuccessCriterion(Contract):
    key: Annotated[str, Field(min_length=1, max_length=200)]
    statement: Annotated[str, Field(min_length=1, max_length=4000)]
    proof_source: SourceInstanceId | None = None
    proof_item_key: Annotated[str, Field(min_length=1, max_length=2000)] | None = None
    occurred_by: AwareDatetime | None = None
    requires_current_state: bool = Field(default=False, exclude_if=lambda value: not value)
    work_proof: GoalWorkProof | GoalWorkReadProof | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    proof_fields: dict[
        Annotated[str, Field(max_length=500, pattern=r"^(?:/(?:[^~/]|~[01])*)+$")],
        JsonValue,
    ] = Field(default_factory=dict, max_length=16, exclude_if=lambda values: not values)
    measurement: GoalMeasurementBound | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def exact_proof_route(self) -> "GoalSuccessCriterion":
        if self.work_proof is not None and (
            self.proof_source is not None
            or self.proof_item_key is not None
            or self.proof_fields
            or self.measurement is not None
        ):
            raise ValueError("Use one proof route per Goal criterion")
        if self.work_proof is not None:
            return self
        if self.requires_current_state:
            raise ValueError("Explicit current-state checks require a native Work proof")
        if self.measurement is not None and (
            self.proof_source is None or self.proof_item_key is None
        ):
            raise ValueError("A measurement requires an exact original proof source and item")
        if (
            self.proof_item_key is not None or self.occurred_by is not None or self.proof_fields
        ) and not self.proof_source:
            raise ValueError("A scoped or timed criterion requires an original proof source")
        json.dumps(self.proof_fields, allow_nan=False)
        return self


class GoalOperation(Contract):
    superseded_by_goal_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_id: NonEmpty
    operation: Literal["add", "revise", "close", "reopen"]
    ordinal: Annotated[int, Field(ge=1)]
    expected_version: Annotated[int, Field(ge=0)]
    owner_object_id: ObjectId
    desired_state: Annotated[str, Field(min_length=1, max_length=4000)]
    standing: Literal["declared", "inferred"] = "declared"
    success_criteria: tuple[GoalSuccessCriterion, ...] = Field(
        default=(), max_length=8, exclude_if=lambda values: not values
    )
    status: Literal["active", "closed"] = "active"
    close_reason: GoalCloseReason | None = None
    grounded_object_ids: tuple[ObjectId, ...] = ()
    contextual_object_ids: tuple[ObjectId, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    operation_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=64)]
    supporting_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=256)]
    inherit_prior_support: bool = False
    effective_at: datetime | None = None
    reason: NonEmpty
    access_scope_digest: Digest

    @model_validator(mode="after")
    def coherent(self) -> "GoalOperation":
        if len({item.key for item in self.success_criteria}) != len(self.success_criteria):
            raise ValueError("Goal success criteria must have unique keys")
        if self.superseded_by_goal_id is not None and (
            self.close_reason != "superseded" or self.superseded_by_goal_id == self.goal_id
        ):
            raise ValueError("Consolidation requires a different survivor and superseded closure")
        if (self.expected_version == 0) != (self.operation == "add"):
            raise ValueError("Goal ADD alone has no predecessor")
        if (self.operation == "close" and self.status != "closed") or (
            self.status == "closed" and self.operation not in {"close", "revise"}
        ):
            raise ValueError("only CLOSE or a closed-Goal metadata REVISE produces closed Goal")
        if (self.close_reason is not None) != (self.status == "closed"):
            raise ValueError("closed Goal requires reason")
        if not self.desired_state.strip():
            raise ValueError("Goal desired state cannot be blank")
        if not set(self.operation_evidence_ids) <= set(self.supporting_evidence_ids):
            raise ValueError("operation Evidence must remain in complete support")
        for values in (
            self.grounded_object_ids,
            self.contextual_object_ids,
            self.operation_evidence_ids,
            self.supporting_evidence_ids,
        ):
            if len(values) != len(set(values)):
                raise ValueError("Goal canonical references must be unique")
        return self


class GoalVersion(GoalOperation):
    tenant_id: TenantId
    semantic_run_id: RunId
    version: Annotated[int, Field(ge=1)]
    version_id: NonEmpty
    predecessor_version_id: str | None = None
    publication_sequence: Annotated[int, Field(ge=1)]
    created_at: datetime
    effect_digest: Digest


class GoalSnapshot(Contract):
    goals: tuple[GoalVersion, ...] = ()
    publication_sequence: Annotated[int, Field(ge=0)] = 0
    access_scope_digest: Digest
    complete: bool = False
    object_ids: tuple[ObjectId, ...] = ()
    owner_object_ids: tuple[ObjectId, ...] = ()
    goal_ids: tuple[str, ...] = ()


class GoalReceipt(Contract):
    tenant_id: TenantId
    semantic_run_id: RunId
    versions: tuple[GoalVersion, ...]


class GoalDisposition(Contract):
    scope_object_ids: tuple[ObjectId, ...] = ()
    trigger_evidence_ids: tuple[EvidenceId, ...] = ()
    visibility_evidence_ids: tuple[EvidenceId, ...] = ()
    operations: tuple[GoalOperation, ...] = ()
    rejection: GoalRejection | None = None

    @model_validator(mode="after")
    def exclusive(self) -> "GoalDisposition":
        if self.operations and self.rejection is not None:
            raise ValueError("Goal group is accepted or rejected")
        return self


class GoalStoreConflict(ValueError):
    """Observed Goal publication or trusted support changed before admission."""


def goal_digest(value: object) -> str:
    if isinstance(value, Contract):
        value = value.model_dump(mode="json")
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
