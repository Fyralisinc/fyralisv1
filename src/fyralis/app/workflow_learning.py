"""Publish a reviewed, verified method through native State and Learning.

This adapter projects an accepted method; it does not interpret employee prose or make another
model contact. Meaning comes from the exact reviewed draft and its attributed trial/consent.
Binding publication and activation remain separate coordinator checkpoints.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, cast

from fyralis.execution import (
    WorkflowDraft,
    canonical_workflow_descriptions,
    completion_satisfied,
    workflow_draft_digest,
)
from fyralis.foundation import Clock, EvidenceId, ObjectId, PrincipalContext, RunId, SystemClock
from fyralis.objects import ContextualBindEvidenceRequest, Mention
from fyralis.providers import (
    decode_learning_effect,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityGrounding,
    CapabilityHandoff,
    CapabilityPublication,
    CapabilityRecord,
    CapabilityReference,
    CapabilityStep,
    ConnectionFactory,
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningObservation,
    LearningSeedProposal,
    NativeLearningQuestion,
    ObjectLocalStateFormationContext,
    PostgresScientificLearningLoop,
    RunCapability,
    RunMode,
    ScientificLearningFrontierRequest,
    ScientificLearningModel,
    ScientificLearningSeedRequest,
    SemanticRunRequest,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.capabilities import CapabilitySupport
from fyralis.tools import canonical_json

if TYPE_CHECKING:
    from fyralis.app.compose import RuntimeApplication


def _definition(draft: WorkflowDraft, observation: LearningObservation) -> CapabilityDefinition:
    descriptions = canonical_workflow_descriptions(draft)
    support = (CapabilitySupport.model_validate(observation),)
    edges: dict[tuple[str, str], list[str]] = defaultdict(list)

    def parent(key: str) -> str:
        return next(
            (s.key for s in draft.method.steps if s.component and key.startswith(s.key + "::")),
            key,
        )

    for transfer in draft.preparation.handoffs:
        source, target = parent(transfer.source_step), parent(transfer.target_step)
        if source == target:
            continue  # The exact child definition already owns its internal transfers.
        edges[(source, target)].append(
            f"{transfer.source_tool.tool_id} v{transfer.source_tool.version} "
            f"{transfer.output_pointer or '<root>'} -> "
            f"{transfer.target_tool.tool_id} v{transfer.target_tool.version} "
            f"{transfer.argument_pointer or '<root>'}"
        )
    return CapabilityDefinition(
        name=draft.name,
        outcome=draft.outcome.description,
        inputs=descriptions.inputs,
        outputs=draft.outcome.outputs,
        conditions=descriptions.conditions,
        exclusions=descriptions.exclusions,
        unknowns=draft.context.unknowns,
        steps=tuple(
            CapabilityStep(
                key=step.key,
                action=step.action,
                role=step.role,
                inputs=step.inputs,
                outputs=step.outputs,
                component=CapabilityReference(
                    capability_id=step.component.capability_id,
                    version=step.component.capability_version,
                )
                if step.component
                else None,
                support=support,
            )
            for step in draft.method.steps
        ),
        handoffs=tuple(
            CapabilityHandoff(
                source_step=source,
                target_step=target,
                condition="After the exact predecessor output is confirmed and current.",
                transferred="; ".join(transferred),
                support=support,
            )
            for (source, target), transferred in edges.items()
        ),
    )


class _ReviewedWorkflowLearning:
    """Deterministic exact-review publication through the existing native Learning tools."""

    def __init__(
        self,
        draft: WorkflowDraft,
        definition: CapabilityDefinition,
        observation: LearningObservation,
        command_id: str,
    ) -> None:
        self.draft, self.definition, self.observation = draft, definition, observation
        self.command_id = command_id
        self.record: CapabilityRecord | None = None

    def run_learning_pass_with_tools(
        self,
        request: LearningDiscoveryRequest,
        select: Callable[[LearningDiscoveryOutput], tuple[str, ...]],
        prepare: Callable[[str], NativeLearningQuestion],
        **options: Any,
    ) -> None:
        entry = next(
            item
            for item in request.frontier_entries
            if item.entry_version_id == self.observation.entry_version_id
        )
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="Which exact reviewed local method was demonstrated?",
                        why_useful="Preserve the verified method with attributed scope and limits.",
                        focus_object_ids=(ObjectId(self.draft.provider_object_id),),
                        source_entry_version_ids=(entry.entry_version_id,),
                    ),
                )
            )
        )
        if len(ids) != 1:
            raise ValueError("Reviewed method publication requires its one exact native seed")
        question = prepare(ids[0])
        if (
            question.read_capabilities is None
            or question.publish_capabilities is None
            or question.explain is None
        ):
            raise PermissionError("Native capability publication tools are not available")
        base = self.draft.base_method
        references = {
            CapabilityReference(
                capability_id=s.component.capability_id,
                version=s.component.capability_version,
            )
            for s in self.draft.method.steps
            if s.component
        }
        if base is not None:
            references.add(
                CapabilityReference(
                    capability_id=base.capability_id, version=base.capability_version
                )
            )
        question.read_capabilities(
            {
                "references": [
                    ref.model_dump(mode="json")
                    for ref in sorted(references, key=lambda r: (r.capability_id, r.version))
                ]
            }
            if references
            else {}
        )
        if base is not None:
            current = next(
                (
                    view.record
                    for view in question.current().capability_context
                    if view.record.capability_id == base.capability_id
                    and view.record.version == base.capability_version
                ),
                None,
            )
            if current is None:
                raise ValueError("Review the exact current canonical method before revising it")
        change = CapabilityChange(
            key="reviewed-method",
            operation="create" if base is None else "revise",
            capability_id=None if base is None else base.capability_id,
            expected_version=None if base is None else base.capability_version,
            provider_object_id=ObjectId(self.draft.provider_object_id),
            definition=self.definition,
            assessment=CapabilityGrounding(
                basis="reported_action",
                scope=self.draft.limits.scope,
                observations=(CapabilitySupport.model_validate(self.observation),),
                limits=(
                    "One verified local trial and explicit future-use consent; no claim of "
                    "company-wide policy, measured improvement or general reliability.",
                    "Execution additionally requires an exact activated binding "
                    "and current authority.",
                ),
            ),
        )
        question.explain(
            "The authenticated employee reviewed the exact method and its completed local trial, "
            "then explicitly consented to future use within its stated scope. Preserve its "
            "five-part meaning and limits without inferring standing policy or broad reliability."
        )
        result = question.publish_capabilities(
            CapabilityPublication(command_id=self.command_id, changes=(change,)).model_dump(
                mode="json"
            )
        )
        if result.get("status") != "published":
            raise ValueError("Native reviewed method publication needs correction: " + str(result))
        expected = 1 if base is None else base.capability_version + 1
        matches = [
            view.record
            for view in question.current().capability_context
            if view.record.definition == self.definition
            and view.record.version == expected
            and view.record.provider_object_id == self.draft.provider_object_id
            and (base is None or view.record.capability_id == base.capability_id)
        ]
        if len(matches) != 1:
            raise ValueError("Native publication did not issue one exact reviewed canonical record")
        self.record = matches[0]
        question.explain(
            "The native canonical record now preserves the reviewed local method. Binding "
            "publication and activation still require their separate native checks; this "
            "publication alone does not authorize execution or prove measured improvement."
        )
        output, issues = decode_learning_effect(
            {
                "result": {
                    "decision": "no_candidate",
                    "reason": "An explicitly reviewed local method is not a new scientific claim.",
                }
            },
            question.current(),
        )
        if issues or output is None:
            raise ValueError("Native publication review needs correction: " + str(issues))
        if question.submit(output).get("status") != "accepted":
            raise ValueError("Native Learning did not accept the reviewed method receipt")


class WorkflowLearningPublisher:
    def __init__(
        self,
        runtime: RuntimeApplication,
        connect: ConnectionFactory | None = None,
        clock: Clock | None = None,
    ) -> None:
        self.runtime = runtime
        self.connect = connect or runtime.connect
        self.clock = clock or SystemClock()

    def publish(
        self,
        principal: PrincipalContext,
        *,
        draft: WorkflowDraft,
        teaching_evidence_id: EvidenceId,
        trial_work_id: str,
        consent_evidence_id: EvidenceId,
        command_id: str,
    ) -> CapabilityRecord:
        app = self.runtime
        if app.demonstrations is None or app.work is None:
            raise PermissionError("Native demonstration and Work readers must be installed")
        execution = app.capability_execution
        knowledge = execution.capability_reader(principal) if execution is not None else principal
        if (
            knowledge.tenant_id != principal.tenant_id
            or knowledge.compartments != principal.compartments
            or (
                knowledge != principal
                and (execution is None or execution.disclose_capability is None)
            )
        ):
            raise PermissionError(
                "Company method publication requires its native disclosure reader"
            )
        if draft.digest != workflow_draft_digest(draft):
            raise ValueError("Review the exact sealed method before publication")
        trace = app.demonstrations.read(principal, teaching_evidence_id)
        if str(trace.provider_object_id) != draft.provider_object_id:
            raise PermissionError("Teaching must retain its exact native company identity")
        grant = app.demonstrations.authorize(principal, trace.provider_object_id)
        if grant is None or grant.actor_object_id != trace.demonstrator_object_id:
            raise PermissionError("The current employee must be authorized to share this method")
        consent = app.evidence.get(principal.tenant_id, consent_evidence_id, principal)
        if consent is None:
            raise PermissionError("Future-use consent is unavailable")
        expected = {
            "kind": "workflow_future_use",
            "draft_digest": draft.digest,
            "trial_work_id": trial_work_id,
            "scope": draft.limits.scope,
            "authenticated_principal_id": str(principal.principal_id),
            "provider_object_id": draft.provider_object_id,
            "actor_object_id": str(trace.demonstrator_object_id),
            "teaching_evidence_id": str(teaching_evidence_id),
        }
        if (
            json.loads(consent.candidate.content) != expected
            or str(consent.candidate.source_instance_id)
            != "fyralis:human-company-demonstrations:v1"
            or consent.candidate.author_locator
            != "person-object:" + str(trace.demonstrator_object_id)
            or dict(consent.candidate.attributes).get("authenticated_principal_id")
            != str(principal.principal_id)
        ):
            raise PermissionError("Review exact authenticated future-use consent for this method")
        frame = app.work.read_saved(principal, trial_work_id)
        if (
            frame.status != "completed"
            or not frame.request.step_bindings
            or any(
                getattr(step, "draft_digest", None) != draft.digest
                for step in frame.request.step_bindings
            )
            or not completion_satisfied(frame, frame.completion_commands)
        ):
            raise ValueError("Complete and independently verify this exact reviewed draft first")
        if not all(app.work.input_is_current(principal, item) for item in frame.inputs):
            raise ValueError("Refresh the trial's changed sources before method publication")
        invocations = {item.command_id: item for item in frame.invocations}
        if any(
            item.command_id not in invocations
            or not app.work.runner.dispatcher.result_is_current(
                principal,
                invocations[item.command_id],
                item,
                resource_ids=frame.request.resource_ids,
            )
            for item in frame.results
            if item.status == "completed" and item.command_id not in frame.invalidated_commands
        ):
            raise ValueError("Independently recheck changed trial output before method publication")
        key = (
            "workflow:"
            + hashlib.sha256(
                canonical_json(
                    [str(principal.tenant_id), str(principal.principal_id), command_id]
                ).encode()
            ).hexdigest()[:40]
        )
        entry_id = key + ":1"
        heading = (
            f"Authenticated local execution of reviewed method {draft.name}; "
            f"draft {draft.digest}; trial {trial_work_id}; "
            f"future-use consent {consent_evidence_id}."
        )
        observation = LearningObservation(entry_version_id=entry_id, quote=heading)
        definition = _definition(
            draft, observation
        )  # Validate all native bounds before any effect.
        statement = (
            heading + "\nThis is a scoped local action, not standing policy or proven "
            "company-wide reliability.\n"
            + canonical_json(
                {
                    "provider_object_id": draft.provider_object_id,
                    "actor_object_id": str(trace.demonstrator_object_id),
                    "reviewed_definition": definition.model_dump(mode="json"),
                    "future_scope": draft.limits.scope,
                    "teaching_evidence_id": str(teaching_evidence_id),
                }
            )
        )
        sources = tuple(sorted({teaching_evidence_id, consent_evidence_id}, key=str))
        for evidence_id in sources:
            item = app.evidence.get(knowledge.tenant_id, evidence_id, knowledge)
            if item is None:
                raise PermissionError("Reviewed method source custody is unavailable")
            for identity in (trace.provider_object_id, trace.demonstrator_object_id):
                token = str(identity)
                offset = item.candidate.content.find(token)
                if offset < 0:
                    raise ValueError(
                        "Authenticated method evidence must name its native identities"
                    )
                app.objects.bind(
                    ContextualBindEvidenceRequest(
                        tenant_id=knowledge.tenant_id,
                        evidence_id=evidence_id,
                        mention=Mention(text=token, start=offset, end=offset + len(token)),
                        resolver_version="authenticated-reviewed-workflow-ids-v1",
                        principal=knowledge,
                        selected_object_ids=(identity,),
                        support_evidence_ids=(evidence_id,),
                        expected_registry_version=app.objects.object_registry_version(
                            knowledge.tenant_id
                        ),
                    ),
                    key + ":bind:" + str(evidence_id) + ":" + token,
                )
        context = app.retrieval.bootstrap(
            knowledge.tenant_id,
            knowledge,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(key + ":state"),
                trigger_evidence_id=consent_evidence_id,
                object_ids=(trace.provider_object_id,),
            ),
        )
        app.journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=knowledge.tenant_id,
                semantic_run_id=RunId(key + ":state"),
                principal=knowledge,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        company = app.objects.get(knowledge.tenant_id, trace.provider_object_id, knowledge)
        if company is None:
            raise PermissionError("Reviewed method company identity is unavailable")
        target = app.object_states.load(
            knowledge.tenant_id, knowledge, context.snapshot, (company.object_id,)
        ).targets[0]
        # Native reads can expose authorized support from another scope when this knowledge
        # principal has no own head yet. That historical view is not the writer's CAS head.
        head = (
            target.current
            if target.state_access_scope_digest == context.snapshot.access_scope_digest
            else None
        )
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension=key,
            entry_id=key,
            entry_version=1,
            entry_version_id=entry_id,
            statement=statement,
            basis_evidence_ids=sources,
            grounded_object_ids=tuple(sorted({company.object_id, trace.demonstrator_object_id})),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        existing = (
            next((item for item in head.active_entries if item.entry_version_id == entry_id), None)
            if head
            else None
        )
        if existing is not None:
            if existing.statement != statement or existing.basis_evidence_ids != sources:
                raise ValueError("Reviewed method command was reused with different source meaning")
        else:
            app.object_states.apply_effects(
                knowledge.tenant_id,
                RunId(key + ":state"),
                knowledge,
                (
                    make_object_local_state_entry_effect(
                        effect_ordinal=1,
                        object_id=company.object_id,
                        expected_object_version=company.object_version,
                        expected_state_version=head.state_version if head else 0,
                        expected_prior_effect_digest=head.effect_digest if head else None,
                        supporting_evidence_ids=sources,
                        grounded_object_ids=mutation.grounded_object_ids,
                        entry_mutations=(mutation,),
                        active_entry_version_ids=tuple(
                            sorted((*head.active_entry_version_ids, entry_id))
                        )
                        if head
                        else (entry_id,),
                        access_scope_digest=context.snapshot.access_scope_digest,
                        formation_context=ObjectLocalStateFormationContext(
                            turn_request_digest=hashlib.sha256(
                                consent.candidate.content.encode()
                            ).hexdigest(),
                            model_evidence_ids=sources,
                            trigger_evidence_ids=sources,
                        ),
                    ),
                ),
            )
        model = _ReviewedWorkflowLearning(draft, definition, observation, key + ":publish")
        # The formation snapshot precedes the new observed State. Learning needs its own
        # frozen read taken after publication; a FrozenClock fixture must not hide this boundary.
        learning_snapshot = app.retrieval.freeze_snapshot(
            knowledge.tenant_id, knowledge, RunId(key + ":learning-context")
        )
        learning = PostgresScientificLearningLoop(
            self.connect,
            cast(ScientificLearningModel, model),
            app.object_states,
            app.learning,
            app.investigations,
            clock=self.clock,
            retrieval=app.retrieval,
        )
        scope = "workflow_authoring:" + key
        result = learning.run_pass_with_tools(
            ScientificLearningFrontierRequest(
                tenant_id=knowledge.tenant_id,
                principal=knowledge,
                learning_run_id=RunId(key + ":learning"),
                learning_scope=scope,
                source_entry_version_ids=(entry_id,),
            ),
            ScientificLearningSeedRequest(
                tenant_id=knowledge.tenant_id,
                principal=knowledge,
                learning_scope=scope,
                snapshot=learning_snapshot,
                fallback_owner_object_id=trace.provider_object_id,
            ),
        )
        if result.status != "completed":
            raise ValueError("Native reviewed method Learning requires explicit recovery")
        writes = tuple(ref for outcome in result.outcomes for ref in outcome.capability_writes)
        if len(writes) != 1:
            raise ValueError("Native Learning must return one exact canonical method reference")
        record = learning.capabilities.get(knowledge, writes[0]).record
        if record.definition != definition or record.provider_object_id != trace.provider_object_id:
            raise ValueError("Native canonical method differs from its exact reviewed proposal")
        if execution is not None and execution.disclose_capability is not None:
            execution.disclose_capability(knowledge, principal, writes[0])
        return record
