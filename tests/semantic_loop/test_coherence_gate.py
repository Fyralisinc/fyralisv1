"""Real-store control tests of the precommit boundary, not live semantic quality proof."""

import pytest

from fyralis.foundation import FrozenClock, HandleKind, RunHandle, RunId
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    ObjectLocalStateRevisionSupportMode,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticModelProtocolError,
    SemanticPhase,
    SemanticRunRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryKeep,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.types import StateCoherenceFinding, StateCoherenceReviewCall
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


@pytest.mark.parametrize(
    "behavior",
    [
        "repair",
        "compatible",
        "enduring",
        "uncertain",
        "foreign",
        "duplicate",
        "exhaust",
        "timeout",
        "replay",
        "invalid",
        "abandon",
        "protocol",
    ],
)
def test_coherence_gate_is_atomic_and_bounded(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    memory_ledger,
    tenant,
    behavior,
):
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    project = register_object(object_registry, tenant, "Project A", "coherence-project")
    orbit = register_object(object_registry, tenant, "Orbit", "coherence-orbit")
    historical = behavior in {"compatible", "enduring"}
    statement = (
        "Project A uses Orbit's gateway independently of deployment dates."
        if behavior == "enduring"
        else "Project A completed Orbit's January 31 rehearsal."
        if historical
        else "Project A depends on the gateway for Orbit's January 31 deployment."
    )

    def context(content, item, objects):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
            source="coherence",
            item=item,
            content=content,
        )
        bind_objects(object_registry, evidence, objects, viewer)
        return retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId("coherence-" + item),
                trigger_evidence_id=evidence.evidence_id,
            ),
        )

    initial = context(
        statement + " Orbit's deployment target is January 31.", "initial", (project, orbit)
    )
    handles = {o.canonical_name: o.handle for o in initial.resolved_objects}
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))

    def run_request(context):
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
                max_search_rounds=0,
            ),
        )

    def loop(provider, run_journal=journal):
        return SemanticLoop(
            provider,
            retrieval,
            retrieval,
            TrustedAdmission(evidence_ledger, object_registry),
            memory_ledger,
            run_journal,
            object_state_store=store,
            evidence_hydrator=retrieval,
        )

    seed = SemanticTurnResponse(
        calls=tuple(
            UpdateObjectStateCall(
                object=handles[name],
                add=(
                    StateEntryAdd(
                        dimension="deployment dependency"
                        if name == "Project A"
                        else "deployment target",
                        statement=text,
                        basis_evidence_handles=initial.trigger.evidence_handles,
                    ),
                ),
            )
            for name, text in (
                ("Project A", statement),
                ("Orbit", "Orbit's deployment target is January 31."),
            )
        )
    )
    assert (
        loop(ScriptedProvider((seed,))).run(run_request(initial)).disposition
        == SemanticDisposition.COMPLETED_WITH_WRITES
    )
    changed = context(
        "Orbit accepts February 14 for deployment. January 31 is explicitly superseded.",
        "reschedule",
        (orbit,),
    )
    request = run_request(changed)
    turns = []

    class Provider:
        def deliberate(self, turn):
            try:
                return self.respond(turn)
            except Exception:
                import traceback

                traceback.print_exc()
                raise

        def respond(self, turn):
            turns.append(turn)
            # Neither the first proposal nor rejected repair may have written anything.
            assert store.load_version(tenant, viewer, orbit.object_id, 2) is None
            assert store.load_version(tenant, viewer, project.object_id, 2) is None
            if turn.coherence_review is not None:
                if behavior == "protocol" and len(turns) == 2:
                    raise SemanticModelProtocolError(("missing_findings",))
                if behavior == "protocol" and len(turns) == 3:
                    assert turn.phase == SemanticPhase.PROTOCOL_CORRECTION
                    assert turn.protocol_issues[0].code == "missing_findings"
                if behavior == "invalid":
                    return SemanticTurnResponse()
                if behavior == "timeout":
                    raise TimeoutError("audit timeout")
                finding = StateCoherenceFinding(
                    entry=turn.coherence_review.required_entries[0],
                    verdict=(
                        "compatible"
                        if historical
                        or (
                            turn.repair_scope is None
                            and len(turns) >= 4
                            and behavior not in {"exhaust", "uncertain"}
                        )
                        else "uncertain"
                        if behavior == "uncertain"
                        else "stale"
                    ),
                    reason="Historical rehearsal remains true."
                    if historical
                    else "The retained current dependency must reflect the superseded target.",
                    evidence_handles=turn.context.trigger.evidence_handles,
                )
                if behavior == "foreign":
                    finding = finding.model_copy(
                        update={
                            "evidence_handles": (
                                RunHandle(kind=HandleKind.EVIDENCE, token="not-issued"),
                            )
                        }
                    )
                findings = (finding, finding) if behavior == "duplicate" else (finding,)
                return SemanticTurnResponse(calls=(StateCoherenceReviewCall(findings=findings),))
            project_view = next(
                s
                for s in turn.object_local_states
                if s.object_handle
                != next(
                    o.handle for o in turn.context.resolved_objects if o.canonical_name == "Orbit"
                )
            )
            orbit_view = next(
                s for s in turn.object_local_states if s.object_handle != project_view.object_handle
            )
            basis = turn.context.trigger.evidence_handles
            revised = turn.repair_scope is not None
            if revised:
                if behavior == "abandon":
                    return SemanticTurnResponse()
                assert turn.repair_scope.coherence_findings, turn.repair_scope.issues
                assert turn.repair_scope.coherence_findings[0].verdict in {"stale", "uncertain"}
            project_call = UpdateObjectStateCall(
                object=project_view.object_handle,
                **(
                    {
                        "revise": (
                            StateEntryRevision(
                                entry=project_view.entries[0].entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                statement=(
                                    "Project A depends on the gateway for Orbit's "
                                    "February 14 deployment."
                                ),
                                basis_evidence_handles=basis,
                            ),
                        )
                    }
                    if revised
                    else {
                        "keep": (
                            StateEntryKeep(
                                entry=project_view.entries[0].entry,
                                reason="The original source is still authentic.",
                            ),
                        )
                    }
                ),
            )
            return SemanticTurnResponse(
                calls=(
                    project_call,
                    UpdateObjectStateCall(
                        object=orbit_view.object_handle,
                        revise=(
                            StateEntryRevision(
                                entry=orbit_view.entries[0].entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                statement="Orbit's deployment target is February 14.",
                                basis_evidence_handles=basis,
                            ),
                        ),
                    ),
                )
            )

    class Interrupted(BaseException):
        pass

    class InterruptJournal:
        def __getattr__(self, name):
            return getattr(journal, name)

        def mark_attempt_error(self, *args, **kwargs):
            journal.mark_attempt_error(*args, **kwargs)
            raise Interrupted()

    if behavior == "replay":
        with pytest.raises(Interrupted):
            loop(Provider(), InterruptJournal()).run(request)
    outcome = loop(Provider()).run(request)
    if behavior in {"repair", "compatible", "enduring", "replay", "protocol"}:
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
        current = store.load_version(tenant, viewer, orbit.object_id, 2)
        assert "February 14" in current.active_entries[0].statement
        assert len(turns) == (2 if historical else 5 if behavior == "protocol" else 4)
        if historical:
            assert store.load_version(tenant, viewer, project.object_id, 2) is None
        else:
            assert (
                "February 14"
                in store.load_version(tenant, viewer, project.object_id, 2)
                .active_entries[0]
                .statement
            )
        replay = loop(ScriptedProvider(())).run(request)
        assert replay.replayed
    else:
        assert outcome.disposition in {
            SemanticDisposition.UNRESOLVED_NO_WRITE,
            SemanticDisposition.FAILED_TERMINAL,
            SemanticDisposition.FAILED_RETRYABLE,
        }, outcome
        assert store.load_version(tenant, viewer, orbit.object_id, 2) is None
        assert store.load_version(tenant, viewer, project.object_id, 2) is None
        assert len(turns) <= 4
        assert (
            outcome.error_code
            == {
                "timeout": "provider_call_failed",
                "foreign": "state_coherence_review_incomplete",
                "duplicate": "state_coherence_review_incomplete",
                "invalid": "state_coherence_review_invalid",
                "abandon": "state_coherence_repair_abandoned",
                "exhaust": "semantic_repair_exhausted",
                "uncertain": "semantic_repair_exhausted",
            }[behavior]
        )
