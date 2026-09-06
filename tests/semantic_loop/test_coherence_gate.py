"""Real-store control tests of the precommit boundary, not live semantic quality proof."""

import pytest

from fyralis.foundation import FrozenClock, HandleKind, RunHandle, RunId
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    ObjectLocalStateCloseDisposition,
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
    StateEntryClosure,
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
        "admission_then_coherence_replay",
        "admission_then_coherence",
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
        "missing_requirements",
        "ownership",
        "cancelled",
        "completed",
        "corrected_relationship",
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
    admission_first = behavior.startswith("admission_then_coherence")
    historical = behavior in {"compatible", "enduring"}
    statement = (
        "Project A uses Orbit's gateway independently of deployment dates."
        if behavior == "enduring"
        else "Project A completed Orbit's January 31 rehearsal."
        if historical
        else "Project A depends on the gateway for Orbit's January 31 deployment."
    )

    orbit_before = "Orbit's deployment target is January 31."
    orbit_after = "Orbit's deployment target is February 14."
    project_after = "Project A depends on the gateway for Orbit's February 14 deployment."
    trigger = "Orbit accepts February 14 for deployment. January 31 is explicitly superseded."
    dimension = "deployment dependency"
    orbit_dimension = "deployment target"
    closure = None
    change_required = "Remove the superseded January31 target from current deployment meaning."
    preserve_supported = "Preserve the independently supported ongoing gateway dependency."
    if behavior == "ownership":
        statement = "Project A's review owner is Maya from Orbit."
        orbit_before = "Orbit's review owner is Maya."
        orbit_after = "Orbit's review owner is Noor."
        project_after = "Project A's review owner is Noor from Orbit."
        trigger = (
            "Orbit's review owner changes from Maya to Noor; "
            "Project A's review continues under Noor."
        )
        dimension = orbit_dimension = "review owner"
        change_required = "Replace Maya as current review owner with Noor."
        preserve_supported = "Project A still has an Orbit review owner; do not remove the review."
    elif behavior in {"cancelled", "completed", "corrected_relationship"}:
        outcome = {
            "cancelled": ("cancelled", "ended", ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT),
            "completed": ("completed", "was fulfilled", ObjectLocalStateCloseDisposition.RESOLVED),
            "corrected_relationship": (
                "corrected",
                "never existed",
                ObjectLocalStateCloseDisposition.RETRACTED,
            ),
        }[behavior]
        orbit_after = f"Orbit's deployment is {outcome[0]}."
        trigger = (
            f"Orbit's deployment is {outcome[0]}. "
            f"Project A's deployment gateway dependency {outcome[1]}."
        )
        closure = outcome[2]
        change_required = f"Project A's deployment gateway dependency {outcome[1]}."
        preserve_supported = (
            "Preserve the evidenced outcome; no continuing gateway dependency is supported."
        )
    if historical:
        change_required = "None; the retained fact is independently valid in its stated scope."
        preserve_supported = statement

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

    initial = context(statement + " " + orbit_before, "initial", (project, orbit))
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
                        dimension=dimension if name == "Project A" else orbit_dimension,
                        statement=text,
                        basis_evidence_handles=initial.trigger.evidence_handles,
                    ),
                ),
            )
            for name, text in (
                ("Project A", statement),
                ("Orbit", orbit_before),
            )
        )
    )
    assert (
        loop(ScriptedProvider((seed,))).run(run_request(initial)).disposition
        == SemanticDisposition.COMPLETED_WITH_WRITES
    )
    changed = context(
        trigger,
        "reschedule",
        (orbit,),
    )
    request = run_request(changed)
    turns = []
    original_findings = []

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
                if original_findings:
                    assert turn.coherence_review.prior_findings == original_findings[0]
                else:
                    assert turn.coherence_review.prior_findings == ()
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
                    change_required=change_required,
                    preserve_supported=preserve_supported,
                    uncertainty="Do not infer effects beyond the supplied evidence.",
                    entry=turn.coherence_review.required_entries[0],
                    verdict=(
                        "compatible"
                        if historical
                        or (
                            turn.repair_scope is None
                            and len(turns) >= (5 if admission_first else 4)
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
                if behavior == "missing_requirements":
                    finding = finding.model_copy(update={"change_required": None})
                if behavior == "foreign":
                    finding = finding.model_copy(
                        update={
                            "evidence_handles": (
                                RunHandle(kind=HandleKind.EVIDENCE, token="not-issued"),
                            )
                        }
                    )
                findings = (finding, finding) if behavior == "duplicate" else (finding,)
                if not original_findings:
                    original_findings.append(findings)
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
            revised = turn.repair_scope is not None and bool(turn.repair_scope.coherence_findings)
            if revised:
                if behavior == "abandon":
                    return SemanticTurnResponse()
                assert turn.repair_scope.coherence_findings == original_findings[0]
                assert turn.repair_scope.coherence_findings[0].verdict in {"stale", "uncertain"}
            project_call = UpdateObjectStateCall(
                object=project_view.object_handle,
                **(
                    {
                        "revise": (
                            StateEntryRevision(
                                entry=project_view.entries[0].entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                statement=project_after,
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
            if revised and closure is not None:
                project_call = UpdateObjectStateCall(
                    object=project_view.object_handle,
                    close=(
                        StateEntryClosure(
                            entry=project_view.entries[0].entry,
                            disposition=closure,
                            reason=change_required,
                            basis_evidence_handles=basis,
                        ),
                    ),
                )
            return SemanticTurnResponse(
                calls=(
                    *((project_call,) if turn.repair_scope is None or revised else ()),
                    UpdateObjectStateCall(
                        object=orbit_view.object_handle,
                        revise=(
                            StateEntryRevision(
                                entry=orbit_view.entries[0].entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                statement=orbit_after,
                                basis_evidence_handles=(
                                    RunHandle(kind=HandleKind.EVIDENCE, token="not-issued"),
                                )
                                if admission_first and len(turns) == 1
                                else basis,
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
            if behavior != "admission_then_coherence_replay" or "state_coherence_conflict" in str(
                args
            ):
                raise Interrupted()

    if behavior in {"replay", "admission_then_coherence_replay"}:
        with pytest.raises(Interrupted):
            loop(Provider(), InterruptJournal()).run(request)
    outcome = loop(Provider()).run(request)
    if behavior in {
        "admission_then_coherence_replay",
        "admission_then_coherence",
        "repair",
        "compatible",
        "enduring",
        "replay",
        "protocol",
        "ownership",
        "cancelled",
        "completed",
        "corrected_relationship",
    }:
        with connection_factory() as debug:
            errors = debug.execute(
                "select error_code from semantic_runs.attempts where error_code is not null"
            ).fetchall()
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, (outcome, errors)
        current = store.load_version(tenant, viewer, orbit.object_id, 2)
        assert current.active_entries[0].statement == orbit_after
        assert len(turns) == (
            2 if historical else 5 if behavior == "protocol" or admission_first else 4
        )
        if historical:
            assert store.load_version(tenant, viewer, project.object_id, 2) is None
        elif closure is not None:
            assert not store.load_version(tenant, viewer, project.object_id, 2).active_entries
        else:
            assert (
                store.load_version(tenant, viewer, project.object_id, 2).active_entries[0].statement
                == project_after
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
                "missing_requirements": "state_coherence_review_incomplete",
                "timeout": "provider_call_failed",
                "foreign": "state_coherence_review_incomplete",
                "duplicate": "state_coherence_review_incomplete",
                "invalid": "state_coherence_review_invalid",
                "abandon": "state_coherence_repair_abandoned",
                "exhaust": "semantic_repair_exhausted",
                "uncertain": "semantic_repair_exhausted",
            }[behavior]
        )
