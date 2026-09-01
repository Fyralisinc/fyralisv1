"""Run a retrieval-forced public-company Semantic Loop assay over disposable PostgreSQL.

The frozen Cloudflare corpus contains concise summaries of official public sources plus two
explicitly synthetic internal intake pointers. The scripted lane proves the exact harness. The
Codex CLI lane is opt-in. A local deterministic embedding transport exercises pgvector mechanics;
it is not a live embedding-model quality claim.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import time
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any, ClassVar, Protocol

import psycopg
from psycopg import sql

from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import MemoryLedger
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import (
    EMBEDDING_DIMENSIONS,
    BootstrapMode,
    BootstrapRequest,
    ContextEvidence,
    ContextProposition,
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
from fyralis.semantic_loop.payload import turn_request_digest
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "retrieval" / "fixtures" / "cloudflare_public_company_v1.json"
TENANT = TenantId("public-cloudflare-retrieval-qualification")
PHYSICAL_CALL_LIMIT = 8
REQUIRED_PATHWAYS = frozenset(
    {
        "exact",
        "lexical",
        "vector",
        "object",
        "source",
        "actor",
        "time",
        "provenance",
        "lifecycle",
        "revision",
    }
)
GUIDANCE_OLD = ("$2,785.0 million", "$2,795.0 million", "$378.0 million", "$1.11")
GUIDANCE_NEW = ("$2,805.0 million", "$2,813.0 million", "$418.0 million", "$1.19")
ANSWER_QUESTION = (
    "Resolve intake case CF-2026-0713: name the generally available product and explain its "
    "bot-detection method."
)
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
    "tests/retrieval/fixtures/cloudflare_public_company_v1.json",
)


class AssayFailure(RuntimeError):
    """A declared qualification invariant did not hold."""


class SemanticProvider(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...


class LocalEvaluationEmbedding:
    """Deterministic local feature hashing for pathway mechanics, not embedding quality."""

    model_id = "local-public-company-evaluation-v1"
    model_digest = hashlib.sha256(b"local-public-company-evaluation-v1:512").hexdigest()
    dimensions = EMBEDDING_DIMENSIONS
    _ALIASES: ClassVar[dict[str, str]] = {
        "acquire": "acquisition",
        "acquired": "acquisition",
        "bought": "acquisition",
        "purchase": "acquisition",
        "forecast": "guidance",
        "forecasts": "guidance",
        "outlook": "guidance",
        "automation": "bot",
        "bots": "bot",
        "behavioural": "behavioral",
        "attorney": "legal",
        "counsel": "legal",
    }

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        self.calls.append(texts)
        return tuple(self._vector(text) for text in texts)

    def _vector(self, text: str) -> tuple[float, ...]:
        values = [0.0] * self.dimensions
        tokens = tuple(
            self._ALIASES.get(token, token) for token in re.findall(r"[a-z0-9]+", text.casefold())
        )
        features = (*tokens, *(f"{left}_{right}" for left, right in pairwise(tokens)))
        for feature in features:
            digest = hashlib.sha256(feature.encode()).digest()
            index = int.from_bytes(digest[:2]) % self.dimensions
            values[index] += 1.0 if digest[2] & 1 else -1.0
        norm = math.sqrt(sum(value * value for value in values))
        if norm == 0:
            values[0] = 1.0
            return tuple(values)
        return tuple(value / norm for value in values)


class SeedProvider:
    """Create the prior official outlook through the normal trusted Memory path."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        trigger = request.context.trigger.evidence_handle
        if trigger is None:
            raise AssayFailure("seed context lacks trigger Evidence")
        return _finalize(
            RememberCall(
                statement=(
                    "Cloudflare's February 10, 2026 full-year 2026 management outlook forecasts "
                    "total revenue of $2,785.0 million to $2,795.0 million, non-GAAP income from "
                    "operations of $378.0 million to $382.0 million, and non-GAAP net income per "
                    "share of $1.11 to $1.12; these are forecasts, not actual results. "
                    f"⟦{trigger.token}⟧"
                )
            )
        )


