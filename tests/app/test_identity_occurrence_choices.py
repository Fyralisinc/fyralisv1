"""Scripted source-mention choice correction through native MCP and durable publication."""

import asyncio
import json
import subprocess
from pathlib import Path

import jsonschema

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.objects import ObjectKind
from fyralis.providers import (
    CodexCliConfig,
    CodexCliProvider,
    IdentityWireBatchDecisions,
    ScriptedProvider,
)
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    InvestigationAssessment,
)
from tests.retrieval.conftest import register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client


def test_selector_callback_corrects_ambiguous_pending_choice_without_counting(
    connection_factory, tenant
):
    content = (
        "Jessica Payne may approve. " + "Earlier uncertainty. " * 5 + "Jessica Payne approved."
    )
    app, ids, viewer = staged(connection_factory, tenant, (content,))
    register_object(
        app.objects, tenant, "Jessica Payne", "selector-choice-person", kind=ObjectKind.PERSON
    )

    class Author:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            card = sources[0]
            proposal = {
                "action": "match",
                "mention": {
                    "text": "Jessica Payne",
                    "passage": card["passages"][0]["handle"],
                },
                "targets": [card["initial_exact_candidates"][0]["selector"]],
                "support": [],
                "reason": "The established person approved.",
            }

            def submit():
                return apply(
                    IdentityWireBatchDecisions.model_validate_json(
                        json.dumps(
                            {
                                "sources": [
                                    {"source": "S1", "decisions": {"proposals": [proposal]}}
                                ],
                            }
                        )
                    )
                )

            reply = submit()
            assert reply["status"] == "rejected" and not reply["state_ready"]
            choices = reply["issues"][0]["occurrence_choices"]
            proposal["mention"]["choice"] = next(
                row["choice"] for row in choices if "Payne approved." in row["context"]
            )
            assert submit()["state_ready"]
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Identity only."
                ),
            )

    runner = SharedIdentityBatchRunner(app, Author(), CONFIG)
    assert runner.run(viewer, ids).acknowledged
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT mention_start FROM objects.evidence_binding_decisions WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall()
    assert rows == [(content.index("Jessica Payne approved."),)]
    assert runner.run(viewer, ids).replayed


def test_native_ambiguous_mention_choices_correct_publish_and_cold_replay(
    connection_factory, tenant
):
    content = (
        "Jessica Payne opened a review. "
        + "Discussion remains provisional. " * 4
        + "Jessica Payne approved the follow-up."
    )
    app, ids, viewer = staged(connection_factory, tenant, (content,))
    obj = register_object(
        app.objects, tenant, "Jessica Payne", "choice-person", kind=ObjectKind.PERSON
    )

    class Author(CodexCliProvider):
        contacts = 0

        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)

        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            self.sources = sources
            return super().propose_atomic_joint_batch(request, sources, *args, **kwargs)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            self.contacts += 1
            assert self.contacts == 1
            card = self.sources[0]
            target = card["initial_exact_candidates"][0]
            assert target == "S1/C1"
            mention = {
                "text": "Jessica Payne",
                "passage": card["passages"][0]["handle"],
            }
            proposal = {
                "identity_batch": {
                    "sources": [
                        {
                            "source": "S1",
                            "decisions": {
                                "proposals": [
                                    {
                                        "action": "match",
                                        "mention": mention,
                                        "targets": [target],
                                        "support": [],
                                        "reason": "The established person approved this follow-up.",
                                        "author_fallback": False,
                                    }
                                ]
                            },
                        }
                    ],
                },
                "response": {
                    "kind": "finalize",
                    "objects": [],
                    "open_investigations": [],
                    "investigation_decisions": [],
                },
            }

            async def author():
                async with client(command, environment) as sdk:
                    tools = {tool.name: tool for tool in (await sdk.list_tools()).tools}

                    def mention_schemas(value):
                        if isinstance(value, dict):
                            if value.get("title") == "IdentityWireMention":
                                yield value
                            for child in value.values():
                                yield from mention_schemas(child)
                        elif isinstance(value, list):
                            for child in value:
                                yield from mention_schemas(child)

                    assert all(
                        set(row["properties"]) == {"text", "passage", "choice"}
                        for row in mention_schemas(tools["stage_state_changes"].input_schema)
                    )
                    jsonschema.validate(
                        {"submission": proposal}, tools["stage_state_changes"].input_schema
                    )
                    reply = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool("stage_state_changes", {"submission": proposal}),
                        )
                    ).structured_content
                    assert reply.get("settled") is False, reply
                    feedback = reply["canonical_feedback"]
                    choices = feedback["issues"][0]["occurrence_choices"]
                    assert not feedback["issues"][0]["occurrence_choices_truncated"]
                    chosen = next(
                        choice
                        for choice in choices
                        if "approved the follow-up" in choice["context"]
                    )

                    async def update(current, fields):
                        target = next(
                            row["target"]
                            for row in current["edit_targets"]
                            if {"text", "passage"} <= set(row.get("fields", ()))
                        )
                        return (
                            await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "amend_state_changes",
                                    {
                                        "amendment": {
                                            "updates": [{"target": target, "fields": fields}]
                                        }
                                    },
                                ),
                            )
                        ).structured_content

                    # A choice cannot be moved to an unissued source passage.
                    reply = await update(reply, {"passage": "S2/P1", "choice": chosen["choice"]})
                    assert not reply["settled"] and "not issued" in str(reply), reply
                    # Restore the passage but use a foreign/revision token; no writer runs.
                    foreign = chosen["choice"].replace("S1/", "S2/", 1)
                    reply = await update(reply, {"passage": mention["passage"], "choice": foreign})
                    assert not reply["settled"] and "not issued" in str(reply), reply
                    reply = await update(reply, {"choice": chosen["choice"]})
                    assert reply["settled"], reply
                    with connection_factory() as connection:
                        assert (
                            connection.execute(
                                "SELECT count(*) FROM objects.evidence_binding_decisions "
                                "WHERE tenant_id=%s",
                                (str(tenant),),
                            ).fetchone()[0]
                            == 0
                        ), "native staging must not publish identity writes"
                    # The host retained the action, chosen entity and other draft fields.
                    return {"result": {"done": True}}

            try:
                terminal = asyncio.run(author())
            except BaseException:
                if abort is not None:
                    abort()
                raise
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            jsonschema.validate(terminal, schema)
            Path(command[command.index("--output-last-message") + 1]).write_text(
                json.dumps(terminal)
            )
            return subprocess.CompletedProcess(command, 0, "", "")

    author = Author()
    result = SharedIdentityBatchRunner(app, author, CONFIG).run(viewer, ids)
    assert result.acknowledged and author.contacts == 1
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT d.mention_start, d.mention_end, o.object_id "
            "FROM objects.evidence_binding_decisions d "
            "JOIN objects.evidence_binding_objects o USING (tenant_id, binding_id) "
            "WHERE d.tenant_id=%s",
            (str(tenant),),
        ).fetchall()
    start = content.index("Jessica Payne approved")
    assert rows == [(start, start + len("Jessica Payne"), str(obj.object_id))]

    def forbidden(*args, **kwargs):
        raise AssertionError("durable replay must not contact a model")

    cold = compose_runtime(
        connection_factory, ScriptedProvider(()), identity_model=NoModel(), semantic_config=CONFIG
    )
    provider = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    assert SharedIdentityBatchRunner(cold, provider, CONFIG).run(viewer, ids).replayed
