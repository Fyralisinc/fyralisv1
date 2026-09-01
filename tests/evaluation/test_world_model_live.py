from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.evaluation.world_model_benchmark import Uncertainty
from fyralis.evaluation.world_model_live import (
    ProjectionValueItem,
    QuestionSupportProjection,
    StateVersionProjection,
    WorldModelProjection,
    WorldModelRuntimeInput,
    assemble_submission,
    compile_runtime_projection,
)
from fyralis.evidence import SemanticRoute, signal_type_definitions
from fyralis.foundation import HandleKind, RunHandle, TenantId
from fyralis.semantic_loop import ObjectLocalStateEntryHandle
from fyralis.workflows import AssimilationTelemetry, ReconciliationTelemetry
from scripts.run_world_model_live import (
    BINDING_CORRECTIONS_ROOT,
    _apply_binding_corrections,
    _drain_event,
    _infrastructure_failures,
    _ProviderFreeProbeModel,
    _receipt_target,
    _scope_safe_history,
    _signal_type,
    _validate_bitemporal_input,
    _validate_event_effect_attribution,
)

ROOT = Path(__file__).resolve().parents[2]
BENCHMARK = ROOT / "benchmarks" / "world_model_v1"


def test_provider_free_probe_explicitly_keeps_every_required_state_entry() -> None:
    first_entry = ObjectLocalStateEntryHandle(token="entry-1")
    second_entry = ObjectLocalStateEntryHandle(token="entry-2")
    owner = RunHandle(kind=HandleKind.OBJECT, token="owner-1")
    request = SimpleNamespace(
        context=SimpleNamespace(
            trigger=SimpleNamespace(question=None, evidence_handles=()),
            visible_evidence=(),
        ),
        required_state_review_entry_handles=(first_entry, second_entry),
        object_local_states=(
            SimpleNamespace(
                object_handle=owner,
                entries=(
                    SimpleNamespace(entry=first_entry),
                    SimpleNamespace(entry=second_entry),
                ),
            ),
        ),
    )

    response = _ProviderFreeProbeModel().deliberate(request)

    assert len(response.calls) == 1
    call = response.calls[0]
    assert call.tool == "update_object_state"
    assert call.object == owner
    assert {item.entry for item in call.keep} == {first_entry, second_entry}
    assert not any((call.add, call.revise, call.close, call.support))


def test_provider_free_receipt_honors_requested_preflight_path(tmp_path: Path) -> None:
    requested = tmp_path / "current-byte-preflight.json"
    run_dir = tmp_path / "run"

    assert (
        _receipt_target(
            live=False,
            preflight=requested,
            run_dir=run_dir,
            infrastructure_failures=[],
            benchmark_passed=False,
        )
        == requested
    )
    assert (
        _receipt_target(
            live=False,
            preflight=requested,
            run_dir=run_dir,
            infrastructure_failures=["runtime_failed"],
            benchmark_passed=False,
        )
        == run_dir / "failed-receipt.json"
    )


def test_runtime_input_excludes_gold_question_fields() -> None:
    runtime_input = WorldModelRuntimeInput.load(BENCHMARK)

    assert len(runtime_input.evidence) == 100
    assert len(runtime_input.questions) == 15
    assert set(runtime_input.questions[0].model_dump()) == {
        "question_id",
        "checkpoint_id",
        "principal_scope",
        "question",
    }


def test_binding_v2_adds_only_the_explicitly_named_sales_target_to_e037() -> None:
    original = WorldModelRuntimeInput.load(BENCHMARK)

    corrected, contract = _apply_binding_corrections(original, BINDING_CORRECTIONS_ROOT)

    original_e037 = next(item for item in original.evidence if item.evidence_id == "E037")
    corrected_e037 = next(item for item in corrected.evidence if item.evidence_id == "E037")
    original_e038 = next(item for item in original.evidence if item.evidence_id == "E038")
    corrected_e038 = next(item for item in corrected.evidence if item.evidence_id == "E038")
    assert original_e037.bound_object_ids == ("acme_expansion_msa", "support", "leo")
    assert corrected_e037.bound_object_ids == (
        "acme_expansion_msa",
        "support",
        "leo",
        "sales",
    )
    assert corrected_e038 == original_e038
    assert tuple(item.content for item in corrected.evidence) == tuple(
        item.content for item in original.evidence
    )
    assert contract["version"] == "world-model-binding-v2"
    assert contract["correction_count"] == 1


