"""Shared signed staff journey. Private labels are read only by the independent reviewer."""

from __future__ import annotations

import csv
import io
import json
from copy import deepcopy
from datetime import UTC, datetime

from fyralis.connectors.operations.workflow_records import RecordCheck
from fyralis.execution import AskTurnIntent
from fyralis.execution.workflow_authoring import WorkflowApplicabilityReason, WorkflowSelection
from fyralis.foundation import FrozenClock
from fyralis.tools import ArtifactRef
from tests.support.staff_teaching_journey import (
    RecordTeachingModel,
    ReplyThenReadModel,
    ask,
    command,
    qualification_artifact,
    refresh,
)
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_checks import (
    independent_business_review,
    measured_rows,
    native_measures,
    primary_sources,
)


class NativeProposals:
    """A single scripted interpreter across all six provider-free mechanics runs."""

    record = None

    def interpret_ask_turn(self, *, message, context):
        route = "teach_workflow" if message.startswith("Teach") else "reuse_workflow"
        assert route in context["workflows"]
        return AskTurnIntent(route=route)

    def propose(self, request):
        return self.record.propose(request)

    def select(self, request):
        (candidate,) = request.candidates
        return WorkflowSelection(
            status="applicable",
            selection=candidate.method,
            reasons=(
                WorkflowApplicabilityReason(
                    method=candidate.method,
                    source_refs=candidate.source_refs,
                    reason="Mechanics fixture selected the single approved teaching trial.",
                ),
            ),
        )


def records(table):
    header, *rows = table
    return [dict(zip(header, row, strict=True)) for row in rows]


def check_from_refs(case, refs):
    # Used only by this labelled, provider-free reference proposal.
    spec = deepcopy(case["mechanics"])
    sources = []
    for op in primary_sources(case):
        source = list(refs.values())[op.pop("file")]
        sources.append({**op, "source": source.model_dump(mode="json")})
    return RecordCheck.model_validate_json(
        json.dumps(
            {**{k: spec[k] for k in ("operation", "comparison", "threshold")}, "sources": sources}
        )
    )


async def upload_set(host, importer, dataset, prefix):
    refs = {}
    for filename, table in dataset.items():
        payload = host.source_payload("company-records", prefix + "-" + filename, records(table))
        reply, _ = await importer(
            "POST", "/api/artifacts", payload.model_dump(mode="json"), status=201
        )
        refs[filename] = ArtifactRef.model_validate(reply["artifact"])
    return refs


def alternate(frame, originals, new, case_id, primary_report):
    """Fill new case inputs using the reviewed tool argument bindings."""
    changed = deepcopy(frame["values"])
    replacement = {ref.artifact_id: new[name] for name, ref in originals.items()}
    args = frame["draft"]["preparation"]["slot_arguments"]
    groups = {}
    output_id = None
    changed_reads = set()
    for arg in args:
        source = arg["source"]
        if source["kind"] != "slot":
            continue
        slot = source["slot"]
        tool = arg["target_tool"]["tool_id"]
        path = arg["argument_pointer"]
        value = changed.get(slot)
        if tool == "staff.question.send" and path == "/case_id" and slot != "work_id":
            changed[slot] = case_id
        if tool == "records.report" and path == "/output_id":
            if slot == "work_id":
                output_id = "work_id"
            elif value == primary_report.artifact_id:
                output_id = f"{case_id}-{primary_report.artifact_id}"
                changed[slot] = output_id
        if tool not in {
            "artifact.head",
            "artifact.preview",
            "table.inspect",
            "records.check",
            "records.measure",
            "records.report",
            "records.verify",
        }:
            continue
        prefix, _, field = path.rpartition("/")
        groups.setdefault((arg["target_step"], prefix), {})[field] = slot
        # Some issued schemas pin the entire source through a single typed input.
        if field in {"source", "reference_json"} and isinstance(value, (str, dict)):
            original = value
            if isinstance(original, str):
                try:
                    original = json.loads(original)
                except ValueError:
                    continue
            if isinstance(original, dict) and original.get("artifact_id") in replacement:
                ref = replacement[original["artifact_id"]]
                changed[slot] = (
                    ref.model_dump_json() if isinstance(value, str) else ref.model_dump(mode="json")
                )
                changed_reads.add(slot)
    for fields in groups.values():
        id_slot = fields.get("artifact_id")
        old = frame["values"].get(id_slot)
        if not isinstance(old, str) or old not in replacement:
            continue
        ref = replacement[old]
        for field, slot in fields.items():
            if field in {"revision", "expected_revision"}:
                changed[slot] = ref.logical_revision
            elif field in type(ref).model_fields and not isinstance(changed.get(slot), dict):
                changed[slot] = getattr(ref, field)
        changed_reads.add(id_slot)
    if not changed_reads:
        raise AssertionError(
            "The method's reviewed read inputs cannot select another source record"
        )
    if output_id is None:
        raise AssertionError("The reviewed report output cannot be scoped to the independent run")
    return changed, output_id


