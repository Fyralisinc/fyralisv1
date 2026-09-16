"""Related State remains usable without eager source hydration or ritual review."""

from fyralis.foundation import FrozenClock, RunId
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    NoChangeCall,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    SemanticDisposition,
    SemanticLoop,
    SemanticTurnResponse,
    StateEntryAdd,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_runtime_repair_projection import _request


def test_related_state_is_readable_without_loading_old_sources(
    connection_factory, instant, evidence_ledger, object_registry, memory_ledger, tenant
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "state-first-owner")
    neighbor = register_object(object_registry, tenant, "Harbor", "state-first-neighbor")
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))

    def context(item, content, objects):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="policy",
            item=item,
            content=content,
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        )
        bind_objects(object_registry, evidence, objects, viewer)
        return retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(item),
                trigger_evidence_id=evidence.evidence_id,
            ),
        )

    class NoAutomaticHydration:
        def hydrate_evidence(self, *args):
            raise AssertionError("Reading related State must not load its source bodies")

    def loop(model):
        return SemanticLoop(
            model,
            retrieval,
            retrieval,
            TrustedAdmission(evidence_ledger, object_registry),
            memory_ledger,
            journal,
            object_state_store=store,
            evidence_hydrator=NoAutomaticHydration(),
        )

    initial = context("state-first-initial", "Atlas depends on Harbor approval.", (owner, neighbor))
    owner_handle = next(o.handle for o in initial.resolved_objects if o.canonical_name == "Atlas")
    formed = loop(
        ScriptedProvider(
            (
                SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=owner_handle,
                            add=(
                                StateEntryAdd(
                                    dimension="What approval does Atlas require?",
                                    statement="Atlas depends on Harbor approval.",
                                    basis_evidence_handles=initial.trigger.evidence_handles,
                                ),
                            ),
                        ),
                    )
                ),
            )
        )
    ).run(_request(tenant, viewer, initial))
    assert formed.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    saved = store.load_version(tenant, viewer, owner.object_id, 1)
    assert saved is not None
    changed = context("state-first-unrelated", "Harbor held a routine check-in.", (neighbor,))

    class Model:
        def deliberate(self, turn):
            related = next(
                c for c in turn.object_local_states if c.write_scope == "affected_existing"
            )
            assert related.entries[0].statement == "Atlas depends on Harbor approval."
            assert related.entries[0].support_evidence_count == 1
            assert not turn.required_state_review_entry_handles
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="No changed approval requirement."),)
            )

    outcome = loop(Model()).run(_request(tenant, viewer, changed))
    assert outcome.disposition == SemanticDisposition.COMPLETED_NO_CHANGE
    assert store.load_version(tenant, viewer, owner.object_id, 1) == saved
    assert loop(ScriptedProvider(())).run(_request(tenant, viewer, changed)).replayed
