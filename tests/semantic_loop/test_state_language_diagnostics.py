"""Independent language checks preserve identity authority and atomic repair."""

import json
from datetime import datetime

import pytest

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticDisposition,
    SemanticLoop,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from scripts.prepare_rook_demo import STAGE, source_rows
from scripts.rook_demo_inputs import append_fixed
from tests.retrieval.conftest import principal
from tests.support.semantic_loop_runtime_repair_projection import _request


@pytest.mark.parametrize(
    "person,reference", [("Sara Kim", "She"), ("Sara Kim", "It"), ("Priya Nair", "It")]
)
def test_identity_and_reference_checks_share_one_repair(
    connection_factory, tenant, person, reference
):
    rows = source_rows()[:18]
    by_id = {r["record_id"]: r for r in rows}
    clock = FrozenClock(datetime.fromisoformat(rows[-1]["available_at"]))
    ledger = EvidenceLedger(connection_factory, clock=clock)
    registry = ObjectRegistry(connection_factory, ledger, clock=clock)
    catalog = json.loads((STAGE / "identities.json").read_text())
    bindings = {b["record_id"]: b for b in json.loads((STAGE / "bindings.json").read_text())}
    ids = []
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
        ids.append(result.evidence.evidence_id)
    viewer = principal(tenant)
    retrieval = PostgresRetrieval(connection_factory)
    from fyralis.retrieval import RetrievalBudget

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("language-check"),
            trigger_evidence_ids=tuple(ids),
            budget=RetrievalBudget(max_characters=100_000),
        ),
    )

    class Model:
        calls = 0
        diagnostics = None

        def deliberate(self, request):
            self.calls += 1
            owner = next(
                o for o in request.context.resolved_objects if o.canonical_name == "Anchor"
            )
            basis = next(
                e.handle
                for e in request.context.visible_evidence
                if e.content == by_id["S104"]["content"]
            )
            if request.repair_scope:
                self.diagnostics = request.repair_scope.issues[0].code
                assert "person_identity_not_authorized" in self.diagnostics
                # Grammatical pronouns are no longer standalone identity obligations.
                assert "unresolved_reference[She]" not in self.diagnostics
                with connection_factory() as c:
                    assert (
                        c.execute(
                            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                        ).fetchone()[0]
                        == 0
                    )
                statement = (
                    "Attributed report: Priya Nair is renaming Anchor recovery-offset terminology."
                )
            else:
                statement = (
                    f"Attributed report: {person} is renaming Anchor recovery-offset terminology. "
                    f"{reference} concerns the recovery documentation."
                )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=owner.handle,
                        add=(
                            StateEntryAdd(
                                dimension="Anchor recovery-offset terminology",
                                statement=statement,
                                epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                basis_evidence_handles=(basis,),
                            ),
                        ),
                    ),
                )
            )

    model = Model()
    loop = SemanticLoop(
        model,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        MemoryLedger(connection_factory, clock=clock),
        PostgresRunJournal(connection_factory, clock=clock),
        object_state_store=PostgresObjectLocalStateStore(connection_factory, clock=clock),
    )
    outcome = loop.run(_request(tenant, viewer, context))
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
    assert model.calls == (2 if person == "Sara Kim" else 1)
    assert outcome.semantic_repairs == (1 if person == "Sara Kim" else 0)