NATIVE_QUESTIONS = {
    "collections": {"sales": "What amount and dates has the dealer promised? Explain any delay."},
    "orders": {
        "sales": "Forward the dealer's original order and confirm its destination and date.",
        "finance": "What quantity can Finance clear under the dealer's present credit limit?",
    },
    "lost_sales": {
        "sales": "What did the outlet report about the decline and competitors' terms?",
        "commercial": "What follow-up does Commercial approve, and which terms stay in force?",
    },
    "dispatch": {
        "dispatch": "What does the carrier report about the missing bags? Include signed evidence.",
        "receiving": "What additional quantity can Receiving sign for? Which bags are disputed?",
    },
    "management": {
        "finance": "Confirm both bills and the electricity tariff for each period.",
        "production": "Confirm the posted production tonnes for both billing periods.",
        "engineering": "What might explain the intensity change, and is there a signed test?",
    },
    "daily": {"stores": "Where may the missing stock have gone, and is the transfer signed?"},
}

REPORT_INSTRUCTIONS = {
    "collections": (
        "Save the remaining balance on each original invoice as the review report. "
        "Apply the age and minimum balance criteria when opening monitored cases."
    ),
    "orders": (
        "Save original demand less signed acceptance as the review report. "
        "Also measure arrivals separately. Ask Sales for the original message and missing details "
        "before asking Finance for credit clearance."
    ),
    "lost_sales": (
        "Save the investigation floor minus the latest comparable month as the review report. "
        "The floor is the complete six-month comparable average reduced by the taught percentage. "
        "Also measure the full decline from the average and later posted contribution, multiplying "
        "each posting's tonnes by its own margin per tonne. Ask Sales before Commercial. "
        "For follow-up compare later cumulative posted volume with the investigation floor."
    ),
    "dispatch": (
        "Save shipped less signed accepted bags as the review report. Also measure unloading "
        "separately. Ask Dispatch for the account and Receiving for the signed evidence."
    ),
    "management": (
        "Save current electricity per posted tonne as the review report. Also calculate prior "
        "intensity, the change in billed amount, the tariff effect at current consumption and "
        "the remaining effect. Ask Finance and Production first, then Engineering."
    ),
    "daily": "Save reconstructed closing stock less counted stock as the review report.",
}


