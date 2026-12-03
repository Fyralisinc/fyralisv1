import hashlib
from collections.abc import Callable

import pytest
from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import RunId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import (
    EMBEDDING_DIMENSIONS,
    BootstrapMode,
    BootstrapRequest,
    PostgresEmbeddingIndex,
    PostgresRetrieval,
    RetrievalBudget,
    RetrievalReason,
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


class _SemanticEmbedding:
    model_id = "deterministic-semantic-test-v1"
    model_digest = hashlib.sha256(b"deterministic-semantic-test-v1:512").hexdigest()
    dimensions = EMBEDDING_DIMENSIONS

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        self.calls.append(texts)
        return tuple(self._vector(text) for text in texts)

    def _vector(self, text: str) -> tuple[float, ...]:
        normalized = text.casefold()
        if "counsel prevents go-live" in normalized:
            head = (1.0, 0.0, 0.0)
        elif "legal approval blocks" in normalized:
            head = (0.9, 0.1, 0.0)
        elif "finance budget" in normalized:
            head = (0.0, 1.0, 0.0)
        else:
            head = (0.0, 0.0, 1.0)
        return (*head, *((0.0,) * (self.dimensions - len(head))))


@pytest.mark.parametrize("candidate_limit", [1, 160, 200])
def test_embedding_path_finds_the_authorized_semantic_neighbor_before_top_k(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    candidate_limit: int,
) -> None:
    public = principal(tenant)
    legal = principal(tenant, "legal")
    atlas = register_object(object_registry, tenant, "Atlas", "embedding-atlas")
    visible_basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="embedding-visible",
        item="legal",
        content="Legal approval blocks the Atlas launch.",
    )
    hidden_basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="embedding-hidden",
        item="legal",
        content="Counsel prevents go-live for Atlas.",
        compartments=frozenset({"legal"}),
    )
    unrelated_basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="embedding-unrelated",
        item="finance",
        content="The Atlas finance budget is approved.",
    )
    for item in (visible_basis, unrelated_basis):
        bind_objects(object_registry, item, (atlas,), public)
    bind_objects(object_registry, hidden_basis, (atlas,), legal)
    visible = remember(
        memory_ledger,
        object_registry,
        tenant,
        public,
        meaning="Legal approval blocks the Atlas launch.",
        objects=(atlas,),
        evidence=(visible_basis,),
        run="remember-embedding-visible",
    )
    hidden = remember(
        memory_ledger,
        object_registry,
        tenant,
        legal,
        meaning="Counsel prevents go-live for Atlas.",
        objects=(atlas,),
        evidence=(hidden_basis,),
        run="remember-embedding-hidden",
    )
    remember(
        memory_ledger,
        object_registry,
        tenant,
        public,
        meaning="The Atlas finance budget is approved.",
        objects=(atlas,),
        evidence=(unrelated_basis,),
        run="remember-embedding-unrelated",
    )
    transport = _SemanticEmbedding()
    index = PostgresEmbeddingIndex(connection_factory, transport)
    projection = index.refresh_generation(tenant, "semantic-neighbors-v1")
    index.activate_generation(tenant, projection.generation_id)
    retrieval = PostgresRetrieval(connection_factory, candidate_backend=index)

    context = retrieval.bootstrap(
        tenant,
        public,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("embedding-neighbor"),
            question="Counsel prevents go-live",
            budget=RetrievalBudget(max_results=1, max_characters=20_000),
        ),
    )

    assert projection.embedded_propositions == 3
    assert projection.embedded_evidence == 3
    assert context.snapshot.candidate_backend is not None
    assert tuple(item.meaning for item in context.current_propositions) == (
        "Legal approval blocks the Atlas launch.",
    )
    why = next(
        item
        for item in context.why_retrieved
        if item.handle == context.current_propositions[0].handle
    )
    assert why.reasons == (RetrievalReason.OPTIONAL_ACCELERATION,)
    exposed = retrieval.expose(tenant, public, context)
    assert exposed.propositions[0].proposition_id == visible.created_proposition_ids[0]
    assert hidden.created_proposition_ids[0] not in {
        item.proposition_id for item in exposed.propositions
    }
    candidates = index.search_candidates(
        tenant,
        public,
        "Counsel prevents go-live",
        context.snapshot,
        include_historical=False,
        required_object_ids=(atlas.object_id,),
        max_candidates=candidate_limit,
    )
    if candidate_limit == 1:
        assert candidates.evidence_ids == (visible_basis.evidence_id,)
    else:
        assert candidates.evidence_ids == (visible_basis.evidence_id, unrelated_basis.evidence_id)
    assert hidden_basis.evidence_id not in candidates.evidence_ids
    assert len(transport.calls) == 4
    assert transport.calls[-1] == ("Counsel prevents go-live",)
    with pytest.raises(ValueError, match="between 1 and 200"):
        index.search_candidates(
            tenant,
            public,
            "Counsel prevents go-live",
            context.snapshot,
            include_historical=False,
            required_object_ids=(atlas.object_id,),
            max_candidates=201,
        )
    assert len(transport.calls) == 4

    searched = retrieval.search(
        tenant,
        public,
        SearchRequest(
            questions=("Counsel prevents go-live",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
        ),
    )
    semantic_proposition = next(
        item
        for item in searched.results.propositions
        if item.meaning == "Legal approval blocks the Atlas launch."
    )
    semantic_why = next(
        item for item in searched.why_retrieved if item.handle == semantic_proposition.handle
    )
    assert RetrievalReason.SEMANTIC in semantic_why.reasons
    assert any(
        item.pathway == "vector" and item.candidate_count > 0
        for item in searched.information_needs[0].program_receipts
    )


def test_stale_embedding_generation_falls_back_before_snapshot_is_issued(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "embedding-stale-atlas")
    first = commit_evidence(
        evidence_ledger,
        tenant,
        source="embedding-stale",
        item="first",
        content="The Atlas finance budget is approved.",
    )
    bind_objects(object_registry, first, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="The Atlas finance budget is approved.",
        objects=(atlas,),
        evidence=(first,),
        run="remember-embedding-stale-first",
    )
    index = PostgresEmbeddingIndex(connection_factory, _SemanticEmbedding())
    index.refresh_generation(tenant, "stale-generation-v1")
    index.activate_generation(tenant, "stale-generation-v1")
    later = commit_evidence(
        evidence_ledger,
        tenant,
        source="embedding-stale",
        item="later",
        content="Atlas acquired the later zephyr signal.",
    )
    bind_objects(object_registry, later, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Atlas acquired the later zephyr signal.",
        objects=(atlas,),
        evidence=(later,),
        run="remember-embedding-stale-later",
    )
    retrieval = PostgresRetrieval(connection_factory, candidate_backend=index)

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("embedding-stale-fallback"),
            question="zephyr",
        ),
    )

    assert context.snapshot.candidate_backend is None
    assert context.snapshot.candidate_backend_omission is not None
    assert "candidate backend stale" in context.snapshot.candidate_backend_omission
    assert tuple(item.meaning for item in context.current_propositions) == (
        "Atlas acquired the later zephyr signal.",
    )


