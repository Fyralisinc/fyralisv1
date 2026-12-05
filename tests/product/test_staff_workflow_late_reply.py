"""Signed late corrections while another department's exact Work reply is pending."""

import asyncio
import json
from datetime import UTC, datetime

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.app.staff_question_work import READ, SEND, WEB_SOURCE, ReplySource, SentQuestion
from fyralis.app.staff_questions import StaffQuestion
from fyralis.foundation import EvidenceId, FrozenClock
from fyralis.tools import PostgresToolAuthority
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import upload_set


@pytest.mark.parametrize(
    ("name", "channel"),
    (
        ("orders", "simulated_whatsapp"),
        ("lost_sales", "simulated_whatsapp"),
        ("dispatch", "simulated_whatsapp"),
        ("management", "simulated_whatsapp"),
        ("orders", "web"),
    ),
)
def test_late_staff_correction_resumes_the_same_work(
    name, channel, postgres_database_url, tmp_path
):
    case = _CASES[name]
    roles = case["business_checks"]["required_roles"]
    sentinel = NoModel()
    is_web = channel == "web"
    inbox_path = "/api/work/web-staff-questions" if is_web else "/api/work/staff-questions"

    async def journey(connect):
        def compose():
            return mount_staff_workflow_host(
                connect,
                tmp_path,
                clock=FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC)),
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
                            "staff": {role: role for role in roles},
                        }
                    ),
                },
            )

        host = compose()
        principal = host.principals[host.owner]
        owner = await host.session(host.owner, shaurya_workspace=is_web)
        staff = {role: await host.session(role, shaurya_workspace=is_web) for role in roles}
        importer = await host.session(IMPORTER, shaurya_workspace=is_web)
        await upload_set(host, importer, case["fresh"], "fresh")
        preview = (await _start(owner, name))["staff_case_preview"]
        path = "/api/work/staff-cases"
        if is_web:
            assert not (await staff[roles[0]]("GET", inbox_path))[0]["questions"]
            await importer("GET", inbox_path, status=404)
            # A signed recipient cannot activate the workflow, even with its review token.
            await staff[roles[0]](
                "POST", path + "/confirm", {"token": preview["token"]}, status=403
            )
        accepted, _ = await owner("POST", path + "/confirm", {"token": preview["token"]})
        host.work.staff_cases.poll(principal)
        subscription_path = path + "/" + accepted["subscription_id"]
        rows, _ = await owner("GET", subscription_path)
        first_case = rows["cases"][0]
        (work_id,) = first_case["work_ids"]
        work, intake = host.work.work, host.work.staff_question_intake

        def wait_for_question(role):
            for _ in range(24):
                state = work.tick(principal, work_id)
                if state.status == "waiting" and state.wait is not None:
                    (send,) = [
                        r for r in state.results if r.command_id == state.wait.originating_action_id
                    ]
                    assert send.tool == SEND and send.status == "completed"
                    question = SentQuestion.model_validate_json(send.data_json)
                    assert question.recipient == role
                    assert question.channel == channel
                    assert question.resource_id == host.mailbox.resource_id(role)
                    return state, question.native_id
                assert state.status in {"queued", "running"}, (state.status, state.messages)
            pytest.fail(f"Work did not reach the {role} reply wait")

        async def reply(role, question_id, message_id, text, *, status=200):
            body, _ = await staff[role](
                "POST",
                inbox_path + "/" + question_id,
                {"message_id": message_id, "text": text},
                status=status,
            )
            return body["reply"] if status == 200 else body

        first_role, next_role = roles[:2]
        _, first_id = wait_for_question(first_role)
        if is_web:
            inbox, _ = await staff[first_role]("GET", inbox_path)
            assert [(q["question_id"], q["channel"]) for q in inbox["questions"]] == [
                (first_id, "web")
            ]
            assert not (await staff[next_role]("GET", inbox_path))[0]["questions"]
            await staff[next_role]("GET", inbox_path + "/" + first_id, status=403)
            await owner("GET", inbox_path + "/" + first_id, status=403)
            await staff[first_role]("GET", "/api/work/staff-questions", status=404)
            await staff[first_role](
                "POST",
                f"/api/work/staff-questions/{first_id}",
                {"message_id": "simulator", "text": "The simulator cannot submit a web reply."},
                status=404,
            )
            await staff[first_role]("DELETE", "/api/session")
            denied = await reply(first_role, first_id, "signed-out", "Stale session", status=401)
            assert denied["error"] == "authentication_required"
            staff[first_role] = await host.session(first_role, shaurya_workspace=True)
        first = await reply(first_role, first_id, "initial", "I am checking the original source.")
        assert intake.poll(principal, work_id)
        second_wait, second_id = wait_for_question(next_role)
        (first_read,) = [
            r for r in second_wait.results if r.tool == READ and r.status == "completed"
        ]
        assert StaffQuestion.model_validate_json(first_read.data_json).question_id == first_id

        corrected = await reply(first_role, first_id, "corrected", "The corrected source arrived.")
        denied = await reply(
            first_role, second_id, "wrong-actor", "A reply for someone else.", status=403
        )
        assert denied["error"] == "staff_question_unavailable"
        assert intake.poll(principal, work_id)
        parked = work.read(principal, work_id)
        assert parked.wait == second_wait.wait and parked.inputs == second_wait.inputs
        second = await reply(next_role, second_id, "department-reply", "I checked our records.")
        if is_web:
            assert first["channel"] == corrected["channel"] == second["channel"] == "web"
            host = compose()
            work, intake = host.work.work, host.work.staff_question_intake
            owner = await host.session(host.owner, shaurya_workspace=True)
            staff = {role: await host.session(role, shaurya_workspace=True) for role in roles}
            assert work.read(principal, work_id).wait == second_wait.wait
            thread, _ = await staff[first_role]("GET", inbox_path + "/" + first_id)
            assert thread["question"]["replies"] == [first, corrected]

        # Revoke only the first question's read resource while the second reply is already saved.
        issuer = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, t: p == issuer and t == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        original_grant = authority.grant(principal, READ)
        withheld = original_grant.model_copy(
            update={
                "resource_ids": original_grant.resource_ids
                - {host.mailbox.resource_id(first_role)},
            }
        )
        authority.put_grant(issuer, withheld, expected=original_grant)
        with pytest.raises(PermissionError):
            intake.poll(principal, work_id)
        parked = work.store.read(principal, work_id)
        assert parked.wait == second_wait.wait and parked.inputs == second_wait.inputs
        authority.put_grant(issuer, original_grant, expected=withheld)

        assert intake.poll(principal, work_id)
        resumed = work.read(principal, work_id)
        assert resumed.status == "queued" and resumed.wait is None
        event = ReplySource.model_validate_json(resumed.inputs[-1].content_json)
        assert (event.question_id, event.recipient, event.message_id) == (
            second_id,
            next_role,
            second["message_id"],
        )
        if is_web:
            assert event.channel == "web"
            event_evidence = host.work.evidence.get(
                principal.tenant_id, EvidenceId(resumed.inputs[-1].reference), principal
            )
            assert event_evidence.candidate.source_instance_id == WEB_SOURCE
        expected_replies = {first_id: [first, corrected], second_id: [second]}
        for role in roles[2:]:
            _, question_id = wait_for_question(role)
            third = await reply(
                role, question_id, "later-department-reply", "Our records are ready."
            )
            expected_replies[question_id] = [third]
            assert intake.poll(principal, work_id)

        for _ in range(24):
            complete = work.tick(principal, work_id)
            if complete.status == "completed":
                break
        assert complete.status == "completed", (complete.status, complete.messages)
        assert complete.request.command_id == work_id and complete.model_calls == 0
        assert first_read.command_id in complete.invalidated_commands
        sends = [
            SentQuestion.model_validate_json(r.data_json).native_id
            for r in complete.results
            if r.tool == SEND and r.status == "completed"
        ]
        assert sends == list(expected_replies)
        reads = [
            StaffQuestion.model_validate_json(r.data_json)
            for r in complete.results
            if r.tool == READ
            and r.status == "completed"
            and r.command_id not in complete.invalidated_commands
        ]
        assert {
            q.question_id: q.model_dump(mode="json")["replies"] for q in reads
        } == expected_replies
        assert any(
            r.tool.tool_id == "records.verify"
            and r.status == "completed"
            and json.loads(r.data_json)["valid"]
            for r in complete.results
        )
        assert not intake.poll(principal, work_id)
        saved, _ = await owner("GET", "/api/work/" + work_id)
        assert saved["work"]["status"] == "completed"
        rows, _ = await owner("GET", subscription_path)
        assert next(row for row in rows["cases"] if row["case_id"] == first_case["case_id"])[
            "work_ids"
        ] == [work_id]

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=10, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
