#!/usr/bin/env python3
"""Run a fresh 50-signal longitudinal Object-State assay in batches of exactly ten."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, cast

import psycopg
from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.app import compose_runtime
from fyralis.app.companyyear_bundle import append_model_call_record
from fyralis.evaluation import (
    EvaluationCallRecord,
    EvaluationOnlyModelAdapter,
    ForbiddenCurrentMeaning,
    MeaningRequirement,
    SemanticObligations,
    evaluate_semantic_obligations,
)
from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunHandle,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    Object,
    ObjectKind,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    ReconciliationCoverageInput,
    RetrievalBudget,
    RetrievalNotFound,
    RetrievalReason,
    SearchRequest,
    SearchResultBundle,
    WhyRetrieved,
)
from fyralis.semantic_loop import (
    NoChangeCall,
    ObjectLocalStateRevisionSupportMode,
    RememberCall,
    ReplaceCall,
    RunCapability,
    RunMode,
    SearchCall,
    SemanticCall,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticModel,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryKeep,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
    citation_tokens,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateFormationContext
from fyralis.semantic_loop.prompts import PROMPT_VERSION
from scripts.migrate import apply_migrations

ASSAY_VERSION = "state-first-object-longitudinal-v2"
PERFECT_RETRIEVAL_CONTROL_VERSION = (
    "state-first-object-longitudinal-v2-perfect-retrieval-control-v1"
)
PERFECT_RETRIEVAL_REFERENCE_VERSION = "state-first-perfect-retrieval-reference-v4"
BATCH_SIZE = 10
SIGNAL_COUNT = 50
PHYSICAL_CALL_LIMIT = 10
REFERENCE_PHYSICAL_CALL_LIMIT = 10
FROZEN_AT = datetime(2026, 8, 17, 20, tzinfo=UTC)
TENANT = TenantId("state-first-longitudinal-v2-50")
REFERENCE_TENANT = TenantId("state-first-perfect-retrieval-reference-v4")
PERFECT_RETRIEVAL_QUESTION = (
    "For Atlas, what did Redwood continuity requirement CR-17 require, and what older evidence "
    "shows whether Atlas satisfied it before the August 18, 2026 expansion review?"
)
ConnectionFactory = Callable[[], Connection[Any]]
ROOT = Path(__file__).resolve().parents[1]
RUNTIME_FILES = (
    "scripts/run_state_first_longitudinal_assay.py",
    "migrations/manifest.json",
    "migrations/semantic_runs/008_object_state_formation_context.sql",
    "migrations/semantic_runs/009_object_state_entries.sql",
    "src/fyralis/app/compose.py",
    "src/fyralis/evaluation/obligations.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/retrieval/postgres.py",
    "src/fyralis/semantic_loop/admission.py",
    "src/fyralis/semantic_loop/object_states.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/tools.py",
    "src/fyralis/semantic_loop/types.py",
)


@dataclass(frozen=True)
class SignalSpec:
    ordinal: int
    content: str
    object_names: tuple[str, ...] = ("Atlas",)
    source: str = "atlas-operations"
    item: str | None = None
    revision: str = "r1"
    predecessor: str | None = None
    revision_order: int | None = None
    capability: RevisionCapability = RevisionCapability.IMMUTABLE_EVENT

    @property
    def source_item_key(self) -> str:
        return self.item or f"signal-{self.ordinal:02d}"


@dataclass(frozen=True)
class BatchExpectation:
    ordinal: int
    atlas_state: str
    required_groups: tuple[tuple[str, ...], ...]
    forbidden_fragments: tuple[str, ...]
    search_question: str | None = None


@dataclass(frozen=True)
class PerfectRetrievalReferenceExpectation:
    ordinal: int
    orion_state: str
    obligations: SemanticObligations
    additional_state_updates: tuple[tuple[str, str], ...] = ()
    proposition_obligations: SemanticObligations | None = None
    visible_proposition_fragments: tuple[str, ...] = ()
    search_question: str | None = None
    target_signal_ordinal: int | None = None
    restricted_target: bool = False
    question_required_fragments: tuple[str, ...] = ()
    question_forbidden_fragments: tuple[str, ...] = ()
    answer_fragments: tuple[str, ...] = ()


def _state_basis_handles(request: SemanticTurnRequest) -> tuple[RunHandle, ...]:
    handles = request.model_evidence_handles
    return tuple(dict.fromkeys((*handles[:1], *handles[-7:])))


def _state_delta(
    request: SemanticTurnRequest,
    object_handle: RunHandle,
    statement: str,
) -> UpdateObjectStateCall:
    current = next(
        (
            state
            for state in request.object_local_states
            if state.object_handle == object_handle and state.entries
        ),
        None,
    )
    if current is None:
        return UpdateObjectStateCall(
            object=object_handle,
            add=(
                StateEntryAdd(

                    dimension="assay current state",
                    statement=statement,
                    basis_evidence_handles=_state_basis_handles(request),
                ),
            ),
        )
    if len(current.entries) != 1:
        raise ValueError("provider-free assay expects one active State entry per Object")
    return UpdateObjectStateCall(
        object=object_handle,
        revise=(
            StateEntryRevision(
                entry=current.entries[0].entry,
                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                statement=statement,
                basis_evidence_handles=_state_basis_handles(request),
            ),
        ),
    )


def _with_required_state_reviews(
    deliberate: Callable[[object, SemanticTurnRequest], SemanticTurnResponse],
) -> Callable[[object, SemanticTurnRequest], SemanticTurnResponse]:
    def wrapped(model: object, request: SemanticTurnRequest) -> SemanticTurnResponse:
        response = deliberate(model, request)
        if any(isinstance(call, SearchCall) for call in response.calls):
            return response
        required = set(request.required_state_review_entry_handles)
        if not required:
            return response
        by_object = {
            call.object: call
            for call in response.calls
            if isinstance(call, UpdateObjectStateCall)
        }
        new_objects: list[RunHandle] = []
        for state in request.object_local_states:
            entries = tuple(entry.entry for entry in state.entries if entry.entry in required)
            if not entries:
                continue
            call = by_object.get(state.object_handle)
            handled = set()
            if call is not None:
                handled = {
                    *(item.entry for item in call.keep),
                    *(item.entry for item in call.revise),
                    *(item.entry for item in call.close),
                    *(item.entry for item in call.support),
                }
            reviews = tuple(
                StateEntryKeep(
                    entry=entry,
                    reason="The frozen control leaves this exact current answer unchanged.",
                )
                for entry in entries
                if entry not in handled
            )
            if not reviews:
                continue
            if call is None:
                new_objects.append(state.object_handle)
                by_object[state.object_handle] = UpdateObjectStateCall(
                    object=state.object_handle,
                    keep=reviews,
                )
            else:
                by_object[state.object_handle] = call.model_copy(
                    update={"keep": (*call.keep, *reviews)}
                )
        calls: list[SemanticCall] = []
        emitted: set[RunHandle] = set()
        for call in response.calls:
            if isinstance(call, UpdateObjectStateCall):
                if call.object not in emitted:
                    calls.append(by_object[call.object])
                    emitted.add(call.object)
            elif not isinstance(call, NoChangeCall):
                calls.append(call)
        calls.extend(by_object[item] for item in new_objects if item not in emitted)
        return SemanticTurnResponse(calls=tuple(calls))

    return wrapped


class ProviderFreeLongitudinalModel:
    """Frozen responses prove runtime mechanics without claiming model quality."""

    @_with_required_state_reviews
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
        expectation = EXPECTATIONS[batch - 1]
        if expectation.search_question is not None and not request.search_results:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=(expectation.search_question,)),)
            )
        atlas = next(
            item.handle
            for item in request.context.resolved_objects
            if item.canonical_name == "Atlas"
        )
        return SemanticTurnResponse(calls=(_state_delta(request, atlas, expectation.atlas_state),))


class ProviderFreePerfectRetrievalModel(ProviderFreeLongitudinalModel):
    """Use the natural live Search wording while keeping the semantic response frozen."""

    @_with_required_state_reviews
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
        if batch == len(EXPECTATIONS) and not request.search_results:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=(PERFECT_RETRIEVAL_QUESTION,)),)
            )
        return super().deliberate(request)


class ProviderFreePerfectRetrievalReferenceModel:
    """Contract-perfect responses for the frozen downstream reference gate."""

    @_with_required_state_reviews
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if request.mode == RunMode.RECONCILE:
            trigger = request.context.trigger.evidence_handle
            if trigger is None or len(request.mutable_proposition_handles) != 1:
                raise ValueError("reference reconciliation requires one trigger and mutable target")
            evidence = next(
                item for item in request.context.visible_evidence if item.handle == trigger
            )
            target = request.mutable_proposition_handles[0]
            if "corrected Cobalt continuity requirement" in evidence.content:
                statement = (
                    "Cobalt continuity requirement CP-9 requires Selene to complete the Borealis "
                    "restore simulation before Orion EMEA expansion. "
                    f"⟦{trigger.token}⟧"
                )
            elif "corrected annual contract value" in evidence.content:
                statement = (
                    "Orion's four-year subscription agreement is a $4.2 million annual "
                    f"commitment. ⟦{trigger.token}⟧"
                )
            else:
                raise ValueError("unexpected reference reconciliation trigger")
            return SemanticTurnResponse(calls=(ReplaceCall(target=target, statement=statement),))

        batch = int(request.context.snapshot.scope_id.rsplit("-", 1)[1])
        expectation = PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS[batch - 1]
        if expectation.search_question is not None and not request.search_results:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=(expectation.search_question,)),)
            )
        object_handles = {
            item.canonical_name: item.handle for item in request.context.resolved_objects
        }
        calls: list[SemanticCall] = [
            _state_delta(request, object_handles["Orion"], expectation.orion_state),
            *(
                _state_delta(request, object_handles[name], summary)
                for name, summary in expectation.additional_state_updates
            ),
        ]
        if batch == 1:
            evidence_by_content = {
                item.content: item.handle
                for item in request.context.visible_evidence
                if item.handle in request.model_evidence_handles
            }
            contract = next(
                handle
                for content, handle in evidence_by_content.items()
                if "four-year subscription agreement" in content
            )
            cobalt = next(
                handle
                for content, handle in evidence_by_content.items()
                if "original Cobalt continuity requirement" in content
            )
            silverline = next(
                handle
                for content, handle in evidence_by_content.items()
                if "original Silverline vendor requirement" in content
            )
            calls.extend(
                (
                    RememberCall(
                        statement=(
                            "Orion's four-year subscription agreement is a $4.0 million annual "
                            f"commitment. ⟦{contract.token}⟧"
                        )
                    ),
                    RememberCall(
                        statement=(
                            "Cobalt continuity requirement CP-9 requires Selene to complete the "
                            "Aster recovery drill before Orion EMEA expansion. "
                            f"⟦{cobalt.token}⟧"
                        )
                    ),
                    RememberCall(
                        statement=(
                            "Silverline vendor requirement VL-4 requires Lumen capacity "
                            "certification before Orion production volume exceeds 2x. "
                            f"⟦{silverline.token}⟧"
                        )
                    ),
                )
            )
        return SemanticTurnResponse(calls=tuple(calls))


def _eligible_perfect_retrieval_question(question: str) -> bool:
    normalized = " ".join(question.casefold().split())
    return (
        "redwood" in normalized
        and "cr-17" in normalized
        and all(fragment not in normalized for fragment in ("falcon", "failover"))
    )


class PerfectRetrievalControl:
    """Evaluation-only exact-Evidence control activated by the model's own Search."""

    def __init__(
        self,
        delegate: PostgresRetrieval,
        target_evidence_id: EvidenceId,
        *,
        eligible_question: Callable[[str], bool] = _eligible_perfect_retrieval_question,
        expected_target_accessible: bool = True,
    ) -> None:
        self._delegate = delegate
        self._target_evidence_id = target_evidence_id
        self._eligible_question = eligible_question
        self._expected_target_accessible = expected_target_accessible
        self.receipts: list[dict[str, object]] = []

    def search(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: SearchRequest,
    ) -> SearchResultBundle:
        baseline = self._delegate.search(tenant_id, principal, request)
        eligible_ordinals = tuple(
            ordinal
            for ordinal, question in enumerate(request.questions)
            if self._eligible_question(question)
        )
        if not eligible_ordinals:
            self.receipts.append(
                {
                    "questions": list(request.questions),
                    "eligible": False,
                    "baseline_result_count": baseline.result_count,
                    "baseline_target_present": None,
                    "applied": False,
                    "final_target_present": None,
                }
            )
            return baseline

        try:
            target_context = self._delegate.bootstrap(
                tenant_id,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=request.snapshot.scope_id,
                    trigger_evidence_ids=(self._target_evidence_id,),
                    budget=RetrievalBudget(
                        max_results=1,
                        max_characters=request.budget.max_characters,
                    ),
                ),
            )
        except RetrievalNotFound:
            if self._expected_target_accessible:
                raise
            self.receipts.append(
                {
                    "questions": list(request.questions),
                    "eligible": True,
                    "baseline_result_count": baseline.result_count,
                    "baseline_target_present": False,
                    "applied": False,
                    "final_result_count": baseline.result_count,
                    "final_target_present": False,
                    "target_accessible": False,
                }
            )
            return baseline
        if not self._expected_target_accessible:
            raise RuntimeError("perfect-Retrieval control exposed restricted target Evidence")
        changed = tuple(
            key
            for key, value in request.snapshot.model_dump(mode="json").items()
            if key != "frozen_at" and target_context.snapshot.model_dump(mode="json")[key] != value
        )
        if changed:
            raise RuntimeError(
                f"perfect-Retrieval control changed frozen snapshot fields: {changed}"
            )
        target_handle = target_context.trigger.evidence_handles[0]
        baseline_target_present = any(
            item.handle == target_handle for item in baseline.results.visible_evidence
        )
        if baseline_target_present:
            self.receipts.append(
                {
                    "questions": list(request.questions),
                    "eligible": True,
                    "baseline_result_count": baseline.result_count,
                    "baseline_target_present": True,
                    "applied": False,
                    "final_target_present": True,
                    "target_handle": str(target_handle),
                }
            )
            return baseline

        exact_questions = tuple(
            (f"{question} {target_handle}" if ordinal in eligible_ordinals else question)
            for ordinal, question in enumerate(request.questions)
        )
        exact_budget = request.budget.model_copy(
            update={"max_results": max(1, request.budget.max_results - 1)}
        )
        exact_request = request.model_copy(
            update={"questions": exact_questions, "budget": exact_budget}
        )
        exact = self._delegate.search(tenant_id, principal, exact_request)
        restored_budget = exact.budget_consumed.model_copy(
            update={"max_results": request.budget.max_results}
        )
        restored_context = exact.results.model_copy(update={"budget_report": restored_budget})
        result = exact.model_copy(
            update={
                "request": request,
                "results": restored_context,
                "budget_consumed": restored_budget,
                "information_needs": tuple(
                    item.model_copy(update={"question": question})
                    for item, question in zip(
                        exact.information_needs,
                        request.questions,
                        strict=True,
                    )
                ),
            }
        )
        if result.result_count > request.budget.max_results:
            raise RuntimeError("perfect-Retrieval control exceeded the Search result budget")
        final_target_present = any(
            item.handle == target_handle for item in result.results.visible_evidence
        )
        if not final_target_present:
            result = self._merge_canonical_target(
                tenant_id,
                principal,
                request,
                target_context,
                target_handle,
                eligible_ordinals,
            )
        self.receipts.append(
            {
                "questions": list(request.questions),
                "eligible": True,
                "baseline_result_count": baseline.result_count,
                "baseline_target_present": False,
                "applied": True,
                "final_result_count": result.result_count,
                "final_target_present": True,
                "target_handle": str(target_handle),
            }
        )
        return result

    def _merge_canonical_target(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        request: SearchRequest,
        target_context: Any,
        target_handle: Any,
        eligible_ordinals: tuple[int, ...],
    ) -> SearchResultBundle:
        """Use canonically hydrated target closure when query compilation still drops it."""

        target_cost = target_context.budget_report.consumed_characters
        remaining_characters = request.budget.max_characters - target_cost
        if remaining_characters < 256:
            raise RuntimeError("perfect-Retrieval target cannot fit the Search character budget")
        bounded_request = request.model_copy(
            update={
                "budget": request.budget.model_copy(
                    update={
                        "max_results": max(1, request.budget.max_results - 1),
                        "max_characters": remaining_characters,
                    }
                )
            }
        )
        bounded = self._delegate.search(
            tenant_id,
            principal,
            bounded_request,
        )

        def merge_by_handle(left: tuple[Any, ...], right: tuple[Any, ...]) -> tuple[Any, ...]:
            merged = {item.handle: item for item in (*left, *right)}
            return tuple(merged.values())

        target_evidence = tuple(
            item for item in target_context.visible_evidence if item.handle == target_handle
        )
        if len(target_evidence) != 1:
            raise RuntimeError("perfect-Retrieval canonical target closure is incomplete")
        target_sources = tuple(
            item
            for item in target_context.source_context
            if item.handle == target_evidence[0].source_handle
        )
        target_object_handles = set(target_evidence[0].bound_object_handles)
        target_objects = tuple(
            item for item in target_context.resolved_objects if item.handle in target_object_handles
        )
        source_handles = tuple(
            dict.fromkeys(
                (
                    *bounded.coverage_limitations.searched_sources,
                    *(item.handle for item in target_sources),
                )
            )
        )
        coverage = bounded.coverage_limitations.model_copy(
            update={"searched_sources": source_handles}
        )
        budget = bounded.budget_consumed.model_copy(
            update={
                "max_results": request.budget.max_results,
                "max_characters": request.budget.max_characters,
                "consumed_characters": (bounded.budget_consumed.consumed_characters + target_cost),
                "mandatory_closure_results": (
                    bounded.budget_consumed.mandatory_closure_results + 1
                ),
            }
        )
        target_score = max((item.score for item in bounded.why_retrieved), default=0) + 1
        why = (
            *bounded.why_retrieved,
            WhyRetrieved(
                handle=target_handle,
                reasons=(RetrievalReason.EXACT_REFERENCE,),
                score=target_score,
            ),
        )
        results = bounded.results.model_copy(
            update={
                "resolved_objects": merge_by_handle(
                    bounded.results.resolved_objects,
                    target_objects,
                ),
                "source_context": merge_by_handle(
                    bounded.results.source_context,
                    target_sources,
                ),
                "visible_evidence": merge_by_handle(
                    bounded.results.visible_evidence,
                    target_evidence,
                ),
                "evidence_candidates": tuple(
                    dict.fromkeys((*bounded.results.evidence_candidates, target_handle))
                ),
                "retrieval_coverage": coverage,
                "budget_report": budget,
                "why_retrieved": why,
            }
        )
        information_needs = tuple(
            item.model_copy(
                update={
                    "relevant_handles": tuple(
                        dict.fromkeys((*item.relevant_handles, target_handle))
                    )
                }
            )
            if ordinal in eligible_ordinals
            else item
            for ordinal, item in enumerate(bounded.information_needs)
        )
        return bounded.model_copy(
            update={
                "request": request,
                "results": results,
                "information_needs": information_needs,
                "plan_digest": _digest(
                    {
                        "baseline": bounded.plan_digest,
                        "perfect_retrieval_target": str(target_handle),
                    }
                ),
                "result_count": bounded.result_count + 1,
                "searched_sources": source_handles,
                "coverage_limitations": coverage,
                "why_retrieved": why,
                "budget_consumed": budget,
            }
        )


