"""Prove the optimized successful native release and its unchanged safety boundaries."""

import json
import re

import httpx2
import pytest
from pydantic import ValidationError

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.app.compose import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from fyralis.providers.codex_cli import (
    CodexCliConfig,
    CodexCliProvider,
    _parse_transport_response,
    _strict_output_schema,
)
from fyralis.providers.question_quotes import passages
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SearchCall,
    SemanticExecutionConfig,
    SemanticToolName,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.errors import SemanticModelProtocolError
from tests.retrieval.conftest import principal, register_object
from tests.support.answer_basis import authored_answer
from tests.support.semantic_loop_state_discovery import seed


@pytest.mark.parametrize(
    "case",
    [
        "source",
        "missing_source_hint",
        "missing_explicit_original",
        "correct_quote",
        "revoke",
        "uncited",
        "budget",
        "quote_ref",
        "bad_quote_ref",
        "wrong_quote_source",
        "post_search",
        "ordinary",
        "relevance",
        "api",
        "api_placeholders",
        "api_square_references",
        "api_comma_references",
        "api_bad_quote_ref",
        "api_stale_citation",
        "api_punctuated_fragment",
        "api_state_support",
        "api_empty_state_support",
        "api_final_facets",
    ],
)
def test_nominated_state_originals_release_without_broad_bootstrap(
    connection_factory,
    tenant,
    instant,
    monkeypatch,
    case,
):
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory, evidence_ledger, clock=FrozenClock(instant)
    )
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Vega", "vega")
    evidence = seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Vega requires a reviewed recovery rehearsal before launch."
        + (
            " Release remains blocked until the cost ambiguity is resolved."
            if case == "api_final_facets"
            else ""
        ),
    )
    other = None
    candidates = [f"{owner.object_id}-role-v1"]
    if case in {
        "uncited",
        "budget",
        "wrong_quote_source",
        "post_search",
        "relevance",
        "api_state_support",
        "api_empty_state_support",
        "api_comma_references",
    }:
        second = register_object(object_registry, tenant, "Rigel", "rigel")
        other = seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            second,
            "Rigel has a separate launch requirement."
            * (50 if case == "budget" else 4 if case == "relevance" else 1),
        )
        candidates.append(f"{second.object_id}-role-v1")
        if case == "relevance":
            candidates.reverse()

    class Provider:
        calls = 0
        failure = None

        def deliberate(self, turn):
            if case in {
                "api",
                "api_placeholders",
                "api_square_references",
                "api_comma_references",
                "api_bad_quote_ref",
                "api_stale_citation",
                "api_punctuated_fragment",
                "api_state_support",
                "api_empty_state_support",
                "api_final_facets",
            }:
                self.calls += 1
                if case == "api_final_facets":
                    states = tuple(
                        s.model_copy(
                            update={
                                "entries": tuple(
                                    e.model_copy(
                                        update={
                                            "statement": e.statement
                                            + " Details." * 60
                                            + " Release remains blocked until the cost ambiguity is resolved."
                                        }
                                    )
                                    for e in s.entries
                                )
                            }
                        )
                        for s in turn.object_local_states
                    )
                    turn = turn.model_copy(
                        update={"remaining_search_rounds": 0, "object_local_states": states}
                    )
                return api_provider.deliberate(turn)
            try:
                return self.respond(turn)
            except SemanticModelProtocolError:
                raise
            except Exception as error:
                self.failure = error
                raise

        def respond(self, turn):
            self.calls += 1
            assert _strict_output_schema(turn)["properties"]["calls"]["maxItems"] == 1
            if self.calls == 1 and SemanticToolName.SEARCH_MEMORY in turn.allowed_tools:
                with pytest.raises(ValidationError):
                    _parse_transport_response(
                        turn,
                        json.dumps(
                            {
                                "calls": [
                                    {"tool": "search_memory", "questions": ["Vega readiness"]},
                                    {"tool": "search_memory", "questions": ["Rigel readiness"]},
                                ]
                            }
                        ).encode(),
                    )
            assert SemanticToolName.ANSWER in turn.allowed_tools
            if case in {"ordinary", "missing_source_hint"}:
                assert turn.context.visible_evidence == ()
                entry = turn.object_local_states[0].entries[0]
                return SemanticTurnResponse(
                    calls=(
                        AnswerCall(
                            segments=(
                                AnswerSegment(
                                    text=entry.statement,
                                    factual=True,
                                    state_entry_version_ids=(entry.entry_version_id,),
                                    citation_handles=entry.supporting_evidence_handles,
                                ),
                            ),
                            coverage_statement="Qualified State, with complete original support.",
                        ),
                    )
                )
            if case == "post_search":
                payload = CodexCliProvider(CodexCliConfig()).render_payload(turn)
                if self.calls == 1:
                    assert "object_local_states" in payload
                    handle = next(
                        h
                        for obj in turn.object_local_states
                        for entry in obj.entries
                        for h in entry.supporting_evidence_handles
                        if h != turn.context.visible_evidence[0].handle
                    )
                    return SemanticTurnResponse(
                        calls=(
                            SearchCall(
                                questions=("evidence:" + handle.token,),
                            ),
                        )
                    )
                assert "object_local_states" in payload
                assert "state_leads_compacted" in payload
                assert all(
                    set(e) == {"dimension", "statement_excerpt", "supporting_evidence_handles"}
                    for state in payload["object_local_states"]
                    for e in state["entries"]
                )
                assert len(payload["record_catalog"]["evidence"]) == 2
            else:
                assert turn.search_results == ()
            visible = [
                *turn.context.visible_evidence,
                *(e for result in turn.search_results for e in result.results.visible_evidence),
            ]
            original = next(e for e in visible if "Vega requires" in e.content)
            if case == "relevance":
                assert len(turn.context.visible_evidence) == 1
            assert original.handle in turn.model_evidence_handles
            if case == "budget":
                assert len(turn.context.visible_evidence) == 1
                assert {s.handle for s in turn.context.source_context} == {original.source_handle}
                assert any("initial budget" in s for s in turn.context.retrieval_coverage.omissions)
            text = original.content
            if case == "correct_quote" and self.calls == 1:
                text = "Vega already completed every recovery rehearsal."
            if self.calls == 2 and case != "post_search":
                if case in {"bad_quote_ref", "wrong_quote_source"}:
                    assert "answer_quote_reference_not_issued" in turn.instructions
                else:
                    assert turn.repair_scope is not None
                    assert "answer_quote_not_exact" in turn.instructions
            if case in {"quote_ref", "bad_quote_ref", "wrong_quote_source"}:
                payload = CodexCliProvider(CodexCliConfig()).render_payload(turn)
                record = next(
                    r
                    for r in payload["record_catalog"]["evidence"]
                    if r["handle"] == original.handle.token
                )
                marker = re.search(r"\[\[quote:([^\]]+)\]\]", record["content"])[1]
                assert passages(turn)[marker][0] == original.handle.token
                if self.calls == 1 and case == "bad_quote_ref":
                    marker = "q_not_issued"
                if self.calls == 1 and case == "wrong_quote_source":
                    marker = next(
                        k for k, (h, _) in passages(turn).items() if h != original.handle.token
                    )
                return _parse_transport_response(
                    turn,
                    json.dumps(
                        authored_answer(
                            {
                                "calls": [
                                    {
                                        "tool": "answer",
                                        "segments": [
                                            {
                                                "text": f"Vega source: [[quote:{marker}]]",
                                                "factual": True,
                                                "citation_handles": [original.handle.token],
                                                "state_entry_version_ids": [],
                                            }
                                        ],
                                        "coverage_statement": "Captured original only.",
                                    }
                                ]
                            },
                            _strict_output_schema(turn),
                        )
                    ).encode(),
                )
            if case in {"revoke", "uncited"}:
                with connection_factory() as c:
                    c.execute(
                        "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
                        "WHERE evidence_id=%s",
                        (str(other.evidence_id if other else evidence.evidence_id),),
                    )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text='"' + text + '"',
                                factual=True,
                                citation_handles=(original.handle,),
                            ),
                        ),
                        coverage_statement="The captured original only.",
                    ),
                )
            )

    from fyralis.providers.ask_responses import AskResponsesProvider

    def api_response(wire):
        body = json.loads(wire.content)
        packet = json.JSONDecoder().raw_decode(
            body["input"].partition("QUESTION_RECORDS_JSON\n")[2]
        )[0]
        if case in {"api_state_support", "api_empty_state_support"}:
            assert packet["record_catalog"]["evidence"] == []
            entries = [e for s in packet["object_local_states"] for e in s["entries"]]
            vega = next(e for e in entries if e["entry_version_id"] == candidates[0])
            original = {
                "content": vega["statement"],
                "handle": vega["supporting_evidence_handles"][0],
            }
        else:
            original = next(
                e for e in packet["record_catalog"]["evidence"] if "Vega requires" in e["content"]
            )
        if case == "api_final_facets":
            assert any(
                original["handle"] in lead["read_original_references"]
                for lead in packet["source_leads"]
            )
            assert "state_leads_omitted" not in packet
            assert (
                "Release remains blocked until the cost ambiguity is resolved."
                in original["content"]
            )
            assert all("excerpt" not in lead for lead in packet["source_leads"])
            assert " Details." not in body["input"]
        marker = (
            re.search(r"\[\[quote:([^\]]+)\]\]", original["content"])[1]
            if case not in {"api_state_support", "api_empty_state_support"}
            else ""
        )
        if case == "api_bad_quote_ref":
            if provider.calls == 1:
                marker = "q_not_issued"
            else:
                assert "answer_quote_reference_not_issued" in body["input"]
        if case == "api_punctuated_fragment" and provider.calls == 2:
            assert "answer_quote_not_exact" in body["input"]
            assert "remove all other quotation marks" in body["input"]
        state_ids = []
        citations = [original["handle"]]
        second_quote = ""
        if case == "api_comma_references":
            second = next(
                e for e in packet["record_catalog"]["evidence"] if "Rigel has" in e["content"]
            )
            second_marker = re.search(r"\[\[quote:([^\]]+)\]\]", second["content"])[1]
            citations.append(second["handle"])
            second_quote = " [[quote:" + second_marker + "]]"
        if case == "api_stale_citation":
            if provider.calls == 1:
                citations = ["not-issued-in-this-run"]
            else:
                assert "segments.basis" in body["input"]
                assert "reference:Evidence:" in body["input"]
                assert original["handle"] in body["input"]
        if case in {"api_state_support", "api_empty_state_support"}:
            state_ids = list(candidates)
            citations = [
                next(
                    e["supporting_evidence_handles"][0]
                    for e in entries
                    if e["entry_version_id"] == candidates[1]
                )
            ]
            assert original["handle"] not in citations
            if case == "api_empty_state_support":
                citations = []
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
                                    authored_answer(
                                        {
                                            "calls": [
                                                {
                                                    "tool": "answer",
                                                    "segments": [
                                                        {
                                                            "text": original["content"]
                                                            + " (State: "
                                                            + "; ".join(state_ids)
                                                            + ")"
                                                            if case
                                                            in {
                                                                "api_state_support",
                                                                "api_empty_state_support",
                                                            }
                                                            else "[[quote:"
                                                            + marker
                                                            + "]]"
                                                            + second_quote
                                                            + (
                                                                " The wording says “reviewed recovery rehearsal,”."
                                                                if case == "api_punctuated_fragment"
                                                                and provider.calls == 1
                                                                else ""
                                                            )
                                                            + (
                                                                " (" + original["handle"] + ")"
                                                                if case == "api"
                                                                else " [" + original["handle"] + "]"
                                                                if case == "api_square_references"
                                                                else " ["
                                                                + ", ".join(citations)
                                                                + "]"
                                                                if case == "api_comma_references"
                                                                else " [citations]"
                                                                if case == "api_placeholders"
                                                                else ""
                                                            ),
                                                            "factual": True,
                                                            "citation_handles": citations,
                                                            "state_entry_version_ids": state_ids,
                                                        }
                                                    ],
                                                    "coverage_statement": "bounded original",
                                                }
                                            ],
                                        },
                                        body["text"]["format"]["schema"],
                                    )
                                ),
                            }
                        ],
                    }
                ],
            },
        )

    api_provider = AskResponsesProvider(
        CodexCliConfig(),
        invoke=lambda body, send: send(body),
        client=httpx2.Client(transport=httpx2.MockTransport(api_response)),
    )
    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    service, retrieval = app.answering, app.retrieval

    def forbidden(*args, **kwargs):
        raise AssertionError("Nominated Product must not execute broad bootstrap retrieval")

    monkeypatch.setattr(retrieval, "bootstrap", forbidden)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("state-first-" + case),
        question=(
            "How should Vega approach STR-9999?"
            if case == "missing_source_hint"
            else "Read STR-9999"
            if case == "missing_explicit_original"
            else "Quote the exact original Vega and Rigel launch requirements."
            if case == "api_comma_references"
            else "Compare the original source records for Vega and Rigel launch requirements."
            if case == "post_search"
            else "Quote the original reviewed recovery rehearsal requirement."
            if case == "relevance"
            else "Were Vega's launch requirements completed and verified?"
            if case
            in {"ordinary", "missing_source_hint", "api_state_support", "api_empty_state_support"}
            else "Quote the exact original Vega launch requirement."
        ),
        state_candidate_version_ids=tuple(candidates),
        config=SemanticExecutionConfig(
            product_question=True,
            bootstrap_max_characters=256 if case in {"relevance", "budget"} else 4_000,
            max_semantic_repairs=1,
            search_max_characters=256 if case == "budget" else 20_000,
            search_max_results=1 if case == "post_search" else 12,
        ),
    )
    if case == "missing_explicit_original":
        with pytest.raises(QuestionNotAnswered):
            service.ask_with_receipt(request)
        assert provider.calls == 0
        original_question = request.question
        request = request.model_copy(
            update={
                "question": "Quote the exact original Vega launch requirement.",
                "question_run_id": RunId(str(request.question_run_id) + "-corrected"),
            }
        )
        assert original_question == "Read STR-9999"
    if case in {"revoke", "uncited"}:
        with pytest.raises(
            Exception, match=r"inaccessible|visible|authorized|unresolvable|coverage changed"
        ):
            service.ask_with_receipt(request)
        return
    try:
        released = service.ask_with_receipt(request)
    except Exception:
        if provider.failure is not None:
            raise provider.failure from None
        raise
    assert provider.calls == (
        2
        if case
        in {
            "correct_quote",
            "bad_quote_ref",
            "post_search",
            "api_bad_quote_ref",
            "api_stale_citation",
            "api_punctuated_fragment",
        }
        else 1
    )
    assert released.answer.searches == (1 if case == "post_search" else 0)
    expected = (
        "Vega requires a reviewed recovery rehearsal before launch."
        if case
        in {"ordinary", "missing_source_hint", "api_state_support", "api_empty_state_support"}
        else other.candidate.content
        if case == "wrong_quote_source"
        else evidence.candidate.content
    )
    assert expected in released.answer.segments[0].text
    if case in {
        "api",
        "api_square_references",
        "api_comma_references",
        "api_state_support",
        "api_empty_state_support",
    }:
        assert not re.search(r"[\[(](?:State:|h_)", released.answer.segments[0].text)
    assert evidence.evidence_id in {c.evidence_id for c in released.answer.segments[0].citations}
    service.reauthorize(viewer, released)
    if case == "wrong_quote_source":
        # Current quote selectors bind their actual visible source before validation.
        # Choosing Rigel cannot present its text as Vega's original. Unissued markers
        # still receive explicit feedback and bounded correction in bad_quote_ref.
        assert other.evidence_id in {c.evidence_id for c in released.answer.segments[0].citations}
        assert expected in evidence_ledger.get(tenant, other.evidence_id, viewer).candidate.content
    else:
        assert (
            expected in evidence_ledger.get(tenant, evidence.evidence_id, viewer).candidate.content
        )
    if case == "api_comma_references":
        assert other is not None
        assert other.candidate.content in released.answer.segments[0].text
        assert {c.evidence_id for c in released.answer.segments[0].citations} == {
            evidence.evidence_id,
            other.evidence_id,
        }
        # Native replay and the durable Product saved read retain cleaned display text
        # and both source citations without calling the provider again.
        pinned = released.receipt.request
        replay = service.ask_with_receipt(pinned)
        assert replay.answer.segments == released.answer.segments and provider.calls == 1
        store = service.product_requests
        assert store is not None
        store.submit(pinned, "c" * 64, None)
        saved = store.run(service, viewer, str(request.question_run_id))
        assert saved is not None and saved.segments == released.answer.segments
        recovered = compose_runtime(connection_factory, provider).answering
        saved_row = recovered.product_requests.read(viewer, str(request.question_run_id))
        read = recovered.product_requests.answer(recovered, viewer, saved_row)
        assert read is not None and read.segments == released.answer.segments
        assert provider.calls == 1
        assert (
            other.candidate.content
            == evidence_ledger.get(tenant, other.evidence_id, viewer).candidate.content
        )


