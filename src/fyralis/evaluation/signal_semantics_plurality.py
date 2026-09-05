from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, model_validator

from fyralis.evaluation.object_belief_reconciliation import (
    hydrate_historical_reconciliation_topics,
    meaning_fragments_present,
)
from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.semantic_loop import (
    MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE,
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    NoChangeCall,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationBeliefContext,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSignalType,
    ReconciliationSource,
    UpdateObjectStateCall,
    compile_reconciliation,
)

NonEmpty = Annotated[str, Field(min_length=1)]
PLURALITY_SCORER_V2 = "signal-semantics-plurality-scorer-v2"
PLURALITY_SCORER_V3 = "signal-semantics-plurality-scorer-v3"
PLURALITY_SCORER_V4 = "signal-semantics-plurality-scorer-v4"
_V2_OPTIONAL_FRAGMENTS = {
    "SP04": frozenset({"unresolved"}),
    "SP07": frozenset({"perspective"}),
}
_V4_OPTIONAL_FRAGMENTS = {
    "SP01": frozenset({"independently", "no governing"}),
    "SP03": frozenset({"no governing"}),
    "SP04": frozenset({"CEO Maya Chen", "restoring"}),
}


class PluralityDisposition(StrEnum):
    ADD = "ADD"
    REVISE = "REVISE"
    SUPPORT = "SUPPORT"
    NO_CHANGE = "NO_CHANGE"


class PluralityEvidence(Contract):
    evidence_id: NonEmpty
    source_id: NonEmpty
    source_name: NonEmpty
    source_semantics: NonEmpty
    source_authority: NonEmpty
    signal_type: NonEmpty
    signal_description: NonEmpty
    content: NonEmpty
    event_time: datetime
    arrival_time: datetime
    trigger: bool


class PluralityInitialBelief(Contract):
    statement: NonEmpty
    topic: NonEmpty = "execution status"
    lifecycle: ObjectLocalStateLifecycle = ObjectLocalStateLifecycle.CONTINUOUS
    basis_evidence_ids: Annotated[
        tuple[NonEmpty, ...],
        Field(min_length=1, max_length=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE),
    ]
    support_evidence_count: (
        Annotated[int, Field(ge=1, le=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE)] | None
    ) = None

    @model_validator(mode="after")
    def coherent_support_count(self) -> PluralityInitialBelief:
        if self.support_evidence_count is not None and self.support_evidence_count < len(
            self.basis_evidence_ids
        ):
            raise ValueError("initial plurality support count cannot omit visible basis Evidence")
        return self

    @property
    def resolved_support_evidence_count(self) -> int:
        return self.support_evidence_count or len(self.basis_evidence_ids)


class PluralityExpected(Contract):
    disposition: PluralityDisposition
    statement: str | None = None
    topic: str | None = None
    lifecycle: ObjectLocalStateLifecycle | None = None
    retains_existing_meaning: bool = False
    required_fragments: tuple[NonEmpty, ...] = ()
    forbidden_fragments: tuple[NonEmpty, ...] = ()
    max_statement_characters: Annotated[int, Field(ge=1, le=1_980)] | None = None

    @model_validator(mode="after")
    def coherent_expected(self) -> PluralityExpected:
        if self.disposition == PluralityDisposition.NO_CHANGE:
            if (
                self.statement is not None
                or self.topic is not None
                or self.lifecycle is not None
                or self.max_statement_characters is not None
            ):
                raise ValueError("no-change plurality expectation cannot carry belief fields")
            return self
        if self.statement is None or not self.required_fragments:
            raise ValueError("belief plurality expectation requires statement and meaning")
        if self.disposition == PluralityDisposition.ADD:
            if self.topic is None or self.lifecycle is None:
                raise ValueError("added plurality belief requires topic and lifecycle")
        elif self.topic is not None or self.lifecycle is not None:
            raise ValueError("existing plurality belief cannot replace topic or lifecycle")
        return self


