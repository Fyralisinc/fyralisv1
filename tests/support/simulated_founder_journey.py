"""Finite native founder qualification. Only source content and offline authors are simulated."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.app.gmail_access import GmailMessageAccessService
from fyralis.app.goal_declarations import CreateGoalRequest
from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance
from fyralis.app.runtime_settings import (
    AssimilationSettings,
    AutomationSettings,
    RuntimeSettings,
    RuntimeSettingsService,
)
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.connectors import GmailInstallationConfigV1, GmailMessageDocumentV1
from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from fyralis.providers.codex_transport import CodexCliConfig, _run_process
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    SemanticExecutionConfig,
)
from scripts.company_release import source_digest
from scripts.serve_company_preview import AskCalls, NoModel, compose_company_profile
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_unified_ask import ask, request
from tests.retrieval.conftest import register_object
from tests.support import pilot_cli_journey as wire
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client
from tests.support.simulated_founder_sources import CORPUS, FOUNDER, NOW, TENANT, digest, ingest
from tests.system.test_connected_company_flow import LEARNED_QUESTION, RESOLUTION, ConnectedAuthor

ROOT = Path(__file__).resolve().parents[2]
PROFILE = {
    "model": "gpt-6-sol",
    "reasoning_effort": "medium",
    "timeout_seconds": 240.0,
    "learning_goal_timeout_seconds": 300.0,
    "calls": 24,
    "input_bytes": 20_000_000,
    "input_tokens": 2_000_000,
}
SECRET = "synthetic-mara-founder-qualification-01234567890123456789"
PEER_SECRET = "synthetic-taylor-founder-qualification-0123456789012345"
ORIGIN = "http://127.0.0.1:5284"
ASK = "What is blocking Atlas, what needs me, and what should I do next?"
PRIVATE_ASK = (
    "What exactly did the customer privately require for the Atlas pilot? Cite the original email."
)
REQUIRED_CHECKS = (
    "native_intake",
    "exact_batches",
    "learning_goals_ask_correction",
    "private_scope",
    "withdrawal_restoration",
    "cold_recovery",
    "unchanged_payloads",
    "work_disabled",
    "backup_restore",
    "fresh_checkpoint",
    "native_yield_recovery",
    "historical_inquiry_progress",
)


def fingerprint():
    inputs = {
        p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
        for p in (
            "tests/support/simulated_founder_journey.py",
            "tests/support/simulated_founder_sources.py",
            "tests/system/test_simulated_founder_sources.py",
            "tests/system/test_simulated_founder_journey.py",
            "scripts/run_simulated_founder_journey.py",
            "scripts/finish_simulated_founder_journey.py",
            "tests/system/test_connected_company_flow.py",
            "tests/support/simulated_founder_cold.py",
            "tests/app/test_learning_normal_terminal.py",
            "tests/semantic_loop/test_learning_provider_inquiry_batches.py",
            "tests/semantic_loop/test_learning_authorization_batching.py",
            "tests/semantic_loop/test_investigations.py",
            "tests/support/app_background_learning.py",
            "tests/support/learning_authored_replay.py",
            "tests/support/semantic_loop_scientific_learning.py",
            "tests/support/pilot_cli_journey.py",
            "tests/support/native_mcp.py",
            "tests/support/app_jira_trial_import_postgres.py",
            "tests/support/app_source_trial_postgres.py",
            "tests/support/ingestion_trial_observation.py",
            "tests/ingestion/test_trial_adapter.py",
            "tests/product/test_unified_ask.py",
            "tests/product/test_browser_product_e2e.py",
            "tests/support/goal_ask_correction_loop.py",
            "tests/ingestion/fixtures/jira/trial_observation_v2/jira_issue.json",
        )
    }
    return {
        "runtime": source_digest(ROOT),
        "harness": inputs,
        "corpus": digest(CORPUS),
        "profile": PROFILE,
    }


class PassingPreflight:
    def __init__(self, path: Path):
        self.path = path

    def check(self):
        value = json.loads(self.path.read_text())
        if value.get("passed") is not True or value.get("lane") != "provider_free":
            raise RuntimeError("A passing provider-free founder preflight is required")
        if value.get("fingerprint") != fingerprint():
            raise RuntimeError(
                "Founder preflight is stale or belongs to another source/profile/corpus"
            )
        if any(value.get("checks", {}).get(key) is not True for key in REQUIRED_CHECKS):
            raise RuntimeError("Founder preflight is incomplete")
        return value

    def invoke(self, *args, **kwargs):
        self.check()  # This check is inside the actual physical dispatch boundary.
        return _run_process(*args, **kwargs)


class CheckedCalls(AskCalls):
    """Use the existing ledger; refuse stale proof before reserving a physical call."""

    def __init__(self, *args, gate=None, **kwargs):
        self.gate = gate
        super().__init__(*args, **kwargs)

    def invoke(self, *args, **kwargs):
        if self.gate is not None:
            self.gate.check()
        return super().invoke(*args, **kwargs)

    def stage_preflight(self, stage):
        if self.gate is not None:
            self.gate.check()
        return super().stage_preflight(stage)


class ControlledAuthor(ConnectedAuthor):
    async def source(self, command, environment, packet):
        async with client(command, environment) as sdk:
            owner = next(
                r["handle"] for r in packet["object_catalog"] if r["canonical_name"] == "Atlas"
            )
            trigger = [
                r for r in packet["evidence"] if r["handle"] in packet["trigger_evidence_handles"]
            ]
            old = next((r for r in packet["objects"] if r["object"] == owner), {})
            previous = next(
                (
                    b
                    for b in old.get("current_beliefs", [])
                    if b.get("stable_question") == "Who must confirm launch scope?"
                ),
                None,
            )
            beliefs = []
            primary = next(
                (
                    r
                    for r in trigger
                    if "Atlas launch scope is pending. Mara must confirm" in r["content"]
                ),
                trigger[0],
            )
            rest = [r for r in trigger if r is not primary]
            groups = [[primary], *[rest[i : i + 2] for i in range(0, len(rest), 2)]]
            for index, group in enumerate(groups):
                belief = {
                    "decision": "current",
                    "current_answer": "\n".join(r["content"] for r in group),
                    "admission_path": "direct_durable",
                    "consequence": "Keep this attributed record available for launch reasoning.",
                    "basis_evidence_handles": [r["handle"] for r in group],
                    "contextual_objects": [],
                }
                scope_row = index == 0 and (
                    "Atlas launch scope is pending. Mara must confirm" in group[0]["content"]
                    or wire.UPDATE in group[0]["content"]
                    or wire.CORRECTION in group[0]["content"]
                )
                if scope_row and previous is not None:
                    belief.update(belief=previous["belief"], inherit_prior_support=False)
                else:
                    belief["stable_question"] = (
                        "Who must confirm launch scope?"
                        if scope_row
                        else "What do Atlas launch records "
                        + hashlib.sha256(belief["current_answer"].encode()).hexdigest()[:8]
                        + " establish?"
                    )
                beliefs.append(belief)
            response = await sdk.call_tool(
                "stage_state_changes",
                {
                    "submission": {
                        "identity_batch": None,
                        "response": {
                            "kind": "finalize",
                            "objects": [{"object": owner, "beliefs": beliefs, "remove": []}],
                            "open_investigations": [],
                            "investigation_decisions": [],
                        },
                    }
                },
            )
            staged = (await assess_fixture_support(sdk, response)).structured_content
            assert staged.get("settled"), staged
            self.phases.append({"kind": "source", "trigger_count": len(trigger), "result": staged})
            return {"result": {"done": True}}

    @staticmethod
    def product(packet):
        # Every evidence/schema reference is issued by the real runtime.
        result = wire.WireAuthor.product(packet)
        if packet["CURRENT_USER_MESSAGE"] == PRIVATE_ASK:
            rows = packet["record_catalog"]["evidence"]
            mail = next(
                (r for r in rows if "Private customer update for Mara" in r.get("content", "")),
                None,
            )
            if mail is None:
                return {
                    "calls": [
                        {
                            "tool": "search_memory",
                            "questions": ["Atlas private customer pilot requirements"],
                        }
                    ]
                }
            result["calls"][0]["segments"] = [
                {"text": mail["content"], "factual": True, "basis": [mail["handle"]]}
            ]
        return result


def principal(peer=False):
    return PrincipalContext(
        tenant_id=TENANT,
        principal_id="principal:taylor@rook.invalid" if peer else FOUNDER,
        policy_version=1,
    )


def settings(directory):
    return RuntimeSettingsService(
        directory / "settings.json",
        TENANT,
        lambda _: True,
        defaults=RuntimeSettings(
            assimilation=AssimilationSettings(batch_size=20),
            automation=AutomationSettings(enabled=True, run_work=False, learning_every_batches=1),
        ),
    )


def environment(connect, directory, source, model, *, saved=None):
    viewer = principal()
    owner = source["roster"]["Rook"]
    actor = source["roster"]["Mara"]
    project = source["roster"]["Atlas"]
    policy = GoalHostPolicy(
        principal=viewer,
        company_name="Rook · fictional founder qualification",
        actor_object_id=actor,
        declaration_owner_object_ids=frozenset({owner}),
        clarification_owner_object_ids=frozenset({owner}),
        refresh_owner_object_ids=frozenset({owner}),
        next_owner_object_ids=frozenset({owner}),
        product_goal_owner_object_ids=frozenset({owner}),
    )
    config = SemanticExecutionConfig(
        provider_id="codex-cli",
        model_version="gpt-6-sol:medium",
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    )
    active = settings(directory)
    goal_config = SemanticExecutionConfig(
        provider_id=config.provider_id, model_version=config.model_version
    )
    runtime = compose_company_profile(
        connect,
        model,
        policy,
        semantic_config=config,
        goal_gap_config=goal_config,
        scientific_learning_model=model,
        identity_model=model,
        runtime_settings=active,
        learning_semantic_config=goal_config,
    )
    if saved is None:
        peer_actor = register_object(
            runtime.objects, TENANT, "Taylor", "simulated-peer", kind=ObjectKind.PERSON
        )
        goal = runtime.goal_declarations.create(
            viewer,
            CreateGoalRequest(
                command_id="simulated-founder-goal",
                owner_object_id=owner,
                desired_state=(
                    "Atlas launch scope is confirmed and launch readiness is established."
                ),
                grounded_object_ids=(project, actor),
            ),
        ).goal
        saved = {
            "owner_id": owner,
            "actor_id": actor,
            "project_id": project,
            "goal_id": goal.goal_id,
            "peer_actor_id": str(peer_actor.object_id),
        }
    else:
        goal = runtime.goal_gaps.get(viewer, saved["goal_id"]).goal
    runner = SharedIdentityBatchRunner(runtime, model, runtime.config)
    maintenance = GoalFeedbackMaintenance(
        runtime,
        runner,
        owner_object_ids=frozenset({owner}),
        authorizer=lambda p, g: p == viewer and str(g.owner_object_id) == owner,
    )

    def host():
        apps = []
        for peer, secret in [(False, SECRET), (True, PEER_SECRET)]:
            profile = (
                policy
                if not peer
                else policy.model_copy(
                    update={
                        "principal": principal(True),
                        "actor_object_id": saved["peer_actor_id"],
                        "declaration_owner_object_ids": frozenset(),
                        "clarification_owner_object_ids": frozenset(),
                        "refresh_owner_object_ids": frozenset(),
                        "next_owner_object_ids": frozenset(),
                    }
                )
            )
            selected = (
                runtime
                if not peer
                else compose_company_profile(
                    connect, model, profile, semantic_config=config, goal_gap_config=goal_config
                )
            )
            apps.append(
                (
                    SecretStr(secret),
                    ProductGoalBrowserHttpApp(
                        selected,
                        bearer_secret=SecretStr(secret),
                        policy=profile,
                        origin=ORIGIN,
                        secure_cookie=False,
                        require_session_context=True,
                        release_id="simulated-founder-live-v1",
                        operation_availability={"ask": not isinstance(model, NoModel)},
                    ),
                )
            )
        return ProductOperatorRouter(tuple(apps))

    return SimpleNamespace(
        runtime=runtime,
        viewer=viewer,
        goal=goal,
        policy=policy,
        saved=saved,
        model=model,
        runner=runner,
        maintenance=maintenance,
        host=host,
        settings=active,
    )


def login(app, peer=False):
    status, headers, raw = invoke(
        app,
        method="POST",
        path="/session",
        headers=(
            (b"origin", ORIGIN.encode()),
            (b"authorization", ("Bearer " + (PEER_SECRET if peer else SECRET)).encode()),
        ),
    )
    assert status == 201, raw
    view = json.loads(raw)
    return (
        (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", view["csrf_token"].encode()),
        (b"x-fyralis-session-context", view["session_context"].encode()),
        (b"content-type", b"application/json"),
    )


def event(directory, kind, value):
    with (directory / "events.jsonl").open("a") as f:
        f.write(json.dumps({"kind": kind, "value": value}, default=str) + "\n")
    print(
        json.dumps(
            {
                "stage": kind,
                "status": value.get("status") if isinstance(value, dict) else "recorded",
            }
        ),
        flush=True,
    )


def conversation_context(question, answer):
    """Use the actual app's prose-only, bounded conversation producer, not rendered citations."""
    script = """
const fs=require('fs'),vm=require('vm'),path=require('path');
const root=process.argv[1],ts=require(path.join(root,'plugins/web/client/node_modules/typescript'));
const source=fs.readFileSync(path.join(root,'plugins/web/client/src/app/answerContext.ts'),'utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS}});
const scope={exports:{}};vm.runInNewContext(compiled.outputText,scope);
const turns=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(scope.exports.conversationContext(turns)));
"""
    result = subprocess.run(
        ["node", "-e", script, str(ROOT)],
        input=json.dumps([{"question": question, "answer": answer}]),
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    value = json.loads(result.stdout)
    assert len(value) <= 2200 and question in value
    return value


def authorize_checkpoint(env, app, headers, checkpoint):
    """A saved file is only a pointer: native readers must authorize the original publication."""
    learned = checkpoint["learning"]
    reference = env.runtime.scientific_learning_loop.completed_input(
        ScientificLearningFrontierRequest(
            tenant_id=TENANT,
            principal=env.viewer,
            learning_run_id=learned["learning_run_id"],
            learning_scope=learned["learning_scope"],
            observed_through_sequence=learned["observed_through_sequence"],
        ),
        ScientificLearningSeedRequest(
            tenant_id=TENANT,
            principal=env.viewer,
            learning_scope=learned["learning_scope"],
            snapshot=RetrievalSnapshot.model_validate_json(json.dumps(learned["snapshot"])),
            fallback_owner_object_id=learned["fallback_owner_object_id"],
            observed_through_sequence=learned["observed_through_sequence"],
        ),
    )
    env.runtime.scientific_learning_loop.authorize_completed_input(env.viewer, reference)
    code, saved = asyncio.run(
        request(app, headers, "/ask/" + checkpoint["first"]["conversation_id"])
    )
    assert code == 200 and saved["segments"] == checkpoint["first"]["segments"], (code, saved)
    current = env.runtime.goal_gaps.get(env.viewer, env.goal.goal_id)
    assert current.current_gap is not None
    return saved


async def exercise(env, app, headers, directory, checkpoint=None):
    runtime = env.runtime
    founder = env.viewer
    goal = env.goal
    answers = []

    async def question(key, text, history=""):
        result = await ask(
            app,
            headers,
            {
                "request_id": key,
                "question": text,
                "message_text": text,
                "message_context": history or None,
                "goal_id": goal.goal_id,
                "goal_version_id": goal.version_id,
            },
        )
        assert result["segments"], result
        answers.append(result)
        event(directory, "ask", result)
        return result

    async def refresh(key):
        code, value = await request(
            app,
            headers,
            "/goals/" + goal.goal_id + "/brief/refresh",
            "POST",
            {"command_id": key, "expected_goal_version_id": goal.version_id},
        )
        assert code == 200 and value["refresh"]["status"] == "completed", value
        event(directory, "goal_refresh", value)
        for path in [
            "/company/home",
            "/company/personal-goals",
            "/goals/" + goal.goal_id + "/focus",
        ]:
            code, value = await request(app, headers, path)
            assert code == 200, (path, code, value)
            event(directory, "view", {"path": path, "data": value})

    def learn():
        for cycle in range(4):
            if cycle == 0 and checkpoint is not None and checkpoint.get("failed_job"):
                inspection = runtime.learning_worker.inspect_job(founder, checkpoint["failed_job"])
                assert inspection["resumable"] and inspection["status"] == "failed", inspection
                result = runtime.learning_worker.resume_failed(
                    founder, checkpoint["failed_job"], max_passes=4
                )
            else:
                result = runtime.learning_worker.run_once(
                    founder,
                    max_passes=4,
                    hold_on_failure=True,
                    fallback_owner_object_id=goal.owner_object_id,
                )
            event(directory, "learning", result)
            if result["status"] == "completed":
                return result
            if result["status"] != "budget_paused" or result.get("checkpoint_reason") not in {
                "question_yield",
                "time_budget",
            }:
                break
            inspection = runtime.learning_worker.inspect_job(founder, result["job_id"])
            assert inspection["resumable"], inspection
        assert result["status"] == "completed", result
        return result

    if checkpoint is not None and checkpoint.get("pending_learning"):
        for answer in checkpoint["answers"]:
            code, value = await request(app, headers, "/ask/" + answer["conversation_id"])
            assert code == 200 and value["segments"] == answer["segments"], (code, value)
        answers.extend(checkpoint["answers"])
        first, follow, private = (
            checkpoint["initial"],
            checkpoint["followup"],
            checkpoint["private"],
        )
        learn()
        await refresh("report-refresh-2")

    else:
        if checkpoint is None:
            learned = learn()
            await refresh("initial-refresh")
            first = await question("initial-question", ASK)
            checkpoint = {"learning": learned, "first": first, "saved": env.saved}
            (directory / "checkpoint.json").write_text(json.dumps(checkpoint, indent=2) + "\n")
        else:
            first = await asyncio.to_thread(authorize_checkpoint, env, app, headers, checkpoint)
            answers.append(first)
        # Exercise recovery through a fresh application composition before the follow-up.
        cold_env = environment(
            env.runtime.connect,
            directory,
            json.loads((directory / "sources/source-receipt.json").read_text()),
            env.model,
            saved=env.saved,
        )
        cold_app = cold_env.host()
        cold_headers = await asyncio.to_thread(login, cold_app)
        first = await asyncio.to_thread(
            authorize_checkpoint, cold_env, cold_app, cold_headers, checkpoint
        )
        assert any(s.get("citations") for s in first["segments"]), first
        history = conversation_context(ASK, first)
        follow = await question("followup-question", "Why is that the next useful step?", history)
        private = await question("private-question", PRIVATE_ASK)
        citations = {
            str(c["evidence_id"]) for s in private["segments"] for c in s.get("citations", [])
        }
        source = json.loads((directory / "sources/source-receipt.json").read_text())
        assert citations & set(source["mail_evidence_ids"]), private
        for ordinal, text in enumerate([wire.UPDATE, wire.CORRECTION], 1):
            reported = await question("report-" + str(ordinal), text)
            assert reported["message_receipt"]["report"]["status"] == "saved_for_processing", (
                reported
            )
            outcome = env.maintenance.run_once(founder, goal_ids=(goal.goal_id,), limit=8)
            event(directory, "feedback", outcome.model_dump(mode="json"))
            assert outcome.status == "completed", outcome
            learn()
            await refresh("report-refresh-" + str(ordinal))
    final = await question("final-question", ASK)
    # Every answered source remains reachable through the native HTTP reader.
    for answer in answers:
        for source_id in {
            c["evidence_id"] for s in answer["segments"] for c in s.get("citations", [])
        }:
            code, value = await request(app, headers, "/evidence/" + source_id)
            assert code == 200, value
    (directory / "answers.json").write_text(json.dumps(answers, indent=2) + "\n")
    return {
        "initial": first,
        "followup": follow,
        "private": private,
        "final": final,
        "answers": answers,
    }


def access_roundtrip(env, app, headers, peer, source, replies, directory, *, cycle=0):
    config = GmailInstallationConfigV1.model_validate_json(
        (directory / "sources/gmail-config.json").read_text()
    )
    adaptations = [
        GmailMessageDocumentV1.model_validate_json(p.read_text())
        for p in sorted((directory / "sources").glob("gmail-adapted-*.json"))
    ]
    access = GmailMessageAccessService(env.runtime.evidence)
    for enabled, minute in [(False, 1), (True, 2)]:
        for index, adapted in enumerate(adaptations):
            access.apply_current(
                adapted,
                config.model_copy(update={"enabled": enabled}),
                observed_at=NOW + timedelta(minutes=minute + 2 * cycle),
                command_id=f"access-{cycle}-{enabled}-{index}",
            )
        code, value = asyncio.run(
            request(app, headers, "/ask/" + replies["private"]["conversation_id"])
        )
        if enabled:
            assert code == 200 and value["segments"] == replies["private"]["segments"], value
        else:
            assert code == 422 and value == {"error": "answer_unavailable"}, (code, value)
        for mail in source["mail_evidence_ids"]:
            code, value = asyncio.run(request(app, headers, "/evidence/" + mail))
            assert code == 200 if enabled else code in {403, 404}, (code, value)
            code, value = asyncio.run(request(app, peer, "/evidence/" + mail))
            assert code in {403, 404}, (code, value)
    event(
        directory,
        "access",
        {"withdrawn": "hidden", "restored": "exact saved answer", "peer": "unavailable"},
    )


def cold_recovery(connect, directory, source, saved, replies):
    with connect() as connection:
        dsn = connection.info.dsn
    data = {"dsn": dsn, "source": source, "saved": saved, "answers": replies["answers"]}
    path = directory / "cold-input.json"
    path.write_text(json.dumps(data, indent=2) + "\n")
    completed = subprocess.run(
        [sys.executable, "-m", "tests.support.simulated_founder_cold", str(path)],
        text=True,
        capture_output=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    (directory / "cold-result.log").write_text(completed.stdout + completed.stderr)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert json.loads(completed.stdout)["provider_calls"] == 0


def run(connect, directory: Path, *, live=False, preflight: Path | None = None):
    directory.mkdir(parents=True, exist_ok=False)
    bound = fingerprint()
    if live:
        if preflight is None:
            raise ValueError("Live requires a matching passing native preflight")
        gate = PassingPreflight(preflight)
        gate.check()
    source = ingest(connect, directory / "sources")
    event(directory, "sources", source)
    holder = {}

    def scripted(*args, **kwargs):
        try:
            return holder["model"].transport(*args, **kwargs)
        except BaseException:
            import traceback

            traceback.print_exc()
            raise

    ledger = CheckedCalls(
        directory / "calls",
        gate=gate if live else None,
        calls=PROFILE["calls"],
        runner=gate.invoke if live else scripted,
        input_bytes=PROFILE["input_bytes"],
        input_tokens=PROFILE["input_tokens"],
    )
    try:
        config = CodexCliConfig(
            **{
                k: v
                for k, v in PROFILE.items()
                if k
                in {"model", "reasoning_effort", "timeout_seconds", "learning_goal_timeout_seconds"}
            }
        )
        if live:
            model = ProductAskCliProvider(
                config,
                runner=ledger.invoke,
                tool_runner=ledger.invoke,
                mcp_event_sink=ledger.event,
                mcp_tool_result_sink=ledger.event,
                stage_preflight=ledger.stage_preflight,
            )
        else:
            model = ControlledAuthor(ledger)
            holder["model"] = model
        env = environment(connect, directory, source, model)
        batches = []
        ids = [EvidenceId(value) for value in source["evidence_ids"]]
        for offset in range(0, len(ids), 20):
            selected = tuple(ids[offset : offset + 20])
            routes = tuple(source["route_event_ids"][offset : offset + 20])
            outcome = env.runner.run(env.viewer, selected, route_event_ids=routes)
            assert outcome.acknowledged and len(outcome.batch.members) == len(selected), outcome
            batches.append(outcome.model_dump(mode="json"))
            event(directory, "assimilation", batches[-1])
            replay = env.runner.run(env.viewer, selected, route_event_ids=routes)
            assert replay.replayed
        app = env.host()
        headers = login(app)
        peer = login(app, True)
        for mail in source["mail_evidence_ids"]:
            code, value = asyncio.run(request(app, headers, "/evidence/" + mail))
            assert code == 200, (code, value)
            code, value = asyncio.run(request(app, peer, "/evidence/" + mail))
            assert code in {403, 404}, (code, value)
        replies = asyncio.run(exercise(env, app, headers, directory))
        before = ledger.budget.snapshot()["physical_calls"]
        for answer in replies["answers"]:
            code, saved = asyncio.run(request(app, headers, "/ask/" + answer["conversation_id"]))
            assert code == 200 and saved["segments"] == answer["segments"]
        access_roundtrip(env, app, headers, peer, source, replies, directory)
        access_roundtrip(env, app, headers, peer, source, replies, directory, cycle=1)
        cold_recovery(connect, directory, source, env.saved, replies)
        assert ledger.budget.snapshot()["physical_calls"] == before
        assert fingerprint() == bound, (
            "Source/profile changed during qualification; proof is not reusable"
        )
        for identity, original in source["payload_digests"].items():
            assert (
                env.runtime.evidence.get(
                    TENANT, EvidenceId(identity), env.viewer
                ).stable_payload_digest
                == original
            )
        receipt = {
            "passed": True,
            "lane": "live" if live else "provider_free",
            "fingerprint": bound,
            "checks": {key: True for key in REQUIRED_CHECKS if key != "backup_restore"},
            "source_counts": source["source_counts"],
            "batches": [len(r["batch"]["members"]) for r in batches],
            "usage": ledger.budget.snapshot(),
            "real_provider_contacts": ledger.budget.snapshot()["physical_calls"] if live else 0,
            "work_enabled": False,
            "saved": env.saved,
            "final_answer": replies["final"]["answer"],
            "model_semantics": "autonomous real LLM" if live else "authored native control",
        }
        receipt["checks"]["native_yield_recovery"] = False  # The CLI records its native-case gate.
        receipt["checks"]["historical_inquiry_progress"] = False
        (directory / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        return receipt
    finally:
        ledger.close()
