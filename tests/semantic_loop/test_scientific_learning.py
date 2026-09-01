from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, FrozenClock, ObjectId, RunId, TenantId
from fyralis.objects import ObjectRegistry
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
    LearningFrontierDismissal,
    LearningFrontierEntry,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningSearchRound,
    LearningSeedProposal,
    LearningTrajectoryAssessment,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    _learning_statement,
    validate_learning_discovery,
)
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.semantic_loop.test_learning_runtime import (
    _append_connected_observed_states,
    _seed_connected_observed_states,
)


def _assessment(
    trajectory_id: str,
    *roles: str,
    out_of_scope_reason: str | None = None,
) -> LearningTrajectoryAssessment:
    return LearningTrajectoryAssessment.model_validate(
        {
            "trajectory_id": trajectory_id,
            "population": "out_of_scope" if out_of_scope_reason else "in_scope",
            "roles": roles,
            "out_of_scope_reason": out_of_scope_reason,
        }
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
                    population_scope="Release-readiness episodes using the reviewed workflow.",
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
            return LearningHypothesisOutput(
                decision="search",
                search_questions=("Which release episodes had assigned rollback ownership?",),
                reason="Search for a disconfirming ownership case.",
            )
        if self.investigate:
            support = request.trajectories[:1]
            return LearningHypothesisOutput(
                decision="investigation",
                population_scope=request.population_scope,
                condition="The release entered review without an assigned rollback owner.",
                comparison="Comparable releases with an assigned rollback owner.",
                outcome="The release waited for readiness approval.",
                trajectory_assessments=(
                    _assessment(support[0].trajectory_id, "basis"),
                    *tuple(
                        _assessment(
                            item.trajectory_id,
                            out_of_scope_reason="It does not test the reviewed release workflow.",
                        )
                        for item in request.trajectories[1:]
                    ),
                ),
                falsification_target="A comparable ownerless release approved without waiting.",
                falsification_result="insufficient",
                question="Does missing rollback ownership predict readiness waits?",
                why_it_matters="The answer could improve release-risk interpretation.",
                resolving_criterion=(
                    "Observe additional comparable releases with and without assigned ownership."
                ),
                focus_object_ids=(
                    ()
                    if self.empty_investigation_focus
                    else (request.owner_candidates[0].object_id,)
                ),
                reason="The question is consequential but current support is insufficient.",
            )
        if not self.write:
            support = (
                request.trajectories[:2] if self.contextualize_non_support else request.trajectories
            )
            context = request.trajectories[2:] if self.contextualize_non_support else ()
            return LearningHypothesisOutput(
                decision="no_candidate",
                trajectory_assessments=(
                    *tuple(_assessment(item.trajectory_id, "basis") for item in support),
                    *tuple(
                        _assessment(
                            item.trajectory_id,
                            "context",
                            out_of_scope_reason=(
                                "This trajectory defines the shared workflow but is not a "
                                "Project episode."
                            ),
                        )
                        for item in context
                    ),
                ),
                falsification_result="falsified",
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
        non_support = tuple(item for item in request.trajectories if item not in support)
        return LearningHypothesisOutput(
            decision="learned_belief",
            operation="add",
            owner_object_id=request.owner_candidates[0].object_id,
            dimension="rollback ownership association with readiness waits",
            statement=(
                "In the reviewed release-readiness workflow, missing rollback ownership is "
                "associated with readiness waits; this is not established as causal."
            ),
            population_scope="Reviewed release-readiness episodes using this workflow.",
            condition="The release entered review without an assigned rollback owner.",
            comparison="Comparable releases with an assigned rollback owner.",
            outcome="The release waited for readiness approval.",
            time_or_condition_scope="Only while the reviewed workflow remains materially similar.",
            strength="conditional_association",
            trajectory_assessments=tuple(
                sorted(
                    (
                        _assessment(support[0].trajectory_id, "basis"),
                        _assessment(
                            support[1].trajectory_id,
                            "basis",
                            "comparison",
                            "falsification_test",
                        ),
                        *tuple(
                            (
                                _assessment(item.trajectory_id)
                                if self.neutralize_first_non_support and index == 0
                                else _assessment(
                                    item.trajectory_id,
                                    *(("context",) if self.contextualize_non_support else ()),
                                    out_of_scope_reason="It does not test the reviewed workflow.",
                                )
                            )
                            for index, item in enumerate(non_support)
                        ),
                    ),
                    key=lambda item: item.trajectory_id,
                )
            ),
            falsification_target="A comparable ownerless release approved without waiting.",
            falsification_result="survived",
            predictive_or_interpretive_value=(
                "Missing ownership would increase expected readiness-wait risk."
            ),
            reason="Two independent episodes support a narrow noncausal association.",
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
        retrieval,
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
    )
    return loop, frontier, seed


def test_discovery_requires_exact_frontier_accounting() -> None:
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
        dismissed=tuple(
            LearningFrontierDismissal(
                entry_version_id=item.entry_version_id,
                reason="No reusable hypothesis is suggested.",
            )
            for item in request.frontier_entries
        )
    )
    assert len(output.dismissed) == 3
    validate_learning_discovery(request, output)
    incomplete = output.model_copy(update={"dismissed": output.dismissed[:-1]})
    with pytest.raises(ValueError, match="exact frontier"):
        validate_learning_discovery(request, incomplete)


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
        retrieval,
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
                    "population_scope": "Reviewed readiness episodes.",
                    "why_useful": "It may improve interpretation of future waits.",
                    "focus_object_ids": ["object-z", "object-a"],
                    "source_entry_version_ids": ["entry-z-v1", "entry-a-v1"],
                }
            ],
            "dismissed": [
                {"entry_version_id": "entry-y-v1", "reason": "Not reusable."},
                {"entry_version_id": "entry-b-v1", "reason": "Not reusable."},
            ],
        }
    )

    assert output.seeds[0].focus_object_ids == (ObjectId("object-a"), ObjectId("object-z"))
    assert output.seeds[0].source_entry_version_ids == ("entry-a-v1", "entry-z-v1")
    assert tuple(item.entry_version_id for item in output.dismissed) == (
        "entry-b-v1",
        "entry-y-v1",
    )


