"""Existing State reconciliation, canonical membership and saved product consumption."""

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
from fyralis.providers.native_joint_policy import SEMANTIC_POLICY
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import RunMode
from fyralis.semantic_loop.prompts import trusted_instructions
from tests.capabilities.test_inquiry_loop import CONFIG, NoModel
from tests.capabilities.test_source_support_loop import NativeAuthor
from tests.product.test_unified_ask import request
from tests.retrieval.conftest import bind_objects, principal, register_object
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client

FORMAT = "What package format was selected?"
COMPOSITE = "What conditions govern rollout and recovery?"
HISTORY = "What happened during the October drill?"
ROLLOUT = "What conditions govern rollout?"
RECOVERY = "What conditions govern recovery?"
OLD_FORMAT = "ReconcileCo selected format V1; the broader distribution policy remains open."
NEW_FORMAT = "ReconcileCo selected format V2; the broader distribution policy remains open."
ROLLOUT_ANSWER = "ReconcileCo rollout requires a signed package and an approved target list."
RECOVERY_ANSWER = (
    "ReconcileCo bulk recovery requires the limiter fix; small batches are the alternative."
)
HISTORY_ANSWER = "ReconcileCo reported that the October drill recovered two pilot tenants only."
INITIAL = {
    FORMAT: OLD_FORMAT,
    COMPOSITE: ROLLOUT_ANSWER + " " + RECOVERY_ANSWER,
    HISTORY: HISTORY_ANSWER,
}
CURRENT = {
    FORMAT: NEW_FORMAT,
    ROLLOUT: ROLLOUT_ANSWER,
    RECOVERY: RECOVERY_ANSWER,
    HISTORY: HISTORY_ANSWER,
}


def state_versions(connect):
    with connect() as connection:
        return [
            row[0]
            for row in connection.execute(
                "SELECT to_jsonb(t) FROM semantic_runs.object_local_state_entry_versions t "
                "ORDER BY entry_version_id"
            ).fetchall()
        ]


class ReconcileAuthor(NativeAuthor):
    def transport(self, command, prompt, workspace, timeout, environment, abort=None):
        assert "RECONCILE THE ACTIVE ANSWER SET" in prompt
        assert "The initial State view is selective" in prompt
        assert "batch relevant Search questions" in prompt
        assert "Read the full matching answers" in prompt
        self.contacts += 1
        owner = next(o for o in self.context.objects if o.canonical_name == "ReconcileCo")
        basis = [h.token for h in self.context.trigger_evidence_handles]
        old = {b.topic: b for b in owner.beliefs}

        def current(question, answer):
            return {
                "decision": "current",
                "current_answer": answer,
                "admission_path": "existing_consequence" if question in old else "direct_durable",
                "consequence": "Changes the maintained release understanding.",
                "basis_evidence_handles": basis,
                "contextual_objects": [],
                **(
                    {"belief": old[question].belief.token, "inherit_prior_support": True}
                    if question in old
                    else {"stable_question": question}
                ),
            }

        rows = [
            current(q, a)
            for q, a in (CURRENT if old else INITIAL).items()
            if q != HISTORY or not old
        ]
        removes = []
        if old:
            rows.append({"decision": "unaffected", "belief": old[HISTORY].belief.token})
            # Seed one correctable reference; siblings and State remain unpublished.
            removes = [
                {
                    "belief": "olste_not_issued",
                    "disposition": "no_longer_current",
                    "reason": "Replaced by the complete rollout and recovery questions.",
                    "basis_evidence_handles": basis,
                }
            ]
        proposal = {
            "identity_batch": None,
            "response": {
                "kind": "finalize",
                "objects": [
                    {
                        "object": owner.object.token,
                        "beliefs": rows,
                        "remove": removes,
                    }
                ],
                "open_investigations": [],
                "investigation_decisions": [],
            },
        }

        async def publish():
            before = state_versions(self.connect)
            async with client(command, environment) as sdk:
                staged = await sdk.call_tool("stage_state_changes", {"submission": proposal})
                if old:
                    assert staged.structured_content.get("settled") is not True, staged
                    assert staged.structured_content["code"] == "unissued_reference", staged
                    assert staged.structured_content["next_action"]
                    assert staged.structured_content["path"].endswith("/remove/0/belief")
                    assert state_versions(self.connect) == before
                    removes[0]["belief"] = old[COMPOSITE].belief.token
                    staged = await sdk.call_tool("stage_state_changes", {"submission": proposal})
                assert not staged.is_error, staged
                checked = await assess_fixture_support(sdk, staged)
                assert checked.structured_content["settled"], checked.structured_content
                assert state_versions(self.connect) == before

        asyncio.run(publish())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": {"done": True}})
        )
        return subprocess.CompletedProcess(command, 0, "", "")


def test_all_state_authors_reconcile_before_adding_focused_answers():
    for prompt in (
        SEMANTIC_POLICY,
        *(
            trusted_instructions(mode, state_only=state_only)
            for mode in (RunMode.ASSIMILATE, RunMode.RECONCILE)
            for state_only in (False, True)
        ),
    ):
        assert "RECONCILE THE ACTIVE ANSWER SET" in prompt
        assert "REVISE the issued entry" in prompt
        assert "ADD the independent replacements and CLOSE the old composite" in prompt
        assert "same proposal" in prompt
        assert "historical question" in prompt
        assert "not a reason to close" in prompt


