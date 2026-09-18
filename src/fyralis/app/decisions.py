"""Authorized Decision commands and the actor-specific Waiting-on-You projection."""

from collections.abc import Callable
from typing import Annotated
from uuid import uuid4

from pydantic import Field

from fyralis.foundation import Clock, Contract, ObjectId, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    Decision,
    DecisionVersion,
    GoalVersion,
    PostgresAuthorityBindingStore,
    PostgresDecisionStore,
    PostgresDelegationStore,
    PostgresGoalStore,
    WaitingOnUserItem,
    waiting_on_user,
)


class DecisionDenied(PermissionError):
    pass


class DecisionWriteRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=0)]
    decision: Decision


class DecisionCommitRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=1)]
    chosen_option_id: Annotated[str, Field(min_length=1, max_length=200)]


class WaitingOnUserQueue(Contract):
    items: tuple[WaitingOnUserItem, ...]


DecisionAuthorizer = Callable[[PrincipalContext, GoalVersion], bool]


class DecisionService:
    def __init__(
        self,
        *,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        authorities: PostgresAuthorityBindingStore,
        decisions: PostgresDecisionStore,
        delegations: PostgresDelegationStore,
        authorizer: DecisionAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._retrieval, self._goals = retrieval, goals
        self._authorities, self._decisions, self._delegations = authorities, decisions, delegations
        self._authorizer, self._clock = authorizer, clock or SystemClock()

    def create(self, principal: PrincipalContext, request: DecisionWriteRequest) -> DecisionVersion:
        decision = request.decision
        if decision.status != "open":
            raise DecisionDenied("Only open Decisions may be created")
        snapshot = self._snapshot(principal)
        self._authorize_goals(principal, snapshot, decision.related_goal_ids)
        authority = self._authorities.current(
            principal.tenant_id,
            principal,
            snapshot,
            binding_id=decision.authority_binding_id,
        )
        at = self._clock.now()
        if authority is None or waiting_on_user(decision, authority, created_at=at) is None:
            raise DecisionDenied("Decision has no active matching authority")
        return self._decisions.write(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            decision=decision,
            authority=authority,
            at=at,
            expected_version=request.expected_version,
        )

    def get(self, principal: PrincipalContext, decision_id: str) -> DecisionVersion:
        snapshot = self._snapshot(principal)
        decision = self._decisions.current(
            principal.tenant_id, principal, snapshot, decision_id=decision_id
        )
        if decision is None or not self._goals_authorized(
            principal, snapshot, decision.related_goal_ids
        ):
            raise DecisionDenied("Decision is absent or inaccessible")
        return decision

    def commit(
        self,
        principal: PrincipalContext,
        decision_id: str,
        request: DecisionCommitRequest,
        *,
        actor_object_id: ObjectId,
    ) -> DecisionVersion:
        snapshot = self._snapshot(principal)
        decision = self._decisions.current(
            principal.tenant_id, principal, snapshot, decision_id=decision_id
        )
        if decision is None:
            raise DecisionDenied("Decision is absent or inaccessible")
        self._authorize_goals(principal, snapshot, decision.related_goal_ids)
        authority = self._authorities.current(
            principal.tenant_id,
            principal,
            snapshot,
            binding_id=decision.authority_binding_id,
        )
        if authority is None:
            raise DecisionDenied("Actor lacks current Decision authority")
        delegation = None
        if authority.subject_object_id != actor_object_id:
            delegation = self._delegations.accepted_for_parent(
                principal.tenant_id,
                principal,
                snapshot,
                parent=authority,
                actor_object_id=actor_object_id,
                required_goal_ids=decision.related_goal_ids,
                at=self._clock.now(),
            )
            if delegation is None or delegation.scope != decision.required_scope:
                raise DecisionDenied("Actor lacks current Decision authority")
        return self._decisions.commit(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            decision_id=decision_id,
            chosen_option_id=request.chosen_option_id,
            actor_object_id=actor_object_id,
            authority=authority,
            delegation=delegation,
            at=self._clock.now(),
            expected_version=request.expected_version,
        )

    def waiting_on_you(
        self, principal: PrincipalContext, *, actor_object_id: ObjectId
    ) -> WaitingOnUserQueue:
        snapshot = self._snapshot(principal)
        at = self._clock.now()
        items: list[WaitingOnUserItem] = []
        for decision in self._decisions.open(principal.tenant_id, principal, snapshot):
            if not self._goals_authorized(principal, snapshot, decision.related_goal_ids):
                continue
            authority = self._authorities.current(
                principal.tenant_id,
                principal,
                snapshot,
                binding_id=decision.authority_binding_id,
            )
            if authority is None:
                continue
            effective = authority
            if authority.subject_object_id != actor_object_id:
                delegation = self._delegations.accepted_for_parent(
                    principal.tenant_id,
                    principal,
                    snapshot,
                    parent=authority,
                    actor_object_id=actor_object_id,
                    required_goal_ids=decision.related_goal_ids,
                    at=at,
                )
                if delegation is None or delegation.scope != decision.required_scope:
                    continue
                effective = authority.model_copy(
                    update={
                        "subject_object_id": actor_object_id,
                        "target_goal_ids": delegation.target_goal_ids,
                    }
                )
            item = waiting_on_user(decision, effective, created_at=at)
            if item is not None:
                items.append(item.model_copy(update={"created_at": decision.created_at}))
        return WaitingOnUserQueue(items=tuple(items))

    def _snapshot(self, principal: PrincipalContext) -> RetrievalSnapshot:
        return self._retrieval.bootstrap(
            principal.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("decision:" + uuid4().hex),
                question="Read or update an explicit Decision.",
            ),
        ).snapshot

    def _authorize_goals(
        self, principal: PrincipalContext, snapshot: RetrievalSnapshot, goal_ids: tuple[str, ...]
    ) -> None:
        if not self._goals_authorized(principal, snapshot, goal_ids):
            raise DecisionDenied("Decision Goals are absent, inaccessible, or unauthorized")

    def _goals_authorized(
        self, principal: PrincipalContext, snapshot: RetrievalSnapshot, goal_ids: tuple[str, ...]
    ) -> bool:
        selected = self._goals.load(
            principal.tenant_id, principal, snapshot, goal_ids=goal_ids, limit=len(goal_ids)
        )
        return (
            {item.goal_id for item in selected.goals} == set(goal_ids)
            and all(item.status == "active" for item in selected.goals)
            and self._authorizer is not None
            and all(self._authorizer(principal, item) for item in selected.goals)
        )


__all__ = [
    "DecisionAuthorizer",
    "DecisionCommitRequest",
    "DecisionDenied",
    "DecisionService",
    "DecisionWriteRequest",
    "WaitingOnUserQueue",
]
