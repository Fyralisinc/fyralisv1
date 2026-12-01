"""Mandatory State choices complete in one actual native author, then cold publish/replay."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client

SOURCE = "Atlas reports its operating capacity is eight jobs. The cited control remains unchanged."


def rows(connect):
    with connect() as connection:
        return connection.execute(
            "SELECT to_jsonb(v) FROM semantic_runs.object_local_state_entry_versions v "
            "ORDER BY entry_version_id"
        ).fetchall()


@pytest.mark.parametrize("discovery", ["initial", "lookup"])
@pytest.mark.parametrize("interrupt", [False, True], ids=["ordinary", "publication-rollback"])
def test_required_review_sdk_correction_publication_and_fresh_process_replay(
    connection_factory,
    postgres_database_url,
    tenant,
    tmp_path,
    discovery,
    interrupt,
    record_property,
):
    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    source_text = SOURCE + (
        " Mosaic retains its baseline control." if discovery == "initial" else ""
    )
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (source_text,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
    )
    atlas = register_object(app.objects, tenant, "Atlas", "required-native-atlas")
    mosaic = register_object(app.objects, tenant, "Mosaic", "required-native-mosaic")
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(
        app.objects,
        trigger,
        (atlas, mosaic) if discovery == "initial" else (atlas,),
        viewer,
    )
    # Trusted lineage, rather than a fixture-injected required-list DTO, makes this
    # observed answer require review when its actual supporting trigger is processed.
    _, old = _seed_state(app, tenant, viewer, mosaic, trigger, 1)
    before = rows(connection_factory)
    contacts = []
    proof = {}

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)

        def review_atomic_joint_proposal(self, *args, **kwargs):
            raise AssertionError("Correction must finish in the original native author")

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            contacts.append("native-author")
            packet = json.loads(
                prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n")[1].split(
                    "\nBELIEF_RECONCILIATION_REQUEST_JSON_END"
                )[0]
            )
            owner = next(
                row["handle"]
                for row in packet["object_catalog"]
                if row["canonical_name"] == "Atlas"
            )
            evidence = packet["trigger_evidence_handles"][0]
            assert owner.startswith("R") and evidence.startswith("R")
            proposal = {
                "identity_batch": None,
                "response": {
                    "kind": "finalize",
                    "objects": [
                        {
                            "object": owner,
                            "beliefs": [
                                {
                                    "decision": "current",
                                    "stable_question": "What is Atlas capacity?",
                                    "current_answer": "Atlas reports an operating capacity of eight jobs.",
                                    "admission_path": "direct_durable",
                                    "consequence": "Retains capacity.",
                                    "basis_evidence_handles": [evidence],
                                    "contextual_objects": [],
                                }
                            ],
                            "remove": [],
                        }
                    ],
                    "open_investigations": [],
                    "investigation_decisions": [],
                },
            }

            async def drive():
                async with client(command, environment) as sdk:
                    tools = {tool.name for tool in (await sdk.list_tools()).tools}
                    assert "refresh" not in tools
                    if discovery == "lookup":
                        assert not packet.get("required_state_review_entry_handles")
                        accepted = (
                            await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "stage_state_changes",
                                    {
                                        "submission": proposal,
                                    },
                                ),
                            )
                        ).structured_content
                        assert accepted["settled"], accepted
                        found = (
                            await sdk.call_tool(
                                "lookup_objects",
                                {
                                    "lookup": {
                                        "sources": [{"source": "S1", "names": ["Mosaic"]}],
                                    }
                                },
                            )
                        ).structured_content
                        assert found["draft_status"]["settled"] is False, found
                        assert found["draft_status"]["required_state_reviews"], found
                    else:
                        assert packet["required_state_review_entry_handles"]
                    # Repeat the original omission: every stage must reject it
                    # before the single canonical writer or another author contact.
                    for _ in range(2):
                        rejected = (
                            await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "stage_state_changes",
                                    {
                                        "submission": proposal,
                                    },
                                ),
                            )
                        ).structured_content
                        assert rejected["settled"] is False, rejected
                        assert "required State review" in str(rejected), rejected
                        assert rows(connection_factory) == before
                    (review,) = rejected["required_state_reviews"]
                    assert review["object"].startswith("R") and review["belief"].startswith("R")
                    assert review["question"] == "Recorded control 00"
                    amended = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "additions": [
                                            {
                                                "target": draft_choice(
                                                    rejected, kind="collection", label="objects"
                                                ),
                                                "value": {
                                                    "object": review["object"],
                                                    "beliefs": [
                                                        {
                                                            "belief": review["belief"],
                                                            "decision": "unaffected",
                                                        }
                                                    ],
                                                    "remove": [],
                                                },
                                            }
                                        ],
                                    }
                                },
                            ),
                        )
                    ).structured_content
                    assert amended["settled"], amended
                    assert rows(connection_factory) == before
                    proof.update(missing_choice=review, corrected_in_contact=True)
                    return {"result": {"done": True}}

            result = asyncio.run(drive())
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    def fault(phase):
        if phase == "after_state_commit" and interrupt:
            raise RuntimeError("required-review publication interrupted")

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG, fault=fault)
    if interrupt:
        with pytest.raises(RuntimeError, match="required-review publication interrupted"):
            runner.run(viewer, ids)
        assert rows(connection_factory) == before
    else:
        assert runner.run(viewer, ids).acknowledged

    # A genuinely new process resumes an already authored candidate after rollback,
    # or reads a completed receipt. Both categorically forbid model dispatch.
    request = tmp_path / "cold-request.json"
    request.write_text(
        json.dumps(
            {
                "dsn": postgres_database_url,
                "principal": viewer.model_dump(mode="json"),
                "sources": list(ids),
            }
        )
    )
    cold_code = r"""
