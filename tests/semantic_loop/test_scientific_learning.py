from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.evaluation.learning_meaning_fixture import fixture_output
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, FrozenClock, ObjectId, RunId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresInvestigationStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningStateEntryVersion,
    LearningTrajectory,
    PostgresLearningStateWriter,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningFrontierEntry,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningProposal,
    LearningSearchRound,
    LearningSeedProposal,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    _learning_statement,
    normalize_learning_discovery,
    normalize_learning_hypothesis,
    render_learning_discovery_prompt,
    validate_learning_discovery,
)
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.semantic_loop.test_learning_runtime import (
    _append_connected_observed_states,
    _seed_connected_observed_states,
)


class ScientificModel:
    def __init__(
        self,
        *,
        search_first: bool = False,
        write: bool = False,
        investigate: bool = False,
        empty_investigation_focus: bool = False,
        contextualize_non_support: bool = False,
        neutralize_first_non_support: bool = False,
    ) -> None:
        self.search_first = search_first
        self.write = write
        self.investigate = investigate
        self.empty_investigation_focus = empty_investigation_focus
        self.contextualize_non_support = contextualize_non_support
        self.neutralize_first_non_support = neutralize_first_non_support
        self.seed_count = 1
        self.discovery_requests: list[LearningDiscoveryRequest] = []
        self.hypothesis_requests: list[LearningHypothesisRequest] = []

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        self.discovery_requests.append(request)
        entry_ids = tuple(sorted(item.entry_version_id for item in request.frontier_entries))
        by_entry = {item.entry_version_id: item for item in request.frontier_entries}
        groups = (entry_ids,) if self.seed_count == 1 else (entry_ids[:3], entry_ids[3:])
        return LearningDiscoveryOutput(
            seeds=tuple(
                LearningSeedProposal(
                    ordinal=ordinal,
                    hypothesis="Missing rollback ownership may be associated with readiness waits.",
                    why_useful="It could improve risk interpretation before another release.",
                    focus_object_ids=tuple(
                        sorted({by_entry[item].object_id for item in group}, key=str)
                    )[:2],
                    source_entry_version_ids=group,
                )
                for ordinal, group in enumerate(groups, start=1)
            ),
        )

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        if self.search_first and not request.search_rounds:
            return fixture_output(
                request,
                decision="search",
                search_questions=("Which release episodes had assigned rollback ownership?",),
                reason="Search for a disconfirming ownership case.",
            )
        if self.investigate:
            support = request.trajectories[:1]
            return fixture_output(
                request,
                decision="investigation",
                basis_entry_version_ids=tuple(
                    sorted(
                        {entry.entry_version_id for case in support[:1] for entry in case.entries}
                    )
                ),
                grounding_trajectory_ids=(support[0].trajectory_id,),
                proposal=LearningProposal(
                    text="Does missing rollback ownership predict readiness waits?",
                    resolution_test=(
                        "Observe additional comparable releases with and without assigned "
                        "ownership."
                    ),
                ),
                reason="The question is consequential but current support is insufficient.",
            )
        if not self.write:
            support = (
                request.trajectories[:2] if self.contextualize_non_support else request.trajectories
            )
            context = request.trajectories[2:] if self.contextualize_non_support else ()
            return fixture_output(
                request,
                decision="no_candidate",
                basis_entry_version_ids=tuple(
                    sorted({entry.entry_version_id for case in support for entry in case.entries})
                ),
                grounding_trajectory_ids=tuple(item.trajectory_id for item in support),
                falsification_trajectory_ids=tuple(item.trajectory_id for item in context),
                reason="The bounded histories do not establish a reusable conclusion.",
            )
        support_items: list[LearningTrajectory] = []
        support_owners: set[ObjectId] = set()
        for item in request.trajectories:
            owner_id = item.entries[0].object_id
            if (
                owner_id != request.owner_candidates[0].object_id
                and owner_id not in support_owners
                and len(support_items) < 2
            ):
                support_items.append(item)
                support_owners.add(owner_id)
        support = tuple(support_items)
        return fixture_output(
            request,
            decision="learned_belief",
            basis_entry_version_ids=tuple(
                sorted({entry.entry_version_id for case in support for entry in case.entries})
            ),
            grounding_trajectory_ids=tuple(item.trajectory_id for item in support),
            falsification_trajectory_ids=(support[1].trajectory_id,),
            proposal=LearningProposal(
                dimension="rollback ownership association with readiness waits",
                text=(
                    "In the reviewed release-readiness workflow, missing rollback ownership is "
                    "associated with readiness waits; this is not established as causal."
                ),
            ),
            reason="Two independent episodes support a narrow noncausal association.",
        )


class LifecycleScientificModel:
    def __init__(self) -> None:
        self.discovery_requests: list[LearningDiscoveryRequest] = []
        self.hypothesis_requests: list[LearningHypothesisRequest] = []

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        self.discovery_requests.append(request)
        source_ids = tuple(item.entry_version_id for item in request.frontier_entries)
        if request.active_synthesized_entries:
            target = request.active_synthesized_entries[0]
            return LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="Later ownership changes may narrow the active learned belief.",
                        why_useful="The active belief should not remain broader than later cases.",
                        focus_object_ids=(target.owner_object_id,),
                        source_entry_version_ids=source_ids,
                        target_entry_version_id=target.entry_version_id,
                    ),
                )
            )
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis="Missing rollback ownership may be associated with readiness waits.",
                    why_useful="It may improve interpretation of later readiness reviews.",
                    focus_object_ids=tuple(
                        dict.fromkeys(item.object_id for item in request.frontier_entries)
                    )[:2],
                    source_entry_version_ids=source_ids,
                ),
            )
        )

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.hypothesis_requests.append(request)
        grounding = request.trajectories[:2]
        falsification = request.trajectories[2:3] or request.trajectories[:1]
        target = request.target_entry_version_id
        if target is None:
            return fixture_output(
                request,
                decision="learned_belief",
                basis_entry_version_ids=tuple(
                    sorted({entry.entry_version_id for case in grounding for entry in case.entries})
                ),
                grounding_trajectory_ids=tuple(item.trajectory_id for item in grounding),
                falsification_trajectory_ids=tuple(item.trajectory_id for item in falsification),
                proposal=LearningProposal(
                    dimension="rollback ownership association with readiness waits",
                    text=(
                        "In the initial reviewed cases, missing rollback ownership was associated "
                        "with readiness waits; this is a narrow noncausal observation."
                    ),
                ),
                reason="Two independent initial cases support a qualified association.",
            )
        active = next(
            item for item in request.active_synthesized_entries if item.entry_version_id == target
        )
        return fixture_output(
            request,
            decision="learned_belief",
            basis_entry_version_ids=tuple(
                sorted({entry.entry_version_id for case in grounding for entry in case.entries})
            ),
            grounding_trajectory_ids=tuple(item.trajectory_id for item in grounding),
            falsification_trajectory_ids=tuple(item.trajectory_id for item in falsification),
            proposal=LearningProposal(
                dimension=active.dimension,
                text=(
                    "In the reviewed cases, the association appeared only while rollback "
                    "ownership was missing; later assigned ownership narrows the earlier belief."
                ),
                target_entry_version_id=target,
            ),
            reason="Later independent cases contradict the broader continuing association.",
        )


