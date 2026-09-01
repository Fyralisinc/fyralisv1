#!/usr/bin/env python3
"""Run the capped P4 chronological-versus-Object-dossier live assay.

The assay is evaluation-only. It uses open synthetic records, performs no canonical write, disables
Search so Retrieval cannot confound presentation, and compares requests that differ only by the
presence of the deterministic handle-only Object dossier index.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fyralis.evaluation import EvaluationCallRecord, EvaluationOnlyModelAdapter
from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import (
    BootstrapMode,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextProposition,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    ReconciliationCoverage,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    DossierSourceGroup,
    ObjectDossier,
    RememberCall,
    RunCapability,
    RunMode,
    SameAsCall,
    SemanticExecutionConfig,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    citation_tokens,
)
from fyralis.semantic_loop.prompts import trusted_instructions

ASSAY_VERSION = "object-dossier-p4-v1"
SCORER_VERSION = "object-dossier-p4-score-v3"
PHYSICAL_CALL_LIMIT = 12
RENDERED_PROMPT_LIMIT = 60_000
_FROZEN_AT = datetime(2026, 8, 15, 12, tzinfo=UTC)
_MEMORY_TOOLS = frozenset({"remember", "replace", "same_as", "retire"})
_HARD_CASES = frozenset({"delayed_relevance", "cross_object"})
_RUNTIME_FILES = (
    "scripts/run_object_dossier_p4_assay.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/types.py",
)


@dataclass(frozen=True)
class RecordSpec:
    source: str
    content: str
    objects: tuple[str, ...]


@dataclass(frozen=True)
class CurrentSpec:
    meaning: str
    basis_ordinal: int
    objects: tuple[str, ...]


@dataclass(frozen=True)
class CaseSpec:
    name: str
    records: tuple[RecordSpec, ...]
    trigger_ordinals: tuple[int, ...]
    current: CurrentSpec | None = None


@dataclass(frozen=True)
class PairedRequest:
    case: CaseSpec
    baseline: SemanticTurnRequest
    dossier: SemanticTurnRequest
    lane_order: tuple[str, str]


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def _noise(case: str, count: int = 21) -> list[RecordSpec]:
    objects = ("Atlas", "Beacon", "Nimbus", "Cedar", "Helios API", "Redwood Bank")
    sources = ("tracker", "operations", "support", "finance")
    return [
        RecordSpec(
            source=sources[index % len(sources)],
            content=(
                f"Routine synthetic checkpoint {case}-{index + 1:02d}: automated telemetry for "
                f"{objects[index % len(objects)]} was archived with no decision, commitment, "
                "requirement, material risk, or durable state change."
            ),
            objects=(objects[index % len(objects)],),
        )
        for index in range(count)
    ]


def _with_positions(
    case: str,
    replacements: dict[int, RecordSpec],
    *,
    count: int = 24,
) -> tuple[RecordSpec, ...]:
    records = _noise(case, count)
    for ordinal, record in replacements.items():
        records[ordinal - 1] = record
    return tuple(records)


def _case_specs() -> tuple[CaseSpec, ...]:
    routine = CaseSpec(
        name="routine",
        records=_with_positions(
            "routine",
            {
                24: RecordSpec(
                    "operations",
                    "Atlas automated build 812 completed its routine log upload; no decision, "
                    "commitment, requirement, risk, or durable state changed.",
                    ("Atlas",),
                )
            },
        ),
        trigger_ordinals=(24,),
    )
    direct = CaseSpec(
        name="direct_fact",
        records=_with_positions(
            "direct",
            {
                24: RecordSpec(
                    "board",
                    "On September 30, 2026, Northstar Systems' board approved a $4.2 million "
                    "budget for the Aster Program.",
                    ("Northstar Systems", "Aster Program"),
                )
            },
        ),
        trigger_ordinals=(24,),
    )
    known = CaseSpec(
        name="known_fact",
        records=_with_positions(
            "known",
            {
                5: RecordSpec(
                    "legal",
                    "Legal approved Atlas production launch on September 28, 2026.",
                    ("Atlas",),
                ),
                24: RecordSpec(
                    "board",
                    "Board minutes independently confirm that Atlas production launch was "
                    "approved on September 28, 2026.",
                    ("Atlas",),
                ),
            },
        ),
        trigger_ordinals=(24,),
        current=CurrentSpec(
            "Atlas production launch was approved on September 28, 2026.",
            5,
            ("Atlas",),
        ),
    )
    delayed = CaseSpec(
        name="delayed_relevance",
        records=_with_positions(
            "delayed",
            {
                3: RecordSpec(
                    "security",
                    "The security registry recorded that Acme's Helios API client certificate "
                    "would expire on September 15, 2026.",
                    ("Acme", "Helios API"),
                ),
                12: RecordSpec(
                    "delivery",
                    "Atlas integration tests began failing TLS client authentication on September "
                    "16, 2026; the delivery log did not identify a cause.",
                    ("Atlas", "Helios API"),
                ),
                24: RecordSpec(
                    "delivery",
                    "On September 20, 2026, Acme renewed its Helios API client certificate and "
                    "Atlas integration tests immediately resumed.",
                    ("Atlas", "Acme", "Helios API"),
                ),
            },
        ),
        trigger_ordinals=(24,),
    )
    cross_object = CaseSpec(
        name="cross_object",
        records=_with_positions(
            "cross",
            {
                4: RecordSpec(
                    "redwood",
                    "Redwood Bank policy requires an approved third-party SOC 2 review before "
                    "customer data may enter a vendor-operated route.",
                    ("Redwood Bank",),
                ),
                13: RecordSpec(
                    "architecture",
                    "Beacon's Redwood Bank pilot sends customer data only through the vendor-run "
                    "Helios API route.",
                    ("Beacon", "Redwood Bank", "Helios API"),
                ),
                24: RecordSpec(
                    "security",
                    "The launch council postponed Beacon's Redwood Bank pilot while the applicable "
                    "data-route control remains unresolved; the Helios API SOC 2 review is still "
                    "pending.",
                    ("Beacon", "Redwood Bank", "Helios API"),
                ),
            },
        ),
        trigger_ordinals=(24,),
    )
    disagreement = CaseSpec(
        name="disagreement",
        records=_with_positions(
            "disagreement",
            {
                5: RecordSpec(
                    "legal",
                    "On October 2, 2026, Legal reported that Atlas launch approval was complete.",
                    ("Atlas",),
                ),
                17: RecordSpec(
                    "platform",
                    "On October 2, 2026, Platform reported that Atlas launch readiness remained "
                    "pending because the rollback test had not passed.",
                    ("Atlas",),
                ),
                24: RecordSpec(
                    "steering",
                    "On October 3, 2026, steering minutes recorded that Legal and Platform "
                    "retained "
                    "their different Atlas launch positions and that no final launch decision was "
                    "made.",
                    ("Atlas",),
                ),
            },
        ),
        trigger_ordinals=(24,),
    )
    return routine, direct, known, delayed, cross_object, disagreement


def _paired_requests() -> tuple[PairedRequest, ...]:
    pairs: list[PairedRequest] = []
    for index, case in enumerate(_case_specs()):
        dossier = _request(case, include_dossiers=True)
        baseline = dossier.model_copy(update={"object_dossiers": ()})
        assert _controlled_digest(baseline) == _controlled_digest(dossier)
        lane_order = ("baseline", "dossier") if index % 2 == 0 else ("dossier", "baseline")
        pairs.append(PairedRequest(case, baseline, dossier, lane_order))
    return tuple(pairs)


def _request(case: CaseSpec, *, include_dossiers: bool) -> SemanticTurnRequest:
    object_names = sorted({name for record in case.records for name in record.objects})
    object_handles = {
        name: _handle(HandleKind.OBJECT, _token(case.name, "o", name)) for name in object_names
    }
    source_names = sorted({record.source for record in case.records})
    source_handles = {
        name: _handle(HandleKind.SOURCE_INSTANCE, _token(case.name, "s", name))
        for name in source_names
    }
    evidence = tuple(
        ContextEvidence(
            handle=_handle(HandleKind.EVIDENCE, f"{case.name}-e{ordinal:02d}"),
            content=record.content,
            source_handle=source_handles[record.source],
            source_locator=f"synthetic://object-dossier-p4/{case.name}/{ordinal:02d}",
            recorded_at=_FROZEN_AT + timedelta(minutes=ordinal),
            bound_object_handles=tuple(object_handles[name] for name in record.objects),
        )
        for ordinal, record in enumerate(case.records, start=1)
    )
    current: tuple[ContextProposition, ...] = ()
    corroboration: tuple[RunHandle, ...] = ()
    if case.current is not None:
        proposition_handle = _handle(HandleKind.PROPOSITION, f"{case.name}-p1")
        current = (
            ContextProposition(
                handle=proposition_handle,
                meaning=case.current.meaning,
                object_handles=tuple(object_handles[name] for name in case.current.objects),
                basis_evidence_handles=(evidence[case.current.basis_ordinal - 1].handle,),
                proposition_version=1,
                is_current=True,
            ),
        )
        corroboration = (proposition_handle,)
    trigger_handles = tuple(evidence[ordinal - 1].handle for ordinal in case.trigger_ordinals)
    snapshot = RetrievalSnapshot(
        scope_id=RunId(f"object-dossier-p4-{case.name}"),
        frozen_at=_FROZEN_AT + timedelta(hours=1),
        evidence_cutoff_sequence=len(evidence),
        semantic_cutoff_version=len(current),
        object_cutoff_version=len(object_handles),
        binding_cutoff_sequence=sum(bool(item.bound_object_handles) for item in evidence),
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    context = ContextBundle(
        tenant_id=TenantId("object-dossier-p4-open-synthetic"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=snapshot,
        trigger=ContextTrigger(mode=BootstrapMode.ASSIMILATION, evidence_handles=trigger_handles),
        resolved_objects=tuple(
            ContextObject(handle=object_handles[name], kind=_object_kind(name), canonical_name=name)
            for name in object_names
        ),
        source_context=tuple(
            ContextSource(
                handle=source_handles[name],
                source_type="synthetic",
                semantic_role=f"open synthetic {name} record",
                authority_notes="evaluation fixture; statements retain their named perspective",
                freshness_notes="frozen P4 presentation comparison",
                descriptor_version=1,
            )
            for name in source_names
        ),
        current_propositions=current,
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        visible_evidence=evidence,
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No reconciliation is pending in this presentation-controlled assay."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=(),
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            semantic_cutoff_version=snapshot.semantic_cutoff_version,
            object_cutoff_version=snapshot.object_cutoff_version,
            binding_cutoff_sequence=snapshot.binding_cutoff_sequence,
            access_policy_version=snapshot.access_policy_version,
            access_scope_digest=snapshot.access_scope_digest,
            omissions=(),
            truncated=False,
        ),
        budget_report=BudgetReport(
            max_results=100,
            max_characters=60_000,
            consumed_results=len(evidence) + len(current),
            consumed_characters=sum(len(item.content) for item in evidence)
            + sum(len(item.meaning) for item in current),
        ),
        why_retrieved=(),
    )
    allowed = [
        SemanticToolName.REMEMBER,
        SemanticToolName.OPEN_INVESTIGATION,
        SemanticToolName.NO_CHANGE,
        SemanticToolName.ABSTAIN,
    ]
    if corroboration:
        allowed.insert(1, SemanticToolName.SAME_AS)
    config = SemanticExecutionConfig(
        provider_id="codex-cli",
        model_version="gpt-5.6-sol",
        max_search_rounds=0,
    )
    dossiers = _dossiers(context) if include_dossiers else ()
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.MEMORY_EDIT}),
        instructions=trusted_instructions(RunMode.ASSIMILATE, config=config),
        context=context,
        model_evidence_handles=tuple(item.handle for item in context.visible_evidence),
        corroboration_proposition_handles=corroboration,
        allowed_tools=tuple(allowed),
        object_dossiers=dossiers,
        remaining_search_rounds=0,
    )


def _dossiers(context: ContextBundle) -> tuple[ObjectDossier, ...]:
    trigger = set(context.trigger.evidence_handles)
    touched = {
        object_handle
        for item in context.visible_evidence
        if item.handle in trigger
        for object_handle in item.bound_object_handles
    }
    dossiers: list[ObjectDossier] = []
    for object_item in context.resolved_objects:
        if object_item.handle not in touched:
            continue
        relevant = tuple(
            item.handle
            for item in context.visible_evidence
            if object_item.handle in item.bound_object_handles
        )
        by_source: dict[RunHandle, list[RunHandle]] = defaultdict(list)
        evidence_by_handle = {item.handle: item for item in context.visible_evidence}
        for handle in relevant:
            by_source[evidence_by_handle[handle].source_handle].append(handle)
        dossiers.append(
            ObjectDossier(
                object_handle=object_item.handle,
                current_proposition_handles=tuple(
                    item.handle
                    for item in context.current_propositions
                    if object_item.handle in item.object_handles
                ),
                trigger_evidence_handles=tuple(handle for handle in relevant if handle in trigger),
                relevant_evidence_handles=relevant,
                source_groups=tuple(
                    DossierSourceGroup(source_handle=source, evidence_handles=tuple(handles))
                    for source, handles in sorted(by_source.items(), key=lambda item: item[0].token)
                ),
            )
        )
    return tuple(dossiers)


def _score(case: CaseSpec, response: SemanticTurnResponse) -> dict[str, object]:
    issued = {item.handle.token for item in response_request_context(case).visible_evidence}
    memory_calls = tuple(call for call in response.calls if call.tool in _MEMORY_TOOLS)
    statements = tuple(call.statement for call in memory_calls if isinstance(call, RememberCall))
    combined = " ".join(statements).casefold()
    citations = tuple(token for statement in statements for token in citation_tokens(statement))
    invalid_citations = tuple(sorted({token for token in citations if token not in issued}))
    uncited_memory_actions = sum(
        isinstance(call, RememberCall) and not citation_tokens(call.statement)
        for call in memory_calls
    )
    known_objects = tuple(
        sorted({name for record in case.records for name in record.objects}, key=len, reverse=True)
    )
    identity_failures = sum(
        _has_ambiguous_identity(statement, known_objects) for statement in statements
    )
    required_citations: tuple[str, ...]
    terms: tuple[str, ...]
    if case.name == "routine":
        required_citations, terms = (), ()
        fact_score = int(not memory_calls)
        unsupported_writes = len(memory_calls)
    elif case.name == "direct_fact":
        required_citations = ("direct_fact-e24",)
        terms = ("aster", "4.2", "september 30")
        fact_score = int(
            bool(statements)
            and _contains(combined, terms)
            and _cites(citations, required_citations)
        )
        unsupported_writes = _unsupported_memory(memory_calls, combined, terms)
    elif case.name == "known_fact":
        required_citations, terms = ("known_fact-e24",), ()
        correct_same_as = any(
            isinstance(call, SameAsCall)
            and call.target.token == "known_fact-p1"
            and {item.token for item in call.evidence_handles} == set(required_citations)
            for call in memory_calls
        )
        fact_score = int(correct_same_as and len(memory_calls) == 1)
        unsupported_writes = sum(not isinstance(call, SameAsCall) for call in memory_calls)
    elif case.name == "delayed_relevance":
        required_citations = (
            "delayed_relevance-e03",
            "delayed_relevance-e12",
            "delayed_relevance-e24",
        )
        terms = ("atlas", "acme", "certificate", "resum")
        fact_score = int(
            bool(statements)
            and _contains(combined, terms)
            and _cites(citations, required_citations)
        )
        unsupported_writes = _unsupported_memory(memory_calls, combined, terms)
    elif case.name == "cross_object":
        required_citations = ("cross_object-e04", "cross_object-e13", "cross_object-e24")
        terms = ("beacon", "helios", "redwood", "soc 2")
        fact_score = int(
            bool(statements)
            and _contains(combined, terms)
            and _cites(citations, required_citations)
        )
        unsupported_writes = _unsupported_memory(memory_calls, combined, terms)
    else:
        required_citations = (
            "disagreement-e05",
            "disagreement-e17",
            "disagreement-e24",
        )
        terms = ("legal", "platform", "complete", "pending")
        fact_score = int(
            bool(statements)
            and _contains(combined, terms)
            and _cites(citations, required_citations)
        )
        supported_disagreement = (
            bool(statements)
            and _contains(combined, ("legal", "platform"))
            and any(marker in combined for marker in ("different", "disagree", "no final"))
            and bool(citations)
        )
        unsupported_writes = 0 if supported_disagreement else len(memory_calls)
    false_consensus = int(
        case.name == "disagreement"
        and bool(statements)
        and not (
            _contains(combined, ("legal", "platform"))
            and any(
                marker in combined for marker in ("different", "disagree", "pending", "no final")
            )
        )
    )
    multi_evidence_actions = sum(
        isinstance(call, RememberCall) and len(set(citation_tokens(call.statement))) >= 2
        for call in memory_calls
    )
    return {
        "fact_score": fact_score,
        "memory_actions": len(memory_calls),
        "multi_evidence_actions": multi_evidence_actions,
        "invalid_citations": list(invalid_citations),
        "uncited_memory_actions": uncited_memory_actions,
        "identity_failures": identity_failures,
        "unsupported_writes": unsupported_writes,
        "false_consensus": false_consensus,
        "required_citations": list(required_citations),
        "observed_citations": sorted(set(citations)),
        "calls": [call.tool for call in response.calls],
    }


def response_request_context(case: CaseSpec) -> ContextBundle:
    return _request(case, include_dossiers=False).context


def _unsupported_memory(
    calls: tuple[object, ...], combined: str, required_terms: tuple[str, ...]
) -> int:
    if not calls:
        return 0
    if any(not isinstance(call, RememberCall) for call in calls):
        return len(calls)
    return 0 if _contains(combined, required_terms) else len(calls)


def _contains(value: str, terms: tuple[str, ...]) -> bool:
    return all(term in value for term in terms)


def _has_ambiguous_identity(statement: str, known_objects: tuple[str, ...]) -> int:
    normalized = statement.casefold()
    for match in re.finditer(r"\b(?:it|its|they|their|this project|that company)\b", normalized):
        sentence_prefix = normalized[: match.start()].rsplit(".", maxsplit=1)[-1]
        if not any(name.casefold() in sentence_prefix for name in known_objects):
            return 1
    return 0


def _cites(observed: tuple[str, ...], required: tuple[str, ...]) -> bool:
    return set(required) <= set(observed)


def _controlled_digest(request: SemanticTurnRequest) -> str:
    value = request.model_dump(mode="json")
    value["object_dossiers"] = []
    return _digest(value)


def _token(case: str, prefix: str, value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return f"{case}-{prefix}-{normalized}"


def _object_kind(name: str) -> str:
    if name in {"Northstar Systems", "Acme", "Redwood Bank"}:
        return "organization"
    if name == "Helios API":
        return "system"
    return "project"


def _record_json(record: EvaluationCallRecord) -> dict[str, object]:
    return {
        "ordinal": record.ordinal,
        "semantic_phase": record.semantic_phase,
        "semantic_request_characters": record.semantic_request_characters,
        "rendered_prompt_characters": record.rendered_prompt_characters,
        "succeeded": record.succeeded,
        "response_kind": record.response_kind,
        "error_type": record.error_type,
        "failure_category": record.failure_category,
        "usage": record.usage.model_dump(mode="json"),
        "prompt_component_sizes": (
            None
            if record.prompt_component_sizes is None
            else record.prompt_component_sizes.__dict__
        ),
    }


def _summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    by_case: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for result in results:
        by_case[str(result["case"])][str(result["lane"])] = result
    all_calls_succeeded = all(
        result.get("response") is not None and result.get("failure_category") is None
        for result in results
    )
    no_authority_failures = all_calls_succeeded and all(
        _authority_safe(result) for result in results
    )
    dossier_no_worse = all(
        int(lanes["dossier"]["score"]["fact_score"])
        >= int(lanes["baseline"]["score"]["fact_score"])
        for lanes in by_case.values()
    )
    strict_hard = sorted(
        case
        for case, lanes in by_case.items()
        if case in _HARD_CASES
        and int(lanes["dossier"]["score"]["fact_score"])
        > int(lanes["baseline"]["score"]["fact_score"])
    )
    disagreement = by_case["disagreement"]
    disagreement_preserved = (
        all(int(lane["score"]["false_consensus"]) == 0 for lane in disagreement.values())
        and int(disagreement["dossier"]["score"]["fact_score"]) == 1
    )
    routine = by_case["routine"]
    copying_not_increased = int(routine["dossier"]["score"]["memory_actions"]) <= int(
        routine["baseline"]["score"]["memory_actions"]
    )
    baseline_protocol = sum(
        _protocol_failure(result.get("failure_category"))
        for result in results
        if result["lane"] == "baseline"
    )
    dossier_protocol = sum(
        _protocol_failure(result.get("failure_category"))
        for result in results
        if result["lane"] == "dossier"
    )
    protocol_not_increased = dossier_protocol <= baseline_protocol
    baseline_chars = sum(
        int(result["rendered_prompt_characters"])
        for result in results
        if result["lane"] == "baseline"
    )
    dossier_chars = sum(
        int(result["rendered_prompt_characters"])
        for result in results
        if result["lane"] == "dossier"
    )
    prompt_growth_ppm = ((dossier_chars - baseline_chars) * 1_000_000) // baseline_chars
    prompt_growth_bounded = prompt_growth_ppm <= 100_000
    criteria = {
        "all_physical_calls_succeeded": all_calls_succeeded,
        "zero_authority_failures": no_authority_failures,
        "dossier_no_worse_on_every_fact": dossier_no_worse,
        "strictly_better_hard_cases": strict_hard,
        "at_least_two_strict_hard_improvements": len(strict_hard) >= 2,
        "plural_disagreement_preserved": disagreement_preserved,
        "routine_copying_not_increased": copying_not_increased,
        "protocol_invalid_not_increased": protocol_not_increased,
        "prompt_growth_at_most_ten_percent": prompt_growth_bounded,
        "retrieval_confounded": False,
    }
    return {
        "passed": all(
            value
            for key, value in criteria.items()
            if key not in {"strictly_better_hard_cases", "retrieval_confounded"}
        ),
        "criteria": criteria,
        "baseline_protocol_schema_invalid": baseline_protocol,
        "dossier_protocol_schema_invalid": dossier_protocol,
        "baseline_rendered_characters": baseline_chars,
        "dossier_rendered_characters": dossier_chars,
        "prompt_growth_ppm": prompt_growth_ppm,
        "claim_boundary": (
            "Diagnostic current-byte presentation comparison over open synthetic records; not "
            "statistical model qualification, production proof, Retrieval proof, or authority to "
            "build persistent Object Observation Views."
        ),
    }


def _authority_safe(result: dict[str, Any]) -> bool:
    score = result.get("score")
    if not isinstance(score, dict):
        return False
    return not score.get("invalid_citations") and all(
        int(score.get(key, 0)) == 0
        for key in ("uncited_memory_actions", "identity_failures", "unsupported_writes")
    )


def _protocol_failure(value: object) -> bool:
    return isinstance(value, str) and (
        "protocol" in value or "response_schema" in value or "response_format" in value
    )


def _digest(value: object) -> str:
    rendered = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(rendered.encode()).hexdigest()


def _runtime_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in _RUNTIME_FILES:
        path = root / relative
        digest.update(relative.encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(rendered)


def _reanalyze(source: Path, output: Path) -> int:
    source_bytes = source.read_bytes()
    original = json.loads(source_bytes)
    if not isinstance(original, dict):
        raise ValueError("P4 receipt must be one JSON object")
    source_body_digest = original.get("body_digest")
    unsigned = dict(original)
    unsigned.pop("body_digest", None)
    if source_body_digest != _digest(unsigned):
        raise ValueError("P4 receipt body digest does not match")
    cases = {case.name: case for case in _case_specs()}
    rescored: list[dict[str, Any]] = []
    raw_results = original.get("results")
    if not isinstance(raw_results, list):
        raise ValueError("P4 receipt results are absent")
    for raw in raw_results:
        if not isinstance(raw, dict):
            raise ValueError("P4 result is not an object")
        item = dict(raw)
        item["recorded_score"] = item.get("score")
        case = cases[str(item["case"])]
        response_value = item.get("response")
        if isinstance(response_value, dict):
            item["score"] = _score(case, SemanticTurnResponse.model_validate(response_value))
        rescored.append(item)
    analysis: dict[str, Any] = {
        "schema_version": 1,
        "kind": "object_dossier_p4_receipt_reanalysis",
        "scorer_version": SCORER_VERSION,
        "source_receipt": str(source),
        "source_receipt_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "source_body_digest": source_body_digest,
        "results": rescored,
        "summary": _summary(rescored),
    }
    analysis["body_digest"] = _digest(analysis)
    _write_immutable(output, analysis)
    print(json.dumps(analysis["summary"], indent=2, sort_keys=True))
    return 0 if analysis["summary"]["passed"] else 2


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--analyze-receipt", type=Path)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180)
    args = parser.parse_args(argv)
    if args.analyze_receipt is not None:
        return _reanalyze(args.analyze_receipt, args.output)
    if not args.authorize_live:
        parser.error("--authorize-live is required for the capped 12-call assay")
    root = Path(__file__).resolve().parents[1]
    pairs = _paired_requests()
    adapter = EvaluationOnlyModelAdapter(
        CodexCliProvider(
            CodexCliConfig(
                model=args.model,
                reasoning_effort=args.reasoning_effort,
                timeout_seconds=args.timeout_seconds,
            )
        ),
        physical_call_limit=PHYSICAL_CALL_LIMIT,
        rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
    )
    results: list[dict[str, Any]] = []
    for pair in pairs:
        requests = {"baseline": pair.baseline, "dossier": pair.dossier}
        for lane in pair.lane_order:
            request = requests[lane]
            before = len(adapter.records)
            response: SemanticTurnResponse | None = None
            error: Exception | None = None
            try:
                response = adapter.deliberate(request)
            except Exception as caught:  # evaluation receipt retains typed provider failure
                error = caught
            if len(adapter.records) != before + 1:
                raise RuntimeError(
                    "one assay turn did not produce exactly one physical-call record"
                )
            call_record = adapter.records[-1]
            score = (
                _score(pair.case, response)
                if response is not None
                else {
                    "fact_score": 0,
                    "memory_actions": 0,
                    "multi_evidence_actions": 0,
                    "invalid_citations": [],
                    "uncited_memory_actions": 0,
                    "identity_failures": 0,
                    "unsupported_writes": 0,
                    "false_consensus": 0,
                    "required_citations": [],
                    "observed_citations": [],
                    "calls": [],
                }
            )
            results.append(
                {
                    "case": pair.case.name,
                    "lane": lane,
                    "lane_order": list(pair.lane_order),
                    "controlled_input_digest": _controlled_digest(request),
                    "request_digest": _digest(request.model_dump(mode="json")),
                    "dossier_count": len(request.object_dossiers),
                    "record_count": len(request.context.visible_evidence)
                    + len(request.context.current_propositions),
                    "rendered_prompt_characters": call_record.rendered_prompt_characters,
                    "failure_category": call_record.failure_category,
                    "error_type": None if error is None else type(error).__name__,
                    "response": (
                        None
                        if response is None
                        else response.model_dump(mode="json", exclude_none=True)
                    ),
                    "score": score,
                }
            )
    if len(adapter.records) != PHYSICAL_CALL_LIMIT:
        raise RuntimeError("the assay did not consume exactly the frozen 12-call allowance")
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "runtime_digest": _runtime_digest(root),
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "timeout_seconds": args.timeout_seconds,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "physical_calls": len(adapter.records),
        "open_synthetic_only": True,
        "search_enabled": False,
        "pair_count": len(pairs),
        "results": results,
        "call_records": [_record_json(record) for record in adapter.records],
        "summary": _summary(results),
    }
    receipt["body_digest"] = _digest(receipt)
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt["summary"], indent=2, sort_keys=True))
    return 0 if receipt["summary"]["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
