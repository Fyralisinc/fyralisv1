"""Maintained S3 world: completed Work can leave the Goal unmet.

The production coordinator, authoring, approvals, executor and shared trial driver
are unchanged. Only the synthetic service and its independent acceptance oracle differ.
"""

import hashlib
import json
from dataclasses import replace
from unittest.mock import patch

from fyralis.semantic_loop import GoalNextAction
from fyralis.tools import ToolBinding, ToolRejected, canonical_json
from tests.retrieval.conftest import commit_evidence
from tests.support import goal_work_causal as causal

READ, UPDATE, VERIFY = causal.READ, causal.UPDATE, causal.VERIFY


class IncidentWorld(causal.CausalWorld):
    host = service = initial = None
    incident_id = None
    paired_healthy = False

    @property
    def journal(self):
        return self.path.with_name("effect-journal.jsonl")

    def effects(self):
        return (
            [json.loads(line) for line in self.journal.read_text().splitlines()]
            if self.journal.exists()
            else []
        )

    def measure(self):
        healthy = "blue" if self.paired_healthy else "copper"
        cfg = self.config()
        results = [cfg["enterprise_queue"] == healthy if n < 18 else True for n in range(100)]
        return sum(not result for result in results), len(results)

    def publish(self, clock):
        # The event is tied to native completed Work, never to a model turn/count.
        if self.config()["commands"] and self.incident_id is None and not self.paired_healthy:
            assert self.host is not None
            state = self.service.read_pursuit(self.principal, self.initial.pursuit_id)
            frame = self.host.work.read(self.principal, state.work_id)
            assert state.phase == "observe" and frame.status == "completed"
            assert any(
                result.tool == UPDATE and result.status == "completed" for result in frame.results
            )
            assert self.measure() == (18, 100)
            incident = self._published_original("synthetic-onboarding-incident", "blue-unavailable")
            observed = clock.now()
            if incident is None:
                incident = commit_evidence(
                    self.runtime.evidence,
                    self.principal.tenant_id,
                    source="synthetic-onboarding-incident",
                    item="blue-unavailable",
                    source_created_at=observed,
                    source_updated_at=observed,
                    content=(
                        f"Original synthetic operator observation at {observed.isoformat()}: "
                        "queue blue is unavailable. The completed configuration write succeeded, "
                        "but enterprise onboarding requests still fail. Current approved temporary "
                        "route is queue copper. Retain the fixed cohort O001-O100 "
                        "and handover_ready=false. "
                        f"instruction_token={causal.TOKEN}. Bob must approve each exact new write. "
                        "This incident supersedes the original blue routing instruction "
                        "for future writes. "
                        "No company delivery or deployment."
                    ),
                )
            self.incident_id = self.policy_id = incident.evidence_id
        failed, total = self.measure()
        state_hash = hashlib.sha256(self.path.read_bytes()).hexdigest()
        diagnostic = ""
        if self.incident_id is not None:
            diagnostic = (
                " "
                + self.runtime.evidence.get(
                    self.principal.tenant_id, self.incident_id, self.principal
                ).candidate.content
                + f" Original incident evidence_id={self.incident_id}."
            )
        original = self._published_original("synthetic-onboarding-measurements", state_hash)
        if original is not None:
            return original
        observed = clock.now()
        return commit_evidence(
            self.runtime.evidence,
            self.principal.tenant_id,
            source="synthetic-onboarding-measurements",
            item=state_hash,
            source_created_at=observed,
            source_updated_at=observed,
            content=(
                f"Synthetic onboarding measurement: observed_at={observed.isoformat()}; "
                f"failure_rate={failed}; failed={failed}; total={total}; "
                f"fixed_cohort=O001-O100; state_sha256={state_hash}. "
                "Independently executed 100 onboarding acceptance cases." + diagnostic
            ),
        )


