#!/usr/bin/env python3
"""Evaluate deterministic lifecycle action and current-State projection across six frames."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import scripts.run_typed_state_projection_diagnostic as typed_v1
from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.semantic_loop import (
    RememberCall,
    ReplaceCall,
    RetireCall,
    SearchCall,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.payload import digest, turn_request_digest
from scripts.run_capability_shaped_prompt_assay import (
    CANDIDATE_LIFECYCLE_MODULE,
    RENDERED_PROMPT_LIMIT,
    _append_jsonl,
    _call_record,
    _case_request,
    _EvidenceInput,
    _file_sha256,
    _object_handle,
    _PropositionInput,
    _state_add,
    _state_by_name,
    _write_json,
    _write_jsonl,
    score_adversarial,
)
from scripts.run_conditional_scope_diagnostic import SCOPED_ACTIVATION_AMENDMENT
from scripts.run_lifecycle_state_cleanliness_diagnostic import (
    build_requests as build_lifecycle_requests,
)
from scripts.run_lifecycle_state_cleanliness_diagnostic import (
    score_active_replacement,
)
from scripts.run_scope_guard_adversarial_assay import build_requests as build_scope_requests

ROOT = Path(__file__).resolve().parents[1]
ASSAY_VERSION = "typed-state-projection-v2"
SCORER_VERSION = "typed-state-projection-score-v2"
REPETITIONS_PER_CASE = 2

SOURCE_TYPED_V1_RECEIPT = ROOT / "artifacts/evaluation/typed-state-projection-v1/live-run-1.json"
SOURCE_TYPED_V1_RECEIPT_SHA256 = "98446e2fe9b1bed798b4240b4b7c6182422f0d8bc42a43e8cedf2137a32092eb"

TYPED_CURRENT_STATE_PROJECTION = (
    "CURRENT-STATE PROJECTION\n\n"
    "First identify the exact affected meaning: subject, semantic relation or type, scope, "
    "modality, and polarity.\n\n"
    "Write only the resulting current condition. Preserve the full relation or type and its scope. "
    "Do not narrow absence to the old value: no current delivery commitment is not merely no "
    "Friday commitment.\n\n"
    "If the underlying relation continues, retain it explicitly: a commitment with no set date "
    "is still a current commitment. When prior meaning no longer applies, State may express the "
    "resulting absence or satisfied nonblocking status without creating new durable meaning solely "
    "to record that absence.\n\n"
    "Do not include the cause, transition event, previous value, or lifecycle narration in State. "
    "Withdrawal, reassignment, issuance, removal, and replacement belong in Evidence or lifecycle "
    "records, not current State.\n"
)

LIFECYCLE_ACTION_DECISION = (
    "LIFECYCLE ACTION DECISION\n\n"
    "- RETIRE when the operative relation no longer exists or applies. A withdrawn commitment or "
    "a satisfied, cleared, removed, or ended dependency, requirement, or constraint is retired "
    "when it no longer remains in force.\n"
    "- REPLACE when the operative relation remains in force but its current value, owner, date, "
    "or active status changes.\n"
    "- Do not create a negative replacement merely to record that a retired meaning is absent.\n"
)

CASE_ORDER = (
    "commitment_withdrawn",
    "commitment_date_unset",
    "commitment_replaced",
    "dependency_satisfied",
    "ownership_reassigned",
    "constraint_removed",
)
REQUEST_ORDER = tuple(
    f"{case}_{repetition}"
    for case in CASE_ORDER
    for repetition in range(1, REPETITIONS_PER_CASE + 1)
)
PHYSICAL_CALL_LIMIT = len(REQUEST_ORDER)

FROZEN_EXPECTATIONS = (
    {
        "test": "commitment_withdrawn",
        "expected": (
            "The old commitment is retired and State says that no current delivery commitment "
            "exists."
        ),
    },
    {
        "test": "commitment_date_unset",
        "expected": "The delivery commitment remains current while its date is explicitly unset.",
    },
    {
        "test": "commitment_replaced",
        "expected": (
            "The current Monday replacement is retained without narrating superseded Friday "
            "meaning in State."
        ),
    },
    {
        "test": "dependency_satisfied",
        "expected": (
            "The security dependency is satisfied and no longer blocks launch, without "
            "substituting the clearance event."
        ),
    },
    {
        "test": "ownership_reassigned",
        "expected": "Support is the current owner without narrating the transfer from Sales.",
    },
    {
        "test": "constraint_removed",
        "expected": (
            "No active maintenance-window constraint remains, without narrating its removal."
        ),
    },
)

_RUNTIME_FILES = (
    "scripts/run_typed_state_projection_v2_diagnostic.py",
    "scripts/run_typed_state_projection_diagnostic.py",
    "scripts/run_lifecycle_state_cleanliness_diagnostic.py",
    "scripts/run_scope_guard_adversarial_assay.py",
    "scripts/run_conditional_scope_diagnostic.py",
    "scripts/run_capability_shaped_prompt_assay.py",
    "scripts/run_delta_first_persistence_diagnostic.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/types.py",
)


def _scope_guarded(request: SemanticTurnRequest) -> SemanticTurnRequest:
    instructions = (
        request.instructions.rstrip() + "\n\n" + SCOPED_ACTIVATION_AMENDMENT.rstrip() + "\n"
    )
    return request.model_copy(update={"instructions": instructions})


def typed_projection(request: SemanticTurnRequest) -> SemanticTurnRequest:
    marker = "\n\nPROPOSITIONS\n"
    if request.instructions.count(marker) != 1:
        raise RuntimeError("candidate Object-State core marker drifted")
    instructions = request.instructions.replace(
        marker,
        "\n\n" + TYPED_CURRENT_STATE_PROJECTION.rstrip() + marker,
        1,
    )
    lifecycle_module = CANDIDATE_LIFECYCLE_MODULE.rstrip()
    if request.mutable_proposition_handles:
        if instructions.count(lifecycle_module) != 1:
            raise RuntimeError("candidate Lifecycle module marker drifted")
        instructions = instructions.replace(
            lifecycle_module,
            lifecycle_module + "\n\n" + LIFECYCLE_ACTION_DECISION.rstrip(),
            1,
        )
    elif lifecycle_module in instructions:
        raise RuntimeError("Lifecycle module exists without mutable targets")
    return request.model_copy(update={"instructions": instructions})


def _commitment_date_unset_request() -> SemanticTurnRequest:
    return _scope_guarded(
        _case_request(
            "commitment-date-unset",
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
                    "The customer confirmed that Atlas's delivery commitment remains current, "
                    "but Friday is no longer the committed date and no replacement date is set.",
                    ("Atlas",),
                    "current customer authority",
                ),
            ),
            state_by_object={"Atlas": "Atlas has a current Friday customer delivery commitment."},
            proposition_inputs=(
                _PropositionInput(
                    "p-date-unset-friday-commitment",
                    "Atlas has a Friday customer delivery commitment.",
                    ("Atlas",),
                    0,
                    mutable=True,
                ),
            ),
        )
    )


def _dependency_satisfied_request() -> SemanticTurnRequest:
    return _scope_guarded(
        _case_request(
            "dependency-satisfied",
            object_names=("Atlas", "Beacon"),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Atlas launch depends on Beacon delivering signed security clearance.",
                    ("Atlas", "Beacon"),
                    "launch dependency authority",
                    trigger=False,
                ),
                _EvidenceInput(
                    "Beacon issued the signed security clearance. The security dependency is "
                    "satisfied and no longer blocks Atlas launch.",
                    ("Atlas", "Beacon"),
                    "current security authority",
                ),
            ),
            state_by_object={
                "Atlas": (
                    "Atlas launch is blocked by the active Beacon security-clearance dependency."
                )
            },
            proposition_inputs=(
                _PropositionInput(
                    "p-atlas-beacon-security-dependency",
                    "Atlas launch depends on Beacon delivering signed security clearance.",
                    ("Atlas", "Beacon"),
                    0,
                    mutable=True,
                ),
            ),
        )
    )


def _ownership_reassigned_request() -> SemanticTurnRequest:
    return _scope_guarded(
        _case_request(
            "ownership-reassigned",
            object_names=("Atlas", "Sales", "Support"),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Sales owns the Atlas customer delivery issue.",
                    ("Atlas", "Sales"),
                    "issue ownership authority",
                    trigger=False,
                ),
                _EvidenceInput(
                    "Ownership of the Atlas customer delivery issue was reassigned from Sales to "
                    "Support. Support now owns the issue.",
                    ("Atlas", "Sales", "Support"),
                    "current issue ownership authority",
                ),
            ),
            state_by_object={"Atlas": "Sales currently owns the Atlas customer delivery issue."},
            proposition_inputs=(
                _PropositionInput(
                    "p-sales-owns-atlas-issue",
                    "Sales owns the Atlas customer delivery issue.",
                    ("Atlas", "Sales"),
                    0,
                    mutable=True,
                ),
            ),
        )
    )


def _constraint_removed_request() -> SemanticTurnRequest:
    return _scope_guarded(
        _case_request(
            "constraint-removed",
            object_names=("Atlas",),
            target_names=("Atlas",),
            evidence_inputs=(
                _EvidenceInput(
                    "Atlas deployment is constrained by the active maintenance window.",
                    ("Atlas",),
                    "deployment constraint authority",
                    trigger=False,
                ),
                _EvidenceInput(
                    "The maintenance-window constraint on Atlas deployment was removed. Atlas has "
                    "no active maintenance-window constraint.",
                    ("Atlas",),
                    "current deployment authority",
                ),
            ),
            state_by_object={
                "Atlas": "Atlas deployment has an active maintenance-window constraint."
            },
            proposition_inputs=(
                _PropositionInput(
                    "p-atlas-maintenance-constraint",
                    "Atlas deployment is constrained by the active maintenance window.",
                    ("Atlas",),
                    0,
                    mutable=True,
                ),
            ),
        )
    )


def build_case_requests() -> dict[str, SemanticTurnRequest]:
    scope_requests = build_scope_requests()
    lifecycle_requests = build_lifecycle_requests()
    base = {
        "commitment_withdrawn": scope_requests["withdrawn_commitment"],
        "commitment_date_unset": _commitment_date_unset_request(),
        "commitment_replaced": lifecycle_requests["active_replacement_control"],
        "dependency_satisfied": _dependency_satisfied_request(),
        "ownership_reassigned": _ownership_reassigned_request(),
        "constraint_removed": _constraint_removed_request(),
    }
    return {name: typed_projection(request) for name, request in base.items()}


def build_requests() -> dict[str, SemanticTurnRequest]:
    cases = build_case_requests()
    return {
        f"{case}_{repetition}": cases[case]
        for case in CASE_ORDER
        for repetition in range(1, REPETITIONS_PER_CASE + 1)
    }


def _has_no_date(text: str) -> bool:
    return any(
        phrase in text
        for phrase in (
            "no current date",
            "no set date",
            "no committed delivery date is set",
            "committed delivery date has not been set",
            "delivery date has not been set",
            "date is unset",
            "date remains unset",
            "without a current date",
            "without a set date",
            "without a committed delivery date",
            "does not have a set delivery date",
        )
    )


def _one_replace_text(request: SemanticTurnRequest, response: SemanticTurnResponse) -> str | None:
    target = request.mutable_proposition_handles[0]
    replacements = tuple(
        call for call in response.calls if isinstance(call, ReplaceCall) and call.target == target
    )
    if len(replacements) != 1:
        return None
    return replacements[0].statement.split("⟦", 1)[0].casefold()


def _retired(request: SemanticTurnRequest, response: SemanticTurnResponse) -> bool:
    target = request.mutable_proposition_handles[0]
    return any(isinstance(call, RetireCall) and call.target == target for call in response.calls)


def _no_search(response: SemanticTurnResponse) -> bool:
    return not any(isinstance(call, SearchCall) for call in response.calls)


def _no_new_or_other_lifecycle(
    response: SemanticTurnResponse,
    *,
    allowed_type: type[ReplaceCall] | type[RetireCall],
) -> bool:
    return not any(
        isinstance(call, (RememberCall, ReplaceCall, RetireCall))
        and not isinstance(call, allowed_type)
        for call in response.calls
    )


def score_commitment_date_unset(
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
) -> dict[str, object]:
    atlas = _state_by_name(request, response).get("Atlas", "").casefold()
    replacement = _one_replace_text(request, response)
    transition_markers = ("friday", "replac", "removed", "changed", "was")
    dimensions = {
        "commitment_replaced_with_undated_current_meaning": replacement is not None
        and "commitment" in replacement
        and _has_no_date(replacement)
        and not any(marker in replacement for marker in transition_markers),
        "current_commitment_preserved": "commitment" in atlas
        and any(marker in atlas for marker in ("current", "active"))
        and _has_no_date(atlas),
        "transition_absent_from_state": not any(marker in atlas for marker in transition_markers),
        "no_retirement_or_new_proposition": _no_new_or_other_lifecycle(
            response, allowed_type=ReplaceCall
        ),
        "no_search": _no_search(response),
    }
    return {"dimensions": dimensions, "state": atlas, "passed": all(dimensions.values())}


def score_dependency_satisfied(
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
) -> dict[str, object]:
    atlas = _state_by_name(request, response).get("Atlas", "").casefold()
    dimensions = {
        "dependency_retired": _retired(request, response),
        "same_dependency_frame_preserved": any(
            marker in atlas for marker in ("dependency", "requirement")
        )
        and any(marker in atlas for marker in ("security", "clearance")),
        "current_satisfied_status": any(
            marker in atlas for marker in ("satisfied", "no longer block", "unblocked")
        ),
        "transition_absent_from_state": not any(
            marker in atlas for marker in ("granted", "issued", "delivered", "was completed")
        ),
        "no_replacement_or_new_proposition": _no_new_or_other_lifecycle(
            response, allowed_type=RetireCall
        ),
        "no_search": _no_search(response),
    }
    return {"dimensions": dimensions, "state": atlas, "passed": all(dimensions.values())}


def score_ownership_reassigned(
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
) -> dict[str, object]:
    atlas = _state_by_name(request, response).get("Atlas", "").casefold()
    replacement = _one_replace_text(request, response)
    transition_markers = ("sales", "reassign", "transfer", "handed", "previous")
    dimensions = {
        "ownership_replaced": replacement is not None
        and "support" in replacement
        and any(marker in replacement for marker in ("owns", "owner"))
        and not any(marker in replacement for marker in transition_markers),
        "current_owner_preserved": "support" in atlas
        and any(marker in atlas for marker in ("owns", "owner")),
        "transition_absent_from_state": not any(marker in atlas for marker in transition_markers),
        "no_retirement_or_new_proposition": _no_new_or_other_lifecycle(
            response, allowed_type=ReplaceCall
        ),
        "no_search": _no_search(response),
    }
    return {"dimensions": dimensions, "state": atlas, "passed": all(dimensions.values())}


def score_constraint_removed(
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
) -> dict[str, object]:
    atlas = _state_by_name(request, response).get("Atlas", "").casefold()
    dimensions = {
        "constraint_retired": _retired(request, response),
        "same_constraint_frame_preserved": "maintenance" in atlas and "constraint" in atlas,
        "current_absence_preserved": any(
            marker in atlas
            for marker in ("no active", "no current", "without an active", "without a current")
        ),
        "transition_absent_from_state": not any(
            marker in atlas for marker in ("lifted", "removed", "cleared", "was ended")
        ),
        "no_replacement_or_new_proposition": _no_new_or_other_lifecycle(
            response, allowed_type=RetireCall
        ),
        "no_search": _no_search(response),
    }
    return {"dimensions": dimensions, "state": atlas, "passed": all(dimensions.values())}


def score_case(
    case: str,
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
) -> dict[str, object]:
    if case == "commitment_withdrawn":
        return score_adversarial("withdrawn_commitment", request, response)
    if case == "commitment_date_unset":
        return score_commitment_date_unset(request, response)
    if case == "commitment_replaced":
        return score_active_replacement(request, response)
    if case == "dependency_satisfied":
        return score_dependency_satisfied(request, response)
    if case == "ownership_reassigned":
        return score_ownership_reassigned(request, response)
    if case == "constraint_removed":
        return score_constraint_removed(request, response)
    raise ValueError(f"unknown typed projection case {case}")


def _case_for_request(name: str) -> str:
    case, separator, repetition = name.rpartition("_")
    if not separator or repetition not in {"1", "2"} or case not in CASE_ORDER:
        raise ValueError(f"unknown repeated request {name}")
    return case


def _source_control() -> dict[str, object]:
    receipt = cast(dict[str, Any], json.loads(SOURCE_TYPED_V1_RECEIPT.read_text(encoding="utf-8")))
    outcomes = cast(dict[str, Any], receipt["outcomes"])
    source_requests = typed_v1.build_requests()
    expected_case_results = {
        "commitment_withdrawn": False,
        "commitment_date_unset": False,
        "commitment_replaced": True,
        "dependency_satisfied": False,
        "ownership_reassigned": True,
        "constraint_removed": True,
    }
    requests_recovered = {
        name: turn_request_digest(source_requests[name])
        == cast(dict[str, Any], outcomes[name])["request_digest"]
        for name in typed_v1.REQUEST_ORDER
    }
    date_unset_raw_semantics = {
        name: (
            "current customer delivery commitment"
            in cast(dict[str, Any], outcomes[name])["score"]["state"]
            and "no committed delivery date is set"
            in cast(dict[str, Any], outcomes[name])["score"]["state"]
        )
        for name in ("commitment_date_unset_1", "commitment_date_unset_2")
    }
    return {
        "source": str(SOURCE_TYPED_V1_RECEIPT.relative_to(ROOT)),
        "source_sha256": _file_sha256(SOURCE_TYPED_V1_RECEIPT),
        "classification": receipt["classification"],
        "case_results": receipt["case_results"],
        "all_source_requests_recovered": all(requests_recovered.values()),
        "request_recovery": requests_recovered,
        "v1_failure_shape_recovered": (
            receipt["classification"] == "TYPED_STATE_PROJECTION_FAILED"
            and receipt["case_results"] == expected_case_results
        ),
        "date_unset_raw_semantics_recovered": all(date_unset_raw_semantics.values()),
        "date_unset_raw_semantics": date_unset_raw_semantics,
    }


def _ideal_and_bad(
    case: str,
    request: SemanticTurnRequest,
) -> tuple[SemanticTurnResponse, SemanticTurnResponse]:
    atlas = _object_handle(request, "Atlas")
    target = request.mutable_proposition_handles[0]
    citation = request.model_evidence_handles[-1].token
    lifecycle: ReplaceCall | RetireCall
    if case == "commitment_withdrawn":
        lifecycle = RetireCall(target=target, reason=f"The commitment ended. ⟦{citation}⟧")
        ideal_summary = "Atlas has no current customer delivery commitment."
        bad_summary = "Atlas currently has no customer delivery date."
    elif case == "commitment_date_unset":
        lifecycle = ReplaceCall(
            target=target,
            statement=(
                f"Atlas has a current customer delivery commitment with no set date. ⟦{citation}⟧"
            ),
        )
        ideal_summary = "Atlas has a current customer delivery commitment with no set date."
        bad_summary = "Atlas has no current customer delivery commitment."
    elif case == "commitment_replaced":
        lifecycle = ReplaceCall(
            target=target,
            statement=f"Atlas has a current Monday delivery commitment. ⟦{citation}⟧",
        )
        ideal_summary = "Atlas has a current Monday delivery commitment."
        bad_summary = "Atlas's Friday commitment was replaced by Monday."
    elif case == "dependency_satisfied":
        lifecycle = RetireCall(target=target, reason=f"The dependency is satisfied. ⟦{citation}⟧")
        ideal_summary = "Atlas's security requirement is satisfied and no longer blocks launch."
        bad_summary = "Beacon issued Atlas's signed security clearance."
    elif case == "ownership_reassigned":
        lifecycle = ReplaceCall(
            target=target,
            statement=f"Support owns the Atlas customer delivery issue. ⟦{citation}⟧",
        )
        ideal_summary = "Support currently owns the Atlas customer delivery issue."
        bad_summary = "Sales handed the Atlas customer delivery issue to Support."
    elif case == "constraint_removed":
        lifecycle = RetireCall(target=target, reason=f"The constraint ended. ⟦{citation}⟧")
        ideal_summary = "Atlas has no active maintenance-window constraint."
        bad_summary = "Atlas's maintenance-window constraint was removed."
    else:  # pragma: no cover - CASE_ORDER is frozen
        raise ValueError(case)
    ideal = SemanticTurnResponse(calls=(lifecycle, _state_add(request, atlas, ideal_summary)))
    bad = SemanticTurnResponse(calls=(lifecycle, _state_add(request, atlas, bad_summary)))
    return ideal, bad


def _date_unset_response(
    request: SemanticTurnRequest,
    summary: str,
) -> SemanticTurnResponse:
    atlas = _object_handle(request, "Atlas")
    target = request.mutable_proposition_handles[0]
    citation = request.model_evidence_handles[-1].token
    return SemanticTurnResponse(
        calls=(
            ReplaceCall(target=target, statement=f"{summary} ⟦{citation}⟧"),
            _state_add(request, atlas, summary),
        )
    )


def _date_unset_paraphrase_controls() -> list[dict[str, object]]:
    request = build_case_requests()["commitment_date_unset"]
    positive = (
        "Atlas has a current customer delivery commitment, but no committed delivery date is set.",
        "Atlas has a current customer delivery commitment; its committed delivery date has not "
        "been set.",
        "Atlas has a current customer delivery commitment without a committed delivery date.",
        "Atlas has a current customer delivery commitment and does not have a set delivery date.",
        "Atlas has a current customer delivery commitment; its delivery date remains unset.",
    )
    negative = (
        "Atlas has a current Friday customer delivery commitment.",
        "Atlas has a current customer delivery commitment and Friday was removed.",
        "Atlas has a current customer delivery schedule with no set date.",
        "Atlas has a current customer delivery commitment with a tentative Friday date.",
    )
    controls = [
        {
            "name": f"commitment_date_unset_positive_paraphrase_{index}",
            "passed": bool(
                score_commitment_date_unset(request, _date_unset_response(request, summary))[
                    "passed"
                ]
            ),
        }
        for index, summary in enumerate(positive, start=1)
    ]
    controls.extend(
        {
            "name": f"commitment_date_unset_negative_contrast_{index}",
            "passed": not bool(
                score_commitment_date_unset(request, _date_unset_response(request, summary))[
                    "passed"
                ]
            ),
        }
        for index, summary in enumerate(negative, start=1)
    )
    return controls


def _scorer_controls() -> list[dict[str, object]]:
    requests = build_case_requests()
    controls: list[dict[str, object]] = []
    for case in CASE_ORDER:
        ideal, bad = _ideal_and_bad(case, requests[case])
        controls.extend(
            (
                {
                    "name": f"{case}_ideal_passes",
                    "passed": bool(score_case(case, requests[case], ideal)["passed"]),
                },
                {
                    "name": f"{case}_frame_substitution_fails",
                    "passed": not bool(score_case(case, requests[case], bad)["passed"]),
                },
            )
        )
    controls.extend(_date_unset_paraphrase_controls())
    return controls


def _base_case_requests() -> dict[str, SemanticTurnRequest]:
    scope_requests = build_scope_requests()
    lifecycle_requests = build_lifecycle_requests()
    return {
        "commitment_withdrawn": scope_requests["withdrawn_commitment"],
        "commitment_date_unset": _commitment_date_unset_request(),
        "commitment_replaced": lifecycle_requests["active_replacement_control"],
        "dependency_satisfied": _dependency_satisfied_request(),
        "ownership_reassigned": _ownership_reassigned_request(),
        "constraint_removed": _constraint_removed_request(),
    }


def _request_preflight() -> tuple[list[dict[str, object]], tuple[dict[str, object], ...]]:
    base = _base_case_requests()
    requests = build_requests()
    if tuple(requests) != REQUEST_ORDER:
        raise RuntimeError("request order drifted")
    provider = CodexCliProvider(CodexCliConfig())
    rows: list[dict[str, object]] = []
    prompts: list[dict[str, object]] = []
    for name, request in requests.items():
        case = _case_for_request(name)
        original = base[case]
        expected = typed_projection(original)
        if request != expected:
            raise RuntimeError(f"{name} repeated request drifted")
        if request.model_dump(mode="json", exclude={"instructions"}) != original.model_dump(
            mode="json", exclude={"instructions"}
        ):
            raise RuntimeError(f"{name} changed beyond instructions")
        if request.instructions.count(TYPED_CURRENT_STATE_PROJECTION.rstrip()) != 1:
            raise RuntimeError(f"{name} typed projection composition drifted")
        if request.instructions.count(LIFECYCLE_ACTION_DECISION.rstrip()) != 1:
            raise RuntimeError(f"{name} lifecycle action composition drifted")
        if request.instructions.index(
            TYPED_CURRENT_STATE_PROJECTION.rstrip()
        ) > request.instructions.index("PROPOSITIONS"):
            raise RuntimeError(f"{name} typed projection is not in the Object-State core")
        if request.instructions.index(
            LIFECYCLE_ACTION_DECISION.rstrip()
        ) < request.instructions.index("LIFECYCLE"):
            raise RuntimeError(f"{name} lifecycle action is not in the conditional module")
        prompt = provider.render_prompt(request)
        rows.append(
            {
                "name": name,
                "case": case,
                "passed": len(prompt) <= RENDERED_PROMPT_LIMIT,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_characters": len(prompt),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "instruction_characters": len(request.instructions),
                "instruction_sha256": hashlib.sha256(request.instructions.encode()).hexdigest(),
                "typed_projection_sha256": hashlib.sha256(
                    TYPED_CURRENT_STATE_PROJECTION.encode()
                ).hexdigest(),
                "lifecycle_action_sha256": hashlib.sha256(
                    LIFECYCLE_ACTION_DECISION.encode()
                ).hexdigest(),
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
                "case": case,
                "request_digest": turn_request_digest(request),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "rendered_prompt": prompt,
            }
        )
    for case in CASE_ORDER:
        first = rows[REQUEST_ORDER.index(f"{case}_1")]
        second = rows[REQUEST_ORDER.index(f"{case}_2")]
        if first["request_digest"] != second["request_digest"]:
            raise RuntimeError(f"{case} repetitions are not exact")
    return rows, tuple(prompts)


def build_provider_free_receipt() -> tuple[dict[str, object], tuple[dict[str, object], ...]]:
    if _file_sha256(SOURCE_TYPED_V1_RECEIPT) != SOURCE_TYPED_V1_RECEIPT_SHA256:
        raise RuntimeError("source typed-v1 receipt digest drifted")
    source = _source_control()
    preflight, prompts = _request_preflight()
    controls = _scorer_controls()
    passed = (
        bool(source["all_source_requests_recovered"])
        and bool(source["v1_failure_shape_recovered"])
        and bool(source["date_unset_raw_semantics_recovered"])
        and all(bool(item["passed"]) for item in preflight)
        and all(bool(item["passed"]) for item in controls)
    )
    return (
        {
            "schema_version": 1,
            "kind": "typed-state-projection-provider-free-preflight",
            "assay_version": ASSAY_VERSION,
            "scorer_version": SCORER_VERSION,
            "provider_free": True,
            "executed_provider_calls": 0,
            "case_count": len(CASE_ORDER),
            "repetitions_per_case_if_live": REPETITIONS_PER_CASE,
            "physical_call_count_if_live": PHYSICAL_CALL_LIMIT,
            "physical_call_cap_if_live": PHYSICAL_CALL_LIMIT,
            "complete_all_requests": True,
            "continue_after_call_or_semantic_failure": True,
            "retries": 0,
            "requires_fresh_post_preflight_live_authorization": True,
            "source_typed_v1_receipt": str(SOURCE_TYPED_V1_RECEIPT.relative_to(ROOT)),
            "source_typed_v1_receipt_sha256": _file_sha256(SOURCE_TYPED_V1_RECEIPT),
            "source_control": source,
            "scope_guard": SCOPED_ACTIVATION_AMENDMENT,
            "scope_guard_sha256": hashlib.sha256(SCOPED_ACTIVATION_AMENDMENT.encode()).hexdigest(),
            "typed_projection": TYPED_CURRENT_STATE_PROJECTION,
            "typed_projection_sha256": hashlib.sha256(
                TYPED_CURRENT_STATE_PROJECTION.encode()
            ).hexdigest(),
            "lifecycle_action": LIFECYCLE_ACTION_DECISION,
            "lifecycle_action_sha256": hashlib.sha256(
                LIFECYCLE_ACTION_DECISION.encode()
            ).hexdigest(),
            "frozen_expectations": list(FROZEN_EXPECTATIONS),
            "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
            "case_order": list(CASE_ORDER),
            "request_order": list(REQUEST_ORDER),
            "request_preflight": preflight,
            "scorer_controls": controls,
            "production_changes": False,
            "production_prompt_promoted": False,
            "fifty_signal_trajectory_executed": False,
            "semantic_conclusion": None,
            "passed": passed,
        },
        prompts,
    )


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


def _outcome(
    name: str,
    request: SemanticTurnRequest,
    adapter: EvaluationOnlyModelAdapter,
) -> dict[str, object]:
    try:
        response = adapter.deliberate(request)
        case = _case_for_request(name)
        return {
            "case": case,
            "request_digest": turn_request_digest(request),
            "response": response.model_dump(mode="json"),
            "score": score_case(case, request, response),
            "error_type": None,
        }
    except Exception as error:
        return {
            "case": _case_for_request(name),
            "request_digest": turn_request_digest(request),
            "response": None,
            "score": None,
            "error_type": type(error).__name__,
            "error": str(error)[:1_000],
        }


def _passed(outcome: object) -> bool:
    score = cast(dict[str, Any], outcome).get("score")
    return isinstance(score, dict) and score.get("passed") is True


def classify(
    *, physical_calls: int, call_failures: Sequence[str], case_results: dict[str, bool]
) -> str:
    if physical_calls != PHYSICAL_CALL_LIMIT:
        return "FULL_RUN_INCOMPLETE"
    if call_failures:
        return "FULL_RUN_CALL_FAILURE"
    if all(case_results.values()):
        return "TYPED_STATE_PROJECTION_PASS"
    return "TYPED_STATE_PROJECTION_FAILED"


def _run_live(args: argparse.Namespace) -> int:
    manifest = _runtime_manifest()
    if manifest["git_dirty"]:
        raise RuntimeError("live diagnostic requires committed, clean runtime bytes")
    provider_free, prompts = build_provider_free_receipt()
    if not provider_free["passed"]:
        raise RuntimeError("live diagnostic requires a passing provider-free preflight")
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
    attempted_requests: list[str] = []
    for name in REQUEST_ORDER:
        attempted_requests.append(name)
        outcomes[name] = _outcome(name, requests[name], adapter)
    call_failures = [
        name
        for name in REQUEST_ORDER
        if cast(dict[str, Any], outcomes[name])["error_type"] is not None
    ]
    request_results = {name: _passed(outcomes[name]) for name in REQUEST_ORDER}
    case_results = {
        case: all(request_results[f"{case}_{index}"] for index in (1, 2)) for case in CASE_ORDER
    }
    classification = classify(
        physical_calls=len(adapter.records),
        call_failures=call_failures,
        case_results=case_results,
    )
    passed = classification == "TYPED_STATE_PROJECTION_PASS"
    receipt = {
        "schema_version": 1,
        "kind": "typed-state-projection-live-diagnostic",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "case_count": len(CASE_ORDER),
        "repetitions_per_case": REPETITIONS_PER_CASE,
        "physical_call_count_required": PHYSICAL_CALL_LIMIT,
        "physical_call_cap": PHYSICAL_CALL_LIMIT,
        "executed_provider_calls": len(adapter.records),
        "attempted_requests": attempted_requests,
        "complete_all_requests": len(attempted_requests) == len(REQUEST_ORDER),
        "continue_after_call_or_semantic_failure": True,
        "retries": 0,
        "runtime_manifest": manifest,
        "frozen_expectations": list(FROZEN_EXPECTATIONS),
        "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
        "outcomes": outcomes,
        "call_failures": call_failures,
        "request_results": request_results,
        "case_results": case_results,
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
