"""A causal synthetic onboarding service; business measurements come from 100 actual cases."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import Field

from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep
from fyralis.execution.workflow_authoring import TrustedVerificationProfile, WorkflowDraft
from fyralis.foundation import AccessLabel, Clock, Contract, HandleKind, RunId
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    AuthorityBinding,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalNextAction,
    GoalNextAnswer,
    GoalNextQuestion,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment
from fyralis.semantic_loop.goal_outcomes import (
    GoalExpectationDraft,
    GoalOutcomeAnswer,
    GoalOutcomeLayer,
)
from fyralis.tools import (
    ToolBinding,
    ToolInvocation,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
)
from fyralis.tools.reconciliation import ConfirmedReadback, UnknownReadback
from tests.execution.test_modular_company_preparation import installed_company
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.goal_work_loop import WorldModel

READ = ToolRef(tool_id="synthetic.onboarding_policy", version=1)
UPDATE = ToolRef(tool_id="synthetic.onboarding_configure", version=1)
VERIFY = ToolRef(tool_id="synthetic.onboarding_verify", version=1)
TOKEN = "approved-onboarding-7c1a"


class Read(Contract):
    resource_id: str
    work_id: str


class Update(Read):
    instruction_token: str
    enterprise_queue: str | None = None
    handover_ready: bool = False


class Reading(Contract):
    done: bool
    enterprise_queue: str
    handover_ready: bool
    failed: int
    total: int
    failure_rate: int
    policy_evidence_id: str
    policy_text: str
    cohort_measured_at: datetime | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Time this operation independently executed the complete O001-O100 cohort.",
    )


@dataclass
class CausalWorld:
    path: Path
    runtime: object
    principal: object
    policy_id: object
    clock: Clock | None = None
    source_owner: object | None = None

    def config(self):
        return json.loads(self.path.read_text())

    healthy_queue = "blue"

    def measure(self):
        return self._measure_config(self.config())

    def _measure_config(self, cfg):
        # Fixed acceptance population: 18 enterprise and 82 standard onboarding requests.
        # Each enterprise request succeeds only through the actual configured approved queue.
        results = [
            cfg["enterprise_queue"] == self.healthy_queue if n < 18 else True for n in range(100)
        ]
        return sum(not value for value in results), len(results)

    def _published_original(self, source, item):
        head = self.runtime.evidence.head(self.principal.tenant_id, source, item)
        if head is None:
            return None
        original = self.runtime.evidence.get(
            self.principal.tenant_id, head.evidence_id, self.principal
        )
        if original is None:
            raise PermissionError("Published synthetic original is inaccessible")
        return original

    def reading(self, done=True):
        cfg = self.config()
        policy = self.runtime.evidence.get(self.principal.tenant_id, self.policy_id, self.principal)
        if policy is None:
            raise PermissionError("Original onboarding policy is inaccessible")
        failed, total = self._measure_config(cfg)
        return Reading(
            done=done,
            enterprise_queue=cfg["enterprise_queue"],
            handover_ready=cfg["handover_ready"],
            failed=failed,
            total=total,
            failure_rate=failed,
            policy_evidence_id=str(policy.evidence_id),
            policy_text=policy.candidate.content,
            cohort_measured_at=self.clock.now() if self.clock is not None else None,
        )

    def publish(self, clock):
        contents = self.path.read_bytes()
        failed, total = self._measure_config(json.loads(contents))
        state_hash = hashlib.sha256(contents).hexdigest()
        original = self._published_original("synthetic-onboarding-measurements", state_hash)
        if original is not None:
            return original
        observed = clock.now()
        original = commit_evidence(
            self.runtime.evidence,
            self.principal.tenant_id,
            source="synthetic-onboarding-measurements",
            item=state_hash,
            content=(
                f"Synthetic onboarding measurement: observed_at={observed.isoformat()}; "
                f"failure_rate={failed}; failed={failed}; total={total}; "
                f"fixed_cohort=O001-O100; state_sha256={state_hash}. "
                "Independently executed 100 onboarding acceptance cases."
                + (f" Company: {self.source_owner.canonical_name}." if self.source_owner else "")
            ),
        )
        if self.source_owner is not None:
            bind_objects(self.runtime.objects, original, (self.source_owner,), self.principal)
        return original


class CausalModel(WorldModel):
    def __init__(self):
        super().__init__()
        self.next_count = 0

    def install(self, seed, abilities):
        self.owner_id = seed.company.object_id
        self.tenant_id = seed.company.tenant_id

    def deliberate(self, request):
        self.requests.append(request)
        visible = [
            *request.context.visible_evidence,
            *(e for r in request.search_results for e in r.results.visible_evidence),
        ]
        source = next(
            e for e in visible if e.content.startswith("Synthetic onboarding measurement:")
        )
        failed = int(source.content.split("failure_rate=")[1].split(";")[0])
        achieved = failed < 2
        gap = recommendation = outcome = None
        if request.goal_outcome_context is not None:
            outcome = GoalOutcomeAnswer(
                execution_outcome="completed",
                execution_summary="Native configuration readback completed.",
                execution_basis=(source.handle,),
                immediate_effect=GoalOutcomeLayer(
                    status="supported",
                    summary="The local intervention was independently read back.",
                    basis_evidence=(source.handle,),
                ),
                parent_effect=GoalOutcomeLayer(
                    status="supported" if achieved else "not_supported",
                    summary=f"The 100-case failure rate is {failed}%.",
                    basis_evidence=(source.handle,),
                ),
                observation_sufficiency="Same fixed 100-case cohort.",
                concurrent_changes="No other writer in this isolated fixture.",
                disposition="settle",
                disposition_reason="Current independent cases determine parent benefit.",
            )
        elif request.goal_next_context is not None:
            self.next_count += 1
            if self.next_count == 1:
                owner = make_run_handle(
                    self.tenant_id, request.context.snapshot, HandleKind.OBJECT, str(self.owner_id)
                )
                item = GoalNextQuestion(
                    purpose="factual",
                    question="Which enterprise queue and instruction token are approved?",
                    rationale="The next intervention depends on the original policy.",
                    materiality="An incorrect queue leaves failures unchanged.",
                    resolution_need="Read the original scoped onboarding policy.",
                    focus_objects=(owner,),
                    basis_evidence=(source.handle,),
                    novelty_reason="This precise policy question has not been answered.",
                )
            else:
                item = GoalNextAction(
                    statement="Record onboarding handover readiness."
                    if self.next_count == 2
                    else "Correct the enterprise onboarding retry route.",
                    intended_effect="Make the approved local configuration current.",
                    rationale="Current independent tests identify the remaining failure.",
                    constraints="Synthetic local configuration; exact Bob approval required.",
                    subject_handles=(),
                    state_entry_version_ids=(),
                    capability_entry_version_ids=(),
                    basis_evidence=(source.handle,),
                    expectation=GoalExpectationDraft(
                        parent_effect="Onboarding failures fall below 2%.",
                        observation_basis="Re-run the independent 100-case cohort.",
                    ),
                )
            recommendation = GoalNextAnswer(status="ready", recommendation=item)
        elif request.allow_goal_gap:
            gap = GoalGapAnswerDetails(
                brief=GoalGapBrief(
                    title="Reduce onboarding failures",
                    position=f"{failed} of 100 fixed onboarding cases fail.",
                    basis_evidence=(source.handle,),
                ),
                achievement=GoalAchievementAssessment(
                    status="achieved" if achieved else "not_achieved",
                    rationale=f"Current independent failure rate is {failed}%; target is below 2%.",
                    basis_evidence=(source.handle,),
                ),
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=source.content, factual=True, citation_handles=(source.handle,)
                        ),
                    ),
                    coverage_statement="Causal fixture with scripted semantic choices.",
                    goal_gap=gap,
                    goal_next=recommendation,
                    goal_outcome=outcome,
                ),
            )
        )

    def propose(self, request):
        result = super().propose(request)
        draft = result.draft
        first = READ if isinstance(request.next_context, GoalNextQuestion) else UPDATE
        draft = draft.model_copy(
            update={
                "digest": "",
                "method": draft.method.model_copy(
                    update={
                        "steps": (
                            draft.method.steps[0].model_copy(update={"tools": (first,)}),
                            draft.method.steps[1].model_copy(update={"tools": (VERIFY,)}),
                        )
                    }
                ),
                "preparation": draft.preparation.model_copy(
                    update={
                        "checks": tuple(
                            c.model_copy(update={"tool": VERIFY}) for c in draft.preparation.checks
                        )
                    }
                ),
            }
        )
        return result.model_copy(
            update={"draft": WorkflowDraft.model_validate_json(draft.model_dump_json())}
        )

    def next(self, context):
        self.decisions.append(context)
        frame = context.frame
        bindings = frame.request.step_bindings
        if not frame.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason=frame.request.outcome,
                    steps=(
                        WorkPlanStep(
                            key=bindings[0].key,
                            action="Read policy or apply the admitted configuration.",
                            depends_on=(),
                        ),
                        WorkPlanStep(
                            key=bindings[1].key,
                            action="Verify actual configuration and cases.",
                            depends_on=(bindings[0].key,),
                        ),
                    ),
                    completion_keys=("done",),
                    unknowns=(),
                ),
            )
        if frame.messages and "Use a new command" in frame.messages[-1]:
            raise AssertionError(frame.messages[-1])
        first = bindings[0].tools[0]
        if not any(r.tool == first and r.status == "completed" for r in frame.results):
            args = {"resource_id": "company-files", "work_id": frame.request.command_id}
            if first == UPDATE:
                args.update(
                    instruction_token=TOKEN,
                    handover_ready=True,
                    enterprise_queue="blue" if "route" in frame.request.outcome else None,
                )
            return WorkDecision(
                kind="invoke",
                step_key=bindings[0].key,
                invocation=ToolInvocation(
                    command_id="apply", tool=first, arguments_json=canonical_json(args)
                ),
            )
        if not any(r.tool == VERIFY and r.status == "completed" for r in frame.results):
            return WorkDecision(
                kind="invoke",
                step_key=bindings[1].key,
                invocation=ToolInvocation(
                    command_id="check",
                    tool=VERIFY,
                    arguments_json=canonical_json(
                        {"resource_id": "company-files", "work_id": frame.request.command_id}
                    ),
                ),
            )
        return WorkDecision(
            kind="complete",
            evidence_commands=tuple(r.command_id for r in frame.results if r.tool == VERIFY),
        )


def install_causal_world(
    connect,
    tmp_path,
    tenant,
    instant,
    *,
    semantic_model=None,
    work_model=None,
    proposer=None,
    gate=None,
    provider_free=True,
    admit=None,
    browser_admission=False,
    verification_profiles=None,
    reopen=None,
):
    from fyralis.objects import ObjectKind

    model = CausalModel() if semantic_model is None else semantic_model
    proposer = model if proposer is None else proposer
    work_model = model if work_model is None else work_model
    policy = WorkflowAuthoringPolicy(
        policy_id="causal-world",
        version=1,
        provider_object_id="fixture",
        operators=(
            WorkflowOperator(
                principal_id="retrieval-test", actor_object_id="fixture", rights=("author",)
            ),
        ),
        tools=(READ, UPDATE, VERIFY),
        resource_ids=frozenset({"company-files"}),
        profiles=verification_profiles
        if verification_profiles is not None
        else (
            TrustedVerificationProfile(
                profile_id="synthetic-completion",
                tool=VERIFY,
                pointer="/done",
                semantics="Read local configuration and run the fixed 100-case cohort.",
            ),
        ),
        expires_at=instant + timedelta(hours=2),
    )
    runtime, host, p, _, seed, _upload = installed_company(
        connect,
        tmp_path,
        tenant,
        instant,
        ask_model=model,
        wrap_model=lambda _: work_model,
        workflow_authoring_model=proposer,
        workflow_authoring_policy=policy,
        goal_completion_scope="company-files",
        pursuit_gate=gate,
        pursuit_provider_free=provider_free,
        reopen=reopen["seed"] if reopen else None,
    )
    runtime.goal_declarations._authorizer = lambda principal, owner: (
        GoalDeclarationGrant(actor_object_id=seed.actor.object_id) if principal == p else None
    )
    runtime.goal_gaps._authorizer = runtime.goal_gaps._reader_authorizer = lambda principal, g: (
        principal == p
    )
    runtime.goal_next._authorizer = runtime.goal_next._inquiry_authorizer = (
        runtime.goal_outcomes._authorizer
    ) = lambda principal, g: principal == p
    runtime.decision_service._authorizer = lambda principal, g: principal == p
    original = (
        runtime.evidence.get(p.tenant_id, reopen["policy_id"], p)
        if reopen
        else commit_evidence(
            runtime.evidence,
            p.tenant_id,
            source="synthetic-onboarding-policy",
            item="approved-route",
            content=(
                "Approved onboarding instructions: enterprise requests use queue blue; "
                f"instruction_token={TOKEN}. A handover-only change does not fix routing. "
                "Bob must approve each exact configuration write. "
                "No company delivery or deployment."
                + (f" Company: {seed.company.canonical_name}." if browser_admission else "")
            ),
        )
    )
    path = tmp_path / "onboarding.json"
    if reopen is None:
        path.write_text(
            json.dumps({"enterprise_queue": "legacy", "handover_ready": False, "commands": {}})
        )
    world = CausalWorld(path, runtime, p, original.evidence_id)
    world.clock = host.clock
    if browser_admission:
        world.source_owner = seed.company
        bind_objects(runtime.objects, original, (seed.company,), p)

    def resources(ctx, args):
        return (
            ToolResource(
                connection_id=host.connection_id,
                resource_id=args.resource_id,
                role="target" if isinstance(args, Update) else "input",
                revision="1",
                label=AccessLabel(tenant_id=p.tenant_id),
            ),
        )

    def update(ctx, args):
        if args.instruction_token != TOKEN:
            raise ToolRejected(
                "wrong_instruction_token", "Read the original onboarding policy before writing."
            )
        cfg = world.config()
        if args.enterprise_queue is not None:
            cfg["enterprise_queue"] = args.enterprise_queue
        cfg["handover_ready"] = args.handover_ready
        cfg["commands"][ctx.command_id] = args.model_dump(mode="json")
        path.write_text(json.dumps(cfg))
        return world.reading()

    for binding in (
        ToolBinding(
            READ,
            "Read the original approved onboarding policy and current 100-case measurement.",
            "read",
            host.connection_id,
            Read,
            Reading,
            resources,
            lambda ctx, args: world.reading(),
        ),
        ToolBinding(
            UPDATE,
            "Write local onboarding config using the original token; requires exact Bob approval.",
            "write",
            host.connection_id,
            Update,
            Reading,
            resources,
            update,
            reconcile=lambda ctx, args: (
                ConfirmedReadback(world.reading())
                if world.config()["commands"].get(ctx.command_id) == args.model_dump(mode="json")
                else UnknownReadback()
            ),
        ),
        ToolBinding(
            VERIFY,
            "Read configuration and independently execute 100 onboarding cases.",
            "read",
            host.connection_id,
            Read,
            Reading,
            resources,
            lambda ctx, args: world.reading(),
        ),
    ):
        host.dispatcher.register(binding)
        host.bindings = (*host.bindings, binding)
    if reopen is None:
        host.grant_local_tools(p, (p,), valid_until=instant + timedelta(hours=2))
    goal = (
        runtime.goal_gaps.read_goal(p, reopen["goal_id"])
        if reopen
        else runtime.goal_declarations.create(
            p,
            CreateGoalRequest(
                command_id="onboarding-goal",
                owner_object_id=seed.company.object_id,
                desired_state="Reduce onboarding failures below 2% for fixed cohort O001-O100.",
            ),
        ).goal
    )
    from types import SimpleNamespace

    bob = (
        SimpleNamespace(object_id=reopen["bob_id"])
        if reopen
        else register_object(
            runtime.objects, p.tenant_id, "Bob", "causal-bob", kind=ObjectKind.PERSON
        )
    )
    if reopen is None:
        runtime.authority_bindings.write(
            p.tenant_id,
            p,
            runtime.retrieval.freeze_snapshot(p.tenant_id, p, RunId("causal-authority")),
            command_id="causal-bob",
            expected_version=0,
            binding=AuthorityBinding(
                binding_id="causal-bob",
                subject_object_id=bob.object_id,
                scope="approval",
                target_goal_ids=(goal.goal_id,),
                rationale="Bob approves exact synthetic configuration writes.",
                basis_evidence_ids=(seed.sources[0],),
            ),
        )
    host.goal_completion_approvals = {UPDATE.tool_id: "causal-bob"}
    service = host.goal_completion
    state = (
        None
        if browser_admission
        else (
            service.read_pursuit(p, reopen["pursuit_id"])
            if reopen
            else (
                service.start_pursuit(
                    p, "complete-onboarding", "Complete this goal.", goal.goal_id, goal.version_id
                )
                if admit is None
                else admit(runtime, host, p, goal, service)
            )
        )
    )
    if reopen is None:
        measurement = world.publish(host.clock)
        if state is not None:
            service.supply_pursuit_sources(
                p,
                state.pursuit_id,
                command_id="initial-measurement",
                evidence_ids=(measurement.evidence_id,),
            )
    return runtime, host, p, goal, service, state, world, bob, seed
