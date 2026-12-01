import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx2
import pytest

from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.conversation_usage import (
    ConversationAllowanceExceeded,
    ConversationBudget,
)
from fyralis.semantic_loop import RunCapability, RunMode, SemanticToolName
from scripts.serve_company_preview import AskCalls
from tests.support.providers_codex_cli import _request


def test_product_conversation_removes_only_implicit_goal_audit_and_keeps_native_request():
    from fyralis.semantic_loop import GOAL_READING_GUIDANCE

    base = _request()
    question = "Update: I reviewed the rollout plan today; production promotion remains pending."
    turn = base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "max_input_characters": 100_000,
            "context": base.context.model_copy(
                update={
                    "trigger": base.context.trigger.model_copy(
                        update={"question": question + GOAL_READING_GUIDANCE},
                    )
                }
            ),
        }
    )
    provider = AskResponsesProvider(
        CodexCliConfig(model="gpt-6-luna"),
        invoke=lambda *_: pytest.fail("No provider contact during projection proof"),
        client=httpx2.Client(
            transport=httpx2.MockTransport(
                lambda _: pytest.fail("No provider contact during projection proof")
            )
        ),
    )
    prompt = provider.render_prompt(turn)
    packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
    assert packet["context"]["trigger"]["question"] == question
    assert turn.context.trigger.question == question + GOAL_READING_GUIDANCE
    assert (
        packet["record_catalog"]["objects"][0]["canonical_name"]
        == base.context.resolved_objects[0].canonical_name
    )
    assert "briefly acknowledge the specific update without auditing it" in prompt
    native = turn.model_copy(update={"max_input_characters": None})
    assert (
        "Explain supported progress, obstacles and consequential unknowns"
        in provider.render_prompt(native)
    )
    provider.close()


@pytest.mark.parametrize("remaining_search_rounds", [0, 1])
def test_temporal_synthesis_retains_complete_state_and_compiles_all_support(
    remaining_search_rounds,
):
    from fyralis.foundation import HandleKind, RunHandle
    from fyralis.semantic_loop import (
        ObjectLocalStateContext,
        ObjectLocalStateEntryContext,
        ObjectLocalStateEntryHandle,
    )

    base = _request()
    entries = tuple(
        ObjectLocalStateEntryContext(
            entry=ObjectLocalStateEntryHandle(token=f"lineage-{n}"),
            entry_version_id=f"version-{n}",
            dimension=f"What was the September {day} deployment proposal?",
            statement=(
                f"September {day}: {name} proposed the deployment plan. "
                + "Scope detail. " * 40
                + "Final approval remained unconfirmed."
            ),
            supporting_evidence_handles=tuple(
                RunHandle(kind=HandleKind.EVIDENCE, token=f"support-{n}-{i}") for i in (1, 2)
            ),
            support_evidence_count=2,
        )
        for n, day, name in [(1, 10, "Ari"), (2, 17, "Bo")]
    )
    turn = base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "max_input_characters": 100_000,
            "remaining_search_rounds": remaining_search_rounds,
            "capabilities": frozenset({RunCapability.ANSWER, RunCapability.SEARCH}),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.SEARCH_MEMORY),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=entries,
                ),
            ),
            "context": base.context.model_copy(
                update={
                    "visible_evidence": (),
                    "trigger": base.context.trigger.model_copy(
                        update={
                            "question": "Compare sources from September 10 and September 17 about "
                            "deployment. What changed, who proposed it and what was unconfirmed?",
                        }
                    ),
                }
            ),
        }
    )

    def respond(request):
        body = json.loads(request.content)
        packet = json.JSONDecoder().raw_decode(
            body["input"].partition("QUESTION_RECORDS_JSON\n")[2]
        )[0]
        assert "State is navigation only" not in body["instructions"]
        assert "Do not reread its supporting originals" in body["instructions"]
        assert packet["record_catalog"]["evidence"] == []
        assert "source_leads" not in packet and "state_leads_omitted" not in packet
        delivered = packet["object_local_states"][0]["entries"]
        assert packet["state_questions"] == [
            {"entry_version_id": e.entry_version_id, "question": e.dimension} for e in entries
        ]
        assert list(packet).index("state_questions") < list(packet).index("object_local_states")
        assert [e["statement"] for e in delivered] == [e.statement for e in entries]
        assert [e["entry_version_id"] for e in delivered] == [e.entry_version_id for e in entries]
        return httpx2.Response(
            200,
            json={
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps(
                                    {
                                        "calls": [
                                            {
                                                "tool": "answer",
                                                "segments": [
                                                    {
                                                        "text": " ".join(
                                                            e["statement"] for e in delivered
                                                        ),
                                                        "factual": True,
                                                        "basis": [
                                                            e["entry_version_id"] for e in delivered
                                                        ],
                                                    }
                                                ],
                                                "coverage_statement": "Both dated proposals; final approval unknown.",
                                            }
                                        ],
                                    }
                                ),
                            }
                        ],
                    }
                ],
            },
        )

    provider = AskResponsesProvider(
        CodexCliConfig(model="gpt-6-luna"),
        invoke=lambda body, send: send(body),
        client=httpx2.Client(transport=httpx2.MockTransport(respond)),
    )
    provider.preflight(turn)
    answer = provider.deliberate(turn).calls[0]
    assert answer.segments[0].state_entry_version_ids == tuple(e.entry_version_id for e in entries)
    assert answer.segments[0].citation_handles == tuple(
        h for entry in entries for h in entry.supporting_evidence_handles
    )
    provider.close()


