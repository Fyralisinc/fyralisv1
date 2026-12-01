"""Direct State/Goal decisions and historical source-review replay.

Candidate answers are the new State proposals, not a second copy of them. This makes
consideration observable; it cannot prove that the model discovered every material question.
"""

from __future__ import annotations

import copy
import json
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, Field, model_validator

from fyralis.foundation import Contract
from fyralis.semantic_loop.belief_reconciliation import (
    BeliefReconciliationRequest,
    JointResponsePathError,
)
from fyralis.semantic_loop.object_states import (
    MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE,
)

Text = Annotated[str, Field(min_length=1)]


class _QuestionCandidate(Contract):
    belief: Text | None = Field(
        description="Exact issued entry ID for an existing answer; null only for a new question "
        "or Evidence-only disposition."
    )
    question: Annotated[str, Field(min_length=1, max_length=200)] | None
    # The historic domain field remains readable for saved responses. Live schemas use
    # the precise name: inheriting support does not preserve omitted answer text.
    retains_existing_meaning: bool = Field(
        validation_alias=AliasChoices("inherit_prior_support", "retains_existing_meaning"),
        serialization_alias="inherit_prior_support",
    )
    disposition: Literal["state", "evidence_only"]
    object: Text | None
    current_answer: Annotated[str, Field(min_length=1)] | None
    admission_path: Literal["direct_durable", "existing_consequence", "new_consequence"] | None
    consequence: Annotated[str, Field(min_length=1, max_length=1000)] | None
    reason: Annotated[str, Field(min_length=1, max_length=1000)] | None
    basis_evidence_handles: Annotated[
        tuple[Text, ...], Field(min_length=1, max_length=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE)
    ]

    @model_validator(mode="after")
    def disposition_fields(self) -> _QuestionCandidate:
        state_fields = (self.object, self.current_answer, self.admission_path, self.consequence)
        if self.disposition == "state":
            if any(value is None for value in state_fields):
                raise ValueError(
                    "state candidate requires owner, answer, admission and consequence"
                )
            if self.belief is None and (self.question is None or self.retains_existing_meaning):
                raise ValueError("new State requires a question and no predecessor retention")
            if self.belief is not None and self.question is not None:
                raise ValueError("existing State uses its issued belief ID and null question")
        elif (
            any(value is not None for value in state_fields)
            or not self.reason
            or self.belief is not None
            or self.retains_existing_meaning
        ):
            raise ValueError("Evidence-only candidate requires reason and null State fields")
        return self


class _SourceQuestionReview(Contract):
    evidence: Text
    existing_answer_comparison: Text
    candidates: tuple[_QuestionCandidate, ...]
    no_additional_changes_reason: Annotated[str, Field(min_length=1, max_length=1000)] | None

    @model_validator(mode="after")
    def empty_review_reason(self) -> _SourceQuestionReview:
        if not self.candidates and not self.no_additional_changes_reason:
            raise ValueError("a source with no change candidates requires an explanation")
        if self.candidates and self.no_additional_changes_reason is not None:
            raise ValueError(
                "a source with candidates uses their dispositions, not an empty reason"
            )
        return self


class _QuestionReviews(Contract):
    source_reviews: tuple[_SourceQuestionReview, ...]


