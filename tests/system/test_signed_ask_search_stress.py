"""Signed Ask repairs a Search request and reopens exact current document originals."""

import asyncio
import hashlib
from datetime import UTC, datetime

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SearchCall,
    SemanticToolName,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.types import MessageInterpretation
from tests.product.test_product_human_feedback import browser
from tests.product.test_unified_ask import ask, request
from tests.retrieval.conftest import register_object
from tests.retrieval.test_document_retrieval import _prior_sections
from tests.support.retrieval_document_retrieval import (
    _entitlement,
    _ledger,
    _occurrence,
    _principal,
)

NOW = datetime(2026, 8, 12, tzinfo=UTC)

QUESTION = (
    "Read the original Portico relay regional rollout checklist. "
    "Compare approved capacities for the two launch sites."
)
SEARCH = "Portico relay launch certificate approved capacity Aster Birch"
COMPARISON = "Compare the current certificates."
CURRENT = {
    "aster-certificate": "Portico relay launch certificate: Aster approved capacity is 17 devices.",
    "birch-certificate": "Portico relay launch certificate: Birch approved capacity is 23 devices.",
}
HISTORICAL = {
    "aster-certificate": "Portico relay launch certificate: Aster archived draft was 71 devices.",
    "birch-certificate": "Portico relay launch certificate: Birch archived draft was 32 devices.",
}


def publish_corpus(connect, tenant, viewer):
    ledger = _ledger(connect, tenant)

    def document(key, text, principal):
        return _occurrence(
            tenant,
            _entitlement(str(principal.principal_id)),
            document_key=key,
            title=key.replace("-", " "),
            blocks=(
                DocumentBlock(kind=DocumentBlockKind.PARAGRAPH, text=text, native_block_id="body"),
            ),
        )

    def append(occurrence, prior_sections=()):
        return (
            ledger.append_document_revision(
                normalize_document(occurrence, prior_sections=prior_sections),
                f"ask-stress-{occurrence.document_key}-{occurrence.revision_key}",
            )
            .inserted_evidence[0]
            .evidence_id
        )

    original_ids = {}
    source = None
    for key, text in CURRENT.items():
        old = document(key, HISTORICAL[key], viewer)
        append(old)
        manifest = ledger.document_manifest(tenant, old.source_instance_id, key, viewer)
        assert manifest is not None
        source = old.model_copy(
            update={
                "revision_key": "r2",
                "predecessor_revision_key": "r1",
                "revision_order": 2,
                "raw_content_digest": hashlib.sha256(text.encode()).hexdigest(),
                "blocks": (old.blocks[0].model_copy(update={"text": text}),),
            }
        )
        original_ids[key] = append(source, _prior_sections(manifest))
    assert source is not None

    # These current regional records compete on the same topic without certifying either site.
    for region in range(1, 33):
        append(
            document(
                f"relay-region-{region:02}",
                f"Portico relay regional rollout checklist for region {region:02}. "
                f"Approved capacity before launch must be reviewed for region {region:02}.",
                viewer,
            )
        )

    return original_ids


class ScriptedComparison:
    """The provider submits and repairs a real Search proposal, then compares native originals."""

    def __init__(self):
        self.calls = {"comparison": 0, "exhaustion": 0}
        self.trace = []

    def deliberate(self, turn):
        comparison = (turn.question_user_message or "").startswith(COMPARISON)
        branch = "comparison" if comparison else "exhaustion"
        self.calls[branch] += 1
        call = self.calls[branch]
        evidence = {
            item.handle: item
            for context in (turn.context, *(search.results for search in turn.search_results))
            for item in context.visible_evidence
        }
        assert all("archived draft" not in item.content for item in evidence.values())
        issues = [] if turn.repair_scope is None else [i.code for i in turn.repair_scope.issues]
        self.trace.append(
            {
                "request": branch,
                "remaining_searches": turn.remaining_search_rounds,
                "repair": issues,
                "initial_sources": len(turn.context.visible_evidence),
                "initial_certificates": sorted(
                    item.document_key
                    for item in turn.context.visible_evidence
                    if item.document_key in CURRENT
                ),
                "search_sources": [
                    len(search.results.visible_evidence) for search in turn.search_results
                ],
                "search_certificates": sorted(
                    item.document_key
                    for search in turn.search_results
                    for item in search.results.visible_evidence
                    if item.document_key in CURRENT
                ),
            }
        )
        if comparison and call == 1:
            assert turn.remaining_search_rounds == 1
            return SemanticTurnResponse(
                calls=(SearchCall(questions=(SEARCH, "Which other sites also need review?")),)
            )
        if (comparison and call == 2) or (not comparison and call == 1):
            assert issues == (["search_question_budget_exceeded"] if comparison else [])
            assert turn.remaining_search_rounds == 1 and not turn.search_results
            assert SemanticToolName.SEARCH_MEMORY in turn.allowed_tools
            return SemanticTurnResponse(calls=(SearchCall(questions=(SEARCH,)),))

        assert turn.remaining_search_rounds == 0
        assert SemanticToolName.SEARCH_MEMORY not in turn.allowed_tools
        assert len(turn.search_results) == 1
        if not comparison:
            assert call == 2
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("What does the current regional checklist say?",)),)
            )

        assert call == 3
        sources = {
            item.document_key: item
            for search in turn.search_results
            for item in search.results.visible_evidence
            if item.document_key in CURRENT
        }
        assert {key: source.document_revision_key for key, source in sources.items()} == {
            key: "r2" for key in CURRENT
        }
        assert {key: source.content for key, source in sources.items()} == CURRENT
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=tuple(
                        AnswerSegment(
                            text=sources[key].content,
                            factual=True,
                            citation_handles=(sources[key].handle,),
                        )
                        for key in CURRENT
                    ),
                    coverage_statement="Both current certificates were read and compared.",
                    message_interpretation=MessageInterpretation(),
                ),
            )
        )


