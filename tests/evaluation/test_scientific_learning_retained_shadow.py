import json
import uuid
from pathlib import Path
from typing import Any

import psycopg

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    learning_compat,
)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from scripts.migrate import apply_migrations
from scripts.run_scientific_learning_retained_shadow import (
    ARTIFACT_ROOT,
    ASSAY_VERSION,
    DEFAULT_CALL_LIMIT,
    DEFAULT_MAX_SEEDS,
    DEFAULT_MAX_TRANSITIONS,
    EXPECTED_SOURCE_DUMP_SHA256,
    ROOT,
    SOURCE_DUMP,
    SOURCE_STATE,
    _counts,
    _create_database,
    _drop_database,
    _preflight_payload,
    _receipt_preflight_reference,
    _repository_path,
    _restore_database,
    _sha256,
)

LIVE_RECEIPT = ARTIFACT_ROOT / "runs" / "20260904T142926162885Z" / "receipt.json"


class _SavedScientificModel:
    def __init__(self, receipt: dict[str, Any]) -> None:
        calls = receipt["calls"]
        assert isinstance(calls, list)
        self._calls: list[dict[str, Any]] = calls
        self.physical_provider_calls = 0
        self.replayed_responses = 0

    def _response(self, expected_stage: str) -> Any:
        call = self._calls[self.replayed_responses]
        assert isinstance(call, dict) and call["stage"] == expected_stage
        self.replayed_responses += 1
        return call["response"]

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        assert len(request.frontier_entries) == DEFAULT_MAX_TRANSITIONS
        return LearningDiscoveryOutput.model_validate(self._response("discovery"))

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        assert request.trajectories
        return LearningHypothesisOutput.model_validate(self._response("hypothesis"))


def test_retained_shadow_preflight_is_zero_call_and_bounded() -> None:
    payload = _preflight_payload()

    assert payload["provider_free"] is True
    assert payload["physical_model_calls"] == 0
    assert payload["passed"] is True
    runtime = payload["runtime"]
    assert isinstance(runtime, dict)
    assert runtime["source_dump_sha256"] == EXPECTED_SOURCE_DUMP_SHA256
    assert payload["bounds"] == {
        "frontier_batches": 1,
        "max_transitions": DEFAULT_MAX_TRANSITIONS,
        "max_seeds": DEFAULT_MAX_SEEDS,
        "physical_call_limit": DEFAULT_CALL_LIMIT,
    }


def test_retained_shadow_normalizes_relative_preflight_before_live_receipt() -> None:
    relative = Path("artifacts/evaluation/retained-shadow/preflight.json")
    absolute = Path("/tmp/fyralis-retained-shadow-preflight.json")
    external = Path("/tmp/other-worktree/provider-free-preflight.json")

    assert _repository_path(relative) == (ROOT / relative).resolve()
    assert _repository_path(absolute) == absolute.resolve()
    assert _receipt_preflight_reference(ROOT / relative) == str(relative)
    assert _receipt_preflight_reference(external) == str(external)


def test_saved_live_responses_write_both_patterns_to_companyyear_fallback() -> None:
    source_state: dict[str, Any] = json.loads(SOURCE_STATE.read_text(encoding="utf-8"))
    live_receipt: dict[str, Any] = json.loads(LIVE_RECEIPT.read_text(encoding="utf-8"))
    tenant_id = TenantId(source_state["tenant_id"])
    principal = PrincipalContext(
        tenant_id=tenant_id,
        principal_id=PrincipalId("companyyear-runtime-worker"),
        compartments=frozenset(source_state["worker_compartments"]),
        policy_version=1,
    )
    database = f"fyralis_scientific_shadow_fallback_{uuid.uuid4().hex[:12]}"
    database_url = f"postgresql:///{database}"
    _create_database(database)
    try:
        _restore_database(database_url)

        def connect() -> psycopg.Connection[Any]:
            return psycopg.connect(database_url)

        with connect() as connection:
            apply_migrations(connection)
            baseline = _counts(connection, tenant_id)
            trigger_row = connection.execute(
                """
                SELECT evidence_id FROM evidence.items WHERE tenant_id=%s
                ORDER BY evidence_sequence DESC LIMIT 1
                """,
                (str(tenant_id),),
            ).fetchone()
        assert trigger_row is not None
        root = (
            ObjectRegistry(connect, EvidenceLedger(connect))
            .register(
                RegisterObjectRequest(
                    tenant_id=tenant_id,
                    kind=ObjectKind.ORGANIZATION,
                    canonical_name=f"CompanyYear {source_state['company_id']}",
                ),
                f"companyyear-register-root-{source_state['company_id']}",
            )
            .object
        )
        snapshot = (
            PostgresRetrieval(connect)
            .bootstrap(
                tenant_id,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=RunId("scientific-learning-fallback-replay-snapshot"),
                    trigger_evidence_id=EvidenceId(trigger_row[0]),
                ),
            )
            .snapshot
        )
        model = _SavedScientificModel(live_receipt)
        states = PostgresObjectLocalStateStore(connect)
        loop = PostgresScientificLearningLoop(
            connect,
            model,
            states,
            PostgresLearningStateWriter(connect, states),
            PostgresInvestigationStore(connect),
        )
        frontier = learning_compat.run_frontier_once(
            loop,
            ScientificLearningFrontierRequest(
                tenant_id=tenant_id,
                learning_run_id=RunId("scientific-learning-fallback-replay"),
                learning_scope=ASSAY_VERSION,
                principal=principal,
                min_meaningful_transitions=DEFAULT_MAX_TRANSITIONS,
                max_meaningful_transitions=DEFAULT_MAX_TRANSITIONS,
            ),
        )
        outcomes = tuple(
            learning_compat.run_next_seed(
                loop,
                ScientificLearningSeedRequest(
                    tenant_id=tenant_id,
                    learning_scope=ASSAY_VERSION,
                    principal=principal,
                    snapshot=snapshot,
                    seed_id=seed_id,
                    fallback_owner_object_id=root.object_id,
                ),
            )
            for seed_id in frontier.seed_ids[:DEFAULT_MAX_SEEDS]
        )
        with connect() as connection:
            final = _counts(connection, tenant_id)
            owner_rows = connection.execute(
                """
                SELECT DISTINCT effect.object_id
                FROM semantic_runs.object_local_state_effects effect
                JOIN semantic_runs.runs run
                  ON run.tenant_id=effect.tenant_id
                 AND run.semantic_run_id=effect.semantic_run_id
                WHERE effect.tenant_id=%s
                  AND run.semantic_run_id LIKE '%%:seed:%%:write'
                """,
                (str(tenant_id),),
            ).fetchall()

        assert tuple(outcome.disposition for outcome in outcomes if outcome is not None) == (
            "learned_belief",
            "learned_belief",
        )
        assert owner_rows == [(str(root.object_id),)]
        assert final["synthesized_state_versions"] == (baseline["synthesized_state_versions"] + 2)
        assert final["investigations"] == baseline["investigations"]
        assert model.replayed_responses == 4
        assert model.physical_provider_calls == 0
        assert _sha256(SOURCE_DUMP) == EXPECTED_SOURCE_DUMP_SHA256
    finally:
        _drop_database(database)
