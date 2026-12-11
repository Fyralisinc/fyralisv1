"""The metered Learning session carries completed input forward to the next native question."""

import asyncio
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from fyralis.foundation import EvidenceId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import native_stage_terminal
from fyralis.retrieval import SourceReadPage
from fyralis.semantic_loop.learning import LearningSourceMetadata
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest,
    LearningFrontierEntry,
)
from tests.providers.test_learning_phase_deadlines import _page, _question
from tests.support.native_mcp import client


def test_metered_pass_prepares_next_question_after_acceptance():
    base = _question()
    outcomes, prepared, batches = {}, [], []
    locators = ("https://example.test/browse/A-1", "https://example.test/browse/A-2")
    pages = {
        locator: SourceReadPage.model_validate_json(
            json.dumps(
                {
                    **_page(locator, 0),
                    "total_records": 1,
                    "next_offset": None,
                }
            )
        )
        for locator in locators
    }
    trajectory = base.initial.trajectories[0]
    entries = tuple(
        entry.model_copy(
            update={
                "source_metadata": (
                    LearningSourceMetadata(
                        evidence_id="source",
                        source_locator=locator,
                    ),
                )
            }
        )
        for entry, locator in zip(trajectory.entries, locators, strict=False)
    )

    def prepare(seed):
        prepared.append(seed)
        context = base.initial.model_copy(
            update={
                "seed_id": seed,
                "working_explanation": "A supported source account.",
                "trajectories": (trajectory.model_copy(update={"entries": entries}),),
            }
        )

        def submit(result):
            outcomes[seed] = result
            return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

        def read_selected(sources, reusable, remaining):
            assert sources == {locator: frozenset({EvidenceId("source")}) for locator in locators}
            batches.append((seed, tuple(page.source_locator for page in reusable)))
            return tuple(pages[locator] for locator in sources)

        return replace(
            base,
            initial=context,
            current=lambda: context,
            submit=submit,
            outcome=lambda: outcomes.get(seed),
            trigger_entry_version_ids=tuple(entry.entry_version_id for entry in entries),
            checkpoint_budget=lambda _: {
                "status": "budget_paused",
                "checkpoint": {"reason": "question_yield"},
            },
            read_selected_sources=read_selected,
        )

    def runner(command, prompt, workspace, timeout, environment, abort):
        assert "work on only the first unfinished question" not in prompt
        assert "A prepared_question means continue in the same session" in prompt
        for feature in ("code_mode", "code_mode_only"):
            assert command[command.index(feature) - 1] == "--disable"
        terminal = native_stage_terminal.get()
        terminal.metered = True

        async def run():
            async with client(command, environment) as sdk:
                selection = await sdk.call_tool(
                    "select_learning_questions", {"result": {"seeds": []}}
                )
                assert not selection.is_error
                first, second = selection.structured_content["seed_ids"]
                initial = selection.structured_content["prepared_question"]
                assert initial["seed_id"] == first
                assert (
                    tuple(page["source_locator"] for page in initial["selected_source_pages"])
                    == locators
                )
                response = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": first,
                        "result": {"decision": "no_candidate", "reason": "Settled first."},
                    },
                )
                assert not response.is_error
                next_question = response.structured_content["prepared_question"]
                assert next_question["seed_id"] == second
                assert tuple(next_question["reused_source_locators"]) == locators
                assert "selected_source_pages" not in next_question
                assert not terminal.is_set()
                response = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": second,
                        "result": {"decision": "no_candidate", "reason": "Settled next."},
                    },
                )
                assert not response.is_error
                assert response.structured_content["status"] == "accepted"
                assert terminal.is_set()

        asyncio.run(run())
        Path(command[command.index("--output-last-message") + 1]).write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    provider.run_learning_pass_with_tools(
        LearningDiscoveryRequest(
            learning_run_id="metered-questions",
            frontier_entries=(
                LearningFrontierEntry(
                    learning_sequence=1,
                    entry_id="entry",
                    entry_version_id="entry-0",
                    object_id="project",
                    object_name="Project",
                    dimension="ownership",
                    statement="Ownership remains qualified.",
                ),
            ),
        ),
        lambda _: ("first", "second"),
        prepare,
    )
    assert prepared == list(outcomes) == ["first", "second"]
    assert batches == [("first", ()), ("second", locators)]