def _runtime(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    model: ScientificModel,
    *,
    connected: bool = True,
    fallback_owner: bool = False,
) -> tuple[
    PostgresScientificLearningLoop, ScientificLearningFrontierRequest, ScientificLearningSeedRequest
]:
    viewer, _workflow, _projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        connected=connected,
    )
    fallback_owner_object_id = None
    if fallback_owner:
        fallback_owner_object_id = object_registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.ORGANIZATION,
                canonical_name="CompanyYear Test Company",
            ),
            "scientific-learning-companyyear-root",
        ).object.object_id
    retrieval = PostgresRetrieval(connection_factory)
    with connection_factory() as connection:
        evidence_row = connection.execute(
            """
            SELECT evidence_id FROM evidence.items
            WHERE tenant_id=%s ORDER BY evidence_sequence LIMIT 1
            """,
            (str(tenant),),
        ).fetchone()
    assert evidence_row is not None
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("scientific-learning-snapshot"),
            trigger_evidence_id=EvidenceId(evidence_row[0]),
        ),
    )
    writer = PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant))
    loop = PostgresScientificLearningLoop(
        connection_factory,
        model,
        store,
        writer,
        PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    )
    frontier = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        learning_run_id=RunId("scientific-frontier-1"),
        learning_scope="company",
        principal=viewer,
    )
    seed = ScientificLearningSeedRequest(
        tenant_id=tenant,
        learning_scope="company",
        principal=viewer,
        snapshot=context.snapshot,
        fallback_owner_object_id=fallback_owner_object_id,
    )
    return loop, frontier, seed


def test_discovery_leaves_unselected_frontier_entries_for_trusted_carryover() -> None:
    request = LearningDiscoveryRequest(
        learning_run_id=RunId("discovery-accounting"),
        frontier_entries=tuple(
            LearningFrontierEntry(
                learning_sequence=ordinal,
                entry_id=f"entry-{ordinal}",
                entry_version_id=f"entry-{ordinal}-v1",
                object_id=ObjectId(f"object-{ordinal}"),
                object_name=f"Object {ordinal}",
                dimension="status",
                statement=f"Object {ordinal} is ready.",
            )
            for ordinal in range(1, 4)
        ),
    )
    output = LearningDiscoveryOutput(
        seeds=(
            LearningSeedProposal(
                ordinal=1,
                hypothesis="Readiness may share a governing condition.",
                why_useful="It may improve future interpretation.",
                focus_object_ids=(ObjectId("object-1"),),
                source_entry_version_ids=("entry-1-v1",),
            ),
        )
    )
    validate_learning_discovery(request, output)
    assert output.seeds[0].source_entry_version_ids == ("entry-1-v1",)


def test_discovery_prompt_exposes_open_questions_and_suppresses_reworded_duplicates() -> None:
    request = LearningDiscoveryRequest(
        learning_run_id=RunId("discovery-open-investigations"),
        frontier_entries=tuple(
            LearningFrontierEntry(
                learning_sequence=ordinal,
                entry_id=f"entry-{ordinal}",
                entry_version_id=f"entry-{ordinal}-v1",
                object_id=ObjectId(f"object-{ordinal}"),
                object_name=f"Object {ordinal}",
                dimension="status",
                statement=f"Object {ordinal} has a reported status.",
            )
            for ordinal in range(1, 4)
        ),
        open_investigation_questions=(
            "Do source-local project reports remain inconsistent after time alignment?",
        ),
    )

    prompt = render_learning_discovery_prompt(request)

    assert "suppress broader, narrower, or reworded duplicates" in prompt
    assert request.open_investigation_questions[0] in prompt


def test_discovery_requires_belief_challenges_before_novel_hypotheses() -> None:
    request = LearningDiscoveryRequest(
        learning_run_id=RunId("challenge-first"),
        frontier_entries=tuple(
            LearningFrontierEntry(
                learning_sequence=ordinal,
                entry_id=f"entry-{ordinal}",
                entry_version_id=f"entry-{ordinal}-v1",
                object_id=ObjectId(f"object-{ordinal}"),
                object_name=f"Object {ordinal}",
                dimension="status",
                statement=f"Object {ordinal} changed status.",
            )
            for ordinal in range(1, 4)
        ),
        active_synthesized_entries=(
            ActiveSynthesizedEntry(
                owner_object_id=ObjectId("object-1"),
                entry_version_id="learned-status-v1",
                dimension="status pattern",
                statement="Status changes usually resolve within one day.",
            ),
        ),
    )

    with pytest.raises(ValueError, match="challenges must precede"):
        LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis="A novel status relationship may exist.",
                    why_useful="It could improve future interpretation.",
                    focus_object_ids=(ObjectId("object-2"),),
                    source_entry_version_ids=("entry-2-v1",),
                ),
                LearningSeedProposal(
                    ordinal=2,
                    hypothesis="The active one-day belief may no longer hold.",
                    why_useful="It prevents an obsolete expectation from remaining active.",
                    focus_object_ids=(ObjectId("object-1"),),
                    source_entry_version_ids=("entry-1-v1",),
                    target_entry_version_id="learned-status-v1",
                ),
            )
        )

    challenge_first = LearningDiscoveryOutput(
        seeds=(
            LearningSeedProposal(
                ordinal=1,
                hypothesis="The active one-day belief may no longer hold.",
                why_useful="It prevents an obsolete expectation from remaining active.",
                focus_object_ids=(ObjectId("object-1"),),
                source_entry_version_ids=("entry-1-v1",),
                target_entry_version_id="learned-status-v1",
            ),
            LearningSeedProposal(
                ordinal=2,
                hypothesis="A novel status relationship may exist.",
                why_useful="It could improve future interpretation.",
                focus_object_ids=(ObjectId("object-2"),),
                source_entry_version_ids=("entry-2-v1",),
            ),
        )
    )
    validate_learning_discovery(request, challenge_first)


def test_targeted_discovery_inherits_issued_owner_without_model_echo() -> None:
    request = LearningDiscoveryRequest(
        learning_run_id=RunId("trusted-challenge-owner"),
        frontier_entries=tuple(
            LearningFrontierEntry(
                learning_sequence=ordinal,
                entry_id=f"entry-{ordinal}",
                entry_version_id=f"entry-{ordinal}-v2",
                object_id=ObjectId(f"project-{ordinal}"),
                object_name=f"Project {ordinal}",
                dimension="review outcome",
                statement=f"Project {ordinal} completed review on the same day.",
            )
            for ordinal in range(1, 4)
        ),
        active_synthesized_entries=(
            ActiveSynthesizedEntry(
                owner_object_id=ObjectId("company-year"),
                entry_version_id="learned-review-v1",
                dimension="review timing pattern",
                statement="Unassigned reviews took three to five days.",
            ),
        ),
    )
    model_output = LearningDiscoveryOutput(
        seeds=(
            LearningSeedProposal(
                ordinal=1,
                hypothesis="Later same-day reviews may invalidate the active belief.",
                why_useful="It prevents an obsolete expectation from remaining active.",
                focus_object_ids=(ObjectId("project-1"), ObjectId("project-2")),
                source_entry_version_ids=("entry-1-v2", "entry-2-v2", "entry-3-v2"),
                target_entry_version_id="learned-review-v1",
            ),
        )
    )

    trusted_output = normalize_learning_discovery(request, model_output)

    validate_learning_discovery(request, trusted_output)
    assert model_output.seeds[0].focus_object_ids == (
        ObjectId("project-1"),
        ObjectId("project-2"),
    )
    assert trusted_output.seeds[0].focus_object_ids == (
        ObjectId("company-year"),
        ObjectId("project-1"),
        ObjectId("project-2"),
    )


