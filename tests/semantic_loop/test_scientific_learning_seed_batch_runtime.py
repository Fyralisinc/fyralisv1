from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from psycopg import Connection

from fyralis.evaluation.learning_meaning_fixture import fixture_output
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import TenantId
from fyralis.objects import ObjectRegistry
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningSeedProposal,
    ScientificLearningSeedRequest,
)
from tests.semantic_loop.test_scientific_learning import _runtime


class _SingleSeedScientificModel:
    def __init__(self) -> None:
        self.hypothesis_requests: list[LearningHypothesisRequest] = []

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        entries = request.frontier_entries
        groups = tuple(entries[index::4] for index in range(4))
        return LearningDiscoveryOutput(
            seeds=tuple(
                LearningSeedProposal(
                    ordinal=ordinal,
                    hypothesis=f"Hypothesis {ordinal} may describe a repeated readiness pattern.",
                    why_useful="It may improve interpretation of future readiness changes.",
                    focus_object_ids=tuple(sorted({item.object_id for item in group}, key=str))[:8],
                    source_entry_version_ids=tuple(item.entry_version_id for item in group),
                )
                for ordinal, group in enumerate(groups, start=1)
            )
        )

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        searches = ":seed:3:" in request.seed_id or ":seed:4:" in request.seed_id
        if searches and not request.search_rounds:
            return fixture_output(request,
                decision="search",
                search_questions=(f"What State history could falsify {request.seed_id}?",),
                reason="One bounded falsification search is required.",
            )
        return _no_candidate(request)


def test_seed_batch_preserves_per_seed_attempts_searches_outcomes_and_replay(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = _SingleSeedScientificModel()
    loop, frontier_request, seed_request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,  # type: ignore[arg-type]
    )
    frontier = loop.run_frontier_once(frontier_request)
    assert len(frontier.seed_ids) == 4
    requests = tuple(
        ScientificLearningSeedRequest(
            tenant_id=seed_request.tenant_id,
            learning_scope=seed_request.learning_scope,
            principal=seed_request.principal,
            snapshot=seed_request.snapshot,
            seed_id=seed_id,
        )
        for seed_id in frontier.seed_ids
    )

    outcomes = loop.run_seed_batch(requests)

    assert len(model.hypothesis_requests) == 6
    assert tuple(item.seed_id if item is not None else None for item in outcomes) == (
        *frontier.seed_ids,
    )
    assert tuple(item.disposition for item in outcomes if item is not None) == (
        "no_candidate",
        "no_candidate",
        "no_candidate",
        "no_candidate",
    )
    assert tuple(item.provider_calls for item in outcomes if item is not None) == (1, 1, 2, 2)
    assert tuple(item.search_count for item in outcomes if item is not None) == (0, 0, 1, 1)

    with connection_factory() as connection:
        attempts = connection.execute(
            """
            SELECT semantic_run_id, array_agg(attempt_number ORDER BY attempt_number),
                   bool_and(status='completed')
            FROM semantic_runs.attempts
            WHERE tenant_id=%s AND semantic_run_id=ANY(%s)
            GROUP BY semantic_run_id ORDER BY semantic_run_id
            """,
            (str(tenant), list(frontier.seed_ids)),
        ).fetchall()
        searches = connection.execute(
            """
            SELECT semantic_run_id, count(*) FROM semantic_runs.searches
            WHERE tenant_id=%s AND semantic_run_id=ANY(%s)
            GROUP BY semantic_run_id ORDER BY semantic_run_id
            """,
            (str(tenant), list(frontier.seed_ids)),
        ).fetchall()
    attempts_by_seed = {row[0]: (row[1], row[2]) for row in attempts}
    assert tuple(attempts_by_seed[seed_id] for seed_id in frontier.seed_ids) == (
        ([1], True),
        ([1], True),
        ([1, 2], True),
        ([1, 2], True),
    )
    assert {row[0]: row[1] for row in searches} == {seed_id: 1 for seed_id in frontier.seed_ids[2:]}

    call_count = len(model.hypothesis_requests)
    replay = loop.run_seed_batch(requests)

    assert len(model.hypothesis_requests) == call_count
    assert all(item is not None and item.replayed for item in replay)
    assert tuple(item.seed_id if item is not None else None for item in replay) == (
        *frontier.seed_ids,
    )


def _no_candidate(request: LearningHypothesisRequest) -> LearningHypothesisOutput:
    return LearningHypothesisOutput(
        decision="no_candidate",
        basis_entry_version_ids=tuple(
            sorted(
                {entry.entry_version_id for case in request.trajectories for entry in case.entries}
            )
        ),
        grounding_trajectory_ids=tuple(item.trajectory_id for item in request.trajectories),
        reason="The bounded evidence does not establish a reusable conclusion.",
    )
