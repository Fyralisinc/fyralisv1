"""Merge discovery preserves origin records, access, publication and exact replay."""

from types import SimpleNamespace

import pytest

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import MergeObjectsRequest, ObjectKind, ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import PostgresObjectLocalStateStore, PostgresRunJournal
from fyralis.semantic_loop.goal_store import PostgresGoalStore
from fyralis.semantic_loop.goals import GoalOperation, GoalStoreConflict
from fyralis.semantic_loop.investigations import (
    InvestigationOpenEffect,
    PostgresInvestigationStore,
    normalize_investigation_question,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateConflict,
    ObjectLocalStateFormationContext,
    ObjectLocalStateRevisionSupportMode,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run
from tests.support.semantic_loop_state_discovery import MeaningVectors


@pytest.fixture
def world(connection_factory, instant, tenant):
    viewer = principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    source = register_object(registry, tenant, "Harbor", "origin", kind=ObjectKind.PERSON)
    target = register_object(registry, tenant, "Harbor Native", "native", kind=ObjectKind.PERSON)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    states = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    goals = PostgresGoalStore(connection_factory, clock=FrozenClock(instant))

    def context(name, owner=source):
        evidence = commit_evidence(
            ledger,
            tenant,
            source="continuity",
            item=name,
            content=f"{owner.canonical_name} will finish the receiving review.",
        )
        bind_objects(registry, evidence, (owner,), viewer)
        bundle = _start_run(retrieval, journal, tenant, viewer, evidence, name)
        return evidence, bundle

    def publish(owner, name, *, previous=None, operation="add", grounding=None):
        evidence, bundle = context(name, grounding or owner)
        target_state = next(
            t
            for t in states.load(tenant, viewer, bundle.snapshot, (owner.object_id,)).targets
            if t.object_id == owner.object_id
        )
        prior = target_state.current
        entry_id = f"{owner.object_id}-{name}" if previous is None else previous.entry_id
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation=operation,
            dimension=previous.dimension
            if previous
            else "delivery responsibility"
            if prior is None
            else name,
            entry_id=entry_id,
            entry_version=1 if previous is None else previous.entry_version + 1,
            entry_version_id=name,
            statement=f"Receiving reviewer update: {name}.",
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            predecessor_version_id=None if previous is None else previous.entry_version_id,
            close_disposition=None,
            close_reason=None,
        )
        active = set(() if prior is None else prior.active_entry_version_ids)
        if previous:
            active.remove(previous.entry_version_id)
        active.add(mutation.entry_version_id)
        effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=owner.object_id,
            expected_object_version=target_state.object_version,
            expected_state_version=0 if prior is None else prior.state_version,
            expected_prior_effect_digest=None if prior is None else prior.effect_digest,
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            entry_mutations=(mutation,),
            active_entry_version_ids=tuple(sorted(active)),
            access_scope_digest=bundle.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest="1" * 64,
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
            ),
        )
        receipt = states.apply_effects(tenant, RunId(name), viewer, (effect,))
        return evidence, bundle, mutation, effect, receipt

    initial = publish(source, "origin-v1")
    native = publish(target, "native-v1")
    initial_goal = GoalOperation(
        goal_id="review-goal",
        operation="add",
        ordinal=1,
        expected_version=0,
        owner_object_id=source.object_id,
        desired_state="Finish receiving review",
        grounded_object_ids=(source.object_id,),
        operation_evidence_ids=(initial[0].evidence_id,),
        supporting_evidence_ids=(initial[0].evidence_id,),
        reason="Declared by Harbor",
        access_scope_digest=initial[1].snapshot.access_scope_digest,
    )
    goal_receipt = goals.apply(
        tenant, RunId("origin-v1"), viewer, (initial_goal,), expected_publication_sequence=0
    )

    def merge(origin=source, representative=target, name="merge"):
        request = MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=origin.object_id,
            target_object_id=representative.object_id,
            expected_object_registry_version=registry.object_registry_version(tenant),
        )
        receipt = registry.merge(request, name)
        assert registry.merge(request, name) == receipt
        return receipt

    return SimpleNamespace(**locals())


