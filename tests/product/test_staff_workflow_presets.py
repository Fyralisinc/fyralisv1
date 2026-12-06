"""Native signed journeys for the six installed Jagadamba staff procedures."""

import asyncio
import csv
import io
import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.foundation import FrozenClock
from fyralis.product.staff_cases import StaffCasePreview
from fyralis.product.workflow_workspace import WorkflowWorkspaceDetail
from fyralis.tools import ArtifactRef
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_checks import measured_rows
from tests.support.staff_workflow_qualification_journey import records, upload_set

_CORPUS = Path(__file__).parents[1] / "fixtures/staff_taught_workflows/six_cases.json"
_CASES = {case["id"]: case for case in json.loads(_CORPUS.read_text())}
_COMMANDS = {
    "collections": "Start collections",
    "orders": "Start orders",
    "lost_sales": "Start lost sales",
    "dispatch": "Start dispatch",
    "management": "Start management",
    "daily": "Start daily reconciliation",
}


class NoModel:
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def fail(*args, **kwargs):
            pytest.fail(f"The installed procedure called a model: {name}")

        return fail


async def _start(request, name, *, request_id="start-case", status=(200, 202)):
    command = _COMMANDS[name]
    body, _ = await request(
        "POST",
        "/api/ask",
        {"mode": "auto", "question": command, "message_text": command, "request_id": request_id},
        status=status,
    )
    for _ in range(20):
        if body.get("status") not in {"pending", "running"}:
            break
        await asyncio.sleep(0.05)
        body, _ = await request("GET", "/api/ask/" + body["conversation_id"], status=(200, 202))
    return body


async def _run_work(
    host, owner, staff, work_id, path, case, originals, method, *, first_reply_already_saved=False
):
    principal = host.principals[host.owner]
    installation = host.work
    inbox_path = (
        "/api/work/web-staff-questions"
        if host.mailbox.channel == "web"
        else "/api/work/staff-questions"
    )
    delivered = {}
    review_by_reply = {
        tuple(case["replies"][review["reply_index"]]): review for review in case.get("reviews", [])
    }

    for _ in range(32):
        current = installation.work.tick(principal, work_id)
        if current.status == "completed":
            break
        assert current.status in {"queued", "running", "waiting"}, current.messages
        if current.status != "waiting":
            continue
        sends = [
            json.loads(result.data_json)
            for result in current.results
            if result.tool.tool_id == "staff.question.send" and result.status == "completed"
        ]
        (question,) = [item for item in sends if item["native_id"] not in delivered]
        role, question_id = question["recipient"], question["native_id"]
        inbox, _ = await staff[role]("GET", inbox_path)
        assert any(item["question_id"] == question_id for item in inbox["questions"]), inbox
        if not delivered:
            other = next(device for employee, device in staff.items() if employee != role)
            denied, _ = await other(
                "POST",
                inbox_path + "/" + question_id,
                {"message_id": "wrong-actor", "text": "I cannot reply for this employee."},
                status=403,
            )
            assert denied["error"] == "staff_question_unavailable"
            if not first_reply_already_saved:
                installation.staff_question_intake.poll(principal, work_id)
                assert installation.work.tick(principal, work_id).status == "waiting"
        replies = [text for recipient, text in case["replies"] if recipient == role]
        assert replies
        delivered[question_id] = []
        for i, reply in enumerate(replies):
            receipt, _ = await staff[role](
                "POST",
                inbox_path + "/" + question_id,
                {"message_id": f"{question_id[:16]}-{i}", "text": reply},
            )
            assert receipt["reply"]["text"] == reply
            delivered[question_id].append(receipt["reply"])
            review = review_by_reply.get((role, reply))
            if review:
                commitments = [
                    {
                        "commitment_id": "second" if i == 0 else "first",
                        "amount": review["amount"],
                        "due_at": review["due_at"],
                    }
                ]
                if i == 0:
                    commitments.append(
                        {
                            "commitment_id": "first",
                            "amount": case["reviews"][1]["amount"],
                            "due_at": "2026-12-08T09:00:00Z",
                        }
                    )
                recorded, _ = await owner(
                    "POST",
                    path + "/reply-review",
                    {
                        "question_id": question_id,
                        "message_id": receipt["reply"]["message_id"],
                        "reason": review["reason"],
                        "installments": commitments,
                    },
                )
                assert any(report["text"] == reply for report in recorded["case"]["reports"])
        installation.staff_question_intake.poll(principal, work_id)

    assert current.status == "completed", (current.status, current.messages)
    visible, _ = await owner("GET", "/api/work/" + work_id)
    assert visible["work"]["status"] == "completed" and not current.model_calls
    assert current.request.capability_id == method["capability_id"]
    assert current.request.capability_version == method["capability_version"]
    assert current.request.execution_binding_version == method["binding_version"]
    issued = [
        (item.tool.tool_id, json.loads(item.data_json))
        for item in current.results
        if item.status == "completed" and item.command_id not in current.invalidated_commands
    ]
    reads = [body for tool, body in issued if tool == "staff.question.read"]
    assert [body["recipient"] for body in reads] == case["business_checks"]["required_roles"]
    assert {body["question_id"]: body["replies"] for body in reads} == delivered
    questions, _ = await owner("GET", path + "/questions")
    assert {item["question_id"]: item["replies"] for item in questions["questions"]} == delivered
    assert issued[-2][0] == "records.report"
    assert issued[-1][0] == "records.verify" and issued[-1][1]["valid"]
    report = ArtifactRef.model_validate(issued[-2][1]["artifacts"][0])
    provenance = installation.artifacts.manifest(principal, report).sources
    assert provenance and set(provenance) <= set(originals.values())
    assert all(item.evidence_id and item.payload_digest for item in provenance)
    saved, _ = await owner(
        "GET",
        f"/api/artifacts/{report.resource_id}/{report.artifact_id}?revision={report.logical_revision}",
    )
    rows = csv.DictReader(io.StringIO(saved["preview"]["text"]))
    key = case["expected"]["key"]
    (row,) = [
        row for row in rows if all(row[f"key_{i}"] == value for i, value in enumerate(key, 1))
    ]
    assert Decimal(row["value"]) == Decimal(case["mechanics"]["fresh_value"])
    measurements = measured_rows(
        [body for tool, body in issued if tool == "records.measure"], key, originals
    )
    return visible["work"]["request"], measurements


