"""Pin exact tool bindings to the existing authorized Learning capability lineage."""

import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection
from pydantic import Field

from fyralis.execution import WorkFrame, WorkInput, WorkRequest, WorkService
from fyralis.foundation import AccessLabel, Contract, EvidenceId, PrincipalContext
from fyralis.semantic_loop import (
    CapabilityReference,
    CapabilityView,
    GoalNextExecutionRef,
    GoalVersion,
    PostgresCapabilityStore,
)
from fyralis.tools import ToolDispatcher, ToolRef


class StepTool(Contract):
    step_key: str = Field(min_length=1, max_length=200)
    tool: ToolRef


class CapabilityExecutionBinding(Contract):
    capability: CapabilityReference
    version: int = Field(ge=1)
    step_tools: tuple[StepTool, ...] = Field(min_length=1, max_length=100)
    demonstrations: tuple[EvidenceId, ...] = Field(min_length=1, max_length=32)


class CapabilityExecutionService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        capabilities: PostgresCapabilityStore,
        work: WorkService,
        tools: ToolDispatcher,
        authorize: Callable[[PrincipalContext, CapabilityExecutionBinding], bool],
        read_demonstration: Callable[[PrincipalContext, EvidenceId], None],
        capability_reader: Callable[[PrincipalContext], PrincipalContext] = lambda p: p,
        disclose_capability: Callable[
            [PrincipalContext, PrincipalContext, CapabilityReference], None
        ]
        | None = None,
    ):
        self.connect, self.capabilities, self.work, self.tools = connect, capabilities, work, tools
        self.authorize, self.read_demonstration = authorize, read_demonstration
        self.capability_reader, self.disclose_capability = capability_reader, disclose_capability

    def _current(self, principal: PrincipalContext, capability_id: str) -> CapabilityView:
        origin = self.capability_reader(principal)
        if origin != principal and (
            origin.tenant_id != principal.tenant_id or self.disclose_capability is None
        ):
            raise PermissionError("Company capability requires its native disclosure reader")
        view = self.capabilities.current(origin, capability_id)
        if self.disclose_capability is not None:
            self.disclose_capability(
                origin,
                principal,
                CapabilityReference(capability_id=capability_id, version=view.record.version),
            )
        return view

    def _version(
        self, principal: PrincipalContext, reference: CapabilityReference
    ) -> CapabilityView:
        origin = self.capability_reader(principal)
        if origin != principal and (
            origin.tenant_id != principal.tenant_id or self.disclose_capability is None
        ):
            raise PermissionError("Company capability requires its native disclosure reader")
        view = self.capabilities.get(origin, reference, review=False)
        if self.disclose_capability is not None:
            self.disclose_capability(origin, principal, reference)
        return view

    def _validate(
        self,
        principal: PrincipalContext,
        binding: CapabilityExecutionBinding,
        *,
        current: bool = True,
    ) -> None:
        if not self.authorize(principal, binding):
            raise PermissionError("Execution binding requires its current host grant")
        view = (
            self._current(principal, binding.capability.capability_id)
            if current
            else self._version(principal, binding.capability)
        )
        if (
            view.record.status != "active"
            or (current and view.needs_review)
            or view.record.version != binding.capability.version
        ):
            raise PermissionError("Reassess the capability before execution")
        steps = {step.key for step in view.record.definition.steps}
        tools = {tool.tool for tool in self.tools.discover(principal)}
        if any(item.step_key not in steps or item.tool not in tools for item in binding.step_tools):
            raise ValueError(
                "Bind existing capability steps to currently available exact tool versions"
            )
        for evidence_id in binding.demonstrations:
            self.read_demonstration(principal, evidence_id)

    def publish(self, principal: PrincipalContext, binding: CapabilityExecutionBinding) -> None:
        self._validate(principal, binding)
        key = (
            str(principal.tenant_id),
            str(principal.principal_id),
            binding.capability.capability_id,
            binding.capability.version,
        )
        with self.connect() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (repr(key),))
            prior = conn.execute(
                "SELECT binding_version,payload_json,retired FROM "
                "tool_execution.capability_bindings "
                "WHERE tenant_id=%s AND principal_id=%s AND capability_id=%s AND "
                "capability_version=%s "
                "ORDER BY binding_version DESC LIMIT 1",
                key,
            ).fetchone()
            if prior and prior[0] == binding.version:
                if prior[1] != binding.model_dump_json() or prior[2]:
                    raise ValueError("Published binding version is immutable or retired")
                return
            if binding.version != (prior[0] + 1 if prior else 1):
                raise ValueError("Publish the next binding version")
            conn.execute(
                "INSERT INTO tool_execution.capability_bindings "
                "(tenant_id,principal_id,capability_id,capability_version,"
                "binding_version,payload_json) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (*key, binding.version, binding.model_dump_json()),
            )

    def read(
        self, principal: PrincipalContext, capability: CapabilityReference, version: int
    ) -> CapabilityExecutionBinding:
        return self._read(principal, capability, version, current=True)

    def _read(
        self,
        principal: PrincipalContext,
        capability: CapabilityReference,
        version: int,
        *,
        current: bool,
    ) -> CapabilityExecutionBinding:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json,retired FROM tool_execution.capability_bindings "
                "WHERE tenant_id=%s AND principal_id=%s AND capability_id=%s AND "
                "capability_version=%s "
                "AND binding_version=%s",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    capability.capability_id,
                    capability.version,
                    version,
                ),
            ).fetchone()
        if row is None or row[1]:
            raise PermissionError("Execution binding is unavailable or retired")
        binding = CapabilityExecutionBinding.model_validate_json(row[0])
        self._validate(principal, binding, current=current)
        return binding

    def retire(self, principal: PrincipalContext, binding: CapabilityExecutionBinding) -> None:
        if not self.authorize(principal, binding):
            raise PermissionError("Retirement requires its host grant")
        with self.connect() as conn:
            conn.execute(
                "UPDATE tool_execution.capability_bindings SET retired=true WHERE tenant_id=%s "
                "AND principal_id=%s AND capability_id=%s AND "
                "capability_version=%s AND binding_version=%s",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    binding.capability.capability_id,
                    binding.capability.version,
                    binding.version,
                ),
            )

    def authorize_input(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if item.kind != "capability":
            return False
        try:
            payload = json.loads(item.content_json)
            binding = CapabilityExecutionBinding.model_validate_json(json.dumps(payload["binding"]))
            if item.reference != binding.capability.capability_id or item.version != str(
                binding.capability.version
            ):
                return False
            current = self._read(principal, binding.capability, binding.version, current=False)
            view = self._version(principal, binding.capability)
            return (
                current == binding and view.record.model_dump(mode="json") == payload["capability"]
            )
        except (PermissionError, KeyError, ValueError):
            return False

    def input_is_current(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if not self.authorize_input(principal, item):
            return False
        try:
            binding = CapabilityExecutionBinding.model_validate_json(
                json.dumps(json.loads(item.content_json)["binding"])
            )
            return self.read(principal, binding.capability, binding.version) == binding
        except (PermissionError, KeyError, ValueError):
            return False

    def options(
        self, principal: PrincipalContext, goal: GoalVersion
    ) -> tuple[GoalNextExecutionRef, ...]:
        views = self.capabilities.catalog(
            self.capability_reader(principal), (goal.owner_object_id, *goal.grounded_object_ids)
        )
        result = []
        for view in views:
            ref = CapabilityReference(
                capability_id=view.record.capability_id, version=view.record.version
            )
            with self.connect() as conn:
                row = conn.execute(
                    "SELECT max(binding_version) FROM tool_execution.capability_bindings "
                    "WHERE tenant_id=%s AND principal_id=%s AND capability_id=%s "
                    "AND capability_version=%s",
                    (
                        str(principal.tenant_id),
                        str(principal.principal_id),
                        ref.capability_id,
                        ref.version,
                    ),
                ).fetchone()
            if row and row[0] is not None:
                try:
                    self.read(principal, ref, row[0])
                except PermissionError:
                    continue
                result.append(GoalNextExecutionRef(capability=ref, binding_version=row[0]))
        return tuple(result)

    def submit(
        self,
        principal: PrincipalContext,
        capability: CapabilityReference,
        binding_version: int,
        request: WorkRequest,
        *,
        extra_inputs: tuple[WorkInput, ...] = (),
    ) -> WorkFrame:
        if (
            request.capability_id != capability.capability_id
            or request.capability_version != capability.version
            or request.execution_binding_version != binding_version
        ):
            raise ValueError("Work must pin its capability and execution binding")
        return self.work.submit(
            principal, request, inputs=(*self.work_inputs(principal, request), *extra_inputs)
        )

    def work_inputs(
        self, principal: PrincipalContext, request: WorkRequest
    ) -> tuple[WorkInput, ...]:
        if request.capability_id is None:
            return ()
        if request.capability_version is None or request.execution_binding_version is None:
            raise ValueError("Pin the capability and execution binding before preparation")
        capability = CapabilityReference(
            capability_id=request.capability_id, version=request.capability_version
        )
        binding_version = request.execution_binding_version
        binding = self.read(principal, capability, binding_version)
        if (
            request.capability_id != capability.capability_id
            or request.capability_version != capability.version
            or request.execution_binding_version != binding_version
            or not set(request.tools) <= {item.tool for item in binding.step_tools}
        ):
            raise ValueError("Work must pin its capability and permitted execution tools")
        view = self._current(principal, capability.capability_id)
        context = WorkInput(
            key="procedure",
            kind="capability",
            reference=capability.capability_id,
            version=str(capability.version),
            content_json=json.dumps(
                {
                    "capability": view.record.model_dump(mode="json"),
                    "binding": binding.model_dump(mode="json"),
                },
                sort_keys=True,
            ),
            access=AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=principal.compartments
            ),
        )
        return (context,)
