from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from psycopg import Connection

import fyralis.retrieval.postgres as retrieval_postgres
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.foundation import FrozenClock, HandleKind, RunHandle, RunId, TenantId
from fyralis.memory import MemoryEditBatch, MemoryLedger, MemoryRunContext, Replace
from fyralis.objects import (
    AddAliasRequest,
    BindEvidenceRequest,
    Mention,
    MergeObjectsRequest,
    ObjectKind,
    ObjectRegistry,
)
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    CandidateBackendResult,
    PostgresRetrieval,
    ReconciliationCoverageInput,
    RetrievalBudget,
    RetrievalHandleError,
    RetrievalReason,
    RetrievalStaleSnapshot,
    SearchRequest,
    anchors_from_contexts,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
    remember,
)


def test_bootstrap_uses_explicit_runtime_clock_for_snapshot_time(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    frozen_at = datetime(2031, 4, 5, 6, 7, tzinfo=UTC)
    retrieval = PostgresRetrieval(connection_factory, clock=FrozenClock(frozen_at))

    context = retrieval.bootstrap(
        tenant,
        principal(tenant),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("explicit-retrieval-clock"),
            question="What is current?",
        ),
    )

    assert context.snapshot.frozen_at == frozen_at


def test_assimilation_bootstrap_rehydrates_complete_context_and_counterevidence(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="signals",
        item="launch-change",
        content="Atlas launch changed to August 9.",
        author="synthetic:maya",
        source_created_at=datetime(2026, 8, 9, tzinfo=UTC),
        attributes=(("quality.stale_replica", "true"),),
    )
    basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="legal",
        item="approval",
        content="Legal approved the Atlas launch on August 9.",
    )
    alternative = commit_evidence(
        evidence_ledger,
        tenant,
        source="finance",
        item="alternate-date",
        content="Finance still lists the Atlas launch as August 16.",
    )
    for item in (trigger, basis, alternative):
        bind_objects(object_registry, item, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Legal approved Atlas for launch on August 9.",
        objects=(atlas,),
        evidence=(basis,),
        run="remember-atlas-launch",
    )

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("assimilation-context"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )

    assert context.trigger.evidence_handle is not None
    assert context.trigger.evidence_handle in {item.handle for item in context.visible_evidence}
    trigger_record = next(
        item for item in context.visible_evidence if item.handle == context.trigger.evidence_handle
    )
    assert trigger_record.source_created_at == datetime(2026, 8, 9, tzinfo=UTC)
    assert trigger_record.author_locator == "synthetic:maya"
    assert trigger_record.source_item_key == "launch-change"
    assert trigger_record.revision_key == "r1"
    assert trigger_record.quality_flags == ("stale_replica",)
    assert tuple(item.meaning for item in context.current_propositions) == (
        "Legal approved Atlas for launch on August 9.",
    )
    proposition = context.current_propositions[0]
    assert len(proposition.basis_evidence_handles) == 1
    assert proposition.basis_evidence_handles[0] in {
        item.handle for item in context.visible_evidence
    }
    assert tuple(item.canonical_name for item in context.resolved_objects) == ("Atlas",)
    assert {item.content for item in context.visible_evidence} == {
        trigger.candidate.content,
        basis.candidate.content,
        alternative.candidate.content,
    }
    assert len(context.counterevidence_candidates) == 1
    counter = context.counterevidence_candidates[0]
    counter_record = next(item for item in context.visible_evidence if item.handle == counter)
    assert counter_record.content == alternative.candidate.content
    why = {item.handle: item for item in context.why_retrieved}
    assert why[context.trigger.evidence_handle].reasons == (RetrievalReason.TRIGGER,)
    assert RetrievalReason.COUNTEREVIDENCE_CANDIDATE in why[counter].reasons
    assert context.retrieval_coverage.omissions == ()
    exposure = retrieval.expose(tenant, viewer, context)
    assert {item.evidence_id for item in exposure.evidence} == {
        trigger.evidence_id,
        basis.evidence_id,
        alternative.evidence_id,
    }
    assert {item.object_id for item in exposure.objects} == {atlas.object_id}
    assert {item.bound_object_ids for item in exposure.evidence} == {(atlas.object_id,)}
    assert len(exposure.propositions) == 1
    assert len(exposure.current_binding_ids) == 3


