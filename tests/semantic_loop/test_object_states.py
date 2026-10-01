import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from psycopg import Connection, Cursor
from psycopg.rows import dict_row

from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import FrozenClock, RunId, SourceInstanceId, TenantId
from fyralis.objects import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    Object,
    ObjectKind,
    ObjectRegistry,
    SourceReferenceInput,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningCounterexampleReview,
    LearningStateTransition,
    PostgresLearningStateWriter,
    ShadowLearningContext,
    ShadowLearningProposal,
    ShadowLearningReceipt,
    assess_shadow_learning_candidate,
    counterexample_review_digest,
    learning_trajectory_from_state_records,
    make_shadow_learning_state_mutation,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateConflict,
    ObjectLocalStateEffect,
    ObjectLocalStateFormationContext,
    ObjectLocalStateHistoricalInput,
    ObjectLocalStateRecord,
    ObjectLocalStateRevisionSupportMode,
    ObjectLocalStateTarget,
    _validate_synthesized_entry_basis,
    make_object_local_state_effect,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
    make_object_local_state_support_mutation,
    object_local_state_entry_mutation_digest,
    object_local_state_formation_context_digest,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
)
from tests.support.semantic_loop_object_states import _start_run


def test_object_state_entry_capacity_constraints_are_migrated(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    with connection_factory() as connection:
        rows = connection.execute(
            """
            SELECT constraint_name, check_clause
            FROM information_schema.check_constraints
            WHERE constraint_schema = 'semantic_runs'
              AND constraint_name IN (
                  'object_local_state_entry_versions_statement_check',
                  'object_local_state_entry_versions_basis_evidence_ids_check'
              )
            ORDER BY constraint_name
            """
        ).fetchall()

    assert len(rows) == 2
    definitions = {str(name): str(clause) for name, clause in rows}
    assert (
        "64 * GREATEST(1, cardinality(basis_state_entry_version_ids))"
        in definitions["object_local_state_entry_versions_basis_evidence_ids_check"]
    )
    assert (
        "length(btrim(statement)) > 0"
        in definitions["object_local_state_entry_versions_statement_check"]
    )
    assert "<=" not in definitions["object_local_state_entry_versions_statement_check"]


def _effect(
    *,
    target: ObjectLocalStateTarget,
    evidence: Evidence,
    access_scope_digest: str,
    summary: str,
) -> ObjectLocalStateEffect:
    current = target.current
    return make_object_local_state_effect(
        effect_ordinal=1,
        object_id=target.object_id,
        expected_object_version=target.object_version,
        expected_state_version=0 if current is None else current.state_version,
        expected_prior_effect_digest=None if current is None else current.effect_digest,
        summary=summary,
        supporting_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=(target.object_id,),
        access_scope_digest=access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(evidence.evidence_id,),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )


def test_legacy_entry_digest_omits_new_default_dimension_fields() -> None:
    legacy = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        entry_id="legacy-entry",
        entry_version=1,
        entry_version_id="legacy-entry-v1",
        statement="Legacy current orientation.",
        basis_evidence_ids=("ev_legacy",),
        grounded_object_ids=(),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    payload = legacy.model_dump(mode="json", exclude={"mutation_digest"})
    for field in (
        "dimension",
        "lifecycle",
        "support_mode",
        "formation_mode",
        "basis_state_entry_version_ids",
        "learning_receipt_digest",
    ):
        payload.pop(field)
    expected = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

    assert legacy.dimension is None
    assert object_local_state_entry_mutation_digest(legacy) == expected


@pytest.mark.parametrize("entry_counts", [(17,), (3,) * 8 + (1,)])
def test_referenced_state_discovery_has_no_hydration_or_mutation_bound(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    entry_counts: tuple[int, ...],
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    owners = tuple(
        register_object(object_registry, tenant, f"Council {i}", f"referenced-active-owner-{i}")
        for i in range(len(entry_counts))
    )
    referenced = register_object(
        object_registry,
        tenant,
        "Harbor",
        "referenced-active-reference",
    )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="referenced-active-source",
        item="conditions",
        content=" ".join(
            f"{owner.canonical_name} records current conditions concerning Harbor."
            for owner in owners
        ),
    )
    bind_objects(object_registry, evidence, (*owners, referenced), viewer)
    context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        evidence,
        "referenced-active-bound",
    )
    effects = []
    expected_entries = {}
    for index, (owner, count) in enumerate(zip(owners, entry_counts, strict=True), start=1):
        target = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
        mutations = tuple(
            make_object_local_state_entry_mutation(
                operation_ordinal=ordinal,
                operation="add",
                dimension=f"Harbor condition {ordinal:02d}",
                entry_id=f"referenced-active-{index}-{ordinal:02d}",
                entry_version=1,
                entry_version_id=f"referenced-active-{index}-{ordinal:02d}-v1",
                statement=(
                    f"{owner.canonical_name} condition {ordinal:02d} currently concerns Harbor."
                ),
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(owner.object_id, referenced.object_id),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            for ordinal in range(1, count + 1)
        )
        expected_entries[owner.object_id] = {mutation.entry_version_id for mutation in mutations}
        effects.append(
            make_object_local_state_entry_effect(
                effect_ordinal=index,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(owner.object_id, referenced.object_id),
                entry_mutations=mutations,
                active_entry_version_ids=tuple(mutation.entry_version_id for mutation in mutations),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="8" * 64,
                    model_evidence_ids=(evidence.evidence_id,),
                    trigger_evidence_ids=(evidence.evidence_id,),
                ),
            )
        )
    store.apply_effects(
        tenant,
        RunId("referenced-active-bound"),
        viewer,
        tuple(effects),
    )

    queries = []

    class CountingCursor(Cursor):
        def execute(self, query, *args, **kwargs):
            queries.append(str(query))
            return super().execute(query, *args, **kwargs)

    def counted_connection():
        connection = connection_factory()
        connection.cursor_factory = CountingCursor
        return connection

    store = PostgresObjectLocalStateStore(counted_connection, clock=FrozenClock(instant))
    discovered = store.discover_referenced_active(
        tenant,
        viewer,
        context.snapshot,
        (referenced.object_id,),
        exclude_object_ids=(referenced.object_id,),
    )
    assert set(discovered) == {owner.object_id for owner in owners}
    # Nine owners must not multiply authorization SQL, and discovery must never
    # load State text, aliases, corroboration or rendered records.
    assert len(queries) < 10
    assert not any("object_aliases" in query or "support_edges" in query for query in queries)
    assert not any("SELECT *" in query for query in queries)
    assert any("statement IS NOT NULL AS has_statement" in query for query in queries)
    queries.clear()
    loaded = store.load(tenant, viewer, context.snapshot, discovered)
    assert len(queries) < 20
    assert {
        target.object_id: {entry.entry_version_id for entry in target.current.active_entries}
        for target in loaded.targets
        if target.current is not None
    } == expected_entries

    # Repeated versions across historical groups hydrate once; group order and
    # membership remain exact, and corrupt membership still rejects.
    from fyralis.semantic_loop.object_states import _visible_entry_record_groups

    group = tuple(reversed(sorted(expected_entries[owners[0].object_id])))
    with counted_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        queries.clear()
        groups = _visible_entry_record_groups(
            cursor, tenant, viewer, context.snapshot, (group, (), group)
        )
        assert (
            groups[0]
            == groups[2]
            == loaded.targets[
                next(
                    i
                    for i, target in enumerate(loaded.targets)
                    if target.object_id == owners[0].object_id
                )
            ].current.active_entries
        )
        assert groups[1] == ()
        assert len(queries) < 10
        with pytest.raises(ObjectLocalStateConflict, match="membership is incomplete"):
            _visible_entry_record_groups(
                cursor, tenant, viewer, context.snapshot, ((group[0], group[0]),)
            )
        with pytest.raises(ObjectLocalStateConflict, match="membership is incomplete"):
            _visible_entry_record_groups(cursor, tenant, viewer, context.snapshot, (("absent",),))

    with pytest.raises(ObjectLocalStateConflict, match="access scope changed"):
        store.discover_referenced_active(
            tenant,
            principal(tenant, "leadership"),
            context.snapshot,
            (referenced.object_id,),
        )
    earlier = context.snapshot.model_copy(update={"frozen_at": instant - timedelta(seconds=1)})
    assert store.discover_referenced_active(tenant, viewer, earlier, (referenced.object_id,)) == ()

    excluded = store.discover_referenced_active(
        tenant,
        viewer,
        context.snapshot,
        (referenced.object_id,),
        exclude_object_ids=(referenced.object_id, owners[0].object_id),
    )
    assert set(excluded) == {owner.object_id for owner in owners[1:]}


