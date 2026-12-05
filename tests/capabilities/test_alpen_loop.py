"""Real-source, authored-output replay of the current native Learning/Goal boundaries."""

import json
import os
import subprocess
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from fyralis.app import compose_runtime
from fyralis.foundation import FrozenClock, RunId, TenantId
from fyralis.objects import ObjectKind
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    SemanticTurnResponse,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityEpisode,
    CapabilityGrounding,
    CapabilityHandoff,
    CapabilityPublication,
    CapabilityReference,
    CapabilityStep,
    CapabilityUse,
)
from fyralis.semantic_loop.goals import GoalOperation
from fyralis.semantic_loop.learning_assessment import (
    LearningObservation,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningHypothesisOutput,
    LearningSeedProposal,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.answer_basis import authored_answer
from tests.support.capability_authoring import authored_capability_publication
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.semantic_loop_native_learning_effect import capability_review

FIXTURE = json.loads((Path(__file__).parent / "fixtures/alpen.json").read_text())
INITIAL = (
    (
        "ev_0b20cbbb98c03edcf96fc76aefbd582b",
        (
            "On July 7, Alpen reported the releases/0.3.0 tag, staging-test and "
            "production workflow and a recent first Testnet 3 production "
            "deployment; future mainnet branching remained proposed."
        ),
    ),
    (
        "ev_a38b35f2f2638d3caa9aee4ddf4ddef1",
        (
            "On September 4, Testnet was reported to run d24ebe2 deployed July "
            "17, while releases/0.3.0 had accumulated further changes."
        ),
    ),
    (
        "ev_4fb704ec5bda18ae3754b20463c4b9fa",
        (
            "On September 4, infra requested a separate branch with cherry-picked "
            "changes before it could trigger image builds; completion was not "
            "established by that request."
        ),
    ),
)
LATER = (
    FIXTURE["late_id"],
    (
        "On September 7, Alpen reported the Friday Testnet proving hotfix "
        "applied; it limits concurrent proofs, is outside the release branch and "
        "is not on mainnet. Revert versus release-branch update and mainnet "
        "rollout remained undecided."
    ),
)


def observations(context):
    return {
        entry.statement: LearningObservation(
            entry_version_id=entry.entry_version_id, quote=entry.statement
        )
        for trajectory in context.trajectories
        for entry in trajectory.entries
    }


def assessment(context, owner, change="new"):
    return CapabilityGrounding(
        basis="reported_action",
        scope="Reported Testnet release mechanics, not reliable mainnet promotion",
        observations=tuple(observations(context).values()),
        limits=("No universal branch parity or completed mainnet release is established",),
    )


def initial_publication(context):
    owner = context.owner_candidates[0].object_id
    refs = observations(context)
    early, deployed = (refs[statement] for _, statement in INITIAL[:2])
    identify = CapabilityDefinition(
        name="Identify a Testnet deployment candidate",
        outcome="A concrete source-code candidate for deployment",
        inputs=("Release code",),
        outputs=("Tag or commit identity",),
        conditions=("Described release workflow; actual code versions are reported",),
        exclusions=("Does not prove all candidates received product signoff",),
        unknowns=("Exact test/signoff evidence for each deployment is incomplete",),
        steps=(
            CapabilityStep(
                key="identify",
                action="Select an identifiable release-code candidate",
                role="Engineering/repository maintainers",
                inputs=("Release code",),
                outputs=("Tag or commit",),
                support=(early, deployed),
            ),
        ),
    )
    deploy = CapabilityDefinition(
        name="Deploy a bounded Testnet code change",
        outcome="A reported Testnet deployment",
        inputs=("Identified code candidate",),
        outputs=("Reported deployed code",),
        exclusions=("Does not establish mainnet readiness or incident recovery reliability",),
        unknowns=("Approval, staging dwell time and verification records are not complete",),
        steps=(
            CapabilityStep(
                key="stage",
                action="Use staging and testing described in the current release workflow",
                role="Engineering/infra",
                outputs=("Candidate tested sufficiently according to the described workflow",),
                support=(early,),
            ),
            CapabilityStep(
                key="deploy",
                action="Deploy the selected code to Testnet",
                role="Infra/release operators",
                support=(early, deployed),
            ),
        ),
        handoffs=(
            CapabilityHandoff(
                source_step="stage",
                target_step="deploy",
                condition=(
                    "Staging testing judged sufficient in the described workflow; "
                    "the exact threshold is unknown"
                ),
                transferred="Identified candidate and staging result",
                support=(early,),
            ),
        ),
    )
    macro = CapabilityDefinition(
        name="Deliver an identifiable Alpen Testnet release",
        outcome="Move a bounded code candidate into Testnet operation",
        inputs=("Release-code change",),
        outputs=("Reported Testnet deployment",),
        conditions=(
            "Bounded to reported Testnet episodes, not a validated mainnet promotion policy",
        ),
        exclusions=(
            "No blanket product/QA approval, mainnet authorization or future availability",
        ),
        unknowns=(
            (
                "Image-build verification and product handoff evidence are not "
                "established by the selected deployment observations"
            ),
        ),
        steps=(
            CapabilityStep(
                key="candidate",
                action="Identify candidate code",
                role="Engineering",
                component=CapabilityReference(capability_id="new:identify", version=1),
                support=(early, deployed),
            ),
            CapabilityStep(
                key="rollout",
                action="Stage and deploy the candidate",
                role="Infra",
                component=CapabilityReference(capability_id="new:deploy", version=1),
                support=(early, deployed),
            ),
        ),
        handoffs=(
            CapabilityHandoff(
                source_step="candidate",
                target_step="rollout",
                condition=(
                    "A source-code candidate is identified for the described release workflow"
                ),
                transferred="Tag or commit identity",
                support=(early,),
            ),
        ),
    )
    return CapabilityPublication(
        command_id="initial-map",
        changes=tuple(
            CapabilityChange(
                key=key,
                operation="create",
                provider_object_id=owner,
                definition=definition,
                assessment=assessment(context, owner),
            )
            for key, definition in (("identify", identify), ("deploy", deploy), ("macro", macro))
        ),
    )


class AuthoredLearning:
    def __init__(self, connect):
        self.connect = connect
        self.phase = "initial"
        self.trace = []
        self.records = []
        self.parent_reviewed = False

    def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
        if self.phase == "initial":
            return self.run_initial_mcp(request, select, prepare)
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=(
                            "What bounded release ability do these reported "
                            "deployments establish, and what changes later?"
                        ),
                        why_useful=(
                            "Apply concrete existing work mechanics to the "
                            "desired release-promotion Goal without claiming the "
                            "Goal is achieved."
                        ),
                        focus_object_ids=tuple(
                            {entry.object_id for entry in request.frontier_entries}
                        ),
                        source_entry_version_ids=tuple(
                            entry.entry_version_id for entry in request.frontier_entries
                        ),
                    ),
                )
            )
        )
        question = prepare(ids[0])
        assert question.current().goal_context is not None
        assert question.explain is not None
        question.explain(
            "Source-reviewed, authored capability map; deployment ability is "
            "bounded and mainnet policy remains a Goal."
        )
        self.trace.append(question.current().model_dump(mode="json"))
        question.read_capabilities({})
        question.explain(
            "Later hotfix confirms one deployment and contradicts universal "
            "release-branch consistency; mainnet rollout is undecided."
        )
        views = question.current().capability_context
        micro = next(
            view.record
            for view in views
            if view.record.definition.name == "Deploy a bounded Testnet code change"
        )
        late = observations(question.current())[LATER[1]]
        update = CapabilityPublication(
            command_id="later-episode",
            changes=(
                CapabilityChange(
                    key="episode",
                    operation="episode",
                    capability_id=micro.capability_id,
                    expected_version=1,
                    provider_object_id=micro.provider_object_id,
                    episode=CapabilityEpisode(
                        key="proving-hotfix",
                        summary=LATER[1],
                        step_status={"deploy": "reported_done", "stage": "unknown"},
                        support=(late,),
                    ),
                ),
            ),
        )
        published = question.publish_capabilities(update.model_dump(mode="json"))
        assert published["capabilities"][0]["record"]["definition_version"] == 1
        micro = next(
            view.record
            for view in question.current().capability_context
            if view.record.capability_id == micro.capability_id and view.record.version == 2
        )
        revised = micro.definition.model_copy(
            update={
                "conditions": (
                    (
                        "Testnet can temporarily carry an isolated hotfix outside "
                        "the release branch; do not assume branch parity"
                    ),
                ),
                "unknowns": (
                    *micro.definition.unknowns,
                    "Revert versus release/mainnet update requires a separate decision",
                ),
            }
        )
        changed = question.publish_capabilities(
            CapabilityPublication(
                command_id="later-definition",
                changes=(
                    CapabilityChange(
                        key="narrow",
                        operation="revise",
                        capability_id=micro.capability_id,
                        expected_version=2,
                        provider_object_id=micro.provider_object_id,
                        definition=revised,
                        assessment=assessment(
                            question.current(), micro.provider_object_id, "narrowed"
                        ),
                    ),
                ),
            ).model_dump(mode="json")
        )
        assert changed["capabilities"][0]["record"]["definition_version"] == 2
        self.records = [view["record"] for view in changed["capabilities"]]
        # Re-read the parent: episode progress did not change its contract, but a child
        # definition change now needs an explicit, supported parent revision.
        refreshed = question.read_capabilities({})["capabilities"]
        macro_view = next(
            view
            for view in refreshed
            if "Deliver an identifiable" in view["record"]["definition"]["name"]
        )
        assert macro_view["needs_review"] and macro_view["review_reasons"] == [
            "component_definition_changed:rollout"
        ]
        macro = next(
            view.record
            for view in question.current().capability_context
            if view.record.capability_id == macro_view["record"]["capability_id"]
        )
        child = changed["capabilities"][0]["record"]
        steps = tuple(
            step.model_copy(
                update={
                    "component": CapabilityReference(
                        capability_id=child["capability_id"], version=child["version"]
                    )
                }
            )
            if step.key == "rollout"
            else step
            for step in macro.definition.steps
        )
        parent_definition = macro.definition.model_copy(
            update={
                "steps": steps,
                "conditions": (
                    *macro.definition.conditions,
                    (
                        "Release-branch parity is not guaranteed; verify the "
                        "isolated Testnet hotfix before promotion"
                    ),
                ),
                "unknowns": (
                    (
                        "Image-build verification, product signoff and the "
                        "revert-versus-mainnet decision remain incomplete"
                    ),
                ),
            }
        )
        question.explain(
            "The later source narrows the deployment contract and its parent: "
            "reference the revised micro program and preserve the unmade mainnet "
            "decision."
        )
        repaired = question.publish_capabilities(
            CapabilityPublication(
                command_id="review-parent",
                changes=(
                    CapabilityChange(
                        key="parent",
                        operation="revise",
                        capability_id=macro.capability_id,
                        expected_version=1,
                        provider_object_id=macro.provider_object_id,
                        definition=parent_definition,
                        assessment=assessment(
                            question.current(), macro.provider_object_id, "narrowed"
                        ),
                    ),
                ),
            ).model_dump(mode="json")
        )
        assert not repaired["capabilities"][0]["needs_review"]
        self.parent_reviewed = True
        outcome = question.submit(
            LearningHypothesisOutput(
                decision="no_candidate",
                capability_review=capability_review(question.current()),
                reason=(
                    "Capability map published through its native domain; no "
                    "duplicate synthesized-State belief is needed."
                ),
            )
        )
        assert outcome["status"] == "accepted", outcome

    def run_initial_mcp(self, request, select, prepare):
        import asyncio

        import httpx2
        from mcp.client.session import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        from fyralis.providers import CodexCliConfig, CodexCliProvider
        from fyralis.providers.learning_handles import LearningHandles

        handles = LearningHandles()
        handles.issue(request.model_dump(mode="json"))
        selected_question = []
        events = []

        def prepared(seed_id):
            question = prepare(seed_id)
            read = question.read_capabilities
            assert read is not None

            def host_bounded_catalog(query):
                return read(query if "references" in query else {**query, "limit": 2})

            question = replace(question, read_capabilities=host_bounded_catalog)
            selected_question.append(question)
            return question

        def runner(command, prompt, workspace, timeout, environment, abort=None):
            assert "CAPABILITY MAPPING IS INDEPENDENT OF SCIENTIFIC CLAIM ADMISSION" in prompt
            for name in ("read_learning_capabilities", "publish_learning_capabilities"):
                assert any(name in item for item in command)
            prefix = "mcp_servers.fyralis_search.url="
            url = json.loads(
                next(item[len(prefix) :] for item in command if item.startswith(prefix))
            )

            async def drive():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                    ) as client,
                    streamable_http_client(url, http_client=client) as streams,
                    ClientSession(*streams) as session,
                ):
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    schema = next(
                        tool.input_schema
                        for tool in tools
                        if tool.name == "publish_learning_capabilities"
                    )
                    assert "$ref" not in json.dumps(schema)

                    async def call(name, payload):
                        result = await session.call_tool(name, payload)
                        assert not result.is_error, result
                        events.append(
                            {
                                "tool": name,
                                "arguments": payload,
                                "result": result.structured_content,
                            }
                        )
                        return result.structured_content

                    selected_owner = next(
                        entry.object_id
                        for entry in request.frontier_entries
                        if entry.statement == INITIAL[0][1]
                    )
                    proposed = LearningDiscoveryOutput(
                        seeds=(
                            LearningSeedProposal(
                                ordinal=1,
                                hypothesis=(
                                    "Which existing Alpen release ability and "
                                    "supported interfaces do the reported "
                                    "deployments establish?"
                                ),
                                why_useful=(
                                    "Apply bounded operating understanding to the "
                                    "release-promotion Goal, preserving missing "
                                    "verification."
                                ),
                                focus_object_ids=(selected_owner,),
                                source_entry_version_ids=tuple(
                                    entry.entry_version_id
                                    for entry in request.frontier_entries
                                    if entry.object_id == selected_owner
                                ),
                            ),
                        )
                    )
                    selected = await call(
                        "select_learning_questions",
                        current_authored_arguments(
                            "select_learning_questions",
                            {"result": handles.display(proposed.model_dump(mode="json"))},
                        ),
                    )
                    seed_id = selected["seed_ids"][0]
                    question = selected_question[0]
                    assert (
                        question.current().goal_context is not None
                        and LATER[1] not in question.current().model_dump_json()
                    )
                    self.trace.append(question.current().model_dump(mode="json"))
                    await call(
                        "finish_learning_explanation",
                        {
                            "seed_id": seed_id,
                            "explanation": (
                                "Reported deployments establish bounded Testnet "
                                "ability. The operating program remains partial; "
                                "the desired mainnet promotion policy is "
                                "unverified."
                            ),
                        },
                    )
                    publication = initial_publication(question.current())
                    first_change = publication.changes[0]
                    invalid_definition = first_change.definition.model_copy(
                        update={
                            "steps": (
                                first_change.definition.steps[0].model_copy(
                                    update={
                                        "component": CapabilityReference(
                                            capability_id="new:missing-child", version=1
                                        ),
                                    }
                                ),
                                *first_change.definition.steps[1:],
                            ),
                        }
                    )
                    invalid = publication.model_copy(
                        update={
                            "changes": (
                                first_change.model_copy(update={"definition": invalid_definition}),
                                *publication.changes[1:],
                            )
                        }
                    )
                    bad = await call(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": handles.display(
                                authored_capability_publication(invalid)
                            ),
                        },
                    )
                    assert bad["status"] == "rejected" and bad["remaining_corrections"] == 2
                    assert "child created in this batch" in json.dumps(bad)
                    with self.connect() as connection:
                        assert connection.execute(
                            "SELECT count(*) FROM semantic_runs.capability_publications"
                        ).fetchone() == (0,)
                    accepted = await call(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": handles.display(
                                authored_capability_publication(publication)
                            ),
                        },
                    )
                    assert accepted["status"] == "published"
                    replay = await call(
                        "publish_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "publication": handles.display(
                                authored_capability_publication(publication)
                            ),
                        },
                    )
                    transient = {"session_time_budget", "submission_schema"}
                    assert {k: v for k, v in replay.items() if k not in transient} == {
                        k: v for k, v in accepted.items() if k not in transient
                    }
                    first_page = await call(
                        "read_learning_capabilities", {"seed_id": seed_id, "query": {}}
                    )
                    assert (
                        len(first_page["capabilities"] or first_page["capability_references"]) == 2
                    )
                    assert first_page["continuation"] and not first_page["complete"]
                    second_query = {"continuation": first_page["continuation"]}
                    second_page = await call(
                        "read_learning_capabilities", {"seed_id": seed_id, "query": second_query}
                    )
                    assert (
                        len(second_page["capabilities"] or second_page["capability_references"])
                        == 1
                    )
                    assert second_page["continuation"] is None and second_page["complete"]
                    repeated_page = await call(
                        "read_learning_capabilities", {"seed_id": seed_id, "query": second_query}
                    )
                    assert {
                        k: v for k, v in repeated_page.items() if k != "session_time_budget"
                    } == {k: v for k, v in second_page.items() if k != "session_time_budget"}
                    returned = set()
                    for page in (first_page, second_page):
                        returned.update(
                            view["record"]["capability_id"] for view in page["capabilities"]
                        )
                        returned.update(
                            accepted["capability_choices"][choice]["capability_id"]
                            for choice in page.get("capability_references", ())
                        )
                    assert returned == {
                        view["record"]["capability_id"] for view in accepted["capabilities"]
                    }
                    read = await call(
                        "read_learning_capabilities",
                        {
                            "seed_id": seed_id,
                            "query": {"references": list(accepted["capability_choices"])},
                        },
                    )
                    assert len(read["capabilities"]) == 3
                    await call(
                        "finish_learning_explanation",
                        {
                            "seed_id": seed_id,
                            "explanation": (
                                "Read back the published operating programs; "
                                "preserve bounded Testnet scope and unknown "
                                "mainnet approval."
                            ),
                        },
                    )
                    self.records = [
                        view.record.model_dump(mode="json")
                        for view in question.current().capability_context
                    ]
                    ordinary_bad = await call(
                        "submit_learning_result",
                        {
                            "seed_id": seed_id,
                            "result": {
                                "decision": "no_candidate",
                                "reason": "No scientific belief",
                                "capability_review": handles.display(
                                    capability_review(question.current()).model_dump(mode="json")
                                ),
                            },
                        },
                    )
                    assert (
                        ordinary_bad["status"] == "rejected"
                        and ordinary_bad["remaining_corrections"] == 1
                    )
                    assert "committed_capability_review_is_host_owned" in json.dumps(ordinary_bad)

                    settled = await call(
                        "submit_learning_result",
                        {
                            "seed_id": seed_id,
                            "result": {
                                "decision": "no_candidate",
                                "reason": (
                                    "Capability program map published; do not "
                                    "duplicate it as synthesized State."
                                ),
                            },
                        },
                    )
                    assert settled["status"] == "accepted", settled

            asyncio.run(drive())
            Path(command[command.index("--output-last-message") + 1]).write_text(
                json.dumps({"status": "completed"})
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        provider = CodexCliProvider(
            CodexCliConfig(),
            runner=lambda *args: (_ for _ in ()).throw(AssertionError("No physical provider")),
            tool_runner=runner,
        )
        provider.run_learning_pass_with_tools(request, select, prepared)
        self.mcp_events = events


class AuthoredGoal:
    def __init__(self):
        self.turns = []

    def deliberate(self, request):
        self.turns.append(request)
        assert request.capability_context
        macro = next(
            view.record
            for view in request.capability_context
            if len(view.record.definition.steps) == 2
            and "Deliver an identifiable" in view.record.definition.name
        )
        sources = request.context.visible_evidence
        assert sources
        source = next(
            (source for source in sources if "hotfix on testnet" in source.content), sources[0]
        )
        later = "hotfix on testnet" in source.content
        text = (
            (
                "The reported Testnet hotfix is outside the release branch and "
                "not deployed on mainnet; revert versus release/mainnet update "
                "needs a decision."
            )
            if later
            else (
                "Reported Testnet deployments establish bounded existing release "
                "ability; the desired cross-functional mainnet promotion policy "
                "remains unverified."
            )
        )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(text=text, factual=True, citation_handles=(source.handle,)),
                    ),
                    coverage_statement=(
                        "Bounded source-reviewed replay, not autonomous "
                        "assessment or a mainnet readiness verdict."
                    ),
                    goal_gap=GoalGapAnswerDetails(
                        brief=GoalGapBrief(
                            title="Verify release promotion readiness",
                            position=text,
                            basis_evidence=(source.handle,),
                        ),
                        conditions=(
                            GoalGapCondition(
                                label=(
                                    "Apply existing Testnet release ability to the promotion Goal"
                                ),
                                summary=text,
                                status="unknown",
                                basis_evidence=(source.handle,),
                                capability_uses=(
                                    CapabilityUse(
                                        capability=CapabilityReference(
                                            capability_id=macro.capability_id, version=macro.version
                                        ),
                                        step_keys=("candidate", "rollout"),
                                        application=(
                                            "Use identified code and rollout "
                                            "interfaces; verify missing signoff "
                                            "and branch parity before mainnet "
                                            "decisions."
                                        ),
                                    ),
                                ),
                            ),
                        ),
                    ),
                ),
            )
        )


