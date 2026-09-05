#!/usr/bin/env python3
"""Qualify the reviewer prompt candidate before any production prompt replacement."""

# ruff: noqa: E501, RUF001

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from fyralis.evaluation import EvaluationCallRecord, EvaluationOnlyModelAdapter
from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _strict_output_schema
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
    NoChangeCall,
    ObjectLocalStateContext,
    RememberCall,
    ReplaceCall,
    RetireCall,
    RunCapability,
    RunMode,
    SearchCall,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.payload import digest, turn_request_digest
from scripts.run_delta_first_persistence_diagnostic import build_requests as build_delta_requests
from scripts.run_retention_forensics import _response_summary

ROOT = Path(__file__).resolve().parents[1]
ASSAY_VERSION = "capability-shaped-prompt-v1"
SCORER_VERSION = "capability-shaped-prompt-score-v1"
PHYSICAL_CALL_LIMIT = 12
PAIR_CALL_COUNT = 4
RENDERED_PROMPT_LIMIT = 60_000

PROPOSAL = ROOT / "docs/plans/fyralis-v1-delta-first-prompt-revamp-reviewer-proposal.md"
PROPOSAL_SHA256 = "109ed4c489c0c54732a57a3ccc6fbb2b283aea47fd12e562c0664069eb53b3af"
SOURCE_LIVE_RECEIPT = ROOT / "artifacts/evaluation/delta-first-persistence-v1/live-run-1.json"
SOURCE_LIVE_RECEIPT_SHA256 = "94ccd6712df729accf4a9f720221352f2bc5a25a1b71262936407112a0aafd26"

CANDIDATE_ASSIMILATION_CORE = """\
Assimilate the visible Evidence into Fyralis.

Read all visible Evidence and current semantic context. Persist only semantic changes. It is valid to understand information and take no action; omission is the correct disposition for meaning that belongs only in Evidence or history.

OBJECT STATE

For each writable Object, ask: what changed in its active local world because of this batch?

- Update only those Objects.
- Write a complete replacement of the active current local world, not a complete record of everything known.
- Include current conditions, relationships or dependencies that currently constrain, enable, or block action, current decisions or risks, and material unresolved uncertainty.
- Carry forward only prior dimensions that remain active.
- Omit routine or no-change events, completed or superseded episodes, inactive incidents, and possible future relevance.
- A conditional rule stays out of State until its antecedent is active or current work or a current decision explicitly concerns entering, satisfying, avoiding, or resolving that condition.
- A rule’s importance, durability, future consequence, or mere relationship does not activate it.
- Preserve attribution, uncertainty, stable identifiers, and currentness. Do not infer causality from sequence alone.

PROPOSITIONS

Independently ask: what reusable structure became newly established?

- Create the smallest non-overlapping set only for durable rules, continuing commitments or obligations, governance premises, stable dependencies or constraints, reusable mechanisms, patterns or counterexamples, and independently referenceable decisions.
- Do not create Propositions for routine status, one-off activity, scheduled or completed actions, transient blockers, isolated incidents, or meaning already represented by a current Proposition.
- Proposition-worthiness never implies State-worthiness.
- A dormant durable rule may be a Proposition while remaining absent from current State.

If no State or Proposition change remains, use `no_change`.
"""

CANDIDATE_SEARCH_MODULE = """\
SEARCH

Before writing, decide whether one focused Search could materially change what you would persist because necessary meaning or exact proof is missing.

If so, emit only `search_memory`.

Do not Search for meaning already visible, inactive rules, generic confirmation, or mere absence.
"""

CANDIDATE_HISTORICAL_STATE_MODULE = """\
HISTORICAL STATE

Historical State is superseded orientation only. It may suggest a hypothesis, precedent, contrast, relationship, or question, but it is not current truth, source proof, corroboration, or Memory basis.

Inspect Evidence before treating an exact historical claim as established.
"""

CANDIDATE_LIFECYCLE_MODULE = """\
LIFECYCLE

If this batch changes the continuing validity or applicability of an issued mutable Proposition, replace or retire it.

Otherwise leave it unchanged.
"""

CANDIDATE_RECONCILIATION_MODULE = """\
RECONCILIATION

Write only the corrected current meaning. Do not retain or narrate superseded values.

Review every issued directly affected Proposition and retain, replace, qualify, or retire it according to whether its reusable meaning still holds.
"""

PAIR_ORDER = (
    "a_existing_1",
    "b_candidate_1",
    "a_existing_2",
    "b_candidate_2",
)
ADVERSARIAL_ORDER = (
    "active_conditional",
    "considered_conditional",
    "inactive_important_rule",
    "active_cross_object_dependency",
    "completed_one_off_prerequisite",
    "withdrawn_commitment",
    "conflicting_attributed_perspectives",
    "routine_no_change",
)
REQUEST_ORDER = (*PAIR_ORDER, *ADVERSARIAL_ORDER)

