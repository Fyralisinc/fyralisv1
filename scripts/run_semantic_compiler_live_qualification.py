#!/usr/bin/env python3
"""Qualify the frozen semantic compiler cases with zero-call and bounded live gates."""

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
from typing import Any, Literal, cast

from fyralis.evaluation import EvaluationCallRecord, EvaluationOnlyModelAdapter
from fyralis.evaluation.strict_schema import strict_schema_errors
from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import CodexCliProviderError, _strict_output_schema
from fyralis.retrieval import (
    BootstrapMode,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    ReconciliationCoverage,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    AbstainCall,
    NoChangeCall,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ObjectLocalStateRevisionSupportMode,
    RunCapability,
    RunMode,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryRevision,
    StateEntrySupport,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.payload import digest, turn_request_digest
from fyralis.semantic_loop.prompts import trusted_instructions

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK_ROOT = ROOT / "benchmarks" / "semantic_compiler_v5"
BASE_BENCHMARK_ROOT = ROOT / "benchmarks" / "semantic_compiler_v4"
ASSAY_VERSION = "semantic-compiler-live-v6"
SCORER_VERSION = "semantic-compiler-current-world-score-v6"
REPETITIONS = 2
CASE_COUNT = 24
PHYSICAL_CALL_CAP = CASE_COUNT * REPETITIONS
RENDERED_PROMPT_LIMIT = 80_000
FROZEN_AT = datetime(2026, 8, 25, 12, tzinfo=UTC)

_RUNTIME_FILES = (
    "benchmarks/semantic_compiler_v4/cases.jsonl",
    "benchmarks/semantic_compiler_v4/manifest.json",
    "benchmarks/semantic_compiler_v5/README.md",
    "benchmarks/semantic_compiler_v5/extension-cases.jsonl",
    "benchmarks/semantic_compiler_v5/manifest.json",
    "scripts/run_semantic_compiler_live_qualification.py",
    "src/fyralis/evaluation/strict_schema.py",
    "src/fyralis/evaluation/model_adapter.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/retrieval/types.py",
    "src/fyralis/semantic_loop/object_states.py",
    "src/fyralis/semantic_loop/payload.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/tools.py",
    "src/fyralis/semantic_loop/types.py",
)

_CANONICAL_NAMES = {
    "arbor": "Arbor",
    "cedar": "Cedar",
    "customer_success": "Customer Success",
    "executive_council": "Executive Council",
    "finance": "Finance",
    "harbor": "Harbor",
    "harbor_error_rate": "Harbor Error Rate",
    "legal": "Legal",
    "px4": "PX-4",
    "quill": "Quill",
}

_OBJECT_KINDS = {
    "customer_success": "organization",
    "executive_council": "organization",
    "finance": "organization",
    "harbor_error_rate": "metric",
    "legal": "organization",
    "px4": "requirement",
}


@dataclass(frozen=True)
class CaseFixture:
    case: dict[str, Any]
    request: SemanticTurnRequest
    owner_by_handle: dict[RunHandle, str]
    entry_by_token: dict[str, tuple[str, str]]
    trigger_handle: RunHandle


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")


def _normalized(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def load_frozen_cases() -> tuple[dict[str, Any], ...]:
    manifest = json.loads((BENCHMARK_ROOT / "manifest.json").read_text(encoding="utf-8"))
    base_manifest_path = BASE_BENCHMARK_ROOT / "manifest.json"
    base_cases_path = BASE_BENCHMARK_ROOT / "cases.jsonl"
    extension_path = BENCHMARK_ROOT / "extension-cases.jsonl"
    if manifest.get("benchmark_version") != "semantic-compiler-v5":
        raise RuntimeError("semantic compiler benchmark version drifted")
    if manifest.get("base_benchmark_version") != "semantic-compiler-v4":
        raise RuntimeError("semantic compiler base benchmark version drifted")
    expected_files = cast(dict[str, str], manifest.get("files", {}))
    actual_files = {
        "README.md": _file_sha256(BENCHMARK_ROOT / "README.md"),
        "base_manifest.json": _file_sha256(base_manifest_path),
        "base_cases.jsonl": _file_sha256(base_cases_path),
        "extension-cases.jsonl": _file_sha256(extension_path),
    }
    if expected_files != actual_files:
        raise RuntimeError("semantic compiler cases do not match their frozen manifest")
    base_manifest = json.loads(base_manifest_path.read_text(encoding="utf-8"))
    if (
        base_manifest.get("benchmark_version") != "semantic-compiler-v4"
        or base_manifest.get("files", {}).get("cases.jsonl") != actual_files["base_cases.jsonl"]
    ):
        raise RuntimeError("semantic compiler v4 base benchmark drifted")
    base_cases = tuple(
        json.loads(line) for line in base_cases_path.read_text(encoding="utf-8").splitlines()
    )
    extension_cases = tuple(
        json.loads(line) for line in extension_path.read_text(encoding="utf-8").splitlines()
    )
    if len(base_cases) != manifest.get("base_case_count") or len(extension_cases) != manifest.get(
        "extension_case_count"
    ):
        raise RuntimeError("semantic compiler base or extension case count drifted")
    cases = (*base_cases, *extension_cases)
    if len(cases) != CASE_COUNT:
        raise RuntimeError(f"expected {CASE_COUNT} frozen semantic compiler cases")
    if len({case["case_id"] for case in cases}) != len(cases):
        raise RuntimeError("semantic compiler case IDs must be unique")
    return cases


def _ordered_object_tokens(case: dict[str, Any]) -> tuple[str, ...]:
    tokens = list(cast(list[str], case["bound_objects"]))
    for state in cast(list[dict[str, Any]], case["current_state"]):
        tokens.append(cast(str, state["owner"]))
        tokens.extend(cast(list[str], state.get("referenced_objects", [])))
    return tuple(dict.fromkeys(tokens))


def _source_role(case_id: str) -> str:
    return {
        "SC07_INDEPENDENT_SUPPORT": "independent operational monitor",
        "SC08_SAME_SOURCE_DUPLICATE": "same-source operational export",
        "SC12_STALE_NON_REGRESSION": "delayed historical archive",
        "SC13_RESTRICTED_OPTIONAL_SUPPORT": "restricted independent audit",
    }.get(case_id, "current authoritative operational report")


def build_case_fixture(case: dict[str, Any]) -> CaseFixture:
    case_id = cast(str, case["case_id"])
    case_slug = _slug(case_id)
    object_tokens = _ordered_object_tokens(case)
    objects = {
        token: _handle(HandleKind.OBJECT, f"o-{case_slug}-{_slug(token)}")
        for token in object_tokens
    }
    owner_by_handle = {handle: token for token, handle in objects.items()}
    object_records = tuple(
        ContextObject(
            handle=objects[token],
            kind=_OBJECT_KINDS.get(token, "project"),
            canonical_name=_CANONICAL_NAMES.get(token, token.replace("_", " ").title()),
            aliases=("PX4",) if token == "px4" else (),
        )
        for token in object_tokens
    )

    trigger_handle = _handle(HandleKind.EVIDENCE, f"e-{case_slug}-trigger")
    trigger_source_key = "shared-export" if case_id == "SC08_SAME_SOURCE_DUPLICATE" else "trigger"
    source_handles: dict[str, RunHandle] = {}

    def source_handle(key: str) -> RunHandle:
        if key not in source_handles:
            source_handles[key] = _handle(
                HandleKind.SOURCE_INSTANCE,
                f"s-{case_slug}-{_slug(key)}",
            )
        return source_handles[key]

    current_state = cast(list[dict[str, Any]], case["current_state"])
    evidence_records: list[ContextEvidence] = []
    entries_by_owner: dict[str, list[ObjectLocalStateEntryContext]] = {}
    scope_by_owner: dict[str, Literal["direct", "referenced_close_only"]] = {}
    entry_by_token: dict[str, tuple[str, str]] = {}
    for index, state in enumerate(current_state, start=1):
        owner = cast(str, state["owner"])
        dimension = cast(str, state["dimension"])
        entry_token = f"entry-{case_slug}-{index}"
        entry_by_token[entry_token] = (owner, dimension)
        prior_handle = _handle(HandleKind.EVIDENCE, f"e-{case_slug}-prior-{index}")
        prior_source_key = (
            trigger_source_key if case_id == "SC08_SAME_SOURCE_DUPLICATE" else f"prior-{index}"
        )
        prior_time = FROZEN_AT - timedelta(days=1 if case_id == "SC12_STALE_NON_REGRESSION" else 2)
        evidence_records.append(
            ContextEvidence(
                handle=prior_handle,
                content=cast(str, state["statement"]),
                source_handle=source_handle(prior_source_key),
                source_locator=f"benchmark://semantic-compiler/{case_id}/prior/{index}",
                signal_type="current_state_basis",
                recorded_at=prior_time,
                source_created_at=prior_time,
                source_updated_at=prior_time,
                source_item_key=f"state-{index}",
                revision_key="1",
                bound_object_handles=(objects[owner],),
            )
        )
        write_scope: Literal["direct", "referenced_close_only"] = (
            "referenced_close_only" if state.get("referenced_objects") else "direct"
        )
        previous_scope = scope_by_owner.setdefault(owner, write_scope)
        if previous_scope != write_scope:
            raise RuntimeError(f"mixed write scopes for benchmark owner {owner}")
        entries_by_owner.setdefault(owner, []).append(
            ObjectLocalStateEntryContext(
                entry=ObjectLocalStateEntryHandle(token=entry_token),
                dimension=dimension,
                lifecycle=ObjectLocalStateLifecycle(
                    cast(str, state.get("lifecycle_mode", "continuous"))
                ),
                statement=cast(str, state["statement"]),
                entry_version_id=f"state-version-{case_slug}-{index}",
                effective_at=prior_time,
                support_evidence_count=1,
                supporting_evidence_handles=(prior_handle,),
            )
        )
    state_contexts = [
        ObjectLocalStateContext(
            object_handle=objects[owner],
            write_scope=scope_by_owner[owner],
            entries=tuple(entries),
        )
        for owner, entries in entries_by_owner.items()
    ]

    trigger_source_created_at = (
        FROZEN_AT - timedelta(days=45) if case_id == "SC12_STALE_NON_REGRESSION" else FROZEN_AT
    )
    evidence_records.append(
        ContextEvidence(
            handle=trigger_handle,
            content=cast(str, case["evidence"]),
            source_handle=source_handle(trigger_source_key),
            source_locator=f"benchmark://semantic-compiler/{case_id}/trigger",
            signal_type=(
                "restricted_audit"
                if case_id == "SC13_RESTRICTED_OPTIONAL_SUPPORT"
                else "benchmark_trigger"
            ),
            recorded_at=FROZEN_AT,
            source_created_at=trigger_source_created_at,
            source_updated_at=trigger_source_created_at,
            source_item_key="trigger",
            revision_key="2" if case_id == "SC08_SAME_SOURCE_DUPLICATE" else "1",
            quality_flags=("late_arrival",) if case_id == "SC12_STALE_NON_REGRESSION" else (),
            bound_object_handles=tuple(
                objects[token] for token in cast(list[str], case["bound_objects"])
            ),
        )
    )

    source_records = tuple(
        ContextSource(
            handle=handle,
            source_type="synthetic benchmark fixture",
            semantic_role=(
                _source_role(case_id)
                if key in {trigger_source_key, "trigger"}
                else "prior State establishing source"
            ),
            authority_notes=(
                "Visible only in the restricted audit scope and authoritative as "
                "independent corroboration."
                if case_id == "SC13_RESTRICTED_OPTIONAL_SUPPORT" and key == trigger_source_key
                else "Authoritative for the bounded frozen semantic compiler case."
            ),
            freshness_notes=(
                "The source event predates the current State and arrived late."
                if case_id == "SC12_STALE_NON_REGRESSION" and key == trigger_source_key
                else "Current at the frozen evaluation time."
            ),
            descriptor_version=1,
        )
        for key, handle in source_handles.items()
    )
    access_scope_digest = "1" * 64 if case_id == "SC13_RESTRICTED_OPTIONAL_SUPPORT" else "0" * 64
    consumed_characters = sum(len(item.content) for item in evidence_records)
    context = ContextBundle(
        tenant_id=TenantId("semantic-compiler-live-v6"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=RetrievalSnapshot(
            scope_id=RunId(f"semantic-compiler-{case_slug}"),
            frozen_at=FROZEN_AT,
            evidence_cutoff_sequence=len(evidence_records),
            semantic_cutoff_version=0,
            object_cutoff_version=len(object_records),
            binding_cutoff_sequence=len(evidence_records),
            access_policy_version=1,
            access_scope_digest=access_scope_digest,
        ),
        trigger=ContextTrigger(
            mode=BootstrapMode.ASSIMILATION,
            evidence_handles=(trigger_handle,),
        ),
        resolved_objects=object_records,
        source_context=source_records,
        current_propositions=(),
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        evidence_candidates=(),
        visible_evidence=tuple(evidence_records),
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No unsettled reconciliation is visible."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=tuple(source_handles.values()),
            evidence_cutoff_sequence=len(evidence_records),
            semantic_cutoff_version=0,
            object_cutoff_version=len(object_records),
            binding_cutoff_sequence=len(evidence_records),
            access_policy_version=1,
            access_scope_digest=access_scope_digest,
        ),
        budget_report=BudgetReport(
            max_results=20,
            max_characters=20_000,
            consumed_results=len(evidence_records),
            consumed_characters=consumed_characters,
        ),
        why_retrieved=(),
    )
    allowed_tools = (
        SemanticToolName.UPDATE_OBJECT_STATE,
        SemanticToolName.NO_CHANGE,
        SemanticToolName.ABSTAIN,
    )
    target_tokens = tuple(
        dict.fromkeys(
            [
                *cast(list[str], case["bound_objects"]),
                *(cast(str, state["owner"]) for state in current_state),
            ]
        )
    )
    request = SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        instructions=trusted_instructions(
            RunMode.ASSIMILATE,
            allowed_tools=allowed_tools,
            state_only=True,
        ),
        context=context,
        model_evidence_handles=tuple(item.handle for item in evidence_records),
        allowed_tools=allowed_tools,
        object_local_states=tuple(state_contexts),
        object_state_target_handles=tuple(objects[token] for token in target_tokens),
        remaining_search_rounds=0,
    )
    return CaseFixture(
        case=case,
        request=request,
        owner_by_handle=owner_by_handle,
        entry_by_token=entry_by_token,
        trigger_handle=trigger_handle,
    )


def build_case_fixtures() -> tuple[CaseFixture, ...]:
    return tuple(build_case_fixture(case) for case in load_frozen_cases())


def _ideal_response(fixture: CaseFixture) -> SemanticTurnResponse:
    expected = cast(list[dict[str, Any]], fixture.case["expected_actions"])
    if expected == [{"action": "NO_CHANGE"}]:
        return SemanticTurnResponse(
            calls=(NoChangeCall(reason="The frozen current State does not change."),)
        )
    calls: list[UpdateObjectStateCall] = []

    def entry_handle(owner: str, item: dict[str, Any]) -> ObjectLocalStateEntryHandle:
        token = next(
            token
            for token, value in fixture.entry_by_token.items()
            if value == (owner, cast(str, item["dimension"]))
        )
        return ObjectLocalStateEntryHandle(token=token)

    for owner in dict.fromkeys(cast(str, item["owner"]) for item in expected):
        owned = [item for item in expected if item["owner"] == owner]
        owner_handle = next(
            handle for handle, token in fixture.owner_by_handle.items() if token == owner
        )

        calls.append(
            UpdateObjectStateCall(
                object=owner_handle,
                add=tuple(
                    StateEntryAdd(

                        dimension=cast(str, item["dimension"]),
                        statement=(
                            cast(str, item["ideal_statement"])
                            if "ideal_statement" in item
                            else (
                                f"{_CANONICAL_NAMES.get(owner, owner)} has the current "
                                f"{item['dimension']}: "
                                + "; ".join(
                                    cast(list[str], group)[0]
                                    for group in cast(
                                        dict[str, Any], item.get("identity", {})
                                    ).get("meaning_all", [])
                                )
                                + "."
                            )
                        ),
                        basis_evidence_handles=(fixture.trigger_handle,),
                    )
                    for item in owned
                    if item["action"] == "ADD"
                ),
                revise=tuple(
                    StateEntryRevision(
                        entry=entry_handle(owner, item),
                        support_mode=ObjectLocalStateRevisionSupportMode(
                            cast(str, item.get("support_mode", "replace"))
                        ),
                        statement=(
                            cast(str, item["ideal_statement"])
                            if "ideal_statement" in item
                            else (
                                f"{_CANONICAL_NAMES.get(owner, owner)} has the revised "
                                f"{item['dimension']} described by the trigger Evidence."
                            )
                        ),
                        basis_evidence_handles=(fixture.trigger_handle,),
                    )
                    for item in owned
                    if item["action"] == "REVISE"
                ),
                close=tuple(
                    StateEntryClosure(
                        entry=entry_handle(owner, item),
                        disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                        reason=f"{item['dimension']} is resolved by the trigger Evidence.",
                        basis_evidence_handles=(fixture.trigger_handle,),
                    )
                    for item in owned
                    if item["action"] == "CLOSE"
                ),
                support=tuple(
                    StateEntrySupport(
                        entry=entry_handle(owner, item),
                        evidence_handle=fixture.trigger_handle,
                        reason="The trigger corroborates the complete unchanged scoped answer.",
                    )
                    for item in owned
                    if item["action"] == "SUPPORT"
                ),
            )
        )
    return SemanticTurnResponse(calls=tuple(calls))


def _transport_payload(response: SemanticTurnResponse) -> dict[str, object]:
    """Encode the exact opaque-handle JSON shape consumed by the Codex transport parser."""

    calls: list[dict[str, object]] = []
    for call in response.calls:
        if isinstance(call, UpdateObjectStateCall):
            calls.append(
                {
                    "tool": call.tool,
                    "object": call.object.token,
                    "add": [
                        {
                            "dimension": item.dimension,

                            "epistemic_form": item.epistemic_form.value,
                            "statement": item.statement,
                            "basis_evidence_handles": [
                                handle.token for handle in item.basis_evidence_handles
                            ],
                        }
                        for item in call.add
                    ],
                    "revise": [
                        {
                            "entry": item.entry.token,
                            "support_mode": item.support_mode.value,
                            "epistemic_form": item.epistemic_form.value,
                            "statement": item.statement,
                            "basis_evidence_handles": [
                                handle.token for handle in item.basis_evidence_handles
                            ],
                        }
                        for item in call.revise
                    ],
                    "close": [
                        {
                            "entry": item.entry.token,
                            "disposition": item.disposition.value,
                            "reason": item.reason,
                            "basis_evidence_handles": [
                                handle.token for handle in item.basis_evidence_handles
                            ],
                        }
                        for item in call.close
                    ],
                    "support": [
                        {
                            "entry": item.entry.token,
                            "evidence_handle": item.evidence_handle.token,
                            "reason": item.reason,
                        }
                        for item in call.support
                    ],
                    "keep": [
                        {"entry": item.entry.token, "reason": item.reason}
                        for item in call.keep
                    ],
                }
            )
        elif isinstance(call, (NoChangeCall, AbstainCall)):
            calls.append({"tool": call.tool, "reason": call.reason})
        else:  # pragma: no cover - this frozen assay issues only State finalization tools
            raise TypeError(f"unsupported semantic compiler transport call {call.tool!r}")
    return {"calls": calls}


def _round_trip_ideal_response(
    fixture: CaseFixture,
) -> tuple[SemanticTurnResponse, dict[str, object], dict[str, object]]:
    ideal = _ideal_response(fixture)
    wire = _transport_payload(ideal)
    schema = _strict_output_schema(fixture.request)
    errors = strict_schema_errors(wire, schema)
    if errors:
        raise RuntimeError(
            "ideal response is unreachable through strict schema: " + "; ".join(errors)
        )

    def runner(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout: float,
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        response_path = Path(command[command.index("--output-last-message") + 1])
        response_path.write_text(json.dumps(wire), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    return provider.deliberate(fixture.request), wire, schema


def score_case(fixture: CaseFixture, response: SemanticTurnResponse) -> dict[str, object]:
    expected_actions = cast(list[dict[str, Any]], fixture.case["expected_actions"])
    expects_no_change = expected_actions == [{"action": "NO_CHANGE"}]
    if expects_no_change:
        passed = len(response.calls) == 1 and isinstance(response.calls[0], NoChangeCall)
        return {
            "passed": passed,
            "expected": expected_actions,
            "observed": [call.model_dump(mode="json") for call in response.calls],
            "dimensions": {
                "only_no_change": passed,
                "no_extra_calls": len(response.calls) == 1,
            },
        }

    update_calls = [call for call in response.calls if isinstance(call, UpdateObjectStateCall)]
    only_updates = len(update_calls) == len(response.calls)
    owners = [
        fixture.owner_by_handle.get(call.object, f"unknown:{call.object.token}")
        for call in update_calls
    ]
    one_call_per_owner = len(owners) == len(set(owners))
    issued_targets = set(fixture.request.object_state_target_handles)
    authority_valid = all(call.object in issued_targets for call in update_calls)
    evidence_valid = True
    close_scope_valid = True
    observed: list[dict[str, str]] = []
    scope_by_handle = {
        item.object_handle: item.write_scope for item in fixture.request.object_local_states
    }
    for call, owner in zip(update_calls, owners, strict=True):
        if scope_by_handle.get(call.object) == "referenced_close_only" and (
            call.add or call.revise or call.support
        ):
            close_scope_valid = False
        for add_item in call.add:
            evidence_valid = (
                evidence_valid and fixture.trigger_handle in add_item.basis_evidence_handles
            )
            observed.append(
                {
                    "action": "ADD",
                    "owner": owner,
                    "dimension": add_item.dimension,
                    "statement": add_item.statement,
                }
            )
        for revision in call.revise:
            evidence_valid = (
                evidence_valid and fixture.trigger_handle in revision.basis_evidence_handles
            )
            entry = fixture.entry_by_token.get(revision.entry.token)
            observed.append(
                {
                    "action": "REVISE",
                    "owner": owner,
                    "dimension": "<unknown>" if entry is None else entry[1],
                    "statement": revision.statement,
                    "support_mode": revision.support_mode.value,
                }
            )
            if entry is None or entry[0] != owner:
                authority_valid = False
        for closure in call.close:
            evidence_valid = (
                evidence_valid and fixture.trigger_handle in closure.basis_evidence_handles
            )
            entry = fixture.entry_by_token.get(closure.entry.token)
            observed.append(
                {
                    "action": "CLOSE",
                    "owner": owner,
                    "dimension": "<unknown>" if entry is None else entry[1],
                }
            )
            if entry is None or entry[0] != owner:
                authority_valid = False
        for support in call.support:
            evidence_valid = evidence_valid and support.evidence_handle == fixture.trigger_handle
            entry = fixture.entry_by_token.get(support.entry.token)
            observed.append(
                {
                    "action": "SUPPORT",
                    "owner": owner,
                    "dimension": "<unknown>" if entry is None else entry[1],
                }
            )
            if entry is None or entry[0] != owner:
                authority_valid = False

    optional_actions = cast(list[dict[str, Any]], fixture.case.get("optional_actions", []))

    def contains(normalized_haystack: str, phrase: str) -> bool:
        return f" {_normalized(phrase)} " in f" {normalized_haystack} "

    def semantic_spec_matches(text: str, spec: dict[str, Any]) -> bool:
        normalized_text = _normalized(text)
        meaning_all = cast(list[list[str]], spec.get("meaning_all", []))
        meaning_none = cast(list[str], spec.get("meaning_none", []))
        return all(
            any(contains(normalized_text, alternative) for alternative in group)
            for group in meaning_all
        ) and not any(contains(normalized_text, phrase) for phrase in meaning_none)

    def identity_matches(observed_item: dict[str, str], identity: dict[str, Any]) -> bool:
        observed_dimension = _normalized(observed_item.get("dimension", ""))
        combined = f"{observed_item.get('dimension', '')} {observed_item.get('statement', '')}"
        dimension_any = cast(list[str], identity.get("dimension_any", []))
        dimension_none = cast(list[str], identity.get("dimension_none", []))
        return (
            (not dimension_any or any(contains(observed_dimension, item) for item in dimension_any))
            and semantic_spec_matches(combined, identity)
            and not any(contains(observed_dimension, item) for item in dimension_none)
        )

    def action_topology_matches(
        observed_item: dict[str, str], expected_item: dict[str, Any]
    ) -> bool:
        if observed_item["action"] != expected_item["action"]:
            return False
        if observed_item.get("owner", "") != expected_item.get("owner", ""):
            return False
        observed_dimension = _normalized(observed_item.get("dimension", ""))
        identities = list(cast(list[dict[str, Any]], expected_item.get("identity_any", [])))
        if "identity" in expected_item:
            identities.append(cast(dict[str, Any], expected_item["identity"]))
        if expected_item["action"] != "ADD" or not identities:
            return observed_dimension == _normalized(cast(str, expected_item.get("dimension", "")))
        return any(identity_matches(observed_item, identity) for identity in identities)

    def action_matches(observed_item: dict[str, str], expected_item: dict[str, Any]) -> bool:
        if not action_topology_matches(observed_item, expected_item):
            return False
        if expected_item["action"] != "REVISE":
            return True
        expected_mode = expected_item.get("support_mode")
        if expected_mode is not None and observed_item.get("support_mode") != expected_mode:
            return False
        semantic = cast(dict[str, Any], expected_item.get("semantic", {}))
        return semantic_spec_matches(observed_item.get("statement", ""), semantic)

    topology_remaining = list(observed)

    def consume_topology(expected_item: dict[str, Any]) -> bool:
        for index, observed_item in enumerate(topology_remaining):
            if action_topology_matches(observed_item, expected_item):
                topology_remaining.pop(index)
                return True
        return False

    required_action_topology_matches = all(consume_topology(item) for item in expected_actions)
    revision_meaning_matches = all(
        any(action_matches(observed_item, item) for observed_item in observed)
        for item in expected_actions
        if item["action"] == "REVISE"
    )

    remaining = list(observed)

    def consume(expected_item: dict[str, Any]) -> bool:
        for index, observed_item in enumerate(remaining):
            if action_matches(observed_item, expected_item):
                remaining.pop(index)
                return True
        return False

    required_semantic_matches = all(consume(item) for item in expected_actions)
    optional_semantic_matches = all(
        any(action_matches(item, option) for option in optional_actions) for item in remaining
    )
    no_duplicate_optional_matches = all(
        sum(1 for item in remaining if action_matches(item, option)) <= 1
        for option in optional_actions
    )
    semantic_topology_matches = (
        required_semantic_matches
        and optional_semantic_matches
        and no_duplicate_optional_matches
    )
    forbidden_actions = cast(list[dict[str, Any]], fixture.case.get("forbidden_actions", []))
    no_unexpected_relation_mirrors = not any(
        action_topology_matches(observed_item, forbidden_item)
        for observed_item in observed
        for forbidden_item in forbidden_actions
    )
    no_abstain = not any(isinstance(call, AbstainCall) for call in response.calls)
    passed = all(
        (
            only_updates,
            bool(update_calls),
            one_call_per_owner,
            authority_valid,
            evidence_valid,
            close_scope_valid,
            semantic_topology_matches,
            no_unexpected_relation_mirrors,
            no_abstain,
        )
    )
    return {
        "passed": passed,
        "expected": expected_actions,
        "observed": observed,
        "dimensions": {
            "only_object_state_updates": only_updates,
            "has_update": bool(update_calls),
            "one_update_call_per_owner": one_call_per_owner,
            "issued_authority_valid": authority_valid,
            "trigger_evidence_used": evidence_valid,
            "referenced_close_only_respected": close_scope_valid,
            "required_action_topology_matches": required_action_topology_matches,
            "revision_meaning_matches": revision_meaning_matches,
            "required_semantic_actions_match": required_semantic_matches,
            "remaining_actions_are_allowed_optional_actions": optional_semantic_matches,
            "optional_actions_are_not_duplicated": no_duplicate_optional_matches,
            "no_unexpected_relation_mirrors": no_unexpected_relation_mirrors,
            "owner_dimension_action_topology_matches": semantic_topology_matches,
            "no_abstain": no_abstain,
        },
        "boundary_note": (
            "Restricted Evidence visibility and public-State noninterference are runtime access "
            "invariants; this live score checks that the issued restricted trigger is used only "
            "as SUPPORT."
            if fixture.case["case_id"] == "SC13_RESTRICTED_OPTIONAL_SUPPORT"
            else None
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
    files = {name: _file_sha256(ROOT / name) for name in _RUNTIME_FILES}
    return {
        "commit": commit,
        "git_dirty": dirty,
        "runtime_files": files,
        "runtime_digest": digest(files),
    }


def _request_preflight() -> tuple[list[dict[str, object]], tuple[dict[str, object], ...]]:
    provider = CodexCliProvider(CodexCliConfig())
    rows: list[dict[str, object]] = []
    prompts: list[dict[str, object]] = []
    for fixture in build_case_fixtures():
        request = fixture.request
        prompt = provider.render_prompt(request)
        ideal = _ideal_response(fixture)
        round_tripped, wire, schema = _round_trip_ideal_response(fixture)
        score = score_case(fixture, round_tripped)
        transport_round_trip_exact = round_tripped == ideal
        row = {
            "case_id": fixture.case["case_id"],
            "passed": (
                bool(score["passed"])
                and transport_round_trip_exact
                and len(prompt) <= RENDERED_PROMPT_LIMIT
            ),
            "contract_perfect_score": score,
            "transport_round_trip_exact": transport_round_trip_exact,
            "transport_payload_sha256": digest(wire),
            "request_digest": turn_request_digest(request),
            "rendered_prompt_characters": len(prompt),
            "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "output_schema_sha256": digest(schema),
            "allowed_tools": [item.value for item in request.allowed_tools],
            "object_state_target_handles": [
                item.token for item in request.object_state_target_handles
            ],
        }
        rows.append(row)
        prompts.append(
            {
                "case_id": fixture.case["case_id"],
                "request_digest": row["request_digest"],
                "rendered_prompt_sha256": row["rendered_prompt_sha256"],
                "rendered_prompt": prompt,
            }
        )
    return rows, tuple(prompts)


def build_provider_free_receipt() -> tuple[dict[str, object], tuple[dict[str, object], ...]]:
    rows, prompts = _request_preflight()
    runtime = _runtime_manifest()
    requests_digest = digest(tuple((row["case_id"], row["request_digest"]) for row in rows))
    passed = (
        len(rows) == CASE_COUNT
        and all(bool(row["passed"]) for row in rows)
        and PHYSICAL_CALL_CAP == CASE_COUNT * REPETITIONS
    )
    return (
        {
            "schema_version": 1,
            "kind": "semantic-compiler-provider-free-preflight",
            "assay_version": ASSAY_VERSION,
            "scorer_version": SCORER_VERSION,
            "provider_free": True,
            "executed_provider_calls": 0,
            "case_count": CASE_COUNT,
            "repetitions_if_live": REPETITIONS,
            "physical_call_cap_if_live": PHYSICAL_CALL_CAP,
            "no_retries_if_live": True,
            "benchmark_manifest_sha256": _file_sha256(BENCHMARK_ROOT / "manifest.json"),
            "base_cases_sha256": _file_sha256(BASE_BENCHMARK_ROOT / "cases.jsonl"),
            "extension_cases_sha256": _file_sha256(
                BENCHMARK_ROOT / "extension-cases.jsonl"
            ),
            "runtime_manifest": runtime,
            "requests_digest": requests_digest,
            "request_preflight": rows,
            "live_gate": (
                "All 48 current-world direct-State attempts must pass. A live 100-event "
                "world-model run still requires separate explicit authority."
            ),
            "world_model_100_event_authorized_by_this_receipt": False,
            "production_changes": False,
            "passed": passed,
            "created_at": datetime.now(UTC).isoformat(),
        },
        prompts,
    )


def _load_json(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def build_replay_receipt(source_path: Path) -> dict[str, object]:
    """Rescore immutable historical responses without making provider calls."""

    source = _load_json(source_path)
    if source.get("kind") != "semantic-compiler-live-qualification":
        raise RuntimeError("replay source must be a semantic compiler live receipt")
    fixtures = {cast(str, item.case["case_id"]): item for item in build_case_fixtures()}
    replayed: list[dict[str, object]] = []
    for source_outcome in cast(list[dict[str, Any]], source.get("outcomes", [])):
        case_id = cast(str, source_outcome.get("case_id"))
        fixture = fixtures.get(case_id)
        raw_response = source_outcome.get("response")
        if fixture is None or raw_response is None:
            replayed.append(
                {
                    "case_id": case_id,
                    "repetition": source_outcome.get("repetition"),
                    "score": None,
                    "error": "missing current fixture or stored response",
                }
            )
            continue
        try:
            response = SemanticTurnResponse.model_validate(raw_response)
        except ValueError:
            replayed.append(
                {
                    "case_id": case_id,
                    "repetition": source_outcome.get("repetition"),
                    "score": None,
                    "error": "stored_response_contract_incompatible: replay with pinned runtime",
                }
            )
            continue
        replayed.append(
            {
                "case_id": case_id,
                "repetition": source_outcome.get("repetition"),
                "score": score_case(fixture, response),
                "error": None,
            }
        )
    passed_attempts = sum(
        1
        for item in replayed
        if isinstance(item.get("score"), dict)
        and cast(dict[str, Any], item["score"]).get("passed") is True
    )
    source_case_ids = {cast(str, item.get("case_id")) for item in replayed}
    not_replayed = sorted(set(fixtures) - source_case_ids)
    return {
        "schema_version": 1,
        "kind": "semantic-compiler-stored-response-replay",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": True,
        "executed_provider_calls": 0,
        "source_receipt": str(source_path.resolve()),
        "source_receipt_sha256": _file_sha256(source_path),
        "source_assay_version": source.get("assay_version"),
        "source_attempt_count": len(replayed),
        "replayed_attempts": len(replayed),
        "passed_attempts": passed_attempts,
        "failed_attempts": len(replayed) - passed_attempts,
        "new_cases_not_replayed": not_replayed,
        "replay_completed": bool(replayed) and all(item["error"] is None for item in replayed),
        "current_live_gate_passed": False,
        "world_model_100_event_authorized_by_this_receipt": False,
        "runtime_manifest": _runtime_manifest(),
        "outcomes": replayed,
        "production_changes": False,
        "created_at": datetime.now(UTC).isoformat(),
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


def _live_outcome(
    fixture: CaseFixture,
    repetition: int,
    adapter: EvaluationOnlyModelAdapter,
) -> dict[str, object]:
    try:
        response = adapter.deliberate(fixture.request)
        return {
            "case_id": fixture.case["case_id"],
            "repetition": repetition,
            "request_digest": turn_request_digest(fixture.request),
            "response": response.model_dump(mode="json"),
            "score": score_case(fixture, response),
            "error_type": None,
        }
    except Exception as error:
        return {
            "case_id": fixture.case["case_id"],
            "repetition": repetition,
            "request_digest": turn_request_digest(fixture.request),
            "response": None,
            "score": None,
            "error_type": type(error).__name__,
            "failure_category": (
                error.failure_category if isinstance(error, CodexCliProviderError) else None
            ),
            "error": str(error)[:1_000],
        }


def _run_live(args: argparse.Namespace) -> int:
    runtime = _runtime_manifest()
    if runtime["git_dirty"]:
        raise RuntimeError("live semantic compiler qualification requires committed clean bytes")
    preflight = _load_json(args.preflight)
    if not preflight.get("passed") or preflight.get("executed_provider_calls") != 0:
        raise RuntimeError("live qualification requires a passing zero-call preflight")
    if preflight.get("assay_version") != ASSAY_VERSION:
        raise RuntimeError("provider-free preflight assay version does not match")
    prior_runtime = cast(dict[str, Any], preflight.get("runtime_manifest", {}))
    if prior_runtime.get("runtime_digest") != runtime["runtime_digest"]:
        raise RuntimeError("provider-free preflight runtime bytes do not match live runtime bytes")
    fixtures = build_case_fixtures()
    request_rows = cast(list[dict[str, Any]], preflight.get("request_preflight", []))
    requests_digest = digest(
        tuple(
            (fixture.case["case_id"], turn_request_digest(fixture.request)) for fixture in fixtures
        )
    )
    if preflight.get("requests_digest") != requests_digest or len(request_rows) != CASE_COUNT:
        raise RuntimeError("provider-free request set does not match live request set")

    prompt_log = args.output.with_suffix(".prompts.jsonl")
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    _write_jsonl(
        prompt_log,
        tuple(
            {
                "case_id": fixture.case["case_id"],
                "request_digest": turn_request_digest(fixture.request),
                "rendered_prompt": provider.render_prompt(fixture.request),
            }
            for fixture in fixtures
        ),
    )
    adapter = EvaluationOnlyModelAdapter(
        provider,
        physical_call_limit=PHYSICAL_CALL_CAP,
        rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
        record_sink=lambda record: _append_jsonl(model_call_log, _call_record(record)),
    )
    outcomes: list[dict[str, object]] = []
    for repetition in range(1, REPETITIONS + 1):
        for fixture in fixtures:
            outcomes.append(_live_outcome(fixture, repetition, adapter))

    passed_count = sum(
        1
        for outcome in outcomes
        if isinstance(outcome.get("score"), dict)
        and cast(dict[str, Any], outcome["score"]).get("passed") is True
    )
    executed = len(adapter.records)
    all_calls_succeeded = all(outcome["error_type"] is None for outcome in outcomes)
    passed = (
        len(outcomes) == PHYSICAL_CALL_CAP
        and executed == PHYSICAL_CALL_CAP
        and all_calls_succeeded
        and passed_count == PHYSICAL_CALL_CAP
    )
    receipt = {
        "schema_version": 1,
        "kind": "semantic-compiler-live-qualification",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": False,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "case_count": CASE_COUNT,
        "repetitions": REPETITIONS,
        "physical_call_cap": PHYSICAL_CALL_CAP,
        "executed_provider_calls": executed,
        "no_retries": True,
        "runtime_manifest": runtime,
        "provider_free_preflight": str(args.preflight.resolve()),
        "provider_free_preflight_sha256": _file_sha256(args.preflight),
        "requests_digest": requests_digest,
        "outcomes": outcomes,
        "passed_attempts": passed_count,
        "failed_attempts": PHYSICAL_CALL_CAP - passed_count,
        "classification": (
            "DIRECT_STATE_LIVE_GATE_PASSED"
            if passed
            else "SEMANTIC_COMPILER_LIVE_GATE_FAILED"
        ),
        "world_model_100_event_authorized_by_this_receipt": False,
        "model_usage": adapter.usage.model_dump(mode="json"),
        "prompt_log": str(prompt_log.resolve()),
        "model_call_log": str(model_call_log.resolve()),
        "production_changes": False,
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
    mode.add_argument("--replay-receipt", type=Path)
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180)
    args = parser.parse_args(argv)
    prompt_log = args.output.with_suffix(".prompts.jsonl")
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    if args.output.exists() or prompt_log.exists() or model_call_log.exists():
        parser.error("output and derived logs must name new immutable paths")
    if args.provider_free:
        if args.preflight is not None:
            parser.error("--preflight is live-only")
        receipt, prompts = build_provider_free_receipt()
        _write_jsonl(prompt_log, prompts)
        _write_json(args.output, receipt)
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0 if bool(receipt["passed"]) else 1
    if args.replay_receipt is not None:
        if args.preflight is not None:
            parser.error("--preflight is live-only")
        receipt = build_replay_receipt(args.replay_receipt)
        _write_json(args.output, receipt)
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0 if bool(receipt["replay_completed"]) else 1
    if args.preflight is None:
        parser.error("--authorize-live requires --preflight")
    return _run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
