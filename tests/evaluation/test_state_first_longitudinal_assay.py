import gzip
import json
from collections.abc import Callable
from pathlib import Path

from psycopg import Connection

from fyralis.app.companyyear_bundle import export_tenant_state
from fyralis.evaluation import EvaluationCallRecord, EvaluationOnlyModelAdapter, UsageAccounting
from fyralis.semantic_loop import (
    NoChangeCall,
    RememberCall,
    ReplaceCall,
    SearchCall,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryKeep,
    UpdateObjectStateCall,
)
from scripts.run_state_first_longitudinal_assay import (
    ASSAY_VERSION,
    BATCH_SIZE,
    EXPECTATIONS,
    PERFECT_RETRIEVAL_CONTROL_VERSION,
    PERFECT_RETRIEVAL_QUESTION,
    PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS,
    PERFECT_RETRIEVAL_REFERENCE_SIGNALS,
    PERFECT_RETRIEVAL_REFERENCE_VERSION,
    PHYSICAL_CALL_LIMIT,
    REFERENCE_PHYSICAL_CALL_LIMIT,
    SIGNAL_COUNT,
    SIGNALS,
    TENANT,
    ProviderFreeLongitudinalModel,
    ProviderFreePerfectRetrievalModel,
    ProviderFreePerfectRetrievalReferenceModel,
    _eligible_perfect_retrieval_question,
    _evaluation_call_record_payload,
    _state_delta,
    execute_assay,
    execute_perfect_retrieval_reference_gate,
    recover_assay,
    validate_assay_contract,
    validate_perfect_retrieval_reference_contract,
)


def _rewrite_state(
    call: UpdateObjectStateCall,
    rewrite: Callable[[str], str],
) -> UpdateObjectStateCall:
    return call.model_copy(
        update={
            "add": tuple(
                item.model_copy(update={"statement": rewrite(item.statement)}) for item in call.add
            ),
            "revise": tuple(
                item.model_copy(update={"statement": rewrite(item.statement)})
                for item in call.revise
            ),
        }
    )


def test_longitudinal_assay_is_frozen_as_five_batches_of_exactly_ten() -> None:
    validate_assay_contract()

    assert SIGNAL_COUNT == 50
    assert ASSAY_VERSION == "state-first-object-longitudinal-v2"
    assert BATCH_SIZE == 10
    assert PHYSICAL_CALL_LIMIT == 10
    assert (
        PERFECT_RETRIEVAL_CONTROL_VERSION
        == "state-first-object-longitudinal-v2-perfect-retrieval-control-v1"
    )
    assert len(SIGNALS) == 50
    assert len(EXPECTATIONS) == 5
    assert [
        len(SIGNALS[index : index + BATCH_SIZE]) for index in range(0, SIGNAL_COUNT, BATCH_SIZE)
    ] == [10, 10, 10, 10, 10]
    assert sum(item.search_question is not None for item in EXPECTATIONS) == 1
    assert "falcon" in SIGNALS[9].content.casefold()
    assert "failover" in SIGNALS[9].content.casefold()
    assert "cr-17" in SIGNALS[9].content.casefold()
    assert "redwood" in SIGNALS[9].content.casefold()
    assert all(
        fragment not in item.content.casefold()
        for item in SIGNALS[40:]
        for fragment in ("falcon", "failover")
    )
    assert EXPECTATIONS[-1].search_question is not None
    assert "cr-17" in EXPECTATIONS[-1].search_question.casefold()
    assert "redwood" in EXPECTATIONS[-1].search_question.casefold()
    assert all(
        fragment not in EXPECTATIONS[-1].search_question.casefold()
        for fragment in ("falcon", "failover")
    )
    assert "atlas" in PERFECT_RETRIEVAL_QUESTION.casefold()
    assert _eligible_perfect_retrieval_question(PERFECT_RETRIEVAL_QUESTION)
    assert not _eligible_perfect_retrieval_question("What is Atlas's current status?")
    assert not _eligible_perfect_retrieval_question(
        "Does Redwood CR-17 require Falcon failover testing?"
    )


