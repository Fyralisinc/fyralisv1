"""Scripted CLI authors see emitted packets only; native writers remain real."""

import asyncio
import json
import subprocess
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import jsonschema
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance
from fyralis.foundation import FrozenClock, ObjectId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.product.test_founder_feedback_loop import ProofRunner
from tests.providers.test_native_goal_hardening import VisibleView
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.answer_basis import authored_answer
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.ask_turn_wire import answer_ask_turn, ask_turn_packet
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.goal_ask_correction_loop import CORRECTION, SECRET, UPDATE, protected
from tests.support.goal_context_pages import collect_context
from tests.support.native_mcp import client


def _packet(prompt, marker, end=None):
    text = prompt.split(marker, 1)[1]
    return json.JSONDecoder().raw_decode(text)[0] if end is None else json.loads(text.split(end)[0])


def _latest(rows, text):
    return next((row for row in rows if CORRECTION in text(row)), None) or next(
        (row for row in rows if UPDATE in text(row)), rows[0]
    )


def _interpretation(message=None):
    return {
        "report_kind": "correction" if message == CORRECTION else "update" if message else "none",
        "report_passages": [message] if message else [],
        "action": None,
    }


class WireAuthor(ProductAskCliProvider):
    """No SemanticTurnRequest observer or semantic model shortcut is available."""

    def __init__(self, ledger=None, *, disabled=False):
        self.calls, self.packets, self.phases = 0, [], []
        self.route_calls = []
        self.disabled = disabled
        runner = self.transport if ledger is None else ledger.invoke
        super().__init__(
            CodexCliConfig(executable="/providers-disabled/codex", timeout_seconds=60),
            runner=runner,
            tool_runner=runner,
            mcp_event_sink=None if ledger is None else ledger.event,
            mcp_tool_result_sink=None if ledger is None else ledger.event,
        )

    def run_learning_pass_with_tools(self, *args, **kwargs):
        raise AssertionError("This Goal-only journey must never invoke Learning")

    def transport(self, command, prompt, workspace, timeout, **kwargs):
        assert not self.disabled, "Cold replay attempted a provider contact"
        route_packet = ask_turn_packet(prompt)
        if route_packet is not None:
            action = route_packet["message"] in (UPDATE, CORRECTION)
            self.route_calls.append(route_packet["message"])
            return answer_ask_turn(
                command, route_packet, kwargs, route="action" if action else "answer"
            )
        self.calls += 1
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        if "QUESTION_RECORDS_JSON\n" in prompt:
            packet = _packet(prompt, "QUESTION_RECORDS_JSON\n")
            self.packets.append({"kind": "product", "packet": packet, "schema": schema})
            value = self.product(packet)
            self.encode_product_segments(value, schema)
        elif "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n" in prompt:
            packet = _packet(
                prompt,
                "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n",
                "\nBELIEF_RECONCILIATION_REQUEST_JSON_END",
            )
            self.packets.append({"kind": "source", "packet": packet, "schema": schema})
            with ThreadPoolExecutor(max_workers=1) as process:
                value = process.submit(
                    asyncio.run, self.source(command, kwargs["child_environment"], packet)
                ).result(timeout=timeout)
        else:
            assert prompt.startswith("UNIFIED LEARNING GOAL REASONING."), prompt[:120]
            # A real CLI runs its async SDK outside the host's asyncio loop.
            # The scripted process retains that boundary even when the caller
            # synchronously drives maintenance from an async HTTP journey.
            with ThreadPoolExecutor(max_workers=1) as process:
                value = process.submit(
                    asyncio.run, self.goals(command, kwargs["child_environment"])
                ).result(timeout=timeout)
        return self.finish_transport(command, value, schema, kwargs)

    @staticmethod
    def encode_product_segments(reply, schema):
        # Preserve fixture-authored meaning under both historical and current Ask wires.
        options = schema["properties"]["calls"]["items"]["anyOf"]
        properties = next(
            option["properties"]
            for option in options
            if option["properties"]["tool"].get("const") == "answer"
        )
        if "message_interpretation" not in properties:
            for call in reply["calls"]:
                if call["tool"] == "answer":
                    assert call.pop("message_interpretation") == _interpretation()
        segments = properties["segments"]["items"]
        if any("claim" in variant["properties"] for variant in segments.get("anyOf", [segments])):
            for call in reply["calls"]:
                if call["tool"] == "answer":
                    for segment in call["segments"]:
                        segment.update(claim=segment.pop("text"), conditions=[], uncertainty=[])

    def finish_transport(self, command, value, schema, kwargs):
        """One scripted transport owner for response validation and known usage."""
        kwargs["abort"]()
        jsonschema.validate(value, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(value))
        event = {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}
        kwargs["diagnostic_sink"](
            {"event": "cli_progress", "cli_event": "turn.completed", "usage": event["usage"]}
        )
        return subprocess.CompletedProcess(command, 0, json.dumps(event) + "\n", "")

    @staticmethod
    def product(packet):
        message = packet.get("CURRENT_USER_MESSAGE")
        if message in (UPDATE, CORRECTION):
            segment = {
                "text": "Recorded as your report; processing and reassessment remain.",
                "factual": False,
                "basis": [],
            }
        else:
            entries = [
                entry
                for state in packet.get("object_local_states", [])
                for entry in state.get("entries", [])
            ]
            if entries:
                entry = _latest(entries, lambda row: row["statement"])
                segment = {
                    "text": entry["statement"],
                    "factual": True,
                    "basis": [entry["entry_version_id"]],
                }
            else:
                originals = [
                    row
                    for row in packet["record_catalog"]["evidence"]
                    if row.get("signal_type") != "human_goal_declaration.event.content"
                ]
                if not originals:
                    # A declared outcome is intent, not an observation that the
                    # outcome happened. The ordinary initial view may contain
                    # only this record; use its issued Search allowance.
                    assert packet["remaining_search_rounds"] > 0
                    return {
                        "calls": [
                            {
                                "tool": "search_memory",
                                "questions": [
                                    "Atlas scope confirmation",
                                ],
                            }
                        ]
                    }
                source = _latest(originals, lambda row: row["content"])
                segment = {
                    "text": source["content"],
                    "factual": True,
                    "basis": [source["handle"]],
                }
        return {
            "calls": [
                {
                    "tool": "answer",
                    "segments": [segment],
                    "message_interpretation": _interpretation(
                        message if message in (UPDATE, CORRECTION) else None
                    ),
                    "coverage_statement": "Attributed report; launch remains unverified.",
                }
            ]
        }

    async def choose_next(self, sdk, view, recommendation):
        return recommendation

    async def source(self, command, environment, packet):
        async with client(command, environment) as sdk:
            owner = next(
                row["handle"]
                for row in packet["object_catalog"]
                if row["canonical_name"] == "Atlas"
            )
            trigger = next(
                row
                for row in packet["evidence"]
                if row["handle"] in packet["trigger_evidence_handles"]
            )
            assert trigger["author_object_handle"]
            state = next((row for row in packet["objects"] if row["object"] == owner), {})
            previous = next(iter(state.get("current_beliefs", [])), None)
            belief = {
                "decision": "current",
                "current_answer": "The authenticated reporter says: " + trigger["content"],
                "admission_path": "direct_durable",
                "consequence": "Preserves the scope report without changing Goal intent.",
                "basis_evidence_handles": [trigger["handle"]],
                "contextual_objects": [],
            }
            if previous is None:
                belief["stable_question"] = "Who must confirm launch scope?"
            else:
                belief.update(belief=previous["belief"], inherit_prior_support=False)
            proposal = {
                "identity_batch": None,
                "response": {
                    "kind": "finalize",
                    "objects": [{"object": owner, "beliefs": [belief], "remove": []}],
                    "open_investigations": [],
                    "investigation_decisions": [],
                },
            }
            tools = {tool.name for tool in (await sdk.list_tools()).tools}
            assert "stage_state_changes" in tools and "submit_core_goal_participation" not in tools
            response = await sdk.call_tool("stage_state_changes", {"submission": proposal})
            staged = (await assess_fixture_support(sdk, response)).structured_content
            self.phases.append({"kind": "source", "result": staged})
            assert staged.get("settled"), staged
            return {"result": {"done": True}}

    async def goals(self, command, environment):
        async with client(command, environment) as sdk:
            view, known, intent_sources = VisibleView(), {}, set()
            first = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            packet = await collect_context(sdk, first, view)
            for stage in ("gap", "next"):
                assert bool(view.context.get("goal_next_context")) == (stage == "next")
                if stage == "gap":
                    result = await sdk.call_tool(
                        "search_goal_reasoning",
                        {
                            "questions": ["Atlas scope confirmation"],
                        },
                    )
                    packet = await collect_context(sdk, result.structured_content, view)
                for old, current in packet.get("evidence_reference_aliases", {}).items():
                    if old in known:
                        known[current] = known[old]
                    if old in intent_sources:
                        intent_sources.add(current)
                intent_sources.update(
                    handle
                    for handle, row in view.catalog.get("evidence", {}).items()
                    if row.get("signal_type") == "human_goal_declaration.event.content"
                )
                for card in packet.get("original_sources", []):
                    handle, token = card["handle"], card["continuation"]
                    text = known.get(handle, "")
                    while token is not None:
                        page = (
                            await sdk.call_tool(
                                "read_goal_source",
                                {
                                    "source": handle,
                                    "continuation": token,
                                },
                            )
                        ).structured_content
                        assert page.get("status") != "rejected", page
                        text += page["content"]
                        token = page["continuation"]
                    assert text, card
                    known[handle] = text
                originals = [
                    {"handle": h, "content": text}
                    for h, text in known.items()
                    if h not in intent_sources
                ]
                assert originals, "A Goal declaration alone cannot establish an observed outcome"
                source = _latest(originals, lambda row: row["content"])
                basis, text = source["handle"], source["content"]
                satisfied = UPDATE in text and CORRECTION not in text
                position = (
                    "The operator reports scope confirmation; launch remains unrecorded."
                    if satisfied
                    else "Scope confirmation was withdrawn; Mara must confirm revised scope."
                    if CORRECTION in text
                    else "Scope confirmation is pending; launch remains unrecorded."
                )
                call = {
                    "tool": "answer",
                    "segments": [
                        {
                            "text": text,
                            "factual": True,
                            "basis": [basis],
                        }
                    ],
                    "coverage_statement": "Reported scope; launch is not established.",
                }
                if stage == "gap":
                    interventions = []
                    if not satisfied:
                        mara = next(
                            row["handle"]
                            for row in view.context["eligible_intervention_people"]
                            if row["name"] == "Mara"
                        )
                        interventions = [
                            {
                                "person": mara,
                                "kind": "confirm",
                                "reason": "The source requires Mara's scope confirmation.",
                                "action": "Confirm the Atlas launch scope with the team.",
                                "intended_effect": "Establish the scope for the launch decision.",
                                "priority": "next",
                                "priority_reason": "Scope remains unresolved.",
                                "basis_evidence": [basis],
                            }
                        ]
                    call["goal_gap"] = {
                        "brief": {
                            "title": "Launch Atlas",
                            "position": position,
                            "basis_evidence": [basis],
                        },
                        "conditions": [
                            {
                                "label": "Confirm launch scope",
                                "summary": position,
                                "status": "satisfied" if satisfied else "unknown",
                                "basis_evidence": [basis],
                                "interventions": interventions,
                            }
                        ],
                        "supporting_inquiries": [],
                        "next_review_at": None,
                        "review_reason": None,
                        "review_basis_evidence": [],
                    }
                else:
                    owner = next(
                        row["handle"]
                        for row in view.catalog["objects"].values()
                        if row["canonical_name"] == "Rook"
                    )
                    call["goal_next"] = {
                        "status": "ready",
                        "recommendation": {
                            "type": "question",
                            "purpose": "factual",
                            "question": "Is Atlas launch readiness established?"
                            if satisfied
                            else "What scope must Mara confirm for Atlas?",
                            "rationale": "Scope confirmation is reported; launch remains unknown."
                            if satisfied
                            else "The reported scope confirmation remains unresolved.",
                            "materiality": "Scope confirmation changes the launch decision.",
                            "resolution_need": "Original scope and launch-readiness confirmation.",
                            "focus_objects": [owner],
                            "basis_evidence": [basis],
                            "reuse_investigation_id": None,
                            "novelty_reason": "No equivalent inquiry.",
                            "decision_request": None,
                        },
                    }
                    call["goal_next"]["recommendation"] = await self.choose_next(
                        sdk,
                        view,
                        call["goal_next"]["recommendation"],
                    )
                result = (
                    await sdk.call_tool(
                        "submit_goal_reasoning",
                        {
                            "result": authored_answer({"calls": [call]}, view.schema),
                        },
                    )
                ).structured_content
                self.phases.append(
                    {
                        "kind": stage,
                        "condition": "satisfied" if satisfied else "unknown",
                        "result": result,
                    }
                )
                assert result["status"] == ("pending" if stage == "gap" else "completed"), result
                if stage == "gap":
                    packet = await collect_context(sdk, result, view)
            return {}


