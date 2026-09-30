from datetime import UTC, datetime

import pytest

from fyralis.foundation import EvidenceId, HandleKind, ObjectId, RunHandle, RunId
from fyralis.objects import ResolutionKind
from fyralis.retrieval import (
    CanonicalExposure,
    ContextEvidence,
    ContextReference,
    ExposedEvidence,
    ExposedObject,
    RetrievalSnapshot,
)
from fyralis.semantic_loop.prompts import _new_evidence_records
from fyralis.semantic_loop.runtime import _merge_exposure
from fyralis.semantic_loop.types import _merge_semantic_evidence, merge_context_evidence


def _snapshot() -> RetrievalSnapshot:
    return RetrievalSnapshot(
        scope_id=RunId("exposure-merge"),
        frozen_at=datetime(2026, 8, 16, tzinfo=UTC),
        evidence_cutoff_sequence=2,
        semantic_cutoff_version=0,
        object_cutoff_version=2,
        binding_cutoff_sequence=2,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )


def _object(token: str) -> ExposedObject:
    return ExposedObject(
        handle=RunHandle(kind=HandleKind.OBJECT, token=f"handle-{token}"),
        object_id=ObjectId(token),
    )


def test_search_exposure_monotonically_expands_same_evidence_visible_bindings() -> None:
    snapshot = _snapshot()
    first_object = _object("object-one")
    second_object = _object("object-two")
    evidence_handle = RunHandle(kind=HandleKind.EVIDENCE, token="evidence-handle")
    first = CanonicalExposure(
        snapshot=snapshot,
        evidence=(
            ExposedEvidence(
                handle=evidence_handle,
                evidence_id=EvidenceId("evidence-one"),
                bound_object_ids=(first_object.object_id,),
            ),
        ),
        objects=(first_object,),
        propositions=(),
    )
    searched = CanonicalExposure(
        snapshot=snapshot,
        evidence=(
            ExposedEvidence(
                handle=evidence_handle,
                evidence_id=EvidenceId("evidence-one"),
                bound_object_ids=(second_object.object_id,),
            ),
        ),
        objects=(second_object,),
        propositions=(),
    )

    merged = _merge_exposure(first, searched)

    assert merged.evidence[0].bound_object_ids == (
        first_object.object_id,
        second_object.object_id,
    )
    assert {item.object_id for item in merged.objects} == {
        first_object.object_id,
        second_object.object_id,
    }


def test_search_exposure_still_rejects_same_handle_for_different_evidence() -> None:
    snapshot = _snapshot()
    evidence_handle = RunHandle(kind=HandleKind.EVIDENCE, token="evidence-handle")
    first = CanonicalExposure(
        snapshot=snapshot,
        evidence=(ExposedEvidence(handle=evidence_handle, evidence_id=EvidenceId("evidence-one")),),
        objects=(),
        propositions=(),
    )
    conflicting = CanonicalExposure(
        snapshot=snapshot,
        evidence=(ExposedEvidence(handle=evidence_handle, evidence_id=EvidenceId("evidence-two")),),
        objects=(),
        propositions=(),
    )

    with pytest.raises(ValueError, match="conflicting canonical records"):
        _merge_exposure(first, conflicting)


def test_prompt_delta_reissues_same_evidence_when_visible_bindings_expand() -> None:
    evidence_handle = RunHandle(kind=HandleKind.EVIDENCE, token="evidence-handle")
    source_handle = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-handle")
    first_object = RunHandle(kind=HandleKind.OBJECT, token="object-one")
    second_object = RunHandle(kind=HandleKind.OBJECT, token="object-two")
    first = ContextEvidence(
        handle=evidence_handle,
        content="Atlas and Beacon share one dated status record.",
        source_handle=source_handle,
        source_locator="record-one",
        recorded_at=datetime(2026, 8, 16, tzinfo=UTC),
        bound_object_handles=(first_object,),
    )
    searched = first.model_copy(update={"bound_object_handles": (second_object,)})
    issued = {evidence_handle: first}

    delta = _new_evidence_records(issued, (searched,))

    assert delta[0].bound_object_handles == (first_object, second_object)
    assert issued[evidence_handle] == delta[0]