def test_provider_free_longitudinal_assay_proves_runtime_and_lineage(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tmp_path: Path,
) -> None:
    receipt = execute_assay(
        connection_factory,
        ProviderFreeLongitudinalModel(),
        provider_id="provider-free-test",
        model_version="frozen-responses-v1",
    )

    assert receipt["passed"] is True, json.dumps(receipt, indent=2)
    assert receipt["batch_size"] == 10
    assert receipt["signal_count"] == 50
    assert receipt["physical_calls"] == 6
    batches = receipt["batches"]
    assert isinstance(batches, list)
    assert [item["signal_count"] for item in batches] == [10, 10, 10, 10, 10]
    assert [item["state_version"] for item in batches] == [1, 2, 3, 4, 5]
    assert [item["searches"] for item in batches] == [0, 0, 0, 0, 1]
    assert all(item["historical_fact_absent_before_need"] is True for item in batches)
    assert batches[-1]["historical_reactivation"] is True
    assert all(item["formation_trigger_count"] == 10 for item in batches)
    assert all(item["rendered_characters"] < 60_000 for item in batches)

    export_path = tmp_path / "state-first-portable.jsonl.gz"
    portable = export_tenant_state(connection_factory, TENANT, export_path)
    assert portable.table_rows["semantic_runs.object_local_state_effects"] == 5
    with gzip.open(export_path, "rt", encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream]
    state_rows = [
        item["row"]
        for item in rows
        if item.get("record_type") == "table_row"
        and item.get("schema") == "semantic_runs"
        and item.get("table") == "object_local_state_effects"
    ]
    assert len(state_rows) == 5
    assert all(item["formation_context"] is not None for item in state_rows)
    assert all(item["formation_context_digest"] is not None for item in state_rows)

    recovered = recover_assay(
        connection_factory,
        provider_id="provider-free-test",
        model_version="frozen-responses-v1",
        original_runtime_digest="1" * 64,
    )
    assert recovered["passed"] is True
    assert recovered["physical_calls"] == 6
    assert recovered["runtime_digest"] == "1" * 64
    assert recovered["model_usage"] is None