def test_merged_current_state_goal_inquiry_continues_and_replays(world):
    w = world
    inquiries = PostgresInvestigationStore(w.connection_factory)
    question = "Does the original receiving review require a second signer?"
    opening = InvestigationOpenEffect(
        effect_ordinal=1,
        question=question,
        normalized_question=normalize_investigation_question(question),
        materiality="Review cannot finish without confirming the signer",
        resolution_need="Confirm whether a second signer is required",
        focus_object_ids=(w.source.object_id,),
        seed_evidence_ids=(w.initial[0].evidence_id,),
        input_evidence_ids=(w.initial[0].evidence_id,),
        input_object_ids=(w.source.object_id,),
    )
    inquiry = inquiries.apply_effects(
        w.tenant,
        RunId("origin-v1"),
        (opening,),
        (),
        max_open=8,
        inactivity_window=100,
        principal=w.viewer,
        snapshot=w.initial[1].snapshot,
    )
    w.merge()
    evidence, bundle = w.context("after-merge", w.target)
    found = w.states.load(w.tenant, w.viewer, bundle.snapshot, (w.target.object_id,))
    assert {t.object_id for t in found.targets} == {w.source.object_id, w.target.object_id}
    assert {e.entry_version_id for t in found.targets for e in t.current.active_entries} == {
        "origin-v1",
        "native-v1",
    }
    goals = w.goals.load(
        w.tenant, w.viewer, bundle.snapshot, owner_object_ids=(w.target.object_id,)
    )
    assert goals.goals == w.goal_receipt.versions
    active = inquiries.read_for_question(
        w.tenant,
        w.viewer,
        "Unrelated wording",
        (w.target.object_id,),
        evidence_cutoff_sequence=bundle.snapshot.evidence_cutoff_sequence,
        max_results=4,
        include_ids=True,
        snapshot=bundle.snapshot,
    )
    assert [r.investigation_id for r in active.question_read_receipts] == list(
        inquiry.opened_investigation_ids
    )
    # Fresh Evidence binds the representative, but a revision keeps its original lineage/owner.
    revised = w.publish(
        w.source, "origin-v2", previous=w.initial[2], operation="revise", grounding=w.target
    )
    assert (
        w.states.apply_effects(w.tenant, RunId("origin-v2"), w.viewer, (revised[3],)) == revised[4]
    )
    change = w.initial_goal.model_copy(
        update={
            "operation": "revise",
            "expected_version": 1,
            "desired_state": "Review is progressing",
            "operation_evidence_ids": (evidence.evidence_id,),
            "supporting_evidence_ids": (w.initial[0].evidence_id, evidence.evidence_id),
            "inherit_prior_support": True,
        }
    )
    receipt = w.goals.apply(
        w.tenant, RunId("after-merge"), w.viewer, (change,), expected_publication_sequence=0
    )
    assert receipt.versions[0].owner_object_id == w.source.object_id
    assert receipt.versions[0].predecessor_version_id == w.goal_receipt.versions[0].version_id
    assert (
        w.goals.apply(
            w.tenant, RunId("after-merge"), w.viewer, (change,), expected_publication_sequence=999
        )
        == receipt
    )
    # Fresh store instances recover the same history, without copying entries or support.
    restarted = PostgresObjectLocalStateStore(w.connection_factory)
    assert (
        restarted.load_version(w.tenant, w.viewer, w.source.object_id, 1)
        .active_entries[0]
        .entry_version_id
        == "origin-v1"
    )
    _, latest = w.context("read-restart", w.target)
    source_head = next(
        t.current
        for t in restarted.load(w.tenant, w.viewer, latest.snapshot, (w.target.object_id,)).targets
        if t.object_id == w.source.object_id
    )
    assert [
        record.state_version
        for record in restarted.load_history(w.tenant, w.viewer, latest.snapshot, source_head)
    ] == [1]
    assert (
        w.goals.load_versions(
            w.tenant, w.viewer, latest.snapshot, (w.goal_receipt.versions[0].version_id,)
        )
        == w.goal_receipt.versions
    )
    search = restarted.search(
        w.tenant,
        w.viewer,
        latest.snapshot,
        "delivery responsibility",
        seed_object_ids=(w.target.object_id,),
    )
    assert {t.object_id for t in search.targets} == {w.source.object_id, w.target.object_id}
    assert {
        r.entry.entry_version_id
        for r in restarted.lookup_answers(
            w.tenant, w.viewer, latest.snapshot, "delivery responsibility"
        )
    } == {"origin-v2", "native-v1"}
    with w.connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
            ).fetchone()[0]
            == 3
        )


