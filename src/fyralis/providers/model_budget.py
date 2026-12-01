import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from threading import Lock
from typing import Any

from fyralis.foundation import UsageAccounting
from fyralis.semantic_loop import (
    CallbackCapability,
    DeadlineModel,
    InlineSearchCapableModel,
    InlineSearchExecutor,
    InlineSearchQuestions,
    InlineSearchResult,
    PayloadRenderer,
    PromptRenderer,
    SearchCall,
    SemanticModel,
    SemanticModelPreflightError,
    SemanticTurnRequest,
    SemanticTurnResponse,
    supports_model_callback,
)


class PhysicalCallLimitExceeded(RuntimeError):
    """The configured call allowance was exhausted before another call began."""


class RenderedPromptLimitExceeded(SemanticModelPreflightError):
    """The rendered provider prompt exceeded the frozen pre-call quality limit."""

    def __init__(self, *, rendered_characters: int, limit: int) -> None:
        self.rendered_characters = rendered_characters
        self.limit = limit
        super().__init__(f"rendered_prompt_limit[{rendered_characters}]")


@dataclass(frozen=True)
class ModelPricing:
    input_microusd_per_million_tokens: int = 0
    output_microusd_per_million_tokens: int = 0

    def __post_init__(self) -> None:
        if (
            self.input_microusd_per_million_tokens < 0
            or self.output_microusd_per_million_tokens < 0
        ):
            raise ValueError("model pricing cannot be negative")


@dataclass(frozen=True)
class PromptComponentSizes:
    """Character sizes of the trusted semantic-request components sent to a model."""

    instructions: int
    trigger: int
    current_propositions: int
    historical_propositions: int
    directly_affected_propositions: int
    visible_evidence: int
    objects_and_sources: int
    retrieval_metadata: int
    search_history: int
    capabilities_and_handles: int
    other_request_structure: int
    provider_wrapper: int
    investigations: int = 0
    provider_projection: int = 0
    record_catalog: int = 0
    object_dossier_index: int = 0
    unresolved_evidence: int = 0


@dataclass(frozen=True)
class ModelCallRecord:
    ordinal: int
    semantic_phase: str
    semantic_request_characters: int
    rendered_prompt_characters: int
    usage: UsageAccounting
    succeeded: bool
    token_counts_are_estimates: bool
    response_schema_characters: int = 0
    effective_input_characters: int = 0
    reported_input_tokens: int | None = None
    reported_cached_input_tokens: int | None = None
    reported_output_tokens: int | None = None
    reported_reasoning_output_tokens: int | None = None
    response_kind: str | None = None
    error_type: str | None = None
    failure_category: str | None = None
    prompt_component_sizes: PromptComponentSizes | None = None
    semantic_run_id: str | None = None
    inline_search_calls: int = 0
    inline_search_questions: int = 0
    inline_search_request_digests: tuple[str, ...] = ()
    inline_search_result_digests: tuple[str, ...] = ()
    inline_search_tool_result_digests: tuple[str, ...] = ()
    inline_search_elapsed_milliseconds: int = 0


@dataclass(frozen=True)
class _InlineSearchAccounting:
    calls: int
    questions: int
    request_digests: tuple[str, ...]
    result_digests: tuple[str, ...]
    tool_result_digests: tuple[str, ...]
    elapsed_milliseconds: int


