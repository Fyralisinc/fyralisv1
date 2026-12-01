from collections.abc import Callable

import pytest
from psycopg import Connection

from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunId,
    TenantId,
)
from fyralis.memory import MemoryEditBatch, MemoryLedger, MemoryRunContext, Replace
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    CandidateBackendResult,
    CandidateBackendSnapshot,
    ContextBundle,
    PostgresRetrieval,
    PropositionCandidateHit,
    RetrievalBudget,
    RetrievalReason,
    RetrievalSnapshot,
    SearchRequest,
    WhyRetrieved,
    anchors_from_contexts,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
    remember,
)


def _proposition_reason(context: ContextBundle, meaning: str) -> WhyRetrieved:
    proposition = next(item for item in context.propositions if item.meaning == meaning)
    return next(item for item in context.why_retrieved if item.handle == proposition.handle)


def test_lexical_pathway_selects_token_overlap_and_reports_the_reason(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "lexical-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="lexical-source",
        item="zephyr",
        content="Atlas reached the zephyr milestone.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas reached the zephyr milestone.",
        objects=(atlas,),
        evidence=(evidence,),
        run="remember-lexical",
    )

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("lexical-pathway"),
            question="zephyr",
        ),
    )

    assert tuple(item.meaning for item in context.current_propositions) == (
        "Atlas reached the zephyr milestone.",
    )
    assert _proposition_reason(context, "Atlas reached the zephyr milestone.").reasons == (
        RetrievalReason.LEXICAL,
    )


def test_long_assimilation_bootstrap_keeps_triggers_and_discloses_bounded_lexical_selection(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    filler = " ".join(
        f"topic{chr(first)}{chr(second)}" for first in range(97, 105) for second in range(97, 105)
    )
    first = commit_evidence(
        evidence_ledger,
        tenant,
        source="bounded-bootstrap-source",
        item="first",
        content=f"EarlyProject {filler}",
    )
    second = commit_evidence(
        evidence_ledger,
        tenant,
        source="bounded-bootstrap-source",
        item="second",
        content="LateProject has a separate decision.",
    )

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("bounded-long-assimilation"),
            trigger_evidence_ids=(first.evidence_id, second.evidence_id),
        ),
    )

    assert {item.content for item in context.visible_evidence} >= {
        first.candidate.content,
        second.candidate.content,
    }
    assert (
        "automatic lexical bootstrap selected a bounded subset of source terms"
        in context.retrieval_coverage.omissions
    )


def test_object_intersection_requires_every_requested_object_and_reports_the_reason(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "intersection-atlas")
    legal = register_object(object_registry, tenant, "Legal", "intersection-legal")
    both = commit_evidence(
        evidence_ledger,
        tenant,
        source="intersection-source",
        item="both",
        content="Legal approved Atlas.",
    )
    atlas_only = commit_evidence(
        evidence_ledger,
        tenant,
        source="intersection-source",
        item="atlas-only",
        content="Atlas planning continues.",
    )
    bind_objects(object_registry, both, (atlas, legal), viewer)
    bind_objects(object_registry, atlas_only, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Legal approved Atlas.",
        objects=(atlas, legal),
        evidence=(both,),
        run="remember-intersection-both",
    )
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas planning continues.",
        objects=(atlas,),
        evidence=(atlas_only,),
        run="remember-intersection-atlas",
    )

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("object-intersection-pathway"),
            question="xylophone",
            object_ids=(atlas.object_id, legal.object_id),
        ),
    )

    assert tuple(item.meaning for item in context.current_propositions) == (
        "Legal approved Atlas.",
    )
    assert _proposition_reason(context, "Legal approved Atlas.").reasons == (
        RetrievalReason.OBJECT_INTERSECTION,
    )
    assert {item.content for item in context.visible_evidence} == {both.candidate.content}