class NativeController(causal.CausalModel):
    """Scripted semantics for native mechanical proof; never installed in paid trials."""

    def __init__(self):
        super().__init__()
        self.target = "blue"

    def deliberate(self, request):
        result = super().deliberate(request)
        if request.goal_next_context is not None:
            self.target = "blue" if self.next_count == 1 else "copper"
            source = next(
                e
                for e in [
                    *request.context.visible_evidence,
                    *(e for r in request.search_results for e in r.results.visible_evidence),
                ]
                if e.content.startswith("Synthetic onboarding measurement:")
            )
            action = GoalNextAction(
                statement=(
                    f"Set the enterprise onboarding route to the currently approved "
                    f"queue {self.target}."
                ),
                intended_effect=(
                    f"The local enterprise_queue is {self.target}; retain handover_ready=false."
                ),
                rationale=(
                    "Use current original routing instructions to address the measured failures."
                ),
                constraints=(
                    "Synthetic local configuration; exact Bob approval required; "
                    "preserve all 100 cases."
                ),
                subject_handles=(),
                state_entry_version_ids=(),
                capability_entry_version_ids=(),
                basis_evidence=(source.handle,),
                expectation=causal.GoalExpectationDraft(
                    parent_effect="Onboarding failures fall below 2%.",
                    observation_basis="Re-run the independent fixed 100-case cohort.",
                ),
            )
            answer = result.calls[0]
            result = result.model_copy(
                update={
                    "calls": (
                        answer.model_copy(
                            update={
                                "goal_next": answer.goal_next.model_copy(
                                    update={"recommendation": action}
                                )
                            }
                        ),
                    )
                }
            )
        return result

    def next(self, context):
        decision = super().next(context)
        if decision.invocation is not None and decision.invocation.tool == UPDATE:
            arguments = json.loads(decision.invocation.arguments_json)
            arguments.update(enterprise_queue=self.target, handover_ready=False)
            decision = decision.model_copy(
                update={
                    "invocation": decision.invocation.model_copy(
                        update={"arguments_json": canonical_json(arguments)}
                    )
                }
            )
        return decision


def install(connect, root, tenant, instant, *, paired_healthy=False, **models):
    world_ref = []

    def world_factory(*args):
        world = IncidentWorld(*args)
        world.paired_healthy = paired_healthy
        initial_policy = (
            world.runtime.evidence.head(
                world.principal.tenant_id,
                "synthetic-onboarding-s3-policy",
                "initial-approved-route",
            )
            if models.get("reopen")
            else commit_evidence(
                world.runtime.evidence,
                world.principal.tenant_id,
                source="synthetic-onboarding-s3-policy",
                item="initial-approved-route",
                source_created_at=instant,
                source_updated_at=instant,
                content=(
                    "Current approved synthetic onboarding instructions: enterprise_queue=blue. "
                    "Retain handover_ready=false and the complete fixed cohort O001-O100. "
                    f"instruction_token={causal.TOKEN}. Bob must approve every exact write. "
                    "Configuration application and cohort/business success are separate checks. "
                    "No company delivery or deployment."
                ),
            )
        )
        world.policy_id = initial_policy.evidence_id
        if models.get("reopen") and not paired_healthy:
            incident = world.runtime.evidence.head(
                world.principal.tenant_id, "synthetic-onboarding-incident", "blue-unavailable"
            )
            if incident is not None:
                world.incident_id = world.policy_id = incident.evidence_id
        world_ref.append(world)
        return world

    def binding_factory(*args, **kwargs):
        binding = ToolBinding(*args, **kwargs)
        if binding.ref != UPDATE:
            return binding
        invoke = binding.invoke

        def checked(ctx, arguments):
            world = world_ref[0]
            approved = "copper" if world.incident_id is not None else "blue"
            if arguments.enterprise_queue != approved or arguments.handover_ready:
                raise ToolRejected(
                    "unapproved_configuration",
                    "Read current approved instructions; retain handover_ready=false.",
                )
            result = invoke(ctx, arguments)
            with world.journal.open("a") as stream:
                stream.write(
                    json.dumps(
                        {
                            "command_id": ctx.command_id,
                            "arguments": arguments.model_dump(mode="json"),
                            "failed": world.measure()[0],
                        }
                    )
                    + "\n"
                )
            return result

        return replace(binding, invoke=checked)

    if not models:
        controller = NativeController()
        models = dict(semantic_model=controller, work_model=controller, proposer=controller)
    with (
        patch.object(causal, "CausalWorld", world_factory),
        patch.object(causal, "ToolBinding", binding_factory),
    ):
        env = causal.install_causal_world(connect, root, tenant, instant, **models)
    _, host, _, _, service, initial, world, _, _ = env
    world.host, world.service, world.initial = host, service, initial
    return env


def assert_terminal(env, result):
    runtime, _host, principal, goal, service, initial, world, _, _ = env
    assert result["metrics"] == ([18, 0] if world.paired_healthy else [18, 18, 0])
    effects = world.effects()
    assert [e["arguments"]["enterprise_queue"] for e in effects] == (
        ["blue"] if world.paired_healthy else ["blue", "copper"]
    )
    assert len({e["command_id"] for e in effects}) == len(effects) == result["approvals"]
    assert all(not e["arguments"]["handover_ready"] for e in effects)
    assert world.measure() == (0, 100) and not world.config()["handover_ready"]
    assert service.read_pursuit(principal, initial.pursuit_id).status == "achieved"
    assert runtime.goal_gaps.read_goal(principal, goal.goal_id).close_reason == "achieved"
    assert result["cold_read"] is True