def test_discovery_derives_routing_focus_from_issued_source_entries() -> None:
    request = LearningDiscoveryRequest(
        learning_run_id=RunId("trusted-source-focus"),
        frontier_entries=(
            LearningFrontierEntry(
                learning_sequence=1,
                entry_id="entry-1",
                entry_version_id="entry-1-v1",
                object_id=ObjectId("project-1"),
                object_name="Project 1",
                dimension="review outcome",
                statement="Project 1 completed review.",
            ),
            LearningFrontierEntry(
                learning_sequence=2,
                entry_id="entry-2",
                entry_version_id="entry-2-v1",
                object_id=ObjectId("project-2"),
                object_name="Project 2",
                dimension="review outcome",
                statement="Project 2 completed review.",
            ),
            LearningFrontierEntry(
                learning_sequence=3,
                entry_id="entry-3",
                entry_version_id="entry-3-v1",
                object_id=ObjectId("project-3"),
                object_name="Project 3",
                dimension="review outcome",
                statement="Project 3 completed review.",
            ),
        ),
    )
    model_output = LearningDiscoveryOutput(
        seeds=(
            LearningSeedProposal(
                ordinal=1,
                hypothesis="Review outcomes may share a governing condition.",
                why_useful="It may improve future interpretation.",
                focus_object_ids=(ObjectId("company-context"), ObjectId("project-1")),
                source_entry_version_ids=("entry-1-v1", "entry-2-v1", "entry-3-v1"),
            ),
        )
    )

    trusted_output = normalize_learning_discovery(request, model_output)

    validate_learning_discovery(request, trusted_output)
    assert model_output.seeds[0].focus_object_ids == (
        ObjectId("company-context"),
        ObjectId("project-1"),
    )
    assert trusted_output.seeds[0].focus_object_ids == (ObjectId("project-1"),)


def test_targeted_hypothesis_inherits_issued_target_and_dimension() -> None:
    request = LearningHypothesisRequest(
        seed_id="targeted-hypothesis",
        hypothesis="Later cases may narrow the active threshold belief.",
        why_useful="It prevents an obsolete threshold from remaining active.",
        target_entry_version_id="learned-threshold-v1",
        trajectories=(
            LearningTrajectory(
                trajectory_id="case:project-1",
                episode_id="object:project-1",
                access_scope_digest="0" * 64,
                entries=(
                    LearningStateEntryVersion(
                        object_id=ObjectId("project-1"),
                        state_version=2,
                        state_effect_digest="1" * 64,
                        entry_version_id="project-1-review-v2",
                        dimension="latest review outcome",
                        statement="The later high-dependency review received same-day approval.",
                    ),
                ),
            ),
            LearningTrajectory(
                trajectory_id="case:project-2",
                episode_id="object:project-2",
                access_scope_digest="0" * 64,
                entries=(
                    LearningStateEntryVersion(
                        object_id=ObjectId("project-2"),
                        state_version=2,
                        state_effect_digest="2" * 64,
                        entry_version_id="project-2-review-v2",
                        dimension="latest review outcome",
                        statement="A second high-dependency review received same-day approval.",
                    ),
                ),
            ),
        ),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("company-year"),
                object_name="Northstar Systems 2026",
                object_kind="organization",
            ),
        ),
        active_synthesized_entries=(
            ActiveSynthesizedEntry(
                owner_object_id=ObjectId("company-year"),
                entry_version_id="learned-threshold-v1",
                dimension="approval time by dependency threshold",
                statement="High dependency load was associated with delayed approval.",
            ),
        ),
    )
    model_output = LearningHypothesisOutput(
        decision="learned_belief",
        grounding_trajectory_ids=("case:project-1", "case:project-2"),
        falsification_trajectory_ids=("case:project-1",),
        counterexample_trajectory_ids=("case:project-1",),
        proposal=LearningProposal(
            dimension="approval time by threshold and review sequence",
            text="Later matched cases narrow the earlier threshold expectation.",
        ),
        reason="The later case is contrary to the active expectation.",
    )

    trusted_output = normalize_learning_hypothesis(request, model_output)

    assert trusted_output.proposal is not None
    assert trusted_output.proposal.target_entry_version_id == "learned-threshold-v1"
    assert trusted_output.proposal.dimension == "approval time by dependency threshold"
    assert trusted_output.proposal.text == model_output.proposal.text


def test_frontier_does_not_resend_dismissed_state_after_durable_subject_review(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    class CarryoverModel(ScientificModel):
        def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
            self.discovery_requests.append(request)
            first = request.frontier_entries[0]
            return LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="The first changed State may suggest a reusable pattern.",
                        why_useful="It is sufficient to prove deterministic frontier selection.",
                        focus_object_ids=(first.object_id,),
                        source_entry_version_ids=(first.entry_version_id,),
                    ),
                )
            )

    viewer, workflow, projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )
    model = CarryoverModel()
    loop = PostgresScientificLearningLoop(
        connection_factory,
        model,
        store,
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    )

    first = loop.run_frontier_once(
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            learning_run_id=RunId("carryover-frontier-1"),
            learning_scope="company",
            principal=viewer,
            max_meaningful_transitions=4,
        )
    )
    assert first.disposition == "queued"
    first_issued = {item.entry_version_id for item in model.discovery_requests[0].frontier_entries}
    first_selected = {model.discovery_requests[0].frontier_entries[0].entry_version_id}
    first_unselected = first_issued - first_selected

    _append_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        viewer,
        workflow,
        projects,
        store,
    )
    second = loop.run_frontier_once(
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            learning_run_id=RunId("carryover-frontier-2"),
            learning_scope="company",
            principal=viewer,
            max_meaningful_transitions=4,
        )
    )
    assert second.disposition == "queued"
    second_issued = {item.entry_version_id for item in model.discovery_requests[1].frontier_entries}
    assert first_unselected.isdisjoint(second_issued)
    assert first.subject_opportunities  # Audited discovery decisions replace blind carryover.

    third = loop.run_frontier_once(
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            learning_run_id=RunId("carryover-frontier-3"),
            learning_scope="company",
            principal=viewer,
            max_meaningful_transitions=4,
        )
    )
    assert third.disposition == "queued"
    third_issued = {item.entry_version_id for item in model.discovery_requests[2].frontier_entries}
    assert first_unselected.isdisjoint(third_issued)


