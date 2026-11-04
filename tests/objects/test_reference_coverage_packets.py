"""Public reader characterization, not assimilation or semantic model accuracy tests."""

import json
from pathlib import Path

import pytest

from fyralis.foundation import RunId
from fyralis.objects import ContextualBindEvidenceRequest, Mention, ObjectKind
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from tests.evidence.conftest import candidate
from tests.support.objects_identity_sequences import setup_source
from tests.support.objects_postgres_registry import _principal, _register


def hydrate(connect, tenant, viewer, evidence_id):
    reader = PostgresRetrieval(connect)
    snapshot = reader.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("coverage-packet"),
            question="Inspect source references",
        ),
    ).snapshot
    return reader.hydrate_evidence(tenant, viewer, snapshot, (evidence_id,))


def bind(
    registry,
    tenant,
    viewer,
    evidence,
    text,
    targets,
    command,
    *,
    collective=False,
    attributed=False,
):
    start = evidence.candidate.content.index(text)
    request = ContextualBindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        mention=Mention(text=text, start=start, end=start + len(text)),
        resolver_version="reader-coverage-control",
        principal=viewer,
        selected_object_ids=tuple(o.object_id for o in targets),
        collective=collective,
        author_fallback=attributed,
        support_evidence_ids=(evidence.evidence_id,),
        expected_registry_version=registry.object_registry_version(tenant),
    )
    old = registry.current_binding(request)
    if old:
        request = request.model_copy(update={"expected_current_binding_id": old.binding_id})
    return registry.bind(request, command).binding


def record(record_property, name, **values):
    record_property(name, json.dumps(values, sort_keys=True))


@pytest.mark.parametrize("record_id", ["r14", "r17"])
def test_redundant_binding_preserves_core_and_delivers_reference(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    record_id,
    record_property,
):
    setup_source(evidence_ledger, tenant)
    sources = [
        json.loads(line)
        for line in Path("benchmarks/identity_sequences_v3/sources.jsonl").read_text().splitlines()
    ]
    text = next(r["content"] for r in sources if r["record_id"] == record_id)
    viewer = _principal(tenant)
    ev = evidence_ledger.append(
        candidate(tenant, "source", record_id, "1", order=1, content=text), record_id
    ).evidence
    name = "Meridian notebook" if record_id == "r14" else "Relay API"
    obj = _register(
        object_registry,
        tenant,
        name,
        "subject",
        kind=ObjectKind.DOCUMENT if record_id == "r14" else ObjectKind.SYSTEM,
    ).object
    if record_id == "r14":
        bind(
            object_registry,
            tenant,
            viewer,
            ev,
            "the notebook in the parent message",
            (obj,),
            "core1",
        )
        bind(object_registry, tenant, viewer, ev, "the Meridian notebook", (obj,), "core2")
        optional = "our maintained release-verification document"
    else:
        project = _register(object_registry, tenant, "Project Aster", "project").object
        bind(object_registry, tenant, viewer, ev, "Relay API", (obj,), "core1")
        bind(object_registry, tenant, viewer, ev, "It", (obj,), "core2")
        bind(object_registry, tenant, viewer, ev, "Project Aster", (project,), "owner")
        optional = "its"
    minimal = hydrate(connection_factory, tenant, viewer, ev.evidence_id)
    bind(object_registry, tenant, viewer, ev, optional, (obj,), "extra")
    expanded = hydrate(connection_factory, tenant, viewer, ev.evidence_id)
    assert minimal.model_dump() != expanded.model_dump()

    # Added reference metadata is now delivered; the source and resolved identity union agree.
    def strip(packet):
        return packet.model_copy(
            update={
                "evidence": tuple(e.model_copy(update={"references": ()}) for e in packet.evidence)
            }
        )

    assert strip(minimal).model_dump() == strip(expanded).model_dump()
    assert any(r.text == optional for r in expanded.evidence[0].references)

    assert minimal.evidence[0].content == text
    record(
        record_property,
        "comparison",
        minimal=minimal.model_dump(mode="json"),
        expanded=expanded.model_dump(mode="json"),
        core_projection_identical=True,
    )
    # Optional does not mean unchecked: a wrong extra identity changes the packet.
    wrong = _register(object_registry, tenant, "Unrelated artifact", "wrong").object
    bind(object_registry, tenant, viewer, ev, optional, (wrong,), "wrong-extra")
    contaminated = hydrate(connection_factory, tenant, viewer, ev.evidence_id)
    assert contaminated.model_dump() != expanded.model_dump()
    assert "Unrelated artifact" in {o.canonical_name for o in contaminated.objects}


