from contextlib import AbstractContextManager
from enum import StrEnum
from typing import Annotated, Protocol

from pydantic import Field, model_validator

from fyralis.foundation import Contract
from fyralis.retrieval import SearchReplayPayload, SearchRequest, SearchResultBundle
from fyralis.semantic_loop.goal_lookup import GoalLookupReceipt
from fyralis.semantic_loop.goals import GoalDisposition, GoalSnapshot
from fyralis.semantic_loop.investigations import InvestigationActivation
from fyralis.semantic_loop.object_states import ObjectLocalStateSnapshot
from fyralis.semantic_loop.types import (
    SemanticRunOutcome,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
)


class JournalRunStatus(StrEnum):
    ACTIVE = "active"
    MODEL_INFLIGHT = "model_inflight"
    COMPLETED = "completed"


class JournalAttemptStatus(StrEnum):
    INFLIGHT = "inflight"
    COMPLETED = "completed"
    FAILED = "failed"


class JournalAttempt(Contract):
    attempt_number: int
    attempt_id: str
    request_digest: str
    status: JournalAttemptStatus
    response: SemanticTurnResponse | None = None
    error_code: str | None = None


class JournalSearch(Contract):
    search_ordinal: int
    attempt_number: int
    request: SearchRequest
    result_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    replay_payload: SearchReplayPayload | None = None
    tool_result_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    elapsed_milliseconds: Annotated[int, Field(ge=0)] | None = None

    @model_validator(mode="after")
    def complete_replay_receipt(self) -> "JournalSearch":
        replay_fields = (
            self.replay_payload,
            self.tool_result_digest,
            self.elapsed_milliseconds,
        )
        if any(value is not None for value in replay_fields) and not all(
            value is not None for value in replay_fields
        ):
            raise ValueError("inline Search replay receipt must be complete")
        return self


class JournalSnapshot(Contract):
    status: JournalRunStatus
    semantic_calls: int
    search_count: int
    repair_count: int
    attempts: tuple[JournalAttempt, ...]
    searches: tuple[JournalSearch, ...]
    investigation_context: InvestigationActivation | None = None
    object_state_context: ObjectLocalStateSnapshot | None = None
    goal_context: GoalSnapshot | None = None
    goal_lookups: tuple[GoalLookupReceipt, ...] = ()
    goal_disposition: GoalDisposition | None = None
    terminal_outcome: SemanticRunOutcome | None = None


class SemanticRunLease(Contract):
    owner: str
    generation: int


class RunJournal(Protocol):
    def claim(self, request: SemanticRunRequest) -> AbstractContextManager[SemanticRunLease]: ...

    def begin_or_load(self, request: SemanticRunRequest) -> JournalSnapshot: ...

    def begin_attempt(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        turn: SemanticTurnRequest,
    ) -> JournalAttempt: ...

    def record_investigation_context(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        context: InvestigationActivation,
    ) -> None: ...

    def record_object_state_context(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        context: ObjectLocalStateSnapshot,
    ) -> None: ...

    def record_goal_lookup(
        self, request: SemanticRunRequest, lease: SemanticRunLease, receipt: GoalLookupReceipt
    ) -> None: ...

    def record_goal_context(
        self, request: SemanticRunRequest, lease: SemanticRunLease, context: GoalSnapshot
    ) -> None: ...

    def record_goal_disposition(
        self, request: SemanticRunRequest, lease: SemanticRunLease, disposition: GoalDisposition
    ) -> None: ...

    def complete_attempt(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        response: SemanticTurnResponse,
    ) -> None: ...

    def mark_attempt_error(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        error_code: str,
    ) -> None: ...

    def fail_attempt(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        error_code: str,
    ) -> None: ...

    def record_search(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        search_ordinal: int,
        search_request: SearchRequest,
        result: SearchResultBundle,
        *,
        replay_payload: SearchReplayPayload | None = None,
        tool_result_digest: str | None = None,
        elapsed_milliseconds: int | None = None,
    ) -> None: ...

    def fail_inflight(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        outcome: SemanticRunOutcome,
    ) -> None: ...

    def mark_terminal(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        outcome: SemanticRunOutcome,
    ) -> None: ...