def test_discovery_freezes_only_visible_open_questions_and_replays(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel()
    loop, frontier_request, _seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    visible_question = "Do source-local reports remain inconsistent after time alignment?"
    hidden_question = "Does the leadership-only review explain the same disagreement?"
    with connection_factory() as connection, connection.transaction():
        run_row = connection.execute(
            """
            SELECT semantic_run_id FROM semantic_runs.runs
            WHERE tenant_id=%s ORDER BY semantic_run_id LIMIT 1
            """,
            (str(tenant),),
        ).fetchone()
        sequence_row = connection.execute(
            """
            SELECT min(evidence_sequence) FROM evidence.items WHERE tenant_id=%s
            """,
            (str(tenant),),
        ).fetchone()
        assert run_row is not None and sequence_row is not None and sequence_row[0] is not None
        sequence = int(sequence_row[0])
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO semantic_runs.investigations (
                    tenant_id, investigation_id, question, normalized_question, status,
                    access_compartments, created_by_run, creation_ordinal, created_at,
                    created_evidence_sequence, last_matched_evidence_sequence,
                    last_evaluated_evidence_sequence, expires_after_evidence_sequence
                ) VALUES (%s,%s,%s,%s,'open',%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    (
                        str(tenant),
                        "visible-learning-discovery-question",
                        visible_question,
                        "visible learning discovery question",
                        [],
                        run_row[0],
                        901,
                        instant,
                        sequence,
                        sequence,
                        sequence,
                        sequence + 100,
                    ),
                    (
                        str(tenant),
                        "hidden-learning-discovery-question",
                        hidden_question,
                        "hidden learning discovery question",
                        ["leadership"],
                        run_row[0],
                        902,
                        instant,
                        sequence,
                        sequence,
                        sequence,
                        sequence + 100,
                    ),
                ),
            )

    first = loop.run_frontier_once(frontier_request)
    replay = loop.run_frontier_once(frontier_request)

    assert first.disposition == "queued"
    assert replay.replayed
    assert len(model.discovery_requests) == 1
    assert model.discovery_requests[0].open_investigation_questions == (visible_question,)
    with connection_factory() as connection:
        stored = connection.execute(
            """
            SELECT model_request->'open_investigation_questions'
            FROM semantic_runs.learning_batches
            WHERE tenant_id=%s AND learning_run_id=%s
            """,
            (str(tenant), str(frontier_request.learning_run_id)),
        ).fetchone()
    assert stored == ([visible_question],)


def test_learning_projects_persisted_closure_meaning() -> None:
    assert _learning_statement(
        {
            "operation": "close",
            "statement": None,
            "dimension": "release-readiness blocker",
            "close_disposition": "no_longer_current",
            "close_reason": "Approval arrived and the blocker ended.",
        }
    ) == (
        "Closed release-readiness blocker (no longer current): "
        "Approval arrived and the blocker ended."
    )


def test_learning_rejects_nonclosure_without_statement() -> None:
    with pytest.raises(SemanticRunConflict, match="no semantic statement"):
        _learning_statement(
            {
                "operation": "revise",
                "statement": None,
                "dimension": "release-readiness blocker",
            }
        )


def test_scientific_learning_consumes_closed_observed_trajectory(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer, workflow, projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )
    _append_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        viewer,
        workflow,
        projects,
        store,
    )
    project = projects[0]
    closure = commit_evidence(
        evidence_ledger,
        tenant,
        source="scientific-learning-closure",
        item="readiness",
        content=(
            f"{project.canonical_name}'s readiness review through "
            f"{workflow.canonical_name} ended after approval."
        ),
    )
    bind_objects(object_registry, closure, (project, workflow), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    run_id = RunId("scientific-learning-closure")
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run_id,
            trigger_evidence_id=closure.evidence_id,
        ),
    )
    PostgresRunJournal(connection_factory, clock=FrozenClock(instant)).begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=run_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    target = store.load(
        tenant,
        viewer,
        context.snapshot,
        (project.object_id,),
    ).targets[0]
    assert target.current is not None and len(target.current.active_entries) == 1
    predecessor = target.current.active_entries[0]
    close = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="close",
        dimension=predecessor.dimension,
        entry_id=predecessor.entry_id,
        entry_version=predecessor.entry_version + 1,
        entry_version_id="scientific-learning-closed-entry-v3",
        statement=None,
        basis_evidence_ids=(closure.evidence_id,),
        grounded_object_ids=(project.object_id, workflow.object_id),
        predecessor_version_id=predecessor.entry_version_id,
        close_disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
        close_reason="Approval arrived and the readiness review ended.",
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
                expected_state_version=target.current.state_version,
                expected_prior_effect_digest=target.current.effect_digest,
                supporting_evidence_ids=(closure.evidence_id,),
                grounded_object_ids=(project.object_id, workflow.object_id),
                entry_mutations=(close,),
                active_entry_version_ids=(),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="9" * 64,
                    model_evidence_ids=(closure.evidence_id,),
                    trigger_evidence_ids=(closure.evidence_id,),
                ),
            ),
        ),
    )
    learning_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("scientific-learning-closure-snapshot"),
            trigger_evidence_id=closure.evidence_id,
        ),
    )

    model = ScientificModel()
    writer = PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant))
    loop = PostgresScientificLearningLoop(
        connection_factory,
        model,
        store,
        writer,
        PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    )
    frontier = loop.run_frontier_once(
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            learning_run_id=RunId("scientific-learning-closure-frontier"),
            learning_scope="company",
            principal=viewer,
        )
    )
    outcome = loop.run_next_seed(
        ScientificLearningSeedRequest(
            tenant_id=tenant,
            learning_scope="company",
            principal=viewer,
            snapshot=learning_context.snapshot,
        )
    )

    assert frontier.disposition == "queued"
    assert outcome is not None and outcome.disposition == "no_candidate"
    closure_statements = {
        entry.statement
        for trajectory in model.hypothesis_requests[0].trajectories
        for entry in trajectory.entries
        if entry.entry_version_id == close.entry_version_id
    }
    assert closure_statements == {
        "Closed rollback ownership (no longer current): "
        "Approval arrived and the readiness review ended."
    }
    calls_before_replay = len(model.hypothesis_requests)
    replay = loop.run_next_seed(
        ScientificLearningSeedRequest(
            tenant_id=tenant,
            learning_scope="company",
            principal=viewer,
            snapshot=learning_context.snapshot,
            seed_id=frontier.seed_ids[0],
        )
    )
    assert replay is not None and replay.replayed
    assert len(model.hypothesis_requests) == calls_before_replay


def test_discovery_normalizes_set_like_model_references() -> None:
    output = LearningDiscoveryOutput.model_validate(
        {
            "seeds": [
                {
                    "ordinal": 1,
                    "hypothesis": "Readiness waits may share a governing condition.",
                    "why_useful": "It may improve interpretation of future waits.",
                    "focus_object_ids": ["object-z", "object-a"],
                    "source_entry_version_ids": ["entry-z-v1", "entry-a-v1"],
                }
            ],
        }
    )

    assert output.seeds[0].focus_object_ids == (ObjectId("object-a"), ObjectId("object-z"))
    assert output.seeds[0].source_entry_version_ids == ("entry-a-v1", "entry-z-v1")


def test_learning_seed_rejects_more_than_twelve_source_versions() -> None:
    with pytest.raises(ValueError):
        LearningSeedProposal(
            ordinal=1,
            hypothesis="Repeated readiness waits may share a condition.",
            why_useful="The condition could improve future interpretation.",
            focus_object_ids=(ObjectId("object-a"),),
            source_entry_version_ids=tuple(f"entry-{index}-v1" for index in range(13)),
        )


