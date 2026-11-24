"""Real late identity discovery retains a draft and permits full-author review correction."""

import asyncio
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client

SOURCE = (
    "Atlas reports an operating capacity of eight jobs. "
    "Mosaic retains its baseline control and needs a release review."
)


def state_rows(connect):
    with connect() as connection:
        return connection.execute(
            "SELECT to_jsonb(v) FROM semantic_runs.object_local_state_entry_versions v "
            "ORDER BY entry_version_id"
        ).fetchall()


def test_late_identity_required_review_uses_retained_full_author_then_publishes_and_cold_replays(
    connection_factory,
    postgres_database_url,
    tenant,
    tmp_path,
    record_property,
):
    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
    )
    atlas = register_object(app.objects, tenant, "Atlas", "late-required-atlas")
    # The partial source name requires an actual candidate judgment; it is not an exact
    # canonical/registered-alias nomination that would preissue this owner's State.
    mosaic = register_object(app.objects, tenant, "Mosaic service", "late-required-mosaic")
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (atlas,), viewer)
    _, old = _seed_state(app, tenant, viewer, mosaic, trigger, 1)
    before = state_rows(connection_factory)
    contacts, proof = [], {}

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)
            self.remembered_name = None
            self.first_sibling = None

        def review_atomic_joint_proposal(self, *args, **kwargs):
            raise AssertionError("An additive required review needs the full retained author")

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            contacts.append("author")
            assert len(contacts) <= 2
            packet = json.loads(
                prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1].split(
                    "\nBELIEF_RECONCILIATION_REQUEST_JSON_END", 1
                )[0]
            )
            cards, _ = json.JSONDecoder().raw_decode(prompt.split("identity_sources=", 1)[1])
            (card,) = cards

            async def drive():
                async with client(command, environment) as sdk:
                    if len(contacts) == 1:
                        assert not packet.get("required_state_review_entry_handles")
                        proof["initial_mosaic_context"] = [
                            row["state_context"]
                            for row in packet["object_catalog"]
                            if row["canonical_name"] == "Mosaic service"
                        ]
                        # This broad candidate lookup offers an identity choice without an
                        # exact-name State read. Binding that choice is the genuine late event.
                        found = (
                            await sdk.call_tool(
                                "lookup_objects",
                                {
                                    "lookup": {
                                        "sources": [
                                            {"source": card["source"], "names": ["Mosaic"]}
                                        ],
                                    }
                                },
                            )
                        ).structured_content
                        candidates = found["sources"][0]["candidates"]
                        candidate = next(
                            row for row in candidates if row["name"] == "Mosaic service"
                        )
                        self.remembered_name = candidate["name"]
                        assert not found["context_delta"].get("required_state_review_entry_handles")
                        owner = next(
                            row["handle"]
                            for row in packet["object_catalog"]
                            if row["canonical_name"] == "Atlas"
                        )
                        proposal = {
                            "identity_batch": {
                                "sources": [
                                    {
                                        "source": card["source"],
                                        "decisions": {
                                            "proposals": [
                                                {
                                                    "action": "match",
                                                    "mention": {
                                                        "text": "Mosaic",
                                                        "passage": card["passages"][0]["handle"],
                                                        "choice": None,
                                                    },
                                                    "targets": [candidate["selector"]],
                                                    "support": [],
                                                    "reason": (
                                                        "The partial name denotes "
                                                        "this existing service."
                                                    ),
                                                    "author_fallback": False,
                                                }
                                            ]
                                        },
                                    }
                                ],
                                "finish": True,
                            },
                            "response": {
                                "kind": "finalize",
                                "objects": [
                                    {
                                        "object": owner,
                                        "beliefs": [
                                            {
                                                "decision": "current",
                                                "stable_question": "What is Atlas capacity?",
                                                "current_answer": (
                                                    "Atlas reports an operating "
                                                    "capacity of eight jobs."
                                                ),
                                                "admission_path": "direct_durable",
                                                "consequence": "Retains capacity.",
                                                "basis_evidence_handles": [
                                                    packet["trigger_evidence_handles"][0]
                                                ],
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
                        staged_result = (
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
                        assert staged_result["settled"], staged_result
                        self.first_sibling = copy.deepcopy(proposal["response"]["objects"][0])
                        assert state_rows(connection_factory) == before
                    else:
                        # The host seeds the previous proposal after final admission's newly
                        # required review. The actor reads it and changes only issued additions.
                        view = (
                            await sdk.call_tool("read_state_draft", {"query": {}})
                        ).structured_content
                        retained = view["submission"]
                        sibling = retained["response"]["objects"][0]
                        assert sibling["beliefs"][0]["current_answer"] == (
                            "Atlas reports an operating capacity of eight jobs."
                        )
                        assert retained["identity_batch"]["sources"][0]["decisions"]["proposals"]
                        missing_info = view["feedback"]["canonical_feedback"][
                            "required_state_reviews"
                        ][0]
                        found = (
                            await sdk.call_tool(
                                "lookup_objects",
                                {
                                    "lookup": {
                                        "sources": [
                                            {
                                                "source": card["source"],
                                                "names": [self.remembered_name],
                                                "questions": [missing_info["question"]],
                                            }
                                        ],
                                    }
                                },
                            )
                        ).structured_content
                        required_context = packet.get("required_state_review_entry_handles", [])
                        required_delta = found["context_delta"].get(
                            "required_state_review_entry_handles"
                        )
                        if required_delta is not None:
                            required_context = required_delta["replace"]
                        assert required_context
                        view = (
                            await sdk.call_tool("read_state_draft", {"query": {}})
                        ).structured_content
                        feedback = view["feedback"]["canonical_feedback"]
                        (required,) = feedback["required_state_reviews"]
                        assert required["object"].startswith("R") and required["belief"].startswith(
                            "R"
                        )
                        assert required["question"] == "Recorded control 00"
                        assert required["belief"] in required_context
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
                                                        view, kind="collection", label="objects"
                                                    ),
                                                    "value": {
                                                        "object": required["object"],
                                                        "beliefs": [
                                                            {
                                                                "belief": required["belief"],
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
                        after_view = (
                            await sdk.call_tool("read_state_draft", {"query": {}})
                        ).structured_content
                        assert after_view["submission"]["response"]["objects"][0] == sibling
                        proof.update(retained_sibling=True, corrected_required=required)
                        assert state_rows(connection_factory) == before
                    return {"result": {"done": True}}

            output = asyncio.run(drive())
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
            return subprocess.CompletedProcess(command, 0, "", "")

    result = SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids)
    assert result.acknowledged and contacts == ["author", "author"]
    assert proof["retained_sibling"]
    after = state_rows(connection_factory)
    assert all(row in after for row in before)
    added = [row[0] for row in after if row not in before]
    assert len(added) == 1 and added[0]["object_id"] == str(atlas.object_id)
    assert added[0]["statement"] == "Atlas reports an operating capacity of eight jobs."
    assert not any(row["object_id"] == str(mosaic.object_id) for row in added)
    assert any(row[0]["entry_version_id"] == old[0].entry_version_id for row in before)

    request = tmp_path / "late-review-cold.json"
    request.write_text(
        json.dumps(
            {
                "dsn": postgres_database_url,
                "principal": viewer.model_dump(mode="json"),
                "sources": list(ids),
            }
        )
    )
    cold = r"""
import json,sys
from pathlib import Path
import psycopg
from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import PrincipalContext
from fyralis.providers import CodexCliConfig,CodexCliProvider,ScriptedProvider
from fyralis.semantic_loop import RunCapability
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
p=json.loads(Path(sys.argv[1]).read_text())
def connect():return psycopg.connect(p['dsn'],options='-c default_transaction_read_only=on')
def forbidden(*a,**k):raise AssertionError('Cold replay cannot dispatch a provider')
app=compose_runtime(connect,ScriptedProvider(()),identity_model=NoModel(),semantic_config=CONFIG,normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}))
r=SharedIdentityBatchRunner(app,CodexCliProvider(CodexCliConfig(),runner=forbidden,tool_runner=forbidden),CONFIG).run(PrincipalContext.model_validate_json(json.dumps(p['principal'])),tuple(p['sources']))
print(json.dumps({'acknowledged':r.acknowledged,'replayed':r.replayed}))
"""
    replay = subprocess.run(
        [sys.executable, "-c", cold, str(request)],
        env={**os.environ, "PYTHONPATH": "src:."},
        text=True,
        capture_output=True,
        check=False,
    )
    assert replay.returncode == 0, replay.stdout + replay.stderr
    assert json.loads(replay.stdout) == {"acknowledged": True, "replayed": True}
    assert state_rows(connection_factory) == after
    record_property(
        "late_required_review",
        {"author_contacts": 2, "native_retained_amendment": True, "fresh_readonly_replay": True},
    )