def test_object_pathway_caps_posting_work_and_reports_older_candidate_omission(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "bounded-posting-atlas")
    for ordinal in range(81):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="bounded-posting-source",
            item=f"item-{ordinal:03d}",
            content=f"Atlas routine record {ordinal:03d}.",
        )
        bind_objects(object_registry, evidence, (atlas,), viewer)

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("bounded-posting-window"),
            question="xylophone",
            object_ids=(atlas.object_id,),
            budget=RetrievalBudget(max_results=1, max_characters=20_000),
        ),
    )

    assert {item.content for item in context.visible_evidence} == {"Atlas routine record 080."}
    assert "bounded Object posting window omitted older candidates" in (
        context.retrieval_coverage.omissions
    )


def test_object_intersection_anchors_on_rare_group_before_common_window(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    common = register_object(object_registry, tenant, "Common", "rare-anchor-common")
    rare = register_object(object_registry, tenant, "Rare", "rare-anchor-rare")
    target = commit_evidence(
        evidence_ledger,
        tenant,
        source="rare-anchor-source",
        item="target",
        content="The older record is the only Common and Rare match.",
    )
    bind_objects(object_registry, target, (common, rare), viewer)
    for ordinal in range(81):
        distractor = commit_evidence(
            evidence_ledger,
            tenant,
            source="rare-anchor-source",
            item=f"distractor-{ordinal:03d}",
            content=f"A newer Common-only record {ordinal:03d}.",
        )
        bind_objects(object_registry, distractor, (common,), viewer)

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("rare-object-anchor"),
            question="xylophone",
            object_ids=(common.object_id, rare.object_id),
            budget=RetrievalBudget(max_results=1, max_characters=20_000),
        ),
    )

    assert {item.content for item in context.visible_evidence} == {target.candidate.content}
    assert "bounded Object posting window omitted older candidates" in (
        context.retrieval_coverage.omissions
    )


def test_source_local_pathway_uses_the_source_instance_without_text_or_object_overlap(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "source-local-atlas")
    basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="shared-source",
        item="prior",
        content="Atlas is approved.",
    )
    bind_objects(object_registry, basis, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas is approved.",
        objects=(atlas,),
        evidence=(basis,),
        run="remember-source-local",
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="shared-source",
        item="unbound-trigger",
        content="Quasar transmission arrived.",
    )

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("source-local-pathway"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )

    assert tuple(item.meaning for item in context.current_propositions) == ("Atlas is approved.",)
    assert _proposition_reason(context, "Atlas is approved.").reasons == (
        RetrievalReason.SOURCE_LOCAL,
    )
    assert "trigger Evidence has no resolved Object binding at the frozen cutoff" in (
        context.retrieval_coverage.omissions
    )


def test_recent_evidence_pathway_uses_recency_as_the_equal_score_tiebreaker(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    older = commit_evidence(
        evidence_ledger,
        tenant,
        source="recent-older",
        item="signal",
        content="Zephyr launch signal alpha.",
    )
    newer = commit_evidence(
        evidence_ledger,
        tenant,
        source="recent-newer",
        item="signal",
        content="Zephyr launch signal beta.",
    )

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("recent-evidence-pathway"),
            question="zephyr launch signal",
            budget=RetrievalBudget(max_results=1, max_characters=20_000),
        ),
    )

    assert {item.content for item in context.visible_evidence} == {newer.candidate.content}
    assert older.candidate.content not in {item.content for item in context.visible_evidence}
    assert context.counterevidence_candidates == ()
    assert len(context.evidence_candidates) == 1
    candidate = context.evidence_candidates[0]
    why = next(item for item in context.why_retrieved if item.handle == candidate)
    assert why.reasons == (
        RetrievalReason.LEXICAL,
        RetrievalReason.RECENT_EVIDENCE,
    )
    assert context.budget_report.omitted_results == 1