async def run_case(connect, directory, case, live, progress):
    fake = NativeProposals()
    clock = FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC))
    if live:
        live.state.case = case["id"]
    host = mount_staff_workflow_host(
        connect,
        directory,
        clock=clock,
        ask_model=live.ask if live else fake,
        work_model=live.work if live else ReplyThenReadModel(),
        author_model=live.author if live else fake,
        sources=("company-records",),
        staff=tuple(case["staff"]),
    )
    p = host.principals[host.owner]
    owner = await host.session(host.owner)
    importer = await host.session(IMPORTER)
    recipients = {name: await host.session(name) for name in case["staff"]}
    work = host.work
    company = str(host.policies[host.owner].capability_provider_object_id)
    listing, _ = await owner("GET", "/api/capabilities?provider_object_id=" + company)
    assert not listing["items"], "A fresh staff trial unexpectedly has published methods"
    originals = await upload_set(host, importer, case["examples"], "sample")
    if not live:
        rule = check_from_refs(case, originals)
        questions = NATIVE_QUESTIONS[case["id"]]
        assert tuple(questions) == tuple(case["business_checks"]["required_roles"])
        fake.record = RecordTeachingModel(
            "Reviewed " + case["id"],
            questions[case["expected"]["recipient"]],
            case["expected"]["recipient"],
            rule,
            staff_questions=questions,
            measures=native_measures(case, originals),
        )
    progress("signed_ask")
    frame = await ask(owner, case["teach"], request_id="teach-1", thread_id="teaching")
    assert frame["instruction"] == case["teach"] and not frame.get("method")
    correction = (
        case["correction"] + " " + REPORT_INSTRUCTIONS[case["id"]] + " "
        "In the review CSV leave positive values open for review and use a nonpositive "
        "comparison for the met status. Keep the monitored opening and settlement rules separate."
    )
    frame = await command(
        owner,
        frame,
        "revise_method",
        command_id="teacher-clarification",
        message=correction,
        artifacts=[r.model_dump(mode="json") for r in originals.values()],
    )
    progress("draft_and_review")
    frame = await command(owner, frame, "advance", command_id="propose")
    if frame["phase"] == "needs_input":
        frame = await command(
            owner,
            frame,
            "answer",
            command_id="answer",
            message=(
                "Use the attached records in company-records. Send the question to the responsible "
                "staff member. Save the CSV report in workflow-reports using the Work ID. "
                + correction
            ),
            artifacts=[r.model_dump(mode="json") for r in originals.values()],
        )
        frame = await command(owner, frame, "advance", command_id="correct-proposal")
    assert frame["phase"] == "review", (frame["phase"], frame.get("message"), frame.get("feedback"))
    pending, _ = await owner("GET", "/api/capabilities?provider_object_id=" + company)
    assert not pending["items"] and not frame.get("trial_work_id"), frame
    frame = await command(
        owner, frame, "approve_trial", command_id="approve", values=frame["values"]
    )
    aid = frame["authoring_id"]
    primary_id = frame["trial_work_id"]

    async def execute(
        work_id, replies, current_sources, on_reply=None, *, method=None, check_authority=False
    ):
        delivered = {}
        denied = False
        current = work.work.read_saved(p, work_id)
        for _ in range(32):
            if current.status == "completed":
                break
            assert current.status not in ("cancelled", "failed", "blocked", "needs_attention"), (
                current.status,
                current.messages,
            )
            if current.status == "waiting":
                work.staff_question_intake.poll(p, work_id)
            current = work.work.tick(p, work_id)
            if current.status != "waiting":
                continue
            questions = [
                json.loads(r.data_json)
                for r in current.results
                if r.tool.tool_id == "staff.question.send" and r.status == "completed"
            ]
            pending_roles = {q["recipient"] for q in questions if q["native_id"] not in delivered}
            for name in pending_roles:
                device = recipients[name]
                inbox, _ = await device("GET", "/api/work/staff-questions")
                ids = {q["native_id"] for q in questions if q["recipient"] == name}
                for q in inbox["questions"]:
                    qid = q["question_id"]
                    if qid not in ids or qid in delivered:
                        continue
                    messages = [msg for role, msg in replies if role == name]
                    assert messages, (
                        "Work addressed a recipient who has no response for this case: " + name
                    )
                    if check_authority and not denied:
                        _, other = next(
                            (actor, session)
                            for actor, session in recipients.items()
                            if actor != name
                        )
                        rejection, _ = await other(
                            "POST",
                            "/api/work/staff-questions/" + qid,
                            {"message_id": "wrong-actor", "text": "This sender is not addressed."},
                            status=403,
                        )
                        assert rejection["error"] == "staff_question_unavailable"
                        denied = True
                    accepted = []
                    for i, text in enumerate(messages):
                        receipt, _ = await device(
                            "POST",
                            "/api/work/staff-questions/" + qid,
                            {"message_id": qid[:16] + "-" + str(i), "text": text},
                        )
                        assert receipt["reply"]["text"] == text
                        accepted.append(receipt["reply"])
                        if on_reply is not None:
                            await on_reply(q, receipt["reply"])
                    delivered[qid] = {**q, "replies": accepted}
        assert current.status == "completed", (current.status, str(current.messages)[:600])
        if method:
            assert (
                current.request.capability_id,
                current.request.capability_version,
                current.request.execution_binding_version,
            ) == (
                method["capability_id"],
                method["capability_version"],
                method["binding_version"],
            )
        issued = [
            r
            for r in current.results
            if r.status == "completed" and r.command_id not in current.invalidated_commands
        ]
        read = [json.loads(r.data_json) for r in issued if r.tool.tool_id == "staff.question.read"]
        assert read and delivered, "Verified execution must read the signed staff reply"
        sends = {
            json.loads(r.data_json)["native_id"]: json.loads(r.data_json)
            for r in issued
            if r.tool.tool_id == "staff.question.send"
        }
        events = [
            json.loads(v.content_json) for v in current.inputs if v.key.startswith("staff-reply:")
        ]
        assert set(sends) == set(delivered) == {r["question_id"] for r in read}
        (report_i,) = [i for i, r in enumerate(issued) if r.tool.tool_id == "records.report"]
        assert all(r.tool.tool_id != "staff.question.read" for r in issued[report_i:]), (
            "An addressed role's response was read after report issuance"
        )
        for qid, inbox in delivered.items():
            (recorded,) = [r for r in read if r["question_id"] == qid]
            assert (recorded["recipient"], recorded["case_id"]) == (
                inbox["recipient"],
                inbox["case_id"],
            )
            assert sends[qid]["recipient"] == inbox["recipient"]
            assert recorded["replies"] == inbox["replies"]
            assert any(
                e["question_id"] == qid
                and e["recipient"] == inbox["recipient"]
                and e["message_id"] in {r["message_id"] for r in inbox["replies"]}
                for e in events
            ), events
        verified = [json.loads(r.data_json) for r in issued if r.tool.tool_id == "records.verify"]
        assert verified and all(v["valid"] for v in verified), "No current source-verified report"
        (report,) = (
            json.loads(r.data_json)["artifacts"][0]
            for r in issued
            if r.tool.tool_id == "records.report"
        )
        ref = ArtifactRef.model_validate(report)
        provenance = work.artifacts.manifest(p, ref).sources
        assert provenance and set(provenance) <= set(current_sources.values()), provenance
        assert all(a.evidence_id and a.payload_digest for a in provenance), provenance
        measures = [json.loads(r.data_json) for r in issued if r.tool.tool_id == "records.measure"]
        return work.artifacts.read(p, ref).decode(), delivered, ref, measures

    progress("primary_signed_whatsapp_and_report")
    generic_replies = [(r, "I checked the sample records for this trial.") for r in recipients]
    a, _, primary_report, _ = await execute(primary_id, generic_replies, originals)
    assert list(csv.reader(io.StringIO(a))) == list(
        csv.reader(io.StringIO(case["mechanics"]["initial_report"]))
    ), a
    progress("independent_case")
    frame = await refresh(owner, frame)
    b = await upload_set(host, importer, case["second_example"], "independent")
    cmd = "qualify-independent"
    values, output_id = alternate(frame, originals, b, "independent", primary_report)
    expected_artifact = qualification_artifact(frame, cmd, case["mechanics"]["independent_report"])
    if output_id != "work_id":
        expected_artifact["artifact_id"] = output_id
    frame = await command(
        owner,
        frame,
        "qualify_case",
        command_id=cmd,
        values=values,
        expected_artifacts=[expected_artifact],
    )
    independent_id = frame["qualification_trial_id"]
    independent_csv, _, independent_report, _ = await execute(independent_id, generic_replies, b)
    assert list(csv.reader(io.StringIO(independent_csv))) == list(
        csv.reader(io.StringIO(case["mechanics"]["independent_report"]))
    )
    assert independent_report != primary_report
    frame = await refresh(owner, frame)
    frame = await command(
        owner,
        frame,
        "save_method",
        command_id="save",
        scope=frame["draft"]["limits"]["scope"],
        trial_work_id=primary_id,
    )
    if frame["phase"] == "verification":
        frame = await command(owner, frame, "advance", command_id="publish")
    assert frame["phase"] == "reusable", (frame["phase"], frame.get("message"))
    progress("fresh_ask_reuse")
    fresh = await upload_set(host, importer, case["fresh"], "fresh")
    use = await ask(owner, case["reuse"], request_id="fresh-run", thread_id="new-shift")
    use = await command(owner, use, "advance", command_id="select")
    assert use.get("method") == frame["method"], "Reuse did not select the exact approved method"
    if not use.get("trial_work_id"):
        use = await command(
            owner,
            use,
            "revise_case",
            command_id="fresh-inputs",
            message="Use the new records and contact the responsible staff.",
            values=alternate(frame, originals, fresh, "fresh", primary_report)[0],
            artifacts=[r.model_dump(mode="json") for r in fresh.values()],
        )
    if not use.get("trial_work_id"):
        use = await command(owner, use, "advance", command_id="apply-inputs")
    fresh_id = use["trial_work_id"]
    csv_body, delivered, ref, fresh_measures = await execute(
        fresh_id,
        case["replies"],
        fresh,
        method=frame["method"],
        check_authority=True,
    )
    reopened, _ = await owner("GET", "/api/work/" + fresh_id)
    assert reopened["work"]["status"] == "completed"
    assert reopened["work"]["request"]["command_id"] == fresh_id
    result = list(csv.DictReader(io.StringIO(csv_body)))
    key = case["expected"]["key"]
    match = [r for r in result if all(r["key_" + str(i + 1)] == k for i, k in enumerate(key))]
    assert len(match) == 1 and match[0]["value"] == case["mechanics"]["fresh_value"], result
    progress("activation_and_reconciliation")
    from tests.support.staff_workflow_qualification_monitor import monitor

    sid, checkpoints, sent, reports, activation_measures, latest = await monitor(
        host,
        importer,
        case,
        live,
        frame,
        fresh,
        execute,
        clock,
        originals,
    )
    measures = measured_rows(activation_measures, key, fresh)
    assert measures == measured_rows(fresh_measures, key, fresh), (
        "Fresh Ask and activation issued different measurements"
    )
    revision_measures = []
    if case["id"] == "lost_sales":
        # Read the final originals with the saved method without reopening a settled case.
        measure_work_id = "recheck-later-trading"
        latest_values, _ = alternate(frame, originals, latest, measure_work_id, primary_report)
        latest_values.pop("work_id", None)
        prepared, _ = await owner(
            "POST",
            "/api/work/prepare",
            {
                "command_id": measure_work_id,
                "selection": frame["method"],
                "values": latest_values,
                "instruction": case["reuse"],
                "outcome": frame["draft"]["outcome"]["description"],
                "context": {"kind": "ask", "question_run_id": measure_work_id},
            },
            status=202,
        )
        assert prepared.get("work", {}).get("request", {}).get("command_id") == measure_work_id, (
            prepared
        )
        _, _, _, rerun = await execute(
            measure_work_id, case["replies"], latest, method=frame["method"]
        )
        revision_measures = measured_rows(rerun, key, latest)
    observed, facts, missing = independent_business_review(
        case, checkpoints, sent, measures, revision_measures
    )
    return {
        "authoring_id": aid,
        "method_id": frame["method"]["capability_id"],
        "trial_work_id": primary_id,
        "independent_work_id": independent_id,
        "fresh_work_id": fresh_id,
        "question_id": next(iter(delivered)),
        "verified_report": ref.model_dump(mode="json"),
        "verified_trial_report": primary_report.model_dump(mode="json"),
        "verified_independent_report": independent_report.model_dump(mode="json"),
        "subscription_id": sid,
        "missing_business_evidence": missing,
        "business_observations": observed,
        "business_facts": facts,
        "measurements": measures,
        "revised_measurements": revision_measures,
        "questions": sent,
        "reviewed_staff_reports": reports,
        "checkpoints": checkpoints,
    }
