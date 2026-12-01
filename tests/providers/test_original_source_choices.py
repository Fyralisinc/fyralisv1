"""Original-only discovery is useful without restoring learned factual premises."""

import json
from pathlib import Path

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import HandleKind, RunHandle, RunId
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.retrieval import RetrievalError
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    SemanticExecutionConfig,
    SemanticRunConflict,
)
from fyralis.semantic_loop.object_states import _question_state_tsquery
from fyralis.semantic_loop.types import QuestionStateDiscoveryLead
from scripts.serve_company_preview import AskCalls
from tests.answering import test_product_comparison_packet as comparison
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.providers.test_product_ask_cli import output
from tests.providers.test_product_original_boundary import (
    PREMISE,
    source_turn,
)
from tests.providers.test_product_original_boundary import (
    provider as provider,
)

QUESTION = (
    "Using the original sources, compare the permissionless-challenging write-up "
    "and the read-only AI SRE bot for Atlas. Distinguish reported status, acceptance "
    "requirements, verified outcomes and unknowns."
)


def _terms(text):
    return set(_question_state_tsquery(text).split(" | ")) - {""}


def _packet(prompt):
    return json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]


def _choose_missing_subject(packet):
    """A controlled actor reads only the actual issued query, originals and leads."""
    known = " ".join(item["content"] for item in packet["record_catalog"]["evidence"])
    labels = " ".join(item["canonical_name"] for item in packet["record_catalog"]["objects"])
    uncovered = _terms(packet["CURRENT_USER_MESSAGE"]) - _terms(known + " " + labels)
    unread = [lead for lead in packet["source_leads"] if lead["unread_original_references"]]
    assert unread
    chosen = max(unread, key=lambda lead: len(set(lead.get("matched_query_terms", ())) & uncovered))
    assert set(chosen.get("matched_query_terms", ())) & uncovered
    return chosen


def _choice_turn():
    request = source_turn()
    original = request.context.visible_evidence[0].model_copy(
        update={
            "content": "Atlas AI SRE bot is reported Done; end-to-end acceptance remains unverified.",
        }
    )
    entries = []
    for index in range(19):
        if index == 0:
            question = f"What did the {PREMISE} record about the AI SRE bot status?"
            references = (original.handle,)
        elif index == 5:
            question = f"What permissionless-challenging write-up did the {PREMISE} propose?"
            references = (
                RunHandle(kind=HandleKind.EVIDENCE, token="note-original"),
                RunHandle(kind=HandleKind.EVIDENCE, token="note-confirmation"),
            )
        else:
            question = f"What did the {PREMISE} record about internal archive {index}?"
            references = (RunHandle(kind=HandleKind.EVIDENCE, token=f"archive-{index}"),)
        entries.append(
            ObjectLocalStateEntryContext(
                entry=ObjectLocalStateEntryHandle(token=f"choice-{index}"),
                entry_version_id=f"choice-{index}-v1",
                dimension=question,
                statement=f"The {PREMISE} says the work is definitely accepted and published.",
                supporting_evidence_handles=references,
                support_evidence_count=len(references),
            )
        )
    return request.model_copy(
        update={
            "question_user_message": QUESTION,
            "context": request.context.model_copy(
                update={
                    "visible_evidence": (original,),
                    "trigger": request.context.trigger.model_copy(update={"question": QUESTION}),
                }
            ),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=request.context.resolved_objects[0].handle,
                    entries=tuple(entries),
                ),
            ),
            "question_state_entry_version_ids": tuple(entry.entry_version_id for entry in entries),
            "state_discovery_leads": (
                QuestionStateDiscoveryLead(
                    entry_version_id="outside-selected-v1",
                    question=f"Which permissionless-challenging fact did the {PREMISE} assert?",
                    original_references=(
                        RunHandle(kind=HandleKind.EVIDENCE, token="outside-original"),
                    ),
                ),
            ),
        }
    )


def test_query_terms_choose_sixth_unread_group_without_derived_role_or_factual_body(provider):
    request = _choice_turn()
    before = request.model_dump_json()
    prompt = provider.render_prompt(request)
    packet = _packet(prompt)
    leads = packet["source_leads"]
    assert len(leads) == 19
    assert PREMISE not in prompt
    assert "definitely accepted and published" not in prompt
    assert "object_local_states" not in packet
    for lead in (*leads, *packet.get("omitted_state_leads", [])):
        assert not {"question", "excerpt", "statement"} & lead.keys()
        assert set(lead.get("matched_query_terms", ())) <= _terms(QUESTION)
        assert not {"unverified", "research", "lead"} & set(lead.get("matched_query_terms", ()))
    assert leads[0]["read_original_references"] == ["e1"]
    assert leads[5]["unread_original_references"] == ["note-original", "note-confirmation"]
    assert {"permissionless", "challenging"} <= set(leads[5]["matched_query_terms"])
    assert _choose_missing_subject(packet) is leads[5]
    assert packet["omitted_state_leads"]
    assert "permissionless" in packet["omitted_state_leads"][0]["matched_query_terms"]
    assert request.model_dump_json() == before


