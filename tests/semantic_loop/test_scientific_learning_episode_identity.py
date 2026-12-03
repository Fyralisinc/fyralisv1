from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

from fyralis.foundation import ObjectId, RunId, TenantId
from fyralis.semantic_loop.learning import (
    LearningModelOutput,
    LearningModelRequest,
    LearningStateEntryVersion,
    LearningTrajectory,
    _admit_learning_output,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningProposal,
    PostgresScientificLearningLoop,
    ScientificLearningSeedRequest,
)


class _TrajectoryCursor:
    def __init__(self, rows: tuple[dict[str, Any], ...]) -> None:
        self._rows = rows
        self._ordinal = -1
        self._metadata = False

    def execute(self, query: str, _parameters: object) -> None:
        self._metadata = query.startswith("SELECT evidence_id, source_created_at")
        if not self._metadata:
            self._ordinal += 1

    def fetchall(self) -> list[dict[str, Any]]:
        return [] if self._metadata else [self._rows[self._ordinal]]


def test_history_container_identity_preserves_legacy_receipt_replay(monkeypatch: Any) -> None:
    object_ordinals = (*range(1, 9), *range(1, 5))
    rows = tuple(
        {
            "object_id": f"project-{object_ordinal:02d}",
            "state_version": trajectory_ordinal,
            "state_effect_digest": f"{trajectory_ordinal:064x}",
            "entry_version_id": f"entry-{trajectory_ordinal:02d}-v1",
            "dimension": f"dimension-{trajectory_ordinal:02d}",
            "statement": f"Project {object_ordinal:02d} dimension {trajectory_ordinal:02d}.",
        }
        for trajectory_ordinal, object_ordinal in enumerate(object_ordinals, start=1)
    )
    cursor = _TrajectoryCursor(rows)
    request = cast(
        ScientificLearningSeedRequest,
        SimpleNamespace(
            tenant_id=TenantId("episode-identity-tenant"),
            principal=object(),
            observed_through_sequence=None,
            snapshot=SimpleNamespace(
                frozen_at=object(),
                object_cutoff_version=12,
                evidence_cutoff_sequence=100,
                access_scope_digest="0" * 64,
            ),
        ),
    )
    monkeypatch.setattr(
        "fyralis.semantic_loop.scientific_learning._entry_support_closure",
        lambda *_args: ((), ()),
    )
    monkeypatch.setattr(
        "fyralis.semantic_loop.scientific_learning._current_evidence_visible",
        lambda *_args: True,
    )
    loop = object.__new__(PostgresScientificLearningLoop)

    trajectories = loop._trajectory_rows(
        cursor,
        request,
        tuple(f"entry-{ordinal:02d}" for ordinal in range(1, 13)),
    )

    assert len(trajectories) == 8
    assert len({item.episode_id for item in trajectories}) == 8
    assert trajectories[0].trajectory_id == "case:project-01"
    assert trajectories[0].episode_id == "object:project-01"
    assert len(trajectories[0].entries) == 2

    model_request = LearningModelRequest(
        learning_run_id=RunId("eight-project-episode-admission"),
        trajectories=trajectories,
        eligible_owner_ids_nearest_first=(ObjectId("shared-workflow"),),
    )
    output = LearningModelOutput(
        decision="transition",
        operation="add",
        dimension="shared readiness pattern",
        statement="A bounded readiness pattern appears across the reviewed Projects.",
        owner_object_id=ObjectId("shared-workflow"),
        basis_trajectory_ids=tuple(item.trajectory_id for item in trajectories),
        basis_entry_version_ids=tuple(
            entry.entry_version_id for item in trajectories for entry in item.entries
        ),
        reason="The pattern remains supported after a falsification check.",
    )
    _, _, receipt = _admit_learning_output(
        model_request,
        output,
        falsification_test_trajectory_ids=(trajectories[-1].trajectory_id,),
    )

    assert receipt.disposition == "candidate"
    assert receipt.independent_episode_count == 8


def test_many_basis_trajectories_from_one_episode_terminalize_without_writing() -> None:
    trajectories = tuple(
        LearningTrajectory(
            trajectory_id=f"trajectory-{ordinal:02d}",
            episode_id="object:shared-project",
            access_scope_digest="0" * 64,
            entries=(
                LearningStateEntryVersion(
                    object_id=ObjectId("shared-project"),
                    state_version=ordinal,
                    state_effect_digest=f"{ordinal:064x}",
                    entry_version_id=f"entry-{ordinal:02d}-v1",
                    dimension=f"dimension-{ordinal:02d}",
                    statement=f"Shared Project dimension {ordinal:02d}.",
                ),
            ),
        )
        for ordinal in range(1, 9)
    )
    model_request = LearningHypothesisRequest(
        seed_id="single-episode-seed",
        hypothesis="Several State questions may describe a reusable pattern.",
        why_useful="The result could improve future interpretation.",
        trajectories=trajectories,
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("shared-system"),
                object_name="Shared system",
                object_kind="system",
            ),
        ),
    )
    from fyralis.semantic_loop.learning_assessment import (
        LearningAssessedCase,
        LearningMeaningAssessment,
        LearningObservation,
    )

    output = LearningHypothesisOutput(
        decision="learned_belief",
        reason="These descriptions concern one occurrence.",
        assessment=LearningMeaningAssessment(
            claim_change="new",
            comparison_unit="One business occurrence",
            cases=(
                LearningAssessedCase(
                    scope="The one shared occurrence",
                    observations=tuple(
                        LearningObservation(
                            entry_version_id=entry.entry_version_id, quote=entry.statement
                        )
                        for history in trajectories
                        for entry in history.entries
                    ),
                    grounding=True,
                    falsification_test=True,
                    counterexample=False,
                ),
            ),
            case_separation=(
                "Multiple dimensions describe one occurrence, not separate observations."
            ),
            contribution="additional_understanding",
            contribution_explanation="A proposed relationship requiring further cases.",
            related_entry_version_ids=(),
            owner_object_id=ObjectId("shared-system"),
            owner_reason="The issued workflow is the subject.",
        ),
        proposal=LearningProposal(
            text="The reviewed workflow shows a shared pattern.", dimension="shared review pattern"
        ),
    )
    request = cast(
        ScientificLearningSeedRequest,
        SimpleNamespace(tenant_id=TenantId("episode-identity-tenant")),
    )
    loop = object.__new__(PostgresScientificLearningLoop)
    loop._clock = SimpleNamespace(now=lambda: datetime(2026, 9, 1, tzinfo=UTC))

    outcome = loop._apply_final_output(
        request,
        "single-episode-seed",
        model_request,
        output,
        provider_calls=2,
        search_count=1,
    )

    assert outcome.disposition == "admission_rejected"
    assert outcome.reason == "insufficient_assessed_grounding_cases"
    assert outcome.provider_calls == 2
    assert outcome.search_count == 1
    assert outcome.state_write is None
