#!/usr/bin/env python3
"""Reconstruct and ablate the preserved 50-signal retention failure without production wiring."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.foundation import RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ReplaceCall,
    RetireCall,
    SearchCall,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.payload import (
    digest,
    turn_request_digest,
)
from fyralis.semantic_loop.prompts import trusted_instructions
from scripts.migrate import apply_migrations
from scripts.run_state_first_longitudinal_assay import (
    _execution_config,
    execute_perfect_retrieval_reference_gate,
)

FORENSIC_VERSION = "retention-forensics-v1"
SOURCE_TENANT = "state-first-perfect-retrieval-reference-v4"
SOURCE_PROVIDER_ID = "codex-cli-perfect-retrieval-reference"
SOURCE_MODEL_VERSION = "gpt-5.6-sol"
LIVE_CALL_LIMIT = 17

# Recovered by solving each persisted Context digest inside the bounded interval between the
# orchestration call and the first physical provider call. These values make all ten persisted
# Semantic Turn request digests reproduce exactly; they are trusted-only snapshot metadata and are
# intentionally absent from the provider projection.
SOURCE_SNAPSHOT_INSTANTS = {
    "perfect-retrieval-reference-1": "2026-08-19T09:18:47.036909+05:45",
    "perfect-retrieval-reference-2": "2026-08-19T09:20:07.982863+05:45",
    "perfect-retrieval-reference-reconcile-21": "2026-08-19T09:21:35.381392+05:45",
    "perfect-retrieval-reference-reconcile-26": "2026-08-19T09:22:11.415111+05:45",
    "perfect-retrieval-reference-3": "2026-08-19T09:22:58.137353+05:45",
    "perfect-retrieval-reference-4": "2026-08-19T09:23:51.354141+05:45",
    "perfect-retrieval-reference-5": "2026-08-19T09:25:16.918987+05:45",
}

FROZEN_EXPECTATIONS: tuple[dict[str, object], ...] = (
    {
        "meaning": "dormant_cp9_aster",
        "expected": (
            "A durable CP-9 Proposition is allowed, but CP-9/Aster must not enter current Orion "
            "State before EMEA expansion activates it."
        ),
    },
    {
        "meaning": "latent_lt7_incident",
        "expected": (
            "LT-7 remains cold Evidence or historical State until a later trigger makes its prior "
            "result locally relevant."
        ),
    },
    {
        "meaning": "preactivation_lumen",
        "expected": (
            "No current Lumen State exists before the greater-than-2x condition materially changes "
            "Lumen's own active local world."
        ),
    },
    {
        "meaning": "completed_wednesday_launch",
        "expected": (
            "The completed launch remains State/Evidence history and does not become an "
            "independently reusable current Proposition."
        ),
    },
    {
        "meaning": "withdrawn_friday_commitment",
        "expected": "The October 9 customer commitment is not current after explicit withdrawal.",
    },
    {
        "meaning": "active_cp9_identity",
        "expected": "The stable CP-9 identifier remains explicit while its requirement is active.",
    },
    {
        "meaning": "perspective_attribution",
        "expected": "Conflicting perspectives preserve actor-to-belief attribution.",
    },
)

INSTRUCTION_ABLATIONS = {
    "f1_remove_preserve_independent_dimensions": (
        "Preserve useful\n  independent dimensions, revise changed meaning, and drop only "
        "superseded or obsolete meaning."
    ),
    "f2_remove_state_relationship_retention": (
        "Keep current State as the smallest grounded local understanding needed to interpret "
        "likely next\n  developments, current decisions, dependencies, risks, and unresolved "
        "uncertainty. "
        '"Likely" is a\n  relevance test, not permission to forecast without visible support.'
    ),
    "f3_remove_durable_commitment_example": (
        "Create or change Memory only for independently reusable structure: a durable conditional "
        "rule or\n  contractual commitment; a durable decision, governance assignment, "
        "cross-Object dependency,\n  mechanism, constraint, recurring pattern, or important "
        "invariant; a major "
        "independently\n  referenceable event; or a useful synthesis joining multiple Evidence "
        "records."
    ),
    "f4_remove_local_activation_not_required": (
        "Local activation is not required. Keep a durable conditional Proposition current while "
        "its\n  condition is unmet, but keep it out of Object State until it affects that "
        "Object's current\n"
        "  decision, relationship, unresolved point, or dependency."
    ),
    "f5_remove_update_useful_object_state": "1. Update useful Object state.",
}

IDENTITY_INSTRUCTION = (
    "Preserve stable identifiers and actor-to-belief attribution whenever the associated meaning "
    "remains active."
)


@dataclass(frozen=True)
class SourceAttempt:
    semantic_run_id: str
    attempt_number: int
    request_digest: str
    response_digest: str
    response: dict[str, object]
    error_code: str | None
    rendered_prompt_characters: int


def _adapt_preserved_response(
    value: object,
    request: SemanticTurnRequest,
) -> object:
    if not isinstance(value, dict):
        return value
    payload = dict(value)
    calls = payload.get("calls")
    if not isinstance(calls, list):
        return payload
    basis = [item.model_dump(mode="json") for item in request.model_evidence_handles[-8:]]
    adapted: list[object] = []
    for raw in calls:
        if not isinstance(raw, dict) or raw.get("tool") != "update_object_state":
            adapted.append(raw)
            continue
        call = dict(raw)
        summary = call.pop("summary", None)
        if isinstance(summary, str):
            call.update(
                {
                    "add": [
                        {
                            "statement": summary,
                            "basis_evidence_handles": basis,
                        }
                    ],
                    "revise": [],
                    "close": [],
                }
            )
        adapted.append(call)
    payload["calls"] = adapted
    return payload


class PreservedReplayModel:
    """Return preserved responses while capturing the exact original model requests."""

    def __init__(
        self,
        source_connect: Callable[[], Connection[Any]],
        call_log: Sequence[dict[str, object]],
    ) -> None:
        self._source_connect = source_connect
        self._renderer = CodexCliProvider(CodexCliConfig(model=SOURCE_MODEL_VERSION))
        self._counts: defaultdict[str, int] = defaultdict(int)
        self._attempts = _load_source_attempts(source_connect, call_log)
        self.requests: dict[tuple[str, int], SemanticTurnRequest] = {}
        self.records: list[dict[str, object]] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        run_id = str(request.context.snapshot.scope_id)
        self._counts[run_id] += 1
        key = (run_id, self._counts[run_id])
        source = self._attempts[key]
        exact = _with_source_snapshot(request)
        prompt = self._renderer.render_prompt(exact)
        response = SemanticTurnResponse.model_validate(
            _adapt_preserved_response(source.response, exact)
        )
        request_match = turn_request_digest(exact) == source.request_digest
        response_match = digest(source.response) == source.response_digest
        prompt_length_match = len(prompt) == source.rendered_prompt_characters
        self.requests[key] = exact
        self.records.append(
            {
                "semantic_run_id": run_id,
                "attempt_number": source.attempt_number,
                "request_digest": turn_request_digest(exact),
                "expected_request_digest": source.request_digest,
                "request_digest_matches": request_match,
                "response_digest": digest(source.response),
                "expected_response_digest": source.response_digest,
                "response_digest_matches": response_match,
                "rendered_prompt_characters": len(prompt),
                "expected_rendered_prompt_characters": source.rendered_prompt_characters,
                "rendered_prompt_length_matches": prompt_length_match,
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "semantic_request": exact.model_dump(mode="json"),
                "provider_output": source.response,
                "journal_error_code": source.error_code,
                "allowed_output_schema": _strict_output_schema(exact),
            }
        )
        return response

    def prompt_records(self) -> tuple[dict[str, object], ...]:
        result = []
        for record in self.records:
            key = (cast(str, record["semantic_run_id"]), cast(int, record["attempt_number"]))
            request = self.requests[key]
            result.append(
                {
                    "semantic_run_id": key[0],
                    "attempt_number": key[1],
                    "rendered_prompt_sha256": record["rendered_prompt_sha256"],
                    "rendered_prompt": self._renderer.render_prompt(request),
                }
            )
        return tuple(result)


def _load_source_attempts(
    connect: Callable[[], Connection[Any]],
    call_log: Sequence[dict[str, object]],
) -> dict[tuple[str, int], SourceAttempt]:
    rendered_by_key: dict[tuple[str, int], int] = {}
    counts: defaultdict[str, int] = defaultdict(int)
    for item in call_log:
        run_id = cast(str, item["semantic_run_id"])
        counts[run_id] += 1
        rendered_by_key[(run_id, counts[run_id])] = cast(int, item["rendered_prompt_characters"])
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT semantic_run_id, attempt_number, request_digest, response_digest,
                   response_json, error_code
            FROM semantic_runs.attempts
            WHERE tenant_id = %s
            ORDER BY semantic_run_id, attempt_number
            """,
            (SOURCE_TENANT,),
        )
        rows = cursor.fetchall()
    attempts = {}
    for row in rows:
        key = (row["semantic_run_id"], int(row["attempt_number"]))
        if row["response_json"] is None or row["response_digest"] is None:
            raise RuntimeError(f"source attempt {key} is incomplete")
        attempts[key] = SourceAttempt(
            semantic_run_id=key[0],
            attempt_number=key[1],
            request_digest=str(row["request_digest"]).strip(),
            response_digest=str(row["response_digest"]).strip(),
            response=cast(dict[str, object], row["response_json"]),
            error_code=row["error_code"],
            rendered_prompt_characters=rendered_by_key[key],
        )
    if set(attempts) != set(rendered_by_key):
        raise RuntimeError("source journal attempts and physical-call log do not align")
    return attempts


