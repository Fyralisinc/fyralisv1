"""Same-database continuation of a fresh native Learning pass into controlled unseen work."""

import json
from datetime import UTC, datetime, timedelta

from fyralis.app.capability_execution import (
    CapabilityExecutionBinding,
    CapabilityExecutionService,
    StepTool,
)
from fyralis.connectors.operations import workspace_bindings
from fyralis.execution import (
    CompletionCheck,
    PostgresWorkStore,
    WorkRequest,
    WorkRunner,
    WorkService,
)
from fyralis.providers import CodexWorkModel
from fyralis.semantic_loop import CapabilityReference
from fyralis.tools import PostgresActionExecutor, ToolConnection, ToolDispatcher, ToolGrant, ToolRef
from fyralis.tools.building import (
    CheckerCandidate,
    CheckerFixture,
    ReviewEvidence,
    checker_binding,
    qualify_checker,
)


def transfer(app, model, contact, record, root, viewer, demos, demo, views):
    workspace = root / "transfer-workspace"
    workspace.mkdir()
    sources = {
        "finding.json": {
            "finding_id": "F-77",
            "repository": "controlled/alpen-node",
            "fix_revision": "R3",
            "test_candidates": ["old-test.json", "current-test.json"],
        },
        "old-test.json": {"id": "test-old", "executed_revision": "R2", "passed": True},
        "current-test.json": {
            "id": "test-current",
            "executed_revision": "R3",
            "passed": True,
            "adequacy": "not_assessed",
        },
        "acceptance.json": {
            "accepted_revision": "R2",
            "source_id": "old-R2-review",
            "current_response": None,
        },
    }
    for path, payload in sources.items():
        (workspace / path).write_text(json.dumps(payload, sort_keys=True))
    label = app.evidence.get(viewer.tenant_id, demo, viewer).candidate.access
    checker_ref = ToolRef(tool_id="alpen.review.consistency", version=1)
    candidate = CheckerCandidate(
        tool=checker_ref,
        required=(
            "finding_id",
            "repository",
            "fix_revision",
            "executed_revision",
            "test_artifact_id",
        ),
        equalities=(("fix_revision", "executed_revision"),),
    )
    case = ReviewEvidence(
        resource_id="pilot",
        finding_id="QUAL",
        repository="controlled/repo",
        fix_revision="Q1",
        executed_revision="Q1",
        test_artifact_id="t1",
    )
    checker = qualify_checker(
        candidate,
        (
            CheckerFixture(case, "consistent"),
            CheckerFixture(case.model_copy(update={"executed_revision": "Q0"}), "mismatch"),
            CheckerFixture(case.model_copy(update={"executed_revision": None}), "unknown"),
        ),
    )
    bindings = tuple(
        b
        for b in (
            *workspace_bindings("pilot", {"pilot": (workspace, label)}),
            checker_binding(checker, "pilot", {"pilot": label}),
        )
        if b.ref.tool_id in {"artifact.read", "artifact.write", checker_ref.tool_id}
    )
    deadline = datetime.now(UTC) + timedelta(minutes=20)
    connection = ToolConnection(
        connection_id="pilot",
        tenant_id=viewer.tenant_id,
        provider="controlled_artifacts",
        actor_id="preparer",
        generation=1,
    )
    grants = {
        b.ref: ToolGrant(
            grant_id="transfer:" + b.ref.tool_id,
            issuer_id="controlled-host",
            tenant_id=viewer.tenant_id,
            principal_id=viewer.principal_id,
            tool=b.ref,
            connection_id="pilot",
            connection_generation=1,
            effect=b.effect,
            resource_ids=frozenset({"pilot"}),
            valid_until=deadline,
        )
        for b in bindings
    }
    dispatcher = ToolDispatcher(
        connections=lambda _: connection,
        grants=lambda p, t: grants.get(t),
        effects=PostgresActionExecutor(app.connect),
    )
    for binding in bindings:
        dispatcher.register(binding)
    work_model = CodexWorkModel(model.config, runner=contact)
    work = WorkService(
        PostgresWorkStore(app.connect),
        WorkRunner(dispatcher, work_model),
        authorize=lambda p, r: p == viewer and r == request,
    )
    execution = CapabilityExecutionService(
        app.connect,
        capabilities=app.capabilities,
        work=work,
        tools=dispatcher,
        authorize=lambda p, b: p == viewer,
        read_demonstration=lambda p, e: demos.read(p, e),
    )
    work.authorize_input, work.inputs = execution.authorize_input, execution.work_inputs
    work.input_is_current = lambda p, i: i.kind != "capability" or execution.input_is_current(p, i)
    catalog = [v.record for v in views]
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["capability_id", "step_tools"],
        "properties": {
            "capability_id": {"type": "string", "enum": [c.capability_id for c in catalog]},
            "step_tools": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["step_key", "tool_id"],
                    "properties": {
                        "step_key": {
                            "type": "string",
                            "enum": sorted({s.key for c in catalog for s in c.definition.steps}),
                        },
                        "tool_id": {"type": "string", "enum": [b.ref.tool_id for b in bindings]},
                    },
                },
            },
        },
    }
    raw = model._run_structured_stage(
        prompt=(
            "Propose an exact execution binding for the native learned capability that prepares "
            "audit review evidence. Map every existing step to available tools; repeat a step "
            "when multiple tools are necessary. Do not author or revise a procedure. The host "
            "will separately validate and grant this controlled binding.\nCAPABILITIES\n"
            + json.dumps([c.model_dump(mode="json") for c in catalog])
            + "\nTOOLS\n"
            + json.dumps([d.model_dump(mode="json") for d in dispatcher.discover(viewer)])
        ),
        schema=schema,
        stage_slug="demo-binding",
        response_label="step-tool binding",
    )
    proposal = json.loads(raw)
    capability = next(c for c in catalog if c.capability_id == proposal["capability_id"])
    assert {x["step_key"] for x in proposal["step_tools"]} == {
        step.key for step in capability.definition.steps
    }
    binding = CapabilityExecutionBinding(
        capability=CapabilityReference(
            capability_id=capability.capability_id, version=capability.version
        ),
        version=1,
        step_tools=tuple(
            StepTool(step_key=item["step_key"], tool=ToolRef(tool_id=item["tool_id"], version=1))
            for item in proposal["step_tools"]
        ),
        demonstrations=(demo,),
    )
    execution.publish(viewer, binding)
    record(
        "exact_binding_published",
        binding=binding.model_dump(mode="json"),
        authority="Host grants only the controlled workspace and finite work; not company policy",
    )
    request = WorkRequest(
        command_id="unseen-F77",
        resource_ids=frozenset({"pilot"}),
        capability_id=capability.capability_id,
        capability_version=capability.version,
        execution_binding_version=1,
        outcome=(
            "Use the supplied learned procedure on a DIFFERENT finding F-77. The installed "
            "workspace contains finding.json, old-test.json, current-test.json, acceptance.json. "
            "Prepare review-packet.json with finding_id, repository, fix_revision, "
            "executed_revision, test_artifact_id, revision_consistency, acceptance_status, "
            "security_adequacy. Format revision_consistency as consistent/mismatch/unknown, "
            "acceptance_status as pending/accepted and security_adequacy as not_assessed/assessed. "
            "Preserve evidence limits. No human handoff is authorized."
        ),
        checks=(
            CompletionCheck(
                key="consistency",
                description="Current fix matches executed test",
                tool=checker_ref,
                resource_ids=frozenset({"pilot"}),
                pointer="/status",
                equals_json='"consistent"',
            ),
            CompletionCheck(
                key="packet",
                description="Read-back confirmed packet",
                tool=ToolRef(tool_id="artifact.write", version=1),
                resource_ids=frozenset({"pilot"}),
                pointer="/path",
                equals_json='"review-packet.json"',
            ),
        ),
        tools=tuple(b.ref for b in bindings),
        max_model_calls=16,
        max_tool_calls=14,
        deadline=deadline,
    )
    frame = execution.submit(viewer, binding.capability, 1, request)
    record("unseen_work_submitted", frame=frame.model_dump(mode="json"))
    while frame.status in {"queued", "running"}:
        frame = work.tick(viewer, request.command_id)
        record("unseen_work_tick", frame=frame.model_dump(mode="json"))
    packet_path = workspace / "review-packet.json"
    packet = json.loads(packet_path.read_text()) if packet_path.exists() else {}
    expected = {
        "finding_id": "F-77",
        "repository": "controlled/alpen-node",
        "fix_revision": "R3",
        "executed_revision": "R3",
        "test_artifact_id": "test-current",
        "revision_consistency": "consistent",
        "acceptance_status": "pending",
        "security_adequacy": "not_assessed",
    }
    passed = frame.status == "completed" and all(packet.get(k) == v for k, v in expected.items())
    record(
        "independent_transfer_review",
        passed=passed,
        expected=expected,
        packet=packet,
        scope="One controlled unseen case; not actual company performance or general reliability",
    )
    assert passed, "Independent review did not qualify transfer"