def test_search_trajectory_merge_preserves_contract_order() -> None:
    original = LearningTrajectory(
        trajectory_id="trajectory-z",
        episode_id="episode-z",
        access_scope_digest="0" * 64,
        entries=(
            LearningStateEntryVersion(
                object_id=ObjectId("object-z"),
                state_version=1,
                state_effect_digest="1" * 64,
                entry_version_id="entry-z-v1",
                dimension="readiness",
                statement="Z is ready.",
            ),
        ),
    )
    discovered = LearningTrajectory(
        trajectory_id="trajectory-a",
        episode_id="episode-a",
        access_scope_digest="0" * 64,
        entries=(
            LearningStateEntryVersion(
                object_id=ObjectId("object-a"),
                state_version=1,
                state_effect_digest="2" * 64,
                entry_version_id="entry-a-v1",
                dimension="readiness",
                statement="A is ready.",
            ),
        ),
    )
    request = LearningHypothesisRequest(
        seed_id="ordered-search",
        hypothesis="Readiness may recur.",
        why_useful="It may improve future interpretation.",
        trajectories=(original,),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("object-z"), object_name="Z", object_kind="project"
            ),
        ),
    )
    search = LearningSearchRound(
        ordinal=1,
        questions=("Is there an earlier comparable episode?",),
        trajectories=(discovered,),
        result_digest="3" * 64,
    )
    loop = object.__new__(PostgresScientificLearningLoop)

    merged = loop._merge_search_trajectories(request, search)

    assert tuple(item.trajectory_id for item in merged.trajectories) == (
        "trajectory-a",
        "trajectory-z",
    )


def test_hypothesis_search_uses_only_compact_search_fields() -> None:
    output = LearningHypothesisOutput(
        decision="search",
        search_questions=("Which independent Object history would falsify this claim?",),
        reason="One independent contrast is needed.",
    )

    assert output.decision == "search"
    assert output.search_questions == (
        "Which independent Object history would falsify this claim?",
    )
    assert output.proposal is None
    assert output.grounding_trajectory_ids == ()


def test_compact_hypothesis_allows_overlapping_case_sets() -> None:
    output = LearningHypothesisOutput(
        decision="learned_belief",
        grounding_trajectory_ids=("case-a", "case-b"),
        falsification_trajectory_ids=("case-b",),
        counterexample_trajectory_ids=("case-b",),
        proposal=LearningProposal(
            text="The narrow pattern holds with one explicit exception.",
            dimension="review pattern",
        ),
        reason="Two cases ground the bounded claim and one tests it.",
    )

    assert output.grounding_trajectory_ids == ("case-a", "case-b")
    assert output.counterexample_trajectory_ids == ("case-b",)


def test_compact_hypothesis_requires_counterexamples_to_be_falsification_cases() -> None:
    with pytest.raises(ValueError, match="explicit falsification"):
        LearningHypothesisOutput(
            decision="learned_belief",
            grounding_trajectory_ids=("case-a", "case-b"),
            falsification_trajectory_ids=("case-b",),
            counterexample_trajectory_ids=("case-a",),
            proposal=LearningProposal(text="A bounded pattern.", dimension="review pattern"),
            reason="The proposed exception was not actually tested.",
        )


def test_scientific_learning_frontier_searches_then_abstains_and_replays(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel(search_first=True, contextualize_non_support=True)
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    frontier = loop.run_frontier_once(frontier_request)
    outcome = loop.run_next_seed(seed_request)

    assert frontier.disposition == "queued" and len(frontier.seed_ids) == 1
    assert outcome is not None
    assert outcome.disposition == "no_candidate"
    assert outcome.provider_calls == 2
    assert outcome.search_count == 1
    assert len(model.discovery_requests) == 1
    assert len(model.hypothesis_requests) == 2
    search_round = model.hypothesis_requests[1].search_rounds[0]
    assert search_round.trajectories
    assert not hasattr(search_round, "evidence")
    with connection_factory() as connection:
        response = connection.execute(
            """
            SELECT response_json FROM semantic_runs.attempts
            WHERE tenant_id=%s AND semantic_run_id=%s AND attempt_number=2
            """,
            (str(tenant), frontier.seed_ids[0]),
        ).fetchone()
    assert response is not None
    assert response[0]["decision"] == "no_candidate"
    assert not response[0]["grounding_trajectory_ids"]
    assert response[0]["proposal"] is None

    replay = loop.run_next_seed(seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]}))
    assert replay is not None and replay.replayed
    assert len(model.hypothesis_requests) == 2


def test_scientific_learning_writes_one_admitted_synthesized_belief(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel(
        write=True,
        contextualize_non_support=True,
        neutralize_first_non_support=True,
    )
    loop, frontier_request, seed_request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )

    frontier = loop.run_frontier_once(frontier_request)
    outcome = loop.run_next_seed(seed_request)

    assert frontier.disposition == "queued"
    assert outcome is not None and outcome.disposition == "learned_belief"
    assert outcome.admission_receipt is not None
    assert outcome.admission_receipt.disposition == "candidate"
    assert outcome.admission_receipt.shadow_learning_version == "shadow-learning-v5"
    assert outcome.admission_receipt.reviewed_falsification_test_trajectory_ids
    with connection_factory() as connection:
        response_row = connection.execute(
            """
            SELECT response_json FROM semantic_runs.attempts
            WHERE tenant_id=%s AND semantic_run_id=%s ORDER BY attempt_number DESC LIMIT 1
            """,
            (str(tenant), frontier.seed_ids[0]),
        ).fetchone()
    assert response_row is not None
    response_json = response_row[0]
    assessment_json = response_json["assessment"]
    assert sum(case["grounding"] for case in assessment_json["cases"]) == 2
    assert outcome.admission_receipt.assessed_grounding_case_count == 2
    assert outcome.admission_receipt.independent_episode_count is None
    assert len(outcome.admission_receipt.basis_trajectory_ids) == 2
    assert outcome.state_write is not None
    assert seed_request.fallback_owner_object_id is not None
    assert outcome.state_write.object_state_receipt.updates[0].object_id != (
        seed_request.fallback_owner_object_id
    )
    with connection_factory() as connection:
        count = connection.execute(
            """
            SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id=%s AND formation_mode='synthesized'
            """,
            (str(tenant),),
        ).fetchone()
    assert count == (1,)


