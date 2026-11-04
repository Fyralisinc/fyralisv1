"""Authored teaching decisions on native identity, State, Learning and binding paths.

This controlled helper consumes a real authenticated TeachingCapture receipt. It is
explicitly invoked by the qualification operator; it is not automatic semantic
interpretation and never invokes a language model or an external provider.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from fyralis.app import CapabilityExecutionBinding, compose_runtime
from fyralis.execution import LiteralValue
from fyralis.foundation import Clock, EvidenceId, PrincipalContext, RunId
from fyralis.objects import ContextualBindEvidenceRequest, Mention
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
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
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.modular_company_seed import (
    NoSemanticCalls,
    SeedAbility,
    SeededCompany,
    qualify_template,
)
from tests.support.modular_company_workflows import (
    AuthoredCompanyWorkModel,
    default_seed_abilities,
)

SPLIT_DELIVERY_RULE = (
    "Split deliveries are normal. Only flag the remaining quantity after its promised date."
)


def supplier_rule_ability(overdue_only: bool) -> SeedAbility:
    """Procedure data changes; the existing builder and table tools stay identical."""
    if type(overdue_only) is not bool:
        raise ValueError("The controlled supplier policy requires an explicit boolean")
    original = default_seed_abilities()[0]
    policy = SPLIT_DELIVERY_RULE if overdue_only else "Flag every outstanding quantity."
    preparation = original.preparation.model_copy(
        update={
            "slot_arguments": tuple(
                argument.model_copy(update={"source": LiteralValue(value=overdue_only)})
                if argument.argument_pointer in {"/overdue_only", "/request/overdue_only"}
                else argument
                for argument in original.preparation.slot_arguments
            )
        }
    )
    return SeedAbility(
        original.key,
        original.definition.model_copy(
            update={"conditions": (*original.definition.conditions, policy)}
        ),
        preparation,
        original.step_tools,
        original.source_text + " The preparer reports this demonstrated rule: " + policy,
    )


@dataclass(frozen=True)
class TeachingRevision:
    record: CapabilityRecord
    binding: CapabilityExecutionBinding
    correction_evidence_id: EvidenceId
    state_entry_version_id: str
    learning_run_id: RunId
    learning_result: Any
    authored_learning_calls: int


class AuthoredSupplierCorrection:
    def __init__(self, capability_id: str, entry_version_id: str):
        self.capability_id, self.entry_version_id = capability_id, entry_version_id
        self.record: CapabilityRecord | None = None
        self.calls = 0

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        self.calls += 1
        assert self.calls == 1, "A saved correction must not regenerate on recovery"
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="How does the demonstrated supplier rule change exceptions?",
                        why_useful="Revise the existing method and preserve real overdue work.",
                        focus_object_ids=tuple(
                            sorted({entry.object_id for entry in request.frontier_entries})
                        ),
                        source_entry_version_ids=tuple(
                            entry.entry_version_id for entry in request.frontier_entries
                        ),
                    ),
                )
            )
        )
        question = prepare(ids[0])
        question.read_capabilities({})
        entry = next(
            entry
            for trajectory in question.current().trajectories
            for entry in trajectory.entries
            if entry.entry_version_id == self.entry_version_id
        )
        observation = LearningObservation(
            entry_version_id=entry.entry_version_id, quote=entry.statement
        )
        current = next(
            view.record
            for view in question.current().capability_context
            if view.record.capability_id == self.capability_id
        )
        assert current.version == 1, "The controlled correction revises the original canonical ID"
        old_rule = "Flag every outstanding quantity."
        definition = current.definition.model_copy(
            update={
                "conditions": (
                    *(
                        condition
                        for condition in current.definition.conditions
                        if condition != old_rule
                    ),
                    SPLIT_DELIVERY_RULE,
                ),
                "steps": tuple(
                    step.model_copy(update={"support": (*step.support, observation)})
                    if step.key in {"reconcile", "verify"}
                    else step
                    for step in current.definition.steps
                ),
            }
        )
        question.explain(
            "The authenticated preparer corrected one reported method. Pending split deliveries "
            "remain pending; missing dates remain unknown; actual overdue shortages stay flagged. "
            "This is controlled interpretation of an attributed practice, not a standing policy "
            "or measured company performance."
        )
        result = question.publish_capabilities(
            CapabilityPublication(
                command_id="supplier-rule-correction",
                changes=(
                    CapabilityChange(
                        key="supplier",
                        operation="revise",
                        capability_id=current.capability_id,
                        expected_version=current.version,
                        provider_object_id=current.provider_object_id,
                        definition=definition,
                        assessment=CapabilityGrounding(
                            basis="reported_practice",
                            scope="Authenticated correction of the demonstrated supplier method.",
                            observations=(observation,),
                            limits=(
                                "Authored local interpretation; no autonomous discovery or live "
                                "company performance claim.",
                            ),
                        ),
                    ),
                ),
            ).model_dump(mode="json")
        )
        assert result["status"] == "published", result
        self.record = next(
            view.record
            for view in question.current().capability_context
            if view.record.capability_id == current.capability_id
            and view.record.version == current.version + 1
        )
        question.explain(
            "The same canonical procedure was revised with the explicit correction. "
            "A new reviewed execution binding and independent unseen orders are still required; "
            "publication alone is not transfer or business-performance proof."
        )
        output, issues = decode_learning_effect(
            {
                "result": {
                    "decision": "no_candidate",
                    "reason": "A supported practice correction is not a general scientific claim.",
                    "capability_review": CapabilityReview(
                        disposition="published",
                        reason="The canonical procedure includes the attributed correction.",
                        observations=(observation,),
                        capabilities=(
                            CapabilityReference(
                                capability_id=self.record.capability_id,
                                version=self.record.version,
                            ),
                        ),
                    ).model_dump(mode="json"),
                }
            },
            question.current(),
        )
        assert not issues, issues
        assert question.submit(output)["status"] == "accepted"


def learn_supplier_correction(
    connect,
    principal: PrincipalContext,
    *,
    runtime,
    host,
    seeded: SeededCompany,
    correction_evidence_id: EvidenceId,
    clock: Clock,
    key: str = "supplier-teaching-correction",
) -> TeachingRevision:
    """Explicitly review one saved capture; never mutate or resume previously admitted work."""
    from tests.support.modular_company_building import AuthoredBuildingModel
    from tests.support.modular_company_conditions import MaintainedSupplierModel

    model = host.model
    while isinstance(model, (AuthoredBuildingModel, MaintainedSupplierModel)):
        model = model.base
    if runtime.demonstrations is None or not isinstance(model, AuthoredCompanyWorkModel):
        raise ValueError("Install the controlled native teaching and WorkModel fixture first")
    trace = runtime.demonstrations.read(principal, correction_evidence_id)
    original_id = seeded.records[0].capability_id
    if (
        trace.provider_object_id != seeded.company.object_id
        or trace.demonstrator_object_id != seeded.actor.object_id
        or trace.corrects_evidence_id is None
        or runtime.demonstrations.basis(principal, trace.corrects_evidence_id).root_evidence_id
        != seeded.demonstrations[0]
        or " ".join((trace.correction or "").split()) != SPLIT_DELIVERY_RULE
    ):
        raise ValueError(
            "Explicitly correct the existing supplier trace with the split-delivery rule"
        )
    family = runtime.demonstrations.basis(principal, correction_evidence_id)
    if family.correction_evidence_ids != (correction_evidence_id,):
        raise ValueError(
            "Review every concurrent correction before using this authored single-rule fixture"
        )
    entry_id, run_id = key + ":1", RunId(key + ":learning")
    current = host.execution.capabilities.current(principal, original_id).record
    corrected = supplier_rule_ability(True)

    def publish_binding(record):
        return host.execution.publish(
            principal,
            CapabilityExecutionBinding(
                format_version=1,
                capability=CapabilityReference(
                    capability_id=record.capability_id, version=record.version
                ),
                # Binding versions are scoped to each canonical capability version.
                version=1,
                step_tools=corrected.step_tools,
                demonstrations=(seeded.demonstrations[0], correction_evidence_id),
                preparation=qualify_template(corrected.preparation, record),
            ),
        )

    if current.version == 2:
        if not any(
            ref.entry_version_id == entry_id
            for step in current.definition.steps
            for ref in step.support
        ):
            raise ValueError("Another correction already occupies this controlled revision")
        # Native publication is immutable/idempotent and still rejects a retired or
        # different binding. It also completes a run interrupted after canonical v2.
        binding = publish_binding(current)
        host.model.procedures[original_id] = corrected
        return TeachingRevision(current, binding, correction_evidence_id, entry_id, run_id, None, 0)
    if current.version != 1:
        raise ValueError("Review the existing canonical revisions before another correction")
    item = runtime.evidence.get(principal.tenant_id, correction_evidence_id, principal)
    if item is None:
        raise PermissionError("The exact correction source is no longer accessible")
    # Typed authenticated IDs in this exact native capture provide identity support;
    # no display-name matching or new company/person identities are invented.
    for ordinal, identity in enumerate((seeded.company.object_id, seeded.actor.object_id)):
        text = str(identity)
        start = item.candidate.content.index(text)
        runtime.objects.bind(
            ContextualBindEvidenceRequest(
                tenant_id=principal.tenant_id,
                evidence_id=correction_evidence_id,
                mention=Mention(text=text, start=start, end=start + len(text)),
                resolver_version="controlled-authenticated-capture-ids-v1",
                principal=principal,
                selected_object_ids=(identity,),
                support_evidence_ids=(correction_evidence_id,),
                expected_registry_version=runtime.objects.object_registry_version(
                    principal.tenant_id
                ),
            ),
            key + ":identity:" + str(ordinal),
        )
    context = runtime.retrieval.bootstrap(
        principal.tenant_id,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(key + ":state"),
            trigger_evidence_id=correction_evidence_id,
            object_ids=(seeded.company.object_id,),
        ),
    )
    runtime.journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=principal.tenant_id,
            semantic_run_id=RunId(key + ":state"),
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    company = runtime.objects.get(principal.tenant_id, seeded.company.object_id, principal)
    if company is None:
        raise PermissionError("The teaching provider identity is unavailable")
    head = (
        runtime.object_states.load(
            principal.tenant_id, principal, context.snapshot, (company.object_id,)
        )
        .targets[0]
        .current
    )
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension=key,
        entry_id=key,
        entry_version=1,
        entry_version_id=entry_id,
        statement=(
            f"For {company.canonical_name}, the authenticated preparer corrects the reported "
            f"supplier-exception practice: {trace.correction} This is an attributed method "
            "correction, not independent execution evidence or a declaration of company policy."
        ),
        basis_evidence_ids=(correction_evidence_id,),
        grounded_object_ids=tuple(sorted((company.object_id, seeded.actor.object_id))),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    runtime.object_states.apply_effects(
        principal.tenant_id,
        RunId(key + ":state"),
        principal,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=company.object_id,
                expected_object_version=company.object_version,
                expected_state_version=head.state_version if head else 0,
                expected_prior_effect_digest=head.effect_digest if head else None,
                supporting_evidence_ids=(correction_evidence_id,),
                grounded_object_ids=mutation.grounded_object_ids,
                entry_mutations=(mutation,),
                active_entry_version_ids=tuple(sorted((*head.active_entry_version_ids, entry_id)))
                if head
                else (entry_id,),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest=hashlib.sha256(item.candidate.content.encode()).hexdigest(),
                    model_evidence_ids=(correction_evidence_id,),
                    trigger_evidence_ids=(correction_evidence_id,),
                ),
            ),
        ),
    )
    model = AuthoredSupplierCorrection(original_id, entry_id)
    learning = compose_runtime(
        connect,
        NoSemanticCalls(),
        scientific_learning_model=model,
        semantic_config=CONFIG,
        clock=clock,
    )
    result = learning.scientific_learning_loop.run_pass_with_tools(
        ScientificLearningFrontierRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            learning_run_id=run_id,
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
    assert model.record is not None and model.record.version == 2
    record = model.record
    binding = publish_binding(record)
    host.model.procedures[record.capability_id] = corrected
    return TeachingRevision(
        record, binding, correction_evidence_id, entry_id, run_id, result, model.calls
    )
