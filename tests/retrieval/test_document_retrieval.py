import hashlib
from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from psycopg import Connection
from pydantic import ValidationError

from fyralis.connectors import normalize_document
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    EntitlementCapability,
    PriorDocumentSection,
)
from fyralis.foundation import (
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.retrieval import (
    EMBEDDING_DIMENSIONS,
    BootstrapMode,
    BootstrapRequest,
    ContextBundle,
    PostgresEmbeddingIndex,
    PostgresRetrieval,
    RetrievalBudget,
    RetrievalReason,
    RetrievalStaleSnapshot,
    SearchRequest,
    anchors_from_contexts,
)
from tests.support.retrieval_document_retrieval import (
    _entitlement,
    _ledger,
    _occurrence,
    _principal,
)


class _DocumentVisibilityEmbedding:
    model_id = "document-visibility-test-v1"
    model_digest = hashlib.sha256(b"document-visibility-test-v1:512").hexdigest()
    dimensions = EMBEDDING_DIMENSIONS

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        return tuple(self._vector(text) for text in texts)

    def _vector(self, text: str) -> tuple[float, ...]:
        normalized = text.casefold()
        if "revoked closest" in normalized:
            head = (1.0, 0.0)
        elif "visible fallback" in normalized:
            head = (0.9, 0.1)
        else:
            head = (0.0, 1.0)
        return (*head, *((0.0,) * (self.dimensions - len(head))))


def _section_blocks(*sections: tuple[str, str]) -> tuple[DocumentBlock, ...]:
    blocks: list[DocumentBlock] = []
    for ordinal, (heading, body) in enumerate(sections, start=1):
        blocks.extend(
            (
                DocumentBlock(
                    kind=DocumentBlockKind.HEADING,
                    text=heading,
                    heading_level=1,
                    native_block_id=f"heading-{ordinal}",
                ),
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text=body,
                    native_block_id=f"body-{ordinal}",
                ),
            )
        )
    return tuple(blocks)


def _prior_sections(manifest: object) -> tuple[PriorDocumentSection, ...]:
    return tuple(
        PriorDocumentSection(
            section_key=section.section_key,
            ordinal=section.ordinal,
            heading_path=section.heading_path,
            content_digest=section.content_digest,
            native_block_ids=section.native_block_ids,
            evidence_id=section.evidence_id,
        )
        for section in manifest.sections  # type: ignore[attr-defined]
    )


def test_exact_document_read_returns_all_frozen_sections_without_topical_padding(
    connection_factory, tenant
):
    from fyralis.retrieval import RetrievalNotFound

    ledger = _ledger(connection_factory, tenant)
    manifest = ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="meeting-23",
                blocks=_section_blocks(
                    ("Stipends", "The wellness stipend starts July 1."),
                    ("Migration", "Move approved vacation dates into Vacation Tracker."),
                    ("Product", "Launch images remain unfinished."),
                    ("Closing", "Thanks everyone."),
                ),
            )
        ),
        "meeting-r1",
    )
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="unrelated",
                blocks=_section_blocks(
                    ("Stipends", "Bond-market stipend commentary unrelated to HR.")
                ),
            )
        ),
        "unrelated-r1",
    )
    retrieval = PostgresRetrieval(connection_factory)
    reader = _principal(tenant, "reader")
    context = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("exact-meeting"),
            question="stipends",
        ),
    )
    request = SearchRequest(
        questions=("read https://docs.example/meeting-23",),
        snapshot=context.snapshot,
        anchors=anchors_from_contexts(context),
    )
    found = retrieval.search(tenant, reader, request)
    expected = {item.evidence_id for item in manifest.inserted_evidence}
    exposure = retrieval.expose(tenant, reader, found.results)
    assert {item.evidence_id for item in exposure.evidence} == expected
    from fyralis.retrieval import RetrievalBudget

    bounded = retrieval.search(
        tenant,
        reader,
        request.model_copy(
            update={
                "questions": ("read https://docs.example/meeting-23 about Vacation Tracker",),
                "budget": RetrievalBudget(max_results=1, max_characters=1000),
            }
        ),
    )
    bounded_exposure = retrieval.expose(tenant, reader, bounded.results)
    assert len(bounded_exposure.evidence) == 1
    assert "Vacation Tracker" in bounded.results.visible_evidence[0].content
    assert bounded.results.budget_report.consumed_characters <= 1000
    assert bounded.results.budget_report.truncated
    section = manifest.inserted_evidence[0]
    section_only = retrieval.search(
        tenant,
        reader,
        request.model_copy(
            update={
                "questions": (f"read {section.candidate.source_locator}",),
            }
        ),
    )
    assert {
        e.evidence_id for e in retrieval.expose(tenant, reader, section_only.results).evidence
    } == {
        section.evidence_id,
    }
    outsider = _principal(tenant, "outsider")
    hidden = retrieval.bootstrap(
        tenant,
        outsider,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("hidden-meeting"),
            question="stipends",
        ),
    )
    with pytest.raises(RetrievalNotFound):
        retrieval.search(
            tenant,
            outsider,
            request.model_copy(
                update={
                    "snapshot": hidden.snapshot,
                    "anchors": anchors_from_contexts(hidden),
                }
            ),
        )


