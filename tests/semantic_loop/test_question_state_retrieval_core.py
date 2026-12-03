from types import SimpleNamespace

import pytest

from fyralis.foundation import ObjectId, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    ObjectLocalStateFormationContext,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SearchCall,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticToolName,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis.semantic_loop.object_states import (
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.question_state_selection import question_state_focus
from fyralis.semantic_loop.runtime import _question_state_seed_ids
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run
from tests.support.semantic_loop_state_discovery import answer_snapshot, seed


def test_focus_keeps_longest_occurrence_and_independent_short_name():
    names = {ObjectId("org"): ("Alpen Labs",), ObjectId("system"): ("Alpen",)}
    ids, _ = question_state_focus("Alpen Labs plans", names)
    assert ids == {ObjectId("org")}
    ids, _ = question_state_focus("Compare Alpen Labs and Alpen", names)
    assert ids == set(names)


def test_focus_preserves_alias_collisions_and_complete_identifiers():
    names = {ObjectId("one"): ("Harbor",), ObjectId("two"): ("Harbor",)}
    ids, pattern = question_state_focus("Harbor and OPS-742", names)
    assert ids == set(names)
    assert pattern is not None and pattern.search("ops-742 needs approval")
    assert not pattern.search("OPS-7420 or XOPS-742")


def test_question_seed_does_not_infer_oshi_from_koshi():
    item = SimpleNamespace(handle="h", canonical_name="oshi", aliases=())
    request = SimpleNamespace(
        mode=RunMode.QUESTION,
        question_actor_object_id=None,
        context=SimpleNamespace(
            trigger=SimpleNamespace(question="What is Koshi?"),
            resolved_objects=(item,),
        ),
    )
    exposure = SimpleNamespace(objects=(SimpleNamespace(handle="h", object_id=ObjectId("oshi")),))
    assert _question_state_seed_ids(request, exposure) == ()


def test_ranked_entries_keep_same_owner_dimensions_and_grounded_companion(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Cedar", "cedar")
    compliance = register_object(object_registry, tenant, "Counterparty Review", "counterparty")
    store = PostgresObjectLocalStateStore(connection_factory)
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="settlement",
        item="terms",
        content=("Cedar requires Counterparty Review and liquidity float for next-day settlement."),
    )
    bind_objects(object_registry, evidence, (owner, compliance), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory)
    context = _start_run(retrieval, journal, tenant, viewer, evidence, "settlement-seed")
    effects = []
    for ordinal, (subject, statements) in enumerate(
        (
            (
                owner,
                (
                    (
                        "execution",
                        "Cedar liquidation execution is conditional on next-day settlement.",
                    ),
                    ("float", "Cedar requires liquidity float while a slow bridge settles."),
                ),
            ),
            (
                compliance,
                (
                    (
                        "credit",
                        "The counterparty needs AML/KYC and an approved entity credit limit.",
                    ),
                ),
            ),
        ),
        1,
    ):
        target = store.load(tenant, viewer, context.snapshot, (subject.object_id,)).targets[0]
        mutations = tuple(
            make_object_local_state_entry_mutation(
                operation_ordinal=i,
                operation="add",
                entry_id=f"{subject.object_id}-{dimension}",
                entry_version=1,
                entry_version_id=f"{subject.object_id}-{dimension}-v1",
                dimension=dimension,
                statement=statement,
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(owner.object_id, compliance.object_id),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            for i, (dimension, statement) in enumerate(statements, 1)
        )
        effects.append(
            make_object_local_state_entry_effect(
                effect_ordinal=ordinal,
                object_id=subject.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(owner.object_id, compliance.object_id),
                entry_mutations=mutations,
                active_entry_version_ids=tuple(m.entry_version_id for m in mutations),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="a" * 64,
                    model_evidence_ids=(evidence.evidence_id,),
                    trigger_evidence_ids=(evidence.evidence_id,),
                ),
            )
        )
    store.apply_effects(tenant, RunId("settlement-seed"), viewer, tuple(effects))
    for i in range(6):
        other = register_object(object_registry, tenant, f"Other {i}", f"other-{i}")
        seed(
            connection_factory,
            evidence_ledger,
            object_registry,
            tenant,
            other,
            "It does work with the scheduling service.",
        )
    result = store.search(
        tenant,
        viewer,
        answer_snapshot(connection_factory, tenant, viewer),
        "What prevents liquidations from working with Cedar?",
        max_entries=3,
    )
    entries = [e for t in result.targets if t.current for e in t.current.active_entries]
    assert {e.dimension for e in entries} == {"execution", "float", "credit"}
    assert all(e.full_support_evidence_ids == (evidence.evidence_id,) for e in entries)
    assert result.selection_truncated  # topical scheduling candidates remain eligible


def test_issue_key_and_inflection_recall_do_not_confuse_other_tickets(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    owner = register_object(object_registry, tenant, "Withdrawal Plan", "withdrawal")
    other = register_object(object_registry, tenant, "Unrelated Plan", "other")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "OPS-742 makes withdrawal serialization possible after its prerequisites.",
    )
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        other,
        "OPS-743 enables a block scheduler.",
    )
    viewer = principal(tenant)
    store = PostgresObjectLocalStateStore(connection_factory)
    snap = answer_snapshot(connection_factory, tenant, viewer)
    exact = store.search(tenant, viewer, snap, "OPS-742")
    assert {t.object_id for t in exact.targets} == {owner.object_id}
    plural = store.search(tenant, viewer, snap, "withdrawals")
    assert {t.object_id for t in plural.targets} == {owner.object_id}
    assert store.search(tenant, viewer, snap, "OPS-7420").targets == ()


