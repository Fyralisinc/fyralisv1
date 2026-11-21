"""Maintained captured requester program and full-host synthetic reconstruction."""

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import psycopg

from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep
from fyralis.execution.preparation_contracts import LiteralValue
from fyralis.execution.workflow_authoring import TrustedVerificationProfile, WorkflowDraft
from fyralis.foundation import EvidenceId, ObjectId, TenantId
from fyralis.objects import Object
from fyralis.product.conversation import ProductConversation
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import ToolInvocation, canonical_json
from tests.execution.test_conversation_controls import Feedback, values
from tests.support import goal_work_causal as causal
from tests.support import goal_work_incident as incident

READ, UPDATE, VERIFY = causal.READ, causal.UPDATE, causal.VERIFY


def profiles():
    companions = ("s3-handover-retained", "s3-complete-cohort")
    return (
        TrustedVerificationProfile(
            profile_id="synthetic-completion",
            tool=VERIFY,
            pointer="/done",
            semantics="Execute the independently fixed 100-case cohort.",
            required_profiles=companions,
        ),
        *(
            TrustedVerificationProfile(
                profile_id="s3-queue-" + queue,
                tool=VERIFY,
                pointer="/enterprise_queue",
                expected=LiteralValue(value=queue),
                semantics="Independent readback of the configured queue.",
                required_profiles=("synthetic-completion", *companions),
            )
            for queue in ("blue", "copper")
        ),
        TrustedVerificationProfile(
            profile_id="s3-handover-retained",
            tool=VERIFY,
            pointer="/handover_ready",
            expected=LiteralValue(value=False),
            semantics="Independent readback preserves handover_ready=false.",
        ),
        TrustedVerificationProfile(
            profile_id="s3-complete-cohort",
            tool=VERIFY,
            pointer="/total",
            expected=LiteralValue(value=100),
            semantics="Independent execution retains all 100 cases.",
        ),
    )


class Controller(incident.NativeController):
    def __init__(self, *, requester=True):
        super().__init__()
        self.requester = requester

    def deliberate(self, request):
        if request.goal_next_context is not None:
            visible = [
                *request.context.visible_evidence,
                *(e for r in request.search_results for e in r.results.visible_evidence),
            ]
            self.next_count = int(any("queue blue is unavailable" in e.content for e in visible))
        return super().deliberate(request)

    def propose(self, request):
        queue = "copper" if "copper" in request.instruction else "blue"
        raw = json.loads(
            Path(__file__)
            .with_name("goal_work_requester_draft.json")
            .read_text()
            .replace("copper", queue)
        )
        raw.update(
            digest="", draft_id=request.draft_id, provider_object_id=request.provider_object_id
        )
        raw["outcome"]["description"] = request.instruction
        example = next(
            e for e in request.examples if e.content.startswith("Synthetic onboarding measurement:")
        )
        for source in raw["context"]["sources"]:
            if source["kind"] == "example":
                source.update(
                    reference=example.reference, revision=example.revision, passage=example.content
                )
            else:
                source["reference"] = request.draft_id
                if source["kind"] == "instruction":
                    source["passage"] = request.instruction
        if queue == "blue" or not self.requester:
            for rule in raw["method"]["rules"]:
                if rule["enforcement"] == "human_decision":
                    rule.update(
                        enforcement="argument",
                        target="configure:/instruction_token",
                        description="Read current policy and configuration before configuring.",
                        explanation=(
                            "The native predecessor read supplies the current instruction token."
                        ),
                    )
                    rule.pop("decision", None)
            raw["preparation"]["decision_requirements"] = []
            raw["context"]["required_roles"] = [
                r for r in raw["context"]["required_roles"] if not r.lower().startswith("requester")
            ]
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=WorkflowDraft.model_validate_json(canonical_json(raw)),
            explanation=(
                "Replay the captured admitted program; reissue only current native custody."
            ),
            values={"workspace": "company-files"},
        )

    def next(self, context):
        self.decisions.append(context)
        frame = context.frame
        bindings = frame.request.step_bindings
        if not frame.plan_history or frame.plan_needs_revision:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=len(frame.plan_history) + 1,
                    reason=frame.request.outcome,
                    steps=tuple(
                        WorkPlanStep(
                            key=b.key,
                            action="Execute the reviewed " + b.key,
                            depends_on=(bindings[i - 1].key,) if i else (),
                        )
                        for i, b in enumerate(bindings)
                    ),
                    completion_keys=tuple(check.key for check in frame.request.checks),
                    unknowns=(),
                ),
            )
        for binding in bindings:
            tool = binding.tools[0]
            if any(r.tool == tool and r.status == "completed" for r in frame.results):
                continue
            args = {"resource_id": "company-files", "work_id": frame.request.command_id}
            if tool == UPDATE:
                args.update(
                    enterprise_queue="copper" if "copper" in frame.request.outcome else "blue",
                    handover_ready=False,
                    instruction_token=causal.TOKEN,
                )
            return WorkDecision(
                kind="invoke",
                step_key=binding.key,
                invocation=ToolInvocation(
                    command_id="execute-" + binding.key,
                    tool=tool,
                    arguments_json=canonical_json(args),
                ),
            )
        return WorkDecision(
            kind="complete",
            evidence_commands=tuple(
                r.command_id for r in frame.results if r.tool == VERIFY and r.status == "completed"
            ),
        )