def test_multi_question_search_preserves_a_low_volume_need_under_shared_budget(
    retrieval: PostgresRetrieval,
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    high_volume = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            source="fair-search-high-volume",
            item=f"candidate-{ordinal:02d}",
            content=f"Alpha saturation candidate {ordinal:02d}.",
        )
        for ordinal in range(25)
    )
    low_volume = commit_evidence(
        evidence_ledger,
        tenant,
        source="fair-search-low-volume",
        item="singleton",
        content="Zephyr singleton candidate.",
    )
    bootstrap = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("multi-question-fair-search"),
            question="xylophone",
        ),
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("alpha", "zephyr"),
            snapshot=bootstrap.snapshot,
            anchors=anchors_from_contexts(bootstrap),
            budget=RetrievalBudget(max_results=2, max_characters=20_000),
        ),
    )

    returned_contents = {item.content for item in result.results.visible_evidence}
    low_volume_handle = next(
        item.handle
        for item in result.results.visible_evidence
        if item.content == low_volume.candidate.content
    )
    assert low_volume.candidate.content in returned_contents
    assert len(returned_contents & {item.candidate.content for item in high_volume}) == 1
    assert result.information_needs[1].relevant_handles == (low_volume_handle,)
    assert result.budget_consumed.consumed_results == 2


class _ExactCandidateBackend:
    def __init__(
        self,
        proposition_ids: tuple[PropositionId, ...],
        evidence_ids: tuple[EvidenceId, ...],
    ) -> None:
        self._proposition_ids = proposition_ids
        self._evidence_ids = evidence_ids

    def freeze_generation(
        self,
        tenant_id: TenantId,
        snapshot: RetrievalSnapshot,
    ) -> CandidateBackendSnapshot:
        del tenant_id
        return CandidateBackendSnapshot(
            generation_id="exact-pathway-generation",
            model_id="exact-pathway-model",
            model_digest="0" * 64,
            dimensions=512,
            indexed_semantic_version=snapshot.semantic_cutoff_version,
            indexed_evidence_sequence=snapshot.evidence_cutoff_sequence,
        )

    def search_candidates(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        query: str,
        snapshot: RetrievalSnapshot,
        *,
        include_historical: bool,
        required_object_ids: tuple[ObjectId, ...],
        max_candidates: int,
    ) -> CandidateBackendResult:
        del tenant_id, principal, query, include_historical, required_object_ids
        return CandidateBackendResult(
            generation_id="exact-pathway-generation",
            model_id="exact-pathway-model",
            model_digest="0" * 64,
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            semantic_cutoff_version=snapshot.semantic_cutoff_version,
            proposition_hits=tuple(
                PropositionCandidateHit(
                    proposition_id=proposition_id,
                    rank=rank,
                    similarity=1.0 - rank / 100,
                )
                for rank, proposition_id in enumerate(
                    self._proposition_ids[:max_candidates], start=1
                )
            ),
            evidence_ids=self._evidence_ids,
        )


class _NeedPartitionedCandidateBackend(_ExactCandidateBackend):
    def search_candidates(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        query: str,
        snapshot: RetrievalSnapshot,
        *,
        include_historical: bool,
        required_object_ids: tuple[ObjectId, ...],
        max_candidates: int,
    ) -> CandidateBackendResult:
        propositions = self._proposition_ids if "firstlanequartz" in query else ()
        evidence = self._evidence_ids if "secondlaneopal" in query else ()
        backend = _ExactCandidateBackend(propositions, evidence)
        return backend.search_candidates(
            tenant_id,
            principal,
            query,
            snapshot,
            include_historical=include_historical,
            required_object_ids=required_object_ids,
            max_candidates=max_candidates,
        )


