"""Native mechanical staging adapter for both existing State wire envelopes."""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from jsonschema.exceptions import best_match  # type: ignore[import-untyped]

from fyralis.providers.state_source_support import ASSESSMENTS_SCHEMA
from fyralis.providers.state_source_support import GUIDANCE as SUPPORT_GUIDANCE
from fyralis.providers.state_source_support import requirements as support_requirements
from fyralis.semantic_loop import (
    BeliefReconciliationRequest,
    JointResponsePathError,
    SemanticToolName,
    StateChangeReview,
    apply_draft_edits,
    apply_replacements,
    draft_edit_targets,
    question_review,
    source_review_approval,
    source_review_feedback,
)


def validate_known_state(
    payload: dict[str, Any],
    request: BeliefReconciliationRequest,
) -> dict[str, Any]:
    """Decode/compile the whole proposal before ACK; pending identity stays provisional."""
    from fyralis.foundation import HandleKind, RunHandle
    from fyralis.providers import IdentityWireBatchDecisions, parse_belief_reconciliation_response
    from fyralis.providers.identity_batch import creation_local_id
    from fyralis.semantic_loop import (
        ReconciliationIssuedObject,
        ReconciliationObjectContext,
        compile_reconciliation,
    )

    normalized = question_review.normalize(payload, request)
    selected = {owner.object.token for owner in request.objects}
    catalog = {owner.object.token for owner in request.object_catalog}
    identity = normalized.get("identity_batch")
    declarations = (
        IdentityWireBatchDecisions(sources=())
        if identity is None
        else IdentityWireBatchDecisions.model_validate_json(json.dumps(identity))
    )
    local: set[str] = set()
    pending: dict[str, str] = {}
    local_objects: list[ReconciliationObjectContext] = []
    local_catalog: list[ReconciliationIssuedObject] = []
    for source_index, source in enumerate(declarations.sources):
        for index, decision in enumerate(source.decisions.proposals):
            if decision.action != "create":
                continue
            path = f"/identity_batch/sources/{source_index}/decisions/proposals/{index}"
            if not decision.local_id or not decision.name or decision.kind is None:
                raise JointResponsePathError(
                    "A declared creation needs its local ID, name and kind",
                    path,
                    "identity_proposal",
                )
            try:
                reference = f"{source.source}/{creation_local_id(source.source, decision.local_id)}"
            except ValueError as error:
                raise JointResponsePathError(str(error), path, "identity_proposal") from error
            if reference in local:
                raise JointResponsePathError(
                    "A source-local creation ID may be declared only once",
                    path,
                    "identity_proposal",
                )
            local.add(reference)
            token = "h_pending_" + reference.encode().hex()
            while token in catalog or token in selected:
                token += "_"
            pending[reference] = token
            handle = RunHandle(kind=HandleKind.OBJECT, token=token)
            local_catalog.append(
                ReconciliationIssuedObject(
                    object=handle,
                    kind=decision.kind.value,
                    canonical_name=decision.name,
                )
            )
            local_objects.append(
                ReconciliationObjectContext(
                    object=handle,
                    kind=decision.kind.value,
                    canonical_name=decision.name,
                    write_scope="direct",
                    beliefs=(),
                )
            )
    for index, row in enumerate(normalized["response"].get("objects", [])):
        owner = row["object"]
        if owner in local:
            if row.get("remove") or any(
                belief.get("belief") is not None for belief in row.get("beliefs", [])
            ):
                raise JointResponsePathError(
                    "A joint creation can only establish initial State. Keep an existing "
                    "entry under its issued owner; select the existing owner explicitly "
                    "instead of moving it to a new Object.",
                    f"/response/objects/{index}",
                    "object_row",
                )
        elif owner not in selected:
            message = (
                "Existing Object reference is outside the selected State targets. Use "
                "lookup_objects with its exact name and relevant source, read the returned "
                "State, then revalidate the retained supported row. Lookup does not bind "
                "identity or grant publication authority."
                if owner in catalog
                else "State owner is not an issued Object or joint creation"
            )
            raise JointResponsePathError(
                message,
                f"/response/objects/{index}/object",
                "object_owner",
            )
    # '/' is not legal RunHandle syntax. Encode only declared Object references
    # in this detached response; prose and identity metadata never enter this walk.
    response = copy.deepcopy(normalized["response"])
    private_tokens = set(pending.values())

    def object_reference(value: Any) -> Any:
        if isinstance(value, str):
            if value in private_tokens:
                raise JointResponsePathError(
                    "Validation-only handles are not issued choices; use the declared "
                    "source-qualified creation reference",
                    "/response",
                    "state_review",
                )
            return pending.get(value, value)
        return value

    for row in response.get("objects", []):
        row["object"] = object_reference(row["object"])
        for belief in row.get("beliefs", []):
            if "contextual_objects" in belief:
                belief["contextual_objects"] = [
                    object_reference(ref) for ref in belief["contextual_objects"]
                ]

    def goal_object_reference(value: Any, path: str) -> Any:
        if isinstance(value, str) and value not in catalog and value not in local:
            raise JointResponsePathError(
                f"Goal Object reference {value!r} is not an issued Object or declared "
                "source-qualified creation reference. Select an issued Object handle "
                "or the exact SOURCE/local_id declared in identity_batch.",
                path,
                "goal_row",
            )
        return object_reference(value)

    for index, row in enumerate(response.get("goal_updates", []) or []):
        path = f"/response/goal_updates/{index}"
        if "owner" in row:
            row["owner"] = goal_object_reference(row["owner"], f"{path}/owner")
        for field in ("grounded_objects", "contextual_objects"):
            if field in row:
                row[field] = [
                    goal_object_reference(ref, f"{path}/{field}/{ref_index}")
                    for ref_index, ref in enumerate(row[field])
                ]
    for row in response.get("open_investigations", []):
        if "focus_objects" in row:
            row["focus_objects"] = [object_reference(ref) for ref in row["focus_objects"]]
    # These DTOs allocate no canonical ID, binding or authority and never enter
    # the retained request, model choices, checkpoint or writer.
    context = request.model_copy(
        update={
            "identity_pending": False,
            "objects": (*request.objects, *local_objects),
            "object_catalog": (*request.object_catalog, *local_catalog),
        }
    )
    state = None
    try:
        state = parse_belief_reconciliation_response(
            context,
            json.dumps({"response": response}).encode(),
        )
        compiled = compile_reconciliation(context, state)
    except JointResponsePathError:
        raise
    except (ValueError, TypeError, KeyError) as error:
        if state is not None and str(error) == "Investigation decision is not allowed":
            index = next(
                i
                for i, item in enumerate(state.investigation_decisions)
                if item.tool not in context.allowed_tools
            )
            raise JointResponsePathError(
                str(error),
                f"/response/investigation_decisions/{index}",
                "investigation_decision_row",
            ) from error
        raise JointResponsePathError(str(error), "/response/objects", "state_review") from error
    if compiled.goal_rejection is not None:
        rows = normalized["response"].get("goal_updates") or []
        issued_goals = {goal.handle.token for goal in request.goals}
        seen: set[str] = set()
        invalid_index = None
        for index, row in enumerate(rows):
            goal = row.get("goal")
            if goal is not None:
                if goal not in issued_goals or goal in seen:
                    invalid_index = index
                    break
                seen.add(goal)
        if invalid_index is None and len(rows) == 1:
            invalid_index = 0
        raise JointResponsePathError(
            f"Goal proposal rejected: {compiled.goal_rejection.error_code}. Correct the issued "
            "Goal operation or explicitly remove it, preserving supported State.",
            "/response/goal_updates" + (f"/{invalid_index}" if invalid_index is not None else ""),
            "goal_row" if invalid_index is not None else "state_review",
        )
    return normalized


