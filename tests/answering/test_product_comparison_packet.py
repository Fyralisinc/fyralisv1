"""Comparison coverage survives the actual CLI packet, Search, release and replay."""

import copy
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind, ObjectRegistry
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.retrieval import PostgresRetrieval, RetrievalError
from fyralis.semantic_loop import (
    ObjectLocalStateFormationContext,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticExecutionConfig,
    SemanticRunConflict,
)
from fyralis.semantic_loop.object_states import (
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from scripts.serve_company_preview import AskCalls
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run
from tests.support.semantic_loop_state_discovery import answer_snapshot

QUESTION = "Compare the permissionless-challenging write-up and AI SRE bot for Atlas."
SUBJECTS = {
    "aa-note-v1": "The permissionless note is ready for review; publication is unverified.",
    "zz-sre-v1": "The AI SRE bot is reported Done; alert-to-channel validation is unverified.",
}


def population(connect, tenant, *, pressure=False, metadata_people=96):
    viewer = principal(tenant)
    evidence = EvidenceLedger(connect)
    objects = ObjectRegistry(connect, evidence)
    store = PostgresObjectLocalStateStore(connect)
    atlas = register_object(objects, tenant, "Atlas", "atlas")
    program = register_object(objects, tenant, "Research Program", "program")
    sources = {}
    for ordinal, (owner, entries) in enumerate(
        (
            (
                atlas,
                (
                    *tuple(
                        (
                            f"atlas-{i}-v1",
                            f"What Atlas status was reported in review {i}?",
                            "Atlas status is reported as planned. " * 40,
                        )
                        for i in range(3)
                    ),
                    (
                        "adjacent-topic-v1",
                        "What signature tradeoff did the permissionless bridge-challenging "
                        "discussion identify for Atlas?",
                        "The permissionless bridge-challenging discussion describes a signature tradeoff; "
                        "it does not establish the technical note's review or publication status.",
                    ),
                ),
            ),
            (
                program,
                (
                    (
                        "aa-note-v1",
                        "What did the planned permissionless-challenging technical note cover?",
                        SUBJECTS["aa-note-v1"],
                    ),
                    (
                        "zz-sre-v1",
                        "What does the AI SRE bot require for Atlas?",
                        SUBJECTS["zz-sre-v1"],
                    ),
                ),
            ),
        )
    ):
        raw, extra, basis = [], [], {}
        for version, _dimension, statement in entries:
            source = commit_evidence(
                evidence,
                tenant,
                source="comparison-" + version,
                item="1",
                content=owner.canonical_name + ": " + statement,
            )
            bind_objects(objects, source, (owner,), viewer)
            raw.append(source)
            sources[version] = source
            additional = []
            if pressure and owner == atlas and version.startswith("atlas-"):
                for index in range(33):
                    corroboration = commit_evidence(
                        evidence,
                        tenant,
                        source=f"confirmation-{version}-{index}",
                        item="1",
                        content=(
                            f"Atlas remains planned; supplemental confirmation {version}-{index}."
                        ),
                    )
                    bind_objects(objects, corroboration, (owner,), viewer)
                    extra.append(corroboration)
                    additional.append(corroboration.evidence_id)
            basis[version] = (source.evidence_id, *additional)
        run = "comparison-seed-" + str(ordinal)
        context = _start_run(
            PostgresRetrieval(connect), PostgresRunJournal(connect), tenant, viewer, raw[0], run
        )
        target = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
        mutations = tuple(
            make_object_local_state_entry_mutation(
                operation_ordinal=i,
                operation="add",
                dimension=dimension,
                entry_id=version.removesuffix("-v1"),
                entry_version=1,
                entry_version_id=version,
                statement=statement,
                basis_evidence_ids=basis[version],
                grounded_object_ids=(owner.object_id,),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            for i, ((version, dimension, statement), source) in enumerate(
                zip(entries, raw, strict=True),
                1,
            )
        )
        support = tuple(sorted((source.evidence_id for source in (*raw, *extra)), key=str))
        store.apply_effects(
            tenant,
            RunId(run),
            viewer,
            (
                make_object_local_state_entry_effect(
                    effect_ordinal=1,
                    object_id=owner.object_id,
                    expected_object_version=target.object_version,
                    expected_state_version=0,
                    expected_prior_effect_digest=None,
                    supporting_evidence_ids=support,
                    grounded_object_ids=(owner.object_id,),
                    entry_mutations=mutations,
                    active_entry_version_ids=tuple(entry.entry_version_id for entry in mutations),
                    access_scope_digest=context.snapshot.access_scope_digest,
                    formation_context=ObjectLocalStateFormationContext(
                        turn_request_digest="9" * 64,
                        model_evidence_ids=support,
                        trigger_evidence_ids=(raw[0].evidence_id,),
                        search_evidence_ids=tuple(
                            source.evidence_id for source in (*raw[1:], *extra)
                        ),
                    ),
                ),
            ),
        )
    if pressure:
        people = tuple(
            register_object(objects, tenant, f"R{i:02}", f"reader-{i}", kind=ObjectKind.PERSON)
            for i in range(metadata_people)
        )
        names = ", ".join(person.canonical_name for person in people)
        for i in range(8):
            source = commit_evidence(
                evidence,
                tenant,
                source="atlas-background-" + str(i),
                item="1",
                content=(
                    "Atlas operational status, acceptance requirements and dated records. "
                    + names
                    + ". "
                    + "Atlas status and requirements remain context, not acceptance. " * 18
                ),
            )
            bind_objects(objects, source, (atlas, *people), viewer)
    return viewer, evidence, objects, store, sources


@pytest.mark.parametrize("originals", [False, True])
def test_comparison_packing_covers_subjects_in_ordinary_and_original_modes(
    connection_factory,
    tenant,
    originals,
):
    viewer, _evidence, _objects, store, _sources = population(connection_factory, tenant)
    question = QUESTION + (" Compare the original sources." if originals else "")
    snapshot = answer_snapshot(connection_factory, tenant, viewer, question)
    selected = store.search(tenant, viewer, snapshot, question, max_entries=2)
    assert {
        entry.entry_version_id
        for target in selected.targets
        for entry in target.current.active_entries
    } == set(SUBJECTS)
    fresh, prepared = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        (question,),
        max_entries=2,
    )
    reused, _ = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        (question,),
        max_entries=2,
        previous=prepared,
    )
    assert fresh == reused == (selected,)


