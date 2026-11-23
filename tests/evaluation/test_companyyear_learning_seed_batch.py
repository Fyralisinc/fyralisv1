from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from fyralis.app import RuntimeApplication
from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import (
    ScientificLearningFrontierOutcome,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedOutcome,
    ScientificLearningSeedRequest,
    learning_compat,
)
from fyralis.semantic_loop.object_states import _access_scope_digest
from fyralis_evaluation.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    CorpusExecutionState,
    MutableCorpusClock,
)
from fyralis_evaluation.companyyear_bundle import CorpusExecutionJournal, iter_execution_events


def test_companyyear_runs_four_frontier_seeds_in_one_ordered_batch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
    tenant = TenantId("companyyear-learning-batch")
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("companyyear-worker"),
        compartments=frozenset({"company"}),
        policy_version=1,
    )
    snapshot = RetrievalSnapshot(
        scope_id=RunId("companyyear-learning-snapshot"),
        frozen_at=now,
        evidence_cutoff_sequence=40,
        semantic_cutoff_version=20,
        object_cutoff_version=10,
        binding_cutoff_sequence=30,
        access_policy_version=principal.policy_version,
        access_scope_digest=_access_scope_digest(principal),
    )
    seed_ids = tuple(f"seed-{ordinal}" for ordinal in range(1, 5))

    class FakeLoop:
        def __init__(self) -> None:
            self.frontier_calls = 0
            self.batch_calls: list[tuple[ScientificLearningSeedRequest, ...]] = []
            self.next_seed_calls = 0

        def record_frontier(
            self,
            request: ScientificLearningFrontierRequest,
        ) -> ScientificLearningFrontierOutcome:
            self.frontier_calls += 1
            return ScientificLearningFrontierOutcome(
                tenant_id=request.tenant_id,
                learning_run_id=request.learning_run_id,
                disposition="queued",
                from_learning_sequence=0,
                through_learning_sequence=4,
                seed_ids=seed_ids,
                provider_calls=1,
                completed_at=now,
            )

        def record_batch(
            self,
            requests: tuple[ScientificLearningSeedRequest, ...],
        ) -> tuple[ScientificLearningSeedOutcome | None, ...]:
            self.batch_calls.append(requests)
            return tuple(
                ScientificLearningSeedOutcome(
                    tenant_id=request.tenant_id,
                    seed_id=cast(str, request.seed_id),
                    disposition="no_candidate",
                    provider_calls=1,
                    search_count=0,
                    reason=f"Rejected {request.seed_id} in frontier order.",
                    completed_at=now,
                )
                for request in requests
            )

        def forbid_single_seed(
            self,
            _request: ScientificLearningSeedRequest,
        ) -> ScientificLearningSeedOutcome | None:
            self.next_seed_calls += 1
            raise AssertionError("CompanyYear must use the batched seed method")

    loop = FakeLoop()
    monkeypatch.setattr(
        learning_compat,
        "run_frontier_once",
        lambda owner, request: owner.record_frontier(request),
    )
    monkeypatch.setattr(
        learning_compat,
        "run_seed_batch",
        lambda owner, requests: owner.record_batch(requests),
    )
    monkeypatch.setattr(
        learning_compat,
        "run_next_seed",
        lambda owner, request: owner.forbid_single_seed(request),
    )
    application = cast(
        RuntimeApplication,
        SimpleNamespace(scientific_learning_loop=loop),
    )
    executor = CompanyYearCorpusExecutor(
        cast(Any, None),
        application,
        MutableCorpusClock(now),
        CorpusExecutionConfig(),
    )
    state = cast(
        CorpusExecutionState,
        SimpleNamespace(
            execution_id="companyyear-learning-batch-proof",
            tenant_id=tenant,
        ),
    )
    journal_path = tmp_path / "events.jsonl"
    journal = CorpusExecutionJournal(journal_path, state.execution_id)
    call_order: list[str] = []

    def frozen_snapshot(
        _state: CorpusExecutionState,
        _principal: PrincipalContext,
        snapshot_journal: CorpusExecutionJournal,
        *,
        through_ordinal: int,
    ) -> RetrievalSnapshot:
        call_order.append("snapshot")
        snapshot_journal.append(
            "automatic_learning_snapshot",
            "completed",
            corpus_time=now,
            ordinal=through_ordinal,
            details={"snapshot_scope": str(snapshot.scope_id)},
        )
        return snapshot

    monkeypatch.setattr(executor, "_automatic_learning_snapshot", frozen_snapshot)
    executor.run_learning_checkpoint(
        state,
        principal,
        journal,
        fallback_owner_object_id=ObjectId("companyyear-root"),
        through_ordinal=40,
    )

    events = tuple(iter_execution_events(journal_path))
    checkpoint = events[-1]
    requests = loop.batch_calls[0]
    assert loop.frontier_calls == 1
    assert len(loop.batch_calls) == 1
    assert loop.next_seed_calls == 0
    assert tuple(request.seed_id for request in requests) == seed_ids
    assert all(
        request.fallback_owner_object_id == ObjectId("companyyear-root") for request in requests
    )
    assert len({request.snapshot.model_dump_json() for request in requests}) == 1
    assert call_order == ["snapshot"]
    assert [event.event_type for event in events] == [
        "automatic_learning_snapshot",
        "automatic_learning_checkpoint",
    ]
    assert checkpoint.status == "completed"
    assert tuple(item["seed_id"] for item in checkpoint.details["seed_outcomes"]) == seed_ids