@pytest.mark.parametrize("max_pages", [2, 3])
def test_resumed_learning_groups_material_history_and_original_pages_before_submission(max_pages):
    base = _question()
    entry = base.initial.trajectories[0].entries[0]
    locator = "https://example.test/browse/A-1"
    source_offsets, result = [], []

    def read_source(source_locator, *, offset):
        assert source_locator == locator
        source_offsets.append(offset)
        return {
            **_page(locator, 0),
            "offset": offset,
            "total_records": 3,
            "next_offset": offset + 1 if offset < 2 else None,
        }

    def read_history(entry_version_id, *, after_sequence):
        assert entry_version_id == entry.entry_version_id and after_sequence == 0
        return {
            "object_id": str(entry.object_id),
            "after_sequence": 0,
            "entry_version_ids": [entry.entry_version_id],
            "next_after_sequence": None,
        }

    def submit(output):
        result.append(output)
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    context = base.initial.model_copy(update={"working_explanation": "A bounded source account."})
    question = replace(
        base,
        read_source=read_source,
        read_history=read_history,
        initial=context,
        current=lambda: context,
        submit=submit,
        outcome=lambda: result[0] if result else None,
    )

    def runner(command, prompt, workspace, timeout, environment, abort):
        assert "BATCH LEARNING READS" in prompt
        assert any("read_learning_evidence" in arg for arg in command)
        native_stage_terminal.get().metered = True

        async def run():
            async with client(command, environment) as sdk:
                prepared = await sdk.call_tool("prepare_learning_question", {"seed_id": "Q1"})
                entry_id = prepared.structured_content["index"][0]["entry_version_id"]
                batch = await sdk.call_tool(
                    "read_learning_evidence",
                    {
                        "seed_id": "Q1",
                        "entry_version_ids": [entry_id],
                        "histories": [{"entry_version_id": entry_id}],
                        "sources": [{"source_locator": locator, "max_pages": max_pages}],
                    },
                )
                assert not batch.is_error, batch
                pages = batch.structured_content
                assert [read["kind"] for read in pages["reads"]] == [
                    "material",
                    "history",
                    *(["source"] * max_pages),
                ]
                assert pages["reads"][0]["page"]["entries"][0]["entry_version_id"] == entry_id
                assert pages["reads"][1]["page"]["continuation"] is None
                offsets = [read["page"]["offset"] for read in pages["reads"][2:]]
                assert offsets == list(range(max_pages))
                last = pages["reads"][-1]["page"]
                if max_pages == 2:
                    rejected = await sdk.call_tool(
                        "read_learning_evidence",
                        {
                            "seed_id": "Q1",
                            "sources": [
                                {
                                    "source_locator": "https://example.test/browse/wrong",
                                    "continuation": last["continuation"],
                                    "max_pages": 1,
                                }
                            ],
                        },
                    )
                    assert rejected.structured_content["reads"][0]["page"]["status"] == "rejected"
                    resumed = await sdk.call_tool(
                        "read_learning_evidence",
                        {
                            "seed_id": "Q1",
                            "sources": [
                                {
                                    "source_locator": locator,
                                    "continuation": last["continuation"],
                                    "max_pages": 1,
                                }
                            ],
                        },
                    )
                    last = resumed.structured_content["reads"][0]["page"]
                    assert last["offset"] == 2
                assert last["continuation"] is None
                response = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": "Q1",
                        "result": {"decision": "no_candidate", "reason": "Settled."},
                    },
                )
                assert response.structured_content["status"] == "accepted", response

        asyncio.run(run())
        Path(command[command.index("--output-last-message") + 1]).write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    provider.run_learning_pass_with_tools(
        LearningDiscoveryRequest(
            learning_run_id="resumed-evidence-batch",
            frontier_entries=(
                LearningFrontierEntry(
                    learning_sequence=1,
                    entry_id="entry",
                    entry_version_id="entry-0",
                    object_id="project",
                    object_name="Project",
                    dimension="ownership",
                    statement="Ownership remains qualified.",
                ),
            ),
        ),
        lambda _: (_ for _ in ()).throw(AssertionError("Must reuse the selected question")),
        lambda _: question,
        resume_seed_ids=("seed",),
    )
    assert source_offsets == [0, 1, 2]
    assert len(result) == 1