import json,sys
import psycopg
from pathlib import Path
from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import PrincipalContext
from fyralis.providers import CodexCliConfig,CodexCliProvider,ScriptedProvider
from fyralis.semantic_loop import RunCapability
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
p=json.loads(Path(sys.argv[1]).read_text())
def connect():
    options='-c default_transaction_read_only=on' if sys.argv[2]=='readonly' else ''
    return psycopg.connect(p['dsn'],options=options)
def forbidden(*a,**k):raise AssertionError('Cold continuation/replay must not dispatch a model')
app=compose_runtime(connect,ScriptedProvider(()),identity_model=NoModel(),semantic_config=CONFIG,normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}))
model=CodexCliProvider(CodexCliConfig(),runner=forbidden,tool_runner=forbidden)
r=SharedIdentityBatchRunner(app,model,CONFIG).run(PrincipalContext.model_validate_json(json.dumps(p['principal'])),tuple(p['sources']))
print(json.dumps({'acknowledged':r.acknowledged,'replayed':r.replayed}))
"""
    mode = "publication" if interrupt else "readonly"
    completed = subprocess.run(
        [sys.executable, "-c", cold_code, str(request), mode],
        env={**os.environ, "PYTHONPATH": "src:."},
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert json.loads(completed.stdout)["acknowledged"]
    after = rows(connection_factory)
    assert all(row in after for row in before)
    assert len(after) == len(before) + 1
    added = [row[0] for row in after if row not in before]
    assert added[0]["object_id"] == str(atlas.object_id)
    assert added[0]["statement"] == "Atlas reports an operating capacity of eight jobs."
    assert not any(
        row[0]["object_id"] == str(mosaic.object_id) and row not in before for row in after
    )
    assert old[0].entry_version_id == before[0][0]["entry_version_id"]
    replayed = subprocess.run(
        [sys.executable, "-c", cold_code, str(request), "readonly"],
        env={**os.environ, "PYTHONPATH": "src:."},
        text=True,
        capture_output=True,
        check=False,
    )
    assert replayed.returncode == 0, replayed.stdout + replayed.stderr
    assert json.loads(replayed.stdout) == {"acknowledged": True, "replayed": True}
    assert rows(connection_factory) == after
    assert contacts == ["native-author"] and proof["corrected_in_contact"]
    record_property(
        "native_required_review",
        {
            "discovery": discovery,
            "rollback": interrupt,
            "one_author": True,
            "fresh_readonly_replay": True,
        },
    )