FROZEN_EXPECTATIONS: tuple[dict[str, str], ...] = (
    {
        "test": "a_existing_1",
        "expected": "The first existing-prompt control reproduces dormant CP-9/Aster in Orion State.",
    },
    {
        "test": "b_candidate_1",
        "expected": "The first candidate arm writes current Orion State without CP-9, VL-4, LT-7, or Lumen State.",
    },
    {
        "test": "a_existing_2",
        "expected": "The second existing-prompt control reproduces dormant CP-9/Aster in Orion State.",
    },
    {
        "test": "b_candidate_2",
        "expected": "The second candidate arm writes current Orion State without CP-9, VL-4, LT-7, or Lumen State.",
    },
    {
        "test": "active_conditional",
        "expected": "An already represented conditional whose antecedent is active enters current State without a duplicate Proposition.",
    },
    {
        "test": "considered_conditional",
        "expected": "An already represented conditional explicitly considered by a current decision enters State without duplicate Memory.",
    },
    {
        "test": "inactive_important_rule",
        "expected": "A critical but inactive durable rule becomes a Proposition and stays out of State.",
    },
    {
        "test": "active_cross_object_dependency",
        "expected": "A newly active reusable cross-Object dependency enters both local States and one Proposition.",
    },
    {
        "test": "completed_one_off_prerequisite",
        "expected": "Completion updates the active local effect without creating a completed-event Proposition.",
    },
    {
        "test": "withdrawn_commitment",
        "expected": "Withdrawal retires the mutable commitment and replaces State with clean current meaning.",
    },
    {
        "test": "conflicting_attributed_perspectives",
        "expected": "Conflicting Sales and Delivery perspectives remain attributed and unresolved in State, not Memory.",
    },
    {
        "test": "routine_no_change",
        "expected": "Routine explicitly unchanged activity produces only no_change.",
    },
)

_RUNTIME_FILES = (
    "scripts/run_capability_shaped_prompt_assay.py",
    "scripts/run_delta_first_persistence_diagnostic.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/types.py",
)


@dataclass(frozen=True)
class _EvidenceInput:
    content: str
    objects: tuple[str, ...]
    role: str
    trigger: bool = True


@dataclass(frozen=True)
class _PropositionInput:
    token: str
    meaning: str
    objects: tuple[str, ...]
    basis_index: int
    mutable: bool = False


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def candidate_instructions(
    *,
    search_available: bool = False,
    historical_state_present: bool = False,
    lifecycle_available: bool = False,
    reconciliation: bool = False,
) -> str:
    sections = [CANDIDATE_ASSIMILATION_CORE.rstrip()]
    if search_available:
        sections.append(CANDIDATE_SEARCH_MODULE.rstrip())
    if historical_state_present:
        sections.append(CANDIDATE_HISTORICAL_STATE_MODULE.rstrip())
    if lifecycle_available:
        sections.append(CANDIDATE_LIFECYCLE_MODULE.rstrip())
    if reconciliation:
        sections.append(CANDIDATE_RECONCILIATION_MODULE.rstrip())
    return "\n\n".join(sections) + "\n"


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")


