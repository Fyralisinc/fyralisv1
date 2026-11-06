"""Current Learning wire shape shared by standalone output and native submission."""

import hashlib
import json
import re
from copy import deepcopy
from typing import Any, cast

from pydantic import ValidationError

from fyralis.semantic_loop import (
    CapabilityHumanQuestion,
    CapabilityRequestAssessment,
    CapabilityReview,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningMeaningAssessment,
    LearningReadCoverage,
    assess_learning_meaning,
    validate_capability_need_result,
    validate_capability_review,
)
from fyralis.semantic_loop import (
    learning_hypothesis_decisions as _learning_hypothesis_decisions,
)
from fyralis.semantic_loop import (
    validate_learning_hypothesis_stage as validate_learning_hypothesis_stage,
)


def _object_schema(properties: dict[str, object]) -> dict[str, object]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": list(properties),
    }


def _learning_assessment_schema() -> dict[str, object]:
    from fyralis.semantic_loop import LearningMeaningAssessment

    raw = LearningMeaningAssessment.model_json_schema()
    definitions = raw.get("$defs", {})

    def strict(node: Any) -> Any:
        if isinstance(node, list):
            return [strict(value) for value in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return strict(definitions[node["$ref"].split("/")[-1]])
        result = {
            key: strict(value)
            for key, value in node.items()
            if key not in {"$defs", "default", "title"}
        }
        if result.get("type") == "object":
            result["additionalProperties"] = False
            result["required"] = list(result.get("properties", {}))
        return result

    return cast(dict[str, object], strict(raw))


def learning_hypothesis_schema(
    *,
    exploratory: bool = False,
    has_investigation: bool | None = None,
    has_maintenance_target: bool | None = None,
) -> dict[str, object]:
    """Stable claim assessment schema; references are checked against each issued packet."""

    def nullable_string(maximum: int) -> dict[str, object]:
        return {
            "anyOf": [
                {"type": "string", "minLength": 1, "maxLength": maximum},
                {"type": "null"},
            ]
        }

    proposal = _object_schema(
        {
            "text": {
                "type": "string",
                "minLength": 1,
            },
            "dimension": {
                "type": "string",
                "minLength": 1,
                "maxLength": 200,
                "description": (
                    "Name the question this proposal addresses. Required for a learned belief; "
                    "an investigation label does not establish a belief."
                ),
            },
            "capability": {
                "anyOf": [
                    _object_schema(
                        {
                            "strength": {"type": "string", "enum": ["weak", "moderate", "strong"]},
                            "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                        }
                    ),
                    {"type": "null"},
                ],
            },
            "resolution_test": nullable_string(2_000),
            "novelty_reason": nullable_string(2_000),
            "reuse_investigation_id": nullable_string(500),
            "target_entry_version_id": nullable_string(500),
            "retire": {"type": "boolean"},
        }
    )
    schema = _object_schema(
        {
            "decision": {
                "type": "string",
                "enum": _learning_hypothesis_decisions(
                    exploratory=exploratory,
                    has_investigation=has_investigation,
                    has_maintenance_target=has_maintenance_target,
                ),
            },
            "search_questions": {
                "type": "array",
                "items": {"type": "string", "minLength": 1, "maxLength": 1_000},
                "maxItems": 3,
            },
            "assessment": {"anyOf": [_learning_assessment_schema(), {"type": "null"}]},
            "proposal": {"anyOf": [proposal, {"type": "null"}]},
            "reason": {"type": "string", "minLength": 1},
        }
    )

    schema["title"] = "learning-hypothesis-wire-v6"
    from fyralis.providers.capability_wire import capability_schema
    cast(dict[str, object], schema["properties"])["read_coverage"] = capability_schema(
        LearningReadCoverage
    )
    return schema


def decode_learning_submission(
    envelope: object,
) -> tuple[LearningHypothesisOutput | None, list[dict[str, object]]]:
    if not isinstance(envelope, dict) or set(envelope) != {"result"}:
        return None, [{"path": "/", "message": "Provide exactly one result object."}]
    value = envelope["result"]
    allowed = {
        "decision",
        "reason",
        "assessment",
        "proposal",
        "search_questions",
        "capability_review",
        "request_assessment",
        "human_question",
        "read_coverage",
    }
    if isinstance(value, dict) and (extra := set(value) - allowed):
        return None, [
            {
                "path": "/result/" + str(key),
                "message": "Field is not part of the current submission contract.",
            }
            for key in sorted(extra)
        ]
    try:
        output = LearningHypothesisOutput.model_validate_json(json.dumps(value))
    except ValidationError as error:
        return None, [
            {
                "path": "/result/" + "/".join(map(str, item["loc"])),
                "code": item["type"],
                "message": item["msg"],
            }
            for item in error.errors(include_input=False, include_context=False, include_url=False)
        ]
    if output.decision in {
        "learned_belief",
        "investigation",
        "resolve_investigation",
        "reject_investigation",
    } and (output.assessment is None or not output.assessment.cases):
        return None, [
            {
                "path": "/result/assessment/cases",
                "message": "Submit the complete observed assessment; empty cases are "
                "an incomplete submission. Never probe with placeholders.",
            }
        ]
    return output, []


def learning_effect_schema(
    *,
    capability_review_required: bool = False,
    context: LearningHypothesisRequest | None = None,
) -> dict[str, object]:
    """Native effects quote support once and leave inapplicable scientific fields absent."""
    if context is not None:
        capability_review_required = context.capability_review_required
    text = {"type": "string", "minLength": 1}
    clause = {**text, "maxLength": 2_000}
    reference = {**text, "maxLength": 500}
    observation_fields = _object_schema({"entry_version_id": reference, "quote": clause})
    observations = {
        "type": "array",
        "minItems": 1,
        "items": observation_fields,
    }
    # Selecting an issued, completely read record means its full statement.
    # An explicit quotation remains a semantic choice of a narrower clause.
    observation_fields["required"] = ["entry_version_id"]
    related = {"type": "array", "maxItems": 64, "items": reference}
    branches = []

    def branch(decisions: list[str], properties: dict[str, object]) -> None:
        from fyralis.providers.capability_wire import capability_schema

        schema = _object_schema(
            {"decision": {"type": "string", "enum": decisions}, **properties, "reason": text}
        )
        if "related_entry_version_ids" in properties:
            cast(list[str], schema["required"]).remove("related_entry_version_ids")
        cast(dict[str, object], schema["properties"])["capability_review"] = capability_schema(
            CapabilityReview
        )
        review = cast(dict[str, Any], schema["properties"])["capability_review"]
        # Publication is an observed host receipt, never an authored judgment.
        review["properties"]["disposition"]["enum"] = ["retained", "not_supported"]
        review["properties"]["capabilities"]["items"] = {
            "type": "string",
            "pattern": "^C[1-9][0-9]*$",
        }
        if context is not None and context.capability_writes:
            cast(dict[str, object], schema["properties"]).pop("capability_review")
        cast(dict[str, object], schema["properties"])["read_coverage"] = capability_schema(
            LearningReadCoverage
        )
        for name, model in (
            ("request_assessment", CapabilityRequestAssessment),
            ("human_question", CapabilityHumanQuestion),
        ):
            if context is None or (
                context.capability_need is not None
                and (name == "request_assessment" or decisions == ["investigation"])
            ):
                cast(dict[str, object], schema["properties"])[name] = capability_schema(model)
                if name == "request_assessment":
                    bound = cast(dict[str, Any], schema["properties"])[name]
                    bound["properties"].pop("capability")
                    bound["required"].remove("capability")
                if context is not None and name == "request_assessment":
                    cast(list[str], schema["required"]).append(name)
        if capability_review_required and not (context and context.capability_writes):
            cast(list[str], schema["required"]).append("capability_review")
        branches.append(schema)

    if context is None or context.target_entry_version_id is None:
        branch(["no_candidate"], {})
    local_decisions = []
    if context is None or (
        context.investigation is not None
        and context.investigation.status == "open"
        and context.target_entry_version_id is None
    ):
        local_decisions.extend(["resolve_investigation", "reject_investigation"])
    if context is None or context.target_entry_version_id is not None:
        local_decisions.append("reviewed_without_change")
    if local_decisions:
        branch(local_decisions, {"observations": observations})
    branch(
        ["investigation"],
        {
            "observations": observations,
            "next_needed": clause,
            "related_entry_version_ids": related,
        },
    )
    branch(
        ["investigation"],
        {
            "observations": observations,
            "next_needed": clause,
            "related_entry_version_ids": related,
            "novelty_reason": clause,
        },
    )
    branch(
        ["investigation"],
        {
            "observations": observations,
            "next_needed": clause,
            "related_entry_version_ids": related,
            "reuse_investigation_id": text,
        },
    )
    for new in (True, False):
        if context is not None and new != (context.target_entry_version_id is None):
            continue
        assessment = deepcopy(_learning_assessment_schema())
        properties = cast(dict[str, Any], assessment["properties"])
        properties.pop("contribution_explanation")
        assessed_case = properties["cases"]["items"]
        assessed_case["required"].remove("falsification_test")
        assessed_case["allOf"] = [
            {
                "if": {"properties": {"counterexample": {"const": True}}},
                "then": {"properties": {"falsification_test": {"const": True}}},
                "else": {"required": ["falsification_test"]},
            }
        ]
        properties["claim_change"]["enum"] = (
            ["new"] if new else ["retained", "narrowed", "strengthened", "retired"]
        )
        if new and context is not None:
            properties.pop("claim_change")
        if not new:
            properties.pop("owner_object_id")
            properties.pop("owner_reason")
        assessment["required"] = list(properties)
        cast(list[str], assessment["required"]).remove("related_entry_version_ids")
        proposal: dict[str, object] = {
            "text": text,
            "capability": {
                "anyOf": [
                    _object_schema(
                        {
                            "strength": {"type": "string", "enum": ["weak", "moderate", "strong"]},
                            "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                        }
                    ),
                    {"type": "null"},
                ]
            },
        }
        if new:
            proposal["dimension"] = {"type": "string", "minLength": 1, "maxLength": 200}
        proposal_schema = _object_schema(proposal)
        cast(list[str], proposal_schema["required"]).remove("capability")
        branch(["learned_belief"], {"assessment": assessment, "proposal": proposal_schema})
    return {"title": "learning-effect-wire-v12", "anyOf": branches}


def learning_effect_instructions(
    *, exploratory: bool = False, context: LearningHypothesisRequest | None = None
) -> str:
    """Translate canonical output directions; retain the shared scientific policy."""
    from fyralis.semantic_loop import learning_hypothesis_instructions

    instructions = learning_hypothesis_instructions(exploratory=exploratory)
    if context is not None and context.capability_need is None:
        from fyralis.semantic_loop import CAPABILITY_NEED_GUIDANCE

        instructions = instructions.removeprefix(CAPABILITY_NEED_GUIDANCE)
    translations = (
        (
            "Use assessment.contribution_explanation for the fuller connected account and "
            "reason for its durable\nworking summary.",
            "Save the full connected account using explanation; do not repeat it in the effect.",
        ),
        ("contribution_explanation", "the saved account"),
        (
            "In reason, state\nthat working explanation, the uncertain link and why this "
            "evidence distinguishes it from\nalternatives.",
            "In Search rationale, state that working explanation, the uncertain link and why "
            "this evidence distinguishes it from alternatives.",
        ),
        (
            "For an investigation, cite the\nactual observed gap in cases[].observations even "
            "when all three roles are false.",
            "For an investigation, cite the actual observed gap in top-level observations; "
            "no scientific case roles are asserted by this local effect.",
        ),
        (
            "For investigation, reason preserves the observed partial understanding, competing "
            "explanations\nand remaining uncertainty; resolution_test describes what evidence "
            "would distinguish them next.",
            "For investigation, the saved account preserves observed partial understanding, "
            "competing explanations and uncertainty. reason explains the requested local effect; "
            "next_needed describes what evidence would distinguish the explanations next.",
        ),
        (
            "Keep those source-grounded leads and their qualifications in reason;",
            "Keep those source-grounded leads and their qualifications in the saved account;",
        ),
        (
            "Explain that judgment and cite the observed support in assessment.",
            "Explain that judgment and cite the observed support in top-level observations.",
        ),
        (
            "Return assessment for investigation, learned_belief or explicit local settlement.\n"
            "Search/no_candidate may leave it null.",
            "Return assessment only for learned_belief. Inquiry advance, opening, reuse, local "
            "settlement and unchanged review cite top-level observations. no_candidate returns "
            "only decision and reason. Search uses its native tool.",
        ),
        (
            "Use investigation for consequential unresolved truth: proposal.text is the "
            "question, and\nproposal.resolution_test names the decisive observation.",
            "Use investigation for consequential unresolved truth: the issued hypothesis is "
            "the question, and next_needed names the decisive observation.",
        ),
        ("proposal.resolution_test", "next_needed"),
        ("resolution_test", "next_needed"),
        ("with claim_change retained and a reason\nexplaining", "with a reason\nexplaining"),
        (
            "For a targeted belief, preserve its dimension and target identity. Set retire "
            "for retirement;\notherwise return its warranted replacement text.",
            "For a targeted belief, the host inherits its exact target, dimension and owner. "
            "Declare assessment.claim_change retired for retirement; otherwise return its "
            "warranted replacement text. Do not copy fixed metadata or a retire flag.",
        ),
        (
            "Use null capability for other learned beliefs and investigations.",
            "Omit capability when no scoped rating is warranted. Local inquiry effects "
            "omit capability entirely.",
        ),
        (
            "Classify the claim change as new, retained, narrowed, strengthened or retired.",
            "For maintenance, classify the claim change as retained, narrowed, strengthened "
            "or retired. For a new belief, the host derives its fixed new marker; omit it.",
        ),
        (
            "Choose the owner from issued candidates by whose property, behavior or question "
            "the claim concerns.",
            "For a new belief, choose the owner from issued candidates by whose property, "
            "behavior or question the claim concerns. The host preserves a maintenance "
            "target's issued owner.",
        ),
        (
            "Return only the schema. Empty arrays and null proposal fields are used when "
            "irrelevant.",
            "Submit only fields applicable to the selected native effect schema; omit "
            "irrelevant branches and null placeholders.",
        ),
        (
            "Use decision=search and one to three search_questions to distinguish the accounts, "
            "checking the\nuncertain connection, contrary evidence, superseding decisions or "
            "compatible alternatives.",
            "Call search_state_history with one to three concrete questions to distinguish "
            "the accounts, checking the uncertain connection, contrary evidence, superseding "
            "decisions or compatible alternatives.",
        ),
        (
            "quote issued observed State in its assessment, mark unresolved\ncases as "
            "non-grounding, and keep the question distinct from the proposed explanation.",
            "quote issued observed State in top-level observations, and keep the question "
            "distinct from the proposed explanation. These observations do not establish "
            "a learned belief.",
        ),
        (
            "For an inquiry, preserve the issued original question; reason is its working "
            "summary and\nnext_needed is the revisable next evidence need.",
            "For an inquiry, inherit the issued original question. Save its full account once; "
            "reason summarizes the effect and next_needed is the revisable next evidence need.",
        ),
        (
            "Return the response schema. For Search use null assessment/proposal; put the "
            "working explanation\nand discriminating rationale in reason.",
            "Use the native tools and selected effect schema. For Search put the working "
            "explanation and discriminating rationale in rationale, then inspect the returned "
            "material before choosing an effect.",
        ),
    )
    for canonical, native in translations:
        instructions = instructions.replace(canonical, native)
    instructions = instructions.replace(
        "request_assessment with the exact issued capability version, status,\n",
        "request_assessment with status; the host binds the fixed requested capability from "
        "the issued context. Supply ",
    )
    capability_review = (
        "After publication the host binds committed receipts; omit capability_review. "
        "Use publish_learning_capabilities for any substantive new capability revision. "
        if context is not None and context.capability_writes
        else "When the question's schema requests capability_review, review supported operating "
        "knowledge independently of this research effect: retain exact issued capabilities, "
        "or cite observations explaining why none is supported. After publication the host "
        "binds committed receipts; omit capability_review. "
    )
    return (
        "NATIVE LEARNING EFFECTS — wire12\n"
        + capability_review
        + "An unresolved "
        "scientific explanation does not invalidate supported descriptive work mechanics. "
        "A published review reports committed writes, including maps visibly needing review; "
        "it does not certify current availability. Retained reviews require fresh active records. "
        "Use superseding_entry_version_ids to read changed support before describing current "
        "capabilities; retain historical citations with their scope. Explicit read_coverage "
        "persists within this question; override it when the claim's required scope changes. "
        "Save the complete source-grounded account once using explanation. The host binds "
        "that exact saved account to the effect; never copy it into an assessment. "
        "Case, comparison and positive-publication requirements below apply to learned_belief "
        "effects. Local inquiry and unchanged-review effects select exact observed clauses "
        "in observations without case/comparison boilerplate. Omit quote to select the full "
        "observed statement; provide an exact clause when selecting narrower support or a "
        "statement exceeds the issued quote limit. New inquiry opening supplies "
        "novelty_reason; reuse supplies reuse_investigation_id; advance inherits the issued "
        "inquiry. next_needed is the inquiry's decisive remaining evidence need. "
        "The host inherits exact selected target identity, owner and dimension. New learned "
        "ownership, case separation and contribution remain model judgments. For a new belief, "
        "the host sets claim_change=new; omit that fixed marker. For maintenance, choose the "
        "explicit claim change. Omit absent capability ratings and empty related references. "
        "For an assessed counterexample, omit the implied falsification_test flag; the host "
        "sets it true. Other cases still choose their actual falsification role. "
        "Use the supplied effect schema and native tools.\n\n" + instructions
    )


def learning_effect_path(path: object) -> str:
    """Project canonical adapter locations onto the original ordered native clauses."""
    value = re.sub(
        r"/assessment/cases/(\d+)/observations/(\d+)(?=/|$)",
        lambda match: f"/observations/{int(match[1]) * 64 + int(match[2])}",
        str(path),
    )
    value = re.sub(r"/assessment/cases/\d+/observations(?=/|$)", "/observations", value)
    for canonical, native in (
        ("/assessment/related_entry_version_ids", "/related_entry_version_ids"),
        ("/proposal/resolution_test", "/next_needed"),
        ("/proposal/novelty_reason", "/novelty_reason"),
        ("/proposal/reuse_investigation_id", "/reuse_investigation_id"),
    ):
        value = value.replace(canonical, native)
    return value


def learning_effect_phase_issues(
    envelope: object, context: LearningHypothesisRequest
) -> list[dict[str, object]]:
    """Explain known host-owned fields equally before strict admission and after decoding.

    Only inspect field presence. Raw/unknown reference values never issue handles,
    add support, widen authority or change any rejected semantic draft.
    """
    if not isinstance(envelope, dict) or not isinstance(envelope.get("result"), dict):
        return []
    value = envelope["result"]
    if context.capability_writes and "capability_review" in value:
        return [
            {
                "path": "/result/capability_review",
                "code": "committed_capability_review_is_host_owned",
                "message": "Remove capability_review and resubmit the unchanged research effect. "
                "The host binds the exact committed publication receipt. To change capability "
                "meaning or suitability, use publish_learning_capabilities before finalizing.",
            }
        ]
    request_assessment = value.get("request_assessment")
    if (
        context.capability_need is not None
        and isinstance(request_assessment, dict)
        and "capability" in request_assessment
    ):
        return [{
            "path": "/result/request_assessment/capability",
            "code": "requested_capability_target_is_host_owned",
            "message": "Remove capability and resubmit the unchanged request assessment. "
            "The host binds the exact current issued target; keep status, support and limits.",
        }]
    return []


def decode_learning_effect(
    envelope: object, context: LearningHypothesisRequest
) -> tuple[LearningHypothesisOutput | None, list[dict[str, object]]]:
    """Compile one native effect into the existing canonical judgment, with no new admission."""
    if (
        not isinstance(envelope, dict)
        or set(envelope) != {"result"}
        or not isinstance(envelope["result"], dict)
    ):
        return None, [{"path": "/", "message": "Provide exactly one result object."}]
    if phase_issues := learning_effect_phase_issues(envelope, context):
        return None, phase_issues
    value = envelope["result"]
    decision = value.get("decision")
    common = {
        "decision",
        "reason",
        "capability_review",
        "request_assessment",
        "human_question",
        "read_coverage",
    }
    allowed = {
        "no_candidate": common,
        "investigation": common
        | {
            "observations",
            "next_needed",
            "related_entry_version_ids",
            "novelty_reason",
            "reuse_investigation_id",
        },
        "resolve_investigation": common | {"observations"},
        "reject_investigation": common | {"observations"},
        "reviewed_without_change": common | {"observations"},
        "learned_belief": common | {"assessment", "proposal"},
    }
    if not isinstance(decision, str) or decision not in allowed:
        return None, [
            {
                "path": "/result/decision",
                "message": "Select an explicit supported effect; Search has its own tool.",
            }
        ]
    if context.capability_need is None:
        allowed[decision] -= {"request_assessment", "human_question"}
    elif decision != "investigation":
        allowed[decision] -= {"human_question"}
    if decision == "no_candidate" and context.target_entry_version_id is not None:
        return None, [
            {
                "path": "/result/decision",
                "message": "Targeted maintenance requires an explicit disposition of the "
                "selected belief: review the changed support without change, revise/retire "
                "the claim, or retain a supported unresolved inquiry.",
            }
        ]
    if decision in {"resolve_investigation", "reject_investigation"} and (
        context.investigation is None
        or context.investigation.status != "open"
        or context.target_entry_version_id is not None
    ):
        return None, [{
            "path": "/result/decision",
            "message": "Local settlement requires an issued open inquiry without targeted "
            "maintenance. Choose this question's applicable effect.",
        }]
    extra = set(value) - allowed[decision]
    if extra:
        return None, [
            {"path": "/result/" + key, "message": "Field is inapplicable to this effect."}
            for key in sorted(extra)
        ]
    target = next(
        (
            entry
            for entry in context.active_synthesized_entries
            if entry.entry_version_id == context.target_entry_version_id
        ),
        None,
    )
    if decision != "no_candidate" and context.working_explanation is None:
        return None, [
            {
                "path": "/result",
                "message": "Save the complete working account before submitting this effect.",
            }
        ]
    # The complete model-authored account remains in the durable question context. The
    # canonical adapter refers to those exact bytes instead of copying or shortening it.
    account_reference = (
        "Saved Learning account sha256: "
        + hashlib.sha256(context.working_explanation.encode("utf-8")).hexdigest()
        if context.working_explanation is not None
        else None
    )
    canonical: dict[str, Any] = {"decision": decision, "reason": value.get("reason")}
    for name in ("capability_review", "request_assessment", "human_question", "read_coverage"):
        if name in value:
            canonical[name] = value[name]
    if context.capability_writes:
        committed = CapabilityReview.from_committed(
            context.capability_writes,
            context.capability_context,
        )
        assert committed is not None
        canonical["capability_review"] = committed.model_dump(mode="json")
    if context.capability_need is not None and isinstance(
        canonical.get("request_assessment"), dict
    ):
        assessment = dict(canonical["request_assessment"])
        try:
            target_reference = context.capability_need.assessment_target(
                context.capability_context
            )
        except ValueError as error:
            return None, [
                {
                    "path": "/result/request_assessment",
                    "message": str(error),
                }
            ]
        assessment["capability"] = target_reference.model_dump(mode="json")
        canonical["request_assessment"] = assessment
    capability_issues: list[dict[str, object]] = []
    if context.capability_review_required or "capability_review" in canonical:
        try:
            review = (
                CapabilityReview.model_validate_json(json.dumps(canonical["capability_review"]))
                if canonical.get("capability_review") is not None
                else None
            )
            validate_capability_review(
                review,
                statements={
                    e.entry_version_id: e.statement
                    for t in (
                        *context.trajectories,
                        *(t for r in context.search_rounds for t in r.trajectories),
                    )
                    for e in t.entries
                },
                views=context.capability_context,
                writes=context.capability_writes,
            )
        except ValueError as error:
            capability_issues = [{"path": "/result/capability_review", "message": str(error)}]
            if context.capability_need is None:
                return None, capability_issues
    if decision == "learned_belief":
        if context.target_entry_version_id is not None and target is None:
            return None, [
                {
                    "path": "/result/decision",
                    "message": "The exact selected belief target must be issued before its "
                    "maintenance effect.",
                }
            ]
        if not isinstance(value.get("assessment"), dict) or not isinstance(
            value.get("proposal"), dict
        ):
            return None, [
                {
                    "path": "/result",
                    "message": "A learned effect requires its scientific assessment and "
                    "claim proposal.",
                }
            ]
        assessment = dict(value["assessment"])
        proposal = dict(value["proposal"])
        assessment_allowed = set(LearningMeaningAssessment.model_fields) - {
            "contribution_explanation"
        }
        if context.target_entry_version_id is None:
            assessment_allowed -= {"claim_change"}
        if target is not None:
            assessment_allowed -= {"owner_object_id", "owner_reason"}
        forbidden_assessment = set(assessment) - assessment_allowed
        forbidden_proposal = set(proposal) - (
            {"text", "capability", "dimension"} if target is None else {"text", "capability"}
        )
        if forbidden_assessment or forbidden_proposal:
            return None, [
                {
                    "path": f"/result/{parent}/{key}",
                    "message": "Remove copied target metadata or this inapplicable field.",
                }
                for parent, keys in (
                    ("assessment", forbidden_assessment),
                    ("proposal", forbidden_proposal),
                )
                for key in sorted(keys)
            ]
        if target is None:
            assessment["claim_change"] = "new"
        elif assessment.get("claim_change") not in {
            "retained", "narrowed", "strengthened", "retired"
        }:
            return None, [
                {
                    "path": "/result/assessment/claim_change",
                    "message": "Choose the explicit claim change for a new belief or the selected "
                    "maintenance target.",
                }
            ]
        assessment["contribution_explanation"] = account_reference
        assessment.setdefault("related_entry_version_ids", [])
        if isinstance(assessment.get("cases"), list):
            assessment["cases"] = [
                dict(case, falsification_test=True)
                if isinstance(case, dict)
                and case.get("counterexample") is True
                and "falsification_test" not in case
                else case
                for case in assessment["cases"]
            ]
        if target is not None:
            assessment.update(
                owner_object_id=target.owner_object_id,
                owner_reason="Owner inherited from the exact selected target.",
            )
            proposal.update(
                target_entry_version_id=target.entry_version_id, dimension=target.dimension
            )
        proposal["retire"] = assessment.get("claim_change") == "retired"
        canonical.update(assessment=assessment, proposal=proposal)
    elif decision != "no_candidate":
        observations = value.get("observations")
        if not isinstance(observations, list) or not observations:
            return None, [
                {
                    "path": "/result/observations",
                    "message": "Cite nonempty exact observed support for this effect.",
                }
            ]
        statements = {
            entry.entry_version_id: entry.statement
            for history in (*context.trajectories,
                            *(t for r in context.search_rounds for t in r.trajectories))
            for entry in history.entries
        }
        selected = []
        for index, reference in enumerate(observations):
            if isinstance(reference, dict) and "quote" not in reference:
                identifier = reference.get("entry_version_id")
                if not isinstance(identifier, str) or identifier not in statements:
                    return None, [{
                        "path": f"/result/observations/{index}/entry_version_id",
                        "code": "unissued_observation_state",
                        "message": "Select a current issued observed-State record, not "
                                   "synthesized context or an unknown reference.",
                    }]
                statement = statements[identifier]
                if len(statement) > 2_000:
                    return None, [{
                        "path": f"/result/observations/{index}/quote",
                        "code": "quote_required_for_long_observation",
                        "message": "This full statement exceeds the quote limit. Select an "
                                   "exact observed clause of at most 2000 characters.",
                    }]
                reference = {**reference, "quote": statement}
            selected.append(reference)
        observations = selected
        if decision == "reviewed_without_change" and target is None:
            return None, [
                {
                    "path": "/result/decision",
                    "message": "Unchanged review requires the exact selected belief target.",
                }
            ]
        if decision == "investigation" and (
            not isinstance(value.get("next_needed"), str) or not value["next_needed"]
        ):
            return None, [
                {
                    "path": "/result/next_needed",
                    "message": "Name the decisive evidence still needed for the inquiry.",
                }
            ]
        # These legacy fields are inapplicable adapter metadata: no positive comparison,
        # independent case, grounding or falsification assertion is proposed by this effect.
        canonical["assessment"] = {
            "claim_change": "retained" if decision == "reviewed_without_change" else "new",
            "comparison_unit": "Observed support for the requested local effect; "
            "no positive comparison declared.",
            "cases": [
                {
                    "scope": "Ordered local observations; adapter grouping asserts no "
                    "case separation",
                    "observations": observations[offset : offset + 64],
                    "grounding": False,
                    "falsification_test": False,
                    "counterexample": False,
                }
                for offset in range(0, len(observations), 64)
            ],
            "case_separation": "No independent-case claim is proposed.",
            "contribution": "additional_understanding",
            "contribution_explanation": account_reference,
            "related_entry_version_ids": value.get("related_entry_version_ids", []),
            "owner_object_id": target.owner_object_id
            if target is not None and decision == "reviewed_without_change"
            else None,
            "owner_reason": "Inherited selected target; local inquiry support grants no new "
            "learned owner.",
        }
        if decision == "investigation":
            canonical["proposal"] = {
                "text": context.hypothesis,
                "resolution_test": value.get("next_needed"),
                "novelty_reason": value.get("novelty_reason"),
                "reuse_investigation_id": value.get("reuse_investigation_id"),
            }
    output, issues = decode_learning_submission({"result": canonical})
    if output is not None:
        try:
            validate_capability_need_result(context, output)
        except ValueError as error:
            issues.append({"path": "/result/request_assessment", "message": str(error)})
    issues = [*capability_issues, *issues]
    if issues:
        output = None
    if issues and decision in {
        "investigation",
        "resolve_investigation",
        "reject_investigation",
        "reviewed_without_change",
    }:
        for issue in issues:
            issue["path"] = learning_effect_path(issue.get("path", ""))
    return output, issues


def learning_effect_policy_issues(
    context: LearningHypothesisRequest, output: LearningHypothesisOutput
) -> list[dict[str, object]]:
    """Reuse declared admission after native material/reference checks, before acknowledgement."""
    if output.decision == "learned_belief":
        assert output.assessment is not None and output.proposal is not None
        target = next(
            (
                entry
                for entry in context.active_synthesized_entries
                if entry.entry_version_id == output.proposal.target_entry_version_id
            ),
            None,
        )
        meaning = assess_learning_meaning(
            output.assessment,
            observed_statements={
                entry.entry_version_id: entry.statement
                for history in context.trajectories
                for entry in history.entries
            },
            related_entry_ids=frozenset(
                entry.entry_version_id
                for history in context.trajectories
                for entry in history.entries
            )
            | frozenset(entry.entry_version_id for entry in context.active_synthesized_entries),
            owner_ids=frozenset(owner.object_id for owner in context.owner_candidates),
            operation="close"
            if output.proposal.retire
            else "revise"
            if output.proposal.target_entry_version_id is not None
            else "add",
            target_entry_version_id=output.proposal.target_entry_version_id,
            target_owner_id=target.owner_object_id if target is not None else None,
        )
        reference_errors = {
            "unissued_observation_state",
            "observation_quote_not_supported",
            "unissued_related_state",
            "unissued_learning_owner",
            "learning_lifecycle_owner_changed",
            "learning_lifecycle_target_required",
            "learning_add_cannot_target_existing_belief",
        }
        # Reference/quote mistakes still reach the existing scoped correction boundary.
        # With valid references, reject only the unchanged declared publication policy
        # before acknowledging. The authoritative writer checks it again on execution.
        if meaning.rejection_reasons and not reference_errors.intersection(
            meaning.rejection_reasons
        ):
            return [
                {
                    "path": "/result/assessment",
                    "code": "learning_positive_policy_not_satisfied",
                    "rejection_reasons": list(meaning.rejection_reasons),
                    "message": "Existing learned admission rejected this declared assessment: "
                    + ", ".join(meaning.rejection_reasons)
                    + ". Preserve actual evidence; do not invent cases or tests. Correct the "
                    "assessment only when warranted, or choose a supported local/nonwriting "
                    "effect subject to the selected question and exact-target obligations.",
                }
            ]
    return []


def learning_publication_review_schema() -> dict[str, object]:
    """Only mutable inquiry-admission metadata, never acknowledged research fields."""
    from fyralis.semantic_loop import LearningPublicationReviewDecision

    return LearningPublicationReviewDecision.model_json_schema()


def decode_publication_review_submission(
    envelope: object, view: dict[str, Any]
) -> tuple[LearningHypothesisOutput | None, list[dict[str, object]]]:
    from fyralis.semantic_loop import (
        LearningInquiryReviewRepair,
        LearningPublicationReviewDecision,
        apply_publication_review_decision,
    )

    if not isinstance(envelope, dict) or set(envelope) != {"result"}:
        return None, [
            {"path": "/arguments", "message": "Submit only the publication review result."}
        ]
    try:
        decision = LearningPublicationReviewDecision.model_validate(envelope["result"])
        repair = LearningInquiryReviewRepair.model_validate_json(
            json.dumps(
                {
                    "rejected_response_json": json.dumps(view["acknowledged_response"]),
                    "candidates": view["candidates"],
                    "access_compartments": view["access_compartments"],
                }
            )
        )
        return apply_publication_review_decision(repair, decision), []
    except (ValueError, TypeError, KeyError) as error:
        return None, [{"path": "/result", "message": str(error)}]