def test_merged_origin_add_feedback_corrected_on_representative(world):
    w = world
    w.merge()
    with pytest.raises(
        ObjectLocalStateConflict, match="add new entries on the current representative"
    ):
        w.publish(w.source, "wrong-new-origin", grounding=w.target)
    corrected = w.publish(w.target, "new-native-entry")
    assert (
        w.states.apply_effects(w.tenant, RunId("new-native-entry"), w.viewer, (corrected[3],))
        == corrected[4]
    )
    evidence, _bundle = w.context("wrong-goal", w.target)
    wrong = w.initial_goal.model_copy(
        update={
            "goal_id": "new-goal",
            "operation_evidence_ids": (evidence.evidence_id,),
            "supporting_evidence_ids": (evidence.evidence_id,),
        }
    )
    with pytest.raises(GoalStoreConflict, match="current representative"):
        w.goals.apply(
            w.tenant,
            RunId("wrong-goal"),
            w.viewer,
            (wrong,),
            expected_publication_sequence=w.goal_receipt.versions[0].publication_sequence,
        )
    fixed = wrong.model_copy(
        update={"owner_object_id": w.target.object_id, "grounded_object_ids": (w.target.object_id,)}
    )
    assert (
        w.goals.apply(
            w.tenant,
            RunId("wrong-goal"),
            w.viewer,
            (fixed,),
            expected_publication_sequence=w.goal_receipt.versions[0].publication_sequence,
        )
        .versions[0]
        .owner_object_id
        == w.target.object_id
    )


def test_later_correction_preserves_pre_correction_identity_at_evidence_cutoff(world):
    from psycopg.rows import dict_row

    from fyralis.objects import CorrectIdentityRequest
    from fyralis.objects.identity_family import (
        visible_identity_family_members,
        visible_identity_representatives,
    )

    w = world
    cutoff = w.native[0].evidence_sequence
    mapping, _ = w.context("later-explicit-mapping", w.target)
    with w.connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(w.tenant), str(w.source.object_id), [str(w.initial[0].evidence_id)]),
        )
    w.registry.merge(
        CorrectIdentityRequest(
            tenant_id=w.tenant,
            principal=w.viewer,
            source_object_id=w.source.object_id,
            target_object_id=w.target.object_id,
            expected_object_registry_version=w.registry.object_registry_version(w.tenant),
            evidence_id=mapping.evidence_id,
            quote=mapping.candidate.content,
            reason="Explicit authored later mapping for independent cutoff coverage",
        ),
        "later-correction",
    )
    version = w.registry.object_registry_version(w.tenant)
    with w.connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        assert visible_identity_representatives(
            cursor, w.tenant, w.viewer, (w.source.object_id,), version, cutoff
        ) == {w.source.object_id: w.source.object_id}
        assert visible_identity_family_members(
            cursor, w.tenant, w.viewer, (w.target.object_id,), version, cutoff
        ) == (w.target.object_id,)
        assert set(
            visible_identity_family_members(
                cursor,
                w.tenant,
                w.viewer,
                (w.target.object_id,),
                version,
                mapping.evidence_sequence,
            )
        ) == {w.source.object_id, w.target.object_id}


