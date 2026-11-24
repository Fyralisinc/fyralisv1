"""Authored decomposition of actual live output; native MCP proof with providers forbidden."""

import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import httpx2
from jsonschema import Draft202012Validator
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityPublication,
    CapabilityRecord,
    CapabilityReference,
    LearningDiscoveryOutput,
    LearningSeedProposal,
)
from fyralis.semantic_loop.scientific_learning import (
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from scripts.run_capability_autonomy_alpen import Trial, deny, save
from tests.capabilities.test_partial_alpen import PACKET, BlockedModel
from tests.support.capability_authoring import authored_capability_publication
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.semantic_loop_native_learning_effect import capability_review

SAVED = json.loads(
    (Path(__file__).parent / "fixtures/alpen-live-partial-output-e859.json").read_text()
)
HOTFIX = next(
    CapabilityRecord.model_validate_json(json.dumps(r))
    for r in SAVED["programs"]
    if r["definition"]["name"] == "Deployed-base hotfix scoping and branch request"
)


def composed_publication(context):
    owner = next(o.object_id for o in context.owner_candidates if o.is_company_fallback)
    definition = HOTFIX.definition
    changes = []
    for step in definition.steps:
        child = CapabilityDefinition(
            name=step.action,
            outcome="Produce " + ", ".join(step.outputs),
            inputs=step.inputs,
            outputs=step.outputs,
            conditions=definition.conditions,
            exclusions=definition.exclusions,
            unknowns=definition.unknowns,
            steps=(step,),
        )
        grounding = HOTFIX.assessment.model_copy(
            update={
                "scope": step.action,
                "observations": step.support,
            }
        )
        changes.append(
            CapabilityChange(
                key=step.key,
                operation="create",
                provider_object_id=owner,
                definition=child,
                assessment=grounding,
            )
        )
    macro = definition.model_copy(
        update={
            "steps": tuple(
                s.model_copy(
                    update={
                        "component": CapabilityReference(capability_id="new:" + s.key, version=1),
                    }
                )
                for s in definition.steps
            )
        }
    )
    changes.append(
        CapabilityChange(
            key="macro",
            operation="create",
            provider_object_id=owner,
            definition=macro,
            assessment=HOTFIX.assessment,
            episode=HOTFIX.episodes[0],
        )
    )
    return CapabilityPublication(
        command_id="live-output-supported-composition", changes=tuple(changes)
    )


class ComposedModel:
    def __init__(self, root, app_factory):
        self.root = root
        self.app_factory = app_factory
        self.clock = 0.0
        self.sessions = 0
        self.events = []
        self.questions = {}

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        self.sessions += 1
        self.request = request
        self.handles = LearningHandles()
        self.handles.issue(request.model_dump(mode="json"))

        def prepared(seed):
            q = prepare(seed)
            self.questions[seed] = q
            return q

        provider = CodexCliProvider(
            CodexCliConfig(model="gpt-6.1-sol", reasoning_effort="high", timeout_seconds=300),
            runner=deny,
            tool_runner=self.drive,
        )
        with patch("fyralis.providers.codex_cli.monotonic", lambda: self.clock):
            provider.run_learning_pass_with_tools(request, select, prepared, **options)

    def drive(self, command, prompt, workspace, timeout, environment, abort=None):
        assert timeout == 300 and "This native session has 300 seconds in total" in prompt
        assert "new:<child change key>" in prompt
        assert "not a requirement for separate tool calls" in prompt
        (self.root / "prompt.txt").write_text(prompt)
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                tools = (await session.list_tools()).tools
                publication_tool = next(
                    t for t in tools if t.name == "publish_learning_capabilities"
                )
                schema = publication_tool.input_schema
                assert "new:<child change key>" in publication_tool.description
                create_branch = next(
                    branch
                    for branch in schema["properties"]["publication"]["properties"]["changes"][
                        "items"
                    ]["anyOf"]
                    if branch["properties"]["operation"].get("const") == "create"
                )
                component = create_branch["properties"]["definition"]["properties"]["steps"]
                component = component["items"]["properties"]["component"]
                validator = Draft202012Validator(component)
                assert validator.is_valid("new:child") and validator.is_valid("C1")
                assert not validator.is_valid({"capability_id": "new:child", "version": 1})

                async def call(name, payload):
                    r = await session.call_tool(name, payload)
                    assert not r.is_error, r
                    assert r.structured_content is not None
                    self.events.append(
                        {"tool": name, "arguments": payload, "result": r.structured_content}
                    )
                    return r.structured_content

                self.clock = 33.5
                frontier = tuple(
                    e
                    for e in self.request.frontier_entries
                    if "olstev_84973b624e69661c627006f247131556" not in e.entry_version_id
                )
                proposal = LearningDiscoveryOutput(
                    seeds=(
                        LearningSeedProposal(
                            ordinal=1,
                            hypothesis=SAVED["selection"]["hypothesis"],
                            why_useful=SAVED["selection"]["why_useful"],
                            focus_object_ids=tuple(dict.fromkeys(e.object_id for e in frontier)),
                            source_entry_version_ids=tuple(e.entry_version_id for e in frontier),
                        ),
                    )
                )
                selected = await call(
                    "select_learning_questions",
                    current_authored_arguments(
                        "select_learning_questions",
                        {"result": self.handles.display(proposal.model_dump(mode="json"))},
                    ),
                )
                assert selected["session_time_budget"] == {
                    "limit_seconds": 300,
                    "elapsed_seconds": 33.5,
                    "remaining_seconds": 266.5,
                }
                seed = selected["seed_ids"][0]
                assert len(self.questions) == 1
                q = next(iter(self.questions.values()))
                assert q.current().goal_context.goals
                await call("read_learning_capabilities", {"seed_id": seed, "query": {}})
                # The incident's exact original request is delivered without inventing source text.
                page = await call(
                    "read_learning_source",
                    {
                        "seed_id": seed,
                        "source_locator": "slack://alpen-export/C0BUKLJGLDT/1788502478.472049",
                    },
                )
                assert page["next_offset"] is None and "cherry pick" in json.dumps(page)
                self.clock = 221.02
                saved = await call(
                    "finish_learning_explanation",
                    {"seed_id": seed, "explanation": SAVED["account"]},
                )
                assert saved["session_time_budget"] == {
                    "limit_seconds": 300,
                    "elapsed_seconds": 221.0,
                    "remaining_seconds": 79.0,
                }
                assert q.current().working_explanation == SAVED["account"]
                publication = composed_publication(q.current())
                parent_first = authored_capability_publication(publication)
                parent_first["changes"].reverse()
                assert parent_first["changes"][0]["key"] == "macro"
                last = publication.changes[-1]
                invalid_definition = last.definition.model_copy(
                    update={
                        "steps": (
                            last.definition.steps[0].model_copy(
                                update={
                                    "component": CapabilityReference(
                                        capability_id="new:mistyped-child", version=1
                                    )
                                }
                            ),
                            last.definition.steps[1],
                        )
                    }
                )
                invalid = publication.model_copy(
                    update={
                        "changes": (
                            *publication.changes[:-1],
                            last.model_copy(update={"definition": invalid_definition}),
                        )
                    }
                )
                bad = await call(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed,
                        "publication": self.handles.display(
                            authored_capability_publication(invalid)
                        ),
                    },
                )
                assert bad["status"] == "rejected" and bad["remaining_corrections"] == 2, bad
                assert "child created in this batch" in json.dumps(bad)
                with self.app_factory() as c:
                    assert c.execute(
                        "SELECT count(*) FROM semantic_runs.capability_versions"
                    ).fetchone() == (0,)
                self.clock = 267.8
                good = await call(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed,
                        "publication": self.handles.display(parent_first),
                    },
                )
                assert good["status"] == "published", good
                self.clock = 268.6
                duplicate = await call(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed,
                        "publication": self.handles.display(
                            authored_capability_publication(publication)
                        ),
                    },
                )
                transient = {"session_time_budget", "submission_schema"}
                assert {k: v for k, v in duplicate.items() if k not in transient} == {
                    k: v for k, v in good.items() if k not in transient
                }  # Delivery metadata must not change the canonical publication receipt.
                macro = next(
                    v["record"]
                    for v in good["capabilities"]
                    if v["record"]["definition"]["name"] == HOTFIX.definition.name
                )
                assert (
                    macro["version"] == macro["definition_version"] == 1
                    and len(macro["episodes"]) == 1
                )
                assert (
                    len({s["component"]["capability_id"] for s in macro["definition"]["steps"]})
                    == 2
                )
                support = HOTFIX.assessment.observations[0]
                effect = {
                    "decision": "investigation",
                    "reason": "Partial operating knowledge is recorded; exact adopted policy, "
                    "artifact provenance and executed QA/promotion handoffs remain unresolved.",
                    "observations": [support.model_dump(mode="json")],
                    "next_needed": "Recover artifact-linked install, QA and promotion traces and "
                    "dated branch decisions to distinguish the saved competing explanations.",
                    "related_entry_version_ids": [],
                    "novelty_reason": "No equivalent issued inquiry has answered these specific "
                    "unresolved links; the partial program is not an answer to that explanation.",
                }
                self.clock = 280.4
                effect["capability_review"] = capability_review(q.current()).model_dump(mode="json")
                bad = await call(
                    "submit_learning_result",
                    {"seed_id": seed, "result": self.handles.display(effect)},
                )
                assert bad["status"] == "rejected" and bad["remaining_corrections"] == 1, bad
                assert "committed_capability_review_is_host_owned" in json.dumps(bad)
                effect.pop("capability_review")
                result = await call(
                    "submit_learning_result",
                    {"seed_id": seed, "result": self.handles.display(effect)},
                )
                assert result["status"] == "accepted", result
                self.final_context = q.current()
                self.macro = macro

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")


