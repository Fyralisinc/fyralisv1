import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fyralis.foundation import EvidenceId, HandleKind, ObjectId, RunHandle
from fyralis.objects import ResolutionKind
from fyralis.retrieval import ContextEvidence, ContextReference
from fyralis.retrieval.postgres import _reference_records
from fyralis.semantic_loop.types import merge_context_evidence

OWNER = RunHandle(kind=HandleKind.OBJECT, token="owner")


def ref(key, text="Alpen operating role"):
    return ContextReference(
        text=text,
        decision_key=key,
        resolution_kind=ResolutionKind.RESOLVED,
        object_handles=(OWNER,),
    )


def evidence(refs):
    return ContextEvidence(
        handle=RunHandle(kind=HandleKind.EVIDENCE, token="e"),
        content="Alpen",
        source_handle=RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="s"),
        source_locator="slack://alpen/item",
        recorded_at=datetime(2026, 10, 9, tzinfo=UTC),
        bound_object_handles=(OWNER,),
        references=refs,
    )


def test_mixed_reference_order_preserves_distinct_decisions():
    rows = [
        dict(
            binding_id=key,
            evidence_id="e",
            object_id="owner",
            mention_text=text,
            mention_start=start,
            mention_end=end,
            decision_key=decision,
            resolution_kind=ResolutionKind.RESOLVED,
        )
        for key, text, start, end, decision in [
            ("span", "Alpen", 0, 5, None),
            ("role2", "Funding role", None, None, "role2"),
            ("role1", "Operating role", None, None, "role1"),
        ]
    ]
    objects = {ObjectId("owner"): None}
    first = _reference_records(rows, objects, {})
    assert first == _reference_records(list(reversed(rows)), objects, {})
    assert [r.decision_key for r in first[EvidenceId("e")]] == ["role1", "role2", None]


def test_source_decision_cannot_expose_partial_collective_membership():
    rows = [
        dict(
            binding_id="x",
            evidence_id="e",
            object_id=owner,
            mention_text="Collective",
            mention_start=None,
            mention_end=None,
            decision_key="collective",
            resolution_kind=ResolutionKind.RESOLVED,
        )
        for owner in ("visible", "hidden")
    ]
    assert _reference_records(rows, {ObjectId("visible"): None}, {}) == {}


def test_source_decisions_merge_by_key_and_conflicts_reject():
    merged = merge_context_evidence(evidence((ref("a"),)), evidence((ref("b"),)))
    assert [r.decision_key for r in merged.references] == ["a", "b"]
    with pytest.raises(ValueError, match="conflicting reference"):
        merge_context_evidence(evidence((ref("a"),)), evidence((ref("a", "Different role"),)))


def test_source_decision_never_fabricates_span_or_weakens_membership():
    assert evidence((ref("a"), ref("b"))).references[0].start is None
    with pytest.raises(ValidationError, match="cannot claim a text span"):
        ContextReference(
            text="Alpen",
            start=0,
            end=5,
            decision_key="a",
            resolution_kind=ResolutionKind.RESOLVED,
            object_handles=(OWNER,),
        )
    with pytest.raises(ValidationError, match="absent from bound"):
        evidence((ref("a"),)).model_copy(update={"bound_object_handles": ()}).model_validate(
            {**evidence((ref("a"),)).model_dump(), "bound_object_handles": ()}
        )
    with pytest.raises(ValidationError, match="duplicate Evidence reference"):
        evidence((ref("a"), ref("a")))
    with pytest.raises(ValidationError, match="exact Evidence span"):
        evidence(
            (
                ContextReference(
                    text="Other",
                    start=0,
                    end=5,
                    resolution_kind=ResolutionKind.RESOLVED,
                    object_handles=(OWNER,),
                ),
            )
        )


def test_legacy_context_reference_roundtrip_keeps_original_wire_identity():
    """Adding source anchors must not change stored span-only request digests."""
    original = dict(
        text="Alpen",
        start=0,
        end=5,
        resolution_kind="resolved",
        object_handles=[OWNER.model_dump(mode="json")],
    )
    assert (
        ContextReference.model_validate_json(json.dumps(original)).model_dump(mode="json")
        == original
    )


def test_mixed_source_decisions_hydrate_through_bootstrap_search_and_complete_read(
    connection_factory, evidence_ledger, object_registry, retrieval, tenant
):
    from fyralis.foundation import RunId
    from fyralis.retrieval import (
        BootstrapMode,
        BootstrapRequest,
        SearchRequest,
        anchors_from_contexts,
    )
    from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object

    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "mixed-anchor-owner")
    item = commit_evidence(
        evidence_ledger,
        tenant,
        source="mixed-anchor",
        item="record",
        content="Atlas paused deployment pending review.",
        locator="jira://offline/MIX-1",
    )
    bind_objects(object_registry, item, (atlas,), viewer)
    # Imported historical decisions use the exact objects014 schema. The current
    # mention producer remains active and its durable receipt must still replay.
    with connection_factory() as connection:
        for key, subject in (
            ("operating-role", "Deployment owner"),
            ("review-role", "Review subject"),
        ):
            sequence = connection.execute(
                "UPDATE objects.binding_sequences "
                "SET last_binding_sequence=last_binding_sequence+1 "
                "WHERE tenant_id=%s RETURNING last_binding_sequence",
                (tenant,),
            ).fetchone()[0]
            binding = "fixture-" + key
            connection.execute(
                "INSERT INTO objects.evidence_binding_decisions "
                "(tenant_id,binding_id,evidence_id,decision_key,subject,resolution_kind,"
                "resolver_version,binding_sequence,object_registry_version,created_at) "
                "VALUES (%s,%s,%s,%s,%s,'resolved','historical-source-key',%s,%s,now())",
                (
                    tenant,
                    binding,
                    item.evidence_id,
                    key,
                    subject,
                    sequence,
                    object_registry.object_registry_version(tenant),
                ),
            )
            connection.execute(
                "INSERT INTO objects.evidence_binding_objects VALUES (%s,%s,%s,0)",
                (tenant, binding, atlas.object_id),
            )
            connection.execute(
                "INSERT INTO objects.current_evidence_bindings "
                "(tenant_id,evidence_id,decision_key,binding_id,updated_at) "
                "VALUES (%s,%s,%s,%s,now())",
                (tenant, item.evidence_id, key, binding),
            )
    bind_objects(object_registry, item, (atlas,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("mixed-anchor-run"),
            trigger_evidence_id=item.evidence_id,
        ),
    )
    search = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("Read the original deployment review record.",),
            source_reads=("jira://offline/MIX-1",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )
    page = retrieval.read_source_page(tenant, viewer, context.snapshot, "jira://offline/MIX-1")
    assert page.next_offset is None
    hydrated = (
        context.visible_evidence[0],
        search.results.visible_evidence[0],
        page.context.evidence[0],
    )
    for record in hydrated:
        assert record.content == item.candidate.content
        assert [r.decision_key for r in record.references] == [
            "operating-role",
            "review-role",
            None,
        ]
        assert all(r.start is None and r.end is None for r in record.references[:2])
        assert len(record.bound_object_handles) == 1
    assert hydrated[0] == hydrated[1] == hydrated[2]
    exposure = retrieval.expose(tenant, viewer, context)
    assert exposure.evidence[0].evidence_id == item.evidence_id
    assert exposure.evidence[0].bound_object_ids == (atlas.object_id,)