class ScriptedQualificationProvider:
    """Contract-perfect retrieval-assisted correction and cited answer."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if request.mode == RunMode.QUESTION:
            if not request.search_results:
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=(
                                "What did Cloudflare's official July 13, 2026 release say "
                                "Precursor "
                                "does to detect evasive bots without static CAPTCHAs?",
                            )
                        ),
                    )
                )
            target = _evidence_containing(request, "continuous behavioral validation")
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=(
                                    "The product is Precursor. It runs continuous behavioral "
                                    "validation at Cloudflare's edge and inside browsers. It "
                                    "monitors whole sessions to detect evasive bot automation "
                                    "without static CAPTCHAs."
                                ),
                                factual=True,
                                citation_handles=(target.handle,),
                            ),
                        ),
                        coverage_statement="Limited to the frozen official public release.",
                    ),
                )
            )

        if not request.search_results:
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=(
                            "What exact full-year 2026 revenue range did Cloudflare publish "
                            "after Q1?",
                            "What exact non-GAAP operating income and EPS ranges accompanied it?",
                            "What was Cloudflare's prior February 10 full-year 2026 outlook?",
                        )
                    ),
                )
            )
        target = _proposition_containing(request, "$2,785.0 million")
        evidence = _evidence_containing(request, "$2,805.0 million")
        return _finalize(
            ReplaceCall(
                target=target.handle,
                statement=(
                    "Cloudflare's May 7, 2026 full-year 2026 management outlook forecasts total "
                    "revenue of $2,805.0 million to $2,813.0 million, non-GAAP income from "
                    "operations of $418.0 million to $421.0 million, and non-GAAP net income per "
                    "share of $1.19 to $1.20; these are forecasts, not actual results. "
                    f"⟦{evidence.handle.token}⟧"
                ),
            )
        )


class RecordingProvider:
    def __init__(self, delegate: SemanticProvider, limit: int) -> None:
        self._delegate = delegate
        self._limit = limit
        self.requests: list[SemanticTurnRequest] = []
        self.attempts: list[dict[str, object]] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if len(self.requests) >= self._limit:
            raise AssayFailure("public-company provider-call limit exhausted")
        self.requests.append(request)
        attempt: dict[str, object] = {
            "ordinal": len(self.requests),
            "mode": request.mode.value,
            "phase": request.phase.value,
            "request_digest": turn_request_digest(request),
            "remaining_search_rounds": request.remaining_search_rounds,
            "prior_search_count": len(request.search_results),
        }
        started = time.monotonic()
        try:
            response = self._delegate.deliberate(request)
        except Exception as error:
            attempt.update(
                {
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "transport_passed": False,
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            )
            self.attempts.append(attempt)
            raise
        attempt.update(
            {
                "duration_seconds": round(time.monotonic() - started, 3),
                "transport_passed": True,
                "response": response.model_dump(mode="json", exclude_none=True),
            }
        )
        self.attempts.append(attempt)
        return response


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse.model_validate({"calls": actions})


def _all_evidence(request: SemanticTurnRequest) -> tuple[ContextEvidence, ...]:
    return (
        *request.context.visible_evidence,
        *(
            evidence
            for search in request.search_results
            for evidence in search.results.visible_evidence
        ),
    )


def _all_propositions(request: SemanticTurnRequest) -> tuple[ContextProposition, ...]:
    return (
        *request.context.current_propositions,
        *(
            proposition
            for search in request.search_results
            for proposition in search.results.current_propositions
        ),
    )


def _evidence_containing(request: SemanticTurnRequest, fragment: str) -> ContextEvidence:
    matches = tuple(
        item for item in _all_evidence(request) if fragment.casefold() in item.content.casefold()
    )
    if len({str(item.handle) for item in matches}) != 1:
        raise AssayFailure(f"expected one issued Evidence containing {fragment!r}")
    return matches[0]


def _proposition_containing(request: SemanticTurnRequest, fragment: str) -> ContextProposition:
    matches = tuple(
        item
        for item in _all_propositions(request)
        if fragment.casefold() in item.meaning.casefold()
    )
    unique = {str(item.handle): item for item in matches}
    if len(unique) != 1:
        raise AssayFailure(f"expected one issued Proposition containing {fragment!r}")
    return next(iter(unique.values()))


def _load_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _kind(value: str) -> EvidenceKind:
    return EvidenceKind(value)


def _register_sources(ledger: EvidenceLedger, fixture: dict[str, Any]) -> None:
    for source in fixture["sources"]:
        ledger.register_source(
            SourceDescriptor(
                tenant_id=TENANT,
                source_instance_id=SourceInstanceId(source["source_instance_id"]),
                descriptor_version=1,
                source_type=source["source_type"],
                semantic_role=source["semantic_role"],
                authority_notes=source["authority_notes"],
                freshness_notes=source["freshness_notes"],
                revision_capability=RevisionCapability(source["revision_capability"]),
            )
        )


def _register_objects(registry: ObjectRegistry) -> dict[str, Any]:
    kinds = {
        "Cloudflare": ObjectKind.ORGANIZATION,
        "Precursor": ObjectKind.SYSTEM,
        "VoidZero": ObjectKind.ORGANIZATION,
        "Vite": ObjectKind.SYSTEM,
        "OpenAI": ObjectKind.ORGANIZATION,
        "Doug Kramer": ObjectKind.PERSON,
        "Alissa Starzak": ObjectKind.PERSON,
    }
    return {
        name: registry.register(
            RegisterObjectRequest(tenant_id=TENANT, kind=kind, canonical_name=name),
            f"public-company-object-{name.casefold().replace(' ', '-')}",
        )
        for name, kind in kinds.items()
    }


def _append_document(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    principal: PrincipalContext,
    document: dict[str, Any],
) -> Evidence:
    created_at = datetime.fromisoformat(str(document["source_created_at"]).replace("Z", "+00:00"))
    result = ledger.append(
        EvidenceCandidate(
            tenant_id=TENANT,
            source_instance_id=SourceInstanceId(str(document["source_instance_id"])),
            source_item_key=str(document["source_item_key"]),
            revision_key=str(document["revision_key"]),
            predecessor_revision_key=(
                str(document["predecessor_revision_key"])
                if document.get("predecessor_revision_key") is not None
                else None
            ),
            revision_order=int(document["revision_order"]),
            kind=_kind(str(document["kind"])),
            content=str(document["content"]),
            source_created_at=created_at,
            author_locator=str(document["author_locator"]),
            source_locator=str(document["source_locator"]),
            access=AccessLabel(tenant_id=TENANT),
            attributes=(
                ("fixture_document_id", str(document["document_id"])),
                (
                    "source_backing",
                    "public"
                    if str(document["source_locator"]).startswith("https://")
                    else "synthetic_pointer",
                ),
            ),
        ),
        f"public-company-append-{document['document_id']}",
    )
    content = result.evidence.candidate.content
    for index, name in enumerate(document["object_names"]):
        start = content.index(name)
        registry.bind(
            BindEvidenceRequest(
                tenant_id=TENANT,
                evidence_id=result.evidence.evidence_id,
                mention=Mention(text=name, start=start, end=start + len(name)),
                resolver_version="public-company-exact-v1",
                principal=principal,
            ),
            f"public-company-bind-{document['document_id']}-{index}",
        )
    return result.evidence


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


def _pathways(*results: SearchResultBundle) -> set[str]:
    return {
        receipt.pathway
        for result in results
        for need in result.information_needs
        for receipt in need.program_receipts
    }


def _contents(result: SearchResultBundle) -> tuple[str, ...]:
    return tuple(item.content for item in result.results.visible_evidence)


def _meanings(result: SearchResultBundle) -> tuple[str, ...]:
    return tuple(item.meaning for item in result.results.current_propositions)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise AssayFailure(message)


def _run_assay(provider: RecordingProvider, config: SemanticExecutionConfig) -> dict[str, object]:
    fixture = _load_fixture()
    frozen_at = datetime.fromisoformat(str(fixture["frozen_at"]).replace("Z", "+00:00"))
    database = f"fyralis_public_company_{uuid.uuid4().hex[:12]}"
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
            principal_id=PrincipalId("public-company-analyst"),
            policy_version=1,
        )
        clock = FrozenClock(frozen_at)
        ledger = EvidenceLedger(connect, clock=clock)
        registry = ObjectRegistry(connect, ledger, clock=clock)
        memory = MemoryLedger(connect, clock=clock)
        journal = PostgresRunJournal(connect, clock=clock)
        _register_sources(ledger, fixture)
        objects = _register_objects(registry)
        documents = {item["document_id"]: item for item in fixture["documents"]}

        old_evidence = _append_document(
            ledger,
            registry,
            principal,
            documents["fy2026-outlook-r1"],
        )
        baseline = PostgresRetrieval(connect)
        seed_context = baseline.bootstrap(
            TENANT,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId("public-company-seed-guidance"),
                trigger_evidence_id=old_evidence.evidence_id,
                object_ids=(objects["Cloudflare"].object.object_id,),
                budget=RetrievalBudget(max_results=1, max_characters=20_000),
            ),
        )
        seed_outcome = _run_loop(
            SeedProvider(),
            baseline,
            ledger,
            registry,
            memory,
            journal,
            SemanticRunRequest(
                tenant_id=TENANT,
                semantic_run_id=seed_context.snapshot.scope_id,
                principal=principal,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
                context=seed_context,
                config=SemanticExecutionConfig(
                    provider_id="public-company-seed-oracle",
                    model_version="oracle-v1",
                    max_search_rounds=0,
                    max_protocol_corrections=1,
                    max_semantic_repairs=1,
                ),
            ),
        )
        _require(
            seed_outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES,
            "prior official outlook did not seed canonical Memory",
        )

        evidence_by_id = {"fy2026-outlook-r1": old_evidence}
        for document_id, document in documents.items():
            if document_id == "fy2026-outlook-r1":
                continue
            evidence_by_id[document_id] = _append_document(
                ledger,
                registry,
                principal,
                document,
            )

        transport = LocalEvaluationEmbedding()
        index = PostgresEmbeddingIndex(connect, transport)
        projection_v1 = index.refresh_generation(TENANT, "cloudflare-public-v1")
        index.activate_generation(TENANT, projection_v1.generation_id)
        retrieval = PostgresRetrieval(connect, candidate_backend=index)

        watcher = evidence_by_id["finance-intake-pointer"]
        watcher_context = retrieval.bootstrap(
            TENANT,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId("public-company-retrieval-assisted-correction"),
                trigger_evidence_id=watcher.evidence_id,
                object_ids=(objects["Cloudflare"].object.object_id,),
                budget=RetrievalBudget(max_results=1, max_characters=20_000),
            ),
        )
        initial_watcher_contents = tuple(item.content for item in watcher_context.visible_evidence)
        _require(
            not any(GUIDANCE_NEW[0] in content for content in initial_watcher_contents),
            "official revised guidance leaked into initial signal context",
        )
        correction_outcome = _run_loop(
            provider,
            retrieval,
            ledger,
            registry,
            memory,
            journal,
            SemanticRunRequest(
                tenant_id=TENANT,
                semantic_run_id=watcher_context.snapshot.scope_id,
                principal=principal,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
                context=watcher_context,
                config=config,
            ),
        )
        _require(
            correction_outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES,
            "retrieval-assisted guidance correction did not commit",
        )
        _require(correction_outcome.searches == 1, "guidance correction did not use one Search")
        current = memory.current(TENANT, principal)
        guidance = tuple(item for item in current if GUIDANCE_NEW[0] in item.meaning)
        _require(len(guidance) == 1, "revised guidance is not one current Proposition")
        _require(
            all(fragment in guidance[0].meaning for fragment in GUIDANCE_NEW),
            "revised guidance lost a required range",
        )
        _require(
            not any(any(fragment in item.meaning for fragment in GUIDANCE_OLD) for item in current),
            "superseded guidance remains current",
        )
        revised_evidence = evidence_by_id["fy2026-outlook-r2"]
        _require(
            revised_evidence.evidence_id in guidance[0].basis_evidence_ids,
            "retrieved official Q1 Evidence is not the replacement basis",
        )

        projection_v2 = index.refresh_generation(TENANT, "cloudflare-public-v2")
        index.activate_generation(TENANT, projection_v2.generation_id)
        retrieval = PostgresRetrieval(connect, candidate_backend=index)

        answer_context = retrieval.bootstrap(
            TENANT,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("public-company-retrieval-assisted-answer"),
                question=ANSWER_QUESTION,
                budget=RetrievalBudget(max_results=1, max_characters=20_000),
            ),
        )
        precursor = evidence_by_id["precursor-general-availability"]
        initial_answer_ids = {
            item.evidence_id
            for item in retrieval.expose(TENANT, principal, answer_context).evidence
        }
        _require(
            precursor.evidence_id not in initial_answer_ids,
            "official Precursor Evidence leaked into initial answer context",
        )
        memory_before_answer = memory.current(TENANT, principal)
        answer_outcome = _run_loop(
            provider,
            retrieval,
            ledger,
            registry,
            memory,
            journal,
            SemanticRunRequest(
                tenant_id=TENANT,
                semantic_run_id=answer_context.snapshot.scope_id,
                principal=principal,
                mode=RunMode.QUESTION,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
                context=answer_context,
                config=config,
            ),
        )
        _require(answer_outcome.disposition == SemanticDisposition.ANSWERED, "question unanswered")
        _require(answer_outcome.searches == 1, "public-company answer did not use one Search")
        answer = answer_outcome.answer
        _require(answer is not None, "answered disposition omitted Answer")
        answer_text = " ".join(segment.text for segment in answer.segments).casefold()
        _require("precursor" in answer_text, "Answer omitted the product name")
        _require(
            "behavior" in answer_text or "session" in answer_text,
            "Answer omitted the behavioral/session detection method",
        )
        cited_evidence_ids = {item.evidence_id for item in answer_outcome.answer_citations}
        _require(
            precursor.evidence_id in cited_evidence_ids,
            "Answer did not cite newly retrieved official Precursor Evidence",
        )
        _require(
            memory.current(TENANT, principal) == memory_before_answer,
            "question-mode Retrieval mutated company Memory",
        )

        clue_handle = answer_context.visible_evidence[0].handle
        matrix_one = retrieval.search(
            TENANT,
            principal,
            SearchRequest(
                questions=(
                    f"Explain {clue_handle}",
                    "What did press@cloudflare.com announce about Precursor?",
                    "What was published between 2026-06-01 and 2026-07-15?",
                    (
                        "What changed in Cloudflare's full-year 2026 outlook revision history "
                        "from cloudflare-ir-guidance?"
                    ),
                ),
                snapshot=answer_context.snapshot,
                anchors=anchors_from_contexts(answer_context),
            ),
        )
        matrix_two = retrieval.search(
            TENANT,
            principal,
            SearchRequest(
                questions=(
                    "What is Cloudflare's current full-year 2026 guidance?",
                    "What official Evidence supports Cloudflare's current full-year 2026 guidance?",
                    "Which Cloudflare acquisition brought Vite into the company?",
                ),
                snapshot=answer_context.snapshot,
                anchors=anchors_from_contexts(answer_context),
            ),
        )
        pathways = _pathways(matrix_one, matrix_two)
        missing_pathways = sorted(REQUIRED_PATHWAYS - pathways)
        _require(not missing_pathways, f"Retrieval matrix missed pathways: {missing_pathways}")
        combined_contents = (*_contents(matrix_one), *_contents(matrix_two))
        combined_meanings = (*_meanings(matrix_one), *_meanings(matrix_two))
        _require(
            any("acquired VoidZero" in content for content in combined_contents),
            "acquisition gold Evidence was not retrieved",
        )
        _require(
            any(GUIDANCE_NEW[0] in meaning for meaning in combined_meanings),
            "current guidance gold Proposition was not retrieved",
        )
        vector_candidates = sum(
            receipt.candidate_count
            for result in (matrix_one, matrix_two)
            for need in result.information_needs
            for receipt in need.program_receipts
            if receipt.pathway == "vector"
        )
        _require(vector_candidates > 0, "vector pathway produced no candidate")

        public_documents = tuple(
            {
                "document_id": item["document_id"],
                "source_locator": item["source_locator"],
                "content_digest": hashlib.sha256(str(item["content"]).encode()).hexdigest(),
                "source_backing": (
                    "public"
                    if str(item["source_locator"]).startswith("https://")
                    else "synthetic_pointer"
                ),
            }
            for item in fixture["documents"]
        )
        candidate_backend = answer_context.snapshot.candidate_backend
        _require(candidate_backend is not None, "active embedding snapshot was not pinned")
        return {
            "company": fixture["company"],
            "fixture_version": fixture["fixture_version"],
            "source_manifest": public_documents,
            "seed_outcome": seed_outcome.model_dump(mode="json", exclude_none=True),
            "correction": {
                "initial_context_contents": initial_watcher_contents,
                "outcome": correction_outcome.model_dump(mode="json", exclude_none=True),
                "official_revised_evidence_id": revised_evidence.evidence_id,
                "final_guidance": guidance[0].model_dump(mode="json"),
            },
            "answer": {
                "question": ANSWER_QUESTION,
                "initial_evidence_ids": sorted(str(item) for item in initial_answer_ids),
                "outcome": answer_outcome.model_dump(mode="json", exclude_none=True),
                "official_precursor_evidence_id": precursor.evidence_id,
                "memory_unchanged": True,
            },
            "retrieval_matrix": {
                "required_pathways": sorted(REQUIRED_PATHWAYS),
                "observed_pathways": sorted(pathways),
                "vector_candidate_count": vector_candidates,
                "batch_one": matrix_one.model_dump(mode="json"),
                "batch_two": matrix_two.model_dump(mode="json"),
            },
            "embedding": {
                "claim_boundary": "Local deterministic transport; pathway mechanics only.",
                "model_id": transport.model_id,
                "model_digest": transport.model_digest,
                "projection_v1": projection_v1.__dict__,
                "projection_v2": projection_v2.__dict__,
                "transport_batch_count": len(transport.calls),
                "active_snapshot": candidate_backend.model_dump(mode="json"),
            },
            "final_current_propositions": [item.model_dump(mode="json") for item in current],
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
    parser.add_argument("--timeout-seconds", type=float, default=120.0)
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
    started = datetime.now(UTC)
    if args.provider == "scripted":
        delegate: SemanticProvider = ScriptedQualificationProvider()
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
        provider_id=f"public-company-{args.provider}",
        model_version=model,
        max_search_rounds=1,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
    )
    receipt: dict[str, object] = {
        "kind": "public_company_full_retrieval_semantic_loop_assay",
        "claim_boundary": (
            "Frozen official public-source corpus plus synthetic pointer signals over disposable "
            "PostgreSQL. Local embeddings prove mechanics, not live embedding quality. The run is "
            "not provider selection, deployment, financial advice, or production evidence."
        ),
        "started_at": started.isoformat(),
        "git_head": _git_head(),
        "runtime_tree_digest": _runtime_digest(),
        "fixture_digest": hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
        "provider": args.provider,
        "model": model,
        "reasoning_effort": reasoning,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "execution_config": config.model_dump(mode="json"),
    }
    passed = False
    try:
        receipt["result"] = _run_assay(provider, config)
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