def environment(
    connect,
    tenant,
    now,
    *,
    ledger=None,
    saved=None,
    disabled=False,
    runtime_settings=None,
):
    """Production composition; all authors receive only actual transport packets."""
    viewer = principal(tenant, "private")
    model, identity = WireAuthor(ledger, disabled=disabled), WireAuthor(ledger, disabled=disabled)
    actor_box = {}

    def grant(p, owner):
        if p != viewer:
            return None
        return GoalDeclarationGrant(actor_object_id=actor_box["actor"].object_id)

    runtime = compose_runtime(
        connect,
        model,
        clock=FrozenClock(now),
        identity_model=NoModel(),
        belief_reconciliation_model=identity,
        scientific_learning_model=model,
        semantic_config=CONFIG,
        runtime_settings=runtime_settings,
        goal_gap_config=gap_config().model_copy(update={"bootstrap_max_characters": 16_000}),
        goal_gap_authorizer=lambda p, g: p == viewer,
        goal_gap_reader_authorizer=lambda p, g: p == viewer,
        goal_graph_reader_authorizer=lambda p, g: p == viewer,
        goal_gap_worker_authorizer=lambda p: p == viewer,
        goal_next_authorizer=lambda p, g: p == viewer,
        goal_declaration_authorizer=grant,
        goal_clarification_authorizer=grant,
    )
    if saved is None:
        owner = register_object(
            runtime.objects, tenant, "Rook", "loop-owner", kind=ObjectKind.ORGANIZATION
        )
        project = register_object(runtime.objects, tenant, "Atlas", "loop-project")
        actor = register_object(
            runtime.objects, tenant, "Mara", "loop-actor", kind=ObjectKind.PERSON
        )
        actor_box["actor"] = actor
        source = commit_evidence(
            runtime.evidence,
            tenant,
            source="launch-scope-record",
            item="initial",
            content="Rook: Atlas scope confirmation is pending. "
            "Mara must confirm scope; no launch recorded.",
            attributes=(("native_signal_type", "rook_fixture.slack.content"),),
        )
        bind_objects(runtime.objects, source, (owner, project, actor), viewer)
        goal = runtime.goal_declarations.create(
            viewer,
            CreateGoalRequest(
                command_id="loop-declare-goal",
                owner_object_id=owner.object_id,
                desired_state=(
                    "Atlas launch scope is confirmed and launch readiness is established."
                ),
                grounded_object_ids=(project.object_id, actor.object_id),
            ),
        ).goal
        saved = {
            "owner_id": str(owner.object_id),
            "actor_id": str(actor.object_id),
            "goal_id": goal.goal_id,
            "source_id": str(source.evidence_id),
        }
    else:
        owner = runtime.objects.get(tenant, ObjectId(saved["owner_id"]), viewer)
        actor = runtime.objects.get(tenant, ObjectId(saved["actor_id"]), viewer)
        actor_box["actor"] = actor
        goal = runtime.goal_gaps.get(viewer, saved["goal_id"]).goal
    policy = GoalHostPolicy(
        principal=viewer,
        company_name="Rook · controlled CLI proof",
        actor_object_id=actor.object_id,
        declaration_owner_object_ids=frozenset({owner.object_id}),
        clarification_owner_object_ids=frozenset({owner.object_id}),
        refresh_owner_object_ids=frozenset({owner.object_id}),
        next_owner_object_ids=frozenset({owner.object_id}),
        product_goal_owner_object_ids=frozenset({owner.object_id}),
    )

    def browser(origin, direct=False):
        return ProductGoalBrowserHttpApp(
            runtime,
            bearer_secret=SecretStr(SECRET),
            policy=policy,
            origin=origin,
            secure_cookie=False,
            direct_local_access=direct,
        )

    recovery = []

    def maintenance(fault=None):
        class DeliveryRunner(ProofRunner):
            def run(self, *args, **kwargs):
                receipt = {"boundary": "post_commit_response_delivery", "fault_reached": False}
                recovery.append(receipt)
                try:
                    outcome = super().run(*args, **kwargs)
                    receipt["native_outcome"] = outcome.model_dump(mode="json")
                    if fault is not None:
                        # The atomic runner's after_batch_receipt hook precedes
                        # its transaction commit and deliberately rolls it back.
                        # Lose delivery only AFTER the actual native run commits.
                        durable = runtime.assimilation_batches.get_batch(
                            tenant, outcome.batch.batch_id
                        )
                        assert durable is not None and durable.status == "complete"
                        published = runtime.evidence.outbox_batch_published(
                            tenant, tuple(member.event_id for member in durable.members)
                        )
                        assert outcome.acknowledged and published
                        receipt.update(durable_complete=True, routes_published=published)
                        calls = (model.calls, identity.calls)
                        disabled_before = (model.disabled, identity.disabled)
                        model.disabled = identity.disabled = True
                        try:
                            replay = ProofRunner(runtime, identity, CONFIG).run(*args, **kwargs)
                        finally:
                            model.disabled, identity.disabled = disabled_before
                        assert replay.acknowledged and replay.replayed
                        assert replay.batch == durable and (model.calls, identity.calls) == calls
                        receipt["fresh_runner_replay"] = replay.model_dump(mode="json")
                        receipt["provider_contacts_during_replay"] = 0
                        receipt["fault_reached"] = True
                        fault("after_batch_receipt")
                        raise AssertionError("Controlled post-commit delivery fault did not raise")
                    return outcome
                except Exception:
                    # Maintenance intentionally returns only the exception type;
                    # retain the first failure so an earlier defect cannot hide
                    # behind the journey's deliberate lost-response assertion.
                    receipt["failure"] = traceback.format_exc()
                    raise

        runner = DeliveryRunner(runtime, identity, CONFIG)
        return GoalFeedbackMaintenance(
            runtime,
            runner,
            owner_object_ids=frozenset({owner.object_id}),
            authorizer=lambda p, g: p == viewer,
        )

    return SimpleNamespace(
        runtime=runtime,
        model=model,
        identity=identity,
        viewer=viewer,
        goal=goal,
        saved=saved,
        browser=browser,
        maintenance=maintenance,
        recovery=recovery,
        protected=lambda: protected(connect),
    )