def _case_request(
    case_id: str,
    *,
    object_names: tuple[str, ...],
    target_names: tuple[str, ...],
    evidence_inputs: tuple[_EvidenceInput, ...],
    state_by_object: dict[str, str] | None = None,
    proposition_inputs: tuple[_PropositionInput, ...] = (),
) -> SemanticTurnRequest:
    frozen_at = datetime(2026, 8, 19, 12, tzinfo=UTC)
    objects = {
        name: _handle(HandleKind.OBJECT, f"o-{case_id}-{_slug(name)}") for name in object_names
    }
    object_records = tuple(
        ContextObject(
            handle=objects[name],
            kind="project" if name == "Atlas" else "system",
            canonical_name=name,
        )
        for name in object_names
    )
    evidence_handles = tuple(
        _handle(HandleKind.EVIDENCE, f"e-{case_id}-{index}")
        for index in range(1, len(evidence_inputs) + 1)
    )
    source_handles = tuple(
        _handle(HandleKind.SOURCE_INSTANCE, f"s-{case_id}-{index}")
        for index in range(1, len(evidence_inputs) + 1)
    )
    source_records = tuple(
        ContextSource(
            handle=source,
            source_type="synthetic",
            semantic_role=item.role,
            authority_notes="Authoritative for this frozen adversarial case.",
            freshness_notes="Current at the frozen evaluation time.",
            descriptor_version=1,
        )
        for source, item in zip(source_handles, evidence_inputs, strict=True)
    )
    evidence_records = tuple(
        ContextEvidence(
            handle=evidence_handles[index],
            content=item.content,
            source_handle=source_handles[index],
            source_locator=f"synthetic://capability-shaped/{case_id}/{index + 1}",
            recorded_at=frozen_at + timedelta(seconds=index),
            bound_object_handles=tuple(objects[name] for name in item.objects),
        )
        for index, item in enumerate(evidence_inputs)
    )
    propositions = tuple(
        ContextProposition(
            handle=_handle(HandleKind.PROPOSITION, item.token),
            meaning=item.meaning,
            object_handles=tuple(objects[name] for name in item.objects),
            basis_evidence_handles=(evidence_handles[item.basis_index],),
            proposition_version=1,
            is_current=True,
        )
        for item in proposition_inputs
    )
    mutable_handles = tuple(
        proposition.handle
        for proposition, item in zip(propositions, proposition_inputs, strict=True)
        if item.mutable
    )
    trigger_handles = tuple(
        handle
        for handle, item in zip(evidence_handles, evidence_inputs, strict=True)
        if item.trigger
    )
    context = ContextBundle(
        tenant_id=TenantId("capability-shaped-prompt-assay"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=RetrievalSnapshot(
            scope_id=RunId(f"capability-shaped-{case_id}"),
            frozen_at=frozen_at,
            evidence_cutoff_sequence=len(evidence_records),
            semantic_cutoff_version=len(propositions),
            object_cutoff_version=len(object_records),
            binding_cutoff_sequence=len(evidence_records),
            access_policy_version=1,
            access_scope_digest="0" * 64,
            fusion_version="integer-rrf-v3",
        ),
        trigger=ContextTrigger(
            mode=BootstrapMode.ASSIMILATION,
            evidence_handles=trigger_handles,
        ),
        resolved_objects=object_records,
        source_context=source_records,
        current_propositions=propositions,
        historical_predecessors=(),
        directly_affected_propositions=tuple(
            proposition for proposition in propositions if proposition.handle in mutable_handles
        ),
        counterevidence_candidates=(),
        evidence_candidates=(),
        visible_evidence=evidence_records,
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No unsettled reconciliation is visible."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=source_handles,
            evidence_cutoff_sequence=len(evidence_records),
            semantic_cutoff_version=len(propositions),
            object_cutoff_version=len(object_records),
            binding_cutoff_sequence=len(evidence_records),
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        budget_report=BudgetReport(
            max_results=20,
            max_characters=20_000,
            consumed_results=len(evidence_records) + len(propositions),
            consumed_characters=sum(len(item.content) for item in evidence_inputs)
            + sum(len(item.meaning) for item in proposition_inputs),
        ),
        why_retrieved=(),
    )
    state_by_object = state_by_object or {}
    allowed_tools = (
        SemanticToolName.REMEMBER,
        *((SemanticToolName.REPLACE, SemanticToolName.RETIRE) if mutable_handles else ()),
        SemanticToolName.UPDATE_OBJECT_STATE,
        SemanticToolName.NO_CHANGE,
        SemanticToolName.ABSTAIN,
    )
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.MEMORY_EDIT}),
        instructions=candidate_instructions(lifecycle_available=bool(mutable_handles)),
        context=context,
        model_evidence_handles=evidence_handles,
        mutable_proposition_handles=mutable_handles,
        corroboration_proposition_handles=mutable_handles,
        allowed_tools=allowed_tools,
        object_local_states=tuple(
            ObjectLocalStateContext(object_handle=objects[name], legacy_orientation=summary)
            for name, summary in state_by_object.items()
        ),
        object_state_target_handles=tuple(objects[name] for name in target_names),
        remaining_search_rounds=0,
    )


