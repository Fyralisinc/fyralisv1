from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import (
    BudgetedModelAdapter,
    ModelPricing,
    PhysicalCallLimitExceeded,
    RenderedPromptLimitExceeded,
    ScriptedProvider,
)
from fyralis.semantic_loop import (
    ActivatedInvestigation,
    InlineSearchQuestions,
    InlineSearchResult,
    InvestigationActivationRoute,
    InvestigationHandle,
    NoChangeCall,
    SemanticTurnRequest,
    SemanticTurnResponse,
)


def test_evaluation_adapter_forwards_inline_search_and_separates_its_accounting() -> None:
    response = SemanticTurnResponse(calls=(NoChangeCall(reason="control response"),))

    class InlineProvider:
        def supports_inline_search(self, request: SemanticTurnRequest) -> bool:
            del request
            return True

        def deliberate_with_search(self, request, execute_search, current_turn):
            del request
            del current_turn
            execute_search(InlineSearchQuestions(questions=("Atlas status?", "Atlas owner?")))
            return response

    def execute_search(value: InlineSearchQuestions) -> InlineSearchResult:
        return InlineSearchResult.model_construct(
            search=SimpleNamespace(request=SimpleNamespace(questions=value.questions)),
            remaining_search_rounds=1,
            request_digest="1" * 64,
            result_digest="2" * 64,
            tool_result_digest="3" * 64,
            elapsed_milliseconds=17,
        )

    request = SemanticTurnRequest.model_construct()
    adapter = BudgetedModelAdapter(InlineProvider(), physical_call_limit=1)

    assert adapter.supports_inline_search(request)
    assert adapter.deliberate_with_search(request, execute_search, lambda: request) == response
    record = adapter.records[0]
    assert adapter.usage.physical_model_calls == 1
    assert (record.inline_search_calls, record.inline_search_questions) == (1, 2)
    assert record.inline_search_request_digests == ("1" * 64,)
    assert record.inline_search_result_digests == ("2" * 64,)
    assert record.inline_search_tool_result_digests == ("3" * 64,)
    assert record.inline_search_elapsed_milliseconds == 17


def test_evaluation_adapter_hard_caps_and_accounts_without_selecting_a_provider() -> None:
    response = SemanticTurnResponse(calls=(NoChangeCall(reason="control response"),))
    delegate = ScriptedProvider((response,))
    adapter = BudgetedModelAdapter(
        delegate,
        physical_call_limit=1,
        pricing=ModelPricing(
            input_microusd_per_million_tokens=1_000_000,
            output_microusd_per_million_tokens=2_000_000,
        ),
    )
    request = SemanticTurnRequest.model_construct()

    assert adapter.remaining_calls == 1
    assert adapter.records == ()
    assert adapter.deliberate(request) == response
    assert adapter.remaining_calls == 0
    assert len(delegate.requests) == 1
    assert len(adapter.records) == 1
    assert adapter.records[0].succeeded
    assert adapter.records[0].token_counts_are_estimates
    assert adapter.usage.physical_model_calls == 1
    assert adapter.usage.output_characters > 0
    assert adapter.usage.cost_microusd > 0

    with pytest.raises(PhysicalCallLimitExceeded):
        adapter.deliberate(request)
    assert len(delegate.requests) == 1


def test_evaluation_adapter_records_typed_provider_failure_category() -> None:
    class CategorizedFailure(RuntimeError):
        failure_category = "protocol_schema_invalid"

    class FailingProvider:
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            del request
            raise CategorizedFailure("invalid response")

    adapter = BudgetedModelAdapter(FailingProvider(), physical_call_limit=1)

    with pytest.raises(CategorizedFailure):
        adapter.deliberate(SemanticTurnRequest.model_construct())

    assert adapter.records[0].error_type == "CategorizedFailure"
    assert adapter.records[0].failure_category == "protocol_schema_invalid"


def test_evaluation_adapter_accounts_for_the_exact_rendered_provider_prompt() -> None:
    response = SemanticTurnResponse(calls=(NoChangeCall(reason="control response"),))

    class RenderedProvider:
        def render_prompt(self, request: SemanticTurnRequest) -> str:
            return "provider-wrapper\n" + request.model_dump_json()

        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            return response

    request = SemanticTurnRequest.model_construct()
    provider = RenderedProvider()
    adapter = BudgetedModelAdapter(provider, physical_call_limit=1)

    assert adapter.deliberate(request) == response
    record = adapter.records[0]
    assert record.semantic_request_characters == len(request.model_dump_json())
    assert record.rendered_prompt_characters == len(provider.render_prompt(request))
    assert record.usage.input_characters == record.rendered_prompt_characters
    assert record.response_kind == "finalization"
    assert record.prompt_component_sizes is not None
    assert record.prompt_component_sizes.provider_wrapper == len("provider-wrapper\n")