class BudgetedModelAdapter:
    """Hard-cap an explicitly supplied model and retain per-physical-call accounting.

    Construction and inspection are provider-free. A physical call happens only when the caller
    explicitly invokes ``deliberate``. The physical-call reservation is in memory; durable
    completion sinks are not crash-safe reservation journals. Token estimates are labelled when
    the delegate does not report usage, and do not enforce an in-flight inference-token ceiling.
    """

    def __init__(
        self,
        delegate: SemanticModel,
        *,
        physical_call_limit: int,
        pricing: ModelPricing | None = None,
        prior_records: Sequence[ModelCallRecord] = (),
        record_sink: Callable[[ModelCallRecord], None] | None = None,
        rendered_prompt_character_limit: int | None = None,
    ) -> None:
        if physical_call_limit < 0:
            raise ValueError("physical call limit cannot be negative")
        if rendered_prompt_character_limit is not None and rendered_prompt_character_limit <= 0:
            raise ValueError("rendered prompt character limit must be positive")
        self._delegate = delegate
        self._physical_call_limit = physical_call_limit
        self._pricing = pricing or ModelPricing()
        self._records = sorted(prior_records, key=lambda item: item.ordinal)
        self._records_lock = Lock()
        self._charged_calls = len(self._records)
        self._record_sink = record_sink
        self._rendered_prompt_character_limit = rendered_prompt_character_limit
        if len(self._records) > physical_call_limit:
            raise ValueError("prior calls exceed the physical-call limit")
        if tuple(item.ordinal for item in self._records) != tuple(range(1, len(self._records) + 1)):
            raise ValueError("prior call ordinals must be contiguous")

    @property
    def call_timeout_seconds(self) -> float:
        return (
            self._delegate.call_timeout_seconds if isinstance(self._delegate, DeadlineModel) else 0
        )

    @property
    def records(self) -> tuple[ModelCallRecord, ...]:
        with self._records_lock:
            if self._charged_calls != len(self._records):
                raise RuntimeError("cannot export call records while a charged call is unsettled")
            return tuple(self._records)

    @property
    def remaining_calls(self) -> int:
        with self._records_lock:
            return self._physical_call_limit - self._charged_calls

    @property
    def usage(self) -> UsageAccounting:
        total = UsageAccounting()
        for record in self.records:
            total = total.plus(record.usage)
        return total

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        return self._recorded_deliberation(
            request,
            lambda: self._delegate.deliberate(request),
            [],
        )

    def supports_inline_search(self, request: SemanticTurnRequest) -> bool:
        return isinstance(
            self._delegate, InlineSearchCapableModel
        ) and self._delegate.supports_inline_search(request)

    @property
    def supports_investigation_lookup(self) -> bool:
        return bool(getattr(self._delegate, "supports_investigation_lookup", False))

    @property
    def supports_proposal_validation(self) -> bool:
        return bool(getattr(self._delegate, "supports_proposal_validation", False))

    @property
    def supports_goal_lookup(self) -> bool:
        return bool(getattr(self._delegate, "supports_goal_lookup", False))

    def supports_callback(
        self, request: SemanticTurnRequest, capability: CallbackCapability
    ) -> bool:
        return supports_model_callback(self._delegate, request, capability)

    def deliberate_with_search(
        self,
        request: SemanticTurnRequest,
        execute_search: InlineSearchExecutor,
        current_turn: Callable[[], SemanticTurnRequest],
        lookup_investigations: Callable[[dict[str, object]], dict[str, object]] | None = None,
        lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        validate_proposal: Callable[[SemanticTurnResponse], tuple[str, ...]] | None = None,
    ) -> SemanticTurnResponse:
        delegate = self._delegate
        if not isinstance(delegate, InlineSearchCapableModel):
            raise SemanticModelPreflightError("inline_search_provider_unsupported")
        searches: list[InlineSearchResult] = []

        def recorded_search(value: InlineSearchQuestions) -> InlineSearchResult:
            result = execute_search(value)
            searches.append(result)
            return result

        callbacks: dict[str, object] = {}
        if lookup_investigations is not None and self.supports_callback(
            request, "investigation_lookup"
        ):
            callbacks["lookup_investigations"] = lookup_investigations
        if lookup_goals is not None and self.supports_callback(request, "goal_lookup"):
            callbacks["lookup_goals"] = lookup_goals
        if validate_proposal is not None and self.supports_callback(request, "proposal_validation"):
            callbacks["validate_proposal"] = validate_proposal
        deliberate = delegate.deliberate_with_search
        return self._recorded_deliberation(
            request,
            lambda: deliberate(request, recorded_search, current_turn, **callbacks),
            searches,
        )

    def _recorded_deliberation(
        self,
        request: SemanticTurnRequest,
        invoke: Callable[[], SemanticTurnResponse],
        searches: list[InlineSearchResult],
    ) -> SemanticTurnResponse:
        if self.remaining_calls <= 0:
            raise PhysicalCallLimitExceeded("evaluation physical-call limit exhausted")
        semantic_request_characters = len(request.model_dump_json())
        (
            rendered_prompt_characters,
            response_schema_characters,
            provider_projection_characters,
            provider_payload,
        ) = self.preflight(request)
        effective_input_characters = rendered_prompt_characters + response_schema_characters
        prompt_component_sizes = _prompt_component_sizes(
            request,
            semantic_request_characters=semantic_request_characters,
            rendered_prompt_characters=rendered_prompt_characters,
            provider_projection_characters=provider_projection_characters,
            provider_payload=provider_payload,
        )
        input_tokens = _estimated_tokens(effective_input_characters)
        phase = request.__dict__.get("phase")
        semantic_phase = "unknown" if phase is None else phase.value
        semantic_run_id = _semantic_run_id(request)
        _take_reported_usage(self._delegate)
        # Preflight is provider-free. Reserve only after its exact prompt/schema checks,
        # but before the delegate can start. Completed records alone miss active calls.
        with self._records_lock:
            if self._charged_calls >= self._physical_call_limit:
                raise PhysicalCallLimitExceeded("evaluation physical-call limit exhausted")
            self._charged_calls += 1
            ordinal = self._charged_calls
        started = time.perf_counter_ns()
        response = None
        error: BaseException | None = None
        output_characters = 0
        try:
            response = invoke()
            output_characters = len(response.model_dump_json())
            return response
        except BaseException as failure:
            error = failure
            raise
        finally:
            usage_error: BaseException | None = None
            try:
                reported_usage = _take_reported_usage(self._delegate)
            except BaseException as failure:
                reported_usage = None
                usage_error = failure
            final_error = error if error is not None else usage_error
            reported_input, reported_output = _reported_token_counts(reported_usage)
            search_accounting = _inline_search_accounting(searches)
            record = ModelCallRecord(
                ordinal=ordinal,
                semantic_phase=semantic_phase,
                semantic_request_characters=semantic_request_characters,
                rendered_prompt_characters=rendered_prompt_characters,
                response_schema_characters=response_schema_characters,
                effective_input_characters=effective_input_characters,
                usage=_usage(
                    input_characters=effective_input_characters,
                    output_characters=output_characters,
                    input_tokens=input_tokens if reported_input is None else reported_input,
                    output_tokens=_estimated_tokens(output_characters)
                    if reported_output is None
                    else reported_output,
                    elapsed_ns=time.perf_counter_ns() - started,
                    pricing=self._pricing,
                ),
                succeeded=final_error is None,
                token_counts_are_estimates=reported_input is None or reported_output is None,
                reported_input_tokens=(reported_usage or {}).get("input_tokens"),
                reported_cached_input_tokens=(reported_usage or {}).get("cached_input_tokens"),
                reported_output_tokens=(reported_usage or {}).get("output_tokens"),
                reported_reasoning_output_tokens=(reported_usage or {}).get(
                    "reasoning_output_tokens"
                ),
                error_type=type(final_error).__name__ if final_error is not None else None,
                failure_category=_failure_category(final_error)
                if final_error is not None
                else None,
                response_kind=None
                if final_error is not None or response is None
                else (
                    "search"
                    if any(isinstance(call, SearchCall) for call in response.calls)
                    else "finalization"
                ),
                prompt_component_sizes=prompt_component_sizes,
                semantic_run_id=semantic_run_id,
                inline_search_calls=search_accounting.calls,
                inline_search_questions=search_accounting.questions,
                inline_search_request_digests=search_accounting.request_digests,
                inline_search_result_digests=search_accounting.result_digests,
                inline_search_tool_result_digests=search_accounting.tool_result_digests,
                inline_search_elapsed_milliseconds=search_accounting.elapsed_milliseconds,
            )
            try:
                self._record(record)
            except BaseException as sink_error:
                if final_error is None:
                    raise
                final_error.add_note(
                    "Call accounting remains in memory; the record sink also failed: "
                    + type(sink_error).__name__
                )
            if error is None and usage_error is not None:
                raise usage_error

    def preflight(self, request: SemanticTurnRequest) -> tuple[int, int, int, object | None]:
        """Render and enforce the quality limit without beginning a physical call."""

        rendered, projection, provider_payload = _rendered_prompt_details(self._delegate, request)
        response_schema = _response_schema_characters(self._delegate, request)
        effective = rendered + response_schema
        if (
            self._rendered_prompt_character_limit is not None
            and effective > self._rendered_prompt_character_limit
        ):
            raise RenderedPromptLimitExceeded(
                rendered_characters=effective,
                limit=self._rendered_prompt_character_limit,
            )
        return rendered, response_schema, projection, provider_payload

    def _record(self, record: ModelCallRecord) -> None:
        with self._records_lock:
            self._records.append(record)
            self._records.sort(key=lambda item: item.ordinal)
        if self._record_sink is not None:
            self._record_sink(record)


