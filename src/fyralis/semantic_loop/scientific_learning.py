"""Batched, falsification-first Learning over observed Object-State histories.

Assimilation writes narrow current State.  This explicitly scheduled loop reads a bounded frontier,
discovers a few durable hypotheses, and tests each queued seed independently.  Only trusted code
may turn the final decision into synthesized State or an Investigation.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, field_validator, model_validator

from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    RunId,
    SystemClock,
    TenantId,
)
from fyralis.retrieval import (
    BootstrapMode,
    RetrievalBudget,
    RetrievalSnapshot,
    Retriever,
    SearchAnchorSet,
    SearchRequest,
)
from fyralis.semantic_loop.errors import SemanticJournalError, SemanticRunConflict
from fyralis.semantic_loop.investigations import (
    InvestigationOpenEffect,
    InvestigationStore,
    normalize_investigation_question,
)
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningModelOutput,
    LearningModelRequest,
    LearningRunIndeterminate,
    LearningRunRequest,
    LearningStateEntryVersion,
    LearningStateWriteOutcome,
    LearningTrajectory,
    PostgresLearningLoop,
    PostgresLearningStateWriter,
    ShadowLearningReceipt,
    _admit_learning_output,
)
from fyralis.semantic_loop.object_states import (
    MAX_OBJECT_STATE_ENTRY_CHARACTERS,
    MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateStore,
    _access_scope_digest,
    _current_evidence_visible,
    _entry_support_closure,
)
from fyralis.semantic_loop.payload import redacted_search_summary, search_result_digest

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
NonEmpty = Annotated[str, Field(min_length=1)]
ConnectionFactory = Callable[[], Connection[Any]]
SCIENTIFIC_LEARNING_VERSION: Literal["scientific-learning-v7"] = "scientific-learning-v7"
SCIENTIFIC_LEARNING_PROMPT_VERSION: Literal["scientific-learning-prompt-v9"] = (
    "scientific-learning-prompt-v9"
)


class LearningFrontierEntry(Contract):
    """One observed State-entry version in the fixed discovery frontier."""

    learning_sequence: Annotated[int, Field(ge=1)]
    entry_id: NonEmpty
    entry_version_id: NonEmpty
    object_id: ObjectId
    object_name: NonEmpty
    dimension: Annotated[str, Field(min_length=1, max_length=200)]
    statement: Annotated[str, Field(min_length=1, max_length=MAX_OBJECT_STATE_ENTRY_CHARACTERS)]
    grounded_object_ids: tuple[ObjectId, ...] = ()


class LearningSeedProposal(Contract):
    """One potentially reusable hypothesis discovered from a frontier."""

    ordinal: Annotated[int, Field(ge=1, le=4)]
    hypothesis: Annotated[str, Field(min_length=1, max_length=1_000)]
    population_scope: Annotated[str, Field(min_length=1, max_length=1_000)]
    why_useful: Annotated[str, Field(min_length=1, max_length=1_000)]
    focus_object_ids: Annotated[tuple[ObjectId, ...], Field(min_length=1, max_length=8)]
    source_entry_version_ids: Annotated[tuple[NonEmpty, ...], Field(min_length=1, max_length=12)]

    @field_validator("focus_object_ids", mode="before")
    @classmethod
    def sort_focus_objects(cls, value: object) -> object:
        if isinstance(value, (list, tuple)):
            return tuple(sorted(value, key=str))
        return value

    @field_validator("source_entry_version_ids", mode="before")
    @classmethod
    def sort_source_entries(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
            return tuple(sorted(value))
        return value

    @model_validator(mode="after")
    def ordered_references(self) -> LearningSeedProposal:
        for values in (self.focus_object_ids, self.source_entry_version_ids):
            if values != tuple(sorted(set(values), key=str)):
                raise ValueError("Learning seed references must be unique and ordered")
        return self


class LearningFrontierDismissal(Contract):
    entry_version_id: NonEmpty
    reason: Annotated[str, Field(min_length=1, max_length=500)]


class LearningDiscoveryRequest(Contract):
    learning_run_id: RunId
    frontier_entries: Annotated[
        tuple[LearningFrontierEntry, ...], Field(min_length=3, max_length=64)
    ]

    @model_validator(mode="after")
    def ordered_frontier(self) -> LearningDiscoveryRequest:
        sequences = tuple(item.learning_sequence for item in self.frontier_entries)
        if sequences != tuple(sorted(set(sequences))):
            raise ValueError("Learning frontier must be uniquely ordered")
        return self


class LearningDiscoveryOutput(Contract):
    seeds: Annotated[tuple[LearningSeedProposal, ...], Field(max_length=4)] = ()
    dismissed: tuple[LearningFrontierDismissal, ...] = ()

    @field_validator("seeds", mode="before")
    @classmethod
    def sort_seeds(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(isinstance(item, dict) for item in value):
            return tuple(sorted(value, key=lambda item: int(item.get("ordinal", 0))))
        return value

    @field_validator("dismissed", mode="before")
    @classmethod
    def sort_dismissals(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(isinstance(item, dict) for item in value):
            return tuple(sorted(value, key=lambda item: str(item.get("entry_version_id", ""))))
        return value

    @model_validator(mode="after")
    def unique_output(self) -> LearningDiscoveryOutput:
        if tuple(seed.ordinal for seed in self.seeds) != tuple(range(1, len(self.seeds) + 1)):
            raise ValueError("Learning seed ordinals must be contiguous")
        dismissed = tuple(item.entry_version_id for item in self.dismissed)
        if dismissed != tuple(sorted(set(dismissed))):
            raise ValueError("dismissed frontier references must be unique and ordered")
        return self


class LearningOwnerCandidate(Contract):
    object_id: ObjectId
    object_name: NonEmpty
    object_kind: NonEmpty


class LearningEvidenceObservation(Contract):
    evidence_handle: NonEmpty
    content: Annotated[str, Field(min_length=1, max_length=4_000)]
    source_locator: NonEmpty
    recorded_at: datetime


class LearningSearchRound(Contract):
    ordinal: Annotated[int, Field(ge=1, le=2)]
    questions: Annotated[tuple[NonEmpty, ...], Field(min_length=1, max_length=4)]
    trajectories: Annotated[tuple[LearningTrajectory, ...], Field(max_length=12)] = ()
    evidence: Annotated[tuple[LearningEvidenceObservation, ...], Field(max_length=16)] = ()
    result_digest: Digest


class LearningHypothesisRequest(Contract):
    seed_id: NonEmpty
    hypothesis: Annotated[str, Field(min_length=1, max_length=1_000)]
    population_scope: Annotated[str, Field(min_length=1, max_length=1_000)]
    why_useful: Annotated[str, Field(min_length=1, max_length=1_000)]
    trajectories: Annotated[tuple[LearningTrajectory, ...], Field(min_length=1, max_length=12)]
    owner_candidates: Annotated[
        tuple[LearningOwnerCandidate, ...], Field(min_length=1, max_length=8)
    ]
    active_synthesized_entries: Annotated[
        tuple[ActiveSynthesizedEntry, ...], Field(max_length=16)
    ] = ()
    search_rounds: Annotated[tuple[LearningSearchRound, ...], Field(max_length=2)] = ()

    @model_validator(mode="after")
    def issued_context(self) -> LearningHypothesisRequest:
        trajectory_ids = tuple(item.trajectory_id for item in self.trajectories)
        if trajectory_ids != tuple(sorted(set(trajectory_ids))):
            raise ValueError("Learning hypothesis trajectories must be unique and ordered")
        owner_ids = tuple(item.object_id for item in self.owner_candidates)
        if len(owner_ids) != len(set(owner_ids)):
            raise ValueError("Learning owner candidates must be unique")
        if tuple(item.ordinal for item in self.search_rounds) != tuple(
            range(1, len(self.search_rounds) + 1)
        ):
            raise ValueError("Learning Search rounds must be contiguous")
        return self


LearningTrajectoryRole = Literal[
    "basis", "comparison", "falsification_test", "counterexample", "context"
]
_TRAJECTORY_ROLE_ORDER = {
    "basis": 0,
    "comparison": 1,
    "falsification_test": 2,
    "counterexample": 3,
    "context": 4,
}


class LearningTrajectoryAssessment(Contract):
    """Population membership and evidentiary contribution for one issued trajectory."""

    trajectory_id: NonEmpty
    population: Literal["in_scope", "out_of_scope"]
    roles: Annotated[tuple[LearningTrajectoryRole, ...], Field(max_length=4)] = ()
    out_of_scope_reason: Annotated[str, Field(min_length=1, max_length=500)] | None = None

    @field_validator("roles", mode="before")
    @classmethod
    def sort_roles(cls, value: object) -> object:
        if isinstance(value, (list, tuple)):
            return tuple(sorted(value, key=lambda item: _TRAJECTORY_ROLE_ORDER.get(str(item), 99)))
        return value

    @model_validator(mode="after")
    def coherent_assessment(self) -> LearningTrajectoryAssessment:
        if len(self.roles) != len(set(self.roles)):
            raise ValueError("Learning trajectory roles must be unique")
        if self.population == "out_of_scope":
            if self.out_of_scope_reason is None or any(role != "context" for role in self.roles):
                raise ValueError(
                    "out-of-scope trajectories require a reason and may only carry context"
                )
        elif "context" in self.roles or self.out_of_scope_reason is not None:
            raise ValueError(
                "in-scope trajectories may be neutral but cannot carry context or an exclusion "
                "reason"
            )
        if "counterexample" in self.roles and "falsification_test" not in self.roles:
            raise ValueError("Learning counterexamples must be explicit falsification tests")
        return self


class LearningHypothesisOutput(Contract):
    """One bounded scientific action: Search again or terminate the seed."""

    decision: Literal["search", "no_candidate", "investigation", "learned_belief"]
    search_questions: Annotated[tuple[NonEmpty, ...], Field(max_length=4)] = ()
    operation: Literal["add", "revise", "close"] | None = None
    owner_object_id: ObjectId | None = None
    dimension: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    statement: (
        Annotated[str, Field(min_length=1, max_length=MAX_OBJECT_STATE_ENTRY_CHARACTERS)] | None
    ) = None
    target_entry_version_id: str | None = None
    population_scope: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    condition: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    comparison: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    outcome: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    time_or_condition_scope: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    strength: Literal["correlation", "conditional_association", "causal"] | None = None
    trajectory_assessments: Annotated[
        tuple[LearningTrajectoryAssessment, ...], Field(max_length=12)
    ] = ()
    falsification_target: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    falsification_result: Literal["survived", "weakened", "falsified", "insufficient"] | None = None
    predictive_or_interpretive_value: (
        Annotated[str, Field(min_length=1, max_length=1_000)] | None
    ) = None
    question: Annotated[str, Field(min_length=1, max_length=500)] | None = None
    why_it_matters: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    resolving_criterion: Annotated[str, Field(min_length=1, max_length=2_000)] | None = None
    focus_object_ids: Annotated[tuple[ObjectId, ...], Field(max_length=8)] = ()
    close_disposition: ObjectLocalStateCloseDisposition | None = None
    close_reason: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    reason: Annotated[str, Field(min_length=1, max_length=1_000)]

    @model_validator(mode="before")
    @classmethod
    def normalize_transport_placeholders(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        decision = normalized.get("decision")
        empty_by_field: dict[str, object] = {
            "search_questions": (),
            "operation": None,
            "owner_object_id": None,
            "dimension": None,
            "statement": None,
            "target_entry_version_id": None,
            "population_scope": None,
            "condition": None,
            "comparison": None,
            "outcome": None,
            "time_or_condition_scope": None,
            "strength": None,
            "trajectory_assessments": (),
            "falsification_target": None,
            "falsification_result": None,
            "predictive_or_interpretive_value": None,
            "question": None,
            "why_it_matters": None,
            "resolving_criterion": None,
            "focus_object_ids": (),
            "close_disposition": None,
            "close_reason": None,
        }
        if decision == "search":
            keep = {"search_questions"}
        elif decision == "no_candidate":
            keep = {
                "population_scope",
                "condition",
                "comparison",
                "outcome",
                "trajectory_assessments",
                "falsification_target",
                "falsification_result",
                "predictive_or_interpretive_value",
            }
        elif decision == "investigation":
            keep = {
                "population_scope",
                "condition",
                "comparison",
                "outcome",
                "trajectory_assessments",
                "falsification_target",
                "falsification_result",
                "predictive_or_interpretive_value",
                "question",
                "why_it_matters",
                "resolving_criterion",
                "focus_object_ids",
            }
        elif decision == "learned_belief":
            keep = {
                "operation",
                "owner_object_id",
                "dimension",
                "statement",
                "target_entry_version_id",
                "population_scope",
                "condition",
                "comparison",
                "outcome",
                "time_or_condition_scope",
                "strength",
                "trajectory_assessments",
                "falsification_target",
                "falsification_result",
                "predictive_or_interpretive_value",
                "close_disposition",
                "close_reason",
            }
        else:
            return normalized
        for field, empty in empty_by_field.items():
            if field not in keep:
                normalized[field] = empty
        return normalized

    @field_validator("search_questions", mode="before")
    @classmethod
    def sort_string_references(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
            return tuple(sorted(value))
        return value

    @field_validator("trajectory_assessments", mode="before")
    @classmethod
    def sort_assessments(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(isinstance(item, dict) for item in value):
            return tuple(sorted(value, key=lambda item: str(item.get("trajectory_id", ""))))
        return value

    @field_validator("focus_object_ids", mode="before")
    @classmethod
    def sort_object_references(cls, value: object) -> object:
        if isinstance(value, (list, tuple)):
            return tuple(sorted(value, key=str))
        return value

    @model_validator(mode="after")
    def decision_shape(self) -> LearningHypothesisOutput:
        assessment_ids = tuple(item.trajectory_id for item in self.trajectory_assessments)
        if assessment_ids != tuple(sorted(set(assessment_ids))):
            raise ValueError("Learning trajectory assessments must be unique and ordered")
        if len(self.search_questions) != len(set(self.search_questions)) or len(
            self.focus_object_ids
        ) != len(set(self.focus_object_ids)):
            raise ValueError("Learning hypothesis references must be unique")
        transition_fields = (
            self.operation,
            self.owner_object_id,
            self.dimension,
            self.statement,
            self.target_entry_version_id,
            self.time_or_condition_scope,
            self.strength,
            self.close_disposition,
            self.close_reason,
        )
        scientific_core = (
            self.population_scope,
            self.condition,
            self.comparison,
            self.outcome,
            self.trajectory_assessments,
            self.falsification_target,
            self.falsification_result,
        )
        investigation_fields = (
            self.question,
            self.why_it_matters,
            self.resolving_criterion,
            self.focus_object_ids,
        )
        if self.decision == "search":
            if not self.search_questions or any(
                (
                    *transition_fields,
                    *scientific_core,
                    self.predictive_or_interpretive_value,
                    *investigation_fields,
                )
            ):
                raise ValueError("Learning Search must contain only concrete questions")
        elif self.decision == "no_candidate":
            if self.search_questions or any((*transition_fields, *investigation_fields)):
                raise ValueError("no_candidate cannot carry a memory action")
            if not self.trajectory_assessments or self.falsification_result is None:
                raise ValueError("no_candidate must account for the tested trajectories")
        elif self.decision == "investigation":
            required_investigation_fields = (
                self.question,
                self.why_it_matters,
                self.resolving_criterion,
            )
            if self.search_questions or not all((*scientific_core, *required_investigation_fields)):
                raise ValueError("Learning Investigation is incomplete")
            if any(transition_fields):
                raise ValueError("Learning Investigation cannot carry a belief transition")
            if not any("basis" in item.roles for item in self.trajectory_assessments):
                raise ValueError("Learning Investigation requires observed basis")
        else:
            required_transition: tuple[object, ...] = (
                self.operation,
                self.owner_object_id,
                self.dimension,
            )
            if self.operation != "close":
                required_transition = (*required_transition, self.statement)
            if self.search_questions or not all(
                (*required_transition, *scientific_core, self.predictive_or_interpretive_value)
            ):
                raise ValueError("learned_belief transition is incomplete")
            basis = [item for item in self.trajectory_assessments if "basis" in item.roles]
            tests = [
                item for item in self.trajectory_assessments if "falsification_test" in item.roles
            ]
            if len(basis) < 2:
                raise ValueError("learned_belief requires multiple observed basis trajectories")
            if not tests:
                raise ValueError("learned_belief requires a falsification test")
            if self.falsification_result not in {"survived", "weakened"}:
                raise ValueError("learned_belief must survive falsification")
            if self.operation == "add" and self.target_entry_version_id is not None:
                raise ValueError("Learning add cannot target an entry")
            if self.operation in {"revise", "close"} and self.target_entry_version_id is None:
                raise ValueError("Learning lifecycle change requires a target")
            if self.operation == "close" and not all((self.close_disposition, self.close_reason)):
                raise ValueError("Learning close requires a disposition and reason")
        return self


class ScientificLearningModel(Protocol):
    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput: ...

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput: ...


class ScientificLearningFrontierRequest(Contract):
    tenant_id: TenantId
    learning_run_id: RunId
    learning_scope: NonEmpty
    principal: PrincipalContext
    min_meaningful_transitions: Annotated[int, Field(ge=3, le=64)] = 3
    max_meaningful_transitions: Annotated[int, Field(ge=3, le=64)] = 64

    @model_validator(mode="after")
    def coherent_request(self) -> ScientificLearningFrontierRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("Learning Principal and tenant must match")
        if self.min_meaningful_transitions > self.max_meaningful_transitions:
            raise ValueError("Learning frontier minimum exceeds its maximum")
        return self


class ScientificLearningFrontierOutcome(Contract):
    tenant_id: TenantId
    learning_run_id: RunId
    disposition: Literal["no_work", "queued"]
    from_learning_sequence: Annotated[int, Field(ge=0)]
    through_learning_sequence: Annotated[int, Field(ge=0)]
    seed_ids: Annotated[tuple[NonEmpty, ...], Field(max_length=4)] = ()
    dismissed_entry_version_ids: tuple[NonEmpty, ...] = ()
    provider_calls: Literal[0, 1]
    completed_at: datetime
    replayed: bool = False


class ScientificLearningSeedRequest(Contract):
    tenant_id: TenantId
    learning_scope: NonEmpty
    principal: PrincipalContext
    snapshot: RetrievalSnapshot
    seed_id: str | None = None

    @model_validator(mode="after")
    def coherent_request(self) -> ScientificLearningSeedRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("Learning Principal and tenant must match")
        if self.snapshot.access_scope_digest != _access_scope_digest(self.principal):
            raise ValueError("Learning snapshot changed its access scope")
        return self


class ScientificLearningSeedOutcome(Contract):
    tenant_id: TenantId
    seed_id: NonEmpty
    disposition: Literal["no_candidate", "investigation", "learned_belief"]
    provider_calls: Annotated[int, Field(ge=1, le=3)]
    search_count: Annotated[int, Field(ge=0, le=2)]
    admission_receipt: ShadowLearningReceipt | None = None
    state_write: LearningStateWriteOutcome | None = None
    investigation_ids: tuple[NonEmpty, ...] = ()
    reason: NonEmpty
    completed_at: datetime
    replayed: bool = False


def validate_learning_discovery(
    request: LearningDiscoveryRequest, output: LearningDiscoveryOutput
) -> None:
    """Require one and only one trusted disposition for every frontier member."""

    issued = {item.entry_version_id: item for item in request.frontier_entries}
    seeded = [entry_id for seed in output.seeds for entry_id in seed.source_entry_version_ids]
    dismissed = [item.entry_version_id for item in output.dismissed]
    if len(seeded) != len(set(seeded)) or set(seeded) & set(dismissed):
        raise ValueError("each Learning frontier entry must be accounted for exactly once")
    if set(seeded) | set(dismissed) != set(issued):
        raise ValueError("Learning discovery did not account for the exact frontier")
    for seed in output.seeds:
        if not set(seed.source_entry_version_ids) <= set(issued):
            raise ValueError("Learning seed references an unissued frontier entry")
        if len({issued[item].entry_id for item in seed.source_entry_version_ids}) > 12:
            raise ValueError("Learning seed exceeds the twelve-trajectory bound")
        allowed_objects = {
            *(issued[item].object_id for item in seed.source_entry_version_ids),
            *(
                object_id
                for item in seed.source_entry_version_ids
                for object_id in issued[item].grounded_object_ids
            ),
        }
        if not set(seed.focus_object_ids) <= allowed_objects:
            raise ValueError("Learning seed focus must come from its source entries")


class PostgresScientificLearningLoop:
    """Caller-scheduled frontier discovery and one-seed-at-a-time scientific testing."""

    def __init__(
        self,
        connect: ConnectionFactory,
        model: ScientificLearningModel,
        retrieval: Retriever,
        object_states: ObjectLocalStateStore,
        state_writer: PostgresLearningStateWriter,
        investigations: InvestigationStore,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._model = model
        self._retrieval = retrieval
        self._object_states = object_states
        self._state_writer = state_writer
        self._investigations = investigations
        self._clock = clock or SystemClock()

    def run_frontier_once(
        self, request: ScientificLearningFrontierRequest
    ) -> ScientificLearningFrontierOutcome:
        batch, replay = self._claim_frontier(request)
        if batch["status"] == "completed":
            outcome = ScientificLearningFrontierOutcome.model_validate_json(
                json.dumps(batch["terminal_outcome"])
            )
            return outcome.model_copy(update={"replayed": replay})
        if batch["status"] == "model_inflight":
            self._mark_frontier_failed(request, "provider_call_indeterminate")
            raise LearningRunIndeterminate(
                "Learning discovery call was inflight; checkpoint was not advanced"
            )
        model_request = LearningDiscoveryRequest.model_validate_json(
            json.dumps(batch["model_request"])
        )
        self._mark_frontier_inflight(request)
        output = self._model.discover_learning(model_request)
        self._record_frontier_response(request, output)
        self._validate_discovery(model_request, output)
        return self._complete_frontier(request, batch, output)

    def run_next_seed(
        self, request: ScientificLearningSeedRequest
    ) -> ScientificLearningSeedOutcome | None:
        seed, replay = self._claim_seed(request)
        if seed is None:
            return None
        if seed["status"] == "completed":
            outcome = ScientificLearningSeedOutcome.model_validate_json(
                json.dumps(seed["terminal_outcome"])
            )
            return outcome.model_copy(update={"replayed": replay})
        self._validate_seed_context(request, seed["seed_id"])
        seed_contract = LearningSeedProposal.model_validate_json(json.dumps(seed["seed_json"]))
        context = self._initial_hypothesis_context(request, seed["seed_id"], seed_contract)
        existing_attempts = self._load_attempts(request.tenant_id, seed["seed_id"])
        search_rounds: list[LearningSearchRound] = []
        provider_calls = 0
        for attempt_number in range(1, 4):
            model_request = context.model_copy(update={"search_rounds": tuple(search_rounds)})
            prior = existing_attempts.get(attempt_number)
            if prior is not None:
                if prior["status"] == "inflight":
                    self._fail_seed(
                        request.tenant_id, seed["seed_id"], "provider_call_indeterminate"
                    )
                    raise LearningRunIndeterminate("Learning hypothesis call was inflight")
                output = LearningHypothesisOutput.model_validate_json(
                    json.dumps(prior["response_json"])
                )
            else:
                output = self._call_hypothesis_model(
                    request, seed["seed_id"], attempt_number, model_request
                )
            provider_calls = attempt_number
            if output.decision != "search":
                outcome = self._apply_final_output(
                    request,
                    seed["seed_id"],
                    model_request,
                    output,
                    provider_calls=provider_calls,
                    search_count=len(search_rounds),
                )
                return self._complete_seed(request.tenant_id, seed["seed_id"], outcome)
            if attempt_number == 3 or len(search_rounds) == 2:
                self._fail_seed(request.tenant_id, seed["seed_id"], "search_limit_exceeded")
                raise SemanticRunConflict("Learning hypothesis exceeded two Search rounds")
            search_round = self._execute_search(
                request,
                seed["seed_id"],
                attempt_number,
                len(search_rounds) + 1,
                output.search_questions,
                seed_contract.focus_object_ids,
            )
            search_rounds.append(search_round)
            context = self._merge_search_trajectories(context, search_round)
        raise AssertionError("bounded Learning seed loop did not terminate")

    def _claim_frontier(
        self, request: ScientificLearningFrontierRequest
    ) -> tuple[dict[str, Any], bool]:
        request_digest = _digest(request.model_dump(mode="json"))
        scope_digest = _access_scope_digest(request.principal)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT * FROM semantic_runs.learning_batches
                WHERE tenant_id=%s AND learning_run_id=%s FOR UPDATE
                """,
                (str(request.tenant_id), str(request.learning_run_id)),
            )
            existing = cursor.fetchone()
            if existing is not None:
                if existing["contract_version"] != SCIENTIFIC_LEARNING_VERSION:
                    raise SemanticRunConflict(
                        "Learning run belongs to a different contract version"
                    )
                if existing["request_digest"] != request_digest:
                    raise SemanticRunConflict("Learning frontier replay changed its request")
                return existing, True
            cursor.execute(
                """
                INSERT INTO semantic_runs.learning_checkpoints
                    (tenant_id, learning_scope, access_scope_digest,
                     last_processed_learning_sequence, updated_at)
                VALUES (%s,%s,%s,0,%s) ON CONFLICT DO NOTHING
                """,
                (str(request.tenant_id), request.learning_scope, scope_digest, now),
            )
            checkpoint = cursor.execute(
                """
                SELECT last_processed_learning_sequence FROM semantic_runs.learning_checkpoints
                WHERE tenant_id=%s AND learning_scope=%s AND access_scope_digest=%s FOR UPDATE
                """,
                (str(request.tenant_id), request.learning_scope, scope_digest),
            ).fetchone()
            assert checkpoint is not None
            start = int(checkpoint["last_processed_learning_sequence"])
            cursor.execute(
                """
                SELECT entry.*, effect.state_version, effect.effect_digest AS state_effect_digest,
                       object.canonical_name
                FROM semantic_runs.object_local_state_entry_versions AS entry
                JOIN semantic_runs.object_local_state_effects AS effect
                  ON effect.tenant_id=entry.tenant_id AND effect.effect_id=entry.formation_effect_id
                JOIN objects.objects AS object
                  ON object.tenant_id=entry.tenant_id AND object.object_id=entry.object_id
                WHERE entry.tenant_id=%s AND entry.access_scope_digest=%s
                  AND entry.formation_mode='observed' AND entry.dimension IS NOT NULL
                  AND entry.learning_sequence>%s
                ORDER BY entry.learning_sequence LIMIT 256
                """,
                (str(request.tenant_id), scope_digest, start),
            )
            raw = list(cursor.fetchall())
            visible = [
                row
                for row in raw
                if _current_evidence_visible(
                    cursor,
                    request.tenant_id,
                    request.principal,
                    _entry_support_closure(cursor, request.tenant_id, row)[0],
                )
            ]
            if len(visible) < request.min_meaningful_transitions:
                through = (
                    start if visible else (int(raw[-1]["learning_sequence"]) if raw else start)
                )
                outcome = ScientificLearningFrontierOutcome(
                    tenant_id=request.tenant_id,
                    learning_run_id=request.learning_run_id,
                    disposition="no_work",
                    from_learning_sequence=start,
                    through_learning_sequence=through,
                    provider_calls=0,
                    completed_at=now,
                )
                row = self._insert_frontier_batch(
                    cursor,
                    request,
                    scope_digest,
                    request_digest,
                    start,
                    through,
                    None,
                    outcome,
                    now,
                )
                if through != start:
                    self._advance_checkpoint(cursor, request, scope_digest, start, through, now)
                return row, False
            chosen = visible[: request.max_meaningful_transitions]
            through = int(chosen[-1]["learning_sequence"])
            model_request = LearningDiscoveryRequest(
                learning_run_id=request.learning_run_id,
                frontier_entries=tuple(
                    LearningFrontierEntry(
                        learning_sequence=int(row["learning_sequence"]),
                        entry_id=row["entry_id"],
                        entry_version_id=row["entry_version_id"],
                        object_id=ObjectId(row["object_id"]),
                        object_name=row["canonical_name"],
                        dimension=row["dimension"],
                        statement=_learning_statement(row),
                        grounded_object_ids=tuple(
                            sorted((ObjectId(item) for item in row["grounded_object_ids"]), key=str)
                        ),
                    )
                    for row in chosen
                ),
            )
            row = self._insert_frontier_batch(
                cursor,
                request,
                scope_digest,
                request_digest,
                start,
                through,
                model_request,
                None,
                now,
            )
            return row, False

    def _insert_frontier_batch(
        self,
        cursor: Any,
        request: ScientificLearningFrontierRequest,
        scope_digest: str,
        request_digest: str,
        start: int,
        through: int,
        model_request: LearningDiscoveryRequest | None,
        outcome: ScientificLearningFrontierOutcome | None,
        now: datetime,
    ) -> dict[str, Any]:
        status = "completed" if outcome is not None else "claimed"
        cursor.execute(
            """
            INSERT INTO semantic_runs.learning_batches (
                tenant_id, learning_run_id, learning_scope, access_scope_digest,
                from_learning_sequence, through_learning_sequence, trigger_entry_version_ids,
                request_digest, model_request, status, terminal_outcome, contract_version,
                created_at, updated_at
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s::jsonb,%s,%s,%s) RETURNING *
            """,
            (
                str(request.tenant_id),
                str(request.learning_run_id),
                request.learning_scope,
                scope_digest,
                start,
                through,
                []
                if model_request is None
                else [item.entry_version_id for item in model_request.frontier_entries],
                request_digest,
                None if model_request is None else model_request.model_dump_json(),
                status,
                None if outcome is None else outcome.model_dump_json(),
                SCIENTIFIC_LEARNING_VERSION,
                now,
                now,
            ),
        )
        row = cursor.fetchone()
        assert row is not None
        return cast(dict[str, Any], row)

    def _validate_seed_context(self, request: ScientificLearningSeedRequest, seed_id: str) -> None:
        expected = _digest({"snapshot": request.snapshot.model_dump(mode="json")})
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT context_digest FROM semantic_runs.runs
                WHERE tenant_id=%s AND semantic_run_id=%s
                """,
                (str(request.tenant_id), seed_id),
            ).fetchone()
        if row is not None and row[0] != expected:
            raise SemanticRunConflict("Learning seed replay changed its frozen snapshot")

    def _mark_frontier_inflight(self, request: ScientificLearningFrontierRequest) -> None:
        with self._connect() as connection, connection.transaction():
            changed = connection.execute(
                """
                UPDATE semantic_runs.learning_batches
                SET status='model_inflight', provider_calls=1, updated_at=%s
                WHERE tenant_id=%s AND learning_run_id=%s AND status='claimed'
                """,
                (self._clock.now(), str(request.tenant_id), str(request.learning_run_id)),
            ).rowcount
            if changed != 1:
                raise SemanticRunConflict("Learning frontier was not ready for discovery")

    def _record_frontier_response(
        self, request: ScientificLearningFrontierRequest, output: LearningDiscoveryOutput
    ) -> None:
        payload = output.model_dump(mode="json")
        with self._connect() as connection, connection.transaction():
            changed = connection.execute(
                """
                UPDATE semantic_runs.learning_batches
                SET status='model_completed', model_response=%s::jsonb,
                    model_response_digest=%s, updated_at=%s
                WHERE tenant_id=%s AND learning_run_id=%s AND status='model_inflight'
                """,
                (
                    json.dumps(payload),
                    _digest(payload),
                    self._clock.now(),
                    str(request.tenant_id),
                    str(request.learning_run_id),
                ),
            ).rowcount
            if changed != 1:
                raise SemanticRunConflict("Learning discovery acknowledgement changed")

    def _mark_frontier_failed(self, request: ScientificLearningFrontierRequest, code: str) -> None:
        with self._connect() as connection, connection.transaction():
            connection.execute(
                """
                UPDATE semantic_runs.learning_batches
                SET status='failed', error_code=%s, updated_at=%s
                WHERE tenant_id=%s AND learning_run_id=%s AND status='model_inflight'
                """,
                (code, self._clock.now(), str(request.tenant_id), str(request.learning_run_id)),
            )

    def _validate_discovery(
        self, request: LearningDiscoveryRequest, output: LearningDiscoveryOutput
    ) -> None:
        validate_learning_discovery(request, output)

    def _complete_frontier(
        self,
        request: ScientificLearningFrontierRequest,
        batch: dict[str, Any],
        output: LearningDiscoveryOutput,
    ) -> ScientificLearningFrontierOutcome:
        now = self._clock.now()
        scope_digest = _access_scope_digest(request.principal)
        seed_ids = tuple(
            f"{request.learning_run_id}:seed:{seed.ordinal}:{_digest(seed.model_dump(mode='json'))[:12]}"
            for seed in output.seeds
        )
        outcome = ScientificLearningFrontierOutcome(
            tenant_id=request.tenant_id,
            learning_run_id=request.learning_run_id,
            disposition="queued" if seed_ids else "no_work",
            from_learning_sequence=int(batch["from_learning_sequence"]),
            through_learning_sequence=int(batch["through_learning_sequence"]),
            seed_ids=seed_ids,
            dismissed_entry_version_ids=tuple(item.entry_version_id for item in output.dismissed),
            provider_calls=1,
            completed_at=now,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            for seed_id, seed in zip(seed_ids, output.seeds, strict=True):
                cursor.execute(
                    """
                        INSERT INTO semantic_runs.learning_seeds (
                            tenant_id, seed_id, learning_run_id, learning_scope,
                            access_scope_digest,
                            seed_ordinal, seed_digest, seed_json, status, created_at, updated_at
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,'queued',%s,%s)
                        ON CONFLICT (tenant_id, seed_id) DO NOTHING
                        """,
                    (
                        str(request.tenant_id),
                        seed_id,
                        str(request.learning_run_id),
                        request.learning_scope,
                        scope_digest,
                        seed.ordinal,
                        _digest(seed.model_dump(mode="json")),
                        seed.model_dump_json(),
                        now,
                        now,
                    ),
                )
            self._advance_checkpoint(
                cursor,
                request,
                scope_digest,
                int(batch["from_learning_sequence"]),
                int(batch["through_learning_sequence"]),
                now,
            )
            changed = cursor.execute(
                """
                    UPDATE semantic_runs.learning_batches
                    SET status='completed', terminal_outcome=%s::jsonb, updated_at=%s
                    WHERE tenant_id=%s AND learning_run_id=%s AND status='model_completed'
                    """,
                (
                    outcome.model_dump_json(),
                    now,
                    str(request.tenant_id),
                    str(request.learning_run_id),
                ),
            ).rowcount
            if changed != 1:
                raise SemanticRunConflict("Learning frontier completion changed")
        return outcome

    def _advance_checkpoint(
        self, cursor: Any, request: Any, scope_digest: str, start: int, through: int, now: datetime
    ) -> None:
        changed = cursor.execute(
            """
            UPDATE semantic_runs.learning_checkpoints
            SET last_processed_learning_sequence=%s, updated_at=%s
            WHERE tenant_id=%s AND learning_scope=%s AND access_scope_digest=%s
              AND last_processed_learning_sequence=%s
            """,
            (through, now, str(request.tenant_id), request.learning_scope, scope_digest, start),
        ).rowcount
        if changed != 1:
            raise SemanticRunConflict("Learning checkpoint changed")

    def _claim_seed(
        self, request: ScientificLearningSeedRequest
    ) -> tuple[dict[str, Any] | None, bool]:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            where = "AND seed_id=%s" if request.seed_id is not None else ""
            statuses = (
                "('queued','testing','completed')" if request.seed_id else "('queued','testing')"
            )
            params: tuple[Any, ...] = (
                str(request.tenant_id),
                request.learning_scope,
                _access_scope_digest(request.principal),
                *((request.seed_id,) if request.seed_id is not None else ()),
            )
            cursor.execute(
                f"""
                SELECT seed.* FROM semantic_runs.learning_seeds AS seed
                JOIN semantic_runs.learning_batches AS batch
                  ON batch.tenant_id=seed.tenant_id
                 AND batch.learning_run_id=seed.learning_run_id
                WHERE seed.tenant_id=%s AND seed.learning_scope=%s
                  AND seed.access_scope_digest=%s AND batch.contract_version=%s {where}
                  AND seed.status IN {statuses}
                ORDER BY seed.created_at, seed.seed_ordinal LIMIT 1 FOR UPDATE OF seed
                """,
                (*params[:3], SCIENTIFIC_LEARNING_VERSION, *params[3:]),
            )
            seed = cursor.fetchone()
            if seed is None:
                return None, False
            replay = seed["status"] != "queued"
            if seed["status"] == "queued":
                cursor.execute(
                    """
                    UPDATE semantic_runs.learning_seeds
                    SET status='testing', semantic_run_id=seed_id, updated_at=%s
                    WHERE tenant_id=%s AND seed_id=%s
                    """,
                    (self._clock.now(), str(request.tenant_id), seed["seed_id"]),
                )
                seed["status"] = "testing"
            return seed, replay

    def _initial_hypothesis_context(
        self, request: ScientificLearningSeedRequest, seed_id: str, seed: LearningSeedProposal
    ) -> LearningHypothesisRequest:
        trajectories = self._load_trajectories(
            request, seed.source_entry_version_ids, seed.focus_object_ids
        )
        owners, active = self._owners_and_active(
            request, seed_id, seed.focus_object_ids, trajectories
        )
        return LearningHypothesisRequest(
            seed_id=seed_id,
            hypothesis=seed.hypothesis,
            population_scope=seed.population_scope,
            why_useful=seed.why_useful,
            trajectories=trajectories,
            owner_candidates=owners,
            active_synthesized_entries=active,
        )

    def _load_trajectories(
        self,
        request: ScientificLearningSeedRequest,
        entry_version_ids: tuple[str, ...],
        focus_object_ids: tuple[ObjectId, ...],
    ) -> tuple[LearningTrajectory, ...]:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT entry.entry_id, entry.object_id, entry.grounded_object_ids
                FROM semantic_runs.object_local_state_entry_versions AS entry
                JOIN semantic_runs.object_local_state_effects AS effect
                  ON effect.tenant_id=entry.tenant_id
                 AND effect.effect_id=entry.formation_effect_id
                WHERE entry.tenant_id=%s AND entry.entry_version_id=ANY(%s)
                  AND entry.formation_mode='observed'
                  AND effect.created_at<=%s AND effect.object_version<=%s
                """,
                (
                    str(request.tenant_id),
                    list(entry_version_ids),
                    request.snapshot.frozen_at,
                    request.snapshot.object_cutoff_version,
                ),
            )
            sources = list(cursor.fetchall())
            if len(sources) != len(set(entry_version_ids)):
                raise SemanticRunConflict("Learning seed source State is unavailable")
            source_entry_ids = tuple(sorted({row["entry_id"] for row in sources}))
            neighborhood = {
                *focus_object_ids,
                *(ObjectId(row["object_id"]) for row in sources),
                *(ObjectId(item) for row in sources for item in row["grounded_object_ids"]),
            }
            cursor.execute(
                """
                SELECT DISTINCT entry.entry_id
                FROM semantic_runs.object_local_state_entry_versions AS entry
                JOIN semantic_runs.object_local_state_effects AS effect
                  ON effect.tenant_id=entry.tenant_id
                 AND effect.effect_id=entry.formation_effect_id
                WHERE entry.tenant_id=%s AND entry.formation_mode='observed'
                  AND entry.dimension IS NOT NULL
                  AND effect.created_at<=%s AND effect.object_version<=%s
                  AND (entry.object_id=ANY(%s) OR entry.grounded_object_ids && %s::text[])
                ORDER BY entry.entry_id LIMIT 12
                """,
                (
                    str(request.tenant_id),
                    request.snapshot.frozen_at,
                    request.snapshot.object_cutoff_version,
                    [str(item) for item in neighborhood],
                    [str(item) for item in neighborhood],
                ),
            )
            neighborhood_entry_ids = tuple(row["entry_id"] for row in cursor.fetchall())
            entry_ids = tuple(dict.fromkeys((*source_entry_ids, *neighborhood_entry_ids)))[:12]
            return self._trajectory_rows(cursor, request, entry_ids)

    def _trajectory_rows(
        self, cursor: Any, request: ScientificLearningSeedRequest, entry_ids: tuple[str, ...]
    ) -> tuple[LearningTrajectory, ...]:
        trajectories: list[LearningTrajectory] = []
        for entry_id in entry_ids[:12]:
            cursor.execute(
                """
                SELECT entry.*, effect.state_version, effect.effect_digest AS state_effect_digest
                FROM semantic_runs.object_local_state_entry_versions AS entry
                JOIN semantic_runs.object_local_state_effects AS effect
                  ON effect.tenant_id=entry.tenant_id AND effect.effect_id=entry.formation_effect_id
                WHERE entry.tenant_id=%s AND entry.entry_id=%s AND entry.formation_mode='observed'
                  AND entry.learning_sequence IS NOT NULL
                  AND effect.created_at<=%s AND effect.object_version<=%s
                ORDER BY entry.learning_sequence DESC LIMIT 8
                """,
                (
                    str(request.tenant_id),
                    entry_id,
                    request.snapshot.frozen_at,
                    request.snapshot.object_cutoff_version,
                ),
            )
            rows = list(reversed(cursor.fetchall()))
            rows = [
                row
                for row in rows
                if _current_evidence_visible(
                    cursor,
                    request.tenant_id,
                    request.principal,
                    _entry_support_closure(cursor, request.tenant_id, row)[0],
                )
            ]
            if not rows:
                continue
            entries = tuple(
                sorted(
                    (
                        LearningStateEntryVersion(
                            object_id=ObjectId(row["object_id"]),
                            state_version=int(row["state_version"]),
                            state_effect_digest=row["state_effect_digest"],
                            entry_version_id=row["entry_version_id"],
                            dimension=row["dimension"],
                            statement=_learning_statement(row),
                        )
                        for row in rows
                    ),
                    key=lambda item: (
                        str(item.object_id),
                        item.state_version,
                        item.entry_version_id,
                    ),
                )
            )
            trajectories.append(
                LearningTrajectory(
                    trajectory_id=f"episode:{entry_id}",
                    episode_id=f"object:{entries[0].object_id}",
                    access_scope_digest=request.snapshot.access_scope_digest,
                    entries=entries,
                )
            )
        return tuple(sorted(trajectories, key=lambda item: item.trajectory_id))

    def _owners_and_active(
        self,
        request: ScientificLearningSeedRequest,
        seed_id: str,
        focus_object_ids: tuple[ObjectId, ...],
        trajectories: tuple[LearningTrajectory, ...],
    ) -> tuple[tuple[LearningOwnerCandidate, ...], tuple[ActiveSynthesizedEntry, ...]]:
        trajectory_owner_ids = tuple(
            dict.fromkeys(entry.object_id for item in trajectories for entry in item.entries)
        )
        entry_version_ids = tuple(
            entry.entry_version_id for item in trajectories for entry in item.entries
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT object_id, grounded_object_ids
                FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id=%s AND entry_version_id=ANY(%s)
                """,
                (str(request.tenant_id), list(entry_version_ids)),
            )
            grounded_owner_counts: dict[ObjectId, set[ObjectId]] = {}
            for row in cursor.fetchall():
                owner_id = ObjectId(row["object_id"])
                for value in row["grounded_object_ids"]:
                    candidate_id = ObjectId(value)
                    if candidate_id != owner_id:
                        grounded_owner_counts.setdefault(candidate_id, set()).add(owner_id)
            candidate_ids = tuple(
                dict.fromkeys((*grounded_owner_counts, *focus_object_ids, *trajectory_owner_ids))
            )
            cursor.execute(
                """
                SELECT object_id, canonical_name, object_kind FROM objects.objects
                WHERE tenant_id=%s AND object_id=ANY(%s)
                """,
                (str(request.tenant_id), [str(item) for item in candidate_ids]),
            )
            by_id = {ObjectId(row["object_id"]): row for row in cursor.fetchall()}
            connector_ids = tuple(
                item
                for item, owner_ids in sorted(
                    grounded_owner_counts.items(), key=lambda pair: (-len(pair[1]), str(pair[0]))
                )
                if len(owner_ids) >= 2
                and item in by_id
                and by_id[item]["object_kind"] in {"organization", "system", "other"}
            )
            ordered_ids = tuple(
                dict.fromkeys((*connector_ids, *focus_object_ids, *trajectory_owner_ids))
            )[:8]
            owners = tuple(
                LearningOwnerCandidate(
                    object_id=item,
                    object_name=by_id[item]["canonical_name"],
                    object_kind=by_id[item]["object_kind"],
                )
                for item in ordered_ids
                if item in by_id
            )
            cursor.execute(
                """
                WITH seed_batch AS (
                    SELECT learning_run_id FROM semantic_runs.learning_seeds
                    WHERE tenant_id=%s AND seed_id=%s
                ), sibling_runs AS (
                    SELECT terminal_outcome #>> '{state_write,learning_invocation_id}' AS run_id
                    FROM semantic_runs.learning_seeds
                    WHERE tenant_id=%s
                      AND learning_run_id=(SELECT learning_run_id FROM seed_batch)
                      AND seed_id<>%s AND status='completed'
                      AND terminal_outcome->'state_write' <> 'null'::jsonb
                ), heads AS (
                    SELECT DISTINCT ON (object_id) * FROM semantic_runs.object_local_state_effects
                    WHERE tenant_id=%s AND access_scope_digest=%s AND object_id=ANY(%s)
                      AND ((created_at<=%s AND object_version<=%s)
                           OR semantic_run_id IN (SELECT run_id FROM sibling_runs))
                    ORDER BY object_id, state_version DESC
                )
                SELECT entry.* FROM heads
                CROSS JOIN LATERAL unnest(heads.active_entry_version_ids) active(entry_version_id)
                JOIN semantic_runs.object_local_state_entry_versions entry
                  ON entry.tenant_id=heads.tenant_id
                 AND entry.entry_version_id=active.entry_version_id
                WHERE entry.formation_mode='synthesized' ORDER BY entry.entry_version_id
                """,
                (
                    str(request.tenant_id),
                    seed_id,
                    str(request.tenant_id),
                    seed_id,
                    str(request.tenant_id),
                    request.snapshot.access_scope_digest,
                    [str(item) for item in ordered_ids],
                    request.snapshot.frozen_at,
                    request.snapshot.object_cutoff_version,
                ),
            )
            active = tuple(
                ActiveSynthesizedEntry(
                    owner_object_id=ObjectId(row["object_id"]),
                    entry_version_id=row["entry_version_id"],
                    dimension=row["dimension"],
                    statement=row["statement"],
                )
                for row in cursor.fetchall()
            )
            if len(active) > 16:
                raise SemanticRunConflict("Learning synthesized context exceeds its complete bound")
        if not owners:
            raise SemanticRunConflict("Learning seed has no authorized owner")
        return owners, active

    def _call_hypothesis_model(
        self,
        request: ScientificLearningSeedRequest,
        seed_id: str,
        attempt_number: int,
        model_request: LearningHypothesisRequest,
    ) -> LearningHypothesisOutput:
        request_payload = model_request.model_dump(mode="json")
        request_digest = _digest(request_payload)
        context_digest = _digest({"snapshot": request.snapshot.model_dump(mode="json")})
        config_digest = _digest({"version": SCIENTIFIC_LEARNING_VERSION})
        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            connection.execute(
                """
                INSERT INTO semantic_runs.runs (
                    tenant_id, semantic_run_id, mode, request_digest, context_digest, config_digest,
                    provider_id, model_version, prompt_version, protocol_version, retrieval_version,
                    visible_handles, status, created_at, updated_at
                ) VALUES (%s,%s,'learning',%s,%s,%s,'configured-learning-model','configured',%s,%s,
                          'bounded-scientific-search','[]'::jsonb,'active',%s,%s)
                ON CONFLICT (tenant_id, semantic_run_id) DO NOTHING
                """,
                (
                    str(request.tenant_id),
                    seed_id,
                    _digest({"seed_id": seed_id}),
                    context_digest,
                    config_digest,
                    SCIENTIFIC_LEARNING_PROMPT_VERSION,
                    SCIENTIFIC_LEARNING_VERSION,
                    now,
                    now,
                ),
            )
            run_row = connection.execute(
                """
                SELECT mode, context_digest, config_digest FROM semantic_runs.runs
                WHERE tenant_id=%s AND semantic_run_id=%s FOR UPDATE
                """,
                (str(request.tenant_id), seed_id),
            ).fetchone()
            if run_row is None or tuple(run_row) != (
                "learning",
                context_digest,
                config_digest,
            ):
                raise SemanticRunConflict("Learning seed replay changed its frozen context")
            changed = connection.execute(
                """
                INSERT INTO semantic_runs.attempts (
                    tenant_id, semantic_run_id, attempt_number, attempt_id, request_digest,
                    status, started_at
                ) VALUES (%s,%s,%s,%s,%s,'inflight',%s) ON CONFLICT DO NOTHING
                """,
                (
                    str(request.tenant_id),
                    seed_id,
                    attempt_number,
                    f"{seed_id}:attempt:{attempt_number}",
                    request_digest,
                    now,
                ),
            ).rowcount
            if changed != 1:
                raise SemanticRunConflict("Learning hypothesis attempt already exists")
            connection.execute(
                """
                UPDATE semantic_runs.runs SET status='model_inflight', updated_at=%s
                WHERE tenant_id=%s AND semantic_run_id=%s
                """,
                (now, str(request.tenant_id), seed_id),
            )
        output = self._model.test_learning_hypothesis(model_request)
        payload = output.model_dump(mode="json")
        with self._connect() as connection, connection.transaction():
            changed = connection.execute(
                """
                UPDATE semantic_runs.attempts SET status='completed', response_json=%s::jsonb,
                    response_digest=%s, completed_at=%s
                WHERE tenant_id=%s AND semantic_run_id=%s
                  AND attempt_number=%s AND status='inflight'
                """,
                (
                    json.dumps(payload),
                    _digest(payload),
                    self._clock.now(),
                    str(request.tenant_id),
                    seed_id,
                    attempt_number,
                ),
            ).rowcount
            if changed != 1:
                raise SemanticJournalError("Learning hypothesis response acknowledgement changed")
            connection.execute(
                """
                UPDATE semantic_runs.runs
                SET status='active', semantic_calls=semantic_calls+1, updated_at=%s
                WHERE tenant_id=%s AND semantic_run_id=%s
                """,
                (self._clock.now(), str(request.tenant_id), seed_id),
            )
        return output

    def _load_attempts(self, tenant_id: TenantId, seed_id: str) -> dict[int, dict[str, Any]]:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT * FROM semantic_runs.attempts
                WHERE tenant_id=%s AND semantic_run_id=%s ORDER BY attempt_number
                """,
                (str(tenant_id), seed_id),
            )
            return {int(row["attempt_number"]): row for row in cursor.fetchall()}

    def _execute_search(
        self,
        request: ScientificLearningSeedRequest,
        seed_id: str,
        attempt_number: int,
        search_ordinal: int,
        questions: tuple[str, ...],
        focus_object_ids: tuple[ObjectId, ...],
    ) -> LearningSearchRound:
        search_request = SearchRequest(
            questions=questions,
            snapshot=request.snapshot,
            anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
            budget=RetrievalBudget(max_results=16, max_characters=20_000),
        )
        result = self._retrieval.search(request.tenant_id, request.principal, search_request)
        state = self._object_states.search_current(
            request.tenant_id,
            request.principal,
            request.snapshot,
            " ".join(questions),
            seed_object_ids=focus_object_ids,
            max_objects=4,
            max_entries=8,
            max_characters=8_000,
        )
        entry_ids = tuple(
            entry.entry_version_id
            for target in state.targets
            if target.current is not None
            for entry in target.current.active_entries
            if entry.formation_mode == "observed"
        )
        trajectories = (
            self._load_trajectories(request, entry_ids, focus_object_ids) if entry_ids else ()
        )
        evidence = tuple(
            LearningEvidenceObservation(
                evidence_handle=str(item.handle),
                content=item.content[:4_000],
                source_locator=item.source_locator,
                recorded_at=item.recorded_at,
            )
            for item in result.results.visible_evidence[:16]
        )
        digest = search_result_digest(result)
        request_digest = _digest(search_request.model_dump(mode="json"))
        with self._connect() as connection, connection.transaction():
            inserted = connection.execute(
                """
                INSERT INTO semantic_runs.searches (
                    tenant_id, semantic_run_id, search_ordinal, attempt_number, request_json,
                    request_digest, result_digest, result_summary, completed_at
                ) VALUES (%s,%s,%s,%s,%s::jsonb,%s,%s,%s::jsonb,%s)
                ON CONFLICT (tenant_id, semantic_run_id, search_ordinal) DO NOTHING
                """,
                (
                    str(request.tenant_id),
                    seed_id,
                    search_ordinal,
                    attempt_number,
                    search_request.model_dump_json(),
                    request_digest,
                    digest,
                    json.dumps(redacted_search_summary(result)),
                    self._clock.now(),
                ),
            ).rowcount
            row = connection.execute(
                """
                SELECT request_digest, result_digest FROM semantic_runs.searches
                WHERE tenant_id=%s AND semantic_run_id=%s AND search_ordinal=%s
                """,
                (str(request.tenant_id), seed_id, search_ordinal),
            ).fetchone()
            if row is None or tuple(row) != (request_digest, digest):
                raise SemanticRunConflict("replayed Learning Search receipt changed")
            if inserted:
                connection.execute(
                    """
                    UPDATE semantic_runs.runs
                    SET search_count=search_count+1, updated_at=%s
                    WHERE tenant_id=%s AND semantic_run_id=%s
                    """,
                    (self._clock.now(), str(request.tenant_id), seed_id),
                )
        return LearningSearchRound(
            ordinal=search_ordinal,
            questions=questions,
            trajectories=trajectories,
            evidence=evidence,
            result_digest=digest,
        )

    def _merge_search_trajectories(
        self, request: LearningHypothesisRequest, search: LearningSearchRound
    ) -> LearningHypothesisRequest:
        selected = list(request.trajectories)
        known = {item.trajectory_id for item in selected}
        for item in search.trajectories:
            if item.trajectory_id not in known and len(selected) < 12:
                selected.append(item)
                known.add(item.trajectory_id)
        selected.sort(key=lambda item: item.trajectory_id)
        return request.model_copy(update={"trajectories": tuple(selected)})

    def _apply_final_output(
        self,
        request: ScientificLearningSeedRequest,
        seed_id: str,
        model_request: LearningHypothesisRequest,
        output: LearningHypothesisOutput,
        *,
        provider_calls: int,
        search_count: int,
    ) -> ScientificLearningSeedOutcome:
        trajectories = {item.trajectory_id: item for item in model_request.trajectories}
        assessments = {item.trajectory_id: item for item in output.trajectory_assessments}
        if set(assessments) != set(trajectories):
            raise ValueError("Learning final decision must assess every issued trajectory")
        basis_trajectory_ids = tuple(
            sorted(
                item.trajectory_id
                for item in output.trajectory_assessments
                if "basis" in item.roles
            )
        )
        falsification_test_trajectory_ids = tuple(
            sorted(
                item.trajectory_id
                for item in output.trajectory_assessments
                if "falsification_test" in item.roles
            )
        )
        counterexample_trajectory_ids = tuple(
            sorted(
                item.trajectory_id
                for item in output.trajectory_assessments
                if "counterexample" in item.roles
            )
        )
        supporting_entries = tuple(
            sorted(
                entry.entry_version_id
                for trajectory_id in basis_trajectory_ids
                for entry in trajectories[trajectory_id].entries
            )
        )
        if output.decision == "no_candidate":
            return ScientificLearningSeedOutcome(
                tenant_id=request.tenant_id,
                seed_id=seed_id,
                disposition="no_candidate",
                provider_calls=provider_calls,
                search_count=search_count,
                reason=output.reason,
                completed_at=self._clock.now(),
            )
        if output.decision == "investigation":
            assert output.question and output.why_it_matters and output.resolving_criterion
            issued_owners = {item.object_id for item in model_request.owner_candidates}
            focus_object_ids = output.focus_object_ids or tuple(
                sorted(
                    {
                        entry.object_id
                        for trajectory_id in basis_trajectory_ids
                        for entry in trajectories[trajectory_id].entries
                    },
                    key=str,
                )[:8]
            )
            if not set(focus_object_ids) <= issued_owners:
                raise ValueError("Learning Investigation referenced an unissued Object")
            evidence_ids, compartments = self._state_basis_evidence(request, supporting_entries)
            effect = InvestigationOpenEffect(
                effect_ordinal=1,
                question=output.question,
                normalized_question=normalize_investigation_question(output.question),
                materiality=output.why_it_matters,
                resolution_need=output.resolving_criterion,
                focus_object_ids=focus_object_ids,
                seed_evidence_ids=evidence_ids[:8],
                access_compartments=compartments,
            )
            receipt = self._investigations.apply_effects(
                request.tenant_id,
                RunId(seed_id),
                (effect,),
                (),
                max_open=100,
                inactivity_window=10_000,
            )
            ids = (*receipt.opened_investigation_ids, *receipt.deduplicated_investigation_ids)
            return ScientificLearningSeedOutcome(
                tenant_id=request.tenant_id,
                seed_id=seed_id,
                disposition="investigation",
                provider_calls=provider_calls,
                search_count=search_count,
                investigation_ids=tuple(ids),
                reason=output.reason,
                completed_at=self._clock.now(),
            )
        assert output.owner_object_id and output.dimension and output.operation
        independent_episode_count = len(
            {trajectories[trajectory_id].episode_id for trajectory_id in basis_trajectory_ids}
        )
        if independent_episode_count < 2:
            raise ValueError("learned belief requires two independent observed episodes")
        owner_ids = tuple(item.object_id for item in model_request.owner_candidates)
        if output.owner_object_id not in owner_ids:
            raise ValueError("learned belief referenced an unissued owner")
        rejection = self._learned_basis_rejection(request, supporting_entries)
        if rejection is not None:
            return self._nonwriting_outcome(
                request, seed_id, provider_calls, search_count, rejection
            )
        trusted_owner_id, close_statement, owner_rejection = self._trusted_owner(
            request, model_request, output, basis_trajectory_ids
        )
        if trusted_owner_id is None:
            return self._nonwriting_outcome(
                request,
                seed_id,
                provider_calls,
                search_count,
                owner_rejection or "natural_owner_unavailable",
            )
        active_synthesized = self._current_synthesized_entries(request, trusted_owner_id)
        legacy_request = LearningModelRequest(
            learning_run_id=RunId(f"{seed_id}:write"),
            trajectories=model_request.trajectories,
            eligible_owner_ids_nearest_first=(
                trusted_owner_id,
                *tuple(item for item in owner_ids if item != trusted_owner_id),
            ),
            active_synthesized_entries=active_synthesized,
        )
        legacy_output = LearningModelOutput(
            decision="transition",
            operation=output.operation,
            dimension=output.dimension,
            statement=close_statement if output.operation == "close" else output.statement,
            owner_object_id=output.owner_object_id,
            target_entry_version_id=output.target_entry_version_id,
            basis_trajectory_ids=basis_trajectory_ids,
            basis_entry_version_ids=supporting_entries,
            counterexample_trajectory_ids=counterexample_trajectory_ids,
            close_disposition=output.close_disposition,
            close_reason=output.close_reason,
            reason=output.reason,
        )
        context, proposal, admission = _admit_learning_output(
            legacy_request,
            legacy_output,
            falsification_test_trajectory_ids=falsification_test_trajectory_ids,
        )
        if admission.disposition != "candidate":
            return ScientificLearningSeedOutcome(
                tenant_id=request.tenant_id,
                seed_id=seed_id,
                disposition="no_candidate",
                provider_calls=provider_calls,
                search_count=search_count,
                admission_receipt=admission,
                reason=",".join(admission.rejection_reasons),
                completed_at=self._clock.now(),
            )
        builder = PostgresLearningLoop(
            self._connect, cast(Any, self._model), self._state_writer, clock=self._clock
        )
        transition = builder._state_transition(
            LearningRunRequest(
                tenant_id=request.tenant_id,
                learning_run_id=RunId(f"{seed_id}:write"),
                learning_scope=request.learning_scope,
                principal=request.principal,
            ),
            legacy_request,
            legacy_output,
            context,
            proposal,
            admission,
        )
        state_write = self._state_writer.apply(transition)
        return ScientificLearningSeedOutcome(
            tenant_id=request.tenant_id,
            seed_id=seed_id,
            disposition="learned_belief",
            provider_calls=provider_calls,
            search_count=search_count,
            admission_receipt=admission,
            state_write=state_write,
            reason=output.reason,
            completed_at=self._clock.now(),
        )

    def _nonwriting_outcome(
        self,
        request: ScientificLearningSeedRequest,
        seed_id: str,
        provider_calls: int,
        search_count: int,
        reason: str,
    ) -> ScientificLearningSeedOutcome:
        return ScientificLearningSeedOutcome(
            tenant_id=request.tenant_id,
            seed_id=seed_id,
            disposition="no_candidate",
            provider_calls=provider_calls,
            search_count=search_count,
            reason=reason,
            completed_at=self._clock.now(),
        )

    def _learned_basis_rejection(
        self, request: ScientificLearningSeedRequest, entry_version_ids: tuple[str, ...]
    ) -> str | None:
        if len(entry_version_ids) > 64:
            return "learning_basis_state_capacity_exceeded"
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT * FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id=%s AND entry_version_id=ANY(%s)
                """,
                (str(request.tenant_id), list(entry_version_ids)),
            )
            rows = list(cursor.fetchall())
            if len(rows) != len(entry_version_ids):
                return "learning_basis_state_unavailable"
            if any(row["formation_mode"] != "observed" for row in rows):
                return "learning_basis_not_observed"
            if any(row["operation"] == "close" for row in rows):
                return "learning_basis_contains_closed_state"
            evidence_ids = {
                evidence_id
                for row in rows
                for evidence_id in _entry_support_closure(cursor, request.tenant_id, row)[0]
            }
            if len(evidence_ids) > MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE:
                return "learning_basis_evidence_capacity_exceeded"
        return None

    def _trusted_owner(
        self,
        request: ScientificLearningSeedRequest,
        model_request: LearningHypothesisRequest,
        output: LearningHypothesisOutput,
        basis_trajectory_ids: tuple[str, ...],
    ) -> tuple[ObjectId | None, str | None, str | None]:
        assert output.owner_object_id is not None
        if output.operation in {"revise", "close"}:
            target = next(
                (
                    item
                    for item in self._current_synthesized_entries(
                        request, output.owner_object_id
                    )
                    if item.entry_version_id == output.target_entry_version_id
                ),
                None,
            )
            if target is None:
                return None, None, "learning_lifecycle_target_unavailable"
            if target.dimension != output.dimension:
                return None, None, "learning_lifecycle_target_changed"
            return target.owner_object_id, target.statement, None

        trajectories = {
            item.trajectory_id: item
            for item in model_request.trajectories
            if item.trajectory_id in basis_trajectory_ids
        }
        if len({entry.object_id for item in trajectories.values() for entry in item.entries}) < 2:
            return None, None, "natural_owner_requires_distinct_objects"
        entry_ids = [
            entry.entry_version_id for item in trajectories.values() for entry in item.entries
        ]
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT entry_version_id, object_id, grounded_object_ids
                FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id=%s AND entry_version_id=ANY(%s)
                """,
                (str(request.tenant_id), entry_ids),
            )
            rows = {row["entry_version_id"]: row for row in cursor.fetchall()}
            if len(rows) != len(entry_ids):
                return None, None, "natural_owner_basis_unavailable"
            connector_sets: list[set[ObjectId]] = []
            for trajectory in trajectories.values():
                owners = {entry.object_id for entry in trajectory.entries}
                connector_sets.append(
                    {
                        ObjectId(value)
                        for entry in trajectory.entries
                        for value in rows[entry.entry_version_id]["grounded_object_ids"]
                        if ObjectId(value) not in owners
                    }
                )
            common = set.intersection(*connector_sets) if connector_sets else set()
            if not common:
                return None, None, "natural_owner_unavailable"
            cursor.execute(
                """
                SELECT object_id FROM objects.objects
                WHERE tenant_id=%s AND object_id=ANY(%s)
                  AND object_kind IN ('organization','system','other')
                  AND created_registry_version<=%s
                """,
                (
                    str(request.tenant_id),
                    [str(item) for item in common],
                    request.snapshot.object_cutoff_version,
                ),
            )
            eligible = tuple(ObjectId(row["object_id"]) for row in cursor.fetchall())
        if len(eligible) != 1:
            reason = "natural_owner_ambiguous" if eligible else "natural_owner_unavailable"
            return None, None, reason
        if output.owner_object_id != eligible[0]:
            return None, None, "wrong_natural_owner"
        return eligible[0], None, None

    def _current_synthesized_entries(
        self, request: ScientificLearningSeedRequest, owner_object_id: ObjectId
    ) -> tuple[ActiveSynthesizedEntry, ...]:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                WITH head AS (
                    SELECT * FROM semantic_runs.object_local_state_effects
                    WHERE tenant_id=%s AND object_id=%s AND access_scope_digest=%s
                    ORDER BY state_version DESC LIMIT 1
                )
                SELECT entry.* FROM head
                CROSS JOIN LATERAL unnest(head.active_entry_version_ids) active(entry_version_id)
                JOIN semantic_runs.object_local_state_entry_versions entry
                  ON entry.tenant_id=head.tenant_id
                 AND entry.entry_version_id=active.entry_version_id
                WHERE entry.formation_mode='synthesized'
                ORDER BY entry.entry_version_id
                """,
                (
                    str(request.tenant_id),
                    str(owner_object_id),
                    request.snapshot.access_scope_digest,
                ),
            )
            rows = cursor.fetchall()
        if len(rows) > 16:
            raise SemanticRunConflict(
                "Learning synthesized owner context exceeds its complete bound"
            )
        return tuple(
            ActiveSynthesizedEntry(
                owner_object_id=ObjectId(row["object_id"]),
                entry_version_id=row["entry_version_id"],
                dimension=row["dimension"],
                statement=row["statement"],
            )
            for row in rows
        )

    def _state_basis_evidence(
        self, request: ScientificLearningSeedRequest, entry_version_ids: tuple[str, ...]
    ) -> tuple[tuple[EvidenceId, ...], tuple[str, ...]]:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT * FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id=%s AND entry_version_id=ANY(%s)
                """,
                (str(request.tenant_id), list(entry_version_ids)),
            )
            rows = list(cursor.fetchall())
            if len(rows) != len(entry_version_ids) or any(
                row["formation_mode"] != "observed" for row in rows
            ):
                raise ValueError("Learning support must be visible observed State")
            evidence_ids = tuple(
                sorted(
                    {
                        item
                        for row in rows
                        for item in _entry_support_closure(cursor, request.tenant_id, row)[0]
                    },
                    key=str,
                )
            )
            if not evidence_ids or not _current_evidence_visible(
                cursor, request.tenant_id, request.principal, evidence_ids
            ):
                raise ValueError("Learning support Evidence is unavailable")
            cursor.execute(
                """
                SELECT access_compartments FROM evidence.items
                WHERE tenant_id=%s AND evidence_id=ANY(%s)
                """,
                (str(request.tenant_id), [str(item) for item in evidence_ids[:8]]),
            )
            compartments = tuple(
                sorted({item for row in cursor.fetchall() for item in row["access_compartments"]})
            )
        return evidence_ids, compartments

    def _complete_seed(
        self, tenant_id: TenantId, seed_id: str, outcome: ScientificLearningSeedOutcome
    ) -> ScientificLearningSeedOutcome:
        with self._connect() as connection, connection.transaction():
            changed = connection.execute(
                """
                UPDATE semantic_runs.learning_seeds
                SET status='completed', terminal_outcome=%s::jsonb, updated_at=%s
                WHERE tenant_id=%s AND seed_id=%s AND status='testing'
                """,
                (outcome.model_dump_json(), outcome.completed_at, str(tenant_id), seed_id),
            ).rowcount
            if changed != 1:
                raise SemanticRunConflict("Learning seed completion changed")
            connection.execute(
                """
                UPDATE semantic_runs.runs
                SET status='completed', terminal_outcome=%s::jsonb, updated_at=%s
                WHERE tenant_id=%s AND semantic_run_id=%s AND status='active'
                """,
                (outcome.model_dump_json(), outcome.completed_at, str(tenant_id), seed_id),
            )
        return outcome

    def _fail_seed(self, tenant_id: TenantId, seed_id: str, code: str) -> None:
        with self._connect() as connection, connection.transaction():
            connection.execute(
                """
                UPDATE semantic_runs.learning_seeds
                SET status='failed', error_code=%s, updated_at=%s
                WHERE tenant_id=%s AND seed_id=%s AND status='testing'
                """,
                (code, self._clock.now(), str(tenant_id), seed_id),
            )