@pytest.mark.parametrize("with_unrelated_seed", [False, True])
def test_question_state_search_returns_only_matching_active_dimension_with_full_support(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    with_unrelated_seed: bool,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    product = register_object(object_registry, tenant, "Product 01D98D", "question-state-product")
    object_registry.add_alias(
        AddAliasRequest(
            tenant_id=tenant,
            object_id=product.object_id,
            alias="codename-8a6f7b",
        ),
        "question-state-product-alias",
    )
    evidence = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            source=f"question-state-incident-{ordinal}",
            item="initial-attribution",
            content=(
                "Product 01D98D was initially attributed to network saturation "
                f"by independent observation {ordinal}."
            ),
        )
        for ordinal in range(1, 17)
    )
    for item in evidence:
        bind_objects(object_registry, item, (product,), viewer)
    context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        evidence[-1],
        "question-state-seed",
    )
    target = store.load(tenant, viewer, context.snapshot, (product.object_id,)).targets[0]
    exposed = next(
        item for item in context.resolved_objects if item.canonical_name == product.canonical_name
    )
    assert target.aliases == exposed.aliases == ("codename-8a6f7b",)
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="availability incident cause attribution",
        entry_id="product-incident-cause",
        entry_version=1,
        entry_version_id="product-incident-cause-v1",
        statement=(
            "Product 01D98D's availability incident is provisionally attributed to network "
            "saturation."
        ),
        basis_evidence_ids=tuple(item.evidence_id for item in evidence),
        grounded_object_ids=(product.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    store.apply_effects(
        tenant,
        RunId("question-state-seed"),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=product.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=tuple(item.evidence_id for item in evidence),
                grounded_object_ids=(product.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=(mutation.entry_version_id,),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="9" * 64,
                    model_evidence_ids=tuple(item.evidence_id for item in evidence),
                    trigger_evidence_ids=tuple(item.evidence_id for item in evidence),
                ),
            ),
        ),
    )
    unrelated = register_object(object_registry, tenant, "Service Other", "question-unrelated-seed")
    answer_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-state-read"),
            question="What is the current incident root cause?",
        ),
    )

    selected = store.search(
        tenant,
        viewer,
        answer_context.snapshot,
        "What is the current incident root cause?",
        seed_object_ids=(unrelated.object_id,) if with_unrelated_seed else (),
    )

    assert len(selected.targets) == 1
    assert selected.targets[0].object_id == product.object_id
    assert selected.targets[0].current is not None
    assert len(selected.targets[0].current.active_entries) == 1
    assert len(selected.targets[0].current.active_entries[0].full_support_evidence_ids) == 16
    entry = selected.targets[0].current.active_entries[0]
    assert entry.dimension == "availability incident cause attribution"
    assert set(entry.full_support_evidence_ids) == {item.evidence_id for item in evidence}

    alias_selected = store.search(
        tenant,
        viewer,
        answer_context.snapshot,
        "What is known about codename-8a6f7b?",
        max_objects=1,
    )
    assert tuple(item.object_id for item in alias_selected.targets) == (product.object_id,)

    expanded_viewer = principal(tenant, "leadership")
    expanded_context = retrieval.bootstrap(
        tenant,
        expanded_viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-state-expanded-read"),
            question="What is the current incident root cause?",
        ),
    )
    expanded = store.search(
        tenant,
        expanded_viewer,
        expanded_context.snapshot,
        "What is the current incident root cause?",
    )
    assert expanded.targets[0].current is not None
    assert set(expanded.targets[0].current.active_entries[0].full_support_evidence_ids) == {
        item.evidence_id for item in evidence
    }

    from fyralis.semantic_loop.object_states import MAX_QUESTION_STATE_OBJECTS

    with pytest.raises(ValueError, match="Object limit"):
        store.search(
            tenant,
            viewer,
            answer_context.snapshot,
            "incident root cause",
            max_objects=MAX_QUESTION_STATE_OBJECTS + 1,
        )

    closure = commit_evidence(
        evidence_ledger,
        tenant,
        source="question-state-incident",
        item="closure",
        content="Product 01D98D's availability incident was closed without a current cause.",
    )
    bind_objects(object_registry, closure, (product,), viewer)
    closure_context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        closure,
        "question-state-closure",
    )
    closure_target = store.load(
        tenant,
        viewer,
        closure_context.snapshot,
        (product.object_id,),
    ).targets[0]
    assert closure_target.current is not None
    closure_mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="close",
        dimension="availability incident cause attribution",
        entry_id=mutation.entry_id,
        entry_version=2,
        entry_version_id="product-incident-cause-v2",
        statement=None,
        basis_evidence_ids=(closure.evidence_id,),
        grounded_object_ids=(product.object_id,),
        predecessor_version_id=mutation.entry_version_id,
        close_disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
        close_reason="The incident no longer has a current causal attribution.",
    )
    store.apply_effects(
        tenant,
        RunId("question-state-closure"),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=product.object_id,
                expected_object_version=closure_target.object_version,
                expected_state_version=closure_target.current.state_version,
                expected_prior_effect_digest=closure_target.current.effect_digest,
                supporting_evidence_ids=(closure.evidence_id,),
                grounded_object_ids=(product.object_id,),
                entry_mutations=(closure_mutation,),
                active_entry_version_ids=(),
                access_scope_digest=closure_context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="8" * 64,
                    model_evidence_ids=(closure.evidence_id,),
                    trigger_evidence_ids=(closure.evidence_id,),
                ),
            ),
        ),
    )
    after_closure = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-state-after-closure"),
            question="What is the current incident root cause?",
        ),
    )
    assert (
        store.search(
            tenant,
            viewer,
            after_closure.snapshot,
            "What is the current incident root cause?",
        ).targets
        == ()
    )


def test_persistence_accepts_existing_entry_revision_through_related_object(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    journal = PostgresRunJournal(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory)
    security = register_object(
        object_registry,
        tenant,
        "Security Team",
        "persistence-affected-security",
        kind=ObjectKind.ORGANIZATION,
    )
    nimbus = register_object(
        object_registry,
        tenant,
        "Nimbus",
        "persistence-affected-nimbus",
    )
    prior = commit_evidence(
        evidence_ledger,
        tenant,
        source="persistence-affected-prior",
        item="approval",
        content="Security Team reports Nimbus approval is pending.",
    )
    bind_objects(object_registry, prior, (security, nimbus), viewer)
    prior_context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        prior,
        "persistence-affected-prior",
    )
    add = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="Nimbus approval assessment",
        entry_id="security-nimbus-approval",
        entry_version=1,
        entry_version_id="security-nimbus-approval-v1",
        statement="Security Team reports Nimbus approval is pending.",
        basis_evidence_ids=(prior.evidence_id,),
        grounded_object_ids=(security.object_id, nimbus.object_id),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    store.apply_effects(
        tenant,
        RunId("persistence-affected-prior"),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=security.object_id,
                expected_object_version=security.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(prior.evidence_id,),
                grounded_object_ids=(security.object_id, nimbus.object_id),
                entry_mutations=(add,),
                active_entry_version_ids=(add.entry_version_id,),
                access_scope_digest=prior_context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="1" * 64,
                    model_evidence_ids=(prior.evidence_id,),
                    trigger_evidence_ids=(prior.evidence_id,),
                ),
            ),
        ),
    )

    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="persistence-affected-trigger",
        item="approval",
        content="Nimbus approval is now conditional rather than pending.",
    )
    bind_objects(object_registry, trigger, (nimbus,), viewer)
    trigger_context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        trigger,
        "persistence-affected-trigger",
    )
    current = store.load(
        tenant,
        viewer,
        trigger_context.snapshot,
        (security.object_id,),
    ).targets[0]
    assert current.current is not None
    revision = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="revise",
        dimension="Nimbus approval assessment",
        entry_id=add.entry_id,
        entry_version=2,
        entry_version_id="security-nimbus-approval-v2",
        statement="Security Team reports Nimbus approval is now conditional.",
        basis_evidence_ids=(trigger.evidence_id,),
        grounded_object_ids=(security.object_id, nimbus.object_id),
        predecessor_version_id=add.entry_version_id,
        close_disposition=None,
        close_reason=None,
    )

    receipt = store.apply_effects(
        tenant,
        RunId("persistence-affected-trigger"),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=security.object_id,
                expected_object_version=current.object_version,
                expected_state_version=current.current.state_version,
                expected_prior_effect_digest=current.current.effect_digest,
                supporting_evidence_ids=(trigger.evidence_id,),
                grounded_object_ids=(security.object_id, nimbus.object_id),
                entry_mutations=(revision,),
                active_entry_version_ids=(revision.entry_version_id,),
                access_scope_digest=trigger_context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="2" * 64,
                    model_evidence_ids=(trigger.evidence_id,),
                    trigger_evidence_ids=(trigger.evidence_id,),
                ),
            ),
        ),
    )

    assert receipt.updates[0].state_version == 2
    loaded = store.load_version(tenant, viewer, security.object_id, 2)
    assert loaded is not None
    assert loaded.active_entries[0].entry_id == add.entry_id
    assert loaded.active_entries[0].statement.endswith("is now conditional.")