GUIDANCE = """
State entries marked formation_mode="synthesized" or status="read_only_synthesized_governing_state"
are Learning-owned conclusions. Read them as context; do not revise, close, support, KEEP-review,
or replace them with a duplicate observed answer during Assimilation. Update the underlying
observed State when new Evidence changes it; Learning handles dependent conclusion maintenance.
This restriction remains in force during repair: changing revise to close-and-add does not fix it.

RECONCILE SOURCE MEANING WITH EXISTING QUESTIONS, THEN ADD UNCOVERED QUESTIONS
This shared wire format routes both changed and new State answers through source_reviews.
Review each trigger once. Each row begins with evidence and existing_answer_comparison,
followed by candidates and no_additional_changes_reason.

First compare the source with current_beliefs issued initially or through identity/Search deltas
across the relevant Objects. A later delta does not revoke an earlier entry unless it removes it.
Explain which existing answers change and why in existing_answer_comparison, or why none change.
This is reasoning context, not a second operation list. Put executable targets only in candidates.
This comparison concerns existing answers, not whether the source creates a new durable question.
Compare current_answer at its established scope, not just the wording of the question or new owner.
If one component changes, revise that entry while retaining its other supported components. Dated
history can remain true while the answer to a current-status question still needs the new event.
An old entry can need updating even when the incoming source belongs to a different Object.
A new project/system summary does not update an employee's current assignment/status answer.
A recovered prerequisite changes the prior blocker without establishing receipt or sign-off.
Completion changes the task answer without necessarily resolving the broader project.
Omit unrelated entries; do not emit a decision for every visible entry.

Then write the candidates for the changes you identified. Candidates are the only executable
State proposals; comparison prose cannot create an update or authorize a claim. When multiple
sources support a change, write one candidate with their combined basis, not duplicate answers.
A candidate may be in another source's row; citing a source need not mean it independently changes
every answer it supports.
New questions are only the independent material meanings not covered by the affected questions.

Candidates have belief, question, inherit_prior_support, disposition, object, current_answer,
admission_path, consequence, reason and basis_evidence_handles.
For disposition:state, choose one route:
- Existing answer: exact issued belief ID and owner; question null; complete changed answer.
  Use existing_consequence. Retain still-supported qualifications. inherit_prior_support is
  true when prior support contributes, false for a fully source-supported replacement. This flag
  only extends Evidence lineage; you must preserve every warranted qualification in the answer.
- New answer: belief null; independent question; writable owner or joint S1/N1 creation;
  complete answer, admission_path, consequence, and inherit_prior_support false.
State reason is optional explanatory text or null. It grants no authority and is not State prose.
Changed and new answers use the shared State meaning policy. Cross-object consequences are allowed
on direct or affected_existing owners without a direct trigger binding; read-only owners cannot
receive writes. Do not copy facts between Objects without a consequence for their own questions.

These candidates ARE the State changes; response.objects contains only unchanged support,
explicit unaffected reviews and removals. Required reviews keep their ordinary accounting rules.
A candidate targeting the entry supplies its change. Cite visible Evidence including the reviewed
trigger. Do not invent an entry ID, owner, source, question or answer to satisfy a review.

For disposition:evidence_only, explain why the meaning neither changes an existing answer nor
establishes a material independent question. State target/answer/admission/consequence are null;
inherit_prior_support is false. A descriptive question is optional. This grants no State write.
If candidates is empty, no_additional_changes_reason explains why (including coverage elsewhere).
Otherwise that reason is null. Preserve assignments and proposals with their modality, dates and
conditions; routine chatter and incidental names need no new State or Objects.
no_change_evidence_handles retains ordinary trigger accounting. This comparison is a temporary
model judgment, not Evidence, a semantic oracle, or proof of completeness.
"""

DIRECT_GUIDANCE = """
STATE AND GOAL DECISIONS
Compare the visible Evidence with issued State and Goals before writing. Return only decisions
that change or independently support an existing answer, add a material answer, close an answer,
or update a supported continuing Goal. Put State decisions directly in response.objects and Goal
decisions directly in response.goal_updates. Do not write source reviews, comparison paragraphs,
Evidence-only candidates or Goal assessments. An unchanged issued answer needs no decision unless
independent support or an explicitly required review warrants one.

Every State or Goal operation must cite its issued supporting Evidence handles. A changed existing
State answer uses its issued belief ID and a complete current_answer; a new independent question
uses belief:null and its stable_question. Preserve still-supported qualifications and scope.
contextual_objects may name issued visible Objects that help explain a State answer even when
that cited source does not explicitly mention them. This is an interpretive relationship, not
a source occurrence or permission. Keep uncertainty in the answer; do not turn a possible
participant into a confirmed fact. Use [] when no contextual participant is material.
For a genuinely new Object, use its source-qualified S1/N1 creation reference as the State owner.
Read the trigger Evidence and write only material, supported State and Goal decisions. The host
derives which trigger records were cited and keeps uncited records available for separate coverage
audit. Do not classify uncited records as reviewed no-change or add a per-record checklist.
Omit unrelated existing entries. Identity, Evidence grounding, State/Goal admission and publication
remain trusted host decisions; a mechanically valid draft is not semantic approval.
"""


def direct_schema(base: dict[str, Any], request: BeliefReconciliationRequest) -> dict[str, Any]:
    """Current provider wire: direct canonical operations, without per-source review rows."""
    result = copy.deepcopy(base)
    for variant in result["properties"]["response"]["anyOf"]:
        properties = variant["properties"]
        if "objects" not in properties:
            continue
        properties.pop("goal_assessments", None)
        properties.pop("no_change_evidence_handles", None)
        properties.pop("investigation_assessment", None)
        variant["required"] = list(properties)
    return result


