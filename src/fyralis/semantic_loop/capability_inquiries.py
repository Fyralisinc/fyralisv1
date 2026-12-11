"""Request-specific uncertainty on existing Learning records, without another truth store."""

from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import Field, model_validator

from fyralis.foundation import Contract, EvidenceId, ObjectId

from .capabilities import CapabilityReference, CapabilityView
from .learning_assessment import LearningObservation, resolve_learning_quote
from .prompts import SOURCE_CLAIM_PRECISION_GUIDANCE

if TYPE_CHECKING:
    from .scientific_learning import LearningHypothesisOutput, LearningHypothesisRequest

Text = Annotated[str, Field(min_length=1, max_length=2_000)]


def _answer_group(primary: EvidenceId | None, group: tuple[EvidenceId, ...]) -> None:
    if group and (primary not in group or len(group) != len(set(group))):
        raise ValueError("Answer group must contain its primary source and unique members")


class HumanInquiryNeed(Contract):
    """A host-selected company question anchored in observed State, without a capability."""

    report_owner_object_id: ObjectId | None = Field(default=None, exclude_if=lambda v: v is None)
    requested_outcome: Text
    materiality: Text
    source_entry_version_ids: Annotated[tuple[str, ...], Field(min_length=1, max_length=64)]
    focus_object_ids: Annotated[tuple[ObjectId, ...], Field(min_length=1, max_length=8)]
    workflow_evidence_need_key: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    resume_investigation_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    answer_evidence_id: EvidenceId | None = Field(default=None, exclude_if=lambda v: v is None)
    answered_question: Text | None = Field(default=None, exclude_if=lambda v: v is None)
    answer_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(max_length=100)] = Field(
        default=(), exclude_if=lambda v: not v
    )

    @model_validator(mode="after")
    def issued_scope(self) -> Self:
        for values in (self.source_entry_version_ids, self.focus_object_ids):
            if tuple(sorted(set(values))) != values:
                raise ValueError("Human inquiry references must be sorted and unique")
        if not self.requested_outcome.strip() or not self.materiality.strip():
            raise ValueError("Human inquiry purpose must not be blank")
        _answer_group(self.answer_evidence_id, self.answer_evidence_ids)
        if self.answered_question is not None and self.answer_evidence_id is None:
            raise ValueError("An answered question requires its reply Evidence")
        return self


class CapabilityNeed(Contract):
    capability: CapabilityReference
    requested_outcome: Text
    materiality: Text
    resume_investigation_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    answer_evidence_id: EvidenceId | None = Field(default=None, exclude_if=lambda v: v is None)
    answered_question: Text | None = Field(default=None, exclude_if=lambda v: v is None)
    answer_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(max_length=100)] = Field(
        default=(), exclude_if=lambda v: not v
    )

    @model_validator(mode="after")
    def answer_group(self) -> Self:
        _answer_group(self.answer_evidence_id, self.answer_evidence_ids)
        if self.answered_question is not None and self.answer_evidence_id is None:
            raise ValueError("An answered question requires its reply Evidence")
        return self

    def assessment_target(self, views: tuple[CapabilityView, ...]) -> CapabilityReference:
        """The same issued-target policy for authoring and canonical validation."""
        versions = [
            v.record.version
            for v in views
            if v.record.capability_id == self.capability.capability_id
            and v.record.version >= self.capability.version
        ]
        if not versions:
            raise ValueError("Read the requested capability before assessing it")
        return CapabilityReference(
            capability_id=self.capability.capability_id, version=max(versions)
        )


class HumanQuestionValue(Contract):
    """Authored marginal value of this contact; not a trusted semantic verdict."""

    expected_understanding: Annotated[str, Field(min_length=1, max_length=2_000, pattern=r"\S")]
    why_it_matters: Annotated[str, Field(min_length=1, max_length=2_000, pattern=r"\S")]
    why_ask_now: Annotated[str, Field(min_length=1, max_length=2_000, pattern=r"\S")]


