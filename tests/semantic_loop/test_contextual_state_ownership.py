"""Real Rook S106 through retrieval, admission, persistence and replay; no provider calls."""

import json
from datetime import datetime

import pytest

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, HandleKind, RunHandle, RunId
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


@pytest.mark.parametrize("owner", ["Cedar", "Ben Okafor"])
@pytest.mark.parametrize("fabricated_citation", [False, True])
def test_contextual_owner_keeps_real_citations_and_replay(
    connection_factory, tenant, owner, fabricated_citation
):
    rows = [r for r in source_rows() if r["record_id"] in {"N003", "S106"}]
    catalog = json.loads((STAGE / "identities.json").read_text())
    bindings = {b["record_id"]: b for b in json.loads((STAGE / "bindings.json").read_text())}
    clock = FrozenClock(datetime.fromisoformat(rows[-1]["available_at"]))
    ledger = EvidenceLedger(connection_factory, clock=clock)
    registry = ObjectRegistry(connection_factory, ledger, clock=clock)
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
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("contextual-owner"),
            trigger_evidence_ids=tuple(ids),
        ),
    )

    class Provider:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            objects = {o.canonical_name: o.handle for o in request.context.resolved_objects}
            source = next(
                e for e in request.context.visible_evidence if "synopsis update" in e.content
            )
            assert objects["Cedar"] not in source.bound_object_handles
            handle = (
                RunHandle(kind=HandleKind.EVIDENCE, token="h_fabricated_source")
                if fabricated_citation
                else source.handle
            )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects[owner],
                        add=(
                            StateEntryAdd(
                                dimension="What did Ilya report about using Ben's skew generator?",
                                epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                statement=(
                                    "Ilya Sokolov reports that Ben Okafor's skew generator helped "
                                    "expose an allocation pattern in his synopsis update; "
                                    "the plot was still to be sent."
                                ),
                                basis_evidence_handles=(handle,),
                            ),
                        ),
                    ),
                )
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
    with connection_factory() as c:
        saved = c.execute(
            "SELECT statement,basis_evidence_ids "
            "FROM semantic_runs.object_local_state_entry_versions"
        ).fetchall()
    if fabricated_citation:
        assert outcome.disposition != SemanticDisposition.COMPLETED_WITH_WRITES
        assert not saved
    else:
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
        assert provider.calls == 1
        assert len(saved) == 1
        assert saved[0][1] == [str(ids[-1])]
        assert "Ben Okafor" in saved[0][0]
        before = provider.calls
        loop.run(request)
        assert provider.calls == before
