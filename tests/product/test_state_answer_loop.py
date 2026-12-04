"""Native qualified State publication -> product selection correction -> durable cold read."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.product.ask import ProductAskHttpApp
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from tests.capabilities.test_inquiry_loop import CONFIG, NoModel
from tests.capabilities.test_source_support_loop import NativeAuthor
from tests.product.test_unified_ask import request
from tests.retrieval.conftest import bind_objects, principal, register_object
from tests.support.ask_turn_wire import answer_ask_turn, ask_turn_packet
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client

DECISION = "AssemblyCo selected signed packages. The wider distribution policy remains open."
RECOVERY = (
    "AssemblyCo reports recovery complete. Bulk recovery requires the limiter fix; "
    "small batches are the alternative. Mainnet deployment remains unverified."
)


class FocusedAuthor(NativeAuthor):
    def transport(self, command, prompt, workspace, timeout, environment, abort=None):
        assert "REUSABLE QUALIFIED ANSWERS" in prompt
        self.contacts += 1
        context = self.context
        owner = next(o for o in context.objects if o.canonical_name == "AssemblyCo")
        basis = context.trigger_evidence_handles[0].token
        rows = [
            dict(
                decision="current",
                stable_question=question,
                current_answer=answer,
                admission_path="direct_durable",
                consequence="Changes release understanding.",
                basis_evidence_handles=[basis],
                contextual_objects=[],
            )
            for question, answer in (
                ("What package format was selected?", DECISION),
                ("What recovery is reported and under which conditions?", RECOVERY),
            )
        ]
        proposal = {
            "identity_batch": None,
            "response": {
                "kind": "finalize",
                "objects": [{"object": owner.object.token, "beliefs": rows, "remove": []}],
                "open_investigations": [],
                "investigation_decisions": [],
            },
        }

        async def publish():
            async with client(command, environment) as sdk:
                staged = await sdk.call_tool("stage_state_changes", {"submission": proposal})
                assert not staged.is_error, staged
                checked = await assess_fixture_support(sdk, staged)
                assert checked.structured_content["settled"], checked.structured_content

        asyncio.run(publish())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": {"done": True}})
        )
        return subprocess.CompletedProcess(command, 0, "", "")


def test_native_focused_answers_correct_selection_save_and_cold_read(
    connection_factory,
    postgres_database_url,
    tenant,
    instant,
):
    attempted = []

    def select(command, prompt, workspace, timeout):
        route_packet = ask_turn_packet(prompt)
        if route_packet is not None:
            return answer_ask_turn(command, route_packet, {})
        wire = json.JSONDecoder().raw_decode(prompt.split("QUESTION_RECORDS_JSON\n")[1])[0]
        entries = [e for t in wire["object_local_states"] for e in t["entries"]]
        assert {e["statement"] for e in entries} == {DECISION, RECOVERY}
        attempted.append(wire)
        if len(attempted) == 1:
            segments = [{"state_answer": "stale-version"}]
        else:
            assert any("segments.state_answer" in str(i) for i in wire["protocol_issues"])
            segments = [{"state_answer": e["entry_version_id"]} for e in entries]
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": segments,
                            "coverage_statement": "Two source-supported company answers.",
                        }
                    ],
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    reader = ProductAskCliProvider(CodexCliConfig(), runner=select)
    app = compose_runtime(
        connection_factory,
        reader,
        identity_model=NoModel(),
        scientific_learning_model=NoModel(),
        semantic_config=CONFIG,
        clock=FrozenClock(instant),
    )
    owner = register_object(app.objects, tenant, "AssemblyCo", "assembly-company")
    viewer = principal(tenant)
    app.evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id="assembly",
            descriptor_version=1,
            source_type="report",
            semantic_role="Company report",
            authority_notes="Attributed report",
            freshness_notes="Current report",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    evidence = app.evidence.append_for_identity(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id="assembly",
            source_item_key="report",
            revision_key="r1",
            kind=EvidenceKind.MESSAGE,
            content=DECISION + " " + RECOVERY,
            source_locator="fixture://assembly/report",
            attributes=(("native_signal_type", "human_feedback.event.content"),),
            access=AccessLabel(tenant_id=tenant),
        ),
        "assembly-report",
    ).evidence
    bind_objects(app.objects, evidence, (owner,), viewer)
    learner = FocusedAuthor(connection_factory)
    result = SharedIdentityBatchRunner(app, learner, CONFIG).run(viewer, (evidence.evidence_id,))
    assert result.acknowledged and result.batch.status == "complete"
    assert learner.contacts == 1
    http = ProductAskHttpApp(app.answering, authenticate=lambda _: viewer)

    async def run():
        status, answer = await request(
            http,
            (),
            "/ask",
            "POST",
            {
                "request_id": "assembled-native",
                "mode": "quick_answer",
                "question": (
                    "What does AssemblyCo know about its release decision and recovery conditions?"
                ),
            },
        )
        if status == 202:
            status, answer = await request(
                http, (), "/ask/" + answer["conversation_id"] + "/events"
            )
        assert status == 200 and answer["status"] == "completed", answer
        assert {s["text"] for s in answer["segments"]} == {DECISION, RECOVERY}
        assert all(s["citations"] for s in answer["segments"])
        return answer

    answer = asyncio.run(run())
    assert len(attempted) == 2
    script = """
import asyncio,json,sys,psycopg
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from scripts.serve_company_preview import NoModel
from tests.product.test_unified_ask import request
v=json.load(sys.stdin)
def connect(): return psycopg.connect(v['dsn'])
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
                "principal": viewer.model_dump(mode="json"),
                "request_id": answer["conversation_id"],
                "expected": answer["segments"],
            }
        ),
        capture_output=True,
        text=True,
        timeout=40,
        env=os.environ | {"PYTHONPATH": "src:."},
    )
    assert cold.returncode == 0, cold.stderr
