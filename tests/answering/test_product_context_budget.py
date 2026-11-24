"""Actual Product CLI overflow retains relevance and resolvable omission leads."""

import json
import subprocess
from pathlib import Path

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import RunId
from fyralis.providers.codex_cli import _strict_output_schema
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
from fyralis.semantic_loop.types import QuestionStateDiscoveryLead
from scripts.serve_company_preview import AskCalls
from tests.answering import test_product_comparison_packet as comparison
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.providers.test_product_ask_cli import output, turn
from tests.support.semantic_loop_state_discovery import answer_snapshot


def test_real_cli_overflow_preserves_subjects_and_retrieves_omitted_original(
    connection_factory,
    tenant,
    tmp_path,
    monkeypatch,
    record_property,
):
    # Keep the same native pressure data while adding actual short identity
    # choices. Their metadata and schema enums push the later packet over100k.
    viewer, _evidence, _objects, _store, _sources = comparison.population(
        connection_factory,
        tenant,
        pressure=True,
        metadata_people=144,
    )
    seen = []
    native = []
    retrieved = []

    class InspectActualCli(ProductAskCliProvider):
        def deliberate(self, turn):
            raw = self.render_prompt(turn.model_copy(update={"max_input_characters": 1_000_000}))
            raw_chars = len(raw) + len(json.dumps(_strict_output_schema(turn), ensure_ascii=False))
            native.append(
                {"raw_complete_characters": raw_chars, "priority": list(turn.state_entry_priority)}
            )
            (tmp_path / f"native-{len(native)}-request.json").write_text(turn.model_dump_json())
            (tmp_path / f"native-{len(native)}-unbounded-prompt.txt").write_text(raw)
            assert turn.state_entry_priority.index("zz-sre-v1") < (
                turn.state_entry_priority.index("aa-note-v1")
            )  # Existing coverage rank disagrees with lexical ordering of opaque IDs.
            return super().deliberate(turn)

    def runner(command, prompt, _workspace, _timeout, **kwargs):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        body, _end = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])
        entries = {
            entry["entry_version_id"]: entry
            for state in body.get("object_local_states", [])
            for entry in state.get("entries", [])
        }
        seen.append(
            {
                "total": len(prompt) + len(json.dumps(schema, ensure_ascii=False)),
                "entries": sorted(entries),
                "leads": body.get("omitted_state_leads", []),
            }
        )
        assert set(comparison.SUBJECTS) <= entries.keys()
        assert len(prompt) + len(json.dumps(schema, ensure_ascii=False)) <= 100_000
        assert any(
            set(comparison.SUBJECTS)
            <= {entry["entry_version_id"] for entry in state.get("entries", [])}
            for state in body.get("object_local_states", [])
        )
        if len(seen) == 1:
            wire = {"calls": [{"tool": "search_memory", "questions": [comparison.QUESTION]}]}
        elif len(seen) == 2:
            assert native[-1]["raw_complete_characters"] > 100_000
            assert body.get("omitted_state_leads"), (native, seen)
            lead = next(
                lead
                for lead in body["omitted_state_leads"]
                if lead["entry_version_id"].startswith("atlas-")
            )
            assert lead["question"] and lead["original_references"]
            assert lead["entry_version_id"] not in entries
            assert "statement" not in lead
            assert lead["entry_version_id"] not in json.dumps(schema)
            assert body["state_coverage"]["omitted_entry_count"] > 0
            retrieved.append(lead["original_references"][0])
            wire = {"calls": [{"tool": "search_memory", "questions": ["evidence:" + retrieved[0]]}]}
        else:
            assert len(seen) == 3
            original = next(
                item
                for item in body["record_catalog"]["evidence"]
                if item["handle"] == retrieved[0]
            )
            assert original["content"]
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
                            *(
                                {
                                    "text": entries[version]["statement"],
                                    "factual": True,
                                    "basis": [version],
                                }
                                for version in comparison.SUBJECTS
                            ),
                            {
                                "text": original["content"],
                                "factual": True,
                                "basis": [original["handle"]],
                            },
                        ],
                        "coverage_statement": "Both requested subjects and one omitted original read; "
                        "other omitted facets remain outside this bounded answer.",
                    }
                ]
            }
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(wire))
        event = {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}
        kwargs["diagnostic_sink"](
            {"event": "cli_progress", "cli_event": "turn.completed", "usage": event["usage"]}
        )
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(event) + "\n", stderr="")

    ledger = AskCalls(tmp_path / "calls", calls=3, runner=runner)
    provider = InspectActualCli(CodexCliConfig(), runner=ledger.invoke)
    app = compose_runtime(connection_factory, provider)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("real-overflow-comparison"),
        question=comparison.QUESTION,
        user_message=comparison.QUESTION,
        config=SemanticExecutionConfig(
            provider_id="codex-cli",
            prompt_version="product-ask-v29-record-date-scope",
            protocol_version="capability-calls-v55",
            product_question=True,
            native_context_characters=100_000,
            search_max_characters=40_000,
            bootstrap_max_characters=20_000,
            max_search_rounds=2,
        ),
    )
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    try:
        released = app.answering.ask_with_receipt(request)
        assert released.answer.searches == 2 and released.answer.semantic_calls == 3
        assert [segment.text for segment in released.answer.segments[:2]] == list(
            comparison.SUBJECTS.values()
        )
        assert released.answer.segments[2].citations
        replay = app.answering.ask_with_receipt(request)
        assert replay.answer.replayed and replay.answer.segments == released.answer.segments
        assert len(seen) == 3
        source = released.answer.segments[2].citations[0].evidence_id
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
        assert len(seen) == 3
    finally:
        record_property("overflow_packets", json.dumps({"native": native, "issued": seen}))
        ledger.close()