def schema(base: dict[str, Any], request: BeliefReconciliationRequest) -> dict[str, Any]:
    """Route shared changes through source reviews; no ordinary schema change."""
    result = copy.deepcopy(base)
    review = _QuestionReviews.model_json_schema()

    def strict(node: Any) -> None:
        if isinstance(node, dict):
            if "properties" in node:
                node["required"] = list(node["properties"])
                node["additionalProperties"] = False
            node.pop("default", None)
            for value in node.values():
                strict(value)
        elif isinstance(node, list):
            for value in node:
                strict(value)

    strict(review)
    # Encode the same three candidate shapes that normalization accepts. Explanation text
    # is allowed on State; it is not an authority-bearing input to the compiler.
    candidate = review["$defs"]["_QuestionCandidate"]
    variants = []
    for route in ("existing", "new", "evidence_only"):
        variant = copy.deepcopy(candidate)
        fields = variant["properties"]
        fields["disposition"] = {
            "type": "string",
            "const": "evidence_only" if route == "evidence_only" else "state",
        }
        for name in ("object", "current_answer", "admission_path", "consequence"):
            fields[name] = (
                {"type": "null"}
                if route == "evidence_only"
                else next(v for v in fields[name]["anyOf"] if v.get("type") != "null")
            )
        fields["belief"] = (
            {"type": "string", "minLength": 1} if route == "existing" else {"type": "null"}
        )
        if route != "existing":
            fields["inherit_prior_support"] = {"type": "boolean", "const": False}
        if route == "new":
            fields["question"] = next(
                v for v in fields["question"]["anyOf"] if v.get("type") != "null"
            )
        elif route == "existing":
            fields["question"] = {"type": "null"}
        else:
            fields["reason"] = next(v for v in fields["reason"]["anyOf"] if v.get("type") != "null")
        variants.append(variant)
    review["$defs"]["_QuestionCandidate"] = {"anyOf": variants}
    triggers = [h.token for h in request.trigger_evidence_handles]
    review["$defs"]["_SourceQuestionReview"]["properties"]["evidence"] = {
        "type": "string",
        "enum": triggers,
    }
    # Encode empty-candidate explanations for constrained generation.
    source_row = review["$defs"]["_SourceQuestionReview"]
    source_variants = []
    for has_candidates in (False, True):
        variant = copy.deepcopy(source_row)
        fields = variant["properties"]
        fields["candidates"].update({"minItems": 1} if has_candidates else {"maxItems": 0})
        fields["no_additional_changes_reason"] = (
            {"type": "null"}
            if has_candidates
            else {"type": "string", "minLength": 1, "maxLength": 1000}
        )
        source_variants.append(variant)
    review["$defs"]["_SourceQuestionReview"] = {"anyOf": source_variants}
    review["properties"]["source_reviews"].update(minItems=len(triggers), maxItems=len(triggers))
    result.setdefault("$defs", {}).update(review["$defs"])
    result["properties"] = {**result["properties"], **review["properties"]}
    result["required"] = [*result["required"], "source_reviews"]
    for variant in result["properties"]["response"]["anyOf"]:
        objects = variant["properties"].get("objects")
        if objects is not None:
            fields = objects["items"]["properties"]["beliefs"]["items"]["properties"]
            fields["belief"] = {"type": "string", "minLength": 1}
            fields["current_answer"] = {"type": "null"}
            fields["inherit_prior_support"] = {"type": "boolean", "const": False}
    return result


def missing_required_reviews(
    payload: dict[str, Any], request: BeliefReconciliationRequest
) -> tuple[dict[str, str], ...]:
    """Bind mandatory reviews to their issued owner, not just a matching entry token."""
    required = set(request.required_state_review_entry_handles)
    if not required:
        return ()
    decided = {
        (owner.get("object"), row.get("belief"))
        for owner in payload.get("response", {}).get("objects", [])
        for field in ("beliefs", "remove")
        for row in owner.get(field, [])
        if field == "remove" or row.get("decision") in {"current", "unaffected"}
    }
    return tuple(
        {"object": owner.object.token, "belief": belief.belief.token, "question": belief.topic}
        for owner in request.objects
        for belief in owner.beliefs
        if belief.belief in required and (owner.object.token, belief.belief.token) not in decided
    )