def test_world_model_bitemporal_input_is_coherent_and_monotonic() -> None:
    runtime_input = WorldModelRuntimeInput.load(BENCHMARK)

    _validate_bitemporal_input(runtime_input)

    first = runtime_input.evidence[0]
    future_event = first.model_copy(
        update={"event_time": first.arrival_time + timedelta(seconds=1)}
    )
    with pytest.raises(ValueError, match="occurs after its arrival time"):
        _validate_bitemporal_input(replace(runtime_input, evidence=(future_event,)))

    reversed_arrivals = (
        runtime_input.evidence[1],
        runtime_input.evidence[0],
    )
    with pytest.raises(ValueError, match="arrival timeline must be monotonic"):
        _validate_bitemporal_input(replace(runtime_input, evidence=reversed_arrivals))


def test_world_model_sources_map_to_governed_reconciliation_signal_types() -> None:
    runtime_input = WorldModelRuntimeInput.load(BENCHMARK)
    signal_types = tuple(_signal_type(item.source_id) for item in runtime_input.sources)

    assert len(signal_types) == len(set(signal_types))
    assert len(signal_type_definitions(signal_types)) == len(runtime_input.sources)

    with pytest.raises(ValueError, match="lacks a governed signal type"):
        _signal_type("unknown")


def test_public_state_history_excludes_restricted_predecessor_evidence() -> None:
    raw_evidence = [
        {"runtime_evidence_id": "runtime-public-1", "access_scope": "company_all"},
        {
            "runtime_evidence_id": "runtime-restricted",
            "access_scope": "security_confidential",
        },
        {"runtime_evidence_id": "runtime-public-2", "access_scope": "company_all"},
    ]
    evidence_map = {
        "runtime-public-1": "E067",
        "runtime-restricted": "E066",
        "runtime-public-2": "E071",
    }

    assert _scope_safe_history(
        list(evidence_map),
        "company_all",
        raw_evidence,
        evidence_map,
    ) == ["runtime-public-1", "runtime-public-2"]