def test_exact_evidence_hydration_fails_closed_for_an_unprivileged_snapshot(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    security = principal(tenant, "security_confidential")
    beacon = register_object(object_registry, tenant, "Beacon", "hydration-access-beacon")
    public = commit_evidence(
        evidence_ledger,
        tenant,
        source="hydration-public",
        item="beacon-status",
        content="Beacon is pending Security review.",
    )
    restricted = commit_evidence(
        evidence_ledger,
        tenant,
        source="hydration-security",
        item="beacon-incident",
        content="Beacon has a restricted credential incident.",
        compartments=frozenset({"security_confidential"}),
    )
    bind_objects(object_registry, public, (beacon,), viewer)
    bind_objects(object_registry, restricted, (beacon,), security)
    snapshot = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("exact-hydration-public"),
            trigger_evidence_id=public.evidence_id,
        ),
    ).snapshot

    with pytest.raises(
        RetrievalHandleError,
        match="exact Evidence hydration is incomplete or unauthorized",
    ):
        retrieval.hydrate_evidence(
            tenant,
            viewer,
            snapshot,
            (restricted.evidence_id,),
        )


def test_live_bootstrap_never_calls_the_full_tenant_state_oracle(
    monkeypatch: pytest.MonkeyPatch,
    retrieval: PostgresRetrieval,
    tenant: TenantId,
) -> None:
    def fail_if_called(*args: object, **kwargs: object) -> None:
        raise AssertionError("live bootstrap called the full-state oracle")

    monkeypatch.setattr(retrieval_postgres, "_load_state", fail_if_called)

    context = retrieval.bootstrap(
        tenant,
        principal(tenant),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("bounded-bootstrap-no-oracle"),
            question="What is currently known?",
        ),
    )

    assert context.current_propositions == ()
    assert context.budget_report.max_results == 10


def test_plural_assimilation_bootstrap_keeps_trigger_object_scopes_disjunctive(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "plural-atlas")
    borealis = register_object(object_registry, tenant, "Borealis", "plural-borealis")
    atlas_basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="plural-memory",
        item="atlas-basis",
        content="Atlas has an existing durable status.",
    )
    borealis_basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="plural-memory",
        item="borealis-basis",
        content="Borealis has an existing durable status.",
    )
    atlas_trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="plural-signals",
        item="atlas-trigger",
        content="Atlas emitted a new signal.",
    )
    borealis_trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="plural-signals",
        item="borealis-trigger",
        content="Borealis emitted a new signal.",
    )
    for evidence, object_ in (
        (atlas_basis, atlas),
        (atlas_trigger, atlas),
        (borealis_basis, borealis),
        (borealis_trigger, borealis),
    ):
        bind_objects(object_registry, evidence, (object_,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas has an existing durable status.",
        objects=(atlas,),
        evidence=(atlas_basis,),
        run="plural-atlas-memory",
    )
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Borealis has an existing durable status.",
        objects=(borealis,),
        evidence=(borealis_basis,),
        run="plural-borealis-memory",
    )

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("plural-disjunctive-bootstrap"),
            trigger_evidence_ids=(atlas_trigger.evidence_id, borealis_trigger.evidence_id),
        ),
    )

    assert len(context.trigger.evidence_handles) == 2
    assert {item.canonical_name for item in context.resolved_objects} == {"Atlas", "Borealis"}
    assert {item.meaning for item in context.current_propositions} == {
        "Atlas has an existing durable status.",
        "Borealis has an existing durable status.",
    }


