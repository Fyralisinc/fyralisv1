"""Single typed dispatch boundary. Production writes require an effect executor."""

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from pydantic import ValidationError

from fyralis.foundation import AccessLabel, Clock, Contract, PrincipalContext, SystemClock, can_read
from fyralis.tools.artifacts import ArtifactIndex, ArtifactOutput, ArtifactRef
from fyralis.tools.contracts import (
    Effect,
    ToolConnection,
    ToolDescription,
    ToolFeedback,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    ToolResource,
    ToolResult,
    WriteConnectionPin,
)
from fyralis.tools.reconciliation import (
    ConfirmedReadback,
    NotPerformedReadback,
    Reconciliation,
)


def canonical_json(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def _object(raw: str) -> dict[str, object]:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def number(raw: str) -> float:
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError("nonfinite JSON number")
        return value

    value = json.loads(
        raw,
        object_pairs_hook=pairs,
        parse_float=number,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite number")),
    )
    if type(value) is not dict:
        raise ValueError("arguments must be a JSON object")
    return value


class ToolRejected(Exception):
    """Safe adapter feedback; use only when a write is known not to have happened."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        fields: tuple[str, ...] = (),
        retry_after_seconds: int | None = None,
    ):
        self.feedback = ToolFeedback(code=code, message=message, fields=fields)
        self.retry_after_seconds = retry_after_seconds
        super().__init__(message)


@dataclass(frozen=True)
class ToolContext:
    principal: PrincipalContext
    command_id: str
    connection: ToolConnection
    check_dispatch: Callable[[], None] = lambda: None
    corrects_command_id: str | None = None
    acknowledge: Callable[[str], None] = lambda _: None
    acknowledgment_json: str | None = None
    intent_digest: str | None = None
    effect_token: str | None = None
    later_created_artifacts: tuple[ArtifactRef, ...] = ()


@dataclass(frozen=True)
class ToolBinding:
    ref: ToolRef
    description: str
    effect: Effect
    connection_id: str
    input_type: type[Contract]
    output_type: type[Contract]
    resolve: Callable[[ToolContext, Contract], tuple[ToolResource, ...]]
    invoke: Callable[[ToolContext, Contract], Contract]
    reconcile: Callable[[ToolContext, Contract], Reconciliation] | None = None
    # Read-only native readers for saved derived output. Currentness is separate:
    # a newer source head does not erase authorization of an older receipt.
    authorize_output: Callable[[ToolContext, Contract, Contract], bool] | None = None
    output_is_current: Callable[[ToolContext, Contract, Contract], bool] | None = None
    # Discovery can learn its exact source restrictions only after validated output.
    # This callback is native code; model-authored labels never establish custody.
    output_labels: Callable[[ToolContext, Contract, Contract], tuple[AccessLabel, ...]] | None = (
        None
    )
    # Opt in only where the connector defines one business occurrence from typed arguments.
    effect_key: Callable[[Contract], str] | None = None
    expected_connection: ToolConnection | None = None
    # The exact read returns live state rather than a historical occurrence.
    recheck_before_write: bool = False
    # An eligibility callback can validate identity alone. Only opt in here when
    # it also verifies the current authoritative source value of the saved output.
    authoritative_output_currentness: bool = False
    argument_correction: str | None = None

    def __post_init__(self) -> None:
        if self.authoritative_output_currentness and (
            self.effect != "read" or self.output_is_current is None
        ):
            raise ValueError("Authoritative output currentness requires a read verifier")

    def describe(self) -> ToolDescription:
        return ToolDescription(
            tool=self.ref,
            description=self.description,
            effect=self.effect,
            connection_id=self.connection_id,
            input_schema_json=canonical_json(self.input_type.model_json_schema()),
            output_schema_json=canonical_json(self.output_type.model_json_schema()),
        )


class EffectExecutor(Protocol):
    def reconcile(
        self,
        context: ToolContext,
        binding: ToolBinding,
        arguments: Contract,
        resources: tuple[ToolResource, ...],
        grant: ToolGrant,
    ) -> Reconciliation: ...

    def execute(
        self,
        context: ToolContext,
        binding: ToolBinding,
        arguments: Contract,
        resources: tuple[ToolResource, ...],
        grant: ToolGrant,
    ) -> Contract: ...


ConnectionReader = Callable[[str], ToolConnection | None]
GrantReader = Callable[[PrincipalContext, ToolRef], ToolGrant | None]


class ToolDispatcher:
    def __init__(
        self,
        *,
        connections: ConnectionReader,
        grants: GrantReader,
        effects: EffectExecutor | None = None,
        clock: Clock | None = None,
        disconnected_since: Callable[[PrincipalContext, str, int], bool] = lambda *_: False,
    ):
        self._bindings: dict[ToolRef, ToolBinding] = {}
        self._descriptions: dict[ToolRef, ToolDescription] = {}
        self._withdrawn: set[ToolRef] = set()
        self._connections, self._grants = connections, grants
        self._effects, self._clock = effects, clock or SystemClock()
        self._disconnected_since = disconnected_since

    def register(self, binding: ToolBinding) -> None:
        if binding.effect_key is not None and (
            binding.effect != "write" or binding.reconcile is None
        ):
            raise ValueError("A shared effect requires a write with native readback")
        if binding.effect != "read" and binding.output_labels is not None:
            raise ValueError("Dynamic source labels are supported only for native read discovery")
        if binding.recheck_before_write and binding.effect != "read":
            raise ValueError("Only a read operation can provide live state for a write")
        if binding.ref in self._bindings:
            raise ValueError("Tool version is already registered; publish a new version")
        description = binding.describe()  # Exact version metadata is immutable.
        self._bindings[binding.ref] = binding
        self._descriptions[binding.ref] = description

    def withdraw(self, ref: ToolRef) -> None:
        self._withdrawn.add(ref)

    def live_observation_key(self, request: ToolInvocation) -> tuple[ToolRef, str] | None:
        """Use the exact installed operation and normalized record selection."""
        binding = self._bindings.get(request.tool)
        if binding is None or not binding.recheck_before_write:
            return None
        arguments = binding.input_type.model_validate_json(request.arguments_json)
        return request.tool, canonical_json(arguments.model_dump(mode="json"))

    def correctable_commands(
        self, principal: PrincipalContext, invocations: tuple[ToolInvocation, ...]
    ) -> tuple[str, ...]:
        """Offer only durable failures for currently available write tools."""
        commands = tuple(
            invocation.command_id
            for invocation in invocations
            if invocation.tool not in self._withdrawn
            and (binding := self._bindings.get(invocation.tool)) is not None
            and binding.effect == "write"
        )
        # Existing ephemeral test/local executors have no durable action identity to correct.
        reader = getattr(self._effects, "correctable_commands", None)
        return reader(principal, commands) if reader is not None and commands else ()

    def validate_arguments(self, principal: PrincipalContext, request: ToolInvocation) -> Contract:
        """Validate typed materialized arguments without invoking or resolving an effect."""
        binding = self._bindings.get(request.tool)
        if binding is None or request.tool in self._withdrawn:
            raise ToolRejected("tool_unavailable", "Discover an installed exact tool version.")
        self._authorize(principal, binding, self._clock.now())
        try:
            return binding.input_type.model_validate_json(
                canonical_json(_object(request.arguments_json))
            )
        except (ValidationError, TypeError, ValueError) as error:
            raise ToolRejected(
                "argument_type_invalid",
                binding.argument_correction or "Correct the tool arguments to match its schema.",
            ) from error

    def has_saved_action(self, principal: PrincipalContext, command_id: str) -> bool:
        state = getattr(self._effects, "dispatch_state", None)
        return state is not None and state(principal, command_id) is not None

    def write_connection(
        self,
        principal: PrincipalContext,
        ref: ToolRef,
        pin: WriteConnectionPin | None = None,
        *,
        resume: bool = False,
    ) -> ToolConnection | None:
        binding = self._bindings.get(ref)
        if binding is None or binding.effect != "write" or ref in self._withdrawn:
            if pin is None:
                return None
            raise ToolRejected("write_connector_unavailable", "Reinstall the original write tool.")
        connection, _ = self._authorize(principal, binding, self._clock.now())
        if pin is not None:
            if (
                pin.connection_id != connection.connection_id
                or pin.provider != connection.provider
                or pin.actor_id != connection.actor_id
            ):
                raise ToolRejected(
                    "write_account_changed",
                    "Restore the original account or prepare the replacement as a new action.",
                )
            if (
                not resume
                and pin.generation != connection.generation
                and self._disconnected_since(principal, pin.connection_id, pin.generation)
            ):
                raise ToolRejected(
                    "write_resume_required",
                    "The write account was disconnected. Resume this assignment to continue.",
                )
        return connection

    def write_targets(
        self,
        principal: PrincipalContext,
        request: ToolInvocation,
        *,
        resource_ids: frozenset[str] | None,
    ) -> frozenset[str]:
        """Resolve a prospective write's destinations for its independent readback."""
        resources = self._verification_resources(principal, request, resource_ids, effect="write")
        targets = frozenset(r.resource_id for r in resources if r.role in {"target", "destination"})
        if not targets:
            raise ToolRejected(
                "destination_denied", "Choose a write with an authorized destination."
            )
        return targets

    def verification_targets(
        self,
        principal: PrincipalContext,
        request: ToolInvocation,
        *,
        resource_ids: frozenset[str] | None,
    ) -> frozenset[str]:
        resources = self._verification_resources(principal, request, resource_ids, effect="read")
        return frozenset(resource.resource_id for resource in resources)

    def _verification_resources(
        self,
        principal: PrincipalContext,
        request: ToolInvocation,
        resource_ids: frozenset[str] | None,
        *,
        effect: Effect,
    ) -> tuple[ToolResource, ...]:
        binding = self._bindings.get(request.tool)
        if binding is None or binding.effect != effect or request.tool in self._withdrawn:
            raise ToolRejected(
                "tool_unavailable", "Choose a currently permitted verification route."
            )
        conn, grant = self._authorize(principal, binding, self._clock.now())
        try:
            args = binding.input_type.model_validate_json(
                canonical_json(_object(request.arguments_json))
            )
            candidates = binding.resolve(ToolContext(principal, request.command_id, conn), args)
        except (ValidationError, TypeError, ValueError) as error:
            raise ToolRejected(
                "argument_type_invalid", "Correct the scoped operation arguments."
            ) from error
        if any(
            r.connection_id != conn.connection_id
            or r.resource_id not in grant.resource_ids
            or (resource_ids is not None and r.resource_id not in resource_ids)
            or not can_read(r.label, principal)
            for r in candidates
        ):
            raise ToolRejected(
                "destination_denied", "Choose resources within the current exact scope."
            )
        return candidates

    def _authorize(
        self,
        principal: PrincipalContext,
        binding: ToolBinding,
        at: datetime,
        *,
        reconcile: bool = False,
    ) -> tuple[ToolConnection, ToolGrant]:
        conn = self._connections(binding.connection_id)
        grant = self._grants(principal, binding.ref)
        if (
            conn is None
            or conn.connection_id != binding.connection_id
            or not conn.active
            or conn.tenant_id != principal.tenant_id
            or grant is None
            or grant.revoked
            or grant.valid_until <= at
            or grant.tenant_id != principal.tenant_id
            or grant.principal_id != principal.principal_id
            or grant.tool != binding.ref
            or grant.effect
            not in ({binding.effect, "reconcile"} if reconcile else {binding.effect})
            or grant.connection_id != conn.connection_id
            or grant.connection_generation != conn.generation
        ):
            raise ToolRejected(
                "not_authorized", "Connect the permitted account or obtain a current scoped grant."
            )
        if binding.expected_connection is not None and conn != binding.expected_connection:
            raise ToolRejected(
                "connection_changed", "Reconnect the tool under its current account grant."
            )
        return conn, grant

    def discover(
        self, principal: PrincipalContext, *, refs: frozenset[ToolRef] | None = None
    ) -> tuple[ToolDescription, ...]:
        available = []
        for binding in self._bindings.values():
            if refs is not None and binding.ref not in refs:
                continue
            if binding.ref in self._withdrawn or (
                binding.effect == "write" and self._effects is None
            ):
                continue
            try:
                _, grant = self._authorize(principal, binding, self._clock.now())
            except ToolRejected:
                continue
            available.append(
                self._descriptions[binding.ref].model_copy(
                    update={"resource_ids": tuple(sorted(grant.resource_ids))}
                )
            )
        return tuple(available)

    def reauthorize(
        self,
        principal: PrincipalContext,
        request: ToolInvocation,
        *,
        resource_ids: frozenset[str] | None = None,
        result: ToolResult | None = None,
    ) -> None:
        self.current_labels(principal, request, resource_ids=resource_ids, result=result)

    def current_labels(
        self,
        principal: PrincipalContext,
        request: ToolInvocation,
        *,
        resource_ids: frozenset[str] | None = None,
        result: ToolResult | None = None,
    ) -> tuple[AccessLabel, ...]:
        """Recheck saved work visibility through the installed native resource resolver."""
        binding = self._bindings.get(request.tool)
        if binding is None:
            raise PermissionError("The result's native authorization reader is unavailable")
        try:
            connection, grant = self._authorize(
                principal, binding, self._clock.now(), reconcile=binding.effect == "write"
            )
            arguments = binding.input_type.model_validate_json(
                canonical_json(_object(request.arguments_json))
            )
            resources = binding.resolve(
                ToolContext(principal, request.command_id, connection), arguments
            )
            if not resources or any(
                r.resource_id not in grant.resource_ids
                or (resource_ids is not None and r.resource_id not in resource_ids)
                or r.connection_id != connection.connection_id
                or not can_read(r.label, principal)
                for r in resources
            ):
                raise PermissionError("The saved operation's resources are no longer accessible")
            current_labels = [r.label for r in resources]
            if result is not None:
                current_labels.append(result.access)
                if (
                    result.command_id != request.command_id
                    or result.tool != request.tool
                    or result.status != "completed"
                    or result.data_json is None
                    or not can_read(result.access, principal)
                ):
                    raise PermissionError("Saved output does not match its confirmed operation")
                output = binding.output_type.model_validate_json(result.data_json)
                if binding.output_labels is not None:
                    labels = binding.output_labels(
                        ToolContext(principal, request.command_id, connection), arguments, output
                    )
                    if any(
                        not can_read(label, principal)
                        or not label.required_compartments <= result.access.required_compartments
                        for label in labels
                    ):
                        raise PermissionError("Saved output omits its native source restrictions")
                    current_labels.extend(labels)
                if binding.authorize_output is not None and not binding.authorize_output(
                    ToolContext(principal, request.command_id, connection), arguments, output
                ):
                    raise PermissionError("Saved output's native source custody is unavailable")
            return tuple(dict.fromkeys(current_labels))
        except (ToolRejected, ValidationError, ValueError, TypeError):
            raise PermissionError(
                "Current tool/source permission no longer covers this result"
            ) from None

    def result_is_current(
        self,
        principal: PrincipalContext,
        request: ToolInvocation,
        result: ToolResult,
        *,
        resource_ids: frozenset[str] | None = None,
        context_labels: tuple[AccessLabel, ...] | None = None,
        require_source_freshness: bool = False,
        later_work_results: tuple[ToolResult, ...] = (),
        allow_historical_read: bool = False,
    ) -> bool:
        """Check saved authority and, when required, an authoritative source revision."""
        current = self.current_labels(principal, request, result=result, resource_ids=resource_ids)
        if context_labels is not None:
            covered = frozenset().union(*(label.required_compartments for label in context_labels))
            if any(not label.required_compartments <= covered for label in current):
                return False
        binding = self._bindings[request.tool]
        if require_source_freshness and not binding.authoritative_output_currentness:
            return False
        if (
            allow_historical_read
            and not require_source_freshness
            and binding.effect == "read"
            and binding.authorize_output is not None
        ):
            return True
        if binding.output_is_current is None:
            return True
        connection, _ = self._authorize(
            principal, binding, self._clock.now(), reconcile=binding.effect == "write"
        )
        arguments = binding.input_type.model_validate_json(
            canonical_json(_object(request.arguments_json))
        )
        assert result.data_json is not None
        output = binding.output_type.model_validate_json(result.data_json)
        created: list[ArtifactRef] = []
        if isinstance(output, ArtifactIndex) and not require_source_freshness:
            for later in later_work_results:
                writer = self._bindings.get(later.tool)
                if (
                    later.data_json is None
                    or writer is None
                    or later.tool in self._withdrawn
                    or writer.effect != "write"
                    or not issubclass(writer.output_type, ArtifactOutput)
                ):
                    continue
                artifact_output = writer.output_type.model_validate_json(later.data_json)
                assert isinstance(artifact_output, ArtifactOutput)
                created.extend(
                    ref for ref in artifact_output.artifacts if ref.logical_revision == 1
                )
        return binding.output_is_current(
            ToolContext(
                principal, request.command_id, connection, later_created_artifacts=tuple(created)
            ),
            arguments,
            output,
        )

    def invoke(
        self,
        principal: PrincipalContext,
        request: ToolInvocation,
        *,
        reconcile: bool = False,
        input_labels: tuple[AccessLabel, ...] = (),
        pre_dispatch: Callable[[], None] = lambda: None,
        pre_write: Callable[[], None] = lambda: None,
        resource_ids: frozenset[str] | None = None,
        expected_connection: ToolConnection | None = None,
    ) -> ToolResult:
        binding = None if request.tool in self._withdrawn else self._bindings.get(request.tool)
        started_effect = False
        output_phase = False
        retry_after_seconds = None
        try:
            if binding is None:
                raise ToolRejected(
                    "tool_unavailable", "Discover a currently available tool version."
                )
            try:
                conn, _ = self._authorize(
                    principal, binding, self._clock.now(), reconcile=reconcile
                )
            except ToolRejected:
                if expected_connection is not None and (
                    self._connections(binding.connection_id) != expected_connection
                ):
                    raise ToolRejected(
                        "work_write_connection_changed",
                        "Recheck the write account before continuing.",
                    ) from None
                raise
            if expected_connection is not None and conn != expected_connection:
                raise ToolRejected(
                    "work_write_connection_changed", "Recheck the write account before continuing."
                )
            raw = _object(request.arguments_json)
            # JSON mode preserves the registered contract's datetime/tuple wire semantics.
            args = binding.input_type.model_validate_json(canonical_json(raw))
            context = ToolContext(principal, request.command_id, conn)
            resources = binding.resolve(context, args)
            fresh_conn, grant = self._authorize(
                principal, binding, self._clock.now(), reconcile=reconcile
            )
            if request.tool in self._withdrawn:
                raise ToolRejected("tool_unavailable", "Discover a current tool version.")
            if fresh_conn != conn:
                raise ToolRejected(
                    "connection_changed",
                    "Refresh the account identity and prepare the operation again.",
                )
            if not resources:
                raise ToolRejected(
                    "resource_required", "Resolve at least one explicitly scoped resource."
                )
            for resource in resources:
                if resource_ids is not None and resource.resource_id not in resource_ids:
                    raise ToolRejected(
                        "work_scope_denied", "Choose a resource permitted for this work."
                    )
                if (
                    resource.connection_id != conn.connection_id
                    or resource.resource_id not in grant.resource_ids
                    or not can_read(resource.label, principal)
                ):
                    raise ToolRejected(
                        "resource_denied", "Choose a resource covered by the current grant."
                    )
            if any(not can_read(label, principal) for label in input_labels):
                raise ToolRejected("input_denied", "Refresh authorization for the work inputs.")
            inputs = frozenset().union(
                *(r.label.required_compartments for r in resources),
                *(label.required_compartments for label in input_labels),
            )

            def check_dispatch() -> None:
                pre_dispatch()
                if binding.effect == "write" and not reconcile:
                    pre_write()

                def check_disconnect() -> None:
                    if expected_connection is not None and self._disconnected_since(
                        principal,
                        expected_connection.connection_id,
                        expected_connection.generation,
                    ):
                        raise ToolRejected(
                            "write_disconnected_before_send",
                            "The write account was disconnected. Resume to review an exact "
                            "correction.",
                        )

                try:
                    current_conn, current_grant = self._authorize(
                        principal, binding, self._clock.now(), reconcile=reconcile
                    )
                except ToolRejected:
                    check_disconnect()
                    raise
                if current_conn != conn or current_grant != grant:
                    if current_conn != conn:
                        check_disconnect()
                    raise ToolRejected(
                        "authority_changed", "Prepare again under current authority."
                    )
                if request.tool in self._withdrawn or binding.resolve(context, args) != resources:
                    raise ToolRejected("inputs_changed", "Refresh the tool and resource revisions.")

            checked_context = ToolContext(
                principal, request.command_id, conn, check_dispatch, request.corrects_command_id
            )
            sinks = [r for r in resources if r.role in {"target", "destination"}]
            if binding.effect == "write":
                if not sinks:
                    raise ToolRejected(
                        "destination_required", "Resolve the actual write destination."
                    )
                if not reconcile and any(
                    not inputs <= sink.label.required_compartments for sink in sinks
                ):
                    raise ToolRejected(
                        "destination_denied",
                        "Choose a destination whose audience can access all inputs.",
                    )
                if self._effects is None:
                    raise ToolRejected(
                        "execution_unavailable", "A qualified durable effect executor is required."
                    )

                started_effect = True
                if reconcile:
                    readback = self._effects.reconcile(
                        checked_context, binding, args, resources, grant
                    )
                    if isinstance(readback, NotPerformedReadback):
                        self._authorize(principal, binding, self._clock.now(), reconcile=True)
                        return ToolResult(
                            command_id=request.command_id,
                            tool=request.tool,
                            status="rejected",
                            observed_at=self._clock.now(),
                            access=AccessLabel(
                                tenant_id=principal.tenant_id, required_compartments=inputs
                            ),
                            feedback=ToolFeedback(
                                code="effect_not_performed",
                                message="The original action was confirmed not performed. "
                                "Use an explicit linked correction.",
                            ),
                            resources=resources,
                        )
                    if not isinstance(readback, ConfirmedReadback):
                        raise RuntimeError("Action remains uncertain")
                    output = readback.output
                else:
                    output = self._effects.execute(checked_context, binding, args, resources, grant)
            else:
                if reconcile:
                    raise ToolRejected(
                        "invalid_operation", "Only external actions need reconciliation."
                    )
                if sinks:
                    raise ToolRejected(
                        "invalid_read_scope", "A read tool cannot declare a write destination."
                    )
                pre_dispatch()
                output = binding.invoke(checked_context, args)
            output_phase = True
            validated = binding.output_type.model_validate_json(output.model_dump_json())
            if binding.output_labels is not None:
                labels = binding.output_labels(context, args, validated)
                if any(not can_read(label, principal) for label in labels):
                    raise ToolRejected(
                        "output_denied", "Refresh permission for the discovered sources."
                    )
                inputs = inputs.union(*(label.required_compartments for label in labels))
            self._authorize(principal, binding, self._clock.now(), reconcile=reconcile)
            data = validated.model_dump_json()
            if len(data.encode()) > 1_048_576:
                raise ValueError("oversized tool result")
            return ToolResult(
                command_id=request.command_id,
                tool=request.tool,
                status="completed",
                observed_at=self._clock.now(),
                access=AccessLabel(tenant_id=principal.tenant_id, required_compartments=inputs),
                data_json=data,
                resources=resources,
            )
        except ToolRejected as error:
            feedback, uncertain = error.feedback, started_effect and (output_phase or reconcile)
            if binding is not None and binding.effect == "read":
                retry_after_seconds = error.retry_after_seconds
        except ValidationError as error:
            if output_phase or started_effect:
                feedback, uncertain = (
                    ToolFeedback(
                        code="confirmation_invalid",
                        message="Inspect the invalid operation confirmation before retrying.",
                    ),
                    started_effect,
                )
            else:
                fields = tuple(
                    ".".join(map(str, e["loc"])) for e in error.errors(include_input=False)
                )
                feedback, uncertain = (
                    ToolFeedback(
                        code="invalid_arguments",
                        message="Correct the fields using the discovered input schema.",
                        fields=fields,
                    ),
                    False,
                )
        except (ValueError, TypeError, json.JSONDecodeError, RecursionError):
            feedback = ToolFeedback(
                code="uncertain_effect" if started_effect else "invalid_payload",
                message="Reconcile the effect before retrying."
                if started_effect
                else "Supply a valid bounded JSON object and registered input fields.",
            )
            uncertain = started_effect
        except Exception:
            feedback = ToolFeedback(
                code="uncertain_effect" if started_effect else "operation_failed",
                message="Reconcile the effect before retrying."
                if started_effect
                else "Inspect the connection or correct the unconfirmed request.",
            )
            uncertain = started_effect
        observed_at = self._clock.now()
        if retry_after_seconds is not None:
            retry_at = observed_at + timedelta(seconds=retry_after_seconds)
            feedback = ToolFeedback(
                code=feedback.code,
                message=feedback.message,
                fields=feedback.fields,
                retry_not_before=retry_at,
            )
        return ToolResult(
            command_id=request.command_id,
            tool=request.tool,
            status="uncertain" if uncertain else "rejected",
            observed_at=observed_at,
            access=AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=principal.compartments
            ),
            feedback=feedback,
        )
