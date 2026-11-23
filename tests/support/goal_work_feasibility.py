"""Controlled native feasibility cases; never a real-model semantic oracle."""

import json
from pathlib import Path

from fyralis.execution.workflow_authoring import WorkflowDraft
from fyralis.foundation import HandleKind
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import AnswerSegment, GoalNextAnswer, GoalNextQuestion
from fyralis.tools import canonical_json
from tests.support import goal_work_requester as case

CONDITIONAL = json.loads(Path(__file__).with_name("goal_work_conditional_next.json").read_text())


def factual_question(model, request, basis):
    return GoalNextQuestion(
        purpose="factual",
        question="What are the current enterprise queue and all O001-O100 results?",
        rationale="Current configuration determines whether another write is needed.",
        materiality="Do not repeat a completed copper intervention.",
        resolution_need="Read current configuration and independently verify all 100 cases.",
        focus_objects=(
            make_run_handle(
                model.tenant_id, request.context.snapshot, HandleKind.OBJECT, str(model.owner_id)
            ),
        ),
        basis_evidence=basis,
        novelty_reason="Current readback is needed before any further mutation.",
    )


def read_proposal(proposal):
    raw = proposal.draft.model_dump(mode="json")
    raw["digest"] = ""
    raw["method"]["steps"] = [s for s in raw["method"]["steps"] if s["key"] != "configure"]
    raw["method"]["steps"][1]["depends_on"] = ["read_current"]
    raw["method"]["steps"][1]["action"] = "Read current configuration and execute all 100 cases."
    raw["method"]["rules"] = [r for r in raw["method"]["rules"] if r["enforcement"] == "check"]
    raw["method"]["rules"].append(
        {
            "key": "retain_handover_observation",
            "description": "Verify handover_ready remains false.",
            "enforcement": "check",
            "target": "handover_retained",
            "explanation": "Independent readback preserves the original protected state.",
        }
    )
    raw["preparation"]["slot_arguments"] = [
        a for a in raw["preparation"]["slot_arguments"] if a["target_step"] != "configure"
    ]
    raw["preparation"]["checks"] = [
        c for c in raw["preparation"]["checks"] if c["pointer"] != "/enterprise_queue"
    ]
    keys = {r["key"] for r in raw["method"]["rules"]}
    raw["checks"]["coverage"] = [c for c in raw["checks"]["coverage"] if c["rule_key"] in keys]
    raw["checks"]["coverage"].append(
        {
            "rule_key": "retain_handover_observation",
            "check_key": "handover_retained",
            "profile_id": "s3-handover-retained",
        }
    )
    raw["limits"] = {
        "scope": "Read current configuration and all 100 cases; preserve the source constraints.",
        "effects": ["read"],
        "stop_conditions": ["A required original or independent read is unavailable."],
        "escalations": ["Return unresolved facts to Goal assessment."],
    }
    return proposal.model_copy(
        update={"draft": WorkflowDraft.model_validate_json(canonical_json(raw))}
    )


class FactualController(case.Controller):
    def __init__(self, *, wrong_first=False):
        super().__init__(requester=False)
        self.wrong_first = wrong_first
        self.authoring = []

    def deliberate(self, request):
        result = super().deliberate(request)
        if request.goal_next_context is None:
            return result
        answer = result.calls[0]
        question = factual_question(self, request, answer.goal_next.recommendation.basis_evidence)
        return result.model_copy(
            update={
                "calls": (
                    answer.model_copy(
                        update={
                            "goal_next": GoalNextAnswer(status="ready", recommendation=question)
                        }
                    ),
                )
            }
        )

    def propose(self, request):
        self.authoring.append(request)
        proposal = super().propose(request)
        if self.wrong_first and len(self.authoring) == 1:
            return proposal  # Deliberate candidate mistake; native scope must reject it.
        return read_proposal(proposal)


