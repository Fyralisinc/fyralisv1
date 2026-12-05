"""Pin exact tool bindings to the existing authorized Learning capability lineage."""

import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.app.demonstrations import DemonstrationBasis
from fyralis.execution import (
    BoundStep,
    CapabilityBindingRef,
    PreparationSchemaValidation,
    PreparationTemplate,
    QualifiedStep,
    WorkFrame,
    WorkInput,
    WorkRequest,
    WorkService,
    bound_step_key,
    validate_preparation,
)
from fyralis.execution import WorkflowComponent
from fyralis.foundation import AccessLabel, Contract, EvidenceId, PrincipalContext
from fyralis.objects import ObjectPublicationFence
from fyralis.semantic_loop import (
    CapabilityReference,
    CapabilityView,
    GoalNextExecutionRef,
    GoalVersion,
    PostgresCapabilityStore,
)
from fyralis.tools import ToolDescription, ToolDispatcher, ToolRef


class StepTool(Contract):
    step_key: str = Field(min_length=1, max_length=200)
    tool: ToolRef
    capability_id: str | None = Field(default=None, exclude_if=lambda value: value is None)
    capability_version: int | None = Field(
        default=None, ge=1, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def qualified(self) -> "StepTool":
        if (self.capability_id is None) != (self.capability_version is None):
            raise ValueError("Pin both the child capability identity and version")
        return self


class CapabilityExecutionBinding(Contract):
    capability: CapabilityReference
    version: int = Field(ge=1)
    step_tools: tuple[StepTool, ...] = Field(min_length=1, max_length=100)
    demonstrations: tuple[EvidenceId, ...] = Field(min_length=1, max_length=32)
    components: tuple[CapabilityBindingRef, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
    )
    format_version: int | None = Field(
        default=None, ge=1, le=1, exclude_if=lambda value: value is None
    )
    preparation: PreparationTemplate | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    demonstration_bases: tuple[DemonstrationBasis, ...] = Field(
        default=(), max_length=32, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def versioned_preparation(self) -> "CapabilityExecutionBinding":
        if self.format_version is None and (
            self.preparation is not None
            or self.components
            or self.demonstration_bases
            or any(item.capability_id is not None for item in self.step_tools)
        ):
            raise ValueError("Extended binding data requires its explicit format_version")
        if len(set(self.demonstrations)) != len(self.demonstrations):
            raise ValueError("Demonstration references must be unique")
        return self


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
        demonstration_basis: Callable[[PrincipalContext, EvidenceId], DemonstrationBasis]
        | None = None,
        authorize_demonstration_basis: Callable[[PrincipalContext, DemonstrationBasis], bool]
        | None = None,
        demonstration_basis_is_current: Callable[[PrincipalContext, DemonstrationBasis], bool]
        | None = None,
    ):
        self.connect, self.capabilities, self.work, self.tools = connect, capabilities, work, tools
        self.authorize, self.read_demonstration = authorize, read_demonstration
        self.capability_reader, self.disclose_capability = capability_reader, disclose_capability
        self.demonstration_basis = demonstration_basis
        self.authorize_demonstration_basis = authorize_demonstration_basis
        self.demonstration_basis_is_current = demonstration_basis_is_current

    def bound_steps(
        self,
        principal: PrincipalContext,
        binding: CapabilityExecutionBinding,
        *,
        current: bool = True,
    ) -> tuple[BoundStep, ...]:
        """Flatten exact supported leaf steps; opaque keys retain their canonical identity."""
        qualified: list[QualifiedStep] = []
        visiting: set[CapabilityReference] = set()

        def visit(reference: CapabilityReference) -> None:
            if reference in visiting:
                raise ValueError("Executable capability composition contains a cycle")
            visiting.add(reference)
            view = (
                self._current(principal, reference.capability_id)
                if current
                else self._version(principal, reference)
            )
            if view.record.version != reference.version or (
                current and (view.record.status != "active" or view.needs_review)
            ):
                raise PermissionError("The exact composed capability requires current review")
            for step in view.record.definition.steps:
                if step.component is not None:
                    visit(step.component)
                else:
                    value = QualifiedStep(
                        capability_id=reference.capability_id,
                        capability_version=reference.version,
                        local_step_key=step.key,
                    )
                    if value not in qualified:
                        qualified.append(value)
            visiting.remove(reference)

        visit(binding.capability)
        tools: dict[QualifiedStep, list[ToolRef]] = {}
        for item in binding.step_tools:
            step = QualifiedStep(
                capability_id=item.capability_id or binding.capability.capability_id,
                capability_version=item.capability_version or binding.capability.version,
                local_step_key=item.step_key,
            )
            if step not in qualified:
                raise ValueError("Execution tool must name an exact composed leaf step")
            tools.setdefault(step, []).append(item.tool)
        if len(qualified) > 12 or any(step not in tools for step in qualified):
            raise ValueError("Narrow the ability or bind every required leaf within twelve steps")
        return tuple(
            BoundStep(**step.model_dump(), key=bound_step_key(step), tools=tuple(tools[step]))
            for step in qualified
        )

    _schema_at = staticmethod(PreparationSchemaValidation.schema_at)
    _schema_compatible = staticmethod(PreparationSchemaValidation.schema_compatible)

    def _validate_preparation(
        self,
        principal: PrincipalContext,
        binding: CapabilityExecutionBinding,
        *,
        current: bool,
        available: dict[ToolRef, ToolDescription] | None = None,
    ) -> None:
        template = binding.preparation
        if template is None:
            return
        steps = self.bound_steps(principal, binding, current=current)
        if available is None:
            available = {
                description.tool: description
                for description in self.tools.discover(
                    principal, refs=frozenset(item.tool for item in binding.step_tools)
                )
            }
        validate_preparation(template=template, steps=steps, available=available)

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
            current and (view.record.status != "active" or view.needs_review)
        ) or view.record.version != binding.capability.version:
            raise PermissionError("Reassess the capability before execution")
        direct_components = {
            (s.component.capability_id, s.component.version)
            for s in view.record.definition.steps
            if s.component is not None
        }
        if len(set(binding.components)) != len(binding.components):
            raise ValueError("Executable component bindings must be unique")
        if (
            binding.components
            and {(ref.capability_id, ref.capability_version) for ref in binding.components}
            != direct_components
        ):
            raise ValueError("Pin every declared child capability's exact execution binding")
        for ref in binding.components:
            if (ref.capability_id, ref.capability_version) not in direct_components:
                raise ValueError("Bind only an exact declared child capability")
            self._read(
                principal,
                CapabilityReference(
                    capability_id=ref.capability_id, version=ref.capability_version
                ),
                ref.binding_version,
                current=current,
            )
        steps = {step.key for step in view.record.definition.steps}
        if binding.preparation is None and any(
            item.step_key not in steps for item in binding.step_tools
        ):
            raise ValueError("Bind tools only to existing capability steps")
        if current:
            available = {
                tool.tool: tool
                for tool in self.tools.discover(
                    principal, refs=frozenset(item.tool for item in binding.step_tools)
                )
            }
            if any(item.tool not in available for item in binding.step_tools):
                raise PermissionError(
                    "Execution binding requires current access to its exact tools"
                )
        for evidence_id in binding.demonstrations:
            self.read_demonstration(principal, evidence_id)
        if binding.demonstration_bases:
            if self.authorize_demonstration_basis is None or not all(
                self.authorize_demonstration_basis(principal, basis)
                for basis in binding.demonstration_bases
            ):
                raise PermissionError("The complete demonstration basis is no longer accessible")
            if current and (
                self.demonstration_basis_is_current is None
                or not all(
                    self.demonstration_basis_is_current(principal, basis)
                    for basis in binding.demonstration_bases
                )
            ):
                raise PermissionError("A demonstration correction requires execution review")
        # The exact stored binding/template was validated at publication. Historical
        # custody rechecks its source authority, not whether its tools can run now.
        # Current execution still validates installed schemas and all live grants.
        if current and binding.preparation is not None:
            self._validate_preparation(principal, binding, current=current, available=available)

    def publish(
        self, principal: PrincipalContext, binding: CapabilityExecutionBinding
    ) -> CapabilityExecutionBinding:
        if binding.format_version == 1 and not binding.demonstration_bases:
            if self.demonstration_basis is None:
                raise PermissionError(
                    "New bindings require their native demonstration basis reader"
                )
            binding = binding.model_copy(
                update={
                    "demonstration_bases": tuple(
                        dict.fromkeys(
                            self.demonstration_basis(principal, ref)
                            for ref in binding.demonstrations
                        )
                    )
                }
            )
        self._validate(principal, binding)
        key = (
            str(principal.tenant_id),
            str(principal.principal_id),
            binding.capability.capability_id,
            binding.capability.version,
        )
        with self.connect() as conn:
            ObjectPublicationFence.acquire(conn, principal.tenant_id, shared=True)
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
                return binding
            if binding.version != (prior[0] + 1 if prior else 1):
                raise ValueError("Publish the next binding version")
            capability = self.capabilities.get(
                self.capability_reader(principal), binding.capability, review=False
            ).record
            ObjectPublicationFence.check(
                conn,
                principal.tenant_id,
                [binding.model_dump(mode="json"), capability.model_dump(mode="json")],
                ValueError,
            )
            conn.execute(
                "INSERT INTO tool_execution.capability_bindings "
                "(tenant_id,principal_id,capability_id,capability_version,"
                "binding_version,payload_json) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (*key, binding.version, binding.model_dump_json()),
            )
        return binding

    def read(
        self,
        principal: PrincipalContext,
        capability: CapabilityReference,
        version: int,
        *,
        current: bool = True,
    ) -> CapabilityExecutionBinding:
        return self._read(principal, capability, version, current=current)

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
        if row is None or (current and row[1]):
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
        # Published meaning is optional discovery; native bindings own executability.
        reader = self.capability_reader(principal)
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT b.capability_id,b.capability_version,max(b.binding_version) "
                "FROM tool_execution.capability_bindings b "
                "JOIN semantic_runs.capability_versions v ON v.tenant_id=b.tenant_id "
                "AND v.capability_id=b.capability_id AND v.version=b.capability_version "
                "WHERE b.tenant_id=%s AND b.principal_id=%s AND v.scope_digest=%s "
                "AND v.record->>'provider_object_id'=ANY(%s) "
                "AND v.version=(SELECT max(head.version) FROM semantic_runs.capability_versions head "
                "WHERE head.tenant_id=v.tenant_id AND head.scope_digest=v.scope_digest "
                "AND head.capability_id=v.capability_id) "
                "AND b.binding_version=(SELECT max(head.binding_version) "
                "FROM tool_execution.capability_bindings head WHERE head.tenant_id=b.tenant_id "
                "AND head.principal_id=b.principal_id AND head.capability_id=b.capability_id "
                "AND head.capability_version=b.capability_version) AND NOT b.retired "
                "GROUP BY b.capability_id,b.capability_version "
                "ORDER BY b.capability_id,b.capability_version",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    self.capabilities._scope(reader)[1],
                    [str(o) for o in (goal.owner_object_id, *goal.grounded_object_ids)],
                ),
            ).fetchall()
        result = []
        for identity, version, binding_version in rows:
            ref = CapabilityReference(capability_id=identity, version=version)
            try:
                self.read(principal, ref, binding_version)
            except (PermissionError, ValueError):
                continue
            result.append(GoalNextExecutionRef(capability=ref, binding_version=binding_version))
        return tuple(result)

    def preparation_options(
        self, principal: PrincipalContext
    ) -> tuple[tuple[CapabilityBindingRef, str], ...]:
        """Bounded operational candidates; every name crosses native disclosure/currentness."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT capability_id,capability_version,max(binding_version) "
                "FROM tool_execution.capability_bindings WHERE tenant_id=%s AND principal_id=%s "
                "AND NOT retired GROUP BY capability_id,capability_version "
                "ORDER BY capability_id,capability_version LIMIT 65",
                (str(principal.tenant_id), str(principal.principal_id)),
            ).fetchall()
        if len(rows) > 64:
            raise ValueError("Narrow the authorized company capability population")
        choices = []
        for identity, version, binding_version in rows:
            reference = CapabilityReference(capability_id=identity, version=version)
            try:
                binding = self.read(principal, reference, binding_version)
                if binding.preparation is None:
                    continue
                view = self._current(principal, identity)
            except PermissionError:
                continue
            choices.append(
                (
                    CapabilityBindingRef(
                        capability_id=identity,
                        capability_version=version,
                        binding_version=binding_version,
                    ),
                    view.record.definition.name,
                )
            )
        return tuple(choices)

    def authoring_components(
        self,
        principal: PrincipalContext,
        *,
        tools: tuple[ToolDescription, ...],
        refs: tuple[CapabilityBindingRef, ...] | None = None,
        current: bool = True,
    ) -> tuple[WorkflowComponent, ...]:
        """Disclose exact reusable methods through their existing execution authority."""
        choices = (
            tuple(ref for ref, _ in self.preparation_options(principal)) if refs is None else refs
        )
        allowed = {tool.tool for tool in tools}
        result = []
        for ref in choices:
            try:
                reference = CapabilityReference(
                    capability_id=ref.capability_id, version=ref.capability_version
                )
                binding = self.read(principal, reference, ref.binding_version, current=current)
                steps = self.bound_steps(principal, binding, current=current)
                if not {tool for step in steps for tool in step.tools} <= allowed:
                    raise PermissionError("A component exceeds current authoring tool scope")
                if binding.preparation is None:
                    raise PermissionError("A component requires its native preparation contract")
                definition = self._version(principal, reference).record.definition
                result.append(
                    WorkflowComponent(
                        method=ref,
                        name=definition.name,
                        outcome=definition.outcome,
                        outputs=definition.outputs,
                        inputs=definition.inputs,
                        conditions=definition.conditions,
                        exclusions=definition.exclusions,
                        unknowns=definition.unknowns,
                        source_refs=(f"capability:{ref.capability_id}:v{ref.capability_version}",),
                        steps=steps,
                        preparation=binding.preparation,
                    )
                )
            except PermissionError:
                if refs is not None:
                    raise
        return tuple(result)

    def component_inputs(
        self,
        principal: PrincipalContext,
        components: tuple[WorkflowComponent, ...],
        *,
        current: bool = True,
    ) -> tuple[WorkInput, ...]:
        """Keep composed execution pinned and re-authorizable after flattening its steps."""
        return tuple(
            item.model_copy(update={"key": "component:" + component.method.capability_id})
            for component in components
            for item in self.preparation_inputs(
                principal,
                self.read(
                    principal,
                    CapabilityReference(
                        capability_id=component.method.capability_id,
                        version=component.method.capability_version,
                    ),
                    component.method.binding_version,
                    current=current,
                ),
                current=current,
            )
        )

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
        return self.preparation_inputs(principal, binding)

    def preparation_inputs(
        self,
        principal: PrincipalContext,
        binding: CapabilityExecutionBinding,
        *,
        current: bool = True,
    ) -> tuple[WorkInput, ...]:
        self._validate(principal, binding, current=current)
        capability = binding.capability
        view = (
            self._current(principal, capability.capability_id)
            if current
            else self._version(principal, capability)
        )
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
