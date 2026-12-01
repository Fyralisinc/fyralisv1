"""Build/correct/qualify integer tools as ordinary Work; activation stays explicit."""

import json
from dataclasses import replace
from datetime import timedelta

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.generated_tools import (
    QUALIFY,
    IntegerQualificationCase,
    IntegerQualificationOutput,
    IntegerQualificationProfile,
    IntegerToolInstallation,
    integer_qualification_bindings,
)
from fyralis.execution import CapabilityBindingRef, WorkDecision, WorkPlan, WorkPlanStep
from fyralis.execution.contracts import InvocationInputReference
from fyralis.execution.workflow_authoring import TrustedVerificationProfile, WorkflowDraft
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectPublicationFence
from fyralis.tools import ToolGrant, ToolInvocation, ToolRef, canonical_json
from fyralis.tools.authority import PostgresToolAuthority
from fyralis.tools.wasm import WasmCandidate
from scripts.company_work_preview import LocalWorkConfig, ReviewedCompanyWork
from tests.execution.test_workflow_authoring_native import (
    execute_workflow_trial,
    native_gate_company,
)
from tests.support.modular_company_seed import NoSemanticCalls

WRITE = ToolRef(tool_id="artifact.write_text", version=1)
TARGET = ToolRef(tool_id="generated.compare_revisions", version=1)
GOOD = '(module (func (export "run") (param i64 i64) (result i64) local.get 0 local.get 1 i64.eq i64.extend_i32_u))'
BAD = '(module (func (export "run") (param i64 i64) (result i64) i64.const 1))'


def profile():
    return IntegerQualificationProfile(
        profile_id="revision-identity-v1",
        tool=TARGET,
        description="Compare exact integer revision tokens",
        cases=tuple(
            IntegerQualificationCase(values=values, expected=expected)
            for values, expected in (((3, 3), 1), ((3, 4), 0), ((-7, -7), 1))
        ),
    )


def candidate(source):
    return WasmCandidate(
        tool=TARGET, description="Compare exact integer revision tokens", source_wat=source, arity=2
    ).model_dump_json()


def draft(provider):
    scope = {"slot": "workspace"}
    return WorkflowDraft.model_validate_json(
        canonical_json(
            {
                "draft_id": "build-integer-tool",
                "name": "Build an integer revision comparator",
                "provider_object_id": provider,
                "outcome": {
                    "description": "Produce a candidate passing independent integer checks.",
                    "outputs": ["Qualified immutable integer candidate"],
                },
                "context": {
                    "applicability": ["One bounded integer-only operation."],
                    "sources": [{"reference": "native-build-request", "kind": "instruction"}],
                },
                "method": {
                    "steps": [
                        {
                            "key": "write",
                            "action": "Build and correct the candidate artifact.",
                            "tools": [WRITE.model_dump()],
                        },
                        {
                            "key": "qualify",
                            "action": "Check the candidate against independent cases.",
                            "tools": [QUALIFY.model_dump()],
                            "depends_on": ["write"],
                        },
                    ],
                    "rules": [
                        {
                            "key": "qualified",
                            "description": "Pass independent cases and confinement.",
                            "enforcement": "check",
                            "target": "qualified",
                            "explanation": "Only native qualification can establish this.",
                        }
                    ],
                },
                "checks": {
                    "coverage": [
                        {
                            "rule_key": "qualified",
                            "check_key": "qualified",
                            "profile_id": "independent-integer-v1",
                        }
                    ]
                },
                "limits": {
                    "scope": "Write one local candidate; no activation or grants.",
                    "effects": ["read", "write"],
                    "stop_conditions": ["Stop for unsupported code or missing qualification."],
                },
                "preparation": {
                    "slots": [
                        {"key": "workspace", "type": "reference", "reference_kind": "workspace"}
                    ],
                    "resources": [scope],
                    "checks": [
                        {
                            "key": "qualified",
                            "description": "Pass independent integer cases.",
                            "tool": QUALIFY.model_dump(),
                            "pointer": "/valid",
                            "expected": {"kind": "literal", "value": True},
                            "resources": [scope],
                        }
                    ],
                    "slot_arguments": [
                        {
                            "target_step": "write",
                            "target_tool": WRITE.model_dump(),
                            "argument_pointer": "/resource_id",
                            "source": {"kind": "slot", "slot": "workspace", "field": "native_id"},
                        },
                        {
                            "target_step": "write",
                            "target_tool": WRITE.model_dump(),
                            "argument_pointer": "/artifact_id",
                            "source": {"kind": "literal", "value": "revision-tool.json"},
                        },
                        {
                            "target_step": "write",
                            "target_tool": WRITE.model_dump(),
                            "argument_pointer": "/media_type",
                            "source": {"kind": "literal", "value": "application/json"},
                        },
                        {
                            "target_step": "qualify",
                            "target_tool": QUALIFY.model_dump(),
                            "argument_pointer": "/profile_id",
                            "source": {"kind": "literal", "value": profile().profile_id},
                        },
                    ],
                    "handoffs": [
                        {
                            "source_step": "write",
                            "target_step": "qualify",
                            "source_tool": WRITE.model_dump(),
                            "target_tool": QUALIFY.model_dump(),
                            "output_pointer": "/artifacts/0",
                            "argument_pointer": "/source",
                        }
                    ],
                },
            }
        )
    )