def test_legacy_formation_context_digest_distinguishes_absent_from_explicit_empty_history() -> None:
    legacy_payload = {
        "turn_request_digest": "1" * 64,
        "model_evidence_ids": ["ev_legacy"],
        "trigger_evidence_ids": ["ev_legacy"],
    }
    legacy = ObjectLocalStateFormationContext.model_validate_json(json.dumps(legacy_payload))
    expected = hashlib.sha256(
        json.dumps(
            legacy.model_dump(
                mode="json",
                exclude={
                    "formation_mode",
                    "governing_synthesized_entry_version_ids",
                    "historical_state_inputs",
                    "learning_receipt_digest",
                },
            ),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    concrete_empty = legacy.model_copy(update={"historical_state_inputs": ()})

    assert "historical_state_inputs" not in legacy.model_fields_set
    assert object_local_state_formation_context_digest(legacy) == expected
    assert object_local_state_formation_context_digest(concrete_empty) != expected

    with_history = legacy.model_copy(
        update={
            "historical_state_inputs": (
                ObjectLocalStateHistoricalInput(
                    object_id="obj_atlas",
                    state_version=1,
                    effect_digest="2" * 64,
                ),
            )
        }
    )
    assert object_local_state_formation_context_digest(with_history) != expected


def test_object_state_is_append_only_replayable_and_access_scoped(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    private_viewer = principal(tenant, "leadership")
    atlas: Object = register_object(object_registry, tenant, "Atlas", "state-atlas")
    first = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-first",
        item="stall",
        content="Atlas deployment stalled during legal review.",
    )
    bind_objects(object_registry, first, (atlas,), viewer)
    first_context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        first,
        "object-state-first",
    )
    initial = store.load(
        tenant,
        viewer,
        first_context.snapshot,
        (atlas.object_id,),
    )
    assert initial.targets[0].current is None
    first_effect = _effect(
        target=initial.targets[0],
        evidence=first,
        access_scope_digest=initial.access_scope_digest,
        summary="Atlas deployment most recently stalled during legal review.",
    )
    first_receipt = store.apply_effects(
        tenant,
        RunId("object-state-first"),
        viewer,
        (first_effect,),
    )
    assert (
        store.apply_effects(
            tenant,
            RunId("object-state-first"),
            viewer,
            (first_effect,),
        )
        == first_receipt
    )

    second = commit_evidence(
        evidence_ledger,
        tenant,
        source="state-second",
        item="stall",
        content="Atlas release stalled during finance review.",
    )
    bind_objects(object_registry, second, (atlas,), viewer)
    second_context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        second,
        "object-state-second",
    )
    loaded = store.load(
        tenant,
        viewer,
        second_context.snapshot,
        (atlas.object_id,),
    )
    assert loaded.targets[0].current is not None
    assert loaded.targets[0].current.summary.endswith("legal review.")
    second_effect = _effect(
        target=loaded.targets[0],
        evidence=second,
        access_scope_digest=loaded.access_scope_digest,
        summary="Atlas delivery has stalled during both legal and finance review.",
    )
    second_receipt = store.apply_effects(
        tenant,
        RunId("object-state-second"),
        viewer,
        (second_effect,),
    )
    assert second_receipt.updates[0].state_version == 2
    first_version = store.load_version(tenant, viewer, atlas.object_id, 1)
    second_version = store.load_version(tenant, viewer, atlas.object_id, 2)
    assert first_version is not None and first_version.formation_context is not None
    assert first_version.formation_context.trigger_evidence_ids == (first.evidence_id,)
    assert second_version is not None and second_version.formation_context is not None
    assert second_version.formation_context.trigger_evidence_ids == (second.evidence_id,)
    history = store.load_history(tenant, viewer, second_context.snapshot, second_version)
    assert tuple(item.state_version for item in history) == (1,)
    assert history[0].effect_digest == first_receipt.updates[0].effect_digest
    assert (
        store.load_history(
            tenant,
            viewer,
            second_context.snapshot,
            second_version,
            max_candidates=1,
        )
        == history
    )
    with pytest.raises(ValueError, match="candidate limit"):
        store.load_history(
            tenant,
            viewer,
            second_context.snapshot,
            second_version,
            max_candidates=257,
        )
    with pytest.raises(ObjectLocalStateConflict, match="access scope changed"):
        store.load_history(tenant, private_viewer, second_context.snapshot, second_version)
    assert tuple(
        item.model_dump() for item in store.affected_by_evidence(tenant, viewer, first.evidence_id)
    ) == (
        {
            "object_id": atlas.object_id,
            "state_version": 1,
            "effect_digest": first_receipt.updates[0].effect_digest,
            "is_current": False,
        },
    )
    assert tuple(
        item.model_dump() for item in store.affected_by_evidence(tenant, viewer, second.evidence_id)
    ) == (
        {
            "object_id": atlas.object_id,
            "state_version": 2,
            "effect_digest": second_receipt.updates[0].effect_digest,
            "is_current": True,
        },
    )

    # Normal later ingestion advances registry metadata, not saved State provenance.
    reference = object_registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=atlas.object_id,
            source_reference=SourceReferenceInput(
                source_instance_id=second.candidate.source_instance_id,
                namespace="history-regression",
                value="later-record",
            ),
        ),
        "history-later-reference",
    )
    assert reference.object.object_version > second_version.object_version
    later_context = _start_run(
        retrieval, journal, tenant, viewer, second, "object-state-later-reference"
    )
    assert store.load_history(tenant, viewer, later_context.snapshot, second_version) == history
    assert store.load_version(tenant, viewer, atlas.object_id, 2) == second_version
    with pytest.raises(ObjectLocalStateConflict, match="outside the frozen snapshot"):
        store.load_history(tenant, viewer, second_context.snapshot, second_version)
    with pytest.raises(ObjectLocalStateConflict, match="changed at the snapshot"):
        store.load_history(tenant, viewer, later_context.snapshot, first_version)
    with pytest.raises(ObjectLocalStateConflict, match="changed at the snapshot"):
        store.load_history(
            tenant,
            viewer,
            later_context.snapshot,
            second_version.model_copy(update={"effect_digest": "0" * 64}),
        )

    private_context = _start_run(
        retrieval,
        journal,
        tenant,
        private_viewer,
        second,
        "object-state-private",
    )
    private_state = store.load(
        tenant,
        private_viewer,
        private_context.snapshot,
        (atlas.object_id,),
    )
    assert private_state.targets[0].current is None
    assert store.load_version(tenant, private_viewer, atlas.object_id, 1) is None
    assert store.affected_by_evidence(tenant, private_viewer, first.evidence_id) == ()
    with pytest.raises(ObjectLocalStateConflict, match="replay changed"):
        store.apply_effects(
            tenant,
            RunId("object-state-second"),
            viewer,
            (
                second_effect.model_copy(
                    update={"effect_digest": "0" * 64},
                ),
            ),
        )

    with connection_factory() as connection:
        assert connection.execute(
            """
            SELECT state_version, summary
            FROM semantic_runs.object_local_state_effects
            WHERE tenant_id = %s AND object_id = %s
            ORDER BY state_version
            """,
            (str(tenant), str(atlas.object_id)),
        ).fetchall() == [
            (1, "Atlas deployment most recently stalled during legal review."),
            (2, "Atlas delivery has stalled during both legal and finance review."),
        ]

    from fyralis.objects import AddAliasRequest

    object_registry.add_alias(
        AddAliasRequest(tenant_id=tenant, object_id=atlas.object_id, alias="Atlas delivery"),
        "history-alias",
    )
    with pytest.raises(ObjectLocalStateConflict, match="outside the frozen snapshot"):
        store.load_history(tenant, viewer, second_context.snapshot, second_version)
    refreshed = _start_run(retrieval, journal, tenant, viewer, second, "history-after-alias")
    assert store.load_history(tenant, viewer, refreshed.snapshot, second_version) == history
    with pytest.raises(ObjectLocalStateConflict, match="access scope changed"):
        store.load_history(tenant, private_viewer, refreshed.snapshot, second_version)