def test_plural_bootstrap_exposes_the_purpose_built_shared_dependency_without_convergence(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    acme = register_object(object_registry, tenant, "Acme Launch", "discovery-acme")
    globex = register_object(object_registry, tenant, "Globex Launch", "discovery-globex")
    migration = register_object(
        object_registry,
        tenant,
        "Architecture Migration",
        "discovery-migration",
    )
    acme_dependency = commit_evidence(
        evidence_ledger,
        tenant,
        source="architecture-history",
        item="acme-dependency",
        content="Acme Launch depends on Architecture Migration.",
    )
    globex_dependency = commit_evidence(
        evidence_ledger,
        tenant,
        source="architecture-history",
        item="globex-dependency",
        content="Globex Launch depends on Architecture Migration.",
    )
    acme_delay = commit_evidence(
        evidence_ledger,
        tenant,
        source="current-signals",
        item="acme-delay",
        content="Acme Launch is delayed.",
    )
    globex_delay = commit_evidence(
        evidence_ledger,
        tenant,
        source="current-signals",
        item="globex-delay",
        content="Globex Launch is delayed.",
    )
    migration_slip = commit_evidence(
        evidence_ledger,
        tenant,
        source="current-signals",
        item="migration-slip",
        content="Architecture Migration slipped a milestone.",
    )
    for evidence, objects in (
        (acme_dependency, (acme, migration)),
        (globex_dependency, (globex, migration)),
        (acme_delay, (acme,)),
        (globex_delay, (globex,)),
        (migration_slip, (migration,)),
    ):
        bind_objects(object_registry, evidence, objects, viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Acme Launch depends on Architecture Migration.",
        objects=(acme, migration),
        evidence=(acme_dependency,),
        run="remember-acme-dependency",
    )
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Globex Launch depends on Architecture Migration.",
        objects=(globex, migration),
        evidence=(globex_dependency,),
        run="remember-globex-dependency",
    )

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("purpose-built-discovery-bootstrap"),
            trigger_evidence_ids=(
                acme_delay.evidence_id,
                globex_delay.evidence_id,
                migration_slip.evidence_id,
            ),
        ),
    )

    assert {item.meaning for item in context.current_propositions} == {
        "Acme Launch depends on Architecture Migration.",
        "Globex Launch depends on Architecture Migration.",
    }
    assert {item.canonical_name for item in context.resolved_objects} == {
        "Acme Launch",
        "Architecture Migration",
        "Globex Launch",
    }


def test_bootstrap_can_rehydrate_an_exact_prior_snapshot_after_canonical_progress(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "fixed-snapshot-atlas")
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="fixed-snapshot",
        item="trigger",
        content="Atlas received its initial launch signal.",
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)
    initial = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("fixed-assimilation-snapshot"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )

    later = commit_evidence(
        evidence_ledger,
        tenant,
        source="fixed-snapshot-later",
        item="later",
        content="Atlas received a later signal that must remain outside the frozen run.",
    )
    bind_objects(object_registry, later, (atlas,), viewer)
    replay = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=initial.snapshot.scope_id,
            snapshot=initial.snapshot,
            trigger_evidence_id=trigger.evidence_id,
        ),
    )

    assert replay == initial
    assert later.evidence_id not in {
        item.evidence_id for item in retrieval.expose(tenant, viewer, replay).evidence
    }


def test_exposure_gives_an_ambiguous_person_binding_no_object_authority(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    first = register_object(
        object_registry,
        tenant,
        "Alex Kim One",
        "ambiguous-person-one",
        kind=ObjectKind.PERSON,
    )
    second = register_object(
        object_registry,
        tenant,
        "Alex Kim Two",
        "ambiguous-person-two",
        kind=ObjectKind.PERSON,
    )
    for index, item in enumerate((first, second), start=1):
        object_registry.add_alias(
            AddAliasRequest(tenant_id=tenant, object_id=item.object_id, alias="Alex Kim"),
            f"ambiguous-alias-{index}",
        )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="ambiguous-signals",
        item="alex-kim",
        content="Alex Kim reported an update.",
    )
    binding = object_registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Alex Kim", start=0, end=8),
            resolver_version="exact-v1",
            principal=viewer,
        ),
        "ambiguous-binding",
    ).binding
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("ambiguous-exposure"),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )

    assert len(context.resolved_objects) == 2
    assert context.visible_evidence[0].references[0].resolution_kind == "ambiguous"
    exposure = retrieval.expose(tenant, viewer, context)
    assert exposure.current_binding_ids == (binding.binding_id,)
    assert exposure.evidence[0].bound_object_ids == ()


def test_exposure_gives_an_unresolved_person_mention_no_object_authority(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="unresolved-person-signals",
        item="unknown-person",
        content="Unknown Person reported an update.",
    )
    binding = object_registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Unknown Person", start=0, end=14),
            resolver_version="exact-v1",
            principal=viewer,
        ),
        "unresolved-person-binding",
    ).binding

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("unresolved-person-exposure"),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    exposure = retrieval.expose(tenant, viewer, context)

    assert context.resolved_objects == ()
    assert exposure.current_binding_ids == (binding.binding_id,)
    assert exposure.evidence[0].bound_object_ids == ()


