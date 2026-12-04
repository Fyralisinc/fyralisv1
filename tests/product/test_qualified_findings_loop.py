"""Qualified findings cross the real product author, correction, save and cold reader."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectRegistry
from fyralis.product.ask import ProductAskHttpApp
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from tests.product.test_unified_ask import request
from tests.retrieval.conftest import principal, register_object
from tests.support.ask_turn_wire import answer_ask_turn, ask_turn_packet
from tests.support.semantic_loop_state_discovery import seed


@pytest.mark.parametrize("compose_state", [False, True], ids=["selection", "composition"])
def test_current_product_corrects_an_old_answer_shape_and_cold_reads_complete_findings(
    connection_factory,
    postgres_database_url,
    tenant,
    instant,
    compose_state,
):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    owner = register_object(objects, tenant, "Release recovery", "qualified-recovery")
    seed(
        connection_factory,
        ledger,
        objects,
        tenant,
        owner,
        "Recovery was reported complete. Bulk reset requires the concurrency fix; "
        "small batches are the alternative. Release deployment remains unverified. "
        "The records do not identify which recovery route was used.",
    )
    dependencies = register_object(
        objects, tenant, "Release dependency approach", "qualified-dependencies"
    )
    dependency_answer = (
        "The team reported pinning release dependencies by tags. "
        "The wider release policy remains open."
    )
    seed(connection_factory, ledger, objects, tenant, dependencies, dependency_answer)
    viewer = principal(tenant)
    attempts = []

    errors = []

    def respond(command, prompt, workspace, timeout):
        route_packet = ask_turn_packet(prompt)
        if route_packet is not None:
            return answer_ask_turn(command, route_packet, {})
        wire = json.JSONDecoder().raw_decode(prompt.split("QUESTION_RECORDS_JSON\n", 1)[1])[0]
        entries = [e for target in wire["object_local_states"] for e in target["entries"]]
        assert any("small batches" in e["statement"] for e in entries)
        version = next(e["entry_version_id"] for e in entries if "small batches" in e["statement"])
        dependency_version = next(
            e["entry_version_id"] for e in entries if e["statement"] == dependency_answer
        )
        assert "one independently useful answer to a relevant part" in prompt
        assert "it need not answer the whole question" in prompt
        attempts.append(wire)
        if len(attempts) == 1:
            segment = {
                "text": "Recovery was reported complete.",
                "factual": True,
                "basis": [version],
            }
        else:
            assert wire["protocol_issues"], (
                "The author must receive actionable missing-field feedback"
            )
            assert any("claim" in str(issue) for issue in wire["protocol_issues"])
            segment = (
                {
                    "claim": "Recovery was reported complete.",
                    "conditions": [
                        "Bulk reset requires the concurrency fix; "
                        "small batches are the alternative."
                    ],
                    "uncertainty": [
                        "Release deployment remains unverified.",
                        "The records do not identify which recovery route was used.",
                    ],
                    "factual": True,
                    "basis": [version],
                }
                if compose_state
                else {"state_answer": version}
            )
        segments = [segment]
        if len(attempts) > 1:
            # One complete answer can cover a relevant part of a broader request.
            # Its open general policy must not erase its narrower reported practice.
            segments.append({"state_answer": dependency_version})
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": segments,
                            "coverage_statement": "Recorded scope.",
                        }
                    ],
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    def runner(*args):
        try:
            return respond(*args)
        except Exception as error:
            errors.append(repr(error))
            raise

    model = ProductAskCliProvider(CodexCliConfig(), runner=runner)
    app = compose_runtime(connection_factory, model)
    http = ProductAskHttpApp(app.answering, authenticate=lambda _: viewer)

    async def run():
        status, answer = await request(
            http,
            (),
            "/ask",
            "POST",
            {
                "request_id": "qualified-current",
                "question": "What is known about release work, recovery and dependencies?",
                "mode": "quick_answer",
            },
        )
        if status == 202:
            status, answer = await request(
                http, (), "/ask/" + answer["conversation_id"] + "/events"
            )
        assert status == 200 and answer["status"] == "completed", (answer, errors, len(attempts))
        assert len(attempts) == 2
        expected = (
            "Recovery was reported complete. Bulk reset requires the concurrency fix; "
            "small batches are the alternative. Release deployment remains unverified. "
            "The records do not identify which recovery route was used."
        )
        assert answer["segments"][0]["text"] == expected
        assert answer["segments"][0]["citations"]
        assert len(answer["segments"]) == 2
        assert answer["segments"][1]["text"] == dependency_answer
        assert answer["segments"][1]["citations"]
        row = app.answering.product_requests.read(viewer, answer["conversation_id"])
        assert (
            row["question_request"]["config"]["prompt_version"]
            == "product-ask-v37-source-wording"
        )
        return answer

    answer = asyncio.run(run())
    # A separate process can read only the persisted canonical answer. No author,
    # adapter, prompt mutation or qualification metadata is required to reconstruct it.
    script = """
import asyncio,json,sys,psycopg
from datetime import datetime
from fyralis.app import compose_runtime
from fyralis.foundation import FrozenClock,PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from scripts.serve_company_preview import NoModel
from tests.product.test_unified_ask import request
v=json.load(sys.stdin)
def connect():return psycopg.connect(v['dsn'])
app=compose_runtime(connect,NoModel())
who=PrincipalContext.model_validate_json(json.dumps(v['principal']))
http=ProductAskHttpApp(app.answering,authenticate=lambda _:who,allow_execution=False)
async def check():
 status,body=await request(http,(),'/ask/'+v['request_id'])
 assert status==200 and body['segments']==v['expected'],(status,body)
asyncio.run(check())
"""
    cold = subprocess.run(
        [sys.executable, "-c", script],
        input=json.dumps(
            {
                "dsn": postgres_database_url,
                "instant": instant.isoformat(),
                "principal": viewer.model_dump(mode="json"),
                "request_id": answer["conversation_id"],
                "expected": answer["segments"],
            }
        ),
        text=True,
        capture_output=True,
        timeout=60,
        env=os.environ | {"PYTHONPATH": ".:src"},
    )
    assert cold.returncode == 0, cold.stderr