def test_entry_store_rejects_normalized_duplicate_active_dimensions_atomically(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "dimension-unique-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="dimension-unique-source",
        item="status",
        content="Atlas has one current execution status.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    context = _start_run(retrieval, journal, tenant, viewer, evidence, "dimension-unique")
    target = store.load(tenant, viewer, context.snapshot, (atlas.object_id,)).targets[0]
    mutations = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=ordinal,
            operation="add",
            dimension=dimension,
            entry_id=f"dimension-entry-{ordinal}",
            entry_version=1,
            entry_version_id=f"dimension-entry-{ordinal}-v1",
            statement=statement,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(atlas.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for ordinal, dimension, statement in (
            (1, "Execution Status", "Atlas is blocked."),
            (2, " execution   status ", "Atlas is queued."),
        )
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=target.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_mutations=mutations,
        active_entry_version_ids=tuple(item.entry_version_id for item in mutations),
        access_scope_digest=context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(evidence.evidence_id,),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )

    with pytest.raises(ObjectLocalStateConflict, match="same State dimension"):
        store.apply_effects(tenant, RunId("dimension-unique"), viewer, (effect,))
    with connection_factory() as connection:
        count = connection.execute(
            """
            SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s AND entry_id LIKE 'dimension-entry-%%'
            """,
            (str(tenant),),
        ).fetchone()
    assert count == (0,)


def test_extend_and_replace_revisions_expose_the_exact_fused_support(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "fused-support-atlas")

    def evidence_at(source: str, content: str, occurred_at: datetime) -> Evidence:
        value = commit_evidence(
            evidence_ledger,
            tenant,
            source=source,
            item="status",
            content=content,
            source_created_at=occurred_at,
        )
        bind_objects(object_registry, value, (atlas,), viewer)
        return value

    first = evidence_at(
        "fused-support-first",
        "Atlas is blocked on legal review.",
        instant - timedelta(days=3),
    )
    first_context = _start_run(retrieval, journal, tenant, viewer, first, "fused-support-first")
    first_target = store.load(tenant, viewer, first_context.snapshot, (atlas.object_id,)).targets[0]
    first_mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="execution status",
        entry_id="fused-status",
        entry_version=1,
        entry_version_id="fused-status-v1",
        statement="Atlas is blocked on legal review.",
        basis_evidence_ids=(first.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    first_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=first_target.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(first.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_mutations=(first_mutation,),
        active_entry_version_ids=(first_mutation.entry_version_id,),
        access_scope_digest=first_context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="2" * 64,
            model_evidence_ids=(first.evidence_id,),
            trigger_evidence_ids=(first.evidence_id,),
        ),
    )
    store.apply_effects(tenant, RunId("fused-support-first"), viewer, (first_effect,))

    second = evidence_at(
        "fused-support-second",
        "Atlas is also blocked on security review.",
        instant - timedelta(days=2),
    )
    second_context = _start_run(retrieval, journal, tenant, viewer, second, "fused-support-second")
    second_target = store.load(tenant, viewer, second_context.snapshot, (atlas.object_id,)).targets[
        0
    ]
    assert second_target.current is not None
    extended = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="revise",
        dimension="execution status",
        support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
        entry_id="fused-status",
        entry_version=2,
        entry_version_id="fused-status-v2",
        statement="Atlas is blocked on both legal and security review.",
        basis_evidence_ids=(second.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        predecessor_version_id="fused-status-v1",
        close_disposition=None,
        close_reason=None,
    )
    second_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=second_target.object_version,
        expected_state_version=second_target.current.state_version,
        expected_prior_effect_digest=second_target.current.effect_digest,
        supporting_evidence_ids=(second.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_mutations=(extended,),
        active_entry_version_ids=(extended.entry_version_id,),
        access_scope_digest=second_context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="3" * 64,
            model_evidence_ids=(second.evidence_id,),
            trigger_evidence_ids=(second.evidence_id,),
        ),
    )
    store.apply_effects(tenant, RunId("fused-support-second"), viewer, (second_effect,))
    version_two = store.load_version(tenant, viewer, atlas.object_id, 2)
    assert version_two is not None
    assert version_two.active_entries[0].basis_evidence_ids == (second.evidence_id,)
    assert set(version_two.active_entries[0].full_support_evidence_ids) == {
        first.evidence_id,
        second.evidence_id,
    }

    assert store.discover_referenced_active(
        tenant, viewer, second_context.snapshot, (atlas.object_id,)
    ) == (atlas.object_id,)
    # The current revision's own Evidence is insufficient when explicit extend
    # ancestry carries another establishing source. Discovery uses the same
    # authorization closure as full State loading, including snapshot cutoffs.
    assert (
        store.discover_referenced_active(tenant, viewer, first_context.snapshot, (atlas.object_id,))
        == ()
    )
    # Required owner selection follows full active support ancestry rather than
    # formation-context membership, including a broader reader's authorized view.
    assert store.owners_for_entries(
        tenant,
        viewer,
        second_context.snapshot,
        (),
        governing_object_ids=(atlas.object_id,),
        corrected_evidence_ids=(first.evidence_id,),
    ) == (atlas.object_id,)
    expanded_viewer = principal(tenant, "leadership")
    expanded_snapshot = retrieval.bootstrap(
        tenant,
        expanded_viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("correction-owner-expanded"),
            question="Atlas status?",
        ),
    ).snapshot
    assert store.owners_for_entries(
        tenant,
        expanded_viewer,
        expanded_snapshot,
        (),
        governing_object_ids=(atlas.object_id,),
        corrected_evidence_ids=(first.evidence_id,),
    ) == (atlas.object_id,)
    assert (
        store.owners_for_entries(
            tenant,
            viewer,
            second_context.snapshot,
            (),
            governing_object_ids=(atlas.object_id,),
        )
        == ()
    )
    import fyralis.semantic_loop.object_states as state_module

    authorize = state_module._visible_evidence_ids

    def hide_ancestor(*args, **kwargs):
        return authorize(*args, **kwargs) - {str(first.evidence_id)}

    with monkeypatch.context() as patch:
        patch.setattr(state_module, "_visible_evidence_ids", hide_ancestor)
        assert (
            store.discover_referenced_active(
                tenant, viewer, second_context.snapshot, (atlas.object_id,)
            )
            == ()
        )
        assert (
            store.owners_for_entries(
                tenant,
                viewer,
                second_context.snapshot,
                (),
                governing_object_ids=(atlas.object_id,),
                corrected_evidence_ids=(first.evidence_id,),
            )
            == ()
        )
        hidden = store.load(tenant, viewer, second_context.snapshot, (atlas.object_id,))
        assert hidden.targets[0].current.active_entries == ()

    third = evidence_at(
        "fused-support-third",
        "Atlas is now queued after both reviews cleared.",
        instant - timedelta(days=1),
    )
    third_context = _start_run(retrieval, journal, tenant, viewer, third, "fused-support-third")
    third_target = store.load(tenant, viewer, third_context.snapshot, (atlas.object_id,)).targets[0]
    assert third_target.current is not None
    replaced = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="revise",
        dimension="execution status",
        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
        entry_id="fused-status",
        entry_version=3,
        entry_version_id="fused-status-v3",
        statement="Atlas is queued after legal and security review cleared.",
        basis_evidence_ids=(third.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        predecessor_version_id="fused-status-v2",
        close_disposition=None,
        close_reason=None,
    )
    third_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=third_target.object_version,
        expected_state_version=third_target.current.state_version,
        expected_prior_effect_digest=third_target.current.effect_digest,
        supporting_evidence_ids=(third.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_mutations=(replaced,),
        active_entry_version_ids=(replaced.entry_version_id,),
        access_scope_digest=third_context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="4" * 64,
            model_evidence_ids=(third.evidence_id,),
            trigger_evidence_ids=(third.evidence_id,),
        ),
    )
    store.apply_effects(tenant, RunId("fused-support-third"), viewer, (third_effect,))
    version_three = store.load_version(tenant, viewer, atlas.object_id, 3)
    assert version_three is not None
    assert version_three.active_entries[0].full_support_evidence_ids == (third.evidence_id,)

    history = store.load_history(tenant, viewer, third_context.snapshot, version_three)
    assert [item.state_version for item in history] == [1, 2]
    assert history[1].active_entries == version_two.active_entries
    assert history[0].active_entries[0].full_support_evidence_ids == (first.evidence_id,)