def test_candidate_omission_keeps_authorized_relevance_and_complete_source_leads(
    connection_factory,
    tenant,
):
    viewer, _evidence, _objects, store, sources = comparison.population(
        connection_factory,
        tenant,
    )
    snapshot = answer_snapshot(connection_factory, tenant, viewer, comparison.QUESTION)
    result = store.search(
        tenant, viewer, snapshot, comparison.QUESTION, max_entries=1, include_discovery_leads=True
    )
    selected = {
        entry.entry_version_id
        for target in result.targets
        for entry in target.current.active_entries
    }
    leads = {lead.entry.entry_version_id: lead.entry for lead in result.discovery_leads}
    assert result.selection_truncated and len(selected) == 1
    assert set(comparison.SUBJECTS) <= selected | leads.keys()
    assert not selected & leads.keys()
    assert result.entry_priority[0] in selected
    assert set(result.entry_priority) == selected | leads.keys()
    missing = next(version for version in comparison.SUBJECTS if version in leads)
    assert sources[missing].evidence_id in leads[missing].full_support_evidence_ids
    fresh, prepared = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        (comparison.QUESTION,),
        max_entries=1,
        include_discovery_leads=True,
    )
    reused, _prepared = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        (comparison.QUESTION,),
        max_entries=1,
        include_discovery_leads=True,
        previous=prepared,
    )
    assert fresh == reused == (result,)
    source = sources[missing].evidence_id
    try:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (tenant, source),
            )
        withdrawn = store.search(
            tenant,
            viewer,
            snapshot,
            comparison.QUESTION,
            max_entries=1,
            include_discovery_leads=True,
        )
        assert missing not in withdrawn.entry_priority
        assert missing not in {lead.entry.entry_version_id for lead in withdrawn.discovery_leads}
    finally:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments='{}' "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (tenant, source),
            )
    restored = store.search(
        tenant, viewer, snapshot, comparison.QUESTION, max_entries=1, include_discovery_leads=True
    )
    assert restored == result