def test_answer_object_intersection_is_strict_and_source_local_is_explained(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "answer-atlas")
    legal = register_object(object_registry, tenant, "Legal", "answer-legal")
    both = commit_evidence(
        evidence_ledger,
        tenant,
        source="jira",
        item="both",
        content="Legal approved Atlas for launch.",
    )
    atlas_only = commit_evidence(
        evidence_ledger,
        tenant,
        source="email",
        item="atlas-only",
        content="Atlas launch preparation is underway.",
    )
    bind_objects(object_registry, both, (atlas, legal), viewer)
    bind_objects(object_registry, atlas_only, (atlas,), viewer)
    both_commit = remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Legal approved Atlas for launch.",
        objects=(atlas, legal),
        evidence=(both,),
        run="remember-both",
    )
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas launch preparation is underway.",
        objects=(atlas,),
        evidence=(atlas_only,),
        run="remember-atlas-only",
    )

    answer = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("answer-intersection"),
            question="What is the Atlas launch approval status?",
            object_ids=(atlas.object_id, legal.object_id),
        ),
    )
    assert tuple(item.meaning for item in answer.current_propositions) == (
        "Legal approved Atlas for launch.",
    )
    assert answer.current_propositions[0].handle.token

    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="jira",
        item="new-jira-signal",
        content="Atlas has a newly received operational signal.",
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)
    assimilation = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("source-local"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )
    expected_id = both_commit.created_proposition_ids[0]
    source_local = next(
        item
        for item in assimilation.why_retrieved
        if item.handle.kind == HandleKind.PROPOSITION
        and next(
            proposition
            for proposition in assimilation.propositions
            if proposition.handle == item.handle
        ).meaning
        == "Legal approved Atlas for launch."
    )
    assert expected_id
    assert RetrievalReason.SOURCE_LOCAL in source_local.reasons


def test_reconciliation_returns_previous_evidence_direct_target_and_successor(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "revision-atlas")
    old = commit_evidence(
        evidence_ledger,
        tenant,
        source="roadmap",
        item="atlas-date",
        revision="r1",
        order=1,
        content="Atlas launches August 9.",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    new = commit_evidence(
        evidence_ledger,
        tenant,
        source="roadmap",
        item="atlas-date",
        revision="r2",
        order=2,
        predecessor="r1",
        content="Atlas launches August 16.",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    bind_objects(object_registry, old, (atlas,), viewer)
    bind_objects(object_registry, new, (atlas,), viewer)
    created = remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas launches August 9.",
        objects=(atlas,),
        evidence=(old,),
        run="remember-old-date",
    )
    predecessor_id = created.created_proposition_ids[0]
    replacement = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Replace(
                    target=predecessor_id,
                    expected_target_version=1,
                    meaning="Atlas launches August 16.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(new.evidence_id,),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=tenant,
            semantic_run_id=RunId("replace-date"),
            principal=viewer,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
        ),
    )

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.RECONCILIATION,
            scope_id=RunId("revision-context"),
            trigger_evidence_id=new.evidence_id,
            previous_evidence_id=old.evidence_id,
            directly_affected_proposition_ids=(predecessor_id,),
            reconciliation_coverage=ReconciliationCoverageInput(
                scope_id="revision-scope",
                pending_target_ids=(predecessor_id,),
                complete=False,
                note="The predecessor remains pending review.",
            ),
        ),
    )

    assert tuple(item.meaning for item in context.historical_predecessors) == (
        "Atlas launches August 9.",
    )
    assert tuple(item.meaning for item in context.current_propositions) == (
        "Atlas launches August 16.",
    )
    historical = context.historical_predecessors[0]
    current = context.current_propositions[0]
    assert historical.superseded_by_handle == current.handle
    assert current.handle.token and replacement.created_proposition_ids[0]
    assert historical in context.directly_affected_propositions
    assert context.unsettled_reconciliation_coverage.pending_target_handles == (historical.handle,)
    assert context.unsettled_reconciliation_coverage.complete is False
    why = {item.handle: item for item in context.why_retrieved}
    trigger_handle = context.trigger.evidence_handle
    previous_handle = context.trigger.previous_evidence_handle
    assert trigger_handle is not None
    assert previous_handle is not None
    assert why[trigger_handle].reasons == (RetrievalReason.TRIGGER,)
    assert why[previous_handle].reasons == (RetrievalReason.PREVIOUS_REVISION,)
    assert RetrievalReason.DIRECT_TARGET in why[historical.handle].reasons
    assert RetrievalReason.PROVENANCE in why[historical.handle].reasons
    assert RetrievalReason.SUCCESSOR_HISTORY in why[historical.handle].reasons
    assert RetrievalReason.PROVENANCE in why[current.handle].reasons
    assert RetrievalReason.SUCCESSOR_HISTORY in why[current.handle].reasons
    assert {item.content for item in context.visible_evidence} >= {
        old.candidate.content,
        new.candidate.content,
    }
    atlas_handle = context.resolved_objects[0].handle
    too_small_for_closed_history = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("Atlas launch history",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
            hard_object_handles=(atlas_handle,),
            budget=RetrievalBudget(max_results=1, max_characters=20_000),
        ),
    )
    assert too_small_for_closed_history.results.propositions == ()
    assert too_small_for_closed_history.result_count == 1
    assert too_small_for_closed_history.information_needs[0].relevant_handles
    assert too_small_for_closed_history.budget_consumed.omitted_results >= 2
    assert too_small_for_closed_history.coverage_limitations.truncated is True


