"""A temporal answer composes qualified State without rereading its originals."""

import pytest

from fyralis.foundation import RunId
from fyralis.providers.codex_cli import _provider_payload
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalBudget
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from tests.retrieval.conftest import principal, register_object
from tests.semantic_loop.conftest import evidence_ledger as evidence_ledger
from tests.semantic_loop.conftest import memory_ledger as memory_ledger
from tests.semantic_loop.conftest import object_registry as object_registry
from tests.support.semantic_loop_state_discovery import seed


@pytest.mark.parametrize("correct_state_reference", [False, True])
def test_temporal_state_union_releases_cites_originals_and_replays(
    connection_factory,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    correct_state_reference,
):
    viewer = principal(tenant)
    statements = (
        "On September 10 Vega proposed partner-specific deployment loadouts; "
        "funding, timing and final approval remained unconfirmed. " * 6,
        "On September 17 Lyra had a shared cost-tracking prototype; "
        "the operator-roster decision and decentralization objection remained open. " * 6,
    )
    owners = tuple(
        register_object(object_registry, tenant, name, name.casefold()) for name in ("Vega", "Lyra")
    )
    originals = tuple(
        seed(connection_factory, evidence_ledger, object_registry, tenant, owner, statement)
        for owner, statement in zip(owners, statements, strict=True)
    )
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("temporal-state-synthesis"),
            question=(
                "Compare sources from September 10 and September 17 about the Vega and Lyra "
                "partner-onboarding and operational plan. What changed, who proposed it, "
                "and which decisions remained unconfirmed?"
            ),
            object_ids=tuple(owner.object_id for owner in owners),
            budget=RetrievalBudget(max_results=1, max_characters=256),
        ),
    )
    assert not context.visible_evidence

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            entries = tuple(entry for obj in turn.object_local_states for entry in obj.entries)
            assert len(entries) == 2
            payload = _provider_payload(turn)
            delivered = tuple(
                entry for obj in payload["object_local_states"] for entry in obj["entries"]
            )
            assert {entry["statement"] for entry in delivered} == set(statements)
            assert {entry["entry_version_id"] for entry in delivered} == {
                entry.entry_version_id for entry in entries
            }
            assert not payload["record_catalog"].get("evidence")
            assert not turn.model_evidence_handles and not turn.search_results
            if self.calls == 2:
                assert turn.repair_scope.issues[0].code == "answer_state_reference_not_issued"
                assert turn.remaining_search_rounds == 1
            declared = tuple(entry.entry_version_id for entry in entries)
            if correct_state_reference and self.calls == 1:
                declared = ("unissued-state-version",)
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=(
                                    "Vega proposed loadouts; Lyra added shared tracking. "
                                    "Funding, approval and operator-roster decisions remain open."
                                ),
                                factual=True,
                                state_entry_version_ids=declared,
                                citation_handles=tuple(
                                    handle
                                    for entry in entries
                                    for handle in entry.supporting_evidence_handles
                                ),
                            ),
                        ),
                        coverage_statement=(
                            "Qualified dated plans and their explicit unconfirmed decisions."
                        ),
                    ),
                ),
            )

    provider = Provider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory),
        object_state_store=PostgresObjectLocalStateStore(connection_factory),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
        config=SemanticExecutionConfig(
            product_question=True,
            bootstrap_max_characters=256,
            max_search_rounds=1,
            max_semantic_repairs=1,
        ),
    )
    outcome = loop.run(request)
    assert outcome.disposition == SemanticDisposition.ANSWERED, outcome
    expected_calls = 2 if correct_state_reference else 1
    assert (outcome.semantic_calls, outcome.searches, outcome.semantic_repairs) == (
        expected_calls,
        0,
        int(correct_state_reference),
    )
    assert {citation.evidence_id for citation in outcome.answer_citations} == {
        original.evidence_id for original in originals
    }
    for original in originals:
        authorized = evidence_ledger.get(tenant, original.evidence_id, viewer)
        assert authorized is not None and authorized.candidate.content == original.candidate.content
    assert outcome.memory_commit is None and outcome.object_state_receipt is None
    replay = loop.run(request)
    assert replay.replayed and replay.answer == outcome.answer
    assert provider.calls == expected_calls