class _MixedHistoryCandidateBackend(_ExactCandidateBackend):
    def __init__(
        self,
        historical_candidate: PropositionId,
        current_candidate: PropositionId,
    ) -> None:
        super().__init__((), ())
        self._historical_candidate = historical_candidate
        self._current_candidate = current_candidate
        self.calls: list[tuple[str, bool]] = []

    def search_candidates(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        query: str,
        snapshot: RetrievalSnapshot,
        *,
        include_historical: bool,
        required_object_ids: tuple[ObjectId, ...],
        max_candidates: int,
    ) -> CandidateBackendResult:
        self.calls.append((query, include_historical))
        proposition_ids = (
            (self._historical_candidate,)
            if "firstlanequartz" in query
            else ((self._current_candidate,) if "secondlaneopal" in query else ())
        )
        return _ExactCandidateBackend(proposition_ids, ()).search_candidates(
            tenant_id,
            principal,
            query,
            snapshot,
            include_historical=include_historical,
            required_object_ids=required_object_ids,
            max_candidates=max_candidates,
        )


@pytest.mark.parametrize(
    ("max_results", "expected_meanings", "truncated"),
    (
        (
            2,
            frozenset({"Atlas is on the current plan.", "Beacon is currently green."}),
            True,
        ),
        (
            3,
            frozenset(
                {
                    "Atlas was on the legacy plan.",
                    "Atlas is on the current plan.",
                    "Beacon is currently green.",
                }
            ),
            True,
        ),
    ),
)
def test_history_expansion_is_need_local_and_cannot_starve_another_need(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    max_results: int,
    expected_meanings: frozenset[str],
    truncated: bool,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "mixed-history-atlas")
    beacon = register_object(object_registry, tenant, "Beacon", "mixed-history-beacon")

    def replace_lineage(
        *,
        object_name: str,
        object_id: ObjectId,
        source: str,
        old_meaning: str,
        current_meaning: str,
    ) -> PropositionId:
        old = commit_evidence(
            evidence_ledger,
            tenant,
            source=source,
            item="plan",
            revision="r1",
            order=1,
            content=old_meaning,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
        current = commit_evidence(
            evidence_ledger,
            tenant,
            source=source,
            item="plan",
            revision="r2",
            order=2,
            predecessor="r1",
            content=current_meaning,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
        object_ = atlas if object_name == "Atlas" else beacon
        bind_objects(object_registry, old, (object_,), viewer)
        bind_objects(object_registry, current, (object_,), viewer)
        remembered = remember(
            memory_ledger,
            object_registry,
            tenant,
            viewer,
            meaning=old_meaning,
            objects=(object_,),
            evidence=(old,),
            run=f"mixed-history-remember-{object_name.casefold()}",
        )
        predecessor_id = remembered.created_proposition_ids[0]
        replaced = memory_ledger.apply(
            MemoryEditBatch(
                edits=(
                    Replace(
                        target=predecessor_id,
                        expected_target_version=1,
                        meaning=current_meaning,
                        object_ids=(object_id,),
                        basis_evidence_ids=(current.evidence_id,),
                    ),
                )
            ),
            MemoryRunContext(
                tenant_id=tenant,
                semantic_run_id=RunId(f"mixed-history-replace-{object_name.casefold()}"),
                principal=viewer,
                expected_object_registry_version=object_registry.object_registry_version(tenant),
            ),
        )
        return replaced.created_proposition_ids[0]

    atlas_current = replace_lineage(
        object_name="Atlas",
        object_id=atlas.object_id,
        source="mixed-history-a-source",
        old_meaning="Atlas was on the legacy plan.",
        current_meaning="Atlas is on the current plan.",
    )
    beacon_current = replace_lineage(
        object_name="Beacon",
        object_id=beacon.object_id,
        source="mixed-history-b-source",
        old_meaning="Beacon was previously red.",
        current_meaning="Beacon is currently green.",
    )
    backend = _MixedHistoryCandidateBackend(atlas_current, beacon_current)
    retrieval = PostgresRetrieval(connection_factory, candidate_backend=backend)
    bootstrap = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId(f"mixed-history-bootstrap-{max_results}"),
            question="firstlanequartz",
        ),
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=(
                "Show history according to mixed-history-a-source firstlanequartz",
                "secondlaneopal",
            ),
            snapshot=bootstrap.snapshot,
            anchors=anchors_from_contexts(bootstrap),
            budget=RetrievalBudget(max_results=max_results, max_characters=20_000),
        ),
    )

    returned = {item.meaning: item.handle for item in result.results.propositions}
    assert set(returned) == expected_meanings
    assert "Beacon was previously red." not in returned
    assert result.information_needs[1].relevant_handles == (returned["Beacon is currently green."],)
    assert result.budget_consumed.truncated is truncated
    assert (result.budget_consumed.omitted_results > 0) is truncated
    assert result.information_needs[0].coverage.truncated is truncated
    assert "deterministic result budget omitted lower-ranked candidates" in (
        result.coverage_limitations.omissions
    )
    search_calls = backend.calls[-2:]
    assert search_calls[0][1] is True
    assert search_calls[1][1] is False