def test_learning_seed_rejects_more_than_twelve_source_versions() -> None:
    with pytest.raises(ValueError):
        LearningSeedProposal(
            ordinal=1,
            hypothesis="Repeated readiness waits may share a condition.",
            population_scope="Reviewed readiness episodes.",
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
        population_scope="Reviewed readiness episodes.",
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


def test_hypothesis_transport_discards_fields_irrelevant_to_search() -> None:
    output = LearningHypothesisOutput.model_validate(
        {
            "decision": "search",
            "search_questions": ["Which independent episode would falsify this claim?"],
            "operation": "add",
            "owner_object_id": "object-a",
            "dimension": "irrelevant transport placeholder",
            "statement": "This must not become a semantic action.",
            "trajectory_assessments": [
                {
                    "trajectory_id": "trajectory-a",
                    "population": "in_scope",
                    "roles": ["basis"],
                    "out_of_scope_reason": None,
                }
            ],
            "question": "This must not open an Investigation.",
            "focus_object_ids": ["object-a"],
            "reason": "One independent contrast is needed.",
        }
    )

    assert output.decision == "search"
    assert output.search_questions == ("Which independent episode would falsify this claim?",)
    assert output.operation is None
    assert output.owner_object_id is None
    assert output.trajectory_assessments == ()
    assert output.question is None


def test_trajectory_assessment_allows_overlapping_scientific_roles() -> None:
    assessment = _assessment(
        "trajectory-control",
        "counterexample",
        "basis",
        "falsification_test",
        "comparison",
    )

    assert assessment.population == "in_scope"
    assert assessment.roles == (
        "basis",
        "comparison",
        "falsification_test",
        "counterexample",
    )


def test_trajectory_assessment_represents_non_counting_context() -> None:
    assessment = LearningTrajectoryAssessment.model_validate(
        {
            "trajectory_id": "vendor-workflow",
            "population": "out_of_scope",
            "roles": ["context"],
            "out_of_scope_reason": (
                "This Vendor trajectory defines the shared workflow but is not a Project episode."
            ),
        }
    )

    assert assessment.population == "out_of_scope"
    assert assessment.roles == ("context",)


def test_trajectory_assessment_represents_neutral_population_member() -> None:
    assessment = LearningTrajectoryAssessment.model_validate(
        {
            "trajectory_id": "project-rollback-owner",
            "population": "in_scope",
            "roles": [],
            "out_of_scope_reason": None,
        }
    )

    assert assessment.population == "in_scope"
    assert assessment.roles == ()


@pytest.mark.parametrize(
    "payload",
    (
        {
            "trajectory_id": "trajectory-out",
            "population": "out_of_scope",
            "roles": ["comparison"],
            "out_of_scope_reason": "Different workflow.",
        },
        {
            "trajectory_id": "trajectory-out",
            "population": "out_of_scope",
            "roles": [],
            "out_of_scope_reason": None,
        },
        {
            "trajectory_id": "trajectory-counter",
            "population": "in_scope",
            "roles": ["basis", "counterexample"],
            "out_of_scope_reason": None,
        },
        {
            "trajectory_id": "trajectory-context",
            "population": "in_scope",
            "roles": ["context"],
            "out_of_scope_reason": None,
        },
        {
            "trajectory_id": "trajectory-neutral-with-reason",
            "population": "in_scope",
            "roles": [],
            "out_of_scope_reason": "This reason would incorrectly exclude a population member.",
        },
        {
            "trajectory_id": "trajectory-context",
            "population": "out_of_scope",
            "roles": ["basis", "context"],
            "out_of_scope_reason": "Workflow context, not a population episode.",
        },
    ),
)
def test_trajectory_assessment_rejects_incoherent_population_or_roles(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValueError):
        LearningTrajectoryAssessment.model_validate(payload)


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
    assert model.hypothesis_requests[1].search_rounds[0].evidence
    with connection_factory() as connection:
        response = connection.execute(
            """
            SELECT response_json FROM semantic_runs.attempts
            WHERE tenant_id=%s AND semantic_run_id=%s AND attempt_number=2
            """,
            (str(tenant), frontier.seed_ids[0]),
        ).fetchone()
    assert response is not None
    assessments = response[0]["trajectory_assessments"]
    assert any(item["roles"] == ["context"] for item in assessments)
    assert all(
        item["roles"] == ["context"] for item in assessments if item["population"] == "out_of_scope"
    )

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
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )

    frontier = loop.run_frontier_once(frontier_request)
    outcome = loop.run_next_seed(seed_request)

    assert frontier.disposition == "queued"
    assert outcome is not None and outcome.disposition == "learned_belief"
    assert outcome.admission_receipt is not None
    assert outcome.admission_receipt.disposition == "candidate"
    assert outcome.admission_receipt.shadow_learning_version == "shadow-learning-v3"
    assert outcome.admission_receipt.reviewed_falsification_test_trajectory_ids
    issued = model.hypothesis_requests[-1].trajectories
    issued_by_id = {item.trajectory_id: item for item in issued}
    with connection_factory() as connection:
        response_row = connection.execute(
            """
            SELECT response_json FROM semantic_runs.attempts
            WHERE tenant_id=%s AND semantic_run_id=%s ORDER BY attempt_number DESC LIMIT 1
            """,
            (str(tenant), frontier.seed_ids[0]),
        ).fetchone()
    assert response_row is not None
    assessments = response_row[0]["trajectory_assessments"]
    neutral_ids = {item["trajectory_id"] for item in assessments if item["roles"] == []}
    context_ids = {
        item["trajectory_id"] for item in assessments if item["roles"] == ["context"]
    }
    neutral_entry_ids = {
        entry.entry_version_id
        for trajectory_id in neutral_ids
        for entry in issued_by_id[trajectory_id].entries
    }
    context_entry_ids = {
        entry.entry_version_id
        for trajectory_id in context_ids
        for entry in issued_by_id[trajectory_id].entries
    }
    assert neutral_ids
    assert context_ids
    assert outcome.admission_receipt.independent_episode_count == 2
    assert len(outcome.admission_receipt.basis_trajectory_ids) == 2
    assert neutral_ids.isdisjoint(outcome.admission_receipt.basis_trajectory_ids)
    assert neutral_ids.isdisjoint(
        outcome.admission_receipt.reviewed_falsification_test_trajectory_ids
    )
    assert neutral_ids.isdisjoint(outcome.admission_receipt.found_counterexample_trajectory_ids)
    assert neutral_entry_ids.isdisjoint(outcome.admission_receipt.basis_entry_version_ids)
    assert context_ids.isdisjoint(outcome.admission_receipt.basis_trajectory_ids)
    assert context_entry_ids.isdisjoint(outcome.admission_receipt.basis_entry_version_ids)
    assert outcome.state_write is not None
    with connection_factory() as connection:
        count = connection.execute(
            """
            SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id=%s AND formation_mode='synthesized'
            """,
            (str(tenant),),
        ).fetchone()
    assert count == (1,)