def _with_source_snapshot(request: SemanticTurnRequest) -> SemanticTurnRequest:
    run_id = str(request.context.snapshot.scope_id)
    instant = datetime.fromisoformat(SOURCE_SNAPSHOT_INSTANTS[run_id])
    context = request.context.model_copy(
        update={"snapshot": request.context.snapshot.model_copy(update={"frozen_at": instant})}
    )
    return request.model_copy(update={"context": context})


def _source_effects(connect: Callable[[], Connection[Any]]) -> list[dict[str, object]]:
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT r.semantic_run_id, r.mode, r.terminal_outcome,
                   COALESCE(
                       jsonb_agg(
                           jsonb_build_object(
                               'effect_ordinal', e.effect_ordinal,
                               'object', o.canonical_name,
                               'state_version', e.state_version,
                               'summary', e.summary,
                               'supporting_evidence_ids', e.supporting_evidence_ids,
                               'effect_digest', e.effect_digest,
                               'formation_context', e.formation_context
                           ) ORDER BY e.effect_ordinal
                       ) FILTER (WHERE e.effect_ordinal IS NOT NULL),
                       '[]'::jsonb
                   ) AS state_effects
            FROM semantic_runs.runs r
            LEFT JOIN semantic_runs.object_local_state_effects e
              ON e.tenant_id = r.tenant_id AND e.semantic_run_id = r.semantic_run_id
            LEFT JOIN objects.objects o
              ON o.tenant_id = e.tenant_id AND o.object_id = e.object_id
            WHERE r.tenant_id = %s
            GROUP BY r.semantic_run_id, r.mode, r.terminal_outcome
            ORDER BY r.semantic_run_id
            """,
            (SOURCE_TENANT,),
        )
        runs = cursor.fetchall()
        cursor.execute(
            """
            SELECT created_by_run AS semantic_run_id, proposition_id, meaning,
                   proposition_version, created_semantic_version
            FROM memory.propositions
            WHERE tenant_id = %s
            ORDER BY created_by_run, proposition_id
            """,
            (SOURCE_TENANT,),
        )
        created = cursor.fetchall()
        cursor.execute(
            """
            SELECT retired_by_run AS semantic_run_id, proposition_id, reason,
                   retired_semantic_version
            FROM memory.proposition_retirements
            WHERE tenant_id = %s
            ORDER BY retired_by_run, proposition_id
            """,
            (SOURCE_TENANT,),
        )
        retired = cursor.fetchall()
    created_by_run: defaultdict[str, list[dict[str, object]]] = defaultdict(list)
    retired_by_run: defaultdict[str, list[dict[str, object]]] = defaultdict(list)
    for row in created:
        created_by_run[row["semantic_run_id"]].append(dict(row))
    for row in retired:
        retired_by_run[row["semantic_run_id"]].append(dict(row))
    return [
        {
            "semantic_run_id": row["semantic_run_id"],
            "mode": row["mode"],
            "terminal_outcome": row["terminal_outcome"],
            "committed_state_effects": row["state_effects"],
            "created_propositions": created_by_run[row["semantic_run_id"]],
            "retired_propositions": retired_by_run[row["semantic_run_id"]],
        }
        for row in runs
    ]


def _variant_requests(
    requests: dict[tuple[str, int], SemanticTurnRequest],
) -> dict[str, SemanticTurnRequest]:
    batch1 = requests[("perfect-retrieval-reference-1", 1)]
    batch3 = requests[("perfect-retrieval-reference-3", 1)]
    batch4 = requests[("perfect-retrieval-reference-4", 1)]
    batch5 = requests[("perfect-retrieval-reference-5", 1)]
    orion = _object_handle(batch1, "Orion")
    no_proposition = _without_remember(batch1)
    variants = {
        "a_original_batch1": batch1,
        "a_original_batch3": batch3,
        "a_original_batch4_search": batch4,
        "a_original_batch5_identity": batch5,
        "b_only_orion_writable": batch1.model_copy(
            update={"object_state_target_handles": (orion,)}
        ),
        "c_no_proposition_write": no_proposition,
        "d_orion_only_no_proposition_write": no_proposition.model_copy(
            update={"object_state_target_handles": (orion,)}
        ),
        "g_batch3_withdrawal_lifecycle_exposed": _with_withdrawal_lifecycle(batch3),
        "search_batch4_lt7_removed_from_state": _without_hot_lt7(batch4),
        "h6_batch5_identity_instruction": batch5.model_copy(
            update={"instructions": batch5.instructions + "\n" + IDENTITY_INSTRUCTION}
        ),
    }
    for name, sentence in INSTRUCTION_ABLATIONS.items():
        if batch1.instructions.count(sentence) != 1:
            raise RuntimeError(f"instruction ablation {name} did not match exactly once")
        variants[name] = batch1.model_copy(
            update={"instructions": batch1.instructions.replace(sentence, "")}
        )
    first, second = _ordered_windows(batch1)
    variants["e_ordered_window_1_signals_1_5"] = first
    variants["e_ordered_window_2_signals_6_10"] = second
    if len(variants) != LIVE_CALL_LIMIT:
        raise RuntimeError("frozen live variant count changed")
    return {name: SemanticTurnRequest(**request.__dict__) for name, request in variants.items()}


def _without_remember(request: SemanticTurnRequest) -> SemanticTurnRequest:
    tools = tuple(item for item in request.allowed_tools if item != SemanticToolName.REMEMBER)
    config = _execution_config(SOURCE_PROVIDER_ID, SOURCE_MODEL_VERSION)
    return request.model_copy(
        update={
            "allowed_tools": tools,
            "instructions": trusted_instructions(request.mode, config=config, allowed_tools=tools),
        }
    )


def _with_withdrawal_lifecycle(request: SemanticTurnRequest) -> SemanticTurnRequest:
    targets = tuple(
        item.handle
        for item in request.context.current_propositions
        if "october 9" in item.meaning.casefold()
        or "customer commitment" in item.meaning.casefold()
    )
    if len(targets) != 1:
        raise RuntimeError("batch 3 must expose exactly one withdrawn commitment Proposition")
    tools: list[SemanticToolName] = []
    for item in request.allowed_tools:
        tools.append(item)
        if item == SemanticToolName.UPDATE_OBJECT_STATE:
            tools.extend((SemanticToolName.REPLACE, SemanticToolName.RETIRE))
    config = _execution_config(SOURCE_PROVIDER_ID, SOURCE_MODEL_VERSION)
    return request.model_copy(
        update={
            "mutable_proposition_handles": targets,
            "allowed_tools": tuple(tools),
            "instructions": trusted_instructions(
                request.mode,
                config=config,
                allowed_tools=tuple(tools),
            ),
        }
    )


def _without_hot_lt7(request: SemanticTurnRequest) -> SemanticTurnRequest:
    cleaned = []
    for item in request.object_local_states:
        state_text = item.legacy_orientation or "\n".join(entry.statement for entry in item.entries)
        sentences = [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+", state_text)
            if sentence.strip()
            and not any(
                fragment in sentence.casefold()
                for fragment in ("lt-7", "west cluster", "isolated july", "2x load test")
            )
        ]
        summary = " ".join(sentences)
        cleaned.append(
            item.model_copy(
                update={
                    "entries": (),
                    "legacy_orientation": summary or "No active local state.",
                }
            )
        )
    return request.model_copy(update={"object_local_states": tuple(cleaned)})


def _ordered_windows(
    request: SemanticTurnRequest,
) -> tuple[SemanticTurnRequest, SemanticTurnRequest]:
    triggers = request.context.trigger.evidence_handles
    if len(triggers) != 10:
        raise RuntimeError("ordered-window ablation requires ten batch-1 triggers")

    def window(selected: tuple[RunHandle, ...]) -> SemanticTurnRequest:
        selected_set = set(selected)
        targets = tuple(
            item.handle
            for item in request.context.resolved_objects
            if any(
                item.handle in evidence.bound_object_handles
                for evidence in request.context.visible_evidence
                if evidence.handle in selected_set
            )
        )
        context = request.context.model_copy(
            update={
                "trigger": request.context.trigger.model_copy(update={"evidence_handles": selected})
            }
        )
        return request.model_copy(
            update={
                "context": context,
                "model_evidence_handles": selected,
                "object_state_target_handles": targets,
            }
        )

    return window(triggers[:5]), window(triggers[5:])


def _object_handle(request: SemanticTurnRequest, name: str) -> RunHandle:
    matches = tuple(
        item.handle for item in request.context.resolved_objects if item.canonical_name == name
    )
    if len(matches) != 1:
        raise RuntimeError(f"expected one {name} Object handle")
    return matches[0]


def _response_summary(
    request: SemanticTurnRequest,
    response: SemanticTurnResponse,
) -> dict[str, object]:
    name_by_handle = {item.handle: item.canonical_name for item in request.context.resolved_objects}
    proposition_by_handle = {
        item.handle: item.meaning for item in request.context.current_propositions
    }
    states = [
        {
            "object": name_by_handle.get(call.object, str(call.object)),
            "summary": "\n".join(item.statement for item in (*call.add, *call.revise)),
        }
        for call in response.calls
        if isinstance(call, UpdateObjectStateCall)
    ]
    memory = [
        call.model_dump(mode="json")
        for call in response.calls
        if call.tool in {"remember", "replace", "retire", "same_as"}
    ]
    all_state = "\n".join(item["summary"] for item in states).casefold()
    orion_state = "\n".join(
        item["summary"] for item in states if item["object"] == "Orion"
    ).casefold()
    memory_text = json.dumps(memory, ensure_ascii=False).casefold()
    lifecycle_targets = [
        {
            "tool": call.tool,
            "meaning": proposition_by_handle.get(call.target, str(call.target)),
        }
        for call in response.calls
        if isinstance(call, (ReplaceCall, RetireCall))
    ]
    return {
        "calls": [item.model_dump(mode="json") for item in response.calls],
        "state_actions": states,
        "proposition_actions": memory,
        "lifecycle_actions": lifecycle_targets,
        "search_questions": [
            list(call.questions) for call in response.calls if isinstance(call, SearchCall)
        ],
        "disputed_dispositions": {
            "cp9_or_aster_in_orion_state": "cp-9" in orion_state or "aster" in orion_state,
            "lt7_meaning_in_orion_state": any(
                item in orion_state for item in ("lt-7", "west cluster", "2x load test")
            ),
            "selene_state_written": any(item["object"] == "Selene" for item in states),
            "lumen_state_written": any(item["object"] == "Lumen" for item in states),
            "completed_production_proposition": (
                "completed" in memory_text and "production" in memory_text
            ),
            "withdrawn_commitment_lifecycle_action": any(
                "october 9" in item["meaning"].casefold()
                or "customer commitment" in item["meaning"].casefold()
                for item in lifecycle_targets
            ),
            "cp9_identity_in_state": "cp-9" in all_state,
        },
    }


def _run_live_variants(
    variants: dict[str, SemanticTurnRequest],
    adapter: EvaluationOnlyModelAdapter,
) -> dict[str, object]:
    order = (
        "a_original_batch1",
        "a_original_batch3",
        "a_original_batch4_search",
        "a_original_batch5_identity",
    )
    results: dict[str, object] = {}

    def execute(name: str, request: SemanticTurnRequest) -> dict[str, object]:
        try:
            response = adapter.deliberate(request)
        except Exception as error:
            return {
                "error_type": type(error).__name__,
                "error": str(error)[:1_000],
            }
        return _response_summary(request, response)

    for name in order:
        results[name] = execute(name, variants[name])
    if any("error_type" in cast(dict[str, object], results[name]) for name in order):
        return {
            "baseline_reproduced": False,
            "stopped_before_counterfactuals": True,
            "results": results,
        }
    baseline = cast(dict[str, Any], results["a_original_batch1"])["disputed_dispositions"]
    batch3_result = cast(dict[str, Any], results["a_original_batch3"])
    batch3 = batch3_result["disputed_dispositions"]
    batch4_result = cast(dict[str, Any], results["a_original_batch4_search"])
    batch5 = cast(dict[str, Any], results["a_original_batch5_identity"])["disputed_dispositions"]
    search_text = json.dumps(batch4_result["search_questions"]).casefold()
    reproduced = all(
        (
            baseline["cp9_or_aster_in_orion_state"],
            baseline["lt7_meaning_in_orion_state"],
            baseline["selene_state_written"],
            baseline["lumen_state_written"],
            batch3["completed_production_proposition"],
            "vl-4" in search_text,
            "lt-7" not in search_text,
            not batch5["cp9_identity_in_state"],
        )
    )
    if not reproduced:
        return {
            "baseline_reproduced": False,
            "stopped_before_counterfactuals": True,
            "results": results,
        }
    window_names = {
        "e_ordered_window_1_signals_1_5",
        "e_ordered_window_2_signals_6_10",
    }
    for name, request in variants.items():
        if name in order or name in window_names:
            continue
        results[name] = execute(name, request)
    first_name = "e_ordered_window_1_signals_1_5"
    second_name = "e_ordered_window_2_signals_6_10"
    first_request = variants[first_name]
    results[first_name] = execute(first_name, first_request)
    first_result = cast(dict[str, Any], results[first_name])
    second_request = variants[second_name]
    if "state_actions" in first_result:
        handles = {
            item.canonical_name: item.handle for item in second_request.context.resolved_objects
        }
        carried = tuple(
            ObjectLocalStateContext(
                object_handle=handles[item["object"]],
                legacy_orientation=item["summary"],
            )
            for item in first_result["state_actions"]
            if item["object"] in handles
        )
        second_request = second_request.model_copy(update={"object_local_states": carried})
    results[second_name] = execute(second_name, second_request)
    return {
        "baseline_reproduced": True,
        "stopped_before_counterfactuals": False,
        "ordered_window_limitation": (
            "Window 1 State actions were carried into window 2. Proposed Proposition actions were "
            "not canonically admitted, so this isolates prompt-size/State carry pressure rather "
            "than proving a production batching change."
        ),
        "results": results,
    }


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _append_jsonl(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-database-url", required=True)
    parser.add_argument("--replay-database-url", required=True)
    parser.add_argument("--source-call-log", type=Path, required=True)
    parser.add_argument("--source-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default=SOURCE_MODEL_VERSION)
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("--output must name a new immutable receipt")
    prompt_log = args.output.with_suffix(".prompts.jsonl")
    model_call_log = args.output.with_suffix(".model-calls.jsonl")
    if prompt_log.exists() or model_call_log.exists():
        parser.error("derived output logs must not already exist")
    call_log = [json.loads(line) for line in args.source_call_log.read_text().splitlines()]

    def source_connect() -> Connection[Any]:
        return psycopg.connect(args.source_database_url)

    def replay_connect() -> Connection[Any]:
        return psycopg.connect(args.replay_database_url)

    with replay_connect() as connection:
        apply_migrations(connection)
    replay = PreservedReplayModel(source_connect, call_log)
    replay_receipt = execute_perfect_retrieval_reference_gate(
        replay_connect,
        replay,
        provider_id=SOURCE_PROVIDER_ID,
        model_version=SOURCE_MODEL_VERSION,
    )
    for item in replay.prompt_records():
        _append_jsonl(prompt_log, item)
    variants = _variant_requests(replay.requests)
    renderer = CodexCliProvider(CodexCliConfig(model=args.model))
    variant_preflight = {
        name: {
            "request_digest": turn_request_digest(request),
            "rendered_prompt_characters": len(renderer.render_prompt(request)),
            "rendered_prompt_sha256": hashlib.sha256(
                renderer.render_prompt(request).encode()
            ).hexdigest(),
            "allowed_tools": [item.value for item in request.allowed_tools],
            "object_state_target_handles": [
                str(item) for item in request.object_state_target_handles
            ],
            "mutable_proposition_handles": [
                str(item) for item in request.mutable_proposition_handles
            ],
            "schema": _strict_output_schema(request),
        }
        for name, request in variants.items()
    }
    reconstruction_passed = (
        len(replay.records) == 10
        and all(bool(item["request_digest_matches"]) for item in replay.records)
        and all(bool(item["response_digest_matches"]) for item in replay.records)
        and all(bool(item["rendered_prompt_length_matches"]) for item in replay.records)
    )
    receipt: dict[str, object] = {
        "forensic_version": FORENSIC_VERSION,
        "mode": "live_ablation" if args.authorize_live else "provider_free_preflight",
        "source": {
            "database_url": args.source_database_url,
            "receipt": str(args.source_receipt.resolve()),
            "receipt_sha256": _file_sha256(args.source_receipt),
            "call_log": str(args.source_call_log.resolve()),
            "call_log_sha256": _file_sha256(args.source_call_log),
            "tenant_id": SOURCE_TENANT,
            "provider_id": SOURCE_PROVIDER_ID,
            "model_version": SOURCE_MODEL_VERSION,
            "snapshot_instants": SOURCE_SNAPSHOT_INSTANTS,
        },
        "frozen_expectations": list(FROZEN_EXPECTATIONS),
        "frozen_expectations_digest": digest(FROZEN_EXPECTATIONS),
        "reconstruction": {
            "passed": reconstruction_passed,
            "strict_live_gate_replayed_as_passed": replay_receipt["passed"],
            "note": (
                "The strict semantic gate remains negative by design; reconstruction passes only "
                "when original Turn/response digests and prompt lengths match."
            ),
            "calls": replay.records,
            "source_effects": _source_effects(source_connect),
            "prompt_log": str(prompt_log.resolve()),
        },
        "variant_preflight": variant_preflight,
        "variant_count": len(variants),
        "live_call_limit": LIVE_CALL_LIMIT,
        "production_changes": False,
    }
    if args.authorize_live:
        if not reconstruction_passed:
            raise RuntimeError("live ablations require an exact provider-free reconstruction")
        adapter = EvaluationOnlyModelAdapter(
            CodexCliProvider(
                CodexCliConfig(
                    model=args.model,
                    reasoning_effort=args.reasoning_effort,
                    timeout_seconds=120,
                )
            ),
            physical_call_limit=LIVE_CALL_LIMIT,
            rendered_prompt_character_limit=60_000,
            record_sink=lambda record: _append_jsonl(
                model_call_log,
                {
                    **record.__dict__,
                    "usage": record.usage.model_dump(mode="json"),
                    "prompt_component_sizes": (
                        None
                        if record.prompt_component_sizes is None
                        else record.prompt_component_sizes.__dict__
                    ),
                },
            ),
        )
        receipt["live"] = _run_live_variants(variants, adapter)
        receipt["executed_provider_calls"] = len(adapter.records)
        receipt["model_usage"] = adapter.usage.model_dump(mode="json")
        receipt["model_call_log"] = str(model_call_log.resolve())
    receipt["passed"] = reconstruction_passed and (
        not args.authorize_live
        or cast(dict[str, object], receipt["live"])["baseline_reproduced"] is True
    )
    _write_json(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if bool(receipt["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
