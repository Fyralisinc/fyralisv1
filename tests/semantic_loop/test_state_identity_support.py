"""Issued source-specific identity proofs survive native State publication and saved reads."""

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ContextualBindEvidenceRequest, Mention, ObjectKind
from fyralis.retrieval import BootstrapMode, BootstrapRequest, ContextTrigger, PostgresRetrieval
from fyralis.semantic_loop import (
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
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateRevisionSupportMode
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from fyralis.semantic_loop.runtime import (
    _ExecutionState,
    _merge_exposed_evidence,
    _question_input_closure,
    _same_exposed_evidence,
)
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


def test_source_binding_support_reaches_native_revision_and_legacy_saved_input(
    connection_factory,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    instant,
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "identity-support-owner")
    person = register_object(
        object_registry,
        tenant,
        "Casey",
        "identity-support-person",
        kind=ObjectKind.PERSON,
    )
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="messages",
        item="update",
        content="<@U17> owns delivery for Atlas.",
    )
    bind_objects(object_registry, source, (owner,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))

    class Author:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            target = next(
                o.handle for o in request.context.resolved_objects if o.canonical_name == "Atlas"
            )
            state = next(
                (s for s in request.object_local_states if s.object_handle == target), None
            )
            basis = request.context.trigger.evidence_handles
            if state is None or not state.entries:
                call = UpdateObjectStateCall(
                    object=target,
                    add=(
                        StateEntryAdd(
                            dimension="delivery owner",
                            statement="<@U17> owns delivery for Atlas.",
                            basis_evidence_handles=basis,
                        ),
                    ),
                )
            else:
                call = UpdateObjectStateCall(
                    object=target,
                    revise=(
                        StateEntryRevision(
                            entry=state.entries[0].entry,
                            support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                            statement="Casey owns delivery for Atlas (source account <@U17>).",
                            basis_evidence_handles=basis,
                        ),
                    ),
                )
            return SemanticTurnResponse(calls=(call,))

    actor = Author()
    loop = SemanticLoop(
        actor,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=store,
    )

    def request(name):
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(name),
                trigger_evidence_id=source.evidence_id,
            ),
        )
        return SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=RunId(name),
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
            config=SemanticExecutionConfig(
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
            ),
        )

    first = request("account-state-before-binding")
    before = retrieval.expose(tenant, viewer, first.context)
    assert not any(e.identity_support_evidence_ids for e in before.evidence)
    assert person.object_id not in {o.object_id for o in before.objects}
    result = loop.run(first)
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, result
    original = store.load_version(tenant, viewer, owner.object_id, 1)
    assert original.active_entries[0].statement == "<@U17> owns delivery for Atlas."

    directory = commit_evidence(
        evidence_ledger,
        tenant,
        source="roster",
        item="people",
        content="U17 | @casey | Casey | company directory",
    )
    binding = object_registry.bind(
        ContextualBindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=source.evidence_id,
            principal=viewer,
            mention=Mention(text="<@U17>", start=0, end=6),
            resolver_version="source-identity-proof",
            selected_object_ids=(person.object_id,),
            support_evidence_ids=(directory.evidence_id,),
            expected_registry_version=object_registry.object_registry_version(tenant),
        ),
        "explicit-source-account-binding",
    ).binding
    second = request("account-state-with-binding")
    exposure = retrieval.expose(tenant, viewer, second.context)
    issued = next(e for e in exposure.evidence if e.evidence_id == source.evidence_id)
    assert issued.identity_support_evidence_ids == (directory.evidence_id,)
    assert binding.binding_id in exposure.current_binding_ids
    # The model cites only the trigger, not the directory behind its issued identity binding.
    assert second.context.trigger.evidence_handles == (issued.handle,)
    assert person.object_id in issued.bound_object_ids
    assert loop.run(second).disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    changed = store.load_version(tenant, viewer, owner.object_id, 2)
    entry = changed.active_entries[0]
    assert entry.statement == "Casey owns delivery for Atlas (source account <@U17>)."
    assert set(entry.full_support_evidence_ids) == {source.evidence_id, directory.evidence_id}
    assert person.object_id in entry.full_support_grounded_object_ids
    assert store.load_version(tenant, viewer, owner.object_id, 1) == original

    source_only = {
        "visible_evidence": tuple(
            e for e in second.context.visible_evidence if e.handle == issued.handle
        ),
        "counterevidence_candidates": (),
        "evidence_candidates": (),
        "why_retrieved": tuple(
            why
            for why in second.context.why_retrieved
            if why.handle not in {e.handle for e in exposure.evidence if e.handle != issued.handle}
        ),
    }
    # The fresh source-specific binding may not borrow a proof after a caller's frozen cutoff.
    frozen = second.context.model_copy(
        update={
            **source_only,
            "snapshot": second.context.snapshot.model_copy(
                update={"evidence_cutoff_sequence": source.evidence_sequence},
            ),
        }
    )
    frozen_source = next(
        e
        for e in retrieval.expose_historical(tenant, viewer, frozen).evidence
        if e.evidence_id == source.evidence_id
    )
    assert person.object_id not in frozen_source.bound_object_ids
    assert frozen_source.identity_support_evidence_ids == ()

    # Saved Question input uses the same exposed metadata; old receipts lack only this new field.
    question_context = second.context.model_copy(
        update={
            **source_only,
            "mode": BootstrapMode.ANSWER,
            "trigger": ContextTrigger(
                mode=BootstrapMode.ANSWER,
                question="Who owns delivery for Atlas?",
            ),
        }
    )
    question = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=question_context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=question_context,
    )
    live_exposure = retrieval.expose(tenant, viewer, question_context)
    closure = _question_input_closure(
        question,
        _ExecutionState(
            exposure=live_exposure,
            context=question_context,
        ),
    )
    assert directory.evidence_id in closure.evidence_ids
    old = closure.model_copy(
        update={
            "exposure": live_exposure.model_copy(
                update={
                    "evidence": tuple(
                        e.model_copy(update={"identity_support_evidence_ids": ()})
                        for e in live_exposure.evidence
                    )
                }
            )
        }
    )
    loop.reauthorize_question_inputs(question, old)
    loop.reauthorize_question_inputs(question, closure)
    assert _same_exposed_evidence(
        issued.model_copy(update={"identity_support_evidence_ids": ()}), issued
    )
    assert not _same_exposed_evidence(
        issued.model_copy(update={"identity_support_evidence_ids": (source.evidence_id,)}), issued
    )
    merged = _merge_exposed_evidence(
        (issued.model_copy(update={"identity_support_evidence_ids": ()}),), (issued,)
    )
    assert merged == (issued,)

    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(directory.evidence_id)),
        )
    from fyralis.semantic_loop.errors import SemanticRunConflict

    for saved in (old, closure):
        with pytest.raises(SemanticRunConflict, match="inaccessible or changed"):
            loop.reauthorize_question_inputs(question, saved)
    hidden = store.load_version(tenant, viewer, owner.object_id, 2)
    assert hidden is None or entry.entry_version_id not in {
        candidate.entry_version_id for candidate in hidden.active_entries
    }
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(directory.evidence_id)),
        )
    loop.reauthorize_question_inputs(question, old)
    loop.reauthorize_question_inputs(question, closure)
    assert store.load_version(tenant, viewer, owner.object_id, 2) == changed
    assert actor.calls == 2