class CapabilityHumanQuestion(Contract):
    question: Text
    condition: Text
    recipient_object_id: ObjectId
    routing_reason: Text
    routing_observations: Annotated[
        tuple[LearningObservation, ...], Field(min_length=1, max_length=8)
    ]
    # Read old immutable questions exactly; current authoring/publication requires value.
    value: HumanQuestionValue | None = Field(default=None, exclude_if=lambda v: v is None)
    observation_to_record: (
        Annotated[str, Field(min_length=1, max_length=2_000, pattern=r"\S")] | None
    ) = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description=(
            "For an assigned field observation or Finance review, specify the result to bring "
            "back and use question for the bounded instruction. Choose "
            "the person using evidence of similar work, even when they have not handled this exact "
            "case. For existing information, ask a question and omit this field. The host checks "
            "authority before assigning the observation."
        ),
    )
    work_kind: Literal["field_observation", "finance_review"] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Use finance_review for inspecting existing bank or accounting records. "
        "Use field_observation for making a physical count or inspection. Both require "
        "observation_to_record. Leave both fields out when simply asking a question.",
    )

    @model_validator(mode="after")
    def work_has_a_result(self) -> Self:
        if self.work_kind is not None and self.observation_to_record is None:
            raise ValueError("An assignment requires a concrete result to return")
        return self

    def require_value(self) -> None:
        if self.value is None:
            raise ValueError(
                "Justify this interruption in human_question.value: expected_understanding "
                "beyond existing records and replies, why_it_matters, and why_ask_now "
                "rather than searching or waiting. Use routing_reason for why this person "
                "can answer. If another contact is not worthwhile, omit human_question "
                "and retain the inquiry's internal next evidence step."
            )


InquiryActionKind = Literal["use_record", "ask", "assign", "request_authorization", "wait"]


class InvalidInquiryAction(ValueError):
    """An action decision needs correction without rewriting its employee contact."""


