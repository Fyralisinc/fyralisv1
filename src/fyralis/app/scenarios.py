"""Authorized product commands and reads for hypothetical Route scenarios."""

from collections.abc import Callable
from typing import Annotated, Any, Protocol
from uuid import uuid4

from pydantic import Field

from fyralis.app.goal_gaps import GoalGapRead
from fyralis.foundation import Clock, Contract, ObjectId, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    GoalVersion,
    PostgresGoalStore,
    PostgresScenarioStore,
    Scenario,
    ScenarioComparison,
    ScenarioRouteChange,
    ScenarioVersion,
)


class ScenarioDenied(PermissionError):
    pass


class ScenarioWriteRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=0)]
    scenario_id: Annotated[str, Field(min_length=1, max_length=200)]
    title: Annotated[str, Field(min_length=1, max_length=500)]
    description: Annotated[str, Field(min_length=1, max_length=4000)]
    route_changes: Annotated[tuple[ScenarioRouteChange, ...], Field(min_length=1, max_length=32)]


class ScenarioTransitionRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=1)]


class ScenarioGoalImpact(Contract):
    goal_id: str
    gap: GoalGapRead


class ScenarioComparisonView(Contract):
    comparison: ScenarioComparison
    impacts: tuple[ScenarioGoalImpact, ...]


class _GoalGaps(Protocol):
    def get(self, principal: PrincipalContext, goal_id: str) -> Any: ...


ScenarioAuthorizer = Callable[[PrincipalContext, GoalVersion], bool]