def test_access_filtering_precedes_ranking_and_hidden_records_do_not_interfere(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    public = principal(tenant)
    legal = principal(tenant, "legal")
    atlas = register_object(object_registry, tenant, "Atlas", "access-atlas")
    visible = commit_evidence(
        evidence_ledger,
        tenant,
        source="status",
        item="public",
        content="Atlas launch is planned.",
    )
    bind_objects(object_registry, visible, (atlas,), public)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        public,
        meaning="Atlas launch is planned.",
        objects=(atlas,),
        evidence=(visible,),
        run="remember-public",
    )
    request = BootstrapRequest(
        mode=BootstrapMode.ANSWER,
        scope_id=RunId("public-noninterference"),
        question="Atlas launch launch launch launch launch",
    )
    before = retrieval.bootstrap(tenant, public, request)

    hidden = commit_evidence(
        evidence_ledger,
        tenant,
        source="status",
        item="hidden",
        content="Atlas launch launch launch launch launch is legally blocked.",
        compartments=frozenset({"legal"}),
    )
    bind_objects(object_registry, hidden, (atlas,), legal)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        legal,
        meaning="Atlas launch launch launch launch launch is legally blocked.",
        objects=(atlas,),
        evidence=(hidden,),
        run="remember-hidden",
    )
    after = retrieval.bootstrap(tenant, public, request)

    assert after.current_propositions == before.current_propositions
    assert after.visible_evidence == before.visible_evidence
    assert after.why_retrieved == before.why_retrieved
    assert after.budget_report == before.budget_report
    assert all("blocked" not in item.content for item in after.visible_evidence)


def test_pinned_search_excludes_later_state_and_empty_object_scope_does_not_broaden(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "pinned-atlas")
    baseline = commit_evidence(
        evidence_ledger,
        tenant,
        source="baseline",
        item="atlas",
        content="Atlas has a baseline record.",
    )
    bind_objects(object_registry, baseline, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas has a baseline record.",
        objects=(atlas,),
        evidence=(baseline,),
        run="remember-baseline",
    )
    frozen = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("pinned-search"),
            question="What is known about Atlas?",
        ),
    )

    nebula = register_object(object_registry, tenant, "Nebula", "later-nebula")
    later = commit_evidence(
        evidence_ledger,
        tenant,
        source="later",
        item="nebula",
        content="Nebula has a confidential launch condition.",
    )
    bind_objects(object_registry, later, (nebula,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Nebula has a confidential launch condition.",
        objects=(nebula,),
        evidence=(later,),
        run="remember-later-nebula",
    )
    pinned = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("Nebula confidential launch condition",),
            snapshot=frozen.snapshot,
            anchors=anchors_from_contexts(frozen),
        ),
    )
    assert pinned.result_count == 0
    assert pinned.results.current_propositions == ()

    unused = register_object(object_registry, tenant, "Unused", "unused-object")
    empty_scope = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("empty-object-scope"),
            question="What is known about Unused?",
            object_ids=(unused.object_id,),
        ),
    )
    unused_handle = empty_scope.resolved_objects[0].handle
    scoped = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("Atlas baseline record",),
            snapshot=empty_scope.snapshot,
            anchors=anchors_from_contexts(empty_scope),
            hard_object_handles=(unused_handle,),
        ),
    )
    assert scoped.result_count == 0
    assert scoped.results.resolved_objects == (empty_scope.resolved_objects[0],)


