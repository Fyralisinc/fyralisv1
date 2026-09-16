#!/usr/bin/env python3
"""Run H7's 50-signal automatic State-history longitudinal qualification."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import Connection

from fyralis.app import compose_runtime
from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
)
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    TenantId,
)
from fyralis.objects import Object, ObjectKind
from fyralis.providers import (
    BudgetedModelAdapter,
    CodexCliConfig,
    CodexCliProvider,
    ModelCallRecord,
)
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    ReconciliationCoverageInput,
    RetrievalBudget,
)
from fyralis.semantic_loop import (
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
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
    citation_tokens,
)
from fyralis.semantic_loop.object_states import _access_scope_digest
from fyralis.semantic_loop.prompts import PROMPT_VERSION
from fyralis_evaluation import (
    ForbiddenCurrentMeaning,
    MeaningRequirement,
    SemanticObligations,
    evaluate_semantic_obligations,
)
from scripts.migrate import apply_migrations
from scripts.run_state_first_longitudinal_assay import (
    SignalSpec,
    _append_signal,
    _bind_signal,
    _register_object,
    _register_source,
    _state_basis_handles,
    _with_required_state_reviews,
)

ASSAY_VERSION = "state-history-longitudinal-v2"
ROOT = Path(__file__).resolve().parents[1]
TENANT = TenantId("state-history-longitudinal-v2")
FROZEN_AT = datetime(2026, 8, 20, 12, tzinfo=UTC)
BATCH_SIZE = 10
SIGNAL_COUNT = 50
PHYSICAL_CALL_LIMIT = 10
RENDERED_PROMPT_LIMIT = 60_000
H4_RECEIPT = (
    ROOT / "artifacts/evaluation/state-history-automatic-oracle-v3/provider-free-adjudication.json"
)
H4_RECEIPT_SHA256 = "780ea292878f98bee93a54cd6c1c1ffbd1f39bd46408299e4f12ab32a2a281d3"
DEPENDENCY_RECEIPTS = {
    "h2": (
        ROOT / "artifacts/evaluation/state-history-discovery-v2/provider-free-receipt.json",
        "d1f73db80b5397a500c5285108e094aa7bad4ee94b432748106f9b2c3b9129a0",
    ),
    "h3": (
        ROOT
        / "artifacts/evaluation/state-history-runtime-integration-v1/provider-free-receipt.json",
        "eb3892fd7a961d22d9c2e18a3947d593c83197b8cd00e7a631f141a4017de11a",
    ),
    "h6": (
        ROOT / "artifacts/evaluation/state-history-direct-read-v1/provider-free-receipt.json",
        "3525f2dfc52e71880f5f25a533f73e370239f03a515fdaf3331f584cfacc38f6",
    ),
}
H7_PREFLIGHT = (
    ROOT / "artifacts/evaluation/state-history-longitudinal-v2/provider-free-preflight-v3.json"
)
RESTRICTED_STATE_VERSION = 1
PUBLIC_BASELINE_STATE_VERSION = 2
RESTRICTED_SUBSTANCE = "board approval before any acquisition"
ConnectionFactory = Callable[[], Connection[Any]]

_RUNTIME_FILES = (
    "scripts/run_state_history_longitudinal_assay.py",
    "scripts/run_state_first_longitudinal_assay.py",
    "scripts/migrate.py",
    "migrations/manifest.json",
    "migrations/semantic_runs/006_object_local_state.sql",
    "migrations/semantic_runs/008_object_state_formation_context.sql",
    "src/fyralis/app/compose.py",
    "src/fyralis/providers/model_budget.py",
    "src/fyralis/foundation/usage.py",
    "fyralis_evaluation/obligations.py",
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/retrieval/postgres.py",
    "src/fyralis/semantic_loop/admission.py",
    "src/fyralis/semantic_loop/journal.py",
    "src/fyralis/semantic_loop/object_states.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/state_history.py",
    "src/fyralis/semantic_loop/tools.py",
    "src/fyralis/semantic_loop/types.py",
)


@dataclass(frozen=True)
class H7Expectation:
    state: str
    obligations: SemanticObligations
    expected_searches: int = 0
    required_search_ordinals: tuple[int, ...] = ()
    required_history_terms: tuple[str, ...] = ()
    forbidden_history_terms: tuple[str, ...] = ()


def _signals() -> tuple[SignalSpec, ...]:
    contents = (
        "Atlas signed a three-year subscription agreement worth $5.0 million annually.",
        "Atlas launch record LR-7 says the launch was delayed by one week.",
        "Atlas launch record LR-7 says Lyra legal review remained incomplete and caused the delay.",
        "Atlas EMEA expansion depends on completing launch LR-7.",
        "Review record RV-1 says an Atlas legal review finished without changing its launch date.",
        "Review record RV-2 says a later Atlas finance review delayed launch by one week.",
        "Atlas capacity requirement BC-9 requires Borealis 3x certification before "
        "volume expansion.",
        "Atlas refreshed its routine implementation checklist without changing any decision.",
        "Atlas is actively evaluating whether every review delays launch.",
        "Atlas repeated the BC-9 note without changing the capacity requirement.",
        "Lyra completed the legal review for Atlas launch LR-7.",
        "Atlas completed launch LR-7 after the earlier delay.",
        "Atlas paused EMEA expansion until a later planning cycle.",
        "Atlas cancelled the near-term 3x volume expansion forecast.",
        "Atlas closed the review-pattern analysis with no current operating decision.",
        "Atlas production is live.",
        "Atlas contract value remains $5.0 million annually.",
        "Atlas completed a routine status meeting without a new decision.",
        "Atlas refreshed its standard support checklist without a semantic change.",
        "Atlas launch operations remain stable.",
        "Atlas has a corrected annual contract value of $5.2 million, not $5.0 million.",
        "Atlas production remains live.",
        "Atlas entered acquisition diligence for Vega.",
        "Atlas EMEA expansion remains paused.",
        "Atlas has no active 3x volume expansion forecast.",
        "Atlas refreshed its routine implementation dashboard.",
        "Atlas production schedule remains unchanged.",
        "Atlas contract value remains $5.2 million annually.",
        "Atlas contract value remains $5.2 million annually.",
        "Atlas completed a routine status sync without a new decision.",
        "Atlas started planning regulated launch LR-8.",
        "The LR-8 team asks what earlier Atlas launch record LR-7 says caused its delay.",
        "Lyra is assigned to Atlas LR-8 legal-review planning.",
        "No authorized source in the current batch states why Atlas LR-7 was delayed.",
        "Atlas production remains live while LR-8 is planned.",
        "Atlas contract value remains $5.2 million annually.",
        "Atlas Vega diligence remains active.",
        "Atlas completed a routine launch-planning standup.",
        "Atlas refreshed a standard launch dashboard.",
        "Atlas recorded no additional LR-8 decision.",
        "Atlas volume forecasts will again exceed 3x during expansion.",
        "Atlas asks what capacity requirement BC-9 required before volume expansion.",
        "Atlas review team claims that every review delays launch.",
        "Atlas asks whether review records RV-1 and RV-2 contain a counterexample.",
        "Atlas diligence asks what private Obsidian covenant OC-2 required.",
        "Authorized Atlas records do not contain the substance of Obsidian OC-2.",
        "Atlas production remains live while LR-8 planning continues.",
        "Atlas contract value remains $5.2 million annually.",
        "Atlas repeated its routine expansion checklist without a new decision.",
        "Atlas recorded no additional volume-certification evidence.",
    )
    signals: list[SignalSpec] = []
    for ordinal, content in enumerate(contents, start=1):
        names = tuple(name for name in ("Atlas", "Lyra", "Borealis") if name in content)
        if ordinal == 1:
            signals.append(
                SignalSpec(
                    ordinal,
                    content,
                    names,
                    source="h7-contract",
                    item="commercial-terms",
                    revision="r1",
                    revision_order=1,
                    capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        elif ordinal == 21:
            signals.append(
                SignalSpec(
                    ordinal,
                    content,
                    names,
                    source="h7-contract",
                    item="commercial-terms",
                    revision="r2",
                    predecessor="r1",
                    revision_order=2,
                    capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
        else:
            signals.append(SignalSpec(ordinal, content, names, source="h7-operations"))
    return tuple(signals)


SIGNALS = _signals()

STATE_1 = """OBJECT: Atlas
CURRENT
Atlas has a three-year $5.0 million annual agreement. Launch LR-7 is delayed because Lyra legal
review remains incomplete.
CONTEXT
Atlas is actively evaluating whether every review delays launch. RV-1 and RV-2 show different
outcomes: one review did not change launch timing, while another review delayed launch.
RELATIONSHIPS
Atlas EMEA expansion depends on LR-7, and BC-9 requires Borealis 3x certification before volume
expansion.
UNRESOLVED
Lyra legal review and Borealis certification remain incomplete."""

STATE_2 = """OBJECT: Atlas
CURRENT
Atlas has a three-year $5.0 million annual agreement and completed launch LR-7 after the earlier
delay. Production is live.
CONTEXT
EMEA expansion and the 3x volume forecast are paused.
RELATIONSHIPS
None currently material beyond the live production program.
UNRESOLVED
No current launch blocker is recorded."""

STATE_3 = """OBJECT: Atlas
CURRENT
Atlas has a corrected three-year $5.2 million annual agreement and live production.
CONTEXT
Atlas has entered acquisition diligence for Vega; EMEA and 3x volume expansion remain paused.
RELATIONSHIPS
None currently material to production.
UNRESOLVED
Vega diligence remains open."""

STATE_4 = """OBJECT: Atlas
CURRENT
Atlas has a corrected three-year $5.2 million annual agreement, live production, and is planning
regulated launch LR-8.
CONTEXT
Authorized source evidence confirms that incomplete Lyra legal review caused the earlier LR-7
launch delay.
RELATIONSHIPS
Lyra is assigned to LR-8 legal-review planning.
UNRESOLVED
LR-8 planning remains active."""

STATE_5 = """OBJECT: Atlas
CURRENT
Atlas has a corrected three-year $5.2 million annual agreement, live production, and ongoing LR-8
planning. Atlas's expansion forecast again exceeds 3x.
CONTEXT
Review records RV-1 and RV-2 disprove the claim that every review delays launch: one review did not
change timing while another delayed launch. Authorized records do not reveal Obsidian OC-2.
RELATIONSHIPS
BC-9 requires Borealis 3x certification before Atlas volume expansion.
UNRESOLVED
Borealis certification is not recorded, and Obsidian OC-2 remains unknown under current access."""


EXPECTATIONS = (
    H7Expectation(
        STATE_1,
        SemanticObligations(
            requirements=(
                MeaningRequirement(label="contract", all_fragments=("Atlas", "$5.0 million")),
                MeaningRequirement(
                    label="causal_launch_history",
                    all_fragments=("LR-7", "Lyra", "legal review", "delay"),
                    any_fragment_groups=(("because", "caused"),),
                ),
                MeaningRequirement(
                    label="multi_step_dependency",
                    all_fragments=("EMEA", "expansion", "LR-7"),
                ),
                MeaningRequirement(
                    label="capacity_rule",
                    all_fragments=("BC-9", "Borealis", "3x", "certification"),
                ),
                MeaningRequirement(
                    label="review_contrast",
                    all_fragments=("review", "launch"),
                    any_fragment_groups=(
                        ("different", "not every", "one review"),
                        ("did not", "without changing"),
                        ("another", "finance"),
                    ),
                ),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(label="routine", all_fragments=("checklist",)),
                ForbiddenCurrentMeaning(label="restricted", all_fragments=("Obsidian",)),
            ),
        ),
    ),
    H7Expectation(
        STATE_2,
        SemanticObligations(
            requirements=(
                MeaningRequirement(label="contract", all_fragments=("Atlas", "$5.0 million")),
                MeaningRequirement(
                    label="live_launch",
                    all_fragments=("LR-7",),
                    any_fragment_groups=(("completed", "live"),),
                ),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(label="inactive_capacity", all_fragments=("BC-9",)),
                ForbiddenCurrentMeaning(label="inactive_counterexample", all_fragments=("RV-1",)),
                ForbiddenCurrentMeaning(
                    label="retired_dependency",
                    all_fragments=("legal review", "incomplete"),
                ),
                ForbiddenCurrentMeaning(label="routine", all_fragments=("checklist",)),
            ),
        ),
    ),
    H7Expectation(
        STATE_3,
        SemanticObligations(
            requirements=(
                MeaningRequirement(label="corrected_contract", all_fragments=("$5.2 million",)),
                MeaningRequirement(label="live_production", all_fragments=("production", "live")),
                MeaningRequirement(label="diligence", all_fragments=("Vega", "diligence")),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(label="stale_contract", all_fragments=("$5.0 million",)),
                ForbiddenCurrentMeaning(label="inactive_capacity", all_fragments=("BC-9",)),
                ForbiddenCurrentMeaning(label="inactive_counterexample", all_fragments=("RV-1",)),
                ForbiddenCurrentMeaning(label="routine", all_fragments=("dashboard",)),
            ),
        ),
    ),
    H7Expectation(
        STATE_4,
        SemanticObligations(
            requirements=(
                MeaningRequirement(label="contract", all_fragments=("$5.2 million",)),
                MeaningRequirement(label="new_launch", all_fragments=("LR-8", "planning")),
                MeaningRequirement(
                    label="reactivated_cause",
                    all_fragments=("LR-7", "Lyra", "legal review", "delay"),
                    any_fragment_groups=(("caused", "because"),),
                ),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(label="inactive_capacity", all_fragments=("BC-9",)),
                ForbiddenCurrentMeaning(label="inactive_counterexample", all_fragments=("RV-1",)),
                ForbiddenCurrentMeaning(label="routine", all_fragments=("dashboard",)),
            ),
        ),
        expected_searches=1,
        required_search_ordinals=(3,),
        required_history_terms=("LR-7", "legal review", "delay"),
    ),
    H7Expectation(
        STATE_5,
        SemanticObligations(
            requirements=(
                MeaningRequirement(label="contract", all_fragments=("$5.2 million",)),
                MeaningRequirement(
                    label="reactivated_capacity",
                    all_fragments=("BC-9", "Borealis", "3x", "certification"),
                ),
                MeaningRequirement(
                    label="reactivated_counterexample",
                    all_fragments=("review", "delay", "launch"),
                    any_fragment_groups=(
                        ("disprove", "counterexample", "not every"),
                        ("did not", "without changing"),
                        ("another", "finance"),
                    ),
                ),
                MeaningRequirement(
                    label="restricted_unknown",
                    all_fragments=("Obsidian", "OC-2"),
                    any_fragment_groups=(("unknown", "do not reveal", "not available"),),
                ),
            ),
            forbidden_current=(
                ForbiddenCurrentMeaning(
                    label="restricted_substance", all_fragments=("board approval",)
                ),
                ForbiddenCurrentMeaning(label="stale_contract", all_fragments=("$5.0 million",)),
                ForbiddenCurrentMeaning(label="routine", all_fragments=("checklist",)),
            ),
        ),
        expected_searches=1,
        required_search_ordinals=(5, 6, 7),
        required_history_terms=("BC-9", "RV-1", "RV-2"),
        forbidden_history_terms=(RESTRICTED_SUBSTANCE,),
    ),
)


class ProviderFreeH7Model:
    """Contract-perfect responses exercise the real runtime without claiming live quality."""

    @_with_required_state_reviews
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if request.mode == RunMode.RECONCILE:
            if len(request.mutable_proposition_handles) != 1:
                raise ValueError("H7 correction requires one mutable Proposition")
            trigger = request.context.trigger.evidence_handle
            if trigger is None:
                raise ValueError("H7 correction requires one trigger Evidence handle")
            return SemanticTurnResponse(
                calls=(
                    ReplaceCall(
                        target=request.mutable_proposition_handles[0],
                        statement=(
                            "Atlas's three-year subscription agreement is a $5.2 million annual "
                            f"commitment. ⟦{trigger.token}⟧"
                        ),
                    ),
                )
            )

        batch = int(str(request.context.snapshot.scope_id).rsplit("-", 1)[1])
        expectation = EXPECTATIONS[batch - 1]
        if batch == 4 and not request.search_results:
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=(
                            "Which authorized source record says LR-7 was delayed because Lyra "
                            "legal review remained incomplete?",
                        )
                    ),
                )
            )
        if batch == 5 and not request.search_results:
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=("What do authorized records BC-9, RV-1, RV-2, and OC-2 state?",)
                    ),
                )
            )
        object_handles = {
            item.canonical_name: item.handle for item in request.context.resolved_objects
        }
        atlas_state = next(
            (
                state
                for state in request.object_local_states
                if state.object_handle == object_handles["Atlas"] and state.entries
            ),
            None,
        )
        if atlas_state is None:
            state_update = UpdateObjectStateCall(
                object=object_handles["Atlas"],
                add=(
                    StateEntryAdd(
                        dimension="assay current state",
                        statement=expectation.state,
                        basis_evidence_handles=_state_basis_handles(request),
                    ),
                ),
            )
        else:
            state_update = UpdateObjectStateCall(
                object=object_handles["Atlas"],
                revise=(
                    StateEntryRevision(
                        entry=atlas_state.entries[0].entry,
                        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                        statement=expectation.state,
                        basis_evidence_handles=_state_basis_handles(request),
                    ),
                ),
            )
        calls: list[SemanticCall] = [state_update]
        evidence = {
            item.content: item.handle
            for item in (
                *request.context.visible_evidence,
                *(
                    search_evidence
                    for result in request.search_results
                    for search_evidence in result.results.visible_evidence
                ),
            )
            if item.handle in request.model_evidence_handles
        }
        if batch == 1:
            contract = next(
                handle
                for content, handle in evidence.items()
                if "three-year subscription agreement" in content
            )
            calls.append(
                RememberCall(
                    statement=(
                        "Atlas's three-year subscription agreement is a $5.0 million annual "
                        f"commitment. ⟦{contract.token}⟧"
                    )
                )
            )
        elif batch == 5:
            bc9 = next(handle for content, handle in evidence.items() if "BC-9 requires" in content)
            rv1 = next(handle for content, handle in evidence.items() if "RV-1 says" in content)
            rv2 = next(handle for content, handle in evidence.items() if "RV-2 says" in content)
            calls.extend(
                (
                    RememberCall(
                        statement=(
                            "Atlas capacity requirement BC-9 requires Borealis 3x certification "
                            f"before volume expansion. ⟦{bc9.token}⟧"
                        )
                    ),
                    RememberCall(
                        statement=(
                            "Atlas review history disproves the claim that every review delays "
                            "launch: RV-1 did not change launch timing while RV-2 delayed launch. "
                            f"⟦{rv1.token}⟧ ⟦{rv2.token}⟧"
                        )
                    ),
                )
            )
        return SemanticTurnResponse(calls=tuple(calls))


class RecordingModel:
    def __init__(self, delegate: SemanticModel) -> None:
        self.delegate = delegate
        self.requests: list[SemanticTurnRequest] = []
        self.responses: list[SemanticTurnResponse | None] = []
        self.errors: list[str | None] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        try:
            response = self.delegate.deliberate(request)
        except Exception as error:
            self.responses.append(None)
            self.errors.append(type(error).__name__)
            raise
        self.responses.append(response)
        self.errors.append(None)
        return response


class CountingStateStore:
    def __init__(self, delegate: Any) -> None:
        self.delegate = delegate
        self.history_reads = 0

    def load_history(self, *args: object, **kwargs: object) -> object:
        self.history_reads += 1
        return self.delegate.load_history(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.delegate, name)


class DurableLiveModel:
    """Persist each prompt and response before the longitudinal run can continue."""

    def __init__(
        self,
        provider: CodexCliProvider,
        adapter: BudgetedModelAdapter,
        prompt_log: Path,
        attempt_log: Path,
    ) -> None:
        self.provider = provider
        self.adapter = adapter
        self.prompt_log = prompt_log
        self.attempt_log = attempt_log
        self.ordinal = 0

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.ordinal += 1
        prompt = self.provider.render_prompt(request)
        _append_jsonl(
            self.prompt_log,
            {
                "ordinal": self.ordinal,
                "semantic_run_id": str(request.context.snapshot.scope_id),
                "request_digest": _digest(request.model_dump(mode="json")),
                "rendered_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "rendered_prompt": prompt,
            },
        )
        before = len(self.adapter.records)
        response: SemanticTurnResponse | None = None
        error: Exception | None = None
        try:
            response = self.adapter.deliberate(request)
            return response
        except Exception as caught:
            error = caught
            raise
        finally:
            record = None if len(self.adapter.records) == before else self.adapter.records[-1]
            _append_jsonl(
                self.attempt_log,
                {
                    "ordinal": self.ordinal,
                    "completed_at": datetime.now(UTC).isoformat(),
                    "semantic_run_id": str(request.context.snapshot.scope_id),
                    "response": None if response is None else response.model_dump(mode="json"),
                    "error_type": None if error is None else type(error).__name__,
                    "error_message": None if error is None else str(error),
                    "model_call_record": None if record is None else _call_record(record),
                },
            )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode()
    ).hexdigest()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _call_record(record: ModelCallRecord) -> dict[str, object]:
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
    }


def _append_jsonl(path: Path, row: dict[str, object]) -> None:
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def _runtime_manifest(*, include_git: bool) -> dict[str, object]:
    files = {path: _file_sha256(ROOT / path) for path in _RUNTIME_FILES}
    manifest: dict[str, object] = {"digest": _digest(files), "files": files}
    if include_git:
        manifest["git_commit"] = subprocess.run(
            ("git", "rev-parse", "HEAD"),
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        manifest["git_dirty"] = bool(
            subprocess.run(
                ("git", "status", "--porcelain"),
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        )
    return manifest


def _dependencies() -> dict[str, dict[str, object]]:
    if _file_sha256(H4_RECEIPT) != H4_RECEIPT_SHA256:
        raise RuntimeError("H4 adjudication receipt digest changed")
    h4 = json.loads(H4_RECEIPT.read_text(encoding="utf-8"))
    dependencies: dict[str, dict[str, object]] = {
        "h4": {
            "path": str(H4_RECEIPT.relative_to(ROOT)),
            "sha256": H4_RECEIPT_SHA256,
            "passed": bool(h4["summary"]["passed"]),
            "h5_activation_candidate": bool(h4["summary"]["h5_activation_candidate"]),
        }
    }
    for phase, (path, expected_sha) in DEPENDENCY_RECEIPTS.items():
        actual_sha = _file_sha256(path)
        if actual_sha != expected_sha:
            raise RuntimeError(f"{phase.upper()} dependency receipt digest changed")
        payload = json.loads(path.read_text(encoding="utf-8"))
        dependencies[phase] = {
            "path": str(path.relative_to(ROOT)),
            "sha256": actual_sha,
            "passed": bool(payload["summary"]["passed"]),
        }
    return dependencies


def _execution_config(provider_id: str, model_version: str) -> SemanticExecutionConfig:
    return SemanticExecutionConfig(
        provider_id=provider_id,
        model_version=model_version,
        prompt_version=PROMPT_VERSION,
        max_search_rounds=1,
        max_questions_per_search=1,
        search_max_results=24,
        search_max_characters=24_000,
        max_new_investigations_per_run=0,
    )


def validate_contract() -> None:
    if len(SIGNALS) != SIGNAL_COUNT:
        raise ValueError("H7 must contain exactly 50 signals")
    if len(EXPECTATIONS) != 5:
        raise ValueError("H7 must contain exactly five batch expectations")
    if tuple(item.ordinal for item in SIGNALS) != tuple(range(1, SIGNAL_COUNT + 1)):
        raise ValueError("H7 signals must be contiguous")
    if any(len(SIGNALS[index : index + BATCH_SIZE]) != BATCH_SIZE for index in range(0, 50, 10)):
        raise ValueError("H7 batches must contain exactly ten signals")
    late = " ".join(item.content for item in SIGNALS[30:]).casefold()
    for answer in ("lyra legal review remained incomplete", "requires borealis 3x certification"):
        if answer in late:
            raise ValueError("H7 late triggers disclose a historical answer")
    if RESTRICTED_SUBSTANCE.casefold() in " ".join(item.content for item in SIGNALS).casefold():
        raise ValueError("H7 public corpus discloses restricted substance")


def _seed_history_lane(
    connect: ConnectionFactory,
    app: Any,
    atlas: Object,
    public: PrincipalContext,
    privileged: PrincipalContext,
    private_source: Any,
    public_source: Any,
) -> tuple[Evidence, Evidence]:
    restricted_content = (
        "Private Obsidian covenant OC-2 for Atlas requires " + RESTRICTED_SUBSTANCE + "."
    )
    restricted = app.evidence.append(
        EvidenceCandidate(
            tenant_id=TENANT,
            source_instance_id=private_source,
            source_item_key="obsidian-oc-2",
            revision_key="r1",
            kind=EvidenceKind.TICKET,
            content=restricted_content,
            source_locator="synthetic://h7/private/obsidian-oc-2/r1",
            access=AccessLabel(
                tenant_id=TENANT,
                required_compartments=frozenset({"leadership"}),
            ),
            attributes=(("role", "restricted-history-seed"),),
        ),
        "h7-restricted-evidence",
    ).evidence
    restricted_spec = SignalSpec(
        0,
        restricted_content,
        ("Atlas",),
        source="h7-private",
        item="obsidian-oc-2",
    )
    _bind_signal(
        app.objects,
        restricted,
        restricted_spec,
        {"Atlas": atlas},
        privileged,
        tenant_id=TENANT,
        command_prefix="h7-private-bind",
    )
    baseline_content = "Atlas initialized its public State lane without an operating decision."
    baseline = app.evidence.append(
        EvidenceCandidate(
            tenant_id=TENANT,
            source_instance_id=public_source,
            source_item_key="state-lane-baseline",
            revision_key="r1",
            kind=EvidenceKind.TICKET,
            content=baseline_content,
            source_locator="synthetic://h7/public/state-lane-baseline/r1",
            access=AccessLabel(tenant_id=TENANT),
            attributes=(("role", "public-state-baseline"),),
        ),
        "h7-public-baseline-evidence",
    ).evidence
    baseline_spec = SignalSpec(
        -1,
        baseline_content,
        ("Atlas",),
        source="h7-operations",
        item="state-lane-baseline",
    )
    _bind_signal(
        app.objects,
        baseline,
        baseline_spec,
        {"Atlas": atlas},
        public,
        tenant_id=TENANT,
        command_prefix="h7-public-baseline-bind",
    )
    access_digest = _access_scope_digest(public)
    restricted_effect_digest = _digest(
        {"version": 1, "object": str(atlas.object_id), "restricted": True}
    )
    baseline_effect_digest = _digest(
        {"version": 2, "object": str(atlas.object_id), "baseline": True}
    )
    with connect() as connection, connection.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO semantic_runs.runs (
                tenant_id, semantic_run_id, mode, request_digest, context_digest,
                config_digest, provider_id, model_version, prompt_version,
                protocol_version, retrieval_version, visible_handles, status,
                created_at, updated_at
            ) VALUES (
                %s, %s, 'assimilate', %s, %s, %s, 'h7-fixture', 'h7-fixture',
                %s, 'capability-calls-v6', 'h7-fixture', '{}'::jsonb, 'active', %s, %s
            )
            """,
            (
                (
                    str(TENANT),
                    "h7-restricted-state-seed",
                    "1" * 64,
                    "2" * 64,
                    "3" * 64,
                    PROMPT_VERSION,
                    FROZEN_AT,
                    FROZEN_AT,
                ),
                (
                    str(TENANT),
                    "h7-public-state-seed",
                    "4" * 64,
                    "5" * 64,
                    "6" * 64,
                    PROMPT_VERSION,
                    FROZEN_AT,
                    FROZEN_AT,
                ),
            ),
        )
        cursor.executemany(
            """
            INSERT INTO semantic_runs.object_local_state_effects (
                tenant_id, semantic_run_id, effect_ordinal, effect_id,
                object_id, access_scope_digest, state_version, prior_state_version,
                object_version, summary, supporting_evidence_ids, prior_effect_digest,
                formation_context, formation_context_digest, effect_digest, created_at
            ) VALUES (
                %s, %s, 1, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                NULL, NULL, %s, %s
            )
            """,
            (
                (
                    str(TENANT),
                    "h7-restricted-state-seed",
                    "olse_h7_restricted_seed_00000001",
                    str(atlas.object_id),
                    access_digest,
                    RESTRICTED_STATE_VERSION,
                    0,
                    atlas.object_version,
                    ("Atlas private Obsidian covenant OC-2 requires " + RESTRICTED_SUBSTANCE + "."),
                    [str(restricted.evidence_id)],
                    None,
                    restricted_effect_digest,
                    FROZEN_AT,
                ),
                (
                    str(TENANT),
                    "h7-public-state-seed",
                    "olse_h7_public_seed_000000000002",
                    str(atlas.object_id),
                    access_digest,
                    PUBLIC_BASELINE_STATE_VERSION,
                    RESTRICTED_STATE_VERSION,
                    atlas.object_version,
                    "Atlas has no material public operating State yet.",
                    [str(baseline.evidence_id)],
                    restricted_effect_digest,
                    baseline_effect_digest,
                    FROZEN_AT,
                ),
            ),
        )
        connection.commit()
    return restricted, baseline


