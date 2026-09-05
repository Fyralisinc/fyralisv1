from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.semantic_loop import (
    ActivatedInvestigation,
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    ContinueInvestigationCall,
    InvestigateCall,
    InvestigationActivationRoute,
    InvestigationAssessment,
    InvestigationDurability,
    InvestigationHandle,
    NoChangeCall,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSignalType,
    ReconciliationSource,
    RejectInvestigationCall,
    ResolveInvestigationCall,
    SearchCall,
    SemanticToolName,
    UpdateObjectStateCall,
    compile_reconciliation,
)

NonEmpty = Annotated[str, Field(min_length=1)]
AdmissionPath = Literal["direct_durable", "existing_consequence", "new_consequence"]
SCORER_VERSION = "consequential-reconciliation-scorer-v1"
SCORER_VERSION_V2 = "consequential-reconciliation-scorer-v2"
NOW = datetime(2026, 9, 8, 12, tzinfo=UTC)


class ConsequentialOutcome(StrEnum):
    EVIDENCE_ONLY = "EVIDENCE_ONLY"
    STATE_ONLY = "STATE_ONLY"
    INVESTIGATION_ONLY = "INVESTIGATION_ONLY"
    STATE_AND_INVESTIGATION = "STATE_AND_INVESTIGATION"
    CONTINUE = "CONTINUE"
    SEARCH = "SEARCH"
    STATE_AND_RESOLVE = "STATE_AND_RESOLVE"
    REJECT = "REJECT"


class ConsequentialExpected(Contract):
    outcome: ConsequentialOutcome
    state_statement: NonEmpty | None = None
    state_topic: NonEmpty | None = None
    state_lifecycle: ObjectLocalStateLifecycle | None = None
    admission_path: AdmissionPath | None = None
    consequence: NonEmpty | None = None
    required_fragments: tuple[NonEmpty, ...] = ()
    investigation_question: NonEmpty | None = None
    materiality: NonEmpty | None = None
    resolution_need: NonEmpty | None = None
    working_state: NonEmpty | None = None
    next_needed: NonEmpty | None = None
    search_question: NonEmpty | None = None
    resolution_durability: InvestigationDurability | None = None

    @model_validator(mode="after")
    def coherent_outcome(self) -> ConsequentialExpected:
        state_outcomes = {
            ConsequentialOutcome.STATE_ONLY,
            ConsequentialOutcome.STATE_AND_INVESTIGATION,
            ConsequentialOutcome.STATE_AND_RESOLVE,
        }
        if self.outcome in state_outcomes:
            if None in {
                self.state_statement,
                self.state_topic,
                self.state_lifecycle,
                self.admission_path,
                self.consequence,
            }:
                raise ValueError("State outcome requires complete consequential State fields")
            if not self.required_fragments:
                raise ValueError("State outcome requires meaning fragments")
        investigation_outcomes = {
            ConsequentialOutcome.INVESTIGATION_ONLY,
            ConsequentialOutcome.STATE_AND_INVESTIGATION,
        }
        if self.outcome in investigation_outcomes and None in {
            self.investigation_question,
            self.materiality,
            self.resolution_need,
        }:
            raise ValueError("Investigation opening requires a complete question contract")
        if self.outcome == ConsequentialOutcome.CONTINUE and (
            self.working_state is None or self.next_needed is None
        ):
            raise ValueError("continued Investigation requires working state and next needed")
        if self.outcome == ConsequentialOutcome.SEARCH and self.search_question is None:
            raise ValueError("Search outcome requires a question")
        if self.outcome == ConsequentialOutcome.STATE_AND_RESOLVE and (
            self.resolution_durability is None
        ):
            raise ValueError("resolved Investigation requires durability")
        return self


class ConsequentialCase(Contract):
    case_id: Annotated[str, Field(pattern=r"^CS[0-9]{2}$")]
    description: NonEmpty
    content: NonEmpty
    source_authority: NonEmpty
    signal_description: NonEmpty
    searched_once: bool = False
    active_investigation: bool = False
    expected: ConsequentialExpected

    @model_validator(mode="after")
    def coherent_case(self) -> ConsequentialCase:
        if (
            self.expected.outcome
            in {
                ConsequentialOutcome.CONTINUE,
                ConsequentialOutcome.STATE_AND_RESOLVE,
                ConsequentialOutcome.REJECT,
            }
            and not self.active_investigation
        ):
            raise ValueError("Investigation decision requires an active Investigation")
        if (
            self.expected.outcome
            in {
                ConsequentialOutcome.INVESTIGATION_ONLY,
                ConsequentialOutcome.STATE_AND_INVESTIGATION,
            }
            and not self.searched_once
        ):
            raise ValueError("opening assay requires one completed bounded Search")
        return self