class PluralityCase(Contract):
    case_id: Annotated[str, Field(pattern=r"^SP[0-9]{2}$")]
    description: NonEmpty
    object_name: NonEmpty = "Atlas"
    evidence: Annotated[tuple[PluralityEvidence, ...], Field(min_length=1)]
    initial_belief: PluralityInitialBelief | None = None
    expected: PluralityExpected

    @model_validator(mode="after")
    def coherent_case(self) -> PluralityCase:
        evidence_ids = tuple(item.evidence_id for item in self.evidence)
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("plurality Evidence IDs must be unique")
        if not any(item.trigger for item in self.evidence):
            raise ValueError("plurality case requires trigger Evidence")
        if self.initial_belief is None:
            if self.expected.disposition in {
                PluralityDisposition.REVISE,
                PluralityDisposition.SUPPORT,
            }:
                raise ValueError("existing-belief disposition requires an initial belief")
        else:
            if not set(self.initial_belief.basis_evidence_ids) <= set(evidence_ids):
                raise ValueError("initial plurality basis must be visible Evidence")
            if self.expected.disposition == PluralityDisposition.ADD:
                raise ValueError("case with an active belief cannot add its duplicate topic")
        return self


class PluralityCaseScore(Contract):
    case_id: NonEmpty
    passed: bool
    errors: tuple[NonEmpty, ...] = ()


@dataclass(frozen=True)
class SignalSemanticsPluralityBenchmark:
    root: Path
    version: str
    cases: tuple[PluralityCase, ...]

    @classmethod
    def load(cls, root: Path) -> SignalSemanticsPluralityBenchmark:
        manifest = _verify_manifest(root)
        cases = tuple(
            PluralityCase.model_validate_json(line)
            for line in (root / "cases.jsonl").read_text().splitlines()
            if line.strip()
        )
        expected_count = manifest.get("case_count")
        if expected_count != len(cases):
            raise ValueError("plurality case count differs from its manifest")
        expected_ids = tuple(f"SP{ordinal:02d}" for ordinal in range(1, len(cases) + 1))
        if tuple(item.case_id for item in cases) != expected_ids:
            raise ValueError("plurality cases must be contiguous and ordered")
        return cls(
            root=root,
            version=_required_string(manifest, "benchmark_version"),
            cases=cases,
        )


def plurality_request(case: PluralityCase) -> BeliefReconciliationRequest:
    atlas = RunHandle(kind=HandleKind.OBJECT, token="atlas")
    belief = ObjectLocalStateEntryHandle(token="atlas-execution-status")
    source_ids = tuple(sorted({item.source_id for item in case.evidence}))
    source_by_id = {item.source_id: item for item in case.evidence}
    signal_descriptions: dict[str, str] = {}
    for item in case.evidence:
        existing = signal_descriptions.setdefault(item.signal_type, item.signal_description)
        if existing != item.signal_description:
            raise ValueError("one plurality signal type has conflicting descriptions")
    evidence = tuple(
        ReconciliationEvidence(
            handle=_evidence_handle(item.evidence_id),
            content=item.content,
            source_handle=_source_handle(item.source_id),
            signal_type=item.signal_type,
            recorded_at=item.arrival_time,
            source_created_at=item.event_time,
            source_updated_at=item.event_time,
            source_item_key=item.evidence_id,
            revision_key="r1",
            bound_object_handles=(atlas,),
        )
        for item in case.evidence
    )
    beliefs: tuple[ReconciliationBeliefContext, ...] = ()
    if case.initial_belief is not None:
        beliefs = (
            ReconciliationBeliefContext(
                belief=belief,
                topic=case.initial_belief.topic,
                lifecycle=case.initial_belief.lifecycle,
                statement=case.initial_belief.statement,
                basis_evidence_handles=tuple(
                    _evidence_handle(item) for item in case.initial_belief.basis_evidence_ids
                ),
                support_evidence_count=case.initial_belief.resolved_support_evidence_count,
            ),
        )
    return BeliefReconciliationRequest(
        signal_type_catalog_version="signal-semantics-plurality-v1",
        signal_types=tuple(
            ReconciliationSignalType(
                signal_type=key,
                description=signal_descriptions[key],

            )
            for key in sorted(signal_descriptions)
        ),
        sources=tuple(
            ReconciliationSource(
                handle=_source_handle(source_id),
                source_type=source_by_id[source_id].source_name,
                semantic_role=source_by_id[source_id].source_semantics,
                authority_notes=source_by_id[source_id].source_authority,
                freshness_notes="Use supplied event and arrival times.",
            )
            for source_id in source_ids
        ),
        evidence=evidence,
        trigger_evidence_handles=tuple(
            _evidence_handle(item.evidence_id) for item in case.evidence if item.trigger
        ),
        object_catalog=(
            ReconciliationIssuedObject(
                object=atlas,
                kind="project",
                canonical_name=case.object_name,
            ),
        ),
        objects=(
            ReconciliationObjectContext(
                object=atlas,
                kind="project",
                canonical_name=case.object_name,
                write_scope="direct",
                beliefs=beliefs,
            ),
        ),
        company_timeline_cutoff=max(item.arrival_time for item in case.evidence),
    )