def test_evaluation_adapter_reports_semantic_prompt_component_sizes() -> None:
    response = SemanticTurnResponse(calls=(NoChangeCall(reason="control response"),))
    request = SemanticTurnRequest.model_construct(
        instructions="retain trusted context",
        capabilities=frozenset(),
        prior_searches=(),
        search_results=(),
        mutable_proposition_handles=(),
        corroboration_proposition_handles=(),
        activated_investigations=(
            ActivatedInvestigation(
                handle=InvestigationHandle(token="prompt-size-investigation"),
                focus_object_handles=(
                    RunHandle(kind=HandleKind.OBJECT, token="prompt-size-object"),
                ),
                question="Why does Atlas repeat this behavior?",
                materiality="Repeated Atlas behavior changes durable delivery risk.",
                resolution_need="Atlas recurrence records and authoritative timing evidence.",
                created_at=datetime(2026, 8, 13, tzinfo=UTC),
                created_evidence_sequence=1,
                last_evaluated_evidence_sequence=1,
                matching_evidence_handles=(
                    RunHandle(kind=HandleKind.EVIDENCE, token="prompt-size-evidence"),
                ),
                activation_routes=(InvestigationActivationRoute.FOCUS_RESOLUTION,),
            ),
        ),
        remaining_search_rounds=2,
    )
    adapter = BudgetedModelAdapter(ScriptedProvider((response,)), physical_call_limit=1)

    adapter.deliberate(request)

    sizes = adapter.records[0].prompt_component_sizes
    assert sizes is not None
    assert sizes.instructions == len('"retain trusted context"')
    assert sizes.capabilities_and_handles > 0
    assert sizes.investigations > 0
    assert sizes.provider_wrapper == 0
    assert (
        sizes.instructions
        + sizes.trigger
        + sizes.current_propositions
        + sizes.historical_propositions
        + sizes.directly_affected_propositions
        + sizes.visible_evidence
        + sizes.objects_and_sources
        + sizes.retrieval_metadata
        + sizes.search_history
        + sizes.investigations
        + sizes.object_dossier_index
        + sizes.unresolved_evidence
        + sizes.capabilities_and_handles
        + sizes.other_request_structure
        == adapter.records[0].semantic_request_characters
    )


def test_rendered_prompt_limit_fails_before_a_physical_call_or_call_receipt() -> None:
    response = SemanticTurnResponse(calls=(NoChangeCall(reason="unused response"),))

    class OversizedProvider:
        calls = 0

        def render_prompt(self, request: SemanticTurnRequest) -> str:
            del request
            return "x" * 101

        def render_payload(self, request: SemanticTurnRequest) -> dict[str, object]:
            del request
            return {"compact": True}

        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            del request
            self.calls += 1
            return response

    provider = OversizedProvider()
    adapter = BudgetedModelAdapter(
        provider,
        physical_call_limit=1,
        rendered_prompt_character_limit=100,
    )

    with pytest.raises(RenderedPromptLimitExceeded) as caught:
        adapter.deliberate(SemanticTurnRequest.model_construct())

    assert caught.value.rendered_characters == 101
    assert caught.value.limit == 100
    assert provider.calls == 0
    assert adapter.records == ()
    assert adapter.remaining_calls == 1


def test_rendered_prompt_limit_includes_the_response_schema() -> None:
    class SchemaProvider:
        calls = 0

        def render_prompt(self, request: SemanticTurnRequest) -> str:
            del request
            return "p" * 60

        def response_schema_characters(self, request: SemanticTurnRequest) -> int:
            del request
            return 41

        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            del request
            self.calls += 1
            return SemanticTurnResponse(calls=(NoChangeCall(reason="unused"),))

    provider = SchemaProvider()
    adapter = BudgetedModelAdapter(
        provider,
        physical_call_limit=1,
        rendered_prompt_character_limit=100,
    )

    with pytest.raises(RenderedPromptLimitExceeded) as caught:
        adapter.deliberate(SemanticTurnRequest.model_construct())

    assert caught.value.rendered_characters == 101
    assert provider.calls == 0


def test_budget_adapter_preserves_lookup_capabilities_and_callbacks() -> None:
    response = SemanticTurnResponse(calls=(NoChangeCall(reason="lookup forwarding"),))

    class ToolProvider:
        supports_investigation_lookup = True
        supports_goal_lookup = True
        received: tuple[object, object] | None = None

        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            del request
            return response

        def supports_inline_search(self, request: SemanticTurnRequest) -> bool:
            del request
            return True

        def deliberate_with_search(
            self,
            request: SemanticTurnRequest,
            execute_search: object,
            current_turn: object,
            lookup_investigations: object = None,
            lookup_goals: object = None,
        ) -> SemanticTurnResponse:
            del request, execute_search, current_turn
            self.received = (lookup_investigations, lookup_goals)
            return response

    provider = ToolProvider()
    adapter = BudgetedModelAdapter(provider, physical_call_limit=1)

    def investigation_lookup(value):
        return value

    def goal_lookup(value):
        return value

    assert adapter.supports_investigation_lookup
    assert adapter.supports_goal_lookup
    assert (
        adapter.deliberate_with_search(
            SemanticTurnRequest.model_construct(),
            lambda value: value,  # type: ignore[arg-type,return-value]
            lambda: SemanticTurnRequest.model_construct(),
            lookup_investigations=investigation_lookup,
            lookup_goals=goal_lookup,
        )
        == response
    )
    assert provider.received == (investigation_lookup, goal_lookup)
    assert len(adapter.records) == 1


def test_budget_adapter_prefers_provider_reported_usage_and_preserves_cached_tokens() -> None:
    response = SemanticTurnResponse(calls=(NoChangeCall(reason="reported usage"),))

    class UsageProvider:
        usage: dict[str, int] | None = None

        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            del request
            self.usage = {
                "input_tokens": 120,
                "cached_input_tokens": 80,
                "output_tokens": 7,
                "reasoning_output_tokens": 3,
            }
            return response

        def consume_reported_usage(self) -> dict[str, int] | None:
            usage = self.usage
            self.usage = None
            return usage

    adapter = BudgetedModelAdapter(UsageProvider(), physical_call_limit=1)
    adapter.deliberate(SemanticTurnRequest.model_construct())

    record = adapter.records[0]
    assert not record.token_counts_are_estimates
    assert record.usage.input_tokens == 120
    assert record.usage.output_tokens == 7
    assert record.reported_cached_input_tokens == 80
    assert record.reported_reasoning_output_tokens == 3