def test_candidate_omission_exact_read_answers_and_authorizes_unread_leads(
    connection_factory,
    tenant,
    tmp_path,
    monkeypatch,
):
    viewer, _evidence, _objects, _store, sources = comparison.population(
        connection_factory,
        tenant,
    )
    seen = []
    references = []

    def runner(command, prompt, _workspace, _timeout, **kwargs):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        body, _ = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])
        entries = {
            entry["entry_version_id"]: entry
            for state in body.get("object_local_states", [])
            for entry in state.get("entries", [])
        }
        seen.append(body)
        if len(seen) == 1:
            assert set(entries) == {"zz-sre-v1"}
            leads = {lead["entry_version_id"]: lead for lead in body["omitted_state_leads"]}
            assert "aa-note-v1" not in json.dumps(schema)
            assert leads["aa-note-v1"]["question"]
            references.append(leads["aa-note-v1"]["original_references"][0])
            # This uncited, unread lead must join the saved input dependency closure.
            assert not set(leads["atlas-0-v1"]["original_references"]) & {
                item["handle"] for item in body["record_catalog"]["evidence"]
            }
            wire = {
                "calls": [{"tool": "search_memory", "questions": ["evidence:" + references[0]]}]
            }
        else:
            assert len(seen) == 2
            original = next(
                item
                for item in body["record_catalog"]["evidence"]
                if item["handle"] == references[0]
            )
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
                                "text": entries["zz-sre-v1"]["statement"],
                                "factual": True,
                                "basis": ["zz-sre-v1"],
                            },
                            {
                                "text": original["content"],
                                "factual": True,
                                "basis": [references[0]],
                            },
                        ],
                        "coverage_statement": "Both requested subjects covered; other candidate "
                        "questions remain unread and are not negative findings.",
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
    native_search = app.object_states.search

    def tight_search(*args, **kwargs):
        return native_search(*args, **{**kwargs, "max_entries": 1})

    monkeypatch.setattr(app.object_states, "search", tight_search)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("candidate-lead-native-read"),
        question=comparison.QUESTION,
        user_message=comparison.QUESTION,
        state_candidate_version_ids=("zz-sre-v1",),
        config=SemanticExecutionConfig(
            provider_id="codex-cli",
            prompt_version="product-ask-v29-record-date-scope",
            protocol_version="capability-calls-v55",
            product_question=True,
            native_context_characters=100_000,
            bootstrap_max_characters=256,
            search_max_characters=40_000,
            max_search_rounds=1,
        ),
    )
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    try:
        released = app.answering.ask_with_receipt(request)
        assert released.answer.searches == 1 and released.answer.semantic_calls == 2
        assert released.answer.segments[1].citations[0].evidence_id == (
            sources["aa-note-v1"].evidence_id
        )
        assert app.answering.ask_with_receipt(request).answer.segments == released.answer.segments
        source = sources["atlas-0-v1"].evidence_id
        assert source not in {
            citation.evidence_id
            for segment in released.answer.segments
            for citation in segment.citations
        }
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
        ledger.close()


def test_many_candidate_leads_preserve_selected_answers_and_report_unlisted_coverage():
    base = turn()
    support = base.context.visible_evidence[0].handle
    selected = tuple(
        ObjectLocalStateEntryContext(
            entry=ObjectLocalStateEntryHandle(token=version),
            entry_version_id=version,
            dimension=f"What is known about {version}?",
            statement=text,
            supporting_evidence_handles=(support,),
            support_evidence_count=1,
        )
        for version, text in comparison.SUBJECTS.items()
    )
    leads = tuple(
        QuestionStateDiscoveryLead(
            entry_version_id=f"omitted-{i:04}",
            question=(
                f"What acceptance condition was reported for candidate {i:04}? "
                "The question locates a bounded source; it does not establish completion, "
                "authorization, acceptance, publication or company-wide absence."
            ),
            original_references=(support,),
        )
        for i in range(1005)
    )
    request = base.model_copy(
        update={
            "question_user_message": comparison.QUESTION,
            "context": base.context.model_copy(
                update={
                    "trigger": base.context.trigger.model_copy(
                        update={"question": comparison.QUESTION}
                    ),
                }
            ),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=selected,
                ),
            ),
            "state_entry_priority": (
                "zz-sre-v1",
                "aa-note-v1",
                *(lead.entry_version_id for lead in leads),
            ),
            "state_discovery_leads": leads,
        }
    )
    provider = ProductAskCliProvider(CodexCliConfig())
    prompt, prepared = provider._prepare_question(request)
    body, _ = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])
    assert len(prompt) + len(json.dumps(_strict_output_schema(prepared), ensure_ascii=False)) <= (
        100_000
    )
    assert {
        entry["entry_version_id"]
        for state in body["object_local_states"]
        for entry in state["entries"]
    } == set(comparison.SUBJECTS)
    listed = body["omitted_state_leads"]
    assert 0 < len(listed) < len(leads)
    assert listed[0]["entry_version_id"] == leads[0].entry_version_id
    assert body["state_coverage"]["unlisted_entry_count"] == len(leads) - len(listed)
    assert body["state_coverage"]["retrieval_question"]
    assert body["state_coverage"]["exhaustive"] is False


