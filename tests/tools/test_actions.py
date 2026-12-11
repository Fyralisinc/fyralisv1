"""Real PostgreSQL crash/replay boundaries without company DBs or provider calls."""

import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.tools import PostgresActionExecutor, ToolDispatcher
from fyralis.tools.reconciliation import confirmed_readback
from tests.tools.test_dispatch import NOW, Output, P, request, setup


@pytest.fixture(scope="module")
def action_database():
    admin = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    name = "fyralis_tool_actions_" + uuid.uuid4().hex[:12]
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = conn.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    dsn = make_conninfo(admin, dbname=name)
    try:
        with psycopg.connect(dsn) as conn:
            conn.execute(Path("migrations/tool_execution/001_actions.sql").read_text())
            conn.execute(
                Path("migrations/tool_execution/010_action_reconciliation.sql").read_text()
            )
            conn.execute(Path("migrations/tool_execution/014_effect_identity.sql").read_text())
        yield lambda: psycopg.connect(dsn)
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            assert conn.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone() == (oid,)
            assert conn.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (oid,)
            ).fetchone() == (0,)
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
            assert (
                conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
                is None
            )


def dispatcher(state, binding, executor):
    d = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda p, t: state["grant"],
        effects=executor,
        clock=FrozenClock(NOW),
    )
    d.register(binding)
    return d


def test_lost_ack_reconcile_restart_and_replay_without_duplicate(action_database):
    _, state, binding = setup("write")
    remote = {}

    def lost(ctx, args):
        remote[ctx.command_id] = Output(text="confirmed:" + args.resource_id)
        state["calls"].append(ctx.command_id)
        raise TimeoutError("lost acknowledgment")

    def readback(ctx, args):
        return remote.get(ctx.command_id)

    b = replace(binding, invoke=lost, reconcile=confirmed_readback(readback))
    d = dispatcher(state, b, PostgresActionExecutor(action_database))
    assert d.invoke(P, request(command="lost")).status == "uncertain"
    restarted = dispatcher(state, b, PostgresActionExecutor(action_database))
    assert restarted.invoke(P, request(command="lost")).status == "uncertain"
    result = restarted.invoke(P, request(command="lost"), reconcile=True)
    assert result.status == "completed"
    assert restarted.invoke(P, request(command="lost")).data_json == result.data_json
    assert state["calls"] == ["lost"]
    with action_database() as conn:
        statuses = conn.execute(
            "SELECT status FROM tool_execution.action_events "
            "WHERE command_id='lost' ORDER BY version"
        ).fetchall()
    assert statuses == [("prepared",), ("submitted",), ("uncertain",), ("confirmed",)]


def test_concurrent_same_command_claims_once_and_rejects_changed_intent(action_database):
    _, state, b = setup("write")
    executor = PostgresActionExecutor(action_database)
    d = dispatcher(state, b, executor)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: d.invoke(P, request(command="concurrent")), range(8)))
    assert len(state["calls"]) == 1
    assert any(r.status == "completed" for r in results)
    assert (
        d.invoke(P, request('{"resource_id":"F-1","count":2}', command="concurrent")).feedback.code
        == "action_conflict"
    )
    assert len(state["calls"]) == 1