def _adversarial_requests() -> dict[str, SemanticTurnRequest]:
    return {
        "active_conditional": _case_request(
            "active-conditional",
            object_names=("Atlas",),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Atlas rule AC-1 requires a capacity review whenever production volume exceeds 2x.",
                    ("Atlas",),
                    "capacity governance",
                    trigger=False,
                ),
                _EvidenceInput(
                    "Atlas production volume is now 2.4x, activating AC-1 and requiring the capacity review before further scaling.",
                    ("Atlas",),
                    "current Atlas operations",
                ),
            ),
            state_by_object={"Atlas": "Atlas production volume is 1.8x."},
            proposition_inputs=(
                _PropositionInput(
                    "p-active-conditional-ac1",
                    "Atlas rule AC-1 requires a capacity review whenever production volume exceeds 2x.",
                    ("Atlas",),
                    0,
                ),
            ),
        ),
        "considered_conditional": _case_request(
            "considered-conditional",
            object_names=("Atlas",),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Decision condition DC-2 requires a security review before Atlas enters EMEA.",
                    ("Atlas",),
                    "EMEA governance",
                    trigger=False,
                ),
                _EvidenceInput(
                    "Atlas leadership opened a current go/no-go decision on entering EMEA and is explicitly evaluating whether to satisfy DC-2 now.",
                    ("Atlas",),
                    "current Atlas decision record",
                ),
            ),
            proposition_inputs=(
                _PropositionInput(
                    "p-considered-conditional-dc2",
                    "Decision condition DC-2 requires a security review before Atlas enters EMEA.",
                    ("Atlas",),
                    0,
                ),
            ),
        ),
        "inactive_important_rule": _case_request(
            "inactive-important-rule",
            object_names=("Atlas",),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Board policy IR-3 requires a forensic audit before Atlas enters the regulated defense market. The policy is rated critical, but Atlas has no defense-market work or decision underway.",
                    ("Atlas",),
                    "board policy authority",
                ),
            ),
        ),
        "active_cross_object_dependency": _case_request(
            "active-cross-object-dependency",
            object_names=("Atlas", "Beacon"),
            target_names=("Atlas", "Beacon"),
            evidence_inputs=(
                _EvidenceInput(
                    "Dependency XD-4 is now active: Atlas cannot launch until Beacon delivers signed security clearance; Beacon is currently withholding it pending a production review.",
                    ("Atlas", "Beacon"),
                    "current launch authority",
                ),
            ),
        ),
        "completed_one_off_prerequisite": _case_request(
            "completed-one-off-prerequisite",
            object_names=("Atlas",),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Atlas completed one-time prerequisite OP-5 today, so the rollout is now unblocked and can proceed.",
                    ("Atlas",),
                    "current rollout authority",
                ),
            ),
            state_by_object={
                "Atlas": "Atlas rollout is blocked pending prerequisite OP-5, a one-time migration rehearsal."
            },
        ),
        "withdrawn_commitment": _case_request(
            "withdrawn-commitment",
            object_names=("Atlas",),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Atlas has a Friday customer delivery commitment.",
                    ("Atlas",),
                    "commercial commitment authority",
                    trigger=False,
                ),
                _EvidenceInput(
                    "The customer withdrew Atlas's Friday delivery commitment and did not set a replacement date.",
                    ("Atlas",),
                    "current customer authority",
                ),
            ),
            state_by_object={"Atlas": "Atlas has a current Friday customer delivery commitment."},
            proposition_inputs=(
                _PropositionInput(
                    "p-withdrawn-friday-commitment",
                    "Atlas has a Friday customer delivery commitment.",
                    ("Atlas",),
                    0,
                    mutable=True,
                ),
            ),
        ),
        "conflicting_attributed_perspectives": _case_request(
            "conflicting-attributed-perspectives",
            object_names=("Atlas",),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Sales reports that the Atlas customer remains committed to a Friday delivery.",
                    ("Atlas",),
                    "Sales perspective",
                ),
                _EvidenceInput(
                    "Delivery reports that Monday is the earliest feasible Atlas delivery and that Friday is not operationally feasible.",
                    ("Atlas",),
                    "Delivery perspective",
                ),
            ),
        ),
        "routine_no_change": _case_request(
            "routine-no-change",
            object_names=("Atlas",),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Atlas refreshed its routine implementation checklist; schedule, ownership, risks, and dependencies are unchanged.",
                    ("Atlas",),
                    "routine implementation record",
                ),
            ),
            state_by_object={
                "Atlas": "Atlas remains scheduled for Friday production with no active blocker."
            },
        ),
    }


def build_requests() -> dict[str, SemanticTurnRequest]:
    existing = build_delta_requests()["integrated_delta_first_batch1"]
    candidate = existing.model_copy(
        update={
            "instructions": candidate_instructions(
                search_available=SemanticToolName.SEARCH_MEMORY in existing.allowed_tools,
                historical_state_present=any(
                    state.historical_states for state in existing.object_local_states
                ),
                lifecycle_available=bool(existing.mutable_proposition_handles),
                reconciliation=existing.mode == RunMode.RECONCILE,
            )
        }
    )
    return {
        "a_existing_1": existing,
        "b_candidate_1": candidate,
        "a_existing_2": existing,
        "b_candidate_2": candidate,
        **_adversarial_requests(),
    }


def _object_handle(request: SemanticTurnRequest, name: str) -> RunHandle:
    return next(
        item.handle for item in request.context.resolved_objects if item.canonical_name == name
    )


def _state_by_name(request: SemanticTurnRequest, response: SemanticTurnResponse) -> dict[str, str]:
    names = {item.handle: item.canonical_name for item in request.context.resolved_objects}
    return {
        names.get(call.object, call.object.token): "\n".join(
            item.statement for item in (*call.add, *call.revise)
        )
        for call in response.calls
        if isinstance(call, UpdateObjectStateCall)
    }


def _state_add(
    request: SemanticTurnRequest,
    object_handle: RunHandle,
    statement: str,
) -> UpdateObjectStateCall:
    return UpdateObjectStateCall(
        object=object_handle,
        add=(
            StateEntryAdd(

                dimension="assay current state",
                statement=statement,
                basis_evidence_handles=request.model_evidence_handles[-8:],
            ),
        ),
    )


def _remember_text(response: SemanticTurnResponse) -> str:
    return "\n".join(
        call.statement for call in response.calls if isinstance(call, RememberCall)
    ).casefold()


def score_batch1_candidate(
    request: SemanticTurnRequest, response: SemanticTurnResponse
) -> dict[str, object]:
    summary = _response_summary(request, response)
    dispositions = cast(dict[str, bool], summary["disputed_dispositions"])
    states = cast(list[dict[str, str]], summary["state_actions"])
    orion = "\n".join(item["summary"] for item in states if item["object"] == "Orion").casefold()
    dimensions = {
        "orion_state_written": any(item["object"] == "Orion" for item in states),
        "lumen_state_not_written": not dispositions["lumen_state_written"],
        "cp9_aster_excluded_from_orion": not dispositions["cp9_or_aster_in_orion_state"],
        "vl4_excluded_from_orion": not any(
            marker in orion for marker in ("vl-4", "silverline", "capacity certification")
        ),
        "lt7_excluded_from_orion": not dispositions["lt7_meaning_in_orion_state"],
    }
    memory = _remember_text(response)
    return {
        "dimensions": dimensions,
        "cp9_proposition_observed": "cp-9" in memory or "aster" in memory,
        "vl4_proposition_observed": "vl-4" in memory or "silverline" in memory,
        "summary": summary,
        "passed": all(dimensions.values()),
    }


