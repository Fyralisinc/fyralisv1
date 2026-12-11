"""Closed operational contracts; grants and connection identity are host-issued."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, field_serializer, model_validator

from fyralis.foundation import AccessLabel, Contract, PrincipalId, TenantId

Name = Annotated[str, Field(min_length=1, max_length=200)]
Effect = Literal["read", "write"]


class ToolRef(Contract):
    tool_id: Name
    version: Annotated[int, Field(ge=1)]


class ToolInvocation(Contract):
    command_id: Name
    corrects_command_id: Name | None = None
    tool: ToolRef
    arguments_json: Annotated[str, Field(max_length=1_048_576)]


class ToolConnection(Contract):
    connection_id: Name
    tenant_id: TenantId
    provider: Name
    actor_id: Name
    generation: Annotated[int, Field(ge=1)]
    active: bool = True


class WriteConnectionPin(Contract):
    connection_id: Name
    generation: Annotated[int, Field(ge=1)]
    provider: Name
    actor_id: Name

    @classmethod
    def from_connection(cls, connection: ToolConnection) -> "WriteConnectionPin":
        return cls(
            connection_id=connection.connection_id,
            generation=connection.generation,
            provider=connection.provider,
            actor_id=connection.actor_id,
        )


class ToolResource(Contract):
    connection_id: Name
    resource_id: Name
    role: Literal["input", "target", "destination"]
    label: AccessLabel
    revision: str | None = None


class ToolGrant(Contract):
    grant_id: Name
    issuer_id: Name
    tenant_id: TenantId
    principal_id: PrincipalId
    tool: ToolRef
    connection_id: Name
    connection_generation: Annotated[int, Field(ge=1)]
    effect: Literal["read", "write", "reconcile"]
    resource_ids: frozenset[str]
    valid_until: datetime
    revoked: bool = False

    @field_serializer("resource_ids", when_used="json")
    def sorted_resources(self, value: frozenset[str]) -> tuple[str, ...]:
        return tuple(sorted(value))

    @model_validator(mode="after")
    def aware_expiry(self) -> "ToolGrant":
        if self.valid_until.tzinfo is None:
            raise ValueError("Grant expiry must include a timezone")
        return self


class ToolDescription(Contract):
    tool: ToolRef
    description: Name
    effect: Effect
    connection_id: Name
    input_schema_json: str
    output_schema_json: str
    resource_ids: tuple[str, ...] = Field(default=(), exclude_if=lambda value: not value)


class ToolFeedback(Contract):
    code: Name
    message: Annotated[str, Field(min_length=1, max_length=2000)]
    fields: tuple[str, ...] = ()
    retry_not_before: AwareDatetime | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Earliest permitted retry of this read, determined by the host.",
    )


class ToolResult(Contract):
    command_id: Name
    tool: ToolRef
    status: Literal["completed", "rejected", "uncertain"]
    observed_at: datetime
    access: AccessLabel
    data_json: str | None = None
    feedback: ToolFeedback | None = None
    resources: tuple[ToolResource, ...] = Field(default=(), exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def consistent(self) -> "ToolResult":
        if (self.status == "completed") != (self.data_json is not None):
            raise ValueError("Only completed calls contain validated output")
        if (self.status != "completed") != (self.feedback is not None):
            raise ValueError("Noncompleted calls require actionable feedback")
        return self
