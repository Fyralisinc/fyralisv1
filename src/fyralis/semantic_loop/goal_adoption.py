"""Explicit human-reviewed retirement of exact State copies after durable Goal admission."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, ObjectId
from fyralis.retrieval import EvidenceHydrator
from fyralis.semantic_loop.goal_store import PostgresGoalStore
from fyralis.semantic_loop.goals import GoalStoreConflict, goal_digest
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateCloseDisposition,
    PostgresObjectLocalStateStore,
)
from fyralis.semantic_loop.runtime import SemanticLoop
from fyralis.semantic_loop.tools import StateEntryClosure, StateEntryKeep, UpdateObjectStateCall
from fyralis.semantic_loop.types import (
    RunCapability,
    SemanticRunOutcome,
    SemanticRunRequest,
    SemanticTurnResponse,
)


class ReviewedGoalDuplicate(Contract):
    object_id: ObjectId
    state_version: Annotated[int, Field(ge=1)]
    entry_version_id: Annotated[str, Field(min_length=1)]
    # This is a human semantic judgment, never a lexical or structural inference.
    redundant_current_target_only: Literal[True]
    reason: Annotated[str, Field(min_length=1, max_length=600)]


class GoalAdoptionSelection(Contract):
    goal_id: Annotated[str, Field(min_length=1)]
    expected_goal_version_id: Annotated[str, Field(min_length=1)]
    duplicates: Annotated[tuple[ReviewedGoalDuplicate, ...], Field(min_length=1, max_length=16)]

    @model_validator(mode="after")
    def unique_entries(self) -> "GoalAdoptionSelection":
        ids = tuple(item.entry_version_id for item in self.duplicates)
        if len(ids) != len(set(ids)):
            raise ValueError("reviewed duplicate State entries must be unique")
        if len({item.object_id for item in self.duplicates}) > 4:
            raise ValueError("reviewed Goal adoption is limited to four Objects")
        return self


def adopt_reviewed_goal_duplicates(
    *,
    runtime: SemanticLoop,
    goals: PostgresGoalStore,
    states: PostgresObjectLocalStateStore,
    evidence: EvidenceHydrator,
    request: SemanticRunRequest,
    selection: GoalAdoptionSelection,
) -> SemanticRunOutcome:
    """Close only explicitly selected redundant targets through ordinary State admission.

    Persist/reuse the exact request and selection for retries. The reviewer is responsible
    for distinguishing a target copy from an independent commitment, forecast, or fact.
    No provider is invoked; unsupported or changed selections fail rather than widen scope.
    """
    if RunCapability.OBJECT_STATE not in request.capabilities:
        raise GoalStoreConflict("Goal adoption requires State capability")
    catalog = goals.load(
        request.tenant_id,
        request.principal,
        request.context.snapshot,
        goal_ids=(selection.goal_id,),
    )
    if len(catalog.goals) != 1 or catalog.goals[0].version_id != selection.expected_goal_version_id:
        raise GoalStoreConflict("Reviewed Goal version is no longer current or accessible")
    goal = catalog.goals[0]
    if goal.status != "active":
        raise GoalStoreConflict("Reviewed Goal must be active")
    frozen_states = states.load(
        request.tenant_id,
        request.principal,
        request.context.snapshot,
        tuple(sorted({item.object_id for item in selection.duplicates}, key=str)),
    )
    current_by_object = {target.object_id: target.current for target in frozen_states.targets}
    reviewed = {}
    for item in selection.duplicates:
        if item.object_id not in goal.grounded_object_ids:
            raise GoalStoreConflict("Reviewed duplicate Object is outside the Goal scope")
        frozen_current = current_by_object.get(item.object_id)
        if frozen_current is None or frozen_current.state_version != item.state_version:
            raise GoalStoreConflict("Reviewed State snapshot version changed or is unavailable")
        record = states.load_version(
            request.tenant_id,
            request.principal,
            item.object_id,
            item.state_version,
        )
        entries = () if record is None else record.active_entries
        stored_entry = next(
            (e for e in entries if e.entry_version_id == item.entry_version_id), None
        )
        if stored_entry is None or stored_entry.formation_mode != "observed":
            raise GoalStoreConflict(
                "Reviewed State version is unavailable or requires Learning governance"
            )
        # Recheck original support even for a terminal retry; a saved receipt is not read authority.
        evidence.hydrate_evidence(
            request.tenant_id,
            request.principal,
            request.context.snapshot,
            stored_entry.full_support_evidence_ids,
        )
        reviewed[item.entry_version_id] = (item, stored_entry)
    config = request.config.model_copy(
        update={
            "provider_id": "human-reviewed-goal-adoption",
            "model_version": goal_digest(selection),
            "max_protocol_corrections": 0,
            "max_semantic_repairs": 0,
        }
    )
    request = request.model_copy(update={"config": config})
    with runtime.conversation(request, external_provider=True) as conversation:
        if conversation.turn is not None:
            turn = conversation.turn.request
            visible = {
                entry.entry_version_id: entry
                for state in turn.object_local_states
                for entry in state.entries
            }
            if not set(reviewed) <= set(visible):
                raise GoalStoreConflict(
                    "Reviewed State entry changed or is outside the issued scope"
                )
            calls = []
            for state in turn.object_local_states:
                closures = []
                keeps = []
                for entry in state.entries:
                    if entry.entry_version_id in reviewed:
                        item, original = reviewed[entry.entry_version_id]
                        if len(entry.supporting_evidence_handles) != len(
                            original.full_support_evidence_ids
                        ):
                            raise GoalStoreConflict("Reviewed State support is not fully issued")
                        closures.append(
                            StateEntryClosure(
                                entry=entry.entry,
                                disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
                                reason=(
                                    f"Human-reviewed redundant current target; retained Goal "
                                    f"{goal.goal_id} version {goal.version}. {item.reason}"
                                ),
                                basis_evidence_handles=entry.supporting_evidence_handles,
                            )
                        )
                    else:
                        keeps.append(
                            StateEntryKeep(
                                entry=entry.entry,
                                reason="Not selected as a duplicate; retain unchanged.",
                            )
                        )
                if closures or keeps:
                    calls.append(
                        UpdateObjectStateCall(
                            object=state.object_handle,
                            close=tuple(closures),
                            keep=tuple(keeps),
                        )
                    )
            # State context construction can span concurrent Goal publication or access changes.
            # Original State support alone cannot authorize retiring the reviewed target copy.
            current_goal = goals.load(
                request.tenant_id,
                request.principal,
                request.context.snapshot,
                goal_ids=(selection.goal_id,),
            )
            if (
                len(current_goal.goals) != 1
                or current_goal.goals[0].version_id != selection.expected_goal_version_id
                or current_goal.goals[0].status != "active"
            ):
                raise GoalStoreConflict("Reviewed Goal changed before State retirement")
            conversation.accept(SemanticTurnResponse(calls=tuple(calls)))
        if conversation.turn is not None:
            raise GoalStoreConflict("Reviewed cleanup requires a new explicit review")
        assert conversation.outcome is not None
        return conversation.outcome