@pytest.mark.parametrize(
    "prompt_version,protocol_version",
    [
        ("product-ask-v29-record-date-scope", "capability-calls-v55"),
        ("product-ask-v34-saved-goal-context", SemanticExecutionConfig().protocol_version),
    ],
)
def test_cli_comparison_survives_real_packet_pressure_search_release_and_replay(
    connection_factory,
    tenant,
    tmp_path,
    record_property,
    prompt_version,
    protocol_version,
):
    viewer, _evidence, _objects, _store, sources = population(
        connection_factory,
        tenant,
        pressure=True,
    )
    seen = []

    def runner(command, prompt, _workspace, _timeout, **kwargs):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        body, end = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])
        entries = {
            entry["entry_version_id"]: entry
            for state in body["object_local_states"]
            for entry in state.get("entries", [])
        }
        assert set(SUBJECTS) <= entries.keys()
        assert all(entries[version]["statement"] == text for version, text in SUBJECTS.items())
        shared = [
            state
            for state in body["object_local_states"]
            if set(SUBJECTS) <= {entry["entry_version_id"] for entry in state.get("entries", [])}
        ]
        assert len(shared) == 1  # Both subjects survive the actual same-owner Search merge.
        schema_chars = len(json.dumps(schema, ensure_ascii=False))
        assert len(prompt) + schema_chars <= 100_000
        base = copy.deepcopy(body)
        base["object_local_states"] = []
        base["state_questions"] = []
        raw_base = (
            len(prompt)
            - end
            + len(
                json.dumps(
                    base,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            )
            + schema_chars
        )
        assert raw_base > 100_000 - 40_000 - 4096
        order = [entry["entry_version_id"] for entry in shared[0]["entries"]]
        seen.append(
            {
                "raw_base": raw_base,
                "total": len(prompt) + schema_chars,
                "issued_entries": sorted(entries),
                "same_owner_order": order,
            }
        )
        if len(seen) == 1:
            assert body["remaining_search_rounds"] == 2
            wire = {"calls": [{"tool": "search_memory", "questions": [QUESTION]}]}
        else:
            assert len(seen) == 2 and body["remaining_search_rounds"] == 1
            assert len(body["search_results"]) == 1
            assert order != seen[0]["same_owner_order"]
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
                            for version in SUBJECTS
                        ],
                        "coverage_statement": "Reported review and Done do not verify either outcome.",
                    }
                ]
            }
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(wire))
        event = {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}
        kwargs["diagnostic_sink"](
            {"event": "cli_progress", "cli_event": "turn.completed", "usage": event["usage"]}
        )
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(event) + "\n", stderr="")

    ledger = AskCalls(tmp_path / "calls", calls=2, runner=runner)
    provider = ProductAskCliProvider(CodexCliConfig(), runner=ledger.invoke)
    app = compose_runtime(connection_factory, provider)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("ordinary-comparison-packet"),
        question=QUESTION,
        user_message=QUESTION,
        # Explicit fixed overhead survives retrieval's bounded source selection.
        # Adding more objects alone can make bootstrap choose fewer sources, so
        # it does not reliably increase the complete request's metadata cost.
        actor_context=json.dumps({"fixture_metadata": ["Not company evidence."] * 1100}),
        config=SemanticExecutionConfig(
            provider_id="codex-cli",
            prompt_version=prompt_version,
            protocol_version=protocol_version,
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
        assert released.answer.searches == 1 and released.answer.semantic_calls == 2
        assert [segment.text for segment in released.answer.segments] == list(SUBJECTS.values())
        assert {
            citation.evidence_id
            for segment in released.answer.segments
            for citation in segment.citations
        } == {sources[version].evidence_id for version in SUBJECTS}
        app.answering.reauthorize(viewer, released)
        replay = app.answering.ask_with_receipt(request)
        assert replay.answer.replayed and replay.answer.segments == released.answer.segments
        assert len(seen) == 2
        assert json.loads((tmp_path / "calls/usage.json").read_text())["physical_calls"] == 2
        support = sources["aa-note-v1"].evidence_id
        try:
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (tenant, support),
                )
            with pytest.raises((QuestionNotAnswered, SemanticRunConflict, RetrievalError)):
                app.answering.reauthorize(viewer, released, require_current_coverage=False)
        finally:
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments='{}' "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (tenant, support),
                )
        app.answering.reauthorize(viewer, released)
        assert app.answering.ask_with_receipt(request).answer.segments == released.answer.segments
        assert len(seen) == 2
        record_property("actual_cli_comparison_packets", json.dumps(seen))
    except QuestionNotAnswered as error:
        error.add_note(
            json.dumps(
                [
                    json.loads(path.read_text())
                    for path in sorted((tmp_path / "calls").glob("call-*-failure.json"))
                ]
            )
        )
        raise
    finally:
        ledger.close()