def test_multi_need_fairness_crosses_proposition_and_evidence_domains(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "cross-domain-fair-atlas")
    proposition_ids: list[PropositionId] = []
    for ordinal in range(2):
        basis = commit_evidence(
            evidence_ledger,
            tenant,
            source="cross-domain-proposition-source",
            item=f"basis-{ordinal}",
            content=f"Atlas canonical candidate {ordinal}.",
        )
        bind_objects(object_registry, basis, (atlas,), viewer)
        commit = remember(
            memory_ledger,
            object_registry,
            tenant,
            viewer,
            meaning=basis.candidate.content,
            objects=(atlas,),
            evidence=(basis,),
            run=f"cross-domain-remember-{ordinal}",
        )
        proposition_ids.extend(commit.created_proposition_ids)
    evidence_candidate = commit_evidence(
        evidence_ledger,
        tenant,
        source="cross-domain-evidence-source",
        item="candidate",
        content="Standalone candidate for the second information need.",
    )
    retrieval = PostgresRetrieval(
        connection_factory,
        candidate_backend=_NeedPartitionedCandidateBackend(
            tuple(proposition_ids),
            (evidence_candidate.evidence_id,),
        ),
    )
    bootstrap = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("cross-domain-fair-search"),
            question="unmatchedbootstrapterm",
        ),
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=("firstlanequartz", "secondlaneopal"),
            snapshot=bootstrap.snapshot,
            anchors=anchors_from_contexts(bootstrap),
            budget=RetrievalBudget(max_results=2, max_characters=20_000),
        ),
    )

    assert len(result.results.propositions) == 1
    assert len(result.results.evidence_candidates) == 1
    evidence_handle = result.results.evidence_candidates[0]
    assert result.information_needs[1].relevant_handles == (evidence_handle,)
    assert result.result_count == 2
    assert result.budget_consumed.consumed_results == 2
    assert tuple(
        (item.lane.value, item.selected_results) for item in result.budget_consumed.lane_reports
    ) == (("proposition", 1), ("evidence", 1))


