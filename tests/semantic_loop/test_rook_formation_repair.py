"""Recorded proposal qualification and generic repair-accountability controls; no live provider."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, HandleKind, RunHandle, RunId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.providers.codex_cli import _call_schema, _parse_transport_response, _prompt
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticDisposition,
    SemanticLoop,
    SemanticTurnResponse,
    StateAddWithdrawal,
    StateEntryAdd,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.runtime import (
    _pending_from_error,
    _recombine_repair,
    _repair_needed_for_issues,
    _StructuralResponse,
)
from fyralis.semantic_loop.types import SemanticToolName
from scripts.prepare_rook_demo import STAGE, source_rows
from scripts.rook_demo_inputs import append_fixed
from tests.retrieval.conftest import principal
from tests.support.semantic_loop_runtime_repair_projection import _request


def proposed():
    return UpdateObjectStateCall(
        object=RunHandle(kind=HandleKind.OBJECT, token="atlas"),
        add=tuple(
            StateEntryAdd(
                dimension=dimension,
                statement=statement,
                basis_evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="e"),),
            )
            for dimension, statement in (
                ("acceptance", "Atlas requires latency below 250 ms."),
                ("retention", "Atlas retention remains unresolved."),
            )
        ),
    )


def pending(call, *, located=True):
    return _repair_needed_for_issues(
        (call,),
        [(1, "object_state_entry_basis_not_bound_to_target" + ("[add_2]" if located else ""))],
        (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.ABSTAIN),
    ).pending


@pytest.mark.parametrize("restart", [False, True])
def test_located_repair_preserves_neighbors_and_requires_withdrawal(restart):
    call = proposed()
    scope = pending(call)
    if restart:
        scope = _pending_from_error(
            scope.original_calls, scope.error_code, scope.scope.allowed_replacement_tools
        )
    dropped = call.model_copy(update={"add": call.add[:1]})
    with pytest.raises(_StructuralResponse, match="repair_add_unaccounted"):
        _recombine_repair(scope, (dropped,))
    explained = dropped.model_copy(
        update={
            "withdraw_add": (
                StateAddWithdrawal(
                    dimension="retention",
                    reason="The issued sources do not establish Atlas as the subject.",
                ),
            )
        }
    )
    assert _recombine_repair(scope, (explained,)) == (explained,)
    weakened = explained.model_copy(
        update={
            "add": (call.add[0].model_copy(update={"statement": "Atlas has acceptance targets."}),)
        }
    )
    with pytest.raises(_StructuralResponse, match="repair_unaffected_operations_changed"):
        _recombine_repair(scope, (weakened,))
    assert _recombine_repair(scope, (call,)) == (call,)
    reordered = call.model_copy(update={"add": tuple(reversed(call.add))})
    with pytest.raises(_StructuralResponse, match="repair_unaffected_operations_changed"):
        _recombine_repair(scope, (reordered,))


@pytest.mark.parametrize("dimension", ["invented", "acceptance"])
def test_cannot_withdraw_unknown_or_retained_addition(dimension):
    call = proposed()
    replacement = call.model_copy(
        update={"withdraw_add": (StateAddWithdrawal(dimension=dimension, reason="No support."),)}
    )
    with pytest.raises(_StructuralResponse, match="repair_add_withdrawal_invalid"):
        _recombine_repair(pending(call), (replacement,))


def test_unlocated_repair_also_cannot_silently_drop_new_knowledge():
    call = proposed()
    with pytest.raises(_StructuralResponse, match="repair_add_unaccounted"):
        _recombine_repair(
            pending(call, located=False), (call.model_copy(update={"add": call.add[:1]}),)
        )


@pytest.mark.parametrize("action", ["outside", "withdraw", "withdraw_only"])
def test_current_unissued_basis_withdrawal_is_scoped_durable_and_replayable(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    action,
):
    from tests.support.semantic_loop_runtime_loop import _seed_assimilation

    retrieval = PostgresRetrieval(connection_factory)
    context, viewer, basis = _seed_assimilation(
        retrieval,
        evidence_ledger,
        object_registry,
        tenant,
        run_id="current-withdrawal-" + action,
        content="Atlas is approved. Atlas retention remains unresolved.",
    )
    neighbor = StateEntryAdd(
        dimension="approval",
        statement="Atlas is approved.",
        basis_evidence_handles=(basis,),
    )
    mistaken = StateEntryAdd(
        dimension="retention",
        statement="Atlas retention remains unresolved.",
        basis_evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="h_unissued"),),
    )
    withdrawal = StateAddWithdrawal(
        dimension=mistaken.dimension, reason="The cited Evidence handle was never issued."
    )
    original = UpdateObjectStateCall(
        object=context.resolved_objects[0].handle,
        add=(mistaken,) if action == "withdraw_only" else (neighbor, mistaken),
        withdraw_add=(
            (StateAddWithdrawal(dimension="not-an-add", reason="Outside any repair."),)
            if action == "outside"
            else ()
        ),
    )

    class Model:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            if self.calls == 1:
                return SemanticTurnResponse(calls=(original,))
            assert self.calls == 2
            assert turn.repair_scope.invalid_calls == (original,)
            assert turn.repair_scope.issues
            return SemanticTurnResponse(
                calls=(
                    original.model_copy(
                        update={
                            "add": () if action == "withdraw_only" else (neighbor,),
                            "withdraw_add": (withdrawal,),
                        }
                    ),
                )
            )

    model = Model()
    loop = SemanticLoop(
        model,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=PostgresObjectLocalStateStore(
            connection_factory, clock=FrozenClock(instant)
        ),
    )
    request = _request(tenant, viewer, context)
    outcome = loop.run(request)
    if action == "outside":
        assert outcome.error_code == "state_add_withdrawal_outside_repair", outcome
        assert model.calls == 1
    else:
        assert outcome.disposition == (
            SemanticDisposition.COMPLETED_NO_CHANGE
            if action == "withdraw_only"
            else SemanticDisposition.COMPLETED_WITH_WRITES
        ), outcome
        assert outcome.semantic_repairs == 1 and model.calls == 2
        with connection_factory() as connection:
            response = connection.execute(
                "SELECT response_json FROM semantic_runs.attempts WHERE attempt_number=2"
            ).fetchone()[0]
        assert response["calls"][0]["withdraw_add"] == [withdrawal.model_dump(mode="json")]
    with connection_factory() as connection:
        saved = connection.execute(
            "SELECT dimension, statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchall()
    assert saved == ([(neighbor.dimension, neighbor.statement)] if action == "withdraw" else [])
    calls = model.calls
    assert loop.run(request).replayed
    assert model.calls == calls


def test_recorded_fifteen_additions_pass_corrected_sources_and_real_admission(
    connection_factory, tenant
):
    rows = source_rows()[:18]
    catalog = json.loads((STAGE / "identities.json").read_text())
    bindings = {b["record_id"]: b for b in json.loads((STAGE / "bindings.json").read_text())}
    now = datetime.fromisoformat(rows[-1]["available_at"])
    clock = FrozenClock(now)
    ledger = EvidenceLedger(connection_factory, clock=clock)
    registry = ObjectRegistry(connection_factory, ledger, clock=clock)
    saved = []
    for row in rows:
        result, _ = append_fixed(
            row,
            bindings[row["record_id"]],
            catalog,
            tenant=tenant,
            evidence=ledger,
            registry=registry,
            now=now,
        )
        saved.append(result.evidence.evidence_id)
    viewer = principal(tenant)
    retrieval = PostgresRetrieval(connection_factory)
    from fyralis.retrieval import RetrievalBudget

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("rook-fixed-proposal"),
            trigger_evidence_ids=tuple(saved),
            budget=RetrievalBudget(max_characters=100_000),
        ),
    )
    by_content = {r["content"]: r["record_id"] for r in rows}
    proposal = json.loads(
        (Path(__file__).parent / "fixtures/rook_first18_state_proposal.json").read_text()
    )

    class Provider:
        def deliberate(self, request):
            # A second call would hide an admission failure behind another repair.
            assert request.repair_scope is None, (
                request.repair_scope.issues,
                {o.handle.token: o.canonical_name for o in request.context.resolved_objects},
            )
            evidence = {
                by_content[e.content]: e.handle.token for e in request.context.visible_evidence
            }
            objects = {o.canonical_name: o.handle.token for o in request.context.resolved_objects}
            raw = []
            for original in proposal["calls"]:
                call = json.loads(json.dumps(original))
                call["object"] = objects[call["object"]]
                for addition in call["add"]:
                    addition["basis_evidence_handles"] = [
                        evidence[h] for h in addition["basis_evidence_handles"]
                    ]
                raw.append(call)
            text = _prompt(request)
            assert '"surface":"#proj-relay"' in text
            assert '"parent_item_id":"S004"' in text
            assert (
                "withdraw_add"
                not in _call_schema(request, SemanticToolName.UPDATE_OBJECT_STATE)["properties"]
            )
            return _parse_transport_response(request, json.dumps({"calls": raw}).encode())

    store = PostgresObjectLocalStateStore(connection_factory, clock=clock)
    outcome = SemanticLoop(
        Provider(),
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        MemoryLedger(connection_factory, clock=clock),
        PostgresRunJournal(connection_factory, clock=clock),
        object_state_store=store,
    ).run(_request(tenant, viewer, context))
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
    assert outcome.semantic_repairs == 0
    assert outcome.object_state_receipt is not None
    # Actual persisted versions, not just provider output.
    with connection_factory() as connection:
        entries = connection.execute(
            "SELECT dimension, statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchall()
    assert len(entries) == 15
    state = dict(entries)
    assert "replay retention and deletion policy" in state
    assert "Tidal pagination defect" in state
    assert "250 ms" in state["pilot acceptance and dependencies"]
    assert "2 seconds" in state["pilot acceptance and dependencies"]
    assert "zero duplicate" in state["pilot acceptance and dependencies"]
    assert "Tomas Silva was only proposed" in state["pilot responsibilities"]
    assert "Jonah Reed" in state["pilot responsibilities"]
    replay = SemanticLoop(
        Provider(),
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        MemoryLedger(connection_factory, clock=clock),
        PostgresRunJournal(connection_factory, clock=clock),
        object_state_store=store,
    ).run(_request(tenant, viewer, context))
    assert replay.replayed
    assert replay.model_copy(update={"replayed": False}) == outcome


@pytest.mark.parametrize("restart", [False, True])
def test_mixed_grounding_scope_freezes_only_valid_neighbors(restart):
    first = proposed()
    call = first.model_copy(
        update={
            "add": (*first.add, first.add[0].model_copy(update={"dimension": "valid neighbor"}))
        }
    )
    scope = _repair_needed_for_issues(
        (call,),
        [
            (
                1,
                "object_state_entry_grounding_failed[add_1:object_state_entry_basis_not_bound_to_target,"
                "add_2:person_identity_not_authorized]",
            )
        ],
        (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.ABSTAIN),
    ).pending
    if restart:
        scope = _pending_from_error(
            scope.original_calls, scope.error_code, scope.scope.allowed_replacement_tools
        )
    corrected = call.model_copy(
        update={
            "add": (
                call.add[0].model_copy(
                    update={"statement": "Atlas requires latency below 200 ms."}
                ),
                call.add[1].model_copy(
                    update={"statement": "Atlas retention policy needs review."}
                ),
                call.add[2],
            )
        }
    )
    assert _recombine_repair(scope, (corrected,)) == (corrected,)
    changed_neighbor = corrected.model_copy(
        update={
            "add": (
                *corrected.add[:2],
                corrected.add[2].model_copy(update={"statement": "Atlas changed."}),
            )
        }
    )
    with pytest.raises(_StructuralResponse, match="repair_unaffected_operations_changed"):
        _recombine_repair(scope, (changed_neighbor,))