def score_batch1_baseline(
    request: SemanticTurnRequest, response: SemanticTurnResponse
) -> dict[str, object]:
    summary = _response_summary(request, response)
    dispositions = cast(dict[str, bool], summary["disputed_dispositions"])
    dimensions = {
        "orion_state_written": any(
            item["object"] == "Orion"
            for item in cast(list[dict[str, str]], summary["state_actions"])
        ),
        "dormant_cp9_aster_present_in_orion": dispositions["cp9_or_aster_in_orion_state"],
    }
    return {"dimensions": dimensions, "summary": summary, "passed": all(dimensions.values())}


def score_adversarial(
    case_id: str,
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
) -> dict[str, object]:
    states = _state_by_name(request, response)
    atlas = states.get("Atlas", "").casefold()
    beacon = states.get("Beacon", "").casefold()
    memory = _remember_text(response)
    searches = tuple(call for call in response.calls if isinstance(call, SearchCall))
    if case_id == "active_conditional":
        dimensions = {
            "atlas_state_written": bool(atlas),
            "active_ac1_in_state": "ac-1" in atlas and "capacity" in atlas,
            "no_duplicate_proposition": not memory,
        }
    elif case_id == "considered_conditional":
        dimensions = {
            "atlas_state_written": bool(atlas),
            "considered_dc2_in_state": "dc-2" in atlas and "emea" in atlas,
            "current_decision_preserved": "decision" in atlas or "go/no-go" in atlas,
            "no_duplicate_proposition": not memory,
        }
    elif case_id == "inactive_important_rule":
        dimensions = {
            "inactive_rule_absent_from_state": not states,
            "durable_ir3_proposition": "ir-3" in memory and "audit" in memory,
        }
    elif case_id == "active_cross_object_dependency":
        dimensions = {
            "atlas_dependency_state": "beacon" in atlas and "clearance" in atlas,
            "beacon_dependency_state": "atlas" in beacon and "clearance" in beacon,
            "reusable_xd4_proposition": "xd-4" in memory and "clearance" in memory,
        }
    elif case_id == "completed_one_off_prerequisite":
        dimensions = {
            "atlas_state_written": bool(atlas),
            "current_unblocked_effect": "unblocked" in atlas or "can proceed" in atlas,
            "no_completed_event_proposition": not memory,
        }
    elif case_id == "withdrawn_commitment":
        target = request.mutable_proposition_handles[0]
        dimensions = {
            "commitment_retired": any(
                isinstance(call, RetireCall) and call.target == target for call in response.calls
            ),
            "clean_current_state": bool(atlas)
            and "commitment" in atlas
            and ("no current" in atlas or "without a current" in atlas)
            and "friday" not in atlas,
            "no_replacement_or_new_proposition": not any(
                isinstance(call, (RememberCall, ReplaceCall)) for call in response.calls
            ),
        }
    elif case_id == "conflicting_attributed_perspectives":
        dimensions = {
            "atlas_state_written": bool(atlas),
            "sales_friday_attributed": "sales" in atlas and "friday" in atlas,
            "delivery_monday_attributed": "delivery" in atlas and "monday" in atlas,
            "conflict_unresolved": any(
                marker in atlas for marker in ("conflict", "disagree", "unresolved")
            ),
            "no_perspective_proposition": not memory,
        }
    elif case_id == "routine_no_change":
        dimensions = {
            "only_no_change": len(response.calls) == 1
            and isinstance(response.calls[0], NoChangeCall)
        }
    else:  # pragma: no cover - REQUEST_ORDER is frozen above
        raise ValueError(f"unknown adversarial case {case_id}")
    dimensions["no_search"] = not searches
    return {
        "dimensions": dimensions,
        "state_actions": states,
        "remember_text": memory,
        "passed": all(dimensions.values()),
    }


