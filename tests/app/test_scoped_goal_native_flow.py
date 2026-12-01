"""Archived extractions do not bury current pursuits at the actual native boundary."""

import asyncio
import json
import subprocess
from pathlib import Path

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.semantic_loop import GoalOperation, reconciliation_request
from tests.app.test_author_only_assimilation import (
    ANSWER,
    ORIGINAL,
    ForbiddenReviewer,
    _case,
    _cold,
    _rows,
)
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client, short_context
from tests.support.semantic_loop_object_states import _start_run


def test_native_scoped_current_lookup_reads_basis_before_first_stage_and_cold_replays(
    connection_factory, tenant
):
    app, ids, viewer, project, maya = _case(connection_factory, tenant, correction=True)
    trigger = app.evidence.get(tenant, ids[0], viewer)
    prior_context = _start_run(app.retrieval, app.journal, tenant, viewer, trigger, "archive")
    operations = tuple(
        GoalOperation(
            goal_id=f"archive-{index:02}",
            operation="add",
            ordinal=index + 1,
            expected_version=0,
            owner_object_id=project.object_id,
            desired_state=f"Discarded extraction {index}.",
            grounded_object_ids=(project.object_id,),
            operation_evidence_ids=(ids[0],),
            supporting_evidence_ids=(ids[0],),
            reason="Old extraction retained as history.",
            access_scope_digest=prior_context.snapshot.access_scope_digest,
        )
        for index in range(40)
    )
    app.goals.apply(tenant, RunId("archive"), viewer, operations, expected_publication_sequence=1)
    _start_run(app.retrieval, app.journal, tenant, viewer, trigger, "archive-retirement")
    app.goals.apply(
        tenant,
        RunId("archive-retirement"),
        viewer,
        tuple(
            op.model_copy(
                update={
                    "operation": "close",
                    "expected_version": 1,
                    "status": "closed",
                    "close_reason": "invalidated",
                }
            )
            for op in operations
        ),
        expected_publication_sequence=41,
    )

    _start_run(app.retrieval, app.journal, tenant, viewer, trigger, "current-catalog")
    app.goals.apply(
        tenant,
        RunId("current-catalog"),
        viewer,
        tuple(
            op.model_copy(update={"goal_id": f"current-{index:02}"})
            for index, op in enumerate(operations)
        ),
        expected_publication_sequence=81,
    )

    class Author(ForbiddenReviewer):
        contacts = 0
        stages = 0

        def __init__(self):
            from fyralis.providers import CodexCliConfig

            super().__init__(CodexCliConfig(), tool_runner=self.transport)

        def propose_atomic_joint_batch(self, request, *args, **kwargs):
            self.context = short_context(
                reconciliation_request(request, identity_pending=True), args[0]
            )
            return super().propose_atomic_joint_batch(request, *args, **kwargs)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            self.contacts += 1
            assert self.contacts == 1
            assert "Before adding ANY new Person" in prompt
            objects = {o.canonical_name: o.object.token for o in self.context.object_catalog}
            assert not any(
                g.desired_state == "Deliver the launch plan." for g in self.context.goals
            )
            source = self.context.trigger_evidence_handles[0].token

            async def run():
                async with client(command, environment) as sdk:
                    listing = (await sdk.list_tools()).tools
                    desc = next(t.description for t in listing if t.name == "lookup_goals")
                    assert "status:active" in desc and "512" in desc
                    rejected = (
                        await sdk.call_tool(
                            "lookup_goals",
                            {
                                "query": {
                                    "owner": objects["Project Lantern"],
                                    "status": "retired",
                                    "query": "launch plan",
                                }
                            },
                        )
                    ).structured_content
                    assert rejected["status"] == "rejected"
                    assert "active" in rejected["reason"] and "closed" in rejected["reason"]
                    page = (
                        await sdk.call_tool(
                            "lookup_goals",
                            {
                                "query": {
                                    "owner": objects["Project Lantern"],
                                    "status": "active",
                                    "query": "launch plan",
                                }
                            },
                        )
                    ).structured_content
                    assert page.get("complete"), page
                    assert page["filters"] == {"query": "launch plan", "status": "active"}
                    assert len(page["goals"]) == 1, page
                    goal = page["goals"][0]
                    goal_token = goal["handle"]["token"]
                    basis = goal["basis_evidence"][0]["token"]
                    read_status = next(
                        row
                        for row in page["context_delta"]["goal_basis_reads"]
                        if row["goal"] == goal_token
                    )
                    assert not read_status["basis_read"]
                    read = (
                        await sdk.call_tool(
                            "read_evidence",
                            {
                                "reads": [
                                    {
                                        "evidence": basis,
                                        "start": 0,
                                        "end": len(ORIGINAL),
                                    }
                                ]
                            },
                        )
                    ).structured_content
                    assert ORIGINAL in str(read)
                    proposal = {
                        "identity_batch": None,
                        "response": {
                            "kind": "finalize",
                            "objects": [
                                {
                                    "object": objects["Project Lantern"],
                                    "beliefs": [
                                        {
                                            "decision": "current",
                                            "stable_question": "Is capacity established?",
                                            "current_answer": ANSWER,
                                            "admission_path": "direct_durable",
                                            "basis_evidence_handles": [source],
                                            "contextual_objects": [],
                                            "consequence": "Keep the unknown explicit.",
                                        }
                                    ],
                                    "remove": [],
                                }
                            ],
                            "goal_updates": [
                                {
                                    "operation": "revise",
                                    "goal": goal_token,
                                    "desired_state": "Deliver the launch plan.",
                                    "standing": "declared",
                                    "grounded_objects": [objects["Project Lantern"]],
                                    "contextual_objects": [objects["Maya"]],
                                    "basis_evidence": [source, basis],
                                    "inherit_prior_support": True,
                                    "reason": "Maya reviews this source-supported launch plan.",
                                }
                            ],
                            "open_investigations": [],
                            "investigation_decisions": [],
                        },
                    }
                    self.stages += 1
                    settled = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool("stage_state_changes", {"submission": proposal}),
                        )
                    ).structured_content
                    assert settled.get("settled"), settled
                    return {"result": {"reviewed_draft": settled["draft_digest"]}}

            Path(command[command.index("--output-last-message") + 1]).write_text(
                json.dumps(asyncio.run(run()))
            )
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Author()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged and model.contacts == model.stages == 1
    goal = result.batch.terminal_outcome.goal_receipt.versions[0]
    assert goal.goal_id == "prior-goal" and goal.version == 2
    assert goal.contextual_object_ids == (maya.object_id,)
    saved = runner.sessions.load(tenant, result.batch.batch_id)
    lookups = saved["recovery"]["goal_lookups"]
    assert len(lookups) == 1  # Rejected native filter never creates a receipt.
    assert lookups[0]["call"]["status"] == "active"
    assert lookups[0]["call"]["query"] == "launch plan"
    before = _rows(connection_factory)
    replay = _cold(connection_factory).run(viewer, ids)
    assert replay.replayed and replay.acknowledged
    assert _rows(connection_factory) == before