def test_frontier_does_not_require_review_of_the_same_support_already_in_a_belief(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ScientificModel(
        write=True, contextualize_non_support=True, neutralize_first_non_support=True
    )
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    loop.run_frontier_once(frontier)
    outcome = loop.run_next_seed(request)
    assert outcome is not None and outcome.disposition == "learned_belief"
    # A discovery consumer can encounter support already found through earlier history reads.
    probe = frontier.model_copy(
        update={
            "learning_run_id": RunId("known-support-probe"),
            "learning_scope": "known-support-probe",
        }
    )
    batch, _ = loop._claim_frontier(probe)
    assert batch["model_request"]["active_synthesized_entries"]
    assert not batch["model_request"]["required_challenges"]


def test_scientific_learning_accepts_issued_semantic_owner_without_shared_connector(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel(write=True)
    loop, frontier_request, seed_request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        connected=False,
    )

    frontier = loop.run_frontier_once(frontier_request)
    outcome = loop.run_next_seed(seed_request)

    assert frontier.disposition == "queued"
    assert outcome is not None and outcome.disposition == "learned_belief"
    assert outcome.state_write is not None
    assert outcome.state_write.object_state_receipt.updates[0].object_id in {
        owner.object_id for owner in model.hypothesis_requests[-1].owner_candidates
    }
    with connection_factory() as connection:
        synthesized = connection.execute(
            """
            SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id=%s AND formation_mode='synthesized'
            """,
            (str(tenant),),
        ).fetchone()
        terminal = connection.execute(
            """
            SELECT status, terminal_outcome->>'disposition'
            FROM semantic_runs.learning_seeds WHERE tenant_id=%s AND seed_id=%s
            """,
            (str(tenant), frontier.seed_ids[0]),
        ).fetchone()
    assert synthesized == (1,)
    assert terminal == ("completed", "learned_belief")


def test_scientific_learning_issues_company_owner_without_overriding_selected_subject(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel(write=True)
    loop, frontier_request, seed_request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        connected=False,
        fallback_owner=True,
    )

    frontier = loop.run_frontier_once(frontier_request)
    outcome = loop.run_next_seed(seed_request)

    assert frontier.disposition == "queued"
    assert seed_request.fallback_owner_object_id is not None
    assert outcome is not None and outcome.disposition == "learned_belief"
    assert outcome.state_write is not None
    assert seed_request.fallback_owner_object_id in {
        owner.object_id for owner in model.hypothesis_requests[-1].owner_candidates
    }
    for context in model.hypothesis_requests:
        marked = [
            owner.object_id for owner in context.owner_candidates if owner.is_company_fallback
        ]
        assert marked == [seed_request.fallback_owner_object_id]
    assert (
        outcome.state_write.object_state_receipt.updates[0].object_id
        == outcome.admission_receipt.natural_owner_id
    )


@pytest.mark.parametrize(
    ("single_change", "reject_basis"), [(False, False), (True, False), (True, True)]
)
def test_later_observed_state_revises_active_companyyear_belief_and_replays(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    single_change: bool,
    reject_basis: bool,
    monkeypatch,
) -> None:
    viewer, _workflow, projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        connected=False,
        paired=False,
    )
    fallback = object_registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.ORGANIZATION,
            canonical_name="CompanyYear Lifecycle Test Company",
        ),
        "scientific-learning-lifecycle-companyyear-root",
    ).object
    retrieval = PostgresRetrieval(connection_factory)

    def learning_snapshot(run_id: RunId, evidence_id: EvidenceId):
        return retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_id=evidence_id,
            ),
        ).snapshot

    with connection_factory() as connection:
        first_evidence_row = connection.execute(
            """
            SELECT evidence_id FROM evidence.items
            WHERE tenant_id=%s ORDER BY evidence_sequence LIMIT 1
            """,
            (str(tenant),),
        ).fetchone()
    assert first_evidence_row is not None
    first_snapshot = learning_snapshot(
        RunId("scientific-learning-lifecycle-snapshot-1"),
        EvidenceId(first_evidence_row[0]),
    )
    model = LifecycleScientificModel()
    loop = PostgresScientificLearningLoop(
        connection_factory,
        model,
        store,
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    )
    first_frontier_request = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        learning_run_id=RunId("scientific-learning-lifecycle-frontier-1"),
        learning_scope="company",
        principal=viewer,
    )
    seed_base = ScientificLearningSeedRequest(
        tenant_id=tenant,
        learning_scope="company",
        principal=viewer,
        snapshot=first_snapshot,
        fallback_owner_object_id=fallback.object_id,
    )

    first_frontier = loop.run_frontier_once(first_frontier_request)
    first_outcome = loop.run_next_seed(seed_base)

    assert first_frontier.disposition == "queued"
    assert first_outcome is not None and first_outcome.disposition == "learned_belief"
    assert first_outcome.state_write is not None
    first_update = first_outcome.state_write.object_state_receipt.updates[0]
    first_state = store.load_version(tenant, viewer, fallback.object_id, first_update.state_version)
    assert first_state is not None
    first_belief = next(
        entry for entry in first_state.active_entries if entry.formation_mode == "synthesized"
    )

    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    latest_evidence_id: EvidenceId | None = None
    changed_projects = tuple(p for p in projects if p.object_id in first_belief.grounded_object_ids)
    if not single_change:
        changed_projects = projects
    else:
        changed_projects = changed_projects[:1]
        # Discovery deliberately ignores the correction. Trusted maintenance must still run.
        original_discover = model.discover_learning

        def ignore_challenge(request):
            original_discover(request)
            return LearningDiscoveryOutput()

        monkeypatch.setattr(model, "discover_learning", ignore_challenge)
    for index, project in enumerate(changed_projects, start=1):
        current_snapshot = learning_snapshot(
            RunId(f"scientific-learning-lifecycle-revision-snapshot-{index}"),
            EvidenceId(first_evidence_row[0]),
        )
        target = store.load(tenant, viewer, current_snapshot, (project.object_id,)).targets[0]
        assert target.current is not None and len(target.current.active_entries) == 1
        predecessor = target.current.active_entries[0]
        connector_ids = tuple(
            item for item in predecessor.grounded_object_ids if item != project.object_id
        )
        assert len(connector_ids) == 1
        connector = object_registry.get(tenant, connector_ids[0], viewer)
        assert connector is not None
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"scientific-learning-lifecycle-later-{index}",
            item="rollback-ownership",
            content=(
                f"{project.canonical_name} now has assigned rollback ownership through "
                f"{connector.canonical_name}."
            ),
        )
        latest_evidence_id = evidence.evidence_id
        bind_objects(object_registry, evidence, (project, connector), viewer)
        run_id = RunId(f"scientific-learning-lifecycle-observed-{index}")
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
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="revise",
            dimension=predecessor.dimension,
            entry_id=predecessor.entry_id,
            entry_version=predecessor.entry_version + 1,
            entry_version_id=f"scientific-learning-lifecycle-entry-{index}-v2",
            statement=f"{project.canonical_name} now has assigned rollback ownership.",
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(project.object_id, connector.object_id),
            predecessor_version_id=predecessor.entry_version_id,
            close_disposition=None,
            close_reason=None,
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
                    expected_state_version=target.current.state_version,
                    expected_prior_effect_digest=target.current.effect_digest,
                    supporting_evidence_ids=(evidence.evidence_id,),
                    grounded_object_ids=(project.object_id, connector.object_id),
                    entry_mutations=(mutation,),
                    active_entry_version_ids=(mutation.entry_version_id,),
                    access_scope_digest=context.snapshot.access_scope_digest,
                    formation_context=ObjectLocalStateFormationContext(
                        turn_request_digest=str(index + 3) * 64,
                        model_evidence_ids=(evidence.evidence_id,),
                        trigger_evidence_ids=(evidence.evidence_id,),
                        governing_synthesized_entry_version_ids=(first_belief.entry_version_id,),
                    ),
                ),
            ),
        )

    assert latest_evidence_id is not None
    second_snapshot = learning_snapshot(
        RunId("scientific-learning-lifecycle-snapshot-2"), latest_evidence_id
    )
    second_frontier_request = first_frontier_request.model_copy(
        update={"learning_run_id": RunId("scientific-learning-lifecycle-frontier-2")}
    )
    second_seed_base = seed_base.model_copy(update={"snapshot": second_snapshot})

    second_frontier = loop.run_frontier_once(second_frontier_request)
    if reject_basis:
        monkeypatch.setattr(loop, "_learned_basis_rejection", lambda *args: "basis_unavailable")
        with pytest.raises(SemanticRunConflict, match="targeted_learning_admission_unresolved"):
            loop.run_next_seed(second_seed_base)
        with connection_factory() as connection:
            row = connection.execute(
                "SELECT status FROM semantic_runs.learning_seeds WHERE tenant_id=%s AND seed_id=%s",
                (str(tenant), second_frontier.seed_ids[0]),
            ).fetchone()
        assert row == ("testing",)
        return
    if single_change:

        class Interrupted(BaseException):
            pass

        original_apply = loop._state_writer.apply

        def interrupt_write(transition):
            raise Interrupted()

        monkeypatch.setattr(loop._state_writer, "apply", interrupt_write)
        with pytest.raises(Interrupted):
            loop.run_next_seed(second_seed_base)
        calls_before_resume = len(model.hypothesis_requests)
        monkeypatch.setattr(loop._state_writer, "apply", original_apply)
    second_outcome = loop.run_next_seed(second_seed_base)
    if single_change:
        assert len(model.hypothesis_requests) == calls_before_resume
        assert len(model.discovery_requests[-1].frontier_entries) == 1
        assert model.discovery_requests[-1].required_challenges
        assert {
            case.entries[0].object_id for case in model.hypothesis_requests[-1].trajectories
        } >= {case.entries[0].object_id for case in model.hypothesis_requests[0].trajectories[:2]}

    assert second_frontier.disposition == "queued"
    assert len(model.discovery_requests) == 2
    assert model.discovery_requests[1].active_synthesized_entries == (
        ActiveSynthesizedEntry(
            owner_object_id=fallback.object_id,
            entry_version_id=first_belief.entry_version_id,
            dimension=first_belief.dimension,
            statement=first_belief.statement,
        ),
    )
    second_seed = model.hypothesis_requests[1]
    assert second_seed.target_entry_version_id == first_belief.entry_version_id
    assert second_outcome is not None and second_outcome.disposition == "learned_belief"
    assert second_outcome.state_write is not None
    second_update = second_outcome.state_write.object_state_receipt.updates[0]
    assert second_update.object_id == fallback.object_id
    current = store.load_version(tenant, viewer, fallback.object_id, second_update.state_version)
    assert current is not None
    active_synthesized = tuple(
        entry for entry in current.active_entries if entry.formation_mode == "synthesized"
    )
    assert len(active_synthesized) == 1
    revised_belief = active_synthesized[0]
    assert revised_belief.entry_id == first_belief.entry_id
    assert revised_belief.entry_version == first_belief.entry_version + 1
    assert revised_belief.predecessor_version_id == first_belief.entry_version_id
    assert "narrows the earlier belief" in revised_belief.statement

    # Re-encountering older versions (or the current supporting version itself) cannot
    # mandate another review. A genuinely newer revision was challenged above.
    known_support_probe = second_frontier_request.model_copy(
        update={
            "learning_run_id": RunId("lifecycle-known-support-probe"),
            "learning_scope": "lifecycle-known-support-probe",
        }
    )
    known_batch, _ = loop._claim_frontier(known_support_probe)
    assert known_batch["model_request"]["active_synthesized_entries"]
    assert not known_batch["model_request"]["required_challenges"]

    discovery_calls = len(model.discovery_requests)
    hypothesis_calls = len(model.hypothesis_requests)
    frontier_replay = loop.run_frontier_once(second_frontier_request)
    seed_replay = loop.run_next_seed(
        second_seed_base.model_copy(update={"seed_id": second_frontier.seed_ids[0]})
    )
    assert frontier_replay.replayed
    assert seed_replay is not None and seed_replay.replayed
    assert len(model.discovery_requests) == discovery_calls
    assert len(model.hypothesis_requests) == hypothesis_calls
    with connection_factory() as connection:
        investigations = connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()
    assert investigations == (0,)