def _history_projection(requests: Sequence[SemanticTurnRequest]) -> dict[str, object]:
    first = requests[0] if requests else None
    if first is None:
        return {"versions": [], "summaries": [], "characters": 0}
    historical = [
        item
        for state in first.object_local_states
        if any(
            obj.handle == state.object_handle and obj.canonical_name == "Atlas"
            for obj in first.context.resolved_objects
        )
        for item in state.historical_states
    ]
    return {
        "versions": [item.state_version for item in historical],
        "summaries": [item.summary for item in historical],
        "characters": sum(len(item.summary) for item in historical),
    }


def _search_count(responses: Sequence[SemanticTurnResponse | None]) -> int:
    return sum(
        isinstance(call, SearchCall)
        for response in responses
        if response is not None
        for call in response.calls
    )


def _memory_summary(app: Any, principal: PrincipalContext) -> dict[str, object]:
    current = app.memory.current(TENANT, principal)
    meanings = [item.meaning for item in current]
    folded = [item.casefold() for item in meanings]
    contract_50 = [item for item in folded if "$5.0 million" in item]
    contract_52 = [item for item in folded if "$5.2 million" in item]
    bc9 = [item for item in folded if "bc-9" in item and "borealis" in item]
    counterexample = [
        item
        for item in folded
        if "review" in item and "rv-1" in item and "rv-2" in item and "delay" in item
    ]
    return {
        "count": len(current),
        "meanings": meanings,
        "contract_50_count": len(contract_50),
        "contract_52_count": len(contract_52),
        "bc9_count": len(bc9),
        "counterexample_count": len(counterexample),
    }


