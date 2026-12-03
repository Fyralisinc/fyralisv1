"""One approved continuation of the exact saved synthetic episode; no runtime change."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import psycopg

from fyralis.answering import QuestionRequest
from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.capability_inquiries import HumanAnswer, HumanReportNeedsContext
from fyralis.app.human_inquiry_qualification import source_files
from fyralis.app.runtime_settings import AutomationSettings, ProviderSettings
from fyralis.app.understanding import UnderstandingContext, read_understanding
from fyralis.connectors import LocalRawObjectStore
from fyralis.foundation import EvidenceId, ObjectId, RunId
from fyralis.semantic_loop.prompts import PROMPT_VERSION, PROTOCOL_VERSION
from scripts.company_host_config import CompanyOperator
from scripts.company_human_processing import TeamHumanProcessing, install_processing, start_processing
from scripts.run_human_inquiry_live import Database
from scripts.serve_company_preview import NoModel, compose_company_profile
from tests.support import run_media_live_episode as ep

ROOT = ep.ROOT
BASE = ROOT / ".fyralis-local/media-elicitation-20261111"
PARENT = BASE / "model-run-01"
FIXTURES = BASE / "fixtures"
PROFILE = dict(calls=6, wall_seconds=900, input_tokens=2_000_000, input_bytes=20_000_000)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint():
    receipt = json.loads((PARENT / "receipt.json").read_text())
    usage = json.loads((PARENT / "calls/usage.json").read_text())
    if not receipt["allowance_closed"] or receipt["completed"] or usage["physical_calls"] != 4:
        raise PermissionError("Original incomplete four-contact ledger must stay closed")
    if any(usage[k] for k in ("in_flight_calls", "unknown_input_calls", "reserved_input_tokens")):
        raise PermissionError("Original usage must be settled before continuation")
    return dict(
        profile=PROFILE, script_sha256=sha(Path(__file__)), originals=ep.fingerprint(FIXTURES),
        parent={n: sha(PARENT / n) for n in ("receipt.json", "calls/usage.json", "calls/allowance.json", "calls/host.json")},
        database=receipt["retained_databases"][0], max_aggregate_contacts=10,
    )


class Gate(ep.EpisodeGate):
    def __init__(self, proof):
        super().__init__(BASE / "native-proof.json", BASE / "runner-preflight.json", FIXTURES)
        self.finish_proof = proof

    def __call__(self):
        super().__call__()
        a = json.loads((BASE / "learning-audit.json").read_text())
        if a["exit_code"] != 0 or a["source_files"] != source_files(ROOT):
            raise PermissionError("Current Learning audit required")
        p = json.loads(self.finish_proof.read_text())
        if not p.get("passed") or p["fingerprint"] != fingerprint() or p["source_files"] != source_files(ROOT):
            raise PermissionError("Continuation smoke is missing, stale or foreign")


def case_input():
    sealed = fingerprint()
    item = sealed["database"]
    with psycopg.connect(dbname="postgres") as c:
        if c.execute("SELECT oid FROM pg_database WHERE datname=%s", (item["database"],)).fetchone() != (item["oid"],):
            raise PermissionError("Exact retained database required")
    with psycopg.connect(dbname=item["database"], options="-c default_transaction_read_only=on") as c:
        row = c.execute("SELECT evidence_id,processing_state,media_state,media_context FROM semantic_runs.human_request_events WHERE tenant_id=%s AND principal_id=%s AND command_id='media:original-media'", (str(ep.TENANT), str(ep.EMPLOYEE.principal_id))).fetchone()
        if not row or row[1:3] != ("blocked", "published"):
            raise PermissionError("Only the original blocked, published report may continue")
        if c.execute("SELECT count(*) FROM semantic_runs.learning_batches WHERE tenant_id=%s", (str(ep.TENANT),)).fetchone()[0] or c.execute("SELECT count(*) FROM semantic_runs.human_requests WHERE tenant_id=%s", (str(ep.TENANT),)).fetchone()[0]:
            raise PermissionError("Existing research requires explicit separate recovery")
        if c.execute("SELECT count(*) FROM semantic_runs.media_uploads WHERE tenant_id=%s AND state<>'ready'", (str(ep.TENANT),)).fetchone()[0]:
            raise PermissionError("All original readings must already be durable")
        context = row[3]
    policy = GoalHostPolicy(principal=ep.EMPLOYEE, actor_object_id=ObjectId(context["actor_object_id"]), human_report_owner_object_ids=frozenset({ObjectId(context["owner_object_id"])}))
    return item, EvidenceId(row[0]), policy


def config(policy):
    return TeamHumanProcessing(
        principal=ep.PROCESSOR, owner_object_ids=policy.human_report_owner_object_ids,
        automation=AutomationSettings(enabled=True, run_work=False, lifetime_seconds=PROFILE["wall_seconds"]),
        provider=ProviderSettings(timeout_seconds=180, input_tokens=PROFILE["input_tokens"], input_bytes=PROFILE["input_bytes"]),
        process_media=True,
    )


def understanding(app, connect, owner):
    with connect() as c:
        owners = [ObjectId(row[0]) for row in c.execute("SELECT DISTINCT object_id FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s ORDER BY object_id", (str(ep.TENANT),))]
    return dict(company=read_understanding(app, ep.PROCESSOR, UnderstandingContext(owner_object_id=owner), frozenset({owner})).model_dump(mode="json"), subjects=[read_understanding(app, ep.PROCESSOR, UnderstandingContext(owner_object_id=owner, subject_object_id=subject), frozenset({owner})).model_dump(mode="json") for subject in owners])


def complete(app, model, calls, connect, evidence, policy, objects, gate, output):
    def no_perception(**kwargs):
        raise AssertionError("This allowance cannot repeat media interpretation")

    app.human_inquiry_worker.media_worker.reader_factory = no_perception
    app.media.objects = objects
    owner = next(iter(policy.human_report_owner_object_ids))
    phases = []

    def mark(name):
        phases.append(name)
        ep.save(output / "phase.json", {"phase": name, "phases": phases})
        print(name, flush=True)

    ep.save(output / "before.json", understanding(app, connect, owner))
    mark("native-reconsider-saved-report")
    before = calls.budget.snapshot()["physical_calls"]
    app.human_inquiries.reconsider_report(ep.EMPLOYEE, evidence)
    assert calls.budget.snapshot()["physical_calls"] == before
    mark("generate-actual-inquiry")
    processed = app.human_inquiry_worker.run_once(ep.PROCESSOR, limit=1)
    ep.save(output / "report-worker.json", processed)
    status = app.media.status(ep.EMPLOYEE, "original-media")
    ep.save(output / "report-status.json", status.model_dump(mode="json"))
    if status.understanding_state != "complete":
        raise ValueError("Report did not complete actual inquiry review")
    questions = app.human_inquiries.inbox(ep.EMPLOYEE)
    if len(questions) != 1:
        raise ValueError("Exactly one actual question for Maya required; no scripted replacement")
    question = app.human_inquiries.get_question(ep.EMPLOYEE, questions[0]["question_id"])
    ep.save(output / "question.json", question.model_dump(mode="json"))
    ep.save(output / "after-inquiry.json", understanding(app, connect, owner))
    mark("employee-answers-actual-question")
    reply = ep.employee_reply(model, question, FIXTURES)
    ep.save(output / "employee-reply.json", reply.model_dump(mode="json"))
    before = calls.budget.snapshot()["physical_calls"]
    saved = app.human_inquiries.submit_answer(ep.EMPLOYEE, HumanAnswer(command_id="elicited-reply", question_id=question.question_id, response_text=reply.response_text))
    assert calls.budget.snapshot()["physical_calls"] == before
    ep.save(output / "answer-saved.json", saved.model_dump(mode="json"))
    mark("intake-and-review-employee-answer")
    ep.save(output / "answer-worker.json", app.human_inquiry_worker.run_once(ep.PROCESSOR, limit=1))
    with connect() as c:
        if c.execute("SELECT processing_state FROM semantic_runs.human_request_events WHERE tenant_id=%s AND evidence_id=%s", (str(ep.TENANT), str(saved.evidence_id))).fetchone() != ("complete",):
            raise ValueError("Employee answer did not complete native review")
    coverage = app.reconciliation_store.coverage(ep.TENANT, ep.PROCESSOR)
    ep.save(output / "coverage.json", [c.model_dump(mode="json") for c in coverage])
    assert all(c.complete for c in coverage)
    ep.save(output / "after-answer.json", understanding(app, connect, owner))
    ep.save(output / "followups.json", app.human_inquiries.inbox(ep.EMPLOYEE))
    mark("cited-colleague-answer")
    released = app.answering.ask_with_receipt(QuestionRequest(
        tenant_id=ep.TENANT, principal=ep.PROCESSOR, question_run_id=RunId("finished-elicitation-cited-answer"),
        config=app.config.model_copy(update={"prompt_version": PROMPT_VERSION, "protocol_version": PROTOCOL_VERSION}),
        question="For CementCo bill B-017, what did Maya's answer change about the reported delivery quantity and exact units, what remains uncertain about the hold, approval and payment, and what useful evidence should be sought next? Distinguish the bill, fallible voice and employee account.",
    ))
    ep.save(output / "released-answer.json", released.model_dump(mode="json"))
    mark("model-disabled-cold-recovery")
    cold = compose_runtime(connect, NoModel(), identity_model=NoModel(), scientific_learning_model=NoModel(), human_intake_model=NoModel(), human_processing_gate=gate, human_processing_authorized=True, semantic_config=app.config, capability_inquiry_authorizer=policy.human_inquiry_authorizer, media_objects=objects)
    before = calls.budget.snapshot()
    assert cold.human_inquiry_worker.run_once(ep.PROCESSOR, limit=1)["items"] == []
    cold.answering.reauthorize(ep.PROCESSOR, released, require_current_coverage=True)
    for i, name in enumerate(ep.NAMES):
        assert cold.media.original(ep.EMPLOYEE, f"original-media-{i}")[1] == (FIXTURES / name).read_bytes()
    assert calls.budget.snapshot() == before
    return {"completed": True, "phases": phases, "question_id": question.question_id, "cold_recovery": {"models_blocked": True, "current_saved_answer_reauthorized": True, "originals_verified": True}}


def smoke(output):
    from fyralis.app.media_reading import CliMediaReader
    from fyralis.providers.conversation_usage import ConversationBudget
    from fyralis.semantic_loop import SemanticTurnResponse, SemanticToolName, SearchCall, AnswerCall, AnswerSegment
    from tests.conftest import _provider_free_popen
    from tests.capabilities.test_human_inquiry_loop import HumanLearning
    from tests.capabilities.test_media_inquiry_loop import GroupIntake
    from tests.connectors.test_media_reading_core import FakeMediaTransport, FakeSpeechTransport, visual_reply

    output.mkdir(parents=True, exist_ok=False)
    db = Database(output / "trial")
    loop = None
    try:
        name, connect = db.create("Fresh owned continuation smoke; no company DB copy")
        objects = LocalRawObjectStore(output / "objects")
        _, owner, actor = ep.setup(connect, objects, datetime.now(UTC))
        policy = GoalHostPolicy(principal=ep.EMPLOYEE, actor_object_id=actor.object_id, human_report_owner_object_ids=frozenset({owner.object_id}))
        base_gate = ep.EpisodeGate(BASE / "native-proof.json", BASE / "runner-preflight.json", FIXTURES)

        class Model:
            def __init__(self):
                self.model_version = "authored-continuation"
                self.learning, self.intake = HumanLearning(), GroupIntake()
                self.intake.company_name = "Maya"
            def run_learning_pass_with_tools(self, *args, **kwargs):
                return self.learning.run_learning_pass_with_tools(*args, **kwargs)
            def propose_atomic_joint_batch(self, *args, **kwargs):
                return self.intake.propose_atomic_joint_batch(*args, **kwargs)
            def __getattr__(self, name):
                return getattr(self.learning, name) if hasattr(self.learning, name) else getattr(self.intake, name)
            def _run_structured_stage(self, **kwargs):
                assert self.learning.contexts[0].human_need.requested_outcome in str(kwargs["prompt"]) or '"question"' in kwargs["prompt"]
                return json.dumps({"response_text": "CementCo: I checked R-41 and read 15.5 metric tonnes. My earlier heard16 was not checked. Approval and payment remain unknown; the original is not supplied.", "answerable": True, "limits": "Authored control"}).encode()
            def deliberate(self, turn):
                items = [*turn.context.visible_evidence, *(e for s in turn.search_results for e in s.results.visible_evidence)]
                if not items or SemanticToolName.ANSWER not in turn.allowed_tools:
                    return SemanticTurnResponse(calls=(SearchCall(questions=("CementCo B-017",)),))
                return SemanticTurnResponse(calls=(AnswerCall(segments=(AnswerSegment(text="Authored control: " + items[0].content, factual=True, citation_handles=(items[0].handle,)),), coverage_statement="Mechanical smoke"),))

        def reader(**kw):
            return CliMediaReader(transport=FakeMediaTransport(lambda r: visual_reply(len(r["files"]))), speech=FakeSpeechTransport(lambda r: {"units": [{"unit": 1, "coverage": "limited", "limitations": ["Authored"], "fragments": [{"kind": "text", "text": "CementCo: Maya reports an unchecked amount and unknown approval."}]}]}), **kw)

        with patch("subprocess.Popen", _provider_free_popen(subprocess.Popen)):
            model = Model()
            app, loop = install_processing(connect, config(policy), model=model, gate=base_gate, compose=compose_company_profile, record=lambda _: None, media_reader_factory=reader, human_inquiry_authorizer=policy.human_inquiry_authorizer)
            app.media.objects = objects
            asyncio.run(ep.submit(app, owner, None, tuple((n, (FIXTURES/n).read_bytes()) for n in ep.NAMES), "original-media", ep.CAPTION))
            original = app.human_inquiries.review_report
            def hold(*args, **kwargs):
                raise HumanReportNeedsContext("Controlled prior report hold")
            app.human_inquiries.review_report = hold
            assert app.human_inquiry_worker.run_once(ep.PROCESSOR, limit=1)["items"][0]["status"] == "blocked"
            app.human_inquiries.review_report = original
            with connect() as c:
                eid = c.execute("SELECT evidence_id FROM semantic_runs.human_request_events WHERE tenant_id=%s", (str(ep.TENANT),)).fetchone()[0]
            calls = SimpleNamespace(budget=ConversationBudget(calls=6, input_bytes=20_000_000, input_tokens=2_000_000))
            result = complete(app, model, calls, connect, EvidenceId(eid), policy, objects, base_gate, output)
            assert calls.budget.snapshot()["physical_calls"] == 0
            ep.save(output / "receipt.json", {**result, "physical_calls": 0, "qualification": "Authored/provider-forbidden, not semantic proof"})
            return result
    finally:
        if loop:
            loop.close()
        db.retire()


def qualify(proof, smoke_output):
    before = source_files(ROOT)
    sealed = fingerprint()
    with proof.with_suffix(".log").open("w") as log:
        r = subprocess.run([sys.executable, str(Path(__file__)), "--smoke", str(smoke_output)], cwd=ROOT, env={**os.environ, "PYTHONPATH": ".:src"}, stdout=log, stderr=subprocess.STDOUT)
    result = {"passed": r.returncode == 0 and before == source_files(ROOT) and sealed == fingerprint(), "source_files": before, "fingerprint": sealed, "exit_code": r.returncode, "smoke_output": str(smoke_output)}
    ep.save(proof, result)
    return result


def run(output, proof, *, authorized):
    gate = Gate(proof)
    gate()
    if not authorized:
        raise PermissionError("Fresh explicit six-contact authority required")
    item, evidence, policy = case_input()
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    ep.save(output / "authority.json", {"user_authority": "yes, finish same saved case; up to6 additionalCLI contacts,15min,2M reported-input stop; aggregate at most10", "fingerprint": fingerprint(), "parent": str(PARENT), "no_old_ledger_resume": True})
    calls = loop = None
    result = {"completed": False}
    start = time.monotonic()
    def expire(*args):
        raise TimeoutError("15-minute continuation limit; no automatic retry")
    previous = signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, PROFILE["wall_seconds"])
    try:
        def connect():
            return psycopg.connect(dbname=item["database"], application_name="fyralis-media-finish")
        calls, model, loop = start_processing(connect, config(policy), gate=gate, audit_proof=BASE/"learning-audit.json", receipts=output/"calls", max_calls=6, resume=False, release=SimpleNamespace(release_id="synthetic-media-elicitation-finish-20261112", source_inventory_digest=hashlib.sha256(json.dumps(source_files(ROOT),sort_keys=True).encode()).hexdigest()), operators=((CompanyOperator(policy=policy,secret_file=output/"unused-synthetic-secret"),None),), model_name="gpt-6-sol", effort="medium", database=item["database"])
        result = complete(loop.runtime, model, calls, connect, evidence, policy, LocalRawObjectStore(PARENT/"objects"), gate, output)
    except BaseException as error:
        result["failure"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if loop:
            loop.close()
        result["elapsed_seconds"] = time.monotonic() - start
        if calls:
            result["usage"] = calls.budget.snapshot()
            calls.save_budget()
            calls.close()
        result["allowance_closed"] = True
        result["parent_fingerprint_unchanged"] = fingerprint() == json.loads((proof).read_text())["fingerprint"]
        ep.save(output / "receipt.json", result)
        with psycopg.connect(dbname=item["database"]) as c:
            ep.save(output/"native-final.json", {t:[row[0] for row in c.execute("SELECT to_jsonb(t) FROM semantic_runs."+t+" t")] for t in ("investigations","learning_batches","learning_seeds","object_local_state_entry_versions","human_requests","human_request_events","attempts","media_uploads")})
        if result["completed"]:
            db = Database(output/"retirement")
            db.owned = [item]
            db.retire()
        else:
            result["retained_database"] = item
            ep.save(output/"receipt.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--smoke", type=Path)
    p.add_argument("--qualify", action="store_true")
    p.add_argument("--proof", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--authorize-live", action="store_true")
    a = p.parse_args()
    result = smoke(a.smoke) if a.smoke else qualify(a.proof,a.output) if a.qualify else run(a.output,a.proof,authorized=a.authorize_live)
    print(json.dumps({k:result.get(k) for k in ("passed","completed","failure","elapsed_seconds","usage","cold_recovery")}))
    raise SystemExit(0 if result.get("passed",result.get("completed")) else 1)
