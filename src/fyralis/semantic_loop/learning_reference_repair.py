"""Exact reference patches for a rejected Learning response, never a semantic rewrite."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import Field

from fyralis.foundation import Contract

from .learning_assessment import resolve_learning_quote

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


class NativeLearningCorrection(Contract):
    """One native question's correction custody in its existing issued-context journal.

    The single failure snapshot is created only when semantic correction freezes its
    input. It excludes this value, so checkpoints cannot recursively copy history.
    """

    protocol_version: Literal["native-learning-correction-v1"] = "native-learning-correction-v1"
    format_failures: Annotated[int, Field(ge=0, le=3)] = 0
    frozen_context_json: Annotated[str, Field(min_length=1)] | None = None

    def frozen_context(self) -> LearningHypothesisRequest | None:
        from .scientific_learning import LearningHypothesisRequest

        if self.frozen_context_json is None:
            return None
        context = LearningHypothesisRequest.model_validate_json(self.frozen_context_json)
        if context.native_correction is not None:
            raise ValueError("Native correction cannot contain recursive correction history")
        return context


def _source_quote_replacements(quote: str, statement: str) -> tuple[str, ...]:
    """Restore only exact source spans, including text omitted by explicit ellipses."""
    source = " ".join(statement.split())
    normalized = " ".join(quote.split())
    if resolve_learning_quote(quote, statement) is not None:
        return (quote,)
    fragments = [part.strip() for part in re.split(r"\.\.\.|…", normalized)]
    if len(fragments) < 2 or any(not part for part in fragments):
        return ()
    # Match every supplied fragment, in order. Only initial display case can vary,
    # just as in ordinary exact-quote validation; this is not semantic/fuzzy repair.
    first = fragments[0]
    first_pattern = "[" + re.escape(first[0].lower() + first[0].upper()) + "]"
    pattern = first_pattern + re.escape(first[1:])
    pattern += "".join(".*?" + re.escape(part) for part in fragments[1:])
    return tuple(
        dict.fromkeys(
            match.group() for match in re.finditer(pattern, source) if len(match.group()) <= 2_000
        )
    )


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
    unrepairable = False

    def check(path: str, value: str | None, issued: set[str]) -> None:
        nonlocal unrepairable
        if value is not None and value not in issued and not issued:
            unrepairable = True
        if value is not None and value not in issued and issued:
            issues.append(
                LearningReferenceIssue(
                    path=path, rejected_reference=value, issued_references=tuple(sorted(issued))
                )
            )

    for i, case in enumerate(output.assessment.cases):
        for j, ref in enumerate(case.observations):
            prefix = f"/assessment/cases/{i}/observations/{j}"
            statement = statements.get(ref.entry_version_id)
            if statement is not None:
                quotes = _source_quote_replacements(ref.quote, statement)
                if not quotes:
                    return None  # Never offer edits while freezing an unsupported quote.
            else:
                candidates = {
                    entry_id: _source_quote_replacements(ref.quote, source)
                    for entry_id, source in statements.items()
                }
                candidates = {key: spans for key, spans in candidates.items() if spans}
                if not candidates:
                    return None
                # An ID-only correction can choose any entry supporting the unchanged
                # quote. If both fields need edits, require a single source/quote pair.
                exact_ids = tuple(
                    sorted(key for key, spans in candidates.items() if ref.quote in spans)
                )
                if exact_ids:
                    ids, quotes = exact_ids, (ref.quote,)
                elif len(candidates) == 1 and len(next(iter(candidates.values()))) == 1:
                    ids, quotes = tuple(candidates), next(iter(candidates.values()))
                else:
                    return None
                issues.append(
                    LearningReferenceIssue(
                        path=prefix + "/entry_version_id",
                        rejected_reference=ref.entry_version_id,
                        issued_references=ids,
                    )
                )
            if ref.quote not in quotes:
                issues.append(
                    LearningReferenceIssue(
                        path=prefix + "/quote",
                        rejected_reference=ref.quote,
                        issued_references=quotes,
                    )
                )
    for i, related in enumerate(output.assessment.related_entry_version_ids):
        check(f"/assessment/related_entry_version_ids/{i}", related, observed | active)
    check("/assessment/owner_object_id", output.assessment.owner_object_id, owners)
    if output.proposal is not None:
        targets = {request.target_entry_version_id} if request.target_entry_version_id else active
        check("/proposal/target_entry_version_id", output.proposal.target_entry_version_id, targets)
    if not issues or unrepairable:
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
    try:
        for part in path.strip("/").split("/"):
            node = node[int(part)] if isinstance(node, list) else node[part]
    except (IndexError, KeyError, TypeError) as error:
        raise ValueError(
            f"Learning reference repair changed frozen valid content at {path}; "
            "restore the original result structure and replace only issued reference fields"
        ) from error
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


def unsupported_quote_feedback(
    request: LearningHypothesisRequest, output: LearningHypothesisOutput
) -> list[dict[str, str]]:
    """Describe unsupported quotations using only the already issued source packet."""
    if output.assessment is None:
        return []
    statements = {e.entry_version_id: e.statement for h in request.trajectories for e in h.entries}
    issues = []
    for i, case in enumerate(output.assessment.cases):
        for j, ref in enumerate(case.observations):
            source = statements.get(ref.entry_version_id)
            if source is not None and resolve_learning_quote(ref.quote, source) is None:
                issues.append(
                    {
                        "path": f"/assessment/cases/{i}/observations/{j}/quote",
                        "entry_version_id": ref.entry_version_id,
                        "rejected_quote": ref.quote,
                        "source_statement": source,
                        "reason": "Quotation is not an exact supported source span; copy a "
                        "contiguous clause without unmarked omissions or punctuation changes.",
                    }
                )
    return issues
