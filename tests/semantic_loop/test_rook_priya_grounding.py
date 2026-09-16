"""Provider-free replay of the saved two-response grounding failure."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticDisposition,
    SemanticLoop,
    SemanticTurnResponse,
    TrustedAdmission,
)
from scripts.prepare_rook_demo import STAGE, source_rows
from scripts.rook_demo_inputs import append_fixed
from tests.retrieval.conftest import principal
from tests.support.semantic_loop_runtime_repair_projection import _request


@pytest.mark.parametrize("native_author", [False, True])
@pytest.mark.parametrize("omit_author", [False, True])
@pytest.mark.parametrize("version", ["v2", "v3"])
def test_recorded_grounding_failure_and_authorless_control(
    connection_factory, tenant, omit_author, version, native_author
):
    stage = STAGE.parent / f"rook_known_identity_{version}"
    rows = source_rows()[:18]
    catalog = json.loads((stage / "identities.json").read_text())
    bindings = {b["record_id"]: b for b in json.loads((stage / "bindings.json").read_text())}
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
    if not native_author:
        with connection_factory() as connection:
            connection.execute(
                "DELETE FROM objects.object_source_refs WHERE tenant_id=%s "
                "AND reference_namespace='author'",
                (str(tenant),),
            )
    viewer = principal(tenant)
    retrieval = PostgresRetrieval(connection_factory)
    from fyralis.retrieval import RetrievalBudget

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("recorded-priya"),
            trigger_evidence_ids=tuple(saved),
            budget=RetrievalBudget(max_characters=100_000),
        ),
    )
    responses = json.loads(
        (Path(__file__).parent / "fixtures/rook_priya_grounding_failure.json").read_text()
    )
    by_content = {r["content"]: r["record_id"] for r in rows}

    class Provider:
        calls = 0
        issues = None

        def deliberate(self, request):
            assert self.calls < 2
            if self.calls == 1:
                self.issues = request.repair_scope.issues
                assert "person_identity_not_authorized" in str(request.repair_scope.issues)
                # Independent checks now expose unrelated company-entry attribution too.
                # This control concerns Priya's own authorization, not absence of all errors.
                detail = request.repair_scope.issues[0].code
                anchor_detail = (
                    detail.split("call_3:", 1)[1].split(",call_", 1)[0]
                    if "call_3:" in detail
                    else ""
                )
                assert ("person_identity_not_authorized" in anchor_detail) == (
                    version == "v2" and not omit_author and not native_author
                )
                self.calls += 1
                # Repeat only the issued invalid scope to prove identity rejection persists.
                return SemanticTurnResponse(calls=request.repair_scope.invalid_calls)
            objects = {o.canonical_name: o.handle.token for o in request.context.resolved_objects}
            evidence = {
                by_content[e.content]: e.handle.token for e in request.context.visible_evidence
            }
            response = responses[self.calls]
            # Isolate State admission; the saved independent investigation is outside this test.
            response["calls"] = [c for c in response["calls"] if c["tool"] == "update_object_state"]
            self.calls += 1
            for call in response["calls"]:
                if "object" in call:
                    call["object"] = objects[call["object"]]
                if "focus_objects" in call:
                    call["focus_objects"] = [objects[h] for h in call["focus_objects"]]
                    call["seed_evidence_handles"] = [
                        evidence[h] for h in call["seed_evidence_handles"]
                    ]
                for addition in call.get("add", []):
                    addition["basis_evidence_handles"] = [
                        evidence[h] for h in addition["basis_evidence_handles"]
                    ]
                    if omit_author and addition["dimension"] == "Recovery offset terminology":
                        addition["statement"] = (
                            addition["statement"]
                            .replace("Priya Nair reports", "A source message reports")
                            .replace("Priya Nair was renaming", "the author was renaming")
                        )
            return _parse_transport_response(request, json.dumps(response).encode())

    provider = Provider()
    outcome = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        MemoryLedger(connection_factory, clock=clock),
        PostgresRunJournal(connection_factory, clock=clock),
        object_state_store=PostgresObjectLocalStateStore(connection_factory, clock=clock),
    ).run(_request(tenant, viewer, context))
    expected_calls = 1 if native_author else 2
    assert provider.calls == expected_calls, (outcome, provider.issues)
    with connection_factory() as c:
        count = c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()[0]
        errors = str(c.execute("SELECT error_code FROM semantic_runs.attempts").fetchall())
    if native_author:
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
        assert count == 12
    else:
        assert outcome.error_code == "semantic_repair_exhausted"
        assert "person_identity_not_authorized" in errors
        assert count == 0