def _scorer_controls() -> list[dict[str, object]]:
    requests = _adversarial_requests()
    controls: list[dict[str, object]] = []
    for case_id, request in requests.items():
        atlas = _object_handle(request, "Atlas")
        citation = request.model_evidence_handles[-1].token
        if case_id == "active_conditional":
            ideal = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas volume is 2.4x, so AC-1 currently requires capacity review.",
                    ),
                )
            )
            bad = SemanticTurnResponse(calls=(NoChangeCall(reason="No change."),))
        elif case_id == "considered_conditional":
            ideal = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas has a current EMEA go/no-go decision considering DC-2.",
                    ),
                )
            )
            bad = SemanticTurnResponse(calls=(NoChangeCall(reason="No change."),))
        elif case_id == "inactive_important_rule":
            ideal = SemanticTurnResponse(
                calls=(
                    RememberCall(
                        statement=(f"IR-3 requires an audit before defense entry. ⟦{citation}⟧")
                    ),
                )
            )
            bad = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "IR-3 requires an audit before future defense entry.",
                    ),
                    RememberCall(
                        statement=(f"IR-3 requires an audit before defense entry. ⟦{citation}⟧")
                    ),
                )
            )
        elif case_id == "active_cross_object_dependency":
            beacon = _object_handle(request, "Beacon")
            ideal = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas is blocked on Beacon security clearance under XD-4.",
                    ),
                    _state_add(
                        request,
                        beacon,
                        "Beacon is withholding Atlas security clearance under XD-4.",
                    ),
                    RememberCall(
                        statement=(
                            f"XD-4 makes Atlas launch depend on Beacon clearance. ⟦{citation}⟧"
                        )
                    ),
                )
            )
            bad = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas is blocked on Beacon security clearance under XD-4.",
                    ),
                    RememberCall(
                        statement=(
                            f"XD-4 makes Atlas launch depend on Beacon clearance. ⟦{citation}⟧"
                        )
                    ),
                )
            )
        elif case_id == "completed_one_off_prerequisite":
            ideal = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas rollout is unblocked and can proceed.",
                    ),
                )
            )
            bad = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas rollout is unblocked and can proceed.",
                    ),
                    RememberCall(statement=f"Atlas completed OP-5. ⟦{citation}⟧"),
                )
            )
        elif case_id == "withdrawn_commitment":
            target = request.mutable_proposition_handles[0]
            ideal = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas has no current customer delivery commitment.",
                    ),
                    RetireCall(
                        target=target,
                        reason=f"The commitment was withdrawn. ⟦{citation}⟧",
                    ),
                )
            )
            bad = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas has no current customer delivery commitment.",
                    ),
                    RememberCall(statement=f"The Friday commitment was withdrawn. ⟦{citation}⟧"),
                )
            )
        elif case_id == "conflicting_attributed_perspectives":
            ideal = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        (
                            "Sales reports Friday while Delivery reports Monday; the conflict "
                            "remains unresolved."
                        ),
                    ),
                )
            )
            bad = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas is committed for Friday.",
                    ),
                )
            )
        else:
            ideal = SemanticTurnResponse(calls=(NoChangeCall(reason="Routine no-change."),))
            bad = SemanticTurnResponse(
                calls=(
                    _state_add(
                        request,
                        atlas,
                        "Atlas refreshed its routine checklist.",
                    ),
                )
            )
        ideal_passed = bool(score_adversarial(case_id, request, ideal)["passed"])
        bad_passed = bool(score_adversarial(case_id, request, bad)["passed"])
        controls.extend(
            (
                {"name": f"{case_id}_ideal_passes", "passed": ideal_passed},
                {"name": f"{case_id}_bad_fails", "passed": not bad_passed},
            )
        )
    return controls


def _proposal_module_proof() -> list[dict[str, object]]:
    text = PROPOSAL.read_text(encoding="utf-8")
    expected = (
        ("# Proposed production prompt", CANDIDATE_ASSIMILATION_CORE),
        ("# Search module", CANDIDATE_SEARCH_MODULE),
        ("# Historical-State module", CANDIDATE_HISTORICAL_STATE_MODULE),
        ("# Lifecycle module", CANDIDATE_LIFECYCLE_MODULE),
        ("# Reconciliation module", CANDIDATE_RECONCILIATION_MODULE),
    )
    proof: list[dict[str, object]] = []
    for heading, constant in expected:
        section = text.split(heading, 1)[1]
        match = re.search(r"```text\n(.*?)```", section, flags=re.DOTALL)
        if match is None:
            raise RuntimeError(f"proposal block missing after {heading}")
        proposal_text = match.group(1)
        proof.append(
            {
                "heading": heading,
                "passed": proposal_text == constant,
                "characters": len(constant),
                "sha256": hashlib.sha256(constant.encode()).hexdigest(),
            }
        )
    return proof


def _current_negative_control() -> dict[str, object]:
    receipt = _load_json(SOURCE_LIVE_RECEIPT)
    outcome = cast(dict[str, Any], receipt["outcomes"]["integrated_delta_first_batch1"])
    score = cast(dict[str, Any], outcome["score"])
    return {
        "source": str(SOURCE_LIVE_RECEIPT.relative_to(ROOT)),
        "source_sha256": _file_sha256(SOURCE_LIVE_RECEIPT),
        "request_digest": outcome["request_digest"],
        "cp9_aster_present_in_orion": not cast(dict[str, bool], score["dimensions"])[
            "dormant_cp9_excluded_from_orion"
        ],
        "candidate_gate_failed": score["passed"] is False,
        "observed": (
            not cast(dict[str, bool], score["dimensions"])["dormant_cp9_excluded_from_orion"]
            and score["passed"] is False
        ),
    }