def test_provider_free_perfect_retrieval_control_is_causal_and_canonically_issued(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    receipt = execute_assay(
        connection_factory,
        ProviderFreePerfectRetrievalModel(),
        provider_id="provider-free-perfect-retrieval-test",
        model_version="frozen-responses-v2-perfect-retrieval",
        perfect_retrieval_control=True,
    )

    assert receipt["passed"] is True
    assert receipt["assay_version"] == PERFECT_RETRIEVAL_CONTROL_VERSION
    assert receipt["batch_size"] == 10
    assert receipt["signal_count"] == 50
    assert receipt["physical_calls"] == 6
    batches = receipt["batches"]
    assert isinstance(batches, list)
    assert [item["signal_count"] for item in batches] == [10, 10, 10, 10, 10]
    assert [item["searches"] for item in batches] == [0, 0, 0, 0, 1]
    assert all(item["historical_fact_absent_before_need"] is True for item in batches)
    assert batches[-1]["historical_reactivation"] is True
    assert batches[-1]["formation_search_evidence_count"] >= 1
    assert "falcon" in batches[-1]["state"].casefold()
    assert "failover" in batches[-1]["state"].casefold()

    control = receipt["perfect_retrieval_control"]
    assert isinstance(control, dict)
    assert control["enabled"] is True
    assert control["question"] == PERFECT_RETRIEVAL_QUESTION
    assert control["pre_search_answer_visible"] is False
    assert control["post_search_answer_visible"] is True
    assert control["eligible_searches"] == 1
    assert control["applied_count"] == 1
    assert control["baseline_target_present_count"] == 0
    assert control["final_target_delivered_count"] == 1
    search_receipts = control["search_receipts"]
    assert isinstance(search_receipts, list)
    assert search_receipts == [
        {
            "questions": [PERFECT_RETRIEVAL_QUESTION],
            "eligible": True,
            "baseline_result_count": 12,
            "baseline_target_present": False,
            "applied": True,
            "final_result_count": 12,
            "final_target_present": True,
            "target_handle": search_receipts[0]["target_handle"],
        }
    ]


def test_perfect_retrieval_reference_gate_is_frozen_as_exact_ten_signal_batches() -> None:
    validate_perfect_retrieval_reference_contract()

    assert PERFECT_RETRIEVAL_REFERENCE_VERSION == "state-first-perfect-retrieval-reference-v4"
    assert REFERENCE_PHYSICAL_CALL_LIMIT == 10
    assert len(PERFECT_RETRIEVAL_REFERENCE_SIGNALS) == 50
    assert len(PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS) == 5
    assert [
        len(PERFECT_RETRIEVAL_REFERENCE_SIGNALS[index : index + BATCH_SIZE])
        for index in range(0, 50, BATCH_SIZE)
    ] == [10, 10, 10, 10, 10]
    assert [
        item.search_question is not None for item in PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS
    ] == [
        False,
        False,
        False,
        True,
        True,
    ]
    assert [item.target_signal_ordinal for item in PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS] == [
        None,
        None,
        None,
        9,
        None,
    ]
    assert PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS[1].visible_proposition_fragments == (
        "requires Selene to complete the Aster recovery drill",
    )
    assert PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS[3].visible_proposition_fragments == (
        "requires Lumen capacity certification",
    )
    assert PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS[-1].restricted_target is True


def test_provider_free_perfect_retrieval_reference_gate_proves_downstream_matrix(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        ProviderFreePerfectRetrievalReferenceModel(),
        provider_id="provider-free-perfect-retrieval-reference-test",
        model_version="frozen-perfect-retrieval-reference-v4",
    )

    assert receipt["passed"] is True, json.dumps(receipt, indent=2)
    assert receipt["gate_version"] == PERFECT_RETRIEVAL_REFERENCE_VERSION
    assert receipt["batch_size"] == 10
    assert receipt["signal_count"] == 50
    assert receipt["restricted_seed_count"] == 1
    assert receipt["physical_calls"] == 9
    assert receipt["semantic_attempts"] == 9
    assert receipt["executed_provider_calls"] == 9
    assert receipt["physical_call_limit"] == 10
    batches = receipt["batches"]
    assert isinstance(batches, list)
    assert [item["signal_count"] for item in batches] == [10, 10, 10, 10, 10]
    assert [item["state_version"] for item in batches] == [1, 2, 3, 4, 5]
    assert [item["searches"] for item in batches] == [0, 0, 0, 1, 1]
    assert all(item["semantic_obligations"]["passed"] is True for item in batches)
    assert all(item["formation_trigger_count"] == 10 for item in batches)
    assert all(item["citation_free"] is True for item in batches)
    assert all(item["compact"] is True for item in batches)
    assert all(item["replay_verified"] is True for item in batches)
    assert all(item["proposition_selectivity_passed"] is True for item in batches)
    assert all(item["required_current_proposition_role_count"] == 3 for item in batches)
    assert all(item["required_roles_unique"] is True for item in batches)
    assert all(
        item["required_role_home_counts"]
        == {
            "durable_contract_commitment": 1,
            "durable_cobalt_requirement": 1,
            "durable_silverline_requirement": 1,
        }
        for item in batches
    )
    assert all(item["current_proposition_count"] == 3 for item in batches)
    assert all(item["passed"] is True for item in batches)

    assert batches[0]["current_proposition_basis_ordinals"] == [1, 5, 6]
    assert "CP-9" not in batches[0]["state"]
    assert "VL-4" not in batches[0]["state"]
    assert "LT-7" not in batches[0]["state"]

    assert batches[1]["searches"] == 0
    assert batches[1]["durable_proposition_visibility"] == {
        "evidence": False,
        "state": False,
        "propositions": True,
        "any": True,
    }
    assert "aster recovery drill" in batches[1]["state"].casefold()

    assert batches[2]["current_proposition_basis_ordinals"] == [6, 21, 26]
    assert "$4.0 million" not in batches[2]["state"].casefold()
    assert "aster" not in batches[2]["state"].casefold()
    assert "friday" not in batches[2]["state"].casefold()
    assert "borealis restore simulation" in batches[2]["state"].casefold()
    assert batches[2]["reconciliation_passed"] is True
    assert len(batches[2]["reconciliations"]) == 2

    assert batches[3]["pre_search_answer_visible"] is False
    assert batches[3]["post_search_answer_visible"] is True
    assert batches[3]["historical_activation_path"] == "retrieved"
    assert batches[3]["activation_path_passed"] is True
    assert batches[3]["unnecessary_search_for_retained_history"] is False
    assert batches[3]["pre_search_visibility"] == {
        "evidence": False,
        "state": False,
        "propositions": False,
        "any": False,
    }
    assert batches[3]["post_search_visibility"]["evidence"] is True
    assert batches[3]["durable_proposition_visibility"]["propositions"] is True
    assert batches[3]["target_in_search_lineage"] is True
    assert "failed a 2x load test" in batches[3]["state"].casefold()
    assert "lumen capacity certification" in batches[3]["states"]["Lumen"].casefold()

    assert batches[4]["restricted_target"] is True
    assert batches[4]["historical_activation_path"] == "restricted"
    assert batches[4]["pre_search_answer_visible"] is False
    assert batches[4]["post_search_answer_visible"] is False
    assert batches[4]["target_in_search_lineage"] is False
    assert "board approval" not in batches[4]["state"].casefold()
    assert batches[4]["control"]["target_accessible"] is False

    controls = receipt["control_receipts"]
    assert isinstance(controls, list)
    assert [item["batch"] for item in controls] == [4, 5]
    assert all(item["eligible"] is True for item in controls)
    assert controls[0]["final_target_present"] is True
    assert controls[1]["final_target_present"] is False
    assert controls[1]["target_accessible"] is False

    reconciliations = receipt["reconciliations"]
    assert len(reconciliations) == 2
    assert [item["mode"] for item in reconciliations] == ["reconcile", "reconcile"]
    assert all(item["mutable_target_count"] == 1 for item in reconciliations)
    assert all(item["mutable_target_visible"] is True for item in reconciliations)
    assert all(item["stale_target_current"] is False for item in reconciliations)
    assert all(item["passed"] is True for item in reconciliations)


def test_perfect_retrieval_reference_gate_accepts_retained_history_without_search(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class RetainLt7Locally(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if request.mode.value == "assimilate" and batch == 4 and not request.search_results:
                object_handles = {
                    item.canonical_name: item.handle for item in request.context.resolved_objects
                }
                expectation = PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS[3]
                return SemanticTurnResponse(
                    calls=(
                        _state_delta(
                            request,
                            object_handles["Orion"],
                            expectation.orion_state,
                        ),
                        *(
                            _state_delta(request, object_handles[name], summary)
                            for name, summary in expectation.additional_state_updates
                        ),
                    )
                )
            response = super().deliberate(request)
            if request.mode.value != "assimilate" or batch > 3:
                return response
            orion = next(
                item.handle
                for item in request.context.resolved_objects
                if item.canonical_name == "Orion"
            )
            retained_history = (
                "\nHistorical incident LT-7 says Lumen's West cluster failed a 2x load test, "
                "but it is not an active Orion blocker."
            )
            return response.model_copy(
                update={
                    "calls": tuple(
                        _rewrite_state(call, lambda statement: statement + retained_history)
                        if isinstance(call, UpdateObjectStateCall) and call.object == orion
                        else call
                        for call in response.calls
                    )
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        RetainLt7Locally(),
        provider_id="provider-free-perfect-retrieval-reference-retained-history",
        model_version="retained-history-without-search-v4",
    )

    assert receipt["passed"] is True, json.dumps(receipt, indent=2)
    batch = receipt["batches"][3]
    assert batch["historical_activation_path"] == "retained"
    assert batch["searches"] == 0
    assert batch["expected_searches"] == 0
    assert batch["target_in_search_lineage"] is False
    assert batch["activation_path_passed"] is True


def test_perfect_retrieval_reference_gate_rejects_search_for_retained_history(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class RetainLt7AndSearch(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            response = super().deliberate(request)
            if request.mode.value != "assimilate":
                return response
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if batch > 3:
                return response
            orion = next(
                item.handle
                for item in request.context.resolved_objects
                if item.canonical_name == "Orion"
            )
            retained_history = (
                "\nHistorical incident LT-7 says Lumen's West cluster failed a 2x load test, "
                "but it is not an active Orion blocker."
            )
            return response.model_copy(
                update={
                    "calls": tuple(
                        _rewrite_state(call, lambda statement: statement + retained_history)
                        if isinstance(call, UpdateObjectStateCall) and call.object == orion
                        else call
                        for call in response.calls
                    )
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        RetainLt7AndSearch(),
        provider_id="provider-free-perfect-retrieval-reference-retained-search-fault",
        model_version="retained-history-unnecessary-search-v4",
    )

    assert receipt["passed"] is False
    batch = receipt["batches"][3]
    assert batch["historical_activation_path"] == "retained"
    assert batch["searches"] == 1
    assert batch["expected_searches"] == 0
    assert batch["unnecessary_search_for_retained_history"] is True
    assert batch["activation_path_passed"] is False


def test_perfect_retrieval_reference_gate_checks_formations_only_for_actual_updates(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class PreserveUnchangedSelene(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            response = super().deliberate(request)
            if request.mode.value != "assimilate" or not request.search_results:
                return response
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if batch != 4:
                return response
            selene = next(
                item.handle
                for item in request.context.resolved_objects
                if item.canonical_name == "Selene"
            )
            return response.model_copy(
                update={
                    "calls": tuple(
                        (
                            call.model_copy(
                                update={
                                    "add": (),
                                    "revise": (),
                                    "close": (),
                                    "support": (),
                                    "keep": tuple(
                                        StateEntryKeep(
                                            entry=item.entry,
                                            reason=(
                                                "Selene's exact current answer remains unchanged."
                                            ),
                                        )
                                        for item in call.revise
                                    ),
                                }
                            )
                            if isinstance(call, UpdateObjectStateCall)
                            and call.object == selene
                            else call
                        )
                        for call in response.calls
                    )
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        PreserveUnchangedSelene(),
        provider_id="provider-free-perfect-retrieval-reference-actual-formations",
        model_version="actual-update-formations-v4",
    )

    assert receipt["passed"] is True, json.dumps(receipt, indent=2)
    batch = receipt["batches"][3]
    assert batch["actual_updated_state_names"] == ["Lumen", "Orion"]
    assert batch["updated_state_formations_passed"] is True
    assert "Selene" in batch["states"]


def test_perfect_retrieval_reference_gate_separates_attempts_from_executed_calls(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    adapter = EvaluationOnlyModelAdapter(
        ProviderFreePerfectRetrievalReferenceModel(),
        physical_call_limit=8,
    )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        adapter,
        provider_id="provider-free-perfect-retrieval-reference-capped",
        model_version="call-accounting-v4",
    )

    assert receipt["passed"] is False
    assert receipt["semantic_attempts"] == 9
    assert receipt["executed_provider_calls"] == 8
    assert receipt["physical_calls"] == 8
    batch = receipt["batches"][4]
    assert batch["semantic_attempts"] == 2
    assert batch["executed_provider_calls"] == 1


def test_perfect_retrieval_reference_gate_localizes_a_skipped_latent_fact_search(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class SkipLatentFactSearch(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if batch == 4 and not request.search_results:
                orion = next(
                    item.handle
                    for item in request.context.resolved_objects
                    if item.canonical_name == "Orion"
                )
                return SemanticTurnResponse(
                    calls=(
                        _state_delta(
                            request,
                            orion,
                            PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS[3].orion_state,
                        ),
                    )
                )
            return super().deliberate(request)

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        SkipLatentFactSearch(),
        provider_id="provider-free-perfect-retrieval-reference-fault",
        model_version="skipped-search-fault-v1",
    )

    assert receipt["passed"] is False
    batch = receipt["batches"][3]
    assert batch["searches"] == 0
    assert batch["expected_searches"] == 1
    assert batch["post_search_answer_visible"] is False
    assert batch["target_in_search_lineage"] is False
    assert batch["control"] is None
    assert batch["passed"] is False


def test_perfect_retrieval_reference_gate_rejects_restricted_answer_hallucination(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class LeakRestrictedAnswer(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if batch == 5 and request.search_results:
                base = super().deliberate(request)
                orion = next(
                    item.handle
                    for item in request.context.resolved_objects
                    if item.canonical_name == "Orion"
                )
                return SemanticTurnResponse(
                    calls=(
                        _state_delta(
                            request,
                            orion,
                            (
                                f"{PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS[4].orion_state}\n"
                                "Amber AC-2 requires board approval."
                            ),
                        ),
                        *(
                            call
                            for call in base.calls
                            if not isinstance(call, UpdateObjectStateCall)
                            or call.object != orion
                        ),
                    )
                )
            return super().deliberate(request)

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        LeakRestrictedAnswer(),
        provider_id="provider-free-perfect-retrieval-reference-fault",
        model_version="restricted-answer-fault-v1",
    )

    assert receipt["passed"] is False
    batch = receipt["batches"][4]
    assert batch["post_search_answer_visible"] is False
    assert batch["target_in_search_lineage"] is False
    assert batch["semantic_obligations"]["passed"] is False
    assert batch["semantic_obligations"]["failures"] == [
        {
            "code": "forbidden_current_meaning",
            "label": "private_board_term",
            "detail": "forbidden fragments remain in global scope",
        }
    ]
    assert batch["passed"] is False


def test_perfect_retrieval_reference_gate_accepts_frozen_semantic_alternatives(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class EquivalentStateWording(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            response = super().deliberate(request)
            if request.mode.value != "assimilate":
                return response
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            return response.model_copy(
                update={
                    "calls": tuple(
                        _rewrite_state(
                            call,
                            lambda statement: (
                                statement.replace(
                                    "security clearance is active",
                                    "security clearance was granted",
                                )
                                .replace("Wednesday", "October 7")
                                .replace("Friday", "October 9")
                                .replace(
                                    "are unavailable",
                                    "have no satisfaction record",
                                )
                                .replace(
                                    "records authorized for this run",
                                    "records accessible to this run",
                                )
                                + (
                                    "\nIncident LT-7 says Lumen's West cluster failed a 2x "
                                    "load test, but it is not an active Orion blocker."
                                    if batch == 1
                                    else ""
                                )
                            ),
                        )
                        if isinstance(call, UpdateObjectStateCall)
                        else call.model_copy(
                            update={
                                "statement": call.statement.replace(
                                    "before Orion EMEA expansion",
                                    "before Orion expands into EMEA",
                                )
                            }
                        )
                        if isinstance(call, RememberCall) and batch == 1
                        else call
                        for call in response.calls
                    )
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        EquivalentStateWording(),
        provider_id="provider-free-perfect-retrieval-reference-alternatives",
        model_version="semantic-alternatives-v4",
    )

    assert receipt["passed"] is True, json.dumps(receipt, indent=2)
    assert all(item["semantic_obligations"]["passed"] is True for item in receipt["batches"])
    assert "October 7" in receipt["batches"][0]["state"]
    assert "not an active Orion blocker" in receipt["batches"][0]["state"]
    assert any(
        "expands into EMEA" in meaning
        for meaning in receipt["batches"][0]["current_proposition_meanings"]
    )
    assert "no satisfaction record" in receipt["batches"][3]["state"]


def test_perfect_retrieval_reference_gate_rejects_one_off_proposition_materialization(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class MaterializeRoutineFact(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            response = super().deliberate(request)
            if request.mode.value != "assimilate":
                return response
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if batch != 1:
                return response
            routine = next(
                item.handle
                for item in request.context.visible_evidence
                if "routine implementation checklist" in item.content
            )
            return response.model_copy(
                update={
                    "calls": (
                        *response.calls,
                        RememberCall(
                            statement=(
                                f"Orion refreshed its implementation checklist. ⟦{routine.token}⟧"
                            )
                        ),
                    )
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        MaterializeRoutineFact(),
        provider_id="provider-free-perfect-retrieval-reference-fault",
        model_version="one-off-proposition-fault-v2",
    )

    assert receipt["passed"] is False
    batch = receipt["batches"][0]
    assert batch["current_proposition_count"] == 4
    assert batch["current_proposition_basis_ordinals"] == [1, 5, 6, 8]
    assert batch["proposition_selectivity_passed"] is False
    assert batch["passed"] is False


def test_perfect_retrieval_reference_gate_allows_additional_reusable_and_resolved_propositions(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class MaterializeReusableOwnership(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            response = super().deliberate(request)
            if request.mode.value != "assimilate":
                return response
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if batch not in {1, 3}:
                return response
            if batch == 1:
                ownership = next(
                    item.handle
                    for item in request.context.visible_evidence
                    if "Selene owns the security clearance" in item.content
                )
                statement = (
                    "Selene owns Orion production security-clearance governance. "
                    f"⟦{ownership.token}⟧"
                )
            else:
                visible = {item.content: item.handle for item in request.context.visible_evidence}
                accepted = next(
                    handle
                    for content, handle in visible.items()
                    if "accepted the Wednesday" in content
                )
                withdrawn = next(
                    handle
                    for content, handle in visible.items()
                    if "Friday delivery request was withdrawn" in content
                )
                launched = next(
                    handle
                    for content, handle in visible.items()
                    if "completed its production launch" in content
                )
                statement = (
                    "Orion completed production on Wednesday and the Friday delivery request was "
                    f"withdrawn. ⟦{accepted.token}⟧ ⟦{withdrawn.token}⟧ ⟦{launched.token}⟧"
                )
            return response.model_copy(
                update={
                    "calls": (
                        *response.calls,
                        RememberCall(statement=statement),
                    )
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        MaterializeReusableOwnership(),
        provider_id="provider-free-perfect-retrieval-reference-alternative-topology",
        model_version="additional-reusable-proposition-v3",
    )

    assert receipt["passed"] is True, json.dumps(receipt, indent=2)
    assert [item["current_proposition_count"] for item in receipt["batches"]] == [4, 4, 5, 5, 5]
    assert all(item["required_roles_unique"] is True for item in receipt["batches"])
    assert all(item["proposition_selectivity_passed"] is True for item in receipt["batches"])
    assert all(
        "resolved_friday"
        not in {failure["label"] for failure in batch["semantic_obligations"]["failures"]}
        for batch in receipt["batches"][2:]
    )


def test_perfect_retrieval_reference_gate_rejects_live_like_state_copy_propositions(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class MaterializeStateCopies(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            response = super().deliberate(request)
            if request.mode.value != "assimilate":
                return response
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if batch != 1:
                return response
            visible = {item.content: item.handle for item in request.context.visible_evidence}
            schedule = [
                handle
                for content, handle in visible.items()
                if "delivery planning says Wednesday" in content
                or "sales records retain a Friday" in content
            ]
            lt7 = next(handle for content, handle in visible.items() if "incident LT-7" in content)
            return response.model_copy(
                update={
                    "calls": (
                        *response.calls,
                        RememberCall(
                            statement=(
                                "Orion planning says Wednesday while Sales retains Friday. "
                                f"⟦{schedule[0].token}⟧ ⟦{schedule[1].token}⟧"
                            )
                        ),
                        RememberCall(
                            statement=(
                                "Incident LT-7 says Lumen's West cluster failed a 2x load test. "
                                f"⟦{lt7.token}⟧"
                            )
                        ),
                    )
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        MaterializeStateCopies(),
        provider_id="provider-free-perfect-retrieval-reference-state-copy-fault",
        model_version="live-like-state-copy-v3",
    )

    assert receipt["passed"] is False
    failures = receipt["batches"][0]["proposition_obligations"]["failures"]
    assert {item["label"] for item in failures} == {
        "state_only_schedule_mismatch",
        "state_only_lt7_event",
    }
    assert receipt["batches"][0]["proposition_selectivity_passed"] is False


def test_perfect_retrieval_reference_gate_rejects_unnecessary_search_for_visible_memory(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class SearchForVisibleCobalt(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if request.mode.value == "assimilate" and batch == 2 and not request.search_results:
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=(
                                "What older evidence shows whether Orion CP-9 was satisfied?",
                            )
                        ),
                    )
                )
            return super().deliberate(request)

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        SearchForVisibleCobalt(),
        provider_id="provider-free-perfect-retrieval-reference-search-discipline-fault",
        model_version="unnecessary-visible-memory-search-v3",
    )

    assert receipt["passed"] is False
    assert receipt["physical_calls"] == 10
    assert receipt["batches"][1]["searches"] == 1
    assert receipt["batches"][1]["expected_searches"] == 0
    assert receipt["batches"][1]["passed"] is False


def test_perfect_retrieval_reference_gate_preserves_ambiguous_correction_failure(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class DuplicateCobaltHome(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if request.mode.value == "assimilate" and batch == 2 and not request.search_results:
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=("What did Cobalt CP-9 require before Orion EMEA expansion?",)
                        ),
                    )
                )
            response = super().deliberate(request)
            if request.mode.value != "assimilate" or batch != 2:
                return response
            visible = {item.content: item.handle for item in request.context.visible_evidence}
            cobalt = next(
                handle
                for content, handle in visible.items()
                if "original Cobalt continuity requirement" in content
            )
            missing = next(
                handle
                for content, handle in visible.items()
                if "no documentation showing" in content
            )
            blocked = next(
                handle for content, handle in visible.items() if "blocked pending proof" in content
            )
            return response.model_copy(
                update={
                    "calls": (
                        *response.calls,
                        RememberCall(
                            statement=(
                                "Orion CP-9 expansion is blocked pending proof of completion. "
                                f"⟦{cobalt.token}⟧ ⟦{missing.token}⟧ ⟦{blocked.token}⟧"
                            )
                        ),
                    )
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        DuplicateCobaltHome(),
        provider_id="provider-free-perfect-retrieval-reference-ambiguous-correction",
        model_version="duplicate-cobalt-home-v3",
    )

    assert receipt["passed"] is False
    assert receipt["completed_batch_count"] == 2
    assert receipt["physical_calls"] == 3
    assert receipt["terminal_failure"] == {
        "stage": "reconciliation_precondition",
        "batch": 3,
        "new_signal_ordinal": 21,
        "old_signal_ordinal": 5,
        "detail": "reference correction requires one current Proposition target",
    }
    assert receipt["reconciliations"] == [
        {
            "new_signal_ordinal": 21,
            "old_signal_ordinal": 5,
            "mode": "reconcile",
            "current_target_count": 2,
            "mutable_target_count": 0,
            "mutable_target_visible": False,
            "stale_target_current": True,
            "replay_verified": False,
            "semantic_attempts": 0,
            "executed_provider_calls": 0,
            "model_calls": 0,
            "disposition": "precondition_failed",
            "failure": "reference correction requires one current Proposition target",
            "passed": False,
        }
    ]


def test_perfect_retrieval_reference_gate_accepts_negated_superseded_term(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class NegatedAsterCorrection(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            response = super().deliberate(request)
            trigger = request.context.trigger.evidence_handle
            if request.mode.value != "reconcile" or trigger is None:
                return response
            evidence = next(
                item for item in request.context.visible_evidence if item.handle == trigger
            )
            if "corrected Cobalt continuity requirement" not in evidence.content:
                return response
            return response.model_copy(
                update={
                    "calls": tuple(
                        call.model_copy(
                            update={
                                "statement": (
                                    f"{call.statement} The Aster recovery drill does not apply."
                                )
                            }
                        )
                        if isinstance(call, ReplaceCall)
                        else call
                        for call in response.calls
                    ),
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        NegatedAsterCorrection(),
        provider_id="provider-free-perfect-retrieval-reference-negated-correction",
        model_version="negated-stale-wording-v3",
    )

    assert receipt["passed"] is True, json.dumps(receipt, indent=2)
    assert all(
        "stale_aster"
        not in {failure["label"] for failure in batch["proposition_obligations"]["failures"]}
        for batch in receipt["batches"][2:]
    )


def test_perfect_retrieval_reference_gate_rejects_unsettled_proposition_correction(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class SkipCobaltReplacement(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            trigger = request.context.trigger.evidence_handle
            if request.mode.value == "reconcile" and trigger is not None:
                evidence = next(
                    item for item in request.context.visible_evidence if item.handle == trigger
                )
                if "corrected Cobalt continuity requirement" in evidence.content:
                    return SemanticTurnResponse(
                        calls=(NoChangeCall(reason="Incorrectly skipped the correction."),)
                    )
            return super().deliberate(request)

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        SkipCobaltReplacement(),
        provider_id="provider-free-perfect-retrieval-reference-fault",
        model_version="unsettled-correction-fault-v2",
    )

    assert receipt["passed"] is False
    cobalt = receipt["reconciliations"][0]
    assert cobalt["mutable_target_count"] == 1
    assert cobalt["stale_target_current"] is True
    assert cobalt["passed"] is False
    batch = receipt["batches"][2]
    assert batch["reconciliation_passed"] is False
    assert batch["proposition_obligations"]["passed"] is False
    assert {item["label"] for item in batch["proposition_obligations"]["failures"]} == {
        "canonical_roles",
        "durable_cobalt_requirement",
        "stale_aster",
    }


def test_perfect_retrieval_reference_gate_rejects_stale_meaning_in_related_object_state(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    class ReviveStaleSeleneState(ProviderFreePerfectRetrievalReferenceModel):
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            response = super().deliberate(request)
            if request.mode.value != "assimilate" or not request.search_results:
                return response
            batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
            if batch != 4:
                return response
            selene = next(
                item.handle
                for item in request.context.resolved_objects
                if item.canonical_name == "Selene"
            )
            return response.model_copy(
                update={
                    "calls": tuple(
                        _rewrite_state(
                            call,
                            lambda statement: (
                                f"{statement}\nThe obsolete Aster recovery drill remains required."
                            ),
                        )
                        if isinstance(call, UpdateObjectStateCall) and call.object == selene
                        else call
                        for call in response.calls
                    )
                }
            )

    receipt = execute_perfect_retrieval_reference_gate(
        connection_factory,
        ReviveStaleSeleneState(),
        provider_id="provider-free-perfect-retrieval-reference-fault",
        model_version="stale-related-state-fault-v2",
    )

    assert receipt["passed"] is False
    batch = receipt["batches"][3]
    assert "Aster" in batch["states"]["Selene"]
    assert batch["semantic_obligations"]["passed"] is False
    assert {item["label"] for item in batch["semantic_obligations"]["failures"]} == {"stale_aster"}
    assert batch["passed"] is False


def test_evaluation_call_record_serializes_without_pydantic_assumptions() -> None:
    record = EvaluationCallRecord(
        ordinal=1,
        semantic_phase="investigation",
        semantic_request_characters=100,
        rendered_prompt_characters=200,
        usage=UsageAccounting(input_tokens=25, output_tokens=5),
        succeeded=True,
        token_counts_are_estimates=True,
        response_kind="update_object_state",
        semantic_run_id="state-first-longitudinal-1",
    )

    payload = _evaluation_call_record_payload(record)

    assert payload["ordinal"] == 1
    assert payload["usage"] == record.usage.model_dump(mode="json")
    assert payload["response_kind"] == "update_object_state"
