"""Upfront choices and qualified local IDs cross actual MCP/publication/replay."""

import asyncio
import json
import subprocess
from pathlib import Path

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability, reconciliation_request
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client, reference_choices


def test_lookup_choice_first_submission_publishes_state_goal_and_replays(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE + " Project Lantern retains this milestone.",),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class Model(CodexCliProvider):
        contacts = 0

        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            self.references = reference_choices(
                reconciliation_request(request, identity_pending=True),
                sources,
            )
            self.proposal = AtomicProposalModel().propose_atomic_joint_batch(
                request,
                sources,
                search,
                lookup,
                current,
                repair_feedback=None,
            )
            return super().propose_atomic_joint_batch(
                request,
                sources,
                search,
                lookup,
                current,
                **kwargs,
            )

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            self.contacts += 1
            assert self.contacts == 1

            async def author():
                async with client(command, environment) as sdk:
                    lookup = await sdk.call_tool(
                        "lookup_objects",
                        {
                            "lookup": {
                                "sources": [{"source": "S1", "names": ["Project Lantern"]}],
                            }
                        },
                    )
                    assert not lookup.is_error
                    choices = lookup.structured_content["sources"][0]["mention_choices"][0]
                    assert len(choices["occurrence_choices"]) == 2
                    identity = self.proposal["identity_batch"]["sources"][0]["decisions"][
                        "proposals"
                    ][0]
                    identity.update(local_id="S1/N1")
                    identity.pop("targets")
                    identity["mention"]["choice"] = choices["occurrence_choices"][0]["choice"]
                    belief = self.proposal["response"]["objects"][0]["beliefs"][0]
                    belief.pop("belief")
                    belief.pop("inherit_prior_support")
                    goal = self.proposal["response"]["goal_updates"][0]
                    for field in ("goal", "inherit_prior_support", "close_reason"):
                        goal.pop(field)
                    staged_result = await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "stage_state_changes",
                            {
                                "submission": self.references.display(self.proposal),
                            },
                        ),
                    )
                    assert not staged_result.is_error, staged_result
                    assert staged_result.structured_content["settled"], json.dumps(
                        {
                            k: v
                            for k, v in staged_result.structured_content.items()
                            if k
                            in {"admission_errors", "canonical_feedback", "additional_feedback"}
                        }
                    )

            asyncio.run(author())
            Path(command[command.index("--output-last-message") + 1]).write_text(
                json.dumps({"result": {"done": True}})
            )
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert result.batch.terminal_outcome.object_state_receipt is not None
    assert result.batch.terminal_outcome.goal_receipt is not None

    def forbidden(*args):
        raise AssertionError("completed replay contacted provider")

    fresh = CodexCliProvider(CodexCliConfig(), tool_runner=forbidden)
    replay = SharedIdentityBatchRunner(app, fresh, CONFIG).run(viewer, ids)
    assert replay.replayed and replay.acknowledged