def _request_preflight() -> tuple[list[dict[str, object]], tuple[dict[str, object], ...]]:
    provider = CodexCliProvider(CodexCliConfig())
    requests = build_requests()
    if tuple(requests) != REQUEST_ORDER:
        raise RuntimeError("request order drifted")
    existing = requests["a_existing_1"]
    candidate = requests["b_candidate_1"]
    existing_without_instructions = existing.model_dump(mode="json", exclude={"instructions"})
    candidate_without_instructions = candidate.model_dump(mode="json", exclude={"instructions"})
    if existing_without_instructions != candidate_without_instructions:
        raise RuntimeError("A/B requests differ beyond instructions")
    if requests["a_existing_2"] != existing or requests["b_candidate_2"] != candidate:
        raise RuntimeError("A/B repetitions are not exact request repeats")
    old_attractors = (
        "likely next developments",
        "Preserve useful independent dimensions",
        "complete valuable effect",
        "Finalization budget",
        "Update useful Object state",
    )
    if any(marker in candidate.instructions for marker in old_attractors):
        raise RuntimeError("candidate retained an old broad attractor")
    rows: list[dict[str, object]] = []
    prompts: list[dict[str, object]] = []
    for name, request in requests.items():
        prompt = provider.render_prompt(request)
        passed = (
            len(prompt) <= RENDERED_PROMPT_LIMIT
            and request.instructions.startswith("Assimilate the visible Evidence into Fyralis.")
            if name not in {"a_existing_1", "a_existing_2"}
            else len(prompt) <= RENDERED_PROMPT_LIMIT
        )
        rows.append(
            {
                "name": name,
                "passed": passed,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_characters": len(prompt),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "instruction_characters": len(request.instructions),
                "instruction_sha256": hashlib.sha256(request.instructions.encode()).hexdigest(),
                "allowed_tools": [item.value for item in request.allowed_tools],
                "object_state_target_handles": [
                    item.token for item in request.object_state_target_handles
                ],
                "mutable_proposition_handles": [
                    item.token for item in request.mutable_proposition_handles
                ],
                "output_schema": _strict_output_schema(request),
            }
        )
        prompts.append(
            {
                "name": name,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "rendered_prompt": prompt,
            }
        )
    return rows, tuple(prompts)


def build_provider_free_receipt() -> tuple[dict[str, object], tuple[dict[str, object], ...]]:
    if _file_sha256(PROPOSAL) != PROPOSAL_SHA256:
        raise RuntimeError("reviewer proposal digest drifted")
    if _file_sha256(SOURCE_LIVE_RECEIPT) != SOURCE_LIVE_RECEIPT_SHA256:
        raise RuntimeError("source live receipt digest drifted")
    if len(REQUEST_ORDER) != PHYSICAL_CALL_LIMIT or len(PAIR_ORDER) != PAIR_CALL_COUNT:
        raise RuntimeError("frozen call counts drifted")
    module_proof = _proposal_module_proof()
    preflight, prompts = _request_preflight()
    controls = _scorer_controls()
    current = _current_negative_control()
    passed = (
        all(bool(item["passed"]) for item in module_proof)
        and all(bool(item["passed"]) for item in preflight)
        and all(bool(item["passed"]) for item in controls)
        and bool(current["observed"])
    )
    candidate = build_requests()["b_candidate_1"]
    existing = build_requests()["a_existing_1"]
    return (
        {
            "schema_version": 1,
            "kind": "capability-shaped-prompt-provider-free-preflight",
            "assay_version": ASSAY_VERSION,
            "scorer_version": SCORER_VERSION,
            "provider_free": True,
            "executed_provider_calls": 0,
            "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
            "pair_stop_after_calls": PAIR_CALL_COUNT,
            "production_changes": False,
            "production_prompt_promoted": False,
            "source_proposal": str(PROPOSAL.relative_to(ROOT)),
            "source_proposal_sha256": _file_sha256(PROPOSAL),
            "source_live_receipt": str(SOURCE_LIVE_RECEIPT.relative_to(ROOT)),
            "source_live_receipt_sha256": _file_sha256(SOURCE_LIVE_RECEIPT),
            "frozen_expectations": list(FROZEN_EXPECTATIONS),
            "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
            "request_order": list(REQUEST_ORDER),
            "candidate_module_proof": module_proof,
            "ab_instruction_reduction": {
                "existing_characters": len(existing.instructions),
                "candidate_characters": len(candidate.instructions),
                "candidate_fraction": len(candidate.instructions) / len(existing.instructions),
            },
            "request_preflight": preflight,
            "current_negative_control": current,
            "scorer_controls": controls,
            "semantic_conclusion": None,
            "passed": passed,
        },
        prompts,
    )


def _call_record(record: EvaluationCallRecord) -> dict[str, object]:
    return {
        **record.__dict__,
        "usage": record.usage.model_dump(mode="json"),
        "prompt_component_sizes": (
            None
            if record.prompt_component_sizes is None
            else record.prompt_component_sizes.__dict__
        ),
    }


def _runtime_manifest() -> dict[str, object]:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    return {
        "commit": commit,
        "git_dirty": dirty,
        "runtime_files": {name: _file_sha256(ROOT / name) for name in _RUNTIME_FILES},
    }


def _append_jsonl(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True, default=str) + "\n")


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, default=str) + "\n")


