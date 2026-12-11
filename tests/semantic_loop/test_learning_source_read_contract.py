"""Correct source-read mistakes through actual native/standalone MCP and durable learning."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer, _LearningSourceReadFeedback
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop import learning_compat
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.test_learning_selection_preparation import _drive
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.capability_authoring import authored_capability_publication
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize("actor", ["native", "standalone"])
def test_source_read_correction_discovers_reads_publishes_and_cold_replays(
    connection_factory, instant, evidence_ledger, object_registry, tenant, actor, tmp_path
):
    locator = "jira://source-contract/READ-7"
    originals = []
    for ordinal in range(8):
        originals.append(
            commit_evidence(
                evidence_ledger,
                tenant,
                source="source-contract",
                item=str(ordinal),
                locator=locator if ordinal == 0 else f"{locator}/comment/{ordinal}",
                content=f"Rollback ownership {'registry' if ordinal == 0 else 'record'} {ordinal}. "
                "Deployment success remains unknown.",
            )
        )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="other-contract",
        item="ambiguous",
        locator="jira://other-contract/READ-7",
        content="Independent rollback ownership record; do not merge release episodes.",
    )
    for source in ("shared-one", "shared-two"):
        commit_evidence(
            evidence_ledger,
            tenant,
            source=source,
            item="shared-locator",
            locator="jira://shared/SHARED-8",
            content="Separate source instance record.",
        )
    diagnostics, settled = [], []

    def state():
        return loop._load_learning_conversation(seed, seed.seed_id)[1]

    async def exercise(sdk, seed_choice=None):
        scope = {} if actor == "standalone" else {"seed_id": seed_choice}
        before = state()
        for name, fields, field in (
            (
                "search_state_history",
                {"questions": ["rollback ownership"], "source_reads": ["A-197"]},
                "source_reads",
            ),
            ("read_learning_source", {"source_locator": "A-197"}, "source_locator"),
        ):
            rejected = await sdk.call_tool(name, {**scope, **fields})
            assert rejected.is_error, rejected
            feedback = rejected.structured_content
            assert feedback is not None, rejected
            assert feedback["status"] == "rejected" and not feedback["acknowledged"]
            schema = feedback["input_schema"]["properties"][field]
            reference = schema["items"] if field == "source_reads" else schema
            assert reference["pattern"] and "questions" in reference["description"]
            assert "A-197" not in json.dumps(feedback)
            assert state() == before

        async def expected_error(name, fields, code, field=None):
            before = state()
            response = await sdk.call_tool(name, {**scope, **fields})
            assert response.is_error, response
            feedback = response.structured_content
            assert feedback is not None and feedback["code"] == code, response
            assert _LearningSourceReadFeedback.model_validate(feedback).model_dump() == feedback
            assert feedback["field"] == (
                field or ("source_reads" if name == "search_state_history" else "source_locator")
            )
            assert "questions" in feedback["instruction"]
            assert "evidence gap" in feedback["instruction"]
            assert "READ-7" not in json.dumps(feedback)
            assert "MISSING-9" not in json.dumps(feedback)
            assert state() == before

        for name, fields in (
            (
                "search_state_history",
                {"questions": ["rollback ownership"], "source_reads": ["READ-7"]},
            ),
            ("read_learning_source", {"source_locator": "READ-7"}),
        ):
            await expected_error(name, fields, "ambiguous_source_reference")
        await expected_error(
            "read_learning_source",
            {"source_locator": "jira://shared/SHARED-8"},
            "ambiguous_source_reference",
        )
        for name, fields in (
            (
                "search_state_history",
                {
                    "questions": ["rollback ownership"],
                    "source_reads": ["jira://source-contract/MISSING-9"],
                },
            ),
            ("read_learning_source", {"source_locator": "jira://source-contract/MISSING-9"}),
        ):
            await expected_error(name, fields, "source_unavailable_in_snapshot")
        await expected_error(
            "search_state_history",
            {"questions": ["read READ-7"]},
            "ambiguous_source_reference",
            "questions",
        )
        await expected_error(
            "search_state_history",
            {"questions": ["read MISSING-9"]},
            "source_unavailable_in_snapshot",
            "questions",
        )
        await expected_error(
            "search_state_history",
            {"questions": ["read unsupported-7"]},
            "invalid_source_reference",
            "questions",
        )

        # Correction is an explicit discovery request, not a silent exact-read fallback.
        discovered = await sdk.call_tool(
            "search_state_history", {**scope, "questions": ["rollback ownership registry"]}
        )
        assert not discovered.is_error, discovered

        def locators(value):
            if isinstance(value, dict):
                return ({value["source_locator"]} if "source_locator" in value else set()) | {
                    found for child in value.values() for found in locators(child)
                }
            if isinstance(value, list):
                return {found for child in value for found in locators(child)}
            return set()

        assert locator in locators(discovered.structured_content)
        exact = await sdk.call_tool(
            "search_state_history",
            {**scope, "questions": ["rollback ownership registry"], "source_reads": [locator]},
        )
        assert not exact.is_error, exact
        # Same questions + a previous exact scope enters the alias-reuse shortcut.
        await expected_error(
            "search_state_history",
            {
                "questions": ["rollback ownership registry"],
                "source_reads": ["jira://source-contract/MISSING-9"],
            },
            "source_unavailable_in_snapshot",
        )
        await expected_error(
            "search_state_history",
            {"questions": ["rollback ownership registry"], "source_reads": ["READ-7"]},
            "ambiguous_source_reference",
        )
        continuation, pages = None, []
        while True:
            read = await sdk.call_tool(
                "read_learning_source",
                {**scope, "source_locator": locator, "continuation": continuation},
            )
            assert not read.is_error, read
            pages.append(read.structured_content)
            continuation = read.structured_content["continuation"]
            if continuation is None:
                break
        assert len(pages) >= 2
        assert {identifier for page in pages for identifier in page["evidence_ids"]} == {
            str(source.evidence_id) for source in originals
        }
        assert all(page["snapshot"] == seed.snapshot.model_dump(mode="json") for page in pages)
        if actor == "native":
            ids = exact.structured_content["eligible_entry_version_ids"]
            for start in range(0, len(ids), 6):
                read = await sdk.call_tool(
                    "read_learning_material",
                    {**scope, "entry_version_ids": ids[start : start + 6]},
                )
                assert not read.is_error, read
            explained = await sdk.call_tool(
                "finish_learning_explanation",
                {
                    **scope,
                    "explanation": "Retain source-qualified rollback ownership; "
                    "deployment success and causation remain unverified.",
                },
            )
            assert not explained.is_error, explained
            publication = await sdk.call_tool(
                "publish_learning_capabilities",
                {
                    **scope,
                    "publication": handles.display(
                        authored_capability_publication(_publication(state()))
                    ),
                },
            )
            assert not publication.is_error, publication
            assert publication.structured_content["status"] == "published"
        output = ScientificModel.test_learning_hypothesis(model, state())
        if actor == "native":
            wire = handles.display(native_effect(output, state()))
        else:
            wire = output.model_dump(
                mode="json",
                include={"decision", "reason", "assessment", "proposal", "search_questions"},
            )
            for field in ("capability", "novelty_reason", "reuse_investigation_id"):
                wire["proposal"].setdefault(field, None)
        result = await sdk.call_tool("submit_learning_result", {**scope, "result": wire})
        assert not result.is_error, result
        assert result.structured_content["status"] == "accepted"
        duplicate = await sdk.call_tool("submit_learning_result", {**scope, "result": wire})
        first_receipt = dict(result.structured_content)
        replay_receipt = dict(duplicate.structured_content)
        first_time = first_receipt.pop("session_time_budget", None)
        replay_time = replay_receipt.pop("session_time_budget", None)
        assert replay_receipt == first_receipt
        if first_time is None:
            assert replay_time is None
        else:
            assert replay_time["limit_seconds"] == first_time["limit_seconds"]
            assert replay_time["remaining_seconds"] <= first_time["remaining_seconds"]
        settled.append(result.structured_content)

    class Model(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, *, resume_seed_ids=None):
            nonlocal seed
            seed_id = (resume_seed_ids or select(self.discover_learning(discovery)))[0]
            seed = seed.model_copy(update={"seed_id": seed_id})
            question = prepare(seed_id)

            def invoke(tools):
                with CodexSearchMcpServer(
                    None, learning_pass_tools=tools, tool_result_sink=diagnostics.append
                ) as server:

                    async def drive():
                        async with (
                            httpx2.AsyncClient(
                                headers={"Authorization": f"Bearer {server.token}"}
                            ) as client,
                            streamable_http_client(server.url, http_client=client) as streams,
                            ClientSession(*streams) as sdk,
                        ):
                            await sdk.initialize()
                            focus = handles.display({"object_id": "project"})["object_id"]
                            source = handles.display({"entry_version_id": "entry-0"})[
                                "entry_version_id"
                            ]
                            selection = await sdk.call_tool(
                                "select_learning_questions",
                                {
                                    "result": {
                                        "seeds": [
                                            {
                                                "hypothesis": question.initial.hypothesis,
                                                "why_useful": question.initial.why_useful,
                                                "focus_object_ids": [focus],
                                                "source_entry_version_ids": [source],
                                            }
                                        ]
                                    }
                                },
                            )
                            assert (
                                not selection.is_error
                                and "seed_ids" in selection.structured_content
                            ), selection
                            (issued_seed,) = selection.structured_content["seed_ids"]
                            await exercise(sdk, issued_seed)

                    asyncio.run(drive())

            with patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles):
                _drive(invoke, lambda _: (seed_id,), lambda _: question)

    model = Model(write=True)
    model.supports_learning_read_tools = True
    handles = LearningHandles()
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    base_seed = seed
    if actor == "standalone":
        seed = seed.model_copy(
            update={"seed_id": learning_compat.run_frontier_once(loop, frontier).seed_ids[0]}
        )

    def transport(command, prompt, workspace, timeout, environment, abort=None):
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                await exercise(sdk)

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    if actor == "native":
        result = loop.run_pass_with_tools(frontier, seed)
        outcome = result.outcomes[0]
    else:
        provider = CodexCliProvider(
            CodexCliConfig(), tool_runner=transport, mcp_tool_result_sink=diagnostics.append
        )
        with patch.object(
            model,
            "test_learning_hypothesis_with_tools",
            provider.test_learning_hypothesis_with_tools,
            create=True,
        ):
            outcome = learning_compat.run_next_seed_with_tools(loop, seed)
    assert len(settled) == 1 and outcome.disposition == "learned_belief"
    assert outcome.state_write is not None
    feedback = [d["result"] for d in diagnostics if d.get("event") == "learning_tool_result"]
    assert sum(r.get("code") == "ambiguous_source_reference" for r in feedback) == 5
    assert sum(r.get("code") == "source_unavailable_in_snapshot" for r in feedback) == 4
    assert sum(r.get("code") == "invalid_source_reference" for r in feedback) == 1
    fresh_model = ScientificModel()
    fresh = restart(loop, fresh_model)
    if actor == "native":
        replay = fresh.run_pass_with_tools(frontier, base_seed)
        assert replay.replayed and replay.outcomes == result.outcomes
    else:
        replay = learning_compat.run_next_seed_with_tools(fresh, seed)
        assert replay.replayed and replay.state_write == outcome.state_write
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests

    # Reload the durable result in a truly fresh process with every model path blocked.
    with connection_factory() as connection:
        dsn = connection.info.dsn
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json, sys
from datetime import datetime
import psycopg
from fyralis.foundation import FrozenClock
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    PostgresInvestigationStore, PostgresObjectLocalStateStore, learning_compat,
)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import (
    PostgresScientificLearningLoop, ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
data = json.load(sys.stdin)
def connect():
    return psycopg.connect(data['dsn'])
def forbidden(*args, **kwargs):
    raise AssertionError('Fresh replay must never contact a model')
clock = FrozenClock(datetime.fromisoformat(data['instant']))
model = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden,
                         stage_preflight=forbidden)
store = PostgresObjectLocalStateStore(connect, clock=clock)
loop = PostgresScientificLearningLoop(connect, model, store,
    PostgresLearningStateWriter(connect, store, clock=clock),
    PostgresInvestigationStore(connect, clock=clock), clock=clock)
seed = ScientificLearningSeedRequest.model_validate_json(json.dumps(data['seed']))
if data['actor'] == 'native':
    frontier = ScientificLearningFrontierRequest.model_validate_json(json.dumps(data['frontier']))
    result = loop.run_pass_with_tools(frontier, seed.model_copy(update={'seed_id': None}))
    outcomes = [o.model_dump(mode='json') for o in result.outcomes]
else:
    result = learning_compat.run_next_seed_with_tools(loop, seed)
    outcomes = [result.model_dump(mode='json')]
assert result.replayed
print(json.dumps({'passed': True, 'fresh_process': True, 'models_blocked': True,
                  'outcomes': outcomes}))
""",
        ],
        input=json.dumps(
            {
                "dsn": dsn,
                "instant": instant.isoformat(),
                "actor": actor,
                "seed": seed.model_dump(mode="json"),
                "frontier": frontier.model_dump(mode="json"),
            }
        ),
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert child.returncode == 0, child.stderr
    cold = json.loads(child.stdout)
    assert cold["passed"] and cold["fresh_process"] and cold["models_blocked"]
    assert cold["outcomes"][0]["state_write"] == outcome.model_dump(mode="json")["state_write"]
    receipts = Path(os.environ.get("FYRALIS_TEST_RECEIPTS", str(tmp_path)))
    receipts.mkdir(parents=True, exist_ok=True)
    (receipts / f"source-read-correction-{actor}.json").write_text(
        json.dumps(
            {
                "passed": True,
                "actor": actor,
                "provider_free": True,
                "source_records_read": len(originals),
                "complete_pages": True,
                "malformed_arguments_corrected": True,
                "shorthand_errors_corrected": True,
                "alias_reuse_errors_corrected": True,
                "feedback_recorded": feedback,
                "accepted": settled[0],
                "outcome": outcome.model_dump(mode="json"),
                "fresh_process_replay": cold,
            },
            indent=2,
        )
        + "\n"
    )
    for source in originals:
        assert evidence_ledger.get(tenant, source.evidence_id, seed.principal).candidate == (
            source.candidate
        )
