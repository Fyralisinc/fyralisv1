"""Fresh finite walkthrough canary. No company data, paused run or employee is contacted."""

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from pydantic import BaseModel, ConfigDict

from fyralis.answering import QuestionRequest, ReleasedQuestionAnswer
from fyralis.app import HumanAnswer, HumanFeedbackRequest, compose_runtime
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate, source_files
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import (
    EvidenceId,
    FrozenClock,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    RunId,
    TenantId,
)
from fyralis.objects import ObjectKind
from fyralis.providers.codex_transport import CodexCliConfig, _run_process
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from scripts.run_alpen_human_inquiry import PROFILE, Calls
from scripts.run_human_inquiry_live import SEMANTIC, Database, save
from scripts.run_human_inquiry_live import structured as structured_dict
from scripts.serve_company_preview import AskCalls, NoModel
from tests.retrieval.conftest import register_object

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 10, 12, tzinfo=UTC)
TENANT = TenantId("synthetic-contextual-walkthrough")
LEARNER = PrincipalContext(tenant_id=TENANT, principal_id=PrincipalId("learner"), policy_version=1)
EMPLOYEE = LEARNER.model_copy(update={"principal_id": PrincipalId("maya")})
COLLEAGUE = LEARNER.model_copy(update={"principal_id": PrincipalId("colleague")})
EXPLANATION = (
    "CementCo: I am Maya and prepare the shift handover for Packing Line 2. I read the output "
    "sheet and maintenance board, then speak with the outgoing operator. A packing run marked "
    "complete on the output sheet sometimes is not ready for the next shift. The sheet does not "
    "record what is still needed or who makes that decision."
)
PRIVATE_NOTES = (
    "My direct experience: 'complete' on the output sheet means the target quantity was recorded. "
    "After a product-grade change, quality lead Noor must reconcile the product label against the "
    "approved order before I hand over. This applies to grade changes, not every run. Last Tuesday "
    "a label mismatch was caught in our conversation; the output sheet did not mention it. "
    "I do not know whether this is an approved company procedure or whether it improved measured output."
)


class EmployeeReply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str
    limits: str


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    useful_inquiry: bool
    supported_gain: bool
    reasons: str
    unsupported_claims: str
    next_direction: str
    limitations: str


class Gate:
    def __init__(self, native, audit):
        self.native_path, self.audit_path = native, audit

    def check(self):
        HumanInquiryDispatchGate(self.native_path, ROOT)()
        audit = json.loads(self.audit_path.read_text())
        if audit.get("exit_code") != 0 or audit.get("source_files") != source_files(ROOT):
            raise PermissionError("Learning audit is missing, failed, stale or foreign")


def structured(model, label, text, contract):
    # Existing stage helper returns a JSON dictionary, not the typed contract instance.
    return contract.model_validate(structured_dict(model, label, text, contract))


def host(connect, model, mapping):
    def grant(p, owner):
        if p == EMPLOYEE and owner == ObjectId(mapping["owner"]):
            return GoalDeclarationGrant(actor_object_id=ObjectId(mapping["actor"]))
        return None

    return compose_runtime(
        connect,
        model,
        identity_model=model,
        scientific_learning_model=model,
        semantic_config=SEMANTIC,
        goal_clarification_authorizer=grant,
        capability_inquiry_authorizer=grant,
        clock=FrozenClock(NOW),
    )


def ask(app, key):
    request = QuestionRequest(
        tenant_id=TENANT,
        principal=COLLEAGUE,
        question_run_id=RunId(key),
        question="What does complete mean for this packing handover, what still needs to happen, and what remains uncertain?",
    )
    released = app.answering.ask_with_receipt(request)
    return released.receipt.request, released.answer, released