def test_prompt_delta_still_rejects_changed_canonical_evidence_content() -> None:
    evidence_handle = RunHandle(kind=HandleKind.EVIDENCE, token="evidence-handle")
    source_handle = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-handle")
    first = ContextEvidence(
        handle=evidence_handle,
        content="Original content.",
        source_handle=source_handle,
        source_locator="record-one",
        recorded_at=datetime(2026, 8, 16, tzinfo=UTC),
    )
    changed = first.model_copy(update={"content": "Changed content."})

    with pytest.raises(ValueError, match="conflicting Evidence context"):
        _new_evidence_records({evidence_handle: first}, (changed,))


def test_turn_contract_accepts_only_monotonic_evidence_binding_expansion() -> None:
    evidence_handle = RunHandle(kind=HandleKind.EVIDENCE, token="evidence-handle")
    source_handle = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-handle")
    first_object = RunHandle(kind=HandleKind.OBJECT, token="object-one")
    second_object = RunHandle(kind=HandleKind.OBJECT, token="object-two")
    first = ContextEvidence(
        handle=evidence_handle,
        content="Atlas and Beacon share one dated status record.",
        source_handle=source_handle,
        source_locator="record-one",
        recorded_at=datetime(2026, 8, 16, tzinfo=UTC),
        bound_object_handles=(first_object,),
    )
    expanded = first.model_copy(update={"bound_object_handles": (first_object, second_object)})
    issued = {evidence_handle: first}

    _merge_semantic_evidence(issued, (expanded,))

    assert issued[evidence_handle] == expanded
    with pytest.raises(ValueError, match="conflicting Evidence context"):
        _merge_semantic_evidence(
            issued,
            (expanded.model_copy(update={"content": "Changed content."}),),
        )


@pytest.mark.parametrize(
    ("update", "expected"),
    (
        ({"content": "Changed content."}, "conflicting Evidence context"),
        (
            {
                "source_handle": RunHandle(
                    kind=HandleKind.SOURCE_INSTANCE,
                    token="different-source",
                )
            },
            "conflicting Evidence context",
        ),
        ({"revision_key": "r2"}, "conflicting Evidence context"),
        (
            {"recorded_at": datetime(2026, 8, 17, tzinfo=UTC)},
            "conflicting Evidence context",
        ),
    ),
)
def test_context_evidence_merge_rejects_changed_canonical_fields(
    update: dict[str, object],
    expected: str,
) -> None:
    evidence = ContextEvidence(
        handle=RunHandle(kind=HandleKind.EVIDENCE, token="evidence-handle"),
        content="Original content.",
        source_handle=RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-handle"),
        source_locator="record-one",
        recorded_at=datetime(2026, 8, 16, tzinfo=UTC),
        revision_key="r1",
    )

    with pytest.raises(ValueError, match=expected):
        merge_context_evidence(evidence, evidence.model_copy(update=update))


def test_context_evidence_merge_rejects_different_handles() -> None:
    evidence = ContextEvidence(
        handle=RunHandle(kind=HandleKind.EVIDENCE, token="evidence-handle"),
        content="Original content.",
        source_handle=RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-handle"),
        source_locator="record-one",
        recorded_at=datetime(2026, 8, 16, tzinfo=UTC),
    )
    other = evidence.model_copy(
        update={"handle": RunHandle(kind=HandleKind.EVIDENCE, token="other-evidence")}
    )

    with pytest.raises(ValueError, match="different Evidence handles"):
        merge_context_evidence(evidence, other)


def test_source_key_reference_merges_without_reordering_legacy_spans() -> None:
    evidence = ContextEvidence(
        handle=RunHandle(kind=HandleKind.EVIDENCE, token="evidence-handle"),
        content="a" * 20,
        source_handle=RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-handle"),
        source_locator="record-one",
        recorded_at=datetime(2026, 8, 16, tzinfo=UTC),
        references=(
            ContextReference(
                text="a", start=10, end=11, resolution_kind=ResolutionKind.UNRESOLVED
            ),
        ),
    )
    incoming = evidence.model_copy(
        update={
            "references": (
                ContextReference(
                    text="Bridge",
                    decision_key="I1",
                    resolution_kind=ResolutionKind.UNRESOLVED,
                ),
                ContextReference(
                    text="a", start=2, end=3, resolution_kind=ResolutionKind.UNRESOLVED
                ),
            )
        }
    )
    merged = merge_context_evidence(evidence, incoming)
    assert [(r.decision_key, r.start) for r in merged.references] == [
        ("I1", None),
        (None, 2),
        (None, 10),
    ]