class InquiryActionOption(Contract):
    kind: InquiryActionKind
    status: Literal["ready", "blocked", "unavailable"]
    reason: Text
    recipient_object_id: ObjectId | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    observations: Annotated[tuple[LearningObservation, ...], Field(max_length=4)] = ()
    unmet_prerequisite: Annotated[str, Field(min_length=1, max_length=300)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def ready_and_blocked(self) -> Self:
        if (self.status == "blocked") != bool(
            self.unmet_prerequisite and self.unmet_prerequisite.strip()
        ):
            raise ValueError("Name the specific unmet prerequisite for each blocked option")
        if (
            self.status == "ready"
            and self.kind in {"use_record", "assign"}
            and not self.observations
        ):
            raise ValueError("Quote current evidence for a usable result or a ready assignment")
        if (self.status == "ready" and self.kind in {"ask", "assign"}) != (
            self.recipient_object_id is not None
        ):
            raise ValueError("Name an issued person for each ready employee action")
        return self


class InquiryAssignment(Contract):
    operation: Literal["count", "inspect", "finance_review"]
    target_object_id: ObjectId | None = Field(default=None, exclude_if=lambda value: value is None)
    # Earlier receipts carry an evidence quote instead of a bound target.
    scope: LearningObservation | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def one_target(self) -> Self:
        if self.scope is not None and self.target_object_id is not None:
            raise ValueError("Choose one assignment target")
        return self

    def resolve_target(
        self,
        context: "LearningHypothesisRequest",
        output: "LearningHypothesisOutput",
    ) -> tuple[ObjectId, str]:
        support = set(output.basis_entry_version_ids)
        if output.assessment is not None:
            support.update(
                ref.entry_version_id
                for case in output.assessment.cases
                for ref in case.observations
            )
        subjects = {
            entry.object_id
            for trajectory in context.trajectories
            for entry in trajectory.entries
            if entry.entry_version_id in support
        }
        if context.investigation is not None:
            subjects.intersection_update(context.investigation.focus_object_ids)
        elif context.human_need is not None:
            subjects.intersection_update(context.human_need.focus_object_ids)
        targets = {
            owner.object_id: owner.object_name
            for owner in context.owner_candidates
            if owner.object_kind != "person" and owner.object_id in subjects
        }
        if self.target_object_id in targets:
            assert self.target_object_id is not None
            return self.target_object_id, targets[self.target_object_id]
        if self.target_object_id is None and len(targets) == 1:
            return next(iter(targets.items()))
        raise InvalidInquiryAction(
            "Choose one issued case or work subject supported by the inquiry's observations"
        )

    def instruction(
        self,
        question: CapabilityHumanQuestion,
        *,
        target_name: str | None = None,
    ) -> CapabilityHumanQuestion:
        if target_name is not None:
            subject = f"for {target_name}."
        elif self.scope is not None:
            if len(self.scope.quote) > 300:
                raise ValueError(
                    "Quote a short exact scope for the assignment (up to 300 characters)"
                )
            subject = f"within this scope. “{self.scope.quote}”"
        else:
            raise InvalidInquiryAction("Bind the assignment target before rendering an instruction")
        instruction, result, kind = {
            "count": (
                "Count the items",
                "Report the observed quantity and any count limitations.",
                "field_observation",
            ),
            "inspect": (
                "Inspect the items or location",
                "Report the condition you observed and any limitations.",
                "field_observation",
            ),
            "finance_review": (
                "Review the financial records",
                "Report the verified entries and any amounts or records you could not verify.",
                "finance_review",
            ),
        }[self.operation]
        return CapabilityHumanQuestion.model_validate(
            {
                **question.model_dump(),
                "question": f"{instruction} {subject}",
                "observation_to_record": result,
                "work_kind": kind,
            }
        )


class InquiryNextAction(Contract):
    """One decision about the next useful evidence on the existing inquiry."""

    evidence_needed: Annotated[str, Field(min_length=1, max_length=1_000, pattern=r"\S")]
    chosen: InquiryActionKind
    options: Annotated[tuple[InquiryActionOption, ...], Field(min_length=1, max_length=5)]
    assignment: InquiryAssignment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def selection(self) -> Self:
        options = {option.kind: option for option in self.options}
        chosen = options.get(self.chosen)
        if len(options) != len(self.options) or chosen is None or chosen.status != "ready":
            raise ValueError("Choose one ready action from distinct evaluated options")
        if self.chosen in {"ask", "assign"} and not {"use_record", "assign"} <= options.keys():
            raise ValueError(
                "Compare existing evidence and bounded work before contacting an employee"
            )
        ready = {option.kind for option in self.options if option.status == "ready"}
        if "use_record" in ready and self.chosen != "use_record":
            raise ValueError("Use the available record that meets this evidence need")
        if "assign" in ready and self.chosen not in {"assign", "use_record"}:
            raise ValueError(
                "Choose the ready assignment that supplies this evidence; defer separate blockers"
            )
        if (self.chosen == "assign") != (self.assignment is not None):
            raise ValueError(
                "Specify the bounded operation and exact scope only for the chosen assignment"
            )
        if (
            self.assignment is not None
            and self.assignment.scope is not None
            and self.assignment.scope not in chosen.observations
        ):
            raise ValueError(
                "Select the assignment scope from the chosen option's exact evidence quotes"
            )
        if self.chosen == "request_authorization" and not self.authorization_needed:
            raise ValueError(
                "Identify the blocked option and its missing authorization before deferring work"
            )
        return self

    @property
    def authorization_needed(self) -> str | None:
        return next(
            (
                option.unmet_prerequisite
                for option in self.options
                if option.kind == "assign" and option.status == "blocked"
            ),
            None,
        )

    def bind_contact(
        self,
        output: "LearningHypothesisOutput",
        context: "LearningHypothesisRequest | None" = None,
    ) -> tuple[Self, CapabilityHumanQuestion | None]:
        question = output.human_question
        if (self.chosen in {"ask", "assign"}) != (question is not None):
            raise ValueError(
                "Only the chosen question or assignment can produce an employee request"
            )
        if question is None:
            return self, None
        selected = next(option for option in self.options if option.kind == self.chosen)
        if selected.recipient_object_id != question.recipient_object_id:
            raise ValueError(
                "Send the question or assignment to the person selected for that action"
            )
        assignment = self.assignment
        if assignment is not None:
            if assignment.scope is not None:
                return self, assignment.instruction(question)
            if context is None:
                raise InvalidInquiryAction("Bind the work subject in its issued inquiry context")
            target_id, target_name = assignment.resolve_target(context, output)
            bound = InquiryAssignment(operation=assignment.operation, target_object_id=target_id)
            action = self.model_copy(update={"assignment": bound})
            return action, bound.instruction(question, target_name=target_name)
        if question.observation_to_record is not None:
            raise ValueError("An assignment must pass the bounded work decision")
        return self, CapabilityHumanQuestion.model_validate(
            {
                **question.model_dump(),
                "question": (
                    "Can you share existing records or firsthand information on this topic? "
                    f"“{self.evidence_needed}”"
                ),
            }
        )


class CapabilityQuestionRecipient(Contract):
    """Canonical Person grounded in issued State; nomination, not a current role claim."""

    object_id: ObjectId
    object_name: Text
    state_entry_version_ids: Annotated[tuple[str, ...], Field(min_length=1)]


class CapabilityRequestAssessment(Contract):
    capability: CapabilityReference
    status: Literal["supported", "conditional", "blocked", "unknown"]
    summary: Text
    missing_conditions: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    observations: Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=64)]


