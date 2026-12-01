"""Real identity/State persistence, scripted interpretation; no live quality claim."""

import pytest

from fyralis.foundation import FrozenClock, ObjectId, RunId
from fyralis.objects import AddAliasRequest, BindEvidenceRequest, Mention, ObjectKind
from fyralis.providers.codex_cli import CodexCliProvider, _belief_reconciliation_payload
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    ObjectLocalStateCloseDisposition,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryClosure,
    StateEntrySupport,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.belief_reconciliation import reconciliation_request
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


def test_deferred_object_fact_is_retained_on_company_with_original_evidence(
    connection_factory, instant, evidence_ledger, object_registry, memory_ledger, tenant
):
    viewer = principal(tenant)
    company = register_object(
        object_registry, tenant, "Northstar", "fallback-company", kind=ObjectKind.ORGANIZATION
    )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="meeting",
        item="bridge-ui",
        content=(
            "Bridge UI is an ongoing project; its transfer screen still needs accessibility review."
        ),
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("deferred-bridge-ui"),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )

    class Model:
        def deliberate(self, turn):
            assert turn.company_state_fallback_handle is not None
            assert turn.context.visible_evidence[0].bound_object_handles == ()
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=turn.company_state_fallback_handle,
                        add=(
                            StateEntryAdd(
                                dimension="Bridge UI accessibility review",
                                statement=(
                                    "Bridge UI (Object identity unresolved) still needs "
                                    "accessibility review of its transfer "
                                    "screen."
                                ),
                                basis_evidence_handles=turn.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )

    loop = SemanticLoop(
        Model(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=store,
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        config=SemanticExecutionConfig(
            prompt_version=STATE_ONLY_PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION,
            company_state_owner_object_id=company.object_id,
            max_semantic_repairs=0,
        ),
    )
    result = loop.run(request)
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, result
    assert loop.run(request) == result.model_copy(update={"replayed": True})
    current = store.load_version(tenant, viewer, company.object_id, 1)
    assert current is not None and len(current.active_entries) == 1
    assert evidence.evidence_id in current.active_entries[0].full_support_evidence_ids


@pytest.mark.parametrize("source_span", ["handbook", "The handbook"])
@pytest.mark.parametrize("uncertainty", ["ambiguous", "unresolved"])
def test_company_ownership_preserves_identity_and_clarifies_without_active_duplicate(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    uncertainty,
    source_span,
):
    viewer = principal(tenant)
    company = register_object(
        object_registry, tenant, "Northstar", "company", kind=ObjectKind.ORGANIZATION
    )
    books = tuple(
        register_object(object_registry, tenant, name, name, kind=ObjectKind.DOCUMENT)
        for name in ("Kestrel handbook", "Vector handbook")
    )
    if uncertainty == "ambiguous":
        for book in books:
            object_registry.add_alias(
                AddAliasRequest(tenant_id=tenant, object_id=book.object_id, alias="handbook"),
                "alias-" + book.canonical_name,
            )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="notes",
        item="initial",
        content="The handbook needs updating before the next drill.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    binding = object_registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=trigger.evidence_id,
            principal=viewer,
            mention=Mention(text="handbook", start=4, end=12),
            resolver_version="exact-v1",
        ),
        "ambiguous-book",
    ).binding
    assert binding.resolution_kind == uncertainty
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory)
    turns = []

    class Model:
        def deliberate(self, turn):
            turns.append(turn)
            fallback = turn.company_state_fallback_handle
            assert fallback is not None
            provider = CodexCliProvider(CodexCliConfig())
            assert "Do not choose a candidate merely to pass validation" in (
                provider.render_prompt(turn)
            )
            assert provider.render_payload(turn)["company_state_fallback_handle"] == fallback.token
            projected = reconciliation_request(turn)
            for rendered in (
                provider.render_prompt(turn),
                provider.render_belief_reconciliation_prompt(projected),
            ):
                normalized = " ".join(rendered.replace("\\n", " ").split())
                assert "Uncertainty about one part of a signal does not erase" in normalized
                assert (
                    "precise about what is missing without already knowing the referent"
                    in normalized
                )
                assert "no-change" in normalized
                assert "company fallback" in normalized
                assert "Keep incidental ambiguity" in normalized
            payload = _belief_reconciliation_payload(projected)
            assert payload["company_state_fallback_handle"] == fallback.token
            evidence = next(
                e
                for e in turn.context.visible_evidence
                if e.handle in turn.context.trigger.evidence_handles
            )
            if len(turns) == 1:
                assert evidence.bound_object_handles == ()
                assert evidence.references[0].resolution_kind == uncertainty
                assert len(evidence.references[0].object_handles) == (
                    2 if uncertainty == "ambiguous" else 0
                )
                assert len(payload["evidence"][0]["references"]) == 1
                return SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=fallback,
                            add=(
                                StateEntryAdd(
                                    dimension="unidentified handbook update",
                                    statement="Northstar needs a handbook update; "
                                    "the handbook identity remains unresolved.",
                                    basis_evidence_handles=turn.context.trigger.evidence_handles,
                                ),
                            ),
                        ),
                    )
                )
            if len(turns) == 2:
                previous = next(s for s in turn.object_local_states if s.object_handle == fallback)
                return SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=fallback,
                            support=(
                                StateEntrySupport(
                                    entry=previous.entries[0].entry,
                                    evidence_handle=turn.context.trigger.evidence_handles[0],
                                    reason="Independent confirmation of the same requirement.",
                                ),
                            ),
                        ),
                    )
                )
            destination = next(
                o.handle
                for o in turn.context.resolved_objects
                if o.canonical_name == books[0].canonical_name
            )
            assert destination in turn.object_state_target_handles
            previous = next(s for s in turn.object_local_states if s.object_handle == fallback)
            assert len(previous.entries) == 1
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=fallback,
                        close=(
                            StateEntryClosure(
                                entry=previous.entries[0].entry,
                                disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                                reason=(
                                    "The previously ambiguous handbook is identified as "
                                    "Kestrel handbook; its requirement is now retained "
                                    "on that document."
                                ),
                                basis_evidence_handles=turn.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                    UpdateObjectStateCall(
                        object=destination,
                        add=(
                            StateEntryAdd(
                                dimension="handbook update requirement",
                                statement="Kestrel handbook needs updating before the next drill.",
                                basis_evidence_handles=turn.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )

    loop = SemanticLoop(
        Model(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=store,
    )

    def request(evidence, run):
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(run),
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        # Scripted identity span variants preserve the same interpreted candidate set.
        # Production live identity supplied the article-inclusive span in attempt-3.
        if evidence.evidence_id == trigger.evidence_id:
            context = context.model_copy(
                update={
                    "visible_evidence": tuple(
                        item.model_copy(
                            update={
                                "references": tuple(
                                    ref.model_copy(
                                        update={
                                            "text": source_span,
                                            "start": 0 if source_span.startswith("The") else 4,
                                            "end": 12,
                                        }
                                    )
                                    for ref in item.references
                                )
                            }
                        )
                        if item.handle in context.trigger.evidence_handles
                        else item
                        for item in context.visible_evidence
                    )
                }
            )
        return SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
            config=SemanticExecutionConfig(
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
                company_state_owner_object_id=company.object_id,
                max_semantic_repairs=0,
            ),
        )

    first = request(trigger, "fallback-initial")
    result = loop.run(first)
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, result
    assert loop.run(first) == result.model_copy(update={"replayed": True})
    corroboration = commit_evidence(
        evidence_ledger,
        tenant,
        source="confirmation",
        item="independent",
        content="The handbook still needs updating; its identity remains unclear.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    support_request = request(corroboration, "fallback-supported")
    support_result = loop.run(support_request)
    assert support_result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, support_result
    assert loop.run(support_request) == support_result.model_copy(update={"replayed": True})
    original = store.load_version(tenant, viewer, company.object_id, 1)
    assert original is not None and len(original.active_entries) == 1
    assert all(store.load_version(tenant, viewer, book.object_id, 1) is None for book in books)
    clarification = commit_evidence(
        evidence_ledger,
        tenant,
        source="notes",
        item="clarification",
        content="The handbook requiring an update before the next drill is Kestrel handbook.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(object_registry, clarification, (books[0],), viewer)
    second = request(clarification, "fallback-clarified")
    result = loop.run(second)
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, result
    assert loop.run(second) == result.model_copy(update={"replayed": True})
    assert len(turns) == 3
    assert object_registry.get_binding(tenant, binding.binding_id, viewer) == binding
    assert store.load_version(tenant, viewer, company.object_id, 1) == original
    assert not store.load_version(tenant, viewer, company.object_id, 2).active_entries
    assert len(store.load_version(tenant, viewer, books[0].object_id, 1).active_entries) == 1
    assert store.load_version(tenant, viewer, books[1].object_id, 1) is None
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM objects.evidence_object_postings "
                "WHERE tenant_id=%s AND object_id=%s",
                (str(tenant), str(company.object_id)),
            ).fetchone()[0]
            == 0
        )


@pytest.mark.parametrize("owner_kind", ["missing", "person"])
def test_invalid_company_owner_fails_before_model(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    owner_kind,
):
    viewer = principal(tenant)
    owner = (
        ObjectId("missing")
        if owner_kind == "missing"
        else register_object(
            object_registry, tenant, "Alice", "alice", kind=ObjectKind.PERSON
        ).object_id
    )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="notes",
        item="unowned",
        content="An unidentified handbook needs updating.",
    )
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("invalid-owner"),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )

    class NoModel:
        def deliberate(self, request):
            raise AssertionError("invalid fallback reached model")

    loop = SemanticLoop(
        NoModel(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=PostgresObjectLocalStateStore(connection_factory),
    )
    result = loop.run(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
            config=SemanticExecutionConfig(
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
                company_state_owner_object_id=owner,
            ),
        )
    )
    assert result.disposition == SemanticDisposition.FAILED_RETRYABLE