def test_revoked_effect_owner_releases_prepared_follower_with_no_effect_proof(action_database):
    _, authority, binding = setup("write")
    other = P.model_copy(update={"principal_id": PrincipalId("follower")})
    grants = {
        P.principal_id: authority["grant"],
        other.principal_id: authority["grant"].model_copy(
            update={"principal_id": other.principal_id},
        ),
    }
    owner_entered = Event()
    follower_waiting = Event()
    outputs = {}

    def publish(context, arguments):
        if context.command_id == "owner":
            owner_entered.set()
            assert follower_waiting.wait(5)
        context.check_dispatch()
        authority["calls"].append(context.command_id)
        result = Output(text=arguments.resource_id)
        outputs[context.effect_token] = result
        return result

    binding = replace(
        binding,
        invoke=publish,
        effect_key=lambda _: "publication:1",
        reconcile=confirmed_readback(lambda context, _: outputs.get(context.effect_token)),
    )

    def reopen():
        dispatcher = ToolDispatcher(
            connections=lambda _: authority["connection"],
            grants=lambda actor, _: grants[actor.principal_id],
            effects=PostgresActionExecutor(action_database),
            clock=FrozenClock(NOW),
        )
        dispatcher.register(binding)
        return dispatcher

    original = request(command="follower")
    with ThreadPoolExecutor(max_workers=1) as pool:
        owner = pool.submit(reopen().invoke, P, request(command="owner"))
        assert owner_entered.wait(5)
        try:
            assert reopen().invoke(other, original).status == "uncertain"
            assert reopen().invoke(other, original, reconcile=True).status == "uncertain"
            assert not authority["calls"]
            grants[P.principal_id] = grants[P.principal_id].model_copy(update={"revoked": True})
        finally:
            follower_waiting.set()
        assert owner.result(timeout=5).status == "rejected"

    recovered = reopen().invoke(other, original, reconcile=True)
    assert recovered.status == "rejected" and recovered.feedback.code == "effect_not_performed"
    assert reopen().invoke(other, original, reconcile=True) == recovered
    assert not authority["calls"]
    with action_database() as conn:
        rows = conn.execute(
            "SELECT command_id,status,owns_effect,reconciliation_json FROM tool_execution.actions "
            "WHERE command_id IN ('owner','follower') ORDER BY command_id"
        ).fetchall()
    follower, owner = rows
    assert follower[:3] == ("follower", "failed", False)
    assert json.loads(follower[3])["terminal_status"] == "shared_owner_ended_before_effect"
    assert owner == ("owner", "failed", True, None)

    corrected = request(command="follower-correction").model_copy(
        update={"corrects_command_id": original.command_id},
    )
    completed = reopen().invoke(other, corrected)
    assert completed.status == "completed"
    assert reopen().invoke(other, corrected) == completed
    assert authority["calls"] == ["follower-correction"]


def test_same_native_resource_in_two_accounts_has_separate_effects(action_database):
    from fyralis.foundation import AccessLabel
    from fyralis.tools import ToolResource

    executor = PostgresActionExecutor(action_database)
    calls = []

    def account(key):
        _, state, binding = setup("write")
        state["connection"] = state["connection"].model_copy(update={"connection_id": key})
        state["grant"] = state["grant"].model_copy(update={"connection_id": key})
        saved = {}

        def resolve(context, arguments):
            return (
                ToolResource(
                    connection_id=context.connection.connection_id,
                    resource_id=arguments.resource_id,
                    role="target",
                    label=AccessLabel(tenant_id=context.principal.tenant_id),
                ),
            )

        def write(context, arguments):
            context.check_dispatch()
            calls.append((context.connection.connection_id, arguments.resource_id))
            output = Output(text=context.connection.connection_id)
            saved[arguments.resource_id] = output
            return output

        return dispatcher(
            state,
            replace(
                binding,
                connection_id=key,
                resolve=resolve,
                invoke=write,
                reconcile=confirmed_readback(lambda _, arguments: saved.get(arguments.resource_id)),
                effect_key=lambda arguments: arguments.resource_id,
            ),
            executor,
        )

    a, b = account("tenant-account-a"), account("tenant-account-b")
    one, two = request(command="account-a-write"), request(command="account-b-write")
    first, second = a.invoke(P, one), b.invoke(P, two)
    assert first.status == second.status == "completed"
    assert first.data_json != second.data_json
    assert b.invoke(P, one, reconcile=True).feedback.code == "action_conflict"
    assert a.invoke(P, one).data_json == first.data_json
    assert b.invoke(P, two).data_json == second.data_json
    assert calls == [("tenant-account-a", "F-1"), ("tenant-account-b", "F-1")]


def test_revoke_after_durable_claim_prevents_remote_dispatch(action_database):
    _, state, b = setup("write")

    class RevokingExecutor(PostgresActionExecutor):
        def _transition(self, context, row, status, **kwargs):
            changed = super()._transition(context, row, status, **kwargs)
            if changed and status == "submitted":
                state["grant"] = state["grant"].model_copy(update={"revoked": True})
            return changed

    d = dispatcher(state, b, RevokingExecutor(action_database))
    assert d.invoke(P, request(command="revoked")).status == "rejected"
    assert not state["calls"]
    with action_database() as conn:
        assert conn.execute(
            "SELECT status FROM tool_execution.actions WHERE command_id='revoked'"
        ).fetchone() == ("failed",)


