"Single-operator Goal API host with explicit server-owned authority."

import json
import re
import secrets
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, cast

from pydantic import Field, SecretStr, model_validator

from fyralis.app.capability_request_http import CapabilityRequestHttpApp
from fyralis.app.capability_requests import CapabilityOperationGrant
from fyralis.app.compose import RuntimeApplication
from fyralis.app.goal_declaration_http import GoalDeclarationHttpApp
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.goal_gap_http import GoalGapHttpApp
from fyralis.app.human_contact import ContactPolicy
from fyralis.app.shared_identity_batch import SharedBatchModel, SharedIdentityBatchRunner
from fyralis.foundation import Contract, ObjectId, PrincipalContext, parse_bearer_authorization
from fyralis.semantic_loop import GoalVersion, Role

_TOKEN = re.compile(r"[A-Za-z0-9._~+/-]+=*", re.ASCII)


class GoalHostPolicy(Contract):
    """Trusted operator configuration, never accepted from an HTTP request.

    Compose the runtime with the selected authorizers before mounting its HTTP host.
    Read access alone grants neither human attribution nor inference expenditure.
    """

    principal: PrincipalContext
    company_name: str = "Company"
    actor_object_id: ObjectId | None = None
    capability_provider_object_id: ObjectId | None = None
    capability_roles: frozenset[Role] = frozenset()
    capability_resource_object_ids: frozenset[ObjectId] = frozenset()
    declaration_owner_object_ids: frozenset[ObjectId] = frozenset()
    clarification_owner_object_ids: frozenset[ObjectId] = frozenset()
    human_report_owner_object_ids: frozenset[ObjectId] = frozenset()
    field_observation_owner_object_ids: frozenset[ObjectId] = Field(
        default=frozenset(), exclude_if=lambda value: not value
    )
    human_contact_policy: ContactPolicy | None = None
    refresh_owner_object_ids: frozenset[ObjectId] = frozenset()
    review_owner_object_ids: frozenset[ObjectId] = frozenset()
    consolidate_owner_object_ids: frozenset[ObjectId] = frozenset()
    outcome_owner_object_ids: frozenset[ObjectId] = frozenset()
    outcome_observation_owner_object_ids: frozenset[ObjectId] = frozenset()
    next_owner_object_ids: frozenset[ObjectId] = frozenset()
    next_inquiry_owner_object_ids: frozenset[ObjectId] = frozenset()
    graph_owner_object_ids: frozenset[ObjectId] = frozenset()
    authority_binding_owner_object_ids: frozenset[ObjectId] = frozenset()
    decision_owner_object_ids: frozenset[ObjectId] = frozenset()
    delegation_owner_object_ids: frozenset[ObjectId] = frozenset()
    scenario_owner_object_ids: frozenset[ObjectId] = frozenset()
    product_goal_owner_object_ids: frozenset[ObjectId] = frozenset()

    @model_validator(mode="after")
    def attributed_writes(self) -> "GoalHostPolicy":
        if (
            self.capability_provider_object_id
            or self.declaration_owner_object_ids
            or self.clarification_owner_object_ids
            or self.human_report_owner_object_ids
            or self.field_observation_owner_object_ids
            or self.outcome_observation_owner_object_ids
            or self.graph_owner_object_ids
            or self.authority_binding_owner_object_ids
            or self.decision_owner_object_ids
            or self.delegation_owner_object_ids
            or self.scenario_owner_object_ids
        ) and self.actor_object_id is None:
            raise ValueError("Human write permission requires a trusted actor Person Object ID")
        if self.capability_provider_object_id is None and (
            self.capability_roles or self.capability_resource_object_ids
        ):
            raise ValueError("Capability permissions require an explicit provider")
        if not self.field_observation_owner_object_ids <= self.human_report_owner_object_ids:
            raise ValueError("Field observation assignments require the existing inquiry grant")
        return self

    def capability_operation_authorizer(
        self, principal: PrincipalContext, provider: ObjectId
    ) -> CapabilityOperationGrant | None:
        if (
            principal != self.principal
            or provider != self.capability_provider_object_id
            or self.actor_object_id is None
        ):
            return None
        return CapabilityOperationGrant(
            actor_object_id=self.actor_object_id,
            required_compartments=self.principal.compartments,
            roles=self.capability_roles,
            resource_object_ids=self.capability_resource_object_ids,
        )

    def _grant(
        self,
        principal: PrincipalContext,
        owner: ObjectId,
        allowed: frozenset[ObjectId],
    ) -> GoalDeclarationGrant | None:
        if principal != self.principal or owner not in allowed or self.actor_object_id is None:
            return None
        return GoalDeclarationGrant(
            actor_object_id=self.actor_object_id,
            required_compartments=self.principal.compartments,
        )

    def declaration_authorizer(
        self, principal: PrincipalContext, owner: ObjectId
    ) -> GoalDeclarationGrant | None:
        return self._grant(principal, owner, self.declaration_owner_object_ids)

    def human_inquiry_authorizer(
        self, principal: PrincipalContext, owner: ObjectId
    ) -> GoalDeclarationGrant | None:
        grant = self._grant(principal, owner, self.human_report_owner_object_ids)
        if grant and owner in self.field_observation_owner_object_ids:
            return grant.model_copy(update={"may_assign_field_observation": True})
        return grant

    def clarification_authorizer(
        self, principal: PrincipalContext, owner: ObjectId
    ) -> GoalDeclarationGrant | None:
        return self._grant(
            principal,
            owner,
            self.clarification_owner_object_ids | self.human_report_owner_object_ids,
        )

    def gap_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == self.principal.tenant_id
            and goal.owner_object_id in self.refresh_owner_object_ids
        )

    def outcome_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.outcome_owner_object_ids
        )

    def outcome_observation_authorizer(
        self, principal: PrincipalContext, owner: ObjectId
    ) -> GoalDeclarationGrant | None:
        return self._grant(principal, owner, self.outcome_observation_owner_object_ids)

    def next_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.next_owner_object_ids
        )

    def next_inquiry_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.next_inquiry_owner_object_ids
        )

    def worker_authorizer(self, principal: PrincipalContext) -> bool:
        return principal == self.principal and bool(self.refresh_owner_object_ids)

    def review_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.review_owner_object_ids
            and goal.owner_object_id in self.refresh_owner_object_ids
        )

    def consolidation_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            self.review_authorizer(principal, goal)
            and goal.owner_object_id in self.consolidate_owner_object_ids
        )

    def product_goal_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.product_goal_owner_object_ids
        )

    def graph_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.graph_owner_object_ids
        )

    def authority_binding_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.authority_binding_owner_object_ids
        )

    def decision_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.decision_owner_object_ids
        )

    def delegation_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.delegation_owner_object_ids
        )

    def scenario_authorizer(self, principal: PrincipalContext, goal: GoalVersion) -> bool:
        return (
            principal == self.principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id in self.scenario_owner_object_ids
        )


