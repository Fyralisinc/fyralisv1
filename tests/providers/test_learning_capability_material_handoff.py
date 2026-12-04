"""Exact capability support reads use existing body projection without granting support."""

import asyncio
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig
from fyralis.semantic_loop.capability_inquiries import CapabilityNeed
from fyralis.semantic_loop.scientific_learning import (
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.providers.test_learning_restore import _selected_investigation, _through_sdk
from tests.providers.test_learning_selection_preparation import _drive, _question
from tests.semantic_loop.test_capability_frontier_selection import (
    _observed_batch,
    _publish_wide_capability,
)
from tests.support.native_mcp import client

REAL_POPEN = subprocess.Popen


def test_native_capability_reference_hydrates_once_then_binds_only_delivered_tail():
    from fyralis.semantic_loop.capabilities import CapabilityView
    from tests.capabilities.test_core import apply, create

    first = _question()
    history = first.initial.trajectories[0]
    tails = tuple(
        history.entries[0].model_copy(
            update={
                "entry_version_id": f"cap-tail-{number}",
                "statement": f"Complete qualification {number}. " * 800,
            }
        )
        for number in (1, 2)
    )
    current = [
        first.initial.model_copy(
            update={
                "target_entry_version_id": None,
                "working_explanation": (
                    "The selected qualifications retain a bounded unresolved outcome."
                ),
            }
        )
    ]
    allowed, reads, hydrated, bound = [True], [], [], []
    accepted = Mock(
        return_value={"status": "accepted", "outcome": {"disposition": "investigation"}}
    )

    def authorize(ids, *, hydrate_ids=()):
        reads.append((ids, hydrate_ids))
        if not allowed[0]:
            raise ValueError("Selected capability support was withdrawn")
        if not hydrate_ids:
            return None
        hydrated.append(hydrate_ids)
        selected = tuple(entry for entry in tails if entry.entry_version_id in hydrate_ids)
        return (history.model_copy(update={"entries": selected}),) if selected else None

    def bind(ids):
        if not allowed[0]:
            raise ValueError("Selected capability support was withdrawn")
        bound.append(ids)
        selected = tuple(entry for entry in tails if entry.entry_version_id in ids)
        existing = current[0].trajectories[0]
        current[0] = current[0].model_copy(
            update={
                "trajectories": (
                    existing.model_copy(update={"entries": (*existing.entries, *selected)}),
                )
            }
        )

    (record,) = apply((create(),))
    step = record.definition.steps[0]
    observations = tuple(
        step.support[0].model_copy(
            update={
                "entry_version_id": entry.entry_version_id,
                "quote": entry.statement[:2_000],
            }
        )
        for entry in tails
    )
    record = record.model_copy(
        update={
            "definition": record.definition.model_copy(
                update={
                    "steps": (step.model_copy(update={"support": observations}),),
                }
            )
        }
    )

    def capabilities(query):
        # Native records issue exact references before their bodies enter this question.
        return {
            "capabilities": [CapabilityView(record=record).model_dump(mode="json")],
            "next_offset": None,
        }

    question = replace(
        first,
        initial=current[0],
        current=lambda: current[0],
        authorize_material=authorize,
        bind_material=bind,
        submit=accepted,
        read_capabilities=capabilities,
    )

    async def actor(sdk):
        selected = (
            await sdk.call_tool(
                "select_learning_questions",
                {
                    "result": {"seeds": []},
                },
            )
        ).structured_content["prepared_question"]
        seed_id = selected["seed_id"]
        eligibility = selected["eligible_entry_version_ids"]
        catalog = (
            await sdk.call_tool(
                "read_learning_capabilities",
                {
                    "seed_id": seed_id,
                    "query": {"query": "Known capability"},
                },
            )
        ).structured_content
        ids = [
            r["entry_version_id"]
            for r in catalog["capabilities"][0]["record"]["definition"]["steps"][0]["support"]
        ]
        assert not set(ids) & set(eligibility)
        ordinary = (
            await sdk.call_tool(
                "read_learning_material",
                {
                    "seed_id": seed_id,
                    "entry_version_ids": ids,
                },
            )
        ).structured_content
        assert [entry["entry_version_id"] for entry in ordinary["entries"]] == ids[:1]
        assert ordinary["remaining_entry_version_ids"] == ids[1:]
        assert ordinary["support_eligible_entry_version_ids"] == []
        assert not bound and hydrated == [("cap-tail-1", "cap-tail-2")]
        restored = (
            await sdk.call_tool(
                "prepare_learning_question",
                {
                    "seed_id": seed_id,
                },
            )
        ).structured_content
        assert restored["eligible_entry_version_ids"] == eligibility
        assert restored["index"] == []
        repeated = (
            await sdk.call_tool(
                "read_learning_material",
                {
                    "seed_id": seed_id,
                    "entry_version_ids": ids[:1],
                },
            )
        ).structured_content
        assert repeated["entries"] == ordinary["entries"]
        assert reads[-1] == (("cap-tail-1",), ()) and len(hydrated) == 1
        allowed[0] = False
        denied = await sdk.call_tool(
            "read_learning_material",
            {
                "seed_id": seed_id,
                "entry_version_ids": ids[:1],
            },
        )
        assert denied.is_error and "withdrawn" in denied.content[0].text
        assert not bound
        allowed[0] = True
        page = (
            await sdk.call_tool(
                "read_learning_material",
                {
                    "seed_id": seed_id,
                    "entry_version_ids": ids,
                },
            )
        ).structured_content
        assert [entry["entry_version_id"] for entry in page["entries"]] == ids[:1]
        assert page["remaining_entry_version_ids"] == ids[1:]
        assert page["support_eligible_entry_version_ids"] == []
        assert not bound and len(hydrated) == 1
        effect = _selected_investigation(ids, tails)
        unread = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": seed_id,
                    "result": effect,
                },
            )
        ).structured_content
        assert unread["code"] == "observations_not_read"
        assert unread["entry_version_ids"] == ids[1:]
        assert not bound and not accepted.called
        last = (
            await sdk.call_tool(
                "read_learning_material",
                {
                    "seed_id": seed_id,
                    "entry_version_ids": ids[1:],
                },
            )
        ).structured_content
        assert last["support_eligible_entry_version_ids"] == []
        assert last["entries"][0]["entry_version_id"] == ids[1]
        assert not bound and len(hydrated) == 1
        unknown = await sdk.call_tool(
            "read_learning_material",
            {
                "seed_id": seed_id,
                "entry_version_ids": ["S999999"],
            },
        )
        assert unknown.is_error and "Unknown S reference" in unknown.content[0].text
        completed = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": seed_id,
                "result": effect,
            },
        )
        assert completed.structured_content["status"] == "accepted", completed
        assert bound == [("cap-tail-1", "cap-tail-2")]
        assert len(hydrated) == 1 and accepted.call_count == 1
        assert {e.entry_version_id for h in current[0].trajectories for e in h.entries} >= {
            "cap-tail-1",
            "cap-tail-2",
        }

    _drive(
        lambda tools: _through_sdk(tools, actor),
        Mock(return_value=("seed",)),
        Mock(return_value=question),
    )


