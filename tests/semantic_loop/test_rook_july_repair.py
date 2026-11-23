"""Saved July14/15 failures: scoped repair, real admission and abstention accounting."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalBudget
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticDisposition,
    SemanticLoop,
    SemanticTurnResponse,
    StateAddWithdrawal,
    TrustedAdmission,
)
from fyralis.semantic_loop.runtime import (
    _pending_from_error,
    _recombine_repair,
    _StructuralResponse,
)
from fyralis.semantic_loop.types import SemanticToolName
from scripts.prepare_rook_demo import STAGE, source_rows
from scripts.rook_demo_inputs import append_fixed
from tests.retrieval.conftest import principal
from tests.support.semantic_loop_runtime_repair_projection import _request

CASES = json.loads((Path(__file__).parent / "fixtures/rook_july14_15_grounding.json").read_text())


@pytest.mark.parametrize("restart", [False, True])
def test_recorded_july14_scoped_withdrawal_preserves_all_neighbors(restart):
    case = CASES["july14"]
    original = SemanticTurnResponse.model_validate(case["responses"][0]).calls
    pending = _pending_from_error(
        original,
        "semantic_repair[1,5]|" + case["issues"],
        (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.ABSTAIN),
    )
    if restart:
        pending = _pending_from_error(
            pending.original_calls, pending.error_code, pending.scope.allowed_replacement_tools
        )
    loom, relay = original[0], original[4]
    # The recorded causal ADD has no owner-bound basis. Explicit withdrawal preserves its
    # valid sibling measurement; this test does not pretend to adjudicate the causal claim.
    replacements = (
        loom.model_copy(
            update={
                "add": loom.add[:1],
                "withdraw_add": (
                    StateAddWithdrawal(
                        dimension=loom.add[1].dimension, reason="No cited basis binds Loom."
                    ),
                ),
            }
        ),
        relay.model_copy(
            update={
                "add": (),
                "withdraw_add": (
                    StateAddWithdrawal(
                        dimension=relay.add[0].dimension, reason="No trigger binds Relay."
                    ),
                ),
            }
        ),
    )
    combined = _recombine_repair(pending, replacements)
    assert len(combined) == len(original)
    for call in original[1:4] + original[5:]:
        assert call in combined
    assert replacements[0].revise == loom.revise
    assert replacements[1].keep == relay.keep
    with pytest.raises(_StructuralResponse, match="repair_unaffected_operations_changed"):
        _recombine_repair(
            pending, (replacements[0], replacements[1].model_copy(update={"keep": ()}))
        )
    with pytest.raises(_StructuralResponse, match="repair_add_unaccounted"):
        _recombine_repair(pending, (replacements[0], relay.model_copy(update={"add": ()})))
    # Whole-proposal abort remains explicit and atomic, never a partial sibling commit.
    abort = SemanticTurnResponse.model_validate(case["responses"][1]).calls
    assert _recombine_repair(pending, abort) == abort


@pytest.mark.parametrize("version", ["v3", "v4"])
@pytest.mark.parametrize("attempt", [0, 1])
def test_recorded_july15_addition_real_admission(connection_factory, tenant, version, attempt):
    stage = STAGE.parent / ("rook_known_identity_" + version)
    rows = [r for r in source_rows() if r["available_at"] <= "2026-07-15T23:59:59Z"]
    catalog = json.loads((stage / "identities.json").read_text())
    bindings = {r["record_id"]: r for r in json.loads((stage / "bindings.json").read_text())}
    clock = FrozenClock(datetime.fromisoformat(rows[-1]["available_at"]))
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
            now=clock.now(),
        )
        saved.append(result.evidence.evidence_id)
    viewer = principal(tenant)
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("july15-" + version + str(attempt)),
            trigger_evidence_ids=tuple(saved[-7:]),
            budget=RetrievalBudget(max_characters=100_000),
        ),
    )
    case = CASES["july15"]
    original = SemanticTurnResponse.model_validate(case["responses"][attempt]).calls[0]
    by_content = {r["content"]: r["source_item_id"] for r in rows}

    class Provider:
        count = 0

        def deliberate(self, request):
            self.count += 1
            evidence = {
                by_content[e.content]: e.handle.token for e in request.context.visible_evidence
            }
            objects = {o.canonical_name: o.handle.token for o in request.context.resolved_objects}
            additions = []
            for entry in original.add:
                # The saved domain model includes host-only lifecycle/context defaults.
                # Send the compact authoring envelope, preserving every recorded claim.
                assert not entry.contextual_objects
                value = {
                    "dimension": entry.dimension,
                    "epistemic_form": entry.epistemic_form.value,
                    "statement": entry.statement,
                    "basis_evidence_handles": [
                        evidence[case["evidence"][h.token]]
                        for h in entry.basis_evidence_handles
                    ],
                }
                additions.append(value)
            return _parse_transport_response(
                request,
                json.dumps(
                    {
                        "calls": [
                            {
                                "tool": "update_object_state",
                                "object": objects["Loom"],
                                "add": additions,
                                "revise": [],
                                "close": [],
                                "support": [],
                                "keep": [],
                            }
                        ]
                    }
                ).encode(),
            )

    provider = Provider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        MemoryLedger(connection_factory, clock=clock),
        PostgresRunJournal(connection_factory, clock=clock),
        object_state_store=PostgresObjectLocalStateStore(connection_factory, clock=clock),
    )
    request = _request(tenant, viewer, context)
    outcome = loop.run(request)
    # Both source versions now admit contextual ownership; v4's explicit name is optional.
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
    assert provider.count == 1
    with connection_factory() as c:
        count = c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()[0]
    assert count == 1
    before = provider.count
    assert loop.run(request).replayed
    assert before == provider.count


def test_abstention_with_activated_investigation_stays_no_write(
    connection_factory, tenant, instant
):
    from fyralis.semantic_loop import AbstainCall, InvestigateCall, PostgresInvestigationStore
    from tests.retrieval.conftest import bind_objects, commit_evidence, register_object

    clock = FrozenClock(instant)
    ledger = EvidenceLedger(connection_factory, clock=clock)
    registry = ObjectRegistry(connection_factory, ledger, clock=clock)
    viewer = principal(tenant)
    atlas = register_object(registry, tenant, "Atlas", "atlas")
    retrieval = PostgresRetrieval(connection_factory)

    class Provider:
        count = 0

        def deliberate(self, request):
            self.count += 1
            if self.count == 1:
                return SemanticTurnResponse(
                    calls=(
                        InvestigateCall(
                            focus_objects=(request.context.resolved_objects[0].handle,),
                            question="Is Atlas ready?",
                            materiality="Atlas readiness controls launch.",
                            resolution_need="Obtain the Atlas test result.",
                            seed_evidence_handles=(request.context.trigger.evidence_handle,),
                        ),
                    )
                )
            assert request.activated_investigations
            return SemanticTurnResponse(
                calls=(AbstainCall(reason="Atlas evidence remains insufficient."),)
            )

    provider = Provider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        MemoryLedger(connection_factory, clock=clock),
        PostgresRunJournal(connection_factory, clock=clock),
        PostgresInvestigationStore(connection_factory, clock=clock),
        PostgresObjectLocalStateStore(connection_factory, clock=clock),
    )
    for i in range(2):
        evidence = commit_evidence(
            ledger,
            tenant,
            source="atlas-review",
            item=str(i),
            content="Atlas test result remains uncertain. " + str(i),
        )
        bind_objects(registry, evidence, (atlas,), viewer)
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId("abstain-frontier-" + str(i)),
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        request = _request(tenant, viewer, context)
        if i == 1:
            with connection_factory() as c:
                prior = c.execute(
                    "SELECT row_to_json(i) FROM semantic_runs.investigations i"
                ).fetchall()
        outcome = loop.run(request)
        if i == 0:
            assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS, outcome
    assert outcome.disposition == SemanticDisposition.ABSTAINED_NO_WRITE, outcome
    assert outcome.abstain is not None
    assert outcome.investigation_receipt is None
    assert outcome.object_state_receipt is None
    assert all(t.disposition.value == "abstained" for t in outcome.trigger_accounting)
    with connection_factory() as c:
        assert (
            c.execute("SELECT row_to_json(i) FROM semantic_runs.investigations i").fetchall()
            == prior
        )
    before = provider.count
    assert loop.run(request).replayed
    assert provider.count == before