def test_search_object_constraints_follow_snapshot_merge_identity(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    legacy = register_object(object_registry, tenant, "Atlas Legacy", "merge-search-legacy")
    canonical = register_object(object_registry, tenant, "Atlas", "merge-search-canonical")
    portfolio = register_object(object_registry, tenant, "Northstar", "merge-search-portfolio")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="merge-search",
        item="legacy",
        content="Atlas Legacy approved the migration window.",
    )
    bind_objects(object_registry, evidence, (legacy,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas Legacy approved the migration window.",
        objects=(legacy,),
        evidence=(evidence,),
        run="remember-merge-search",
    )
    before_merge = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("merge-search-before"),
            question="What did Atlas Legacy approve?",
            object_ids=(legacy.object_id,),
        ),
    )
    object_registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=legacy.object_id,
            target_object_id=canonical.object_id,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
        ),
        "merge-search-legacy-into-canonical",
    )
    object_registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=canonical.object_id,
            target_object_id=portfolio.object_id,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
        ),
        "merge-search-canonical-into-portfolio",
    )
    after_merge = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("merge-search-after"),
            question="What did Atlas approve?",
            object_ids=(portfolio.object_id,),
        ),
    )

    current = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("approved migration window",),
            snapshot=after_merge.snapshot,
            anchors=anchors_from_contexts(after_merge),
            hard_object_handles=(after_merge.resolved_objects[0].handle,),
        ),
    )
    historical = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("approved migration window",),
            snapshot=before_merge.snapshot,
            anchors=anchors_from_contexts(before_merge),
            hard_object_handles=(before_merge.resolved_objects[0].handle,),
        ),
    )

    assert tuple(item.meaning for item in current.results.current_propositions) == (
        "Atlas Legacy approved the migration window.",
    )
    assert {item.content for item in current.results.visible_evidence} == {
        evidence.candidate.content
    }
    assert tuple(item.canonical_name for item in current.results.resolved_objects) == ("Northstar",)
    assert historical.results.current_propositions == before_merge.current_propositions


class _UnavailableBackend:
    def freeze_generation(self, *args: object) -> CandidateBackendResult:
        raise RuntimeError("backend unavailable")


class _StaleBackend:
    def freeze_generation(self, *args: object) -> None:
        return None


@pytest.mark.parametrize(
    ("backend", "expected_omission"),
    (
        (_UnavailableBackend(), "optional candidate backend unavailable"),
        (_StaleBackend(), "optional candidate backend stale"),
    ),
)
def test_optional_candidate_failure_uses_canonical_fallback(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    backend: object,
    expected_omission: str,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "fallback-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="fallback",
        item="atlas",
        content="Atlas is canonically available.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas is canonically available.",
        objects=(atlas,),
        evidence=(evidence,),
        run="remember-fallback",
    )
    reader = PostgresRetrieval(connection_factory, candidate_backend=backend)  # type: ignore[arg-type]

    context = reader.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("canonical-fallback"),
            question="Is Atlas canonically available?",
        ),
    )
    assert tuple(item.meaning for item in context.current_propositions) == (
        "Atlas is canonically available.",
    )
    assert any(expected_omission in item for item in context.retrieval_coverage.omissions)