def test_entry_store_allows_distinct_dimensions_above_the_old_six_entry_limit(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "bounded-store-atlas")
    initial_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="bounded-store-initial",
        item="conditions",
        content="Atlas has six independently material current conditions.",
    )
    bind_objects(object_registry, initial_evidence, (atlas,), viewer)
    initial_context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        initial_evidence,
        "bounded-store-initial",
    )
    initial_target = store.load(
        tenant,
        viewer,
        initial_context.snapshot,
        (atlas.object_id,),
    ).targets[0]
    initial_mutations = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=index,
            operation="add",
            dimension=f"material condition {index}",
            entry_id=f"bounded-entry-{index}",
            entry_version=1,
            entry_version_id=f"bounded-version-{index}",
            statement=f"Atlas has material condition {index}.",
            basis_evidence_ids=(initial_evidence.evidence_id,),
            grounded_object_ids=(atlas.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for index in range(1, 7)
    )
    initial_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=initial_target.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(initial_evidence.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_mutations=initial_mutations,
        active_entry_version_ids=tuple(item.entry_version_id for item in initial_mutations),
        access_scope_digest=initial_context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(initial_evidence.evidence_id,),
            trigger_evidence_ids=(initial_evidence.evidence_id,),
        ),
    )
    store.apply_effects(
        tenant,
        RunId("bounded-store-initial"),
        viewer,
        (initial_effect,),
    )

    additional_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="bounded-store-additional",
        item="condition",
        content="Atlas has another independently material current condition.",
    )
    bind_objects(object_registry, additional_evidence, (atlas,), viewer)
    additional_context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        additional_evidence,
        "bounded-store-additional",
    )
    current = store.load(
        tenant,
        viewer,
        additional_context.snapshot,
        (atlas.object_id,),
    ).targets[0]
    assert current.current is not None
    addition = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="material condition 7",
        entry_id="bounded-entry-7",
        entry_version=1,
        entry_version_id="bounded-version-7",
        statement="Atlas has material condition 7.",
        basis_evidence_ids=(additional_evidence.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    overflowing_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=current.object_version,
        expected_state_version=current.current.state_version,
        expected_prior_effect_digest=current.current.effect_digest,
        supporting_evidence_ids=(additional_evidence.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_mutations=(addition,),
        active_entry_version_ids=(
            *current.current.active_entry_version_ids,
            addition.entry_version_id,
        ),
        access_scope_digest=additional_context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="2" * 64,
            model_evidence_ids=(additional_evidence.evidence_id,),
            trigger_evidence_ids=(additional_evidence.evidence_id,),
        ),
    )

    receipt = store.apply_effects(
        tenant,
        RunId("bounded-store-additional"),
        viewer,
        (overflowing_effect,),
    )

    assert receipt.updates[0].state_version == 2


def test_entry_support_is_atomic_replayable_and_does_not_create_a_state_version(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "support-atlas")
    establishing = commit_evidence(
        evidence_ledger,
        tenant,
        source="support-operations",
        item="health",
        content="Atlas service health is degraded.",
    )
    bind_objects(object_registry, establishing, (atlas,), viewer)
    first_context = _start_run(
        retrieval, journal, tenant, viewer, establishing, "support-establish"
    )
    target = store.load(tenant, viewer, first_context.snapshot, (atlas.object_id,)).targets[0]
    addition = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="service health",
        entry_id="support-health",
        entry_version=1,
        entry_version_id="support-health-v1",
        statement="Atlas service health is degraded.",
        basis_evidence_ids=(establishing.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=target.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(establishing.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_mutations=(addition,),
        active_entry_version_ids=(addition.entry_version_id,),
        access_scope_digest=first_context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(establishing.evidence_id,),
            trigger_evidence_ids=(establishing.evidence_id,),
        ),
    )
    store.apply_effects(tenant, RunId("support-establish"), viewer, (effect,))

    corroborating = commit_evidence(
        evidence_ledger,
        tenant,
        source="support-monitoring",
        item="health",
        content="Independent monitoring also reports Atlas service health as degraded.",
    )
    bind_objects(object_registry, corroborating, (atlas,), viewer)
    second_context = _start_run(
        retrieval, journal, tenant, viewer, corroborating, "support-confirm"
    )
    current = store.load(tenant, viewer, second_context.snapshot, (atlas.object_id,)).targets[0]
    assert current.current is not None
    support = make_object_local_state_support_mutation(
        operation_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=current.object_version,
        entry_version_id=addition.entry_version_id,
        evidence_id=corroborating.evidence_id,
        access_scope_digest=second_context.snapshot.access_scope_digest,
    )

    receipt = store.apply_effects(
        tenant,
        RunId("support-confirm"),
        viewer,
        (),
        supports=(support,),
    )
    replay = store.apply_effects(
        tenant,
        RunId("support-confirm"),
        viewer,
        (),
        supports=(support,),
    )

    assert receipt == replay
    assert receipt.updates == ()
    assert receipt.supports[0].evidence_id == corroborating.evidence_id
    refreshed = store.load(tenant, viewer, second_context.snapshot, (atlas.object_id,)).targets[0]
    assert refreshed.current is not None
    assert refreshed.current.state_version == 1
    assert refreshed.current.active_entries[0].corroborating_evidence_ids == (
        corroborating.evidence_id,
    )

    auditor = principal(tenant, "audit")
    restricted = commit_evidence(
        evidence_ledger,
        tenant,
        source="support-audit",
        item="health",
        content="Atlas audit independently confirms degraded service health.",
        compartments=frozenset({"audit"}),
    )
    bind_objects(object_registry, restricted, (atlas,), auditor)
    restricted_context = _start_run(
        retrieval, journal, tenant, auditor, restricted, "support-restricted"
    )
    inherited = store.load(
        tenant, auditor, restricted_context.snapshot, (atlas.object_id,)
    ).targets[0]
    assert inherited.write_scope == "visible_support_only"
    assert inherited.state_access_scope_digest == first_context.snapshot.access_scope_digest
    restricted_support = make_object_local_state_support_mutation(
        operation_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=inherited.object_version,
        entry_version_id=addition.entry_version_id,
        evidence_id=restricted.evidence_id,
        access_scope_digest=first_context.snapshot.access_scope_digest,
    )
    store.apply_effects(
        tenant,
        RunId("support-restricted"),
        auditor,
        (),
        supports=(restricted_support,),
    )

    public_snapshot = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("support-public-after"),
            trigger_evidence_id=corroborating.evidence_id,
        ),
    ).snapshot
    public_after = store.load(tenant, viewer, public_snapshot, (atlas.object_id,)).targets[0]
    assert public_after.current is not None
    assert public_after.current.active_entries[0].corroborating_evidence_ids == (
        corroborating.evidence_id,
    )
    restricted_after = store.load(
        tenant, auditor, restricted_context.snapshot, (atlas.object_id,)
    ).targets[0]
    assert restricted_after.current is not None
    assert set(restricted_after.current.active_entries[0].corroborating_evidence_ids) == {
        corroborating.evidence_id,
        restricted.evidence_id,
    }