def test_api_overflow_uses_prepared_state_for_prompt_schema_and_answer_decoder():
    from fyralis.foundation import HandleKind, RunHandle
    from fyralis.providers.codex_cli import _strict_output_schema
    from fyralis.semantic_loop import (
        ObjectLocalStateContext,
        ObjectLocalStateEntryContext,
        ObjectLocalStateEntryHandle,
    )

    base = _request()
    high = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="high-lineage"),
        entry_version_id="zz-high-v1",
        dimension="What approval remains for Atlas launch?",
        statement="Atlas review remains pending. " * 1100,
        supporting_evidence_handles=tuple(
            RunHandle(kind=HandleKind.EVIDENCE, token=f"high-support-{i}") for i in (1, 2)
        ),
        support_evidence_count=2,
    )
    low = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="low-lineage"),
        entry_version_id="aa-low-v1",
        dimension="What operational background was recorded?",
        statement="Supplementary operational detail. " * 1900,
        supporting_evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="low-support"),),
        support_evidence_count=1,
    )
    turn = base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "max_input_characters": 100_000,
            "capabilities": frozenset({RunCapability.ANSWER, RunCapability.SEARCH}),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.SEARCH_MEMORY),
            "state_entry_priority": (high.entry_version_id, low.entry_version_id),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=(low, high),
                ),
            ),
            "context": base.context.model_copy(
                update={
                    "trigger": base.context.trigger.model_copy(
                        update={
                            "question": "Compare Atlas launch readiness and operational background.",
                        }
                    ),
                }
            ),
        }
    )
    contacts = []

    def respond(request):
        body = json.loads(request.content)
        contacts.append(body)
        packet = json.JSONDecoder().raw_decode(
            body["input"].partition("QUESTION_RECORDS_JSON\n")[2]
        )[0]
        schema = body["text"]["format"]["schema"]
        assert [
            entry["entry_version_id"]
            for state in packet["object_local_states"]
            for entry in state["entries"]
        ] == [high.entry_version_id]
        assert packet["omitted_state_leads"][0]["entry_version_id"] == low.entry_version_id
        assert high.entry_version_id in json.dumps(schema)
        assert low.entry_version_id not in json.dumps(schema)
        assert (
            len(body["instructions"])
            + len(body["input"])
            + len(
                json.dumps(
                    schema,
                    ensure_ascii=False,
                )
            )
            <= turn.max_input_characters
        )
        return httpx2.Response(
            200,
            json={
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps(
                                    {
                                        "calls": [
                                            {
                                                "tool": "answer",
                                                "segments": [
                                                    {
                                                        "text": "Atlas review remains pending.",
                                                        "factual": True,
                                                        "basis": [high.entry_version_id],
                                                    }
                                                ],
                                                "coverage_statement": "Operational background was omitted.",
                                            }
                                        ],
                                    }
                                ),
                            }
                        ],
                    }
                ],
            },
        )

    provider = AskResponsesProvider(
        CodexCliConfig(model="gpt-6-luna"),
        invoke=lambda body, send: send(body),
        client=httpx2.Client(transport=httpx2.MockTransport(respond)),
        runner=lambda *_: pytest.fail("No CLI contact in API transport proof"),
    )
    try:
        wide = turn.model_copy(update={"max_input_characters": 1_000_000})
        assert (
            len(provider.render_prompt(wide))
            + len(
                json.dumps(
                    _strict_output_schema(wide),
                    ensure_ascii=False,
                )
            )
            > turn.max_input_characters
        )
        provider.preflight(turn)
        segment = provider.deliberate(turn).calls[0].segments[0]
        assert segment.state_entry_version_ids == (high.entry_version_id,)
        assert segment.citation_handles == high.supporting_evidence_handles
        assert len(contacts) == 1
    finally:
        provider.close()


