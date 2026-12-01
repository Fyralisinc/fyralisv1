"""Configured canonical gathering binding uses the common native Request origin."""

import json
from datetime import timedelta

from fyralis.app import GoalHostPolicy, StepTool, compose_runtime
from fyralis.app.capability_request_work import RequestWorkCommand
from fyralis.app.capability_requests import CapabilityReviewCommand
from fyralis.execution import (
    CompletionCheckTemplate,
    LiteralValue,
    PreparationFeedback,
    PreparationSlot,
    PreparationTemplate,
    ResourceSelector,
    SlotArgument,
    SlotValue,
    WorkDecision,
    WorkPlan,
    WorkPlanStep,
)
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.semantic_loop.capability_inquiries import (
    CapabilityHumanQuestion,
    CapabilityRequestAssessment,
)
from fyralis.semantic_loop.capability_operations import CreateCapabilityRequest
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryOutput, LearningSeedProposal
from fyralis.tools import ToolInvocation, ToolRef, canonical_json
from scripts.company_work_preview import LocalWorkConfig, ReviewedCompanyWork
from tests.execution.test_modular_company_preparation import (
    installed_company,
    run_until_wait_or_terminal,
)
from tests.support.modular_company_seed import NoSemanticCalls, SeedAbility
from tests.support.modular_company_workflows import _definition, default_seed_abilities
from tests.support.semantic_loop_native_learning_effect import capability_review

HEAD = ToolRef(tool_id="artifact.head", version=1)


class GatherModel:
    def __init__(self):
        self.calls = 0

    def next(self, context):
        self.calls += 1
        frame = context.frame
        step = frame.request.step_bindings[0]
        if not frame.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Gather an actual original; the business question stays open.",
                    steps=(
                        WorkPlanStep(
                            key=step.key, action="Read the current original source reference"
                        ),
                    ),
                    completion_keys=tuple(c.key for c in frame.request.checks),
                ),
            )
        if not frame.results:
            return WorkDecision(
                kind="invoke",
                step_key=step.key,
                invocation=ToolInvocation(
                    command_id="read-original",
                    tool=HEAD,
                    arguments_json=canonical_json(
                        {"resource_id": "company-files", "artifact_id": "original-response.txt"}
                    ),
                ),
            )
        return WorkDecision(kind="complete", evidence_commands=(frame.results[0].command_id,))


class GapReview:
    def __init__(self, actor):
        self.actor = actor

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="Which current original is missing for this request?",
                        why_useful="Gather source evidence without a commitment or acceptance.",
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
        need = request.capability_need
        source = next(
            e
            for t in q.current().trajectories
            for e in t.entries
            if e.entry_version_id == "modular:supplier:1"
        )
        role = next(
            e
            for t in q.current().trajectories
            for e in t.entries
            if e.entry_version_id == "modular:role:1"
        )
        observation = LearningObservation(
            entry_version_id=source.entry_version_id, quote=source.statement
        )
        routing = LearningObservation(entry_version_id=role.entry_version_id, quote=role.statement)
        q.explain("The current original is missing; the named preparer can supply it.")
        effect = {
            "decision": "investigation",
            "reason": "Obtain a current original first.",
            "observations": [observation.model_dump(mode="json")],
            "next_needed": "A current original source for this requested report.",
            "related_entry_version_ids": [],
            "novelty_reason": "This request needs its own source.",
            "capability_review": capability_review(q.current()).model_dump(mode="json"),
            "request_assessment": CapabilityRequestAssessment(
                capability=need.capability,
                status="unknown",
                summary="Original source missing.",
                missing_conditions=("Current original response",),
                observations=(observation,),
            ).model_dump(mode="json"),
            "human_question": CapabilityHumanQuestion(
                question="Supply the current original response.",
                condition="Current original response",
                recipient_object_id=self.actor,
                routing_reason="The attributed company preparer handles these artifacts.",
                value={
                    "expected_understanding": "The current original response for the specifically requested report.",
                    "why_it_matters": "Establish what this report actually supports before preparing requested work.",
                    "why_ask_now": "The preparer holds the requested source and available records do not contain it.",
                },
                routing_observations=(routing,),
            ).model_dump(mode="json"),
        }
        effect["request_assessment"].pop("capability")
        if q.current().capability_writes:
            effect.pop("capability_review")
        output, issues = decode_learning_effect({"result": effect}, q.current())
        assert not issues, issues
        receipt = q.submit(output)
        if receipt["status"] == "needs_inquiry_review":
            q.lookup_investigations(
                {"question": ids[0], "resolution_need": "Current original response"}
            )
            receipt = q.submit(output)
        assert receipt["status"] == "accepted", receipt