def test_pinned_embedding_snapshot_replays_after_the_generation_advances(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "embedding-replay-atlas")
    basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="embedding-replay",
        item="initial",
        content="Legal approval blocks the Atlas launch.",
    )
    bind_objects(object_registry, basis, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Legal approval blocks the Atlas launch.",
        objects=(atlas,),
        evidence=(basis,),
        run="remember-embedding-replay-initial",
    )
    index = PostgresEmbeddingIndex(connection_factory, _SemanticEmbedding())
    index.refresh_generation(tenant, "replay-generation-v1")
    index.activate_generation(tenant, "replay-generation-v1")
    retrieval = PostgresRetrieval(connection_factory, candidate_backend=index)
    request = BootstrapRequest(
        mode=BootstrapMode.ANSWER,
        scope_id=RunId("embedding-pinned-replay"),
        question="Counsel prevents go-live",
        budget=RetrievalBudget(max_results=1, max_characters=20_000),
    )
    initial = retrieval.bootstrap(tenant, viewer, request)
    later = commit_evidence(
        evidence_ledger,
        tenant,
        source="embedding-replay",
        item="later",
        content="Counsel prevents go-live for Atlas.",
    )
    bind_objects(object_registry, later, (atlas,), viewer)
    remember(
        memory_ledger,
        object_registry,
        tenant,
        viewer,
        meaning="Counsel prevents go-live for Atlas.",
        objects=(atlas,),
        evidence=(later,),
        run="remember-embedding-replay-later",
    )
    projection = index.refresh_generation(tenant, "replay-generation-v2")
    index.activate_generation(tenant, "replay-generation-v2")

    replay = retrieval.bootstrap(
        tenant,
        viewer,
        request.model_copy(update={"snapshot": initial.snapshot}),
    )

    assert projection.embedded_propositions == 1
    assert projection.embedded_evidence == 1
    assert replay == initial