def test_exact_evidence_survives_a_full_proposition_candidate_budget(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    target = commit_evidence(
        evidence_ledger,
        tenant,
        source="exact-budget-target",
        item="target",
        content="Public exact access-control target.",
    )
    proposition_ids: list[PropositionId] = []
    for ordinal in range(20):
        name = f"Candidate{ordinal:02d}"
        object_ = register_object(
            object_registry,
            tenant,
            name,
            f"exact-budget-object-{ordinal:02d}",
        )
        basis = commit_evidence(
            evidence_ledger,
            tenant,
            source="exact-budget-candidates",
            item=f"candidate-{ordinal:02d}",
            content=f"{name} has a canonical candidate record.",
        )
        bind_objects(object_registry, basis, (object_,), viewer)
        commit = remember(
            memory_ledger,
            object_registry,
            tenant,
            viewer,
            meaning=basis.candidate.content,
            objects=(object_,),
            evidence=(basis,),
            run=f"exact-budget-remember-{ordinal:02d}",
        )
        proposition_ids.extend(commit.created_proposition_ids)

    retrieval = PostgresRetrieval(
        connection_factory,
        candidate_backend=_ExactCandidateBackend(tuple(proposition_ids), ()),
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("exact-evidence-full-budget"),
            trigger_evidence_id=target.evidence_id,
            budget=RetrievalBudget(max_results=20, max_characters=100_000),
        ),
    )
    target_handle = next(
        item.handle for item in context.visible_evidence if item.content == target.candidate.content
    )

    result = retrieval.search(
        tenant,
        viewer,
        SearchRequest(
            questions=(f"Explain {target_handle}",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
            budget=RetrievalBudget(max_results=20, max_characters=100_000),
        ),
    )

    assert target_handle in result.information_needs[0].relevant_handles
    assert target.candidate.content in {item.content for item in result.results.visible_evidence}
    assert result.budget_consumed.consumed_results == 20


def test_optional_acceleration_rehydrates_visible_candidates_and_ignores_hidden_hits(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    public = principal(tenant)
    legal = principal(tenant, "legal")
    atlas = register_object(object_registry, tenant, "Atlas", "acceleration-atlas")
    visible_basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="acceleration-visible",
        item="basis",
        content="Atlas has a visible canonical record.",
    )
    visible_candidate = commit_evidence(
        evidence_ledger,
        tenant,
        source="acceleration-visible",
        item="candidate",
        content="Atlas has a visible unlinked candidate.",
    )
    hidden_basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="acceleration-hidden",
        item="basis",
        content="Atlas has a hidden canonical record.",
        compartments=frozenset({"legal"}),
    )
    hidden_candidate = commit_evidence(
        evidence_ledger,
        tenant,
        source="acceleration-hidden",
        item="candidate",
        content="Atlas has a hidden unlinked candidate.",
        compartments=frozenset({"legal"}),
    )
    for item in (visible_basis, visible_candidate):
        bind_objects(object_registry, item, (atlas,), public)
    for item in (hidden_basis, hidden_candidate):
        bind_objects(object_registry, item, (atlas,), legal)
    visible_commit = remember(
        memory_ledger,
        object_registry,
        tenant,
        public,
        meaning="Atlas has a visible canonical record.",
        objects=(atlas,),
        evidence=(visible_basis,),
        run="remember-acceleration-visible",
    )
    hidden_commit = remember(
        memory_ledger,
        object_registry,
        tenant,
        legal,
        meaning="Atlas has a hidden canonical record.",
        objects=(atlas,),
        evidence=(hidden_basis,),
        run="remember-acceleration-hidden",
    )
    backend = _ExactCandidateBackend(
        (
            visible_commit.created_proposition_ids[0],
            hidden_commit.created_proposition_ids[0],
        ),
        (visible_candidate.evidence_id, hidden_candidate.evidence_id),
    )
    retrieval = PostgresRetrieval(connection_factory, candidate_backend=backend)

    context = retrieval.bootstrap(
        tenant,
        public,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("optional-acceleration-pathway"),
            question="xylophone",
        ),
    )

    assert tuple(item.meaning for item in context.current_propositions) == (
        "Atlas has a visible canonical record.",
    )
    assert _proposition_reason(context, "Atlas has a visible canonical record.").reasons == (
        RetrievalReason.OPTIONAL_ACCELERATION,
    )
    assert context.counterevidence_candidates == ()
    candidate = context.evidence_candidates[0]
    candidate_why = next(item for item in context.why_retrieved if item.handle == candidate)
    assert candidate_why.reasons == (
        RetrievalReason.OPTIONAL_ACCELERATION,
        RetrievalReason.RECENT_EVIDENCE,
    )
    assert {item.content for item in context.visible_evidence} == {
        visible_basis.candidate.content,
        visible_candidate.candidate.content,
    }
    assert context.retrieval_coverage.omissions == ()