def _inline_search_accounting(searches: list[InlineSearchResult]) -> _InlineSearchAccounting:
    return _InlineSearchAccounting(
        calls=len(searches),
        questions=sum(len(item.search.request.questions) for item in searches),
        request_digests=tuple(item.request_digest for item in searches),
        result_digests=tuple(item.result_digest for item in searches),
        tool_result_digests=tuple(item.tool_result_digest for item in searches),
        elapsed_milliseconds=sum(item.elapsed_milliseconds for item in searches),
    )


def _rendered_prompt_details(
    delegate: SemanticModel, request: SemanticTurnRequest
) -> tuple[int, int, object | None]:
    if not isinstance(delegate, PromptRenderer):
        characters = len(request.model_dump_json())
        return characters, characters, None
    prompt = delegate.render_prompt(request)
    if not isinstance(prompt, str):
        raise TypeError("model render_prompt must return str")
    if not isinstance(delegate, PayloadRenderer):
        projection_characters = len(request.model_dump_json())
        projection = None
    else:
        projection = delegate.render_payload(request)
        projection_characters = len(
            json.dumps(projection, ensure_ascii=False, separators=(",", ":"))
        )
    return len(prompt), projection_characters, projection


def _response_schema_characters(delegate: SemanticModel, request: SemanticTurnRequest) -> int:
    render = getattr(delegate, "response_schema_characters", None)
    if render is None:
        return 0
    characters = render(request)
    if not isinstance(characters, int) or characters < 0:
        raise TypeError("model response_schema_characters must return a nonnegative int")
    return characters