def install(
    connect,
    root,
    tenant,
    instant,
    *,
    requester=True,
    paired_healthy=False,
    reopen=None,
    controller=None,
):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    model = controller if controller is not None else Controller(requester=requester)
    return incident.install(
        connect,
        root,
        tenant,
        instant,
        paired_healthy=paired_healthy,
        semantic_model=model,
        work_model=model,
        proposer=model,
        provider_free=True,
        verification_profiles=profiles(),
        reopen=reopen,
    )


def participant(env):
    _, host, p, _, _service, *_ = env
    chat = ProductConversation(
        Feedback(), owners=frozenset(), goal_reader=lambda *a: None, work=host.work
    )

    def answer(kind, item):
        if kind == "company_decision":
            return None  # Retain the fixture's independently authorized exact Bob route.
        if kind == "requester_decision":
            target = chat.reply_target(p, work_id=item.request.command_id)
            text = "Reply to work " + item.request.command_id + ": I approve this exact change."
            interpretation = MessageInterpretation(
                work_control="reply",
                work_id=item.request.command_id,
                work_passage=text,
                work_decision_choice="approve",
            )
        elif kind == "clarification":
            target = chat.reply_target(p, work_id=item.request.command_id)
            text = "Reply to work " + item.request.command_id + ": The reviewer is Mina."
            interpretation = MessageInterpretation(
                work_control="reply", work_id=item.request.command_id, work_passage=text
            )
        elif kind == "goal_reply":
            target, text = item, "Use company-files."
            interpretation = MessageInterpretation(
                goal_reply={"pursuit_id": item.record_id, "passage": text}
            )
        else:
            return False
        request, result = values(
            text, interpretation, principal=p, command="participant:" + str(target.version)
        )
        request = request.model_copy(update={"message_reply_target": target})
        result = chat.apply(request, result)
        assert "work" in result or "goal_pursuit" in result, result
        return True

    return answer


def save_installation(env, path):
    _, host, p, goal, _, initial, world, bob, seed = env
    with host.connect() as c:
        dsn = c.info.dsn
    path.write_text(
        json.dumps(
            {
                "dsn": dsn,
                "root": str(world.path.parent),
                "tenant": str(p.tenant_id),
                "instant": host.clock.now().isoformat(),
                "goal_id": goal.goal_id,
                "pursuit_id": initial.pursuit_id,
                "policy_id": str(world.policy_id),
                "bob_id": str(bob.object_id),
                "seed": {
                    "company": seed.company.model_dump(mode="json"),
                    "actor": seed.actor.model_dump(mode="json"),
                    "sources": list(map(str, seed.sources)),
                },
            },
            indent=2,
        )
    )
    path.chmod(0o600)


def restore(path):
    data = json.loads(path.read_text())
    data["seed"] = SimpleNamespace(
        company=Object.model_validate_json(canonical_json(data["seed"]["company"])),
        actor=Object.model_validate_json(canonical_json(data["seed"]["actor"])),
        sources=tuple(EvidenceId(s) for s in data["seed"]["sources"]),
    )
    data["policy_id"], data["bob_id"] = EvidenceId(data["policy_id"]), ObjectId(data["bob_id"])
    return install(
        lambda: psycopg.connect(data["dsn"]),
        Path(data["root"]),
        TenantId(data["tenant"]),
        datetime.fromisoformat(data["instant"]),
        reopen=data,
    )