def draft_edit_schema(submission: dict[str, Any] | None = None) -> dict[str, Any]:
    """Project semantic edit types from the actual submission contract.

    Target identity and container positions remain host-owned. The schema-less
    fallback is retained for historical/qualification sessions without issuance;
    current providers pass the same submission schema used by initial staging.
    """
    target = {"type": "string", "minLength": 1}
    fields: dict[str, Any] = {"type": "object", "additionalProperties": True}
    row: dict[str, Any] = {"type": "object", "additionalProperties": True}
    if submission is not None:
        from fyralis.providers.capability_wire import inline_schema

        updates: list[dict[str, Any]] = []
        additions: list[dict[str, Any]] = []
        collections = {
            "objects",
            "beliefs",
            "goal_updates",
            "open_investigations",
            "investigation_decisions",
            "source_reviews",
            "sources",
            "candidates",
            "proposals",
            "mentions",
            "remove",
        }

        def retain_unique(values: list[dict[str, Any]], value: dict[str, Any]) -> None:
            if value not in values:
                values.append(copy.deepcopy(value))

        def visit(node: Any) -> None:
            if isinstance(node, list):
                for child in node:
                    visit(child)
            elif isinstance(node, dict):
                properties = node.get("properties", {})
                editable = {
                    name: value
                    for name, value in properties.items()
                    if name not in collections | {"response", "identity_batch", "decisions"}
                }
                if editable:
                    retain_unique(
                        updates,
                        {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": editable,
                        },
                    )
                for name, value in properties.items():
                    if name in collections and "items" in value:
                        retain_unique(additions, value["items"])
                for child in node.values():
                    visit(child)

        visit(inline_schema(submission))
        # No unconstrained object remains in current edit issuance. A schema
        # without an editable row intentionally offers no update/addition shape.
        fields = {"anyOf": updates} if updates else {"not": {}}
        row = {"anyOf": additions} if additions else {"not": {}}
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "support_checks": copy.deepcopy(ASSESSMENTS_SCHEMA),
            "candidate": {"type": "string", "enum": ["last_settled"]},
            "updates": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "target": target,
                        "fields": fields,
                        "remove_fields": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["target", "fields"],
                },
            },
            "additions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {"target": target, "value": row},
                    "required": ["target", "value"],
                },
            },
            "removals": {"type": "array", "items": target},
        },
    }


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


GUIDANCE = (
    SUPPORT_GUIDANCE
    + """
MECHANICAL STATE VALIDATION
Compare source meaning with issued existing State and Goals before proposing changes.
The host validates structure, issued handles, source access and writable scope. Mechanical validity
is not semantic quality. Use stage_state_changes(submission:<complete envelope>) for the initial
proposal; staging does not publish. For shared batches response and identity_batch are siblings;
identity_batch:null means no identity work. Follow the issued submission schema.
Once a draft exists, use amend_state_changes(amendment:{updates:[{target:<issued edit_targets
choice>,fields:{<changed semantic fields>}}],additions:[{target:<collection choice>,value:<new
row>}],removals:[<explicit row choices>]}). Omitted siblings remain intact. The host binds the
selected row and owns list positions, digests and retries. Never reconstruct a list to change one
entry. Choose current targets after rejection; stale choices return actionable feedback. If the
first envelope cannot be parsed, correct and stage the initial envelope again.
After interruption use read_state_draft(query:{}) to recover the pending proposal and its choices.
When last_settled_available is true, read_state_draft(query:{candidate:'last_settled'}) displays the
retained good proposal. Explicitly select it with amend_state_changes(amendment:{
candidate:'last_settled'}); no empty edit list, reconstruction or copied digest is required.
Saved approval grants no current authority. An empty updates list explicitly revalidates the
current candidate. Identity acceptance refreshes and revalidates the retained draft; use its new
choices to correct remaining errors. Reading or lookup grants no write authority. Keep original
source grounding and supported State while correcting optional Goal links. A State answer does
not create Object links: selected owner and cited issued Evidence define the write context.
After settled:true finish with {"result":{"done":true}}. Do not regenerate operations in final
output. Canonical admission, current-context validation, budgets and commit-time checks apply.
"""
)


