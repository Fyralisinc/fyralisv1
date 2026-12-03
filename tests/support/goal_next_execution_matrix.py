"""Scripted native history variants; no semantic-quality or model-contact oracle."""

import json

from fyralis.execution.workflow_authoring import WorkflowDraft
from fyralis.foundation import HandleKind
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import GoalNextAction, GoalNextAnswer, GoalNextGoal
from fyralis.tools import canonical_json
from tests.support import goal_work_requester as case
from tests.support.goal_work_feasibility import read_proposal

UNSUPPORTED = "Apply no conditional write yet; obtain a complete native configuration read first."
READ_ACTION = "Capture the current onboarding configuration and execute all O001-O100 cases."


class ComposedHistoryController(case.Controller):
    """Controlled choices consume actual feedback and exact issued verification originals."""

    def __init__(self):
        super().__init__(requester=False)
        self.unsupported = False
        self.read_selected = False
        self.read_run_id = None
        self.read_completed = False
        self.child_injected = False
        self.child_corrected = False
        self.authoring = []
        self.next_feedback = []
        self.child_feedback = []
        self.verification_packets = []
        self.proposals = []

    def deliberate(self, request):
        result = super().deliberate(request)
        answer = result.calls[0]
        visible = [
            *request.context.visible_evidence,
            *(e for r in request.search_results for e in r.results.visible_evidence),
        ]
        if request.goal_next_context is not None:
            feedback = request.goal_next_context.correction_feedback
            issues = [i.code for i in request.repair_scope.issues] if request.repair_scope else []
            item = answer.goal_next.recommendation
            if self.unsupported and not self.read_completed:
                assert feedback == UNSUPPORTED
                if not self.read_selected:
                    self.next_feedback.append(feedback)
                self.read_selected = True
                item = item.model_copy(
                    update={
                        "statement": READ_ACTION,
                        "intended_effect": "Persist current configuration and full cohort results.",
                        "rationale": "Native authoring requires current original observations.",
                        "constraints": "Local synthetic reads; preserve the full cohort.",
                    }
                )
                assert isinstance(item, GoalNextAction)
            elif self.read_completed and not self.child_injected:
                self.child_injected = True
                owner = make_run_handle(
                    self.tenant_id, request.context.snapshot, HandleKind.OBJECT, str(self.owner_id)
                )
                item = GoalNextGoal(
                    desired_state="Establish current enterprise onboarding cohort facts.",
                    rationale="The latest assessment reports uncertainty after completed reads.",
                    owner_handle=owner,
                    existing_goal_id=None,
                    basis_evidence=item.basis_evidence,
                    expectation=item.expectation,
                )
            elif self.child_injected and not self.child_corrected:
                self.child_feedback.extend(issues or ([feedback] if feedback else []))
                assert self.child_feedback, "The corrected choice must follow native feedback"
                self.child_corrected = True
            answer = answer.model_copy(
                update={
                    "goal_next": GoalNextAnswer(status="ready", recommendation=item),
                }
            )
        elif request.allow_goal_gap and request.goal_outcome_context is None:
            for source in visible:
                try:
                    data = json.loads(source.content)
                except (ValueError, TypeError):
                    continue
                if not isinstance(data, dict) or data.get("record_role") != "native_verification":
                    continue
                self.verification_packets.append((request, source, data))
                if (
                    self.read_run_id is not None
                    and (data.get("goal_step") or {}).get("next_run_id") == self.read_run_id
                ):
                    self.read_completed = True
            if self.read_completed and not self.child_corrected:
                details = answer.goal_gap.model_copy(
                    update={
                        "achievement": answer.goal_gap.achievement.model_copy(
                            update={
                                "status": "undetermined",
                                "rationale": "Current readback is present; choose its next step.",
                            }
                        ),
                    }
                )
                answer = answer.model_copy(update={"goal_gap": details})
        return result.model_copy(update={"calls": (answer,)})

    def propose(self, request):
        self.authoring.append(request)
        if not self.unsupported:
            self.unsupported = True
            return WorkflowAuthoringProposal(kind="unsupported", explanation=UNSUPPORTED)
        proposal = super().propose(request)
        if self.read_selected and not self.read_completed:
            proposal = read_proposal(proposal)
            self.read_run_id = request.draft_id.removeprefix("draft:").split(":r")[0]
            if request.current_draft is None:
                raw = proposal.draft.model_dump(mode="json")
                raw["digest"] = ""
                raw["context"]["sources"][0]["reference"] = "unissued-original-alias"
                proposal = proposal.model_copy(
                    update={
                        "draft": WorkflowDraft.model_validate_json(canonical_json(raw)),
                    }
                )
            else:
                assert request.compiler_feedback and request.current_draft is not None
        self.proposals.append(proposal)
        return proposal
