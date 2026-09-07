
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest
from psycopg import Connection

from fyralis.app import compose_runtime
from fyralis.app.companyyear import ProviderFreeCorpusModel
from fyralis.evaluation.learning_meaning_fixture import fixture_output
from fyralis.evaluation.scientific_learning_world_model import (
    ProviderFreeWorldModelScientificLearningModel,
    ScientificLearningWorldModelCorpus,
    ScientificLearningWorldModelRunner,
)
from fyralis.foundation import FrozenClock
from fyralis.semantic_loop import RunCapability
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningProposal,
)

CORPUS = (
    Path(__file__).resolve().parents[2]
    / "benchmarks"
    / "scientific_learning_world_model_v1"
    / "corpus.json"
)
V2_CORPUS = (
    Path(__file__).resolve().parents[2]
    / "benchmarks"
    / "scientific_learning_world_model_v2"
    / "corpus.json"
)
PATTERN_CORPORA = (
    (
        Path(__file__).resolve().parents[2]
        / "benchmarks"
        / "scientific_learning_world_model_temporal_v1"
        / "corpus.json"
    ),
    (
        Path(__file__).resolve().parents[2]
        / "benchmarks"
        / "scientific_learning_world_model_threshold_v1"
        / "corpus.json"
    ),
)


def test_scientific_learning_world_model_corpus_is_state_only_and_coherent() -> None:
    raw = CORPUS.read_text(encoding="utf-8")
    corpus = ScientificLearningWorldModelCorpus.load(CORPUS)

    assert [item.phase_id for item in corpus.phases] == [
        "initial_pattern",
        "counterexamples",
    ]
    assert [len(item.state_versions) for item in corpus.phases] == [4, 3]
    assert "expected" not in raw
    assert "learned_belief" not in raw
    assert "synthesized" not in raw


def test_v2_world_model_corpus_has_balanced_comparable_initial_cases() -> None:
    raw = V2_CORPUS.read_text(encoding="utf-8")
    corpus = ScientificLearningWorldModelCorpus.load(V2_CORPUS)

    assert [len(item.state_versions) for item in corpus.phases] == [6, 3]
    initial = corpus.phases[0].state_versions
    assert sum("no assigned rollback owner" in item.statement for item in initial) == 3
    assert sum("had an assigned rollback owner" in item.statement for item in initial) == 3
    assert all("standard final release checklist" in item.statement for item in initial)
    assert all("medium operational risk" in item.statement for item in initial)
    assert "expected" not in raw
    assert "learned_belief" not in raw
    assert "synthesized" not in raw


def test_direct_world_model_corpus_writes_revises_and_replays_without_assimilation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    corpus = ScientificLearningWorldModelCorpus.load(CORPUS)
    model = ProviderFreeWorldModelScientificLearningModel()
    application = compose_runtime(
        connection_factory,
        ProviderFreeCorpusModel(search_before_finalization=False),
        clock=FrozenClock(instant),
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        scientific_learning_model=model,
    )

    receipt = ScientificLearningWorldModelRunner(
        application, model, connection_factory
    ).run(corpus)

    assert receipt.passed
    assert receipt.assimilation_jobs == 0
    assert receipt.evidence_items == 7
    assert receipt.observed_state_versions == 7
    assert receipt.synthesized_state_versions == 2
    assert receipt.investigation_count == 0
    assert receipt.discovery_calls == 2
    assert receipt.hypothesis_calls == 2
    assert receipt.same_belief_lineage
    assert receipt.one_active_successor
    assert not receipt.belief_retired
    assert [item.seed_dispositions for item in receipt.phases] == [
        ("learned_belief",),
        ("learned_belief",),
    ]
    assert all(item.replay_call_free for item in receipt.phases)


def test_v2_direct_world_model_corpus_writes_revises_and_replays_without_assimilation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    corpus = ScientificLearningWorldModelCorpus.load(V2_CORPUS)
    model = ProviderFreeWorldModelScientificLearningModel()
    application = compose_runtime(
        connection_factory,
        ProviderFreeCorpusModel(search_before_finalization=False),
        clock=FrozenClock(instant),
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        scientific_learning_model=model,
    )

    receipt = ScientificLearningWorldModelRunner(
        application, model, connection_factory
    ).run(corpus)

    assert receipt.passed
    assert receipt.corpus_version == "scientific-learning-world-model-v2"
    assert receipt.assimilation_jobs == 0
    assert receipt.evidence_items == 9
    assert receipt.observed_state_versions == 9
    assert receipt.synthesized_state_versions == 2
    assert receipt.same_belief_lineage
    assert receipt.one_active_successor
    assert all(item.replay_call_free for item in receipt.phases)