async def _case_snapshot(host, owner, path, case, originals):
    host.work.staff_cases.poll(host.principals[host.owner])
    response, _ = await owner("GET", path)
    (row,) = [row for row in response["cases"] if row["key"] == case["expected"]["key"]]
    assert {ArtifactRef.model_validate(ref) for ref in row["sources"]} == set(originals.values())
    assert all(row["settlement"]["source_rows"])
    unwanted = set(case["expected"].get("unmatched", []))
    assert not any(
        unwanted.intersection(item["key"]) for item in response["cases"] if item["status"] == "open"
    )
    return row


async def _sales_workspace_record(workspace, path, case_id, *, later, status):
    body, _ = await workspace("GET", path)
    detail = WorkflowWorkspaceDetail.model_validate_json(json.dumps(body))
    assert detail.coverage == "current"
    record = detail.selected_record
    assert record is not None and record.native_case_id == case_id and record.status == status
    cells = {cell.id: cell for cell in record.cells}
    floor = cells["recovery_threshold"]
    assert (floor.label, floor.value, floor.unit) == (
        "Recovery floor (75% of baseline)",
        "63",
        "tonnes",
    )
    assert cells["baseline_volume"].value == "84"
    assert cells["review_volume"].value == "51"
    assert cells["volume_decline"].value == "33"
    assert cells["later_posted"].value == later
    assert detail.selected_case is not None
    native = {measure.label: measure.value for measure in detail.selected_case.measures}
    assert native["Sales volume gap to the recovery threshold (tonnes)"] == "12"
    assert Decimal(native["Later posted volume gap to the recovery threshold (tonnes)"]) == (
        Decimal(63) - Decimal(later)
    )
    history = next(
        ref for ref in record.source_refs if ref.artifact_id == "fresh-outlet-months.csv"
    )
    assert history.logical_revision == 1 and history.evidence_id
    assert history.row_numbers == tuple(range(2, 9))