def test_reviewed_gathering_binding_corrects_native_terms_and_completes_without_commitment(
    connection_factory, tmp_path, tenant, instant
):
    template = PreparationTemplate(
        slots=(
            PreparationSlot(key="workspace", type="reference", reference_kind="workspace"),
            *(
                PreparationSlot(key=k, type="string")
                for k in ("recipient", "question", "condition")
            ),
        ),
        resources=(ResourceSelector(slot="workspace"),),
        checks=(
            CompletionCheckTemplate(
                key="original",
                description="Actual current original reference",
                tool=HEAD,
                pointer="/processing_complete",
                expected=LiteralValue(value=True),
                resources=(ResourceSelector(slot="workspace"),),
            ),
        ),
        slot_arguments=(
            SlotArgument(
                target_step="original",
                target_tool=HEAD,
                argument_pointer="/resource_id",
                source=SlotValue(slot="workspace", field="native_id"),
            ),
            SlotArgument(
                target_step="original",
                target_tool=HEAD,
                argument_pointer="/artifact_id",
                source=LiteralValue(value="original-response.txt"),
            ),
        ),
    )
    gather = SeedAbility(
        "gather",
        _definition(
            "Gather an original source",
            "Gather current source custody",
            (
                (
                    "original",
                    "Read the existing original; do not answer or commit the request",
                    HEAD,
                ),
            ),
        ),
        template,
        (StepTool(step_key="original", tool=HEAD),),
        "The preparer gathers original-response.txt as a source reference. A source read "
        "does not answer the company question, commit delivery or accept fulfillment.",
    )
    old, host, p, _, seeded, upload = installed_company(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        abilities=(default_seed_abilities()[0], gather),
    )
    source = old.evidence.get(tenant, seeded.sources[1], p)
    start = source.candidate.content.index(seeded.company.canonical_name)

    def ref(binding):
        return {
            "capability_id": binding.capability.capability_id,
            "capability_version": binding.capability.version,
            "binding_version": binding.version,
        }

    config = LocalWorkConfig.model_validate_json(
        json.dumps(
            {
                "policy_id": "configured-native-gap",
                "policy_version": 1,
                "workspaces": [
                    {"resource_id": "company-files", "root": str(tmp_path / "workspace")}
                ],
                "tools": [HEAD.model_dump(mode="json")],
                "bindings": [ref(b) for b in seeded.bindings],
                "gap_binding": ref(seeded.bindings[1]),
                "references": [
                    {
                        "key": "workspace",
                        "native_kind": "workspace",
                        "native_id": "company-files",
                        "canonical_id": str(seeded.company.object_id),
                        "evidence_id": str(source.evidence_id),
                        "payload_digest": source.stable_payload_digest,
                        "mention": {
                            "text": seeded.company.canonical_name,
                            "start": start,
                            "end": start + len(seeded.company.canonical_name),
                        },
                    }
                ],
                "max_model_calls": 6,
                "max_tool_calls": 3,
                "deadline": (instant + timedelta(hours=2)).isoformat(),
            }
        )
    )
    policy = GoalHostPolicy(
        principal=p,
        actor_object_id=seeded.actor.object_id,
        capability_provider_object_id=seeded.company.object_id,
        capability_roles=frozenset({"request", "plan"}),
    )
    model = GatherModel()
    reviewed = ReviewedCompanyWork(connection_factory, config, policy, model, clock=host.clock)
    runtime = compose_runtime(
        connection_factory,
        NoSemanticCalls(),
        clock=host.clock,
        scientific_learning_model=GapReview(seeded.actor.object_id),
        capability_operation_authorizer=policy.capability_operation_authorizer,
        company_work_installation=reviewed.installation,
        demonstration_authorizer=reviewed.demonstration_authorizer,
    )
    reviewed.bind(runtime)
    request = runtime.capability_requests.create(
        p,
        CreateCapabilityRequest.model_validate_json(
            json.dumps(
                {
                    "command_id": "source-required-request",
                    "terms": {
                        "capability": seeded.bindings[0].capability.model_dump(mode="json"),
                        "provider_object_id": str(seeded.company.object_id),
                        "outcome": seeded.records[0].definition.outcome,
                        "quantity": "1",
                        "unit": "report",
                        "destination": "Company files",
                        "specification": "Use the current original; delivery remains uncommitted.",
                        "deliver_by": (instant + timedelta(days=1)).isoformat(),
                        "acceptance_criteria": ["Current original response"],
                    },
                }
            )
        ),
    ).request
    request = runtime.capability_requests.assess(
        p,
        request.request_id,
        CapabilityReviewCommand(
            command_id="review-source-required", expected_version=request.version
        ),
    ).request
    assert request.status == "needs_information" and request.assessment.human_question is not None
    upload(
        "original-response.txt",
        b"An original was supplied; business facts remain unconfirmed.",
        "text/plain",
    )
    command = RequestWorkCommand(
        command_id="native-gap",
        expected_version=request.version,
        purpose="gap",
        values={"workspace": "company-files", "question": "Replace the question"},
    )
    rejected = runtime.capability_request_work.launch(p, request.request_id, command)
    assert isinstance(rejected, PreparationFeedback) and rejected.status == "denied"
    assert rejected.slot == "question" and model.calls == 0
    corrected = command.model_copy(
        update={"command_id": "corrected-native-gap", "values": {"workspace": "company-files"}}
    )
    frame = runtime.capability_request_work.launch(p, request.request_id, corrected)
    assert frame.request.capability_id is None and frame.request.preparation_version == 1
    assert {s.capability_id for s in frame.request.step_bindings} == {
        seeded.records[1].capability_id
    }
    done = run_until_wait_or_terminal(reviewed.installation, p, frame.request.command_id)
    assert done.status == "completed" and done.model_calls == model.calls == 3
    original = json.loads(done.results[0].data_json)["artifacts"][0]
    assert original["artifact_id"] == "original-response.txt" and original["evidence_id"]
    assert runtime.capability_request_work.launch(p, request.request_id, corrected) == done
    assert model.calls == 3
    current = runtime.capability_requests.get(p, request.request_id)
    assert current.status == "needs_information" and current.commitment is None
