"""Run the sealed 30-signal Cloudflare forced-Retrieval qualification.

Every evaluation-issued model context starts without its gold official Evidence and must Search
exactly once; the unchanged raw bootstrap is recorded separately. The default scripted lane is the
exact-byte preflight. The Codex CLI lane requires separate explicit authorization. Local
deterministic embeddings prove vector mechanics only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

import psycopg
from psycopg import sql

from fyralis.evidence import Evidence, EvidenceCandidate, EvidenceKind, EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId, RunId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    BudgetReport,
    ContextBundle,
    ContextTrigger,
    CoverageLimitations,
    PostgresEmbeddingIndex,
    PostgresRetrieval,
    RetrievalBudget,
    SearchRequest,
    SearchResultBundle,
    anchors_from_contexts,
)
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    PostgresRunJournal,
    RememberCall,
    ReplaceCall,
    RunCapability,
    RunMode,
    SearchCall,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunOutcome,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from scripts.migrate import apply_migrations
from scripts.run_public_company_retrieval_assay import (
    FIXTURE as BASE_FIXTURE,
)
from scripts.run_public_company_retrieval_assay import (
    TENANT,
    LocalEvaluationEmbedding,
    RecordingProvider,
    _all_evidence,
    _all_propositions,
    _append_document,
    _finalize,
    _register_objects,
    _register_sources,
)

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests" / "retrieval" / "fixtures" / "cloudflare_30_signal_retrieval_v1.json"
PHYSICAL_CALL_LIMIT = 90
RUNTIME_FILES = (
    "src/fyralis/providers/codex_cli.py",
    "src/fyralis/retrieval/algebra.py",
    "src/fyralis/retrieval/execution.py",
    "src/fyralis/retrieval/fusion.py",
    "src/fyralis/retrieval/optional_vectors.py",
    "src/fyralis/retrieval/postgres.py",
    "src/fyralis/retrieval/query.py",
    "src/fyralis/semantic_loop/admission.py",
    "src/fyralis/semantic_loop/prompts.py",
    "src/fyralis/semantic_loop/runtime.py",
    "src/fyralis/semantic_loop/tools.py",
    "scripts/run_public_company_retrieval_assay.py",
    "scripts/run_cloudflare_30_signal_retrieval_assay.py",
    "tests/retrieval/fixtures/cloudflare_public_company_v1.json",
    "tests/retrieval/fixtures/cloudflare_30_signal_retrieval_v1.json",
)


class AssayFailure(RuntimeError):
    """A sealed qualification invariant did not hold."""


class SemanticProvider(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...


class ThirtySignalScriptedProvider:
    """Contract-perfect oracle for all thirty forced-Retrieval cases."""

    def __init__(self, manifest: dict[str, Any]) -> None:
        self._signals = {item["signal_id"]: item for item in manifest["signals"]}

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        signal = self._signal(request)
        if not request.search_results:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=tuple(signal["search_questions"])),)
            )

        action = signal["action"]
        evidence = _evidence_containing(request, action["evidence_fragment"])
        if action["tool"] == "remember":
            return _finalize(
                RememberCall(statement=f"{action['meaning']} ⟦{evidence.handle.token}⟧")
            )
        if action["tool"] == "replace":
            target = _proposition_containing(request, action["target_fragment"])
            return _finalize(
                ReplaceCall(
                    target=target.handle,
                    statement=f"{action['meaning']} ⟦{evidence.handle.token}⟧",
                )
            )
        if action["tool"] == "answer":
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=action["answer_text"],
                                factual=True,
                                citation_handles=(evidence.handle,),
                            ),
                        ),
                        coverage_statement=(
                            "Limited to the newly retrieved frozen official company Evidence."
                        ),
                    ),
                )
            )
        raise AssayFailure(f"unsupported oracle tool: {action['tool']}")

    def _signal(self, request: SemanticTurnRequest) -> dict[str, Any]:
        matches = {
            match.group(0)
            for evidence in request.context.visible_evidence
            for match in re.finditer(r"CF30-\d{2}", evidence.content)
        }
        if len(matches) != 1:
            raise AssayFailure(f"expected one signal identifier, observed {sorted(matches)}")
        return self._signals[next(iter(matches))]


def _evidence_containing(request: SemanticTurnRequest, fragment: str):  # type: ignore[no-untyped-def]
    matches = {
        str(item.handle): item
        for item in _all_evidence(request)
        if fragment.casefold() in item.content.casefold()
    }
    if len(matches) != 1:
        observed = tuple(item.content[:160] for item in _all_evidence(request))
        raise AssayFailure(
            f"expected one issued Evidence containing {fragment!r}; observed={observed!r}"
        )
    return next(iter(matches.values()))


def _proposition_containing(request: SemanticTurnRequest, fragment: str):  # type: ignore[no-untyped-def]
    matches = {
        str(item.handle): item
        for item in _all_propositions(request)
        if fragment.casefold() in item.meaning.casefold()
    }
    if len(matches) != 1:
        raise AssayFailure(f"expected one issued Proposition containing {fragment!r}")
    return next(iter(matches.values()))


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _append_control(
    ledger: EvidenceLedger,
    *,
    item: str,
    content: str,
    compartments: frozenset[str] = frozenset(),
) -> Evidence:
    return ledger.append(
        EvidenceCandidate(
            tenant_id=TENANT,
            source_instance_id="cloudflare-internal-intake",
            source_item_key=item,
            revision_key="r1",
            revision_order=1,
            kind=EvidenceKind.MESSAGE,
            content=content,
            source_created_at=datetime(2026, 8, 10, 22, 0, tzinfo=UTC),
            author_locator="qualification-control@fyralis.example",
            source_locator=f"synthetic://cloudflare/qualification/{item}",
            access=AccessLabel(
                tenant_id=TENANT,
                required_compartments=compartments,
            ),
            attributes=(("qualification_control", "true"),),
        ),
        f"cloudflare-30-control-{item}",
    ).evidence


def _pointer_document(signal: dict[str, Any], frozen_at: datetime) -> dict[str, Any]:
    return {
        "document_id": f"pointer-{signal['signal_id'].casefold()}",
        "source_instance_id": "cloudflare-internal-intake",
        "source_item_key": signal["signal_id"].casefold(),
        "revision_key": "r1",
        "revision_order": 1,
        "kind": "message",
        "source_created_at": (frozen_at + timedelta(seconds=signal["ordinal"])).isoformat(),
        "author_locator": "qualification-intake@fyralis.example",
        "source_locator": f"synthetic://cloudflare/qualification/{signal['signal_id'].casefold()}",
        "content": f"[{signal['signal_id']}] {signal['pointer']}",
        # These pointer-only queue items intentionally arrive before Object resolution. Binding
        # Cloudflare here lets bootstrap satisfy the need and would no longer test model Search.
        "object_names": [],
    }


def _run_loop(
    provider: SemanticProvider,
    retrieval: PostgresRetrieval,
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    memory: MemoryLedger,
    journal: PostgresRunJournal,
    request: SemanticRunRequest,
) -> SemanticRunOutcome:
    return SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        memory,
        journal,
    ).run(request)


def _withhold_to_pointer(
    raw: ContextBundle,
    signal: dict[str, Any],
) -> ContextBundle:
    """Create the declared evaluation-only pointer context over the unchanged raw snapshot."""

    pointer_matches = tuple(
        item for item in raw.visible_evidence if signal["signal_id"] in item.content
    )
    _require(
        len(pointer_matches) == 1,
        f"{signal['signal_id']} raw bootstrap omitted its trigger pointer",
    )
    pointer = pointer_matches[0]
    source_matches = tuple(
        item for item in raw.source_context if item.handle == pointer.source_handle
    )
    _require(
        len(source_matches) == 1,
        f"{signal['signal_id']} pointer source was not issued",
    )
    mode = BootstrapMode.ASSIMILATION if signal["mode"] == "assimilate" else BootstrapMode.ANSWER
    trigger = (
        ContextTrigger(mode=mode, evidence_handle=pointer.handle)
        if mode == BootstrapMode.ASSIMILATION
        else ContextTrigger(mode=mode, question=signal["pointer"])
    )
    snapshot = raw.snapshot
    return ContextBundle(
        tenant_id=raw.tenant_id,
        mode=mode,
        snapshot=snapshot,
        trigger=trigger,
        resolved_objects=(),
        source_context=source_matches,
        current_propositions=(),
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        visible_evidence=(pointer,),
        unsettled_reconciliation_coverage=raw.unsettled_reconciliation_coverage.model_copy(
            update={"pending_target_handles": ()}
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=(pointer.source_handle,),
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            semantic_cutoff_version=snapshot.semantic_cutoff_version,
            object_cutoff_version=snapshot.object_cutoff_version,
            binding_cutoff_sequence=snapshot.binding_cutoff_sequence,
            access_policy_version=snapshot.access_policy_version,
            access_scope_digest=snapshot.access_scope_digest,
            omissions=(
                "evaluation-only withholding retained the pointer and removed all other raw "
                "bootstrap records before the model turn",
            ),
            truncated=True,
        ),
        budget_report=BudgetReport(
            max_results=1,
            max_characters=20_000,
            consumed_results=1,
            consumed_characters=len(pointer.content),
            omitted_results=max(0, raw.budget_report.consumed_results - 1),
            truncated=raw.budget_report.consumed_results > 1,
        ),
        why_retrieved=(),
    )


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise AssayFailure(message)


def _pathways(*results: SearchResultBundle) -> set[str]:
    return {
        receipt.pathway
        for result in results
        for need in result.information_needs
        for receipt in need.program_receipts
    }


def _missing_fragments(meaning: str, required: Iterable[str]) -> tuple[str, ...]:
    normalized = meaning.casefold()
    return tuple(fragment for fragment in required if fragment.casefold() not in normalized)


def _matching_current(current: Iterable[Any], required: Iterable[str]) -> tuple[Any, ...]:
    required_tuple = tuple(required)
    return tuple(item for item in current if not _missing_fragments(item.meaning, required_tuple))


def _validate_signal_outcome(
    signal: dict[str, Any],
    outcome: SemanticRunOutcome,
    target: Evidence,
    memory: MemoryLedger,
    principal: PrincipalContext,
    memory_before: tuple[object, ...],
    *,
    strict_oracle: bool,
    required_current_fragments: tuple[str, ...],
    allowed_created_slots: dict[str, tuple[str, ...]],
) -> dict[str, Any]:
    action = signal["action"]
    _require(outcome.searches == 1, f"{signal['signal_id']} did not Search exactly once")
    if action["tool"] in {"remember", "replace"}:
        current = memory.current(TENANT, principal)
        if not strict_oracle and outcome.disposition == SemanticDisposition.COMPLETED_NO_CHANGE:
            matches = _matching_current(current, required_current_fragments)
            _require(
                matches,
                f"{signal['signal_id']} no-change left its semantic slot uncovered",
            )
            _require(
                any(
                    target.evidence_id
                    in {*item.basis_evidence_ids, *item.corroborating_evidence_ids}
                    for item in matches
                ),
                f"{signal['signal_id']} no-change slot lacks gold provenance",
            )
            if action["tool"] == "replace":
                _require(
                    not any(action["target_fragment"] in item.meaning for item in current),
                    f"{signal['signal_id']} no-change left its predecessor current",
                )
            _require(
                current == memory_before,
                f"{signal['signal_id']} no-change unexpectedly mutated Memory",
            )
            return {
                "status": "semantic_covered_no_change",
                "covering_proposition_ids": sorted(str(item.proposition_id) for item in matches),
                "actual_meanings": sorted(item.meaning for item in matches),
                "oracle_exact": False,
                "gold_provenance_present": True,
            }
        _require(
            outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES,
            f"{signal['signal_id']} did not commit",
        )
        commit = outcome.memory_commit
        _require(commit is not None, f"{signal['signal_id']} omitted its Memory commit")
        if strict_oracle:
            _require(
                len(commit.created_proposition_ids) == 1,
                f"{signal['signal_id']} did not create exactly one Proposition",
            )
        else:
            _require(
                bool(commit.created_proposition_ids),
                f"{signal['signal_id']} write created no Proposition",
            )
        created_ids = set(commit.created_proposition_ids)
        created = tuple(item for item in current if item.proposition_id in created_ids)
        _require(
            len(created) == len(created_ids),
            f"{signal['signal_id']} created Proposition is not current",
        )
        if strict_oracle:
            _require(
                created[0].meaning == action["meaning"],
                f"{signal['signal_id']} canonical meaning mismatch",
            )
        else:
            slot_matches = {
                str(item.proposition_id): tuple(
                    slot_id
                    for slot_id, required in allowed_created_slots.items()
                    if not _missing_fragments(item.meaning, required)
                )
                for item in created
            }
            unmapped_created = tuple(
                proposition_id for proposition_id, slot_ids in slot_matches.items() if not slot_ids
            )
            _require(
                not unmapped_created,
                f"{signal['signal_id']} created Propositions outside sealed document slots: "
                f"{unmapped_created}",
            )
            _require(
                bool(_matching_current(current, required_current_fragments)),
                f"{signal['signal_id']} live write left its semantic slot uncovered",
            )
        _require(
            all(target.evidence_id in item.basis_evidence_ids for item in created),
            f"{signal['signal_id']} gold Evidence missing from basis",
        )
        if action["tool"] == "replace":
            _require(
                not any(action["target_fragment"] in item.meaning for item in current),
                f"{signal['signal_id']} left its predecessor current",
            )
        return {
            "status": "committed",
            "created_proposition_ids": sorted(str(item.proposition_id) for item in created),
            "actual_meanings": sorted(item.meaning for item in created),
            "oracle_exact": len(created) == 1 and created[0].meaning == action["meaning"],
            "basis_evidence_ids": sorted(
                {str(evidence_id) for item in created for evidence_id in item.basis_evidence_ids}
            ),
        }

    _require(
        outcome.disposition == SemanticDisposition.ANSWERED,
        f"{signal['signal_id']} did not answer",
    )
    answer = outcome.answer
    _require(answer is not None, f"{signal['signal_id']} omitted Answer")
    answer_text = " ".join(item.text for item in answer.segments)
    _require(
        all(
            fragment.casefold() in answer_text.casefold()
            for fragment in action["required_answer_fragments"]
        ),
        f"{signal['signal_id']} answer omitted a sealed fragment",
    )
    _require(
        target.evidence_id in {item.evidence_id for item in outcome.answer_citations},
        f"{signal['signal_id']} did not cite its gold Evidence",
    )
    _require(
        memory.current(TENANT, principal) == memory_before,
        f"{signal['signal_id']} question mutated Memory",
    )
    return {
        "answer_text": answer_text,
        "answer_citations": [item.model_dump(mode="json") for item in outcome.answer_citations],
        "memory_unchanged": True,
    }


def _run_assay(
    provider: RecordingProvider,
    config: SemanticExecutionConfig,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    base = _load(BASE_FIXTURE)
    frozen_at = datetime.fromisoformat(str(base["frozen_at"]).replace("Z", "+00:00"))
    official_documents = {
        item["document_id"]: item
        for item in base["documents"]
        if str(item["source_locator"]).startswith("https://")
    }
    database = f"fyralis_cloudflare_30_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        principal = PrincipalContext(
            tenant_id=TENANT,
            principal_id=PrincipalId("cloudflare-30-qualification"),
            policy_version=1,
        )
        clock = FrozenClock(frozen_at)
        ledger = EvidenceLedger(connect, clock=clock)
        registry = ObjectRegistry(connect, ledger, clock=clock)
        memory = MemoryLedger(connect, clock=clock)
        journal = PostgresRunJournal(connect, clock=clock)
        _register_sources(ledger, base)
        _register_objects(registry)
        hidden = _append_control(
            ledger,
            item="hidden-exact-distractor",
            content="CF30-HIDDEN-NEEDLE exact restricted qualification distractor.",
            compartments=frozenset({"legal"}),
        )
        visible = _append_control(
            ledger,
            item="visible-exact-control",
            content="CF30-HIDDEN-NEEDLE visible public qualification control.",
        )

        transport = LocalEvaluationEmbedding()
        index = PostgresEmbeddingIndex(connect, transport)
        evidence_by_document: dict[str, Evidence] = {}
        signal_receipts: list[dict[str, Any]] = []
        last_context = None
        strict_oracle = config.provider_id.endswith("-scripted")
        live_fragments = manifest["live_evaluation"]["required_current_fragments"]
        _require(
            set(live_fragments)
            == {
                signal["signal_id"]
                for signal in manifest["signals"]
                if signal["mode"] == "assimilate"
            },
            "live evaluator must define every and only assimilation signal",
        )
        expected_current_ids: set[str] = set()
        live_slots_by_document = {
            document_id: {
                signal["signal_id"]: tuple(live_fragments[signal["signal_id"]])
                for signal in manifest["signals"]
                if signal["mode"] == "assimilate"
                and signal["action"]["target_document_id"] == document_id
            }
            for document_id in {
                signal["action"]["target_document_id"]
                for signal in manifest["signals"]
                if signal["mode"] == "assimilate"
            }
        }

        for signal in manifest["signals"]:
            introduced = signal.get("introduce_document_id")
            if introduced is not None:
                _require(
                    introduced not in evidence_by_document,
                    f"{signal['signal_id']} reintroduced {introduced}",
                )
                evidence_by_document[introduced] = _append_document(
                    ledger,
                    registry,
                    principal,
                    official_documents[introduced],
                )
            action = signal["action"]
            target_document_id = action["target_document_id"]
            _require(
                target_document_id in evidence_by_document,
                f"{signal['signal_id']} target was not introduced",
            )
            target = evidence_by_document[target_document_id]
            pointer = _append_document(
                ledger,
                registry,
                principal,
                _pointer_document(signal, frozen_at),
            )

            generation_id = f"cloudflare-30-{signal['ordinal']:02d}"
            projection = index.refresh_generation(TENANT, generation_id)
            index.activate_generation(TENANT, projection.generation_id)
            retrieval = PostgresRetrieval(connect, candidate_backend=index)
            run_mode = RunMode.ASSIMILATE if signal["mode"] == "assimilate" else RunMode.QUESTION
            raw_context = retrieval.bootstrap(
                TENANT,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=RunId(f"cloudflare-30-{signal['signal_id'].casefold()}"),
                    trigger_evidence_id=pointer.evidence_id,
                    budget=RetrievalBudget(max_results=1, max_characters=20_000),
                ),
            )
            raw_initial_evidence = retrieval.expose(TENANT, principal, raw_context).evidence
            raw_initial_ids = {item.evidence_id for item in raw_initial_evidence}
            context = _withhold_to_pointer(raw_context, signal)
            initial_evidence = retrieval.expose(TENANT, principal, context).evidence
            initial_ids = {item.evidence_id for item in initial_evidence}
            _require(
                target.evidence_id not in initial_ids,
                f"{signal['signal_id']} gold Evidence leaked into evaluation-issued context",
            )
            _require(
                pointer.evidence_id in initial_ids,
                f"{signal['signal_id']} evaluation-issued context omitted its pointer",
            )
            _require(
                context.snapshot.scope_id
                == RunId(f"cloudflare-30-{signal['signal_id'].casefold()}"),
                f"{signal['signal_id']} changed the raw frozen snapshot",
            )
            memory_before = memory.current(TENANT, principal)
            capabilities = (
                frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT})
                if run_mode == RunMode.ASSIMILATE
                else frozenset({RunCapability.SEARCH, RunCapability.ANSWER})
            )
            outcome = _run_loop(
                provider,
                retrieval,
                ledger,
                registry,
                memory,
                journal,
                SemanticRunRequest(
                    tenant_id=TENANT,
                    semantic_run_id=context.snapshot.scope_id,
                    principal=principal,
                    mode=run_mode,
                    capabilities=capabilities,
                    context=context,
                    config=config,
                ),
            )
            last_context = context
            effect = _validate_signal_outcome(
                signal,
                outcome,
                target,
                memory,
                principal,
                memory_before,
                strict_oracle=strict_oracle,
                required_current_fragments=tuple(live_fragments.get(signal["signal_id"], ())),
                allowed_created_slots=live_slots_by_document.get(target_document_id, {}),
            )
            if action["tool"] in {"remember", "replace"} and outcome.memory_commit is not None:
                commit = outcome.memory_commit
                expected_current_ids.difference_update(
                    str(item) for item in commit.affected_proposition_ids
                )
                expected_current_ids.update(str(item) for item in commit.created_proposition_ids)
            signal_receipts.append(
                {
                    "ordinal": signal["ordinal"],
                    "signal_id": signal["signal_id"],
                    "mode": signal["mode"],
                    "gold_document_id": target_document_id,
                    "gold_evidence_id": target.evidence_id,
                    "raw_bootstrap_evidence_ids": sorted(str(item) for item in raw_initial_ids),
                    "raw_bootstrap_contained_gold": target.evidence_id in raw_initial_ids,
                    "initial_evidence_ids": sorted(str(item) for item in initial_ids),
                    "gold_absent_from_evaluation_context": True,
                    "evaluation_withholding": True,
                    "outcome": outcome.model_dump(mode="json", exclude_none=True),
                    "effect": effect,
                    "projection": projection.__dict__,
                }
            )

        _require(last_context is not None, "manifest contained no signals")
        retrieval = PostgresRetrieval(connect, candidate_backend=index)
        visible_control_context = retrieval.bootstrap(
            TENANT,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=last_context.snapshot.scope_id,
                trigger_evidence_id=visible.evidence_id,
                budget=RetrievalBudget(max_results=5, max_characters=20_000),
            ),
        )
        _require(
            visible_control_context.snapshot.model_dump(exclude={"frozen_at"})
            == last_context.snapshot.model_dump(exclude={"frozen_at"}),
            "visible-control probe did not preserve the final canonical cutoffs",
        )
        visible_control_exposed = retrieval.expose(
            TENANT, principal, visible_control_context
        ).evidence
        visible_control_ids = {item.evidence_id for item in visible_control_exposed}
        _require(
            visible.evidence_id in visible_control_ids,
            "visible access control was not exposed by its authorized trigger",
        )
        visible_control_handle = next(
            item.handle
            for item in visible_control_exposed
            if item.evidence_id == visible.evidence_id
        )
        visible_control_context = visible_control_context.model_copy(
            update={"snapshot": last_context.snapshot}
        )
        exact_handle = last_context.visible_evidence[0].handle
        matrix = retrieval.search(
            TENANT,
            principal,
            SearchRequest(
                questions=(
                    f"Explain {exact_handle}",
                    "What did press@cloudflare.com publish between 2026-06-01 and 2026-07-15?",
                    (
                        "What changed in Cloudflare's current full-year 2026 outlook revision "
                        "history, and what Evidence supports it?"
                    ),
                    (
                        "According to cloudflare-press, which purchased developer-tool "
                        "organization brought Vite into Cloudflare?"
                    ),
                ),
                snapshot=last_context.snapshot,
                anchors=anchors_from_contexts(last_context),
            ),
        )
        hidden_access = retrieval.search(
            TENANT,
            principal,
            SearchRequest(
                questions=("What does CF30-HIDDEN-NEEDLE say?",),
                snapshot=last_context.snapshot,
                anchors=anchors_from_contexts(last_context),
            ),
        )
        visible_access = retrieval.search(
            TENANT,
            principal,
            SearchRequest(
                questions=(f"Explain {visible_control_handle}",),
                snapshot=last_context.snapshot,
                anchors=anchors_from_contexts(last_context, visible_control_context),
            ),
        )
        pathways = _pathways(matrix, hidden_access, visible_access)
        required_pathways = set(manifest["expected"]["required_pathways"])
        _require(
            required_pathways <= pathways,
            f"Retrieval matrix missed pathways: {sorted(required_pathways - pathways)}",
        )
        matrix_evidence_ids = {
            item.evidence_id
            for result in (matrix, hidden_access, visible_access)
            for item in retrieval.expose(TENANT, principal, result.results).evidence
        }
        _require(hidden.evidence_id not in matrix_evidence_ids, "restricted distractor leaked")
        _require(
            visible.evidence_id in matrix_evidence_ids,
            "visible access control was not found; "
            f"expected={visible.evidence_id}, "
            f"observed={sorted(str(item) for item in matrix_evidence_ids)}, "
            f"visible_access={visible_access.model_dump(mode='json')}",
        )
        vector_candidates = sum(
            receipt.candidate_count
            for result in (matrix, hidden_access, visible_access)
            for need in result.information_needs
            for receipt in need.program_receipts
            if receipt.pathway == "vector"
        )
        _require(vector_candidates > 0, "vector pathway produced no candidates")

        expected_current_by_signal = {
            signal["signal_id"]: signal["action"]["meaning"]
            for signal in manifest["signals"]
            if signal["action"]["tool"] == "remember"
        }
        for signal in manifest["signals"]:
            if signal["action"]["tool"] == "replace":
                replaced_signal_ids = {
                    signal_id
                    for signal_id, meaning in expected_current_by_signal.items()
                    if signal["action"]["target_fragment"] in meaning
                }
                _require(
                    len(replaced_signal_ids) == 1,
                    f"{signal['signal_id']} final oracle target is ambiguous",
                )
                for signal_id in replaced_signal_ids:
                    expected_current_by_signal.pop(signal_id)
                expected_current_by_signal[signal["signal_id"]] = signal["action"]["meaning"]
        final_current = memory.current(TENANT, principal)
        if strict_oracle:
            _require(
                {item.meaning for item in final_current}
                == set(expected_current_by_signal.values()),
                "final current Proposition set diverged from the sealed oracle",
            )
        _require(
            {str(item.proposition_id) for item in final_current} == expected_current_ids,
            "final current Proposition identity set diverged from accepted signal effects",
        )
        if strict_oracle:
            _require(
                len(final_current) == manifest["expected"]["final_current_propositions"],
                "final current Proposition count mismatch",
            )
        final_slot_matches = {
            signal_id: _matching_current(final_current, live_fragments[signal_id])
            for signal_id in expected_current_by_signal
        }
        missing_final_slots = tuple(
            signal_id for signal_id, matches in final_slot_matches.items() if not matches
        )
        _require(
            not missing_final_slots,
            f"final current Memory omitted semantic slots: {missing_final_slots}",
        )
        matched_current_ids = {
            str(item.proposition_id) for matches in final_slot_matches.values() for item in matches
        }
        unmapped_current_ids = tuple(
            sorted(
                str(item.proposition_id)
                for item in final_current
                if str(item.proposition_id) not in matched_current_ids
            )
        )
        _require(
            not unmapped_current_ids,
            f"final current Memory contained unmapped Propositions: {unmapped_current_ids}",
        )
        history_by_id = {
            item.proposition_id: item
            for current in final_current
            for item in memory.history(TENANT, current.proposition_id, principal).propositions
        }
        superseded = tuple(
            sorted(
                (item for item in history_by_id.values() if item.superseded_by is not None),
                key=lambda item: str(item.proposition_id),
            )
        )
        _require(
            len(superseded) == manifest["expected"]["superseded_predecessors"],
            "superseded predecessor count mismatch",
        )
        if config.provider_id.endswith("-scripted"):
            _require(
                len(provider.requests) == manifest["expected"]["scripted_semantic_calls"],
                "scripted physical call count mismatch",
            )
        return {
            "company": manifest["company"],
            "fixture_version": manifest["fixture_version"],
            "signal_summary": {
                "count": len(signal_receipts),
                "assimilation": sum(item["mode"] == "assimilate" for item in signal_receipts),
                "question": sum(item["mode"] == "question" for item in signal_receipts),
                "searches": sum(item["outcome"]["searches"] for item in signal_receipts),
                "semantic_calls": sum(
                    item["outcome"]["semantic_calls"] for item in signal_receipts
                ),
                "all_gold_absent_initially": all(
                    item["gold_absent_from_evaluation_context"] for item in signal_receipts
                ),
                "raw_bootstrap_gold_present_count": sum(
                    item["raw_bootstrap_contained_gold"] for item in signal_receipts
                ),
            },
            "signals": signal_receipts,
            "final_current_propositions": [item.model_dump(mode="json") for item in final_current],
            "final_semantic_slots": {
                signal_id: {
                    "required_fragments": live_fragments[signal_id],
                    "covering_proposition_ids": sorted(
                        str(item.proposition_id) for item in matches
                    ),
                }
                for signal_id, matches in final_slot_matches.items()
            },
            "topology": {
                "expected_current_propositions": manifest["expected"]["final_current_propositions"],
                "actual_current_propositions": len(final_current),
                "exact_row_count": len(final_current)
                == manifest["expected"]["final_current_propositions"],
                "semantic_slots": len(final_slot_matches),
                "all_semantic_slots_covered": True,
            },
            "superseded_predecessors": [item.model_dump(mode="json") for item in superseded],
            "retrieval_matrix": {
                "required_pathways": sorted(required_pathways),
                "observed_pathways": sorted(pathways),
                "vector_candidate_count": vector_candidates,
                "matrix": matrix.model_dump(mode="json"),
                "hidden_access_control": hidden_access.model_dump(mode="json"),
                "visible_access_control": visible_access.model_dump(mode="json"),
                "restricted_distractor_excluded": True,
                "visible_control_retrieved": True,
            },
            "embedding": {
                "claim_boundary": "Local deterministic transport; vector mechanics only.",
                "model_id": transport.model_id,
                "model_digest": transport.model_digest,
                "transport_batch_count": len(transport.calls),
                "active_snapshot": last_context.snapshot.candidate_backend.model_dump(mode="json"),
            },
        }
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


def _runtime_digest() -> str:
    hasher = hashlib.sha256()
    for relative in RUNTIME_FILES:
        hasher.update(relative.encode())
        hasher.update(b"\0")
        hasher.update((ROOT / relative).read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def _git_head() -> str:
    completed = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def _parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--provider", choices=("scripted", "codex-cli"), default="scripted")
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    args = parser.parse_args(argv)
    if args.provider == "codex-cli" and not args.authorize_live:
        parser.error("--provider codex-cli requires --authorize-live")
    if args.provider != "codex-cli" and args.authorize_live:
        parser.error("--authorize-live is valid only with --provider codex-cli")
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing receipt: {output}")
    return args


def main(argv: Iterable[str] | None = None) -> int:
    args = _parse_args(argv)
    manifest = _load(MANIFEST)
    started = datetime.now(UTC)
    if args.provider == "scripted":
        delegate: SemanticProvider = ThirtySignalScriptedProvider(manifest)
        model = "oracle-v1"
        reasoning = "not_applicable"
    else:
        model_config = CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
        delegate = CodexCliProvider(model_config)
        model = model_config.model
        reasoning = model_config.reasoning_effort
    provider = RecordingProvider(delegate, PHYSICAL_CALL_LIMIT)
    config = SemanticExecutionConfig(
        provider_id=f"cloudflare-30-{args.provider}",
        model_version=model,
        max_search_rounds=1,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
    )
    receipt: dict[str, Any] = {
        "kind": "cloudflare_30_signal_full_retrieval_assay",
        "claim_boundary": manifest["claim_boundary"],
        "started_at": started.isoformat(),
        "git_head": _git_head(),
        "runtime_tree_digest": _runtime_digest(),
        "manifest_digest": hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
        "base_fixture_digest": hashlib.sha256(BASE_FIXTURE.read_bytes()).hexdigest(),
        "provider": args.provider,
        "model": model,
        "reasoning_effort": reasoning,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "execution_config": config.model_dump(mode="json"),
        "deferred_qualifications": ["TODO-20260810-019", "TODO-20260810-021"],
    }
    passed = False
    try:
        receipt["result"] = _run_assay(provider, config, manifest)
        passed = True
    except Exception as error:
        receipt.update({"error_type": type(error).__name__, "error": str(error)})
    receipt.update(
        {
            "finished_at": datetime.now(UTC).isoformat(),
            "physical_calls": len(provider.requests),
            "provider_attempts": provider.attempts,
            "passed": passed,
        }
    )
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
