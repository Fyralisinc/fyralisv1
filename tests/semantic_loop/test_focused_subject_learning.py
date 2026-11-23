"""Focused discovery receives fresh, grounded subjects without creating another loop."""

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectKind, RegisterObjectRequest
from fyralis.semantic_loop import PostgresInvestigationStore, learning_compat
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningFrontierEntry,
    LearningOwnerCandidate,
    LearningSeedProposal,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    validate_learning_discovery,
)
from tests.support.observed_states import (
    _append_connected_observed_states,
    _seed_connected_observed_states,
)
from tests.support.semantic_loop_scientific_learning import ScientificModel


def packet():
    return LearningDiscoveryRequest(
        learning_run_id=RunId("focus-control"),
        frontier_entries=(
            LearningFrontierEntry(
                learning_sequence=1,
                entry_id="project-role",
                entry_version_id="project-role-v1",
                object_id="project",
                object_name="Project",
                dimension="Delivery owner",
                statement="Avery accepted delivery responsibility.",
                grounded_object_ids=("person",),
            ),
        ),
        new_entry_version_ids=("project-role-v1",),
        subject_candidates=(
            LearningOwnerCandidate(object_id="person", object_name="Avery", object_kind="person"),
        ),
    )


def test_old_frozen_request_defaults_to_no_new_subject_context():
    raw = packet().model_dump(mode="json")
    raw.pop("new_entry_version_ids")
    raw.pop("subject_candidates")
    restored = LearningDiscoveryRequest.model_validate(raw, strict=False)
    assert restored.new_entry_version_ids == restored.subject_candidates == ()
    assert restored.frontier_entries == packet().frontier_entries


@pytest.mark.parametrize(
    "change",
    [
        {"new_entry_version_ids": ["unissued"]},
        {"new_entry_version_ids": ["project-role-v1", "project-role-v1"]},
        {
            "subject_candidates": [
                {"object_id": "stranger", "object_name": "Stranger", "object_kind": "person"}
            ]
        },
        {"new_entry_version_ids": []},
    ],
)
def test_subject_context_cannot_invent_fresh_state_or_unlinked_identity(change):
    raw = packet().model_dump(mode="json")
    raw.update(change)
    with pytest.raises(ValueError):
        LearningDiscoveryRequest.model_validate(raw, strict=False)


def test_subject_metadata_does_not_expand_seed_citation_or_identity_authority():
    req = packet()
    seed = LearningSeedProposal(
        ordinal=1,
        hypothesis="Investigate Avery",
        why_useful="Changed responsibility",
        focus_object_ids=("person",),
        source_entry_version_ids=("project-role-v1",),
    )
    validate_learning_discovery(req, LearningDiscoveryOutput(seeds=(seed,)))
    with pytest.raises(ValueError):
        validate_learning_discovery(
            req,
            LearningDiscoveryOutput(
                seeds=(seed.model_copy(update={"source_entry_version_ids": ("unissued-history",)}),)
            ),
        )
    with pytest.raises(ValueError):
        validate_learning_discovery(
            req,
            LearningDiscoveryOutput(
                seeds=(seed.model_copy(update={"focus_object_ids": ("stranger",)}),)
            ),
        )


