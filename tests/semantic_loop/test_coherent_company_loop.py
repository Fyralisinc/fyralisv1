"""Regressions for the actual broken boundaries, using disposable PostgreSQL State."""

from datetime import datetime

import pytest

from fyralis.foundation import EvidenceId, FrozenClock, ObjectId, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresInvestigationStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    learning_compat,
)
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning import (
    LearningTrajectory,
    PostgresLearningStateWriter,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningSearchRound,
    LearningSeedProposal,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    _bounded_case_entries,
    validate_learning_discovery,
)
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.support.observed_states import _seed_connected_observed_states
from tests.support.semantic_loop_coherent_company_loop import _entry
from tests.support.semantic_loop_scientific_learning import ScientificModel


def _case(entries):
    return LearningTrajectory(
        trajectory_id="case:a", episode_id="object:a", access_scope_digest="0" * 64, entries=entries
    )


def test_case_selection_preserves_old_ownership_alongside_repeated_outcome_updates():
    entries = [_entry("ownership", 1), _entry("duration", 2)]
    entries += [_entry("outcome", version) for version in range(3, 15)]
    selected = _bounded_case_entries(entries)
    assert len(selected) == 8
    assert {"ownership", "duration", "outcome"} == {entry.dimension for entry in selected}
    assert _entry("outcome", 14) in selected


def test_search_merges_known_case_and_rejects_changed_authority_or_immutable_bytes():
    initial = _case((_entry("ownership", 1),))
    request = LearningHypothesisRequest(
        seed_id="merge",
        hypothesis="Does ownership relate to duration?",
        why_useful="Compare.",
        trajectories=(initial,),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("project-a"), object_name="A", object_kind="project"
            ),
        ),
    )
    search = LearningSearchRound(
        ordinal=1,
        questions=("What was the measured duration?",),
        trajectories=(_case((_entry("duration", 2),)),),
        result_digest="2" * 64,
    )
    loop = object.__new__(PostgresScientificLearningLoop)
    merged = loop._merge_search_trajectories(request, search)
    assert {entry.dimension for entry in merged.trajectories[0].entries} == {
        "ownership",
        "duration",
    }
    assert loop._merge_search_trajectories(merged, search) == merged
    for invalid in (
        search.trajectories[0].model_copy(update={"access_scope_digest": "3" * 64}),
        _case((_entry("ownership", 1, statement="Changed immutable bytes"),)),
        search.trajectories[0].model_copy(update={"episode_id": "different-object"}),
    ):
        with pytest.raises(SemanticRunConflict):
            loop._merge_search_trajectories(
                request, search.model_copy(update={"trajectories": (invalid,)})
            )


