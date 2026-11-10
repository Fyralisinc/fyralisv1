"""Bounded synthetic qualification of the installed human-inquiry loop; opt-in live calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import traceback
import uuid
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import psycopg
from psycopg import sql
from pydantic import BaseModel, ConfigDict

from fyralis.app import compose_runtime
from fyralis.app.capability_inquiries import HumanAnswer
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate
from fyralis.app.human_inquiry_worker import HumanInquiryWorker
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.answering import QuestionRequest
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.objects import ObjectKind
from fyralis.providers.codex_transport import CodexCliConfig, _run_process
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import HumanInquiryNeed
from scripts.migrate import apply_migrations
from scripts.serve_company_preview import AskCalls
from tests.capabilities.test_human_inquiry_loop import HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, AnswerIntake, NoModel, observed
from tests.retrieval.conftest import register_object

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "docs/reports/artifacts/human-inquiry-live-20261109"
CASES = ARTIFACT / "cases.json"
NATIVE_PROOF = ROOT / "docs/reports/artifacts/learning-from-people-20261109/native-proof.json"
PROFILE = dict(
    model="gpt-6-sol",
    reasoning_effort="medium",
    timeout_seconds=240.0,
    learning_goal_timeout_seconds=240.0,
    calls=16,
    input_tokens=1_000_000,
    input_bytes=20_000_000,
    wall_seconds=1800,
)
SEMANTIC = CONFIG.model_copy(
    update={"provider_id": "codex-cli", "model_version": "gpt-6-sol:medium"}
)
NOW = datetime(2026, 11, 9, 12, tzinfo=UTC)


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str) + "\n")


def fingerprint():
    lineage = ARTIFACT / "live-01"
    parent = {
        str(p.relative_to(lineage)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [
            lineage / "receipt.json",
            lineage / "calls/events.jsonl",
            lineage / "calls/call-0001-request.json",
            lineage / "calls/call-0001-response.json",
        ]
        if p.exists()
    }
    return {
        "parent_receipts": parent,
        "runner": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cases": hashlib.sha256(CASES.read_bytes()).hexdigest(),
        "profile": PROFILE,
        "semantic_config": SEMANTIC.model_dump(mode="json"),
        "native_proof": hashlib.sha256(NATIVE_PROOF.read_bytes()).hexdigest(),
    }


class Gate:
    def __init__(self, proof):
        self.proof = proof
        self.native = HumanInquiryDispatchGate(NATIVE_PROOF, ROOT)

    def check(self):
        self.native()
        data = json.loads(self.proof.read_text())
        if data.get("passed") is not True or data.get("fingerprint") != fingerprint():
            raise PermissionError("Missing, failed, stale or foreign inquiry-runner preflight")
        if not all(
            data.get("checks", {}).get(k) is True
            for k in ("native_smoke", "sealed_inputs", "bounded_dispatch")
        ):
            raise PermissionError("Incomplete inquiry-runner preflight")


class Calls(AskCalls):
    def __init__(self, *args, gate, **kwargs):
        self.gate = gate
        self.deadline = time.monotonic() + PROFILE["wall_seconds"]
        self.phase = "initial"
        super().__init__(*args, **kwargs)

    def check(self):
        self.gate.check()
        if time.monotonic() >= self.deadline:
            raise PermissionError("Bounded inquiry qualification deadline reached")

    def stage_preflight(self, stage):
        self.check()
        return super().stage_preflight(stage)

    def invoke(self, command, prompt, workspace, timeout, environment=None, abort=None):
        self.check()  # Before reserving allowance or contacting provider.
        remaining = self.deadline - time.monotonic()
        self.save(
            "phase-" + str(self.budget.snapshot()["physical_calls"] + 1) + ".json",
            {"phase": self.phase, "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()},
        )

        def stop():
            if abort is not None:
                abort()
            if time.monotonic() >= self.deadline:
                raise TimeoutError("Bounded inquiry qualification deadline reached")

        return super().invoke(
            command, prompt, workspace, min(timeout, remaining), environment, stop
        )


class EmployeeAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    response_text: str
    answerable: bool
    limits: str


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    findings: str
    case_assessments: list[str]
    baseline_comparison: str
    remaining_limits: str


def structured(model, label, text, contract):
    raw = model._run_structured_stage(
        prompt=text, schema=contract.model_json_schema(), stage_slug=label, response_label=label
    )
    return contract.model_validate_json(raw).model_dump(mode="json")


class Database:
    def __init__(self, directory):
        self.directory = directory
        self.owned = []

    def create(self, label, template=None):
        name = "fyralis_human_live_" + uuid.uuid4().hex[:12]
        with psycopg.connect(dbname="postgres", autocommit=True) as c:
            statement = sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name))
            if template:
                statement += sql.SQL(" TEMPLATE {}").format(sql.Identifier(template))
            c.execute(statement)
            oid = c.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
        self.owned.append(
            {
                "database": name,
                "oid": oid,
                "label": label,
                "source": template or "fresh empty synthetic database",
            }
        )
        save(self.directory / "databases.json", self.owned)

        def connect():
            return psycopg.connect(dbname=name, application_name="fyralis-human-inquiry-live")

        if template is None:
            with connect() as c:
                apply_migrations(c)
        return name, connect

    def retire(self):
        receipts = []
        for item in reversed(self.owned):
            with psycopg.connect(
                dbname=item["database"], application_name="fyralis-human-proof-archive"
            ) as archive:
                snapshot = {}
                for table in (
                    "investigations",
                    "attempts",
                    "learning_batches",
                    "learning_seeds",
                    "object_local_state_entry_versions",
                    "human_requests",
                    "human_request_events",
                ):
                    snapshot[table] = [
                        row[0]
                        for row in archive.execute(
                            sql.SQL("SELECT to_jsonb(t) FROM semantic_runs.{} t").format(
                                sql.Identifier(table)
                            )
                        ).fetchall()
                    ]
                save(self.directory / (item["database"] + "-native-final.json"), snapshot)
            with psycopg.connect(dbname="postgres", autocommit=True) as c:
                row = c.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (item["database"],)
                ).fetchone()
                clients = c.execute(
                    "SELECT pid,application_name FROM pg_stat_activity WHERE datid=%s",
                    (item["oid"],),
                ).fetchall()
                for _ in range(40):
                    if not clients:
                        break
                    time.sleep(0.05)
                    clients = c.execute(
                        "SELECT pid,application_name FROM pg_stat_activity WHERE datid=%s",
                        (item["oid"],),
                    ).fetchall()
                if row != (item["oid"],) or clients:
                    receipts.append({**item, "retired": False, "clients": clients})
                    continue
                c.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(item["database"])))
                absent = (
                    c.execute(
                        "SELECT oid FROM pg_database WHERE datname=%s", (item["database"],)
                    ).fetchone()
                    is None
                )
                receipts.append({**item, "retired": absent, "clients_before_drop": clients})
        save(
            self.directory / "database-retirement.json",
            {"databases": receipts, "free_bytes": shutil.disk_usage(self.directory).free},
        )
        assert all(r["retired"] for r in receipts), receipts


def recorded_intake(directory):
    import asyncio
    from tests.support.native_mcp import client

    events = [
        json.loads(line) for line in (directory / "calls/events.jsonl").read_text().splitlines()
    ]
    operations = [
        e["item"]
        for e in events
        if e.get("event") == "native_mcp_tool_call" and e.get("physical_call_ordinal") == 1
    ]
    response = json.loads((directory / "calls/call-0001-response.json").read_text())["text"]

    def replay(command, prompt, workspace, timeout, environment=None, abort=None):
        async def drive():
            async with client(command, environment) as sdk:
                for operation in operations:
                    await sdk.call_tool(operation["tool"], operation["arguments"])

        asyncio.run(drive())
        Path(command[command.index("--output-last-message") + 1]).write_text(response)
        return subprocess.CompletedProcess(command, 0, "", "")

    return ProductAskCliProvider(
        CodexCliConfig(model=PROFILE["model"], reasoning_effort=PROFILE["reasoning_effort"]),
        runner=replay,
        tool_runner=replay,
    )


def seed_case(connect, case, model, *, live, prior=None):
    tenant = TenantId("human-inquiry:" + case["id"])
    origin = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("researcher"), policy_version=1
    )
    people = {}

    def grant(p, owner):
        obj = people.get(str(p.principal_id))
        return GoalDeclarationGrant(actor_object_id=obj.object_id) if obj else None

    def host():
        return compose_runtime(
            connect,
            model,
            identity_model=model if live else NoModel(),
            scientific_learning_model=model if live else learning,
            semantic_config=SEMANTIC,
            capability_inquiry_authorizer=grant,
            clock=FrozenClock(NOW),
        )

    learning = HumanLearning()
    app = host()
    company = register_object(
        app.objects, tenant, case["company"], "company", kind=ObjectKind.ORGANIZATION
    )
    for name in ("Maya", "Noor"):
        people[name] = register_object(app.objects, tenant, name, name, kind=ObjectKind.PERSON)
    # Exact source-backed roster is pre-existing onboarding context, not an inferred explanation.
    roster, _ = observed(
        app,
        origin,
        company,
        f"{case['company']}: Maya and Noor are named participants in the release workflow.",
        "onboarding-record",
        tuple(people.values()),
    )
    candidate = roster.candidate.model_copy(
        update={
            "source_item_key": "digital-record",
            "revision_key": "1",
            "revision_order": 1,
            "content": case["records"],
            "source_locator": "synthetic://" + case["id"] + "/record/1",
        }
    )
    raw = app.evidence.append_for_identity(candidate, "digital-record").evidence
    intake = (recorded_intake(prior) if prior else model) if live else AnswerIntake()
    if not live:
        intake.company_name = case["company"]
    runner = SharedIdentityBatchRunner(app, intake, SEMANTIC)
    result = runner.run(origin, (raw.evidence_id,))
    assert result.acknowledged and result.batch.status == "complete", result
    return app, origin, people, company, raw, runner, host, learning


def discover(app, origin, command):
    result = app.human_inquiries.discover(origin, command)
    questions = []
    for outcome in result.outcomes:
        if outcome.disposition != "investigation":
            continue
        try:
            app.human_inquiries.requests.metadata(origin.tenant_id, outcome.seed_id)
            questions.append(
                app.human_inquiries.get_question(origin, outcome.seed_id).model_dump(mode="json")
            )
        except (ValueError, PermissionError):
            continue
    return {"result": result.model_dump(mode="json"), "questions": questions}


def focused_discover(app, origin, company):
    with app.human_inquiries._connect() as c:
        anchors = c.execute(
            "SELECT entry_version_id FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s AND formation_mode='observed' ORDER BY entry_version_id",
            (str(origin.tenant_id),),
        ).fetchall()
    need = HumanInquiryNeed(
        requested_outcome="Understand the company work illustrated by this release record and choose a useful next evidence step.",
        materiality="Recorded work status and deployment timing need appropriate interpretation for coordination; an inquiry may discover useful context or conclude no question is worth asking.",
        focus_object_ids=(company.object_id,),
        source_entry_version_ids=tuple(r[0] for r in anchors)[:64],
    )
    result = app.human_inquiries.review(origin, need, "focused-source-discovery")
    questions = []
    if result.question_id:
        questions.append(
            app.human_inquiries.get_question(origin, result.question_id).model_dump(mode="json")
        )
    return {
        "result": result.model_dump(mode="json"),
        "questions": questions,
        "scope": "Focused source-anchored native review; no hidden fact, recipient or target conclusion provided",
    }


def current(app, origin, ids):
    return [
        i.model_dump(mode="json")
        for i in app.scientific_learning_loop._investigations.read_current(origin, tuple(ids))
    ]


def ask(app, principal, company, key):
    return app.answering.ask(
        QuestionRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            question_run_id=RunId(key),
            context_object_ids=(company.object_id,),
            question=f"What do the records establish about {company.canonical_name}'s release timing, what remains uncertain, and what would be useful to understand or change next?",
        )
    ).model_dump(mode="json")


def run_case(db, directory, case, model, calls, *, live, gate=None, baseline=False, prior=None):
    directory.mkdir(parents=True, exist_ok=False)
    name, connect = db.create(case["id"])
    if calls:
        calls.phase = case["id"] + ":digital-intake"
    app, origin, people, company, raw, runner, host, learning = seed_case(
        connect, case, model, live=live, prior=prior
    )
    initial_calls = 0 if calls is None else calls.budget.snapshot()["physical_calls"]
    receipt = {
        "case": case["id"],
        "records": case["records"],
        "raw_evidence_id": str(raw.evidence_id),
    }
    save(directory / "progress.json", receipt)
    colleague = origin.model_copy(update={"principal_id": PrincipalId("colleague")})
    if baseline:
        _, baseline_connect = db.create("matched-guide-ablation", template=name)
        with ExitStack() as stack:
            # Same installed contracts and model. This is a prompt ablation, not old runtime v74.
            stack.enter_context(
                patch("fyralis.semantic_loop.scientific_learning.HUMAN_INQUIRY_GUIDANCE", "")
            )
            stack.enter_context(patch("fyralis.providers.learning_wire.HUMAN_INQUIRY_GUIDANCE", ""))
            baseline_app = compose_runtime(
                baseline_connect,
                model,
                identity_model=model,
                scientific_learning_model=model,
                semantic_config=SEMANTIC,
                clock=FrozenClock(NOW),
            )
            calls.phase = case["id"] + ":guide-ablation"
            receipt["guide_ablation"] = discover(baseline_app, origin, "ordinary-discovery")
        save(directory / "progress.json", receipt)
        calls.phase = case["id"] + ":ask-before"
        receipt["before_answer"] = ask(app, colleague, company, "colleague-before")
        save(directory / "progress.json", receipt)
    if calls:
        calls.phase = case["id"] + ":ordinary-discovery"
    receipt["discovery"] = (
        focused_discover(app, origin, company)
        if prior
        else discover(app, origin, "ordinary-discovery")
    )
    save(directory / "progress.json", receipt)
    questions = receipt["discovery"]["questions"]
    # Respect the real attention projection: do not deliver a policy-suppressed question.
    selected = None
    for question in questions:
        for person_name, person in people.items():
            employee = origin.model_copy(update={"principal_id": PrincipalId(person_name)})
            inbox = app.human_inquiries.inbox(employee)
            if any(q["question_id"] == question["question_id"] for q in inbox):
                selected = (question, person_name, employee)
                break
        if selected:
            break
    if selected is None:
        receipt["loop_status"] = "no_eligible_human_question"
        save(directory / "receipt.json", receipt)
        return receipt
    question, person_name, employee = selected
    receipt["delivered"] = question
    receipt["recipient"] = person_name
    receipt["before_inquiry"] = current(app, origin, [question["investigation_id"]])
    if calls:
        calls.phase = case["id"] + ":simulated-employee"
    if live:
        answer = structured(
            model,
            "simulated-employee",
            "You are a simulated employee in a closed-world qualification, not the company researcher. "
            "Answer the actual question naturally and briefly from YOUR private knowledge only. "
            "Do not fill gaps, invent causes or guess what the researcher wants. If a premise is wrong, "
            "correct it. If the question requests knowledge you lack, say so; name another person only "
            "if your private knowledge supports that referral. Do not list unrelated hidden facts.\n"
            + json.dumps(
                {
                    "person": person_name,
                    "question": question["question"],
                    "private_knowledge": case["private_knowledge"][person_name],
                }
            ),
            EmployeeAnswer,
        )
    else:
        answer = {
            "response_text": case["company"] + ": the compatibility check had no recorded owner.",
            "answerable": True,
            "limits": "Authored control only",
        }
    receipt["employee_answer"] = answer
    before_save_calls = None if calls is None else calls.budget.snapshot()["physical_calls"]
    saved = app.human_inquiries.submit_answer(
        employee,
        HumanAnswer(
            command_id="employee-reply",
            question_id=question["question_id"],
            response_text=answer["response_text"],
        ),
    )
    receipt["saved"] = saved.model_dump(mode="json")
    assert app.human_inquiries.submit_answer(
        employee,
        HumanAnswer(
            command_id="employee-reply",
            question_id=question["question_id"],
            response_text=answer["response_text"],
        ),
    ).replayed
    receipt["save_without_reasoning"] = (
        calls is None or calls.budget.snapshot()["physical_calls"] == before_save_calls
    )
    save(directory / "progress.json", receipt)
    if calls:
        calls.phase = case["id"] + ":reply-intake-review"
    # New composition rereads native receipts; no report/model context supplied by the test.
    app = host()
    runner = SharedIdentityBatchRunner(app, model, SEMANTIC) if live else runner
    if live:
        worker = HumanInquiryWorker(
            app.human_inquiries, runner, authorized=True, dispatch_gate=gate.native
        )
        receipt["worker"] = worker.run_once(origin, limit=1)
        assert receipt["worker"]["items"] and receipt["worker"]["items"][0]["status"] == "complete"
    else:
        app.human_inquiries.process_answer(origin, saved.evidence_id, runner=runner)
    receipt["after_inquiry"] = current(app, origin, [question["investigation_id"]])
    if live:
        receipt["contributor_status"] = app.human_inquiries.report_status(
            employee, saved.evidence_id
        )
        calls.phase = case["id"] + ":colleague-read"
        receipt["after_answer"] = ask(app, colleague, company, "colleague-after")
        before_replay = calls.budget.snapshot()["physical_calls"]
        fresh = host()
        replay = ask(fresh, colleague, company, "colleague-after")
        receipt["fresh_composition_answer_replayed"] = replay["replayed"]
        cold_input = directory / "cold-input.json"
        save(
            cold_input,
            {
                "database": name,
                "principal": colleague.model_dump(mode="json"),
                "company_id": str(company.object_id),
                "company_name": company.canonical_name,
                "inquiry_id": question["investigation_id"],
            },
        )
        cold = subprocess.run(
            [
                sys.executable,
                "-c",
                "from scripts.run_human_inquiry_live import cold_read; import sys; cold_read(sys.argv[1])",
                str(cold_input.resolve()),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=45,
        )
        (directory / "cold-result.log").write_text(cold.stdout + cold.stderr)
        assert cold.returncode == 0, cold.stdout + cold.stderr
        receipt["cold_answer_replayed"] = json.loads(cold.stdout)["answer"]["replayed"]
        repeated = HumanInquiryWorker(
            fresh.human_inquiries,
            SharedIdentityBatchRunner(fresh, model, SEMANTIC),
            authorized=True,
            dispatch_gate=gate.native,
        ).run_once(origin, limit=1)
        receipt["review_replay_no_contact"] = (
            not repeated["items"] and calls.budget.snapshot()["physical_calls"] == before_replay
        )
    receipt["loop_status"] = "completed"
    save(directory / "receipt.json", receipt)
    return receipt


def cold_read(path):
    from types import SimpleNamespace
    from fyralis.foundation import ObjectId

    value = json.loads(Path(path).read_text())

    def connect():
        return psycopg.connect(
            dbname=value["database"], application_name="fyralis-human-inquiry-cold"
        )

    principal = PrincipalContext.model_validate_json(json.dumps(value["principal"]))
    app = compose_runtime(
        connect,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=NoModel(),
        semantic_config=SEMANTIC,
        clock=FrozenClock(NOW),
    )
    company = SimpleNamespace(
        object_id=ObjectId(value["company_id"]), canonical_name=value["company_name"]
    )
    answer = ask(app, principal, company, "colleague-after")
    assert answer["replayed"]
    print(json.dumps({"answer": answer, "current": current(app, principal, [value["inquiry_id"]])}))


def prepare(directory):
    HumanInquiryDispatchGate(NATIVE_PROOF, ROOT)()
    directory.mkdir(parents=True, exist_ok=False)
    from types import SimpleNamespace

    def no_projection(*args):
        raise PermissionError("No human question was issued")

    result = SimpleNamespace(
        outcomes=[SimpleNamespace(disposition="investigation", seed_id="no-human")],
        model_dump=lambda **kwargs: {"status": "completed"},
    )
    service = SimpleNamespace(
        discover=lambda *args: result,
        requests=SimpleNamespace(metadata=no_projection),
        get_question=lambda *args: (_ for _ in ()).throw(
            AssertionError("non-human inquiry read as a person question")
        ),
    )
    assert (
        discover(
            SimpleNamespace(human_inquiries=service),
            SimpleNamespace(tenant_id="test"),
            "optional-human-question",
        )["questions"]
        == []
    )
    cases = json.loads(CASES.read_text())["cases"]
    assert len(cases) == 2 and all(set(c["private_knowledge"]) == {"Maya", "Noor"} for c in cases)
    assert all(c["sealed_expectations"]["failure_modes"] for c in cases)
    db = Database(directory)
    try:
        control = run_case(db, directory / "control", cases[0], NoModel(), None, live=False)
        assert control["loop_status"] == "completed"
        assert "compatibility" in str(control["after_inquiry"])
        # The real gate must refuse before AskCalls reserves a contact.
        missing = Gate(directory / "absent.json")
        calls = Calls(
            directory / "dispatch-spy",
            gate=missing,
            calls=1,
            runner=lambda *a, **k: (_ for _ in ()).throw(AssertionError("provider reached")),
        )
        try:
            try:
                calls.invoke([], "", directory, 1)
                raise AssertionError("missing proof admitted")
            except (PermissionError, FileNotFoundError):
                pass
            assert calls.budget.snapshot()["physical_calls"] == 0
        finally:
            calls.close()
        prior = ARTIFACT / "live-01"
        replay_checked = False
        if (prior / "receipt.json").exists():
            _, replay_connect = db.create("recorded-native-intake-smoke")

            class Smoke(HumanLearning, NoModel):
                pass

            replay_app, replay_origin, _, company, _, _, _, _ = seed_case(
                replay_connect, cases[0], Smoke(), live=True, prior=prior
            )
            native = focused_discover(replay_app, replay_origin, company)
            assert native["questions"], native
            save(directory / "recorded-intake-and-focused-smoke.json", native)
            replay_checked = True
        data = {
            "passed": True,
            "fingerprint": fingerprint(),
            "checks": dict(
                native_smoke=True,
                sealed_inputs=True,
                bounded_dispatch=True,
                recorded_initial_intake=replay_checked,
            ),
        }
        save(directory / "preflight.json", data)
        return data
    finally:
        db.retire()


def run(directory, proof, prior=None):
    gate = Gate(proof)
    gate.check()
    if prior and not json.loads(proof.read_text())["checks"].get("recorded_initial_intake"):
        raise PermissionError("Recorded native intake and focused path need a passing smoke check")
    directory.mkdir(parents=True, exist_ok=False)
    save(
        directory / "authority.json",
        {
            "user_request": "now prove the full loop with real models, including whether the inquiries lead to valuable answers and better company understanding. keep the run bounded.",
            "profile": PROFILE,
            "fingerprint": fingerprint(),
            "employee_participation": "simulated; no external messages",
            "old_pauses_and_allowances": "untouched",
        },
    )
    db = Database(directory)
    if prior:
        if (prior / "continuation-head.json").exists():
            raise PermissionError(
                "Allowance already continued; use its recorded head without reopening this ancestor"
            )
        old = json.loads((prior / "receipt.json").read_text())
        assert old["usage"]["unknown_input_calls"] == old["usage"]["in_flight_calls"] == 0
        shutil.copytree(prior / "calls", directory / "calls")
        save(
            prior / "continuation-head.json",
            {"head": str(directory.resolve()), "same_allowance": True},
        )
        save(
            directory / "continuation.json",
            {
                "parent": str(prior),
                "retained_usage": old["usage"],
                "scope": "One focused value loop within the original combined allowance; comparison and second case not repeated",
            },
        )
    calls = Calls(
        directory / "calls",
        gate=gate,
        calls=PROFILE["calls"],
        input_tokens=PROFILE["input_tokens"],
        input_bytes=PROFILE["input_bytes"],
        runner=_run_process,
        resume=prior is not None,
    )
    if prior:
        calls.deadline = time.monotonic() + max(
            0, (prior / "authority.json").stat().st_mtime + PROFILE["wall_seconds"] - time.time()
        )
    model = ProductAskCliProvider(
        CodexCliConfig(
            **{
                k: v
                for k, v in PROFILE.items()
                if k
                in ("model", "reasoning_effort", "timeout_seconds", "learning_goal_timeout_seconds")
            }
        ),
        runner=calls.invoke,
        tool_runner=calls.invoke,
        mcp_event_sink=calls.event,
        mcp_tool_result_sink=calls.event,
        stage_preflight=calls.stage_preflight,
    )
    receipt = {"fingerprint": fingerprint(), "cases": [], "quality_qualified": False}
    try:
        selected_cases = (
            json.loads(CASES.read_text())["cases"][:1]
            if prior
            else json.loads(CASES.read_text())["cases"]
        )
        for i, case in enumerate(selected_cases):
            receipt["cases"].append(
                run_case(
                    db,
                    directory / case["id"],
                    case,
                    model,
                    calls,
                    live=True,
                    gate=gate,
                    baseline=i == 0 and prior is None,
                    prior=prior,
                )
            )
            save(directory / "receipt.json", receipt)
        calls.phase = "independent-evaluation"
        evaluation_input = []
        for case, result in zip(selected_cases, receipt["cases"], strict=True):
            visible_result = {k: v for k, v in result.items() if k != "guide_ablation"}
            if "guide_ablation" in result:
                visible_result["matched_question_sets"] = {
                    "A": result["guide_ablation"]["questions"],
                    "B": result["discovery"]["questions"],
                }
                save(
                    directory / "comparison-arm-key.json",
                    {"A": "new guide omitted", "B": "candidate guide"},
                )
            evaluation_input.append(
                {
                    "records": case["records"],
                    "private_knowledge": case["private_knowledge"],
                    "reviewer_expectations": case["sealed_expectations"],
                    "observed": visible_result,
                }
            )
        receipt["evaluation"] = structured(
            model,
            "inquiry-evaluation",
            "Independently evaluate a synthetic company-understanding experiment. You did not author its inquiries. "
            "Distinguish factual knowledge gain from smooth prose or completed workflow. Assess groundedness, "
            "recipient fit, neutrality, answerability, burden, valuable unknowns missed, actual answer content, "
            "durable inquiry/current account and colleague answer. Check every new claim against records and "
            "closed private facts. Assess whether the answer actually changed understanding or direction and "
            "whether uncertainty/attribution remain. Flag false premises that persist in canonical question or "
            "current working_state. A new label, task count or repeated source is not insight. "
            "Compare the anonymized A/B question sets only where inquiry-time inputs match; do not infer which prompt is newer. "
            "do not infer statistical improvement from this tiny run, or infer ablation answer quality without replies. "
            "State failures candidly; no preselected success verdict. Simulated employee facts are not real employee proof.\n"
            + json.dumps(evaluation_input, default=str),
            Evaluation,
        )
        receipt["mechanical_complete"] = all(
            c.get("loop_status") == "completed"
            and c.get("cold_answer_replayed")
            and c.get("review_replay_no_contact")
            for c in receipt["cases"]
        )
        receipt["quality_qualified"] = (
            "Independent model assessment of these two simulated cases only; human/company value remains unverified"
        )
    except BaseException as error:
        receipt["failure"] = {
            "type": type(error).__name__,
            "message": str(error),
            "traceback": traceback.format_exc(),
        }
        raise
    finally:
        receipt["usage"] = calls.budget.snapshot()
        receipt["dispatch"] = calls.budget.admission_status()
        save(directory / "receipt.json", receipt)
        calls.close()
        db.retire()
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--continue-from", type=Path)
    args = parser.parse_args()
    if args.prepare == args.authorize_live:
        parser.error("Choose --prepare or --authorize-live")
    if args.authorize_live and args.preflight is None:
        parser.error("Live requires the source-bound --preflight")
    result = (
        prepare(args.output)
        if args.prepare
        else run(args.output, args.preflight, args.continue_from)
    )
    print(json.dumps(result, default=str), flush=True)


if __name__ == "__main__":
    main()