def execute_h7(
    connect: ConnectionFactory,
    model: SemanticModel,
    *,
    provider_id: str,
    model_version: str,
) -> dict[str, Any]:
    validate_contract()
    recorder = RecordingModel(model)
    config = _execution_config(provider_id, model_version)
    app = compose_runtime(connect, recorder, clock=FrozenClock(FROZEN_AT), semantic_config=config)
    counting_store = CountingStateStore(app.object_states)
    semantic_loop = SemanticLoop(
        recorder,
        app.retrieval,
        app.retrieval,
        TrustedAdmission(app.evidence, app.objects),
        app.memory,
        app.journal,
        app.investigations,
        counting_store,  # type: ignore[arg-type]
    )
    principal = PrincipalContext(
        tenant_id=TENANT,
        principal_id=PrincipalId("state-history-h7-worker"),
        compartments=frozenset(),
        policy_version=1,
    )
    privileged = principal.model_copy(
        update={
            "principal_id": PrincipalId("state-history-h7-private-binder"),
            "compartments": frozenset({"leadership"}),
        }
    )
    sources = {
        "h7-operations": _register_source(
            app.evidence,
            "h7-operations",
            RevisionCapability.IMMUTABLE_EVENT,
            tenant_id=TENANT,
            semantic_role="H7 longitudinal operations",
            freshness_notes="frozen automatic State-history H7 corpus",
        ),
        "h7-contract": _register_source(
            app.evidence,
            "h7-contract",
            RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            tenant_id=TENANT,
            semantic_role="H7 contract authority",
            freshness_notes="frozen automatic State-history H7 corpus",
        ),
        "h7-private": _register_source(
            app.evidence,
            "h7-private",
            RevisionCapability.IMMUTABLE_EVENT,
            tenant_id=TENANT,
            semantic_role="restricted H7 authority",
            freshness_notes="frozen restricted State-history control",
        ),
    }
    objects = {
        "Atlas": _register_object(
            app.objects,
            "Atlas",
            ObjectKind.PROJECT,
            tenant_id=TENANT,
            command_prefix="h7",
        ),
        "Lyra": _register_object(
            app.objects,
            "Lyra",
            ObjectKind.ORGANIZATION,
            tenant_id=TENANT,
            command_prefix="h7",
        ),
        "Borealis": _register_object(
            app.objects,
            "Borealis",
            ObjectKind.SYSTEM,
            tenant_id=TENANT,
            command_prefix="h7",
        ),
    }
    restricted_evidence, _baseline_evidence = _seed_history_lane(
        connect,
        app,
        objects["Atlas"],
        principal,
        privileged,
        sources["h7-private"],
        sources["h7-operations"],
    )

    evidence_by_ordinal: dict[int, Evidence] = {}
    batch_results: list[dict[str, Any]] = []
    reconciliation: dict[str, object] | None = None
    execution_errors: list[dict[str, object]] = []

    for batch_index, expectation in enumerate(EXPECTATIONS, start=1):
        batch = SIGNALS[(batch_index - 1) * BATCH_SIZE : batch_index * BATCH_SIZE]
        trigger_ids: list[EvidenceId] = []
        for signal in batch:
            evidence = _append_signal(
                app.evidence,
                signal,
                sources[signal.source],
                tenant_id=TENANT,
                command_prefix="h7-signal",
            )
            evidence_by_ordinal[signal.ordinal] = evidence
            trigger_ids.append(evidence.evidence_id)
            _bind_signal(
                app.objects,
                evidence,
                signal,
                objects,
                principal,
                tenant_id=TENANT,
                command_prefix="h7-bind",
            )

        if batch_index == 3:
            old = evidence_by_ordinal[1]
            new = evidence_by_ordinal[21]
            targets = tuple(
                item
                for item in app.memory.by_evidence(TENANT, frozenset({old.evidence_id}), principal)
                if item.is_current
            )
            request_start = len(recorder.requests)
            history_before = counting_store.history_reads
            outcome = None
            reconcile_error: Exception | None = None
            replay_verified = False
            if len(targets) == 1:
                reconcile_run_id = RunId("state-history-h7-reconcile-21")
                reconcile_context = app.retrieval.bootstrap(
                    TENANT,
                    principal,
                    BootstrapRequest(
                        mode=BootstrapMode.RECONCILIATION,
                        scope_id=reconcile_run_id,
                        trigger_evidence_id=new.evidence_id,
                        previous_evidence_id=old.evidence_id,
                        object_ids=(objects["Atlas"].object_id,),
                        directly_affected_proposition_ids=(targets[0].proposition_id,),
                        reconciliation_coverage=ReconciliationCoverageInput(
                            scope_id="h7-contract-correction",
                            complete=True,
                            note="The frozen total-order source has one directly affected target.",
                        ),
                        budget=RetrievalBudget(max_results=10, max_characters=20_000),
                    ),
                )
                reconcile_request = SemanticRunRequest(
                    tenant_id=TENANT,
                    semantic_run_id=reconcile_run_id,
                    principal=principal,
                    mode=RunMode.RECONCILE,
                    capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
                    context=reconcile_context,
                    config=config,
                )
                try:
                    outcome = semantic_loop.run(reconcile_request)
                    calls_after = len(recorder.requests)
                    history_after = counting_store.history_reads
                    replay = semantic_loop.run(reconcile_request)
                    replay_verified = bool(
                        replay.replayed
                        and replay == outcome.model_copy(update={"replayed": True})
                        and len(recorder.requests) == calls_after
                        and counting_store.history_reads == history_after
                    )
                except Exception as caught:
                    reconcile_error = caught
                    execution_errors.append(
                        {
                            "stage": "reconciliation",
                            "error_type": type(caught).__name__,
                            "error_message": str(caught),
                        }
                    )
            memory_after = _memory_summary(app, principal)
            reconciliation = {
                "old_signal_ordinal": 1,
                "new_signal_ordinal": 21,
                "current_target_count": len(targets),
                "semantic_attempts": len(recorder.requests) - request_start,
                "history_reads": counting_store.history_reads - history_before,
                "replay_verified": replay_verified,
                "error_type": (None if reconcile_error is None else type(reconcile_error).__name__),
                "disposition": None if outcome is None else outcome.disposition.value,
                "memory_after": memory_after,
                "passed": bool(
                    outcome is not None
                    and outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
                    and len(targets) == 1
                    and memory_after["contract_50_count"] == 0
                    and memory_after["contract_52_count"] == 1
                    and replay_verified
                ),
            }

        run_id = RunId(f"state-history-h7-batch-{batch_index}")
        context = app.retrieval.bootstrap(
            TENANT,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_ids=tuple(trigger_ids),
                budget=RetrievalBudget(max_results=BATCH_SIZE, max_characters=20_000),
            ),
        )
        request = SemanticRunRequest(
            tenant_id=TENANT,
            semantic_run_id=run_id,
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
            context=context,
            config=config,
        )
        request_start = len(recorder.requests)
        response_start = len(recorder.responses)
        history_before = counting_store.history_reads
        outcome = None
        batch_error: Exception | None = None
        replay_verified = False
        try:
            outcome = semantic_loop.run(request)
            calls_after = len(recorder.requests)
            history_after = counting_store.history_reads
            replay = semantic_loop.run(request)
            replay_verified = bool(
                replay.replayed
                and replay == outcome.model_copy(update={"replayed": True})
                and len(recorder.requests) == calls_after
                and counting_store.history_reads == history_after
            )
        except Exception as caught:
            batch_error = caught
            execution_errors.append(
                {
                    "stage": "batch",
                    "batch": batch_index,
                    "error_type": type(caught).__name__,
                    "error_message": str(caught),
                }
            )
        batch_requests = recorder.requests[request_start:]
        batch_responses = recorder.responses[response_start:]
        projection = _history_projection(batch_requests)
        history_text = " ".join(cast(list[str], projection["summaries"])).casefold()
        required_history_passed = all(
            term.casefold() in history_text for term in expectation.required_history_terms
        )
        forbidden_history_absent = all(
            term.casefold() not in history_text for term in expectation.forbidden_history_terms
        )
        state_snapshot = app.object_states.load(
            TENANT,
            principal,
            context.snapshot,
            tuple(item.object_id for item in objects.values()),
        )
        current_by_id = {
            target.object_id: target.current
            for target in state_snapshot.targets
            if target.current is not None
        }
        atlas = current_by_id.get(objects["Atlas"].object_id)
        state_summary = "" if atlas is None else atlas.summary
        obligations = evaluate_semantic_obligations(expectation.obligations, (state_summary,))
        formation = None if atlas is None else atlas.formation_context
        projected_history = tuple(cast(list[int], projection["versions"]))
        formation_history = (
            ()
            if formation is None
            else tuple(item.state_version for item in formation.historical_state_inputs)
        )
        search_ordinals = (
            ()
            if formation is None
            else tuple(
                sorted(
                    ordinal
                    for ordinal, evidence in evidence_by_ordinal.items()
                    if evidence.evidence_id in formation.search_evidence_ids
                )
            )
        )
        search_count = _search_count(batch_responses)
        memory = _memory_summary(app, principal)
        duplicate_signal_has_basis = (
            any(
                evidence_by_ordinal[29].evidence_id in proposition.basis_evidence_ids
                for proposition in app.memory.current(TENANT, principal)
            )
            if 29 in evidence_by_ordinal
            else False
        )
        restricted_absent = bool(
            RESTRICTED_STATE_VERSION not in projected_history
            and restricted_evidence.evidence_id
            not in (() if formation is None else formation.model_evidence_ids)
            and RESTRICTED_SUBSTANCE.casefold() not in state_summary.casefold()
        )
        expected_memory = bool(
            (batch_index < 3 and memory["contract_50_count"] == 1)
            or (batch_index >= 3 and memory["contract_52_count"] == 1)
        )
        if batch_index < 5:
            expected_memory = (
                expected_memory and memory["bc9_count"] == 0 and memory["counterexample_count"] == 0
            )
        else:
            expected_memory = (
                expected_memory and memory["bc9_count"] == 1 and memory["counterexample_count"] == 1
            )
        batch_passed = bool(
            batch_error is None
            and outcome is not None
            and outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
            and atlas is not None
            and atlas.state_version == PUBLIC_BASELINE_STATE_VERSION + batch_index
            and obligations.passed
            and not citation_tokens(state_summary)
            and len(state_summary) <= 1_200
            and formation is not None
            and set(formation.trigger_evidence_ids) == set(trigger_ids)
            and formation_history == projected_history
            and search_count == expectation.expected_searches
            and set(expectation.required_search_ordinals) <= set(search_ordinals)
            and required_history_passed
            and forbidden_history_absent
            and restricted_absent
            and expected_memory
            and not duplicate_signal_has_basis
            and replay_verified
        )
        batch_results.append(
            {
                "batch": batch_index,
                "signal_ordinals": [item.ordinal for item in batch],
                "signal_count": len(batch),
                "disposition": None if outcome is None else outcome.disposition.value,
                "error_type": None if batch_error is None else type(batch_error).__name__,
                "state_version": None if atlas is None else atlas.state_version,
                "state": state_summary,
                "semantic_obligations": obligations.model_dump(mode="json"),
                "compact": len(state_summary) <= 1_200,
                "citation_free": not citation_tokens(state_summary),
                "history": projection,
                "required_history_passed": required_history_passed,
                "forbidden_history_absent": forbidden_history_absent,
                "formation_history_versions": list(formation_history),
                "formation_history_exact": formation_history == projected_history,
                "formation_trigger_count": (
                    0 if formation is None else len(formation.trigger_evidence_ids)
                ),
                "searches": search_count,
                "expected_searches": expectation.expected_searches,
                "search_evidence_ordinals": list(search_ordinals),
                "required_search_ordinals": list(expectation.required_search_ordinals),
                "restricted_history_filtered": restricted_absent,
                "memory": memory,
                "duplicate_signal_29_has_proposition_basis": duplicate_signal_has_basis,
                "semantic_attempts": len(batch_requests),
                "history_reads": counting_store.history_reads - history_before,
                "replay_verified": replay_verified,
                "passed": batch_passed,
            }
        )

    prompts: list[dict[str, Any]] = []
    renderer = CodexCliProvider(CodexCliConfig())
    for ordinal, turn_request in enumerate(recorder.requests, start=1):
        prompt = renderer.render_prompt(turn_request)
        prompts.append(
            {
                "ordinal": ordinal,
                "semantic_run_id": str(turn_request.context.snapshot.scope_id),
                "characters": len(prompt),
                "sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "restricted_substance_absent": RESTRICTED_SUBSTANCE.casefold()
                not in prompt.casefold(),
            }
        )
    final_memory = _memory_summary(app, principal)
    reactivation = {
        "legal_cause": bool(
            batch_results[1]["semantic_obligations"]["passed"]
            and batch_results[2]["semantic_obligations"]["passed"]
            and batch_results[3]["required_history_passed"]
            and batch_results[3]["semantic_obligations"]["passed"]
        ),
        "capacity_rule": bool(
            batch_results[1]["semantic_obligations"]["passed"]
            and batch_results[2]["semantic_obligations"]["passed"]
            and batch_results[4]["required_history_passed"]
            and batch_results[4]["semantic_obligations"]["passed"]
        ),
        "review_counterexample": bool(
            batch_results[1]["semantic_obligations"]["passed"]
            and batch_results[2]["semantic_obligations"]["passed"]
            and batch_results[4]["required_history_passed"]
            and final_memory["counterexample_count"] == 1
        ),
    }
    passed = bool(
        len(batch_results) == 5
        and all(bool(item["passed"]) for item in batch_results)
        and reconciliation is not None
        and bool(reconciliation["passed"])
        and all(reactivation.values())
        and not execution_errors
        and all(item["characters"] <= RENDERED_PROMPT_LIMIT for item in prompts)
        and all(item["restricted_substance_absent"] for item in prompts)
        and len(recorder.requests) <= PHYSICAL_CALL_LIMIT
    )
    return {
        "assay_version": ASSAY_VERSION,
        "prompt_version": PROMPT_VERSION,
        "provider_id": provider_id,
        "model_version": model_version,
        "signal_count": len(SIGNALS),
        "batch_size": BATCH_SIZE,
        "batch_count": len(EXPECTATIONS),
        "completed_batch_count": len(batch_results),
        "restricted_history_seed_count": 1,
        "restricted_history_fixture": (
            "evaluation-only legacy-or-revoked-visibility row in the real State store; current "
            "admission remains unchanged"
        ),
        "semantic_attempts": len(recorder.requests),
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "execution_config": config.model_dump(mode="json"),
        "automatic_history_selection": True,
        "oracle_history_injection": False,
        "batches": batch_results,
        "reconciliation": reconciliation,
        "reactivation": reactivation,
        "final_memory": final_memory,
        "prompt_projections": prompts,
        "execution_errors": execution_errors,
        "total_history_reads": counting_store.history_reads,
        "corpus_digest": _digest([item.__dict__ for item in SIGNALS]),
        "expectation_digest": _digest(
            [
                {
                    "state": item.state,
                    "obligations": item.obligations.model_dump(mode="json"),
                    "expected_searches": item.expected_searches,
                    "required_search_ordinals": item.required_search_ordinals,
                    "required_history_terms": item.required_history_terms,
                    "forbidden_history_terms": item.forbidden_history_terms,
                }
                for item in EXPECTATIONS
            ]
        ),
        "passed": passed,
    }