def test_document_retrieval_is_active_acl_bound_and_hydrates_section_metadata(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement("reader"))),
        "document-annual-plan-r1",
    )
    retrieval = PostgresRetrieval(connection_factory)
    reader = _principal(tenant, "reader")

    context = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-annual-plan"),
            question="What is the Quasar operating budget?",
        ),
    )

    assert len(context.visible_evidence) == 1
    evidence = context.visible_evidence[0]
    assert evidence.document_key == "annual-plan"
    assert evidence.document_title == "Annual Plan"
    assert evidence.document_revision_key == "r1"
    assert evidence.section_ordinal == 1
    assert evidence.heading_path == ("Finance",)
    assert context.snapshot.document_catalog_version == 1
    assert context.snapshot.document_entitlement_version == 1

    with pytest.raises(ValidationError, match="snapshot and coverage cutoffs"):
        ContextBundle(
            **{
                **context.__dict__,
                "retrieval_coverage": context.retrieval_coverage.model_copy(
                    update={"document_entitlement_version": 0}
                ),
            }
        )

    title_match = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-annual-plan-title"),
            question="What does the Annual Plan say?",
        ),
    )
    assert tuple(item.document_title for item in title_match.visible_evidence) == ("Annual Plan",)

    outsider = retrieval.bootstrap(
        tenant,
        _principal(tenant, "outsider"),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-annual-plan-outsider"),
            question="What is the Quasar operating budget?",
        ),
    )
    assert outsider.visible_evidence == ()


def test_document_title_match_returns_one_representative_section_without_fanout(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    sections = tuple(
        (f"Reference Area {ordinal}", f"Routine archived material number {ordinal}.")
        for ordinal in range(1, 9)
    )
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="atlas-operations-manual",
                title="Atlas Operations Manual",
                blocks=_section_blocks(*sections),
            )
        ),
        "document-atlas-operations-manual-r1",
    )

    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        _principal(tenant, "reader"),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-atlas-operations-title"),
            question="What does the Atlas Operations Manual say?",
        ),
    )

    assert tuple(item.section_ordinal for item in context.visible_evidence) == (1,)
    assert context.retrieval_coverage.omissions == (
        "document title navigation returned one representative section",
    )
    assert not context.retrieval_coverage.truncated


def test_content_matches_suppress_title_navigation_and_keep_distinct_relevant_sections(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="lyra-launch-dossier",
                title="Lyra Launch Dossier",
                blocks=_section_blocks(
                    ("Background", "Routine archived observations."),
                    ("Timeline", "Routine scheduling notes."),
                    ("Capital Authorization", "Lyra authorization is 18.4 million dollars."),
                    ("Dependencies", "Routine dependency notes."),
                    ("Production Cutover", "Lyra cutover is 17 November 2027."),
                    ("Appendix", "Routine archived references."),
                ),
            )
        ),
        "document-lyra-launch-dossier-r1",
    )

    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        _principal(tenant, "reader"),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-lyra-launch-details"),
            question=(
                "According to the Lyra Launch Dossier, what are the Lyra authorization and "
                "cutover details?"
            ),
        ),
    )

    assert {item.section_ordinal for item in context.visible_evidence} == {3, 4, 5}
    seed_ordinals = {
        item.section_ordinal
        for item in context.visible_evidence
        if RetrievalReason.DOCUMENT_NEIGHBOR
        not in next(why.reasons for why in context.why_retrieved if why.handle == item.handle)
    }
    assert seed_ordinals == {3, 5}
    assert "document title navigation returned one representative section" not in (
        context.retrieval_coverage.omissions
    )