def consume_goal_through_mcp(app, model, viewer, goal_id, receipt_root):
    """Use the actual unified Goal adapter, wire decoder, source delivery and publication."""
    import asyncio
    from contextlib import closing

    import httpx2
    from jsonschema import Draft202012Validator
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.providers.goal_gap_wire import capability_choices

    refresh = app.goal_gaps.request_refresh(viewer, goal_id, "later-goal-use")
    events = []
    from uuid import uuid4

    event_path = receipt_root / ("goal-mcp-" + uuid4().hex[:8] + ".jsonl")

    def wire(value):
        if isinstance(value, dict):
            if set(value) == {"kind", "token"}:
                return value["token"]
            return {key: wire(item) for key, item in value.items()}
        if isinstance(value, list):
            return [wire(item) for item in value]
        return value

    with closing(
        GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(app.goal_gaps, app.goal_next, viewer, (refresh.refresh_id,)),
        )
    ) as native:

        def runner(command, prompt, workspace, timeout, environment, abort=None):
            prefix = "mcp_servers.fyralis_search.url="
            url = json.loads(
                next(item[len(prefix) :] for item in command if item.startswith(prefix))
            )

            async def drive():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                    ) as client,
                    streamable_http_client(url, http_client=client) as streams,
                    ClientSession(*streams) as session,
                ):
                    await session.initialize()

                    async def call(name, payload):
                        result = await session.call_tool(name, payload)
                        assert not result.is_error, json.dumps(result.structured_content, indent=2)
                        event = json.loads(
                            json.dumps(
                                {
                                    "tool": name,
                                    "arguments": payload,
                                    "result": result.structured_content,
                                }
                            )
                        )
                        events.append(event)
                        with event_path.open("a") as stream:
                            stream.write(json.dumps(event) + "\n")
                        return result.structured_content

                    while native.turn is not None:
                        packet = await call("read_goal_reasoning", {})
                        assert packet["context_delta"]["capability_context"]["replace"]
                        assert "capability_guidance" in packet["context_delta"]
                        assert "capability_uses" in json.dumps(packet["response_schema"])
                        for original in packet["original_sources"]:
                            continuation = None
                            while True:
                                page = await call(
                                    "read_goal_source",
                                    {"source": original["handle"]}
                                    | ({"continuation": continuation} if continuation else {}),
                                )
                                assert page["content"]
                                if page["continuation"] is None:
                                    break
                                continuation = page["continuation"]
                        current_turn = native.turn.current_turn()
                        response = model.deliberate(current_turn)
                        output = authored_answer(
                            wire(response.model_dump(mode="json")), packet["response_schema"]
                        )
                        choices = capability_choices(current_turn.capability_context)
                        answer_schema = next(
                            branch["properties"]
                            for branch in packet["response_schema"]["properties"]["calls"]["items"][
                                "anyOf"
                            ]
                            if branch["properties"]["tool"].get("const") == "answer"
                        )
                        gap_schema = answer_schema["goal_gap"]
                        if "anyOf" in gap_schema:
                            gap_schema = next(
                                branch
                                for branch in gap_schema["anyOf"]
                                if branch.get("type") == "object"
                            )
                        condition_schema = gap_schema["properties"]["conditions"]["items"]
                        capability_uses = Draft202012Validator(
                            condition_schema["properties"]["capability_uses"]
                        )
                        for item in output["calls"]:
                            for condition in (item.get("goal_gap") or {}).get("conditions", []):
                                for use in condition.get("capability_uses", []):
                                    reference = use["capability"]
                                    choice = next(
                                        choice
                                        for choice, record in choices.items()
                                        if record.capability_id == reference["capability_id"]
                                        and record.version == reference["version"]
                                    )
                                    use["capability"] = choice
                                capability_uses.validate(condition.get("capability_uses", []))
                        output = {
                            "calls": [
                                {key: value for key, value in item.items() if value is not None}
                                for item in output["calls"]
                            ]
                        }
                        # Empty optional fields are now host defaults. Exercise a genuine
                        # current-envelope type error, then restore the exact authored calls.
                        malformed_output = {**output, "calls": {}}
                        malformed = await session.call_tool(
                            "submit_goal_reasoning", {"result": malformed_output}
                        )
                        assert malformed.is_error
                        rejected = malformed.structured_content
                        assert rejected["status"] == "rejected" and "input_schema" in rejected
                        assert rejected["error"] == "submit_goal_reasoning_invalid_arguments"
                        result = await call("submit_goal_reasoning", {"result": output})
                        assert result["status"] in {"pending", "completed"}, json.dumps(
                            result, indent=2
                        )
                    assert native.completed

            asyncio.run(drive())
            Path(command[command.index("--output-last-message") + 1]).write_text(
                json.dumps({"status": "completed"})
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        provider = CodexCliProvider(
            CodexCliConfig(),
            tool_runner=runner,
            runner=lambda *args: (_ for _ in ()).throw(AssertionError("No physical provider")),
        )
        provider.run_goal_reasoning_with_tools(native)
        assert native.completed and native.result[0]["gap"]["status"] == "completed"
    return events


def test_alpen_goal_capability_program_later_update_and_restart(
    connection_factory, instant, monkeypatch, tmp_path
):
    def forbidden(*args, **kwargs):
        raise AssertionError("Physical provider/process launch forbidden")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    model, learning = AuthoredGoal(), AuthoredLearning(connection_factory)

    def compose():
        return compose_runtime(
            connection_factory,
            model,
            scientific_learning_model=learning,
            goal_gap_authorizer=lambda p, g: True,
            goal_gap_reader_authorizer=lambda p, g: True,
            goal_next_authorizer=lambda p, g: True,
            clock=FrozenClock(instant),
        )

    app = compose()
    tenant = TenantId("alpen-capability-replay")
    viewer = principal(tenant)
    owner = register_object(
        app.objects, tenant, "alpen", "alpen-company", kind=ObjectKind.ORGANIZATION
    )
    image_context = register_object(app.objects, tenant, "images", "image-build-context")
    sources = {row["evidence_id"]: row for row in FIXTURE["sources"]}
    remap = {}

    def ingest(identifier, statement=None):
        target = image_context if identifier == INITIAL[2][0] else owner
        row = sources[identifier]
        evidence = commit_evidence(
            app.evidence,
            tenant,
            source="alpen-archive",
            item=identifier,
            content=row["content"],
            locator=row["source_locator"],
            source_created_at=datetime.fromisoformat(row["source_created_at"]),
            source_updated_at=datetime.fromisoformat(row["source_updated_at"]),
        )
        # The company name is literally present in these archived transcript/Slack URLs.
        if target.canonical_name in evidence.candidate.content:
            bind_objects(app.objects, evidence, (target,), viewer)
        remap[identifier] = str(evidence.evidence_id)
        run = RunId("restore:" + identifier)
        context = app.retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run,
                trigger_evidence_id=evidence.evidence_id,
                object_ids=(target.object_id,),
            ),
        )
        app.journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=run,
                principal=viewer,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        if statement:
            head = (
                app.object_states.load(tenant, viewer, context.snapshot, (target.object_id,))
                .targets[0]
                .current
            )
            mutation = make_object_local_state_entry_mutation(
                operation_ordinal=1,
                operation="add",
                dimension="Reported release work " + identifier[-8:],
                entry_id=identifier,
                entry_version=1,
                entry_version_id=identifier + ":state:1",
                statement=statement,
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(target.object_id,),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            effect = make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=target.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0 if head is None else head.state_version,
                expected_prior_effect_digest=None if head is None else head.effect_digest,
                supporting_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(target.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=tuple(
                    sorted(
                        (
                            *(head.active_entry_version_ids if head else ()),
                            mutation.entry_version_id,
                        )
                    )
                ),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="1" * 64,
                    model_evidence_ids=(evidence.evidence_id,),
                    trigger_evidence_ids=(evidence.evidence_id,),
                ),
            )
            app.object_states.apply_effects(tenant, run, viewer, (effect,))
        return evidence, context

    for identifier in FIXTURE["goal"]["supporting_evidence_ids"]:
        evidence, context = ingest(identifier)
    goal = app.goals.apply(
        tenant,
        context.snapshot.scope_id,
        viewer,
        (
            GoalOperation(
                goal_id=FIXTURE["goal"]["goal_id"],
                operation="add",
                ordinal=1,
                expected_version=0,
                owner_object_id=owner.object_id,
                desired_state=FIXTURE["goal"]["desired_state"],
                standing="inferred",
                grounded_object_ids=(owner.object_id,),
                operation_evidence_ids=tuple(
                    type(evidence.evidence_id)(remap[key])
                    for key in FIXTURE["goal"]["supporting_evidence_ids"]
                ),
                supporting_evidence_ids=tuple(
                    type(evidence.evidence_id)(remap[key])
                    for key in FIXTURE["goal"]["supporting_evidence_ids"]
                ),
                reason="Replay of the archived inferred Alpen Goal; native IDs remapped",
                access_scope_digest=context.snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=0,
    ).versions[0]
    for identifier, statement in INITIAL:
        evidence, context = ingest(identifier, statement)

    def run_learning(name):
        return app.scientific_learning_loop.run_pass_with_tools(
            ScientificLearningFrontierRequest(
                tenant_id=tenant,
                learning_run_id=RunId(name),
                learning_scope="company",
                principal=viewer,
            ),
            ScientificLearningSeedRequest(
                tenant_id=tenant,
                learning_scope="company",
                principal=viewer,
                snapshot=context.snapshot,
                fallback_owner_object_id=owner.object_id,
            ),
        )

    original_basis_authorizer = app.capabilities._authorize_basis
    fence_checks = []

    def checked_basis(principal, request_json, context_json, prefix):
        if prefix is not None:
            with connection_factory() as connection:
                published = connection.execute(
                    (
                        "SELECT 1 FROM semantic_runs.capability_publications WHERE tenant_id=%s "
                        "AND context->>'seed_id'=%s LIMIT 1"
                    ),
                    (str(tenant), context_json["seed_id"]),
                ).fetchone()
                if published is None:
                    key = f"state-object:{tenant}:{owner.object_id}"
                    held = connection.execute(
                        (
                            "SELECT EXISTS(SELECT 1 FROM pg_locks WHERE locktype='advisory' AND "
                            "granted AND database=(SELECT oid FROM pg_database WHERE "
                            "datname=current_database()) AND "
                            "classid::bigint=((hashtextextended(%s,0)>>32)&4294967295) AND "
                            "objid::bigint=(hashtextextended(%s,0)&4294967295))"
                        ),
                        (key, key),
                    ).fetchone()[0]
                    assert held, (
                        "Capability publisher must participate in the existing Next/Outcome fence"
                    )
                    fence_checks.append(held)
        return original_basis_authorizer(principal, request_json, context_json, prefix)

    app.capabilities._authorize_basis = checked_basis
    initial_snapshot = context.snapshot
    first = run_learning("initial-capability-map")
    # The missing local component rejects before reaching the canonical writer.
    # The one valid publication still takes the existing Next/Outcome fence.
    assert first.status == "completed" and fence_checks == [True]
    initial_records = tuple(learning.records)
    assert len(initial_records) == 3 and all(
        LATER[1] not in json.dumps(record) for record in initial_records
    )
    assessed = app.goal_gaps.refresh(viewer, goal.goal_id, "initial-goal-use")
    assert assessed.status == "completed", assessed
    initial_turn_count = len(model.turns)
    app = compose()  # Fresh composition, no in-memory catalog survives.
    events_before_replay = len(learning.mcp_events)
    replayed = run_learning("initial-capability-map")
    assert replayed.status == "completed" and replayed.replayed
    assert len(learning.mcp_events) == events_before_replay
    assert len(first.outcomes[0].capability_writes) == 3
    from fyralis.semantic_loop.scientific_learning import LearningHypothesisRequest

    closed_context = LearningHypothesisRequest.model_validate_json(json.dumps(learning.trace[0]))
    assert INITIAL[2][1] not in observations(closed_context)
    initial_macro = next(
        record
        for record in initial_records
        if "Deliver an identifiable" in record["definition"]["name"]
    )
    initial_reference = CapabilityReference(capability_id=initial_macro["capability_id"], version=1)
    original_connect = app.capabilities._connect
    record_reads = []

    def counted_connect():
        record_reads.append(1)
        return original_connect()

    with monkeypatch.context() as scoped:
        scoped.setattr(app.capabilities, "_connect", counted_connect)
        with app.capabilities.authorization_boundary():
            first_read = app.capabilities.get(viewer, initial_reference, review=False)
            count = len(record_reads)
            assert (
                app.capabilities.get(viewer, initial_reference, review=False).record
                == first_read.record
            )
            assert len(record_reads) == count
            from fyralis.foundation import PrincipalId

            with pytest.raises(PermissionError):
                app.capabilities.get(
                    viewer.model_copy(update={"principal_id": PrincipalId("other-cache-reader")}),
                    initial_reference,
                    review=False,
                )
    with connection_factory() as connection:
        connection.execute(
            (
                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                "WHERE tenant_id=%s AND evidence_id=%s"
            ),
            (str(tenant), remap[INITIAL[2][0]]),
        )
    from fyralis.semantic_loop.errors import SemanticRunConflict

    with pytest.raises((PermissionError, SemanticRunConflict)):
        app.capabilities.get(viewer, initial_reference)
    assert app.goal_gaps.get(viewer, goal.goal_id).current_gap.freshness == "unavailable"
    with connection_factory() as connection:
        connection.execute(
            (
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                "WHERE tenant_id=%s AND evidence_id=%s"
            ),
            (str(tenant), remap[INITIAL[2][0]]),
        )
    assert app.capabilities.get(viewer, initial_reference).record.version == 1
    closed_publication = initial_publication(closed_context).model_copy(
        update={"command_id": "closed-write"}
    )
    with pytest.raises(PermissionError, match="exact active Learning question"):
        app.capabilities.publish(
            viewer,
            ScientificLearningSeedRequest(
                tenant_id=tenant,
                learning_scope="company",
                principal=viewer,
                snapshot=initial_snapshot,
                fallback_owner_object_id=owner.object_id,
            ),
            closed_context,
            closed_publication,
            statements={
                ref.entry_version_id: statement
                for statement, ref in observations(closed_context).items()
            },
            owner_ids=frozenset(owner.object_id for owner in closed_context.owner_candidates),
        )
    calls_before_replay = len(model.turns)
    assert app.goal_gaps.refresh(viewer, goal.goal_id, "initial-goal-use").status == "completed"
    assert len(model.turns) == calls_before_replay
    assert len(app.answering.capability_reader.catalog(viewer, (owner.object_id,))) == 3
    evidence, context = ingest(*LATER)
    from fyralis.app.goal_gap_worker import GoalGapChangeRouter

    router = GoalGapChangeRouter(connection_factory, capability_reader=app.capabilities)
    router.dispatch(tenant)
    router.deliver(viewer)
    # Settle raw-observation changes first, so only later capability publications can
    # invalidate this fresh assessment. No worker/model is resumed by this fixture.
    assert (
        app.goal_gaps.refresh(viewer, goal.goal_id, "before-program-revision").status == "completed"
    )
    assert app.goal_gaps.get(viewer, goal.goal_id).current_gap.freshness == "current"
    learning.phase = "later"
    second = run_learning("later-capability-update")
    assert second.status == "completed"
    # Metadata visibility must check the same full input closure as content reads.
    from psycopg.rows import dict_row

    from fyralis.app.goal_gap_worker import goal_change_visible

    view_id = app.goal_gaps._store.get_view(viewer, goal.version_id).view_id
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        event = cursor.execute(
            (
                "SELECT *,%s::text AS view_id FROM semantic_runs.goal_gap_changes WHERE "
                "tenant_id=%s AND event_kind='learning_capability' ORDER BY change_id "
                "DESC LIMIT 1"
            ),
            (view_id, str(tenant)),
        ).fetchone()
        assert not goal_change_visible(cursor, viewer, event)
        assert goal_change_visible(cursor, viewer, event, capability_reader=app.capabilities)
    with connection_factory() as connection:
        connection.execute(
            (
                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] WHERE "
                "tenant_id=%s AND evidence_id=%s"
            ),
            (str(tenant), remap[INITIAL[2][0]]),
        )
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        assert not goal_change_visible(cursor, viewer, event, capability_reader=app.capabilities)
    with connection_factory() as connection:
        connection.execute(
            (
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE "
                "tenant_id=%s AND evidence_id=%s"
            ),
            (str(tenant), remap[INITIAL[2][0]]),
        )
    router.dispatch(tenant)

    def interrupted_authorization(*args):
        raise RuntimeError("injected capability read interruption")

    with monkeypatch.context() as scoped:
        scoped.setattr(app.capabilities, "authorize_publication", interrupted_authorization)
        with pytest.raises(RuntimeError, match="read interruption"):
            router.deliver(viewer)
    delivered, invalidated = router.deliver(viewer)
    assert delivered and invalidated == 1
    assert app.goal_gaps.get(viewer, goal.goal_id).current_gap.freshness == "stale"
    with connection_factory() as connection:
        change_rows = connection.execute(
            (
                "SELECT evidence_ids FROM semantic_runs.goal_gap_changes WHERE "
                "tenant_id=%s AND event_kind='learning_capability'"
            ),
            (str(tenant),),
        ).fetchall()
    assert len(change_rows) == 4
    assert all(
        not row[0] for row in change_rows
    )  # Metadata uses full receipt authorization, not flattened Evidence.
    views = app.answering.capability_reader.catalog(viewer, (owner.object_id,))
    macro = next(view for view in views if "Deliver an identifiable" in view.record.definition.name)
    assert learning.parent_reviewed and not macro.needs_review and macro.record.version == 2
    goal_mcp_events = consume_goal_through_mcp(
        app,
        model,
        viewer,
        goal.goal_id,
        Path(os.environ.get("FYRALIS_TEST_RECEIPTS", str(tmp_path))),
    )
    app = compose()
    saved = app.goal_gaps.get(viewer, goal.goal_id)
    assert saved.goal.standing == "inferred" and saved.goal.version_id == goal.version_id
    assert "not deployed on mainnet" in saved.current_gap.text
    assert (
        saved.current_gap.conditions[0].capability_uses[0].capability.capability_id
        == macro.record.capability_id
    )
    historical = app.capabilities.catalog(
        viewer, (owner.object_id,), cutoff=initial_snapshot.evidence_cutoff_sequence
    )
    assert len(historical) == 3 and all(
        view.record.version == 1 and not view.needs_review for view in historical
    )
    with pytest.raises(PermissionError, match="authorized snapshot"):
        app.capabilities.get(
            viewer,
            CapabilityReference(capability_id=macro.record.capability_id, version=2),
            cutoff=initial_snapshot.evidence_cutoff_sequence,
        )
    # Uncited observed material was in the Learning input and must remain a read dependency.
    uncited_id = remap[INITIAL[2][0]]
    with connection_factory() as connection:
        connection.execute(
            (
                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                "WHERE tenant_id=%s AND evidence_id=%s"
            ),
            (str(tenant), uncited_id),
        )
    from fyralis.semantic_loop.errors import SemanticRunConflict

    with pytest.raises((PermissionError, SemanticRunConflict)):
        app.capabilities.get(
            viewer, CapabilityReference(capability_id=macro.record.capability_id, version=2)
        )
    assert app.goal_gaps.get(viewer, goal.goal_id).current_gap.freshness == "unavailable"
    with connection_factory() as connection:
        connection.execute(
            (
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                "WHERE tenant_id=%s AND evidence_id=%s"
            ),
            (str(tenant), uncited_id),
        )
    assert app.goal_gaps.get(viewer, goal.goal_id).current_gap.text == saved.current_gap.text
    # Another principal cannot adopt a private Learning publication merely by guessing its ID.
    from fyralis.foundation import PrincipalId

    other = viewer.model_copy(update={"principal_id": PrincipalId("other-reader")})
    with pytest.raises(PermissionError):
        app.capabilities.get(
            other, CapabilityReference(capability_id=macro.record.capability_id, version=2)
        )
    assert len(model.turns) > initial_turn_count
    assert any("Revert versus" in view.record.definition.unknowns[-1] for view in views)
    report = {
        "provider_calls": 0,
        "proof_kind": "provider-free authored-output native replay",
        "input_provenance": FIXTURE["provenance"],
        "source_ids": remap,
        "initial_programs": initial_records,
        "later_programs": [view.model_dump(mode="json") for view in views],
        "native_mcp_events": learning.mcp_events,
        "goal_mcp_events": goal_mcp_events,
        "learning_contexts": learning.trace,
        "goal_turns": [turn.model_dump(mode="json") for turn in model.turns],
        "goal_read": saved.model_dump(mode="json"),
        "parent_reviewed": learning.parent_reviewed,
        "goal_version_id": goal.version_id,
        "goal_standing": saved.goal.standing,
        "first": first.model_dump(mode="json"),
        "second": second.model_dump(mode="json"),
    }
    root = Path(os.environ.get("FYRALIS_TEST_RECEIPTS", str(tmp_path)))
    (root / "alpen-capability-loop.json").write_text(json.dumps(report, indent=2))