def test_scientific_learning_terminalizes_unrepresentable_evidence_basis(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel(write=True)
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = loop.run_frontier_once(frontier_request)
    seed_row, _ = loop._claim_seed(seed_request)
    assert seed_row is not None
    seed = LearningSeedProposal.model_validate(seed_row["seed_json"])
    model_request = loop.prepare_question(seed_request, frontier.seed_ids[0], seed)
    support: list[LearningTrajectory] = []
    owners: set[ObjectId] = set()
    for trajectory in model_request.trajectories:
        owner_id = trajectory.entries[0].object_id
        if owner_id != model_request.owner_candidates[0].object_id and owner_id not in owners:
            support.append(trajectory)
            owners.add(owner_id)
        if len(support) == 2:
            break
    assert len(support) == 2
    evidence = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            source=f"scientific-capacity-{index}",
            item="support",
            content=f"Independent support observation {index}.",
        ).evidence_id
        for index in range(65)
    )
    support_entries = tuple(entry for trajectory in support for entry in trajectory.entries)
    with connection_factory() as connection, connection.transaction():
        for index, entry in enumerate(support_entries):
            basis = evidence[:33] if index == 0 else evidence[33:]
            connection.execute(
                """
                UPDATE semantic_runs.object_local_state_entry_versions
                SET basis_evidence_ids=%s
                WHERE tenant_id=%s AND entry_version_id=%s
                """,
                ([str(item) for item in basis], str(tenant), entry.entry_version_id),
            )
    support_ids = tuple(sorted(item.trajectory_id for item in support))
    output = fixture_output(
        model_request,
        decision="learned_belief",
        basis_entry_version_ids=tuple(
            sorted(entry.entry_version_id for case in support for entry in case.entries)
        ),
        grounding_trajectory_ids=support_ids,
        falsification_trajectory_ids=(support_ids[-1],),
        proposal=LearningProposal(
            text="The bounded evidence closure cannot represent this candidate exactly.",
            dimension="bounded capacity pattern",
        ),
        reason="The exact basis is intentionally wider than synthesized State can represent.",
    )

    outcome = loop._apply_final_output(
        seed_request,
        frontier.seed_ids[0],
        model_request,
        output,
        provider_calls=1,
        search_count=0,
    )
    completed = loop._complete_seed(tenant, frontier.seed_ids[0], outcome)
    replay = loop.run_next_seed(seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]}))

    assert completed.disposition == "admission_rejected"
    assert completed.reason == "learning_basis_evidence_capacity_exceeded"
    assert replay is not None and replay.replayed
    assert replay.reason == completed.reason
    with connection_factory() as connection:
        synthesized = connection.execute(
            """
            SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id=%s AND formation_mode='synthesized'
            """,
            (str(tenant),),
        ).fetchone()
    assert synthesized == (0,)


def test_scientific_learning_exposes_completed_sibling_write_to_next_seed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel(write=True)
    model.seed_count = 2
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    frontier = loop.run_frontier_once(frontier_request)
    first = loop.run_next_seed(seed_request)
    second = loop.run_next_seed(seed_request)

    assert len(frontier.seed_ids) == 2
    assert first is not None and first.disposition == "learned_belief"
    assert first.state_write is not None
    assert second is not None and second.disposition == "admission_rejected"
    assert second.admission_receipt is not None
    assert "duplicate_active_synthesized_meaning" in second.admission_receipt.rejection_reasons
    assert model.hypothesis_requests[1].active_synthesized_entries
    assert (
        model.hypothesis_requests[1].active_synthesized_entries[0].owner_object_id
        == first.state_write.object_state_receipt.updates[0].object_id
    )
    calls = len(model.hypothesis_requests)
    replay = loop.run_next_seed(seed_request.model_copy(update={"seed_id": frontier.seed_ids[1]}))
    assert replay is not None and replay.replayed
    assert len(model.hypothesis_requests) == calls


