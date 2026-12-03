"""Authorized Decision commands and the actor-specific Waiting-on-You projection."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any, cast
from uuid import uuid4

from psycopg import Connection
from pydantic import Field

from fyralis.foundation import Clock, Contract, ObjectId, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    AuthorityBindingVersion,
    Decision,
    DecisionVersion,
    GoalVersion,
    PostgresAuthorityBindingStore,
    PostgresDecisionStore,
    PostgresDelegationStore,
    PostgresGoalStore,
    WaitingOnUserItem,
    decision_scope,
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

    def create_in_transaction(
        self,
        connection: Connection[Any],
        principal: PrincipalContext,
        request: DecisionWriteRequest,
        *,
        expected_authority_version: int,
    ) -> DecisionVersion:
        """Next acceptance and its governed request commit or roll back together."""

        @contextmanager
        def borrowed() -> Iterator[Connection[Any]]:
            yield connection

        borrowed_factory = cast(Any, borrowed)
        service = DecisionService(
            retrieval=PostgresRetrieval(borrowed_factory, in_write_transaction=lambda: True),
            goals=PostgresGoalStore(borrowed_factory),
            authorities=PostgresAuthorityBindingStore(borrowed_factory),
            decisions=PostgresDecisionStore(borrowed_factory),
            delegations=PostgresDelegationStore(borrowed_factory),
            authorizer=self._authorizer,
            clock=self._clock,
        )
        authorities = service.available_authorities(principal, request.decision.related_goal_ids[0])
        if not any(
            a.binding_id == request.decision.authority_binding_id
            and a.version == expected_authority_version
            for a in authorities
        ):
            raise DecisionDenied("Decision authority changed since the recommendation")
        return service.create(principal, request)

    def available_authorities(
        self, principal: PrincipalContext, goal_id: str
    ) -> tuple[AuthorityBindingVersion, ...]:
        snapshot = self._snapshot(principal)
        if not self._goals_authorized(principal, snapshot, (goal_id,)):
            return ()
        return tuple(
            authority
            for authority in self._authorities.active_for_goal(
                principal.tenant_id, principal, snapshot, goal_id=goal_id, at=self._clock.now()
            )
            if decision_scope(authority.scope) is not None
        )

    def committed_for_goal(
        self, principal: PrincipalContext, goal_id: str
    ) -> tuple[DecisionVersion, ...]:
        snapshot = self._retrieval.freeze_snapshot(
            principal.tenant_id, principal, RunId("decision-read:" + uuid4().hex)
        )
        if not self._goals_authorized(principal, snapshot, (goal_id,), require_active=False):
            return ()
        return self._decisions.committed_for_goal(
            principal.tenant_id, principal, snapshot, goal_id=goal_id
        )

    def committed_updates_for_goal(
        self, principal: PrincipalContext, goal_id: str
    ) -> tuple[dict[str, Any], ...]:
        return tuple(
            {
                "decision_id": item.decision_id,
                "question": item.question,
                "chosen_option_id": item.chosen_option_id,
                "choice": next(
                    option.description
                    for option in item.options
                    if option.option_id == item.chosen_option_id
                ),
                "committed_at": item.committed_at.isoformat() if item.committed_at else None,
                "evidence_id": self._decisions.feedback_evidence_id(principal, item),
            }
            for item in self.committed_for_goal(principal, goal_id)
        )

    def get(self, principal: PrincipalContext, decision_id: str) -> DecisionVersion:
        snapshot = self._snapshot(principal)
        decision = self._decisions.current(
            principal.tenant_id, principal, snapshot, decision_id=decision_id
        )
        if decision is None or not self._goals_authorized(
            principal, snapshot, decision.related_goal_ids, require_active=False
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

    def choice_is_current(
        self, principal: PrincipalContext, decision: DecisionVersion, authority_version: int
    ) -> bool:
        """Recheck a committed action decision immediately before its guarded effect."""
        snapshot = self._snapshot(principal)
        self._authorize_goals(principal, snapshot, decision.related_goal_ids)
        current = self._decisions.current(
            principal.tenant_id, principal, snapshot, decision_id=decision.decision_id
        )
        authority = self._authorities.current(
            principal.tenant_id, principal, snapshot, binding_id=decision.authority_binding_id
        )
        if current != decision or decision.status != "committed" or authority is None:
            return False
        if (
            authority.version != authority_version
            or decision.required_scope != authority.scope
            or decision.authority_binding_version not in {None, authority.version}
        ):
            return False
        from fyralis.semantic_loop.authority import authority_is_active

        if (
            decision.committed_by is None
            or not authority_is_active(authority, at=self._clock.now())
            or not set(decision.related_goal_ids) <= set(authority.target_goal_ids)
        ):
            return False
        if authority.subject_object_id == decision.committed_by:
            return True
        delegation = self._delegations.accepted_for_parent(
            principal.tenant_id,
            principal,
            snapshot,
            parent=authority,
            actor_object_id=decision.committed_by,
            required_goal_ids=decision.related_goal_ids,
            at=self._clock.now(),
        )
        return (
            delegation is not None
            and delegation.delegation_id == decision.committed_via_delegation_id
            and delegation.scope == decision.required_scope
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
        # Decision commands already name their exact goals, authority and source closure.
        # Freeze authorization cutoffs without acquiring unrelated company context or starting
        # parallel reads on a borrowed acceptance transaction.
        return self._retrieval.freeze_snapshot(
            principal.tenant_id, principal, RunId("decision:" + uuid4().hex)
        )

    def _authorize_goals(
        self, principal: PrincipalContext, snapshot: RetrievalSnapshot, goal_ids: tuple[str, ...]
    ) -> None:
        if not self._goals_authorized(principal, snapshot, goal_ids):
            raise DecisionDenied("Decision Goals are absent, inaccessible, or unauthorized")

    def _goals_authorized(
        self,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal_ids: tuple[str, ...],
        *,
        require_active: bool = True,
    ) -> bool:
        selected = self._goals.load(
            principal.tenant_id, principal, snapshot, goal_ids=goal_ids, limit=len(goal_ids)
        )
        return (
            {item.goal_id for item in selected.goals} == set(goal_ids)
            and (
                not require_active
                or all(
                    item.status == "active" and item.standing == "declared"
                    for item in selected.goals
                )
            )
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
