from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import EvidenceId, FrozenClock, ObjectId, PrincipalContext, RunId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    ContextBundle,
    PostgresRetrieval,
)
from fyralis.semantic_loop import (
    InvestigationCapacityExceeded,
    InvestigationDecisionEffect,
    InvestigationDisposition,
    InvestigationOpenEffect,
    InvestigationStoreConflict,
    PostgresInvestigationStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    normalize_investigation_question,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
)


def _run(
    retrieval: PostgresRetrieval,
    journal: PostgresRunJournal,
    tenant: TenantId,
    viewer: PrincipalContext,
    evidence: Evidence,
    run_id: str,
) -> ContextBundle:
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(run_id),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=RunId(run_id),
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
            context=context,
        )
    )
    return context


def _open_effect(
    *,
    question: str,
    seed_evidence_ids: tuple[EvidenceId, ...],
    focus_object_ids: tuple[ObjectId, ...],
    resolution_need: str,
    effect_ordinal: int = 1,
    access_compartments: tuple[str, ...] = (),
    reviewed_investigation_ids: tuple[str, ...] = (),
    novelty_reason: str | None = None,
) -> InvestigationOpenEffect:
    return InvestigationOpenEffect(
        effect_ordinal=effect_ordinal,
        question=question,
        normalized_question=normalize_investigation_question(question),
        materiality=(
            "Resolving this uncertainty would materially change durable company understanding."
        ),
        resolution_need=resolution_need,
        focus_object_ids=tuple(sorted(focus_object_ids, key=str)),
        seed_evidence_ids=seed_evidence_ids,
        access_compartments=access_compartments,
        reviewed_investigation_ids=reviewed_investigation_ids,
        novelty_reason=novelty_reason,
    )


def test_saved_inquiry_union_authorizes_many_inputs_without_per_inquiry_queries(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from psycopg.rows import dict_row

    from fyralis.semantic_loop.investigations import (
        _inquiry_writer_visible,
        _inquiry_writers_visible,
    )

    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "union-atlas")
    seed = commit_evidence(
        evidence_ledger, tenant, source="union", item="seed", content="Atlas approval is pending."
    )
    identity_seed = commit_evidence(
        evidence_ledger, tenant, source="union", item="identity", content="Atlas is the project."
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    context = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        tenant,
        viewer,
        seed,
        "union-open",
    )
    opened = PostgresInvestigationStore(
        connection_factory, clock=FrozenClock(instant)
    ).apply_effects(
        tenant,
        RunId("union-open"),
        tuple(
            _open_effect(
                question=f"What approval evidence resolves Atlas dependency {index}?",
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need=f"The authoritative dependency {index} approval.",
                effect_ordinal=index + 1,
            ).model_copy(update={"input_object_ids": (atlas.object_id,)})
            for index in range(24)
        ),
        (),
        max_open=100,
        inactivity_window=100,
        principal=viewer,
        snapshot=context.snapshot,
    )
    ids = opened.opened_investigation_ids
    assert len(ids) == 24

    class CountQueries:
        def __init__(self, cursor):
            self.cursor, self.queries = cursor, 0

        def execute(self, *args, **kwargs):
            self.queries += 1
            self.cursor.execute(*args, **kwargs)
            return self

        def __getattr__(self, name):
            return getattr(self.cursor, name)

    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as raw:
        cursor = CountQueries(raw)

        def visible(selected=ids, snapshot=context.snapshot, reader=viewer):
            return _inquiry_writers_visible(cursor, tenant, reader, selected, snapshot)

        assert visible()
        # Inquiry rows, current support, snapshot support and input identities are set reads.
        assert cursor.queries <= 5
        assert all(_inquiry_writer_visible(raw, tenant, viewer, i, context.snapshot) for i in ids)
        assert visible((*ids, ids[0]))
        assert visible(())
        assert not visible((*ids, "missing"))
        assert not visible(reader=viewer.model_copy(update={"tenant_id": TenantId("other")}))
        assert not visible(
            snapshot=context.snapshot.model_copy(update={"object_cutoff_version": 0})
        )
        assert not visible(
            snapshot=context.snapshot.model_copy(update={"evidence_cutoff_sequence": 0})
        )
        # Compartment revocation on any one input hides the complete sealed context.
        raw.execute(
            "UPDATE semantic_runs.investigations SET state_access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND investigation_id=%s",
            (str(tenant), ids[-1]),
        )
        assert not visible()
        raw.execute(
            "UPDATE semantic_runs.investigations SET state_access_compartments='{}' "
            "WHERE tenant_id=%s AND investigation_id=%s",
            (str(tenant), ids[-1]),
        )
        assert visible()
        raw.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(seed.evidence_id)),
        )
        assert not visible()
        raw.execute(
            "UPDATE evidence.items SET access_compartments='{}' WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(seed.evidence_id)),
        )
        assert visible()
        # An identity's separate definition support must remain visible as well as inquiry support.
        raw.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), str(atlas.object_id), [str(identity_seed.evidence_id)]),
        )
        assert visible()
        raw.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(identity_seed.evidence_id)),
        )
        assert not visible()
        raw.execute(
            "UPDATE evidence.items SET access_compartments='{}' WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(identity_seed.evidence_id)),
        )
        assert visible()
        assert not visible(reader=None)