@pytest.mark.parametrize("case", ["older", "stale", "ambiguous", "enrichment", "correction"])
def test_entry_store_retains_effective_time_and_quality_for_model_decisions(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    case: str,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "temporal-state-atlas")
    current_time = instant - timedelta(days=5)
    initial = commit_evidence(
        evidence_ledger,
        tenant,
        source="temporal-state-source",
        item="status",
        revision="r1",
        order=1,
        capability=RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        content="Atlas is currently in review.",
        source_created_at=current_time,
    )
    bind_objects(object_registry, initial, (atlas,), viewer)
    initial_context = _start_run(
        retrieval, journal, tenant, viewer, initial, "temporal-state-initial"
    )
    initial_target = store.load(
        tenant, viewer, initial_context.snapshot, (atlas.object_id,)
    ).targets[0]
    initial_mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="delivery status",
        entry_id="atlas-status",
        entry_version=1,
        entry_version_id="atlas-status-v1",
        statement="Atlas is currently in review.",
        basis_evidence_ids=(initial.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    initial_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=atlas.object_id,
        expected_object_version=initial_target.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(initial.evidence_id,),
        grounded_object_ids=(atlas.object_id,),
        entry_mutations=(initial_mutation,),
        active_entry_version_ids=(initial_mutation.entry_version_id,),
        access_scope_digest=initial_context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="5" * 64,
            model_evidence_ids=(initial.evidence_id,),
            trigger_evidence_ids=(initial.evidence_id,),
        ),
    )
    store.apply_effects(tenant, RunId("temporal-state-initial"), viewer, (initial_effect,))
    current = store.load_version(tenant, viewer, atlas.object_id, 1)
    assert current is not None
    assert current.active_entries[0].effective_at == current_time
    assert current.active_entries[0].basis_quality_flags == ()

    def attempted_revision(
        evidence: Evidence,
        run_id: str,
        statement: str,
        extra_basis: tuple[Evidence, ...] = (),
    ) -> ObjectLocalStateEffect:
        bind_objects(object_registry, evidence, (atlas,), viewer)
        context = _start_run(retrieval, journal, tenant, viewer, evidence, run_id)
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="revise",
            dimension="delivery status",
            entry_id="atlas-status",
            entry_version=2,
            entry_version_id=f"{run_id}-v2",
            statement=statement,
            basis_evidence_ids=(evidence.evidence_id, *(e.evidence_id for e in extra_basis)),
            grounded_object_ids=(atlas.object_id,),
            predecessor_version_id="atlas-status-v1",
            close_disposition=None,
            close_reason=None,
        )
        return make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=atlas.object_id,
            expected_object_version=atlas.object_version,
            expected_state_version=1,
            expected_prior_effect_digest=current.effect_digest,
            supporting_evidence_ids=(evidence.evidence_id, *(e.evidence_id for e in extra_basis)),
            grounded_object_ids=(atlas.object_id,),
            entry_mutations=(mutation,),
            active_entry_version_ids=(mutation.entry_version_id,),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest="6" * 64,
                model_evidence_ids=(evidence.evidence_id, *(e.evidence_id for e in extra_basis)),
                trigger_evidence_ids=(evidence.evidence_id,),
                reconciliation_evidence_ids=tuple(e.evidence_id for e in extra_basis),
            ),
        )

    older = commit_evidence(
        evidence_ledger,
        tenant,
        source="temporal-state-older-source",
        item="late-status",
        content="Atlas was queued earlier.",
        source_created_at=current_time - timedelta(days=10),
    )

    stale = commit_evidence(
        evidence_ledger,
        tenant,
        source="temporal-state-stale-source",
        item="stale-status",
        content="Atlas is blocked according to a stale replica.",
        source_created_at=current_time + timedelta(days=1),
        attributes=(("quality.stale_replica", "true"),),
    )

    ambiguous = commit_evidence(
        evidence_ledger,
        tenant,
        source="temporal-state-ambiguous-source",
        item="ambiguous-status",
        content="Atlas may be complete, but the event time is ambiguous.",
        source_created_at=current_time + timedelta(days=2),
        attributes=(("quality.ambiguous_event_time", "true"),),
    )
    if case in {"older", "stale", "ambiguous"}:
        evidence, meaning, expected_time, flags = {
            "older": (older, "Atlas was queued earlier.", current_time - timedelta(days=10), ()),
            "stale": (
                stale,
                "A stale replica reports Atlas blocked.",
                current_time + timedelta(days=1),
                ("stale_replica",),
            ),
            "ambiguous": (
                ambiguous,
                "Atlas may be complete; event time is ambiguous.",
                None,
                ("ambiguous_event_time",),
            ),
        }[case]
        run_id = "temporal-state-" + case
        store.apply_effects(
            tenant,
            RunId(run_id),
            viewer,
            (attempted_revision(evidence, run_id, meaning),),
        )
        stored = store.load_version(tenant, viewer, atlas.object_id, 2)
        assert stored.active_entries[0].statement == meaning
        assert stored.active_entries[0].effective_at == expected_time
        assert stored.active_entries[0].basis_quality_flags == flags
        return

    if case == "enrichment":
        meaning = "Atlas is currently in review; an older report records its earlier queued status."
        effect = attempted_revision(older, "older-context", meaning, extra_basis=(initial,))
        store.apply_effects(tenant, RunId("older-context"), viewer, (effect,))
        enriched = store.load_version(tenant, viewer, atlas.object_id, 2)
        assert enriched.active_entries[0].statement == meaning
        assert enriched.active_entries[0].effective_at == current_time
        return

    correction = commit_evidence(
        evidence_ledger,
        tenant,
        source="temporal-state-source",
        item="status",
        revision="r2",
        order=2,
        predecessor="r1",
        capability=RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        content="Atlas status is corrected to blocked.",
        source_created_at=current_time - timedelta(days=20),
        attributes=(("quality.ambiguous_event_time", "true"),),
    )
    correction_effect = attempted_revision(
        correction,
        "temporal-state-explicit-correction",
        "Atlas is currently blocked after an explicit source correction.",
    )
    store.apply_effects(
        tenant,
        RunId("temporal-state-explicit-correction"),
        viewer,
        (correction_effect,),
    )
    corrected = store.load_version(tenant, viewer, atlas.object_id, 2)
    assert corrected is not None
    assert corrected.active_entries[0].effective_at is None
    assert corrected.active_entries[0].basis_quality_flags == ("ambiguous_event_time",)


