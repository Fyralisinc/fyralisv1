"""Protected staff destinations retain restrictions through restart and correction."""

import asyncio
import json
import uuid
from datetime import UTC, datetime

import pytest
from psycopg import sql
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.app.staff_questions import StaffQuestions
from fyralis.foundation import FrozenClock, PrincipalContext
from tests.product.test_staff_workflow_presets import NoModel, _run_work, _start
from tests.support.sap_six_workflow_scenario import rows, scenario
from tests.support.staff_workflow_host import mount_staff_workflow_host

SECRET = frozenset({"synthetic-sap-source"})


def test_question_access_survives_missing_configuration_and_revoked_reader(connection_factory):
    members = frozenset({"operator", "sales", "dispatch"})

    def person(name, compartments=SECRET):
        return PrincipalContext(
            tenant_id="plant", principal_id=name, policy_version=1, compartments=compartments
        )

    owner, sales = person("operator"), person("sales")
    mailbox = StaffQuestions(
        connection_factory, "plant", members, channel="web", audience_compartments={"sales": SECRET}
    )
    args = (owner, "case", "send", "sales", "Confirm the protected source finding.")
    question = mailbox.send(*args)
    assert mailbox.send(*args) == question
    assert mailbox.question_label(owner, question.question_id).required_compartments == SECRET
    with pytest.raises(PermissionError):
        mailbox.inbox(person("sales", frozenset()))
    reopened = StaffQuestions(connection_factory, "plant", members, channel="web")
    revoked = person("sales", frozenset())
    assert reopened.inbox(revoked) == ()
    assert reopened.attention_threads(revoked) == ()
    for read in (reopened.read, reopened.view, reopened.question_label):
        with pytest.raises(PermissionError):
            read(revoked, question.question_id)
    with pytest.raises(PermissionError):
        reopened.reply(revoked, question.question_id, "reply", "Cannot read it.")
    with pytest.raises(PermissionError):
        reopened.read(person("dispatch"), question.question_id)
    assert reopened.inbox(sales) == (question,)
    reply = reopened.reply(sales, question.question_id, "reply", "Source checked.")
    assert reopened.read(owner, question.question_id).replies == (reply,)
    # Exercise the policy as an ordinary role, rather than the fixture's DB owner.
    with connection_factory() as db, db.transaction(force_rollback=True):
        role = sql.Identifier("staff_access_" + uuid.uuid4().hex)
        db.execute(sql.SQL("CREATE ROLE {} NOSUPERUSER NOBYPASSRLS").format(role))
        db.execute(sql.SQL("GRANT USAGE ON SCHEMA tool_execution TO {}").format(role))
        db.execute(
            sql.SQL(
                "GRANT SELECT ON tool_execution.staff_questions, "
                "tool_execution.staff_question_replies TO {}"
            ).format(role)
        )
        db.execute(sql.SQL("SET LOCAL ROLE {}").format(role))
        for setting, value in (
            ("fyralis.tenant_id", "plant"),
            ("fyralis.principal_id", "sales"),
            ("fyralis.staff_channel", "web"),
            ("fyralis.staff_compartments", "[]"),
        ):
            db.execute("SELECT set_config(%s,%s,true)", (setting, value))
        assert db.execute("SELECT question FROM tool_execution.staff_questions").fetchall() == []
        assert db.execute("SELECT text FROM tool_execution.staff_question_replies").fetchall() == []
        db.execute(
            "SELECT set_config('fyralis.staff_compartments',%s,true)", (json.dumps(sorted(SECRET)),)
        )
        assert db.execute("SELECT question FROM tool_execution.staff_questions").fetchall() == [
            (question.question,)
        ]
        assert db.execute("SELECT text FROM tool_execution.staff_question_replies").fetchall() == [
            (reply.text,)
        ]


def test_protected_workflow_explicitly_recovers_after_destination_correction(
    postgres_database_url,
    tmp_path,
):
    async def journey(connection_factory):
        case = scenario()["cases"]["collections"]
        model = NoModel()
        inputs = StaffPresetInputs.model_validate(
            {
                "sources": {
                    file: {"resource_id": "company-records", "artifact_id": file}
                    for file in case["fresh"]
                },
                "staff": {name: name for name in case["business_checks"]["required_roles"]},
            }
        )

        def mount(audience):
            return mount_staff_workflow_host(
                connection_factory,
                tmp_path,
                clock=FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC)),
                ask_model=model,
                work_model=model,
                author_model=model,
                sources=("company-records",),
                staff=tuple(case["staff"]),
                staff_channel="web",
                staff_workflow_presets={"collections": inputs},
                owner_compartments=SECRET,
                staff_compartments=audience,
            )

        host = mount(frozenset())
        originals = {
            file: host.source("company-records", file, rows(table))
            for file, table in case["fresh"].items()
        }
        owner = await host.session(host.owner)
        preview = (await _start(owner, "collections"))["staff_case_preview"]
        confirmation = {"token": preview["token"]}
        accepted, _ = await owner("POST", "/api/work/staff-cases/confirm", confirmation)
        assert (await owner("POST", "/api/work/staff-cases/confirm", confirmation))[0] == accepted
        principal = host.principals[host.owner]
        host.work.staff_cases.poll(principal)
        path = "/api/work/staff-cases/" + accepted["subscription_id"]
        view = (await owner("GET", path))[0]
        (selected,) = [c for c in view["cases"] if c["key"] == case["expected"]["key"]]
        (work_id,) = selected["work_ids"]
        for _ in range(12):
            frame = host.work.work.tick(principal, work_id)
            if frame.status == "needs_attention":
                break
        denied = [
            r for r in frame.results if r.feedback and r.feedback.code == "destination_denied"
        ]
        assert frame.status == "needs_attention" and len(denied) == 1
        assert not host.mailbox.inbox(host.principals[case["staff"][0]])
        assert not host.work.dispatcher.has_saved_action(principal, denied[0].command_id)

        host = mount(SECRET)
        owner = await host.session(host.owner)
        staff = {role: await host.session(role) for role in case["staff"]}
        before = host.work.work.read(principal, work_id)
        control = {
            "command_id": "review-destination-correction",
            "expected_version": before.version,
            "kind": "resume",
            "message": "Reviewed the corrected synthetic staff audience.",
        }
        resumed = (await owner("POST", "/api/work/" + work_id + "/control", control))[0]
        assert (await owner("POST", "/api/work/" + work_id + "/control", control))[0] == resumed
        await _run_work(
            host,
            owner,
            staff,
            work_id,
            path + "/" + selected["case_id"],
            case,
            originals,
            accepted["method"],
        )
        final = host.work.work.read(principal, work_id)
        assert final.status == "completed"
        assert denied[0] in final.results
        assert denied[0].command_id in final.invalidated_commands
        sends = [
            r
            for r in final.results
            if r.tool.tool_id == "staff.question.send" and r.status == "completed"
        ]
        assert len(sends) == len(case["business_checks"]["required_roles"])
        for result in sends:
            body = json.loads(result.data_json)
            assert (
                host.mailbox.question_label(principal, body["native_id"]).required_compartments
                == SECRET
            )
        assert final.model_calls == 0
        assert (
            frozenset().union(*(label.required_compartments for label in final.effective_labels()))
            >= SECRET
        )
        revoked = principal.model_copy(update={"compartments": frozenset()})
        with pytest.raises(PermissionError):
            host.work.work.read(revoked, work_id)

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=12, reset=reset_pool_connection
    ) as pool:
        pool.wait()
        asyncio.run(journey(pool.connection))