@pytest.mark.parametrize("historical_candidates", [False, True])
def test_initial_source_budget_leaves_room_for_both_native_search_rounds(
    connection_factory,
    tenant,
    instant,
    monkeypatch,
    historical_candidates,
):
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    records = []
    for name, copies in [("Vega", 40), ("Rigel", 240), ("Tethys", 240)]:
        owner = register_object(objects, tenant, name, name.lower())
        text = f"{name} requires an independently reviewed rehearsal before launch. " * copies
        raw = seed(
            connection_factory,
            evidence,
            objects,
            tenant,
            owner,
            text,
            statement=f"{name} requires a reviewed launch rehearsal.",
        )
        records.append((owner, raw))
    viewer = principal(tenant)

    class Provider:
        calls = 0
        failure = None

        def __init__(self):
            self.sizes = []

        def deliberate(self, turn):
            try:
                return self.respond(turn)
            except Exception as error:
                self.failure = error
                raise

        def respond(self, turn):
            self.calls += 1
            wire = CodexCliProvider(CodexCliConfig())
            size = len(wire.render_prompt(turn)) + wire.response_schema_characters(turn)
            self.sizes.append(size)
            assert size <= turn.max_input_characters == 200_000
            assert sum(len(e.content) for e in turn.context.visible_evidence) <= 4_000
            if self.calls <= 2:
                target = records[self.calls][0]
                handle = next(
                    h
                    for state in turn.object_local_states
                    for e in state.entries
                    if e.entry_version_id == f"{target.object_id}-role-v1"
                    for h in e.supporting_evidence_handles
                )
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=("evidence:" + handle.token,),
                        ),
                    )
                )
            payload = wire.render_payload(turn)
            assert len(payload["record_catalog"]["evidence"]) == 3
            assert turn.remaining_search_rounds == 0
            sources = [
                *turn.context.visible_evidence,
                *(e for s in turn.search_results for e in s.results.visible_evidence),
            ]
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=tuple(
                            AnswerSegment(
                                text=item.content.split(".")[0] + ".",
                                factual=True,
                                citation_handles=(item.handle,),
                            )
                            for item in sources
                        ),
                        coverage_statement="The three captured original requirements only.",
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    if historical_candidates:
        from fyralis.semantic_loop.object_states import DiscoveredStateEntry

        original_search = app.object_states.search

        def include_history(*args, **kwargs):
            snapshot = original_search(*args, **kwargs)
            return snapshot.model_copy(
                update={
                    "discovered_entries": tuple(
                        DiscoveredStateEntry(
                            object_id=target.object_id, entry=entry, is_current=False
                        )
                        for target in snapshot.targets
                        if target.current is not None
                        for entry in target.current.active_entries
                    )
                }
            )

        monkeypatch.setattr(app.object_states, "search", include_history)
    monkeypatch.setattr(
        app.retrieval,
        "bootstrap",
        lambda *a, **kw: pytest.fail(
            "Nominated Product must not execute broad bootstrap retrieval"
        ),
    )
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("source-budget-two-rounds"),
        question="Compare the original source requirements for Vega, Rigel and Tethys.",
        state_candidate_version_ids=tuple(f"{o.object_id}-role-v1" for o, _ in records),
        config=SemanticExecutionConfig(
            product_question=True,
            bootstrap_max_characters=4_000,
            search_max_characters=20_000,
            max_search_rounds=2,
        ),
    )
    try:
        released = app.answering.ask_with_receipt(request)
    except Exception:
        if provider.failure is not None:
            raise provider.failure from None
        raise
    assert provider.calls == 3 and released.answer.searches == 2
    assert {c.evidence_id for s in released.answer.segments for c in s.citations} == {
        raw.evidence_id for _, raw in records
    }
    app.answering.reauthorize(viewer, released)
    for _, raw in records:
        assert (
            app.evidence.get(tenant, raw.evidence_id, viewer).candidate.content
            == raw.candidate.content
        )