def test_revise_split_close_preserve_history_and_feed_current_product_after_correction(
    connection_factory,
    postgres_database_url,
    tenant,
    instant,
):
    attempts = []
    stale_version = None

    def choose(command, prompt, workspace, timeout):
        wire = json.JSONDecoder().raw_decode(prompt.split("QUESTION_RECORDS_JSON\n")[1])[0]
        entries = [entry for state in wire["object_local_states"] for entry in state["entries"]]
        assert {e["dimension"]: e["statement"] for e in entries} == CURRENT
        assert stale_version not in {e["entry_version_id"] for e in entries}
        attempts.append(wire)
        if len(attempts) == 1:
            segments = [{"state_answer": stale_version}]
        else:
            assert wire["protocol_issues"], wire
            segments = [{"state_answer": e["entry_version_id"]} for e in entries]
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": segments,
                            "coverage_statement": "Current answers after native reconciliation.",
                        }
                    ],
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    reader = ProductAskCliProvider(CodexCliConfig(), runner=choose)
    app = compose_runtime(
        connection_factory,
        reader,
        identity_model=NoModel(),
        scientific_learning_model=NoModel(),
        semantic_config=CONFIG,
        clock=FrozenClock(instant),
    )
    viewer = principal(tenant)
    owner = register_object(app.objects, tenant, "ReconcileCo", "reconciliation-company")
    app.evidence.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id="reconciliation",
            descriptor_version=1,
            source_type="report",
            semantic_role="Attributed operating report",
            authority_notes="Reported, not independently verified",
            freshness_notes="Dated report",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    learner = ReconcileAuthor(connection_factory)
    ids = []
    for key, text in (
        ("initial", " ".join(INITIAL.values())),
        ("update", " ".join(CURRENT.values())),
    ):
        evidence = app.evidence.append_for_identity(
            EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id="reconciliation",
                source_item_key=key,
                revision_key="r1",
                kind=EvidenceKind.MESSAGE,
                content=text,
                source_locator="fixture://reconciliation/" + key,
                attributes=(("native_signal_type", "human_feedback.event.content"),),
                access=AccessLabel(tenant_id=tenant),
            ),
            "reconciliation-" + key,
        ).evidence
        bind_objects(app.objects, evidence, (owner,), viewer)
        ids.append(evidence.evidence_id)
        result = SharedIdentityBatchRunner(app, learner, CONFIG).run(viewer, (ids[-1],))
        assert result.acknowledged and result.batch.status == "complete"
        if key == "initial":
            initial = state_versions(connection_factory)
            stale_version = next(
                r["entry_version_id"] for r in initial if r["dimension"] == COMPOSITE
            )
    after = state_versions(connection_factory)
    assert learner.contacts == 2
    assert all(row in after for row in initial), "Immutable prior versions remain unchanged."
    added = [row for row in after if row not in initial]
    assert sorted(row["operation"] for row in added) == ["add", "add", "close", "revise"]
    old_format = next(row for row in initial if row["dimension"] == FORMAT)
    revised = next(row for row in added if row["operation"] == "revise")
    assert revised["entry_id"] == old_format["entry_id"]
    assert revised["predecessor_version_id"] == old_format["entry_version_id"]
    assert revised["dimension"] == FORMAT and revised["statement"] == NEW_FORMAT
    assert revised["support_mode"] == "extend"
    assert old_format["basis_evidence_ids"] and revised["basis_evidence_ids"]
    closed = next(row for row in added if row["operation"] == "close")
    assert closed["predecessor_version_id"] == stale_version
    assert len([row for row in after if row["dimension"] == HISTORY]) == 1

    async def ask():
        http = ProductAskHttpApp(app.answering, authenticate=lambda _: viewer)
        status, body = await request(
            http,
            (),
            "/ask",
            "POST",
            {
                "request_id": "reconciled",
                "mode": "quick_answer",
                "question": "What are ReconcileCo's format, operating conditions and drill outcome?",
            },
        )
        if status == 202:
            status, body = await request(http, (), "/ask/" + body["conversation_id"] + "/events")
        assert status == 200 and body["status"] == "completed", body
        assert {s["text"] for s in body["segments"]} == set(CURRENT.values())
        assert all(s["citations"] for s in body["segments"])
        return body

    answer = asyncio.run(ask())
    assert len(attempts) == 2
    replay = SharedIdentityBatchRunner(app, learner, CONFIG).run(viewer, (ids[-1],))
    assert replay.acknowledged and replay.replayed and learner.contacts == 2
    assert state_versions(connection_factory) == after
    # Saved answers and all active/historical State survive a separate model-disabled process.
    cold = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import asyncio,json,sys,psycopg
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from scripts.serve_company_preview import NoModel
from tests.product.test_state_reconciliation_loop import state_versions
from tests.product.test_unified_ask import request
v=json.load(sys.stdin)
def connect():return psycopg.connect(v['dsn'])
assert state_versions(connect)==v['state']
app=compose_runtime(connect,NoModel())
who=PrincipalContext.model_validate_json(json.dumps(v['principal']))
async def check():
 http=ProductAskHttpApp(app.answering,authenticate=lambda _:who,allow_execution=False)
 status,body=await request(http,(),'/ask/'+v['id'])
 assert status==200 and body['segments']==v['segments']
asyncio.run(check())
""",
        ],
        input=json.dumps(
            {
                "dsn": postgres_database_url,
                "state": after,
                "principal": viewer.model_dump(mode="json"),
                "id": answer["conversation_id"],
                "segments": answer["segments"],
            }
        ),
        capture_output=True,
        text=True,
        timeout=40,
        env=os.environ | {"PYTHONPATH": "src:."},
    )
    assert cold.returncode == 0, cold.stderr
