"""Source-faithful observed-State fixture for the single-question conversation gate.

This is an assessment-only assay: no synthesized State publication or durable worker replay.
"""

import hashlib
import json

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)
from fyralis.semantic_loop.learning import learning_trajectory_from_state_records
from fyralis.semantic_loop.learning_assessment import assess_learning_meaning
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.scientific_learning import LearningSearchRound
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object

STORIES = {
    "Atlas": "Atlas release A17 was held July 8 because no rollback receiver was assigned. "
    "After Evan accepted rollback ownership July 9, release A17 was approved.",
    "Beacon": "Beacon release B4 was held July 21 because no rollback receiver was assigned. "
    "After Luis accepted rollback ownership July 22, release B4 was approved.",
    "Comet": "Comet release C9 had Priya assigned as rollback receiver on July 25. "
    "Release C9 remained blocked by a checksum verification failure on July 26.",
}


class LearningFixture:
    def __init__(self, connect, instant, *, sparse=False):
        self.tenant = TenantId("tenant-a")
        self.viewer = principal(self.tenant)
        clock = FrozenClock(instant)
        ledger = EvidenceLedger(connect, clock=clock)
        registry = ObjectRegistry(connect, ledger, clock=clock)
        self.store = PostgresObjectLocalStateStore(connect, clock=clock)
        retrieval = PostgresRetrieval(connect)
        journal = PostgresRunJournal(connect, clock=clock)
        self.company = register_object(
            registry,
            self.tenant,
            "Rook Systems",
            "learning-g0-company",
            kind=ObjectKind.ORGANIZATION,
        )
        names = ("Atlas",) if sparse else tuple(STORIES)
        self.objects = tuple(register_object(registry, self.tenant, name, name) for name in names)
        for index, obj in enumerate(self.objects, 1):
            statement = STORIES[obj.canonical_name]
            evidence = commit_evidence(
                ledger,
                self.tenant,
                source=f"learning-g0-{index}",
                item="release",
                content=statement,
            )
            bind_objects(registry, evidence, (obj,), self.viewer)
            run = RunId(f"learning-g0-{index}")
            context = retrieval.bootstrap(
                self.tenant,
                self.viewer,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=run,
                    trigger_evidence_id=evidence.evidence_id,
                ),
            )
            journal.begin_or_load(
                SemanticRunRequest(
                    tenant_id=self.tenant,
                    semantic_run_id=run,
                    principal=self.viewer,
                    mode=RunMode.ASSIMILATE,
                    capabilities=frozenset({RunCapability.OBJECT_STATE}),
                    context=context,
                )
            )
            mutation = make_object_local_state_entry_mutation(
                operation_ordinal=1,
                operation="add",
                dimension="release rollback readiness",
                entry_id=f"release-{index}",
                entry_version=1,
                entry_version_id=f"release-{index}-v1",
                statement=statement,
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(obj.object_id,),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            effect = make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=obj.object_id,
                expected_object_version=obj.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(obj.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=(mutation.entry_version_id,),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest=str(index) * 64,
                    model_evidence_ids=(evidence.evidence_id,),
                    trigger_evidence_ids=(evidence.evidence_id,),
                ),
            )
            self.store.apply_effects(self.tenant, run, self.viewer, (effect,))
        # Freeze after all observations and registry writes are present.
        self.snapshot = retrieval.bootstrap(
            self.tenant,
            self.viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId("learning-g0-read"),
                trigger_evidence_id=evidence.evidence_id,
            ),
        ).snapshot
        initial = self.store.load(
            self.tenant, self.viewer, self.snapshot, (self.objects[0].object_id,)
        )
        self.context = LearningHypothesisRequest(
            seed_id="learning-g0-sparse" if sparse else "learning-g0-comparison",
            hypothesis="What do release-readiness records establish about rollback ownership "
            "and approval, and what limits that relationship?",
            why_useful="Distinguish a recurring condition from a sufficient release gate.",
            trajectories=self.trajectories(initial.targets),
            owner_candidates=(
                LearningOwnerCandidate(
                    object_id=self.objects[0].object_id, object_name="Atlas", object_kind="project"
                ),
                LearningOwnerCandidate(
                    object_id=self.company.object_id,
                    object_name="Rook Systems",
                    object_kind="organization",
                    is_company_fallback=True,
                ),
            ),
        )
        self.search_receipts = []
        self.submissions = []

    def trajectories(self, targets):
        return tuple(
            sorted(
                (
                    learning_trajectory_from_state_records(
                        trajectory_id=f"case:{target.object_id}",
                        episode_id=f"object:{target.object_id}",
                        access_scope_digest=self.snapshot.access_scope_digest,
                        records=(target.current,),
                    )
                    for target in targets
                    if target.current is not None
                ),
                key=lambda item: item.trajectory_id,
            )
        )

    def search(self, questions, rationale=None):
        if self.search_receipts:
            raise ValueError("One Search round already used; assess the issued context.")
        found = {}
        for question in questions:
            result = self.store.search(
                self.tenant,
                self.viewer,
                self.snapshot,
                question,
                max_objects=4,
                max_entries=8,
                max_characters=8000,
            )
            for item in self.trajectories(result.targets):
                found[item.trajectory_id] = item
        discovered = tuple(found[key] for key in sorted(found))
        digest = hashlib.sha256(
            json.dumps([x.model_dump(mode="json") for x in discovered], sort_keys=True).encode()
        ).hexdigest()
        merged = {x.trajectory_id: x for x in (*self.context.trajectories, *discovered)}
        self.context = self.context.model_copy(
            update={
                "trajectories": tuple(merged[key] for key in sorted(merged)),
                "search_rounds": (
                    LearningSearchRound(
                        ordinal=1,
                        questions=questions,
                        trajectories=discovered,
                        result_digest=digest,
                        rationale=rationale,
                    ),
                ),
            }
        )
        receipt = {"status": "completed", "context": self.context.model_dump(mode="json")}
        self.search_receipts.append(receipt)
        return receipt

    def submit(self, output):
        # Use the current pure admission checker, not a second model or a writer.
        if output.decision == "learned_belief":
            if output.assessment is None:
                raise ValueError("A learned belief requires a meaning assessment")
            verdict = assess_learning_meaning(
                output.assessment,
                observed_statements={
                    entry.entry_version_id: entry.statement
                    for history in self.context.trajectories
                    for entry in history.entries
                },
                related_entry_ids=frozenset(
                    entry.entry_version_id
                    for history in self.context.trajectories
                    for entry in history.entries
                ),
                owner_ids=frozenset(x.object_id for x in self.context.owner_candidates),
                operation="add",
            )
            if verdict.rejection_reasons:
                return {"status": "rejected", "reasons": list(verdict.rejection_reasons)}
        self.submissions.append(output)
        return {"status": "accepted", "assessment_only": True, "decision": output.decision}