def test_identity_family_does_not_union_private_access_and_restores(world):
    w = world
    private = commit_evidence(
        w.ledger,
        w.tenant,
        source="private",
        item="identity",
        content="Private origin identity",
        compartments=frozenset({"secret"}),
    )
    w.merge()
    _, bundle = w.context("access-read", w.target)
    # Revoke an origin's identity support. Target visibility cannot override it.
    with w.connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(w.tenant), str(w.source.object_id), [str(private.evidence_id)]),
        )
    found = w.states.load(w.tenant, w.viewer, bundle.snapshot, (w.target.object_id,))
    assert [t.object_id for t in found.targets] == [w.target.object_id]
    assert not w.goals.load(
        w.tenant, w.viewer, bundle.snapshot, owner_object_ids=(w.target.object_id,)
    ).goals
    with w.connection_factory() as connection:
        connection.execute(
            "DELETE FROM objects.identity_definition_support WHERE tenant_id=%s", (str(w.tenant),)
        )
    restored = w.states.load(w.tenant, w.viewer, bundle.snapshot, (w.target.object_id,))
    assert len(restored.targets) == 2
    assert (
        w.goals.load(
            w.tenant, w.viewer, bundle.snapshot, owner_object_ids=(w.target.object_id,)
        ).goals
        == w.goal_receipt.versions
    )


def test_chained_merge_embedding_discovery_keeps_original_versions(world):
    w = world
    w.merge()
    final = register_object(w.registry, w.tenant, "Harbor final", "final", kind=ObjectKind.PERSON)
    w.merge(w.target, final, "merge-again")
    _, bundle = w.context("chained", final)
    store = PostgresObjectLocalStateStore(
        w.connection_factory, embedding_transport=MeaningVectors()
    )
    found = store.search(
        w.tenant,
        w.viewer,
        bundle.snapshot,
        "handoff bottleneck",
        seed_object_ids=(final.object_id,),
    )
    assert {hit.entry.entry_version_id for hit in found.discovered_entries} == {
        "origin-v1",
        "native-v1",
    }
    assert (
        store.search(
            w.tenant,
            w.viewer,
            bundle.snapshot,
            "handoff bottleneck",
            seed_object_ids=(final.object_id,),
        )
        == found
    )


def test_model_context_exposes_representative_without_rewriting_origin(world):
    from fyralis.foundation import HandleKind
    from fyralis.retrieval import (
        BootstrapMode,
        BootstrapRequest,
        CanonicalExposure,
        make_run_handle,
    )
    from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
    from fyralis.semantic_loop.runtime import _ExecutionState, _object_local_state_contexts
    from fyralis.semantic_loop.types import ObjectLocalStateContext

    w = world
    w.merge()
    context = w.retrieval.bootstrap(
        w.tenant,
        w.viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("model-read"),
            question="Who owns the receiving review?",
        ),
    )
    snapshot = w.states.load(w.tenant, w.viewer, context.snapshot, (w.target.object_id,))
    request = SemanticRunRequest(
        tenant_id=w.tenant,
        semantic_run_id=RunId("model-read"),
        principal=w.viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
    )
    state = _ExecutionState(
        exposure=CanonicalExposure(
            snapshot=context.snapshot, evidence=(), objects=(), propositions=()
        ),
        context=context,
        object_state_snapshot=snapshot,
    )
    origin = make_run_handle(w.tenant, context.snapshot, HandleKind.OBJECT, str(w.source.object_id))
    representative = make_run_handle(
        w.tenant, context.snapshot, HandleKind.OBJECT, str(w.target.object_id)
    )
    views = {view.object_handle: view for view in _object_local_state_contexts(request, state)}
    assert views[origin].representative_object_handle == representative
    assert views[representative].representative_object_handle is None
    # Goal-only origins still need identity continuity without invented State.
    state.object_state_snapshot = snapshot.model_copy(
        update={"targets": tuple(t.model_copy(update={"current": None}) for t in snapshot.targets)}
    )
    empty_views = _object_local_state_contexts(request, state)
    assert len(empty_views) == 1 and empty_views[0].representative_object_handle == representative
    assert empty_views[0].entries == ()
    # An existing origin head whose beliefs are closed or not visible still has
    # a current identity relation; it must not lose that relation through packing.
    state.object_state_snapshot = snapshot.model_copy(
        update={
            "targets": tuple(
                t.model_copy(
                    update={
                        "current": t.current.model_copy(
                            update={"active_entries": (), "summary": None}
                        )
                    }
                )
                for t in snapshot.targets
            )
        }
    )
    packed_views = _object_local_state_contexts(request, state)
    assert len(packed_views) == 1 and packed_views[0].representative_object_handle == representative
    assert packed_views[0].entries == ()
    legacy = views[origin].model_dump()
    legacy.pop("representative_object_handle")
    assert "representative_object_handle" not in ObjectLocalStateContext.model_validate(
        legacy
    ).model_dump(mode="json")