def test_budget_truncation_is_deterministic_and_snapshot_handles_are_enforced(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "budget-atlas")
    for index in range(4):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"budget-{index}",
            item="signal",
            content=f"Atlas signal number {index} is recorded.",
        )
        bind_objects(object_registry, evidence, (atlas,), viewer)
        remember(
            memory_ledger,
            object_registry,
            tenant,
            viewer,
            meaning=f"Atlas signal number {index} is recorded.",
            objects=(atlas,),
            evidence=(evidence,),
            run=f"remember-budget-{index}",
        )
    request = BootstrapRequest(
        mode=BootstrapMode.ANSWER,
        scope_id=RunId("deterministic-budget"),
        question="Atlas signal recorded",
        budget=RetrievalBudget(max_results=1, max_characters=20_000),
    )
    first = retrieval.bootstrap(tenant, viewer, request)
    second = retrieval.bootstrap(tenant, viewer, request)
    assert first.current_propositions == second.current_propositions
    assert first.visible_evidence == second.visible_evidence
    assert first.why_retrieved == second.why_retrieved
    assert first.budget_report == second.budget_report
    assert first.budget_report.consumed_results == 1
    assert first.budget_report.truncated is True
    assert first.retrieval_coverage.truncated is True
    assert first.budget_report.consumed_characters <= first.budget_report.max_characters

    with pytest.raises(RetrievalHandleError):
        retrieval.search(
            tenant,
            viewer,
            SearchRequest(
                questions=("Atlas",),
                snapshot=first.snapshot,
                anchors=anchors_from_contexts(first),
                hard_object_handles=(RunHandle(kind=HandleKind.OBJECT, token="not-issued"),),
            ),
        )
    with pytest.raises(RetrievalStaleSnapshot):
        retrieval.search(
            tenant,
            principal(tenant, policy_version=2),
            SearchRequest(
                questions=("Atlas",),
                snapshot=first.snapshot,
                anchors=anchors_from_contexts(first),
            ),
        )
    with pytest.raises(RetrievalStaleSnapshot):
        retrieval.search(
            tenant,
            principal(tenant, "legal"),
            SearchRequest(
                questions=("Atlas",),
                snapshot=first.snapshot,
                anchors=anchors_from_contexts(first),
            ),
        )
    with pytest.raises(RetrievalStaleSnapshot):
        retrieval.search(
            tenant,
            viewer,
            SearchRequest(
                questions=("Atlas",),
                snapshot=first.snapshot.model_copy(
                    update={"compiler_version": "unavailable-compiler-v1"}
                ),
                anchors=anchors_from_contexts(first),
            ),
        )

    old_snapshot = first.snapshot.model_copy(
        update={"compiler_version": "deterministic-query-v7", "fusion_version": "integer-rrf-v5"}
    )
    replay = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("Atlas",),
            snapshot=old_snapshot,
            anchors=anchors_from_contexts(first),
        ),
    )
    assert replay.request.snapshot.compiler_version == "deterministic-query-v7"
    assert replay.request.snapshot.fusion_version == "integer-rrf-v5"
    assert first.snapshot.fusion_version == "integer-rrf-v6"
    assert first.snapshot.compiler_version == "deterministic-query-v8"


def test_multi_question_search_returns_one_merged_context_with_per_need_mapping(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "multi-atlas")
    nebula = register_object(object_registry, tenant, "Nebula", "multi-nebula")
    atlas_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="multi",
        item="atlas",
        content="Atlas is approved.",
    )
    nebula_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="multi",
        item="nebula",
        content="Maya owns Nebula.",
    )
    bind_objects(object_registry, atlas_evidence, (atlas,), viewer)
    bind_objects(object_registry, nebula_evidence, (nebula,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas is approved.",
        objects=(atlas,),
        evidence=(atlas_evidence,),
        run="multi-atlas-memory",
    )
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Maya owns Nebula.",
        objects=(nebula,),
        evidence=(nebula_evidence,),
        run="multi-nebula-memory",
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("multi-search"),
            question="Atlas",
        ),
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("Is Atlas approved?", "Who owns Nebula?"),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )

    assert {item.meaning for item in result.results.propositions} == {
        "Atlas is approved.",
        "Maya owns Nebula.",
    }
    assert tuple(item.question for item in result.information_needs) == result.request.questions
    meanings_by_handle = {item.handle: item.meaning for item in result.results.propositions}
    first_meanings = {
        meanings_by_handle[handle]
        for handle in result.information_needs[0].relevant_handles
        if handle in meanings_by_handle
    }
    second_meanings = {
        meanings_by_handle[handle]
        for handle in result.information_needs[1].relevant_handles
        if handle in meanings_by_handle
    }
    assert first_meanings == {"Atlas is approved."}
    assert second_meanings == {"Maya owns Nebula."}