def test_submission_assembly_uses_actual_runtime_lineage_and_projection() -> None:
    runtime_input = WorldModelRuntimeInput.load(BENCHMARK)
    raw = {
        "objects": [
            {
                "benchmark_object_id": "orion",
                "runtime_object_id": "runtime-orion",
                "name": "Orion",
                "kind": "project",
            }
        ],
        "evidence": [
            {
                "benchmark_evidence_id": "E001",
                "runtime_evidence_id": "runtime-e001",
                "ordinal": 1,
                "batch_id": "B01",
                "access_scope": "company_all",
                "semantic_route": "assimilate",
                "content": "Alice moves Orion from planned to queued.",
            }
        ],
        "operations": [
            {
                "benchmark_evidence_id": "E001",
                "effects": [
                    {
                        "entry_version_id": "entry-v1",
                        "runtime_object_id": "runtime-orion",
                        "object_name": "Orion",
                        "operation": "add",
                        "runtime_dimension": "execution_status",
                        "statement": "Orion is queued.",
                        "close_reason": None,
                        "basis_evidence_ids": ["E001"],
                        "access_scope": "company_all",
                    }
                ],
            }
        ],
        "checkpoints": [
            {
                "after_evidence_id": "E020",
                "active_entries": [
                    {
                        "entry_version_id": "entry-v1",
                        "runtime_object_id": "runtime-orion",
                        "object_name": "Orion",
                        "runtime_dimension": "execution_status",
                        "belief": "Orion is queued.",
                        "basis_evidence_ids": ["runtime-e001"],
                        "history_evidence_ids": [],
                        "access_scope": "company_all",
                    }
                ],
            }
        ],
        "questions": [
            {
                "question_id": "Q-020-01",
                "checkpoint_id": "CP-020",
                "after_evidence_id": "E020",
                "principal_scope": "company_all",
                "question": "What is Orion's status?",
                "answer": "Orion is queued.",
                "cited_evidence_ids": ["E001"],
                "selected_entry_version_ids": ["entry-v1"],
                "semantic_calls": 1,
                "searches": 0,
                "error_type": None,
                "error_message": None,
                "canonical_state_unchanged": True,
            }
        ],
    }
    compiled = compile_runtime_projection(runtime_input, raw)
    assert compiled.state_versions[0].dimension_id == "execution_status"
    assert compiled.state_versions[0].value_items == (
        ProjectionValueItem(key="answer", value="Orion is queued."),
    )
    assert compiled.questions[0].current_entry_version_ids == ("entry-v1",)
    assert compiled.questions[0].evidence_ids == ("E001",)

    projection = WorldModelProjection(
        state_versions=(
            StateVersionProjection(
                entry_version_id="entry-v1",
                dimension_id="execution_status",
                value_items=(ProjectionValueItem(key="status", value="queued"),),
                uncertainty=Uncertainty.RESOLVED,
            ),
        ),
        relationships=(),
        questions=(
            QuestionSupportProjection(
                question_id="Q-020-01",
                current_entry_version_ids=("entry-v1",),
                historical_evidence_ids=(),
                relationship_ids=(),
                evidence_ids=("E001",),
            ),
        ),
        learnings=(),
    )

    submission = assemble_submission(runtime_input, raw, projection)

    assert submission.operations[0].effects[0].dimension_id == "execution_status"
    assert submission.checkpoints[0].current_state[0].value == {"status": "queued"}
    assert submission.questions[0].current_state_keys == ("orion.execution_status@company_all",)


def test_infrastructure_gate_uses_final_workflow_status_and_separates_answer_quality() -> None:
    runtime_input = WorldModelRuntimeInput.load(BENCHMARK)
    assimilation = [
        {"job": {"workflow_id": f"assimilation-{ordinal}", "status": "complete"}}
        for ordinal in range(93)
    ]
    assimilation.insert(
        49,
        {"job": {"workflow_id": "assimilation-49", "status": "retryable"}},
    )
    reconciliation = [
        {"scope": {"scope_id": f"reconciliation-{ordinal}", "status": "complete"}}
        for ordinal in range(7)
    ]
    raw = {
        "evidence": [
            {
                "arrival_time": "2026-09-01T14:00:00+00:00",
                "recorded_at": "2026-09-01T14:00:00+00:00",
            }
        ]
        * 100,
        "operations": [{}] * 100,
        "checkpoints": [{}] * 5,
        "questions": [
            {
                "error_type": "QuestionNotAnswered" if ordinal == 0 else None,
                "canonical_state_unchanged": True,
            }
            for ordinal in range(15)
        ],
        "workflow": [{"assimilation": assimilation, "reconciliation": reconciliation}],
        "learning": {},
    }

    failures = _infrastructure_failures(
        raw,
        runtime_input,
        physical_calls=119,
        live=True,
        projection_call={"succeeded": True, "physical_calls": 0},
    )

    assert failures == []


class _Result:
    def __init__(self, event_id: str, status: str) -> None:
        self.job = SimpleNamespace(event_id=event_id)
        self._status = status

    def model_dump(self, *, mode: str) -> dict[str, object]:
        assert mode == "json"
        return {"job": {"event_id": self.job.event_id, "status": self._status}}


class _RetryingAssimilation:
    def __init__(self, jobs: "_RetryingJobs", *, leased_retry: bool = False) -> None:
        self._jobs = jobs
        self._leased_retry = leased_retry
        self._empty_polls = 0

    def run_once(self, *args: object, **kwargs: object) -> tuple[_Result, ...]:
        if self._leased_retry and self._jobs.status == "retryable" and self._empty_polls == 0:
            self._empty_polls += 1
            return ()
        self._jobs.attempts += 1
        self._jobs.status = "retryable" if self._jobs.attempts == 1 else "complete"
        return (_Result(self._jobs.event_id, self._jobs.status),)


