"""Authorized proposal, acceptance, revocation, and reading of bounded Delegations."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any
from uuid import uuid4

from pydantic import Field

from fyralis.foundation import Clock, Contract, ObjectId, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    AuthorityScope,
    Delegation,
    DelegationVersion,
    GoalVersion,
    PostgresAuthorityBindingStore,
    PostgresDelegationStore,
    PostgresGoalStore,
)


class DelegationDenied(PermissionError):
    pass


class DelegationProposalRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=0)]
    delegation_id: Annotated[str, Field(min_length=1, max_length=200)]
    parent_binding_id: Annotated[str, Field(min_length=1, max_length=200)]
    delegate_object_id: ObjectId
    scope: AuthorityScope
    target_goal_ids: Annotated[tuple[str, ...], Field(min_length=1, max_length=32)]
    rationale: Annotated[str, Field(min_length=1, max_length=2000)]
    valid_from: datetime | None = None
    valid_to: datetime | None = None


class DelegationTransitionRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=1)]


class DelegationList(Contract):
    items: tuple[DelegationVersion, ...]


DelegationAuthorizer = Callable[[PrincipalContext, GoalVersion], bool]


class DelegationService:
    def __init__(
        self,
        *,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        authorities: PostgresAuthorityBindingStore,
        delegations: PostgresDelegationStore,
        authorizer: DelegationAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._retrieval, self._goals = retrieval, goals
        self._authorities, self._delegations = authorities, delegations
        self._authorizer, self._clock = authorizer, clock or SystemClock()

    def propose(
        self,
        principal: PrincipalContext,
        request: DelegationProposalRequest,
        *,
        actor_object_id: ObjectId,
    ) -> DelegationVersion:
        snapshot = self._snapshot(principal)
        parent = self._authorities.current(
            principal.tenant_id,
            principal,
            snapshot,
            binding_id=request.parent_binding_id,
        )
        if parent is None or parent.subject_object_id != actor_object_id:
            raise DelegationDenied("Actor does not own the parent authority")
        self._authorize(principal, snapshot, request.target_goal_ids)
        delegation = Delegation(
            delegation_id=request.delegation_id,
            parent_binding_id=request.parent_binding_id,
            delegator_object_id=actor_object_id,
            delegate_object_id=request.delegate_object_id,
            scope=request.scope,
            target_goal_ids=request.target_goal_ids,
            rationale=request.rationale,
            valid_from=request.valid_from,
            valid_to=request.valid_to,
        )
        return self._delegations.propose(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            delegation=delegation,
            parent=parent,
            at=self._clock.now(),
            expected_version=request.expected_version,
        )

    def list(self, principal: PrincipalContext, *, actor_object_id: ObjectId) -> DelegationList:
        snapshot = self._snapshot(principal)
        return DelegationList(
            items=self._delegations.list(
                principal.tenant_id,
                principal,
                snapshot,
                actor_object_id=actor_object_id,
            )
        )

    def allowed_actions(
        self,
        principal: PrincipalContext,
        delegation: DelegationVersion,
        *,
        actor_object_id: ObjectId,
    ) -> tuple[str, ...]:
        snapshot = self._snapshot(principal)
        try:
            self._authorize(principal, snapshot, delegation.target_goal_ids)
        except DelegationDenied:
            return ()
        parent = self._authorities.current(
            principal.tenant_id, principal, snapshot, binding_id=delegation.parent_binding_id
        )
        if parent is None:
            return ()
        return self._delegations.allowed_actions(
            principal.tenant_id,
            principal,
            snapshot,
            delegation,
            parent=parent,
            actor_object_id=actor_object_id,
            at=self._clock.now(),
        )

    def display_metadata(
        self,
        principal: PrincipalContext,
        delegation: DelegationVersion,
    ) -> dict[str, Any]:
        snapshot = self._retrieval.freeze_snapshot(
            principal.tenant_id, principal, RunId("delegation-labels:" + uuid4().hex)
        )
        return self._delegations.display_metadata(
            principal.tenant_id, principal, snapshot, delegation
        )

    def accept(
        self,
        principal: PrincipalContext,
        delegation_id: str,
        request: DelegationTransitionRequest,
        *,
        actor_object_id: ObjectId,
    ) -> DelegationVersion:
        return self._transition(
            principal, delegation_id, request, actor_object_id=actor_object_id, action="accept"
        )

    def revoke(
        self,
        principal: PrincipalContext,
        delegation_id: str,
        request: DelegationTransitionRequest,
        *,
        actor_object_id: ObjectId,
    ) -> DelegationVersion:
        return self._transition(
            principal, delegation_id, request, actor_object_id=actor_object_id, action="revoke"
        )

    def _transition(
        self,
        principal: PrincipalContext,
        delegation_id: str,
        request: DelegationTransitionRequest,
        *,
        actor_object_id: ObjectId,
        action: str,
    ) -> DelegationVersion:
        snapshot = self._snapshot(principal)
        delegation = self._delegations.current(
            principal.tenant_id, principal, snapshot, delegation_id=delegation_id
        )
        if delegation is None:
            raise DelegationDenied("Delegation is absent or inaccessible")
        parent = self._authorities.current(
            principal.tenant_id,
            principal,
            snapshot,
            binding_id=delegation.parent_binding_id,
        )
        if parent is None:
            raise DelegationDenied("Parent authority is absent or inaccessible")
        self._authorize(principal, snapshot, delegation.target_goal_ids)
        return self._delegations.transition(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            delegation_id=delegation_id,
            action="accept" if action == "accept" else "revoke",
            actor_object_id=actor_object_id,
            parent=parent,
            at=self._clock.now(),
            expected_version=request.expected_version,
        )

    def _authorize(
        self, principal: PrincipalContext, snapshot: RetrievalSnapshot, goal_ids: tuple[str, ...]
    ) -> None:
        goals = self._goals.load(
            principal.tenant_id, principal, snapshot, goal_ids=goal_ids, limit=len(goal_ids)
        )
        if (
            {goal.goal_id for goal in goals.goals} != set(goal_ids)
            or any(goal.status != "active" or goal.standing != "declared" for goal in goals.goals)
            or self._authorizer is None
            or any(not self._authorizer(principal, goal) for goal in goals.goals)
        ):
            raise DelegationDenied("Delegation Goals are absent, inaccessible, or unauthorized")

    def _snapshot(self, principal: PrincipalContext) -> RetrievalSnapshot:
        return self._retrieval.bootstrap(
            principal.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("delegation:" + uuid4().hex),
                question="Read or update an explicit Delegation.",
            ),
        ).snapshot


__all__ = [
    "DelegationAuthorizer",
    "DelegationDenied",
    "DelegationList",
    "DelegationProposalRequest",
    "DelegationService",
    "DelegationTransitionRequest",
]