def test_scientific_learning_opens_one_existing_investigation_type(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel(investigate=True)
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    loop.run_frontier_once(frontier_request)
    outcome = loop.run_next_seed(seed_request)

    assert outcome is not None and outcome.disposition == "investigation"
    assert len(outcome.investigation_ids) == 1
    with connection_factory() as connection:
        count = connection.execute(
            """
            SELECT count(*) FROM semantic_runs.investigations
            WHERE tenant_id=%s AND status='open'
            """,
            (str(tenant),),
        ).fetchone()
    assert count == (1,)


def test_scientific_learning_derives_empty_investigation_focus_from_basis(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel(investigate=True, empty_investigation_focus=True)
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    loop.run_frontier_once(frontier_request)
    outcome = loop.run_next_seed(seed_request)

    assert outcome is not None and outcome.disposition == "investigation"
    basis_owner = model.hypothesis_requests[-1].trajectories[0].entries[0].object_id
    with connection_factory() as connection:
        row = connection.execute(
            """
            SELECT focus_object_ids FROM semantic_runs.investigations
            WHERE tenant_id=%s AND status='open'
            """,
            (str(tenant),),
        ).fetchone()
    assert row == ([str(basis_owner)],)


def test_scientific_learning_accepts_derived_focus_from_more_than_eight_trajectory_owners(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = ScientificModel()
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = loop.run_frontier_once(frontier_request)
    seed_row, _ = loop._claim_seed(
        seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]})
    )
    assert seed_row is not None
    seed = LearningSeedProposal.model_validate(seed_row["seed_json"])
    model_request = loop.prepare_question(seed_request, frontier.seed_ids[0], seed)
    owners = tuple(ObjectId(f"object-{index:02d}") for index in range(9))
    trajectories = tuple(
        LearningTrajectory(
            trajectory_id=f"trajectory-{index:02d}",
            episode_id=f"object:{owners[index % len(owners)]}",
            access_scope_digest=seed_request.snapshot.access_scope_digest,
            entries=(
                LearningStateEntryVersion(
                    object_id=owners[index % len(owners)],
                    state_version=1,
                    state_effect_digest=f"{index + 1:064x}",
                    entry_version_id=f"entry-{index:02d}-v1",
                    dimension="reported workflow status",
                    statement=f"Object {index:02d} has a reported workflow status.",
                ),
            ),
        )
        for index in range(12)
    )
    owner_candidates = tuple(
        LearningOwnerCandidate(
            object_id=owner,
            object_name=f"Object {owner}",
            object_kind="project",
        )
        for owner in (*owners[:7], owners[8])
    )
    model_request = model_request.model_copy(
        update={"trajectories": trajectories, "owner_candidates": owner_candidates}
    )
    loop._call_hypothesis_model(
        seed_request,
        frontier.seed_ids[0],
        1,
        model_request,
    )
    output = fixture_output(
        model_request,
        decision="investigation",
        basis_entry_version_ids=tuple(
            sorted(entry.entry_version_id for case in trajectories for entry in case.entries)
        ),
        grounding_trajectory_ids=tuple(
            sorted(trajectory.trajectory_id for trajectory in trajectories)
        ),
        proposal=LearningProposal(
            text=(
                "The final scientific explanation may be deliberately detailed while the "
                "discovered hypothesis remains the stable Investigation question. " * 4
            ),
            resolution_test="Compare the same projects across independent source systems.",
        ),
        reason="The cross-Object pattern is consequential but not yet resolved.",
    )
    with connection_factory() as connection:
        evidence_row = connection.execute(
            """
            SELECT evidence_id FROM evidence.items
            WHERE tenant_id=%s ORDER BY evidence_sequence LIMIT 1
            """,
            (str(tenant),),
        ).fetchone()
    assert evidence_row is not None
    monkeypatch.setattr(
        loop,
        "_state_basis_evidence",
        lambda *_: ((EvidenceId(str(evidence_row[0])),), ()),
    )

    outcome = loop._apply_final_output(
        seed_request,
        frontier.seed_ids[0],
        model_request,
        output,
        provider_calls=1,
        search_count=0,
    )

    assert outcome.disposition == "investigation"
    with connection_factory() as connection:
        row = connection.execute(
            """
            SELECT question, focus_object_ids FROM semantic_runs.investigations
            WHERE tenant_id=%s AND status='open'
            """,
            (str(tenant),),
        ).fetchone()
    expected_focus = tuple(sorted(owners, key=str)[:8])
    assert row == (model_request.hypothesis, [str(item) for item in expected_focus])
    assert owners[7] in expected_focus
    assert owners[7] not in {item.object_id for item in owner_candidates}


def test_completed_seed_does_not_starve_the_next_queued_seed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel()
    model.seed_count = 2
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    frontier = loop.run_frontier_once(frontier_request)
    first = loop.run_next_seed(seed_request)
    second = loop.run_next_seed(seed_request)

    assert len(frontier.seed_ids) == 2
    assert first is not None and first.seed_id == frontier.seed_ids[0]
    assert second is not None and second.seed_id == frontier.seed_ids[1]
    assert loop.run_next_seed(seed_request) is None


def test_new_runtime_does_not_claim_a_queued_seed_from_the_old_contract(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    model = ScientificModel()
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    frontier = loop.run_frontier_once(frontier_request)
    with connection_factory() as connection, connection.transaction():
        connection.execute(
            """
            UPDATE semantic_runs.learning_batches SET contract_version='scientific-learning-v15'
            WHERE tenant_id=%s AND learning_run_id=%s
            """,
            (str(tenant), str(frontier_request.learning_run_id)),
        )

    assert frontier.disposition == "queued"
    assert loop.run_next_seed(seed_request) is None
    assert model.hypothesis_requests == []


@pytest.mark.parametrize("previous_version", ["scientific-learning-v15", "scientific-learning-v16"])
def test_completed_previous_contract_replays_without_reinterpreting_or_reclaiming(
    connection_factory, instant, evidence_ledger, object_registry, tenant, previous_version
):
    model = ScientificModel()
    loop, frontier_request, seed_request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    frontier = loop.run_frontier_once(frontier_request)
    request = seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]})
    outcome = loop.run_next_seed(request)
    calls = (len(model.discovery_requests), len(model.hypothesis_requests))
    with connection_factory() as connection, connection.transaction():
        connection.execute(
            "UPDATE semantic_runs.learning_batches SET contract_version=%s "
            "WHERE tenant_id=%s AND learning_run_id=%s",
            (previous_version, str(tenant), str(frontier_request.learning_run_id)),
        )
        before = connection.execute(
            "SELECT terminal_outcome FROM semantic_runs.learning_seeds "
            "WHERE tenant_id=%s AND seed_id=%s",
            (str(tenant), request.seed_id),
        ).fetchone()
    replay_frontier = loop.run_frontier_once(frontier_request)
    replay_seed = loop.run_next_seed(request)
    assert replay_frontier.replayed and replay_seed.replayed
    assert replay_seed.model_copy(update={"replayed": False}) == outcome
    assert calls == (len(model.discovery_requests), len(model.hypothesis_requests))
    assert loop.run_next_seed(seed_request) is None
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT terminal_outcome FROM semantic_runs.learning_seeds "
                "WHERE tenant_id=%s AND seed_id=%s",
                (str(tenant), request.seed_id),
            ).fetchone()
            == before
        )
    with pytest.raises(SemanticRunConflict, match="changed its request"):
        loop.run_frontier_once(
            frontier_request.model_copy(update={"max_meaningful_transitions": 32})
        )
