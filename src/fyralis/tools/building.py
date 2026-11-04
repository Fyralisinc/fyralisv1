"""Build and qualify a small declarative checker, without executing generated code."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Literal, cast

from pydantic import Field

from fyralis.foundation import AccessLabel, Contract
from fyralis.tools.contracts import ToolRef, ToolResource
from fyralis.tools.dispatch import ToolBinding, ToolContext, ToolRejected, canonical_json

FieldName = Literal[
    "finding_id", "repository", "fix_revision", "executed_revision", "test_artifact_id"
]


class ReviewEvidence(Contract):
    resource_id: str
    finding_id: str | None = None
    repository: str | None = None
    fix_revision: str | None = None
    executed_revision: str | None = None
    test_artifact_id: str | None = None


class ConsistencyResult(Contract):
    status: Literal["consistent", "mismatch", "unknown"]
    finding_id: str | None
    fix_revision: str | None
    executed_revision: str | None
    test_artifact_id: str | None
    reasons: tuple[str, ...]
    # Revision consistency never establishes security adequacy or auditor acceptance.
    establishes: Literal["revision_consistency_only"] = "revision_consistency_only"


class CheckerCandidate(Contract):
    tool: ToolRef
    required: Annotated[tuple[FieldName, ...], Field(min_length=1, max_length=5)]
    equalities: Annotated[
        tuple[tuple[FieldName, FieldName], ...], Field(min_length=1, max_length=8)
    ]


def evaluate(candidate: CheckerCandidate, value: ReviewEvidence) -> ConsistencyResult:
    missing = tuple(key for key in candidate.required if not getattr(value, key))
    mismatched = tuple(
        f"{left} differs from {right}"
        for left, right in candidate.equalities
        if getattr(value, left) != getattr(value, right)
    )
    return ConsistencyResult(
        status="unknown" if missing else "mismatch" if mismatched else "consistent",
        finding_id=value.finding_id,
        fix_revision=value.fix_revision,
        executed_revision=value.executed_revision,
        test_artifact_id=value.test_artifact_id,
        reasons=tuple("Acquire " + key for key in missing) if missing else mismatched,
    )


@dataclass(frozen=True)
class CheckerFixture:
    input: ReviewEvidence
    expected: Literal["consistent", "mismatch", "unknown"]


@dataclass(frozen=True)
class QualifiedChecker:
    candidate: CheckerCandidate
    artifact_sha256: str
    fixture_sha256: str


def qualify_checker(
    candidate: CheckerCandidate, fixtures: tuple[CheckerFixture, ...]
) -> QualifiedChecker:
    """Fixtures are supplied by the trusted qualifier, never by candidate/model output."""
    if {f.expected for f in fixtures} != {"consistent", "mismatch", "unknown"}:
        raise ValueError("Independent qualification must cover all three condition states")
    failures = tuple(
        i for i, f in enumerate(fixtures) if evaluate(candidate, f.input).status != f.expected
    )
    if failures:
        raise ValueError(f"Checker failed independent cases {failures}; correct the candidate")
    evidence = [
        {"input": f.input.model_dump(mode="json"), "expected": f.expected} for f in fixtures
    ]
    return QualifiedChecker(
        candidate,
        hashlib.sha256(candidate.model_dump_json().encode()).hexdigest(),
        hashlib.sha256(canonical_json(evidence).encode()).hexdigest(),
    )


def checker_binding(
    qualified: QualifiedChecker, connection_id: str, resources: Mapping[str, AccessLabel]
) -> ToolBinding:
    installed = dict(resources)
    if (
        hashlib.sha256(qualified.candidate.model_dump_json().encode()).hexdigest()
        != qualified.artifact_sha256
    ):
        raise ValueError("Qualified checker artifact changed")

    def resolve(context: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        resource = cast(ReviewEvidence, value).resource_id
        if resource not in installed:
            raise ToolRejected("checker_scope_missing", "Choose an installed review scope.")
        return (
            ToolResource(
                connection_id=connection_id,
                resource_id=resource,
                role="input",
                label=installed[resource],
                revision=qualified.artifact_sha256,
            ),
        )

    return ToolBinding(
        qualified.candidate.tool,
        "Check exact finding/fix/test revision consistency",
        "read",
        connection_id,
        ReviewEvidence,
        ConsistencyResult,
        resolve,
        lambda c, a: evaluate(qualified.candidate, cast(ReviewEvidence, a)),
    )