def test_actual_live_alpen_output_composes_and_settles_with_existing_deadline(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(subprocess, "Popen", deny)
    monkeypatch.setattr(OpenAIEmbeddingTransport, "embed", deny)
    root = tmp_path / "composition-v3"
    root.mkdir()
    shutil.copyfile(PACKET, root / "source-packet.json")
    trial = Trial(root, "qualification")
    try:
        trial.create()
        model = ComposedModel(root, trial.connect)
        app = trial.compose(model)
        snapshot = app.retrieval.bootstrap(
            trial.tenant,
            trial.viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId("composition:discovery"),
                trigger_evidence_id=next(iter(trial.mapping["evidence"].values())),
                object_ids=tuple(trial.mapping["objects"].values()),
            ),
        ).snapshot
        frontier = ScientificLearningFrontierRequest(
            tenant_id=trial.tenant,
            principal=trial.viewer,
            learning_run_id=RunId("composition:discovery"),
            learning_scope="company",
        )
        seed = ScientificLearningSeedRequest(
            tenant_id=trial.tenant,
            principal=trial.viewer,
            learning_scope="company",
            snapshot=snapshot,
            fallback_owner_object_id=trial.mapping["objects"][
                trial.packet["goal"]["owner_object_id"]
            ],
        )
        result = app.scientific_learning_loop.run_pass_with_tools(frontier, seed)
        assert result.status == "completed" and result.outcomes[0].disposition == "investigation"
        assert len(result.outcomes[0].capability_writes) == 3
        with trial.connect() as c:
            assert c.execute(
                "SELECT count(*) FROM semantic_runs.capability_versions"
            ).fetchone() == (3,)
            assert c.execute(
                "SELECT count(*) FROM semantic_runs.capability_publications"
            ).fetchone() == (1,)
        # Retain every actual action/quote/role/interface from the saved flat macro.
        views = app.capabilities.catalog(trial.viewer, tuple(trial.mapping["objects"].values()))
        definition = next(
            v.record.definition for v in views if v.record.definition.name == HOTFIX.definition.name
        )
        without_components = definition.model_copy(
            update={
                "steps": tuple(s.model_copy(update={"component": None}) for s in definition.steps)
            }
        )
        assert without_components == HOTFIX.definition
        recovered = trial.compose(BlockedModel())
        replay = recovered.scientific_learning_loop.run_pass_with_tools(frontier, seed)
        assert replay.status == "completed" and replay.replayed and model.sessions == 1
        views = recovered.capabilities.catalog(
            trial.viewer, tuple(trial.mapping["objects"].values())
        )
        assert len(views) == 3 and recovered.capabilities.source_evidence_ids(trial.viewer, views)
        assert model.final_context.working_explanation == SAVED["account"]
        save(root / "native-events.json", model.events)
        save(root / "result.json", result.model_dump(mode="json"))
        save(
            root / "proof.json",
            {
                "passed": True,
                "physical_model_calls": 0,
                "embedding_calls": 0,
                "proof": (
                    "authored native mechanics over exact saved Alpen output; no live speed claim"
                ),
                "capability_versions": 3,
                "publications": 1,
                "linked_micro_capabilities": 2,
                "initial_episode_in_create": True,
                "ordinary_inquiry_settled": True,
                "replayed": True,
                "simulated_clock_at_settlement": model.clock,
                "native_deadline_unchanged": 300,
            },
        )
        trial.capture("completed")
    finally:
        trial.retire()
        destination = os.environ.get("FYRALIS_COMPOSITION_PROOF")
        if destination:
            target = Path(destination) / tmp_path.parent.name / tmp_path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(root, target)
