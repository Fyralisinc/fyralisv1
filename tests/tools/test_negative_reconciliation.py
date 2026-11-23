"""Authoritative no-effect settlement and linked correction through native dispatch."""

import hashlib
from dataclasses import replace

import pytest

from fyralis.tools import PostgresActionExecutor, UnknownReadback
from fyralis.tools.reconciliation import NoEffectEvidence, NotPerformedReadback
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, Output, P, request, setup


def test_terminal_no_effect_settles_original_and_allows_explicit_linked_correction(action_database):
    _, state, binding = setup("write")
    submitted = []

    def uncertain(ctx, args):
        submitted.append(ctx.command_id)
        raise TimeoutError("Lost before effect")

    def absent(ctx, args):
        return NotPerformedReadback(
            NoEffectEvidence(
                intent_digest=ctx.intent_digest,
                source_reference="provider:terminal-operation-status:operation1",
                terminal_status="rejected_before_execution",
                completion_impossible=True,
                observed_at=NOW,
            )
        )

    binding = replace(binding, invoke=uncertain, reconcile=absent)
    native = dispatcher(state, binding, PostgresActionExecutor(action_database))
    original = request(command="definitively-not-performed")
    assert native.invoke(P, original).status == "uncertain"
    settled = native.invoke(P, original, reconcile=True)
    assert settled.status == "rejected" and settled.feedback.code == "effect_not_performed"
    restarted = dispatcher(
        state,
        replace(binding, invoke=lambda c, a: Output(text="corrected")),
        PostgresActionExecutor(action_database),
    )
    correction = request(command="explicit-correction").model_copy(
        update={"corrects_command_id": original.command_id}
    )
    result = restarted.invoke(P, correction)
    assert result.status == "completed"
    assert restarted.invoke(P, correction).data_json == result.data_json
    assert submitted == [original.command_id]
    with action_database() as conn:
        assert conn.execute(
            "SELECT status FROM tool_execution.actions WHERE command_id=%s", (original.command_id,)
        ).fetchone() == ("failed",)


@pytest.mark.parametrize("mode", ["unknown", "foreign", "partial"])
def test_nondefinitive_readback_keeps_original_uncertain_and_blocks_correction(
    action_database, mode
):
    _, state, binding = setup("write")

    def lost(ctx, args):
        raise TimeoutError("Unconfirmed effect")

    def readback(ctx, args):
        if mode == "unknown":
            return UnknownReadback()
        return NotPerformedReadback(
            NoEffectEvidence(
                intent_digest="0" * 64 if mode == "foreign" else ctx.intent_digest,
                source_reference="provider:status",
                terminal_status="not_found",
                completion_impossible=mode != "partial",
                observed_at=NOW,
            )
        )

    d = dispatcher(
        state,
        replace(binding, invoke=lost, reconcile=readback),
        PostgresActionExecutor(action_database),
    )
    original = request(command="unsettled-" + mode)
    assert d.invoke(P, original).status == "uncertain"
    assert d.invoke(P, original, reconcile=True).status == "uncertain"
    correction = request(command="blocked-correction-" + mode).model_copy(
        update={"corrects_command_id": original.command_id}
    )
    assert d.invoke(P, correction).feedback.code == "action_conflict"


@pytest.mark.parametrize("fault", ["before_commit", "after_commit"])
def test_negative_settlement_fault_recovers_original_proof_without_write_replay(
    action_database, fault
):
    _, state, binding = setup("write")
    writes = []

    def lost(ctx, args):
        writes.append(ctx.command_id)
        raise TimeoutError("Unknown")

    def absent(ctx, args):
        return NotPerformedReadback(
            NoEffectEvidence(
                intent_digest=ctx.intent_digest,
                source_reference="provider:terminal:fault",
                terminal_status="permanently_rejected",
                completion_impossible=True,
                observed_at=NOW,
            )
        )

    binding = replace(binding, invoke=lost, reconcile=absent)

    class LostSettlement(PostgresActionExecutor):
        def _transition(self, context, row, status, **kwargs):
            result = super()._transition(context, row, status, **kwargs)
            if status == "failed" and kwargs.get("reconciliation") is not None:
                raise TimeoutError("Lost after commit")
            return result

    d = dispatcher(
        state,
        binding,
        LostSettlement(action_database)
        if fault == "after_commit"
        else PostgresActionExecutor(action_database),
    )
    original = request(command="negative-fault-" + fault)
    assert d.invoke(P, original).status == "uncertain"
    if fault == "before_commit":
        with action_database() as conn:
            conn.execute(
                "CREATE FUNCTION block_negative() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.status='failed' THEN RAISE EXCEPTION 'controlled settlement rollback'; END IF; RETURN NEW; END $$"
            )
            conn.execute(
                "CREATE TRIGGER block_negative BEFORE INSERT ON tool_execution.action_events FOR EACH ROW EXECUTE FUNCTION block_negative()"
            )
    assert d.invoke(P, original, reconcile=True).status == "uncertain"
    if fault == "before_commit":
        with action_database() as conn:
            assert conn.execute(
                "SELECT status,reconciliation_json FROM tool_execution.actions WHERE command_id=%s",
                (original.command_id,),
            ).fetchone() == ("uncertain", None)
            conn.execute("DROP TRIGGER block_negative ON tool_execution.action_events")
            conn.execute("DROP FUNCTION block_negative()")
    restarted = dispatcher(state, binding, PostgresActionExecutor(action_database))
    recovered = restarted.invoke(P, original, reconcile=True)
    assert recovered.status == "rejected" and recovered.feedback.code == "effect_not_performed"
    assert writes == [original.command_id]
    with action_database() as conn:
        row = conn.execute(
            "SELECT intent_json,reconciliation_json FROM tool_execution.actions WHERE command_id=%s",
            (original.command_id,),
        ).fetchone()
        event = conn.execute(
            "SELECT reconciliation_json FROM tool_execution.action_events WHERE command_id=%s AND status='failed'",
            (original.command_id,),
        ).fetchall()
    assert event == [(row[1],)]
    import json

    assert json.loads(row[1])["intent_digest"] == hashlib.sha256(row[0].encode()).hexdigest()
