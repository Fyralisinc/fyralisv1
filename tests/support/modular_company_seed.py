"""Data-authored company procedures through native State, Learning and binding publication.

This is test support. It calls no provider and makes no performance/semantic quality claim.
Callers own the empty test database, local workspace, tools, grants and reviewed admission.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fyralis.app import compose_runtime
from fyralis.app.capability_execution import (
    CapabilityExecutionBinding,
    CapabilityExecutionService,
    StepTool,
)
from fyralis.app.demonstrations import (
    DemoArtifact,
    DemonstrationImport,
    DemonstrationService,
    DemoStep,
)
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.execution.preparation_contracts import (
    PreparationTemplate,
    QualifiedStep,
    bound_step_key,
)
from fyralis.foundation import Clock, EvidenceId, PrincipalContext, RunId
from fyralis.objects import Object, ObjectKind
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityGrounding,
    CapabilityPublication,
    CapabilityRecord,
    CapabilityReference,
    CapabilityReview,
)
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningSeedProposal,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.capabilities.test_inquiry_loop import observed
from tests.retrieval.conftest import register_object
from tests.support.app_shared_identity_batch import CONFIG


@dataclass(frozen=True)
class SeedAbility:
    key: str
    definition: CapabilityDefinition
    preparation: PreparationTemplate
    step_tools: tuple[StepTool, ...]
    source_text: str


@dataclass(frozen=True)
class SeededCompany:
    company: Object
    actor: Object
    records: tuple[CapabilityRecord, ...]
    bindings: tuple[CapabilityExecutionBinding, ...]
    demonstrations: tuple[EvidenceId, ...]
    sources: tuple[EvidenceId, ...]
    learning_result: Any


class NoSemanticCalls:
    def deliberate(self, request):
        raise AssertionError("The modular fixture may not call a semantic provider")


class AuthoredCompanyLearning:
    """Publish supplied procedure data against actual issued source-State quotations."""

    def __init__(self, abilities: tuple[SeedAbility, ...], source_keys: dict[str, str]):
        self.abilities, self.source_keys = abilities, source_keys
        self.records: tuple[CapabilityRecord, ...] = ()
        self.calls = 0

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        self.calls += 1
        assert self.calls == 1, "The fixture must not generate/reseed on recovery"
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="Which company procedures are supported by these reports?",
                        why_useful="Prepare exact tools without inventing company performance.",
                        focus_object_ids=tuple(
                            sorted({e.object_id for e in request.frontier_entries})
                        ),
                        source_entry_version_ids=tuple(
                            e.entry_version_id for e in request.frontier_entries
                        ),
                    ),
                )
            )
        )
        q = prepare(ids[0])
        q.read_capabilities({})
        entries = {e.entry_version_id: e for t in q.current().trajectories for e in t.entries}
        owner = next(
            o.object_id
            for o in q.current().owner_candidates
            if o.object_kind == ObjectKind.ORGANIZATION
        )
        changes = []
        refs = []
        for ability in self.abilities:
            entry = entries[self.source_keys[ability.key] + ":1"]
            ref = LearningObservation(
                entry_version_id=entry.entry_version_id, quote=entry.statement
            )
            refs.append(ref)
            definition = ability.definition.model_copy(
                update={
                    "steps": tuple(
                        s.model_copy(update={"support": (ref,)}) for s in ability.definition.steps
                    ),
                    "handoffs": tuple(
                        h.model_copy(update={"support": (ref,)})
                        for h in ability.definition.handoffs
                    ),
                }
            )
            changes.append(
                CapabilityChange(
                    key=ability.key,
                    operation="create",
                    provider_object_id=owner,
                    definition=definition,
                    assessment=CapabilityGrounding(
                        basis="reported_practice",
                        scope="Authored local fixture procedure with no physical provider.",
                        observations=(ref,),
                        limits=("No independent company performance or live-model quality proof.",),
                    ),
                )
            )
        q.explain(
            "These attributed procedures support bounded local execution only; "
            "unknown business conditions remain unknown."
        )
        result = q.publish_capabilities(
            CapabilityPublication(
                command_id="modular-procedures", changes=tuple(changes)
            ).model_dump(mode="json")
        )
        assert result["status"] == "published", result
        self.records = tuple(v.record for v in q.current().capability_context)
        q.explain("The native published procedures retain source quotes and explicit limitations.")
        output, issues = decode_learning_effect(
            {
                "result": {
                    "decision": "no_candidate",
                    "reason": "Bounded operating procedures do not establish a scientific claim.",
                    "capability_review": CapabilityReview(
                        disposition="published",
                        reason="The attributed procedures were published with native support.",
                        observations=tuple(refs),
                        capabilities=tuple(
                            CapabilityReference(capability_id=r.capability_id, version=r.version)
                            for r in self.records
                        ),
                    ).model_dump(mode="json"),
                }
            },
            q.current(),
        )
        assert not issues, issues
        receipt = q.submit(output)
        assert receipt["status"] == "accepted", receipt


def qualify_template(
    template: PreparationTemplate, record: CapabilityRecord
) -> PreparationTemplate:
    """Fixture data may use local step keys; publication freezes exact issued identities."""
    keys = {
        s.key: bound_step_key(
            QualifiedStep(
                capability_id=record.capability_id,
                capability_version=record.version,
                local_step_key=s.key,
            )
        )
        for s in record.definition.steps
        if s.component is None
    }
    return template.model_copy(
        update={
            "handoffs": tuple(
                h.model_copy(
                    update={
                        "source_step": keys.get(h.source_step, h.source_step),
                        "target_step": keys.get(h.target_step, h.target_step),
                    }
                )
                for h in template.handoffs
            ),
            "slot_arguments": tuple(
                a.model_copy(update={"target_step": keys.get(a.target_step, a.target_step)})
                for a in template.slot_arguments
            ),
        }
    )


def seed_modular_company(
    connect,
    principal: PrincipalContext,
    *,
    abilities: tuple[SeedAbility, ...],
    execution: CapabilityExecutionService,
    clock: Clock,
    key="modular",
    company_name="Alpen",
    actor_name="Preparer",
) -> SeededCompany:
    if not abilities or len(abilities) > 8 or len({a.key for a in abilities}) != len(abilities):
        raise ValueError("Supply one bounded atomic batch of distinct procedure data")
    source_keys = {a.key: key + ":" + a.key for a in abilities}
    learning = AuthoredCompanyLearning(abilities, source_keys)
    runtime = compose_runtime(
        connect,
        NoSemanticCalls(),
        scientific_learning_model=learning,
        semantic_config=CONFIG,
        clock=clock,
    )
    company = register_object(
        runtime.objects,
        principal.tenant_id,
        company_name,
        key + ":company",
        kind=ObjectKind.ORGANIZATION,
    )
    actor = register_object(
        runtime.objects, principal.tenant_id, actor_name, key + ":actor", kind=ObjectKind.PERSON
    )
    originals = []
    for ability in abilities:
        source, _ = observed(
            runtime,
            principal,
            company,
            f"{company_name}: {actor_name} reports this procedure. {ability.source_text}",
            source_keys[ability.key],
            (actor,),
        )
        originals.append(source)
    _, context = observed(
        runtime,
        principal,
        actor,
        f"{actor_name} prepares and reviews {company_name}'s local operational artifacts.",
        key + ":role",
        (company,),
    )
    result = runtime.scientific_learning_loop.run_pass_with_tools(
        ScientificLearningFrontierRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            learning_run_id=RunId(key + ":learning"),
            learning_scope="company",
        ),
        ScientificLearningSeedRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            learning_scope="company",
            snapshot=context.snapshot,
        ),
    )
    assert result.status == "completed", result
    demos = DemonstrationService(
        connect,
        retrieval=runtime.retrieval,
        evidence=runtime.evidence,
        authorize=lambda p, owner: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    by_name = {r.definition.name: r for r in learning.records}
    records, bindings, demonstration_ids = [], [], []
    for ability, source in zip(abilities, originals, strict=True):
        record = by_name[ability.definition.name]
        demo = demos.submit(
            principal,
            DemonstrationImport(
                command_id=key + ":demo:" + ability.key,
                provider_object_id=company.object_id,
                demonstrator_object_id=actor.object_id,
                scope=record.definition.name,
                raw_evidence_id=source.evidence_id,
                raw_payload_digest=source.stable_payload_digest,
                steps=tuple(
                    DemoStep(
                        key=s.key,
                        action=s.action,
                        artifacts=(DemoArtifact(evidence_id=source.evidence_id, revision="r1"),),
                        rationale="Use original inputs and exact readback before completion.",
                        meaning="observed_practice",
                    )
                    for s in record.definition.steps
                ),
            ),
        )
        binding = execution.publish(
            principal,
            CapabilityExecutionBinding(
                format_version=1,
                capability=CapabilityReference(
                    capability_id=record.capability_id, version=record.version
                ),
                version=1,
                step_tools=ability.step_tools,
                demonstrations=(demo,),
                preparation=qualify_template(ability.preparation, record),
            ),
        )
        records.append(record)
        bindings.append(binding)
        demonstration_ids.append(demo)
    return SeededCompany(
        company,
        actor,
        tuple(records),
        tuple(bindings),
        tuple(demonstration_ids),
        tuple(e.evidence_id for e in originals),
        result,
    )