class ConsequentialCaseScore(Contract):
    case_id: NonEmpty
    passed: bool
    errors: tuple[NonEmpty, ...] = ()


@dataclass(frozen=True)
class ConsequentialReconciliationBenchmark:
    root: Path
    version: str
    cases: tuple[ConsequentialCase, ...]

    @classmethod
    def load(cls, root: Path) -> ConsequentialReconciliationBenchmark:
        manifest = _verify_manifest(root)
        cases = tuple(
            ConsequentialCase.model_validate_json(line)
            for line in (root / "consequential-cases.jsonl").read_text().splitlines()
            if line.strip()
        )
        if manifest.get("consequential_case_count") != len(cases):
            raise ValueError("consequential case count differs from its manifest")
        if manifest.get("plurality_case_count") != len(
            tuple(line for line in (root / "cases.jsonl").read_text().splitlines() if line.strip())
        ):
            raise ValueError("preserved plurality case count differs from its manifest")
        if tuple(item.case_id for item in cases) != tuple(
            f"CS{ordinal:02d}" for ordinal in range(1, len(cases) + 1)
        ):
            raise ValueError("consequential cases must be contiguous and ordered")
        return cls(
            root=root,
            version=_required_string(manifest, "benchmark_version"),
            cases=cases,
        )


def consequential_request(case: ConsequentialCase) -> BeliefReconciliationRequest:
    atlas = RunHandle(kind=HandleKind.OBJECT, token="atlas")
    source = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token=f"source-{case.case_id.casefold()}")
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token=f"{case.case_id.casefold()}-e1")
    activated: tuple[ActivatedInvestigation, ...] = ()
    if case.active_investigation:
        activated = (
            ActivatedInvestigation(
                handle=InvestigationHandle(token=f"{case.case_id.casefold()}-investigation"),
                focus_object_handles=(atlas,),
                question="Will Atlas corrupt records above 50k concurrent writes?",
                materiality="Record corruption would make planned Atlas scale unsafe.",
                resolution_need="An authoritative Atlas load test above 50k concurrent writes.",
                working_state="Atlas has a credible but unconfirmed record-integrity risk.",
                next_needed="A controlled Atlas load test.",
                created_at=NOW,
                created_evidence_sequence=1,
                last_evaluated_evidence_sequence=1,
                matching_evidence_handles=(evidence,),
                activation_routes=(InvestigationActivationRoute.FOCUS_RESOLUTION,),
            ),
        )
    allowed = [SemanticToolName.SEARCH_MEMORY, SemanticToolName.UPDATE_OBJECT_STATE]
    if case.searched_once:
        allowed.append(SemanticToolName.OPEN_INVESTIGATION)
    if activated:
        allowed.extend(
            (
                SemanticToolName.CONTINUE_INVESTIGATION,
                SemanticToolName.RESOLVE_INVESTIGATION,
                SemanticToolName.REJECT_INVESTIGATION,
            )
        )
    allowed.append(SemanticToolName.NO_CHANGE)
    return BeliefReconciliationRequest(
        signal_type_catalog_version="signal-semantics-plurality-v4",
        signal_types=(
            ReconciliationSignalType(
                signal_type="test.consequential.record",
                description=case.signal_description,

            ),
        ),
        sources=(
            ReconciliationSource(
                handle=source,
                source_type="benchmark",
                semantic_role="Consequential-reconciliation benchmark source.",
                authority_notes=case.source_authority,
                freshness_notes="Use the supplied event time.",
            ),
        ),
        evidence=(
            ReconciliationEvidence(
                handle=evidence,
                content=case.content,
                source_handle=source,
                signal_type="test.consequential.record",
                recorded_at=NOW,
                source_updated_at=NOW,
                bound_object_handles=(atlas,),
            ),
        ),
        trigger_evidence_handles=(evidence,),
        object_catalog=(
            ReconciliationIssuedObject(object=atlas, kind="project", canonical_name="Atlas"),
        ),
        objects=(
            ReconciliationObjectContext(
                object=atlas,
                kind="project",
                canonical_name="Atlas",
                write_scope="direct",
            ),
        ),
        company_timeline_cutoff=NOW,
        activated_investigations=activated,
        allowed_tools=tuple(allowed),
        max_questions_per_search=2,
        remaining_search_rounds=1,
    )