def validate_capability_need_result(
    context: "LearningHypothesisRequest", output: "LearningHypothesisOutput"
) -> None:
    need, assessment = context.capability_need, output.request_assessment
    validate_human_question(context, output)
    if need is None:
        if assessment is not None:
            raise ValueError("Request assessment requires an issued capability need")
        return
    if output.decision == "search":
        return
    if assessment is None:
        raise ValueError("Reassess the issued capability need, including remaining conditions")
    issued = {
        CapabilityReference(
            capability_id=v.record.capability_id, version=v.record.version
        ): v.record
        for v in context.capability_context
    }
    if assessment.capability not in issued or (
        assessment.capability.capability_id != need.capability.capability_id
    ):
        raise ValueError("Assess an exact issued version of the requested capability")
    latest = need.assessment_target(context.capability_context).version
    if assessment.capability.version != latest:
        raise ValueError(
            "Reassess using the latest issued capability version: "
            f"{need.capability.capability_id} version {latest} "
            f"(received version {assessment.capability.version})"
        )
    if issued[assessment.capability].status == "retired" and assessment.status not in {
        "blocked",
        "unknown",
    }:
        raise ValueError(
            "A retired capability cannot support prospective fulfillment; "
            "assess the current retired version as blocked or unknown"
        )
    if assessment.status == "supported" and assessment.missing_conditions:
        raise ValueError("A supported request cannot retain missing conditions")