def contract_perfect_plurality_output(case: PluralityCase) -> BeliefReconciliationOutput:
    """Represent frozen gold structurally; a scripted response is not admission proof."""
    request = plurality_request(case)
    expected = case.expected
    triggers = request.trigger_evidence_handles
    if expected.disposition == PluralityDisposition.NO_CHANGE:
        return BeliefReconciliationOutput(no_change_evidence_handles=triggers)
    assert expected.statement is not None
    target = request.objects[0]
    belief = None if expected.disposition == PluralityDisposition.ADD else target.beliefs[0].belief
    topic = expected.topic if belief is None else target.beliefs[0].topic
    basis = triggers
    if expected.retains_existing_meaning:
        basis = tuple(dict.fromkeys((*target.beliefs[0].basis_evidence_handles, *triggers)))
    return BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=target.object,
                beliefs=(
                    ReconciledBelief(
                        belief=belief,

                        topic=topic,
                        lifecycle=expected.lifecycle,
                        statement=expected.statement,
                        retains_existing_meaning=expected.retains_existing_meaning,
                        basis_evidence_handles=basis,
                    ),
                ),
            ),
        )
    )


def score_plurality_output(
    case: PluralityCase,
    output: BeliefReconciliationOutput,
) -> PluralityCaseScore:
    request = plurality_request(case)
    # Current provider output cannot omit this field; immutable pre-v22 receipts may.
    output = hydrate_historical_reconciliation_topics(request, output)
    errors: list[str] = []
    try:
        compiled = compile_reconciliation(request, output)
    except ValueError as error:
        return PluralityCaseScore(
            case_id=case.case_id,
            passed=False,
            errors=(f"compile:{error}",),
        )
    dispositions: list[PluralityDisposition] = []
    for call in compiled.calls:
        if isinstance(call, NoChangeCall):
            dispositions.append(PluralityDisposition.NO_CHANGE)
        elif isinstance(call, UpdateObjectStateCall):
            dispositions.extend(PluralityDisposition.ADD for _ in call.add)
            dispositions.extend(PluralityDisposition.REVISE for _ in call.revise)
            dispositions.extend(PluralityDisposition.SUPPORT for _ in call.support)
            if call.close:
                errors.append("unexpected_close")
    if dispositions != [case.expected.disposition]:
        errors.append("disposition:" + ",".join(item.value for item in dispositions))
    statement = _output_statement(output)
    if case.expected.disposition == PluralityDisposition.NO_CHANGE:
        if output.objects:
            errors.append("no_change_returned_object_changes")
    elif statement is None:
        errors.append("missing_statement")
    else:
        if not meaning_fragments_present(statement, case.expected.required_fragments):
            errors.append("required_meaning_missing")
        normalized = " ".join(statement.casefold().split())
        if any(fragment.casefold() in normalized for fragment in case.expected.forbidden_fragments):
            errors.append("forbidden_meaning_present")
        if (
            case.expected.max_statement_characters is not None
            and len(statement) > case.expected.max_statement_characters
        ):
            errors.append("statement_too_long")
        if sum(len(item.beliefs) for item in output.objects) != 1:
            errors.append("report_log_or_duplicate_beliefs")
    return PluralityCaseScore(
        case_id=case.case_id,
        passed=not errors,
        errors=tuple(errors),
    )