class ScenarioService:
    def __init__(
        self,
        *,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        gaps: _GoalGaps,
        scenarios: PostgresScenarioStore,
        authorizer: ScenarioAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._retrieval, self._goals, self._gaps = retrieval, goals, gaps
        self._scenarios, self._authorizer = scenarios, authorizer
        self._clock = clock or SystemClock()

    def write(
        self,
        principal: PrincipalContext,
        request: ScenarioWriteRequest,
        *,
        actor_object_id: ObjectId,
    ) -> ScenarioVersion:
        if request.expected_version:
            current = self.get(principal, request.scenario_id)
            if current.creator_object_id != actor_object_id:
                raise ScenarioDenied("Scenario is owned by another actor")
        scenario = Scenario(
            scenario_id=request.scenario_id,
            creator_object_id=actor_object_id,
            title=request.title,
            description=request.description,
            route_changes=request.route_changes,
        )
        snapshot = self._snapshot(principal)
        self._authorize(principal, snapshot, self._goal_ids(scenario))
        return self._scenarios.write(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            scenario=scenario,
            expected_version=request.expected_version,
        )

    def list(self, principal: PrincipalContext) -> tuple[ScenarioVersion, ...]:
        snapshot = self._snapshot(principal)
        return tuple(
            scenario
            for scenario in self._scenarios.list(principal.tenant_id, principal, snapshot)
            if self._authorized(principal, snapshot, self._goal_ids(scenario))
        )

    def get(self, principal: PrincipalContext, scenario_id: str) -> ScenarioVersion:
        snapshot = self._snapshot(principal)
        scenario = self._scenarios.current(
            principal.tenant_id, principal, snapshot, scenario_id=scenario_id
        )
        if scenario is None or not self._authorized(principal, snapshot, self._goal_ids(scenario)):
            raise ScenarioDenied("Scenario is absent or inaccessible")
        return scenario

    def compare(self, principal: PrincipalContext, scenario_id: str) -> ScenarioComparisonView:
        snapshot = self._snapshot(principal)
        comparison = self._scenarios.compare(
            principal.tenant_id, principal, snapshot, scenario_id=scenario_id
        )
        affected = tuple(
            dict.fromkeys(
                (
                    *comparison.affected_goal_ids,
                    *(
                        goal_id
                        for change in comparison.routes
                        if change.current is not None
                        for goal_id in (
                            change.current.parent_goal_id,
                            *change.current.requirement_goal_ids,
                        )
                    ),
                )
            )
        )
        comparison = comparison.model_copy(update={"affected_goal_ids": affected})
        self._authorize(principal, snapshot, comparison.affected_goal_ids)
        return ScenarioComparisonView(
            comparison=comparison,
            impacts=tuple(
                ScenarioGoalImpact(
                    goal_id=goal_id, gap=self._gaps.get(principal, goal_id).current_gap
                )
                for goal_id in comparison.affected_goal_ids
            ),
        )

    def allowed_actions(
        self,
        principal: PrincipalContext,
        scenario: ScenarioVersion,
        *,
        actor_object_id: ObjectId | None,
    ) -> tuple[str, ...]:
        """Describe current commands using the same ownership and base-version rules."""
        if scenario.status != "draft" or scenario.creator_object_id != actor_object_id:
            return ()
        snapshot = self._snapshot(principal)
        if not self._authorized(principal, snapshot, self._goal_ids(scenario)):
            return ()
        comparison = self._scenarios.compare(
            principal.tenant_id, principal, snapshot, scenario_id=scenario.scenario_id
        )
        fresh = comparison.scenario.version == scenario.version and all(
            item.expected_version == (item.current.version if item.current is not None else 0)
            for item in comparison.routes
        )
        return ("accept", "reject") if fresh else ("reject",)

    def display_metadata(
        self,
        principal: PrincipalContext,
        scenario: ScenarioVersion,
        *,
        additional_goal_ids: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        snapshot = self._retrieval.freeze_snapshot(
            principal.tenant_id, principal, RunId("scenario-labels:" + uuid4().hex)
        )
        goal_ids = tuple(dict.fromkeys((*self._goal_ids(scenario), *additional_goal_ids)))
        self._authorize(principal, snapshot, goal_ids)
        titles = {}
        for start in range(0, len(goal_ids), 32):
            page = goal_ids[start : start + 32]
            selected = self._goals.load(
                principal.tenant_id, principal, snapshot, goal_ids=page, limit=len(page)
            )
            titles.update({goal.goal_id: goal.desired_state for goal in selected.goals})
        if set(titles) != set(goal_ids):
            raise ScenarioDenied("Scenario Goals are absent or inaccessible")
        return {"target_goals": [{"goal_id": gid, "title": titles[gid]} for gid in goal_ids]}

    def accept(
        self,
        principal: PrincipalContext,
        scenario_id: str,
        request: ScenarioTransitionRequest,
        *,
        actor_object_id: ObjectId,
    ) -> ScenarioVersion:
        scenario, snapshot = self._owned(principal, scenario_id, actor_object_id)
        return self._scenarios.accept(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            scenario_id=scenario.scenario_id,
            expected_version=request.expected_version,
            at=self._clock.now(),
        )

    def reject(
        self,
        principal: PrincipalContext,
        scenario_id: str,
        request: ScenarioTransitionRequest,
        *,
        actor_object_id: ObjectId,
    ) -> ScenarioVersion:
        scenario, snapshot = self._owned(principal, scenario_id, actor_object_id)
        return self._scenarios.reject(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            scenario_id=scenario.scenario_id,
            expected_version=request.expected_version,
            at=self._clock.now(),
        )

    def _owned(
        self, principal: PrincipalContext, scenario_id: str, actor_object_id: ObjectId
    ) -> tuple[ScenarioVersion, RetrievalSnapshot]:
        snapshot = self._snapshot(principal)
        scenario = self._scenarios.current(
            principal.tenant_id, principal, snapshot, scenario_id=scenario_id
        )
        if scenario is None or scenario.creator_object_id != actor_object_id:
            raise ScenarioDenied("Scenario is absent or owned by another actor")
        self._authorize(principal, snapshot, self._goal_ids(scenario))
        return scenario, snapshot

    def _authorize(
        self, principal: PrincipalContext, snapshot: RetrievalSnapshot, goal_ids: tuple[str, ...]
    ) -> None:
        if not self._authorized(principal, snapshot, goal_ids):
            raise ScenarioDenied("Scenario Goals are absent, inaccessible, or unauthorized")

    def _authorized(
        self, principal: PrincipalContext, snapshot: RetrievalSnapshot, goal_ids: tuple[str, ...]
    ) -> bool:
        goals: list[GoalVersion] = []
        for start in range(0, len(goal_ids), 32):
            page = goal_ids[start : start + 32]
            selected = self._goals.load(
                principal.tenant_id, principal, snapshot, goal_ids=page, limit=len(page)
            )
            goals.extend(selected.goals)
        return (
            {goal.goal_id for goal in goals} == set(goal_ids)
            and all(goal.status == "active" for goal in goals)
            and self._authorizer is not None
            and all(self._authorizer(principal, goal) for goal in goals)
        )

    def _snapshot(self, principal: PrincipalContext) -> RetrievalSnapshot:
        return self._retrieval.bootstrap(
            principal.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("scenario:" + uuid4().hex),
                question="Read or update a hypothetical Route scenario.",
            ),
        ).snapshot

    @staticmethod
    def _goal_ids(scenario: Scenario) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                goal_id
                for change in scenario.route_changes
                for goal_id in (change.route.parent_goal_id, *change.route.requirement_goal_ids)
            )
        )


__all__ = [
    "ScenarioAuthorizer",
    "ScenarioComparisonView",
    "ScenarioDenied",
    "ScenarioGoalImpact",
    "ScenarioService",
    "ScenarioTransitionRequest",
    "ScenarioWriteRequest",
]
