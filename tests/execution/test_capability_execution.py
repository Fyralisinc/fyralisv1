"""Native Learning publication → authorized execution binding, without a physical model."""

import pytest

from fyralis.app import compose_runtime
from fyralis.app.capability_execution import (
    CapabilityExecutionBinding,
    CapabilityExecutionService,
    StepTool,
)
from fyralis.execution import PostgresWorkStore, WorkDecision, WorkRunner, WorkService
from fyralis.foundation import AccessLabel, FrozenClock, RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import CapabilityReference
from fyralis.semantic_loop.scientific_learning import (
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from fyralis.tools import ToolResource
from tests.capabilities.test_inquiry_loop import COMPANY, ROLE, PlantLearning, observed
from tests.execution.test_demonstrations import NoCalls
from tests.execution.test_runner import Script, frame
from tests.retrieval.conftest import principal, register_object
from tests.tools.test_dispatch import NOW, REF, request, setup


def build_binding(connection_factory, tenant, instant):
    learning = PlantLearning()
    from tests.support.app_shared_identity_batch import CONFIG

    runtime = compose_runtime(
        connection_factory,
        NoCalls(),
        scientific_learning_model=learning,
        semantic_config=CONFIG,
        clock=FrozenClock(instant),
    )
    viewer = principal(tenant)
    owner = register_object(
        runtime.objects, tenant, "CementCo", "binding-owner", kind=ObjectKind.ORGANIZATION
    )
    actor = register_object(
        runtime.objects, tenant, "Maya", "binding-actor", kind=ObjectKind.PERSON
    )
    original, _ = observed(runtime, viewer, owner, COMPANY, "binding-company", (actor,))
    _, context = observed(runtime, viewer, actor, ROLE, "binding-role")
    result = runtime.scientific_learning_loop.run_pass_with_tools(
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            principal=viewer,
            learning_run_id=RunId("binding-learning"),
            learning_scope="company",
        ),
        ScientificLearningSeedRequest(
            tenant_id=tenant, principal=viewer, learning_scope="company", snapshot=context.snapshot
        ),
    )
    assert result.status == "completed"
    record = learning.record
    current = runtime.capabilities.current(viewer, record.capability_id)
    assert current.record == record
    dispatcher, state, _binding = setup()
    state["connection"] = state["connection"].model_copy(update={"tenant_id": tenant})
    state["grant"] = state["grant"].model_copy(
        update={"tenant_id": tenant, "principal_id": viewer.principal_id}
    )
    state["resources"] = (
        ToolResource(
            connection_id="jira",
            resource_id="F-1",
            role="input",
            label=AccessLabel(tenant_id=tenant),
        ),
    )
    # Binding qualification uses current native metadata; no second procedure definition is saved.
    work = WorkService(
        PostgresWorkStore(connection_factory),
        WorkRunner(
            dispatcher,
            Script(
                [WorkDecision(kind="invoke", invocation=request('{"resource_id":"F-1","count":2}'))]
            ),
            clock=FrozenClock(NOW),
        ),
        authorize=lambda p, r: True,
        authorize_input=lambda p, item: (
            runtime.capabilities.current(p, item.reference).record.version == int(item.version)
        ),
    )

    from fyralis.app.demonstrations import (
        DemoArtifact,
        DemonstrationImport,
        DemonstrationService,
        DemoStep,
    )
    from fyralis.app.goal_declarations import GoalDeclarationGrant

    demonstrations = DemonstrationService(
        connection_factory,
        retrieval=runtime.retrieval,
        evidence=runtime.evidence,
        authorize=lambda p, owner: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    demo_id = demonstrations.submit(
        viewer,
        DemonstrationImport(
            command_id="binding-demo",
            provider_object_id=owner.object_id,
            demonstrator_object_id=actor.object_id,
            scope="Reported stock confirmation before dispatch",
            raw_evidence_id=original.evidence_id,
            raw_payload_digest=original.stable_payload_digest,
            steps=(
                DemoStep(
                    key="confirm",
                    action="Confirm available stock before committing",
                    artifacts=(DemoArtifact(evidence_id=original.evidence_id, revision="r1"),),
                    rationale="Existing commitments reduce available stock",
                    meaning="observed_practice",
                ),
            ),
        ),
    )

    def read_demo(p, evidence_id):
        demonstrations.read(p, evidence_id)

    service = CapabilityExecutionService(
        connection_factory,
        capabilities=runtime.capabilities,
        work=work,
        tools=dispatcher,
        authorize=lambda p, b: True,
        read_demonstration=read_demo,
    )
    definition = CapabilityExecutionBinding(
        capability=CapabilityReference(capability_id=record.capability_id, version=record.version),
        version=1,
        step_tools=(StepTool(step_key=record.definition.steps[0].key, tool=REF),),
        demonstrations=(demo_id,),
    )
    work.authorize_input = service.authorize_input
    work.input_is_current = lambda p, i: i.kind != "capability" or service.input_is_current(p, i)
    service.publish(viewer, definition)
    service.publish(viewer, definition)
    assert service.read(viewer, definition.capability, 1) == definition
    return runtime, viewer, service, definition, work, state


def test_learning_owned_definition_binding_restart_currentness_and_retirement(
    connection_factory, tenant, instant
):
    runtime, viewer, service, definition, work, _state = build_binding(
        connection_factory, tenant, instant
    )
    with pytest.raises(ValueError, match="share one"):
        compose_runtime(connection_factory, NoCalls(), capability_execution=service)
    installed = compose_runtime(
        connection_factory, NoCalls(), work=work, capability_execution=service
    )
    assert installed.work is work and installed.capability_execution is service
    with pytest.raises(ValueError, match="one work installation"):
        compose_runtime(
            connection_factory,
            NoCalls(),
            work=work,
            work_factory=lambda evidence, capabilities: (work, None),
        )

    def install(evidence, capabilities):
        bound = CapabilityExecutionService(
            connection_factory,
            capabilities=capabilities,
            work=work,
            tools=work.runner.dispatcher,
            authorize=service.authorize,
            read_demonstration=service.read_demonstration,
        )
        work.authorize_input = bound.authorize_input
        work.inputs = bound.work_inputs
        return work, bound

    composed = compose_runtime(connection_factory, NoCalls(), work_factory=install)
    assert composed.capability_execution.capabilities is composed.capabilities
    assert composed.work is work
    record = runtime.capabilities.current(viewer, definition.capability.capability_id).record
    req = frame(
        command_id="bound-work",
        capability_id=record.capability_id,
        capability_version=record.version,
        execution_binding_version=1,
    ).request
    accepted = service.submit(viewer, definition.capability, 1, req)
    assert accepted.status == "queued" and accepted.inputs[0].reference == record.capability_id
    assert record.definition.name in accepted.inputs[0].content_json
    executed = work.tick(viewer, req.command_id)
    assert executed.results[0].status == "completed"
    assert executed.invocations and executed.inputs[0].kind == "capability"
    service.retire(viewer, definition)
    assert work.read(viewer, req.command_id) == executed
    assert service.authorize_input(viewer, executed.inputs[0])
    assert not service.input_is_current(viewer, executed.inputs[0])
    with pytest.raises(PermissionError):
        service.read(viewer, definition.capability, 1)
    with pytest.raises(ValueError):
        service.publish(viewer, definition)