def test_api_question_uses_existing_native_decoder_without_cli_or_agent_prompt():
    calls = []

    def respond(request):
        body = json.loads(request.content)
        calls.append(body)
        assert body["reasoning"] == {"effort": "xhigh"}
        assert body["store"] is False
        assert "evaluation-only" not in body["input"]
        assert 'The authenticated person asking is "Ari"' in body["instructions"]
        assert body["input"].startswith("QUESTION_RECORDS_JSON\n")
        assert body["text"]["format"]["strict"]
        return httpx2.Response(
            200,
            headers={"x-request-id": "req-fixture"},
            json={
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps(
                                    {
                                        "calls": [
                                            {
                                                "tool": "answer",
                                                "segments": [
                                                    {
                                                        "text": "Atlas is approved.",
                                                        "factual": True,
                                                        "basis": ["e1"],
                                                    }
                                                ],
                                                "coverage_statement": "bounded original",
                                            }
                                        ]
                                    }
                                ),
                            }
                        ],
                    }
                ],
                "usage": {"input_tokens": 10, "output_tokens": 5},
            },
        )

    provider = AskResponsesProvider(
        CodexCliConfig(model="gpt-6-luna"),
        invoke=lambda body, send: send(body),
        client=httpx2.Client(transport=httpx2.MockTransport(respond)),
        runner=lambda *_: pytest.fail("Product must never contact CLI"),
    )
    turn = _request().model_copy(
        update={
            "mode": RunMode.QUESTION,
            "max_input_characters": 100_000,
            "capabilities": frozenset({RunCapability.ANSWER, RunCapability.SEARCH}),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.SEARCH_MEMORY),
            "instructions": (
                "Answer read-only.\n"
                "Authenticated question context (identity, not Evidence):\n"
                'The authenticated person asking is "Ari". '
                "Their proposal is not an assignment."
            ),
        }
    )
    provider.preflight(turn)
    answer = provider.deliberate(turn)
    assert answer.calls[0].segments[0].citation_handles == turn.model_evidence_handles
    assert provider.consume_reported_usage()["input_tokens"] == 10
    assert provider.consume_reported_usage() is None
    assert len(calls) == 1
    from fyralis.semantic_loop import SemanticIssue, SemanticRepairScope

    repair = turn.model_copy(
        update={
            "repair_scope": SemanticRepairScope(
                original_ordinals=(1,),
                invalid_calls=answer.calls,
                issues=(SemanticIssue(code="answer_state_support_incomplete"),),
                frozen_siblings=(),
                allowed_replacement_tools=(SemanticToolName.ANSWER,),
            )
        }
    )
    repaired_prompt = provider.render_prompt(repair)
    assert "Preserve segment order, text, factual flags, State references" in repaired_prompt
    assert "Return the corrected user answer without notes about the correction" in repaired_prompt
    assert 'The authenticated person asking is "Ari"' in repaired_prompt
    personal = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "trigger": turn.context.trigger.model_copy(
                        update={"question": "What am I asked to decide?"}
                    ),
                }
            )
        }
    )
    assert "it was YOUR proposal and no new assignment is established" in (
        provider.render_prompt(personal)
    )
    from fyralis.semantic_loop.types import QuestionUncertainty

    uncertainty = QuestionUncertainty(
        question="Which launch approval is unresolved?",
        materiality="Long rationale. " * 600,
        resolution_need="An explicit approval record.",
        working_state="Unresolved.",
        next_needed="Read the approval record.",
    )
    source_question = turn.model_copy(
        update={
            "question_uncertainties": (uncertainty,),
            "context": turn.context.model_copy(
                update={
                    "trigger": turn.context.trigger.model_copy(
                        update={"question": "Read the originals."}
                    ),
                }
            ),
        }
    )
    packet = json.JSONDecoder().raw_decode(
        provider.render_prompt(source_question).partition("QUESTION_RECORDS_JSON\n")[2]
    )[0]
    assert "question_uncertainties" not in packet
    assert uncertainty.question not in provider.render_prompt(source_question)
    assert uncertainty.resolution_need not in provider.render_prompt(source_question)
    assert source_question.question_uncertainties[0] == uncertainty
    ordinary = source_question.model_copy(update={"context": turn.context})
    ordinary_packet = json.JSONDecoder().raw_decode(
        provider.render_prompt(ordinary).partition("QUESTION_RECORDS_JSON\n")[2]
    )[0]
    assert ordinary_packet["question_uncertainties"][0]["materiality"] == uncertainty.materiality
    for field in ("question", "resolution_need", "working_state", "next_needed"):
        assert ordinary_packet["question_uncertainties"][0][field] == getattr(uncertainty, field)
    provider.close()