def test_native_state_admission_revises_original_with_fresh_representative_binding(world):
    from fyralis.semantic_loop import StateEntryRevision, TrustedAdmission, UpdateObjectStateCall
    from tests.support.semantic_loop_trusted_admission import (
        _context,
        _evidence_handle,
        _object_handle,
    )

    w = world
    w.merge()
    evidence, bundle = w.context("native-admission", w.target)
    snapshot = w.states.load(w.tenant, w.viewer, bundle.snapshot, (w.target.object_id,))
    context = _context(
        w.tenant,
        w.registry,
        "native-admission",
        evidence=(("fresh", evidence),),
        objects=(("origin", w.source.object_id), ("representative", w.target.object_id)),
        bound_objects_by_evidence_token={"fresh": (w.target.object_id,)},
        trigger_evidence_token="fresh",
    ).model_copy(update={"principal": w.viewer})
    effects = TrustedAdmission(w.ledger, w.registry).bind_object_states(
        (
            UpdateObjectStateCall(
                object=_object_handle("origin"),
                revise=(
                    StateEntryRevision(
                        entry=next(
                            t.current.active_entries[0].handle
                            for t in snapshot.targets
                            if t.object_id == w.source.object_id
                        ),
                        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                        statement=evidence.candidate.content,
                        basis_evidence_handles=(_evidence_handle("fresh"),),
                    ),
                ),
            ),
        ),
        context,
        snapshot,
        ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(evidence.evidence_id,),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )
    assert effects[0].object_id == w.source.object_id
    assert effects[0].entry_mutations[0].grounded_object_ids == (w.target.object_id,)
    receipt = w.states.apply_effects(w.tenant, RunId("native-admission"), w.viewer, effects)
    assert w.states.apply_effects(w.tenant, RunId("native-admission"), w.viewer, effects) == receipt


@pytest.mark.parametrize("use_alias", [False, True])
def test_current_identity_candidate_can_be_found_by_origin_label(world, use_alias):
    from fyralis.objects import AddAliasRequest
    from fyralis.objects.identity_context import IdentityContextReader

    w = world
    name = "Former Harbor" if use_alias else w.source.canonical_name
    if use_alias:
        w.registry.add_alias(
            AddAliasRequest(tenant_id=w.tenant, object_id=w.source.object_id, alias=name),
            "origin-alias",
        )
    w.merge()
    evidence, _ = w.context("name-query", w.target)
    context, _ = IdentityContextReader(w.connection_factory, w.ledger, w.registry).read(
        w.tenant,
        w.viewer,
        evidence.evidence_id,
        (),
        None,
        candidate_names=(name.casefold(),),
        exact_names_only=True,
    )
    assert [candidate.object_id for candidate in context.candidates] == [w.target.object_id]