def test_full_packet_search_budget_corrects_before_consuming_search_allowance(
    connection_factory,
    tenant,
    instant,
):
    """A raw read can fit Retrieval yet exceed the provider's entire packet limit."""
    from fyralis.providers.ask_responses import AskResponsesProvider
    from fyralis.semantic_loop.errors import SemanticModelPreflightError

    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    records = []
    for name, copies in (("Vega", 40), ("Rigel", 240), ("Tethys", 80)):
        owner = register_object(objects, tenant, name, name.lower())
        raw = seed(
            connection_factory,
            evidence,
            objects,
            tenant,
            owner,
            f"{name} requires an independently reviewed rehearsal before launch. " * copies,
            statement=f"{name} requires a reviewed launch rehearsal.",
        )
        records.append((owner, raw))
    wire = AskResponsesProvider(
        CodexCliConfig(),
        invoke=lambda *a: pytest.fail("No physical call"),
        client=httpx2.Client(
            transport=httpx2.MockTransport(lambda request: pytest.fail("No network call"))
        ),
    )

    class Model:
        calls = 0
        limit = None
        rejected = 0

        def preflight(self, turn):
            size = len(wire.render_prompt(turn)) + wire.response_schema_characters(turn)
            if self.limit is None:
                self.limit = size + 8_000
            if size > self.limit:
                self.rejected += 1
                raise SemanticModelPreflightError("question_input_budget_exceeded")

        def deliberate(self, turn):
            self.calls += 1
            if self.calls <= 2:
                if self.calls == 2:
                    assert turn.repair_scope is not None
                    from fyralis.semantic_loop.prompts import _repair_diagnostic_guidance

                    issue = next(
                        i
                        for i in turn.repair_scope.issues
                        if i.code.startswith("search_result_budget_exceeded")
                    )
                    assert "single_original=true" in issue.code
                    guidance = _repair_diagnostic_guidance(issue.code)
                    assert "Do not request this original again" in guidance
                    assert "different issued original" in guidance
                    assert turn.remaining_search_rounds == 1
                    assert turn.search_results == ()
                owner = records[self.calls][0]
                handle = next(
                    h
                    for state in turn.object_local_states
                    for entry in state.entries
                    if entry.entry_version_id == f"{owner.object_id}-role-v1"
                    for h in entry.supporting_evidence_handles
                )
                return SemanticTurnResponse(
                    calls=(SearchCall(questions=("evidence:" + handle.token,)),)
                )
            sources = [
                *turn.context.visible_evidence,
                *(e for s in turn.search_results for e in s.results.visible_evidence),
            ]
            selected = [e for e in sources if any(name in e.content for name in ("Vega", "Tethys"))]
            assert len(selected) == 2, {
                "initial": [
                    (e.content[:30], len(e.content)) for e in turn.context.visible_evidence
                ],
                "searches": [
                    [(e.content[:30], len(e.content)) for e in s.results.visible_evidence]
                    for s in turn.search_results
                ],
                "calls": self.calls,
                "rejected": self.rejected,
            }
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=tuple(
                            AnswerSegment(
                                text=e.content.split(".")[0] + ".",
                                factual=True,
                                citation_handles=(e.handle,),
                            )
                            for e in selected
                        ),
                        coverage_statement="The two requested original requirements.",
                    ),
                )
            )

    model = Model()
    app = compose_runtime(connection_factory, model)
    viewer = principal(tenant)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("full-packet-search-correction"),
        question="Compare the original source requirements for Vega and Tethys.",
        state_candidate_version_ids=tuple(f"{owner.object_id}-role-v1" for owner, _ in records),
        config=SemanticExecutionConfig(
            product_question=True,
            bootstrap_max_characters=4_000,
            search_max_characters=20_000,
            max_search_rounds=1,
            max_semantic_repairs=1,
        ),
    )
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    try:
        released = app.answering.ask_with_receipt(request)
        assert model.calls == 3 and model.rejected == 1
        assert released.answer.searches == 1
        assert {c.evidence_id for s in released.answer.segments for c in s.citations} == {
            records[0][1].evidence_id,
            records[2][1].evidence_id,
        }
        app.answering.reauthorize(viewer, released)
        replay = app.answering.ask_with_receipt(request)
        assert replay.answer.replayed
        # A fresh delivery receipt binds the replay metadata; canonical inputs and
        # the answer itself remain unchanged, apart from that explicit replay flag.
        assert (
            replay.receipt.model_copy(
                update={
                    "answer_digest": released.receipt.answer_digest,
                }
            )
            == released.receipt
        )
        import hashlib

        assert replay.receipt.version == 3
        assert (
            replay.receipt.answer_digest
            == hashlib.sha256(
                json.dumps(
                    replay.answer.model_dump(mode="json"),
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                ).encode()
            ).hexdigest()
        )
        assert replay.answer.model_copy(update={"replayed": False}) == released.answer
        assert model.calls == 3
    finally:
        wire.close()
