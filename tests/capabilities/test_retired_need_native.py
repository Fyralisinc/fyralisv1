"""Fresh retired-capability assessments correct and replay through native owners."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop.capabilities import CapabilityReference
from fyralis.semantic_loop.capability_inquiries import CapabilityNeed
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryOutput, LearningSeedProposal
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.support.native_mcp import client

REAL_POPEN = subprocess.Popen


def test_native_retired_need_corrects_without_reopening_execution_then_cold_replays(
    operations_env, monkeypatch, tmp_path, record_property
):
    env = operations_env
    loop = env.app.scientific_learning_loop
    first = CapabilityReference(capability_id=env.learning.record.capability_id, version=1)
    current = first
    diagnostics = []
    cycles = []
    retire = True

    def driver(discovery, select, prepare, **options):
        references = LearningHandles()
        references.issue(discovery.model_dump(mode="json"))
        provider = CodexCliProvider(CodexCliConfig())
        selected_question = None

        def capture(seed_id):
            nonlocal selected_question
            selected_question = prepare(seed_id)
            return selected_question

        def runner(command, text, workspace, timeout, child_env, abort):
            async def actor():
                nonlocal current
                async with client(command, child_env) as sdk:
                    selection = LearningDiscoveryOutput(
                        seeds=(
                            LearningSeedProposal(
                                ordinal=1,
                                hypothesis="Can this exact capability support the requested work?",
                                why_useful="Retired history cannot authorize work.",
                                focus_object_ids=tuple(
                                    sorted({e.object_id for e in discovery.frontier_entries})
                                ),
                                source_entry_version_ids=tuple(
                                    e.entry_version_id for e in discovery.frontier_entries
                                ),
                            ),
                        )
                    )
                    chosen = await sdk.call_tool(
                        "select_learning_questions",
                        {
                            "result": references.display(
                                selection.model_dump(
                                    mode="json",
                                    exclude={"seeds": {"__all__": {"ordinal"}}},
                                )
                            )
                        },
                    )
                    assert not chosen.is_error, chosen
                    sid = chosen.structured_content["seed_ids"][0]
                    packet = chosen.structured_content["prepared_question"]
                    refs = await sdk.call_tool(
                        "read_learning_capabilities",
                        {
                            "seed_id": sid,
                            "query": {
                                "references": [
                                    next(
                                        choice
                                        for choice, reference in packet[
                                            "capability_choices"
                                        ].items()
                                        if reference == current.model_dump(mode="json")
                                    )
                                ]
                            },
                        },
                    )
                    assert not refs.is_error, refs
                    if retire:
                        publication = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {
                                "seed_id": sid,
                                "publication": {
                                    "changes": [
                                        {
                                            "key": "retire",
                                            "operation": "retire",
                                            "target": next(iter(packet["capability_choices"])),
                                        }
                                    ]
                                },
                                "explanation": "Retired history grants no work.",
                            },
                        )
                        assert publication.structured_content["status"] == "published", publication
                        record = publication.structured_content["capabilities"][0]["record"]
                        current = CapabilityReference(
                            capability_id=record["capability_id"], version=record["version"]
                        )
                    else:
                        assert selected_question.current().capability_need.capability.version == 2
                        assert (
                            selected_question.current().capability_context[0].record.status
                            == "retired"
                        )
                    material = await sdk.call_tool(
                        "read_learning_material",
                        {
                            "seed_id": sid,
                            "entry_version_ids": [packet["eligible_entry_version_ids"][0]],
                        },
                    )
                    assert not material.is_error, material
                    entry = material.structured_content["entries"][0]
                    model_ref = entry["entry_version_id"]
                    # These are authored semantic test decisions, not a real model or a
                    # claim that the stored deployment report alone entails retirement.
                    effect = {
                        "decision": "no_candidate",
                        "reason": "Retain the request-specific retirement assessment.",
                        "request_assessment": {
                            "status": "supported",
                            "summary": "The request is prospectively supported.",
                            "observations": [
                                {"entry_version_id": model_ref, "quote": entry["statement"]}
                            ],
                        },
                    }
                    if not retire:
                        effect["capability_review"] = {
                            "disposition": "not_supported",
                            "capabilities": [],
                            "reason": "Retired ability cannot be retained for new work.",
                            "observations": [
                                {"entry_version_id": model_ref, "quote": entry["statement"]}
                            ],
                        }
                    kwargs = {
                        "seed_id": sid,
                        "result": effect,
                        "explanation": "Retired current version blocks work.",
                    }
                    bad = await sdk.call_tool("submit_learning_result", kwargs)
                    assert bad.structured_content["status"] == "rejected", bad
                    assert "retired capability" in str(bad.structured_content)
                    effect["request_assessment"].update(
                        status="blocked",
                        summary="Retired capability; no commitment is authorized.",
                    )
                    good = await sdk.call_tool("submit_learning_result", kwargs)
                    assert good.structured_content["status"] == "accepted", good.structured_content
                    diagnostics.append(
                        {
                            "need_version": discovery.capability_need.capability.version,
                            "rejected_status": "supported",
                            "corrected_status": "blocked",
                        }
                    )

            asyncio.run(actor())
            Path(command[command.index("--output-last-message") + 1]).write_text(
                '{"status":"completed"}'
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        provider._tool_runner = runner
        provider.run_learning_pass_with_tools(discovery, select, capture, **options)

    monkeypatch.setattr(env.learning, "run_learning_pass_with_tools", driver)
    need = CapabilityNeed(
        capability=first,
        requested_outcome="Dispatch the requested cement",
        materiality="A retired operating capability cannot support a new commitment.",
    )
    for ordinal in (1, 2):
        command = f"retired-assessment-{ordinal}"
        review = env.app.capability_inquiries.review(env.origin, need, command)
        assert review.result.status == "completed"
        assert review.assessment.status == "blocked" and review.assessment.capability == current
        frontier, seed = env.app.capability_inquiries._saved_requests(
            env.origin, review.learning_run_id
        )
        cycles.append(
            {
                "frontier": frontier.model_dump(mode="json"),
                "seed": seed.model_dump(mode="json"),
                "outcomes": [o.model_dump(mode="json") for o in review.result.outcomes],
            }
        )
        retire = False
        need = need.model_copy(update={"capability": current})
    assert current.version == 2
    view = loop.capabilities.get(env.origin, current)
    assert view.record.status == "retired"
    with env.connection_factory() as c:
        database, oid = c.execute(
            "SELECT current_database(),oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    data = {
        "database": database,
        "oid": oid,
        "instant": env.clock.now().isoformat(),
        "cycles": cycles,
        "records": [view.record.model_dump(mode="json")],
    }
    input_file = tmp_path / "retired-cold.json"
    input_file.write_text(json.dumps(data))
    with patch("subprocess.Popen", REAL_POPEN):
        cold = subprocess.run(
            [sys.executable, "tests/support/learning_cross_cycle_cold.py", str(input_file)],
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": ".:src"},
        )
    assert cold.returncode == 0, cold.stdout + cold.stderr
    proof = json.loads(cold.stdout)
    assert proof["passed"] and proof["provider_calls"] == 0
    assert proof["sql"].get("write_attempts", 0) == 0
    record_property("retired_need_native", json.dumps({"correction": diagnostics, "cold": proof}))
