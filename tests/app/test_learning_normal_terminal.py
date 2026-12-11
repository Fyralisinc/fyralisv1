"""Normal early terminal custody through the real PostgreSQL worker and MCP boundary."""

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectRegistry
from fyralis.providers import CodexCliConfig
from fyralis.retrieval import PostgresRetrieval
from tests.support.app_background_learning import _batches
from tests.support.learning_authored_replay import (
    SavedMcpLearningProvider,
    current_authored_arguments,
)
from tests.support.native_mcp import client
from tests.support.semantic_loop_scientific_learning import _runtime


def test_worker_early_terminal_restart_authority_correction_completion_and_cold(
    connection_factory, instant, tenant
):
    clock, contacts, captured, selected = [0.0], [], [], []

    def forbidden(*args, **kwargs):
        raise AssertionError("Provider or extra research contact forbidden")

    def runner(command, prompt, workspace, timeout, environment, abort):
        contacts.append(True)
        assert len(contacts) <= 3 and 0 < timeout <= 240

        async def actor():
            async with client(command, environment) as sdk:
                if len(contacts) == 1:
                    discovery = json.JSONDecoder().raw_decode(
                        prompt.split("FROZEN FRONTIER\n", 1)[1]
                    )[0]
                    entries = discovery["frontier_entries"]
                    choice = {
                        "seeds": [
                            {
                                "ordinal": number + 1,
                                "hypothesis": (
                                    f"Does ownership explain readiness in case {number + 1}?"
                                ),
                                "why_useful": "Compare the issued readiness observations.",
                                "focus_object_ids": list(
                                    dict.fromkeys(row["object_id"] for row in entries[number::2])
                                )[:2],
                                "source_entry_version_ids": [
                                    row["entry_version_id"] for row in entries[number::2]
                                ],
                            }
                            for number in range(2)
                        ]
                    }
                    result = await sdk.call_tool(
                        "select_learning_questions",
                        current_authored_arguments("select_learning_questions", {"result": choice}),
                    )
                    assert not result.is_error, result
                    selected.extend(result.structured_content["seed_ids"])
                    assert len(selected) == 2
                else:
                    pending = json.JSONDecoder().raw_decode(
                        prompt.split("Prepare and continue only these unfinished seed IDs: ", 1)[1]
                    )[0]
                    assert pending == ["Q1"]  # Fresh local handle for only the second seed.
                if len(contacts) == 3:
                    wrong = await sdk.call_tool("prepare_learning_question", {"seed_id": "Q99"})
                    assert wrong.is_error or wrong.structured_content.get("status") == "rejected"
                prepared = await sdk.call_tool(
                    "prepare_learning_question", {"seed_id": "Q1", "view": "restore"}
                )
                assert not prepared.is_error, prepared
                reference = next(
                    row for row in prepared.structured_content["index"] if row["kind"] == "observed"
                )
                material = await sdk.call_tool(
                    "read_learning_material",
                    {"seed_id": "Q1", "entry_version_ids": [reference["entry_version_id"]]},
                )
                assert not material.is_error, material
                entry = material.structured_content["entries"][0]
                clock[0] = 120.0
                if len(contacts) == 2:
                    return  # Valid early final; no accepted result and no elapsed deadline.
                reason = "The read observation supports no new reusable scientific claim."
                result = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": "Q1",
                        "explanation": reason,
                        "result": {
                            "decision": "no_candidate",
                            "reason": reason,
                            "capability_review": {
                                "disposition": "not_supported",
                                "reason": "This fixture establishes no reusable program.",
                                "observations": [
                                    {
                                        "entry_version_id": entry["entry_version_id"],
                                        "quote": entry["statement"],
                                    }
                                ],
                            },
                        },
                    },
                )
                assert result.structured_content["status"] == "accepted", result

        asyncio.run(actor())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text("{}")
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = SavedMcpLearningProvider(
        CodexCliConfig(executable="/providers-disabled/codex", timeout_seconds=240),
        runner=forbidden,
        tool_runner=runner,
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    loop, _, request = _runtime(
        connection_factory, instant, ledger, registry, tenant, provider, fallback_owner=True
    )

    def worker():
        return BackgroundLearningWorker(
            connection_factory, loop, PostgresRetrieval(connection_factory)
        )

    first_worker = worker()
    original_run = first_worker._run_learning_pass

    def capture(frontier, seed, result, **kwargs):
        captured.append((frontier, seed))
        return original_run(frontier, seed, result, **kwargs)

    _batches(connection_factory, request.principal, 1, 5)
    with (
        patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]),
        patch.object(first_worker, "_run_learning_pass", side_effect=capture),
    ):
        first = first_worker.run_once(
            request.principal,
            max_passes=1,
            hold_on_failure=True,
            fallback_owner_object_id=request.fallback_owner_object_id,
        )
    assert first["status"] == "budget_paused" and len(contacts) == 1
    frontier, seed = captured[0]
    with connection_factory() as c:
        prefix = c.execute(
            "SELECT seed_id,terminal_outcome FROM semantic_runs.learning_seeds "
            "WHERE learning_run_id=%s AND status='completed' ORDER BY seed_ordinal",
            (str(frontier.learning_run_id),),
        ).fetchall()
    assert len(prefix) == 1
    clock[0] = 0
    with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
        paused = worker().run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert paused["status"] == "budget_paused" and len(contacts) == 2
    with connection_factory() as c:
        checkpoint = c.execute(
            "SELECT budget_checkpoint FROM semantic_runs.learning_passes WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone()[0]
        assert checkpoint["reason"] == "question_yield"
        assert checkpoint["pending_tool"]["tool"] == "contact_ended"
        assert len(checkpoint["paused_seed_ids"]) == 1
        c.execute("UPDATE evidence.items SET access_compartments=ARRAY['withdrawn']")
    blocked = worker().run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert blocked["status"] == "failed" and len(contacts) == 2
    assert blocked["error_type"] == "SemanticInputDenied"
    with connection_factory() as c:
        c.execute("UPDATE evidence.items SET access_compartments=ARRAY[]::text[]")
    clock[0] = 0
    with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
        recovered = worker().resume_failed(request.principal, first["job_id"], max_passes=1)
        assert recovered["status"] == "budget_paused" and len(contacts) == 2
        completed = worker().run_once(request.principal, max_passes=1, hold_on_failure=True)
    assert completed["status"] == "completed" and len(contacts) == 3, completed.get("error")
    assert completed["processed_through_sequence"] == completed["observed_through_sequence"]
    assert worker().inspect_job(request.principal, completed["job_id"])["previous_failures"] == [
        blocked
    ]
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT seed_id,terminal_outcome FROM semantic_runs.learning_seeds "
                "WHERE seed_id=%s",
                (prefix[0][0],),
            ).fetchall()
            == prefix
        )
    with patch.object(provider, "_tool_runner", side_effect=forbidden):
        replay = loop.run_pass_with_tools(frontier, seed)
    assert replay.replayed and replay.status == "completed" and len(contacts) == 3
