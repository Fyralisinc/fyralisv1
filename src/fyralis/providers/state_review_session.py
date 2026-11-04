"""Native mechanical staging adapter for both existing State wire envelopes."""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from fyralis.semantic_loop import (
    BeliefReconciliationRequest,
    SemanticToolName,
    StateChangeReview,
    question_review,
)
from fyralis.semantic_loop.state_change_review import apply_path_replacements


def restore_truncated_belief_refs(
    value: dict[str, Any], issued_by_owner: Mapping[str, set[str]]
) -> dict[str, Any]:
    """Restore only one missing final character of a uniquely issued State ID."""
    result = copy.deepcopy(value)
    response = result.get("response")
    if not isinstance(response, dict):
        return result
    for owner in response.get("objects", []):
        if not isinstance(owner, dict):
            continue
        owner_token = owner.get("object")
        if not isinstance(owner_token, str):
            continue
        choices = issued_by_owner.get(owner_token, set())
        for row in owner.get("beliefs", []):
            if not isinstance(row, dict):
                continue
            token = row.get("belief")
            if not isinstance(token, str) or not token.startswith("olste_") or token in choices:
                continue
            matches = [
                issued
                for issued in choices
                if len(issued) == len(token) + 1 and issued.startswith(token)
            ]
            if len(matches) == 1:
                row["belief"] = matches[0]
    return result

GUIDANCE = """
MECHANICAL STATE VALIDATION
Compare source meaning with issued existing State during your reasoning, before proposing changes.
The host validates wire structure, issued handles, Evidence access and writable targets; it does
not judge semantic agreement or require a second semantic review. Use issued handles; shared
exact-preissued Objects can be staged with identity in one submission. Resolve other identities
before staging their State. Search only for missing information needed for your judgment.
Use stage_state_changes(submission:<complete proposed final envelope>) before finalizing when
canonical validation or Goal updates are enabled. Staging does not publish. A valid proposal returns
settled:true and a draft_digest immediately, without comparison checklists or acknowledgements.
Errors leave the prior valid proposal intact but unfinalizable until repair. After a rejection, use
amend_state_changes(amendment:{repair_digest:<repair_digest>,replacements:[]}) to change
only affected fields. Path replacements are {path:["response",<field>,<index or field>,...],
value:<replacement>} or {path:[...],remove:true}; use an index equal to array length to append.
The same paths work with digest:<draft_digest> for a settled proposal. Belief-only legacy rows are
{object:<issued Object handle>,belief_index:<index>,belief:<complete belief or null>}; index equal
to the current Object belief count appends. Historical source-review drafts retain their issued
evidence/candidate_index/candidate amendment shape. Do not send acknowledgements.
A rejected proposal returns repair_digest: use it instead of digest in amend_state_changes to
replace only affected rows, preserving the rest. A complete corrected proposal may also be
restaged; it must pass validation under the current context. If the first belief envelope
cannot be parsed, the host returns
resubmit_allowed:true instead of a repair digest; submit the corrected complete envelope then.
A repair digest cannot finalize anything.
A State answer's wording does not create Object links. The selected owner and cited issued
Evidence carry the explicit write context. Review meaning against the source before staging.
query:{} retrieves the full pending submission only after recovery. A fresh batch starts with
no pending State draft; do not read one before staging or receiving a rejection. During the same
session it
returns brief feedback and available Object handles. After recovery, read the pending
draft and correct it or restage it for current-context validation; prior approval is not authority.
Within the same conversation, the rejected submission and feedback are already visible: amend
the affected paths. Read a draft only after recovery or when you need its exact stored content.
Keep valid State when correcting an unsupported optional Goal link. Use original source grounding,
not familiar names from existing State. Inquiry lookup IDs grant reuse-only authority, not an
activated Investigation handle. No capability is granted by staging or lookup.
Finalize only {"result":{"reviewed_draft":"<draft_digest>"}} after successful staging. Do not
regenerate the operations in final output. If identity is accepted while a proposal is pending,
the host rebases and revalidates its State under the newly issued context, returning
state_review_after_identity. Use its fresh draft_digest if settled, or its repair_digest to amend
remaining errors. The latest settled draft digest can amend after Search; the host rebases and
validates that amendment, returning a new digest. An old digest cannot finalize changed context.
After saved-draft recovery, restaging is allowed. Commit-time access and concurrency checks
still apply.
Tool staging takes the complete envelope directly, without a result wrapper. Ordinary shape:
{"submission":{"response":{"kind":"finalize","objects":[],"open_investigations":[],
"investigation_decisions":[]}}}
Include goal_updates INSIDE response when required by the issued
schema. In a shared batch, response and identity_batch are siblings; use identity_batch:null
when no identity decisions are needed. An omitted identity_batch is treated as null. Current
direct submissions
do not include source_reviews or goal_assessments; follow the issued schema for historical replay.
Path amendments may replace identity_batch at its root. For a shared exact-preissued existing
Object, stage identity_batch and State together using
the issued State handle. For a new Object, stage its creation with initial State and Goals using
its source-qualified local reference. Apply identity first only when an existing Object's
current State or Goals were not issued; then stage with identity_batch:null.
When open_investigation is disabled use [];
otherwise obey its issued allowance. Mechanical validity is not proof of semantic quality.
"""