def test_parallel_api_reserves_before_contact_without_serializing_network(tmp_path):
    ledger = AskCalls(tmp_path / "ledger", calls=2)
    barrier = Barrier(2)

    def send(body):
        barrier.wait(timeout=3)
        assert len(list(ledger.directory.glob("call-*-request.json"))) == 2
        return {
            "status": "completed",
            "output": [],
            "usage": {"input_tokens": 10, "output_tokens": 1},
        }

    body = {
        "input": "fixture",
        "reasoning": {"effort": "low"},
        "text": {"format": {"schema": {"type": "object"}}},
    }
    with ThreadPoolExecutor(2) as executor:
        results = list(executor.map(lambda _: ledger.invoke_response(body, send), range(2)))
    assert len(results) == 2
    usage = json.loads((ledger.directory / "usage.json").read_text())
    assert usage["physical_calls"] == usage["reported_turns"] == 2
    assert usage["input_tokens"] == 20 and usage["reserved_input_tokens"] == 0
    with pytest.raises(ConversationAllowanceExceeded):
        ledger.invoke_response(body, lambda _: pytest.fail("exhausted before contact"))
    ledger.close()


def test_inflight_token_reservations_prevent_parallel_budget_overspend():
    budget = ConversationBudget(calls=3, input_bytes=1000, input_tokens=100)
    budget.begin_call("x", b"{}", input_token_reservation=70)
    with pytest.raises(ConversationAllowanceExceeded):
        budget.begin_call("x", b"{}", input_token_reservation=40)
    budget.observe(
        {"event": "provider_completed", "reserved_input_tokens": 70, "usage": {"input_tokens": 20}}
    )
    budget.begin_call("x", b"{}", input_token_reservation=40)
    assert budget.snapshot()["physical_calls"] == 2