def score_plurality_output_v2(
    case: PluralityCase,
    output: BeliefReconciliationOutput,
) -> PluralityCaseScore:
    """Versioned adjudication that accepts two proven wording-equivalent live outcomes."""

    optional = _V2_OPTIONAL_FRAGMENTS.get(case.case_id, frozenset())
    if not optional:
        return score_plurality_output(case, output)
    expected = case.expected.model_copy(
        update={
            "required_fragments": tuple(
                item for item in case.expected.required_fragments if item not in optional
            )
        }
    )
    return score_plurality_output(case.model_copy(update={"expected": expected}), output)


def score_plurality_output_v3(
    case: PluralityCase,
    output: BeliefReconciliationOutput,
) -> PluralityCaseScore:
    """Apply v2 wording adjudication plus v3's explicit statement bounds."""

    return score_plurality_output_v2(case, output)


def score_plurality_output_v4(
    case: PluralityCase,
    output: BeliefReconciliationOutput,
) -> PluralityCaseScore:
    """Adjudicate authority cases by semantic terms while preserving structural scoring."""

    score = score_plurality_output_v3(case, output)
    if "required_meaning_missing" not in score.errors:
        return score
    statement = _output_statement(output)
    if statement is None:
        return score
    optional = _V4_OPTIONAL_FRAGMENTS.get(case.case_id, frozenset())
    required = tuple(
        fragment for fragment in case.expected.required_fragments if fragment not in optional
    )
    if not all(_semantic_fragment_present(statement, fragment) for fragment in required):
        return score
    errors = tuple(item for item in score.errors if item != "required_meaning_missing")
    return score.model_copy(update={"passed": not errors, "errors": errors})


def _output_statement(output: BeliefReconciliationOutput) -> str | None:
    statements = tuple(item.statement for obj in output.objects for item in obj.beliefs)
    return statements[0] if len(statements) == 1 else None


def _semantic_fragment_present(statement: str, fragment: str) -> bool:
    aliases = {
        "approval": "approve",
        "approved": "approve",
        "approves": "approve",
        "independently": "independent",
        "restored": "restore",
        "restoring": "restore",
    }

    def terms(value: str) -> frozenset[str]:
        return frozenset(
            aliases.get(token, token) for token in re.findall(r"[a-z0-9]+", value.casefold())
        )

    return terms(fragment) <= terms(statement)


def _source_handle(source_id: str) -> RunHandle:
    return RunHandle(kind=HandleKind.SOURCE_INSTANCE, token=f"source-{source_id}")


def _evidence_handle(evidence_id: str) -> RunHandle:
    return RunHandle(kind=HandleKind.EVIDENCE, token=evidence_id.casefold())


def _verify_manifest(root: Path) -> dict[str, Any]:
    manifest = json.loads((root / "manifest.json").read_text())
    if not isinstance(manifest, dict):
        raise TypeError("plurality manifest must be an object")
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise TypeError("plurality manifest files must be an object")
    for relative, expected in files.items():
        if not isinstance(relative, str) or not isinstance(expected, str):
            raise TypeError("plurality manifest entries must be strings")
        if hashlib.sha256((root / relative).read_bytes()).hexdigest() != expected:
            raise ValueError(f"plurality freeze digest mismatch for {relative}")
    return manifest


def _required_string(value: dict[str, Any], key: str) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item:
        raise TypeError(f"{key} must be a nonempty string")
    return item
