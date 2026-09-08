"""Exact reference patches for a rejected Learning response, never a semantic rewrite."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Annotated, Any

from pydantic import Field

from fyralis.foundation import Contract

if TYPE_CHECKING:
    from .scientific_learning import LearningHypothesisOutput, LearningHypothesisRequest


class LearningReferenceIssue(Contract):
    path: str
    rejected_reference: str
    issued_references: tuple[str, ...]


class LearningReferenceRepair(Contract):
    rejected_response_json: str
    issues: Annotated[tuple[LearningReferenceIssue, ...], Field(min_length=1)]


class LearningReferenceReplacement(Contract):
    path: str
    replacement: str


class LearningReferenceRepairOutput(Contract):
    replacements: tuple[LearningReferenceReplacement, ...]


def prepare_reference_repair(
    request: LearningHypothesisRequest, raw: bytes
) -> LearningReferenceRepair | None:
    from .scientific_learning import LearningHypothesisOutput

    try:
        output = LearningHypothesisOutput.model_validate_json(raw)
    except ValueError:
        return None  # No safely frozen response structure exists.
    if request.repair is not None or output.assessment is None:
        return None
    statements = {e.entry_version_id: e.statement for h in request.trajectories for e in h.entries}
    observed = set(statements)
    active = {e.entry_version_id for e in request.active_synthesized_entries}
    owners = {str(o.object_id) for o in request.owner_candidates}
    issues = []

    def check(path: str, value: str | None, issued: set[str]) -> None:
        if value is not None and value not in issued and issued:
            issues.append(
                LearningReferenceIssue(
                    path=path, rejected_reference=value, issued_references=tuple(sorted(issued))
                )
            )

    for i, case in enumerate(output.assessment.cases):
        for j, ref in enumerate(case.observations):
            check(
                f"/assessment/cases/{i}/observations/{j}/entry_version_id",
                ref.entry_version_id,
                observed,
            )
            statement = statements.get(ref.entry_version_id)
            # A copied clause may have had its source separator replaced by a full stop.
            # Offer only the identical source span; never repair unsupported words or
            # weaken exact-quote validation. All other response content stays frozen.
            if statement is not None and ref.quote not in statement and ref.quote.endswith("."):
                span = ref.quote[:-1]
                if span and any(span + separator in statement for separator in (";", ",", ":")):
                    issues.append(
                        LearningReferenceIssue(
                            path=f"/assessment/cases/{i}/observations/{j}/quote",
                            rejected_reference=ref.quote,
                            issued_references=(span,),
                        )
                    )
    for i, related in enumerate(output.assessment.related_entry_version_ids):
        check(f"/assessment/related_entry_version_ids/{i}", related, observed | active)
    check("/assessment/owner_object_id", output.assessment.owner_object_id, owners)
    if output.proposal is not None:
        targets = {request.target_entry_version_id} if request.target_entry_version_id else active
        check("/proposal/target_entry_version_id", output.proposal.target_entry_version_id, targets)
    if not issues:
        return None
    return LearningReferenceRepair(rejected_response_json=raw.decode("utf-8"), issues=tuple(issues))


def _set_reference(payload: dict[str, Any], path: str, replacement: str) -> None:
    parts = path.strip("/").split("/")
    node: Any = payload
    for part in parts[:-1]:
        node = node[int(part)] if isinstance(node, list) else node[part]
    if isinstance(node, list):
        node[int(parts[-1])] = replacement
    else:
        node[parts[-1]] = replacement


def _get_reference(payload: dict[str, Any], path: str) -> Any:
    node: Any = payload
    for part in path.strip("/").split("/"):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def apply_reference_repair(
    repair: LearningReferenceRepair, patch: LearningReferenceRepairOutput
) -> LearningHypothesisOutput:
    from .scientific_learning import LearningHypothesisOutput

    expected = {issue.path: issue for issue in repair.issues}
    paths = [item.path for item in patch.replacements]
    if len(paths) != len(set(paths)) or set(paths) != set(expected):
        raise ValueError("Learning repair must replace exactly the invalid reference fields")
    # Canonicalization adds only the established decoder defaults, never a new semantic choice.
    payload = LearningHypothesisOutput.model_validate_json(
        repair.rejected_response_json
    ).model_dump(mode="json")
    for item in patch.replacements:
        if item.replacement not in expected[item.path].issued_references:
            raise ValueError("Learning repair replacement is unissued")
        _set_reference(payload, item.path, item.replacement)
    return LearningHypothesisOutput.model_validate_json(json.dumps(payload))


def validate_repair_preserves_content(
    repair: LearningReferenceRepair, output: LearningHypothesisOutput
) -> None:
    payload = output.model_dump(mode="json")
    patch = LearningReferenceRepairOutput(
        replacements=tuple(
            LearningReferenceReplacement(
                path=issue.path, replacement=_get_reference(payload, issue.path)
            )
            for issue in repair.issues
        )
    )
    if apply_reference_repair(repair, patch) != output:
        raise ValueError("Learning reference repair changed frozen valid content")


def reference_repair_schema(repair: LearningReferenceRepair) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["replacements"],
        "properties": {
            "replacements": {
                "type": "array",
                "minItems": len(repair.issues),
                "maxItems": len(repair.issues),
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["path", "replacement"],
                    "properties": {
                        "path": {"type": "string", "enum": [i.path for i in repair.issues]},
                        "replacement": {
                            "type": "string",
                            "enum": sorted({r for i in repair.issues for r in i.issued_references}),
                        },
                    },
                },
            }
        },
    }
