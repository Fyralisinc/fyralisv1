"""The metered Learning session carries completed input forward to the next native question."""

import asyncio
import json
import subprocess
from dataclasses import replace
from pathlib import Path

from fyralis.foundation import EvidenceId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import native_stage_terminal
from fyralis.retrieval import SourceReadPage
from fyralis.semantic_loop.learning import LearningSourceMetadata
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryRequest, LearningFrontierEntry
from tests.providers.test_learning_phase_deadlines import _page, _question
from tests.support.native_mcp import client


def test_metered_pass_prepares_next_question_after_acceptance():
    base = _question()
    outcomes, prepared, batches = {}, [], []
    locators = ("https://example.test/browse/A-1", "https://example.test/browse/A-2")
    pages = {
        locator: SourceReadPage.model_validate_json(json.dumps({
            **_page(locator, 0), "total_records": 1, "next_offset": None,
        }))
        for locator in locators
    }
    trajectory = base.initial.trajectories[0]
    entries = tuple(
        entry.model_copy(update={"source_metadata": (LearningSourceMetadata(
            evidence_id="source", source_locator=locator,
        ),)})
        for entry, locator in zip(trajectory.entries, locators, strict=False)
    )

    def prepare(seed):
        prepared.append(seed)
        context = base.initial.model_copy(update={
            "seed_id": seed, "working_explanation": "A supported source account.",
            "trajectories": (trajectory.model_copy(update={"entries": entries}),),
        })

        def submit(result):
            outcomes[seed] = result
            return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

        def read_selected(sources, reusable, remaining):
            assert sources == {locator: frozenset({EvidenceId("source")}) for locator in locators}
            batches.append((seed, tuple(page.source_locator for page in reusable)))
            return tuple(pages[locator] for locator in sources)

        return replace(
            base, initial=context, current=lambda: context, submit=submit,
            outcome=lambda: outcomes.get(seed),
            trigger_entry_version_ids=tuple(entry.entry_version_id for entry in entries),
            checkpoint_budget=lambda _: {
                "status": "budget_paused", "checkpoint": {"reason": "question_yield"},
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
                selection = await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
                assert not selection.is_error
                first, second = selection.structured_content["seed_ids"]
                initial = selection.structured_content["prepared_question"]
                assert initial["seed_id"] == first
                assert tuple(page["source_locator"] for page in initial["selected_source_pages"]) == locators
                response = await sdk.call_tool("submit_learning_result", {
                    "seed_id": first, "result": {"decision": "no_candidate", "reason": "Settled first."},
                })
                assert not response.is_error
                next_question = response.structured_content["prepared_question"]
                assert next_question["seed_id"] == second
                assert tuple(next_question["reused_source_locators"]) == locators
                assert "selected_source_pages" not in next_question
                assert not terminal.is_set()
                response = await sdk.call_tool("submit_learning_result", {
                    "seed_id": second, "result": {"decision": "no_candidate", "reason": "Settled next."},
                })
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
            frontier_entries=(LearningFrontierEntry(
                learning_sequence=1, entry_id="entry", entry_version_id="entry-0",
                object_id="project", object_name="Project", dimension="ownership",
                statement="Ownership remains qualified.",
            ),),
        ),
        lambda _: ("first", "second"),
        prepare,
    )
    assert prepared == list(outcomes) == ["first", "second"]
    assert batches == [("first", ()), ("second", locators)]
