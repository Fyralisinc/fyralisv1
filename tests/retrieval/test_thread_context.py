"""A short update reaches interpretation with bounded, original native antecedents."""

from datetime import UTC, datetime

import pytest

from fyralis.foundation import RunId
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    RetrievalBudget,
    RetrievalReason,
    RetrievalStaleSnapshot,
)
from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
from fyralis.semantic_loop.runtime import _initial_model_evidence_handles
from tests.retrieval.conftest import commit_evidence, principal


def message(
    ledger, tenant, timestamp, text, *, thread="10", source="chat", channel="infra", private=False
):
    return commit_evidence(
        ledger,
        tenant,
        source=source,
        item=f"{channel}-{timestamp}",
        content=text,
        locator=f"slack://export/{channel}/{timestamp}",
        source_created_at=datetime.fromtimestamp(int(timestamp), UTC),
        attributes=(
            ("slack_thread_timestamp", thread),
            ("native_signal_type", "slack.conversations.message.text"),
        ),
        compartments=frozenset({"secret"}) if private else frozenset(),
    )


def prepare(retrieval, tenant, trigger, *, budget=4, snapshot=None):
    return retrieval.bootstrap(
        tenant,
        principal(tenant),
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("thread-context"),
            trigger_evidence_ids=(trigger.evidence_id,),
            snapshot=snapshot,
            budget=RetrievalBudget(max_results=budget, max_characters=8000),
        ),
    )


@pytest.mark.parametrize("order", [(10, 20, 30, 40), (40, 10, 30, 20)])
def test_recovery_has_antecedents_on_initial_model_boundary(
    evidence_ledger,
    retrieval,
    tenant,
    order,
):
    texts = {
        10: "Both OL and EE appear down. Multiple wallets are loaded.",
        20: "Both use the miner. I created multiple wallets and am reverting it.",
        30: "ee-fullnode-0 is behind; fullnode-2 is OK. Probably STR-3721. Restart it?",
        40: "done, ee-fullnode-0 is back and caught up.",
    }
    records = {stamp: message(evidence_ledger, tenant, str(stamp), texts[stamp]) for stamp in order}
    trigger = records[40]
    context = prepare(retrieval, tenant, trigger)
    expected = {records[stamp].candidate.source_locator for stamp in texts}
    assert {item.source_locator for item in context.visible_evidence} == expected
    assert len(context.trigger.evidence_handles) == 1
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=principal(tenant),
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
    )
    delivered = _initial_model_evidence_handles(request, context)
    assert set(delivered) == {item.handle for item in context.visible_evidence}
    assert len(delivered) == 4
    assert context.budget_report.consumed_results == 3
    assert context.budget_report.consumed_characters <= 8000
    assert context.budget_report.mandatory_closure_results == 0
    # Exact-source scope stays one message; bootstrap context does not rewrite its body.
    page = retrieval.read_source_page(
        tenant,
        principal(tenant),
        context.snapshot,
        records[10].candidate.source_locator,
    )
    assert page.total_records == 1
    assert records[10].candidate.content in str(page.model_dump())
    replay = prepare(retrieval, tenant, trigger, snapshot=context.snapshot)
    assert replay == context


def test_context_excludes_inaccessible_other_threads_sources_and_future(
    evidence_ledger,
    retrieval,
    tenant,
):
    root = message(evidence_ledger, tenant, "10", "Shared topic.")
    message(evidence_ledger, tenant, "20", "PRIVATE", private=True)
    message(evidence_ledger, tenant, "21", "OTHER CHANNEL", channel="other")
    message(evidence_ledger, tenant, "22", "OTHER SOURCE", source="other")
    message(evidence_ledger, tenant, "23", "OTHER THREAD", thread="9")
    message(evidence_ledger, tenant, "50", "LATER MESSAGE")
    trigger = message(evidence_ledger, tenant, "40", "Done.")
    first = prepare(retrieval, tenant, trigger, budget=1)
    message(evidence_ledger, tenant, "30", "NOT IN FROZEN SNAPSHOT")
    context = prepare(retrieval, tenant, trigger, budget=1, snapshot=first.snapshot)
    supporting = {
        why.handle for why in context.why_retrieved if RetrievalReason.SOURCE_CONTEXT in why.reasons
    }
    texts = {item.content for item in context.visible_evidence if item.handle in supporting}
    assert texts == {root.candidate.content}
    assert context.trigger.evidence_handles == first.trigger.evidence_handles
    assert retrieval.expose(tenant, principal(tenant), context)
    # A candidate packet is never an authority receipt.
    with pytest.raises(RetrievalStaleSnapshot):
        retrieval.expose(tenant, principal(tenant, "secret"), context)


def test_long_thread_and_tiny_budget_choose_immediate_context_with_explicit_omissions(
    evidence_ledger,
    retrieval,
    tenant,
):
    message(evidence_ledger, tenant, "10", "Root.")
    for stamp in range(11, 30):
        message(evidence_ledger, tenant, str(stamp), f"Reply {stamp}.")
    trigger = message(evidence_ledger, tenant, "30", "Done.")
    context = prepare(retrieval, tenant, trigger, budget=1)
    source_context = {
        why.handle for why in context.why_retrieved if RetrievalReason.SOURCE_CONTEXT in why.reasons
    }
    assert {item.content for item in context.visible_evidence if item.handle in source_context} == {
        "Reply 29."
    }
    assert context.budget_report.consumed_results == 1
    assert context.budget_report.consumed_characters <= 8000
    assert context.retrieval_coverage.truncated
    assert any("thread context omitted" in text for text in context.retrieval_coverage.omissions)


def test_oversized_antecedent_does_not_break_a_small_trigger(evidence_ledger, retrieval, tenant):
    message(evidence_ledger, tenant, "10", "Large root. " * 1000)
    trigger = message(evidence_ledger, tenant, "20", "Recovered.")
    context = prepare(retrieval, tenant, trigger)
    assert {item.content for item in context.visible_evidence} == {"Recovered."}
    assert context.budget_report.consumed_characters <= 8000
    assert any("thread context omitted" in text for text in context.retrieval_coverage.omissions)


@pytest.mark.parametrize("mode", [BootstrapMode.ANSWER, BootstrapMode.RECONCILIATION])
def test_thread_bootstrap_does_not_change_other_mode_preparation(
    evidence_ledger,
    retrieval,
    tenant,
    monkeypatch,
    mode,
):
    import fyralis.retrieval.postgres as postgres

    root = message(evidence_ledger, tenant, "10", "Original topic.")
    trigger = message(evidence_ledger, tenant, "20", "Done.")

    def forbidden(*args, **kwargs):
        raise AssertionError("Only assimilation automatically prepares thread context")

    monkeypatch.setattr(postgres, "_load_thread_context", forbidden)
    fields = (
        {"question": "What changed?"}
        if mode == BootstrapMode.ANSWER
        else {"trigger_evidence_id": trigger.evidence_id, "previous_evidence_id": root.evidence_id}
    )
    context = retrieval.bootstrap(
        tenant,
        principal(tenant),
        BootstrapRequest(
            mode=mode,
            scope_id=RunId("other-mode"),
            **fields,
        ),
    )
    assert not any(RetrievalReason.SOURCE_CONTEXT in why.reasons for why in context.why_retrieved)