class GoalApiHttpApp:
    """Mount existing Goal adapters using one bearer-authenticated operator scope.

    The caller composes runtime permissions with the supplied policy's authorizers.
    This host provides no cookies, public login, scheduler, or provider invocation at
    startup. The operator supplies a randomly generated secret outside configuration
    JSON; remote deployment must provide TLS. Human services validate that the actor
    is a currently accessible canonical Person when a write is actually requested.
    """

    def __init__(
        self,
        runtime: RuntimeApplication,
        *,
        bearer_secret: SecretStr,
        policy: GoalHostPolicy,
    ) -> None:
        token = bearer_secret.get_secret_value()
        if _TOKEN.fullmatch(token) is None or len(token.encode("ascii")) < 32:
            raise ValueError("Bearer secret must be a valid token meeting the minimum byte length")
        self._secret = bearer_secret
        self._policy = policy
        self._declaration = GoalDeclarationHttpApp(
            runtime.goal_declarations, authenticate=self._authenticate
        )
        self._gap = GoalGapHttpApp(
            runtime.goal_gaps,
            authenticate=self._authenticate,
            clarifications=runtime.goal_clarifications,
            declarations=runtime.goal_declarations,
            next_service=runtime.goal_next,
            outcomes=runtime.goal_outcomes,
        )
        self._requests = None
        if policy.capability_provider_object_id is not None:
            model = (
                runtime.scientific_learning_loop._model
                if runtime.scientific_learning_loop
                else None
            )
            native_intake = runtime.identities is not None and (
                callable(getattr(model, "propose_atomic_joint_batch", None))
                or callable(getattr(model, "reconcile_identity_batch", None))
            )
            self._requests = CapabilityRequestHttpApp(
                runtime.capability_requests,
                authenticate=self._authenticate,
                work=runtime.capability_request_work,
                runner_factory=(
                    lambda: SharedIdentityBatchRunner(
                        runtime, cast(SharedBatchModel, model), runtime.config
                    )
                )
                if native_intake
                else None,
            )

    def _authenticate(self, headers: Mapping[str, str]) -> PrincipalContext | None:
        token = parse_bearer_authorization(headers.get("authorization", ""))
        if token is None:
            return None
        if not secrets.compare_digest(
            token.encode("ascii"), self._secret.get_secret_value().encode("ascii")
        ):
            return None
        return self._policy.principal

    def authenticate(self, headers: Mapping[str, str]) -> PrincipalContext | None:
        "Expose the host's server-owned authentication to an outer product transport."
        return self._authenticate(headers)

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] == "lifespan":
            while True:
                message = await receive()
                if message["type"] == "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                elif message["type"] == "lifespan.shutdown":
                    await send({"type": "lifespan.shutdown.complete"})
                    return
                else:
                    raise ValueError("Unexpected ASGI lifespan event")
        if scope["type"] != "http":
            raise ValueError("Goal API host supports HTTP and lifespan only")
        authorization = [
            value.decode("latin-1")
            for key, value in scope.get("headers", ())
            if key.lower() == b"authorization"
        ]
        if (
            len(authorization) != 1
            or self._authenticate({"authorization": authorization[0]}) is None
        ):
            await self._error(send, 401, "authentication_required")
            return
        path = str(scope.get("path", ""))
        if path == "/capabilities" or path.startswith("/capability-requests"):
            if self._requests is None:
                await self._error(send, 403, "capability_request_denied")
            else:
                await self._requests(scope, receive, send)
        elif path == "/goals":
            await self._declaration(scope, receive, send)
        elif path.startswith("/goals/"):
            await self._gap(scope, receive, send)
        else:
            await self._error(send, 404, "not_found")

    @staticmethod
    async def _error(
        send: Callable[[dict[str, Any]], Awaitable[None]], status: int, code: str
    ) -> None:
        body = json.dumps({"error": code}, separators=(",", ":")).encode()
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ]
        if status == 401:
            headers.append((b"www-authenticate", b"Bearer"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})
