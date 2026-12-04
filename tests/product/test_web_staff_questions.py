"""Signed web participation has separate custody from the staff simulator."""

import pytest

from fyralis.app.staff_questions import StaffQuestions
from fyralis.foundation import PrincipalContext


def test_web_question_keeps_separate_native_identity_and_recipient(connection_factory):
    def person(name):
        return PrincipalContext(tenant_id="plant", principal_id=name, policy_version=1)

    operator, sales, dispatch = map(person, ("operator", "sales", "dispatch"))
    members = frozenset({"operator", "sales", "dispatch"})
    simulated = StaffQuestions(connection_factory, "plant", members)

    def reopen_web():
        return StaffQuestions(connection_factory, "plant", members, channel="web")

    arguments = (operator, "case-1", "cmd-1", "sales", "When is payment due?")
    first = simulated.send(*arguments)
    web = reopen_web()
    posted = web.send(*arguments)
    assert first.question_id != posted.question_id
    assert "channel" not in first.model_dump(mode="json")
    assert posted.model_dump(mode="json")["channel"] == "web"
    assert web.resource_id("sales") == "staff-web:sales"
    assert simulated.resource_id("sales") == "staff-sim:sales"
    assert simulated.inbox(sales) == (first,)
    assert web.inbox(sales) == (posted,)
    assert web.inbox(dispatch) == ()
    with pytest.raises(PermissionError):
        simulated.read(sales, posted.question_id)
    with pytest.raises(PermissionError):
        web.read(sales, first.question_id)
    with pytest.raises(PermissionError):
        web.reply(dispatch, posted.question_id, "reply", "Wrong person")
    with pytest.raises(PermissionError):
        web.reply(operator, posted.question_id, "reply", "Work owner")

    simulated.reply(sales, first.question_id, "reply", "Simulation answer")
    answer = web.reply(sales, posted.question_id, "reply", "Friday")
    assert answer.model_dump(mode="json")["channel"] == "web"
    restarted = reopen_web()
    assert restarted.send(*arguments) == posted
    assert restarted.reply(sales, posted.question_id, "reply", "Friday") == answer
    with pytest.raises(ValueError):
        restarted.reply(sales, posted.question_id, "reply", "Changed original")
    correction = restarted.reply(sales, posted.question_id, "correction", "Monday")
    assert reopen_web().read(operator, posted.question_id).replies == (answer, correction)
    assert [reply.text for reply in simulated.read(operator, first.question_id).replies] == [
        "Simulation answer"
    ]


def test_signed_staff_inbox_uses_demo_clock_for_send_reply_and_retries(
    connection_factory, tmp_path
):
    import asyncio
    from datetime import UTC, datetime, timedelta

    from tests.product.test_staff_workflow_presets import NoModel
    from tests.support.staff_workflow_host import mount_staff_workflow_host

    class DemoClock:
        instant = datetime(2032, 12, 7, 18, 14, 59, 123456, tzinfo=UTC)

        def now(self):
            return self.instant

    async def journey():
        clock = DemoClock()
        model = NoModel()
        host = mount_staff_workflow_host(
            connection_factory,
            tmp_path,
            clock=clock,
            ask_model=model,
            work_model=model,
            author_model=model,
            sources=("yard-movements",),
            staff=("stores",),
            staff_channel="web",
        )
        stores = await host.session("stores", shaurya_workspace=True)
        arguments = (
            host.principals[host.owner],
            "Rewa-D9",
            "D9-signed-count",
            "stores",
            "What did the physical survey record for D9?",
        )
        sent = host.mailbox.send(*arguments)
        path = "/api/work/web-staff-questions/" + sent.question_id
        question = (await stores("GET", path))[0]["question"]
        assert datetime.fromisoformat(question["sent_at"]) == clock.now()
        assert host.mailbox.send(*arguments) == sent

        clock.instant += timedelta(seconds=2, microseconds=190)
        reply = {"message_id": "stores-D9", "text": "D9 measured 377 tonnes."}
        first = (await stores("POST", path, reply))[0]["reply"]
        assert datetime.fromisoformat(first["received_at"]) == clock.now()
        clock.instant += timedelta(minutes=5)
        assert (await stores("POST", path, reply))[0]["reply"] == first
        assert host.mailbox.send(*arguments) == sent
        saved = (await stores("GET", path))[0]["question"]
        assert saved["sent_at"] == question["sent_at"] and saved["replies"] == [first]

    asyncio.run(journey())