def test_semantic_search_issues_one_evidence_floor_per_information_need(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = commit_evidence(
        evidence_ledger,
        tenant,
        source="semantic-floor",
        item="atlas",
        content="Atlas compliance approval was delayed by legal review.",
    )
    nebula = commit_evidence(
        evidence_ledger,
        tenant,
        source="semantic-floor",
        item="nebula",
        content="Nebula launch capacity depends on the Atlas migration.",
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="semantic-floor",
        item="trigger",
        content="A new planning review began.",
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("semantic-evidence-floor"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=(
                "Why was Atlas compliance approval delayed?",
                "What does Nebula launch capacity depend on?",
            ),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
            budget=RetrievalBudget(max_results=2, max_characters=2_000),
        ),
    )
    exposed = retrieval.expose(tenant, viewer, result.results)
    canonical_by_handle = {item.handle: item.evidence_id for item in exposed.evidence}

    evidence_by_need = tuple(
        {
            canonical_by_handle[handle]
            for handle in need.relevant_handles
            if handle in canonical_by_handle
        }
        for need in result.information_needs
    )
    assert atlas.evidence_id in evidence_by_need[0]
    assert nebula.evidence_id in evidence_by_need[1]
    assert {item.evidence_id for item in exposed.evidence} == {
        atlas.evidence_id,
        nebula.evidence_id,
    }


def test_semantic_search_records_when_selected_evidence_hits_character_bound(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    commit_evidence(
        evidence_ledger,
        tenant,
        source="semantic-character-bound",
        item="history",
        content="Atlas compliance constraint " + "requires detailed review " * 40,
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="semantic-character-bound",
        item="trigger",
        content="Review Atlas now.",
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("semantic-character-omission"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("What Atlas compliance constraint requires detailed review?",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
            budget=RetrievalBudget(max_results=1, max_characters=256),
        ),
    )

    assert all("requires detailed review" not in item.content for item in result.results.evidence)
    assert "selected_evidence_omitted_by_character_budget" in (
        result.information_needs[0].coverage.omissions
    )
    assert result.information_needs[0].coverage.truncated is True


@pytest.mark.parametrize(
    "question",
    (
        "Compare Project Alder and Birch approval durations.",
        "Compare Project Alder and Project Birch approval durations.",
        "Compare Projects Alder and Birch approval durations.",
    ),
)
def test_name_matches_do_not_exclude_other_comparison_records(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    question: str,
) -> None:
    public = principal(tenant)
    alder = register_object(object_registry, tenant, "Project Alder", "scope-alder")
    birch = register_object(object_registry, tenant, "Project Birch", "scope-birch")
    rows = []
    for name, obj in (("Alder", alder), ("Birch", birch)):
        item = commit_evidence(
            evidence_ledger,
            tenant,
            source="reviews",
            item=name,
            content=f"Project {name} approval durations were 4 days.",
        )
        bind_objects(object_registry, item, (obj,), public)
        rows.append(item)
    private = commit_evidence(
        evidence_ledger,
        tenant,
        source="reviews-private",
        item="hidden",
        content="Project Birch approval durations were 99 days.",
        compartments=frozenset({"legal"}),
    )
    bind_objects(object_registry, private, (birch,), principal(tenant, "legal"))
    context = retrieval.bootstrap(
        tenant,
        public,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("comparison-scope"),
            question="Project Alder",
        ),
    )
    request = SearchRequest(
        questions=(question,),
        snapshot=context.snapshot,
        anchors=anchors_from_contexts(context),
        budget=RetrievalBudget(max_results=20, max_characters=20000),
    )
    result = retrieval.search(tenant, public, request)
    assert {e.content for e in result.results.visible_evidence} == {
        e.candidate.content for e in rows
    }
    alder_handle = next(
        obj.handle for obj in context.resolved_objects if obj.canonical_name == "Project Alder"
    )
    scoped = retrieval.search(
        tenant, public, request.model_copy(update={"hard_object_handles": (alder_handle,)})
    )
    assert {e.content for e in scoped.results.visible_evidence} == {rows[0].candidate.content}
    assert retrieval.search(tenant, public, request) == result