def test_maintenance_cli_and_product_api_share_budget_without_blocking_each_other(tmp_path):
    barrier = Barrier(2)
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")

    def runner(command, prompt, workspace, timeout, **kwargs):
        barrier.wait(timeout=3)
        response.write_text("{}")
        kwargs["diagnostic_sink"]({"cli_event": "turn.completed", "usage": {"input_tokens": 10}})
        return subprocess.CompletedProcess(command, 0)

    ledger = AskCalls(tmp_path / "mixed", calls=2, runner=runner)

    def send(body):
        barrier.wait(timeout=3)
        assert len(list(ledger.directory.glob("call-*-request.json"))) == 2
        return {"output": [], "usage": {"input_tokens": 10, "output_tokens": 1}}

    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(response))
    body = {
        "input": "test",
        "reasoning": {"effort": "medium"},
        "text": {"format": {"schema": {"type": "object"}}},
    }
    with ThreadPoolExecutor(2) as executor:
        cli = executor.submit(ledger.invoke, command, "maintenance", tmp_path, 1)
        api = executor.submit(ledger.invoke_response, body, send)
        assert cli.result().returncode == 0 and api.result()["output"] == []
    assert ledger.budget.snapshot()["physical_calls"] == 2
    assert ledger.budget.snapshot()["reported_turns"] == 2
    assert ledger.budget.snapshot()["input_tokens"] == 20
    assert len(list(ledger.directory.glob("call-*-response.json"))) == 2
    with pytest.raises(ConversationAllowanceExceeded):
        ledger.invoke_response(body, lambda _: pytest.fail("Budget must reject before contact"))
    ledger.close()


def test_embedding_receipts_reserve_without_serializing_independent_queries(tmp_path):
    from fyralis.app.embedding_receipts import EmbeddingReceipts

    barrier = Barrier(2)

    class Transport:
        model_id = "fixture"
        model_digest = "fixture-v1"
        dimensions = 2

        def embed(self, texts):
            barrier.wait(timeout=3)
            return tuple((1.0, 0.0) for _ in texts)

    receipts = EmbeddingReceipts(Transport(), tmp_path / "embeddings", calls=2)
    with ThreadPoolExecutor(2) as executor:
        assert len(list(executor.map(lambda text: receipts.embed((text,)), ["one", "two"]))) == 2
    assert json.loads((tmp_path / "embeddings/usage.json").read_text())["physical_calls"] == 2
    with pytest.raises(RuntimeError, match="allowance exhausted"):
        receipts.embed(("third",))


def test_source_navigation_reserves_a_read_without_truncating_originals(monkeypatch):
    from fyralis.providers import question_quotes

    references = ["source-pointer"]
    leads = [
        {
            "question": "Who proposed this change?",
            "excerpt": "Start. " + "Detail. " * 18000 + "Required decision remains unconfirmed.",
            "original_references": references,
            "read_original_references": [],
            "unread_original_references": references,
        }
    ]
    monkeypatch.setattr(question_quotes, "source_leads", lambda *a, **kw: [dict(x) for x in leads])
    provider = AskResponsesProvider(
        CodexCliConfig(model="gpt-6-luna"),
        invoke=lambda *_: pytest.fail("No model needed for packet admission"),
        client=httpx2.Client(transport=httpx2.MockTransport(lambda _: pytest.fail("No network"))),
    )
    turn = _request().model_copy(
        update={
            "mode": RunMode.QUESTION,
            "max_input_characters": 100_000,
            "search_max_characters": 8_000,
            "remaining_search_rounds": 1,
            "capabilities": frozenset({RunCapability.ANSWER, RunCapability.SEARCH}),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.SEARCH_MEMORY),
            "context": _request().context.model_copy(
                update={
                    "trigger": _request().context.trigger.model_copy(
                        update={"question": "Compare sources."}
                    ),
                }
            ),
        }
    )
    prompt = provider.render_prompt(turn)
    from fyralis.providers.codex_cli import _strict_output_schema

    assert len(prompt) + len(json.dumps(_strict_output_schema(turn), ensure_ascii=False)) <= 87_904
    packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
    lead = packet["source_leads"][0]
    assert "excerpt" not in lead and "question" not in lead
    assert "Required decision remains unconfirmed." not in prompt
    assert lead["unread_original_references"] == references
    assert "original_references" not in lead
    assert (
        packet["record_catalog"]["evidence"][0]["content"]
        == turn.context.visible_evidence[0].content
    )
    provider.preflight(turn)
    provider.close()