def test_fresh_subject_projection_excludes_carryover_and_replays_without_a_call(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    class NoQuestion(ScientificModel):
        def discover_learning(self, request):
            self.discovery_requests.append(request)
            return LearningDiscoveryOutput()

    viewer, workflow, projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )
    person = object_registry.register(
        RegisterObjectRequest(tenant_id=tenant, kind=ObjectKind.PERSON, canonical_name="Avery"),
        "focus-person",
    ).object
    customer = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant, kind=ObjectKind.ORGANIZATION, canonical_name="Customer Co"
        ),
        "focus-customer",
    ).object
    unlinked = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant, kind=ObjectKind.ORGANIZATION, canonical_name="Unlinked Org"
        ),
        "focus-unlinked",
    ).object
    # Controlled issued-link fixture; the selector must honor project-owned person/customer links.
    with connection_factory() as c:
        first_id = c.execute(
            "SELECT entry_version_id FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s ORDER BY learning_sequence LIMIT 1",
            (str(tenant),),
        ).fetchone()[0]
        c.execute(
            "UPDATE semantic_runs.object_local_state_entry_versions "
            "SET grounded_object_ids=grounded_object_ids || %s::text[] "
            "WHERE tenant_id=%s AND entry_version_id=%s",
            ([str(person.object_id), str(customer.object_id)], str(tenant), first_id),
        )
    model = NoQuestion()
    loop = PostgresScientificLearningLoop(
        connection_factory,
        model,
        store,
        PostgresLearningStateWriter(connection_factory, store),
        PostgresInvestigationStore(connection_factory),
        clock=FrozenClock(instant),
    )
    req = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        learning_run_id=RunId("focus-first"),
        learning_scope="company",
        principal=viewer,
    )
    learning_compat.run_frontier_once(loop, req)
    issued = model.discovery_requests[-1]
    ids = {o.object_id for o in issued.subject_candidates}
    assert {person.object_id, customer.object_id} <= ids
    assert workflow.object_id not in ids and unlinked.object_id not in ids
    assert len(ids) == 4
    assert ids <= {person.object_id, customer.object_id, *(p.object_id for p in projects)}
    assert set(issued.new_entry_version_ids) == {
        e.entry_version_id for e in issued.frontier_entries
    }
    assert learning_compat.run_frontier_once(loop, req).replayed
    assert len(model.discovery_requests) == 1
    assert (
        learning_compat.run_frontier_once(
            loop, req.model_copy(update={"learning_run_id": RunId("focus-no-new")})
        ).disposition
        == "no_work"
    )
    # The fifth linked subject survives checkpoint advancement and gets a fresh opportunity.
    assert len(model.discovery_requests) == 2
    assert {o.object_id for o in model.discovery_requests[-1].subject_candidates} == (
        {person.object_id, customer.object_id, *(p.object_id for p in projects)} - ids
    )
    _append_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        viewer,
        workflow,
        projects,
        store,
    )
    learning_compat.run_frontier_once(
        loop, req.model_copy(update={"learning_run_id": RunId("focus-next")})
    )
    fresh = model.discovery_requests[-1]
    assert first_id not in fresh.new_entry_version_ids
    assert person.object_id not in {o.object_id for o in fresh.subject_candidates}
    assert customer.object_id not in {o.object_id for o in fresh.subject_candidates}


def test_native_public_rename_reaches_learning_without_private_historical_label(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from fyralis.objects import SourceReferenceInput
    from fyralis.objects.native_identity import NativeIdentityClaim, admit_native_identity
    from fyralis.semantic_loop.object_states import PostgresObjectLocalStateStore
    from tests.retrieval.conftest import commit_evidence, principal
    from tests.support.semantic_loop_state_discovery import seed

    viewer = principal(tenant)
    private = viewer.model_copy(update={"compartments": frozenset({"private"})})
    person = None
    for i, (label, reader) in enumerate(
        (("Private officer", private), ("Public reviewer", viewer))
    ):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="directory",
            item=str(i),
            content=f"native-1 | reviewer | {label} | engineering",
            compartments=reader.compartments,
        )
        result = admit_native_identity(
            object_registry,
            evidence,
            reader,
            NativeIdentityClaim(
                kind=ObjectKind.PERSON,
                canonical_name=label,
                source_reference=SourceReferenceInput(
                    source_instance_id=evidence.candidate.source_instance_id,
                    namespace="directory-user",
                    value="native-1",
                ),
            ),
            f"native-directory-{i}",
            directory_row=("native-1", "reviewer", label),
        )
        person = result.object.object_id
    owner = object_registry.get(tenant, person, viewer)
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "The receiving reviewer checks incoming work.",
        viewer=viewer,
    )

    class NoQuestion(ScientificModel):
        def discover_learning(self, request):
            self.discovery_requests.append(request)
            return LearningDiscoveryOutput()

    model = NoQuestion()
    store = PostgresObjectLocalStateStore(connection_factory)
    loop = PostgresScientificLearningLoop(
        connection_factory,
        model,
        store,
        PostgresLearningStateWriter(connection_factory, store),
        PostgresInvestigationStore(connection_factory),
        clock=FrozenClock(instant),
    )
    request = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        learning_run_id=RunId("native-public-learning"),
        learning_scope="company",
        principal=viewer,
    )
    learning_compat.run_frontier_once(loop, request)
    packet = model.discovery_requests[0]
    assert packet.frontier_entries[0].object_name == "Public reviewer"
    assert packet.subject_candidates[0].object_name == "Public reviewer"
    assert "Private officer" not in packet.model_dump_json()
    assert learning_compat.run_frontier_once(loop, request).replayed
    assert len(model.discovery_requests) == 1