def validate_human_question(
    context: "LearningHypothesisRequest", output: "LearningHypothesisOutput"
) -> None:
    question, assessment, action = (
        output.human_question,
        output.request_assessment,
        output.next_action,
    )
    if question is None and assessment is None and action is None:
        return
    entries = {
        e.entry_version_id: e
        for t in (
            *context.trajectories,
            *(t for r in context.search_rounds for t in r.trajectories),
        )
        for e in t.entries
    }
    refs = (
        *(assessment.observations if assessment else ()),
        *(question.routing_observations if question else ()),
    )
    for ref in refs:
        entry = entries.get(ref.entry_version_id)
        if entry is None or resolve_learning_quote(ref.quote, entry.statement) is None:
            raise ValueError("Request assessment and routing require exact issued State quotes")
    if action is not None:
        for option in action.options:
            for ref in option.observations:
                entry = entries.get(ref.entry_version_id)
                if entry is None or resolve_learning_quote(ref.quote, entry.statement) is None:
                    raise InvalidInquiryAction(
                        "Action selection requires exact issued State quotes"
                    )
        recipients = {item.object_id for item in context.question_recipients or ()}
        if any(
            option.recipient_object_id is not None and option.recipient_object_id not in recipients
            for option in action.options
        ):
            raise InvalidInquiryAction("Choose employee actions from the issued recipients")
        if action.bind_contact(output, context) != (action, question):
            raise InvalidInquiryAction(
                "The signed request must match the chosen operation and work subject"
            )
        if action.chosen == "use_record":
            result = next(option for option in action.options if option.kind == "use_record")
            basis = set(output.basis_entry_version_ids)
            if output.assessment is not None:
                basis.update(
                    ref.entry_version_id
                    for case in output.assessment.cases
                    for ref in case.observations
                )
            if not {ref.entry_version_id for ref in result.observations} <= basis:
                raise InvalidInquiryAction("Cite the usable record as evidence on the inquiry")
    if question is not None:
        question.require_value()
        if (
            output.decision != "investigation"
            or output.proposal is None
            or output.proposal.resolution_test is None
        ):
            raise ValueError("A human question requires an enclosing unresolved investigation")
        if assessment is None and not question.condition.strip():
            raise ValueError("Give a nonblank evidence need or contact condition for the question")
        if assessment is not None and question.condition not in assessment.missing_conditions:
            raise ValueError("Human question condition must match an assessed missing condition")
        # Old immutable contexts contain only owners. Preserve their original owned-State
        # eligibility without granting a new recipient or rewriting a historical receipt.
        routing_states = {
            o.object_id: {
                e.entry_version_id for e in entries.values() if e.object_id == o.object_id
            }
            for o in context.owner_candidates
            if context.question_recipients is None
            if o.object_kind == "person"
        }
        for candidate in context.question_recipients or ():
            routing_states.setdefault(candidate.object_id, set()).update(
                candidate.state_entry_version_ids
            )
        if not any(
            r.entry_version_id in routing_states.get(question.recipient_object_id, set())
            for r in question.routing_observations
        ):
            raise ValueError(
                "Choose an issued Person with quoted responsibility evidence: use "
                "question_recipients and a linked State quote describing their assignment "
                "or responsibility; State ownership is not required. If responsibility "
                "is historical, ask them to confirm the current role and capacity."
            )