@pytest.mark.parametrize("explicit_current", [True, False])
def test_lead_terms_do_not_use_quoted_history_or_its_invented_role(provider, explicit_current):
    current = "Using only the original sources, who owns this?"
    request = _choice_turn()
    dialogue = (
        "Question: Compare permissionless-challenging write-up and AI SRE bot.\n"
        f"Answer: The {PREMISE} says publication is complete."
    )
    request = request.model_copy(
        update={
            "question_user_message": current if explicit_current else None,
            "context": request.context.model_copy(
                update={
                    "trigger": request.context.trigger.model_copy(
                        update={
                            "question": current
                            + "\n\nReading context (earlier dialogue):\n"
                            + dialogue,
                        }
                    ),
                }
            ),
        }
    )
    packet = _packet(provider.render_prompt(request))
    assert packet["quoted_dialogue_not_evidence"] == dialogue
    assert packet["context"]["trigger"]["question"] == current
    for lead in (*packet["source_leads"], *packet.get("omitted_state_leads", [])):
        assert not {"question", "excerpt", "statement"} & lead.keys()
        assert set(lead.get("matched_query_terms", ())) <= _terms(current)
        assert not {"permissionless", "challenging", "research", "lead"} & set(
            lead.get("matched_query_terms", ())
        )


def test_original_hint_selects_native_search_answer_replay_and_source_withdrawal(
    connection_factory,
    tenant,
    tmp_path,
    monkeypatch,
    record_property,
):
    commit = comparison.commit_evidence

    def longer_note(*args, **kwargs):
        if kwargs["source"] == "comparison-aa-note-v1":
            kwargs["content"] += " This is a dated observation, not a publication receipt." * 8
        return commit(*args, **kwargs)

    monkeypatch.setattr(comparison, "commit_evidence", longer_note)
    viewer, _evidence, _objects, _store, sources = comparison.population(connection_factory, tenant)
    seen = []
    chosen_references = []

    def runner(command, prompt, _workspace, _timeout, **kwargs):
        packet = _packet(prompt)
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert len(prompt) + len(json.dumps(schema, ensure_ascii=False)) <= 100_000
        assert "object_local_states" not in packet and PREMISE not in prompt
        assert all(
            not {"question", "excerpt", "statement"} & lead.keys()
            for lead in packet["source_leads"]
        )
        originals = packet["record_catalog"]["evidence"]
        seen.append(
            {
                "visible": [item["handle"] for item in originals],
                "lead_terms": [
                    lead.get("matched_query_terms", []) for lead in packet["source_leads"]
                ],
            }
        )
        if len(seen) == 1:
            assert any("AI SRE bot" in item["content"] for item in originals)
            assert not any("permissionless note" in item["content"] for item in originals)
            lead = _choose_missing_subject(packet)
            assert {"permissionless", "challenging"} <= set(lead["matched_query_terms"])
            chosen_references.append(lead["unread_original_references"][0])
            wire = {
                "calls": [
                    {
                        "tool": "search_memory",
                        "questions": [
                            "evidence:" + chosen_references[0],
                        ],
                    }
                ]
            }
        else:
            assert len(seen) == 2
            note = next(item for item in originals if item["handle"] == chosen_references[0])
            assert "permissionless note" in note["content"]
            sre = next(item for item in originals if "AI SRE bot" in item["content"])
            wire = {
                "calls": [
                    {
                        "tool": "answer",
                        "message_interpretation": {
                            "report_kind": "none",
                            "report_passages": [],
                            "action": None,
                        },
                        "segments": [
                            {
                                "text": original["content"],
                                "factual": True,
                                "basis": [original["handle"]],
                            }
                            for original in (note, sre)
                        ],
                        "coverage_statement": "Two requested subjects' originals read; review targets "
                        "and Done status do not verify publication or acceptance.",
                    }
                ]
            }
        return output(command, wire, kwargs)

    ledger = AskCalls(tmp_path / "calls", calls=2, runner=runner)
    app = compose_runtime(
        connection_factory,
        ProductAskCliProvider(
            CodexCliConfig(),
            runner=ledger.invoke,
        ),
    )
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("original-query-term-choice"),
        question=QUESTION,
        user_message=QUESTION,
        state_candidate_version_ids=("zz-sre-v1", "aa-note-v1"),
        config=SemanticExecutionConfig(
            provider_id="codex-cli",
            prompt_version="product-ask-original-choice-proof",
            protocol_version="capability-calls-v55",
            product_question=True,
            bootstrap_max_characters=256,
            native_context_characters=100_000,
            max_search_rounds=1,
            search_max_characters=40_000,
        ),
    )
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    try:
        released = app.answering.ask_with_receipt(request)
        assert released.answer.searches == 1 and released.answer.semantic_calls == 2
        assert {
            citation.evidence_id
            for segment in released.answer.segments
            for citation in segment.citations
        } == {
            sources["aa-note-v1"].evidence_id,
            sources["zz-sre-v1"].evidence_id,
        }
        app.answering.reauthorize(viewer, released)
        replay = app.answering.ask_with_receipt(request)
        assert replay.answer.replayed and replay.answer.segments == released.answer.segments
        assert len(seen) == 2
        source = sources["aa-note-v1"].evidence_id
        try:
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (tenant, source),
                )
            with pytest.raises((QuestionNotAnswered, SemanticRunConflict, RetrievalError)):
                app.answering.reauthorize(viewer, released, require_current_coverage=False)
        finally:
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments='{}' "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (tenant, source),
                )
        app.answering.reauthorize(viewer, released)
        assert app.answering.ask_with_receipt(request).answer.segments == released.answer.segments
        assert len(seen) == 2
    finally:
        record_property("original_source_choice_packets", json.dumps(seen))
        ledger.close()