def _learning_statement(row: dict[str, Any]) -> str:
    """Project every persisted State transition into nonempty Learning-visible meaning."""

    statement = row.get("statement")
    if isinstance(statement, str) and statement.strip():
        return statement
    if row.get("operation") != "close":
        raise SemanticRunConflict("Learning State version has no semantic statement")
    dimension = row.get("dimension")
    disposition = row.get("close_disposition")
    reason = row.get("close_reason")
    if (
        not isinstance(dimension, str)
        or not dimension.strip()
        or not isinstance(disposition, str)
        or not disposition.strip()
        or not isinstance(reason, str)
        or not reason.strip()
    ):
        raise SemanticRunConflict("Learning closure is missing its persisted meaning")
    return f"Closed {dimension} ({disposition.replace('_', ' ')}): {reason}"


def render_learning_discovery_prompt(request: LearningDiscoveryRequest) -> str:
    payload = request.model_dump(mode="json")
    return """You are discovering candidates for automatic Learning about this organization.

Do not summarize the frontier. Identify at most four consequential hypotheses that might compress
multiple independent episodes into reusable, falsifiable company understanding. A hypothesis may
describe a pattern, relationship, condition, regime change, or unresolved question. Do not claim it
is true yet. Give every frontier entry exactly one disposition: assign it to one seed, or dismiss it
as not suggesting a useful reusable hypothesis. A seed may contain at most twelve State-entry
versions; dismiss lower-value members instead of exceeding that bound. Use only issued Object and
State-entry-version IDs.

FROZEN FRONTIER
""" + json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def render_learning_hypothesis_prompt(request: LearningHypothesisRequest) -> str:
    payload = request.model_dump(mode="json")
    return """You are testing reusable hypotheses about how this organization behaves.

Form a falsifiable theory, then try to break it. Your job is not to summarize what happened. Answer
four questions: who belongs in the population; what condition differs and what comparison tests
that difference; whether the condition changes the outcome relative to the comparison; and what
observation would most strongly weaken or falsify the claim.

Define the population through structural or contextual properties independent of the tested
condition and outcome. Never exclude an episode merely because it lacks the suspected condition,
has a different outcome, or weakens the hypothesis. Those episodes are often the most informative
comparisons. An in-scope trajectory may simultaneously contribute to the basis, provide a
comparison, perform a falsification test, and be a counterexample. Out-of-scope episodes must have
an independently meaningful workflow, regime, segment, product, time-period, or operating-context
difference. Do not infer causality from ordering or correlation alone.

An issued trajectory can instead be relevant context without being a population episode. Mark it
out_of_scope with the single context role and explain why it is outside the population when it
defines a shared workflow, environment, or structural setting that helps interpret the episodes.
Context may shape the theory, but it is never independent support: never combine context with
basis, comparison, falsification_test, or counterexample. Leave roles empty for an out-of-scope
trajectory that is not useful context.

Use basis for every in-scope population trajectory whose contents establish or materially
constrain the final claim, including comparison controls and counterexamples when the claim depends
on them. Use comparison for the relevant baseline, falsification_test for a trajectory that could
have weakened the claim, and counterexample when it actually contradicts or limits the claim.
If a trajectory belongs to the population but its particular State question neither establishes nor
materially constrains this hypothesis, keep it in_scope with an empty role list; do not exclude it
or invent a role merely for accounting.

Search only to test a concrete hypothesis when visible trajectories do not already provide an
adequate falsification test. Ask what would make the claim stronger, weaker, narrower, or false.
Before learning from a small comparison that perfectly separates condition and outcome but contains
no direct counterexample, Search once for the concrete reversal that would break that relationship.
Previously synthesized beliefs may guide where you look but are never independent support. Only
issued observed State trajectories establish a learned belief; retrieved Evidence may inspect or
challenge them.

Choose exactly one result. Use NO_CANDIDATE when the pattern is generic, falsified,
non-discriminating, already represented, or would not change future expectations. Use
INVESTIGATION for a consequential resolvable hypothesis whose comparison or support is
insufficient. Use LEARNED_BELIEF only when at least two independent episodes support a scoped claim,
an explicit falsification test was attempted, the claim survived, and knowing it would materially
improve future interpretation, prediction, investigation, or action for another in-scope episode.
A learned belief belongs on the one shared issued Object that gives the population relationship its
durable context, never on an exemplar episode. If no such shared owner exists, use INVESTIGATION or
NO_CANDIDATE. Revise
an active belief only when evidence materially changes its population, conditions, regime,
strength, counterexamples, expected outcome, or predictive implication; never revise for wording
alone. Assess every issued trajectory exactly once and use only issued IDs and an issued owner.
A learned statement must include its actual limits and be no more causal than the evidence permits.
For NO_CANDIDATE, fill trajectory_assessments and falsification_result. For INVESTIGATION and
LEARNED_BELIEF, explicitly fill population_scope, condition, comparison,
outcome, trajectory_assessments, falsification_target, and falsification_result. For LEARNED_BELIEF,
also fill predictive_or_interpretive_value. Do not leave those required fields null and restate them
only inside reason, question, why_it_matters, or resolving_criterion.
An Investigation's focus Objects are retrieval routes, not owners of its conclusion. Include only
natural issued routing Objects. If no such subset is natural for a cross-Object question, leave
focus_object_ids empty; trusted runtime will derive up to eight routes from the basis trajectories.
Never invent a focus Object merely to satisfy the transport.
The transport includes every possible field. For fields irrelevant to the chosen decision, return
null for nullable values and empty arrays for list values; they carry no semantic action.

FROZEN HYPOTHESIS CONTEXT
""" + json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