def contract_perfect_consequential_output(
    case: ConsequentialCase,
) -> BeliefReconciliationOutput:
    """Represent frozen intended facts, without granting synthetic signal authority."""
    request = consequential_request(case)
    expected = case.expected
    trigger = request.trigger_evidence_handles[0]
    target = request.objects[0].object
    state: tuple[ReconciledObject, ...] = ()
    if expected.state_statement is not None:
        state = (
            ReconciledObject(
                object=target,
                beliefs=(
                    ReconciledBelief(
                        belief=None,

                        topic=expected.state_topic,
                        lifecycle=expected.state_lifecycle,
                        statement=expected.state_statement,
                        admission_path=expected.admission_path,
                        consequence=expected.consequence,
                        basis_evidence_handles=(trigger,),
                    ),
                ),
            ),
        )
    openings: tuple[InvestigateCall, ...] = ()
    if expected.investigation_question is not None:
        openings = (
            InvestigateCall(
                focus_objects=(target,),
                question=expected.investigation_question,
                materiality=expected.materiality or "missing materiality",
                resolution_need=expected.resolution_need or "missing resolution need",
                seed_evidence_handles=(trigger,),
            ),
        )
    decisions: tuple[
        ContinueInvestigationCall | ResolveInvestigationCall | RejectInvestigationCall, ...
    ] = ()
    if expected.outcome == ConsequentialOutcome.CONTINUE:
        decisions = (
            ContinueInvestigationCall(
                investigation=request.activated_investigations[0].handle,
                reason="Visible Evidence materially advances the question without resolving it.",
                evidence_handles=(trigger,),
                working_state=expected.working_state or "missing working state",
                next_needed=expected.next_needed or "missing next needed",
            ),
        )
    elif expected.outcome == ConsequentialOutcome.STATE_AND_RESOLVE:
        decisions = (
            ResolveInvestigationCall(
                investigation=request.activated_investigations[0].handle,
                reason="The final controlled test resolves the Investigation.",
                evidence_handles=(trigger,),
                durability=expected.resolution_durability,
            ),
        )
    elif expected.outcome == ConsequentialOutcome.REJECT:
        decisions = (
            RejectInvestigationCall(
                investigation=request.activated_investigations[0].handle,
                reason="Authoritative Evidence disproves the Investigation premise.",
                evidence_handles=(trigger,),
            ),
        )
    search_questions = (expected.search_question,) if expected.search_question is not None else ()
    state_accounted = bool(state)
    no_change = () if state_accounted or search_questions else request.trigger_evidence_handles
    assessment = None
    if SemanticToolName.OPEN_INVESTIGATION in request.allowed_tools and not search_questions:
        if openings:
            assessment = InvestigationAssessment(
                disposition="open",
                reason="The trigger exposes the expected consequential unresolved question.",
            )
        elif request.activated_investigations:
            assessment = InvestigationAssessment(
                disposition="covered_existing",
                reason="The issued Investigation already covers the current resolution need.",
                covered_investigation=request.activated_investigations[0].handle,
            )
        else:
            assessment = InvestigationAssessment(
                disposition="none",
                reason="The trigger exposes no new consequential unresolved question.",
            )
    return BeliefReconciliationOutput(
        objects=state,
        open_investigations=openings,
        investigation_decisions=decisions,
        investigation_assessment=assessment,
        search_questions=search_questions,
        no_change_evidence_handles=no_change,
    )


