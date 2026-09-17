"""Authorized commands for explicit, Evidence-grounded Goal authority."""

from collections.abc import Callable
from typing import Annotated
from uuid import uuid4

from pydantic import Field

from fyralis.foundation import Contract, PrincipalContext, RunId
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    AuthorityBinding,
    AuthorityBindingVersion,
    GoalVersion,
    PostgresAuthorityBindingStore,
    PostgresGoalStore,
)


class AuthorityBindingDenied(PermissionError):
    pass


class AuthorityBindingWriteRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=0)]
    binding: AuthorityBinding


AuthorityBindingAuthorizer = Callable[[PrincipalContext, GoalVersion], bool]


class AuthorityBindingService:
    """Writes explicit human authority after every scoped Goal is authorized."""

    def __init__(
        self,
        *,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        store: PostgresAuthorityBindingStore,
        authorizer: AuthorityBindingAuthorizer | None = None,
    ) -> None:
        self._retrieval = retrieval
        self._goals = goals
        self._store = store
        self._authorizer = authorizer

    def write(
        self, principal: PrincipalContext, request: AuthorityBindingWriteRequest
    ) -> AuthorityBindingVersion:
        snapshot = self._retrieval.bootstrap(
            principal.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("authority-binding:" + uuid4().hex),
                question="Record explicit authority for a Goal-scoped product action.",
            ),
        ).snapshot
        self._authorized_goals(principal, snapshot, request.binding.target_goal_ids)
        return self._store.write(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            binding=request.binding,
            expected_version=request.expected_version,
        )

    def _authorized_goals(
        self,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal_ids: tuple[str, ...],
    ) -> None:
        visible: list[GoalVersion] = []
        for start in range(0, len(goal_ids), 32):
            page = goal_ids[start : start + 32]
            selected = self._goals.load(
                principal.tenant_id,
                principal,
                snapshot,
                goal_ids=page,
                limit=len(page),
            )
            visible.extend(selected.goals)
        if {goal.goal_id for goal in visible} != set(goal_ids):
            raise AuthorityBindingDenied("Authority targets are absent or inaccessible")
        if self._authorizer is None or any(
            not self._authorizer(principal, goal) for goal in visible
        ):
            raise AuthorityBindingDenied("Authority binding command is not authorized")


__all__ = [
    "AuthorityBindingAuthorizer",
    "AuthorityBindingDenied",
    "AuthorityBindingService",
    "AuthorityBindingWriteRequest",
]