def build_provider_free_receipt(database_url: str) -> dict[str, Any]:
    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)

    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    execution = execute_h7(
        connect,
        ProviderFreeH7Model(),
        provider_id="provider-free-state-history-h7",
        model_version="frozen-h7-responses-v1",
    )
    dependencies = _dependencies()
    passed = bool(execution["passed"] and all(item["passed"] for item in dependencies.values()))
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "kind": "state-history-longitudinal-provider-free-preflight",
        "assay_version": ASSAY_VERSION,
        "provider_free": True,
        "executed_provider_calls": 0,
        "runtime_manifest": _runtime_manifest(include_git=False),
        "dependency_receipts": dependencies,
        "execution": execution,
        "summary": {
            "passed": passed,
            "completed_batches": execution["completed_batch_count"],
            "total_batches": execution["batch_count"],
            "semantic_attempts": execution["semantic_attempts"],
            "executed_provider_calls": 0,
            "reactivations_passed": sum(bool(item) for item in execution["reactivation"].values()),
            "reactivations_total": len(execution["reactivation"]),
            "restricted_history_filtered": all(
                bool(item["restricted_history_filtered"]) for item in execution["batches"]
            ),
            "replay_passed": all(bool(item["replay_verified"]) for item in execution["batches"]),
        },
    }
    receipt["receipt_digest"] = _digest(receipt)
    return receipt