def test_late_long_document_match_expands_neighbors_within_existing_document_budgets(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    sections = tuple(
        (
            (
                "Zephyr Rollback Authentication",
                "The Zephyr rollback authentication phrase is MINT-EMBER-731. "
                + ("target context " * 200),
            )
            if ordinal == 87
            else (
                f"Reference Segment {ordinal:03d}",
                f"Routine archived observations for segment {ordinal}. "
                + ("neutral background " * 180),
            )
        )
        for ordinal in range(1, 121)
    )
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="orion-continuity-handbook",
                title="Orion Continuity Handbook",
                blocks=_section_blocks(*sections),
            )
        ),
        "document-orion-continuity-handbook-r1",
    )

    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        _principal(tenant, "reader"),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-orion-zephyr-phrase"),
            question=(
                "According to the Orion Continuity Handbook, what is the Zephyr rollback "
                "authentication phrase?"
            ),
        ),
    )

    assert tuple(item.section_ordinal for item in context.visible_evidence) == (86, 87, 88)
    assert sum(len(item.content) for item in context.visible_evidence) <= 12_000
    assert context.budget_report.consumed_characters <= context.budget_report.max_characters
    assert context.retrieval_coverage.omissions == ()
    assert not context.retrieval_coverage.truncated


def test_document_neighbors_stay_inside_the_frozen_active_revision_and_rank_after_seed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    first_occurrence = _occurrence(
        tenant,
        _entitlement("reader"),
        document_key="nebula-runbook",
        title="Nebula Runbook",
        blocks=_section_blocks(
            ("Previous", "Obsolete previous guidance."),
            ("Launch", "Obsolete Nebula launch guidance."),
            ("Next", "Obsolete next guidance."),
        ),
    )
    ledger.append_document_revision(
        normalize_document(first_occurrence),
        "document-nebula-runbook-r1",
    )
    first_manifest = ledger.document_manifest(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "nebula-runbook",
        _principal(tenant, "reader"),
    )
    assert first_manifest is not None
    second_occurrence = first_occurrence.model_copy(
        update={
            "revision_key": "r2",
            "predecessor_revision_key": "r1",
            "revision_order": 2,
            "raw_content_digest": hashlib.sha256(b"nebula-runbook-r2").hexdigest(),
            "blocks": _section_blocks(
                ("Previous", "Current prerequisite is ORANGE-41."),
                ("Launch", "The Nebula launch code is SAPPHIRE-72."),
                ("Next", "Current follow-up is GREEN-19."),
            ),
        }
    )
    ledger.append_document_revision(
        normalize_document(
            second_occurrence,
            prior_sections=_prior_sections(first_manifest),
        ),
        "document-nebula-runbook-r2",
    )

    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        _principal(tenant, "reader"),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-nebula-launch-code"),
            question="What is the Nebula launch code?",
        ),
    )

    assert tuple(item.section_ordinal for item in context.visible_evidence) == (1, 2, 3)
    assert {item.document_revision_key for item in context.visible_evidence} == {"r2"}
    assert not any("Obsolete" in item.content for item in context.visible_evidence)
    seed = next(item for item in context.visible_evidence if item.section_ordinal == 2)
    why_by_handle = {item.handle: item for item in context.why_retrieved}
    assert RetrievalReason.DOCUMENT_NEIGHBOR not in why_by_handle[seed.handle].reasons
    for neighbor in (item for item in context.visible_evidence if item.section_ordinal in {1, 3}):
        assert why_by_handle[neighbor.handle].reasons == (RetrievalReason.DOCUMENT_NEIGHBOR,)
        assert why_by_handle[neighbor.handle].score < why_by_handle[seed.handle].score