class UndeterminedController(FactualController):
    def deliberate(self, request):
        result = super().deliberate(request)
        if not request.allow_goal_gap or request.goal_next_context or request.goal_outcome_context:
            return result
        answer = result.calls[0]
        details = answer.goal_gap.model_copy(
            update={
                "achievement": answer.goal_gap.achievement.model_copy(
                    update={
                        "status": "undetermined",
                        "rationale": "A current complete observation is required first.",
                    }
                )
            }
        )
        return result.model_copy(
            update={"calls": (answer.model_copy(update={"goal_gap": details}),)}
        )


class FeasibilityController(case.Controller):
    """Controlled choices respond to native feedback and actual issued readback originals."""

    def __init__(self):
        super().__init__(requester=False)
        self.authoring = []
        self.feedback = []
        self.factual_selected = False
        self.unsupported_count = 0

    def deliberate(self, request):
        result = super().deliberate(request)
        answer = result.calls[0]
        visible = [
            *request.context.visible_evidence,
            *(e for r in request.search_results for e in r.results.visible_evidence),
        ]
        if request.goal_next_context is not None:
            item = answer.goal_next.recommendation
            if "copper" in item.statement and not self.factual_selected:
                feedback = request.goal_next_context.correction_feedback
                if feedback:
                    assert feedback == CONDITIONAL["unsupported_explanation"]
                    self.feedback.append(feedback)
                    self.factual_selected = True
                    item = factual_question(self, request, item.basis_evidence)
                else:
                    item = item.model_copy(
                        update={
                            key: CONDITIONAL[key]
                            for key in ("statement", "intended_effect", "rationale", "constraints")
                        }
                    )
                answer = answer.model_copy(
                    update={"goal_next": GoalNextAnswer(status="ready", recommendation=item)}
                )
        elif request.allow_goal_gap and request.goal_outcome_context is None:
            reading = None
            active_read = (
                self.authoring[-1].draft_id.removeprefix("draft:").split(":r")[0]
                if self.authoring and self.authoring[-1].next_context.type == "question"
                else None
            )
            for source in visible:
                try:
                    data = json.loads(source.content)
                    if (
                        data.get("record_role") == "native_verification"
                        and data.get("goal_step", {}).get("next_run_id") == active_read
                        and active_read is not None
                    ):
                        observed = json.loads(data["result"]["data_json"])
                        if observed.get("total") == 100 and observed.get("handover_ready") is False:
                            reading = source, observed
                except (ValueError, TypeError, KeyError, AttributeError):
                    continue
            details = answer.goal_gap
            if reading is not None:
                source, observed = reading
                failed = observed["failed"]
                details = details.model_copy(
                    update={
                        "achievement": details.achievement.model_copy(
                            update={
                                "status": "achieved" if failed < 2 else "not_achieved",
                                "rationale": f"Current readback: {failed}/100 failures.",
                                "basis_evidence": (source.handle,),
                            }
                        ),
                        "brief": details.brief.model_copy(
                            update={
                                "position": f"Current complete-cohort measurement is {failed}/100.",
                                "basis_evidence": (source.handle,),
                            }
                        ),
                    }
                )
                answer = answer.model_copy(
                    update={
                        "segments": (
                            AnswerSegment(
                                text=source.content, factual=True, citation_handles=(source.handle,)
                            ),
                        ),
                    }
                )
            elif not self.factual_selected and any(
                "queue blue is unavailable" in e.content for e in visible
            ):
                details = details.model_copy(
                    update={
                        "achievement": details.achievement.model_copy(
                            update={
                                "status": "undetermined",
                                "rationale": "Current full readback is required before more work.",
                            }
                        ),
                    }
                )
            answer = answer.model_copy(update={"goal_gap": details})
        return result.model_copy(update={"calls": (answer,)})

    def propose(self, request):
        self.authoring.append(request)
        if request.next_context.type == "question":
            return read_proposal(super().propose(request))
        if "copper" in request.instruction and not self.factual_selected:
            self.unsupported_count += 1
            return WorkflowAuthoringProposal(
                kind="unsupported", explanation=CONDITIONAL["unsupported_explanation"]
            )
        return super().propose(request)