NATIVE_GUIDANCE = (
    SUPPORT_GUIDANCE
    + """
NATIVE JOINT SUBMISSION
Read source meaning and relevant issued State/Goals. Return a complete initial result:
{"result":{"response":<State and Goal decisions>,"identity_batch":<identity decisions or null>}}.
Creation and initial State/Goals use source-qualified S1/N1 references together. Use lookup_objects
for missing candidates and State. Trusted code resolves identity and checks access and scope.
Preserve supported mechanisms, constraints, numerical limits, attribution and uncertainty. Retain
continuing intended outcomes in Goals even when their progress is also State. Search only when a
material missing fact could change the judgment; use a known document's focused read first.
Optional stage_state_changes checks an initial uncertain envelope or resumes a saved draft.
Once a proposal exists, change only issued edit_targets through amend_state_changes: updates
select one entry and changed fields, additions select a collection and one new row, removals name
explicit entries. Untouched siblings remain. The host owns positions, versions and retry identity.
Never supply paths, counts or digests, and do not restage a reconstructed draft. After interruption,
read_state_draft(query:{}) returns the retained proposal and current choices. Empty updates
revalidate it under current authority. Identity corrections refresh the retained draft and choices.
After settled:true return {"result":{"done":true}}. Correct actual rejection within this same
conversation using source evidence. Prior tool and source context remains available. Mechanical
validity does not establish semantic quality; canonical admission and commit-time checks apply.
"""
)


@dataclass(frozen=True)
class StateValidationFeedback:
    errors: tuple[str, ...]
    invalid_envelope: bool = False
    details: dict[str, Any] | None = None
    validated_context: BeliefReconciliationRequest | None = None


def compatible_submission_schema(
    current: dict[str, Any], historical: dict[str, Any]
) -> dict[str, Any]:
    """Validate retained full drafts without changing their bytes or current issuance.

    The canonical decoder has always defaulted absent contextual participants to
    empty. Preserve that exact omission default; explicit null remains invalid.
    References in both generated schemas resolve against the shared root definitions.
    """
    direct_reader = copy.deepcopy(current)
    retained = copy.deepcopy(historical)

    def retain_defaults(node: Any) -> None:
        if isinstance(node, dict):
            if "contextual_objects" in node.get("properties", {}):
                node["required"] = [
                    name for name in node.get("required", []) if name != "contextual_objects"
                ]
            for value in node.values():
                retain_defaults(value)
        elif isinstance(node, list):
            for value in node:
                retain_defaults(value)

    retain_defaults(direct_reader)
    retain_defaults(retained)
    return {"$defs": copy.deepcopy(historical.get("$defs", {})), "anyOf": [direct_reader, retained]}