def _require_reviews(payload: dict[str, Any], request: BeliefReconciliationRequest) -> None:
    if missing := missing_required_reviews(payload, request):
        raise JointResponsePathError(
            "A required State review decision is missing. Review the issued required State "
            "choices, then explicitly add the supported decision without replacing siblings.",
            "/response/objects",
            "state_review",
            required_state_reviews=missing,
        )


def normalize(payload: dict[str, Any], request: BeliefReconciliationRequest) -> dict[str, Any]:
    """Consume reviewed candidates once, before ordinary identity binding and State admission."""
    if "source_reviews" not in payload:
        if set(payload) != {"response", "identity_batch"}:
            raise ValueError("direct finalization requires response and identity_batch")
        if not isinstance(payload["response"], dict):
            raise ValueError("direct finalization requires a response object")
        visible = {item.handle.token for item in request.evidence}
        for object_index, owner in enumerate(payload["response"].get("objects", [])):
            for belief_index, belief in enumerate(owner.get("beliefs", [])):
                basis = belief.get("basis_evidence_handles", [])
                if basis and not set(basis) <= visible:
                    raise JointResponsePathError(
                        "State basis requires issued Evidence",
                        f"/response/objects/{object_index}/beliefs/{belief_index}",
                        "state_belief",
                    )
            for removal_index, removal in enumerate(owner.get("remove", [])):
                basis = removal.get("basis_evidence_handles", [])
                if basis and not set(basis) <= visible:
                    raise JointResponsePathError(
                        "State removal requires issued Evidence",
                        f"/response/objects/{object_index}/remove/{removal_index}",
                        "state_remove",
                    )
        _require_reviews(payload, request)
        return copy.deepcopy(payload)
    if set(payload) != {"source_reviews", "response", "identity_batch"}:
        raise ValueError("shared finalization requires source_reviews, response and identity_batch")
    reviews = _QuestionReviews.model_validate_json(
        json.dumps({"source_reviews": payload["source_reviews"]})
    ).source_reviews
    triggers = {h.token for h in request.trigger_evidence_handles}
    reviewed = [row.evidence for row in reviews]
    if len(reviewed) != len(set(reviewed)) or set(reviewed) != triggers:
        raise ValueError("source reviews must cover each trigger exactly once")
    visible = {e.handle.token for e in request.evidence}
    result = copy.deepcopy(payload)
    del result["source_reviews"]
    objects = result["response"]["objects"]
    issued_owners = {owner.object.token for owner in request.objects}
    existing_owners = {
        belief.belief.token: owner.object.token
        for owner in request.objects
        for belief in owner.beliefs
    }
    for obj in objects:
        if obj["object"] not in issued_owners:
            raise ValueError(
                "response.objects contains an unissued Object handle; copy its exact issued "
                "handle from current context and resubmit before staging"
            )
        if any(b["belief"] is None or b["current_answer"] is not None for b in obj["beliefs"]):
            raise ValueError("new State questions and changed answers belong in source_reviews")
    for review in reviews:
        for candidate in review.candidates:
            basis = set(candidate.basis_evidence_handles)
            if review.evidence not in basis or not basis <= visible:
                raise ValueError(
                    "candidate basis must include its trigger and only visible Evidence"
                )
            if len(basis) != len(candidate.basis_evidence_handles):
                raise ValueError("candidate basis must not duplicate Evidence")
            if candidate.disposition == "evidence_only":
                continue
            owner_token = candidate.object
            if (
                owner_token not in issued_owners
                and candidate.belief is not None
                and candidate.belief in existing_owners
            ):
                # The exact issued entry owns this relationship; never guess from token similarity.
                owner_token = existing_owners[candidate.belief]
            owner = next((o for o in objects if o["object"] == owner_token), None)
            if owner is None:
                owner = {"object": owner_token, "beliefs": [], "remove": []}
                objects.append(owner)
            owner["beliefs"].append(
                {
                    "belief": candidate.belief,
                    "decision": "current",
                    "stable_question": candidate.question,
                    "current_answer": candidate.current_answer,
                    "inherit_prior_support": candidate.retains_existing_meaning,
                    "admission_path": candidate.admission_path,
                    "consequence": candidate.consequence,
                    "basis_evidence_handles": list(candidate.basis_evidence_handles),
                }
            )
    _require_reviews(result, request)
    return result