def test_irreducible_request_corrects_to_narrower_native_answer_without_limit_increase(
    connection_factory,
    tenant,
    tmp_path,
    record_property,
):
    from fyralis.evidence import EvidenceLedger
    from fyralis.objects import ObjectKind, ObjectRegistry
    from fyralis.retrieval import PostgresRetrieval
    from fyralis.semantic_loop import (
        ObjectLocalStateFormationContext,
        PostgresObjectLocalStateStore,
        PostgresRunJournal,
        SemanticModelPreflightError,
    )
    from fyralis.semantic_loop.object_states import (
        make_object_local_state_entry_effect,
        make_object_local_state_entry_mutation,
    )
    from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
    from tests.support.semantic_loop_object_states import _start_run

    viewer = principal(tenant)
    evidence = EvidenceLedger(connection_factory)
    objects = ObjectRegistry(connection_factory, evidence)
    owner = register_object(objects, tenant, "Atlas catalog", "oversized-catalog-owner")
    # Each source/seed trigger fits the native20k allowance. Their one authorized
    # learned entry grounds a union whose actual identity metadata alone exceeds
    # the unchanged100k Product packet; no source body or instruction is inflated.
    people = tuple(
        register_object(
            objects,
            tenant,
            f"Catalog observer {i:03}: " + ("authorized identity detail " * 40).rstrip(),
            f"catalog-observer-{i}",
            kind=ObjectKind.PERSON,
        )
        for i in range(100)
    )
    originals = []
    for i in range(25):
        group = people[i * 4 : (i + 1) * 4]
        source = commit_evidence(
            evidence,
            tenant,
            source=f"catalog-observation-{i}",
            item="1",
            content=(
                owner.canonical_name
                + ": "
                + ", ".join(p.canonical_name for p in group)
                + ". Catalog approval remains pending."
            ),
        )
        bind_objects(objects, source, (owner, *group), viewer)
        originals.append(source)
    source = originals[0]
    store = PostgresObjectLocalStateStore(connection_factory)
    context = _start_run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        source,
        "catalog-seed",
    )
    target = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    support = tuple(sorted((source.evidence_id for source in originals), key=str))
    grounded = tuple(sorted((owner.object_id, *(p.object_id for p in people)), key=str))
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="What is Atlas catalog approval status?",
        entry_id="catalog-role",
        entry_version=1,
        entry_version_id="catalog-role-v1",
        statement="Atlas catalog approval remains pending.",
        basis_evidence_ids=support,
        grounded_object_ids=grounded,
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    store.apply_effects(
        tenant,
        RunId("catalog-seed"),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=support,
                grounded_object_ids=grounded,
                entry_mutations=(mutation,),
                active_entry_version_ids=(mutation.entry_version_id,),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="7" * 64,
                    model_evidence_ids=support,
                    trigger_evidence_ids=(source.evidence_id,),
                    search_evidence_ids=tuple(x.evidence_id for x in originals[1:]),
                ),
            ),
        ),
    )
    exact = commit_evidence(
        evidence,
        tenant,
        source="catalog-direct-status",
        item="7",
        locator="jira://offline/ATLAS-7",
        content="ATLAS-7: Atlas catalog approval remains pending; no acceptance is recorded.",
    )
    packets = []
    captured = []

    class InspectPreflight(ProductAskCliProvider):
        def preflight(self, request):
            if request.context.trigger.question == "What is the Atlas catalog approval status?":
                captured.append(request)
                (tmp_path / "irreducible-native-request.json").write_text(request.model_dump_json())
            return super().preflight(request)

    def runner(command, prompt, _workspace, _timeout, **kwargs):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        packet, _ = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])
        packets.append(packet)
        assert len(prompt) + len(json.dumps(schema, ensure_ascii=False)) <= 100_000
        originals = [
            item
            for item in packet["record_catalog"]["evidence"]
            if item["content"] == exact.candidate.content
        ]
        assert len(originals) == 1
        original = originals[0]
        (tmp_path / "narrowed-issued-evidence.json").write_text(
            json.dumps(
                packet["record_catalog"]["evidence"],
                indent=2,
            )
        )
        assert original["content"] == exact.candidate.content
        assert not {person.canonical_name for person in people} & {
            item["canonical_name"] for item in packet["record_catalog"]["objects"]
        }
        return output(
            command,
            {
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
                        ],
                        "coverage_statement": "The explicitly selected catalog ticket; no wider acceptance.",
                    }
                ]
            },
            kwargs,
        )

    ledger = AskCalls(tmp_path / "calls", calls=1, runner=runner)
    provider = InspectPreflight(CodexCliConfig(), runner=ledger.invoke)
    app = compose_runtime(connection_factory, provider)
    config = SemanticExecutionConfig(
        provider_id="codex-cli",
        prompt_version="product-ask-v30-context-selection",
        protocol_version="capability-calls-v55",
        product_question=True,
        native_context_characters=100_000,
        bootstrap_max_characters=20_000,
        search_max_characters=40_000,
        max_search_rounds=1,
    )
    question = "What is the Atlas catalog approval status?"
    broad = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("irreducible-catalog"),
        question=question,
        user_message=question,
        state_candidate_version_ids=("catalog-role-v1",),
        config=config,
    )
    broad = broad.model_copy(update={"snapshot": app.answering.freeze_product_request(broad)})
    try:
        with pytest.raises(SemanticModelPreflightError) as rejected:
            app.answering.ask_with_receipt(broad)
        assert rejected.value.error_code == "question_input_budget_exceeded"
        assert captured and packets == []
        raw = captured[-1]
        # Inspect the ACTUAL fitter result: it removes every learned body but
        # preserves the catalog already issued by the original authorized turn.
        # Rebuilding a different request with no State would legitimately remove
        # its object selectors and would not witness this preparation boundary.
        irreducible, prepared = provider._prepare_question(raw)
        packet, _ = json.JSONDecoder().raw_decode(
            irreducible.partition("QUESTION_RECORDS_JSON\n")[2]
        )
        (tmp_path / "irreducible-prepared-prompt.txt").write_text(irreducible)
        (tmp_path / "irreducible-prepared-schema.json").write_text(
            json.dumps(
                _strict_output_schema(prepared),
                ensure_ascii=False,
            )
        )
        assert not prepared.object_local_states
        assert not any(state.get("entries") for state in packet.get("object_local_states", []))
        catalog_names = {item["canonical_name"] for item in packet["record_catalog"]["objects"]}
        assert {person.canonical_name for person in people} <= catalog_names
        total = len(irreducible) + len(
            json.dumps(
                _strict_output_schema(prepared),
                ensure_ascii=False,
            )
        )
        assert total > 100_000
        usage = json.loads((tmp_path / "calls/usage.json").read_text())
        assert usage["physical_calls"] == usage["in_flight_calls"] == 0
        assert evidence.get(tenant, source.evidence_id, viewer) is not None
        corrected_question = (
            "Using only the original jira://offline/ATLAS-7, "
            "what is the Atlas catalog approval status?"
        )
        corrected = broad.model_copy(
            update={
                "question_run_id": RunId("narrowed-catalog"),
                "question": corrected_question,
                "user_message": corrected_question,
                "state_candidate_version_ids": (),
                "snapshot": None,
            }
        )
        corrected = corrected.model_copy(
            update={
                "snapshot": app.answering.freeze_product_request(corrected),
            }
        )
        assert corrected.config == broad.config and corrected.principal == broad.principal
        released = app.answering.ask_with_receipt(corrected)
        assert released.answer.segments[0].text == exact.candidate.content
        assert released.answer.segments[0].citations[0].evidence_id == exact.evidence_id
        app.answering.reauthorize(viewer, released)
        replay = app.answering.ask_with_receipt(corrected)
        assert replay.answer.replayed and replay.answer.segments == released.answer.segments
        assert len(packets) == 1
        usage = json.loads((tmp_path / "calls/usage.json").read_text())
        assert usage["physical_calls"] == 1 and usage["in_flight_calls"] == 0
        record_property("irreducible_metadata_characters", total)
    finally:
        ledger.close()


