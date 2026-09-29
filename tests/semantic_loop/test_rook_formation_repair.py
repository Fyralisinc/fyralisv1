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


@pytest.mark.parametrize(
    "action", ["correct", "withdraw", "omit", "weaken", "outside", "withdraw_only"]
)
def test_historical_owner_diagnostic_repair_runtime_and_transport(
    connection_factory, tenant, instant, action
):
    from fyralis.semantic_loop import StateEntryEpistemicForm
    from tests.retrieval.conftest import bind_objects, commit_evidence, register_object

    clock = FrozenClock(instant)
    ledger = EvidenceLedger(connection_factory, clock=clock)
    registry = ObjectRegistry(connection_factory, ledger, clock=clock)
    viewer = principal(tenant)
    atlas = register_object(registry, tenant, "Atlas", "atlas")
    other = register_object(registry, tenant, "Other", "other")
    sources = []
    for index, (content, owner) in enumerate(
        [
            ("Atlas requires latency below 250 ms. Atlas retention remains unresolved.", atlas),
            ("Other retention remains unresolved.", other),
        ]
    ):
        evidence = commit_evidence(
            ledger,
            tenant,
            source="repair-control",
            item=str(index),
            content=content,
            attributes=(("native_signal_type", "rook_fixture.slack.content"),),
        )
        bind_objects(registry, evidence, (owner,), viewer)
        sources.append(evidence)
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("repair-" + action),
            trigger_evidence_ids=tuple(e.evidence_id for e in sources),
        ),
    )

    class Provider:
        count = 0

        def deliberate(self, request):
            self.count += 1
            handles = {e.content: e.handle for e in request.context.visible_evidence}
            obj = next(
                o.handle for o in request.context.resolved_objects if o.canonical_name == "Atlas"
            )
            if self.count == 1:
                good = StateEntryAdd(
                    dimension="acceptance",
                    statement="Atlas requires latency below 250 ms.",
                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                    basis_evidence_handles=(handles[sources[0].candidate.content],),
                )
                bad = StateEntryAdd(
                    dimension="retention",
                    statement="Atlas retention remains unresolved.",
                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                    basis_evidence_handles=(handles[sources[1].candidate.content],),
                )
                withdrawal = (
                    (StateAddWithdrawal(dimension="invented", reason="Not established."),)
                    if action == "outside"
                    else ()
                )
                self.call = UpdateObjectStateCall(
                    object=obj,
                    add=(bad,) if action == "withdraw_only" else (good, bad),
                    withdraw_add=withdrawal,
                )
                return SemanticTurnResponse(calls=(self.call,))
            assert self.count == 2
            assert request.repair_scope is not None
            index = 1 if action == "withdraw_only" else 2
            assert request.repair_scope.issues[0].code.endswith(f"[add_{index}]")
            assert (
                "withdraw_add"
                in _call_schema(request, SemanticToolName.UPDATE_OBJECT_STATE)["properties"]
            )
            call = self.call
            if action == "correct":
                call = call.model_copy(
                    update={
                        "add": (
                            call.add[0],
                            call.add[1].model_copy(
                                update={
                                    "basis_evidence_handles": (
                                        handles[sources[0].candidate.content],
                                    )
                                }
                            ),
                        )
                    }
                )
            else:
                remaining = () if action == "withdraw_only" else call.add[:1]
                if action == "weaken":
                    remaining = (
                        remaining[0].model_copy(update={"statement": "Atlas has targets."}),
                    )
                call = call.model_copy(
                    update={
                        "add": remaining,
                        "withdraw_add": ()
                        if action == "omit"
                        else (
                            StateAddWithdrawal(
                                dimension="retention",
                                reason="The selected basis concerns Other, not Atlas.",
                            ),
                        ),
                    }
                )
            from fyralis.providers.codex_cli import _compact_semantic_call

            raw = {"calls": [_compact_semantic_call(call.model_dump(mode="json"))]}
            for addition in raw["calls"][0]["add"]:
                for key in set(addition) - {
                    "dimension",
                    "epistemic_form",
                    "statement",
                    "basis_evidence_handles",
                }:
                    addition.pop(key)
            return _parse_transport_response(request, json.dumps(raw).encode())

    class HistoricalAdmission(TrustedAdmission):
        """Inject the retired diagnostic to qualify replay of old repair scopes only."""

        def bind_object_states(self, calls, context, *args, **kwargs):
            from fyralis.semantic_loop.admission import GroundingAdmissionError

            evidence = {e.handle: e for e in context.evidence}
            objects = {o.handle: o.object_id for o in context.objects}
            for call in calls:
                bad = tuple(
                    f"add_{i}"
                    for i, addition in enumerate(call.add, 1)
                    if not any(
                        objects[call.object] in evidence[h].bound_object_ids
                        for h in addition.basis_evidence_handles
                    )
                )
                if bad:
                    raise GroundingAdmissionError(
                        "object_state_entry_basis_not_bound_to_target", bad
                    )
            return super().bind_object_states(calls, context, *args, **kwargs)

    provider = Provider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        HistoricalAdmission(ledger, registry),
        MemoryLedger(connection_factory, clock=clock),
        PostgresRunJournal(connection_factory, clock=clock),
        object_state_store=PostgresObjectLocalStateStore(connection_factory, clock=clock),
    )
    request = _request(tenant, viewer, context)
    outcome = loop.run(request)
    failures = {
        "omit": "repair_add_unaccounted",
        "weaken": "repair_unaffected_operations_changed",
        "outside": "state_add_withdrawal_outside_repair",
    }
    if action in failures:
        assert outcome.error_code == failures[action], outcome
    elif action == "withdraw_only":
        assert outcome.disposition == SemanticDisposition.COMPLETED_NO_CHANGE, outcome
    else:
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
    with connection_factory() as conn:
        saved = conn.execute(
            "SELECT dimension,statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchall()
    assert len(saved) == (2 if action == "correct" else 1 if action == "withdraw" else 0)
    if saved:
        assert (
            dict(saved)["acceptance"] == "Attributed report: Atlas requires latency below 250 ms."
        )
    if action in {"withdraw", "withdraw_only"}:
        with connection_factory() as conn:
            response = conn.execute(
                "SELECT response_json FROM semantic_runs.attempts WHERE attempt_number = 2"
            ).fetchone()[0]
        assert response["calls"][0]["withdraw_add"][0]["reason"] == (
            "The selected basis concerns Other, not Atlas."
        )
    before = provider.count
    assert loop.run(request).replayed
    assert provider.count == before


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