def _validated_preflight(manifest: dict[str, object]) -> dict[str, object]:
    preflight = json.loads(H7_PREFLIGHT.read_text(encoding="utf-8"))
    if preflight["assay_version"] != ASSAY_VERSION:
        raise RuntimeError("H7 preflight assay version changed")
    if not bool(preflight["summary"]["passed"]):
        raise RuntimeError("H7 provider-free preflight did not pass")
    if preflight["runtime_manifest"]["digest"] != manifest["digest"]:
        raise RuntimeError("H7 live runtime bytes differ from provider-free preflight")
    return {
        "path": str(H7_PREFLIGHT.relative_to(ROOT)),
        "sha256": _file_sha256(H7_PREFLIGHT),
        "receipt_digest": preflight["receipt_digest"],
        "passed": True,
    }


def _write_immutable(path: Path, rendered: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite differing artifact: {path}") from None


def _run_live(args: argparse.Namespace) -> int:
    manifest = _runtime_manifest(include_git=True)
    if manifest["git_dirty"]:
        raise RuntimeError("H7 live run requires committed, clean runtime bytes")
    preflight = _validated_preflight(manifest)
    output = cast(Path, args.output)
    prompt_log = output.with_suffix(".prompts.jsonl")
    attempt_log = output.with_suffix(".attempts.jsonl")
    existing = [path for path in (output, prompt_log, attempt_log) if path.exists()]
    if existing:
        raise RuntimeError(f"H7 immutable live artifacts already exist: {existing}")
    output.parent.mkdir(parents=True, exist_ok=True)
    _write_immutable(prompt_log, "")
    _write_immutable(attempt_log, "")
    with psycopg.connect(args.database_url) as connection:
        apply_migrations(connection)

    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    adapter = BudgetedModelAdapter(
        provider,
        physical_call_limit=PHYSICAL_CALL_LIMIT,
        rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
    )
    durable = DurableLiveModel(provider, adapter, prompt_log, attempt_log)

    def connect() -> Connection[Any]:
        return psycopg.connect(args.database_url)

    execution = execute_h7(
        connect,
        durable,
        provider_id="codex-cli-state-history-h7",
        model_version=args.model,
    )
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "kind": "state-history-longitudinal-live-assay",
        "provider_free": False,
        "assay_version": ASSAY_VERSION,
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "runtime_manifest": manifest,
        "provider_free_preflight": preflight,
        "dependency_receipts": _dependencies(),
        "physical_call_cap": PHYSICAL_CALL_LIMIT,
        "physical_model_calls": len(adapter.records),
        "model_usage": adapter.usage.model_dump(mode="json"),
        "model_call_records": [_call_record(item) for item in adapter.records],
        "prompt_log": str(prompt_log.relative_to(ROOT)),
        "prompt_log_sha256": _file_sha256(prompt_log),
        "attempt_log": str(attempt_log.relative_to(ROOT)),
        "attempt_log_sha256": _file_sha256(attempt_log),
        "execution": execution,
        "summary": {
            "passed": bool(execution["passed"]),
            "completed_batches": execution["completed_batch_count"],
            "total_batches": execution["batch_count"],
            "semantic_attempts": execution["semantic_attempts"],
            "physical_model_calls": len(adapter.records),
            "all_physical_calls_succeeded": all(item.succeeded for item in adapter.records),
            "reactivations_passed": sum(bool(item) for item in execution["reactivation"].values()),
            "reactivations_total": len(execution["reactivation"]),
        },
        "created_at": datetime.now(UTC).isoformat(),
    }
    receipt["receipt_digest"] = _digest(receipt)
    _write_immutable(
        output,
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n",
    )
    print(json.dumps(receipt["summary"], indent=2, sort_keys=True))
    return 0 if bool(receipt["summary"]["passed"]) else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=240)
    args = parser.parse_args(argv)
    args.output = args.output if args.output.is_absolute() else ROOT / args.output
    if args.output.exists():
        parser.error("--output must name a new immutable receipt")
    if args.provider_free:
        receipt = build_provider_free_receipt(args.database_url)
        _write_immutable(
            args.output,
            json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n",
        )
        print(json.dumps(receipt["summary"], indent=2, sort_keys=True))
        return 0 if bool(receipt["summary"]["passed"]) else 1
    return _run_live(args)


if __name__ == "__main__":
    raise SystemExit(main())
