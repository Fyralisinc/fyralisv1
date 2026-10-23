"""Authored MCP driver for the two-conversation wrapper; never imported by live dispatch."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    CapabilityChange,
    CapabilityDefinition,
    CapabilityEpisode,
    CapabilityHandoff,
    CapabilityPublication,
    CapabilityReference,
    CapabilityStep,
    CapabilityUse,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    LearningDiscoveryOutput,
    LearningSeedProposal,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.learning_assessment import (
    LearningAssessedCase,
    LearningMeaningAssessment,
    LearningObservation,
)
from scripts.run_capability_autonomy_alpen import Trial, claim_launch, save


def wire(value):
    if isinstance(value, dict):
        if set(value) == {"kind", "token"}:
            return value["token"]
        return {k: wire(v) for k, v in value.items()}
    if isinstance(value, list):
        return [wire(v) for v in value]
    return value


def assessment(context, owner, change="new"):
    entries = {
        e.entry_version_id: e
        for t in (
            *context.trajectories,
            *(t for r in context.search_rounds for t in r.trajectories),
        )
        for e in t.entries
    }
    refs = [
        LearningObservation(entry_version_id=e.entry_version_id, quote=e.statement)
        for e in entries.values()
    ]
    assert refs
    result = LearningMeaningAssessment(
        claim_change=change,
        comparison_unit="Authored mechanical cases, not live semantic evidence",
        cases=tuple(
            LearningAssessedCase(
                scope=f"mechanical-case-{i}",
                observations=(r,),
                grounding=True,
                falsification_test=True,
                counterexample=False,
            )
            for i, r in enumerate(refs[:2])
        ),
        case_separation="Scripted mechanical admission only; independence is not established",
        contribution="additional_understanding",
        contribution_explanation="Exercise native path",
        related_entry_version_ids=(),
        owner_object_id=owner,
        owner_reason="Issued company fallback",
    )
    return result, refs


def scripted(provider, phase, command, prompt, workspace, timeout, environment, abort):
    handles = LearningHandles()
    handles.issue(provider.discovery.model_dump(mode="json"))
    prefix = "mcp_servers.fyralis_search.url="
    url = json.loads(next(x[len(prefix) :] for x in command if x.startswith(prefix)))
    assert timeout == 300
    assert all(
        any(name in x for x in command)
        for name in (
            "publish_learning_capabilities",
            "read_goal_reasoning",
            "submit_goal_reasoning",
        )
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
                response = await session.call_tool(name, payload)
                assert not response.is_error, response
                result = response.structured_content
                assert result is not None
                return result

            request = provider.discovery
            proposal = LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="What existing work mechanics support this Goal and what "
                        "changes?",
                        why_useful="Exercise the native wrapper without a physical provider",
                        focus_object_ids=tuple(
                            dict.fromkeys(e.object_id for e in request.frontier_entries)
                        ),
                        source_entry_version_ids=tuple(
                            e.entry_version_id for e in request.frontier_entries
                        ),
                    ),
                )
            )
            selected = await call(
                "select_learning_questions",
                {"result": handles.display(proposal.model_dump(mode="json"))},
            )
            seed = selected["seed_ids"][0]
            question = provider.prepared[seed]
            if phase == "update":
                await call(
                    "search_state_history",
                    {
                        "seed_id": seed,
                        "questions": [
                            "release branch constraints and handover",
                            "Testnet Alpha deployment",
                        ],
                        "rationale": "Recover the old observations before updating their "
                        "derived programs",
                    },
                )
            handles.issue(question.current().model_dump(mode="json"))
            await call(
                "finish_learning_explanation",
                {
                    "seed_id": seed,
                    "explanation": "Authored wrapper qualification only; distinguish reports, "
                    "unknowns and desired policy.",
                },
            )
            context = question.current()
            company = next(o.object_id for o in context.owner_candidates if o.is_company_fallback)
            assessed, refs = assessment(
                context, company, "new" if phase == "discovery" else "narrowed"
            )
            if phase == "discovery":

                def micro(name, ref):
                    return CapabilityDefinition(
                        name=name,
                        outcome="Review bounded company work",
                        inputs=("Observed report",),
                        outputs=("Bounded account",),
                        unknowns=("Completion beyond the original report is unverified",),
                        steps=(
                            CapabilityStep(
                                key="review",
                                action="Review the reported evidence",
                                role="Reported team",
                                support=(ref,),
                            ),
                        ),
                    )

                one, two = micro("Harness micro one", refs[0]), micro("Harness micro two", refs[1])
                macro = CapabilityDefinition(
                    name="Harness macro",
                    outcome="Compose two bounded accounts",
                    unknowns=("Mechanical fixture, not discovered company understanding",),
                    steps=tuple(
                        CapabilityStep(
                            key=key,
                            action="Apply the supported bounded component",
                            role="Reported team",
                            component=CapabilityReference(capability_id="new:" + key, version=1),
                            support=(refs[i],),
                        )
                        for i, key in enumerate(("one", "two"))
                    ),
                    handoffs=(
                        CapabilityHandoff(
                            source_step="one",
                            target_step="two",
                            condition="When the input is available",
                            transferred="Bounded account",
                            support=(refs[0],),
                        ),
                    ),
                )
                publication = CapabilityPublication(
                    command_id="create",
                    changes=tuple(
                        CapabilityChange(
                            key=key,
                            operation="create",
                            provider_object_id=company,
                            definition=definition,
                            assessment=assessed,
                        )
                        for key, definition in (("one", one), ("two", two), ("macro", macro))
                    ),
                )
                invalid = publication.model_copy(
                    update={
                        "changes": (
                            publication.changes[0].model_copy(update={"assessment": None}),
                            *publication.changes[1:],
                        )
                    }
                )
                bad = await call(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed,
                        "publication": handles.display(invalid.model_dump(mode="json")),
                    },
                )
                assert bad["status"] == "rejected" and bad["remaining_corrections"] == 2
                payload = {
                    "seed_id": seed,
                    "publication": handles.display(publication.model_dump(mode="json")),
                }
                accepted = await call("publish_learning_capabilities", payload)
                assert accepted["status"] == "published"
                assert await call("publish_learning_capabilities", payload) == accepted
            else:
                catalog = await call("read_learning_capabilities", {"seed_id": seed, "query": {}})
                heads = {
                    v["record"]["definition"]["name"]: v["record"] for v in catalog["capabilities"]
                }
                micro = heads["Harness micro two"]
                record_id = micro["capability_id"]
                late = next(
                    r for r in refs if "hotfix" in r.quote and "preceding Friday" in r.quote
                )
                episode = CapabilityPublication(
                    command_id="episode",
                    changes=(
                        CapabilityChange(
                            key="episode",
                            operation="episode",
                            capability_id=record_id,
                            expected_version=1,
                            provider_object_id=company,
                            episode=CapabilityEpisode(
                                key="later",
                                summary=late.quote,
                                step_status={"review": "reported_done"},
                                support=(late,),
                            ),
                        ),
                    ),
                )
                result = await call(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed,
                        "publication": handles.display(episode.model_dump(mode="json")),
                    },
                )
                assert result["status"] == "rejected" and result["remaining_corrections"] == 2
                assert "working explanation" in str(result)
                await call(
                    "finish_learning_explanation",
                    {
                        "seed_id": seed,
                        "explanation": "Newly read programs retain hotfix uncertainty; update "
                        "supported progress.",
                    },
                )
                result = await call(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed,
                        "publication": handles.display(episode.model_dump(mode="json")),
                    },
                )
                assert result["capabilities"][0]["record"]["definition_version"] == 1
                definition = CapabilityDefinition.model_validate_json(
                    json.dumps(micro["definition"])
                )
                revised = definition.model_copy(
                    update={
                        "unknowns": (
                            *definition.unknowns,
                            "Revert versus release/mainnet update remains undecided",
                        )
                    }
                )
                publication = CapabilityPublication(
                    command_id="narrow",
                    changes=(
                        CapabilityChange(
                            key="narrow",
                            operation="revise",
                            capability_id=record_id,
                            expected_version=2,
                            provider_object_id=company,
                            definition=revised,
                            assessment=assessed,
                        ),
                    ),
                )
                result = await call(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed,
                        "publication": handles.display(publication.model_dump(mode="json")),
                    },
                )
                assert result["status"] == "published"
                current = await call("read_learning_capabilities", {"seed_id": seed, "query": {}})
                parent = next(
                    v
                    for v in current["capabilities"]
                    if v["record"]["definition"]["name"] == "Harness macro"
                )
                assert parent["needs_review"]
                await call(
                    "finish_learning_explanation",
                    {
                        "seed_id": seed,
                        "explanation": "The child changed; review the parent while retaining "
                        "unverified completion.",
                    },
                )
                macro = parent["record"]
                definition = CapabilityDefinition.model_validate_json(
                    json.dumps(macro["definition"])
                )
                revised = definition.model_copy(
                    update={
                        "steps": tuple(
                            s.model_copy(
                                update={
                                    "component": CapabilityReference(
                                        capability_id=record_id, version=3
                                    )
                                }
                            )
                            if s.key == "two"
                            else s
                            for s in definition.steps
                        )
                    }
                )
                publication = CapabilityPublication(
                    command_id="parent",
                    changes=(
                        CapabilityChange(
                            key="parent",
                            operation="revise",
                            capability_id=macro["capability_id"],
                            expected_version=1,
                            provider_object_id=company,
                            definition=revised,
                            assessment=assessed,
                        ),
                    ),
                )
                result = await call(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed,
                        "publication": handles.display(publication.model_dump(mode="json")),
                    },
                )
                assert result["status"] == "published"
            await call(
                "finish_learning_explanation",
                {
                    "seed_id": seed,
                    "explanation": "Read back the bounded capability account; no duplicate "
                    "synthesized State.",
                },
            )
            settled = await call(
                "submit_learning_result",
                {
                    "seed_id": seed,
                    "result": {
                        "decision": "no_candidate",
                        "reason": "Capability knowledge published in its own domain",
                    },
                },
            )
            assert settled["status"] == "accepted"
            packet = await call("read_goal_reasoning", {})
            while not provider.session.completed:
                for original in packet.get("original_sources", []):
                    offset = 0
                    while True:
                        page = await call(
                            "read_goal_source", {"source": original["handle"], "offset": offset}
                        )
                        if page["next_offset"] is None:
                            break
                        offset = page["next_offset"]
                turn = provider.session.turn.current_turn()
                macro = next(
                    v.record
                    for v in turn.capability_context
                    if v.record.definition.name == "Harness macro"
                )
                source = next(
                    (s for s in turn.context.visible_evidence if "hotfix on testnet" in s.content),
                    turn.context.visible_evidence[0],
                )
                text = (
                    "Reported Testnet hotfix is outside the release branch and not deployed on "
                    "mainnet; "
                    "revert versus release/mainnet update remains undecided."
                    if phase == "update"
                    else "Available reports describe bounded existing work; desired mainnet "
                    "promotion remains unverified."
                )
                response = SemanticTurnResponse(
                    calls=(
                        AnswerCall(
                            segments=(
                                AnswerSegment(
                                    text=text, factual=True, citation_handles=(source.handle,)
                                ),
                            ),
                            coverage_statement="Authored provider-free wrapper qualification, "
                            "not live semantic discovery",
                            goal_gap=GoalGapAnswerDetails(
                                brief=GoalGapBrief(
                                    title="Verify release promotion",
                                    position=text,
                                    basis_evidence=(source.handle,),
                                ),
                                conditions=(
                                    GoalGapCondition(
                                        label="Apply the bounded work account",
                                        summary=text,
                                        status="unknown",
                                        basis_evidence=(source.handle,),
                                        capability_uses=(
                                            CapabilityUse(
                                                capability=CapabilityReference(
                                                    capability_id=macro.capability_id,
                                                    version=macro.version,
                                                ),
                                                step_keys=("one", "two"),
                                                application=(
                                                    "Preserve unverified handoffs and completion"
                                                ),
                                            ),
                                        ),
                                    ),
                                ),
                            ),
                        ),
                    )
                )
                output = wire(response.model_dump(mode="json"))
                for item in output["calls"]:
                    for condition in item.get("goal_gap", {}).get("conditions", []):
                        condition["interventions"] = []
                packet = await call("submit_goal_reasoning", {"result": output})
                assert packet["status"] in {"pending", "completed"}, packet

    asyncio.run(drive())
    Path(command[command.index("--output-last-message") + 1]).write_text('{"status":"completed"}')
    return subprocess.CompletedProcess(command, 0, "", "")


def qualify(root):
    trial = Trial(root, "qualification")
    save(
        trial.directory / "budget.json",
        {
            "status": "open",
            "limit": 2,
            "used": 0,
            "kind": "scripted launch reservations; zero providers",
        },
    )
    try:
        trial.create()
        initial = trial.run_stage("discovery", scripted=scripted)
        assert initial["passed"]
        save(
            trial.directory / "discovery-gate.json",
            {"passed": True, "kind": "scripted mechanics only"},
        )
        later = trial.run_stage("update", scripted=scripted)
        assert later["passed"]
        try:
            claim_launch(trial.directory, "update")
        except AssertionError:
            pass
        else:
            raise AssertionError("Third launch was not denied")
        # Fresh application read and completed command replay must not dispatch a provider.
        app = trial.compose(None)
        assert (
            app.goal_gaps.get(trial.viewer, trial.packet["goal"]["goal_id"]).current_gap.freshness
            == "current"
        )
        assert (
            app.goal_gaps.refresh(trial.viewer, trial.packet["goal"]["goal_id"], "update").status
            == "completed"
        )
        save(
            root / "qualification.json",
            {
                "passed": True,
                "physical_model_calls": 0,
                "two_native_conversations": True,
                "discovery": initial,
                "update": later,
                "source_packet_sha256": __import__("hashlib")
                .sha256((root / "source-packet.json").read_bytes())
                .hexdigest(),
            },
        )
    except BaseException as error:
        save(
            root / "qualification.json",
            {
                "passed": False,
                "physical_model_calls": 0,
                "error_type": type(error).__name__,
                "error": str(error),
            },
        )
        raise
    finally:
        trial.retire()