def _take_reported_usage(delegate: SemanticModel) -> dict[str, int] | None:
    consume = getattr(delegate, "consume_reported_usage", None)
    if consume is None:
        return None
    usage = consume()
    if usage is None:
        return None
    if not isinstance(usage, dict):
        raise TypeError("model consume_reported_usage must return a dict or None")
    return {
        key: value
        for key, value in usage.items()
        if isinstance(key, str) and type(value) is int and value >= 0
    }


def _reported_token_counts(usage: dict[str, int] | None) -> tuple[int | None, int | None]:
    if usage is None:
        return None, None
    return usage.get("input_tokens"), usage.get("output_tokens")


def _semantic_run_id(request: SemanticTurnRequest) -> str | None:
    context = request.__dict__.get("context")
    snapshot = None if context is None else context.__dict__.get("snapshot")
    scope_id = None if snapshot is None else snapshot.__dict__.get("scope_id")
    return None if scope_id is None else str(scope_id)


def _prompt_component_sizes(
    request: SemanticTurnRequest,
    *,
    semantic_request_characters: int,
    rendered_prompt_characters: int,
    provider_projection_characters: int,
    provider_payload: object | None,
) -> PromptComponentSizes:
    if isinstance(provider_payload, dict) and "record_catalog" in provider_payload:
        return _projected_prompt_component_sizes(
            provider_payload,
            rendered_prompt_characters=rendered_prompt_characters,
            provider_projection_characters=provider_projection_characters,
        )
    payload = request.model_dump(mode="json")
    context = payload.get("context")
    context_payload = context if isinstance(context, dict) else {}

    instructions = _json_characters(payload.get("instructions"))
    trigger = _json_characters(context_payload.get("trigger"))
    current_propositions = _json_characters(context_payload.get("current_propositions"))
    historical_propositions = _json_characters(context_payload.get("historical_predecessors"))
    directly_affected_propositions = _json_characters(
        context_payload.get("directly_affected_propositions")
    )
    visible_evidence = _json_characters(context_payload.get("visible_evidence"))
    objects_and_sources = sum(
        _json_characters(context_payload.get(field))
        for field in ("resolved_objects", "source_context")
    )
    retrieval_metadata = sum(
        _json_characters(value)
        for field, value in context_payload.items()
        if field
        not in {
            "trigger",
            "resolved_objects",
            "source_context",
            "current_propositions",
            "historical_predecessors",
            "directly_affected_propositions",
            "visible_evidence",
        }
    )
    search_history = sum(
        _json_characters(payload.get(field)) for field in ("prior_searches", "search_results")
    )
    investigations = _json_characters(payload.get("activated_investigations"))
    object_dossier_index = _json_characters(payload.get("object_dossiers"))
    unresolved_evidence = _json_characters(payload.get("unresolved_evidence_handles"))
    capabilities_and_handles = sum(
        _json_characters(payload.get(field))
        for field in (
            "capabilities",
            "mutable_proposition_handles",
            "corroboration_proposition_handles",
            "remaining_search_rounds",
        )
    )
    attributed = sum(
        (
            instructions,
            trigger,
            current_propositions,
            historical_propositions,
            directly_affected_propositions,
            visible_evidence,
            objects_and_sources,
            retrieval_metadata,
            search_history,
            investigations,
            object_dossier_index,
            unresolved_evidence,
            capabilities_and_handles,
        )
    )
    return PromptComponentSizes(
        instructions=instructions,
        trigger=trigger,
        current_propositions=current_propositions,
        historical_propositions=historical_propositions,
        directly_affected_propositions=directly_affected_propositions,
        visible_evidence=visible_evidence,
        objects_and_sources=objects_and_sources,
        retrieval_metadata=retrieval_metadata,
        search_history=search_history,
        investigations=investigations,
        object_dossier_index=object_dossier_index,
        unresolved_evidence=unresolved_evidence,
        capabilities_and_handles=capabilities_and_handles,
        other_request_structure=max(0, semantic_request_characters - attributed),
        provider_wrapper=max(0, rendered_prompt_characters - provider_projection_characters),
        provider_projection=provider_projection_characters,
    )


