"""The attention inbox follows signed native custody through reply and recovery."""

import asyncio
import json
from datetime import UTC, date, datetime

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.app.staff_question_work import SEND, SentQuestion
from fyralis.foundation import FrozenClock
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _case_snapshot, _start
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import upload_set


@pytest.mark.parametrize("channel", ["web", "simulated_whatsapp"])
def test_attention_waits_for_native_work_continuation(postgres_database_url, tmp_path, channel):
    async def journey(connect):
        case = _CASES["collections"]
        clock = FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC))
        sentinel = NoModel()
        presets = {
            "collections": StaffPresetInputs.model_validate(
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
            ),
        }

        def mount():
            return mount_staff_workflow_host(
                connect,
                tmp_path,
                clock=clock,
                ask_model=sentinel,
                work_model=sentinel,
                author_model=sentinel,
                sources=("company-records",),
                staff=tuple(case["staff"]),
                staff_workflow_presets=presets,
                staff_channel=channel,
            )

        path = "/api/workspace/attention"
        host = mount()
        owner = await host.session(host.owner, shaurya_workspace=True)
        legacy = await host.session(host.owner)
        await legacy("GET", path, status=404)
        assert (await owner("GET", path))[0]["items"] == []
        importer = await host.session(IMPORTER)
        originals = await upload_set(host, importer, case["fresh"], "fresh")
        preview = await _start(owner, "collections", request_id="attention-case")
        case_path = "/api/work/staff-cases"
        accepted, _ = await owner(
            "POST",
            case_path + "/confirm",
            {"token": preview["staff_case_preview"]["token"]},
        )
        first = await _case_snapshot(
            host,
            owner,
            case_path + "/" + accepted["subscription_id"],
            case,
            originals,
        )
        work_id = first["work_ids"][-1]
        owner_principal = host.principals[host.owner]
        for _ in range(32):
            current = host.work.work.tick(owner_principal, work_id)
            if current.status == "waiting":
                break
        assert current.status == "waiting"
        (sent,) = [
            SentQuestion.model_validate_json(result.data_json)
            for result in current.results
            if result.tool == SEND and result.status == "completed"
        ]
        staff = await host.session(sent.recipient, shaurya_workspace=True)
        wrong_role = next(role for role in case["staff"] if role != sent.recipient)
        other = await host.session(wrong_role, shaurya_workspace=True)
        (item,) = (await staff("GET", path))[0]["items"]
        assert item["target"]["question_id"] == sent.native_id
        assert item["target"]["channel"] == channel
        assert item["unread"] and item["state"] == "unresolved"
        assert (await other("GET", path))[0]["items"] == []
        await other("POST", path + "/" + item["item_id"] + "/read", status=404)
        mailbox = "web-staff-questions" if channel == "web" else "staff-questions"
        question_path = "/api/work/" + mailbox + "/" + sent.native_id
        await other("GET", question_path, status=403)
        desk, _ = await owner("GET", path)
        assert not any(row["target"]["kind"] == "staff_question" for row in desk["items"])
        assert not any(row["target"]["kind"] == "work" for row in desk["items"])
        (finding,) = [row for row in desk["items"] if row["target"]["kind"] == "case"]
        assert finding["target"]["case_id"] == first["case_id"]
        assert finding["target"]["subscription_id"] == accepted["subscription_id"]
        assert host.work.work.read_saved(owner_principal, work_id).version == current.version

        await staff("POST", path + "/" + item["item_id"] + "/read")
        assert (await staff("GET", path))[0]["items"][0]["unread"] is False
        await staff("GET", question_path)
        await staff("POST", question_path, {"message_id": "attention-answer", "text": "Tomorrow."})
        correction = {"message_id": "attention-correction", "text": "Correction: Thursday."}
        await staff("POST", question_path, correction)
        recorded, _ = await staff("GET", path)
        assert recorded["items"][0]["item_id"] == item["item_id"]
        assert recorded["items"][0]["state"] == "reply_received"
        assert (await owner("GET", "/api/work/" + work_id))[0]["work"]["status"] == "waiting"

        host = mount()
        staff = await host.session(sent.recipient, shaurya_workspace=True)
        assert (await staff("GET", path))[0] == recorded
        recovered, _ = await staff("GET", question_path)
        assert [reply["text"] for reply in recovered["question"]["replies"]] == [
            "Tomorrow.",
            correction["text"],
        ]
        host.work.staff_question_intake.poll(host.principals[host.owner], work_id)
        continued = host.work.work.read(host.principals[host.owner], work_id)
        assert continued.status == "queued"
        (reply,) = [entry for entry in continued.inputs if entry.key.startswith("staff-reply:")]
        assert json.loads(reply.content_json)["message_id"] == correction["message_id"]
        assert (await staff("GET", path))[0]["items"] == []
        await staff("POST", path + "/" + item["item_id"] + "/read", status=404)

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=8, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))


def test_manual_inbox_read_is_separate_from_acceptance_for_each_participant():
    from types import SimpleNamespace

    from fyralis.product.workspace_attention import WorkspaceAttention

    row = SimpleNamespace(
        id="follow-up-42",
        workflow="collections",
        owner_id="sales",
        latest_update_id=None,
        updated_at=None,
        owner_label="Sales",
        requester_id="ceo",
        requester_label="CEO",
        due_date=date(2026, 12, 9),
        record_label="INV-84 / 8 Dec cutoff",
        accepted_at=None,
        requested_at=datetime(2026, 12, 8, tzinfo=UTC),
        status="requested",
    )

    def authorized_rows(principal):
        return ((row, None),) if principal.principal_id in {"sales", "ceo"} else ()

    inbox = WorkspaceAttention(
        connect=None,
        decisions=None,
        work=None,
        staff_questions=None,
        actor_object_id=None,
        record_followups=authorized_rows,
    )
    sales = SimpleNamespace(principal_id="sales")
    ceo = SimpleNamespace(principal_id="ceo")
    (received,) = inbox._items(sales)
    (sent,) = inbox._items(ceo)
    assert received.target.model_dump(mode="json") == {
        "kind": "record_follow_up",
        "workflow": "collections",
        "direction": "received",
        "follow_up_id": row.id,
        "due_date": "2026-12-09",
    }
    assert sent.target.direction == "sent" and sent.state == "follow_up_requested"
    assert "Sales" in sent.detail and "CEO" in received.detail
    row.status = "accepted"
    (acknowledged,) = inbox._items(ceo)
    (kept,) = inbox._items(sales)
    assert acknowledged.item_id != sent.item_id
    assert acknowledged.state == kept.state == "follow_up_accepted"
    assert kept.item_id == received.item_id
    assert inbox._items(SimpleNamespace(principal_id="other")) == ()

    row.latest_update_id = "note-1"
    row.updated_at = datetime(2026, 12, 9, tzinfo=UTC)
    (first_note,) = inbox._items(ceo)
    assert first_note.state == "follow_up_updated" and first_note.unread
    assert first_note.detail == "Update from Sales"
    assert first_note.item_id != acknowledged.item_id
    assert first_note.target.latest_update_id == "note-1"
    row.latest_update_id = "note-2"
    (next_note,) = inbox._items(ceo)
    assert next_note.item_id != first_note.item_id
    assert inbox._items(sales)[0].item_id == received.item_id