class BuildModel:
    def __init__(self):
        self.calls = []

    def next(self, ctx):
        self.calls.append(ctx.frame.model_calls)
        f = ctx.frame
        keys = {s.local_step_key: s.key for s in f.request.step_bindings}
        if not f.plan_history or f.plan_needs_revision:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=(f.plan_history[-1].version + 1 if f.plan_history else 1),
                    reason="Build, explicitly correct and independently qualify within the original agreement.",
                    steps=(
                        WorkPlanStep(key=keys["write"], action="Build the bounded candidate."),
                        WorkPlanStep(
                            key=keys["qualify"],
                            action="Run independent cases.",
                            depends_on=(keys["write"],),
                        ),
                    ),
                    completion_keys=("qualified",),
                ),
            )
        valid = [
            r
            for r in f.results
            if r.tool == QUALIFY
            and r.status == "completed"
            and r.command_id not in f.invalidated_commands
        ]
        if valid:
            return WorkDecision(kind="complete", evidence_commands=(valid[-1].command_id,))
        writers = [r for r in f.results if r.tool == WRITE and r.status == "completed"]
        rejected = [r for r in f.results if r.tool == QUALIFY and r.status == "rejected"]
        if not writers or (rejected and len(writers) == 1):
            revision = (
                json.loads(writers[-1].data_json)["artifacts"][0]["logical_revision"]
                if writers
                else None
            )
            return WorkDecision(
                kind="invoke",
                step_key=keys["write"],
                invocation=ToolInvocation(
                    command_id="candidate-" + str(len(writers)),
                    tool=WRITE,
                    arguments_json=canonical_json(
                        {
                            "resource_id": "company-files",
                            "artifact_id": "revision-tool.json",
                            "media_type": "application/json",
                            "text": candidate(GOOD if rejected else BAD),
                            "expected_revision": revision,
                        }
                    ),
                ),
            )
        return WorkDecision(
            kind="invoke",
            step_key=keys["qualify"],
            invocation=ToolInvocation(
                command_id="qualification-" + str(len(writers)),
                tool=QUALIFY,
                arguments_json=canonical_json({"source": None, "profile_id": profile().profile_id}),
            ),
            input_references=(
                InvocationInputReference(
                    source_command_id=writers[-1].command_id,
                    output_pointer="/artifacts/0",
                    target_pointer="/source",
                ),
            ),
        )