def cold(path):
    value = json.loads(path.read_text())

    def connect():
        return psycopg.connect(dbname=value["database"])

    app = host(connect, NoModel(), value["mapping"])
    assert app.human_inquiries.review_report(LEARNER, EvidenceId(value["report"])).result.replayed
    reply = EvidenceId(value["reply"])
    runner = SharedIdentityBatchRunner(app, NoModel(), SEMANTIC)
    assert app.human_inquiries.process_answer(LEARNER, reply, runner=runner).result.replayed
    for data in value["releases"]:
        # Read the saved account under current access; do not restart its old research run.
        released = ReleasedQuestionAnswer.model_validate_json(json.dumps(data))
        app.answering.reauthorize(COLLEAGUE, released, require_current_coverage=False)
    print(json.dumps({"review_replayed": True, "answers_replayed": True, "models_blocked": True}))


class BoundedCalls(Calls):
    """Reuse the existing contact settlement with a fresh, explicitly smaller allowance."""

    def __init__(self, directory, gate, profile):
        self.gate, self.phase = gate, "initial"
        self.deadline = time.monotonic() + profile["wall_seconds"]
        AskCalls.__init__(
            self,
            directory,
            calls=profile["calls"],
            input_tokens=profile["input_tokens"],
            input_bytes=profile["input_bytes"],
            runner=_run_process,
        )


def continuation_context(directory):
    """Read the exact stopped two-contact episode; never reopen its ledger or rewrite a seed."""
    previous = json.loads((directory / "receipt.json").read_text())
    authority = json.loads((directory / "authority.json").read_text())
    closed = json.loads((directory / "allowance-closeout.json").read_text())
    usage = previous["usage"]
    if (
        authority["profile"] != PROFILE
        or not closed["closed"]
        or usage["physical_calls"] != 2
        or usage["reported_input_calls"] != 2
        or usage["in_flight_calls"]
        or usage["unknown_input_calls"]
    ):
        raise PermissionError("Continuation requires the settled original two-contact episode")
    if (
        previous.get("failure", {}).get("message")
        != "Only the authorized named recipient can read this question"
    ):
        raise PermissionError(
            "This continuation is only for the diagnosed reporting-scope correction"
        )
    owned = json.loads((directory / "trial/databases.json").read_text())
    if len(owned) != 1:
        raise PermissionError("Use the exact single retained trial database")
    name = owned[0]["database"]
    with psycopg.connect(dbname="postgres") as admin:
        if admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone() != (
            owned[0]["oid"],
        ):
            raise PermissionError("Original trial database identity changed")

    def connect():
        return psycopg.connect(dbname=name, application_name="fyralis-contextual-continuation")

    app = compose_runtime(connect, NoModel(), clock=FrozenClock(NOW))
    with connect() as c:
        rows = c.execute(
            "SELECT evidence_id FROM semantic_runs.human_request_events WHERE tenant_id=%s AND principal_id=%s AND evidence_id IS NOT NULL",
            (str(TENANT), str(EMPLOYEE.principal_id)),
        ).fetchall()
    if len(rows) != 1:
        raise PermissionError("The retained episode has already progressed; do not repeat it")
    report = EvidenceId(rows[0][0])
    original = app.evidence.get(TENANT, report, EMPLOYEE)
    if original is None:
        raise PermissionError("Original employee explanation is unavailable")
    attrs = dict(original.candidate.attributes)
    mapping = {
        "owner": attrs["owner_object_id"],
        "actor": attrs["actor_object_id"],
        "subject": json.loads(attrs["subject_object_ids"])[0],
    }
    frozen = host(connect, NoModel(), mapping)
    initial = frozen.human_inquiries.review_report(LEARNER, report)
    assert initial.result.replayed and initial.question_id and initial.investigation_id
    frozen.human_inquiries.get_question(EMPLOYEE, initial.question_id)
    profile = {
        **PROFILE,
        "calls": PROFILE["calls"] - usage["physical_calls"],
        "input_tokens": PROFILE["input_tokens"] - usage["input_tokens"],
        "input_bytes": PROFILE["input_bytes"]
        - usage["prompt_bytes"]
        - usage["response_schema_bytes"]
        - usage["mcp_response_bytes"],
    }
    if min(profile["calls"], profile["input_tokens"], profile["input_bytes"]) <= 0:
        raise PermissionError("The original aggregate bound leaves no continuation allowance")
    return profile, owned, name, connect, mapping, report


