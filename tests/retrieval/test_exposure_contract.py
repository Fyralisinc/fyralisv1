from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fyralis.foundation import (
    EvidenceId,
    HandleKind,
    ObjectId,
    RunHandle,
    RunId,
)
from fyralis.retrieval import (
    CanonicalExposure,
    ExposedEvidence,
    ExposedObject,
    RetrievalSnapshot,
)


def _snapshot() -> RetrievalSnapshot:
    return RetrievalSnapshot(
        scope_id=RunId("exposure-contract"),
        frozen_at=datetime(2026, 8, 12, tzinfo=UTC),
        evidence_cutoff_sequence=1,
        semantic_cutoff_version=0,
        object_cutoff_version=1,
        binding_cutoff_sequence=1,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )


def test_canonical_exposure_closes_evidence_bindings_over_exposed_objects() -> None:
    object_id = ObjectId("person-1")
    evidence = ExposedEvidence(
        handle=RunHandle(kind=HandleKind.EVIDENCE, token="evidence-1"),
        evidence_id=EvidenceId("evidence-1"),
        bound_object_ids=(object_id,),
    )

    with pytest.raises(
        ValidationError,
        match="exposed Evidence bindings must reference exposed Objects",
    ):
        CanonicalExposure(
            snapshot=_snapshot(),
            evidence=(evidence,),
            objects=(),
            propositions=(),
        )

    exposure = CanonicalExposure(
        snapshot=_snapshot(),
        evidence=(evidence,),
        objects=(
            ExposedObject(
                handle=RunHandle(kind=HandleKind.OBJECT, token="object-1"),
                object_id=object_id,
            ),
        ),
        propositions=(),
    )
    assert exposure.evidence[0].bound_object_ids == (object_id,)
