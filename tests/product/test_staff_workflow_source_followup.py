"""Continue the same case on the reviewed schedule when a pinned Work source changes."""

import asyncio
import json
from contextlib import nullcontext
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from psycopg import sql
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.app.staff_question_work import INPUT_PREFIX, SEND, SentQuestion
from fyralis.connectors.operations.workflow_records import (
    MEASURE_RECORDS,
    RECORDS_REPORT,
    VERIFY_RECORDS,
)
from fyralis.foundation import FrozenClock
from fyralis.tools import ArtifactOutput, ArtifactRef
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _case_snapshot, _start
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records, upload_set


@pytest.mark.parametrize(
    ("name", "current_value", "channel", "has_prior_reply"),
    (
        ("collections", "195000", "simulated_whatsapp", True),
        ("daily", "4", "simulated_whatsapp", True),
        ("collections", "195000", "web", True),
        ("daily", "4", "web", False),
    ),
)
def test_source_revision_during_reply_wait_uses_the_next_reviewed_case_followup(
    name,
    current_value,
    channel,
    has_prior_reply,
    postgres_database_url,
    tmp_path,
    monkeypatch,
):
    case = _CASES[name]
    (role,) = case["business_checks"]["required_roles"]
    clock = FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC))
    sentinel = NoModel()
    is_web = channel == "web"
    inbox_path = "/api/work/web-staff-questions" if is_web else "/api/work/staff-questions"

    async def journey(connect):
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=clock,
            ask_model=sentinel,
            work_model=sentinel,
            author_model=sentinel,
            sources=("company-records",),
            staff=tuple(case["staff"]),
            staff_channel=channel,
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
                        "staff": {role: role},
                    }
                ),
            },
        )
        principal = host.principals[host.owner]
        owner, importer, staff = [
            await host.session(person, shaurya_workspace=is_web)
            for person in (host.owner, IMPORTER, role)
        ]
        originals = await upload_set(host, importer, case["fresh"], "fresh")
        preview = (await _start(owner, name))["staff_case_preview"]
        path = "/api/work/staff-cases"
        accepted, _ = await owner("POST", path + "/confirm", {"token": preview["token"]})
        path += "/" + accepted["subscription_id"]
        initial = await _case_snapshot(host, owner, path, case, originals)
        (work_id,) = initial["work_ids"]
        work, intake = host.work.work, host.work.staff_question_intake

        def wait_for_question(assignment_id):
            for _ in range(24):
                state = work.tick(principal, assignment_id)
                if state.status == "waiting":
                    (send,) = [
                        r for r in state.results if r.tool == SEND and r.status == "completed"
                    ]
                    assert (
                        state.wait is not None
                        and state.wait.originating_action_id == send.command_id
                    )
                    sent = SentQuestion.model_validate_json(send.data_json)
                    assert sent.recipient == role and sent.case_id == initial["case_id"]
                    return state, sent.native_id
                assert state.status in {"queued", "running"}, (state.status, state.messages)
            pytest.fail("The reviewed assignment did not issue its addressed question")

        original_wait, first_question = wait_for_question(work_id)
        filename, movement = case["revisions"][0]
        updated_rows = deepcopy(case["fresh"][filename])
        updated_rows.append(movement)
        previous = originals[filename]
        upload = host.source_payload(
            previous.resource_id,
            previous.artifact_id,
            records(updated_rows),
            previous.logical_revision,
        )
        posted, _ = await importer(
            "POST", "/api/artifacts", upload.model_dump(mode="json"), status=201
        )
        current = ArtifactRef.model_validate(posted["artifact"])
        assert current.logical_revision == previous.logical_revision + 1
        originals[filename] = current
        changed = await _case_snapshot(host, owner, path, case, originals)
        workspace = await host.session(host.owner, shaurya_workspace=True)
        case_url = (
            f"/api/work/staff-cases/workspace/{name}?subscription_id={accepted['subscription_id']}"
            f"&case_id={initial['case_id']}"
        )
        shown, _ = await workspace("GET", case_url)
        assert not shown["selected_case"]["reply_waiting_for_source_refresh"]
        assert changed["case_id"] == initial["case_id"] and changed["work_ids"] == [work_id]
        assert changed["status"] == "open" and changed["value"] == current_value
        assert changed["due_at"] == initial["due_at"]

        original_reply = {
            "message_id": "partial-source-reply",
            "text": "I confirm the partial posting.",
        }
        signed = None
        reports = []
        if has_prior_reply:
            signed, _ = await staff("POST", f"{inbox_path}/{first_question}", original_reply)
            with pytest.raises(PermissionError, match="source context"):
                intake.poll(principal, work_id)
            retained = work.read(principal, work_id)
            assert retained.wait == original_wait.wait and retained.inputs == original_wait.inputs
            shown, _ = await workspace("GET", case_url)
            assert shown["selected_case"]["reply_waiting_for_source_refresh"]
            assert shown["selected_case"]["due_at"] == changed["due_at"]
            assert shown["selected_case"]["next_actor"] is None
            review, _ = await owner(
                "POST",
                path + "/" + changed["case_id"] + "/reply-review",
                {
                    "question_id": first_question,
                    "message_id": original_reply["message_id"],
                    "due_at": changed["due_at"],
                    "reason": "Keep the reviewed date and the signed partial-posting note.",
                },
            )
            reports = review["case"]["reports"]
            assert [reported["text"] for reported in reports] == [original_reply["text"]]

        due = datetime.fromisoformat(changed["due_at"])
        clock._instant = due - timedelta(seconds=1)
        early = await _case_snapshot(host, owner, path, case, originals)
        assert early["work_ids"] == [work_id] and early["reports"] == reports
        early_inbox, _ = await staff("GET", inbox_path)
        assert [question["question_id"] for question in early_inbox["questions"]] == [
            first_question
        ]
        clock._instant = due
        followed = await _case_snapshot(host, owner, path, case, originals)
        assert (followed["case_id"], followed["value"], followed["reports"]) == (
            initial["case_id"],
            current_value,
            reports,
        )
        original_id, next_id = followed["work_ids"]
        assert original_id == work_id and next_id != work_id
        superseded = work.read(principal, work_id)
        assert superseded.status == "cancelled" and not any(
            r.tool in {RECORDS_REPORT, VERIFY_RECORDS} for r in superseded.results
        )
        assert any(
            r.tool == MEASURE_RECORDS and r.status == "completed" for r in superseded.results
        )
        assert not intake.poll(principal, work_id)
        pending, new_question = wait_for_question(next_id)
        assert new_question != first_question
        assert not any(item.key.startswith(INPUT_PREFIX) for item in pending.inputs)
        if is_web:
            inbox, _ = await staff("GET", "/api/workspace/attention")
            assert [
                (item["target"]["question_id"], item["state"])
                for item in inbox["items"]
                if item["target"]["kind"] == "staff_question"
            ] == [(new_question, "unresolved")]
        inbox, _ = await staff("GET", inbox_path)
        assert [q["question_id"] for q in inbox["questions"]] == [new_question]

        history, _ = await owner("GET", f"{path}/{initial['case_id']}/questions")
        old_thread, new_thread = history["questions"]
        assert old_thread["question_id"] == first_question and old_thread["closed"] is True
        assert old_thread["replies"] == ([signed["reply"]] if signed else [])
        assert new_thread["question_id"] == new_question and "closed" not in new_thread
        old_path = f"{inbox_path}/{first_question}"
        thread, _ = await staff("GET", old_path)
        assert thread["question"] == old_thread
        if is_web:
            await owner("GET", old_path, status=403)
        late = {"message_id": "late-old-reply", "text": "Trying to answer the old assignment."}
        rejected, _ = await staff("POST", old_path, late, status=409)
        assert rejected["error"] == "staff_question_closed"
        thread, _ = await staff("GET", old_path)
        assert thread["question"] == old_thread
        if signed:
            replay, _ = await staff("POST", old_path, original_reply)
            assert replay == signed

        if is_web:
            independent = host.mailbox.send(
                principal,
                initial["case_id"],
                "manual-standing-question",
                role,
                old_thread["question"],
            )
            inbox, _ = await staff("GET", "/api/workspace/attention")
            assert {
                (item["target"]["question_id"], item["state"])
                for item in inbox["items"]
                if item["target"]["kind"] == "staff_question"
            } == {(new_question, "unresolved"), (independent.question_id, "unresolved")}
            manual_path = f"{inbox_path}/{independent.question_id}"
            await staff("POST", manual_path, {**late, "message_id": "independent-reply"})
            assert intake.poll(principal, next_id)
            assert work.read(principal, next_id).wait == pending.wait
        if has_prior_reply:
            await staff("POST", f"{inbox_path}/{new_question}", original_reply, status=422)
        assert intake.poll(principal, next_id)
        assert work.read(principal, next_id).wait == pending.wait
        await staff(
            "POST",
            f"{inbox_path}/{new_question}",
            {
                "message_id": "current-source-reply",
                "text": "I checked the current posted record.",
            },
        )
        assert intake.poll(principal, next_id)
        for _ in range(24):
            completed = work.tick(principal, next_id)
            if completed.status == "completed":
                break
        assert completed.status == "completed", (completed.status, completed.messages)
        assert completed.model_calls == original_wait.model_calls == 0
        (written,) = [
            r for r in completed.results if r.tool == RECORDS_REPORT and r.status == "completed"
        ]
        (report,) = ArtifactOutput.model_validate_json(written.data_json).artifacts
        sources = host.work.artifacts.manifest(principal, report).sources
        assert current in sources and previous not in sources
        assert any(
            r.tool == VERIFY_RECORDS
            and r.status == "completed"
            and json.loads(r.data_json)["valid"]
            for r in completed.results
        )
        after = await _case_snapshot(host, owner, path, case, originals)
        assert after["work_ids"] == [original_id, next_id] and after["reports"] == reports
        shown, _ = await workspace("GET", case_url)
        assert not shown["selected_case"]["reply_waiting_for_source_refresh"]

        if is_web and not has_prior_reply:
            # Use the signed recipient again with RLS enforced on the mailbox's database session.
            db_role = sql.Identifier("staff_question_" + uuid4().hex)
            with connect() as db, db.transaction(force_rollback=True), monkeypatch.context() as mp:
                db.execute(sql.SQL("CREATE ROLE {} NOSUPERUSER NOBYPASSRLS").format(db_role))
                db.execute(sql.SQL("GRANT USAGE ON SCHEMA tool_execution TO {}").format(db_role))
                db.execute(
                    sql.SQL(
                        "GRANT SELECT ON tool_execution.staff_questions, "
                        "tool_execution.staff_question_replies TO {}"
                    ).format(db_role)
                )
                db.execute(
                    sql.SQL("GRANT SELECT, UPDATE ON tool_execution.work TO {}").format(db_role)
                )
                db.execute(sql.SQL("SET LOCAL ROLE {}").format(db_role))
                mp.setattr(host.mailbox, "connect", lambda: nullcontext(db))
                inbox, _ = await staff("GET", inbox_path)
                assert {q["question_id"] for q in inbox["questions"]} == {
                    new_question,
                    independent.question_id,
                }
                old, _ = await staff("GET", old_path)
                assert old["question"] == old_thread
                await owner("GET", old_path, status=403)
                denied, _ = await staff("POST", old_path, late, status=409)
                assert denied["error"] == "staff_question_closed"

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=10, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