def recover_readings(directory):
    """Recover missing outer read receipts from exact acknowledged outcomes, without inference."""
    from fyralis.answering import GroundedAnswer, QuestionReleaseReceipt
    from fyralis.answering.service import _answer_digest, _release
    from fyralis.retrieval import (
        BootstrapMode,
        BootstrapRequest,
        ReconciliationCoverageInput,
        RetrievalBudget,
    )

    record = json.loads((directory / "receipt.json").read_text())
    old = json.loads((directory / "cold-input.json").read_text())
    app = host(lambda: psycopg.connect(dbname=old["database"]), NoModel(), old["mapping"])
    releases = []
    for raw, saved in zip(old["questions"], (record["before"], record["after"]), strict=True):
        delivered = GroundedAnswer.model_validate_json(json.dumps(saved))
        request = QuestionRequest.model_validate_json(
            json.dumps({**raw, "snapshot": delivered.snapshot.model_dump(mode="json")})
        )
        steps = app.answering.answer_steps(request, with_receipt=True)
        prepared = next(steps)
        # The journal verifies the exact request/context/config digest before returning its
        # acknowledged output. This is receipt issuance, not resuming historical research.
        journal = app.journal.begin_or_load(prepared)
        outcome = journal.terminal_outcome
        assert outcome and outcome.question_inputs
        answer = _release(
            request,
            prepared.context,
            outcome,
            app.answering._document_catalog,
            app.answering._evidence_reader,
        )
        assert answer.model_dump_json() == delivered.model_dump_json()
        frozen = prepared.context.unsettled_reconciliation_coverage
        assert frozen is not None and not frozen.pending_target_handles
        coverage = ReconciliationCoverageInput(
            scope_id=frozen.scope_id, complete=frozen.complete, note=frozen.note
        )
        receipt = QuestionReleaseReceipt(
            version=3,
            request=request,
            inputs=outcome.question_inputs,
            bootstrap=BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=request.question_run_id,
                snapshot=request.snapshot,
                question=request.question,
                object_ids=(),
                reconciliation_coverage=coverage,
                budget=RetrievalBudget(
                    max_results=10, max_characters=request.config.bootstrap_max_characters
                ),
            ),
            coverage=coverage,
            answer_digest=_answer_digest(answer, version=3),
        )
        released = ReleasedQuestionAnswer(answer=answer, receipt=receipt)
        app.answering.reauthorize(COLLEAGUE, released, require_current_coverage=False)
        releases.append(released.model_dump(mode="json"))
        steps.close()
    target = directory / "cold-input-v3.json"
    if target.exists():
        raise PermissionError(
            "Preserve prior recovery evidence; use the existing v3 reading receipt"
        )
    save(target, {k: v for k, v in old.items() if k != "questions"} | {"releases": releases})
    return target