def test_native_build_correction_readback_explicit_activation_reuse_and_retirement(
    connection_factory, tmp_path, tenant, instant
):
    runtime, host, p, _model, seed, _upload = native_gate_company(
        connection_factory, tmp_path, tenant, instant
    )
    for binding in integer_qualification_bindings(host.connection_id, host.artifacts, (profile(),)):
        host.dispatcher.register(binding)
        host.bindings = (*host.bindings, binding)
    manager = PostgresToolAuthority(
        connection_factory,
        can_manage=lambda actor, t: actor == p and t == tenant,
        publication_fence=ObjectPublicationFence(),
    )
    manager.put_grant(
        p,
        ToolGrant(
            grant_id="qualify-integer",
            issuer_id=str(p.principal_id),
            tenant_id=tenant,
            principal_id=p.principal_id,
            tool=QUALIFY,
            connection_id=host.connection_id,
            connection_generation=1,
            effect="read",
            resource_ids=frozenset({"company-files"}),
            valid_until=instant + timedelta(hours=1),
        ),
        expected=None,
    )
    writer = host.dispatcher._bindings[WRITE]
    lost = {"done": False}

    def lose(ctx, args):
        result = writer.invoke(ctx, args)
        if not lost["done"]:
            lost["done"] = True
            raise TimeoutError("Candidate committed; confirmation lost")
        return result

    host.dispatcher._bindings[WRITE] = replace(writer, invoke=lose)
    recoveries = []

    def reconcile(work, actor, stopped):
        assert stopped.pending is not None and stopped.pending.tool == WRITE
        recovered = work.control(
            actor,
            stopped.request.command_id,
            command_id="recover-candidate",
            expected_version=stopped.version,
            kind="reconcile",
        )
        assert recovered.pending is None and recovered.results[-1].status == "completed"
        recoveries.append(recovered.results[-1].command_id)
        return work.control(
            actor,
            stopped.request.command_id,
            command_id="continue-build",
            expected_version=recovered.version,
            kind="resume",
        )

    result = execute_workflow_trial(
        host,
        p,
        draft(str(seed.company.object_id)),
        profiles=(
            TrustedVerificationProfile(
                profile_id="independent-integer-v1",
                tool=QUALIFY,
                pointer="/valid",
                semantics="Native contrasting integer fixtures and fuel/memory/import boundaries.",
            ),
        ),
        values={},
        command_id="native-build-integer",
        work_model=BuildModel(),
        on_attention=reconcile,
        kind="build_tool",
        max_ticks=10,
    )
    assert len(recoveries) == 1 and result.frame.status == "completed"
    completed = next(
        r for r in reversed(result.frame.results) if r.tool == QUALIFY and r.status == "completed"
    )
    qualified = IntegerQualificationOutput.model_validate_json(completed.data_json)
    source = qualified.source
    assert source.logical_revision == 2 and qualified.case_count == 3
    assert any(
        r.feedback and r.feedback.code == "candidate_not_qualified" for r in result.frame.results
    )
    assert TARGET not in {t.tool for t in host.dispatcher.discover(p)}
    native = runtime.evidence.get(tenant, seed.sources[0], p)
    start = native.candidate.content.index(seed.company.canonical_name)
    entry = IntegerToolInstallation(
        source=source, profile_id=profile().profile_id, resources=("company-files",)
    )
    config = LocalWorkConfig.model_validate_json(
        canonical_json(
            {
                "policy_id": "reviewed-integer",
                "policy_version": 1,
                "workspaces": [
                    {"resource_id": "company-files", "root": str(tmp_path / "workspace")}
                ],
                "tools": [TARGET.model_dump()],
                "bindings": [
                    CapabilityBindingRef(
                        capability_id=seed.records[0].capability_id,
                        capability_version=1,
                        binding_version=1,
                    ).model_dump()
                ],
                "integer_profiles": [profile().model_dump(mode="json")],
                "integer_tools": [entry.model_dump(mode="json")],
                "references": [
                    {
                        "key": "workspace",
                        "native_kind": "workspace",
                        "native_id": "company-files",
                        "canonical_id": str(seed.company.object_id),
                        "evidence_id": str(native.evidence_id),
                        "payload_digest": native.stable_payload_digest,
                        "mention": {
                            "text": seed.company.canonical_name,
                            "start": start,
                            "end": start + len(seed.company.canonical_name),
                        },
                    }
                ],
                "max_model_calls": 8,
                "max_tool_calls": 8,
                "deadline": (instant + timedelta(hours=1)).isoformat(),
            }
        )
    )
    policy = GoalHostPolicy(
        principal=p,
        actor_object_id=seed.actor.object_id,
        capability_provider_object_id=seed.company.object_id,
    )

    def reopen(selected):
        reviewed = ReviewedCompanyWork(
            connection_factory, selected, policy, model=BuildModel(), clock=FrozenClock(instant)
        )
        built = compose_runtime(
            connection_factory,
            NoSemanticCalls(),
            clock=FrozenClock(instant),
            company_work_installation=reviewed.installation,
        )
        reviewed.bind(built)
        return reviewed.installation

    # Native normal host construction and configured source reading, with no automatic grant.
    installed = reopen(config)
    assert TARGET not in {t.tool for t in installed.dispatcher.discover(p)}
    grant = ToolGrant(
        grant_id="explicit-generated-use",
        issuer_id=str(p.principal_id),
        tenant_id=tenant,
        principal_id=p.principal_id,
        tool=TARGET,
        connection_id=host.connection_id,
        connection_generation=1,
        effect="read",
        resource_ids=frozenset({"company-files"}),
        valid_until=instant + timedelta(hours=1),
    )
    manager.put_grant(p, grant, expected=None)
    call = ToolInvocation(
        command_id="independent-new-case",
        tool=TARGET,
        arguments_json='{"resource_id":"company-files","values":[99,99]}',
    )
    used = installed.dispatcher.invoke(p, call)
    assert used.status == "completed" and used.data_json == '{"value":1}'
    manager.put_grant(p, grant.model_copy(update={"revoked": True}), expected=grant)
    assert (
        installed.dispatcher.invoke(p, call.model_copy(update={"command_id": "withdrawn"})).status
        == "rejected"
    )
    manager.put_grant(p, grant, expected=grant.model_copy(update={"revoked": True}))
    assert (
        reopen(config)
        .dispatcher.invoke(
            p,
            call.model_copy(
                update={
                    "command_id": "new-case-two",
                    "arguments_json": '{"resource_id":"company-files","values":[99,100]}',
                }
            ),
        )
        .data_json
        == '{"value":0}'
    )
    retired = reopen(
        config.model_copy(update={"integer_tools": (entry.model_copy(update={"enabled": False}),)})
    )
    assert TARGET not in {t.tool for t in retired.dispatcher.discover(p)}
    assert retired.dispatcher.invoke(p, call).feedback.code == "tool_unavailable"
    retired.dispatcher.reauthorize(p, call, result=used)