def test_document_neighbors_consume_the_existing_global_result_budget(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="bounded-neighbors",
                title="Bounded Neighbors",
                blocks=_section_blocks(
                    ("Before", "Routine prerequisite."),
                    ("Target", "The heliotrope control code is VIOLET-93."),
                    ("After", "Routine follow-up."),
                ),
            )
        ),
        "document-bounded-neighbors-r1",
    )

    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        _principal(tenant, "reader"),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-bounded-neighbors"),
            question="What is the heliotrope control code?",
            budget=RetrievalBudget(max_results=1, max_characters=100_000),
        ),
    )

    assert tuple(item.section_ordinal for item in context.visible_evidence) == (2,)
    assert context.budget_report.consumed_results == 1
    assert context.budget_report.omitted_results == 2
    assert context.budget_report.truncated


def test_document_section_cap_preserves_fair_representation_across_documents(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    for document_key, title in (
        ("alpha-handbook", "Alpha Handbook"),
        ("beta-handbook", "Beta Handbook"),
    ):
        ledger.append_document_revision(
            normalize_document(
                _occurrence(
                    tenant,
                    _entitlement("reader"),
                    document_key=document_key,
                    title=title,
                    blocks=_section_blocks(
                        *tuple(
                            (
                                f"Shared Topic {ordinal}",
                                f"Quasar shared marker for {document_key} section {ordinal}.",
                            )
                            for ordinal in range(1, 6)
                        )
                    ),
                )
            ),
            f"document-{document_key}-r1",
        )

    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        _principal(tenant, "reader"),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-shared-marker-fairness"),
            question="Where is the Quasar shared marker documented?",
            budget=RetrievalBudget(max_results=10, max_characters=100_000),
        ),
    )

    by_document: dict[str, int] = {}
    for item in context.visible_evidence:
        assert item.document_key is not None
        by_document[item.document_key] = by_document.get(item.document_key, 0) + 1
    assert by_document == {"alpha-handbook": 3, "beta-handbook": 3}
    assert "per-document section cap applied" in context.retrieval_coverage.omissions
    assert "deterministic result budget omitted lower-ranked candidates" not in (
        context.retrieval_coverage.omissions
    )
    assert context.retrieval_coverage.truncated


def test_document_character_cap_is_applied_before_the_global_retrieval_budget(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="zephyr-reference",
                title="Zephyr Reference",
                blocks=_section_blocks(
                    *tuple(
                        (
                            f"Zephyr Area {ordinal}",
                            f"Zephyr marker {ordinal}. " + (chr(96 + ordinal) * 5_000),
                        )
                        for ordinal in range(1, 4)
                    )
                ),
            )
        ),
        "document-zephyr-reference-r1",
    )

    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        _principal(tenant, "reader"),
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-zephyr-character-cap"),
            question="What Zephyr markers are documented?",
            budget=RetrievalBudget(max_results=10, max_characters=100_000),
        ),
    )

    assert len(context.visible_evidence) == 2
    assert sum(len(item.content) for item in context.visible_evidence) <= 12_000
    assert context.budget_report.omitted_results == 1
    assert context.retrieval_coverage.omissions == ("per-document section cap applied",)
    assert context.retrieval_coverage.truncated


def test_exact_document_evidence_reference_bypasses_the_optional_document_character_cap(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="exact-reference-manual",
                title="Exact Reference Manual",
                blocks=_section_blocks(
                    *tuple(
                        (
                            f"Zephyr Area {ordinal}",
                            f"Zephyr marker {ordinal}. " + (chr(96 + ordinal) * 5_000),
                        )
                        for ordinal in range(1, 5)
                    )
                ),
            )
        ),
        "document-exact-reference-manual-r1",
    )
    retrieval = PostgresRetrieval(connection_factory)
    reader = _principal(tenant, "reader")
    initial = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-exact-reference-title"),
            question="What does the Exact Reference Manual say?",
        ),
    )
    exact_handle = initial.visible_evidence[0].handle

    result = retrieval.search(
        tenant,
        reader,
        SearchRequest(
            questions=(f"Compare {exact_handle} with the other Zephyr markers",),
            snapshot=initial.snapshot,
            anchors=anchors_from_contexts(initial),
            budget=RetrievalBudget(max_results=10, max_characters=100_000),
        ),
    )

    assert exact_handle in {item.handle for item in result.results.visible_evidence}
    assert sum(len(item.content) for item in result.results.visible_evidence) > 12_000