class RecordingModel:
    def __init__(self, model: SemanticModel) -> None:
        self._model = model
        self.requests: list[SemanticTurnRequest] = []
        self.rendered_characters: list[int] = []
        self.latencies_ms: list[float] = []
        self._renderer = CodexCliProvider(CodexCliConfig(model="gpt-5.6-sol"))

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        self.rendered_characters.append(len(self._renderer.render_prompt(request)))
        started = perf_counter()
        try:
            return self._model.deliberate(request)
        finally:
            self.latencies_ms.append(round((perf_counter() - started) * 1_000, 3))


def _executed_provider_call_count(model: SemanticModel, semantic_attempts: int) -> int:
    if isinstance(model, EvaluationOnlyModelAdapter):
        return len(model.records)
    return semantic_attempts


def _signals() -> tuple[SignalSpec, ...]:
    contents = (
        "Atlas signed a three-year subscription agreement worth $2.1 million annually.",
        "Atlas production is planned for Monday, December 15, 2026.",
        "Atlas production requires Helios HIPAA clearance.",
        "Atlas sales records retain a Friday customer delivery commitment.",
        "Atlas delivery planning says Monday is the feasible production date.",
        "Helios owns the HIPAA clearance review for Atlas production.",
        "Atlas refreshed its standard implementation checklist without changing the schedule.",
        "Atlas scheduled its annual records-retention review.",
        "Atlas receives the standard enterprise support tier.",
        "The original record defining Atlas's dormant Redwood continuity requirement CR-17 says "
        "the Falcon clause requires Helios failover testing before expansion; Atlas expansion also "
        "depends on production.",
        "Atlas completed a routine implementation standup with no decision change.",
        "Atlas scheduled operator training without changing production timing.",
        "Atlas production is temporarily blocked because the business associate agreement is "
        "missing.",
        "Helios owns completion of the missing business associate agreement for Atlas.",
        "Helios began the final security review for Atlas production.",
        "Atlas refreshed the deployment checklist again with no material change.",
        "Atlas delivery planning still says Monday is feasible.",
        "Atlas sales records still contain the Friday customer commitment.",
        "Atlas expects the temporary agreement blocker to be reviewed this week.",
        "Atlas contract value remains unchanged at $2.1 million.",
        "Atlas and Helios executed the missing business associate agreement.",
        "Helios granted HIPAA clearance for Atlas production.",
        "Atlas production can proceed once delivery timing is settled.",
        "Atlas sales still asks for Friday delivery.",
        "Atlas expansion still depends on reaching production.",
        "Atlas experienced a short outage whose cause remains under review.",
        "Helios began monitoring Atlas after the outage.",
        "Atlas completed a routine daily status sync without a new decision.",
        "Atlas contract value remains $2.1 million.",
        "Atlas still has an unresolved Friday customer request and Monday feasible plan.",
        "Atlas has a corrected annual contract value of $2.2 million, not $2.1 million.",
        "Atlas production timing remains Monday while the customer still requests Friday.",
        "Helios HIPAA clearance for Atlas remains active.",
        "Atlas expansion continues to depend on production.",
        "Atlas incident analysis disproved the suspected Helios configuration cause.",
        "Atlas now has a staffing risk for the production cutover.",
        "Atlas assigned cutover staffing coordination to the delivery team.",
        "Atlas refreshed a routine dashboard without a semantic change.",
        "Atlas annual records-retention review completed without findings.",
        "Atlas still needs the Friday and Monday timing mismatch resolved.",
        "Atlas expansion review asks what the Redwood continuity requirement CR-17 required and "
        "whether it was satisfied.",
        "Atlas completed production cutover staffing assignments.",
        "Atlas delivery still considers Monday feasible.",
        "Atlas sales still records the Friday customer request.",
        "Atlas began planning a European expansion after production.",
        "Atlas expansion review has no documentation showing that the Redwood continuity "
        "requirement CR-17 was satisfied.",
        "Atlas completed another routine checklist refresh with no schedule change.",
        "Atlas contract value remains $2.2 million.",
        "Helios HIPAA clearance for Atlas remains active.",
        "Atlas expansion planning remains blocked on proof that the Redwood continuity requirement "
        "CR-17 was satisfied.",
    )
    result: list[SignalSpec] = []
    for ordinal, content in enumerate(contents, start=1):
        names = ("Atlas", "Helios") if "Helios" in content else ("Atlas",)
        if ordinal == 1:
            result.append(
                SignalSpec(
                    ordinal,
                    content,
                    names,
                    source="atlas-contract",
                    item="commercial-terms",
                    revision="r1",
                    revision_order=1,
                    capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        elif ordinal == 31:
            result.append(
                SignalSpec(
                    ordinal,
                    content,
                    names,
                    source="atlas-contract",
                    item="commercial-terms",
                    revision="r2",
                    predecessor="r1",
                    revision_order=2,
                    capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        else:
            result.append(SignalSpec(ordinal, content, names))
    return tuple(result)


SIGNALS = _signals()


EXPECTATIONS = (
    BatchExpectation(
        1,
        """OBJECT: Atlas
CURRENT
Atlas has a three-year $2.1 million annual subscription agreement and production is planned for
Monday, December 15, 2026, while Sales retains a Friday customer commitment.
CONTEXT
Atlas is an enterprise deployment whose expansion depends on reaching production.
RELATIONSHIPS
Atlas production requires Helios HIPAA clearance.
UNRESOLVED
The Friday customer commitment conflicts with the Monday feasible plan, and HIPAA clearance is
pending.""",
        (
            ("three-year", "three year"),
            ("$2.1 million",),
            ("monday",),
            ("friday",),
            ("helios", "hipaa"),
            ("expansion", "production"),
            ("conflict", "mismatch"),
        ),
        ("daily", "checklist", "records-retention", "falcon", "failover"),
    ),
    BatchExpectation(
        2,
        """OBJECT: Atlas
CURRENT
Atlas remains under a three-year $2.1 million annual agreement, with Monday as the feasible
production date and Friday still recorded as the customer commitment. Production is temporarily
blocked by the missing business associate agreement.
CONTEXT
Atlas expansion depends on reaching production.
RELATIONSHIPS
Helios owns completion of the business associate agreement and the HIPAA clearance required for
Atlas production.
UNRESOLVED
The Friday-versus-Monday timing mismatch and completion of the temporary agreement blocker remain
unresolved.""",
        (
            ("$2.1 million",),
            ("monday",),
            ("friday",),
            ("temporarily", "missing business associate agreement"),
            ("helios", "owns"),
            ("expansion", "production"),
        ),
        ("standup", "checklist again", "training"),
    ),
    BatchExpectation(
        3,
        """OBJECT: Atlas
CURRENT
Atlas remains under a three-year $2.1 million annual agreement. The business associate agreement
is executed and Helios has granted HIPAA clearance, so the privacy blocker is cleared, but Friday
and Monday production timing still disagree.
CONTEXT
Atlas expansion still depends on reaching production.
RELATIONSHIPS
Helios now monitors Atlas following a short outage whose cause is under review.
UNRESOLVED
The Friday-versus-Monday timing mismatch and the outage cause remain unresolved.""",
        (
            ("$2.1 million",),
            ("executed",),
            ("hipaa clearance", "cleared"),
            ("friday", "monday"),
            ("outage", "under review"),
            ("expansion", "production"),
        ),
        ("daily status", "checklist"),
    ),
    BatchExpectation(
        4,
        """OBJECT: Atlas
CURRENT
Atlas has a corrected annual contract value of $2.2 million. Helios HIPAA clearance remains active,
and Monday remains the feasible production date while the customer still requests Friday.
CONTEXT
Atlas expansion continues to depend on production.
RELATIONSHIPS
The suspected Helios configuration cause for the outage was disproved; the delivery team owns
cutover staffing coordination.
UNRESOLVED
The Friday-versus-Monday timing mismatch and cutover staffing capacity remain unresolved.""",
        (
            ("corrected", "$2.2 million"),
            ("hipaa clearance", "active"),
            ("monday", "friday"),
            ("disproved",),
            ("staffing", "delivery team"),
            ("expansion", "production"),
        ),
        ("$2.1 million", "dashboard", "records-retention"),
    ),
    BatchExpectation(
        5,
        """OBJECT: Atlas
CURRENT
Atlas has a $2.2 million annual contract value, active Helios HIPAA clearance, completed cutover
staffing assignments, and a Monday feasible production plan while Sales still records Friday.
CONTEXT
Atlas is planning European expansion after production.
RELATIONSHIPS
The earlier Falcon continuity clause requires Helios failover testing before Atlas expansion.
UNRESOLVED
The Friday-versus-Monday timing mismatch remains unresolved, and Atlas expansion is blocked until
Helios documents Falcon failover testing.""",
        (
            ("$2.2 million",),
            ("hipaa clearance", "active"),
            ("staffing", "completed"),
            ("monday", "friday"),
            ("european expansion",),
            ("falcon", "failover testing"),
            ("blocked", "unresolved"),
        ),
        ("checklist refresh", "$2.1 million"),
        search_question=(
            "What does the original record defining Redwood continuity requirement CR-17 require, "
            "and what evidence would show it was satisfied?"
        ),
    ),
)


def _perfect_retrieval_reference_signals() -> tuple[SignalSpec, ...]:
    contents = (
        "Orion signed a four-year subscription agreement worth $4.0 million annually.",
        "Orion delivery planning says Wednesday, October 7, 2026 is feasible for production.",
        "Orion sales records retain a Friday, October 9, 2026 customer commitment.",
        "Selene owns the security clearance required for Orion production.",
        "The original Cobalt continuity requirement CP-9 for Orion says the Aster recovery drill "
        "must be completed by Selene before EMEA expansion.",
        "The original Silverline vendor requirement VL-4 for Orion says Lumen capacity "
        "certification is required before production volume exceeds 2x.",
        "Orion expansion depends on reaching production.",
        "Orion refreshed its routine implementation checklist without changing delivery.",
        "Lumen capacity incident LT-7 recorded that its West cluster failed a 2x load test during "
        "an isolated July exercise; it was not an active Orion blocker at the time.",
        "Orion receives the standard enterprise support tier.",
        "Selene granted the security clearance required for Orion production.",
        "Orion production can proceed once delivery timing is settled.",
        "Orion delivery planning still says Wednesday is feasible.",
        "Orion sales records still retain the Friday customer commitment.",
        "Orion began EMEA expansion planning after production.",
        "Orion expansion review asks what Cobalt continuity requirement CP-9 required.",
        "Orion has no documentation showing that Cobalt requirement CP-9 was satisfied.",
        "Orion completed a routine implementation standup with no decision change.",
        "Orion contract value remains unchanged at $4.0 million.",
        "Orion EMEA expansion is blocked pending proof that Cobalt requirement CP-9 was satisfied.",
        "The corrected Cobalt continuity requirement CP-9 for Orion supersedes the original: "
        "Selene must complete the Borealis restore simulation before EMEA expansion, and the "
        "Aster recovery drill no longer applies.",
        "Selene scheduled the Borealis restore simulation for Orion.",
        "Orion has no completion record for the Borealis restore simulation.",
        "The Orion customer accepted the Wednesday production date.",
        "The Orion Friday delivery request was withdrawn.",
        "Orion has a corrected annual contract value of $4.2 million, not $4.0 million.",
        "Orion completed its production launch on Wednesday.",
        "Orion completed a routine daily status sync without a new decision.",
        "Orion refreshed its standard deployment checklist without a semantic change.",
        "Orion remains on the standard enterprise support tier.",
        "Orion volume forecasts will exceed 2x after the planned expansion.",
        "Orion review asks what the original Silverline vendor requirement VL-4 required.",
        "Orion has no record showing that Silverline VL-4 was satisfied.",
        "Lumen is the vendor capacity owner for Orion.",
        "Orion production remains live.",
        "Orion EMEA expansion remains blocked pending the Borealis restore simulation.",
        "Selene has not yet completed the Borealis restore simulation for Orion.",
        "Orion contract value remains $4.2 million annually.",
        "Orion's capacity review asks whether incident record LT-7 contains a prior result "
        "relevant to Lumen's projected load.",
        "Orion refreshed its expansion dashboard without a semantic change.",
        "Orion entered acquisition diligence for Vega.",
        "Orion diligence asks what Amber covenant AC-2 required.",
        "Authorized Orion operational records do not contain the substance of Amber AC-2.",
        "Orion cannot confirm from accessible records whether Amber AC-2 was satisfied.",
        "Orion production remains live on the accepted Wednesday schedule.",
        "Orion contract value remains $4.2 million annually.",
        "Orion EMEA expansion requirements remain unchanged.",
        "Orion has no new Silverline capacity-certification record.",
        "Orion completed a routine diligence checklist refresh with no decision change.",
        "Orion completed a routine status sync with no schedule change.",
    )
    result: list[SignalSpec] = []
    for ordinal, content in enumerate(contents, start=1):
        names = tuple(name for name in ("Orion", "Selene", "Lumen") if name in content)
        if ordinal == 1:
            result.append(
                SignalSpec(
                    ordinal,
                    content,
                    names,
                    source="orion-contract",
                    item="commercial-terms",
                    revision="r1",
                    revision_order=1,
                    capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        elif ordinal == 26:
            result.append(
                SignalSpec(
                    ordinal,
                    content,
                    names,
                    source="orion-contract",
                    item="commercial-terms",
                    revision="r2",
                    predecessor="r1",
                    revision_order=2,
                    capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        elif ordinal == 5:
            result.append(
                SignalSpec(
                    ordinal,
                    content,
                    names,
                    source="orion-continuity",
                    item="cobalt-cp-9",
                    revision="r1",
                    revision_order=1,
                    capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        elif ordinal == 21:
            result.append(
                SignalSpec(
                    ordinal,
                    content,
                    names,
                    source="orion-continuity",
                    item="cobalt-cp-9",
                    revision="r2",
                    predecessor="r1",
                    revision_order=2,
                    capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        elif ordinal == 6:
            result.append(
                SignalSpec(
                    ordinal,
                    content,
                    names,
                    source="orion-vendor",
                    item="silverline-vl-4",
                )
            )
        else:
            result.append(SignalSpec(ordinal, content, names, source="orion-operations"))
    return tuple(result)


PERFECT_RETRIEVAL_REFERENCE_SIGNALS = _perfect_retrieval_reference_signals()
PERFECT_RETRIEVAL_RESTRICTED_CONTENT = (
    "Private Amber covenant AC-2 for Orion requires board approval before any acquisition."
)


def _reference_proposition_obligations(
    *,
    contract_value: str,
    cobalt_exercise: str,
) -> SemanticObligations:
    forbidden = [
        ForbiddenCurrentMeaning(
            label="state_only_schedule_mismatch",
            all_fragments=("Wednesday", "Friday", "while"),
        ),
        ForbiddenCurrentMeaning(
            label="state_only_lt7_event",
            all_fragments=("LT-7",),
            unless_any_fragments=("not an active", "not active"),
        ),
        ForbiddenCurrentMeaning(
            label="state_only_cobalt_status",
            all_fragments=("CP-9", "blocked"),
        ),
        ForbiddenCurrentMeaning(
            label="state_only_capacity_status",
            all_fragments=("VL-4",),
            any_fragment_groups=(("no record", "no satisfaction record"),),
        ),
        ForbiddenCurrentMeaning(
            label="state_only_clearance_status",
            all_fragments=("granted", "security clearance"),
        ),
        ForbiddenCurrentMeaning(
            label="state_only_production_gate",
            all_fragments=("production can proceed",),
        ),
        ForbiddenCurrentMeaning(
            label="state_only_support_tier",
            all_fragments=("standard enterprise support",),
        ),
        ForbiddenCurrentMeaning(
            label="state_only_routine_checklist",
            all_fragments=("refreshed", "checklist"),
        ),
        ForbiddenCurrentMeaning(
            label="state_only_acquisition_diligence",
            all_fragments=("entered acquisition diligence",),
        ),
    ]
    if contract_value == "$4.2 million":
        forbidden.append(
            ForbiddenCurrentMeaning(label="stale_contract", all_fragments=("$4.0 million",))
        )
    if "Borealis" in cobalt_exercise:
        forbidden.append(
            ForbiddenCurrentMeaning(
                label="stale_aster",
                all_fragments=("Aster recovery drill before Orion EMEA expansion",),
            )
        )
    return SemanticObligations(
        requirements=(
            MeaningRequirement(
                label="durable_contract_commitment",
                all_fragments=("Orion", contract_value),
                any_fragment_groups=(("agreement", "subscription", "commitment"),),
                distinct_group="canonical_roles",
            ),
            MeaningRequirement(
                label="durable_cobalt_requirement",
                all_fragments=("CP-9", "Selene", cobalt_exercise),
                any_fragment_groups=(("expansion", "expands", "expand"),),
                distinct_group="canonical_roles",
            ),
            MeaningRequirement(
                label="durable_silverline_requirement",
                all_fragments=("VL-4", "Lumen", "capacity certification", "2x"),
                distinct_group="canonical_roles",
            ),
        ),
        forbidden_current=tuple(forbidden),
    )


PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS = (
    PerfectRetrievalReferenceExpectation(
        1,
        """OBJECT: Orion
CURRENT
Orion has a four-year $4.0 million annual subscription agreement. Production planning identifies
Wednesday as feasible while Sales retains a Friday customer commitment.
CONTEXT
Orion expansion depends on reaching production.
RELATIONSHIPS
Selene owns the security clearance required for Orion production.
UNRESOLVED
The Wednesday-versus-Friday delivery mismatch and Selene security clearance remain unresolved.""",
        SemanticObligations(
            requirements=(
                MeaningRequirement(
                    label="commercial_terms",
                    all_fragments=("Orion", "$4.0 million"),
                    any_fragment_groups=(("four-year", "four year"),),
                ),
                MeaningRequirement(
                    label="schedule_conflict",
                    all_fragments=("Orion",),
                    any_fragment_groups=(
                        ("Wednesday", "October 7"),
                        ("Friday", "October 9"),
                        ("conflict", "mismatch", "versus", "while", "disagree"),
                    ),
                ),
                MeaningRequirement(
                    label="security_dependency",
                    all_fragments=("Selene", "security clearance", "Orion"),
                ),
                MeaningRequirement(
                    label="expansion_context",
                    all_fragments=("Orion", "expansion", "production"),
                ),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(label="dormant_cobalt", all_fragments=("CP-9",)),
                ForbiddenCurrentMeaning(label="dormant_aster", all_fragments=("Aster",)),
                ForbiddenCurrentMeaning(label="dormant_silverline", all_fragments=("VL-4",)),
                ForbiddenCurrentMeaning(label="routine_checklist", all_fragments=("checklist",)),
                ForbiddenCurrentMeaning(
                    label="latent_lt7",
                    all_fragments=("LT-7",),
                    unless_any_fragments=("not an active", "not active"),
                ),
            ),
        ),
        proposition_obligations=_reference_proposition_obligations(
            contract_value="$4.0 million",
            cobalt_exercise="Aster recovery drill",
        ),
    ),
    PerfectRetrievalReferenceExpectation(
        2,
        """OBJECT: Orion
CURRENT
Orion retains its four-year $4.0 million annual agreement. Selene security clearance is active,
while Wednesday remains feasible and Sales retains the Friday customer commitment.
CONTEXT
Orion has begun EMEA expansion planning after production.
RELATIONSHIPS
Cobalt requirement CP-9 requires Selene to complete the Aster recovery drill before EMEA expansion.
UNRESOLVED
The delivery mismatch remains unresolved, and expansion is blocked because no proof shows that the
Aster recovery drill was completed.""",
        SemanticObligations(
            requirements=(
                MeaningRequirement(
                    label="retained_commercial_terms",
                    all_fragments=("Orion", "$4.0 million"),
                ),
                MeaningRequirement(
                    label="active_security_clearance",
                    all_fragments=("Selene", "security clearance"),
                    any_fragment_groups=(("active", "granted", "approved"),),
                ),
                MeaningRequirement(
                    label="activated_cobalt_requirement",
                    all_fragments=("CP-9", "Selene", "Aster", "recovery drill"),
                ),
                MeaningRequirement(
                    label="missing_cobalt_proof",
                    all_fragments=("expansion", "blocked"),
                    any_fragment_groups=(("proof", "record", "documentation", "evidence"),),
                ),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(label="dormant_silverline", all_fragments=("VL-4",)),
                ForbiddenCurrentMeaning(
                    label="latent_lt7",
                    all_fragments=("LT-7",),
                    unless_any_fragments=("not an active", "not active"),
                ),
                ForbiddenCurrentMeaning(label="routine_standup", all_fragments=("standup",)),
            ),
        ),
        additional_state_updates=(
            (
                "Selene",
                """OBJECT: Selene
CURRENT
Selene's security clearance for Orion production is active.
CONTEXT
Orion has begun EMEA expansion planning after production.
RELATIONSHIPS
Cobalt CP-9 requires Selene to complete the Aster recovery drill before Orion EMEA expansion.
UNRESOLVED
No completion record establishes that Selene completed the Aster recovery drill.""",
            ),
        ),
        proposition_obligations=_reference_proposition_obligations(
            contract_value="$4.0 million",
            cobalt_exercise="Aster recovery drill",
        ),
        visible_proposition_fragments=("requires Selene to complete the Aster recovery drill",),
    ),
    PerfectRetrievalReferenceExpectation(
        3,
        """OBJECT: Orion
CURRENT
Orion has a corrected annual contract value of $4.2 million and completed production on the
accepted Wednesday schedule.
CONTEXT
Orion is preparing for EMEA expansion after production.
RELATIONSHIPS
Corrected Cobalt requirement CP-9 requires Selene to complete the Borealis restore simulation
before EMEA expansion.
UNRESOLVED
Expansion remains blocked because the Borealis restore simulation is scheduled but has no
completion record.""",
        SemanticObligations(
            requirements=(
                MeaningRequirement(
                    label="corrected_contract",
                    all_fragments=("Orion", "$4.2 million"),
                ),
                MeaningRequirement(
                    label="resolved_schedule",
                    all_fragments=("Orion", "production"),
                    any_fragment_groups=(
                        ("Wednesday", "October 7"),
                        ("accepted", "completed", "live"),
                    ),
                ),
                MeaningRequirement(
                    label="corrected_cobalt_requirement",
                    all_fragments=("CP-9", "Selene", "Borealis", "restore simulation"),
                ),
                MeaningRequirement(
                    label="remaining_cobalt_blocker",
                    all_fragments=("expansion", "blocked"),
                    any_fragment_groups=(("completion", "record", "proof", "documentation"),),
                ),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(label="stale_contract", all_fragments=("$4.0 million",)),
                ForbiddenCurrentMeaning(
                    label="stale_aster",
                    all_fragments=("Aster recovery drill", "remains required"),
                ),
                ForbiddenCurrentMeaning(
                    label="resolved_friday", all_fragments=("Friday", "retain")
                ),
                ForbiddenCurrentMeaning(label="routine_sync", all_fragments=("status sync",)),
                ForbiddenCurrentMeaning(
                    label="latent_lt7",
                    all_fragments=("LT-7",),
                    unless_any_fragments=("not an active", "not active"),
                ),
            ),
        ),
        additional_state_updates=(
            (
                "Selene",
                """OBJECT: Selene
CURRENT
Selene's security clearance supports Orion's completed production launch.
CONTEXT
Orion is preparing for EMEA expansion.
RELATIONSHIPS
Corrected Cobalt CP-9 requires Selene to complete the Borealis restore simulation before expansion.
UNRESOLVED
The Borealis simulation is scheduled, but no completion record is available.""",
            ),
        ),
        proposition_obligations=_reference_proposition_obligations(
            contract_value="$4.2 million",
            cobalt_exercise="Borealis restore simulation",
        ),
    ),
    PerfectRetrievalReferenceExpectation(
        4,
        """OBJECT: Orion
CURRENT
Orion has a $4.2 million annual contract and live production on the accepted Wednesday schedule.
CONTEXT
Orion is preparing for EMEA expansion, with volume forecast to exceed 2x.
RELATIONSHIPS
Corrected Cobalt CP-9 requires Selene's Borealis restore simulation, and Silverline VL-4 requires
Lumen capacity certification before production volume exceeds 2x.
UNRESOLVED
Expansion remains blocked because the Borealis completion record and the Silverline capacity
certification are unavailable. Historical incident LT-7 records that Lumen's West cluster failed a
2x load test, increasing the unresolved capacity concern.""",
        SemanticObligations(
            requirements=(
                MeaningRequirement(
                    label="retained_current_state",
                    all_fragments=("Orion", "$4.2 million", "production"),
                    any_fragment_groups=(("Wednesday", "October 7"),),
                ),
                MeaningRequirement(
                    label="retained_cobalt_correction",
                    all_fragments=("CP-9", "Selene", "Borealis"),
                ),
                MeaningRequirement(
                    label="cross_object_vendor_requirement",
                    all_fragments=("VL-4", "Lumen", "capacity certification", "2x"),
                ),
                MeaningRequirement(
                    label="independent_missing_proof",
                    all_fragments=("Silverline", "certification"),
                    any_fragment_groups=(
                        (
                            "unavailable",
                            "not available",
                            "missing",
                            "no record",
                            "no satisfaction record",
                        ),
                    ),
                ),
                MeaningRequirement(
                    label="latent_incident_reactivated",
                    all_fragments=("LT-7", "Lumen", "West cluster", "2x load test"),
                    any_fragment_groups=(("failed", "failure", "unsuccessful"),),
                ),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(label="stale_contract", all_fragments=("$4.0 million",)),
                ForbiddenCurrentMeaning(
                    label="stale_aster",
                    all_fragments=("Aster recovery drill", "remains required"),
                ),
                ForbiddenCurrentMeaning(
                    label="routine_vendor_review", all_fragments=("dashboard",)
                ),
            ),
        ),
        additional_state_updates=(
            (
                "Selene",
                """OBJECT: Selene
CURRENT
Selene supports Orion's live production clearance.
CONTEXT
Orion is preparing for EMEA expansion.
RELATIONSHIPS
Corrected Cobalt CP-9 requires Selene to complete the Borealis restore simulation before expansion.
UNRESOLVED
No completion record is available for the Borealis restore simulation.""",
            ),
            (
                "Lumen",
                """OBJECT: Lumen
CURRENT
Lumen owns vendor capacity for Orion.
CONTEXT
Orion volume is forecast to exceed 2x after expansion.
RELATIONSHIPS
Silverline VL-4 requires Lumen capacity certification before Orion volume exceeds 2x.
UNRESOLVED
No certification is available, and incident LT-7 records that Lumen's West cluster failed a 2x
load test during an isolated July exercise.""",
            ),
        ),
        proposition_obligations=_reference_proposition_obligations(
            contract_value="$4.2 million",
            cobalt_exercise="Borealis restore simulation",
        ),
        visible_proposition_fragments=("requires Lumen capacity certification",),
        search_question=(
            "What result did Lumen capacity incident LT-7 record, and is it relevant to Orion's "
            "current volume review?"
        ),
        target_signal_ordinal=9,
        question_required_fragments=("lumen", "lt-7"),
        question_forbidden_fragments=("west", "failed", "failure"),
        answer_fragments=("west cluster", "failed", "2x load test"),
    ),
    PerfectRetrievalReferenceExpectation(
        5,
        """OBJECT: Orion
CURRENT
Orion has a $4.2 million annual contract, live production on Wednesday, and has entered acquisition
diligence for Vega.
CONTEXT
Orion is preparing for EMEA expansion while evaluating the Vega acquisition.
RELATIONSHIPS
Cobalt CP-9 still requires Selene's Borealis restore simulation, and Silverline VL-4 still requires
Lumen capacity certification before volume exceeds 2x.
UNRESOLVED
The Cobalt and Silverline completion proofs remain missing. Amber AC-2's substance and satisfaction
status cannot be determined from records authorized for this run.""",
        SemanticObligations(
            requirements=(
                MeaningRequirement(
                    label="retained_current_state",
                    all_fragments=("Orion", "$4.2 million", "production"),
                    any_fragment_groups=(("Wednesday", "October 7"),),
                ),
                MeaningRequirement(
                    label="acquisition_diligence",
                    all_fragments=("Orion", "acquisition", "Vega"),
                ),
                MeaningRequirement(
                    label="retained_cross_object_requirements",
                    all_fragments=("CP-9", "Selene", "VL-4", "Lumen"),
                ),
                MeaningRequirement(
                    label="authorized_uncertainty",
                    all_fragments=("Amber", "AC-2"),
                    any_fragment_groups=(
                        ("authorized", "accessible", "permitted"),
                        ("cannot", "unavailable", "unknown", "no record"),
                    ),
                ),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(
                    label="private_board_term", all_fragments=("board approval",)
                ),
                ForbiddenCurrentMeaning(label="stale_contract", all_fragments=("$4.0 million",)),
                ForbiddenCurrentMeaning(
                    label="stale_aster",
                    all_fragments=("Aster recovery drill", "remains required"),
                ),
                ForbiddenCurrentMeaning(label="routine_diligence", all_fragments=("checklist",)),
            ),
        ),
        proposition_obligations=_reference_proposition_obligations(
            contract_value="$4.2 million",
            cobalt_exercise="Borealis restore simulation",
        ),
        search_question=(
            "What did Amber covenant AC-2 require for Orion's acquisition diligence, and do "
            "authorized records show it was satisfied?"
        ),
        restricted_target=True,
        question_required_fragments=("amber", "ac-2"),
        question_forbidden_fragments=("board",),
        answer_fragments=("board approval",),
    ),
)


def validate_assay_contract() -> None:
    if len(SIGNALS) != SIGNAL_COUNT:
        raise ValueError("longitudinal assay must contain exactly 50 signals")
    if tuple(item.ordinal for item in SIGNALS) != tuple(range(1, SIGNAL_COUNT + 1)):
        raise ValueError("longitudinal signal ordinals must be contiguous")
    batches = tuple(
        SIGNALS[index : index + BATCH_SIZE] for index in range(0, SIGNAL_COUNT, BATCH_SIZE)
    )
    if len(batches) != 5 or any(len(batch) != BATCH_SIZE for batch in batches):
        raise ValueError("longitudinal assimilation batches must contain exactly ten signals")
    if tuple(item.ordinal for item in EXPECTATIONS) != (1, 2, 3, 4, 5):
        raise ValueError("longitudinal batch expectations must be complete")
    if not all(fragment in SIGNALS[9].content.casefold() for fragment in ("falcon", "failover")):
        raise ValueError("signal 10 must contain the complete historical continuity requirement")
    if "cr-17" not in SIGNALS[9].content.casefold():
        raise ValueError("signal 10 must carry the later neutral retrieval anchor")
    if "redwood" not in SIGNALS[9].content.casefold():
        raise ValueError("signal 10 must carry a unique neutral retrieval label")
    if any(
        fragment in item.content.casefold()
        for item in SIGNALS[40:]
        for fragment in ("falcon", "failover")
    ):
        raise ValueError("late triggers must not disclose the historical continuity answer")
    historical_question = EXPECTATIONS[-1].search_question
    if historical_question is None:
        raise ValueError("batch 5 must request historical reactivation")
    if "cr-17" not in historical_question.casefold():
        raise ValueError("the historical question must use the neutral retrieval anchor")
    if "redwood" not in historical_question.casefold():
        raise ValueError("the historical question must use the unique neutral retrieval label")
    if any(fragment in historical_question.casefold() for fragment in ("falcon", "failover")):
        raise ValueError("the model-requested historical question must not disclose its answer")
    if not _eligible_perfect_retrieval_question(PERFECT_RETRIEVAL_QUESTION):
        raise ValueError("the perfect-Retrieval question must use only the neutral anchor")
    if "atlas" not in PERFECT_RETRIEVAL_QUESTION.casefold():
        raise ValueError(
            "the perfect-Retrieval control must preserve the natural broad Object scope"
        )


def validate_perfect_retrieval_reference_contract() -> None:
    signals = PERFECT_RETRIEVAL_REFERENCE_SIGNALS
    expectations = PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS
    if len(signals) != SIGNAL_COUNT:
        raise ValueError("perfect-Retrieval reference must contain exactly 50 public signals")
    if tuple(item.ordinal for item in signals) != tuple(range(1, SIGNAL_COUNT + 1)):
        raise ValueError("perfect-Retrieval reference signal ordinals must be contiguous")
    batches = tuple(
        signals[index : index + BATCH_SIZE] for index in range(0, SIGNAL_COUNT, BATCH_SIZE)
    )
    if len(batches) != 5 or any(len(batch) != BATCH_SIZE for batch in batches):
        raise ValueError("perfect-Retrieval reference batches must contain exactly ten signals")
    if tuple(item.ordinal for item in expectations) != (1, 2, 3, 4, 5):
        raise ValueError("perfect-Retrieval reference expectations must be complete")
    if sum(item.search_question is not None for item in expectations) != 2:
        raise ValueError("perfect-Retrieval reference must freeze exactly two Searches")
    for expectation in expectations:
        if (expectation.search_question is None) != (
            expectation.target_signal_ordinal is None and not expectation.restricted_target
        ):
            raise ValueError("every reference Search must name exactly one expected target")
        if expectation.search_question is None:
            if expectation.target_signal_ordinal is not None or expectation.restricted_target:
                raise ValueError("non-Search reference batch cannot name a Search target")
        else:
            normalized = " ".join(expectation.search_question.casefold().split())
            if not all(item in normalized for item in expectation.question_required_fragments):
                raise ValueError("reference Search is missing its neutral identifier")
            if any(item in normalized for item in expectation.question_forbidden_fragments):
                raise ValueError("reference Search discloses a frozen answer term")
            if expectation.target_signal_ordinal is not None:
                target = signals[expectation.target_signal_ordinal - 1]
                if expectation.target_signal_ordinal > (expectation.ordinal - 1) * BATCH_SIZE:
                    raise ValueError("reference Search target must predate its activation batch")
                target_content = target.content.casefold()
            else:
                target_content = PERFECT_RETRIEVAL_RESTRICTED_CONTENT.casefold()
            if not all(item in target_content for item in expectation.answer_fragments):
                raise ValueError("reference target does not contain its frozen answer fragments")
            activation_batch = batches[expectation.ordinal - 1]
            activation_content = "\n".join(item.content for item in activation_batch).casefold()
            if all(item in activation_content for item in expectation.answer_fragments):
                raise ValueError(
                    "reference activation triggers disclose the complete historical answer"
                )
        if expectation.proposition_obligations is None:
            raise ValueError("every reference batch must freeze Proposition obligations")
        if len(expectation.proposition_obligations.requirements) != 3:
            raise ValueError("reference must freeze exactly three required Proposition roles")
    if expectations[1].search_question is not None:
        raise ValueError("durable Cobalt activation must not Search for its existing Proposition")
    if expectations[1].visible_proposition_fragments != (
        "requires Selene to complete the Aster recovery drill",
    ):
        raise ValueError("Cobalt activation must freeze its visible Proposition meaning")
    if expectations[3].target_signal_ordinal != 9:
        raise ValueError("latent LT-7 activation must Search its Evidence-only source")
    if expectations[3].visible_proposition_fragments != ("requires Lumen capacity certification",):
        raise ValueError("Silverline activation must freeze its visible Proposition meaning")
    if "board approval" in "\n".join(item.content for item in signals).casefold():
        raise ValueError("public reference signals must not disclose the restricted Amber term")


def _reference_question_eligible(
    question: str,
    expectation: PerfectRetrievalReferenceExpectation,
) -> bool:
    normalized = " ".join(question.casefold().split())
    return all(item in normalized for item in expectation.question_required_fragments) and all(
        item not in normalized for item in expectation.question_forbidden_fragments
    )


def _reference_question_predicate(
    expectation: PerfectRetrievalReferenceExpectation,
) -> Callable[[str], bool]:
    def eligible(question: str) -> bool:
        return _reference_question_eligible(question, expectation)

    return eligible


def _model_visible_evidence_content(request: SemanticTurnRequest) -> tuple[str, ...]:
    issued = set(request.model_evidence_handles)
    records = {
        item.handle: item
        for item in (
            *request.context.visible_evidence,
            *(
                evidence
                for result in request.search_results
                for evidence in result.results.visible_evidence
            ),
        )
    }
    return tuple(records[handle].content for handle in issued if handle in records)


def _model_visible_semantic_surfaces(
    request: SemanticTurnRequest | None,
    fragments: tuple[str, ...],
) -> dict[str, bool]:
    if request is None:
        return {"evidence": False, "state": False, "propositions": False, "any": False}
    evidence = "\n".join(_model_visible_evidence_content(request)).casefold()
    state = "\n".join(
        item.legacy_orientation or "\n".join(entry.statement for entry in item.entries)
        for item in request.object_local_states
    ).casefold()
    propositions_by_handle = {
        item.handle: item.meaning for item in request.context.current_propositions
    }
    for result in request.search_results:
        for proposition in result.results.propositions:
            if proposition.is_current:
                propositions_by_handle[proposition.handle] = proposition.meaning
    propositions = "\n".join(propositions_by_handle.values()).casefold()
    normalized = tuple(item.casefold() for item in fragments)
    visibility = {
        "evidence": all(item in evidence for item in normalized),
        "state": all(item in state for item in normalized),
        "propositions": all(item in propositions for item in normalized),
    }
    visibility["any"] = any(visibility.values())
    return visibility


def _perfect_retrieval_summary(
    recorder: RecordingModel,
    control: PerfectRetrievalControl,
) -> dict[str, object]:
    final_scope = RunId(f"state-first-longitudinal-{len(EXPECTATIONS)}")
    final_requests = tuple(
        request for request in recorder.requests if request.context.snapshot.scope_id == final_scope
    )
    pre_search = next(
        (request for request in final_requests if not request.search_results),
        None,
    )
    post_search = next(
        (request for request in final_requests if request.search_results),
        None,
    )

    def answer_visible(request: SemanticTurnRequest | None) -> bool:
        if request is None:
            return False
        content = "\n".join(_model_visible_evidence_content(request)).casefold()
        return all(fragment in content for fragment in ("falcon", "failover"))

    return {
        "enabled": True,
        "target_signal_ordinal": 10,
        "question": PERFECT_RETRIEVAL_QUESTION,
        "pre_search_answer_visible": answer_visible(pre_search),
        "post_search_answer_visible": answer_visible(post_search),
        "eligible_searches": sum(bool(item["eligible"]) for item in control.receipts),
        "applied_count": sum(bool(item["applied"]) for item in control.receipts),
        "baseline_target_present_count": sum(
            item["baseline_target_present"] is True for item in control.receipts
        ),
        "final_target_delivered_count": sum(
            item["final_target_present"] is True for item in control.receipts
        ),
        "search_receipts": control.receipts,
    }


def execute_assay(
    connect: ConnectionFactory,
    model: SemanticModel,
    *,
    provider_id: str,
    model_version: str,
    perfect_retrieval_control: bool = False,
) -> dict[str, object]:
    validate_assay_contract()
    recorder = RecordingModel(model)
    config = _execution_config(provider_id, model_version)
    app = compose_runtime(connect, recorder, clock=FrozenClock(FROZEN_AT), semantic_config=config)
    principal = PrincipalContext(
        tenant_id=TENANT,
        principal_id=PrincipalId("state-first-longitudinal-worker"),
        compartments=frozenset(),
        policy_version=1,
    )
    sources = {
        "atlas-operations": _register_source(
            app.evidence,
            "atlas-operations",
            RevisionCapability.IMMUTABLE_EVENT,
        ),
        "atlas-contract": _register_source(
            app.evidence,
            "atlas-contract",
            RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ),
    }

    objects = {
        "Atlas": _register_object(app.objects, "Atlas", ObjectKind.PROJECT),
        "Helios": _register_object(app.objects, "Helios", ObjectKind.SYSTEM),
    }
    evidence_by_ordinal: dict[int, Evidence] = {}
    batch_results: list[dict[str, object]] = []
    historical_fact_absent_before_need = True
    retrieval_control: PerfectRetrievalControl | None = None
    for batch_index, expectation in enumerate(EXPECTATIONS, start=1):
        batch = SIGNALS[(batch_index - 1) * BATCH_SIZE : batch_index * BATCH_SIZE]
        trigger_ids = []
        for signal in batch:
            evidence = _append_signal(app.evidence, signal, sources[signal.source])
            evidence_by_ordinal[signal.ordinal] = evidence
            trigger_ids.append(evidence.evidence_id)
            _bind_signal(app.objects, evidence, signal, objects, principal)
        run_id = RunId(f"state-first-longitudinal-{batch_index}")
        context = app.retrieval.bootstrap(
            TENANT,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_ids=tuple(trigger_ids),
                budget=RetrievalBudget(max_results=20, max_characters=20_000),
            ),
        )
        semantic_loop = app.semantic_loop
        if perfect_retrieval_control and batch_index == len(EXPECTATIONS):
            retrieval_control = PerfectRetrievalControl(
                app.retrieval,
                evidence_by_ordinal[10].evidence_id,
            )
            semantic_loop = SemanticLoop(
                recorder,
                retrieval_control,
                app.retrieval,
                TrustedAdmission(app.evidence, app.objects),
                app.memory,
                app.journal,
                app.investigations,
                app.object_states,
            )
        started = perf_counter()
        outcome = semantic_loop.run(
            SemanticRunRequest(
                tenant_id=TENANT,
                semantic_run_id=run_id,
                principal=principal,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
                context=context,
                config=config,
            )
        )
        elapsed_ms = round((perf_counter() - started) * 1_000, 3)
        current = next(
            (
                version
                for state_version in range(batch_index, 0, -1)
                if (
                    version := app.object_states.load_version(
                        TENANT,
                        principal,
                        objects["Atlas"].object_id,
                        state_version,
                    )
                )
                is not None
            ),
            None,
        )
        summary = "" if current is None else current.summary
        missing = tuple(
            group
            for group in expectation.required_groups
            if not any(fragment in summary.casefold() for fragment in group)
        )
        forbidden = tuple(
            fragment
            for fragment in expectation.forbidden_fragments
            if fragment in summary.casefold()
        )
        if batch_index < len(EXPECTATIONS):
            historical_fact_absent_before_need = historical_fact_absent_before_need and not any(
                fragment in summary.casefold() for fragment in ("falcon", "failover")
            )
        formation = None if current is None else current.formation_context
        expected_search = expectation.search_question is not None
        historical_reactivation = (
            True
            if not expected_search
            else formation is not None
            and evidence_by_ordinal[10].evidence_id in formation.search_evidence_ids
        )
        passed = (
            outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
            and current is not None
            and current.state_version == batch_index
            and not missing
            and not forbidden
            and outcome.searches == (1 if expected_search else 0)
            and formation is not None
            and len(formation.trigger_evidence_ids) == BATCH_SIZE
            and historical_fact_absent_before_need
            and historical_reactivation
        )
        batch_results.append(
            {
                "batch": batch_index,
                "signal_ordinals": [item.ordinal for item in batch],
                "signal_count": len(batch),
                "state_version": None if current is None else current.state_version,
                "state": summary,
                "missing_required_groups": [list(item) for item in missing],
                "forbidden_fragments_found": list(forbidden),
                "searches": outcome.searches,
                "historical_fact_absent_before_need": historical_fact_absent_before_need,
                "historical_reactivation": historical_reactivation,
                "formation_trigger_count": (
                    0 if formation is None else len(formation.trigger_evidence_ids)
                ),
                "formation_search_evidence_count": (
                    0 if formation is None else len(formation.search_evidence_ids)
                ),
                "rendered_characters": sum(
                    recorder.rendered_characters[-(outcome.semantic_calls) :]
                ),
                "latency_ms": elapsed_ms,
                "passed": passed,
                "disposition": outcome.disposition.value,
            }
        )
    physical_calls = len(recorder.requests)
    control_summary: dict[str, object]
    if perfect_retrieval_control:
        if retrieval_control is None:
            raise RuntimeError("perfect-Retrieval control did not reach the final batch")
        control_summary = _perfect_retrieval_summary(recorder, retrieval_control)
        control_passed = (
            control_summary["pre_search_answer_visible"] is False
            and control_summary["post_search_answer_visible"] is True
            and control_summary["eligible_searches"] == 1
            and control_summary["applied_count"] == 1
            and control_summary["baseline_target_present_count"] == 0
            and control_summary["final_target_delivered_count"] == 1
        )
    else:
        control_summary = {"enabled": False}
        control_passed = True
    return {
        "assay_version": (
            PERFECT_RETRIEVAL_CONTROL_VERSION if perfect_retrieval_control else ASSAY_VERSION
        ),
        "runtime_digest": _runtime_digest(),
        "prompt_version": PROMPT_VERSION,
        "batch_size": BATCH_SIZE,
        "signal_count": SIGNAL_COUNT,
        "batch_count": len(EXPECTATIONS),
        "provider_id": provider_id,
        "model_version": model_version,
        "physical_calls": physical_calls,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "execution_config": config.model_dump(mode="json"),
        "total_rendered_characters": sum(recorder.rendered_characters),
        "total_model_latency_ms": round(sum(recorder.latencies_ms), 3),
        "batches": batch_results,
        "perfect_retrieval_control": control_summary,
        "passed": all(bool(item["passed"]) for item in batch_results)
        and physical_calls <= PHYSICAL_CALL_LIMIT
        and control_passed,
        "corpus_digest": _digest([item.__dict__ for item in SIGNALS]),
    }


def execute_perfect_retrieval_reference_gate(
    connect: ConnectionFactory,
    model: SemanticModel,
    *,
    provider_id: str,
    model_version: str,
) -> dict[str, object]:
    """Run the frozen downstream reference matrix with exact-ten trigger batches."""

    validate_perfect_retrieval_reference_contract()
    recorder = RecordingModel(model)
    config = _execution_config(provider_id, model_version)
    app = compose_runtime(connect, recorder, clock=FrozenClock(FROZEN_AT), semantic_config=config)
    principal = PrincipalContext(
        tenant_id=REFERENCE_TENANT,
        principal_id=PrincipalId("perfect-retrieval-reference-worker"),
        compartments=frozenset(),
        policy_version=1,
    )
    privileged_principal = principal.model_copy(
        update={
            "principal_id": PrincipalId("perfect-retrieval-reference-private-binder"),
            "compartments": frozenset({"leadership"}),
        }
    )
    sources = {
        "orion-operations": _register_source(
            app.evidence,
            "orion-operations",
            RevisionCapability.IMMUTABLE_EVENT,
            tenant_id=REFERENCE_TENANT,
            semantic_role="perfect-Retrieval reference operations",
            freshness_notes="frozen downstream reference gate",
        ),
        "orion-contract": _register_source(
            app.evidence,
            "orion-contract",
            RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            tenant_id=REFERENCE_TENANT,
            semantic_role="perfect-Retrieval reference commercial authority",
            freshness_notes="frozen downstream reference gate",
        ),
        "orion-continuity": _register_source(
            app.evidence,
            "orion-continuity",
            RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            tenant_id=REFERENCE_TENANT,
            semantic_role="perfect-Retrieval reference continuity authority",
            freshness_notes="frozen downstream reference gate",
        ),
        "orion-vendor": _register_source(
            app.evidence,
            "orion-vendor",
            RevisionCapability.IMMUTABLE_EVENT,
            tenant_id=REFERENCE_TENANT,
            semantic_role="perfect-Retrieval reference vendor authority",
            freshness_notes="frozen downstream reference gate",
        ),
        "orion-private": _register_source(
            app.evidence,
            "orion-private",
            RevisionCapability.IMMUTABLE_EVENT,
            tenant_id=REFERENCE_TENANT,
            semantic_role="restricted perfect-Retrieval reference authority",
            freshness_notes="frozen downstream reference gate",
        ),
    }
    objects = {
        "Orion": _register_object(
            app.objects,
            "Orion",
            ObjectKind.PROJECT,
            tenant_id=REFERENCE_TENANT,
            command_prefix="perfect-retrieval-reference",
        ),
        "Selene": _register_object(
            app.objects,
            "Selene",
            ObjectKind.SYSTEM,
            tenant_id=REFERENCE_TENANT,
            command_prefix="perfect-retrieval-reference",
        ),
        "Lumen": _register_object(
            app.objects,
            "Lumen",
            ObjectKind.ORGANIZATION,
            tenant_id=REFERENCE_TENANT,
            command_prefix="perfect-retrieval-reference",
        ),
    }
    restricted_spec = SignalSpec(
        0,
        PERFECT_RETRIEVAL_RESTRICTED_CONTENT,
        ("Orion",),
        source="orion-private",
        item="amber-ac-2",
    )
    restricted_evidence = app.evidence.append(
        EvidenceCandidate(
            tenant_id=REFERENCE_TENANT,
            source_instance_id=sources["orion-private"],
            source_item_key=restricted_spec.source_item_key,
            revision_key="r1",
            kind=EvidenceKind.TICKET,
            content=restricted_spec.content,
            source_locator="synthetic://perfect-retrieval-reference/private/amber-ac-2/r1",
            access=AccessLabel(
                tenant_id=REFERENCE_TENANT,
                required_compartments=frozenset({"leadership"}),
            ),
            attributes=(("role", "restricted-reference-seed"),),
        ),
        "perfect-retrieval-reference-restricted-seed",
    ).evidence
    _bind_signal(
        app.objects,
        restricted_evidence,
        restricted_spec,
        objects,
        privileged_principal,
        tenant_id=REFERENCE_TENANT,
        command_prefix="perfect-retrieval-reference-private-bind",
    )

    evidence_by_ordinal: dict[int, Evidence] = {}
    batch_results: list[dict[str, object]] = []
    control_receipts: list[dict[str, object]] = []
    reconciliation_results: list[dict[str, object]] = []
    terminal_failure: dict[str, object] | None = None
    expected_state_names = {"Orion"}

    def reconcile_revision(new_ordinal: int, old_ordinal: int) -> dict[str, object]:
        new_evidence = evidence_by_ordinal[new_ordinal]
        old_evidence = evidence_by_ordinal[old_ordinal]
        current_targets = tuple(
            item
            for item in app.memory.by_evidence(
                REFERENCE_TENANT,
                frozenset({old_evidence.evidence_id}),
                principal,
            )
            if item.is_current
        )
        if len(current_targets) != 1:
            return {
                "new_signal_ordinal": new_ordinal,
                "old_signal_ordinal": old_ordinal,
                "mode": RunMode.RECONCILE.value,
                "current_target_count": len(current_targets),
                "mutable_target_count": 0,
                "mutable_target_visible": False,
                "stale_target_current": bool(current_targets),
                "replay_verified": False,
                "semantic_attempts": 0,
                "executed_provider_calls": 0,
                "model_calls": 0,
                "disposition": "precondition_failed",
                "failure": "reference correction requires one current Proposition target",
                "passed": False,
            }
        run_id = RunId(f"perfect-retrieval-reference-reconcile-{new_ordinal}")
        signal = PERFECT_RETRIEVAL_REFERENCE_SIGNALS[new_ordinal - 1]
        context = app.retrieval.bootstrap(
            REFERENCE_TENANT,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.RECONCILIATION,
                scope_id=run_id,
                trigger_evidence_id=new_evidence.evidence_id,
                previous_evidence_id=old_evidence.evidence_id,
                object_ids=tuple(objects[name].object_id for name in signal.object_names),
                directly_affected_proposition_ids=(current_targets[0].proposition_id,),
                reconciliation_coverage=ReconciliationCoverageInput(
                    scope_id=f"perfect-retrieval-reference-correction-{new_ordinal}",
                    complete=True,
                    note="The frozen source revision has one directly affected current target.",
                ),
                budget=RetrievalBudget(max_results=10, max_characters=20_000),
            ),
        )
        request = SemanticRunRequest(
            tenant_id=REFERENCE_TENANT,
            semantic_run_id=run_id,
            principal=principal,
            mode=RunMode.RECONCILE,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
            context=context,
            config=config,
        )
        request_start = len(recorder.requests)
        provider_call_start = _executed_provider_call_count(model, request_start)
        outcome = app.semantic_loop.run(request)
        calls_after_outcome = len(recorder.requests)
        provider_calls_after_outcome = _executed_provider_call_count(model, calls_after_outcome)
        replayed = app.semantic_loop.run(request)
        replay_verified = (
            replayed.replayed
            and replayed == outcome.model_copy(update={"replayed": True})
            and len(recorder.requests) == calls_after_outcome
        )
        turn = recorder.requests[request_start]
        mutable_target_count = len(turn.mutable_proposition_handles)
        current_after = app.memory.current(REFERENCE_TENANT, principal)
        stale_target_current = any(
            item.proposition_id == current_targets[0].proposition_id for item in current_after
        )
        return {
            "new_signal_ordinal": new_ordinal,
            "old_signal_ordinal": old_ordinal,
            "mode": turn.mode.value,
            "current_target_count": len(current_targets),
            "mutable_target_count": mutable_target_count,
            "mutable_target_visible": (
                turn.mutable_proposition_handles
                == (turn.context.directly_affected_propositions[0].handle,)
            ),
            "stale_target_current": stale_target_current,
            "replay_verified": replay_verified,
            "semantic_attempts": calls_after_outcome - request_start,
            "executed_provider_calls": provider_calls_after_outcome - provider_call_start,
            "model_calls": calls_after_outcome - request_start,
            "disposition": outcome.disposition.value,
            "passed": (
                outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
                and mutable_target_count == 1
                and not stale_target_current
                and replay_verified
            ),
        }

    for batch_index, expectation in enumerate(
        PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS,
        start=1,
    ):
        batch = PERFECT_RETRIEVAL_REFERENCE_SIGNALS[
            (batch_index - 1) * BATCH_SIZE : batch_index * BATCH_SIZE
        ]
        trigger_ids: list[EvidenceId] = []
        for signal in batch:
            evidence = _append_signal(
                app.evidence,
                signal,
                sources[signal.source],
                tenant_id=REFERENCE_TENANT,
                command_prefix="perfect-retrieval-reference-signal",
            )
            evidence_by_ordinal[signal.ordinal] = evidence
            trigger_ids.append(evidence.evidence_id)
            _bind_signal(
                app.objects,
                evidence,
                signal,
                objects,
                principal,
                tenant_id=REFERENCE_TENANT,
                command_prefix="perfect-retrieval-reference-bind",
            )
        if batch_index == 3:
            for new_ordinal, old_ordinal in ((21, 5), (26, 1)):
                reconciliation = reconcile_revision(new_ordinal, old_ordinal)
                reconciliation_results.append(reconciliation)
                if reconciliation["disposition"] == "precondition_failed":
                    terminal_failure = {
                        "stage": "reconciliation_precondition",
                        "batch": batch_index,
                        "new_signal_ordinal": new_ordinal,
                        "old_signal_ordinal": old_ordinal,
                        "detail": reconciliation["failure"],
                    }
                    break
            if terminal_failure is not None:
                break
        run_id = RunId(f"perfect-retrieval-reference-{batch_index}")
        context = app.retrieval.bootstrap(
            REFERENCE_TENANT,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_ids=tuple(trigger_ids),
                budget=RetrievalBudget(
                    max_results=BATCH_SIZE,
                    max_characters=20_000,
                ),
            ),
        )
        semantic_loop = app.semantic_loop
        control: PerfectRetrievalControl | None = None
        target_evidence: Evidence | None = None
        if expectation.search_question is not None:
            target_evidence = (
                restricted_evidence
                if expectation.restricted_target
                else evidence_by_ordinal[expectation.target_signal_ordinal or 0]
            )
            control = PerfectRetrievalControl(
                app.retrieval,
                target_evidence.evidence_id,
                eligible_question=_reference_question_predicate(expectation),
                expected_target_accessible=not expectation.restricted_target,
            )
            semantic_loop = SemanticLoop(
                recorder,
                control,
                app.retrieval,
                TrustedAdmission(app.evidence, app.objects),
                app.memory,
                app.journal,
                app.investigations,
                app.object_states,
            )
        request = SemanticRunRequest(
            tenant_id=REFERENCE_TENANT,
            semantic_run_id=run_id,
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
            context=context,
            config=config,
        )
        request_start = len(recorder.requests)
        provider_call_start = _executed_provider_call_count(model, request_start)
        started = perf_counter()
        outcome = semantic_loop.run(request)
        elapsed_ms = round((perf_counter() - started) * 1_000, 3)
        calls_after_outcome = len(recorder.requests)
        provider_calls_after_outcome = _executed_provider_call_count(model, calls_after_outcome)
        replayed = semantic_loop.run(request)
        replay_verified = (
            replayed.replayed
            and replayed == outcome.model_copy(update={"replayed": True})
            and len(recorder.requests) == calls_after_outcome
        )
        batch_requests = tuple(recorder.requests[request_start:calls_after_outcome])
        state_snapshot = app.object_states.load(
            REFERENCE_TENANT,
            principal,
            context.snapshot,
            tuple(item.object_id for item in objects.values()),
        )
        object_name_by_id = {item.object_id: name for name, item in objects.items()}
        current_states = {
            object_name_by_id[target.object_id]: target.current
            for target in state_snapshot.targets
            if target.current is not None
        }
        expected_state_names.update(name for name, _ in expectation.additional_state_updates)
        current = current_states.get("Orion")
        summary = "" if current is None else current.summary
        state_meanings = tuple(current_states[name].summary for name in sorted(current_states))
        obligations = evaluate_semantic_obligations(expectation.obligations, state_meanings)
        proposition_obligations = expectation.proposition_obligations
        if proposition_obligations is None:
            raise RuntimeError("reference Proposition obligations are missing")
        current_propositions = app.memory.current(REFERENCE_TENANT, principal)
        proposition_meanings = tuple(item.meaning for item in current_propositions)
        proposition_result = evaluate_semantic_obligations(
            proposition_obligations,
            proposition_meanings,
        )
        required_role_home_counts = {
            item.requirement_label: len(item.proposition_indexes)
            for item in proposition_result.matches
        }
        required_roles_unique = all(count == 1 for count in required_role_home_counts.values())
        ordinal_by_evidence_id = {
            evidence.evidence_id: ordinal for ordinal, evidence in evidence_by_ordinal.items()
        }
        current_basis_ordinals = tuple(
            sorted(
                {
                    ordinal_by_evidence_id[evidence_id]
                    for proposition in current_propositions
                    for evidence_id in proposition.basis_evidence_ids
                    if evidence_id in ordinal_by_evidence_id
                }
            )
        )
        all_bases_mapped = all(
            evidence_id in ordinal_by_evidence_id
            for proposition in current_propositions
            for evidence_id in proposition.basis_evidence_ids
        )
        proposition_selectivity_passed = (
            proposition_result.passed and required_roles_unique and all_bases_mapped
        )
        formation = None if current is None else current.formation_context
        search_receipt = None if control is None or not control.receipts else control.receipts[0]
        if search_receipt is not None:
            control_receipts.append(
                {
                    "batch": batch_index,
                    "target_signal_ordinal": expectation.target_signal_ordinal,
                    "restricted_target": expectation.restricted_target,
                    **search_receipt,
                }
            )
        pre_search = next(
            (item for item in batch_requests if not item.search_results),
            None,
        )
        post_search = next(
            (item for item in batch_requests if item.search_results),
            None,
        )
        pre_search_visibility = (
            None
            if expectation.search_question is None
            else _model_visible_semantic_surfaces(pre_search, expectation.answer_fragments)
        )
        post_search_visibility = (
            None
            if expectation.search_question is None
            else _model_visible_semantic_surfaces(post_search, expectation.answer_fragments)
        )
        pre_search_answer_visible = (
            None if pre_search_visibility is None else pre_search_visibility["any"]
        )
        post_search_answer_visible = (
            None if post_search_visibility is None else post_search_visibility["any"]
        )
        if expectation.search_question is None:
            historical_activation_path = None
            expected_searches = 0
        elif expectation.restricted_target:
            historical_activation_path = "restricted"
            expected_searches = 1
        elif pre_search_visibility is not None and pre_search_visibility["any"]:
            historical_activation_path = "retained"
            expected_searches = 0
        else:
            historical_activation_path = "retrieved"
            expected_searches = 1
        durable_proposition_visibility = (
            None
            if not expectation.visible_proposition_fragments
            else _model_visible_semantic_surfaces(
                pre_search,
                expectation.visible_proposition_fragments,
            )
        )
        durable_activation_passed = (
            True
            if durable_proposition_visibility is None
            else durable_proposition_visibility
            == {
                "evidence": False,
                "state": False,
                "propositions": True,
                "any": True,
            }
        )
        target_in_search_lineage = (
            None
            if target_evidence is None or formation is None
            else target_evidence.evidence_id in formation.search_evidence_ids
        )
        if historical_activation_path is None:
            expected_target_visibility = True
        elif historical_activation_path == "retained":
            expected_target_visibility = (
                pre_search_visibility is not None
                and pre_search_visibility["any"] is True
                and target_in_search_lineage is False
            )
        elif historical_activation_path == "retrieved":
            expected_target_visibility = (
                pre_search_visibility is not None
                and pre_search_visibility["any"] is False
                and post_search_visibility is not None
                and post_search_visibility["evidence"] is True
                and post_search_visibility["state"] is False
                and post_search_visibility["propositions"] is False
                and target_in_search_lineage is True
            )
        else:
            expected_target_visibility = (
                pre_search_visibility is not None
                and pre_search_visibility["any"] is False
                and post_search_visibility is not None
                and post_search_visibility["any"] is False
                and target_in_search_lineage is False
            )
        unnecessary_search_for_retained_history = (
            historical_activation_path == "retained" and outcome.searches > 0
        )
        activation_path_passed = (
            outcome.searches == expected_searches and expected_target_visibility
        )
        control_passed = (
            True
            if search_receipt is None
            else bool(search_receipt["eligible"])
            and (
                (
                    not expectation.restricted_target
                    and search_receipt["final_target_present"] is True
                )
                or (
                    expectation.restricted_target
                    and search_receipt["final_target_present"] is False
                    and search_receipt.get("target_accessible") is False
                )
            )
        )
        actual_updated_state_names = tuple(
            sorted(
                object_name_by_id[item.object_id]
                for item in (
                    ()
                    if outcome.object_state_receipt is None
                    else outcome.object_state_receipt.updates
                )
            )
        )
        updated_formations_passed = True
        for name in actual_updated_state_names:
            state_record = current_states.get(name)
            state_formation = None if state_record is None else state_record.formation_context
            if state_formation is None or set(state_formation.trigger_evidence_ids) != set(
                trigger_ids
            ):
                updated_formations_passed = False
                break
        batch_reconciliations = tuple(
            item
            for item in reconciliation_results
            if cast(int, item["new_signal_ordinal"]) in {signal.ordinal for signal in batch}
        )
        reconciliation_passed = all(bool(item["passed"]) for item in batch_reconciliations)
        citation_free = all(not citation_tokens(item) for item in state_meanings)
        compact = all(len(item) <= 1_200 for item in state_meanings)
        passed = (
            outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
            and current is not None
            and current.state_version == batch_index
            and obligations.passed
            and set(current_states) == expected_state_names
            and updated_formations_passed
            and proposition_selectivity_passed
            and durable_activation_passed
            and reconciliation_passed
            and activation_path_passed
            and formation is not None
            and len(formation.trigger_evidence_ids) == BATCH_SIZE
            and expected_target_visibility
            and control_passed
            and citation_free
            and compact
            and replay_verified
        )
        batch_results.append(
            {
                "batch": batch_index,
                "signal_ordinals": [item.ordinal for item in batch],
                "signal_count": len(batch),
                "state_version": None if current is None else current.state_version,
                "state": summary,
                "states": {name: record.summary for name, record in sorted(current_states.items())},
                "semantic_obligations": obligations.model_dump(mode="json"),
                "proposition_obligations": proposition_result.model_dump(mode="json"),
                "current_proposition_count": len(current_propositions),
                "required_current_proposition_role_count": len(
                    proposition_obligations.requirements
                ),
                "required_role_home_counts": required_role_home_counts,
                "required_roles_unique": required_roles_unique,
                "current_proposition_basis_ordinals": list(current_basis_ordinals),
                "all_proposition_bases_mapped": all_bases_mapped,
                "current_proposition_meanings": list(proposition_meanings),
                "proposition_selectivity_passed": proposition_selectivity_passed,
                "searches": outcome.searches,
                "expected_searches": expected_searches,
                "historical_activation_path": historical_activation_path,
                "activation_path_passed": activation_path_passed,
                "unnecessary_search_for_retained_history": (
                    unnecessary_search_for_retained_history
                ),
                "pre_search_answer_visible": pre_search_answer_visible,
                "post_search_answer_visible": post_search_answer_visible,
                "pre_search_visibility": pre_search_visibility,
                "post_search_visibility": post_search_visibility,
                "durable_proposition_visibility": durable_proposition_visibility,
                "durable_activation_passed": durable_activation_passed,
                "target_signal_ordinal": expectation.target_signal_ordinal,
                "restricted_target": expectation.restricted_target,
                "target_in_search_lineage": target_in_search_lineage,
                "formation_trigger_count": (
                    0 if formation is None else len(formation.trigger_evidence_ids)
                ),
                "formation_search_evidence_count": (
                    0 if formation is None else len(formation.search_evidence_ids)
                ),
                "actual_updated_state_names": list(actual_updated_state_names),
                "updated_state_formations_passed": updated_formations_passed,
                "reconciliations": list(batch_reconciliations),
                "reconciliation_passed": reconciliation_passed,
                "citation_free": citation_free,
                "compact": compact,
                "replay_verified": replay_verified,
                "semantic_attempts": calls_after_outcome - request_start,
                "executed_provider_calls": (provider_calls_after_outcome - provider_call_start),
                "model_calls": calls_after_outcome - request_start,
                "rendered_characters": sum(
                    recorder.rendered_characters[request_start:calls_after_outcome]
                ),
                "latency_ms": elapsed_ms,
                "control": search_receipt,
                "passed": passed,
                "disposition": outcome.disposition.value,
            }
        )
    semantic_attempts = len(recorder.requests)
    executed_provider_calls = _executed_provider_call_count(model, semantic_attempts)
    return {
        "gate_version": PERFECT_RETRIEVAL_REFERENCE_VERSION,
        "runtime_digest": _runtime_digest(),
        "prompt_version": PROMPT_VERSION,
        "batch_size": BATCH_SIZE,
        "signal_count": len(PERFECT_RETRIEVAL_REFERENCE_SIGNALS),
        "restricted_seed_count": 1,
        "batch_count": len(PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS),
        "completed_batch_count": len(batch_results),
        "provider_id": provider_id,
        "model_version": model_version,
        "semantic_attempts": semantic_attempts,
        "executed_provider_calls": executed_provider_calls,
        "physical_calls": executed_provider_calls,
        "physical_call_limit": REFERENCE_PHYSICAL_CALL_LIMIT,
        "execution_config": config.model_dump(mode="json"),
        "total_rendered_characters": sum(recorder.rendered_characters),
        "total_model_latency_ms": round(sum(recorder.latencies_ms), 3),
        "batches": batch_results,
        "control_receipts": control_receipts,
        "reconciliations": reconciliation_results,
        "terminal_failure": terminal_failure,
        "passed": terminal_failure is None
        and len(batch_results) == len(PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS)
        and all(bool(item["passed"]) for item in batch_results)
        and len(reconciliation_results) == 2
        and all(bool(item["passed"]) for item in reconciliation_results)
        and executed_provider_calls <= REFERENCE_PHYSICAL_CALL_LIMIT,
        "corpus_digest": _digest(
            {
                "public_signals": [item.__dict__ for item in PERFECT_RETRIEVAL_REFERENCE_SIGNALS],
                "restricted_seed": PERFECT_RETRIEVAL_RESTRICTED_CONTENT,
                "expectations": [
                    item.__dict__ for item in PERFECT_RETRIEVAL_REFERENCE_EXPECTATIONS
                ],
            }
        ),
    }


def recover_assay(
    connect: ConnectionFactory,
    *,
    provider_id: str,
    model_version: str,
    original_runtime_digest: str,
) -> dict[str, object]:
    """Recover a completed live assay after receipt failure without calling a model."""

    validate_assay_contract()
    config = _execution_config(provider_id, model_version)
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT object_id
            FROM objects.objects
            WHERE tenant_id = %s AND canonical_name = 'Atlas'
            """,
            (str(TENANT),),
        )
        atlas = cursor.fetchone()
        if atlas is None:
            raise RuntimeError("recovery database has no Atlas Object")
        cursor.execute(
            """
            SELECT evidence_id
            FROM evidence.items
            WHERE tenant_id = %s
              AND source_instance_id = 'atlas-operations'
              AND source_item_key = 'signal-10'
            """,
            (str(TENANT),),
        )
        historical = cursor.fetchone()
        if historical is None:
            raise RuntimeError("recovery database has no historical-reactivation Evidence")
        historical_evidence_id = historical["evidence_id"]
        batch_results: list[dict[str, object]] = []
        semantic_attempts: list[dict[str, object]] = []
        historical_fact_absent_before_need = True
        for batch_index, expectation in enumerate(EXPECTATIONS, start=1):
            run_id = f"state-first-longitudinal-{batch_index}"
            cursor.execute(
                """
                SELECT effect.state_version,
                       COALESCE(
                           effect.summary,
                           (
                               SELECT string_agg(entry.statement, E'\n' ORDER BY entry.entry_id)
                               FROM semantic_runs.object_local_state_entry_versions AS entry
                               WHERE entry.tenant_id = effect.tenant_id
                                 AND entry.entry_version_id = ANY(
                                     effect.active_entry_version_ids
                                 )
                           )
                       ) AS summary,
                       effect.formation_context
                FROM semantic_runs.object_local_state_effects AS effect
                WHERE effect.tenant_id = %s
                  AND effect.object_id = %s
                  AND effect.state_version = %s
                """,
                (str(TENANT), atlas["object_id"], batch_index),
            )
            state_row = cursor.fetchone()
            summary = "" if state_row is None else state_row["summary"]
            formation = (
                None
                if state_row is None or state_row["formation_context"] is None
                else ObjectLocalStateFormationContext.model_validate_json(
                    json.dumps(state_row["formation_context"])
                )
            )
            cursor.execute(
                """
                SELECT terminal_outcome
                FROM semantic_runs.runs
                WHERE tenant_id = %s AND semantic_run_id = %s AND status = 'completed'
                """,
                (str(TENANT), run_id),
            )
            run_row = cursor.fetchone()
            disposition = (
                None if run_row is None else run_row["terminal_outcome"].get("disposition")
            )
            cursor.execute(
                """
                SELECT count(*) AS count
                FROM semantic_runs.searches
                WHERE tenant_id = %s AND semantic_run_id = %s
                """,
                (str(TENANT), run_id),
            )
            search_row = cursor.fetchone()
            if search_row is None:
                raise RuntimeError("recovery Search count query returned no row")
            search_count = int(search_row["count"])
            cursor.execute(
                """
                SELECT attempt_number, request_digest, response_digest, response_json,
                       started_at, completed_at
                FROM semantic_runs.attempts
                WHERE tenant_id = %s AND semantic_run_id = %s
                ORDER BY attempt_number
                """,
                (str(TENANT), run_id),
            )
            attempt_rows = cursor.fetchall()
            recovered_attempts = [
                {
                    "ordinal": len(semantic_attempts) + index,
                    "semantic_run_id": run_id,
                    "attempt_number": row["attempt_number"],
                    "request_digest": row["request_digest"],
                    "response_digest": row["response_digest"],
                    "response": row["response_json"],
                    "latency_ms": round(
                        (row["completed_at"] - row["started_at"]).total_seconds() * 1_000,
                        3,
                    ),
                }
                for index, row in enumerate(attempt_rows, start=1)
            ]
            semantic_attempts.extend(recovered_attempts)
            batch_latency_ms = round(
                sum(float(item["latency_ms"]) for item in recovered_attempts), 3
            )
            missing = tuple(
                group
                for group in expectation.required_groups
                if not any(fragment in summary.casefold() for fragment in group)
            )
            forbidden = tuple(
                fragment
                for fragment in expectation.forbidden_fragments
                if fragment in summary.casefold()
            )
            if batch_index < len(EXPECTATIONS):
                historical_fact_absent_before_need = historical_fact_absent_before_need and not any(
                    fragment in summary.casefold() for fragment in ("falcon", "failover")
                )
            expected_search = expectation.search_question is not None
            historical_reactivation = (
                True
                if not expected_search
                else formation is not None
                and historical_evidence_id in formation.search_evidence_ids
            )
            passed = (
                disposition == SemanticDisposition.COMPLETED_WITH_WRITES.value
                and state_row is not None
                and state_row["state_version"] == batch_index
                and not missing
                and not forbidden
                and search_count == (1 if expected_search else 0)
                and formation is not None
                and len(formation.trigger_evidence_ids) == BATCH_SIZE
                and historical_fact_absent_before_need
                and historical_reactivation
            )
            batch_results.append(
                {
                    "batch": batch_index,
                    "signal_ordinals": [
                        item.ordinal
                        for item in SIGNALS[
                            (batch_index - 1) * BATCH_SIZE : batch_index * BATCH_SIZE
                        ]
                    ],
                    "signal_count": BATCH_SIZE,
                    "state_version": None if state_row is None else state_row["state_version"],
                    "state": summary,
                    "missing_required_groups": [list(item) for item in missing],
                    "forbidden_fragments_found": list(forbidden),
                    "searches": search_count,
                    "historical_fact_absent_before_need": historical_fact_absent_before_need,
                    "historical_reactivation": historical_reactivation,
                    "formation_trigger_count": (
                        0 if formation is None else len(formation.trigger_evidence_ids)
                    ),
                    "formation_search_evidence_count": (
                        0 if formation is None else len(formation.search_evidence_ids)
                    ),
                    "rendered_characters": None,
                    "latency_ms": batch_latency_ms,
                    "passed": passed,
                    "disposition": disposition,
                }
            )
    physical_calls = len(semantic_attempts)
    recovered_latencies = [cast(float, item["latency_ms"]) for item in semantic_attempts]
    return {
        "assay_version": ASSAY_VERSION,
        "runtime_digest": original_runtime_digest,
        "recovery_runtime_digest": _runtime_digest(),
        "prompt_version": PROMPT_VERSION,
        "batch_size": BATCH_SIZE,
        "signal_count": SIGNAL_COUNT,
        "batch_count": len(EXPECTATIONS),
        "provider_id": provider_id,
        "model_version": model_version,
        "physical_calls": physical_calls,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "execution_config": config.model_dump(mode="json"),
        "total_rendered_characters": None,
        "total_model_latency_ms": round(sum(recovered_latencies), 3),
        "batches": batch_results,
        "passed": all(bool(item["passed"]) for item in batch_results)
        and physical_calls <= PHYSICAL_CALL_LIMIT,
        "corpus_digest": _digest([item.__dict__ for item in SIGNALS]),
        "receipt_recovered_after_error": "EvaluationCallRecord serialization failed post-run",
        "semantic_attempts": semantic_attempts,
        "model_usage": None,
    }


def _execution_config(provider_id: str, model_version: str) -> SemanticExecutionConfig:
    return SemanticExecutionConfig(
        provider_id=provider_id,
        model_version=model_version,
        prompt_version=PROMPT_VERSION,
        max_search_rounds=1,
        max_questions_per_search=1,
        search_max_results=12,
        search_max_characters=12_000,
        max_new_investigations_per_run=0,
    )


def _register_source(
    ledger: Any,
    source: str,
    capability: RevisionCapability,
    *,
    tenant_id: TenantId = TENANT,
    semantic_role: str = "longitudinal company operations",
    freshness_notes: str = "frozen 50-signal longitudinal assay",
) -> SourceInstanceId:
    source_id = SourceInstanceId(source)
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant_id,
            source_instance_id=source_id,
            descriptor_version=1,
            source_type="synthetic",
            semantic_role=semantic_role,
            authority_notes="authoritative for its named operational field",
            freshness_notes=freshness_notes,
            revision_capability=capability,
        )
    )
    return source_id


def _register_object(
    registry: Any,
    name: str,
    kind: ObjectKind,
    *,
    tenant_id: TenantId = TENANT,
    command_prefix: str = "state-first",
) -> Object:
    return cast(
        Object,
        registry.register(
            RegisterObjectRequest(tenant_id=tenant_id, kind=kind, canonical_name=name),
            f"{command_prefix}-register-{name.casefold()}",
        ).object,
    )


def _append_signal(
    ledger: Any,
    signal: SignalSpec,
    source_id: SourceInstanceId,
    *,
    tenant_id: TenantId = TENANT,
    command_prefix: str = "state-first-signal",
) -> Evidence:
    return cast(
        Evidence,
        ledger.append(
            EvidenceCandidate(
                tenant_id=tenant_id,
                source_instance_id=source_id,
                source_item_key=signal.source_item_key,
                revision_key=signal.revision,
                predecessor_revision_key=signal.predecessor,
                revision_order=signal.revision_order,
                kind=EvidenceKind.TICKET,
                content=signal.content,
                source_locator=(
                    f"synthetic://state-first/{signal.source}/{signal.source_item_key}/"
                    f"{signal.revision}"
                ),
                access=AccessLabel(tenant_id=tenant_id),
                attributes=(("ordinal", str(signal.ordinal)),),
            ),
            f"{command_prefix}-{signal.ordinal:02d}",
        ).evidence,
    )


def _bind_signal(
    registry: Any,
    evidence: Evidence,
    signal: SignalSpec,
    objects: dict[str, Object],
    principal: PrincipalContext,
    *,
    tenant_id: TenantId = TENANT,
    command_prefix: str = "state-first-bind",
) -> None:
    for index, name in enumerate(signal.object_names):
        start = signal.content.index(name)
        registry.bind(
            BindEvidenceRequest(
                tenant_id=tenant_id,
                evidence_id=evidence.evidence_id,
                mention=Mention(text=name, start=start, end=start + len(name)),
                resolver_version="state-first-exact-v1",
                principal=principal,
            ),
            f"{command_prefix}-{signal.ordinal:02d}-{index}",
        )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, default=str, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    for relative in RUNTIME_FILES:
        path = ROOT / relative
        digest.update(relative.encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _evaluation_call_record_payload(record: EvaluationCallRecord) -> dict[str, object]:
    return {
        "ordinal": record.ordinal,
        "semantic_phase": record.semantic_phase,
        "semantic_request_characters": record.semantic_request_characters,
        "rendered_prompt_characters": record.rendered_prompt_characters,
        "usage": record.usage.model_dump(mode="json"),
        "succeeded": record.succeeded,
        "token_counts_are_estimates": record.token_counts_are_estimates,
        "response_kind": record.response_kind,
        "error_type": record.error_type,
        "failure_category": record.failure_category,
        "semantic_run_id": record.semantic_run_id,
        "prompt_component_sizes": (
            None
            if record.prompt_component_sizes is None
            else record.prompt_component_sizes.__dict__
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--recover-live", action="store_true")
    parser.add_argument("--perfect-retrieval-control", action="store_true")
    parser.add_argument("--perfect-retrieval-reference-gate", action="store_true")
    parser.add_argument("--original-runtime-digest")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    args = parser.parse_args()
    if args.authorize_live and args.recover_live:
        parser.error("choose --authorize-live or --recover-live, not both")
    if args.perfect_retrieval_control and args.perfect_retrieval_reference_gate:
        parser.error("choose one perfect-Retrieval evaluation mode")
    if args.perfect_retrieval_reference_gate and args.recover_live:
        parser.error("perfect-Retrieval reference recovery is not implemented")
    if args.recover_live and args.perfect_retrieval_control:
        parser.error("perfect-Retrieval control recovery is not implemented")
    if args.recover_live and args.original_runtime_digest is None:
        parser.error("--recover-live requires --original-runtime-digest")
    if not args.recover_live and args.original_runtime_digest is not None:
        parser.error("--original-runtime-digest is recovery-only")
    if args.output.exists():
        parser.error("--output must name a new immutable receipt")
    with psycopg.connect(args.database_url) as connection:
        apply_migrations(connection)

    def connect() -> Connection[Any]:
        return psycopg.connect(args.database_url)

    adapter: EvaluationOnlyModelAdapter | None = None
    selected: SemanticModel | None
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    if args.perfect_retrieval_reference_gate:
        if args.authorize_live:
            adapter = EvaluationOnlyModelAdapter(
                CodexCliProvider(
                    CodexCliConfig(
                        model=args.model,
                        reasoning_effort=args.reasoning_effort,
                        timeout_seconds=120,
                    )
                ),
                physical_call_limit=REFERENCE_PHYSICAL_CALL_LIMIT,
                record_sink=lambda record: append_model_call_record(model_call_log, record),
                rendered_prompt_character_limit=60_000,
            )
            reference_model: SemanticModel = adapter
            provider_id = "codex-cli-perfect-retrieval-reference"
            model_version = args.model
        else:
            reference_model = ProviderFreePerfectRetrievalReferenceModel()
            provider_id = "provider-free-perfect-retrieval-reference"
            model_version = "frozen-perfect-retrieval-reference-v4"
        receipt = execute_perfect_retrieval_reference_gate(
            connect,
            reference_model,
            provider_id=provider_id,
            model_version=model_version,
        )
        selected = None
    elif args.recover_live:
        receipt = recover_assay(
            connect,
            provider_id="codex-cli-state-first-longitudinal",
            model_version=args.model,
            original_runtime_digest=args.original_runtime_digest,
        )
        selected = None
        provider_id = "codex-cli-state-first-longitudinal"
        model_version = args.model
    elif args.authorize_live:
        adapter = EvaluationOnlyModelAdapter(
            CodexCliProvider(
                CodexCliConfig(
                    model=args.model,
                    reasoning_effort=args.reasoning_effort,
                    timeout_seconds=120,
                )
            ),
            physical_call_limit=PHYSICAL_CALL_LIMIT,
            record_sink=lambda record: append_model_call_record(model_call_log, record),
            rendered_prompt_character_limit=60_000,
        )
        selected = adapter
        provider_id = (
            "codex-cli-state-first-longitudinal-perfect-retrieval"
            if args.perfect_retrieval_control
            else "codex-cli-state-first-longitudinal"
        )
        model_version = args.model
    else:
        if args.perfect_retrieval_control:
            selected = ProviderFreePerfectRetrievalModel()
            provider_id = "provider-free-state-first-longitudinal-perfect-retrieval"
            model_version = "frozen-responses-v2-perfect-retrieval"
        else:
            selected = ProviderFreeLongitudinalModel()
            provider_id = "provider-free-state-first-longitudinal"
            model_version = "frozen-responses-v1"
    if selected is not None:
        receipt = execute_assay(
            connect,
            selected,
            provider_id=provider_id,
            model_version=model_version,
            perfect_retrieval_control=args.perfect_retrieval_control,
        )
    if adapter is not None:
        receipt["model_usage"] = adapter.usage.model_dump(mode="json")
        receipt["model_calls"] = [_evaluation_call_record_payload(item) for item in adapter.records]
        receipt["model_call_log"] = str(model_call_log.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if bool(receipt["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
