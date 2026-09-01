from types import SimpleNamespace
from typing import Any, cast

from fyralis.foundation import ObjectId, RunId, TenantId
from fyralis.semantic_loop.learning import (
    LearningModelOutput,
    LearningModelRequest,
    _admit_learning_output,
)
from fyralis.semantic_loop.scientific_learning import (
    PostgresScientificLearningLoop,
    ScientificLearningSeedRequest,
)


class _TrajectoryCursor:
    def __init__(self, rows: tuple[dict[str, Any], ...]) -> None:
        self._rows = rows
        self._ordinal = -1

    def execute(self, _query: str, _parameters: object) -> None:
        self._ordinal += 1

    def fetchall(self) -> list[dict[str, Any]]:
        return [self._rows[self._ordinal]]


def test_state_dimensions_share_object_episode_identity_for_admission(monkeypatch: Any) -> None:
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
            snapshot=SimpleNamespace(
                frozen_at=object(),
                object_cutoff_version=12,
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

    assert len(trajectories) == 12
    assert len({item.episode_id for item in trajectories}) == 8
    assert trajectories[0].episode_id == trajectories[8].episode_id == "object:project-01"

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