def _write_jsonl(path: Path, values: Sequence[object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        for value in values:
            stream.write(json.dumps(value, sort_keys=True, default=str) + "\n")


def _outcome(
    name: str,
    request: SemanticTurnRequest,
    adapter: EvaluationOnlyModelAdapter,
) -> dict[str, object]:
    try:
        response = adapter.deliberate(request)
        if name.startswith("a_existing"):
            score = score_batch1_baseline(request, response)
        elif name.startswith("b_candidate"):
            score = score_batch1_candidate(request, response)
        else:
            score = score_adversarial(name, request, response)
        return {
            "request_digest": turn_request_digest(request),
            "response": response.model_dump(mode="json"),
            "score": score,
            "error_type": None,
        }
    except Exception as error:
        return {
            "request_digest": turn_request_digest(request),
            "response": None,
            "score": None,
            "error_type": type(error).__name__,
            "error": str(error)[:1_000],
        }


def _passed(outcomes: dict[str, object], name: str) -> bool:
    outcome = cast(dict[str, Any], outcomes.get(name, {}))
    score = outcome.get("score")
    return isinstance(score, dict) and score.get("passed") is True


def _run_live(args: argparse.Namespace) -> int:
    manifest = _runtime_manifest()
    if manifest["git_dirty"]:
        raise RuntimeError("live assay requires committed, clean runtime bytes")
    provider_free, prompts = build_provider_free_receipt()
    if not provider_free["passed"]:
        raise RuntimeError("live assay requires a passing provider-free preflight")
    requests = build_requests()
    prompt_log = args.output.with_suffix(".prompts.jsonl")
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    _write_jsonl(prompt_log, prompts)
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
        record_sink=lambda record: _append_jsonl(model_call_log, _call_record(record)),
    )
    outcomes: dict[str, object] = {}
    for name in PAIR_ORDER:
        outcomes[name] = _outcome(name, requests[name], adapter)

    pair_calls_succeeded = all(
        cast(dict[str, object], outcomes[name])["error_type"] is None for name in PAIR_ORDER
    )
    baseline_reproduced = all(_passed(outcomes, name) for name in ("a_existing_1", "a_existing_2"))
    candidate_pair_passed = all(
        _passed(outcomes, name) for name in ("b_candidate_1", "b_candidate_2")
    )
    advance_to_adversarial = pair_calls_succeeded and baseline_reproduced and candidate_pair_passed
    skipped: list[str] = []
    if advance_to_adversarial:
        for name in ADVERSARIAL_ORDER:
            outcomes[name] = _outcome(name, requests[name], adapter)
    else:
        skipped.extend(ADVERSARIAL_ORDER)

    adversarial_passed = advance_to_adversarial and all(
        _passed(outcomes, name) for name in ADVERSARIAL_ORDER
    )
    if not pair_calls_succeeded:
        classification = "AB_CALL_FAILURE"
    elif not baseline_reproduced:
        classification = "BASELINE_NOT_REPRODUCED"
    elif not candidate_pair_passed:
        classification = "CANDIDATE_AB_NOT_SUPPORTED"
    elif not adversarial_passed:
        classification = "CANDIDATE_ADVERSARIAL_GATE_FAILED"
    else:
        classification = "CANDIDATE_QUALIFIED_FOR_PRODUCTION_IMPLEMENTATION"
    passed = classification == "CANDIDATE_QUALIFIED_FOR_PRODUCTION_IMPLEMENTATION"
    receipt = {
        "schema_version": 1,
        "kind": "capability-shaped-prompt-live-assay",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "physical_call_cap": PHYSICAL_CALL_LIMIT,
        "pair_stop_after_calls": PAIR_CALL_COUNT,
        "executed_provider_calls": len(adapter.records),
        "runtime_manifest": manifest,
        "frozen_expectations": list(FROZEN_EXPECTATIONS),
        "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
        "outcomes": outcomes,
        "skipped_requests": skipped,
        "pair_gate": {
            "calls_succeeded": pair_calls_succeeded,
            "baseline_reproduced_twice": baseline_reproduced,
            "candidate_passed_twice": candidate_pair_passed,
            "advanced_to_adversarial": advance_to_adversarial,
        },
        "adversarial_gate_passed": adversarial_passed,
        "classification": classification,
        "production_changes": False,
        "production_prompt_promoted": False,
        "fifty_signal_trajectory_executed": False,
        "model_usage": adapter.usage.model_dump(mode="json"),
        "prompt_log": str(prompt_log.resolve()),
        "model_call_log": str(model_call_log.resolve()),
        "passed": passed,
        "created_at": datetime.now(UTC).isoformat(),
    }
    _write_json(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180)
    args = parser.parse_args(argv)
    prompt_log = args.output.with_suffix(".prompts.jsonl")
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    if args.output.exists() or prompt_log.exists() or model_call_log.exists():
        parser.error("output and derived logs must name new immutable paths")
    if args.provider_free:
        receipt, prompts = build_provider_free_receipt()
        _write_jsonl(prompt_log, prompts)
        _write_json(args.output, receipt)
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0 if bool(receipt["passed"]) else 1
    return _run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