NATIVE_GUIDANCE = """
NATIVE JOINT SUBMISSION
Read the source meaning and relevant issued State/Goals before proposing changes. Return one
complete final result: {"result":{"response":<State and Goal decisions>,
"identity_batch":<identity decisions or null>}}. Propose creation and its State/Goals together
using S1/N1 references. Use lookup_objects for missing existing candidates and their State.
Trusted code resolves identity, checks structure, handles, access and writable scope, and saves.
No separate identity-commit, staging or review call is needed to complete a valid final proposal.
Preserve material mechanisms, constraints, numerical limits, attribution and uncertainty. When
separating owners or revising an answer, retain supported details that still apply elsewhere.
State and Goals express different meanings; retain continuing intended outcomes in Goals even
when their current progress is also State. A company background Goal requires no person or date.
Search only when a material missing fact could change this judgment. For missing context in a
known document or meeting, first use search_memory with "read <source URL> about <missing topic>".
This searches only that frozen document's sections. Reads are budgeted; use breadth:"expanded"
if needed and do not treat a truncated read as complete. Broaden only if needed.
Use short topic questions for broader Search; an irrelevant result does not settle the question.
Optional stage_state_changes is for checking a concrete uncertain envelope or recovering a draft,
not a required second semantic pass. Its submission is the complete envelope without result.
After settled:true, immediately return {"result":{"reviewed_draft":"<draft_digest>"}} unless
you identify a concrete source error. Do not reopen a successful draft for another general review.
A host repair continues this same conversation. Correct the reported fields using its exact
source and proposal paths; prior tools, source text and your previous proposal remain available.
After an actual rejection, amend only affected paths using repair_digest, or restage a complete
corrected proposal. Existing valid parts and accepted identities remain. read_state_draft is for
recovery; do not request it at the start of a fresh batch. An identity correction refreshes the
draft digest; finalize that current digest. Canonical admission and commit-time checks still apply.
"""


@dataclass(frozen=True)
class StateValidationFeedback:
    errors: tuple[str, ...]
    invalid_envelope: bool = False


def terminal_schema(base: dict[str, Any], *, require_review: bool = False) -> dict[str, Any]:
    result = copy.deepcopy(base)
    definitions = result.pop("$defs", {})
    return {
        "type": "object",
        **({"$defs": definitions} if not require_review else {}),
        "additionalProperties": False,
        "required": ["result"],
        "properties": {
            "result": {
                "anyOf": [
                    *([] if require_review else [result]),
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["reviewed_draft"],
                        "properties": {"reviewed_draft": {"type": "string", "minLength": 1}},
                    },
                ]
            }
        },
    }


