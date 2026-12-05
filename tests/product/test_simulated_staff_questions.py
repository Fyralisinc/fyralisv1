"""A simulated staff question keeps its recipient, corrections and source across restarts."""

import pytest

from fyralis.foundation import PrincipalContext


def test_collections_question_accepts_only_its_recipient_and_survives_replay(connection_factory):
    from fyralis.app.staff_questions import StaffQuestions

    def person(name):
        return PrincipalContext(tenant_id="plant", principal_id=name, policy_version=1)

    finance, sales, wrong = map(person, ("finance", "sales", "other"))
    members = frozenset({"finance", "sales", "other"})

    def reopen():
        return StaffQuestions(connection_factory, "plant", members)

    mailbox = reopen()
    first = mailbox.send(finance, "collection-I1", "collect-1", "sales", "When will I1 be paid?")
    assert (
        mailbox.send(finance, "collection-I1", "collect-1", "sales", "When will I1 be paid?")
        == first
    )
    assert [q.question_id for q in mailbox.inbox(sales)] == [first.question_id]
    assert not mailbox.inbox(wrong)
    with pytest.raises(PermissionError):
        mailbox.reply(wrong, first.question_id, "m0", "Paid")
    saved = mailbox.reply(sales, first.question_id, "m1", "Eighty on Friday")
    assert reopen().reply(sales, first.question_id, "m1", "Eighty on Friday") == saved
    with pytest.raises(ValueError):
        mailbox.reply(sales, first.question_id, "m1", "Changed original")
    mailbox.reply(sales, first.question_id, "m2", "Correction: sixty on Friday")
    assert [r.text for r in reopen().read(finance, first.question_id).replies] == [
        "Eighty on Friday",
        "Correction: sixty on Friday",
    ]
    with pytest.raises(PermissionError):
        mailbox.read(wrong, first.question_id)
