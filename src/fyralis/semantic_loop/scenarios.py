"""Bounded hypothetical Route changes that remain isolated until explicit acceptance."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, ObjectId
from fyralis.semantic_loop.goal_graph import GoalRoute, GoalRouteVersion

ScenarioStatus = Literal["draft", "accepted", "rejected"]


class ScenarioRouteChange(Contract):
    expected_version: Annotated[int, Field(ge=0)]
    route: GoalRoute


class Scenario(Contract):
    scenario_id: Annotated[str, Field(min_length=1, max_length=200)]
    creator_object_id: ObjectId
    title: Annotated[str, Field(min_length=1, max_length=500)]
    description: Annotated[str, Field(min_length=1, max_length=4000)]
    route_changes: Annotated[tuple[ScenarioRouteChange, ...], Field(min_length=1, max_length=32)]
    status: ScenarioStatus = "draft"
    accepted_at: datetime | None = None
    rejected_at: datetime | None = None

    @model_validator(mode="after")
    def coherent(self) -> "Scenario":
        route_ids = tuple(change.route.route_id for change in self.route_changes)
        if len(route_ids) != len(set(route_ids)):
            raise ValueError("Scenario Route changes must be unique")
        if self.status == "draft" and (
            self.accepted_at is not None or self.rejected_at is not None
        ):
            raise ValueError("Draft Scenario cannot have a terminal timestamp")
        if self.status == "accepted" and (self.accepted_at is None or self.rejected_at is not None):
            raise ValueError("Accepted Scenario requires only accepted_at")
        if self.status == "rejected" and (self.rejected_at is None or self.accepted_at is not None):
            raise ValueError("Rejected Scenario requires only rejected_at")
        return self


class ScenarioVersion(Scenario):
    version: Annotated[int, Field(ge=1)]
    created_at: datetime


class ScenarioRouteComparison(Contract):
    expected_version: Annotated[int, Field(ge=0)]
    current: GoalRouteVersion | None
    proposed: GoalRoute


class ScenarioComparison(Contract):
    scenario: ScenarioVersion
    routes: tuple[ScenarioRouteComparison, ...]
    affected_goal_ids: tuple[str, ...]


__all__ = [
    "Scenario",
    "ScenarioComparison",
    "ScenarioRouteChange",
    "ScenarioRouteComparison",
    "ScenarioStatus",
    "ScenarioVersion",
]
