"""An explicit native Goal withdrawal preserves valid knowledge through publication/replay."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig
from fyralis.semantic_loop import RunCapability, reconciliation_request
from tests.app.test_native_recovery_core import ForbiddenReviewer
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client, short_context

SOURCE = (
    "Project Lantern completed capacity verification. Capacity is 14 jobs; approval remains "
    "unknown. Project Lantern is pursuing a regional launch without a promised deadline."
)


def test_selected_goal_withdrawal_keeps_state_and_supported_goal_through_cold_replay(
    connection_factory, tenant, record_property
):
    with connection_factory() as c:
        name, oid = c.execute(
            "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    record_property("owned_database", name)
    record_property("owned_database_oid", str(oid))
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    project = register_object(app.objects, tenant, "Project Lantern", "lantern")
    source = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, source, (project,), viewer)

    class Model(ForbiddenReviewer):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)
            self.stages = []

        def propose_atomic_joint_batch(self, request, *args, **kwargs):
            self.context = short_context(
                reconciliation_request(request, identity_pending=True), args[0]
            )
            return super().propose_atomic_joint_batch(request, *args, **kwargs)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            async def drive():
                async with client(command, environment) as sdk:
                    assert "submit_core_goal_participation" not in {
                        tool.name for tool in (await sdk.list_tools()).tools
                    }
                    if "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt:
                        self.stages.append("author")
                        owner = next(
                            o.object.token
                            for o in self.context.objects
                            if o.canonical_name == "Project Lantern"
                        )
                        evidence = self.context.trigger_evidence_handles[0].token
                        goal = {
                            "operation": "add",
                            "owner": owner,
                            "standing": "inferred",
                            "desired_state": "Complete capacity verification.",
                            "grounded_objects": [owner],
                            "contextual_objects": [],
                            "basis_evidence": [evidence],
                            "reason": "Capacity verification.",
                        }
                        self.proposed = {
                            "response": {
                                "kind": "finalize",
                                "objects": [
                                    {
                                        "object": owner,
                                        "beliefs": [
                                            {
                                                "decision": "current",
                                                "stable_question": "What limits release capacity?",
                                                "current_answer": (
                                                    "Capacity is 14 jobs; approval remains unknown."
                                                ),
                                                "admission_path": "direct_durable",
                                                "consequence": "Limits release.",
                                                "basis_evidence_handles": [evidence],
                                                "contextual_objects": [],
                                            }
                                        ],
                                        "remove": [],
                                    }
                                ],
                                "open_investigations": [],
                                "investigation_decisions": [],
                                "goal_updates": [
                                    goal,
                                    {
                                        **goal,
                                        "desired_state": "Pursue a regional launch.",
                                        "reason": (
                                            "The regional launch remains a continuing pursuit."
                                        ),
                                    },
                                ],
                            }
                        }
                        accepted = await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "stage_state_changes", {"submission": self.proposed}
                            ),
                        )
                        assert accepted.structured_content["settled"], accepted
                        # The author judges the first Goal unsupported and withdraws it.
                        # Mechanical validation does not discover that semantic omission.
                        self.stages.append("withdraw")
                        original_objects = copy.deepcopy(self.proposed["response"]["objects"])
                        bad = (
                            await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "amend_state_changes",
                                    {
                                        "amendment": {
                                            "updates": [
                                                {
                                                    "target": draft_choice(
                                                        accepted.structured_content,
                                                        label=goal["desired_state"],
                                                    ),
                                                    "fields": {"reason": None},
                                                }
                                            ],
                                        }
                                    },
                                ),
                            )
                        ).structured_content
                        # Null rationale is invalid; removal must be explicit.
                        assert not bad["settled"]
                        accepted = await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "removals": [
                                            draft_choice(
                                                bad,
                                                label=goal["desired_state"],
                                            )
                                        ],
                                    }
                                },
                            ),
                        )
                        assert self.proposed["response"]["objects"] == original_objects
                    else:
                        raise AssertionError("Unexpected independent review/correction contact")
                    assert accepted.structured_content["settled"], accepted
                    return {"result": {"done": True}}

            result = asyncio.run(drive())
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, ids).acknowledged
    assert model.stages == ["author", "withdraw"]
    before = copy.deepcopy(model.stages)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("No redispatch")

    cold = ForbiddenReviewer(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    assert SharedIdentityBatchRunner(app, cold, CONFIG).run(viewer, ids).replayed
    assert model.stages == before
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("inspect-withdrawal"))
    goals = app.goals.load(tenant, viewer, snapshot, object_ids=(project.object_id,)).goals
    assert len(goals) == 1 and goals[0].desired_state == "Pursue a regional launch."
    with connection_factory() as c:
        rows = c.execute("SELECT statement FROM semantic_runs.object_local_state_entry_versions")
        assert any(row[0] == "Capacity is 14 jobs; approval remains unknown." for row in rows)