def run(directory, native, audit, continuation=None):
    if directory.exists():
        raise PermissionError("Use a fresh trial; never reopen an allowance")
    gate = Gate(native, audit)
    gate.check()
    context = continuation_context(continuation) if continuation else None
    profile = context[0] if context else PROFILE
    directory.mkdir(mode=0o700, parents=True)
    save(
        directory / "authority.json",
        {
            "profile": profile,
            "continuation_of": str(continuation.resolve()) if continuation else None,
            "original_allowance": "closed and unchanged",
            "scope": "one synthetic contextual walkthrough",
            "native_proof": str(native.resolve()),
            "audit": str(audit.resolve()),
            "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "initial_explanation": EXPLANATION,
            "private_employee_notes": PRIVATE_NOTES,
        },
    )
    db = Database(directory / "trial")
    calls = BoundedCalls(directory / "calls", gate, profile)
    model = ProductAskCliProvider(
        CodexCliConfig(model=PROFILE["model"], reasoning_effort=PROFILE["reasoning_effort"]),
        runner=calls.invoke,
        tool_runner=calls.invoke,
        stage_preflight=calls.stage_preflight,
    )
    started = time.monotonic()
    receipt = {"passed": False}
    try:
        if context:
            _, owned, name, connect, mapping, report = context
            db.owned = owned
            save(directory / "trial/databases.json", owned)
            app = host(connect, model, mapping)
            initial = app.human_inquiries.review_report(LEARNER, report)
            assert initial.result.replayed
            runner = SharedIdentityBatchRunner(app, model, SEMANTIC)
        else:
            name, connect = db.create("zero-State synthetic walkthrough")
            setup = compose_runtime(connect, NoModel(), clock=FrozenClock(NOW))
            owner = register_object(
                setup.objects, TENANT, "CementCo", "company", kind=ObjectKind.ORGANIZATION
            )
            actor = register_object(setup.objects, TENANT, "Maya", "maya", kind=ObjectKind.PERSON)
            register_object(setup.objects, TENANT, "Noor", "noor", kind=ObjectKind.PERSON)
            subject = register_object(
                setup.objects, TENANT, "Packing Line 2", "line2", kind=ObjectKind.SYSTEM
            )
            mapping = {
                "owner": str(owner.object_id),
                "actor": str(actor.object_id),
                "subject": str(subject.object_id),
            }
            app = host(connect, model, mapping)
            with connect() as c:
                assert c.execute(
                    "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                ).fetchone() == (0,)
            saved = app.goal_clarifications.submit_feedback(
                EMPLOYEE,
                HumanFeedbackRequest(
                    command_id="explain",
                    text=EXPLANATION,
                    owner_object_id=owner.object_id,
                    subject_object_ids=(subject.object_id,),
                    context="I want to explain how this work happens, including unwritten cues, choices and exceptions.",
                ),
                owner_object_ids=frozenset({owner.object_id}),
            )
            assert calls.budget.snapshot()["physical_calls"] == 0
            runner = SharedIdentityBatchRunner(app, model, SEMANTIC)
            report = EvidenceId(saved["evidence_id"])
            calls.phase = "first-explanation-intake"
            app.human_inquiries.ingest_report(LEARNER, report, runner=runner)
            calls.phase = "choose-inquiry"
            initial = app.human_inquiries.review_report(LEARNER, report)
            assert (
                initial.result.status == "completed"
                and initial.question_id
                and initial.investigation_id
            )
        card = app.human_inquiries.get_question(EMPLOYEE, initial.question_id)
        calls.phase = "colleague-before"
        _before_request, before, before_release = ask(app, "before")
        receipt.update(
            initial=initial.model_dump(mode="json"),
            question=card.model_dump(mode="json"),
            before=before.model_dump(mode="json"),
        )
        save(directory / "receipt.json", receipt)
        calls.phase = "independent-employee-simulation"
        employee = structured(
            model,
            "employee-reply",
            "You simulate Maya answering only from her private first-hand notes. The question was not supplied to you in advance. "
            "Answer its actual scope; correct a wrong premise, admit missing knowledge, and do not invent facts or approved policy. "
            "Do not force all notes into an irrelevant answer. This is a simulation, not a real employee.\n"
            + json.dumps({"question": card.question, "notes": PRIVATE_NOTES}),
            EmployeeReply,
        )
        receipt["employee"] = employee.model_dump(mode="json")
        reply = app.human_inquiries.submit_answer(
            EMPLOYEE,
            HumanAnswer(
                command_id="answer", question_id=initial.question_id, response_text=employee.answer
            ),
        )
        calls.phase = "reply-intake-and-reconsideration"
        updated = app.human_inquiries.process_answer(LEARNER, reply.evidence_id, runner=runner)
        assert (
            updated.result.status == "completed"
            and updated.investigation_id == initial.investigation_id
        )
        calls.phase = "colleague-after"
        _after_request, after, after_release = ask(app, "after")
        assert after.segments and any(s.citations for s in after.segments)
        receipt.update(
            reply=str(reply.evidence_id),
            updated=updated.model_dump(mode="json"),
            current=[
                i.model_dump(mode="json")
                for i in app.investigations.read_current(COLLEAGUE, (initial.investigation_id,))
            ],
            after=after.model_dump(mode="json"),
        )
        cold_input = directory / "cold-input.json"
        save(
            cold_input,
            {
                "database": name,
                "mapping": mapping,
                "report": str(report),
                "reply": str(reply.evidence_id),
                "releases": [
                    before_release.model_dump(mode="json"),
                    after_release.model_dump(mode="json"),
                ],
            },
        )
        replay = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--cold-input",
                str(cold_input.resolve()),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        (directory / "cold.log").write_text(replay.stdout + replay.stderr)
        assert replay.returncode == 0, replay.stdout + replay.stderr
        receipt["cold_replayed"] = True
        calls.phase = "independent-value-review"
        review = structured(
            model,
            "value-review",
            "Independently judge this synthetic experiment. You did not author its inquiry. "
            "Compare initial explanation, actual question, simulated reply and cited before/after accounts. "
            "Was the question useful and neutral? Did the reply reveal consequential knowledge absent initially? "
            "Is the actual saved understanding better supported, with scope and uncertainty preserved? "
            "Flag unsupported policy, causation, universal rules, execution or measured benefit. "
            "Do not reward counts, JSON or confident wording; a negative verdict is allowed. "
            "Distinguish simulated employee value from real employee elicitation.\n"
            + json.dumps({"initial_explanation": EXPLANATION, "observed": receipt}, default=str),
            Review,
        )
        receipt.update(
            evaluation=review.model_dump(mode="json"),
            cold_replayed=True,
            passed=True,
            semantic_value_passed=review.useful_inquiry and review.supported_gain,
        )
    except BaseException as error:
        receipt["failure"] = {"type": type(error).__name__, "message": str(error)}
        raise
    finally:
        receipt["usage"] = calls.budget.snapshot()
        receipt["elapsed_seconds"] = time.monotonic() - started
        save(
            directory / "allowance-closeout.json",
            {
                "closed": True,
                "used": receipt["usage"]["physical_calls"],
                "unused_retired": profile["calls"] - receipt["usage"]["physical_calls"],
                "old_allowances_and_pauses": "untouched",
            },
        )
        calls.close()
        save(directory / "receipt.json", receipt)
        if receipt.get("cold_replayed"):
            db.retire()
        else:
            save(
                directory / "retained-databases.json",
                {
                    "databases": db.owned,
                    "reason": "Retained for missing canonical/cold proof; no automatic resumption",
                },
            )
    return receipt


def evaluate_saved(directory, output, native, audit):
    """One separately authorized reviewer contact; no re-intake, reply or answer generation."""
    gate = Gate(native, audit)
    gate.check()
    if output.exists():
        raise PermissionError("Use a fresh evaluation receipt directory")
    record = json.loads((directory / "receipt.json").read_text())
    ancestor = Path(json.loads((directory / "authority.json").read_text())["continuation_of"])
    prior = json.loads((ancestor / "receipt.json").read_text())["usage"]
    current = record["usage"]
    if prior["physical_calls"] + current["physical_calls"] != 7 or any(
        u["in_flight_calls"] or u["unknown_input_calls"] for u in (prior, current)
    ):
        raise PermissionError("The study must contain exactly seven settled prior contacts")
    # Run the exact historical-reader proof in a fresh process with every model blocked.
    replay = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--cold-input",
            str((directory / "cold-input-v3.json").resolve()),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if replay.returncode:
        raise PermissionError("Saved reader proof failed: " + replay.stderr)
    output.mkdir(mode=0o700, parents=True)
    (output / "cold.log").write_text(replay.stdout + replay.stderr)
    profile = {
        **PROFILE,
        "calls": 1,
        "input_tokens": 100_000,
        "input_bytes": 1_000_000,
        "wall_seconds": 300,
    }
    save(
        output / "authority.json",
        {
            "profile": profile,
            "scope": "One final independent value review; total study contacts <= 8",
            "study": str(directory.resolve()),
            "native_proof": str(native.resolve()),
            "audit_proof": str(audit.resolve()),
        },
    )
    calls = BoundedCalls(output / "calls", gate, profile)
    calls.phase = "independent-value-review"
    model = ProductAskCliProvider(
        CodexCliConfig(model=PROFILE["model"], reasoning_effort=PROFILE["reasoning_effort"]),
        runner=calls.invoke,
        tool_runner=calls.invoke,
        stage_preflight=calls.stage_preflight,
    )
    result = {"passed": False, "cold_replayed": True}
    try:
        payload = {
            k: v
            for k, v in record.items()
            if k not in {"failure", "usage", "elapsed_seconds", "passed"}
        }
        review = structured(
            model,
            "value-review",
            "Independently judge this synthetic study. You did not author its question. Compare the original explanation, actual question, simulated employee reply, native current inquiry and cited before/after accounts. Was the question neutral and worthwhile? Did its answer add consequential knowledge absent initially, even if the original question remains partly unresolved? Is the saved understanding better supported with scope and uncertainty preserved? Flag unsupported policy, causation, universal rules or measured benefit. Do not reward counts, JSON or confidence; negative verdicts are allowed. This demonstrates simulated employee value, not real employee elicitation. Technical permission/reader recovery is separately proven and does not establish semantic quality.\n"
            + json.dumps({"initial_explanation": EXPLANATION, "observed": payload}, default=str),
            Review,
        )
        result.update(
            passed=True,
            evaluation=review.model_dump(mode="json"),
            semantic_value_passed=review.useful_inquiry and review.supported_gain,
        )
    finally:
        result["usage"] = calls.budget.snapshot()
        result["aggregate_physical_calls"] = (
            prior["physical_calls"] + current["physical_calls"] + result["usage"]["physical_calls"]
        )
        result["aggregate_input_tokens"] = (
            prior["input_tokens"] + current["input_tokens"] + result["usage"]["input_tokens"]
        )
        save(output / "receipt.json", result)
        save(
            output / "allowance-closeout.json",
            {
                "closed": True,
                "used": result["usage"]["physical_calls"],
                "unused_retired": 1 - result["usage"]["physical_calls"],
            },
        )
        calls.close()
    db = Database(output / "trial")
    db.owned = json.loads((directory / "trial/databases.json").read_text())
    db.retire()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--native-proof", type=Path)
    parser.add_argument("--audit-proof", type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--cold-input", type=Path)
    parser.add_argument(
        "--evaluate-saved",
        type=Path,
        help="Separately authorized final one-contact review of a cold-proven saved study",
    )
    parser.add_argument(
        "--recover-readings",
        type=Path,
        help="Provider-free issuance of saved read receipts from the exact acknowledged study outcomes",
    )
    parser.add_argument(
        "--continue-from",
        type=Path,
        help="Separately authorized continuation of the diagnosed stopped episode; fresh remaining allowance only",
    )
    args = parser.parse_args()
    if args.recover_readings:
        print(recover_readings(args.recover_readings))
        return
    if args.cold_input:
        cold(args.cold_input)
        return
    if not (args.authorize_live and args.output and args.native_proof and args.audit_proof):
        parser.error("Live requires explicit authorization, fresh output and native/audit proofs")
    result = (
        evaluate_saved(args.evaluate_saved, args.output, args.native_proof, args.audit_proof)
        if args.evaluate_saved
        else run(args.output, args.native_proof, args.audit_proof, args.continue_from)
    )
    print(
        json.dumps(
            {
                "passed": result["passed"],
                "semantic_value_passed": result.get("semantic_value_passed"),
                "usage": result["usage"],
            }
        )
    )
    return 0 if result.get("semantic_value_passed") else 2


if __name__ == "__main__":
    raise SystemExit(main())