@pytest.mark.parametrize("product_question,broader", [(False, False), (True, False), (True, True)])
def test_question_search_adds_lexical_state_without_embeddings_and_replays(
    connection_factory,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    product_question,
    broader,
):
    alpha = register_object(object_registry, tenant, "Alpha", "alpha")
    beta = register_object(object_registry, tenant, "Beta", "beta")
    seed(connection_factory, evidence_ledger, object_registry, tenant, alpha, "Alpha is operating.")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        beta,
        "Beta requires security clearance before launch.",
    )
    viewer = principal(tenant)
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory)
    assert not store.semantic_search_enabled
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("lexical-follow-up"),
            question=(
                "Search more broadly.\n\nReading context (Conversation):\n"
                "Question: What is Alpha's operating status?\n"
                "Answer: Alpha is operating."
                if broader
                else "What is Alpha's operating status?"
            ),
        ),
    )

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            entries = [e for s in turn.object_local_states for e in s.entries]
            if self.calls == 1:
                if broader:
                    assert turn.allowed_tools == (SemanticToolName.SEARCH_MEMORY,)
                assert not any("security clearance" in e.statement for e in entries)
                return SemanticTurnResponse(
                    calls=(SearchCall(questions=("What clearance does Beta need before launch?",)),)
                )
            fact = next(e for e in entries if "security clearance" in e.statement)
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=fact.statement,
                                factual=True,
                                state_entry_version_ids=(fact.entry_version_id,),
                                citation_handles=fact.supporting_evidence_handles,
                            ),
                        ),
                        coverage_statement="Beta's launch prerequisite.",
                    ),
                )
            )

    provider = Provider()
    journal = PostgresRunJournal(connection_factory)
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        object_state_store=store,
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
        config=SemanticExecutionConfig(product_question=product_question),
    )
    outcome = loop.run(request)
    assert outcome.disposition == SemanticDisposition.ANSWERED, outcome
    assert (outcome.semantic_calls, outcome.searches, outcome.repairs) == (2, 1, 0)
    assert provider.calls == 2
    replay = loop.run(request)
    assert replay.answer == outcome.answer
    assert replay.replayed and provider.calls == 2
    assert replay.semantic_calls == outcome.semantic_calls  # retained original accounting


def test_targeted_question_search_widens_state_and_replays(
    connection_factory,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Beta", "beta")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="beta-requirements",
        item="clearance",
        content="Beta has forty clearance prerequisites before launch.",
    )
    bind_objects(object_registry, evidence, (owner,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory)
    journal = PostgresRunJournal(connection_factory)
    context = _start_run(retrieval, journal, tenant, viewer, evidence, "beta-requirements")
    target = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    mutations = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=i + 1,
            operation="add",
            entry_id=f"beta-{i}",
            entry_version=1,
            entry_version_id=f"beta-{i}-v1",
            dimension=f"clearance {i}",
            statement=f"Beta requires clearance prerequisite {i} before launch.",
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for i in range(40)
    )
    store.apply_effects(
        tenant,
        RunId("beta-requirements"),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(owner.object_id,),
                entry_mutations=mutations,
                active_entry_version_ids=tuple(m.entry_version_id for m in mutations),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="a" * 64,
                    model_evidence_ids=(evidence.evidence_id,),
                    trigger_evidence_ids=(evidence.evidence_id,),
                ),
            ),
        ),
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("expanded-state-question"),
            question="What is Alpha's status?",
        ),
    )
    focused = store.search(tenant, viewer, context.snapshot, "Beta clearance")
    assert sum(len(t.current.active_entries) for t in focused.targets if t.current) == 32

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            if self.calls == 1:
                return SemanticTurnResponse(calls=(SearchCall(questions=("Beta clearance",)),))
            expanded = [e for s in turn.object_local_states for e in s.entries]
            assert len(expanded) == 40
            fact = expanded[-1]
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=fact.statement,
                                factual=True,
                                state_entry_version_ids=(fact.entry_version_id,),
                                citation_handles=fact.supporting_evidence_handles,
                            ),
                        ),
                        coverage_statement="One launch prerequisite.",
                    ),
                )
            )

    provider = Provider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        object_state_store=store,
        search_replay_resolver=retrieval,
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
    )
    outcome = loop.run(request)
    assert outcome.disposition == SemanticDisposition.ANSWERED, outcome
    assert (outcome.semantic_calls, outcome.searches, outcome.repairs) == (2, 1, 0)
    replay = loop.run(request)
    assert replay.replayed and replay.answer == outcome.answer and provider.calls == 2


def test_lexical_candidates_preserve_private_support_and_frozen_membership(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    public = register_object(object_registry, tenant, "Public", "public")
    hidden = register_object(object_registry, tenant, "Private", "private")
    viewer = principal(tenant)
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        public,
        "Public clearance remains pending.",
    )
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        hidden,
        "Private clearance remains pending.",
        viewer=principal(tenant, "leadership"),
    )
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    later = register_object(object_registry, tenant, "Later", "later")
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        later,
        "Later clearance remains pending.",
    )
    store = PostgresObjectLocalStateStore(connection_factory)
    result = store.search(tenant, viewer, snapshot, "clearances")
    assert {t.object_id for t in result.targets} == {public.object_id}
    assert "Private" not in result.model_dump_json() and "Later" not in result.model_dump_json()