class _RetryingJobs:
    def __init__(self, event_id: str) -> None:
        self.event_id = event_id
        self.attempts = 0
        self.status: str | None = None

    def get_job(self, tenant: TenantId, event_id: str) -> object | None:
        assert event_id == self.event_id
        if self.status is None:
            return None
        return SimpleNamespace(status=self.status)

    def telemetry(self, tenant: TenantId) -> AssimilationTelemetry:
        return AssimilationTelemetry(
            tenant_id=tenant,
            total_jobs=1,
            running_jobs=0,
            retryable_jobs=1 if self.status == "retryable" else 0,
            completed_jobs=1 if self.status == "complete" else 0,
            failed_jobs=0,
            total_attempts=max(1, self.attempts),
        )


class _EmptyReconciliationStore:
    def telemetry(self, tenant: TenantId) -> ReconciliationTelemetry:
        return ReconciliationTelemetry(
            tenant_id=tenant,
            total_scopes=0,
            pending_scopes=0,
            running_scopes=0,
            complete_scopes=0,
            failed_scopes=0,
            unsettled_targets=0,
        )


def test_world_model_event_drain_retries_to_terminal_before_returning() -> None:
    tenant = TenantId("world-model-drain-test")
    runtime_evidence_id = "runtime-e036"
    from fyralis.evidence.payload import route_event_id

    event_id = route_event_id(str(tenant), runtime_evidence_id, "assimilate")
    jobs = _RetryingJobs(event_id)
    application = SimpleNamespace(
        assimilation_jobs=jobs,
        assimilation=_RetryingAssimilation(jobs),
        reconciliation_store=_EmptyReconciliationStore(),
    )
    append = SimpleNamespace(
        evidence=SimpleNamespace(evidence_id=runtime_evidence_id),
        semantic_route=SemanticRoute.ASSIMILATE,
    )

    result = _drain_event(application, tenant, SimpleNamespace(), append, "E036")

    assert [item["job"]["status"] for item in result["assimilation"]] == [
        "retryable",
        "complete",
    ]
    assert result["barrier"]["quiescent"] is True


def test_world_model_event_drain_polls_a_leased_retry_until_claimable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tenant = TenantId("world-model-leased-retry-test")
    runtime_evidence_id = "runtime-e089"
    from fyralis.evidence.payload import route_event_id

    event_id = route_event_id(str(tenant), runtime_evidence_id, "assimilate")
    jobs = _RetryingJobs(event_id)
    assimilation = _RetryingAssimilation(jobs, leased_retry=True)
    application = SimpleNamespace(
        assimilation_jobs=jobs,
        assimilation=assimilation,
        reconciliation_store=_EmptyReconciliationStore(),
    )
    append = SimpleNamespace(
        evidence=SimpleNamespace(evidence_id=runtime_evidence_id),
        semantic_route=SemanticRoute.ASSIMILATE,
    )
    sleeps: list[float] = []
    monkeypatch.setattr("scripts.run_world_model_live.time.sleep", sleeps.append)

    result = _drain_event(application, tenant, SimpleNamespace(), append, "E089")

    assert [item["job"]["status"] for item in result["assimilation"]] == [
        "retryable",
        "complete",
    ]
    assert sleeps == [0.25]
    assert result["barrier"]["quiescent"] is True


def test_world_model_effect_attribution_rejects_lagged_workflow_effect() -> None:
    current = {
        "semantic_run_id": "semantic-current",
        "formation_context": {"trigger_evidence_ids": ["runtime-e037"]},
    }
    _validate_event_effect_attribution([current], "runtime-e037", "E037")

    lagged = {
        "semantic_run_id": "semantic-e036",
        "formation_context": {"trigger_evidence_ids": ["runtime-e036"]},
    }
    with pytest.raises(RuntimeError, match="attribution drifted"):
        _validate_event_effect_attribution([lagged], "runtime-e037", "E037")