def submission_schema_error(schema: dict[str, Any], value: dict[str, Any]) -> str | None:
    """Prefer actionable current-wire feedback when neither retained shape validates."""
    choices = schema.get("anyOf") if set(schema) <= {"$defs", "anyOf"} else None
    first_error = None
    for choice in choices or [schema]:
        contract = {"$defs": schema.get("$defs", {}), **choice}
        error = best_match(Draft202012Validator(contract).iter_errors(value))
        if error is None:
            return None
        if first_error is None:
            first_error = error
    assert first_error is not None
    path = "/".join(map(str, first_error.absolute_path)) or "submission"
    return f"State submission {path} violates {first_error.validator}"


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
                        "required": ["done"],
                        "properties": {"done": {"type": "boolean", "const": True}},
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
        independent_validator: Callable[
            [dict[str, Any], BeliefReconciliationRequest],
            tuple[str, ...] | StateValidationFeedback,
        ]
        | None = None,
        checkpoint: Callable[[dict[str, Any]], None] | None = None,
        restored: dict[str, Any] | None = None,
        normalize: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        schema: dict[str, Any] | None = None,
        require_source_support: bool = False,
    ) -> None:
        self._request = current_request
        self._ordinary = ordinary
        self._unique_native_belief_suffix_repair = unique_native_belief_suffix_repair
        self._validator = validator
        self._independent_validator = independent_validator
        self._core = StateChangeReview()
        self._response_fields: frozenset[str] | None = None
        self._checkpoint = checkpoint
        self._last_checkpoint = copy.deepcopy(restored)
        self.checkpoint_revision = 0
        self._normalize = normalize
        self._schema = copy.deepcopy(schema)
        # Current provider composition enables this contract explicitly. Legacy component and
        # saved-reader adapters retain their old mechanics without becoming fresh author paths.
        if require_source_support and schema is None:
            raise ValueError("Source support assessment requires the issued consumer schema")
        self._require_source_support = require_source_support
        self._support_assessments = copy.deepcopy(
            restored.get("source_support_assessments", {}) if restored is not None else {}
        )
        # Only a same-session assessment may reuse an exact, already validated candidate.
        # Recovery and every ordinary amendment still perform current validation.
        self._support_validated: (
            tuple[
                dict[str, Any], BeliefReconciliationRequest, dict[str, Any] | None, dict[str, Any]
            ]
            | None
        ) = None
        self._source_review = copy.deepcopy(
            restored.get("source_review") if restored is not None else None
        )
        self._pending = (
            {key: copy.deepcopy(restored[key]) for key in ("payload", "feedback")}
            if restored is not None
            else None
        )
        self._settled = copy.deepcopy(
            (
                {key: restored[key] for key in ("payload", "feedback")}
                if restored.get("feedback", {}).get("settled")
                else restored.get("last_settled")
            )
            if restored is not None
            else None
        )
        self._restored_pending = restored is not None
        self._last_issued_edit: tuple[str, str] | None = None
        self._issued_request: BeliefReconciliationRequest | None = None
        self._validated_request: BeliefReconciliationRequest | None = None
        self._context_rejection: BeliefReconciliationRequest | None = None
        self._last_settled_read: str | None = None
        self._issued_scope: str | None = None
        self.tools = {
            "stage": self.stage_issued,
            "amend": self.amend_issued,
            "read": self.read_issued,
            "refresh": lambda _: self.refresh_current() or {},
        }

    def _draft_payload(self) -> dict[str, Any] | None:
        saved = self._pending if self._pending is not None else self._settled
        return saved["payload"] if saved is not None else None

    def _edit_scope(self) -> str:
        # Trigger references carry the frozen conversation scope. Reads may grow
        # the context but do not change the identity of its current draft choices.
        if self._issued_scope is None:
            if self._issued_request is None:
                self._issued_request = self._request()
            self._issued_scope = json.dumps(
                [h.token for h in self._issued_request.trigger_evidence_handles]
            )
        return self._issued_scope

    def _issued_result(
        self,
        result: dict[str, Any],
        *,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        result = {key: value for key, value in result.items() if key != "amendment"}
        payload = self._draft_payload() if payload is None else payload
        if payload is not None:
            catalog, _ = draft_edit_targets(payload, self._edit_scope())
            assert self._issued_request is not None  # _edit_scope initializes trusted context.
            request = self._issued_request
            owners = {row.object.token: row.canonical_name for row in request.objects}
            questions = {
                belief.belief.token: belief.topic
                for row in request.objects
                for belief in row.beliefs
            }
            for choice in catalog:
                if choice.get("owner") in owners:
                    choice["owner_name"] = owners[choice["owner"]]
                if choice.get("belief") in questions:
                    choice["question"] = questions[choice["belief"]]
                    choice["label"] = choice["question"]
            result["edit_targets"] = catalog
        result["instructions"] = (
            "Choose issued edit_targets. Update one target with semantic fields, add one new row "
            "to an issued collection, or explicitly remove issued rows. The host preserves every "
            "untouched sibling and binds identities, positions and versions. Do not supply paths, "
            "indices or digests. After settled:true return result:{done:true}; a pending rejection "
            "requires explicit correction first. When identity is unfinished, correct its sources "
            "through the issued identity submission; the State draft is retained. Review new State "
            "and Goals before amending them."
        )

        if result.get("candidate") == "last_settled":
            result["instructions"] = (
                "This is the displayed last settled candidate, not current approval. To select "
                "its exact retained bytes, amend with candidate:'last_settled'. "
                "Additional issued edits apply to this displayed candidate. Current validation "
                "and authority still apply. Read it again if the last settled candidate changes."
            )

        if self._require_source_support and payload is not None:
            assert self._issued_request is not None
            targets, originals = support_requirements(
                payload,
                self._issued_request,
                self._edit_scope(),
            )
            pending = [item for item in targets.values() if not self._support_satisfied(item)]
            if pending:
                result["source_support_checks"] = [
                    {k: v for k, v in item.items() if k != "binding"} for item in pending
                ]
                refs = {h for item in pending for h in item["basis_evidence_handles"]}
                result["source_support_originals"] = [v for h, v in originals.items() if h in refs]
                result["instructions"] += SUPPORT_GUIDANCE

        def current_feedback(value: Any) -> Any:
            if isinstance(value, dict):
                return {
                    key: result["instructions"]
                    if key == "instructions"
                    else copy.deepcopy(item)
                    if key
                    in {
                        "payload",
                        "submission",
                        "candidate",
                        "proposal",
                        "previous_proposal",
                        "current",
                        "row_context",
                        "response",
                        "identity_batch",
                    }
                    else current_feedback(item)
                    for key, item in value.items()
                }
            if isinstance(value, list):
                return [current_feedback(item) for item in value]
            return value

        for field in ("feedback", "canonical_feedback"):
            if field in result:
                result[field] = current_feedback(result[field])
        return result

    def stage_issued(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._context_rejection = None
        existing = self._draft_payload()
        if existing is not None and payload != existing:
            self._last_issued_edit = None
            return self._issued_result(
                self._remember(
                    existing,
                    {
                        "settled": False,
                        "admission_errors": (
                            "A draft already exists; select its entries to change it",
                        ),
                    },
                )
            )
        self._last_issued_edit = None
        return self._issued_result(self.stage(payload))

    def refresh_current(
        self,
        request: BeliefReconciliationRequest | None = None,
        *,
        retry_context_rejection: bool = False,
    ) -> dict[str, Any] | None:
        """Refresh changed draft obligations without repeating an unchanged validation.

        A final acknowledgment may retry an unchanged candidate rejected only by
        this live context refresh, once the context changes again. Authored pending
        work and restored checkpoints always require their explicit amendment.
        """
        if not self._core.has_draft or (
            self._pending is not None
            and (not retry_context_rejection or self._context_rejection is None)
        ):
            return None
        request = self._request() if request is None else request
        self._issued_request = request
        if request == self._context_rejection:
            return None
        previous = self._validated_request
        if request == previous:
            if self._pending is None:
                return None
        elif previous is not None:
            old = {row.handle: row for row in previous.evidence}
            new = {row.handle: row for row in request.evidence}
            if (
                self._pending is None
                and old.keys() < new.keys()
                and all(new[key] == value for key, value in old.items())
                and request.model_copy(update={"evidence": previous.evidence}) == previous
            ):
                # An additional original changes no issued State/Goal/required
                # decision or existing Evidence record. Keep the accepted proposal
                # identity; final normalization and publication remain current.
                self._validated_request = request
                return None
        payload = self._draft_payload()
        assert payload is not None
        result = self._issued_result(self._submit(copy.deepcopy(payload)))
        self._context_rejection = None if result.get("settled") else request
        return result

    def retain_issued(self, payload: dict[str, Any], feedback: dict[str, Any]) -> dict[str, Any]:
        """Host-only retention when identity blocks validation of an initial proposal."""
        self._last_issued_edit = None
        self._context_rejection = None
        return self._issued_result(self._remember(payload, {**feedback, "settled": False}))

    def require_source_review(self, feedback: dict[str, Any]) -> dict[str, Any]:
        """Host-only rejection; neither model tools nor later edits clear this obligation."""
        if not feedback:
            raise ValueError("Source review requires actionable feedback")
        payload = self._draft_payload()
        if payload is None:
            raise ValueError("Source review requires an existing candidate")
        self._source_review = {"feedback": copy.deepcopy(feedback)}
        return self._issued_result(self._submit(copy.deepcopy(payload)))

    def approve_source_review(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Host-only approval after source review, never a model assertion of correctness."""
        if self._source_review is None or payload != self._draft_payload():
            raise ValueError("Source review must approve the exact current candidate")
        request = self._request()
        prepared = self._normalize(payload) if self._normalize is not None else payload
        self._source_review["approved"] = source_review_approval(
            self._to_reviewed(prepared, request),
            request,
        )
        # Approval does not grant source, identity or publication authority.
        return self._issued_result(self._submit(copy.deepcopy(payload)))

    def resume_issued(self) -> dict[str, Any]:
        """Prepare the complete retained draft against this conversation's current inputs."""
        if (
            self._restored_pending
            and self._pending is not None
            and self._pending["feedback"].get("settled") is True
        ):
            checked = self.amend_issued({"updates": []})
            if checked.get("settled") is True:
                return {**checked, "submission": copy.deepcopy(self._draft_payload())}
        return self.read_issued({}, include_submission=True)

    def read_issued(
        self,
        query: dict[str, Any],
        *,
        include_submission: bool = False,
    ) -> dict[str, Any]:
        self._issued_request = self._request()
        self.refresh_current(self._issued_request)
        if self._pending is None and self._settled is not None:
            if query:
                raise ValueError("Read the current settled draft with query:{}")
            return self._issued_result(
                {
                    "submission": copy.deepcopy(self._settled["payload"]),
                    "feedback": copy.deepcopy(self._settled["feedback"]),
                }
            )
        result = self.read(query, include_submission=include_submission)
        if result.get("candidate") == "last_settled":
            payload = result["submission"]
            self._last_settled_read = hashlib.sha256(
                json.dumps(payload, sort_keys=True).encode()
            ).hexdigest()
            return self._issued_result(result, payload=payload)
        return self._issued_result(result)

    def amend_issued(self, edits: dict[str, Any]) -> dict[str, Any]:
        self._context_rejection = None
        payload = self._draft_payload()
        if payload is None:
            raise ValueError("No draft exists; stage the complete initial proposal first")
        if "support_checks" in edits:
            return self._assess_support(payload, edits)
        signature = hashlib.sha256(json.dumps(edits, sort_keys=True).encode()).hexdigest()
        current = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        if self._last_issued_edit == (signature, current) and self._pending is None:
            # A lost tool acknowledgment may repeat the exact issued operation.
            # Revalidate its current result instead of applying an addition twice.
            return self._issued_result(self._submit(copy.deepcopy(payload)))
        self._last_issued_edit = None
        original = payload
        selected = edits.get("candidate")
        if selected is not None:
            retained = None if self._settled is None else self._settled["payload"]
            fingerprint = (
                None
                if retained is None
                else hashlib.sha256(json.dumps(retained, sort_keys=True).encode()).hexdigest()
            )
            if (
                selected != "last_settled"
                or fingerprint is None
                or fingerprint != self._last_settled_read
            ):
                return self._issued_result(
                    self._remember(
                        original,
                        {
                            "settled": False,
                            "admission_errors": (
                                "Read the current last settled candidate through "
                                "read_state_draft before selecting it",
                            ),
                        },
                    )
                )
            assert retained is not None
            payload = copy.deepcopy(retained)
            edits = {key: value for key, value in edits.items() if key != "candidate"}
        try:
            changed = apply_draft_edits(payload, edits, self._edit_scope())
            if "source_reviews" not in payload and "source_reviews" in changed:
                raise ValueError(
                    "Current drafts cannot introduce the historical source_reviews wrapper; "
                    "add supported State rows through their issued collections instead"
                )
        except (ValueError, KeyError, TypeError) as error:
            return self._issued_result(
                self._remember(
                    original,
                    {
                        "settled": False,
                        "admission_errors": (str(error),),
                        "error": {"code": "draft_selection_invalid", "message": str(error)},
                    },
                )
            )
        result = self._issued_result(self._submit(changed))
        if result.get("settled"):
            self._last_issued_edit = (
                signature,
                hashlib.sha256(json.dumps(changed, sort_keys=True).encode()).hexdigest(),
            )
        return result

    def _support_satisfied(self, item: dict[str, Any]) -> bool:
        saved = self._support_assessments.get(item["target"], {})
        return bool(
            saved.get("binding") == item["binding"] and saved.get("assessment") == "supported"
        )

    def _assess_support(self, payload: dict[str, Any], edits: dict[str, Any]) -> dict[str, Any]:
        """Bind the author's assessment to exact issued claims and their original sources."""
        try:
            if not self._require_source_support:
                raise ValueError(
                    "Source assessments require the current schema-bound author contract"
                )
            if set(edits) - {"support_checks", "updates", "additions", "removals"} or any(
                edits.get(key) for key in ("updates", "additions", "removals")
            ):
                raise ValueError(
                    "Do not mix source assessments with edits; assess the resulting new targets"
                )
            checks = edits["support_checks"]
            error = best_match(Draft202012Validator(ASSESSMENTS_SCHEMA).iter_errors(checks))
            if error is not None:
                raise ValueError("Invalid source assessment: " + error.message)
            request = self._request()
            targets, originals = support_requirements(payload, request, self._edit_scope())
            accepted = {}
            for check in checks:
                target = check["target"]
                if target not in targets or target in accepted:
                    raise ValueError(
                        "Choose each current source_support_checks target once; "
                        "stale or foreign target"
                    )
                item = targets[target]
                previous = self._support_assessments.get(target, {})
                if (
                    previous.get("binding") == item["binding"]
                    and previous.get("assessment") == "unsupported"
                    and check["assessment"] == "supported"
                ):
                    raise ValueError(
                        "This unchanged claim was assessed unsupported. Qualify or "
                        "remove it, or establish new original support before reassessment"
                    )
                eligible = set(item["basis_evidence_handles"]) & originals.keys()
                if not set(check["evidence"]) <= eligible:
                    raise ValueError(
                        "Assess this claim using its issued accessible original Evidence"
                    )
                if not check["reason"].strip():
                    raise ValueError("Explain whether the original supports the connection")
                accepted[target] = {**copy.deepcopy(check), "binding": item["binding"]}
            self._support_assessments.update(accepted)
            return self._issued_result(self._submit(copy.deepcopy(payload), assessment_only=True))
        except (ValueError, KeyError, TypeError) as error:
            return self._issued_result(
                self._remember(
                    payload,
                    {
                        "settled": False,
                        "admission_errors": (str(error),),
                    },
                )
            )

    def read(self, query: dict[str, Any], *, include_submission: bool = False) -> dict[str, Any]:
        """Return only requested source rows; stored proposals grant no publication authority."""
        if set(query) - {"evidence", "candidate"}:
            raise ValueError("unknown draft query field")
        if self._pending is None:
            raise ValueError("no pending State proposal")
        candidate = query.get("candidate", "pending")
        if candidate not in {"pending", "last_settled"}:
            raise ValueError("candidate must be pending or last_settled")
        saved = self._settled if candidate == "last_settled" else self._pending
        if saved is None:
            raise ValueError("no last settled State proposal")
        selected = query.get("evidence")
        if selected is not None and (
            not isinstance(selected, list) or not all(isinstance(e, str) for e in selected)
        ):
            raise ValueError("evidence must be a list of source handles")
        if candidate == "last_settled" and selected is not None:
            raise ValueError(
                "select the complete last settled candidate without evidence filtering"
            )
        if (
            selected is None
            and not include_submission
            and not self._restored_pending
            and candidate == "pending"
            and self._source_review is None
        ):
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
                "last_settled_available": self._settled is not None,
            }
        payload = copy.deepcopy(saved["payload"])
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
            "feedback": saved["feedback"],
            "requires_validation": True,
            "candidate": candidate,
            "last_settled_available": self._settled is not None,
            **(
                {
                    "instructions": "This is historical unpublished work, not current approval. "
                    "Use the returned amendment to explicitly select and "
                    "revalidate it under current authority.",
                    "amendment": {
                        "repair_digest": self._repair_digest(),
                        "replacements": [
                            *(
                                {"path": [key], "remove": True}
                                for key in self._pending["payload"]
                                if key not in payload
                                and key in {"response", "source_reviews", "identity_batch"}
                            ),
                            *(
                                {"path": [key], "value": copy.deepcopy(value)}
                                for key, value in payload.items()
                            ),
                        ],
                    },
                }
                if candidate == "last_settled"
                else {}
            ),
        }

    def _repair_digest(self) -> str:
        return hashlib.sha256(json.dumps(self._pending, sort_keys=True).encode()).hexdigest()

    def _remember(self, payload: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        if self._source_review is not None:
            result = {**result, "source_review": copy.deepcopy(self._source_review["feedback"])}
        saved = {"payload": copy.deepcopy(payload), "feedback": copy.deepcopy(result)}
        if result.get("settled"):
            self._settled = copy.deepcopy(saved)
        if self._checkpoint is not None:
            checkpoint = (
                {**saved, "last_settled": copy.deepcopy(self._settled)}
                if not result.get("settled") and self._settled is not None
                else saved
            )
            if self._source_review is not None:
                checkpoint["source_review"] = copy.deepcopy(self._source_review)
            if self._support_assessments:
                checkpoint["source_support_assessments"] = copy.deepcopy(self._support_assessments)
            self._checkpoint(checkpoint)
            if checkpoint != self._last_checkpoint:
                self._last_checkpoint = copy.deepcopy(checkpoint)
                self.checkpoint_revision += 1
        self._pending = None if result.get("settled") else saved
        if self._pending is not None:
            result = {**result, "repair_digest": self._repair_digest()}
        key = "repair_digest" if self._pending is not None else "digest"
        return {
            **result,
            "amendment": {
                key: result["repair_digest"]
                if self._pending is not None
                else result["draft_digest"],
                "replacements": [],
            },
        }

    def restart_after_terminal_identity_rejection(self) -> None:
        """Host-only new attempt; discard the unpublished draft."""
        self._core = StateChangeReview()
        self._response_fields = None
        self._pending = None
        self._settled = None
        self._validated_request = None
        self._context_rejection = None
        self._last_settled_read = None

    def rebase_after_identity_acceptance(
        self,
        resolve: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> dict[str, Any] | None:
        """Revalidate an unpublished proposal after identity changes the issued context."""
        if self._pending is None and not self._core.has_draft:
            return None
        payload = copy.deepcopy(
            self._pending["payload"]
            if self._pending is not None
            else self._settled["payload"]
            if self._settled is not None
            else self._core.proposal()
        )
        if resolve is not None:
            try:
                payload = resolve(payload)
            except ValueError as error:
                return self.retain_issued(payload, {"admission_errors": (str(error),)})
        payload["identity_batch"] = None
        return self._issued_result(self._submit(payload))

    def stage(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._context_rejection = None
        # Rejected drafts have no write authority. A complete replacement goes
        # through the same current-context validation as a scoped amendment.
        return self._submit(payload)

    def _submit(self, payload: dict[str, Any], *, assessment_only: bool = False) -> dict[str, Any]:
        checked_request: BeliefReconciliationRequest | None = None
        try:
            # Every producer, including amendments and restored candidates, uses
            # the same wire decoder before current-context hydration/admission.
            prepared = self._normalize(payload) if self._normalize is not None else payload
            # Historical checkpoints keep their exact raw bytes, but their
            # normalized canonical shape obeys the same schema as current drafts.
            if self._schema is not None:
                checked = prepared
                if "source_reviews" in prepared:
                    checked_request = self._request()
                    self._issued_request = checked_request
                    checked = question_review.normalize(prepared, checked_request)
                # Ordinary checkpoints may contain the host's explicit null no-op.
                if self._ordinary and checked.get("identity_batch", False) is None:
                    checked = {
                        key: value for key, value in checked.items() if key != "identity_batch"
                    }
                error = submission_schema_error(self._schema, checked)
                if error is not None:
                    raise ValueError(error)
            cached = self._support_validated if assessment_only else None
            current = self._request() if cached is not None else None
            if (
                cached is not None
                and cached[0] == payload
                and cached[1] == current
                and cached[2] == self._source_review
            ):
                self._issued_request = current
                result = copy.deepcopy(cached[3])
            else:
                self._support_validated = None
                result = self._stage(prepared, request=checked_request)
                if result.get("settled") and self._require_source_support:
                    assert self._validated_request is not None
                    self._support_validated = (
                        copy.deepcopy(payload),
                        self._validated_request,
                        copy.deepcopy(self._source_review),
                        copy.deepcopy(result),
                    )
            if result.get("settled") and self._require_source_support:
                assert self._issued_request is not None
                targets, _ = support_requirements(
                    payload,
                    self._issued_request,
                    self._edit_scope(),
                )
                if any(not self._support_satisfied(item) for item in targets.values()):
                    result = self._rejection(
                        (
                            "Assess the current question and claim against original sources before "
                            "publication. Qualify or remove unsupported connections, "
                            "preserving useful meaning.",
                        ),
                        payload,
                    )
                    result["source_support_required"] = True
        except (ValueError, KeyError, TypeError) as error:
            if "response" not in payload and "source_reviews" not in payload:
                raise  # No proposal envelope exists to amend locally.
            result = self._rejection(
                (str(error),),
                payload,
                issue=error if isinstance(error, JointResponsePathError) else None,
            )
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

    def _stage(
        self,
        payload: dict[str, Any],
        request: BeliefReconciliationRequest | None = None,
    ) -> dict[str, Any]:
        request = self._request() if request is None else request
        self._issued_request = request
        if self._source_review is not None and source_review_feedback(
            self._source_review,
            payload,
            request,
        ):
            self._source_review.pop("approved", None)
        for attempt in range(2):
            reviewed = self._to_reviewed(payload, request)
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
            try:
                validate_known_state(reviewed, request)
            except (ValueError, TypeError, KeyError) as error:
                result = self._rejection(
                    (str(error),),
                    reviewed,
                    issue=error if isinstance(error, JointResponsePathError) else None,
                )
                if str(error).startswith("reconciled belief decision has an invalid envelope"):
                    result["invalid_envelope"] = True
                elif (
                    self._independent_validator is not None
                    and isinstance(error, JointResponsePathError)
                    and error.required_state_reviews
                ):
                    # A missing review must not hide independent locator choices.
                    # Other malformed rows retain the existing cheap fail-fast path.
                    additional = self._validation_errors(
                        reviewed,
                        request,
                        validator=self._independent_validator,
                    )
                    if additional.details and additional.details != result.get(
                        "canonical_feedback"
                    ):
                        result["additional_feedback"] = [additional.details]
                        result["admission_errors"] = tuple(
                            dict.fromkeys(
                                (
                                    *result["admission_errors"],
                                    *additional.errors,
                                )
                            )
                        )
                if investigation_errors:
                    result["investigation_errors"] = investigation_errors
                    result["instructions"] += (
                        " Lookup IDs have reuse-only authority; select an activated inquiry."
                    )
                return result
            # Canonical admission checks issued handles and Evidence below. Do not
            # reject a model decision by interpreting words in State or comparing
            # timestamps in separate State and Goal proposals.
            admission_feedback = self._validation_errors(reviewed, request)
            admission_errors = admission_feedback.errors
            if investigation_errors or admission_errors:
                result = self._rejection(admission_errors, reviewed)
                if admission_feedback.details is not None:
                    result["canonical_feedback"] = admission_feedback.details
                    if admission_feedback.details.get("required_state_reviews"):
                        result["required_state_reviews"] = admission_feedback.details[
                            "required_state_reviews"
                        ]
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
            # Check the view the validator actually used before accepting the draft.
            current_request = self._request()
            self._issued_request = current_request
            if current_request == request:
                break
            if (
                admission_feedback.validated_context == current_request
                and self._to_reviewed(payload, current_request) == reviewed
            ):
                # A validator that acquired context already checked this exact view.
                # Do not repeat it when the decoded proposal is also unchanged.
                request = current_request
                break
            if attempt:
                return self._rejection(("review context changed during validation",), reviewed)
            request = current_request
        if feedback := source_review_feedback(self._source_review, reviewed, request):
            assert self._source_review is not None
            self._source_review.pop("approved", None)
            return {
                **self._rejection((feedback["error"],), reviewed),
                "canonical_feedback": feedback,
            }
        packet = self._core.stage(reviewed, request)
        self._response_fields = frozenset(reviewed["response"])
        self._validated_request = request
        return packet

    def amend(self, value: dict[str, Any]) -> dict[str, Any]:
        """Legacy path/digest decoder for retained qualification and recovery consumers.

        Current model tools exclusively use amend_issued. Owner: Assimilation;
        remove after the declared historical consumers and saved drafts migrate.
        """
        self._context_rejection = None
        if set(value) - {"digest", "repair_digest", "replacements"}:
            raise ValueError("unknown State amendment field")
        value = copy.deepcopy(value)
        for edit in value.get("replacements") or []:
            if isinstance(edit, dict) and isinstance(edit.get("path"), str):
                path = edit["path"]
                if not path.startswith("/"):
                    raise ValueError("amendment path must be the returned absolute field path")
                # Feedback already supplies this exact path. The host converts
                # field/index coordinates; the model chooses only the changed value.
                edit["path"] = [
                    int(part) if part.isascii() and part.isdecimal() else part
                    for part in path[1:].split("/")
                ]
        if not {"digest", "repair_digest"} & set(value):
            # This session owns exactly one current candidate. Explicit tokens
            # retain their stale-token checks; omitted bookkeeping selects it.
            value = {
                **value,
                **(
                    {"repair_digest": self._repair_digest()}
                    if self._pending is not None
                    else {"digest": self._core.draft_digest}
                ),
            }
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
            return self._submit(
                apply_replacements(self._pending["payload"], value.get("replacements"))
            )
        if self._pending is not None:
            if not self._core.has_draft:
                raise ValueError("no State draft is staged; use the pending repair_digest")
            raise ValueError(
                "A rejected State proposal is pending; amend its repair_digest, not an older draft"
            )
        if value.get("digest") != self._core.draft_digest:
            raise ValueError("stale or unknown State draft digest")
        original = self._settled["payload"] if self._settled is not None else self._core.proposal()
        return self._submit(apply_replacements(original, value.get("replacements")))

    def _validation_errors(
        self,
        payload: dict[str, Any],
        request: BeliefReconciliationRequest,
        *,
        validator: Callable[
            [dict[str, Any], BeliefReconciliationRequest], tuple[str, ...] | StateValidationFeedback
        ]
        | None = None,
    ) -> StateValidationFeedback:
        validator = validator or self._validator
        if validator is None:
            return StateValidationFeedback(())
        try:
            result = validator(payload, request)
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

    def _rejection(
        self,
        errors: tuple[str, ...],
        payload: dict[str, Any],
        *,
        issue: JointResponsePathError | None = None,
    ) -> dict[str, Any]:
        recovery = (
            "The prior settled draft is unchanged but cannot finalize while this rejection "
            "is pending. Amend the rejected proposal with repair_digest."
            if self._core.has_draft
            else "No State draft exists. Use the returned repair_digest in amend_state_changes "
            "to replace affected paths. A draft_digest exists only after settled:true."
        )
        result: dict[str, Any] = {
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
        if issue is not None:
            result["canonical_feedback"] = {
                "code": "joint_response_invalid",
                "path": "response",
                "error": str(issue),
                "targets": [{"path": issue.path, "kind": issue.kind}],
            }
            if issue.required_state_reviews:
                result["required_state_reviews"] = issue.required_state_reviews
                result["canonical_feedback"]["required_state_reviews"] = (
                    issue.required_state_reviews
                )
        return result

    def finalize(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.refresh_current(retry_context_rejection=True)
        candidate = self._draft_payload()
        if self._source_review is not None and candidate is not None:
            request = self._request()
            prepared = self._normalize(candidate) if self._normalize is not None else candidate
            reviewed_candidate = self._to_reviewed(prepared, request)
            if feedback := source_review_feedback(self._source_review, reviewed_candidate, request):
                self._source_review.pop("approved", None)
                self._remember(
                    candidate,
                    {
                        **self._rejection((feedback["error"],), candidate),
                        "canonical_feedback": feedback,
                    },
                )
                raise ValueError(
                    "A known source review is pending; correct and review the candidate"
                )
        if self._pending is not None:
            errors = self._pending["feedback"].get("admission_errors", ())
            reason = "; ".join(str(error) for error in errors)
            raise ValueError(
                "A rejected State proposal is pending"
                + (": " + reason if reason else "")
                + "; select current edit_targets to correct it "
                "before finalizing. Use read_state_draft after interruption"
            )
        if set(payload) != {"result"} or not isinstance(payload["result"], dict):
            raise ValueError("State finalization requires the result envelope")
        payload = payload["result"]
        if self._require_source_support and not self._core.has_draft and set(payload) != {"done"}:
            # Preserve the existing direct-terminal correction path, but treat its data as
            # an unpublished draft. It cannot bypass the current source-assessment gate.
            staged = self.stage_issued(payload)
            if not staged.get("settled"):
                raise ValueError(
                    "A source-support or admission correction is pending; "
                    "read_state_draft and amend the retained candidate"
                )
            payload = {"reviewed_draft": self._core.draft_digest}
        if set(payload) == {"done"} and payload["done"] is True:
            payload = {"reviewed_draft": self._core.draft_digest}
        if set(payload) == {"reviewed_draft"}:
            if not self._core.has_draft:
                raise ValueError("no State draft is staged")
            reviewed = self._core.finish(payload["reviewed_draft"])
            request = self._request()
            if self._response_fields is not None:
                self._check_response_fields(self._response_fields, request)
            # Recheck current references without manufacturing another draft identity.
            question_review.normalize(reviewed, request)
        else:
            if self._core.has_draft:
                raise ValueError("A State draft already exists; finalize with result:{done:true}")
            if (
                SemanticToolName.UPDATE_GOAL in self._request().allowed_tools
                or self._validator is not None
                or self._require_source_support
            ):
                raise ValueError(
                    "Canonical or Goal-enabled validation requires staging and result:{done:true}"
                )
            # A direct component-provider terminal is normalized without storing a draft.
            # Keep it ephemeral so downstream identity rejection can correct that envelope.
            request = self._request()
            direct = StateChangeReview()
            packet = direct.stage(self._to_reviewed(payload, request), request)
            reviewed = direct.finish(packet["draft_digest"])
        self._check_opening_allowance(reviewed, request)
        if self._ordinary:
            result = question_review.normalize(reviewed, request)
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
        remaining = request.remaining_new_investigations
        if (
            remaining is not None
            and sum(
                isinstance(item, dict) and not item.get("reuse_investigation_id")
                for item in openings
            )
            > remaining
        ):
            raise ValueError(
                f"Only {remaining} NEW inquiries fit the issued tenant capacity. "
                "Reuse a supported issued inquiry or retain the unanswered need in State/Goals; "
                "do not remove supported facts or invent resolution."
            )
