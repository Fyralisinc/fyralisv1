"""A named owner explicitly acknowledges the same durable record across native revisions."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import pytest

from fyralis.app.record_followups import (
    FollowUpConflict,
    FollowUpRecord,
    FollowUpSource,
    FollowUpUpdateCommand,
    IssueFollowUp,
    RecordFollowUps,
)
from fyralis.app.staff_questions import StaffQuestions
from fyralis.foundation import PrincipalContext


def test_exact_record_is_delegated_once_and_only_its_owner_can_accept(connection_factory):
    def person(name, tenant="plant"):
        return PrincipalContext(tenant_id=tenant, principal_id=name, policy_version=1)

    ceo, finance, dispatch = map(person, ("ceo", "finance", "dispatch"))
    members = frozenset({"ceo", "finance", "dispatch"})
    now = datetime(2026, 12, 3, 19, tzinfo=UTC)  # Already 4 December in Nepal.

    def reopen(issuer="ceo", tenant="plant"):
        web = StaffQuestions(connection_factory, tenant, members, channel="web")
        return RecordFollowUps(web, issuer=issuer, clock=lambda: now)

    target = FollowUpRecord(
        workflow="collections",
        subscription_id="sub",
        case_id="c1",
        record_key=("acme", "138"),
        record_label="Invoice 138",
        snapshot_id="snapshot-private",
        source_refs=(
            FollowUpSource(
                resource_id="source-private",
                artifact_id="a",
                logical_revision=1,
                evidence_id="row",
                row_numbers=(8,),
            ),
        ),
    )
    payload = IssueFollowUp(
        command_id="C1",
        owner_id="finance",
        due_date=date(2026, 12, 4),
        instruction="Confirm the evidence.",
    )
    store = reopen()
    assert store.owners(ceo) == ("dispatch", "finance")
    for actor in (dispatch, person("ceo", "another-plant")):
        with pytest.raises(PermissionError):
            store.issue(actor, target, payload)
    for owner in ("nobody", "ceo"):
        with pytest.raises((ValueError, PermissionError)):
            store.issue(ceo, target, payload.model_copy(update={"owner_id": owner}))
    with pytest.raises(ValueError):
        store.issue(ceo, target, payload.model_copy(update={"due_date": date(2026, 12, 3)}))
    with ThreadPoolExecutor(max_workers=4) as pool:
        sent = list(pool.map(lambda _: reopen().issue(ceo, target, payload), range(4)))
    receipt = sent[0]
    fid = receipt.follow_up_id
    assert sent == [receipt] * 4
    assert receipt.status == "requested" and receipt.accepted_at is None
    assert store.issued(ceo) == store.inbox(finance) == (receipt,)
    assert store.acknowledgements(ceo) == store.inbox(dispatch) == ()
    changed = target.model_copy(update={"case_id": "c2", "snapshot_id": "new-snapshot"})
    second_command = payload.model_copy(update={"command_id": "C2"})
    assert reopen().issue(ceo, changed, second_command) == receipt
    assert store.basis(ceo, fid) == target
    for key in ("C1", "C2"):
        with pytest.raises(FollowUpConflict):
            store.issue(
                ceo,
                target.model_copy(update={"record_key": ("another",)}),
                payload.model_copy(update={"command_id": key}),
            )
    with pytest.raises(FollowUpConflict):
        store.issue(ceo, changed, payload.model_copy(update={"instruction": "Change owner."}))
    assert store.read(finance, fid) == receipt
    assert "source-private" not in receipt.model_dump_json()
    assert "snapshot-private" not in receipt.model_dump_json()
    with pytest.raises((PermissionError, LookupError)):
        store.basis(finance, fid)
    for actor in (dispatch, ceo, person("finance", "another-plant")):
        with pytest.raises((PermissionError, LookupError)):
            reopen().accept(actor, fid)
    for denied_store, actor in (
        (reopen(None), ceo),
        (store, dispatch),
        (reopen(tenant="another-plant"), person("finance", "another-plant")),
    ):
        with pytest.raises((PermissionError, LookupError)):
            denied_store.read(actor, fid)
    now += timedelta(days=2)
    with ThreadPoolExecutor(max_workers=4) as pool:
        accepted = list(pool.map(lambda _: reopen(None).accept(finance, fid), range(4)))
    final = accepted[0]
    assert accepted == [final] * 4
    assert final.status == "accepted" and final.accepted_at == now
    now += timedelta(minutes=1)
    assert reopen().accept(finance, fid) == final
    assert reopen().issue(ceo, changed, second_command) == final
    assert reopen().for_record(ceo, "collections", "sub", ("acme", "138")) == final
    assert reopen().inbox(finance) == reopen().acknowledgements(ceo) == (final,)
    assert reopen(None).issued(ceo) == reopen(None).acknowledgements(ceo) == ()


def test_shared_status_follows_acceptance_with_original_receipt_still_private(connection_factory):
    actors = {
        name: PrincipalContext(tenant_id="plant", principal_id=name, policy_version=1)
        for name in ("finance", "sales", "ceo", "production")
    }
    finance, sales, ceo, production = actors.values()
    now = datetime(2026, 12, 4, tzinfo=UTC)
    mailbox = StaffQuestions(connection_factory, "plant", frozenset(actors), channel="web")
    issuer = RecordFollowUps(mailbox, issuer="finance", clock=lambda: now)
    reader = RecordFollowUps(mailbox, issuer=None, clock=lambda: now)
    source = FollowUpSource(
        resource_id="private",
        artifact_id="aged.csv",
        evidence_id="aged",
        logical_revision=1,
        row_numbers=(2,),
    )
    target = FollowUpRecord(
        workflow="collections",
        subscription_id="private-subscription",
        case_id="private-case",
        record_key=("233",),
        record_label="Invoice 233",
        snapshot_id="private-snapshot",
        source_refs=(source,),
    )
    fid = issuer.issue(
        finance,
        target,
        IssueFollowUp(
            command_id="issue",
            owner_id="sales",
            due_date=date(2026, 12, 6),
            instruction="Confirm in Finance only.",
        ),
    ).follow_up_id
    assert reader.shared(ceo) == ()
    issuer.share(finance, fid, "ceo", None)
    assert reader.shared(ceo)[0].accepted_at is None
    assert reader.shared(production) == ()
    foreign_ceo = PrincipalContext(tenant_id="foreign", principal_id="ceo", policy_version=1)
    with pytest.raises(PermissionError):
        reader.shared(foreign_ceo, fid)
    with pytest.raises(PermissionError):
        reader.read(ceo, fid)
    with pytest.raises(PermissionError):
        reader.accept(ceo, fid)
    accepted = reader.accept(sales, fid)
    assert reader.shared(ceo)[0].accepted_at == accepted.accepted_at
    issuer.revoke(finance, fid)
    assert reader.shared(ceo) == ()
    assert reader.read(sales, fid) == accepted


def test_database_privileges_hide_original_and_require_owner_for_acceptance(connection_factory):
    from contextlib import nullcontext
    from uuid import uuid4

    from psycopg import sql
    from psycopg.errors import ForeignKeyViolation, InsufficientPrivilege

    role = sql.Identifier("record_follow_up_" + uuid4().hex)
    with connection_factory() as db:
        # The disposable role and its grants exist only inside this transaction.
        db.execute(sql.SQL("CREATE ROLE {}").format(role))
        db.execute(sql.SQL("GRANT USAGE ON SCHEMA tool_execution TO {}").format(role))
        db.execute(
            sql.SQL("""GRANT SELECT, INSERT, UPDATE, DELETE ON
            tool_execution.record_follow_ups, tool_execution.record_follow_up_commands,
            tool_execution.record_follow_up_acceptances, tool_execution.record_follow_up_updates,
            tool_execution.record_follow_up_shares
            TO {}""").format(role)
        )
        db.execute(sql.SQL("SET LOCAL ROLE {}").format(role))
        members = frozenset({"ceo", "finance", "sales"})
        web = StaffQuestions(lambda: nullcontext(db), "plant", members, channel="web")
        store = RecordFollowUps(web, issuer="ceo", clock=lambda: datetime(2026, 12, 3, tzinfo=UTC))
        principals = {
            actor: PrincipalContext(tenant_id="plant", principal_id=actor, policy_version=1)
            for actor in members
        }
        target = FollowUpRecord(
            workflow="dispatch",
            subscription_id="sub",
            case_id="case",
            record_key=("dispatch",),
            record_label="Dispatch 10",
            snapshot_id="snapshot",
            source_refs=(
                FollowUpSource(
                    resource_id="private",
                    artifact_id="a",
                    logical_revision=1,
                    evidence_id=None,
                    row_numbers=(),
                ),
            ),
        )
        sent = store.issue(
            principals["ceo"],
            target,
            IssueFollowUp(owner_id="finance", due_date=date(2026, 12, 4), command_id="C1"),
        )
        selection = "SELECT count(*) FROM tool_execution.record_follow_up_commands"
        assert db.execute(selection).fetchone() == (1,)

        def switch(tenant, actor):
            db.execute(
                """SELECT set_config('fyralis.tenant_id', %s, true),
                          set_config('fyralis.principal_id', %s, true)""",
                (tenant, actor),
            )

        switch("plant", "sales")
        assert db.execute("SELECT count(*) FROM tool_execution.record_follow_ups").fetchone() == (
            0,
        )
        assert db.execute(selection).fetchone() == (0,)
        with pytest.raises(InsufficientPrivilege), db.transaction():
            db.execute(
                """INSERT INTO tool_execution.record_follow_up_acceptances VALUES
                   ('plant', %s, 'finance', now())""",
                (sent.follow_up_id,),
            )
        switch("plant", "finance")
        assert db.execute(selection).fetchone() == (0,)
        assert store.inbox(principals["finance"]) == (sent,)
        insert_note = """INSERT INTO tool_execution.record_follow_up_updates
                             (tenant_id,follow_up_id,author_id,command_id,update_id,text,posted_at)
                         VALUES ('plant',%s,%s,'cmd','note','Report',now())"""
        with pytest.raises(ForeignKeyViolation), db.transaction():
            db.execute(insert_note, (sent.follow_up_id, "finance"))
        accepted = store.accept(principals["finance"], sent.follow_up_id)
        assert accepted.status == "accepted"
        assert (
            db.execute("""UPDATE tool_execution.record_follow_up_acceptances
                             SET accepted_at=now()""").rowcount
            == 0
        )
        report = store.add_update(
            principals["finance"],
            sent.follow_up_id,
            FollowUpUpdateCommand(command_id="my-note", text="Carrier called."),
        )
        notes = "SELECT text FROM tool_execution.record_follow_up_updates"
        assert db.execute(notes).fetchall() == [(report.text,)]
        assert db.execute("DELETE FROM tool_execution.record_follow_up_updates").rowcount == 0
        assert (
            db.execute("UPDATE tool_execution.record_follow_up_updates SET text='x'").rowcount == 0
        )
        assert store.updates(principals["ceo"], sent.follow_up_id) == (report,)
        with pytest.raises(InsufficientPrivilege), db.transaction():
            db.execute(insert_note, (sent.follow_up_id, "finance"))
        switch("plant", "sales")
        assert db.execute(notes).fetchall() == []
        with pytest.raises(ForeignKeyViolation), db.transaction():
            db.execute(insert_note, (sent.follow_up_id, "sales"))
        switch("unrelated", "finance")
        assert db.execute(notes).fetchall() == []

        assert db.execute(
            "SELECT count(*) FROM tool_execution.record_follow_up_acceptances"
        ).fetchone() == (0,)
        assert store.read(principals["ceo"], sent.follow_up_id).latest_update_id == report.update_id

        collections = store.issue(
            principals["ceo"],
            target.model_copy(update={"workflow": "collections", "record_label": "Invoice 10"}),
            IssueFollowUp(
                owner_id="finance",
                due_date=date(2026, 12, 4),
                command_id="invoice",
                instruction="Requester and owner only.",
            ),
        )
        store.share(principals["ceo"], collections.follow_up_id, "sales", None)
        store.accept(principals["finance"], collections.follow_up_id)
        assert store.shared(principals["sales"], collections.follow_up_id)[0].accepted_at
        assert db.execute(selection).fetchall() == [(0,)]
        private_instructions = "SELECT instruction FROM tool_execution.record_follow_ups"
        assert db.execute(private_instructions).fetchall() == []
        assert db.execute(notes).fetchall() == []
        shares = "SELECT record_label FROM tool_execution.record_follow_up_shares"
        assert db.execute(shares).fetchall() == [("Invoice 10",)]
        assert db.execute("DELETE FROM tool_execution.record_follow_up_shares").rowcount == 0
        switch("unrelated", "sales")
        assert db.execute(shares).fetchall() == []
        assert db.execute(
            "SELECT count(*) FROM tool_execution.record_follow_up_acceptances"
        ).fetchone() == (0,)
        store.revoke(principals["ceo"], collections.follow_up_id)
        assert store.shared(principals["sales"], collections.follow_up_id) == ()
        db.rollback()


def test_owner_can_report_back_after_acceptance_and_retries_do_not_duplicate(connection_factory):
    def person(name, tenant="plant"):
        return PrincipalContext(tenant_id=tenant, principal_id=name, policy_version=1)

    ceo, owner, peer = map(person, ("ceo", "finance", "sales"))
    now = datetime(2026, 12, 4, tzinfo=UTC)

    def reopen(issuer="ceo", tenant="plant"):
        mailbox = StaffQuestions(
            connection_factory, tenant, frozenset({"ceo", "finance", "sales"}), channel="web"
        )
        return RecordFollowUps(mailbox, issuer=issuer, clock=lambda: now)

    target = FollowUpRecord(
        workflow="collections",
        subscription_id="sub",
        case_id="case",
        record_key=("233",),
        record_label="Invoice 233",
        snapshot_id="snap",
        source_refs=(
            FollowUpSource(
                resource_id="r",
                artifact_id="a",
                logical_revision=1,
                evidence_id="e",
                row_numbers=(1,),
            ),
        ),
    )
    issue = IssueFollowUp(command_id="issue", owner_id="finance", due_date=date(2026, 12, 6))
    fid = reopen().issue(ceo, target, issue).follow_up_id
    note = FollowUpUpdateCommand(
        command_id="send-update", text="  Asked dealer for remittance advice. "
    )
    assert note.text == "Asked dealer for remittance advice."
    assert reopen().updates(ceo, fid) == ()
    with pytest.raises(ValueError):
        reopen().add_update(owner, fid, note)
    for bad in ("  ", "x" * 1001):
        with pytest.raises(ValueError):
            FollowUpUpdateCommand(command_id="bad", text=bad)
    accepted = reopen(None).accept(owner, fid)
    assert accepted.latest_update_id is None and accepted.updated_at is None
    now += timedelta(hours=1)
    with ThreadPoolExecutor(max_workers=3) as pool:
        sent = list(pool.map(lambda _: reopen(None).add_update(owner, fid, note), range(3)))
    first = sent[0]
    assert sent == [first] * 3
    assert (first.author_id, first.text, first.posted_at) == ("finance", note.text, now)
    assert reopen().issued(ceo)[0].latest_update_id == first.update_id
    assert reopen().inbox(owner)[0].updated_at == now
    for actor in (ceo, peer, person("finance", "other")):
        with pytest.raises(PermissionError):
            reopen().add_update(actor, fid, note)
    for store, actor in (
        (reopen(None), ceo),
        (reopen(), peer),
        (reopen(None, "other"), person("finance", "other")),
    ):
        with pytest.raises(PermissionError):
            store.updates(actor, fid)
    with pytest.raises(FollowUpConflict):
        reopen().add_update(
            owner, fid, FollowUpUpdateCommand(command_id=note.command_id, text="Changed")
        )
    fid2 = (
        reopen()
        .issue(
            ceo,
            target.model_copy(update={"case_id": "case2", "record_key": ("234",)}),
            issue.model_copy(update={"command_id": "issue2"}),
        )
        .follow_up_id
    )
    reopen(None).accept(owner, fid2)
    with pytest.raises(FollowUpConflict):
        reopen().add_update(owner, fid2, note)
    now += timedelta(hours=1)
    later = reopen(None).add_update(
        owner, fid, FollowUpUpdateCommand(command_id="second", text="Bank confirmed receipt.")
    )
    assert reopen().updates(ceo, fid) == reopen(None).updates(owner, fid) == (first, later)
    receipt = reopen().read(ceo, fid)
    assert receipt.status == "accepted" and receipt.accepted_at == accepted.accepted_at
    assert receipt.latest_update_id == later.update_id and receipt.updated_at == now
    assert (
        note.text not in receipt.model_dump_json() and later.text not in receipt.model_dump_json()
    )
    assert reopen(None).add_update(owner, fid, note) == first
    for i in range(49):
        recent = reopen(None).add_update(
            owner, fid, FollowUpUpdateCommand(command_id=f"n{i}", text=f"Note {i}")
        )
    window = reopen().updates(ceo, fid)
    assert len(window) == 50 and window[0] == later and window[-1] == recent