def test_investigation_question_accepts_doubled_capacity() -> None:
    question = "Q" * 1_000

    effect = _open_effect(
        question=question,
        seed_evidence_ids=(EvidenceId("evidence-1"),),
        focus_object_ids=(ObjectId("object-1"),),
        resolution_need="Observe the decisive outcome.",
    )

    assert effect.question == question


def test_saved_inquiry_union_keeps_current_and_frozen_document_entitlement(
    connection_factory, instant, object_registry, tenant
):
    from datetime import timedelta

    from psycopg.rows import dict_row

    from fyralis.connectors import normalize_document
    from fyralis.foundation import PrincipalId, SourceInstanceId
    from fyralis.semantic_loop.investigations import _inquiry_writers_visible
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    viewer = principal(tenant)
    project = register_object(object_registry, tenant, "Quasar", "inquiry-document-project")
    ledger = _ledger(connection_factory, tenant)
    initial = _entitlement(str(viewer.principal_id))
    receipt = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, initial)), "inquiry-document-r1"
    )
    seed = receipt.inserted_evidence[0]
    bind_objects(object_registry, seed, (project,), viewer)
    context = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        tenant,
        viewer,
        seed,
        "inquiry-document-open",
    )
    opened = PostgresInvestigationStore(
        connection_factory, clock=FrozenClock(instant)
    ).apply_effects(
        tenant,
        RunId("inquiry-document-open"),
        (
            _open_effect(
                question="Who approves the operating budget?",
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(project.object_id,),
                resolution_need="An authoritative approval record.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=100,
        principal=viewer,
        snapshot=context.snapshot,
    )

    def visible(reader=viewer):
        with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
            return _inquiry_writers_visible(
                cursor, tenant, reader, opened.opened_investigation_ids, context.snapshot
            )

    assert visible()
    assert not visible(None)  # Legacy principal-free writers cannot infer document entitlement.
    for minute, allowed, expected in (
        (1, (), False),
        (2, (str(viewer.principal_id),), True),
        (3, ("new-reader",), False),
    ):
        ledger.append_document_entitlement(
            tenant,
            SourceInstanceId("knowledge-docs"),
            "annual-plan",
            _entitlement(*allowed, observed_at=initial.observed_at + timedelta(minutes=minute)),
            f"inquiry-document-acl-{minute}",
        )
        assert visible() is expected
    new_reader = viewer.model_copy(update={"principal_id": PrincipalId("new-reader")})
    assert ledger.get(tenant, seed.evidence_id, new_reader) is not None
    assert not visible(new_reader)  # Current grant does not rewrite the frozen input's audience.


def test_investigation_store_deduplicates_by_exact_question_and_access(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    public = principal(tenant)
    private = principal(tenant, "leadership")
    atlas = register_object(object_registry, tenant, "Atlas", "frontier-atlas")
    public_seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="frontier-public",
        item="seed",
        content="Atlas recovery required manual intervention.",
    )
    private_seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="frontier-private",
        item="seed",
        content="Atlas recovery required manual intervention.",
        compartments=frozenset({"leadership"}),
    )
    bind_objects(object_registry, public_seed, (atlas,), public)
    bind_objects(object_registry, private_seed, (atlas,), private)
    _run(retrieval, journal, tenant, public, public_seed, "frontier-open-public")
    _run(retrieval, journal, tenant, private, private_seed, "frontier-open-private")
    question = "Why does Atlas recovery require manual intervention?"
    public_effect = _open_effect(
        question=question,
        seed_evidence_ids=(public_seed.evidence_id,),
        focus_object_ids=(atlas.object_id,),
        resolution_need="Atlas recovery records explaining repeated manual intervention.",
    )
    first = store.apply_effects(
        tenant,
        RunId("frontier-open-public"),
        (public_effect,),
        (),
        max_open=100,
        inactivity_window=100,
    )
    replay = store.apply_effects(
        tenant,
        RunId("frontier-open-public"),
        (public_effect,),
        (),
        max_open=100,
        inactivity_window=100,
    )
    duplicate_run = commit_evidence(
        evidence_ledger,
        tenant,
        source="frontier-public-duplicate",
        item="seed",
        content="Atlas recovery required manual intervention again.",
    )
    bind_objects(object_registry, duplicate_run, (atlas,), public)
    _run(retrieval, journal, tenant, public, duplicate_run, "frontier-open-duplicate")
    duplicate = store.apply_effects(
        tenant,
        RunId("frontier-open-duplicate"),
        (public_effect.model_copy(update={"seed_evidence_ids": (duplicate_run.evidence_id,)}),),
        (),
        max_open=100,
        inactivity_window=100,
    )
    with pytest.raises(InvestigationStoreConflict, match="replay changed"):
        store.apply_effects(
            tenant,
            RunId("frontier-open-public"),
            (public_effect.model_copy(update={"seed_evidence_ids": (duplicate_run.evidence_id,)}),),
            (),
            max_open=100,
            inactivity_window=100,
        )
    private_effect = public_effect.model_copy(
        update={
            "seed_evidence_ids": (private_seed.evidence_id,),
            "access_compartments": ("leadership",),
        }
    )
    private_result = store.apply_effects(
        tenant,
        RunId("frontier-open-private"),
        (private_effect,),
        (),
        max_open=100,
        inactivity_window=100,
    )

    assert replay == first
    assert duplicate.deduplicated_investigation_ids == first.opened_investigation_ids
    assert private_result.opened_investigation_ids != first.opened_investigation_ids
    assert private_result.open_investigation_backlog == 2
    public_lookup = store.search_open(
        tenant,
        public,
        question,
        public_effect.resolution_need,
        (atlas.object_id,),
        evidence_cutoff_sequence=10_000,
    )
    assert (
        tuple(item.investigation_id for item in public_lookup.items)
        == first.opened_investigation_ids
    )
    private_lookup = store.search_open(
        tenant,
        private,
        question,
        private_effect.resolution_need,
        (atlas.object_id,),
        evidence_cutoff_sequence=10_000,
        limit=1,
    )
    assert private_lookup.total == 2 and private_lookup.next_offset == 1
    with pytest.raises(InvestigationStoreConflict, match="same access scope"):
        store.supersede(
            tenant,
            private,
            RunId("frontier-open-private"),
            first.opened_investigation_ids[0],
            private_result.opened_investigation_ids[0],
            "Same wording does not permit merging security scopes.",
        )
    with pytest.raises(InvestigationStoreConflict, match="another tenant"):
        store.apply_effects(
            TenantId("frontier-other-tenant"),
            RunId("frontier-open-public"),
            (public_effect,),
            (),
            max_open=100,
            inactivity_window=100,
        )


def test_activation_is_bounded_access_safe_and_replayable(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "activation-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="activation-seed",
        item="seed",
        content="Atlas deployment repeatedly stalls at compliance review.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    _run(retrieval, journal, tenant, viewer, seed, "activation-open")
    question = "Why does Atlas deployment repeatedly stall at compliance review?"
    opened = store.apply_effects(
        tenant,
        RunId("activation-open"),
        (
            _open_effect(
                question=question,
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need="Atlas compliance review and deployment stall records.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=100,
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="activation-future",
        item="future",
        content="Atlas deployment stalled again during compliance review.",
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)
    context = _run(retrieval, journal, tenant, viewer, trigger, "activation-future")
    activation = store.activate(
        tenant,
        viewer,
        RunId("activation-future"),
        (trigger.evidence_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=3,
        inactivity_window=100,
    )
    record = activation.records[0]

    assert record.investigation_id == opened.opened_investigation_ids[0]
    assert record.focus_object_ids == (atlas.object_id,)
    assert record.matching_evidence_ids == (trigger.evidence_id,)
    assert tuple(item.value for item in record.activation_routes) == ("focus_resolution",)

    kept = store.apply_effects(
        tenant,
        RunId("activation-future"),
        (),
        (
            InvestigationDecisionEffect(
                effect_ordinal=1,
                investigation_id=record.investigation_id,
                disposition=InvestigationDisposition.KEEP_OPEN,
                reason="The repeated stall is relevant, but its cause remains unresolved.",
                evidence_ids=(trigger.evidence_id,),
                matched_evidence_sequence=record.matching_evidence_sequence,
                working_state=(
                    "Atlas repeatedly stalls during compliance review; the cause remains unknown."
                ),
                next_needed="An authoritative Atlas compliance decision or direct revision.",
            ),
        ),
        max_open=100,
        inactivity_window=100,
    )
    replay = store.apply_effects(
        tenant,
        RunId("activation-future"),
        (),
        (
            InvestigationDecisionEffect(
                effect_ordinal=1,
                investigation_id=record.investigation_id,
                disposition=InvestigationDisposition.KEEP_OPEN,
                reason="The repeated stall is relevant, but its cause remains unresolved.",
                evidence_ids=(trigger.evidence_id,),
                matched_evidence_sequence=record.matching_evidence_sequence,
                working_state=(
                    "Atlas repeatedly stalls during compliance review; the cause remains unknown."
                ),
                next_needed="An authoritative Atlas compliance decision or direct revision.",
            ),
        ),
        max_open=100,
        inactivity_window=100,
    )
    assert replay == kept
    changed_decision = InvestigationDecisionEffect(
        effect_ordinal=1,
        investigation_id=record.investigation_id,
        disposition=InvestigationDisposition.KEEP_OPEN,
        reason="A changed replay reason must be rejected.",
        evidence_ids=(trigger.evidence_id,),
        matched_evidence_sequence=record.matching_evidence_sequence,
        working_state="Atlas still stalls during compliance review.",
        next_needed="A different authoritative record.",
    )
    with pytest.raises(InvestigationStoreConflict, match="decision replay changed"):
        store.apply_effects(
            tenant,
            RunId("activation-future"),
            (),
            (changed_decision,),
            max_open=100,
            inactivity_window=100,
        )

    public_without_private = principal(tenant)
    hidden_seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="activation-hidden",
        item="seed",
        content="Atlas leadership review stalled.",
        compartments=frozenset({"leadership"}),
    )
    private = principal(tenant, "leadership")
    bind_objects(object_registry, hidden_seed, (atlas,), private)
    _run(retrieval, journal, tenant, private, hidden_seed, "activation-hidden-open")
    hidden_question = "Why does Atlas leadership review stall?"
    store.apply_effects(
        tenant,
        RunId("activation-hidden-open"),
        (
            _open_effect(
                question=hidden_question,
                seed_evidence_ids=(hidden_seed.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need="Atlas leadership review records explaining the stall.",
                access_compartments=("leadership",),
            ),
        ),
        (),
        max_open=100,
        inactivity_window=100,
    )
    public_activation = store.activate(
        tenant,
        public_without_private,
        RunId("activation-future"),
        (trigger.evidence_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=3,
        inactivity_window=100,
    )
    assert all(item.question != hidden_question for item in public_activation.records)


def test_frontier_backlog_cap_preserves_inquiries_across_unrelated_intake(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "bounded-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="bounded-seed",
        item="seed",
        content="Atlas status remains unexplained.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    _run(retrieval, journal, tenant, viewer, seed, "bounded-open")
    question = "Why does Atlas status remain unexplained?"
    opened = store.apply_effects(
        tenant,
        RunId("bounded-open"),
        (
            _open_effect(
                question=question,
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need="Atlas operational records explaining the unresolved state.",
            ),
        ),
        (),
        max_open=1,
        inactivity_window=1,
    )
    second_seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="bounded-second",
        item="seed",
        content="Atlas ownership is also unexplained.",
    )
    bind_objects(object_registry, second_seed, (atlas,), viewer)
    _run(retrieval, journal, tenant, viewer, second_seed, "bounded-second")
    with pytest.raises(InvestigationCapacityExceeded):
        store.apply_effects(
            tenant,
            RunId("bounded-second"),
            (
                _open_effect(
                    reviewed_investigation_ids=opened.opened_investigation_ids,
                    novelty_reason="Ownership and operational status require different answers.",
                    question="Why is Atlas ownership unexplained?",
                    seed_evidence_ids=(second_seed.evidence_id,),
                    focus_object_ids=(atlas.object_id,),
                    resolution_need="Atlas ownership records identifying accountable leadership.",
                ),
            ),
            (),
            max_open=1,
            inactivity_window=1,
        )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="bounded-trigger",
        item="later",
        content="An unrelated routine observation arrived later.",
    )
    context = _run(retrieval, journal, tenant, viewer, trigger, "bounded-expiry")
    activation = store.activate(
        tenant,
        viewer,
        RunId("bounded-expiry"),
        (trigger.evidence_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=3,
        inactivity_window=1,
    )
    replayed_activation = store.activate(
        tenant,
        viewer,
        RunId("bounded-expiry"),
        (trigger.evidence_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=3,
        inactivity_window=1,
    )

    assert replayed_activation == activation
    assert activation.records == ()
    assert activation.expired_investigation_ids == ()
    assert activation.open_investigation_backlog == 1


def test_precise_activation_routes_are_input_order_stable(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "rank-atlas")
    finance = register_object(
        object_registry,
        tenant,
        "Finance",
        "rank-finance",
        kind=ObjectKind.ORGANIZATION,
    )
    exact_seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="rank-exact-seed",
        item="seed",
        content="Atlas and Finance have an unresolved approval dependency.",
    )
    focus_seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="rank-focus-seed",
        item="seed",
        content="Atlas deployment cadence remains unexplained.",
    )
    bind_objects(object_registry, exact_seed, (atlas, finance), viewer)
    bind_objects(object_registry, focus_seed, (atlas,), viewer)
    _run(retrieval, journal, tenant, viewer, exact_seed, "rank-exact-open")
    _run(retrieval, journal, tenant, viewer, focus_seed, "rank-focus-open")
    exact_opened = store.apply_effects(
        tenant,
        RunId("rank-exact-open"),
        (
            _open_effect(
                question="Why is the Atlas and Finance approval path delayed?",
                seed_evidence_ids=(exact_seed.evidence_id,),
                focus_object_ids=(atlas.object_id, finance.object_id),
                resolution_need="Atlas Finance approval review and policy timing records.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=100,
    )
    focus_opened = store.apply_effects(
        tenant,
        RunId("rank-focus-open"),
        (
            _open_effect(
                reviewed_investigation_ids=exact_opened.opened_investigation_ids,
                novelty_reason="Deployment cadence differs from Finance approval.",
                question="Why does Atlas deployment cadence repeat?",
                seed_evidence_ids=(focus_seed.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need="Atlas deployment cadence anomaly and recurrence records.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=100,
    )
    exact_trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="rank-exact-trigger",
        item="future",
        content="Atlas and Finance entered another approval review.",
    )
    focus_trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="rank-focus-trigger",
        item="future",
        content="Atlas deployment cadence anomaly recurred.",
    )
    bind_objects(object_registry, exact_trigger, (atlas, finance), viewer)
    bind_objects(object_registry, focus_trigger, (atlas,), viewer)
    context = _run(retrieval, journal, tenant, viewer, focus_trigger, "rank-activation")
    forward = store.activate(
        tenant,
        viewer,
        RunId("rank-activation"),
        (exact_trigger.evidence_id, focus_trigger.evidence_id),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=2,
        inactivity_window=100,
    )
    reverse = store.activate(
        tenant,
        viewer,
        RunId("rank-activation"),
        (focus_trigger.evidence_id, exact_trigger.evidence_id),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=2,
        inactivity_window=100,
    )

    assert tuple(item.investigation_id for item in forward.records) == (
        exact_opened.opened_investigation_ids[0],
        focus_opened.opened_investigation_ids[0],
    )
    assert reverse == forward
    assert tuple(item.value for item in forward.records[0].activation_routes) == (
        "exact_focus",
        "focus_resolution",
    )
    assert tuple(item.value for item in forward.records[1].activation_routes) == (
        "focus_resolution",
    )


def test_generic_object_or_question_vocabulary_does_not_activate(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "generic-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="generic-seed",
        item="seed",
        content="Atlas may depend on a vendor contract approval.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    _run(retrieval, journal, tenant, viewer, seed, "generic-open")
    store.apply_effects(
        tenant,
        RunId("generic-open"),
        (
            _open_effect(
                question="Is a vendor blocking Atlas?",
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need="Atlas vendor contract approval and procurement timing records.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=100,
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="generic-trigger",
        item="future",
        content="Atlas project status has another owner-reported dependency.",
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)
    context = _run(retrieval, journal, tenant, viewer, trigger, "generic-activation")

    activation = store.activate(
        tenant,
        viewer,
        RunId("generic-activation"),
        (trigger.evidence_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=3,
        inactivity_window=100,
    )

    assert activation.records == ()


def test_no_progress_suppresses_broad_activation_but_direct_lineage_reactivates(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "progress-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="progress-source",
        item="atlas-state",
        revision="r1",
        order=1,
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        content="Atlas compliance review delayed deployment timing.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    _run(retrieval, journal, tenant, viewer, seed, "progress-open")
    opened = store.apply_effects(
        tenant,
        RunId("progress-open"),
        (
            _open_effect(
                question="Why does Atlas compliance review delay deployment?",
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need="Atlas compliance review and deployment timing records.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=1_000,
    )
    investigation_id = opened.opened_investigation_ids[0]
    working_state = "Atlas compliance review correlates with delayed deployment timing."
    next_needed = "An authoritative Atlas decision identifying the cause."
    first_progress_sequence: int | None = None

    for index in range(5):
        trigger = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"progress-observation-{index}",
            item="status",
            content="Atlas compliance review again delayed deployment timing.",
        )
        bind_objects(object_registry, trigger, (atlas,), viewer)
        run_id = RunId(f"progress-observation-{index}")
        context = _run(retrieval, journal, tenant, viewer, trigger, str(run_id))
        activation = store.activate(
            tenant,
            viewer,
            run_id,
            (trigger.evidence_id,),
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            max_results=3,
            inactivity_window=1_000,
        )
        if index == 4:
            assert activation.records == ()
            break
        record = activation.records[0]
        if index == 0:
            first_progress_sequence = record.matching_evidence_sequence
        store.apply_effects(
            tenant,
            run_id,
            (),
            (
                InvestigationDecisionEffect(
                    effect_ordinal=1,
                    investigation_id=investigation_id,
                    disposition=InvestigationDisposition.KEEP_OPEN,
                    reason="The observation repeats the pattern without resolving its cause.",
                    evidence_ids=(trigger.evidence_id,),
                    matched_evidence_sequence=record.matching_evidence_sequence,
                    working_state=working_state,
                    next_needed=next_needed,
                ),
            ),
            max_open=100,
            inactivity_window=1_000,
        )

    with connection_factory() as connection:
        counters = connection.execute(
            """
            SELECT progress_count, no_progress_count,
                   last_progress_evidence_sequence, expires_after_evidence_sequence
            FROM semantic_runs.investigations
            WHERE tenant_id = %s AND investigation_id = %s
            """,
            (str(tenant), investigation_id),
        ).fetchone()
    assert first_progress_sequence is not None
    assert counters == (
        1,
        3,
        first_progress_sequence,
        first_progress_sequence + 1_000,
    )

    lineage = commit_evidence(
        evidence_ledger,
        tenant,
        source="progress-source",
        item="atlas-state",
        revision="r2",
        predecessor="r1",
        order=2,
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        content="Atlas compliance review received an authoritative revised decision.",
    )
    bind_objects(object_registry, lineage, (atlas,), viewer)
    lineage_context = _run(retrieval, journal, tenant, viewer, lineage, "progress-lineage")
    lineage_activation = store.activate(
        tenant,
        viewer,
        RunId("progress-lineage"),
        (lineage.evidence_id,),
        evidence_cutoff_sequence=lineage_context.snapshot.evidence_cutoff_sequence,
        max_results=3,
        inactivity_window=1_000,
    )

    assert tuple(item.value for item in lineage_activation.records[0].activation_routes) == (
        "direct_lineage",
    )


def test_v2_activation_refuses_an_open_v1_investigation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "legacy-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="legacy-seed",
        item="seed",
        content="Atlas compliance review is unexplained.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    _run(retrieval, journal, tenant, viewer, seed, "legacy-open")
    opened = store.apply_effects(
        tenant,
        RunId("legacy-open"),
        (
            _open_effect(
                question="Why is Atlas compliance review unexplained?",
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(atlas.object_id,),
                resolution_need="Atlas compliance review decision and timing records.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=100,
    )
    with connection_factory() as connection:
        connection.execute(
            """
            UPDATE semantic_runs.investigations
            SET frontier_contract_version = 1,
                materiality = NULL,
                resolution_need = NULL,
                focus_object_ids = '{}'
            WHERE tenant_id = %s AND investigation_id = %s
            """,
            (str(tenant), opened.opened_investigation_ids[0]),
        )
        connection.commit()
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="legacy-trigger",
        item="future",
        content="Atlas compliance review remains unexplained.",
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)
    context = _run(retrieval, journal, tenant, viewer, trigger, "legacy-activation")

    with pytest.raises(InvestigationStoreConflict, match="v1 investigations"):
        store.activate(
            tenant,
            viewer,
            RunId("legacy-activation"),
            (trigger.evidence_id,),
            evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
            max_results=3,
            inactivity_window=100,
        )


@pytest.mark.parametrize(
    "disposition", [InvestigationDisposition.KEEP_OPEN, InvestigationDisposition.RESOLVED]
)
def test_private_continuation_restricts_public_inquiry_without_changing_identity(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    instant,
    disposition,
):
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    public, private = principal(tenant), principal(tenant, "leadership")
    atlas = register_object(object_registry, tenant, "Atlas", "access-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="access-public",
        item="seed",
        content="Atlas deployment date remains uncertain.",
    )
    secret = commit_evidence(
        evidence_ledger,
        tenant,
        source="access-private",
        item="decision",
        content="Atlas will deploy February 14. PRIVATE-714",
        compartments=frozenset({"leadership"}),
    )
    for evidence, viewer in [(seed, public), (secret, private)]:
        bind_objects(object_registry, evidence, (atlas,), viewer)
    _run(retrieval, journal, tenant, public, seed, "access-open")
    opening = _open_effect(
        question="When will Atlas deploy?",
        seed_evidence_ids=(seed.evidence_id,),
        focus_object_ids=(atlas.object_id,),
        resolution_need="An authoritative Atlas deployment decision.",
    )
    opened = store.apply_effects(
        tenant, RunId("access-open"), (opening,), (), max_open=100, inactivity_window=1000
    )
    inquiry = opened.opened_investigation_ids[0]
    context = _run(retrieval, journal, tenant, private, secret, "access-continue")
    cutoff = context.snapshot.evidence_cutoff_sequence
    decision = InvestigationDecisionEffect(
        effect_ordinal=1,
        investigation_id=inquiry,
        disposition=disposition,
        reason="Private decision: February 14. PRIVATE-714",
        evidence_ids=(secret.evidence_id,),
        matched_evidence_sequence=cutoff,
        working_state="February 14. PRIVATE-714"
        if disposition == InvestigationDisposition.KEEP_OPEN
        else None,
        next_needed="Public notification."
        if disposition == InvestigationDisposition.KEEP_OPEN
        else None,
    )
    first = store.apply_effects(
        tenant, RunId("access-continue"), (), (decision,), max_open=100, inactivity_window=1000
    )
    assert (
        store.apply_effects(
            tenant, RunId("access-continue"), (), (decision,), max_open=100, inactivity_window=1000
        )
        == first
    )
    # The creation receipt still replays after the mutable access restriction changes.
    assert store.apply_effects(
        tenant, RunId("access-open"), (opening,), (), max_open=100, inactivity_window=1000
    ).opened_investigation_ids == (inquiry,)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT access_compartments,state_access_compartments FROM "
            "semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry,),
        ).fetchone() == ([], ["leadership"])
    assert (
        store.read_for_question(
            tenant,
            public,
            "Atlas deployment",
            (atlas.object_id,),
            evidence_cutoff_sequence=cutoff,
            max_results=10,
        ).question_uncertainties
        == ()
    )
    if disposition == InvestigationDisposition.KEEP_OPEN:
        assert (
            len(
                store.read_for_question(
                    tenant,
                    private,
                    "Atlas deployment",
                    (atlas.object_id,),
                    evidence_cutoff_sequence=cutoff,
                    max_results=10,
                ).question_uncertainties
            )
            == 1
        )
        # A later public trigger cannot activate private working notes.
        later = commit_evidence(
            evidence_ledger,
            tenant,
            source="access-later",
            item="public",
            content="Atlas deployment date update requested.",
        )
        bind_objects(object_registry, later, (atlas,), public)
        ctx = _run(retrieval, journal, tenant, public, later, "access-later")
        assert (
            store.activate(
                tenant,
                public,
                RunId("access-later"),
                (later.evidence_id,),
                evidence_cutoff_sequence=ctx.snapshot.evidence_cutoff_sequence,
                max_results=10,
                inactivity_window=1000,
            ).records
            == ()
        )
        # Backfill repairs an old persisted row with private basis and no derived label.
        with connection_factory() as connection:
            connection.execute(
                "ALTER TABLE semantic_runs.investigations DROP COLUMN state_access_compartments"
            )
            from pathlib import Path

            connection.execute(
                Path("migrations/semantic_runs/029_investigation_state_access.sql").read_text()
            )
            assert connection.execute(
                "SELECT state_access_compartments FROM semantic_runs.investigations "
                "WHERE investigation_id=%s",
                (inquiry,),
            ).fetchone() == (["leadership"],)


def test_lookup_reuse_supersession_and_replay_preserve_unknowns(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    """Lookup is not activation; reuse remains stable even after canonical closure."""
    from concurrent.futures import ThreadPoolExecutor

    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    obj = register_object(object_registry, tenant, "Harbor", "novelty-harbor")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="novelty",
        item="seed",
        content="Harbor backup deletion lifecycle and verified purge timing remain unknown.",
    )
    bind_objects(object_registry, seed, (obj,), viewer)
    contexts = {
        name: _run(retrieval, journal, tenant, viewer, seed, name)
        for name in (
            "canonical",
            "legacy-duplicate",
            "reuse",
            "settle",
            "concurrent-a",
            "concurrent-b",
        )
    }
    first = _open_effect(
        question="What governs Harbor backup deletion?",
        seed_evidence_ids=(seed.evidence_id,),
        focus_object_ids=(obj.object_id,),
        resolution_need="Verified backup purge timing and lifecycle.",
    )
    canonical = store.apply_effects(
        tenant, RunId("canonical"), (first,), (), max_open=100, inactivity_window=100
    ).opened_investigation_ids[0]
    page = store.search_open(
        tenant,
        viewer,
        "When are Harbor backups purged?",
        "Verified backup purge timing.",
        (obj.object_id,),
        evidence_cutoff_sequence=contexts["canonical"].snapshot.evidence_cutoff_sequence,
        limit=1,
    )
    assert [item.investigation_id for item in page.items] == [canonical]
    assert page.reference_authority == "reuse_only"
    alternate = first.model_copy(
        update={
            "question": "When are Harbor backups purged?",
            "normalized_question": normalize_investigation_question(
                "When are Harbor backups purged?"
            ),
            "reviewed_investigation_ids": (canonical,),
            "novelty_reason": "Originally considered a distinct operational scope.",
        }
    )
    duplicate = store.apply_effects(
        tenant, RunId("legacy-duplicate"), (alternate,), (), max_open=100, inactivity_window=100
    ).opened_investigation_ids[0]
    reuse = alternate.model_copy(
        update={
            "question": "Which policy establishes backup purge timing?",
            "normalized_question": normalize_investigation_question(
                "Which policy establishes backup purge timing?"
            ),
            "reviewed_investigation_ids": (canonical, duplicate),
            "reuse_investigation_id": canonical,
        }
    )
    receipt = store.apply_effects(
        tenant, RunId("reuse"), (reuse,), (), max_open=100, inactivity_window=100
    )
    assert receipt.deduplicated_investigation_ids == (canonical,)
    store.supersede(
        tenant,
        viewer,
        RunId("settle"),
        duplicate,
        canonical,
        "Both require the same governing purge policy.",
    )
    store.supersede(
        tenant,
        viewer,
        RunId("settle"),
        duplicate,
        canonical,
        "Both require the same governing purge policy.",
    )
    with pytest.raises(InvestigationStoreConflict):
        store.supersede(tenant, viewer, RunId("settle"), canonical, duplicate, "Cannot cycle.")
    with connection_factory() as conn:
        rows = conn.execute(
            "SELECT investigation_id,status,superseded_by_investigation_id "
            "FROM semantic_runs.investigations WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall()
    assert (canonical, "open", None) in rows
    assert (duplicate, "superseded", canonical) in rows
    current = store.search_open(
        tenant,
        viewer,
        first.question,
        first.resolution_need,
        (obj.object_id,),
        evidence_cutoff_sequence=contexts["canonical"].snapshot.evidence_cutoff_sequence,
    )
    assert [item.investigation_id for item in current.items] == [canonical]
    # Replayed explicit reuse never reopens or recreates a subsequently closed target.
    store.apply_effects(
        tenant,
        RunId("settle"),
        (),
        (
            InvestigationDecisionEffect(
                effect_ordinal=1,
                investigation_id=canonical,
                disposition=InvestigationDisposition.REJECTED,
                reason="A later source withdrew the premise.",
                evidence_ids=(seed.evidence_id,),
                matched_evidence_sequence=contexts["canonical"].snapshot.evidence_cutoff_sequence,
            ),
        ),
        max_open=100,
        inactivity_window=100,
    )
    replay = store.apply_effects(
        tenant, RunId("reuse"), (reuse,), (), max_open=100, inactivity_window=100
    )
    assert replay.deduplicated_investigation_ids == (canonical,)
    # The tenant lock makes concurrent exact duplicate introduction one canonical inquiry.
    concurrent = first.model_copy(
        update={
            "question": "Who governs callback cancellation?",
            "normalized_question": normalize_investigation_question(
                "Who governs callback cancellation?"
            ),
            "resolution_need": "A named callback cancellation authority.",
        }
    )

    def create(name):
        return store.apply_effects(
            tenant, RunId(name), (concurrent,), (), max_open=100, inactivity_window=100
        )

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(create, ("concurrent-a", "concurrent-b")))
    assert sum(len(result.opened_investigation_ids) for result in results) == 1
    assert sum(len(result.deduplicated_investigation_ids) for result in results) == 1


def test_sibling_openings_do_not_require_lookup_of_unpublished_sibling_ids(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "sibling-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="sibling",
        item="launch",
        content="Atlas legal launch approval and rollback launch readiness remain unknown.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    _run(retrieval, journal, tenant, viewer, seed, "sibling-open")
    openings = tuple(
        _open_effect(
            question=question,
            seed_evidence_ids=(seed.evidence_id,),
            focus_object_ids=(atlas.object_id,),
            resolution_need=need,
            effect_ordinal=ordinal,
        )
        for ordinal, (question, need) in enumerate(
            (
                ("Is Atlas launch legal approval complete?", "Atlas signed legal approval."),
                ("Is Atlas launch rollback readiness verified?", "Atlas passing rollback drill."),
            ),
            1,
        )
    )
    receipt = store.apply_effects(
        tenant, RunId("sibling-open"), openings, (), max_open=100, inactivity_window=100
    )
    assert len(receipt.opened_investigation_ids) == 2
    assert (
        store.apply_effects(
            tenant, RunId("sibling-open"), openings, (), max_open=100, inactivity_window=100
        )
        == receipt
    )
    # A later run must still review preexisting candidates; the exemption is same-run only.
    _run(retrieval, journal, tenant, viewer, seed, "later-open")
    with pytest.raises(InvestigationStoreConflict, match="novelty"):
        store.apply_effects(
            tenant,
            RunId("later-open"),
            (
                _open_effect(
                    question="Who verifies Atlas launch rollback readiness?",
                    seed_evidence_ids=(seed.evidence_id,),
                    focus_object_ids=(atlas.object_id,),
                    resolution_need="Atlas passing rollback drill and accountable verifier.",
                ),
            ),
            (),
            max_open=100,
            inactivity_window=100,
        )