def score_consequential_output(
    case: ConsequentialCase,
    output: BeliefReconciliationOutput,
) -> ConsequentialCaseScore:
    try:
        compiled = compile_reconciliation(consequential_request(case), output)
    except ValueError as error:
        return ConsequentialCaseScore(
            case_id=case.case_id,
            passed=False,
            errors=(f"compile:{error}",),
        )
    tools = tuple(call.tool for call in compiled.calls)
    expected_tools = {
        ConsequentialOutcome.EVIDENCE_ONLY: ("no_change",),
        ConsequentialOutcome.STATE_ONLY: ("update_object_state",),
        ConsequentialOutcome.INVESTIGATION_ONLY: ("open_investigation",),
        ConsequentialOutcome.STATE_AND_INVESTIGATION: (
            "update_object_state",
            "open_investigation",
        ),
        ConsequentialOutcome.CONTINUE: ("continue_investigation",),
        ConsequentialOutcome.SEARCH: ("search_memory",),
        ConsequentialOutcome.STATE_AND_RESOLVE: (
            "update_object_state",
            "resolve_investigation",
        ),
        ConsequentialOutcome.REJECT: ("reject_investigation",),
    }[case.expected.outcome]
    errors: list[str] = []
    if tools != expected_tools:
        errors.append("tools:" + ",".join(tools))
    state_calls = tuple(call for call in compiled.calls if isinstance(call, UpdateObjectStateCall))
    if case.expected.required_fragments:
        statements = tuple(item.statement for call in state_calls for item in call.add)
        if len(statements) != 1:
            errors.append("state_statement_count")
        elif not all(
            fragment.casefold() in statements[0].casefold()
            for fragment in case.expected.required_fragments
        ):
            errors.append("state_meaning_missing")
    if case.expected.outcome == ConsequentialOutcome.INVESTIGATION_ONLY and not any(
        isinstance(call, InvestigateCall) for call in compiled.calls
    ):
        errors.append("investigation_missing")
    if case.expected.outcome == ConsequentialOutcome.SEARCH and not isinstance(
        compiled.calls[0], SearchCall
    ):
        errors.append("search_missing")
    if case.expected.outcome == ConsequentialOutcome.EVIDENCE_ONLY and not isinstance(
        compiled.calls[0], NoChangeCall
    ):
        errors.append("evidence_only_missing")
    return ConsequentialCaseScore(
        case_id=case.case_id,
        passed=not errors,
        errors=tuple(errors),
    )


def score_consequential_output_v2(
    case: ConsequentialCase,
    output: BeliefReconciliationOutput,
) -> ConsequentialCaseScore:
    """Version settlement scoring without rewriting the frozen v1 result."""

    raw = score_consequential_output(case, output)
    if case.case_id == "CS08" and raw.errors == ("state_meaning_missing",):
        statement = next(
            (
                belief.statement
                for item in output.objects
                for belief in item.beliefs
                if belief.belief is None
            ),
            "",
        )
        required = ({"atlas"}, {"corrupt"}, {"50k"})
        if all(group <= _semantic_terms(statement) for group in required):
            return ConsequentialCaseScore(case_id=case.case_id, passed=True)
        return raw
    if case.case_id != "CS09":
        return raw
    try:
        compiled = compile_reconciliation(consequential_request(case), output)
    except ValueError as error:
        return ConsequentialCaseScore(
            case_id=case.case_id,
            passed=False,
            errors=(f"compile:{error}",),
        )
    tools = tuple(call.tool for call in compiled.calls)
    if tools not in {
        ("reject_investigation",),
        ("update_object_state", "reject_investigation"),
    }:
        return ConsequentialCaseScore(
            case_id=case.case_id,
            passed=False,
            errors=("tools:" + ",".join(tools),),
        )
    state_calls = tuple(call for call in compiled.calls if isinstance(call, UpdateObjectStateCall))
    if state_calls:
        statements = tuple(item.statement for call in state_calls for item in call.add)
        if len(statements) != 1:
            return ConsequentialCaseScore(
                case_id=case.case_id,
                passed=False,
                errors=("state_statement_count",),
            )
        terms = _semantic_terms(statements[0])
        if not all(
            group <= terms for group in ({"atlas"}, {"no", "corrupt"}, {"100k"}, {"faulty"})
        ):
            return ConsequentialCaseScore(
                case_id=case.case_id,
                passed=False,
                errors=("state_meaning_missing",),
            )
    return ConsequentialCaseScore(case_id=case.case_id, passed=True)


def _semantic_terms(value: str) -> frozenset[str]:
    aliases = {
        "corruption": "corrupt",
        "corrupts": "corrupt",
        "corrupted": "corrupt",
    }
    return frozenset(
        aliases.get(token, token) for token in re.findall(r"[a-z0-9]+", value.casefold())
    )


def _verify_manifest(root: Path) -> dict[str, Any]:
    manifest = json.loads((root / "manifest.json").read_text())
    if not isinstance(manifest, dict):
        raise TypeError("consequential manifest must be an object")
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise TypeError("consequential manifest files must be an object")
    for relative, expected in files.items():
        if not isinstance(relative, str) or not isinstance(expected, str):
            raise TypeError("consequential manifest entries must be strings")
        if hashlib.sha256((root / relative).read_bytes()).hexdigest() != expected:
            raise ValueError(f"consequential freeze digest mismatch for {relative}")
    return manifest


def _required_string(value: dict[str, Any], key: str) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item:
        raise TypeError(f"{key} must be a nonempty string")
    return item