def test_metered_resume_delivers_saved_originals_before_inference_and_batches_lookup():
    base = _question()
    locator = "https://example.test/browse/A-1"
    pages = tuple(
        SourceReadPage.model_validate_json(
            json.dumps(
                {
                    **_page(locator, 0),
                    "offset": offset,
                    "total_records": 3,
                    "next_offset": offset + 1 if offset < 2 else None,
                }
            )
        )
        for offset in range(3)
    )
    context = base.initial.model_copy(
        update={
            "source_read_pages": pages,
            "working_explanation": "A bounded original-source account.",
        }
    )
    authorized, offsets, source_offsets, outcomes = [], [], [], []

    def lookup(query):
        offset = query["offset"]
        offsets.append(offset)
        return {
            "items": [{"investigation_id": f"existing-{offset}"}],
            "total": 2,
            "next_offset": 1 if offset == 0 else None,
            "reference_authority": "reuse_only",
        }

    def submit(result):
        outcomes.append(result)
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    def reauthorize():
        authorized.append(True)

    def read_source(source_locator, *, offset):
        source_offsets.append(offset)
        return {
            **_page(source_locator, 0),
            "offset": offset,
            "total_records": 3,
            "next_offset": offset + 1 if offset < 2 else None,
        }

    question = replace(
        base,
        initial=context,
        current=lambda: context,
        authorize_context=reauthorize,
        lookup_investigations=lookup,
        read_source=read_source,
        submit=submit,
        outcome=lambda: outcomes[0] if outcomes else None,
    )

    def runner(command, prompt, workspace, timeout, environment, abort):
        terminal = native_stage_terminal.get()
        terminal.metered = True
        assert terminal.prepare_contact is not None
        command, prompt = terminal.prepare_contact(command, prompt)
        packet = json.loads(prompt.split("RESUMED LEARNING INPUT\n", 1)[1])
        assert packet["seed_id"] == "Q1" and packet["submission_schema"]
        assert [item["page"]["offset"] for item in packet["reads"]] == [0, 1, 2]
        assert authorized
        allowed = next(arg for arg in command if ".enabled_tools=" in arg)
        assert "read_learning_evidence" in allowed
        assert all(
            name not in allowed
            for name in (
                "prepare_learning_question",
                "read_learning_material",
                "read_learning_history",
                "read_learning_source",
            )
        )

        async def run():
            async with client(command, environment) as sdk:
                assert not offsets
                opened = await sdk.call_tool(
                    "read_learning_evidence",
                    {
                        "seed_id": "Q1",
                        "sources": [{"source_locator": "https://example.test/browse/A-2"}],
                    },
                )
                assert not opened.is_error, opened
                assert [r["page"]["offset"] for r in opened.structured_content["reads"]] == [
                    0,
                    1,
                    2,
                ]
                candidates = await sdk.call_tool(
                    "lookup_investigations",
                    {
                        "query": {
                            "seed_id": "Q1",
                            "question": "What remains open?",
                            "resolution_need": "A test.",
                        }
                    },
                )
                assert not candidates.is_error, candidates
                proof = candidates.structured_content
                assert [record["investigation_id"] for record in proof["items"]] == [
                    "existing-0",
                    "existing-1",
                ]
                assert proof["continuation"] is None
                response = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": "Q1",
                        "result": {"decision": "no_candidate", "reason": "Settled."},
                    },
                )
                assert response.structured_content["status"] == "accepted", response

        asyncio.run(run())
        Path(command[command.index("--output-last-message") + 1]).write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    CodexCliProvider(
        CodexCliConfig(native_context_characters=200_000), tool_runner=runner
    ).run_learning_pass_with_tools(
        LearningDiscoveryRequest(
            learning_run_id="metered-resume-evidence",
            frontier_entries=(
                LearningFrontierEntry(
                    learning_sequence=1,
                    entry_id="entry",
                    entry_version_id="entry-0",
                    object_id="project",
                    object_name="Project",
                    dimension="ownership",
                    statement="Ownership remains qualified.",
                ),
            ),
        ),
        lambda _: (_ for _ in ()).throw(AssertionError("Must not rediscover")),
        lambda _: question,
        resume_seed_ids=("seed",),
    )
    assert offsets == [0, 1]
    assert source_offsets == [0, 1, 2]
    assert len(outcomes) == 1
