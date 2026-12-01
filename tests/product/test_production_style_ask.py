from datetime import UTC, datetime
from types import SimpleNamespace

from fyralis.foundation import HandleKind, RunHandle
from fyralis.retrieval import ContextEvidence
from tests.support.production_style_ask import ProductionStyleAsk
from tests.support.workflow_teaching_browser import AuthoredAsk


def test_rich_ask_searches_then_cites_only_the_actual_issued_original():
    model = ProductionStyleAsk(AuthoredAsk())
    model.company_context = {
        "source_texts": {"release": "Synthetic note. The R3 fix still has an R2 test report."},
        "source_summaries": {"release": "The R3 fix still has an R2 test report."},
    }
    request = SimpleNamespace(
        question_user_message="What is blocking the F-77 release?",
        allowed_tools=("search_memory",),
        context=SimpleNamespace(visible_evidence=()),
        search_results=(),
    )
    search = model.deliberate(request)
    assert search.calls[0].tool == "search_memory"
    assert search.calls[0].questions == ("DEMO-GOAL-release",)
    source = ContextEvidence(
        content="Synthetic note. The R3 fix still has an R2 test report.",
        handle=RunHandle(kind=HandleKind.EVIDENCE, token="E1"),
        source_handle=RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="S1"),
        source_locator="synthetic://rich-demo/release",
        recorded_at=datetime(2026, 10, 29, tzinfo=UTC),
    )
    request.allowed_tools = ("answer",)
    request.search_results = (SimpleNamespace(results=SimpleNamespace(visible_evidence=(source,))),)
    answer = model.deliberate(request).calls[0]
    assert answer.segments[0].text == "The R3 fix still has an R2 test report."
    assert answer.segments[0].citation_handles == (source.handle,)
    assert answer.message_interpretation is not None
    assert answer.message_interpretation.work_kind is None
    assert answer.message_interpretation.report_kind == "none"
    source = source.model_copy(
        update={"content": "An unrelated source cannot support the summary."}
    )
    request.search_results = (SimpleNamespace(results=SimpleNamespace(visible_evidence=(source,))),)
    unsupported = model.deliberate(request).calls[0]
    assert not unsupported.segments[0].factual
    assert not unsupported.segments[0].citation_handles
    assert unsupported.message_interpretation is not None


def test_rich_ask_keeps_explicit_work_on_the_existing_native_intent_path():
    model = ProductionStyleAsk(AuthoredAsk())
    request = SimpleNamespace(
        question_user_message="Prepare a supplier reconciliation.",
        allowed_tools=("answer",),
    )
    answer = model.deliberate(request).calls[0]
    assert answer.message_interpretation.work_kind == "execute"
    assert answer.message_interpretation.work_passage == request.question_user_message
    assert "check the current company method" in answer.segments[0].text