def _append_completed_cases(
    connect, instant, ledger, registry, tenant, viewer, projects, store, *, index_start=0
):
    retrieval = PostgresRetrieval(connect)
    journal = PostgresRunJournal(connect, clock=FrozenClock(instant))
    latest = None
    for index, project in enumerate(projects, index_start):
        evidence = commit_evidence(
            ledger,
            tenant,
            source=f"completion-{index}",
            item="outcome",
            content=f"{project.canonical_name} approval took {index} days.",
        )
        latest = evidence.evidence_id
        bind_objects(registry, evidence, (project,), viewer)
        run_id = RunId(f"completed-case-{index}")
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=run_id,
                principal=viewer,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        target = store.load(tenant, viewer, context.snapshot, (project.object_id,)).targets[0]
        current = target.current
        assert current is not None
        mutations = tuple(
            make_object_local_state_entry_mutation(
                operation_ordinal=ordinal,
                operation="add",
                dimension=dimension,
                entry_id=f"completed-{index}-{dimension}",
                entry_version=1,
                entry_version_id=f"completed-{index}-{dimension}-v1",
                statement=statement,
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(project.object_id,),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            for ordinal, (dimension, statement) in enumerate(
                (
                    ("approval outcome", f"{project.canonical_name} was approved."),
                    ("approval duration", f"{project.canonical_name} approval took {index} days."),
                ),
                1,
            )
        )
        store.apply_effects(
            tenant,
            run_id,
            viewer,
            (
                make_object_local_state_entry_effect(
                    effect_ordinal=1,
                    object_id=project.object_id,
                    expected_object_version=target.object_version,
                    expected_state_version=current.state_version,
                    expected_prior_effect_digest=current.effect_digest,
                    supporting_evidence_ids=(evidence.evidence_id,),
                    grounded_object_ids=(project.object_id,),
                    entry_mutations=mutations,
                    active_entry_version_ids=(
                        *current.active_entry_version_ids,
                        *(mutation.entry_version_id for mutation in mutations),
                    ),
                    access_scope_digest=context.snapshot.access_scope_digest,
                    formation_context=ObjectLocalStateFormationContext(
                        turn_request_digest="1" * 64,
                        model_evidence_ids=(evidence.evidence_id,),
                        trigger_evidence_ids=(evidence.evidence_id,),
                    ),
                ),
            ),
        )
    return latest


@pytest.mark.parametrize("hide_inquiry", [False, True])
@pytest.mark.parametrize("locally_resolved", [False, True])
@pytest.mark.parametrize("crash_stage", [None, "before_settlement", "after_settlement"])
def test_inquiry_resumes_complete_six_cases_settles_and_replays(
    connection_factory,
    instant: datetime,
    evidence_ledger,
    object_registry,
    tenant,
    hide_inquiry,
    locally_resolved,
    crash_stage,
    monkeypatch,
):
    viewer, _, projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        owner_count=6,
        paired=False,
    )

    assert len(projects) == 6

    class ContinuingModel(ScientificModel):
        def discover_learning(self, request):
            self.discovery_requests.append(request)
            inquiry = next(iter(request.resumable_investigations), None)
            return LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=(
                            inquiry.question
                            if inquiry
                            else "Does rollback ownership predict approval duration?"
                        ),
                        why_useful="Completed outcomes make the pending comparison testable.",
                        focus_object_ids=tuple(sorted(project.object_id for project in projects)),
                        source_entry_version_ids=tuple(
                            entry.entry_version_id for entry in request.frontier_entries
                        )[:12],
                        resume_investigation_id=None
                        if inquiry is None
                        else inquiry.investigation_id,
                    ),
                )
            )

        def test_learning_hypothesis(self, request):
            output = super().test_learning_hypothesis(request)
            if self.investigate and request.investigation is not None:
                return output.model_copy(
                    update={
                        "reason": (
                            "One later approval is observed; the remaining cases are unknown."
                        ),
                        "proposal": output.proposal.model_copy(
                            update={
                                "resolution_test": "Observe the remaining five approval outcomes."
                            }
                        ),
                    }
                )
            return output

    model = ContinuingModel(investigate=True)
    loop = PostgresScientificLearningLoop(
        connection_factory,
        model,
        store,
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    )
    retrieval = PostgresRetrieval(connection_factory)

    def snapshot(name):
        with connection_factory() as connection:
            row = connection.execute(
                "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s "
                "ORDER BY evidence_sequence DESC LIMIT 1",
                (str(tenant),),
            ).fetchone()
        return retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(name),
                trigger_evidence_id=EvidenceId(row[0]),
            ),
        ).snapshot

    first_snapshot = snapshot("pending-snapshot")
    frontier_request = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        principal=viewer,
        learning_scope="company",
        learning_run_id=RunId("pending-frontier"),
    )
    original_complete = loop._complete_frontier

    def interrupted_frontier(*args, **kwargs):
        raise RuntimeError("simulated discovery acknowledgement loss")

    monkeypatch.setattr(loop, "_complete_frontier", interrupted_frontier)
    with pytest.raises(RuntimeError, match="discovery acknowledgement loss"):
        learning_compat.run_frontier_once(loop, frontier_request)
    monkeypatch.setattr(loop, "_complete_frontier", original_complete)
    first = learning_compat.run_frontier_once(loop, frontier_request)
    assert len(model.discovery_requests) == 1
    original_request = ScientificLearningSeedRequest(
        tenant_id=tenant,
        principal=viewer,
        learning_scope="company",
        snapshot=first_snapshot,
        seed_id=first.seed_ids[0],
    )
    pending = learning_compat.run_next_seed(loop, original_request)
    assert pending.disposition == "investigation"
    inquiry_id = pending.investigation_ids[0]
    no_change = learning_compat.run_frontier_once(
        loop, frontier_request.model_copy(update={"learning_run_id": RunId("unchanged-frontier")})
    )
    assert no_change.disposition == "no_work" and no_change.provider_calls == 0

    # A partial later observation advances the existing inquiry without settling it.
    partial_progress = not hide_inquiry and not locally_resolved and crash_stage is None
    if partial_progress:
        _append_completed_cases(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            viewer,
            projects[:1],
            store,
        )
        partial = learning_compat.run_frontier_once(
            loop, frontier_request.model_copy(update={"learning_run_id": RunId("partial-frontier")})
        )
        issued_inquiry = model.discovery_requests[-1].resumable_investigations[0]
        assert issued_inquiry.working_state == pending.reason
        assert issued_inquiry.next_needed == issued_inquiry.resolution_need
        partial_request = original_request.model_copy(
            update={"seed_id": partial.seed_ids[0], "snapshot": snapshot("partial-snapshot")}
        )
        progress = learning_compat.run_next_seed(loop, partial_request)
        assert progress.disposition == "investigation"
        assert progress.investigation_ids == (inquiry_id,)
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT status,working_state,next_needed,progress_count "
                "FROM semantic_runs.investigations WHERE tenant_id=%s AND investigation_id=%s",
                (str(tenant), inquiry_id),
            ).fetchone() == (
                "open",
                progress.reason,
                "Observe the remaining five approval outcomes.",
                1,
            )
        calls = len(model.hypothesis_requests)
        assert learning_compat.run_next_seed(loop, partial_request).replayed
        assert len(model.hypothesis_requests) == calls

    _append_completed_cases(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        viewer,
        projects[1:] if partial_progress else projects,
        store,
        index_start=1 if partial_progress else 0,
    )
    second_snapshot = snapshot("completed-snapshot")
    if locally_resolved:
        from fyralis.semantic_loop.investigations import InvestigationDecisionEffect
        from fyralis.semantic_loop.types import InvestigationDisposition, InvestigationDurability

        with connection_factory() as connection:
            basis = tuple(
                EvidenceId(row[0])
                for row in connection.execute(
                    "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s "
                    "ORDER BY evidence_sequence DESC LIMIT 6",
                    (str(tenant),),
                ).fetchall()
            )
        loop._investigations.apply_effects(
            tenant,
            RunId("completed-case-5"),
            (),
            (
                InvestigationDecisionEffect(
                    effect_ordinal=1,
                    investigation_id=inquiry_id,
                    disposition=InvestigationDisposition.RESOLVED,
                    durability=InvestigationDurability.LOCAL_ONLY,
                    reason="The completed outcomes answer the bounded comparison locally.",
                    evidence_ids=basis,
                    matched_evidence_sequence=second_snapshot.evidence_cutoff_sequence,
                ),
            ),
            max_open=100,
            inactivity_window=10_000,
        )
    if hide_inquiry:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE semantic_runs.investigations SET access_compartments=%s "
                "WHERE tenant_id=%s AND investigation_id=%s",
                (["leadership"], str(tenant), inquiry_id),
            )
    second = learning_compat.run_frontier_once(
        loop,
        frontier_request.model_copy(
            update={"learning_run_id": RunId("completed-frontier"), "max_meaningful_transitions": 6}
        ),
    )
    issued = model.discovery_requests[-1]
    if hide_inquiry:
        assert issued.resumable_investigations == ()
        assert issued.open_investigation_questions == ()
        return
    assert issued.resumable_investigations[0].investigation_id == inquiry_id
    assert issued.resumable_investigations[0].status == ("resolved" if locally_resolved else "open")
    if partial_progress:
        assert issued.resumable_investigations[0].working_state == progress.reason
        assert issued.resumable_investigations[0].next_needed == (
            "Observe the remaining five approval outcomes."
        )
        assert issued.resumable_investigations[0].resolution_need != (
            issued.resumable_investigations[0].next_needed
        )
    from fyralis.providers.codex_cli import _learning_discovery_schema

    schema = _learning_discovery_schema(issued)
    seed_properties = schema["properties"]["seeds"]["items"]["properties"]
    assert seed_properties["resume_investigation_id"]["anyOf"][0]["enum"] == [inquiry_id]
    assert set(seed_properties["focus_object_ids"]["items"]["enum"]) >= {
        str(project.object_id) for project in projects
    }
    assert issued.resumable_investigations[0].focus_object_ids == tuple(
        sorted(project.object_id for project in projects)
    )
    second_request = original_request.model_copy(
        update={"seed_id": second.seed_ids[0], "snapshot": second_snapshot}
    )
    model.investigate = False
    model.write = True
    if crash_stage:
        original_decide = loop._decide_inquiry

        def interrupted_decision(*args, **kwargs):
            if crash_stage == "after_settlement":
                original_decide(*args, **kwargs)
            raise RuntimeError("simulated acknowledgement loss")

        monkeypatch.setattr(loop, "_decide_inquiry", interrupted_decision)
        with pytest.raises(RuntimeError, match="acknowledgement loss"):
            learning_compat.run_next_seed(loop, second_request)
        monkeypatch.setattr(loop, "_decide_inquiry", original_decide)
    learned = learning_compat.run_next_seed(loop, second_request)
    assert learned.disposition == "learned_belief", learned.reason
    actual = model.hypothesis_requests[-1]
    assert actual.investigation.investigation_id == inquiry_id
    for project in projects:
        case = next(
            item for item in actual.trajectories if item.entries[0].object_id == project.object_id
        )
        assert {"rollback ownership", "approval outcome", "approval duration"} <= {
            entry.dimension for entry in case.entries
        }
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT investigation_id,status FROM semantic_runs.investigations WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall()
    assert rows == [(inquiry_id, "resolved")]
    if locally_resolved:
        with connection_factory() as connection:
            assert (
                connection.execute(
                    "SELECT closed_by_run FROM semantic_runs.investigations "
                    "WHERE tenant_id=%s AND investigation_id=%s",
                    (str(tenant), inquiry_id),
                ).fetchone()[0]
                == "completed-case-5"
            )
    calls_before = len(model.hypothesis_requests)
    assert learning_compat.run_next_seed(loop, second_request).replayed
    assert learning_compat.run_next_seed(loop, original_request).disposition == "investigation"
    assert len(model.hypothesis_requests) == calls_before
    # A request against the old frozen snapshot cannot see the new measurements.
    old_cases = loop._load_trajectories(
        original_request,
        tuple(e.entry_version_id for e in model.discovery_requests[0].frontier_entries),
        tuple(project.object_id for project in projects),
    )
    assert all(
        entry.dimension == "rollback ownership" for case in old_cases for entry in case.entries
    )
    remaining = learning_compat.run_frontier_once(
        loop,
        frontier_request.model_copy(
            update={"learning_run_id": RunId("remaining-outcomes-frontier")}
        ),
    )
    assert remaining.disposition == "queued"
    assert model.discovery_requests[-1].resumable_investigations == ()
    # The model cannot turn an arbitrary ID into authority to settle an inquiry.
    proposed = model.discover_learning(issued)
    with pytest.raises(ValueError, match="unissued"):
        validate_learning_discovery(
            issued,
            proposed.model_copy(
                update={
                    "seeds": (
                        proposed.seeds[0].model_copy(
                            update={"resume_investigation_id": "not-issued"}
                        ),
                    )
                }
            ),
        )


def test_provider_schema_excludes_the_exact_case_typo_from_failed_live_call():
    from fyralis.providers.codex_cli import (
        _learning_hypothesis_schema,
        _validate_learning_hypothesis_references,
    )
    from fyralis.semantic_loop.scientific_learning import LearningHypothesisOutput

    issued = "case:obj_812a97a27702760ec1370cc487668355"
    typo = "case:obj_812a97a27760ec1370cc487668355"
    case = _case((_entry("duration", 1),)).model_copy(update={"trajectory_id": issued})
    request = LearningHypothesisRequest(
        seed_id="exact-live-typo",
        hypothesis="Test the measured duration.",
        why_useful="Compare.",
        trajectories=(case,),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("project-a"), object_name="A", object_kind="project"
            ),
        ),
    )
    schema = _learning_hypothesis_schema()
    assert "assessment" in schema["properties"]
    assert "grounding_trajectory_ids" not in schema["properties"]
    output = LearningHypothesisOutput(
        decision="no_candidate", reason="No conclusion.", falsification_trajectory_ids=(typo,)
    )
    with pytest.raises(ValueError, match="unissued Object history"):
        _validate_learning_hypothesis_references(request, output)