@pytest.mark.postgres
@pytest.mark.parametrize(
    "revision_modes,author_only",
    [
        ((), False),
        (("extend", "extend"), False),
        (("extend", "replace", "extend"), False),
        ((), True),
    ],
)
def test_synthesized_state_add_revise_close_uses_separate_learning_authority(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    revision_modes: tuple[str, ...],
    author_only: bool,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    company = register_object(
        object_registry,
        tenant,
        "Fyralis",
        "synth-company",
        kind=ObjectKind.ORGANIZATION,
    )
    projects = tuple(
        register_object(object_registry, tenant, name, f"synth-project-{index}")
        for index, name in enumerate(("Atlas", "Beacon", "Comet"), start=1)
    )

    reporter = (
        register_object(
            object_registry, tenant, "Maya Rao", "synth-reporter", kind=ObjectKind.PERSON
        )
        if author_only
        else None
    )
    observed: list[tuple[Evidence, ObjectLocalStateRecord]] = []
    access_scope_digest: str | None = None
    for index, project in enumerate(projects, start=1):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"synth-observed-{index}",
            item="cutover",
            author="U01" if author_only else None,
            content=f"{project.canonical_name} recorded its reviewed cutover outcome.",
        )
        bind_objects(object_registry, evidence, (project,), viewer)
        if reporter is not None:
            object_registry.add_source_reference(
                AddSourceReferenceRequest(
                    tenant_id=tenant,
                    object_id=reporter.object_id,
                    source_reference=SourceReferenceInput(
                        source_instance_id=SourceInstanceId(f"synth-observed-{index}"),
                        namespace="author",
                        value="U01",
                    ),
                ),
                f"synth-author-{index}",
            )
        observed_objects = tuple(
            sorted((project.object_id,) + ((reporter.object_id,) if reporter is not None else ()))
        )
        context = _start_run(
            retrieval,
            journal,
            tenant,
            viewer,
            evidence,
            f"synth-observed-{index}",
        )
        if access_scope_digest is None:
            access_scope_digest = context.snapshot.access_scope_digest
        else:
            assert access_scope_digest == context.snapshot.access_scope_digest
        target = store.load(
            tenant,
            viewer,
            context.snapshot,
            (project.object_id,),
        ).targets[0]
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension="cutover outcome",
            entry_id=f"observed-entry-{index}",
            entry_version=1,
            entry_version_id=f"observed-entry-{index}-v1",
            statement=f"{project.canonical_name} has a reviewed cutover outcome.",
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=observed_objects,
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=project.object_id,
            expected_object_version=target.object_version,
            expected_state_version=0,
            expected_prior_effect_digest=None,
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=observed_objects,
            entry_mutations=(mutation,),
            active_entry_version_ids=(mutation.entry_version_id,),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest=str(index) * 64,
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
            ),
        )
        store.apply_effects(
            tenant,
            RunId(f"synth-observed-{index}"),
            viewer,
            (effect,),
        )
        record = store.load_version(tenant, viewer, project.object_id, 1)
        assert record is not None
        for version, mode in enumerate(revision_modes, start=2):
            update = commit_evidence(
                evidence_ledger,
                tenant,
                source=f"synth-observed-{index}",
                item=f"cutover-{version}",
                content=f"{project.canonical_name} recorded cutover detail {version}.",
            )
            bind_objects(object_registry, update, (project,), viewer)
            update_run = f"synth-observed-{index}-v{version}"
            update_context = _start_run(retrieval, journal, tenant, viewer, update, update_run)
            predecessor = record.active_entries[0]
            revised = make_object_local_state_entry_mutation(
                operation_ordinal=1,
                operation="revise",
                dimension=predecessor.dimension,
                entry_id=predecessor.entry_id,
                entry_version=version,
                entry_version_id=f"observed-entry-{index}-v{version}",
                statement=f"{project.canonical_name} has reviewed cutover detail {version}.",
                support_mode=ObjectLocalStateRevisionSupportMode(mode),
                basis_evidence_ids=(update.evidence_id,),
                grounded_object_ids=(project.object_id,),
                predecessor_version_id=predecessor.entry_version_id,
                close_disposition=None,
                close_reason=None,
            )
            revised_effect = make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=project.object_id,
                expected_object_version=project.object_version,
                expected_state_version=record.state_version,
                expected_prior_effect_digest=record.effect_digest,
                supporting_evidence_ids=(update.evidence_id,),
                grounded_object_ids=(project.object_id,),
                entry_mutations=(revised,),
                active_entry_version_ids=(revised.entry_version_id,),
                access_scope_digest=update_context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="a" * 64,
                    model_evidence_ids=(update.evidence_id,),
                    trigger_evidence_ids=(update.evidence_id,),
                ),
            )
            store.apply_effects(tenant, RunId(update_run), viewer, (revised_effect,))
            updated_record = store.load_version(tenant, viewer, project.object_id, version)
            assert updated_record is not None
            record = updated_record
        observed.append((evidence, record))

    assert access_scope_digest is not None
    trajectories = tuple(
        learning_trajectory_from_state_records(
            trajectory_id=f"trajectory-{label}",
            episode_id=f"cutover-{label}",
            access_scope_digest=access_scope_digest,
            records=(record,),
        )
        for label, (_, record) in zip(("atlas", "beacon", "comet"), observed, strict=True)
    )
    scope_digest = trajectories[0].access_scope_digest
    base = ShadowLearningContext(
        access_scope_digest=scope_digest,
        trajectories=trajectories,
        eligible_owner_ids_nearest_first=(company.object_id, projects[0].object_id),
        counterexample_review=LearningCounterexampleReview(
            reviewed_trajectory_ids=("trajectory-comet",),
            counterexample_trajectory_ids=("trajectory-comet",),
            alternative_explanations_considered=("Cutover timing may have another cause.",),
        ),
    )
    basis_trajectory_ids = ("trajectory-atlas", "trajectory-beacon")
    basis_entry_version_ids = tuple(
        sorted(
            entry.entry_version_id
            for trajectory in base.trajectories[:2]
            for entry in trajectory.entries
        )
    )

    def admitted(
        candidate_id: str,
        statement: str,
        *,
        active: tuple[ActiveSynthesizedEntry, ...] = (),
        target_entry_version_id: str | None = None,
    ) -> tuple[ShadowLearningContext, ShadowLearningProposal, ShadowLearningReceipt]:
        context = base.model_copy(update={"active_synthesized_entries": active})
        proposal = ShadowLearningProposal(
            candidate_id=candidate_id,
            dimension="cutover readiness pattern",
            statement=statement,
            owner_object_id=company.object_id,
            target_entry_version_id=target_entry_version_id,
            basis_trajectory_ids=basis_trajectory_ids,
            basis_entry_version_ids=basis_entry_version_ids,
            counterexample_review_digest=counterexample_review_digest(
                context.counterexample_review
            ),
            addressed_counterexample_trajectory_ids=("trajectory-comet",),
        )
        receipt = assess_shadow_learning_candidate(context, proposal)
        assert receipt.disposition == "candidate"
        return context, proposal, receipt

    basis_evidence_ids = tuple(
        sorted(
            {
                evidence_id
                for _, record in observed[:2]
                for evidence_id in record.active_entries[0].full_support_evidence_ids
            }
        )
    )
    expected_per_entry = 1 if not revision_modes else (2 if "replace" in revision_modes else 3)
    assert len(basis_evidence_ids) == 2 * expected_per_entry
    grounded_object_ids = tuple(
        sorted(
            (company.object_id, projects[0].object_id, projects[1].object_id)
            + ((reporter.object_id,) if reporter is not None else ())
        )
    )

    def start_learning_write(run_id: str) -> None:
        bootstrap = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(run_id),
                trigger_evidence_id=observed[0][0].evidence_id,
            ),
        )
        journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=RunId(run_id),
                principal=viewer,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=bootstrap,
            )
        )

    add_statement = "Across Atlas and Beacon, reviewed cutover readiness follows one pattern."
    add_context, add_proposal, add_receipt = admitted("synth-add", add_statement)
    add_mutation = make_shadow_learning_state_mutation(
        context=add_context,
        proposal=add_proposal,
        receipt=add_receipt,
        owner_object_id=company.object_id,
        operation_ordinal=1,
        operation="add",
        dimension=add_proposal.dimension,
        entry_id="synthesized-cutover-pattern",
        entry_version=1,
        entry_version_id="synthesized-cutover-pattern-v1",
        statement=add_statement,
        basis_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    if reporter is not None:
        # Reporter attribution alone cannot establish the owning subject's identity.
        with (
            connection_factory() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
            pytest.raises(ObjectLocalStateConflict, match="Person identity authorization"),
        ):
            _validate_synthesized_entry_basis(
                cursor,
                tenant,
                viewer,
                reporter.object_id,
                scope_digest,
                add_mutation.model_copy(
                    update={
                        "grounded_object_ids": tuple(
                            item for item in grounded_object_ids if item != company.object_id
                        ),
                    }
                ),
            )
    # Exact-support validation must still reject both missing and unrelated Evidence.
    for invalid_basis in (
        basis_evidence_ids[1:],
        tuple(sorted((*basis_evidence_ids, observed[2][0].evidence_id))),
    ):
        with (
            connection_factory() as connection,
            connection.cursor(row_factory=dict_row) as cursor,
            pytest.raises(ObjectLocalStateConflict, match="Evidence does not match"),
        ):
            _validate_synthesized_entry_basis(
                cursor,
                tenant,
                viewer,
                company.object_id,
                scope_digest,
                add_mutation.model_copy(update={"basis_evidence_ids": invalid_basis}),
            )
    add_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=company.object_id,
        expected_object_version=company.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        entry_mutations=(add_mutation,),
        active_entry_version_ids=(add_mutation.entry_version_id,),
        access_scope_digest=scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest=add_receipt.proposal_digest,
            formation_mode="synthesized",
            learning_receipt_digest=add_receipt.receipt_digest,
            model_evidence_ids=(),
        ),
    )
    incomplete_mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension=add_proposal.dimension,
        entry_id="incomplete-synthesized-basis",
        entry_version=1,
        entry_version_id="incomplete-synthesized-basis-v1",
        statement=add_statement,
        basis_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        formation_mode="synthesized",
        basis_state_entry_version_ids=(basis_entry_version_ids[0], "missing-entry-v1"),
        learning_receipt_digest=add_receipt.receipt_digest,
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    incomplete_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=company.object_id,
        expected_object_version=company.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        entry_mutations=(incomplete_mutation,),
        active_entry_version_ids=(incomplete_mutation.entry_version_id,),
        access_scope_digest=scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest=add_receipt.proposal_digest,
            formation_mode="synthesized",
            learning_receipt_digest=add_receipt.receipt_digest,
            model_evidence_ids=(),
        ),
    )
    start_learning_write("synthesized-invalid-basis")
    with pytest.raises(ObjectLocalStateConflict, match="basis is incomplete"):
        store.apply_effects(
            tenant,
            RunId("synthesized-invalid-basis"),
            viewer,
            (incomplete_effect,),
            write_authority="synthesized",
        )
    start_learning_write("synthesized-wrong-authority")
    with pytest.raises(ObjectLocalStateConflict, match="write authority"):
        store.apply_effects(
            tenant,
            RunId("synthesized-wrong-authority"),
            viewer,
            (add_effect,),
        )
    add_transition = LearningStateTransition(
        tenant_id=tenant,
        learning_invocation_id=RunId("synthesized-add"),
        principal=viewer,
        context=add_context,
        proposal=add_proposal,
        admission_receipt=add_receipt,
        effect=add_effect,
    )

    class CrashAfterStateWrite:
        def apply_effects(self, *args: object, **kwargs: object) -> object:
            store.apply_effects(*args, **kwargs)  # type: ignore[arg-type]
            raise RuntimeError("crash after State write before Learning acknowledgement")

    interrupted_writer = PostgresLearningStateWriter(
        connection_factory,
        CrashAfterStateWrite(),  # type: ignore[arg-type]
        clock=FrozenClock(instant),
    )
    with pytest.raises(RuntimeError, match="before Learning acknowledgement"):
        interrupted_writer.apply(add_transition)
    restarted_writer = PostgresLearningStateWriter(
        connection_factory,
        store,
        clock=FrozenClock(instant),
    )
    add_write = restarted_writer.apply(add_transition)
    assert not add_write.replayed
    completed_writer = PostgresLearningStateWriter(
        connection_factory,
        store,
        clock=FrozenClock(instant),
    )
    replayed_add = completed_writer.apply(add_transition)
    assert replayed_add.replayed
    assert replayed_add.object_state_receipt == add_write.object_state_receipt
    with connection_factory() as connection:
        learning_run = connection.execute(
            """
            SELECT mode, status, semantic_calls, search_count, repair_count
            FROM semantic_runs.runs
            WHERE tenant_id = %s AND semantic_run_id = 'synthesized-add'
            """,
            (str(tenant),),
        ).fetchone()
        add_versions = connection.execute(
            """
            SELECT count(*)
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s AND entry_id = 'synthesized-cutover-pattern'
            """,
            (str(tenant),),
        ).fetchone()
    assert learning_run == ("learning", "completed", 0, 0, 0)
    assert add_versions == (1,)
    version_one = store.load_version(tenant, viewer, company.object_id, 1)
    assert version_one is not None and len(version_one.active_entries) == 1
    active_one = version_one.active_entries[0]
    assert active_one.formation_mode == "synthesized"
    assert active_one.basis_state_entry_version_ids == basis_entry_version_ids
    assert active_one.learning_receipt_digest == add_receipt.receipt_digest
    assert version_one.formation_context is not None
    assert version_one.formation_context.formation_mode == "synthesized"
    assert version_one.formation_context.model_evidence_ids == ()

    company_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="synth-normal-authority",
        item="company",
        content="Fyralis recorded a new company observation.",
    )
    bind_objects(object_registry, company_evidence, (company,), viewer)
    company_context = _start_run(
        retrieval,
        journal,
        tenant,
        viewer,
        company_evidence,
        "synth-normal-authority",
    )
    assert store.owners_for_entries(
        tenant,
        viewer,
        company_context.snapshot,
        (),
        governing_object_ids=(company.object_id,),
    ) == (company.object_id,)
    normal_revision = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="revise",
        dimension=active_one.dimension,
        entry_id=active_one.entry_id,
        entry_version=2,
        entry_version_id="normal-takeover-v2",
        statement="Fyralis directly rewrote the learned pattern.",
        basis_evidence_ids=(company_evidence.evidence_id,),
        grounded_object_ids=(company.object_id,),
        predecessor_version_id=active_one.entry_version_id,
        close_disposition=None,
        close_reason=None,
    )
    normal_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=company.object_id,
        expected_object_version=company.object_version,
        expected_state_version=version_one.state_version,
        expected_prior_effect_digest=version_one.effect_digest,
        supporting_evidence_ids=(company_evidence.evidence_id,),
        grounded_object_ids=(company.object_id,),
        entry_mutations=(normal_revision,),
        active_entry_version_ids=(normal_revision.entry_version_id,),
        access_scope_digest=company_context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="4" * 64,
            model_evidence_ids=(company_evidence.evidence_id,),
            trigger_evidence_ids=(company_evidence.evidence_id,),
        ),
    )
    with pytest.raises(ObjectLocalStateConflict, match="changed formation authority"):
        store.apply_effects(
            tenant,
            RunId("synth-normal-authority"),
            viewer,
            (normal_effect,),
        )

    revise_statement = "Across Atlas and Beacon, cutover readiness follows the revised pattern."
    revise_context, revise_proposal, revise_receipt = admitted(
        "synth-revise",
        revise_statement,
        target_entry_version_id=active_one.entry_version_id,
        active=(
            ActiveSynthesizedEntry(
                owner_object_id=company.object_id,
                entry_version_id=active_one.entry_version_id,
                dimension=active_one.dimension,
                statement=active_one.statement,
            ),
        ),
    )
    revise_mutation = make_shadow_learning_state_mutation(
        context=revise_context,
        proposal=revise_proposal,
        receipt=revise_receipt,
        owner_object_id=company.object_id,
        operation_ordinal=1,
        operation="revise",
        dimension=revise_proposal.dimension,
        entry_id=active_one.entry_id,
        entry_version=2,
        entry_version_id="synthesized-cutover-pattern-v2",
        statement=revise_statement,
        basis_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        predecessor_version_id=active_one.entry_version_id,
        close_disposition=None,
        close_reason=None,
    )
    revise_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=company.object_id,
        expected_object_version=company.object_version,
        expected_state_version=version_one.state_version,
        expected_prior_effect_digest=version_one.effect_digest,
        supporting_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        entry_mutations=(revise_mutation,),
        active_entry_version_ids=(revise_mutation.entry_version_id,),
        access_scope_digest=scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest=revise_receipt.proposal_digest,
            formation_mode="synthesized",
            learning_receipt_digest=revise_receipt.receipt_digest,
            model_evidence_ids=(),
        ),
    )
    start_learning_write("synthesized-revise")
    store.apply_effects(
        tenant,
        RunId("synthesized-revise"),
        viewer,
        (revise_effect,),
        write_authority="synthesized",
    )
    version_two = store.load_version(tenant, viewer, company.object_id, 2)
    assert version_two is not None and len(version_two.active_entries) == 1
    active_two = version_two.active_entries[0]
    assert active_two.entry_version == 2
    assert active_two.statement == revise_statement

    close_context, close_proposal, close_receipt = admitted(
        "synth-close",
        "The reviewed evidence now warrants closing the prior cutover pattern.",
        target_entry_version_id=active_two.entry_version_id,
        active=(
            ActiveSynthesizedEntry(
                owner_object_id=company.object_id,
                entry_version_id=active_two.entry_version_id,
                dimension=active_two.dimension,
                statement=active_two.statement,
            ),
        ),
    )
    close_mutation = make_shadow_learning_state_mutation(
        context=close_context,
        proposal=close_proposal,
        receipt=close_receipt,
        owner_object_id=company.object_id,
        operation_ordinal=1,
        operation="close",
        dimension=close_proposal.dimension,
        entry_id=active_two.entry_id,
        entry_version=3,
        entry_version_id="synthesized-cutover-pattern-v3",
        statement=None,
        basis_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        predecessor_version_id=active_two.entry_version_id,
        close_disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
        close_reason="The reviewed pattern no longer represents current behavior.",
    )
    close_effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=company.object_id,
        expected_object_version=company.object_version,
        expected_state_version=version_two.state_version,
        expected_prior_effect_digest=version_two.effect_digest,
        supporting_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        entry_mutations=(close_mutation,),
        active_entry_version_ids=(),
        access_scope_digest=scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest=close_receipt.proposal_digest,
            formation_mode="synthesized",
            learning_receipt_digest=close_receipt.receipt_digest,
            model_evidence_ids=(),
        ),
    )
    start_learning_write("synthesized-close")
    store.apply_effects(
        tenant,
        RunId("synthesized-close"),
        viewer,
        (close_effect,),
        write_authority="synthesized",
    )
    version_three = store.load_version(tenant, viewer, company.object_id, 3)
    assert version_three is not None
    assert version_three.active_entry_version_ids == ()
    assert version_three.active_entries == ()

    with connection_factory() as connection:
        rows = connection.execute(
            """
            SELECT operation, formation_mode, basis_state_entry_version_ids,
                   learning_receipt_digest
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s AND entry_id = 'synthesized-cutover-pattern'
            ORDER BY entry_version
            """,
            (str(tenant),),
        ).fetchall()
    assert rows == [
        ("add", "synthesized", list(basis_entry_version_ids), add_receipt.receipt_digest),
        (
            "revise",
            "synthesized",
            list(basis_entry_version_ids),
            revise_receipt.receipt_digest,
        ),
        (
            "close",
            "synthesized",
            list(basis_entry_version_ids),
            close_receipt.receipt_digest,
        ),
    ]