def test_signed_ask_repairs_bounded_search_and_reopens_each_current_certificate(
    connection_factory,
    tenant,
):
    viewer = _principal(tenant, "relay-ops-reader")
    original_ids = publish_corpus(connection_factory, tenant, viewer)
    model = ScriptedComparison()
    clock = FrozenClock(NOW)
    runtime = compose_runtime(connection_factory, model, clock=clock)
    actor = register_object(runtime.objects, tenant, "Lina", "relay-reader", kind=ObjectKind.PERSON)
    owner = register_object(
        runtime.objects, tenant, "Portico", "relay-company", kind=ObjectKind.ORGANIZATION
    )
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        product_goal_owner_object_ids=frozenset({owner.object_id}),
    )
    app, _, headers = browser(runtime, policy)
    cold, _, cold_headers = browser(compose_runtime(connection_factory, model, clock=clock), policy)

    async def exercise():
        answer = await ask(
            app,
            headers,
            {
                "request_id": "ask-stress-comparison",
                "question": f"{COMPARISON} {QUESTION}",
                "message_text": f"{COMPARISON} {QUESTION}",
            },
        )
        path = "/ask/" + answer["conversation_id"]
        status, saved = await request(cold, cold_headers, path)
        assert status == 200 and saved["segments"] == answer["segments"]
        for (key, text), segment in zip(CURRENT.items(), saved["segments"], strict=True):
            assert segment["text"] == text
            assert tuple(c["evidence_id"] for c in segment["citations"]) == (original_ids[key],)
            status, source = await request(cold, cold_headers, f"/evidence/{original_ids[key]}")
            assert status == 200 and text in source["content"]
        assert model.calls == {"comparison": 3, "exhaustion": 0}, model.trace

        status, stopped = await request(
            cold,
            cold_headers,
            "/ask",
            "POST",
            {"request_id": "ask-stress-exhaustion", "question": QUESTION, "message_text": QUESTION},
        )
        if status == 202:
            status, stopped = await request(
                cold,
                cold_headers,
                "/ask/" + stopped["conversation_id"] + "/events",
            )
        assert status in {200, 422} and stopped.get("error") == "answer_unavailable"
        assert set(stopped).isdisjoint({"answer", "segments", "message_receipt"})
        assert model.calls == {"comparison": 3, "exhaustion": 2}, model.trace
        return saved

    saved = asyncio.run(exercise())
    assert saved["searches"] == 1 and saved["semantic_calls"] == 3
    assert not saved.get("message_receipt")
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.items WHERE tenant_id=%s "
            "AND source_instance_id='fyralis:human-feedback:v1'",
            (tenant,),
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT semantic_run_id,semantic_calls,search_count,repair_count,"
            "terminal_outcome->>'error_code' FROM semantic_runs.runs "
            "WHERE tenant_id=%s AND mode='question' ORDER BY semantic_run_id",
            (tenant,),
        ).fetchall() == [
            ("product-ask:ask-stress-comparison", 3, 1, 1, None),
            ("product-ask:ask-stress-exhaustion", 2, 1, 0, "search_budget_exhausted"),
        ]