def test_scientific_learning_declines_add_without_one_trusted_shared_owner(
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
    assert outcome is not None and outcome.disposition == "no_candidate"
    assert outcome.reason in {"natural_owner_unavailable", "wrong_natural_owner"}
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
    assert synthesized == (0,)
    assert terminal == ("completed", "no_candidate")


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
    model_request = loop._initial_hypothesis_context(
        seed_request, frontier.seed_ids[0], seed
    )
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
        for index in range(17)
    )
    support_entries = tuple(entry for trajectory in support for entry in trajectory.entries)
    with connection_factory() as connection, connection.transaction():
        for index, entry in enumerate(support_entries):
            basis = evidence[:9] if index == 0 else evidence[9:]
            connection.execute(
                """
                UPDATE semantic_runs.object_local_state_entry_versions
                SET basis_evidence_ids=%s
                WHERE tenant_id=%s AND entry_version_id=%s
                """,
                ([str(item) for item in basis], str(tenant), entry.entry_version_id),
            )
    support_ids = {item.trajectory_id for item in support}
    assessments = tuple(
        _assessment(
            trajectory.trajectory_id,
            *(("basis", "falsification_test") if trajectory.trajectory_id in support_ids else ()),
            **(
                {}
                if trajectory.trajectory_id in support_ids
                else {"out_of_scope_reason": "It does not establish this exact pattern."}
            ),
        )
        for trajectory in model_request.trajectories
    )
    output = LearningHypothesisOutput(
        decision="learned_belief",
        operation="add",
        owner_object_id=model_request.owner_candidates[0].object_id,
        dimension="bounded capacity pattern",
        statement="The bounded evidence closure cannot represent this candidate exactly.",
        population_scope="Connected project episodes.",
        condition="The shared workflow was present.",
        comparison="Comparable connected projects.",
        outcome="A repeated outcome was reported.",
        strength="conditional_association",
        trajectory_assessments=assessments,
        falsification_target="A connected project with the reverse outcome.",
        falsification_result="survived",
        predictive_or_interpretive_value="This would alter future interpretation.",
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
    replay = loop.run_next_seed(
        seed_request.model_copy(update={"seed_id": frontier.seed_ids[0]})
    )

    assert completed.disposition == "no_candidate"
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
    assert second is not None and second.disposition == "no_candidate"
    assert second.admission_receipt is not None
    assert "duplicate_active_synthesized_meaning" in second.admission_receipt.rejection_reasons
    assert model.hypothesis_requests[1].active_synthesized_entries
    assert (
        model.hypothesis_requests[1].active_synthesized_entries[0].owner_object_id
        == first.state_write.object_state_receipt.updates[0].object_id
    )
    calls = len(model.hypothesis_requests)
    replay = loop.run_next_seed(
        seed_request.model_copy(update={"seed_id": frontier.seed_ids[1]})
    )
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
            UPDATE semantic_runs.learning_batches SET contract_version='scientific-learning-v6'
            WHERE tenant_id=%s AND learning_run_id=%s
            """,
            (str(tenant), str(frontier_request.learning_run_id)),
        )

    assert frontier.disposition == "queued"
    assert loop.run_next_seed(seed_request) is None
    assert model.hypothesis_requests == []