def test_exact_document_evidence_reference_does_not_trigger_neighbor_expansion(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="exact-no-fanout",
                title="Exact No Fanout",
                blocks=_section_blocks(
                    ("One", "Alpha payload."),
                    ("Two", "Beta payload."),
                    ("Three", "Gamma payload."),
                ),
            )
        ),
        "document-exact-no-fanout-r1",
    )
    retrieval = PostgresRetrieval(connection_factory)
    reader = _principal(tenant, "reader")
    initial = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("question-exact-no-fanout-title"),
            question="What does Exact No Fanout say?",
        ),
    )
    exact_handle = initial.visible_evidence[0].handle

    result = retrieval.search(
        tenant,
        reader,
        SearchRequest(
            questions=(f"Explain {exact_handle}",),
            snapshot=initial.snapshot,
            anchors=anchors_from_contexts(initial),
            budget=RetrievalBudget(max_results=10, max_characters=100_000),
        ),
    )

    assert tuple(item.handle for item in result.results.visible_evidence) == (exact_handle,)
    assert result.budget_consumed.mandatory_closure_results == 1
    assert result.budget_consumed.consumed_results == 0


def test_entitlement_change_invalidates_a_frozen_retrieval_snapshot(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement("reader"))),
        "document-annual-plan-r1",
    )
    retrieval = PostgresRetrieval(connection_factory)
    reader = _principal(tenant, "reader")
    request = BootstrapRequest(
        mode=BootstrapMode.ANSWER,
        scope_id=RunId("question-entitlement-snapshot"),
        question="What is the Quasar operating budget?",
    )
    first = retrieval.bootstrap(tenant, reader, request)

    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "document-annual-plan-acl-2",
    )

    try:
        retrieval.bootstrap(
            tenant,
            reader,
            request.model_copy(update={"snapshot": first.snapshot}),
        )
    except RetrievalStaleSnapshot as error:
        assert "entitlement version changed" in str(error)
    else:
        raise AssertionError("stale document entitlement snapshot was accepted")


def test_embedding_limit_applies_document_entitlement_before_ranking(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, tenant)
    reader = _principal(tenant, "reader")
    hidden = ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="revoked-nearest",
                blocks=_section_blocks(("Secret", "Revoked closest semantic result.")),
            )
        ),
        "document-revoked-nearest-r1",
    )
    visible = ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("reader"),
                document_key="visible-fallback",
                blocks=_section_blocks(("Visible", "Visible fallback semantic result.")),
            )
        ),
        "document-visible-fallback-r1",
    )
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "revoked-nearest",
        DocumentEntitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=datetime(2026, 8, 13, tzinfo=UTC),
        ),
        "document-revoked-nearest-acl-2",
    )
    index = PostgresEmbeddingIndex(connection_factory, _DocumentVisibilityEmbedding())
    projection = index.refresh_generation(tenant, "document-visibility-generation-v1")
    index.activate_generation(tenant, projection.generation_id)
    retrieval = PostgresRetrieval(connection_factory, candidate_backend=index)
    context = retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("document-vector-visibility"),
            question="revoked closest",
        ),
    )

    candidates = index.search_candidates(
        tenant,
        reader,
        "revoked closest",
        context.snapshot,
        include_historical=False,
        required_object_ids=(),
        max_candidates=1,
    )

    assert candidates.evidence_ids == (visible.inserted_evidence[0].evidence_id,)
    assert hidden.inserted_evidence[0].evidence_id not in candidates.evidence_ids
