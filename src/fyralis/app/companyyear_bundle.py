"""Durable, evaluation-only artifacts for CompanyYear runtime executions.

The PostgreSQL database remains the authoritative saved runtime state.  This module adds a
portable database dump, a tenant-scoped JSONL export, an append-only execution journal, and small
derived reports without becoming a second source of canonical truth.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import subprocess
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, cast
from urllib.parse import SplitResult, urlsplit, urlunsplit

from psycopg import Connection, sql
from pydantic import Field, JsonValue

from fyralis.evaluation import (
    CanaryBatchObservation,
    EvaluationCallRecord,
    PromptComponentSizes,
    UsageAccounting,
    observations_from_persisted_attempts,
    summarize_repair_drift,
)
from fyralis.foundation import Contract, TenantId
from fyralis.semantic_loop import (
    RememberCall,
    ReplaceCall,
    RetireCall,
    SameAsCall,
    SemanticTurnResponse,
    citation_tokens,
)

ConnectionFactory = Callable[[], Connection[Any]]
NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

_RUNTIME_SCHEMAS = (
    "connector_runtime",
    "evidence",
    "memory",
    "objects",
    "retrieval",
    "semantic_runs",
    "workflow_assimilation",
    "workflow_reconciliation",
)
_CANONICAL_TABLES = (
    ("evidence", "items"),
    ("evidence", "source_items"),
    ("objects", "objects"),
    ("objects", "evidence_binding_decisions"),
    ("objects", "evidence_binding_objects"),
    ("memory", "propositions"),
    ("memory", "proposition_evidence"),
    ("memory", "proposition_objects"),
    ("memory", "proposition_links"),
    ("memory", "proposition_retirements"),
    ("memory", "memory_commits"),
    ("memory", "memory_commit_actions"),
)
_INVESTIGATION_COUNTERS = (
    "investigations_opened",
    "investigations_deduplicated",
    "investigations_activated",
    "investigations_kept_open",
    "investigations_resolved",
    "investigations_rejected",
    "investigations_expired",
    "investigation_resolutions_local_only",
    "investigation_resolutions_reusable_existing_memory",
    "investigation_resolutions_reusable_with_memory_action",
    "investigation_activation_by_object",
    "investigation_activation_by_lexical",
    "investigation_activation_exact_focus",
    "investigation_activation_focus_resolution",
    "investigation_activation_direct_lineage",
    "evidence_contributed_to_investigation",
    "searches_from_activated_investigations",
    "memory_actions_from_activated_investigations",
    "multi_evidence_propositions_from_investigations",
    "routine_no_change",
    "routine_investigation_opened",
)
_PERSPECTIVE_AUTHORITY_MARKER = "human commentary remains a perspective"
_STATE_ATTRIBUTION_PATTERN = re.compile(
    r"\b(?:according to|describ(?:e|es|ed|ing)|indicat(?:e|es|ed|ing)|"
    r"record(?:s|ed|ing)?|report(?:s|ed|ing)?|says?)\b",
    re.IGNORECASE,
)
_STATE_DISAGREEMENT_MARKERS = (
    "conflict",
    "contradict",
    "different perspective",
    "disagree",
    "whereas",
)
_STATE_STATUS_PATTERNS = {
    "blocked": re.compile(r"\bblocked\b", re.IGNORECASE),
    "complete": re.compile(r"\bcomplet(?:e|ed)\b", re.IGNORECASE),
    "in_review": re.compile(r"\bin review\b", re.IGNORECASE),
    "needs_follow_up": re.compile(r"\bneed(?:s|ed|ing)? follow-up\b", re.IGNORECASE),
    "queued": re.compile(r"\bqueued\b", re.IGNORECASE),
    "watching": re.compile(r"\b(?:watching|being watched)\b", re.IGNORECASE),
}
_STATE_ACTIVE_DIMENSION_PATTERNS = {
    "failing_check": re.compile(r"\bfailing check\b", re.IGNORECASE),
    "linked_policy_newer": re.compile(
        r"\b(?:linked policy may be newer|policy linked from .* may be newer|"
        r"whether .*policy .*newer)\b",
        re.IGNORECASE,
    ),
    "open_dependency": re.compile(r"\bopen dependency\b", re.IGNORECASE),
    "partial_draft": re.compile(r"\bpartial draft\b", re.IGNORECASE),
    "provisional_delivery": re.compile(
        r"\b(?:provisional delivery date|delivery date is provisional)\b",
        re.IGNORECASE,
    ),
    "tentative_owner": re.compile(r"\b(?:tentative owner|ownership tentative)\b", re.IGNORECASE),
    "unresolved_follow_up": re.compile(
        r"\b(?:unresolved follow-up|follow-up remains)\b", re.IGNORECASE
    ),
}
_STATE_DIMENSION_RESOLUTION_PATTERNS = {
    "failing_check": re.compile(
        r"\b(?:check (?:is )?(?:fixed|green|pass(?:ed|es)|resolved)|"
        r"failing check (?:cleared|resolved))\b",
        re.IGNORECASE,
    ),
    "linked_policy_newer": re.compile(
        r"\b(?:linked policy (?:is )?(?:confirmed|current|updated)|"
        r"policy version (?:is )?resolved)\b",
        re.IGNORECASE,
    ),
    "open_dependency": re.compile(
        r"\b(?:dependency (?:is )?(?:cleared|closed|removed|resolved)|"
        r"no (?:active |open )?dependency)\b",
        re.IGNORECASE,
    ),
    "partial_draft": re.compile(
        r"\b(?:document|page|draft) (?:is )?(?:approved|final|published)\b", re.IGNORECASE
    ),
    "provisional_delivery": re.compile(
        r"\bdelivery date (?:is )?(?:committed|confirmed|final)\b", re.IGNORECASE
    ),
    "tentative_owner": re.compile(
        r"\bowner(?:ship)? (?:is )?(?:accepted|assigned|confirmed)\b", re.IGNORECASE
    ),
    "unresolved_follow_up": re.compile(
        r"\bfollow-up (?:is )?(?:closed|complete|completed|resolved)\b", re.IGNORECASE
    ),
}


class CorpusExecutionEvent(Contract):
    """One durable, content-bounded observation from the evaluation driver."""

    schema_version: Annotated[int, Field(ge=1)] = 1
    sequence: Annotated[int, Field(ge=1)]
    event_id: NonEmpty
    execution_id: NonEmpty
    event_type: NonEmpty
    status: NonEmpty
    observed_at: datetime
    corpus_time: datetime | None = None
    ordinal: Annotated[int, Field(ge=1)] | None = None
    signal_id: str | None = None
    details: dict[str, JsonValue] = Field(default_factory=dict)


class DatabaseSnapshotReceipt(Contract):
    path: NonEmpty
    sha256: Digest
    bytes: Annotated[int, Field(ge=1)]
    created_at: datetime
    format: NonEmpty = "postgresql-custom-v1"


class PortableStateReceipt(Contract):
    path: NonEmpty
    sha256: Digest
    compressed_bytes: Annotated[int, Field(ge=1)]
    table_count: Annotated[int, Field(ge=0)]
    row_count: Annotated[int, Field(ge=0)]
    table_rows: dict[str, Annotated[int, Field(ge=0)]]
    created_at: datetime
    format: NonEmpty = "tenant-jsonl-gzip-v1"


class CompanyYearRunManifest(Contract):
    """Mutable pointer to the latest durable artifacts for one resumable execution."""

    schema_version: Annotated[int, Field(ge=1)] = 1
    kind: NonEmpty = "phase9-companyyear-run-bundle"
    execution_id: NonEmpty
    status: Literal["starting", "running", "partial", "complete", "failed"]
    partition: NonEmpty
    company_id: NonEmpty
    corpus_digest: Digest
    runtime_digest: Digest
    configuration: dict[str, JsonValue]
    configuration_digest: Digest
    database_identity: Digest
    database_url: NonEmpty
    database_retained: bool
    environment: dict[str, JsonValue] = Field(default_factory=dict)
    state_path: NonEmpty
    event_log_path: NonEmpty
    portable_state_path: NonEmpty
    database_snapshot_path: NonEmpty
    analysis_path: NonEmpty
    query_directory: NonEmpty
    model_call_log_path: str | None = None
    bootstrap_preflight: dict[str, JsonValue] = Field(default_factory=dict)
    next_ordinal: Annotated[int, Field(ge=1)] = 1
    total_ordinals: Annotated[int, Field(ge=1)]
    tenant_id: str | None = None
    last_receipt_path: str | None = None
    last_failure_path: str | None = None
    portable_state: PortableStateReceipt | None = None
    database_snapshot: DatabaseSnapshotReceipt | None = None
    created_at: datetime
    updated_at: datetime


class CompanyYearFailureReceipt(Contract):
    schema_version: Annotated[int, Field(ge=1)] = 1
    kind: NonEmpty = "phase9-companyyear-runtime-failure"
    execution_id: NonEmpty
    partition: NonEmpty
    company_id: NonEmpty
    corpus_digest: Digest
    runtime_digest: Digest
    configuration_digest: Digest
    database_identity: Digest
    stage: NonEmpty
    error_type: NonEmpty
    error_message: str
    traceback: str
    next_ordinal: Annotated[int, Field(ge=1)] | None = None
    counters: dict[str, JsonValue] | None = None
    state_saved: bool
    database_retained: bool
    portable_state: PortableStateReceipt | None = None
    database_snapshot: DatabaseSnapshotReceipt | None = None
    preservation_errors: tuple[NonEmpty, ...] = ()
    failed_at: datetime
    external_model_calls: Annotated[int, Field(ge=0)] = 0
    live_llm_tests_run: bool = False
    model_usage: UsageAccounting = UsageAccounting()
    model_call_log_path: str | None = None
    physical_call_limit: Annotated[int, Field(ge=0)] = 0

    def digest(self) -> str:
        return json_digest(self.model_dump(mode="json"))


class SavedCompanyQuestionReceipt(Contract):
    schema_version: Annotated[int, Field(ge=1)] = 1
    kind: NonEmpty = "phase9-companyyear-saved-state-question"
    execution_id: NonEmpty
    database_identity: Digest
    tenant_id: TenantId
    state_next_ordinal: Annotated[int, Field(ge=1)]
    question_run_id: NonEmpty
    question: NonEmpty
    principal_compartments: tuple[NonEmpty, ...]
    answer: dict[str, JsonValue] | None = None
    error_type: str | None = None
    error_message: str | None = None
    canonical_counts_before: dict[str, Annotated[int, Field(ge=0)]]
    canonical_counts_after: dict[str, Annotated[int, Field(ge=0)]]
    canonical_state_unchanged: bool
    provider_id: NonEmpty
    model_version: NonEmpty
    elapsed_ms: Annotated[float, Field(ge=0)]
    asked_at: datetime
    external_model_calls: Annotated[int, Field(ge=0)] = 0
    live_llm_tests_run: bool = False

    def digest(self) -> str:
        return json_digest(self.model_dump(mode="json"))


class CorpusExecutionJournal:
    """Append-only JSONL journal with idempotent event IDs and fsync durability."""

    def __init__(self, path: Path, execution_id: str) -> None:
        self.path = path
        self.execution_id = execution_id
        self._event_ids: set[str] = set()
        self._last_sequence = 0
        self._pending_signal_events: dict[str, CorpusExecutionEvent] = {}
        if path.exists():
            for event in _iter_raw_execution_events(path):
                if event.execution_id != execution_id:
                    raise ValueError("execution journal belongs to a different execution")
                if event.event_id in self._event_ids:
                    raise ValueError("execution journal contains a duplicate event ID")
                if event.sequence <= self._last_sequence:
                    raise ValueError("execution journal sequence is not strictly increasing")
                self._event_ids.add(event.event_id)
                self._last_sequence = event.sequence
                self._track_signal_trace(event)

    def append(
        self,
        event_type: str,
        status: str,
        *,
        event_id: str | None = None,
        corpus_time: datetime | None = None,
        ordinal: int | None = None,
        signal_id: str | None = None,
        details: Mapping[str, JsonValue] | None = None,
    ) -> CorpusExecutionEvent:
        stable_id = event_id or f"event-{self._last_sequence + 1:012d}"
        if stable_id in self._event_ids:
            for event in _iter_raw_execution_events(self.path):
                if event.event_id == stable_id:
                    return event
            raise AssertionError("known journal event was not readable")
        event = CorpusExecutionEvent(
            sequence=self._last_sequence + 1,
            event_id=stable_id,
            execution_id=self.execution_id,
            event_type=event_type,
            status=status,
            observed_at=datetime.now(UTC),
            corpus_time=corpus_time,
            ordinal=ordinal,
            signal_id=signal_id,
            details=dict(details or {}),
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(event.model_dump_json() + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        self._event_ids.add(stable_id)
        self._last_sequence = event.sequence
        self._track_signal_trace(event)
        return event

    def pending_signal_events(self) -> tuple[CorpusExecutionEvent, ...]:
        return tuple(self._pending_signal_events.values())

    def _event(self, event_id: str) -> CorpusExecutionEvent | None:
        """Return one exact durable event without weakening append-only identity."""

        if event_id not in self._event_ids:
            return None
        for event in _iter_raw_execution_events(self.path):
            if event.event_id == event_id:
                return event
        raise AssertionError("known journal event was not readable")

    def _track_signal_trace(self, event: CorpusExecutionEvent) -> None:
        if event.signal_id is None:
            return
        if event.event_type == "signal_processed":
            self._pending_signal_events[event.signal_id] = event
        elif event.event_type == "runtime_trace":
            self._pending_signal_events.pop(event.signal_id, None)


def _iter_raw_execution_events(path: Path) -> Iterator[CorpusExecutionEvent]:
    if not path.exists():
        return
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            try:
                yield CorpusExecutionEvent.model_validate_json(line)
            except Exception as error:
                raise ValueError(
                    f"invalid execution journal record at {path}:{line_number}"
                ) from error


def iter_execution_events(path: Path) -> Iterator[CorpusExecutionEvent]:
    """Read logical events while transparently hydrating batch-trace references."""

    batch_traces: dict[str, dict[str, JsonValue]] = {}
    for event in _iter_raw_execution_events(path):
        if event.event_type == "runtime_batch_trace":
            batch_traces[event.event_id] = event.details
            continue
        if event.event_type != "runtime_trace":
            yield event
            continue
        batch_trace_event_id = event.details.get("batch_trace_event_id")
        if not isinstance(batch_trace_event_id, str):
            yield event
            continue
        shared = batch_traces.get(batch_trace_event_id)
        if shared is None:
            raise ValueError(f"runtime trace references missing batch trace {batch_trace_event_id}")
        evidence_id = event.details.get("evidence_id")
        if not isinstance(evidence_id, str):
            raise ValueError("runtime trace reference lacks its Evidence ID")
        details = dict(shared)
        details.pop("evidence_ids", None)
        details["evidence_id"] = evidence_id
        details["batch_trace_event_id"] = batch_trace_event_id
        for key in ("assimilation_batches", "assimilation_jobs", "evidence_propositions"):
            rows = shared.get(key)
            if isinstance(rows, list):
                details[key] = [
                    row
                    for row in rows
                    if isinstance(row, dict) and row.get("evidence_id") == evidence_id
                ]
        for key in ("reconciliation", "reconciliation_admissions"):
            rows = shared.get(key)
            if isinstance(rows, list):
                details[key] = [
                    row
                    for row in rows
                    if isinstance(row, dict)
                    and evidence_id
                    in (row.get("old_head_evidence_id"), row.get("new_head_evidence_id"))
                ]
        yield event.model_copy(update={"details": details})


def load_model_call_records(path: Path) -> tuple[EvaluationCallRecord, ...]:
    if not path.exists():
        return ()
    records: list[EvaluationCallRecord] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            try:
                payload = json.loads(line)
                record = EvaluationCallRecord(
                    ordinal=int(payload["ordinal"]),
                    semantic_phase=str(payload["semantic_phase"]),
                    semantic_request_characters=int(payload["semantic_request_characters"]),
                    rendered_prompt_characters=int(payload["rendered_prompt_characters"]),
                    usage=UsageAccounting.model_validate(payload["usage"]),
                    succeeded=bool(payload["succeeded"]),
                    token_counts_are_estimates=bool(payload["token_counts_are_estimates"]),
                    response_kind=payload.get("response_kind"),
                    error_type=payload.get("error_type"),
                    failure_category=payload.get("failure_category"),
                    prompt_component_sizes=(
                        None
                        if payload.get("prompt_component_sizes") is None
                        else PromptComponentSizes(
                            **{
                                key: int(value)
                                for key, value in payload["prompt_component_sizes"].items()
                            }
                        )
                    ),
                    semantic_run_id=payload.get("semantic_run_id"),
                )
            except Exception as error:
                raise ValueError(f"invalid model call record at {path}:{line_number}") from error
            if record.ordinal != len(records) + 1:
                raise ValueError("model call record ordinals must be contiguous")
            records.append(record)
    return tuple(records)


def append_model_call_record(path: Path, record: EvaluationCallRecord) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "ordinal": record.ordinal,
        "semantic_phase": record.semantic_phase,
        "semantic_request_characters": record.semantic_request_characters,
        "rendered_prompt_characters": record.rendered_prompt_characters,
        "provider_projection_characters": (
            record.semantic_request_characters
            if record.prompt_component_sizes is None
            else record.prompt_component_sizes.provider_projection
        ),
        "rendering_overhead_characters": (
            0
            if record.prompt_component_sizes is None
            else record.prompt_component_sizes.provider_wrapper
        ),
        "projection_savings_characters": max(
            0,
            record.semantic_request_characters
            - (
                record.semantic_request_characters
                if record.prompt_component_sizes is None
                else record.prompt_component_sizes.provider_projection
            ),
        ),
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
        "recorded_at": datetime.now(UTC),
    }
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(payload, sort_keys=True, default=_json_default) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def model_call_summary(records: tuple[EvaluationCallRecord, ...]) -> dict[str, JsonValue]:
    usage = UsageAccounting()
    component_totals: Counter[str] = Counter()
    failure_categories: Counter[str] = Counter()
    for record in records:
        usage = usage.plus(record.usage)
        if record.prompt_component_sizes is not None:
            component_totals.update(record.prompt_component_sizes.__dict__)
        if not record.succeeded:
            failure_categories[record.failure_category or "legacy_unclassified"] += 1
    return {
        "physical_calls": len(records),
        "succeeded_calls": sum(item.succeeded for item in records),
        "failed_calls": sum(not item.succeeded for item in records),
        "search_responses": sum(item.response_kind == "search" for item in records),
        "finalization_responses": sum(item.response_kind == "finalization" for item in records),
        "semantic_request_characters": sum(item.semantic_request_characters for item in records),
        "rendered_prompt_characters": sum(item.rendered_prompt_characters for item in records),
        "prompt_component_characters": dict(sorted(component_totals.items())),
        "failure_categories": dict(sorted(failure_categories.items())),
        "usage": usage.model_dump(mode="json"),
        "token_counts_are_estimates": True,
    }


def diagnostic_report(
    event_log_path: Path,
    *,
    table_rows: Mapping[str, int] | None = None,
    database_semantics: Mapping[str, JsonValue] | None = None,
) -> dict[str, JsonValue]:
    """Derive compact counts, source breakdowns, and latency distributions from the journal."""

    events = tuple(iter_execution_events(event_log_path))
    signal_roles = {
        event.signal_id: role
        for event in events
        if event.event_type == "signal_processed"
        and event.signal_id is not None
        and isinstance((normalized := event.details.get("normalized")), dict)
        and isinstance((role := normalized.get("role")), str)
    }
    return _diagnostic_report(events, signal_roles, table_rows, database_semantics)


def canary_batch_observations(
    event_log_path: Path,
    *,
    model_call_records: tuple[EvaluationCallRecord, ...] = (),
    durable_fact_counts: Mapping[str, tuple[int, int]] | None = None,
) -> tuple[CanaryBatchObservation, ...]:
    """Reconstruct completed CompanyYear assimilation batches from durable journal receipts."""

    events = tuple(iter_execution_events(event_log_path))
    signals = {
        event.signal_id: (
            event.ordinal,
            normalized.get("role"),
            normalized.get("content_characters"),
        )
        for event in events
        if event.event_type == "signal_processed"
        and event.signal_id is not None
        and event.ordinal is not None
        and isinstance((normalized := event.details.get("normalized")), dict)
    }
    prompts_by_run: defaultdict[str, list[int]] = defaultdict(list)
    for record in model_call_records:
        if record.semantic_run_id is not None:
            prompts_by_run[record.semantic_run_id].append(record.rendered_prompt_characters)
    batches: dict[str, dict[str, Any]] = {}
    for event in events:
        if event.event_type != "runtime_trace" or event.signal_id not in signals:
            continue
        rows = event.details.get("assimilation_batches")
        if not isinstance(rows, list):
            continue
        complete = next(
            (
                row
                for row in rows
                if isinstance(row, dict)
                and row.get("batch_status") == "complete"
                and isinstance(row.get("batch_id"), str)
            ),
            None,
        )
        if complete is None:
            continue
        batch_id = complete["batch_id"]
        assert isinstance(batch_id, str)
        run_id = complete.get("semantic_run_id")
        batch = batches.setdefault(
            batch_id,
            {
                "run_id": run_id,
                "signal_ids": set(),
                "actions": {},
                "created": set(),
                "meanings": {},
                "basis_by_proposition": defaultdict(set),
                "attempts": None,
                "state_quality": None,
            },
        )
        batch["signal_ids"].add(event.signal_id)
        actions = event.details.get("memory_actions")
        if isinstance(actions, list):
            for action in actions:
                if not isinstance(action, dict):
                    continue
                commit_id = action.get("commit_id")
                ordinal = action.get("ordinal")
                if isinstance(commit_id, str) and isinstance(ordinal, int):
                    batch["actions"][(commit_id, ordinal)] = action
                created = action.get("created_proposition_id")
                if isinstance(created, str):
                    batch["created"].add(created)
        links = event.details.get("evidence_propositions")
        if isinstance(links, list):
            for link in links:
                if not isinstance(link, dict):
                    continue
                proposition_id = link.get("proposition_id")
                if not isinstance(proposition_id, str):
                    continue
                meaning = link.get("meaning")
                if isinstance(meaning, str):
                    batch["meanings"][proposition_id] = meaning
                if link.get("role") == "basis":
                    batch["basis_by_proposition"][proposition_id].add(event.signal_id)
        attempts = event.details.get("semantic_attempts")
        if batch["attempts"] is None and isinstance(attempts, list):
            batch["attempts"] = [item for item in attempts if isinstance(item, dict)]
        state_quality = event.details.get("object_state_quality")
        if batch["state_quality"] is None and isinstance(state_quality, dict):
            batch["state_quality"] = state_quality

    observations: list[CanaryBatchObservation] = []
    fact_counts = durable_fact_counts or {}
    for batch_id, batch in batches.items():
        signal_ids = batch["signal_ids"]
        signal_rows = [signals[signal_id] for signal_id in signal_ids]
        ordinals = [row[0] for row in signal_rows]
        routine_ids = {signal_id for signal_id in signal_ids if signals[signal_id][1] == "routine"}
        retained_routine = {
            signal_id
            for proposition_id in batch["created"]
            for signal_id in batch["basis_by_proposition"].get(proposition_id, set())
            if signal_id in routine_ids
        }
        created = batch["created"]
        meanings = batch["meanings"]
        persisted_attempts = cast(list[dict[str, Any]], batch["attempts"] or [])
        repair_drift = observations_from_persisted_attempts(persisted_attempts)
        citation_counts = _accepted_action_citation_counts(persisted_attempts)
        actions_by_identity = cast(dict[tuple[str, int], dict[str, Any]], batch["actions"])
        created_action_ordinals = sorted(
            int(action["ordinal"])
            for action in actions_by_identity.values()
            if isinstance(action.get("created_proposition_id"), str)
        )
        created_citation_counts = [
            citation_counts[ordinal - 1]
            for ordinal in created_action_ordinals
            if 0 < ordinal <= len(citation_counts)
        ]
        expected, captured = fact_counts.get(batch_id, (0, 0))
        run_id = batch["run_id"]
        state_quality = cast(dict[str, Any], batch["state_quality"] or {})
        routine_characters = 0
        for signal_id in routine_ids:
            characters = signals[signal_id][2]
            if isinstance(characters, int) and not isinstance(characters, bool):
                routine_characters += characters
        observations.append(
            CanaryBatchObservation(
                batch_id=batch_id,
                first_ordinal=min(ordinals),
                last_ordinal=max(ordinals),
                routine_evidence_count=len(routine_ids),
                routine_evidence_with_basis_count=len(retained_routine),
                routine_evidence_characters=routine_characters,
                new_proposition_count=len(created),
                new_proposition_characters=sum(
                    len(meanings[proposition_id])
                    for proposition_id in created
                    if proposition_id in meanings
                ),
                single_evidence_propositions=sum(count == 1 for count in created_citation_counts),
                multi_evidence_propositions=sum(count > 1 for count in created_citation_counts),
                action_count=len(actions_by_identity),
                semantic_repair_count=sum(
                    item.error_code.startswith("semantic_repair[") for item in repair_drift
                ),
                repair_topology_drift_count=sum(
                    not item.topology_preserved for item in repair_drift
                ),
                state_effect_count=_nonnegative_int(state_quality, "state_effect_count"),
                state_perspective_required_count=_nonnegative_int(
                    state_quality, "state_perspective_required_count"
                ),
                state_unqualified_perspective_count=_nonnegative_int(
                    state_quality, "state_unqualified_perspective_count"
                ),
                state_multi_status_context_count=_nonnegative_int(
                    state_quality, "state_multi_status_context_count"
                ),
                state_unresolved_multi_status_count=_nonnegative_int(
                    state_quality, "state_unresolved_multi_status_count"
                ),
                state_noise_copy_count=_nonnegative_int(state_quality, "state_noise_copy_count"),
                state_redundant_write_count=_nonnegative_int(
                    state_quality, "state_redundant_write_count"
                ),
                state_active_dimension_loss_count=_nonnegative_int(
                    state_quality, "state_active_dimension_loss_count"
                ),
                state_unlabeled_active_entry_count=_nonnegative_int(
                    state_quality, "state_unlabeled_active_entry_count"
                ),
                state_exact_dimension_collision_count=_nonnegative_int(
                    state_quality, "state_exact_dimension_collision_count"
                ),
                rendered_prompt_characters=(
                    () if not isinstance(run_id, str) else tuple(prompts_by_run.get(run_id, ()))
                ),
                expected_durable_facts=expected,
                captured_durable_facts=captured,
            )
        )
    return tuple(sorted(observations, key=lambda item: (item.first_ordinal, item.batch_id)))


def _nonnegative_int(values: Mapping[str, Any], key: str) -> int:
    value = values.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def _accepted_action_citation_counts(attempts: list[dict[str, Any]]) -> tuple[int, ...]:
    for attempt in reversed(attempts):
        if attempt.get("error_code") is not None:
            continue
        response_json = attempt.get("response_json")
        if not isinstance(response_json, dict):
            continue
        try:
            response = SemanticTurnResponse.model_validate_json(
                json.dumps(response_json, separators=(",", ":"))
            )
        except ValueError:
            continue
        actions = tuple(
            call
            for call in response.calls
            if isinstance(call, (RememberCall, ReplaceCall, SameAsCall, RetireCall))
        )
        counts: list[int] = []
        for action in actions:
            if isinstance(action, SameAsCall):
                counts.append(len(action.evidence_handles))
            else:
                language = action.reason if isinstance(action, RetireCall) else action.statement
                counts.append(len(citation_tokens(language)))
        return tuple(counts)
    return ()


def _accepted_multi_evidence_memory_actions(attempts: list[dict[str, Any]]) -> int:
    for attempt in reversed(attempts):
        if attempt.get("error_code") is not None:
            continue
        response_json = attempt.get("response_json")
        if not isinstance(response_json, dict):
            continue
        try:
            response = SemanticTurnResponse.model_validate_json(
                json.dumps(response_json, separators=(",", ":"))
            )
        except ValueError:
            continue
        actions = tuple(
            call
            for call in response.calls
            if isinstance(call, (RememberCall, ReplaceCall, SameAsCall, RetireCall))
        )
        return sum(
            isinstance(action, (RememberCall, ReplaceCall))
            and len(citation_tokens(action.statement)) > 1
            for action in actions
        )
    return 0


def _diagnostic_report(
    events: tuple[CorpusExecutionEvent, ...],
    signal_roles: Mapping[str, str],
    table_rows: Mapping[str, int] | None,
    database_semantics: Mapping[str, JsonValue] | None = None,
) -> dict[str, JsonValue]:
    event_types: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()
    provider_counts: Counter[str] = Counter()
    signal_role_counts: Counter[str] = Counter()
    author_reference_dispositions: Counter[str] = Counter()
    binding_resolution_bases: Counter[str] = Counter()
    memory_edit_kinds: Counter[str] = Counter()
    semantic_terminal_dispositions: Counter[str] = Counter()
    investigation_effect_counts: Counter[str] = Counter()
    investigation_open_backlogs: list[int] = []
    investigation_resolution_distances: list[float] = []
    proposition_link_roles_by_signal_role: defaultdict[str, Counter[str]] = defaultdict(Counter)
    dispositions: Counter[str] = Counter()
    routes: Counter[str] = Counter()
    durations: defaultdict[str, list[float]] = defaultdict(list)
    content_characters_by_role: defaultdict[str, list[float]] = defaultdict(list)
    failures: list[JsonValue] = []
    resource_samples: list[dict[str, JsonValue]] = []
    seen_memory_actions: set[tuple[str, int]] = set()
    seen_semantic_runs: set[str] = set()
    seen_proposition_links: set[tuple[str, str, str]] = set()
    seen_resolved_investigations: set[str] = set()
    routine_proposition_ids: set[str] = set()
    repair_attempts_by_run: dict[str, list[dict[str, Any]]] = {}
    run_role_counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for event in events:
        if event.event_type != "runtime_trace" or event.signal_id is None:
            continue
        runs = event.details.get("semantic_runs")
        if not isinstance(runs, list):
            continue
        current_role = signal_roles.get(event.signal_id, "unknown")
        for run in runs:
            if not isinstance(run, dict):
                continue
            semantic_run_id = run.get("semantic_run_id")
            if isinstance(semantic_run_id, str):
                run_role_counts[semantic_run_id][current_role] += 1
    for event in events:
        event_types[event.event_type] += 1
        statuses[event.status] += 1
        if event.status == "failed":
            failures.append(event.model_dump(mode="json"))
        resources = event.details.get("process_resources")
        if isinstance(resources, dict):
            resource_samples.append(resources)
        if event.event_type == "runtime_trace":
            semantic_attempts = event.details.get("semantic_attempts")
            if isinstance(semantic_attempts, list):
                for attempt in semantic_attempts:
                    if not isinstance(attempt, dict):
                        continue
                    run_id = attempt.get("semantic_run_id")
                    if not isinstance(run_id, str) or run_id in repair_attempts_by_run:
                        continue
                    repair_attempts_by_run[run_id] = [
                        item
                        for item in semantic_attempts
                        if isinstance(item, dict) and item.get("semantic_run_id") == run_id
                    ]
            _collect_runtime_diagnostics(
                event,
                signal_roles,
                seen_memory_actions,
                seen_semantic_runs,
                seen_proposition_links,
                memory_edit_kinds,
                semantic_terminal_dispositions,
                proposition_link_roles_by_signal_role,
                investigation_effect_counts,
                investigation_open_backlogs,
                run_role_counts,
                routine_proposition_ids,
            )
            investigations = event.details.get("investigations")
            if isinstance(investigations, list):
                for investigation in investigations:
                    if not isinstance(investigation, dict):
                        continue
                    investigation_id = investigation.get("investigation_id")
                    if not isinstance(investigation_id, str):
                        continue
                    created = investigation.get("created_evidence_sequence")
                    evaluated = investigation.get("last_evaluated_evidence_sequence")
                    if (
                        investigation.get("status") == "resolved"
                        and investigation_id not in seen_resolved_investigations
                        and isinstance(created, int)
                        and not isinstance(created, bool)
                        and isinstance(evaluated, int)
                        and not isinstance(evaluated, bool)
                    ):
                        seen_resolved_investigations.add(investigation_id)
                        investigation_resolution_distances.append(float(evaluated - created))
        if event.event_type != "signal_processed":
            _collect_durations(event.details.get("durations_ms"), durations)
            continue
        source = event.details.get("source")
        if isinstance(source, dict):
            source_key = source.get("source_key")
            provider_name = source.get("provider_name")
            if isinstance(source_key, str):
                source_counts[source_key] += 1
            if isinstance(provider_name, str):
                provider_counts[provider_name] += 1
        evidence = event.details.get("evidence")
        if isinstance(evidence, dict):
            disposition = evidence.get("disposition")
            route = evidence.get("semantic_route")
            if isinstance(disposition, str):
                dispositions[disposition] += 1
            if isinstance(route, str):
                routes[route] += 1
        normalized = event.details.get("normalized")
        if isinstance(normalized, dict):
            normalized_role = normalized.get("role")
            content_characters = normalized.get("content_characters")
            if isinstance(normalized_role, str):
                signal_role_counts[normalized_role] += 1
                if isinstance(content_characters, (int, float)) and not isinstance(
                    content_characters, bool
                ):
                    content_characters_by_role[normalized_role].append(float(content_characters))
        author_identity = event.details.get("author_identity")
        if isinstance(author_identity, dict):
            author_disposition = author_identity.get("disposition")
            if isinstance(author_disposition, str):
                author_reference_dispositions[author_disposition] += 1
        bindings = event.details.get("bindings")
        if isinstance(bindings, list):
            for binding in bindings:
                if not isinstance(binding, dict):
                    continue
                resolution_basis = binding.get("resolution_basis")
                if isinstance(resolution_basis, str):
                    binding_resolution_bases[resolution_basis] += 1
        _collect_durations(event.details.get("durations_ms"), durations)
    repair_observations = tuple(
        observation
        for attempts in repair_attempts_by_run.values()
        for observation in observations_from_persisted_attempts(attempts)
    )
    return {
        "schema_version": 1,
        "event_count": len(events),
        "event_type_counts": dict(sorted(event_types.items())),
        "status_counts": dict(sorted(statuses.items())),
        "source_counts": dict(sorted(source_counts.items())),
        "provider_counts": dict(sorted(provider_counts.items())),
        "signal_role_counts": dict(sorted(signal_role_counts.items())),
        "content_characters_by_signal_role": {
            name: _distribution(values)
            for name, values in sorted(content_characters_by_role.items())
        },
        "author_reference_dispositions": dict(sorted(author_reference_dispositions.items())),
        "binding_resolution_bases": dict(sorted(binding_resolution_bases.items())),
        "evidence_dispositions": dict(sorted(dispositions.items())),
        "semantic_routes": dict(sorted(routes.items())),
        "semantic_terminal_dispositions": dict(sorted(semantic_terminal_dispositions.items())),
        "memory_edit_kinds": dict(sorted(memory_edit_kinds.items())),
        "investigation_frontier": {
            **{name: investigation_effect_counts[name] for name in _INVESTIGATION_COUNTERS},
            "routine_propositions": len(routine_proposition_ids),
            "resolution_evidence_distance": (
                _distribution(investigation_resolution_distances)
                if investigation_resolution_distances
                else {"count": 0}
            ),
            "open_investigation_backlog": (
                investigation_open_backlogs[-1] if investigation_open_backlogs else 0
            ),
        },
        "proposition_link_roles_by_signal_role": {
            role: dict(sorted(counts.items()))
            for role, counts in sorted(proposition_link_roles_by_signal_role.items())
        },
        "repair_drift": {
            "summary": summarize_repair_drift(repair_observations),
            "observations": [item.model_dump(mode="json") for item in repair_observations],
        },
        "duration_ms": {name: _distribution(values) for name, values in sorted(durations.items())},
        "database_table_rows": dict(sorted((table_rows or {}).items())),
        "authoritative_database_semantics": dict(sorted((database_semantics or {}).items())),
        "process_resources": {
            "sample_count": len(resource_samples),
            "last": resource_samples[-1] if resource_samples else None,
            "maximum_resident_set_size_native_units": max(
                (
                    value
                    for item in resource_samples
                    if isinstance(
                        (value := item.get("max_resident_set_size_native_units")),
                        (int, float),
                    )
                    and not isinstance(value, bool)
                ),
                default=None,
            ),
        },
        "failures": failures,
    }


def _collect_runtime_diagnostics(
    event: CorpusExecutionEvent,
    signal_roles: Mapping[str, str],
    seen_memory_actions: set[tuple[str, int]],
    seen_semantic_runs: set[str],
    seen_proposition_links: set[tuple[str, str, str]],
    memory_edit_kinds: Counter[str],
    semantic_terminal_dispositions: Counter[str],
    proposition_link_roles_by_signal_role: defaultdict[str, Counter[str]],
    investigation_effect_counts: Counter[str],
    investigation_open_backlogs: list[int],
    run_role_counts: Mapping[str, Counter[str]],
    routine_proposition_ids: set[str],
) -> None:
    """Count repeated batch traces once while preserving per-Evidence Proposition links."""

    actions = event.details.get("memory_actions")
    if isinstance(actions, list):
        for action in actions:
            if not isinstance(action, dict):
                continue
            commit_id = action.get("commit_id")
            ordinal = action.get("ordinal")
            edit_kind = action.get("edit_kind")
            if (
                isinstance(commit_id, str)
                and isinstance(ordinal, int)
                and not isinstance(ordinal, bool)
                and isinstance(edit_kind, str)
                and (commit_id, ordinal) not in seen_memory_actions
            ):
                seen_memory_actions.add((commit_id, ordinal))
                memory_edit_kinds[edit_kind] += 1
    runs = event.details.get("semantic_runs")
    if isinstance(runs, list):
        for run in runs:
            if not isinstance(run, dict):
                continue
            run_id = run.get("semantic_run_id")
            terminal = run.get("terminal_outcome")
            if not isinstance(run_id, str) or run_id in seen_semantic_runs:
                continue
            seen_semantic_runs.add(run_id)
            if isinstance(terminal, dict):
                disposition = terminal.get("disposition")
                if isinstance(disposition, str):
                    semantic_terminal_dispositions[disposition] += 1
                receipt = terminal.get("investigation_receipt")
                if isinstance(receipt, dict):
                    receipt_fields = {
                        "investigations_opened": "opened_investigation_ids",
                        "investigations_deduplicated": "deduplicated_investigation_ids",
                        "investigations_kept_open": "kept_open_investigation_ids",
                        "investigations_resolved": "resolved_investigation_ids",
                        "investigations_rejected": "rejected_investigation_ids",
                        "investigations_expired": "expired_investigation_ids",
                    }
                    for metric, field in receipt_fields.items():
                        identities = receipt.get(field)
                        if isinstance(identities, list):
                            investigation_effect_counts[metric] += len(identities)
                    opened = receipt.get("opened_investigation_ids")
                    roles = run_role_counts.get(run_id, Counter())
                    if isinstance(opened, list) and roles and set(roles) == {"routine"}:
                        investigation_effect_counts["routine_investigation_opened"] += len(opened)
                    backlog = receipt.get("open_investigation_backlog")
                    if isinstance(backlog, int) and not isinstance(backlog, bool):
                        investigation_open_backlogs.append(backlog)
                    settlements = receipt.get("settlements")
                    if isinstance(settlements, list):
                        for settlement in settlements:
                            if not isinstance(settlement, dict):
                                continue
                            durability = settlement.get("durability")
                            represented = settlement.get("represented_by_proposition_id")
                            if durability == "local_only":
                                investigation_effect_counts[
                                    "investigation_resolutions_local_only"
                                ] += 1
                            elif durability == "reusable_structure" and isinstance(
                                represented, str
                            ):
                                investigation_effect_counts[
                                    "investigation_resolutions_reusable_existing_memory"
                                ] += 1
                            elif durability == "reusable_structure":
                                investigation_effect_counts[
                                    "investigation_resolutions_reusable_with_memory_action"
                                ] += 1
                accounting = terminal.get("trigger_accounting")
                if isinstance(accounting, list):
                    investigation_effect_counts["evidence_contributed_to_investigation"] += sum(
                        isinstance(item, dict)
                        and item.get("disposition") == "contributed_to_investigation"
                        for item in accounting
                    )
                roles = run_role_counts.get(run_id, Counter())
                if (
                    terminal.get("disposition") == "completed_no_change"
                    and roles
                    and set(roles) == {"routine"}
                ):
                    investigation_effect_counts["routine_no_change"] += roles["routine"]
            context = run.get("investigation_context")
            if isinstance(context, dict):
                records = context.get("records")
                if isinstance(records, list):
                    investigation_effect_counts["investigations_activated"] += len(records)
                    investigation_effect_counts["investigation_activation_by_object"] += sum(
                        isinstance(item, dict) and item.get("matched_by_object") is True
                        for item in records
                    )
                    investigation_effect_counts["investigation_activation_by_lexical"] += sum(
                        isinstance(item, dict) and item.get("matched_by_lexical") is True
                        for item in records
                    )
                    for route, metric in {
                        "exact_focus": "investigation_activation_exact_focus",
                        "focus_resolution": "investigation_activation_focus_resolution",
                        "direct_lineage": "investigation_activation_direct_lineage",
                    }.items():
                        for item in records:
                            if not isinstance(item, dict):
                                continue
                            routes = item.get("activation_routes")
                            if isinstance(routes, list) and route in routes:
                                investigation_effect_counts[metric] += 1
                    search_count = run.get("search_count")
                    if (
                        records
                        and isinstance(search_count, int)
                        and not isinstance(search_count, bool)
                    ):
                        investigation_effect_counts["searches_from_activated_investigations"] += (
                            search_count
                        )
                    if (
                        records
                        and isinstance(terminal, dict)
                        and terminal.get("memory_commit") is not None
                    ):
                        commits = event.details.get("memory_commits")
                        commit_ids = (
                            {
                                item["commit_id"]
                                for item in commits
                                if isinstance(item, dict)
                                and item.get("semantic_run_id") == run_id
                                and isinstance(item.get("commit_id"), str)
                            }
                            if isinstance(commits, list)
                            else set()
                        )
                        actions = event.details.get("memory_actions")
                        investigation_effect_counts[
                            "memory_actions_from_activated_investigations"
                        ] += (
                            sum(
                                isinstance(item, dict) and item.get("commit_id") in commit_ids
                                for item in actions
                            )
                            if isinstance(actions, list)
                            else 0
                        )
                        attempts = event.details.get("semantic_attempts")
                        if isinstance(attempts, list):
                            investigation_effect_counts[
                                "multi_evidence_propositions_from_investigations"
                            ] += _accepted_multi_evidence_memory_actions(
                                [
                                    item
                                    for item in attempts
                                    if isinstance(item, dict)
                                    and item.get("semantic_run_id") == run_id
                                ]
                            )
                expired = context.get("expired_investigation_ids")
                if isinstance(expired, list) and not isinstance(
                    terminal.get("investigation_receipt") if isinstance(terminal, dict) else None,
                    dict,
                ):
                    investigation_effect_counts["investigations_expired"] += len(expired)
    if event.signal_id is None:
        return
    signal_role = signal_roles.get(event.signal_id, "unknown")
    links = event.details.get("evidence_propositions")
    if not isinstance(links, list):
        return
    for link in links:
        if not isinstance(link, dict):
            continue
        proposition_id = link.get("proposition_id")
        link_role = link.get("role")
        if not isinstance(proposition_id, str) or not isinstance(link_role, str):
            continue
        identity = (event.signal_id, proposition_id, link_role)
        if identity in seen_proposition_links:
            continue
        seen_proposition_links.add(identity)
        proposition_link_roles_by_signal_role[signal_role][link_role] += 1
        if signal_role == "routine" and link_role == "basis":
            routine_proposition_ids.add(proposition_id)


def tenant_table_counts(connect: ConnectionFactory, tenant_id: TenantId) -> dict[str, int]:
    with connect() as connection:
        tables = _tenant_tables(connection)
        counts: dict[str, int] = {}
        for schema_name, table_name in tables:
            query = sql.SQL("SELECT count(*) FROM {}.{} WHERE tenant_id = %s").format(
                sql.Identifier(schema_name),
                sql.Identifier(table_name),
            )
            row = connection.execute(query, (str(tenant_id),)).fetchone()
            assert row is not None
            counts[f"{schema_name}.{table_name}"] = int(row[0])
        return counts


def authoritative_database_semantics(
    connect: ConnectionFactory,
    tenant_id: TenantId,
) -> dict[str, JsonValue]:
    """Return quality counters whose authority is the retained database, not event aggregation."""

    with connect() as connection:
        memory_actions = {
            str(row[0]): int(row[1])
            for row in connection.execute(
                """
                SELECT action.edit_kind, count(*)
                FROM memory.memory_commit_actions AS action
                JOIN memory.memory_commits AS commit
                  ON commit.tenant_id = action.tenant_id
                 AND commit.commit_id = action.commit_id
                WHERE commit.tenant_id = %s
                GROUP BY action.edit_kind
                ORDER BY action.edit_kind
                """,
                (str(tenant_id),),
            ).fetchall()
        }
        proposition_evidence_roles = {
            str(row[0]): int(row[1])
            for row in connection.execute(
                """
                SELECT role, count(*)
                FROM memory.proposition_evidence
                WHERE tenant_id = %s
                GROUP BY role
                ORDER BY role
                """,
                (str(tenant_id),),
            ).fetchall()
        }
        investigation_statuses = {
            str(row[0]): int(row[1])
            for row in connection.execute(
                """
                SELECT status, count(*)
                FROM semantic_runs.investigations
                WHERE tenant_id = %s
                GROUP BY status
                ORDER BY status
                """,
                (str(tenant_id),),
            ).fetchall()
        }
    return {
        "memory_action_counts": cast(dict[str, JsonValue], memory_actions),
        "support_action_count": memory_actions.get("support", 0),
        "proposition_evidence_role_counts": cast(dict[str, JsonValue], proposition_evidence_roles),
        "investigation_status_counts": cast(dict[str, JsonValue], investigation_statuses),
    }


def canonical_table_counts(connect: ConnectionFactory, tenant_id: TenantId) -> dict[str, int]:
    with connect() as connection:
        counts: dict[str, int] = {}
        for schema_name, table_name in _CANONICAL_TABLES:
            query = sql.SQL("SELECT count(*) FROM {}.{} WHERE tenant_id = %s").format(
                sql.Identifier(schema_name),
                sql.Identifier(table_name),
            )
            row = connection.execute(query, (str(tenant_id),)).fetchone()
            assert row is not None
            counts[f"{schema_name}.{table_name}"] = int(row[0])
        return counts


def runtime_trace_for_evidence_batch(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    evidence_ids: tuple[str, ...],
) -> dict[str, JsonValue]:
    """Join one fixed batch of Evidence to shared workflow and Semantic receipts once."""

    if not evidence_ids or len(evidence_ids) != len(set(evidence_ids)):
        raise ValueError("runtime batch trace requires unique Evidence IDs")

    tenant = str(tenant_id)
    with connect() as connection:
        assimilation_batches = _json_rows(
            connection,
            """
            SELECT to_jsonb(record)
            FROM (
                SELECT b.batch_id, b.status AS batch_status, b.semantic_run_id,
                       m.evidence_id, m.ordinal AS member_ordinal, m.event_id, m.routed_at
                FROM workflow_assimilation.batch_members m
                JOIN workflow_assimilation.batches b
                  ON b.tenant_id = m.tenant_id AND b.batch_id = m.batch_id
                WHERE m.tenant_id = %s AND m.evidence_id = ANY(%s)
                ORDER BY m.ordinal
            ) AS record
            """,
            (tenant, list(evidence_ids)),
        )
        assimilation_batch_ids = sorted(
            {
                batch_id
                for row in assimilation_batches
                if isinstance((batch_id := row.get("batch_id")), str)
            }
        )
        assimilation_batch_attempts = (
            ()
            if not assimilation_batch_ids
            else _json_rows(
                connection,
                """
                SELECT to_jsonb(record)
                FROM (
                    SELECT batch_id, attempt_number, status AS attempt_status,
                           retrieval_snapshot, outcome, error_code, started_at, finished_at
                    FROM workflow_assimilation.batch_attempts
                    WHERE tenant_id = %s AND batch_id = ANY(%s)
                    ORDER BY batch_id, attempt_number
                ) AS record
                """,
                (tenant, assimilation_batch_ids),
            )
        )
        assimilation_jobs = _json_rows(
            connection,
            """
            SELECT to_jsonb(record)
            FROM (
                SELECT j.evidence_id, j.event_id, j.workflow_id, j.status AS job_status,
                       j.current_attempt, j.semantic_run_id, j.terminal_outcome,
                       a.attempt_number, a.status AS attempt_status,
                       a.retrieval_snapshot, a.outcome, a.error_code,
                       a.started_at, a.finished_at
                FROM workflow_assimilation.jobs j
                LEFT JOIN workflow_assimilation.attempts a
                  ON a.tenant_id = j.tenant_id AND a.event_id = j.event_id
                WHERE j.tenant_id = %s AND j.evidence_id = ANY(%s)
                ORDER BY j.evidence_id, a.attempt_number
            ) AS record
            """,
            (tenant, list(evidence_ids)),
        )
        reconciliation = _json_rows(
            connection,
            """
            SELECT to_jsonb(record)
            FROM (
                SELECT s.scope_id, s.status AS scope_status, s.trigger_kind,
                       s.generation, s.old_head_evidence_id, s.new_head_evidence_id,
                       t.impact_root_id, t.proposition_id AS target_proposition_id,
                       t.status AS target_status, t.last_outcome,
                       a.attempt_number, a.semantic_run_id,
                       a.status AS attempt_status, a.retrieval_snapshot,
                       a.outcome, a.error_code, a.started_at, a.finished_at
                FROM workflow_reconciliation.scopes s
                LEFT JOIN workflow_reconciliation.targets t
                  ON t.tenant_id = s.tenant_id AND t.scope_id = s.scope_id
                LEFT JOIN workflow_reconciliation.attempts a
                  ON a.tenant_id = t.tenant_id AND a.scope_id = t.scope_id
                 AND a.impact_root_id = t.impact_root_id
                WHERE s.tenant_id = %s
                  AND (
                      s.old_head_evidence_id = ANY(%s)
                      OR s.new_head_evidence_id = ANY(%s)
                  )
                ORDER BY s.scope_id, t.impact_root_id, a.attempt_number
            ) AS record
            """,
            (tenant, list(evidence_ids), list(evidence_ids)),
        )
        reconciliation_admissions = _json_rows(
            connection,
            """
            SELECT to_jsonb(record)
            FROM (
                SELECT s.scope_id, s.status AS scope_status, s.trigger_kind,
                       s.generation, s.old_head_evidence_id, s.new_head_evidence_id,
                       admission.status AS admission_status,
                       admission.last_outcome,
                       attempt.attempt_number, attempt.semantic_run_id,
                       attempt.status AS attempt_status, attempt.retrieval_snapshot,
                       attempt.outcome, attempt.error_code,
                       attempt.started_at, attempt.finished_at
                FROM workflow_reconciliation.scopes s
                JOIN workflow_reconciliation.admissions admission
                  ON admission.tenant_id = s.tenant_id
                 AND admission.scope_id = s.scope_id
                LEFT JOIN workflow_reconciliation.admission_attempts attempt
                  ON attempt.tenant_id = admission.tenant_id
                 AND attempt.scope_id = admission.scope_id
                 AND attempt.generation = admission.generation
                WHERE s.tenant_id = %s
                  AND (
                      s.old_head_evidence_id = ANY(%s)
                      OR s.new_head_evidence_id = ANY(%s)
                  )
                ORDER BY s.scope_id, admission.generation, attempt.attempt_number
            ) AS record
            """,
            (tenant, list(evidence_ids), list(evidence_ids)),
        )
        semantic_run_ids = sorted(
            {
                run_id
                for row in (
                    *assimilation_batches,
                    *assimilation_jobs,
                    *reconciliation,
                    *reconciliation_admissions,
                )
                if isinstance((run_id := row.get("semantic_run_id")), str)
            }
        )
        semantic_runs: tuple[dict[str, JsonValue], ...] = ()
        semantic_attempts: tuple[dict[str, JsonValue], ...] = ()
        semantic_searches: tuple[dict[str, JsonValue], ...] = ()
        investigations: tuple[dict[str, JsonValue], ...] = ()
        investigation_seeds: tuple[dict[str, JsonValue], ...] = ()
        memory_commits: tuple[dict[str, JsonValue], ...] = ()
        memory_actions: tuple[dict[str, JsonValue], ...] = ()
        object_state_effects: tuple[dict[str, JsonValue], ...] = ()
        if semantic_run_ids:
            semantic_runs = _json_rows(
                connection,
                """
                SELECT to_jsonb(record)
                FROM (
                    SELECT semantic_run_id, mode, request_digest, context_digest,
                           config_digest, provider_id, model_version, prompt_version,
                           protocol_version, retrieval_version, visible_handles,
                           investigation_context,
                           status, semantic_calls, search_count, repair_count,
                           terminal_outcome, created_at, updated_at
                    FROM semantic_runs.runs
                    WHERE tenant_id = %s AND semantic_run_id = ANY(%s)
                    ORDER BY semantic_run_id
                ) AS record
                """,
                (tenant, semantic_run_ids),
            )
            semantic_attempts = _json_rows(
                connection,
                """
                SELECT to_jsonb(record)
                FROM (
                    SELECT semantic_run_id, attempt_number, attempt_id,
                           request_digest, status, response_json, response_digest,
                           error_code, started_at, completed_at
                    FROM semantic_runs.attempts
                    WHERE tenant_id = %s AND semantic_run_id = ANY(%s)
                    ORDER BY semantic_run_id, attempt_number
                ) AS record
                """,
                (tenant, semantic_run_ids),
            )
            semantic_searches = _json_rows(
                connection,
                """
                SELECT to_jsonb(record)
                FROM (
                    SELECT semantic_run_id, search_ordinal, attempt_number,
                           request_json, request_digest, result_digest,
                           result_summary, completed_at
                    FROM semantic_runs.searches
                    WHERE tenant_id = %s AND semantic_run_id = ANY(%s)
                    ORDER BY semantic_run_id, search_ordinal
                ) AS record
                """,
                (tenant, semantic_run_ids),
            )
            object_state_effects = _json_rows(
                connection,
                """
                SELECT to_jsonb(record)
                FROM (
                    SELECT effect.semantic_run_id, effect.effect_digest,
                           effect.object_id, object.canonical_name,
                           effect.state_version, effect.prior_state_version,
                           COALESCE(
                               effect.summary,
                               (
                                   SELECT string_agg(
                                       entry.statement,
                                       E'\n' ORDER BY entry.entry_id
                                   )
                                   FROM semantic_runs.object_local_state_entry_versions AS entry
                                   WHERE entry.tenant_id = effect.tenant_id
                                     AND entry.entry_version_id = ANY(
                                         effect.active_entry_version_ids
                                     )
                               )
                           ) AS summary,
                           COALESCE(
                               prior.summary,
                               (
                                   SELECT string_agg(
                                       entry.statement,
                                       E'\n' ORDER BY entry.entry_id
                                   )
                                   FROM semantic_runs.object_local_state_entry_versions AS entry
                                   WHERE entry.tenant_id = prior.tenant_id
                                     AND entry.entry_version_id = ANY(
                                         prior.active_entry_version_ids
                                     )
                               )
                           ) AS prior_summary,
                           COALESCE(
                               (
                                   SELECT jsonb_agg(
                                       jsonb_build_object(
                                           'entry_version_id', entry.entry_version_id,
                                           'dimension', entry.dimension,
                                           'statement', entry.statement
                                       ) ORDER BY entry.entry_id
                                   )
                                   FROM semantic_runs.object_local_state_entry_versions AS entry
                                   WHERE entry.tenant_id = effect.tenant_id
                                     AND entry.entry_version_id = ANY(
                                         effect.active_entry_version_ids
                                     )
                               ),
                               '[]'::jsonb
                           ) AS active_entries,
                           COALESCE(
                               (
                                   SELECT jsonb_agg(
                                       jsonb_build_object(
                                           'entry_version_id', entry.entry_version_id,
                                           'dimension', entry.dimension,
                                           'statement', entry.statement
                                       ) ORDER BY entry.entry_id
                                   )
                                   FROM semantic_runs.object_local_state_entry_versions AS entry
                                   WHERE entry.tenant_id = prior.tenant_id
                                     AND entry.entry_version_id = ANY(
                                         prior.active_entry_version_ids
                                     )
                               ),
                               '[]'::jsonb
                           ) AS prior_active_entries,
                           ARRAY(
                               SELECT DISTINCT descriptor.source_type
                               FROM unnest(effect.supporting_evidence_ids) AS support(evidence_id)
                               JOIN evidence.items AS evidence
                                 ON evidence.tenant_id = effect.tenant_id
                                AND evidence.evidence_id = support.evidence_id
                               JOIN evidence.source_descriptors AS descriptor
                                 ON descriptor.tenant_id = evidence.tenant_id
                                AND descriptor.source_instance_id = evidence.source_instance_id
                                AND descriptor.descriptor_version =
                                    evidence.source_descriptor_version
                               ORDER BY descriptor.source_type
                           ) AS source_types,
                           ARRAY(
                               SELECT DISTINCT descriptor.authority_notes
                               FROM unnest(effect.supporting_evidence_ids) AS support(evidence_id)
                               JOIN evidence.items AS evidence
                                 ON evidence.tenant_id = effect.tenant_id
                                AND evidence.evidence_id = support.evidence_id
                               JOIN evidence.source_descriptors AS descriptor
                                 ON descriptor.tenant_id = evidence.tenant_id
                                AND descriptor.source_instance_id = evidence.source_instance_id
                                AND descriptor.descriptor_version =
                                    evidence.source_descriptor_version
                               ORDER BY descriptor.authority_notes
                           ) AS authority_notes,
                           ARRAY(
                               SELECT DISTINCT actor.canonical_name
                               FROM unnest(effect.supporting_evidence_ids) AS support(evidence_id)
                               JOIN objects.evidence_object_postings AS posting
                                 ON posting.tenant_id = effect.tenant_id
                                AND posting.evidence_id = support.evidence_id
                                AND posting.valid_until_binding_sequence IS NULL
                               JOIN objects.objects AS actor
                                 ON actor.tenant_id = posting.tenant_id
                                AND actor.object_id = posting.object_id
                                AND actor.object_kind = 'person'
                               ORDER BY actor.canonical_name
                           ) AS actor_names,
                           ARRAY(
                               SELECT evidence.content
                               FROM unnest(effect.supporting_evidence_ids) AS support(evidence_id)
                               JOIN evidence.items AS evidence
                                 ON evidence.tenant_id = effect.tenant_id
                                AND evidence.evidence_id = support.evidence_id
                               ORDER BY evidence.evidence_sequence
                           ) AS supporting_contents
                    FROM semantic_runs.object_local_state_effects AS effect
                    JOIN objects.objects AS object
                      ON object.tenant_id = effect.tenant_id
                     AND object.object_id = effect.object_id
                    LEFT JOIN semantic_runs.object_local_state_effects AS prior
                      ON prior.tenant_id = effect.tenant_id
                     AND prior.object_id = effect.object_id
                     AND prior.access_scope_digest = effect.access_scope_digest
                     AND prior.state_version = effect.prior_state_version
                    WHERE effect.tenant_id = %s
                      AND effect.semantic_run_id = ANY(%s)
                    ORDER BY effect.semantic_run_id, effect.effect_ordinal
                ) AS record
                """,
                (tenant, semantic_run_ids),
            )
            investigation_v2_projection = (
                """
                           frontier_contract_version, materiality, resolution_need,
                           focus_object_ids, working_state, next_needed,
                           state_evidence_ids, progress_count, no_progress_count,
                           last_progress_evidence_sequence,
                """
                if _column_exists(
                    connection,
                    "semantic_runs",
                    "investigations",
                    "frontier_contract_version",
                )
                else """
                           1 AS frontier_contract_version,
                           NULL::text AS materiality, NULL::text AS resolution_need,
                           '{}'::text[] AS focus_object_ids,
                           NULL::text AS working_state, NULL::text AS next_needed,
                           '{}'::text[] AS state_evidence_ids,
                           0 AS progress_count, 0 AS no_progress_count,
                           NULL::bigint AS last_progress_evidence_sequence,
                """
            )
            investigation_state_access_projection = (
                "state_access_compartments,"
                if _column_exists(
                    connection, "semantic_runs", "investigations", "state_access_compartments"
                )
                else ""
            )
            investigation_supersession_projection = (
                "superseded_by_investigation_id,"
                if _column_exists(
                    connection, "semantic_runs", "investigations", "superseded_by_investigation_id"
                )
                else "NULL::text AS superseded_by_investigation_id,"
            )
            investigation_settlement_projection = (
                """
                           close_durability, represented_by_proposition_id,
                """
                if _column_exists(
                    connection,
                    "semantic_runs",
                    "investigations",
                    "close_durability",
                )
                else """
                           NULL::text AS close_durability,
                           NULL::text AS represented_by_proposition_id,
                """
            )
            investigations = _json_rows(
                connection,
                f"""
                SELECT to_jsonb(record)
                FROM (
                    SELECT investigation_id, question, normalized_question,
                           {investigation_v2_projection}
                           status,
                           access_compartments, {investigation_state_access_projection}
                           created_by_run, creation_ordinal,
                           created_at, created_evidence_sequence,
                           last_matched_evidence_sequence,
                           last_evaluated_evidence_sequence,
                           expires_after_evidence_sequence, closed_by_run, closed_at,
                           close_reason,
                           {investigation_settlement_projection}
                           {investigation_supersession_projection}
                           last_effect_run, last_effect_ordinal,
                           last_effect_disposition, last_effect_digest
                    FROM semantic_runs.investigations
                    WHERE tenant_id = %s
                      AND (
                          created_by_run = ANY(%s)
                          OR closed_by_run = ANY(%s)
                          OR last_effect_run = ANY(%s)
                      )
                    ORDER BY investigation_id
                ) AS record
                """,
                (tenant, semantic_run_ids, semantic_run_ids, semantic_run_ids),
            )
            investigation_ids = [
                investigation_id
                for row in investigations
                if isinstance(
                    (investigation_id := row.get("investigation_id")),
                    str,
                )
            ]
            if investigation_ids:
                investigation_seeds = _json_rows(
                    connection,
                    """
                    SELECT to_jsonb(record)
                    FROM (
                        SELECT investigation_id, evidence_id, evidence_sequence
                        FROM semantic_runs.investigation_seed_evidence
                        WHERE tenant_id = %s AND investigation_id = ANY(%s)
                        ORDER BY investigation_id, evidence_sequence, evidence_id
                    ) AS record
                    """,
                    (tenant, investigation_ids),
                )
            memory_commits = _json_rows(
                connection,
                """
                SELECT to_jsonb(record)
                FROM (
                    SELECT commit_id, semantic_run_id, request_digest, batch_digest,
                           semantic_version, created_proposition_ids,
                           affected_proposition_ids, committed_at
                    FROM memory.memory_commits
                    WHERE tenant_id = %s AND semantic_run_id = ANY(%s)
                    ORDER BY semantic_version
                ) AS record
                """,
                (tenant, semantic_run_ids),
            )
            commit_ids = [
                commit_id
                for row in memory_commits
                if isinstance((commit_id := row.get("commit_id")), str)
            ]
            if commit_ids:
                memory_actions = _json_rows(
                    connection,
                    """
                    SELECT to_jsonb(record)
                    FROM (
                        SELECT commit_id, ordinal, edit_kind,
                               target_proposition_id, created_proposition_id
                        FROM memory.memory_commit_actions
                        WHERE tenant_id = %s AND commit_id = ANY(%s)
                        ORDER BY commit_id, ordinal
                    ) AS record
                    """,
                    (tenant, commit_ids),
                )
        evidence_propositions = _json_rows(
            connection,
            """
            SELECT to_jsonb(record)
            FROM (
                SELECT pe.evidence_id, p.proposition_id, p.meaning, p.proposition_version,
                       pe.role, pe.linked_at,
                       successor.successor_id, retirement.reason AS retirement_reason,
                       retirement.retired_at
                FROM memory.proposition_evidence pe
                JOIN memory.propositions p
                  ON p.tenant_id = pe.tenant_id AND p.proposition_id = pe.proposition_id
                LEFT JOIN memory.proposition_links successor
                  ON successor.tenant_id = p.tenant_id
                 AND successor.predecessor_id = p.proposition_id
                LEFT JOIN memory.proposition_retirements retirement
                  ON retirement.tenant_id = p.tenant_id
                 AND retirement.proposition_id = p.proposition_id
                WHERE pe.tenant_id = %s AND pe.evidence_id = ANY(%s)
                ORDER BY pe.evidence_id, p.proposition_version, p.proposition_id
            ) AS record
            """,
            (tenant, list(evidence_ids)),
        )
    return {
        "evidence_ids": list(evidence_ids),
        "assimilation_batches": list(assimilation_batches),
        "assimilation_batch_attempts": list(assimilation_batch_attempts),
        "assimilation_jobs": list(assimilation_jobs),
        "reconciliation": list(reconciliation),
        "reconciliation_admissions": list(reconciliation_admissions),
        "semantic_runs": list(semantic_runs),
        "semantic_attempts": list(semantic_attempts),
        "semantic_searches": list(semantic_searches),
        "object_state_quality": _companyyear_state_quality_observation(object_state_effects),
        "investigations": list(investigations),
        "investigation_seed_evidence": list(investigation_seeds),
        "memory_commits": list(memory_commits),
        "memory_actions": list(memory_actions),
        "evidence_propositions": list(evidence_propositions),
    }


def _companyyear_state_quality_observation(
    effects: tuple[dict[str, JsonValue], ...],
) -> dict[str, JsonValue]:
    """Score only explicit CompanyYear State invariants from persisted effect lineage."""

    counts = Counter(
        {
            "state_effect_count": len(effects),
            "state_perspective_required_count": 0,
            "state_unqualified_perspective_count": 0,
            "state_multi_status_context_count": 0,
            "state_unresolved_multi_status_count": 0,
            "state_noise_copy_count": 0,
            "state_redundant_write_count": 0,
            "state_active_dimension_loss_count": 0,
            "state_active_entry_count": 0,
            "state_max_active_entry_count": 0,
            "state_unlabeled_active_entry_count": 0,
            "state_exact_dimension_collision_count": 0,
        }
    )
    violations: list[dict[str, JsonValue]] = []
    for effect in effects:
        summary = effect.get("summary")
        if not isinstance(summary, str):
            continue
        flags: list[str] = []
        source_types = _string_values(effect.get("source_types"))
        actor_names = _string_values(effect.get("actor_names"))
        authority_notes = _string_values(effect.get("authority_notes"))
        supporting_contents = _string_values(effect.get("supporting_contents"))
        prior_summary = effect.get("prior_summary")
        prior = prior_summary if isinstance(prior_summary, str) else ""
        active_entries = _state_entry_values(effect.get("active_entries"))
        active_dimensions = [
            " ".join(dimension.casefold().split())
            for entry in active_entries
            if isinstance((dimension := entry.get("dimension")), str) and dimension.strip()
        ]
        unlabeled_entry_count = len(active_entries) - len(active_dimensions)
        exact_dimension_collision_count = len(active_dimensions) - len(set(active_dimensions))
        counts["state_active_entry_count"] += len(active_entries)
        counts["state_max_active_entry_count"] = max(
            counts["state_max_active_entry_count"], len(active_entries)
        )
        counts["state_unlabeled_active_entry_count"] += unlabeled_entry_count
        counts["state_exact_dimension_collision_count"] += exact_dimension_collision_count
        if unlabeled_entry_count:
            flags.append("unlabeled_active_entry")
        if exact_dimension_collision_count:
            flags.append("exact_dimension_collision")

        perspective_required = any(
            _PERSPECTIVE_AUTHORITY_MARKER in note.casefold() for note in authority_notes
        )
        if perspective_required:
            counts["state_perspective_required_count"] += 1
            normalized_summary = summary.casefold()
            sources_named = bool(source_types) and all(
                _state_source_named(source, normalized_summary) for source in source_types
            )
            actors_named = bool(actor_names) and all(
                actor.casefold() in normalized_summary for actor in actor_names
            )
            attribution_present = _STATE_ATTRIBUTION_PATTERN.search(normalized_summary) is not None
            if not ((sources_named or actors_named) and attribution_present):
                counts["state_unqualified_perspective_count"] += 1
                flags.append("unqualified_perspective")

        context_statuses = _state_statuses(prior)
        for content in supporting_contents:
            context_statuses.update(_state_statuses(content))
        if len(context_statuses) > 1:
            counts["state_multi_status_context_count"] += 1
            summary_statuses = _state_statuses(summary)
            disagreement_preserved = context_statuses <= summary_statuses or any(
                marker in summary.casefold() for marker in _STATE_DISAGREEMENT_MARKERS
            )
            if not disagreement_preserved:
                counts["state_unresolved_multi_status_count"] += 1
                flags.append("unresolved_multi_status")

        if re.search(
            r"Operational metric|\bCustomer [0-9A-F]{6}\b|\bVendor [0-9A-F]{6}\b",
            summary,
            re.IGNORECASE,
        ):
            counts["state_noise_copy_count"] += 1
            flags.append("noise_copy")

        if prior and " ".join(prior.casefold().split()) == " ".join(summary.casefold().split()):
            counts["state_redundant_write_count"] += 1
            flags.append("redundant_write")

        prior_dimensions = _state_active_dimensions(prior)
        summary_dimensions = _state_active_dimensions(summary)
        current_text = " ".join((summary, *supporting_contents))
        lost_dimensions = {
            dimension
            for dimension in prior_dimensions - summary_dimensions
            if not _STATE_DIMENSION_RESOLUTION_PATTERNS[dimension].search(current_text)
        }
        if lost_dimensions:
            counts["state_active_dimension_loss_count"] += 1
            flags.append("active_dimension_loss")

        if flags:
            digest = effect.get("effect_digest")
            violations.append(
                {
                    "effect_digest": digest if isinstance(digest, str) else "unknown",
                    "flags": cast(JsonValue, flags),
                }
            )

    return {
        **{key: value for key, value in sorted(counts.items())},
        "violation_effects": cast(JsonValue, violations),
    }


def _string_values(value: JsonValue | None) -> tuple[str, ...]:
    return tuple(item for item in value if isinstance(item, str)) if isinstance(value, list) else ()


def _state_entry_values(value: JsonValue | None) -> tuple[dict[str, JsonValue], ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, dict))


def _state_source_named(source: str, normalized_summary: str) -> bool:
    """Accept harmless inflection/descriptor shortening while still requiring a named source."""

    source_tokens = _state_name_tokens(source)
    summary_tokens = set(_state_name_tokens(normalized_summary))
    if not source_tokens:
        return False
    required_overlap = 1 if len(source_tokens) == 1 else 2
    return len(set(source_tokens) & summary_tokens) >= required_overlap


def _state_name_tokens(value: str) -> tuple[str, ...]:
    tokens = re.findall(r"[a-z0-9]+", value.casefold())
    return tuple(
        token[:-1] if len(token) > 3 and token.endswith("s") else token for token in tokens
    )


def _state_statuses(text: str) -> set[str]:
    return {name for name, pattern in _STATE_STATUS_PATTERNS.items() if pattern.search(text)}


def _state_active_dimensions(text: str) -> set[str]:
    return {
        name for name, pattern in _STATE_ACTIVE_DIMENSION_PATTERNS.items() if pattern.search(text)
    }


def export_tenant_state(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    output_path: Path,
) -> PortableStateReceipt:
    """Write every tenant-owned runtime row to a portable, content-addressed JSONL archive."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(f".{output_path.name}.{os.getpid()}.tmp")
    table_rows: dict[str, int] = {}
    total_rows = 0
    with (
        connect() as connection,
        temporary.open("wb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as compressed,
    ):
        _gzip_line(
            compressed,
            {
                "record_type": "manifest",
                "schema_version": 1,
                "tenant_id": str(tenant_id),
                "created_at": datetime.now(UTC),
            },
        )
        for schema_name, table_name in _tenant_tables(connection):
            key = f"{schema_name}.{table_name}"
            count = 0
            query = sql.SQL(
                "SELECT to_jsonb(record) FROM {}.{} AS record "
                "WHERE tenant_id = %s ORDER BY to_jsonb(record)::text"
            ).format(sql.Identifier(schema_name), sql.Identifier(table_name))
            with connection.cursor(name=f"companyyear_export_{schema_name}_{table_name}") as cursor:
                cursor.execute(query, (str(tenant_id),))
                for row in cursor:
                    _gzip_line(
                        compressed,
                        {
                            "record_type": "table_row",
                            "schema": schema_name,
                            "table": table_name,
                            "row": row[0],
                        },
                    )
                    count += 1
            table_rows[key] = count
            total_rows += count
        _gzip_line(
            compressed,
            {
                "record_type": "summary",
                "table_rows": table_rows,
                "row_count": total_rows,
            },
        )
    os.replace(temporary, output_path)
    return PortableStateReceipt(
        path=str(output_path),
        sha256=file_digest(output_path),
        compressed_bytes=output_path.stat().st_size,
        table_count=len(table_rows),
        row_count=total_rows,
        table_rows=table_rows,
        created_at=datetime.now(UTC),
    )


def dump_postgres_database(database_url: str, output_path: Path) -> DatabaseSnapshotReceipt:
    """Atomically replace the current portable PostgreSQL snapshot."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(f".{output_path.name}.{os.getpid()}.tmp")
    try:
        subprocess.run(
            (
                "pg_dump",
                "--format=custom",
                "--no-owner",
                "--no-privileges",
                f"--file={temporary}",
                f"--dbname={database_url}",
            ),
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        temporary.unlink(missing_ok=True)
        detail = (
            error.stderr.strip() if isinstance(error, subprocess.CalledProcessError) else str(error)
        )
        raise RuntimeError(f"PostgreSQL state snapshot failed: {detail}") from error
    os.replace(temporary, output_path)
    return DatabaseSnapshotReceipt(
        path=str(output_path),
        sha256=file_digest(output_path),
        bytes=output_path.stat().st_size,
        created_at=datetime.now(UTC),
    )


def safe_database_url(database_url: str) -> str:
    """Remove a URI password before saving a connection pointer in the run manifest."""

    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql"} or parsed.password is None:
        return database_url
    hostname = parsed.hostname or ""
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    username = parsed.username or ""
    user = f"{username}@" if username else ""
    port = f":{parsed.port}" if parsed.port is not None else ""
    return urlunsplit(
        SplitResult(
            parsed.scheme, f"{user}{hostname}{port}", parsed.path, parsed.query, parsed.fragment
        )
    )


def write_atomic_json(path: Path, payload: Mapping[str, object] | Contract) -> None:
    value = payload.model_dump(mode="json") if isinstance(payload, Contract) else dict(payload)
    rendered = json.dumps(value, indent=2, sort_keys=True, default=_json_default) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(rendered, encoding="utf-8")
    os.replace(temporary, path)


def write_immutable_json(
    path: Path,
    payload: Mapping[str, object] | Contract,
    digest: str,
) -> None:
    value = payload.model_dump(mode="json") if isinstance(payload, Contract) else dict(payload)
    rendered = (
        json.dumps(
            {**value, "receipt_digest": digest},
            indent=2,
            sort_keys=True,
            default=_json_default,
        )
        + "\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") != rendered:
        raise RuntimeError(f"refusing to overwrite a differing receipt: {path}")
    path.write_text(rendered, encoding="utf-8")


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def json_digest(value: object) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        default=_json_default,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _tenant_tables(connection: Connection[Any]) -> tuple[tuple[str, str], ...]:
    rows = connection.execute(
        """
        SELECT table_schema, table_name
        FROM information_schema.columns
        WHERE column_name = 'tenant_id'
          AND table_schema = ANY(%s)
        ORDER BY table_schema, table_name
        """,
        (list(_RUNTIME_SCHEMAS),),
    ).fetchall()
    return tuple((str(row[0]), str(row[1])) for row in rows)


def _column_exists(
    connection: Connection[Any],
    schema: str,
    table: str,
    column: str,
) -> bool:
    row = connection.execute(
        """
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s AND column_name = %s
        )
        """,
        (schema, table, column),
    ).fetchone()
    return bool(row and row[0])


def _json_rows(
    connection: Connection[Any],
    query: str,
    params: tuple[object, ...],
) -> tuple[dict[str, JsonValue], ...]:
    return tuple(cast(dict[str, JsonValue], row[0]) for row in connection.execute(query, params))


def _gzip_line(stream: gzip.GzipFile, value: object) -> None:
    stream.write((json.dumps(value, sort_keys=True, default=_json_default) + "\n").encode("utf-8"))


def _collect_durations(
    value: JsonValue | None,
    target: defaultdict[str, list[float]],
) -> None:
    if not isinstance(value, dict):
        return
    for name, duration in value.items():
        if isinstance(duration, (int, float)) and not isinstance(duration, bool):
            target[name].append(float(duration))


def _distribution(values: list[float]) -> dict[str, JsonValue]:
    ordered = sorted(values)
    return {
        "count": len(ordered),
        "min": round(ordered[0], 6),
        "mean": round(sum(ordered) / len(ordered), 6),
        "p50": round(_percentile(ordered, 0.50), 6),
        "p95": round(_percentile(ordered, 0.95), 6),
        "max": round(ordered[-1], 6),
    }


def _percentile(ordered: list[float], percentile: float) -> float:
    index = max(0, min(len(ordered) - 1, round((len(ordered) - 1) * percentile)))
    return ordered[index]


def _json_default(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)
