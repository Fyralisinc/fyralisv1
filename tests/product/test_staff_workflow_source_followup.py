"""Continue the same case on the reviewed schedule when a pinned Work source changes."""

import asyncio
import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.app.staff_question_work import INPUT_PREFIX, SEND, SentQuestion
from fyralis.connectors.operations.workflow_records import RECORDS_REPORT, VERIFY_RECORDS
from fyralis.foundation import FrozenClock
from fyralis.tools import ArtifactOutput, ArtifactRef
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _case_snapshot, _start
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records, upload_set


@pytest.mark.parametrize(("name", "current_value"), (("collections", "195000"), ("daily", "4")))
def test_source_revision_during_reply_wait_uses_the_next_reviewed_case_followup(
    name,
    current_value,
    postgres_database_url,
    tmp_path,
):
    case = _CASES[name]
    (role,) = case["business_checks"]["required_roles"]
    clock = FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC))
    sentinel = NoModel()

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
            await host.session(person) for person in (host.owner, IMPORTER, role)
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
        await staff("POST", "/api/work/staff-questions/" + first_question, original_reply)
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
        (reported,) = review["case"]["reports"]
        assert reported["text"] == original_reply["text"]

        due = datetime.fromisoformat(changed["due_at"])
        clock._instant = due - timedelta(seconds=1)
        early = await _case_snapshot(host, owner, path, case, originals)
        assert early["work_ids"] == [work_id] and early["reports"] == [reported]
        early_inbox, _ = await staff("GET", "/api/work/staff-questions")
        assert [question["question_id"] for question in early_inbox["questions"]] == [
            first_question
        ]
        clock._instant = due
        followed = await _case_snapshot(host, owner, path, case, originals)
        assert (followed["case_id"], followed["value"], followed["reports"]) == (
            initial["case_id"],
            current_value,
            [reported],
        )
        original_id, next_id = followed["work_ids"]
        assert original_id == work_id and next_id != work_id
        superseded = work.read(principal, work_id)
        assert superseded.status == "cancelled" and not any(
            r.tool in {RECORDS_REPORT, VERIFY_RECORDS} for r in superseded.results
        )
        assert not intake.poll(principal, work_id)
        pending, new_question = wait_for_question(next_id)
        assert new_question != first_question
        assert not any(item.key.startswith(INPUT_PREFIX) for item in pending.inputs)
        await staff("POST", "/api/work/staff-questions/" + new_question, original_reply, status=422)
        assert intake.poll(principal, next_id)
        assert work.read(principal, next_id).wait == pending.wait
        await staff(
            "POST",
            "/api/work/staff-questions/" + new_question,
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
        assert after["work_ids"] == [original_id, next_id] and after["reports"] == [reported]
        shown, _ = await workspace("GET", case_url)
        assert not shown["selected_case"]["reply_waiting_for_source_refresh"]

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=10, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