@pytest.mark.parametrize("kind", ["attributed", "ambiguous", "collective"])
def test_binding_semantics_survive_public_packet_projection(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    kind,
    record_property,
):
    setup_source(evidence_ledger, tenant)
    viewer = _principal(tenant)
    alice = _register(object_registry, tenant, "Alice", "alice", kind=ObjectKind.PERSON).object
    bob = _register(object_registry, tenant, "Bob", "bob", kind=ObjectKind.PERSON).object
    reference = "We" if kind == "attributed" else "They"
    ev = evidence_ledger.append(
        candidate(
            tenant,
            "source",
            "reference",
            "1",
            order=1,
            content=reference + " deployed. Alias confirmed.",
        ),
        "reference",
    ).evidence
    targets = (alice,) if kind == "attributed" else (alice, bob)
    original = bind(
        object_registry,
        tenant,
        viewer,
        ev,
        reference,
        targets,
        "typed",
        collective=kind == "collective",
        attributed=kind == "attributed",
    )
    # Direct trusted binding writes isolate projection; these are not live semantic decisions.
    packet = hydrate(connection_factory, tenant, viewer, ev.evidence_id)
    assert original.resolution_kind.value == ("resolved" if kind == "collective" else kind)
    if kind == "collective":
        changed = bind(object_registry, tenant, viewer, ev, reference, (alice,), "individual")
        bind(object_registry, tenant, viewer, ev, "Alias", (bob,), "separate-individual")
    else:
        changed = bind(object_registry, tenant, viewer, ev, reference, (), "unspecified")
        assert changed.resolution_kind.value == "unresolved"
    other = hydrate(connection_factory, tenant, viewer, ev.evidence_id)
    assert packet.model_dump() != other.model_dump()
    assert packet.evidence[0].references[0].resolution_kind == original.resolution_kind
    assert packet.evidence[0].references[0].text == reference
    assert len(packet.evidence[0].references[0].object_handles) == len(targets)
    assert other.evidence[0].references[0].resolution_kind == changed.resolution_kind

    if kind != "collective":
        assert packet.evidence[0].bound_object_handles == ()
    record(
        record_property,
        "semantic_projection",
        original_binding=original.model_dump(mode="json"),
        changed_binding=changed.model_dump(mode="json"),
        packet=packet.model_dump(mode="json"),
        distinct_projection=True,
    )


def test_antecedent_in_another_record_is_not_automatically_hydrated(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    record_property,
):
    setup_source(evidence_ledger, tenant)
    viewer = _principal(tenant)
    obj = _register(object_registry, tenant, "Relay API", "relay", kind=ObjectKind.SYSTEM).object
    parent = evidence_ledger.append(
        candidate(
            tenant, "source", "parent", "1", order=1, content="Relay API is the long-lived service."
        ),
        "parent",
    ).evidence
    bind(object_registry, tenant, viewer, parent, "Relay API", (obj,), "parent-binding")
    child = evidence_ledger.append(
        candidate(
            tenant, "source", "child", "1", order=1, content="It has its own release schedule."
        ).model_copy(update={"attributes": (("parent_item_id", "parent"),)}),
        "child",
    ).evidence
    unbound = hydrate(connection_factory, tenant, viewer, child.evidence_id)
    assert len(unbound.evidence) == 1 and unbound.objects == ()
    assert "Relay API" not in unbound.evidence[0].content
    bind(object_registry, tenant, viewer, child, "It", (obj,), "child-binding")
    bound = hydrate(connection_factory, tenant, viewer, child.evidence_id)
    assert {o.canonical_name for o in bound.objects} == {"Relay API"}
    assert bound.evidence[0].bound_object_handles
    record(
        record_property,
        "antecedent_control",
        unbound=unbound.model_dump(mode="json"),
        bound=bound.model_dump(mode="json"),
    )