@pytest.mark.parametrize("corpus_path", PATTERN_CORPORA, ids=("temporal", "threshold"))
def test_additional_pattern_corpus_writes_revises_and_replays_without_assimilation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    corpus_path: Path,
) -> None:
    corpus = ScientificLearningWorldModelCorpus.load(corpus_path)
    model = ProviderFreeWorldModelScientificLearningModel()
    application = compose_runtime(
        connection_factory,
        ProviderFreeCorpusModel(search_before_finalization=False),
        clock=FrozenClock(instant),
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        scientific_learning_model=model,
    )

    receipt = ScientificLearningWorldModelRunner(
        application, model, connection_factory
    ).run(corpus)

    assert receipt.passed
    assert receipt.assimilation_jobs == 0
    assert receipt.evidence_items == 9
    assert receipt.observed_state_versions == 9
    assert receipt.same_belief_lineage
    assert receipt.one_active_successor
    assert all(item.replay_call_free for item in receipt.phases)


def test_direct_world_model_stops_before_counterexamples_when_initial_belief_is_absent(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    class NoInitialBelief(ProviderFreeWorldModelScientificLearningModel):
        def test_learning_hypothesis(
            self, request: LearningHypothesisRequest
        ) -> LearningHypothesisOutput:
            self.hypothesis_requests.append(request)
            return fixture_output(request,
                decision="no_candidate",
                basis_entry_version_ids=tuple(
                    sorted(
                        {
                            entry.entry_version_id
                            for case in request.trajectories[:2]
                            for entry in case.entries
                        }
                    )
                ),
                grounding_trajectory_ids=tuple(
                    item.trajectory_id for item in request.trajectories[:2]
                ),
                falsification_trajectory_ids=tuple(
                    item.trajectory_id for item in request.trajectories[2:]
                ),
                reason="The initial histories do not establish a reusable belief.",
            )

    corpus = ScientificLearningWorldModelCorpus.load(CORPUS)
    model = NoInitialBelief()
    application = compose_runtime(
        connection_factory,
        ProviderFreeCorpusModel(search_before_finalization=False),
        clock=FrozenClock(instant),
        scientific_learning_model=model,
    )

    receipt = ScientificLearningWorldModelRunner(application, model, connection_factory).run(corpus)

    assert not receipt.passed
    assert [item.phase_id for item in receipt.phases] == ["initial_pattern"]
    assert receipt.observed_state_versions == 4
    assert receipt.discovery_calls == 1
    assert receipt.hypothesis_calls == 1


def test_direct_world_model_accepts_justified_retirement(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    class RetiringModel(ProviderFreeWorldModelScientificLearningModel):
        def test_learning_hypothesis(
            self, request: LearningHypothesisRequest
        ) -> LearningHypothesisOutput:
            if request.target_entry_version_id is None:
                return super().test_learning_hypothesis(request)
            self.hypothesis_requests.append(request)
            active = next(
                item
                for item in request.active_synthesized_entries
                if item.entry_version_id == request.target_entry_version_id
            )
            return fixture_output(request,
                decision="learned_belief",
                basis_entry_version_ids=tuple(
                    sorted(
                        {
                            entry.entry_version_id
                            for case in request.trajectories[:2]
                            for entry in case.entries
                        }
                    )
                ),
                grounding_trajectory_ids=tuple(
                    item.trajectory_id for item in request.trajectories[:2]
                ),
                falsification_trajectory_ids=tuple(
                    item.trajectory_id for item in request.trajectories[2:]
                ),
                proposal=LearningProposal(
                    dimension=active.dimension,
                    text="Later counterexamples invalidate the active cohort expectation.",
                    target_entry_version_id=active.entry_version_id,
                    retire=True,
                ),
                reason="Repeated counterexamples make the active belief misleading.",
            )

    corpus = ScientificLearningWorldModelCorpus.load(CORPUS)
    model = RetiringModel()
    application = compose_runtime(
        connection_factory,
        ProviderFreeCorpusModel(search_before_finalization=False),
        clock=FrozenClock(instant),
        scientific_learning_model=model,
    )

    receipt = ScientificLearningWorldModelRunner(application, model, connection_factory).run(corpus)

    assert receipt.passed
    assert receipt.same_belief_lineage
    assert receipt.belief_retired
    assert not receipt.one_active_successor