def test_invalid_provider_request_can_be_corrected_under_new_identity(action_database):
    from fyralis.tools import ToolRejected

    _, state, b = setup("write")
    state["error"] = ToolRejected("invalid_transition", "Choose an available transition.")
    d = dispatcher(state, b, PostgresActionExecutor(action_database))
    assert d.invoke(P, request(command="invalid")).feedback.code == "invalid_transition"
    state["error"] = None
    corrected = request(command="corrected").model_copy(update={"corrects_command_id": "invalid"})
    assert d.invoke(P, corrected).status == "completed"
    assert d.invoke(P, request(command="invalid")).feedback.code == "action_not_dispatchable"


def test_uncertain_effect_cannot_be_corrected_as_a_new_write(action_database):
    _, state, binding = setup("write")
    state["error"] = TimeoutError("effect status unknown")
    d = dispatcher(state, binding, PostgresActionExecutor(action_database))
    assert d.invoke(P, request(command="original-uncertain")).status == "uncertain"
    state["error"] = None
    correction = request(command="unsafe-correction").model_copy(
        update={"corrects_command_id": "original-uncertain"}
    )
    assert d.invoke(P, correction).feedback.code == "action_conflict"
    assert state["calls"] == ["original-uncertain"]


def test_changed_resource_after_claim_has_actionable_correction(action_database):
    from fyralis.foundation import AccessLabel
    from fyralis.tools import ToolResource

    _, state, binding = setup("write")
    target = ToolResource(
        connection_id="jira",
        resource_id="F-1",
        role="target",
        label=AccessLabel(tenant_id=P.tenant_id),
        revision="R1",
    )
    state["resources"] = (target,)

    class ChangingExecutor(PostgresActionExecutor):
        def _transition(self, context, row, status, **kwargs):
            changed = super()._transition(context, row, status, **kwargs)
            if changed and status == "submitted":
                state["resources"] = (target.model_copy(update={"revision": "R2"}),)
            return changed

    d = dispatcher(state, binding, ChangingExecutor(action_database))
    assert d.invoke(P, request(command="stale-resource")).feedback.code == "inputs_changed"
    assert not state["calls"]
    corrected = request(command="fresh-resource").model_copy(
        update={"corrects_command_id": "stale-resource"}
    )
    assert d.invoke(P, corrected).status == "completed"


def test_revocation_after_acknowledgment_preserves_uncertainty_until_readback(action_database):
    _, state, binding = setup("write")
    remote = {}

    def write(ctx, args):
        remote[ctx.command_id] = Output(text="actually written")
        state["calls"].append(ctx.command_id)
        ctx.acknowledge('{"native_id":"operation-1"}')
        state["grant"] = state["grant"].model_copy(update={"revoked": True})
        ctx.check_dispatch()
        raise AssertionError("Revoked readback must stop")

    b = replace(
        binding,
        invoke=write,
        reconcile=confirmed_readback(lambda ctx, args: remote[ctx.command_id]),
    )
    d = dispatcher(state, b, PostgresActionExecutor(action_database))
    req = request(command="revoked-after-ack")
    assert d.invoke(P, req).status == "uncertain"
    with action_database() as conn:
        assert conn.execute(
            "SELECT status FROM tool_execution.actions WHERE command_id='revoked-after-ack'"
        ).fetchone() == ("uncertain",)
    state["grant"] = state["grant"].model_copy(update={"revoked": False})
    assert d.invoke(P, req, reconcile=True).status == "completed"
    assert state["calls"] == ["revoked-after-ack"]


def test_read_only_reconciliation_after_rotation_keeps_original_provider_identity(action_database):
    _, state, binding = setup("write")
    remote = {}

    def lost(context, args):
        remote[args.resource_id] = Output(text="fixed")
        state["calls"].append(context.command_id)
        raise TimeoutError("lost acknowledgment")

    binding = replace(
        binding, invoke=lost, reconcile=confirmed_readback(lambda c, a: remote.get(a.resource_id))
    )
    d = dispatcher(state, binding, PostgresActionExecutor(action_database))
    original = request(command="rotate-uncertain")
    assert d.invoke(P, original).status == "uncertain"
    state["connection"] = state["connection"].model_copy(update={"generation": 2})
    state["grant"] = state["grant"].model_copy(
        update={"connection_generation": 2, "effect": "reconcile"}
    )
    assert not d.discover(P)
    assert d.invoke(P, request(command="cannot-post")).feedback.code == "not_authorized"
    assert d.invoke(P, original, reconcile=True).status == "completed"
    assert state["calls"] == ["rotate-uncertain"]