def test_reference_snapshot_merge_and_correction(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.objects import MergeObjectsRequest

    setup_source(evidence_ledger, tenant)
    viewer = _principal(tenant)
    alice = _register(object_registry, tenant, "Alice", "alice", kind=ObjectKind.PERSON).object
    alias = _register(object_registry, tenant, "A. Lee", "alias", kind=ObjectKind.PERSON).object
    ev = evidence_ledger.append(
        candidate(tenant, "source", "merge", "1", order=1, content="They deployed."), "merge"
    ).evidence
    bind(object_registry, tenant, viewer, ev, "They", (alice, alias), "ambiguous")
    reader = PostgresRetrieval(connection_factory)
    snapshot = reader.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("reference-snapshot"),
            question="Who deployed?",
        ),
    ).snapshot
    before = reader.hydrate_evidence(tenant, viewer, snapshot, (ev.evidence_id,))
    object_registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=alias.object_id,
            target_object_id=alice.object_id,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
        ),
        "merge-alias",
    )
    after = hydrate(connection_factory, tenant, viewer, ev.evidence_id)
    assert len(before.evidence[0].references[0].object_handles) == 2
    assert len(after.evidence[0].references[0].object_handles) == 1
    assert after.evidence[0].references[0].resolution_kind.value == "ambiguous"
    assert after.evidence[0].bound_object_handles == ()
    bind(object_registry, tenant, viewer, ev, "They", (), "correct-unresolved")
    latest = hydrate(connection_factory, tenant, viewer, ev.evidence_id)
    assert latest.evidence[0].references[0].resolution_kind.value == "unresolved"
    assert reader.hydrate_evidence(tenant, viewer, snapshot, (ev.evidence_id,)) == before


def test_reference_projection_omits_whole_withheld_member_set():
    from fyralis.foundation import EvidenceId, ObjectId
    from fyralis.retrieval.postgres import _ObjectRecord, _reference_records

    alice = ObjectId("alice")
    objects = {alice: _ObjectRecord(alice, "person", "Alice", ())}
    row = {
        "binding_id": "binding",
        "evidence_id": "evidence",
        "mention_text": "They",
        "mention_start": 0,
        "mention_end": 4,
        "resolution_kind": "ambiguous",
    }
    rows = [dict(row, object_id="alice"), dict(row, object_id="hidden")]
    assert _reference_records(rows, objects, {}) == {}
    # No candidate counts/names leak; zero-member unresolved is a distinct permitted record.
    unresolved = dict(row, resolution_kind="unresolved", object_id=None)
    assert _reference_records([unresolved], objects, {})[EvidenceId("evidence")][0].object_ids == ()


def test_answer_search_delivers_context_candidates_without_binding_authority(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.retrieval import SearchAnchorSet, SearchRequest

    setup_source(evidence_ledger, tenant)
    viewer = _principal(tenant)
    alice = _register(object_registry, tenant, "Alice", "alice", kind=ObjectKind.PERSON).object
    bob = _register(object_registry, tenant, "Bob", "bob", kind=ObjectKind.PERSON).object
    ev = evidence_ledger.append(
        candidate(tenant, "source", "deploy", "1", order=1, content="They deployed Zephyr."),
        "deploy",
    ).evidence
    bind(object_registry, tenant, viewer, ev, "They", (alice, bob), "ambiguous")
    reader = PostgresRetrieval(connection_factory)
    context = reader.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("search-references"),
            question="Zephyr deployed",
        ),
    )
    result = reader.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("Zephyr deployed",),
            snapshot=context.snapshot,
            anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
        ),
    )
    evidence = result.results.visible_evidence[0]
    assert evidence.references[0].resolution_kind.value == "ambiguous"
    assert evidence.bound_object_handles == ()
    assert {o.canonical_name for o in result.results.resolved_objects} == {"Alice", "Bob"}