class StateReviewSession:
    def __init__(
        self,
        current_request: Callable[[], BeliefReconciliationRequest],
        *,
        ordinary: bool = False,
        unique_native_belief_suffix_repair: bool = False,
        validator: Callable[
            [dict[str, Any], BeliefReconciliationRequest],
            tuple[str, ...] | StateValidationFeedback,
        ]
        | None = None,
        checkpoint: Callable[[dict[str, Any]], None] | None = None,
        restored: dict[str, Any] | None = None,
    ) -> None:
        self._request = current_request
        self._ordinary = ordinary
        self._unique_native_belief_suffix_repair = unique_native_belief_suffix_repair
        self._validator = validator
        self._core = StateChangeReview()
        self._response_fields: frozenset[str] | None = None
        self._checkpoint = checkpoint
        self._pending = copy.deepcopy(restored)
        self._restored_pending = restored is not None
        self.tools = {"stage": self.stage, "amend": self.amend, "read": self.read}

    def read(self, query: dict[str, Any]) -> dict[str, Any]:
        """Return only requested source rows; stored proposals grant no publication authority."""
        if set(query) - {"evidence"}:
            raise ValueError("unknown draft query field")
        if self._pending is None:
            raise ValueError("no pending State proposal")
        selected = query.get("evidence")
        if selected is not None and (
            not isinstance(selected, list) or not all(isinstance(e, str) for e in selected)
        ):
            raise ValueError("evidence must be a list of source handles")
        if selected is None and not self._restored_pending:
            pending_payload = self._pending["payload"]
            return {
                "repair_digest": self._repair_digest(),
                "feedback": self._pending["feedback"],
                **(
                    {
                        "available_evidence": [
                            row["evidence"] for row in pending_payload["source_reviews"]
                        ]
                    }
                    if "source_reviews" in pending_payload
                    else {
                        "available_objects": [
                            row["object"]
                            for row in (
                                pending_payload.get("response", {}).get("objects", [])
                                if isinstance(pending_payload.get("response"), dict)
                                else []
                            )
                            if isinstance(row, dict) and "object" in row
                        ]
                    }
                ),
                "instructions": "The complete rejected submission is already in this "
                "conversation. Use its repair_digest to amend affected paths. "
                "A full read is for recovery.",
                "requires_validation": True,
            }
        payload = copy.deepcopy(self._pending["payload"])
        if selected is not None and "source_reviews" in payload:
            payload = {
                "source_reviews": [
                    r for r in payload.get("source_reviews", []) if r["evidence"] in selected
                ]
            }
        elif selected is not None:
            raise ValueError("direct drafts do not have source rows; use query:{}")
        return {
            "repair_digest": self._repair_digest(),
            "submission": payload,
            "feedback": self._pending["feedback"],
            "requires_validation": True,
        }

    def _repair_digest(self) -> str:
        return hashlib.sha256(json.dumps(self._pending, sort_keys=True).encode()).hexdigest()

    def _remember(self, payload: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        saved = {"payload": copy.deepcopy(payload), "feedback": copy.deepcopy(result)}
        if self._checkpoint is not None:
            self._checkpoint(saved)
        self._pending = None if result.get("settled") else saved
        if self._pending is not None:
            result = {**result, "repair_digest": self._repair_digest()}
        return result

    def restart_after_terminal_identity_rejection(self) -> None:
        """Host-only new attempt; discard the unpublished draft."""
        self._core = StateChangeReview()
        self._response_fields = None
        self._pending = None

    def rebase_after_identity_acceptance(self) -> dict[str, Any] | None:
        """Revalidate an unpublished proposal after identity changes the issued context."""
        if self._pending is None and not self._core.has_draft:
            return None
        payload = copy.deepcopy(
            self._pending["payload"] if self._pending is not None else self._core.proposal()
        )
        payload["identity_batch"] = None
        return self._submit(payload)

    def stage(self, payload: dict[str, Any]) -> dict[str, Any]:
        # Rejected drafts have no write authority. A complete replacement goes
        # through the same current-context validation as a scoped amendment.
        return self._submit(payload)

    def _submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            result = self._stage(payload)
        except (ValueError, KeyError, TypeError) as error:
            if "response" not in payload and "source_reviews" not in payload:
                raise  # No proposal envelope exists to amend locally.
            result = self._rejection((str(error),), payload)
        if (
            result.pop("invalid_envelope", False)
            and self._pending is None
            and not self._core.has_draft
        ):
            # A first parser-reported wire mistake has no valid draft to protect. Let the model
            # submit a corrected complete envelope instead of locking an unparseable one.
            result["resubmit_allowed"] = True
            result["instructions"] = (
                "Invalid first belief envelope; submit a corrected complete proposal."
            )
            return result
        self._restored_pending = False
        return self._remember(payload, result)

    def _stage(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = self._request()
        for attempt in range(2):
            reviewed = self._to_reviewed(payload, request)
            # Canonical admission checks issued handles and Evidence below. Do not
            # reject a model decision by interpreting words in State or comparing
            # timestamps in separate State and Goal proposals.
            assessment = reviewed["response"].get("investigation_assessment")
            investigation_errors: list[dict[str, Any]] = []
            if (
                isinstance(assessment, dict)
                and assessment.get("disposition") == "covered_existing"
                and assessment.get("covered_investigation")
                not in {item.handle.token for item in request.activated_investigations}
            ):
                investigation_errors.append(
                    {
                        "unissued_activated_handle": assessment.get("covered_investigation"),
                        "issued_activated_handles": [
                            item.handle.token for item in request.activated_investigations
                        ],
                    }
                )
            admission_feedback = self._validation_errors(reviewed, request)
            admission_errors = admission_feedback.errors
            if investigation_errors or admission_errors:
                result = self._rejection(admission_errors, reviewed)
                if admission_feedback.invalid_envelope:
                    result["invalid_envelope"] = True
                if investigation_errors:
                    result["investigation_errors"] = investigation_errors
                    result.setdefault("repair_paths", []).append(
                        ["response", "investigation_assessment"]
                    )
                    result["instructions"] += (
                        " covered_existing requires an issued activated Investigation handle; "
                        "lookup IDs have reuse-only authority."
                    )
                return result
            # A validator can issue additional context while checking a proposal.
            # Hash the validated, settled context, not the view from before validation.
            current_request = self._request()
            if current_request == request:
                break
            if attempt:
                return self._rejection(("review context changed during validation",), reviewed)
            request = current_request
        packet = self._core.stage(reviewed, request)
        self._response_fields = frozenset(reviewed["response"])
        return packet

    def amend(self, value: dict[str, Any]) -> dict[str, Any]:
        if set(value) - {"digest", "repair_digest", "replacements"}:
            raise ValueError("unknown State amendment field")
        # A rejected first stage has no draft_digest. Native models have repeatedly
        # copied the returned repair_digest into digest; accept that exact digest
        # only while the rejected proposal is still pending and no draft exists.
        if (
            "digest" in value
            and not self._core.has_draft
            and self._pending is not None
            and value["digest"] == self._repair_digest()
        ):
            value = {"repair_digest": value["digest"], "replacements": value.get("replacements")}
        if "repair_digest" in value:
            if (
                "digest" in value
                or self._pending is None
                or value["repair_digest"] != self._repair_digest()
            ):
                raise ValueError("stale or unknown repair digest")
            replacements = value.get("replacements") or []
            if not isinstance(replacements, list) or not all(
                isinstance(edit, dict) for edit in replacements
            ):
                raise ValueError("State repair replacements must be a list")
            if replacements and any("path" in edit for edit in replacements):
                if not all("path" in edit for edit in replacements):
                    raise ValueError("do not mix path and belief amendments")
                return self._submit(apply_path_replacements(self._pending["payload"], replacements))
            candidate = StateChangeReview()
            request = self._request()
            packet = candidate.stage(self._to_reviewed(self._pending["payload"], request), request)
            candidate.amend(packet["draft_digest"], replacements)
            return self._submit(candidate.proposal())
        if self._pending is not None:
            if not self._core.has_draft:
                raise ValueError("no State draft is staged; use the pending repair_digest")
            raise ValueError(
                "A rejected State proposal is pending; amend its repair_digest, not an older draft"
            )
        request = self._request()
        if self._response_fields is not None:
            self._check_response_fields(self._response_fields, request)
        replacements = value.get("replacements") or []
        prior_digest = self._core.draft_digest
        if replacements and any("path" in edit for edit in replacements):
            if not isinstance(replacements, list) or not all(
                isinstance(edit, dict) and "path" in edit for edit in replacements
            ):
                raise ValueError("do not mix path and belief amendments")
            candidate = copy.deepcopy(self._core)
            packet = candidate.refresh(request)
            if value["digest"] not in {prior_digest, packet["draft_digest"]}:
                raise ValueError("stale or unknown State draft digest")
            return self._submit(apply_path_replacements(candidate.proposal(), replacements))
        candidate = copy.deepcopy(self._core)
        refreshed = candidate.refresh(request)
        if value["digest"] not in {prior_digest, refreshed["draft_digest"]}:
            raise ValueError("stale or unknown State draft digest")
        packet = candidate.amend(refreshed["draft_digest"], value.get("replacements"))
        feedback = self._validation_errors(candidate.proposal(), request)
        if feedback.errors:
            return self._remember(
                candidate.proposal(), self._rejection(feedback.errors, candidate.proposal())
            )
        self._core = candidate
        return self._remember(candidate.proposal(), packet)

    def _validation_errors(
        self, payload: dict[str, Any], request: BeliefReconciliationRequest
    ) -> StateValidationFeedback:
        if self._validator is None:
            return StateValidationFeedback(())
        try:
            result = self._validator(payload, request)
            return (
                result
                if isinstance(result, StateValidationFeedback)
                else StateValidationFeedback(result)
            )
        except (ValueError, KeyError, TypeError) as error:
            message = str(error)
            return StateValidationFeedback(
                (message,),
                invalid_envelope=message.startswith(
                    "reconciled belief decision has an invalid envelope"
                ),
            )

    def _rejection(self, errors: tuple[str, ...], payload: dict[str, Any]) -> dict[str, Any]:
        recovery = (
            "The prior settled draft is unchanged but cannot finalize while this rejection "
            "is pending. Amend the rejected proposal with repair_digest."
            if self._core.has_draft
            else "No State draft exists. Use the returned repair_digest in amend_state_changes "
            "to replace affected paths. A draft_digest exists only after settled:true."
        )
        return {
            "settled": False,
            "admission_errors": errors,
            "repair_paths": [],
            "instructions": "Proposal was not frozen or changed. Correct these canonical "
            "admission errors, preserving valid State and Goal decisions. "
            "Use issued handles or a joint creation's source-qualified local reference; "
            "apply identity first when existing context has not been issued. "
            "Use path replacements for Goal, Investigation, response-field or State edits. "
            + recovery
            + " Do not repeat an unchanged rejected proposal.",
        }

    def finalize(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self._pending is not None:
            raise ValueError(
                "A rejected State proposal is pending; amend its repair_digest before finalizing"
            )
        if set(payload) != {"result"} or not isinstance(payload["result"], dict):
            raise ValueError("State finalization requires the result envelope")
        payload = payload["result"]
        if set(payload) == {"reviewed_draft"}:
            request = self._request()
            if self._response_fields is not None:
                self._check_response_fields(self._response_fields, request)
            self._core.refresh(request)
            reviewed = self._core.finish(payload["reviewed_draft"])
        else:
            if self._core.has_draft:
                raise ValueError("A State draft already exists; finalize with reviewed_draft")
            if (
                SemanticToolName.UPDATE_GOAL in self._request().allowed_tools
                or self._validator is not None
            ):
                raise ValueError(
                    "Canonical or Goal-enabled validation requires staging and reviewed_draft"
                )
            # A direct component-provider terminal is normalized without storing a draft.
            # Keep it ephemeral so downstream identity rejection can correct that envelope.
            request = self._request()
            direct = StateChangeReview()
            packet = direct.stage(self._to_reviewed(payload, request), request)
            reviewed = direct.finish(packet["draft_digest"])
        self._check_opening_allowance(reviewed, self._request())
        if self._ordinary:
            result = question_review.normalize(reviewed, self._request())
            result.pop("identity_batch")
            return result
        return reviewed

    def _to_reviewed(
        self, payload: dict[str, Any], request: BeliefReconciliationRequest
    ) -> dict[str, Any]:
        if self._unique_native_belief_suffix_repair:
            payload = restore_truncated_belief_refs(
                payload,
                {
                    owner.object.token: {belief.belief.token for belief in owner.beliefs}
                    for owner in request.objects
                },
            )
        response = payload.get("response")
        if isinstance(response, dict):
            self._check_response_fields(frozenset(response), request)
        self._check_opening_allowance(payload, request)
        if not self._ordinary:
            if (
                set(payload) == {"response"}
                and isinstance(response, dict)
                and response.get("kind") == "finalize"
            ):
                # No identity proposal is the ordinary shared-batch case. The
                # wire schema requests an explicit null, but an omitted sibling
                # must not trap an otherwise valid State draft in repair.
                return {"response": copy.deepcopy(response), "identity_batch": None}
            return payload
        if "source_reviews" in payload:
            return payload
        if set(payload) == {"response", "identity_batch"} and payload["identity_batch"] is None:
            return payload  # An ordinary pending draft was already normalized.
        if (
            set(payload) != {"response"}
            or not isinstance(response, dict)
            or response.get("kind") != "finalize"
        ):
            raise ValueError(
                'State review requires {"response":{"kind":"finalize",...}} as submission; '
                "do not pass the bare response body or a result wrapper"
            )
        return {"response": copy.deepcopy(payload["response"]), "identity_batch": None}

    @staticmethod
    def _check_response_fields(
        fields: frozenset[str], request: BeliefReconciliationRequest
    ) -> None:
        required = {
            "kind",
            "objects",
            "open_investigations",
            "investigation_decisions",
        }
        # Goal sibling defects intentionally reach scoped Goal admission, preserving
        # valid State. Match the terminal parser's field boundary without dropping data.
        allowed = required | {
            "goal_updates",
            "goal_assessments",
            "no_change_evidence_handles",
        }
        if SemanticToolName.OPEN_INVESTIGATION in request.allowed_tools:
            allowed.add("investigation_assessment")
        missing, extra = required - fields, fields - allowed
        if missing or extra:
            raise ValueError(
                "State response fields do not match current capabilities: "
                f"missing={sorted(missing)}, unexpected={sorted(extra)}. "
                "Amend only the affected response fields."
            )

    @staticmethod
    def _check_opening_allowance(
        payload: dict[str, Any], request: BeliefReconciliationRequest
    ) -> None:
        response = payload.get("response")
        if not isinstance(response, dict):
            return  # The envelope validator below reports its exact required shape.
        openings = response.get("open_investigations", [])
        maximum = (
            request.max_new_investigations_per_run
            if SemanticToolName.OPEN_INVESTIGATION in request.allowed_tools
            else 0
        )
        if not isinstance(openings, list) or len(openings) > maximum:
            raise ValueError(
                f"open_investigations allows at most {maximum} items in this request; "
                "use [] when disabled. Keep supported State and Goal proposals, and "
                "amend that field within the issued allowance."
            )