@pytest.mark.parametrize("name", _COMMANDS)
def test_installed_staff_workflow_uses_signed_review_and_current_evidence(
    name,
    postgres_database_url,
    tmp_path,
    caplog,
    monkeypatch,
):
    caplog.set_level("INFO", logger="fyralis.app.staff_cases")

    async def journey(connect):
        case = _CASES[name]
        clock = FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC))
        sentinel = NoModel()
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=clock,
            ask_model=sentinel,
            work_model=sentinel,
            author_model=sentinel,
            sources=("company-records",),
            staff=tuple(case["staff"]),
            staff_workflow_presets={
                name: StaffPresetInputs.model_validate(
                    {
                        "sources": {
                            filename: {
                                "resource_id": "company-records",
                                "artifact_id": "fresh-" + filename,
                            }
                            for filename in case["fresh"]
                        },
                        "staff": {role: role for role in case["business_checks"]["required_roles"]},
                    }
                )
            },
        )
        owner = await host.session(host.owner)
        importer = await host.session(IMPORTER)
        staff = {role: await host.session(role) for role in case["staff"]}
        if name == "daily":
            missing = await _start(owner, name, request_id="missing-original", status=422)
            assert missing["error"] == "staff_case_preview_needs_correction" and missing["message"]
        originals = await upload_set(host, importer, case["fresh"], "fresh")
        preview_body = await _start(owner, name)
        assert preview_body.get("staff_case_preview"), preview_body
        preview = preview_body["staff_case_preview"]
        review = StaffCasePreview.model_validate_json(json.dumps(preview))
        assert review.method.capability_id == "jagadamba-staff:" + name
        reopened, _ = await owner("GET", "/api/ask/" + preview_body["conversation_id"])
        assert reopened["staff_case_preview"] == preview
        plan_path = "/api/work/staff-cases"
        confirm = {"token": preview["token"]}
        host.work.staff_cases.poll(host.principals[host.owner])
        before, _ = await owner("GET", plan_path)
        assert not before["subscription_ids"]
        work, _ = await owner("GET", "/api/work")
        assert not work["items"]
        for employee in staff.values():
            inbox, _ = await employee("GET", "/api/work/staff-questions")
            assert not inbox["questions"]
        if name == "collections":
            await next(iter(staff.values()))("POST", plan_path + "/confirm", confirm, status=403)
            _, _ = await owner(
                "POST",
                "/api/work/prepare",
                {
                    "command_id": "staff-case:unissued:1",
                    "selection": preview["method"],
                    "values": {},
                    "instruction": "Run without confirmation",
                    "outcome": "Run without confirmation",
                    "context": {"kind": "ask", "question_run_id": "staff-case:unissued:1"},
                },
                status=403,
            )
        accepted, _ = await owner("POST", plan_path + "/confirm", confirm)
        assert accepted["method"] == preview["method"]
        sid = accepted["subscription_id"]
        assert sid == preview["token"]
        replay, _ = await owner("POST", plan_path + "/confirm", confirm)
        assert replay == accepted
        path = plan_path + "/" + sid
        monitor_path = plan_path + "/workspace/monitor/" + sid
        if name == "collections":
            legacy = owner
            owner = await host.session(host.owner, shaurya_workspace=True)
            monitor, _ = await owner("GET", monitor_path)
            assert monitor["state"] == "unknown" and monitor["last_checked_at"] is None
            assert monitor["settings"]["method"] == accepted["method"]
            assert monitor["settings"]["run_now_available"] is False
            assert monitor["settings"]["next_check_at"] is None
            await legacy("GET", monitor_path, status=404)
            pause = {"action": "pause", "command_id": "pause-before-scan", "expected_revision": 0}
            await legacy("POST", monitor_path, pause, status=404)
            other = await host.session(case["staff"][0], shaurya_workspace=True)
            await other("GET", monitor_path, status=403)
            await other("POST", monitor_path, pause, status=403)
            await owner("POST", monitor_path, {**pause, "action": "run_now"}, status=422)
            paused, _ = await owner("POST", monitor_path, pause)
            assert paused["state"] == "paused" and paused["available_actions"] == ["resume"]
            assert paused["receipt"]["revision"] == 1
            # Open the same installation with a freshly composed native service.
            host = mount_staff_workflow_host(
                connect,
                tmp_path,
                clock=clock,
                ask_model=sentinel,
                work_model=sentinel,
                author_model=sentinel,
                sources=host.sources,
                staff=tuple(case["staff"]),
                staff_workflow_presets=host.work.staff_workflow_presets,
            )
            owner = await host.session(host.owner, shaurya_workspace=True)
            staff = {role: await host.session(role) for role in case["staff"]}
            importer = await host.session(IMPORTER)
            host.work.staff_cases.poll(host.principals[host.owner])
            assert (await owner("GET", path))[0]["cases"] == []
            assert (await owner("GET", "/api/work"))[0]["items"] == []
            assert (await owner("POST", monitor_path, pause))[0] == paused
            await owner(
                "POST",
                monitor_path,
                {**pause, "action": "resume", "expected_revision": 1},
                status=409,
            )
            resume = {
                "action": "resume",
                "command_id": "resume-before-scan",
                "expected_revision": 0,
            }
            await owner("POST", monitor_path, resume, status=409)
            resumed, _ = await owner("POST", monitor_path, {**resume, "expected_revision": 1})
            assert resumed["receipt"]["revision"] == 2
            assert (await owner("POST", monitor_path, pause))[0]["state"] == "unknown"
            assert (await owner("GET", path))[0]["cases"] == []

            service, principal = host.work.staff_cases, host.principals[host.owner]
            service._reserve(principal, sid)
            (reservation,) = (
                item.pending
                for item in service.cases(principal, sid)
                if item.key == tuple(case["expected"]["key"])
            )
            assert reservation is not None

            def interrupt_acknowledgment(*_):
                raise RuntimeError("interrupted after native Work committed")

            with monkeypatch.context() as fault:
                fault.setattr(service, "_save", interrupt_acknowledgment)
                with pytest.raises(RuntimeError, match="interrupted after native Work committed"):
                    service._issue(principal, sid, reservation)
            assert host.work.work.read_saved(principal, reservation.command_id).status == "queued"
            assert not next(
                item.work_ids
                for item in service.cases(principal, sid)
                if item.case_id == reservation.command_id.rsplit(":", 1)[0]
            )
            monitor, _ = await owner("GET", monitor_path)
            assert monitor["state"] == "active"
            assert monitor["last_successful_input_at"] == monitor["last_checked_at"]
            await owner(
                "POST",
                monitor_path,
                {
                    "action": "pause",
                    "command_id": "pause-with-existing-work",
                    "expected_revision": 2,
                },
            )
        first = await _case_snapshot(host, owner, path, case, originals)
        assert first["status"] == "open" and first["work_ids"], first
        assert Decimal(first["value"]) == Decimal(
            case["mechanics"].get("monitored_values", [case["mechanics"]["fresh_value"]])[0]
        )
        if name == "lost_sales":
            workspace = await host.session(host.owner, shaurya_workspace=True)
            sales_base = plan_path + "/workspace/lost_sales"
            sales_path = f"{sales_base}?subscription_id={sid}&case_id={first['case_id']}"
            employee = await host.session(case["staff"][0], shaurya_workspace=True)
            await employee("GET", sales_path, status=403)
            await _sales_workspace_record(
                workspace, sales_path, first["case_id"], later="0", status="decline"
            )
        key_path = path + "/" + first["case_id"]
        if name == "collections":
            assert first["work_ids"] == [reservation.command_id]
            assert len((await owner("GET", "/api/work"))[0]["items"]) == 1
        request, measurements = await _run_work(
            host,
            owner,
            staff,
            first["work_ids"][-1],
            key_path,
            case,
            originals,
            preview["method"],
        )
        if name == "collections":
            control, _ = await owner(
                "POST",
                monitor_path,
                {
                    "action": "resume",
                    "command_id": "resume-with-existing-work",
                    "expected_revision": 3,
                },
            )
            assert [caused["action"] for caused in control["activity"]] == [
                "resume",
                "pause",
                "resume",
                "pause",
            ]
            await owner(
                "POST", "/api/work", {**request, "command_id": "staff-case:forged:1"}, status=403
            )
            reported = await _case_snapshot(host, owner, path, case, originals)
            assert sorted(
                (item["due_at"][:10], item["posted"]) for item in reported["commitments"]
            ) == [(due, "0") for due in case["expected"]["due"]]
        elif name in {"orders", "dispatch", "lost_sales", "management"}:
            expected = case["expected"]
            wanted = {
                "orders": ("arrived_initial",),
                "dispatch": ("arrived",),
                "lost_sales": ("decline",),
                "management": (
                    "prior_intensity",
                    "spend_change",
                    "tariff_effect_at_current_use",
                    "remaining_bill_effect",
                ),
            }[name]
            assert {Decimal(expected[key]) for key in wanted} <= {
                Decimal(row["row"]["value"]) for row in measurements
            }
            observed = await _case_snapshot(host, owner, path, case, originals)
            assert observed["status"] == "open"

        dataset = deepcopy(case["fresh"])
        for i, (filename, movement) in enumerate(case["revisions"], 1):
            dataset[filename].append(movement)
            previous = originals[filename]
            payload = host.source_payload(
                previous.resource_id,
                previous.artifact_id,
                records(dataset[filename]),
                previous.logical_revision,
            )
            posted, _ = await importer(
                "POST", "/api/artifacts", payload.model_dump(mode="json"), status=201
            )
            originals[filename] = ArtifactRef.model_validate(posted["artifact"])
            assert originals[filename].logical_revision == previous.logical_revision + 1
            updated = await _case_snapshot(host, owner, path, case, originals)
            assert updated["case_id"] == first["case_id"]
            expected_value = (
                case["mechanics"]["monitored_values"][i]
                if name == "lost_sales"
                else case["expected"]["after_first" if i == 1 else "after_second"]
            )
            assert Decimal(updated["value"]) == Decimal(expected_value)
            want = "verified" if i == 2 and name in {"dispatch", "daily", "lost_sales"} else "open"
            assert updated["status"] == want
            assert await _case_snapshot(host, owner, path, case, originals) == updated
            if name == "lost_sales":
                await _sales_workspace_record(
                    workspace,
                    sales_path,
                    updated["case_id"],
                    later=updated["settlement"]["operands"][1],
                    status="recovered" if want == "verified" else "decline",
                )
            if name in {"orders", "dispatch"}:
                physical = case["mechanics"]["physical_history"][i]
                demand, released, accepted = map(Decimal, updated["settlement"]["operands"])
                amounts = [demand, released, accepted, released - accepted, demand - released]
                assert amounts == list(map(Decimal, physical[:5]))
                assert Decimal(updated["value"]) == demand - accepted
            if name == "lost_sales" and i == len(case["revisions"]):
                assert Decimal(updated["settlement"]["operands"][1]) == Decimal(
                    case["expected"]["after_second"]
                )
                (contribution,) = [
                    entry
                    for entry in updated["measurements"]
                    if Decimal(entry["row"]["value"]) == Decimal(case["expected"]["contribution"])
                ]
                assert [ArtifactRef.model_validate(ref) for ref in contribution["sources"]] == [
                    originals["later-trading.csv"]
                ]
                assert all(contribution["row"]["source_rows"])

        if name == "collections":
            clock._instant = datetime(2026, 12, 9, 10, tzinfo=UTC)
            after = await _case_snapshot(host, owner, path, case, originals)
            assert sorted(
                (item["due_at"][:10], item["posted"], item["status"])
                for item in after["commitments"]
            ) == [
                ("2026-12-09", "25000", "missed"),
                ("2026-12-15", "0", "pending"),
            ]
            before_failure, _ = await owner("GET", monitor_path)
            filename = next(iter(dataset))
            source = originals[filename]
            clock._instant += timedelta(minutes=1)
            invalid = host.source(
                source.resource_id, source.artifact_id, [{"unmapped": 1}], source.logical_revision
            )
            service.poll(principal)
            failed, _ = await owner("GET", monitor_path)
            assert failed["state"] == "degraded"
            assert failed["last_checked_at"] != before_failure["last_checked_at"]
            assert failed["last_successful_input_at"] == before_failure["last_successful_input_at"]
            originals[filename] = host.source(
                source.resource_id,
                source.artifact_id,
                records(dataset[filename]),
                invalid.logical_revision,
            )
            assert (await _case_snapshot(host, owner, path, case, originals))["case_id"] == after[
                "case_id"
            ]
            assert (await owner("GET", monitor_path))[0]["state"] == "active"

            service.pause(principal, sid)
            hard_paused, _ = await owner("GET", monitor_path)
            assert hard_paused["state"] == "paused" and not hard_paused["available_actions"]
            await owner(
                "POST",
                monitor_path,
                {
                    "action": "resume",
                    "expected_revision": 4,
                    "command_id": "resume-hard-pause",
                },
                status=409,
            )

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=12, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