HUMAN_INQUIRY_GUIDANCE = (
    SOURCE_CLAIM_PRECISION_GUIDANCE
    + """
LEARNING FROM PEOPLE
Choose consequential unknowns and grounded discovery opportunities across the available context.
Explain what an answer could change in the account, expectation, decision or next investigation.
Do not invent immediate financial value or select a quota. Effective practices and unexpected
connections can be worth understanding without an existing failure, Goal or capability request.
Use available records where they answer the question; retrieval failure alone does not establish
that only a person knows. Choose the next useful evidence step: a source, firsthand experience,
a future observation or a bounded experiment.
A human_question is one answerable evidence request within the current investigation. Quote
issued participation or responsibility evidence for the recipient. Ask one primary question,
anchored in a specific qualified observation. Do not assume its cause, demand an entire analysis,
or bundle every uncertainty into a questionnaire. Invite premise correction and unexpected accounts.
For an ordinary investigation with employee candidates, submit next_action before any contact.
Choose the concrete evidence that would change the immediate business decision. Compare a usable
existing record, a question for existing knowledge, and bounded work that would obtain new
evidence. Mark an option ready only if it can supply this evidence now, with effort proportionate
to its value. Name an issued recipient for each ready employee action. For a blocked option
name its own missing prerequisite. Compare use_record and
assign explicitly before choosing a contact; mark inapplicable options unavailable. Use a
ready record first, then a ready assignment that would supply the needed evidence. Otherwise
choose an answerable question, request_authorization, or wait if that is the next useful step.
An authorization request records the blocked work's unmet prerequisite in the inquiry. Only
chosen ask and assign actions send an employee request. Cite a chosen existing record in the
effect's observations so the inquiry retains the source. Keep downstream approval separate from work that can
proceed now. An older example identifies experience, not current work permission.
For assign choose count, inspect, or finance_review. Use an issued target_object_id when the
effect's observations cover several work subjects. The host can bind a single supported work
subject automatically. Supporting observations establish why the work can proceed. Add
human_question for the recipient, routing, and value. The host writes the bounded instruction
and result using the selected operation and the subject's registered name, and checks
assignment authority before delivery. For ask, write a specific evidence topic and include the
relevant prior answer if this is a follow-up. The host requests existing information about that
topic. Use the signed result as attributed evidence and reassess the same inquiry.
Never claim the assignment has been performed or approved.
For an ordinary investigation, use human_question.condition for the evidence need specific to
that question or when the contact is warranted. The enclosing investigation keeps its broader
resolution test. Ask the smallest question that advances it.
Before EVERY human question, including each follow-up, decide whether its expected new
understanding is worth this person's effort and another interruption. An open inquiry or missing
record alone does not justify contact. Omit human_question when the case is weak; retaining an
open investigation with an internal source search, future observation or wait is a successful
outcome. Do not invent a benefit to fill the contract or ask a question just to keep a loop moving.
If asking, supply human_question.value with three short, specific explanations:
- expected_understanding: what we could learn beyond the available records, prior question,
  received replies and current inquiry account. Identify the actual remaining difference.
- why_it_matters: how that understanding could improve an explanation, reveal a useful practice
  or connection, resolve an important uncertainty, or inform a decision or improvement. Generic
  completeness, confidence or 'verification is useful' is insufficient; no invented financial ROI.
- why_ask_now: why asking the selected person is preferable to using accessible records, searching,
  waiting or keeping attributed uncertainty, considering answer effort, previous contact and any
  limitation they already stated. routing_reason must explain why this person can reasonably answer.
Reassess marginal value after every reply; the original inquiry's importance does not establish
the value of another question. Preserve useful attributed knowledge even when originals remain
uninspected. If a person already gave a usable location and cannot supply a record, do not ask for
a finer locator solely to complete verification. Another access question needs a consequential
purpose and a plausible way for this person to advance it. Do not substitute a generic process
question or referral merely to avoid repeating the wording. Keep low-value residuals internal.
After a reply, state what it supports, contradicts or leaves unknown. Revise working_state and
next_needed; retain source attribution and uncertainty. Adapt a follow-up to the actual reply,
including correction, referral or 'I do not know'. Stop or wait when contact is not worthwhile.
The need's answered_question is the exact question that this reply addressed, not a business
fact or a newer follow-up. Compare it with the issued reply sources and current inquiry account.
In a follow-up, briefly acknowledge what was learned, then ask for one concrete missing detail
or obtainable artifact that could change the account (for example an identifier or a record).
The acknowledgement must appear in human_question.question itself, not just working_state or
routing_reason. Start with one short attributed fact from the received contribution, then the
single question. Preserve its uncertainty; for example, acknowledge a reported difference rather
than certifying it. Apply this when a voluntary contribution leads to its first human inquiry too.
Do not merely rephrase the unanswered question. If the person cannot tell, change the evidence
step, seek a grounded referral or wait; do not repeatedly ask them for the same unknown.
Keep the employee-facing question short and easy to answer by voice. When a consequential name,
number or scope is available only in a fallible reading, ask one targeted confirmation rather
than requesting approval of the whole transcript. Leave incidental spelling uncertainty alone.
A useful direction may be another investigation, an improvement hypothesis with an observable
test, or justified no action. A reported cause is not a verified causal rule; a suggested change
is not an instruction or authorization to act. Do not force every answer into a recommendation.
"""
)
