"""Shared scenario builders; contains no test cases."""

from collections.abc import Callable
from datetime import datetime

from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, FrozenClock, ObjectId, RunId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresInvestigationStore,
)
from fyralis.semantic_loop.learning import (
    LearningTrajectory,
    PostgresLearningStateWriter,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningProposal,
    LearningSeedProposal,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from tests.support.observed_states import (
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

    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        ids = (
            resume_seed_ids
            if resume_seed_ids is not None
            else select(self.discover_learning(request))
        )
        for seed_id in ids:
            question = prepare(seed_id)
            while True:
                output = self.test_learning_hypothesis(question.current())
                if output.decision != "search":
                    assert question.explain is not None
                    question.explain(output.reason)
                    question.submit(output)
                    break
                question.search(output.search_questions, rationale=output.reason)

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        self.discovery_requests.append(request)
        entry_ids = tuple(sorted(item.entry_version_id for item in request.frontier_entries))
        by_entry = {item.entry_version_id: item for item in request.frontier_entries}
        groups = (
            (entry_ids,)
            if self.seed_count == 1 or request.max_questions == 1
            else (entry_ids[:3], entry_ids[3:])
        )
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
        from tests.support.semantic_loop_native_learning_effect import capability_review

        output = self._scientific_output(request)
        if request.capability_review_required and output.decision != "search":
            output = output.model_copy(update={"capability_review": capability_review(request)})
        return output

    def _scientific_output(self, request: LearningHypothesisRequest) -> LearningHypothesisOutput:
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