def _projected_prompt_component_sizes(
    payload: dict[str, object],
    *,
    rendered_prompt_characters: int,
    provider_projection_characters: int,
) -> PromptComponentSizes:
    context = payload.get("context")
    context_payload = context if isinstance(context, dict) else {}
    instructions = _json_characters(payload.get("instructions"))
    trigger = _json_characters(context_payload.get("trigger"))
    record_catalog = _json_characters(payload.get("record_catalog"))
    search_history = _json_characters(payload.get("search_results"))
    investigations = _json_characters(payload.get("activated_investigations"))
    object_dossier_index = _json_characters(payload.get("object_dossiers"))
    unresolved_evidence = _json_characters(payload.get("unresolved_evidence_handles"))
    capabilities_and_handles = sum(
        _json_characters(payload.get(field))
        for field in (
            "capabilities",
            "allowed_tools",
            "mutable_proposition_handles",
            "corroboration_proposition_handles",
            "protocol_issues",
            "repair_scope",
            "remaining_search_rounds",
        )
    )
    retrieval_metadata = _json_characters(
        {key: value for key, value in context_payload.items() if key != "trigger"}
    )
    attributed = sum(
        (
            instructions,
            trigger,
            record_catalog,
            search_history,
            investigations,
            object_dossier_index,
            unresolved_evidence,
            capabilities_and_handles,
            retrieval_metadata,
        )
    )
    return PromptComponentSizes(
        instructions=instructions,
        trigger=trigger,
        current_propositions=0,
        historical_propositions=0,
        directly_affected_propositions=0,
        visible_evidence=0,
        objects_and_sources=0,
        retrieval_metadata=retrieval_metadata,
        search_history=search_history,
        capabilities_and_handles=capabilities_and_handles,
        other_request_structure=max(0, provider_projection_characters - attributed),
        provider_wrapper=max(0, rendered_prompt_characters - provider_projection_characters),
        investigations=investigations,
        provider_projection=provider_projection_characters,
        record_catalog=record_catalog,
        object_dossier_index=object_dossier_index,
        unresolved_evidence=unresolved_evidence,
    )


def _json_characters(value: object) -> int:
    if value is None:
        return 0
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True))


def _failure_category(error: BaseException) -> str | None:
    category = getattr(error, "failure_category", None)
    return category if isinstance(category, str) and category.strip() else None


def _estimated_tokens(characters: int) -> int:
    return (characters + 3) // 4


def _usage(
    *,
    input_characters: int,
    output_characters: int,
    input_tokens: int,
    output_tokens: int,
    elapsed_ns: int,
    pricing: ModelPricing,
) -> UsageAccounting:
    cost = (
        input_tokens * pricing.input_microusd_per_million_tokens
        + output_tokens * pricing.output_microusd_per_million_tokens
    ) // 1_000_000
    return UsageAccounting(
        physical_model_calls=1,
        input_characters=input_characters,
        output_characters=output_characters,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        latency_milliseconds=max(0, elapsed_ns // 1_000_000),
        cost_microusd=cost,
    )