def test_native_legal_wide_capability_reads_omitted_support_then_assesses_and_cold_replays(
    operations_env,
    monkeypatch,
    tmp_path,
    record_property,
):
    e = operations_env
    _observed_batch(
        e,
        "wide-provider-paperwork",
        {
            f"unrelated-history-{index}": (
                f"CementCo historical paperwork serial{index}; capacity is unconfirmed."
            )
            for index in range(65)
        },
    )
    wide = _publish_wide_capability(e, monkeypatch)
    loop = e.app.scientific_learning_loop
    run = RunId("native-wide-capability-review")
    snapshot = e.app.retrieval.freeze_snapshot(e.tenant, e.origin, run)
    frontier = ScientificLearningFrontierRequest(
        tenant_id=e.tenant,
        principal=e.origin,
        learning_run_id=run,
        learning_scope="company",
        capability_snapshot=snapshot,
        capability_need=CapabilityNeed(
            capability=wide,
            requested_outcome="Confirm dispatch capacity tomorrow",
            materiality="Reported procedure does not establish available physical capacity.",
        ),
    )
    seed = ScientificLearningSeedRequest(
        tenant_id=e.tenant,
        principal=e.origin,
        snapshot=snapshot,
        learning_scope="company",
    )
    report = {}

    def driver(command, prompt, workspace, timeout, environment, abort):
        async def actor():
            async with client(command, environment) as sdk:
                tools = {tool.name: tool for tool in (await sdk.list_tools()).tools}
                choices = tools["select_learning_questions"].input_schema["properties"]
                fields = choices["result"]["properties"]["seeds"]["items"]["properties"]
                selected = await sdk.call_tool(
                    "select_learning_questions",
                    {
                        "result": {
                            "seeds": [
                                {
                                    "hypothesis": (
                                        "Does this procedure establish dispatch capacity?"
                                    ),
                                    "why_useful": (
                                        "Preserve procedure separately from "
                                        "unknown available capacity."
                                    ),
                                    "focus_object_ids": fields["focus_object_ids"]["items"]["enum"][
                                        :1
                                    ],
                                    "source_entry_version_ids": fields["source_entry_version_ids"][
                                        "items"
                                    ]["enum"],
                                }
                            ]
                        }
                    },
                )
                assert not selected.is_error, selected
                prepared = selected.structured_content["prepared_question"]
                seed_id = prepared["seed_id"]
                record = max(
                    (view["record"] for view in prepared["capability_context"]),
                    key=lambda r: len(
                        {
                            ref["entry_version_id"]
                            for step in r["definition"]["steps"]
                            for ref in step["support"]
                        }
                    ),
                )
                support = {
                    ref["entry_version_id"]
                    for step in record["definition"]["steps"]
                    for ref in step["support"]
                }
                initial = set(prepared["eligible_entry_version_ids"])
                assert len(support) == 65
                assert len(fields["source_entry_version_ids"]["items"]["enum"]) <= 64
                tail = sorted(support - initial)
                assert tail
                unknown = await sdk.call_tool(
                    "read_learning_material",
                    {
                        "seed_id": seed_id,
                        "entry_version_ids": ["S999999"],
                    },
                )
                assert unknown.is_error and "Unknown S reference" in unknown.content[0].text
                read = (
                    await sdk.call_tool(
                        "read_learning_material",
                        {
                            "seed_id": seed_id,
                            "entry_version_ids": tail[:1],
                        },
                    )
                ).structured_content
                assert read["entries"][0]["entry_version_id"] == tail[0]
                assert read["support_eligible_entry_version_ids"] == []
                evidence_id = read["entries"][0]["source_metadata"][0]["evidence_id"]
                with e.connection_factory() as connection:
                    connection.execute(
                        "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
                        "WHERE evidence_id=%s",
                        (evidence_id,),
                    )
                try:
                    denied = await sdk.call_tool(
                        "read_learning_material",
                        {
                            "seed_id": seed_id,
                            "entry_version_ids": tail[:1],
                        },
                    )
                    assert denied.is_error
                    assert not (denied.structured_content or {}).get("entries")
                finally:
                    with e.connection_factory() as connection:
                        connection.execute(
                            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                            "WHERE evidence_id=%s",
                            (evidence_id,),
                        )
                reopened = (
                    await sdk.call_tool(
                        "read_learning_material",
                        {
                            "seed_id": seed_id,
                            "entry_version_ids": tail[:1],
                        },
                    )
                ).structured_content
                assert reopened["entries"] == read["entries"]
                restored = (
                    await sdk.call_tool(
                        "prepare_learning_question",
                        {
                            "seed_id": seed_id,
                        },
                    )
                ).structured_content
                assert (
                    restored["eligible_entry_version_ids"]
                    == (prepared["eligible_entry_version_ids"])
                )
                # The explicit assessment below chooses this complete read record;
                # the host owns fresh binding during submission.
                original = reopened["entries"][0]
                quote = original["statement"]
                chosen = next(
                    key
                    for key, value in prepared["capability_choices"].items()
                    if value["capability_id"] == record["capability_id"]
                )
                submission = {
                    "seed_id": seed_id,
                    "explanation": "The complete procedure retains65source references. Only "
                    "the selected exact omitted report was read; capacity remains unknown.",
                    "result": {
                        "decision": "no_candidate",
                        "reason": "Retain procedure; capacity is unknown.",
                        "read_coverage": {
                            "mode": "bounded",
                            "limits": [
                                "Only bounded initial State and one exact support were inspected.",
                            ],
                        },
                        "capability_review": {
                            "disposition": "retained",
                            "capabilities": [chosen],
                            "reason": "Procedure is distinct from availability.",
                        },
                        "request_assessment": {
                            "status": "unknown",
                            "summary": "Paperwork does not establish tomorrow's capacity.",
                            "missing_conditions": ["Current allocated capacity confirmation"],
                            "observations": [{"entry_version_id": tail[0], "quote": quote}],
                        },
                    },
                }
                # Omit the required review basis once, then correct exactly that
                # field using the already-delivered body and native feedback.
                rejected = (
                    await sdk.call_tool("submit_learning_result", submission)
                ).structured_content
                assert rejected["status"] == "rejected"
                assert rejected["remaining_corrections"] == 2
                assert rejected["issues"] == [
                    {
                        "path": "/result/capability_review/observations",
                        "code": "required",
                    }
                ]
                submission["result"]["capability_review"]["observations"] = [
                    {"entry_version_id": tail[0]}
                ]
                accepted = await sdk.call_tool("submit_learning_result", submission)
                if accepted.structured_content.get("status") != "accepted":
                    (tmp_path / "wide-native-rejection.json").write_text(
                        json.dumps(accepted.structured_content, indent=2)
                    )
                assert not accepted.is_error, accepted
                assert accepted.structured_content["status"] == "accepted", accepted
                report.update(
                    support=len(support),
                    initial=len(initial),
                    omitted=len(tail),
                    read=tail[0],
                    complete_statement=quote,
                )

        asyncio.run(actor())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    from tests.support.learning_authored_replay import SavedMcpLearningProvider

    provider = SavedMcpLearningProvider(CodexCliConfig(), tool_runner=driver)
    monkeypatch.setattr(loop, "_model", provider)
    outcome = loop.run_pass_with_tools(frontier, seed)
    assert outcome.status == "completed"
    assert outcome.outcomes[0].disposition == "no_candidate"
    records = [
        v.record.model_dump(mode="json")
        for v in loop.capabilities.get_many(
            e.origin,
            (wide,),
            review=False,
        )
    ]
    assert (
        len(
            {
                r["entry_version_id"]
                for step in records[0]["definition"]["steps"]
                for r in step["support"]
            }
        )
        == 65
    )
    with e.connection_factory() as connection:
        database = connection.info.dbname
        oid = connection.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()[0]
    payload = {
        "database": database,
        "oid": oid,
        "instant": e.clock.now().isoformat(),
        "cycles": [
            {
                "frontier": frontier.model_dump(mode="json"),
                "seed": seed.model_dump(mode="json"),
                "outcomes": [r.model_dump(mode="json") for r in outcome.outcomes],
            }
        ],
        "records": records,
    }
    saved = tmp_path / "wide-capability-cold.json"
    saved.write_text(json.dumps(payload))
    with monkeypatch.context() as child:
        child.setattr(subprocess, "Popen", REAL_POPEN)
        cold = subprocess.run(
            [sys.executable, "-m", "tests.support.learning_cross_cycle_cold", str(saved)],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
        )
    replay = json.loads(cold.stdout.splitlines()[-1])
    assert replay["passed"] and replay["provider_calls"] == 0
    record_property(
        "wide_capability_native",
        json.dumps({**report, "cold": replay, "database": database, "oid": oid}),
    )