@pytest.mark.parametrize("acceptance_version", ["a-acceptance-v1", "zzz-acceptance-v1"])
def test_new_search_facet_keeps_relevance_through_merge_and_overflow(
    connection_factory,
    tenant,
    tmp_path,
    monkeypatch,
    record_property,
    acceptance_version,
):
    from fyralis.retrieval import PostgresRetrieval
    from fyralis.semantic_loop import ObjectLocalStateFormationContext, PostgresRunJournal
    from fyralis.semantic_loop.object_states import (
        make_object_local_state_entry_effect,
        make_object_local_state_entry_mutation,
    )
    from tests.retrieval.conftest import bind_objects, commit_evidence
    from tests.support.semantic_loop_object_states import _start_run

    # Current issued support choices shrink the schema. Keep actual overflow,
    # rather than weakening the >100k assertion on a packet that now fits.
    monkeypatch.setattr(comparison, "range", lambda n: range(144 if n == 96 else n), raising=False)
    viewer, evidence, objects, store, sources = comparison.population(
        connection_factory,
        tenant,
        pressure=True,
    )
    initial_snapshot = answer_snapshot(connection_factory, tenant, viewer, comparison.QUESTION)
    initial = store.search(
        tenant,
        viewer,
        initial_snapshot,
        comparison.QUESTION,
        max_entries=2,
        include_discovery_leads=True,
    )
    target = next(
        target
        for target in initial.targets
        if {entry.entry_version_id for entry in target.current.active_entries}
        == set(comparison.SUBJECTS)
    )
    owner = objects.get(tenant, target.object_id, viewer)
    assert owner is not None
    fact = "The AI SRE workflow needs an end-to-end test alert before acceptance."
    raw = commit_evidence(
        evidence,
        tenant,
        source="sre-acceptance",
        item="1",
        content=owner.canonical_name + ": " + fact,
    )
    bind_objects(objects, raw, (owner,), viewer)
    context = _start_run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory),
        tenant,
        viewer,
        raw,
        "acceptance-seed",
    )
    current = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension=("Which acceptance prerequisites govern the AI SRE workflow?"),
        entry_id=acceptance_version.removesuffix("-v1"),
        entry_version=1,
        entry_version_id=acceptance_version,
        statement=" ".join([fact] * 60),
        basis_evidence_ids=(raw.evidence_id,),
        grounded_object_ids=(owner.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    support = tuple(
        sorted((sources[version].evidence_id for version in comparison.SUBJECTS), key=str)
    )
    all_support = tuple(sorted((*support, raw.evidence_id), key=str))
    store.apply_effects(
        tenant,
        RunId("acceptance-seed"),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=current.object_version,
                expected_state_version=current.current.state_version,
                expected_prior_effect_digest=current.current.effect_digest,
                supporting_evidence_ids=(raw.evidence_id,),
                grounded_object_ids=(owner.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=tuple(
                    sorted(
                        (
                            *comparison.SUBJECTS,
                            acceptance_version,
                        )
                    )
                ),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="8" * 64,
                    model_evidence_ids=all_support,
                    trigger_evidence_ids=(raw.evidence_id,),
                    search_evidence_ids=support,
                ),
            ),
        ),
    )
    seen, priorities, discoveries = [], [], []
    required = {*comparison.SUBJECTS, acceptance_version}

    class InspectMergedCli(ProductAskCliProvider):
        def deliberate(self, request):
            wide = request.model_copy(update={"max_input_characters": 1_000_000})
            raw_prompt = self.render_prompt(wide)
            raw_total = len(raw_prompt) + len(
                json.dumps(
                    _strict_output_schema(wide),
                    ensure_ascii=False,
                )
            )
            priorities.append({"rank": list(request.state_entry_priority), "raw_total": raw_total})
            if request.search_results:
                # Same full authorized turn, alternate ordering only: establish that
                # preserving both original subjects and the newly found facet fits.
                witness = request.model_copy(
                    update={
                        "state_entry_priority": tuple(
                            dict.fromkeys(
                                (
                                    "zz-sre-v1",
                                    "aa-note-v1",
                                    acceptance_version,
                                    *request.state_entry_priority,
                                )
                            )
                        )
                    }
                )
                witness_prompt, witness_request = self._prepare_question(witness)
                witness_ids = {
                    entry.entry_version_id
                    for owner in witness_request.object_local_states
                    for entry in owner.entries
                }
                assert raw_total > 100_000
                assert required <= witness_ids, (priorities, witness_ids)
                assert (
                    len(witness_prompt)
                    + len(
                        json.dumps(
                            _strict_output_schema(witness_request),
                            ensure_ascii=False,
                        )
                    )
                    <= 100_000
                )
            return super().deliberate(request)

    def runner(command, prompt, _workspace, _timeout, **kwargs):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        packet, _ = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])
        entries = {
            entry["entry_version_id"]: entry
            for state in packet.get("object_local_states", [])
            for entry in state.get("entries", [])
        }
        seen.append(
            {
                "ids": list(entries),
                "total": len(prompt)
                + len(
                    json.dumps(
                        schema,
                        ensure_ascii=False,
                    )
                ),
            }
        )
        assert seen[-1]["total"] <= 100_000
        assert set(comparison.SUBJECTS) <= entries.keys()
        if len(seen) == 1:
            assert acceptance_version not in entries
            lead = next(
                lead
                for lead in packet["omitted_state_leads"]
                if lead["entry_version_id"] == acceptance_version
            )
            query = "Compare Atlas recorded status with " + lead["question"]
            wire = {"calls": [{"tool": "search_memory", "questions": [query]}]}
        else:
            assert len(seen) == 2
            assert discoveries and discoveries[-1][0] == acceptance_version
            assert required <= entries.keys(), (priorities, discoveries, seen)
            assert acceptance_version in json.dumps(schema)
            assert entries[acceptance_version]["statement"] == mutation.statement
            assert any(
                required <= {entry["entry_version_id"] for entry in state.get("entries", [])}
                for state in packet["object_local_states"]
            )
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
                                "text": entries[version]["statement"],
                                "factual": True,
                                "basis": [version],
                            }
                            for version in ("aa-note-v1", "zz-sre-v1", acceptance_version)
                        ],
                        "coverage_statement": "Both original subjects and newly investigated acceptance "
                        "requirement; none proves independent validation.",
                    }
                ]
            }
        return output(command, wire, kwargs)

    ledger = AskCalls(tmp_path / "calls", calls=2, runner=runner)
    provider = InspectMergedCli(CodexCliConfig(), runner=ledger.invoke)
    app = compose_runtime(connection_factory, provider)
    native_initial = app.object_states.search
    native_many = app.object_states.search_many

    def tight_initial(*args, **kwargs):
        return native_initial(*args, **{**kwargs, "max_entries": 2})

    def capture_many(*args, **kwargs):
        found = native_many(*args, **kwargs)
        discoveries.extend(list(result.entry_priority) for result in found)
        return found

    monkeypatch.setattr(app.object_states, "search", tight_initial)
    monkeypatch.setattr(app.object_states, "search_many", capture_many)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("new-search-facet"),
        question=comparison.QUESTION,
        user_message=comparison.QUESTION,
        config=SemanticExecutionConfig(
            provider_id="codex-cli",
            prompt_version="product-ask-v30-context-selection",
            protocol_version="capability-calls-v55",
            product_question=True,
            native_context_characters=100_000,
            bootstrap_max_characters=20_000,
            search_max_characters=40_000,
            max_search_rounds=1,
        ),
    )
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    try:
        released = app.answering.ask_with_receipt(request)
        assert released.answer.searches == 1 and released.answer.semantic_calls == 2
        assert released.answer.segments[2].text == mutation.statement
        assert {citation.evidence_id for citation in released.answer.segments[2].citations} == {
            raw.evidence_id,
        }
        app.answering.reauthorize(viewer, released)
        replay = app.answering.ask_with_receipt(request)
        assert replay.answer.replayed and replay.answer.segments == released.answer.segments
        assert len(seen) == 2
    finally:
        record_property(
            "targeted_search_overflow",
            json.dumps(
                {
                    "packets": seen,
                    "merged": priorities,
                    "targeted": discoveries,
                }
            ),
        )
        ledger.close()
