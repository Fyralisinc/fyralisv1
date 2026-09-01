#!/usr/bin/env python3
"""Run Phase 9's provider-free qualification and authoritative runtime composition proof.

This script cannot select a live provider. Its model is a deterministic contract implementation;
I11 remains a separate, explicitly authorized operation.
"""

import hashlib
import json
import subprocess
import sys
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.evaluation import (
    EvaluationObservation,
    LongHorizonCorpusManifest,
    QualificationConfiguration,
    QualificationCorpusManifest,
    SyntheticCompanyGenerator,
    run_qualification,
    validate_materialized_corpus,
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
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import BindEvidenceRequest, Mention, ObjectKind, RegisterObjectRequest
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    RememberCall,
    ReplaceCall,
    RunCapability,
    SearchCall,
    SemanticExecutionConfig,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "src" / "fyralis" / "evaluation" / "phase9_corpus_manifest.json"
LONG_HORIZON_MANIFEST = (
    ROOT / "src" / "fyralis" / "evaluation" / "phase9_long_horizon_manifest_v3.json"
)
LONG_HORIZON_CORPUS = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"
CONFIGURATION = ROOT / "src" / "fyralis" / "evaluation" / "phase9_qualification_config.json"
ConnectionFactory = Callable[[], psycopg.Connection[tuple[object, ...]]]


class MutableClock:
    def __init__(self, instant: datetime) -> None:
        self.instant = instant

    def now(self) -> datetime:
        return self.instant


class InjectedWorkerCrash(RuntimeError):
    pass


class OneShotFault:
    def __init__(self, point: str) -> None:
        self._point = point
        self.hit_count = 0

    def hit(self, point: str) -> None:
        if point == self._point and self.hit_count == 0:
            self.hit_count += 1
            raise InjectedWorkerCrash(point)


class I10Provider:
    """Force one real Search before every deterministic semantic finalization."""

    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        if not request.search_results:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("What is Atlas's current approved launch date?",)),)
            )
        # The bounded Search path excludes already-shown anchors. With this one-record fixture,
        # executing Search successfully may therefore return no incremental Evidence.
        if request.mode.value == "assimilate":
            trigger = request.context.trigger.evidence_handle
            assert trigger is not None
            return _finalize(
                RememberCall(statement=f"Atlas launch is approved for August 9. ⟦{trigger.token}⟧")
            )
        if request.mode.value == "reconcile":
            trigger = request.context.trigger.evidence_handle
            assert trigger is not None
            target = request.context.directly_affected_propositions[0].handle
            return _finalize(
                ReplaceCall(
                    target=target,
                    statement=f"Atlas launch is approved for August 16. ⟦{trigger.token}⟧",
                )
            )
        current = request.context.current_propositions[0]
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=current.meaning,
                            factual=True,
                            citation_handles=(current.basis_evidence_handles[0],),
                        ),
                    ),
                    coverage_statement="All retrieved current evidence is represented.",
                ),
            )
        )


class QualificationControlExecutor:
    """Exact control lane proving the evaluator, matrix, and receipt machinery itself."""

    def execute_biography(
        self,
        biography,
        execution_variant,
        robustness_variant,
        budget,
    ) -> tuple[EvaluationObservation, ...]:
        del budget
        return tuple(
            _control_observation(
                biography,
                signal,
                execution_variant,
                robustness_variant,
            )
            for signal in biography.signals
        )


def _control_observation(
    biography,
    signal,
    execution_variant,
    robustness_variant,
) -> EvaluationObservation:
    material = " ".join(fragment for slot in signal.slots for fragment in slot.required_fragments)
    digest = hashlib.sha256(f"{biography.biography_id}:{signal.signal_id}".encode()).hexdigest()
    return EvaluationObservation(
        biography_id=biography.biography_id,
        signal_id=signal.signal_id,
        execution_variant=execution_variant,
        robustness_variant=robustness_variant,
        observed_effects=signal.expected_effects,
        current_meanings=(material,),
        answer_text=material if signal.requires_citation else None,
        citation_count=1 if signal.requires_citation else 0,
        canonical_effect_digest=digest,
    )


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse.model_validate({"calls": actions})


def _run_i9() -> None:
    receipt = ROOT / "artifacts" / "i9-provider-free-20260810.json"
    prior = receipt.read_bytes() if receipt.exists() else None
    try:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "run_i9.py")], check=True)
    finally:
        if prior is None:
            receipt.unlink(missing_ok=True)
        else:
            receipt.write_bytes(prior)


def _append_bound(
    application,
    tenant: TenantId,
    source: SourceInstanceId,
    principal: PrincipalContext,
    *,
    revision: str,
    order: int,
    content: str,
    predecessor: str | None = None,
) -> Evidence:
    evidence = application.evidence.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source,
            source_item_key="atlas-launch-date",
            revision_key=revision,
            predecessor_revision_key=predecessor,
            revision_order=order,
            kind=EvidenceKind.TICKET,
            content=content,
            source_locator=f"synthetic://i10/atlas-launch-date/{revision}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"i10-append-{revision}",
    ).evidence
    application.objects.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Atlas", start=0, end=5),
            resolver_version="exact-v1",
            principal=principal,
        ),
        f"i10-bind-{revision}",
    )
    return evidence


def _canonical_counts(
    connect: ConnectionFactory,
    tenant: TenantId,
) -> tuple[tuple[str, int], ...]:
    with connect() as connection:
        tables = connection.execute(
            """
            SELECT table_schema, table_name
            FROM information_schema.columns
            WHERE table_schema IN ('evidence', 'objects', 'memory')
              AND column_name = 'tenant_id'
            ORDER BY table_schema, table_name
            """
        ).fetchall()
        counts: list[tuple[str, int]] = []
        for schema_name, table_name in tables:
            row = connection.execute(
                sql.SQL("SELECT count(*) FROM {}.{} WHERE tenant_id = %s").format(
                    sql.Identifier(str(schema_name)),
                    sql.Identifier(str(table_name)),
                ),
                (str(tenant),),
            ).fetchone()
            assert row is not None
            counts.append((f"{schema_name}.{table_name}", int(row[0])))
    return tuple(counts)


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/fyralis/app/compose.py",
        "src/fyralis/evaluation/corpus.py",
        "src/fyralis/evaluation/long_horizon.py",
        "src/fyralis/evaluation/native_sources.py",
        "src/fyralis/evaluation/qualification.py",
        "src/fyralis/evaluation/baselines/implementations.py",
        "src/fyralis/evaluation/model_adapter.py",
        "src/fyralis/evaluation/phase9_corpus_manifest.json",
        "src/fyralis/evaluation/phase9_long_horizon_manifest_v3.json",
        "src/fyralis/evaluation/phase9_qualification_config.json",
        "artifacts/evaluation/phase9-long-horizon-v3/manifest.json",
        "scripts/run_i10.py",
    ):
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def _write_immutable(path: Path, payload: dict[str, object]) -> None:
    rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") != rendered:
        raise RuntimeError(f"refusing to overwrite a differing immutable I10 receipt: {path}")
    path.write_text(rendered, encoding="utf-8")


def _qualification_control(runtime_digest: str) -> tuple[dict[str, object], str]:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))
    configuration = QualificationConfiguration.load(CONFIGURATION)
    if configuration.live.enabled:
        raise RuntimeError("I10 refuses a configuration with an enabled live lane")
    receipt = run_qualification(
        corpus.biographies,
        QualificationControlExecutor(),
        corpus_digest=corpus.digest(),
        runtime_digest=runtime_digest,
        configuration_digest=configuration.digest(),
        budget=configuration.budget,
        thresholds=configuration.thresholds,
        execution_variants=configuration.execution_variants,
        robustness_variants=configuration.robustness_variants,
        calibration=configuration.matcher,
    )
    if not receipt.passed:
        raise RuntimeError(f"Phase 9 qualification control failed: {receipt.first_divergence}")
    summary: dict[str, object] = {
        "kind": "exact-oracle-control-self-test",
        "system_quality_claim": False,
        "corpus_digest": corpus.digest(),
        "open_biographies": len(corpus.partition("open")),
        "sealed_biographies": len(corpus.partition("sealed")),
        "signals": sum(len(item.signals) for item in corpus.biographies),
        "evaluations": len(receipt.evaluations),
        "pass_rate": receipt.pass_rate,
        "replay_digest_equal": receipt.replay_digest_equal,
        "configuration_digest": configuration.digest(),
        "live_lane_enabled": configuration.live.enabled,
        "execution_variants": [item.value for item in configuration.execution_variants],
        "robustness_variants": [item.value for item in configuration.robustness_variants],
        "receipt_digest": receipt.digest(),
    }
    return summary, corpus.digest()


def main() -> int:
    _run_i9()
    runtime_digest = _runtime_digest()
    qualification, smoke_corpus_digest = _qualification_control(runtime_digest)
    long_horizon = validate_materialized_corpus(
        LongHorizonCorpusManifest.load(LONG_HORIZON_MANIFEST),
        LONG_HORIZON_CORPUS,
    )
    database = f"fyralis_i10_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("I10 requires a reachable local PostgreSQL server") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("i10-runtime")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("i10-worker"),
            policy_version=1,
        )
        clock = MutableClock(datetime(2026, 8, 11, 18, 0, tzinfo=UTC))
        provider = I10Provider()
        fault = OneShotFault("after_semantic_outcome")
        config = SemanticExecutionConfig(
            provider_id="phase9-scripted-search",
            model_version="provider-free-v1",
            max_search_rounds=1,
        )
        application = compose_runtime(
            connect,
            provider,
            clock=clock,
            semantic_config=config,
            workflow_lease_duration=timedelta(minutes=1),
            reconciliation_fault_injector=fault,
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        )
        source = SourceInstanceId("i10-launch-record")
        application.evidence.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=source,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role="authoritative launch approval record",
                authority_notes="authoritative for the launch approval date",
                freshness_notes="frozen I10 runtime-composition biography",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
        application.objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas",
            ),
            "i10-register-atlas",
        )
        _append_bound(
            application,
            tenant,
            source,
            principal,
            revision="r1",
            order=1,
            content="Atlas launch is approved for August 9.",
        )
        assimilation = application.assimilation.run_once(
            tenant, principal, "i10-assimilation", limit=1
        )
        assert len(assimilation) == 1 and assimilation[0].acknowledged
        revised = _append_bound(
            application,
            tenant,
            source,
            principal,
            revision="r2",
            predecessor="r1",
            order=2,
            content="Atlas launch is approved for August 16.",
        )
        scope = application.reconciliation.route_evidence_once(tenant, principal, "i10-router")
        assert scope is not None
        requests_before_crash = len(provider.requests)
        try:
            application.reconciliation.work_once(tenant, principal, "i10-crashing-worker", limit=1)
        except InjectedWorkerCrash:
            pass
        else:
            raise AssertionError("the I10 worker-crash boundary was not exercised")
        assert fault.hit_count == 1
        requests_after_crash = len(provider.requests)
        assert requests_after_crash == requests_before_crash + 2

        clock.instant += timedelta(minutes=2)
        recovered = compose_runtime(
            connect,
            provider,
            clock=clock,
            semantic_config=config,
            workflow_lease_duration=timedelta(minutes=1),
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        )
        recovery = recovered.reconciliation.work_once(
            tenant, principal, "i10-recovery-worker", limit=1
        )
        assert len(recovery) == 1 and recovery[0].replayed
        assert len(provider.requests) == requests_after_crash
        current = recovered.memory.current(tenant, principal)
        assert len(current) == 1 and "August 16" in current[0].meaning
        assert current[0].basis_evidence_ids == frozenset({revised.evidence_id})

        before_question = _canonical_counts(connect, tenant)
        question = QuestionRequest(
            tenant_id=tenant,
            question_run_id=RunId("i10-question"),
            principal=principal,
            question="When is the Atlas launch approved?",
        )
        answer = recovered.answering.ask(question)
        calls_after_answer = len(provider.requests)
        replay = recovered.answering.ask(question.model_copy(update={"snapshot": answer.snapshot}))
        assert len(provider.requests) == calls_after_answer
        assert replay.replayed
        assert answer.rendered_text == replay.rendered_text
        assert answer.segments == replay.segments
        assert "August 16" in answer.rendered_text
        assert answer.segments[0].citations[0].evidence_id == revised.evidence_id
        assert _canonical_counts(connect, tenant) == before_question
        searches = sum(bool(request.search_results) for request in provider.requests)
        answer_receipt = answer.model_dump(mode="json")
        answer_receipt["snapshot"]["frozen_at"] = "database-time-redacted"
        receipt: dict[str, object] = {
            "gate": "I10",
            "provider": "scripted-provider-free",
            "live_model_calls": 0,
            "runtime_digest": runtime_digest,
            "corpus_digest": long_horizon.corpus_digest,
            "smoke_corpus_digest": smoke_corpus_digest,
            "qualification_control": qualification,
            "long_horizon_corpus": {
                "kind": "materialized-provider-free-company-year",
                "companies": len(long_horizon.companies),
                "signals": long_horizon.total_signals,
                "native_records": long_horizon.total_native_records,
                "native_source_profiles": min(
                    item.metrics.native_profile_count for item in long_horizon.companies
                ),
                "native_normalization_parity_verified": (
                    long_horizon.total_native_records == long_horizon.total_signals
                ),
                "source_channels": long_horizon.source_channel_count,
                "semantic_events": long_horizon.total_semantic_events,
                "questions": long_horizon.total_questions,
                "four_year_companies": all(
                    item.metrics.time_span_days >= 1_450 for item in long_horizon.companies
                ),
                "oracle_checkpoints_replayed": sum(
                    item.metrics.checkpoint_count for item in long_horizon.companies
                ),
                "corpus_digest": long_horizon.corpus_digest,
                "system_semantic_quality_claim": False,
            },
            "runtime_composition": {
                "composition_root": "fyralis.app.compose_runtime",
                "physical_semantic_calls": len(provider.requests),
                "search_finalization_calls": searches,
                "all_semantic_runs_searched": searches == 3,
                "corrected_current_meaning": current[0].meaning,
                "question_answer": answer_receipt,
                "question_replayed_without_provider_call": True,
                "zero_canonical_writes_during_question": True,
                "worker_crash_recovered_from_journal": True,
                "duplicate_memory_effects_after_recovery": False,
            },
            "claim_boundary": (
                "Provider-free I10 evaluation-control and current-byte composition proof only; "
                f"the {long_horizon.total_signals:,}-signal long-horizon corpus is mechanically "
                "native-normalization and oracle-replay "
                "validated but has not been processed by a live model. The control matrix is "
                "not a system-quality score, and this receipt makes no live-model, deployment, "
                "or production-operation claim."
            ),
            "passed": searches == 3,
        }
        receipt_path = ROOT / "artifacts" / f"i10-provider-free-20260811-{runtime_digest[:12]}.json"
        _write_immutable(receipt_path, receipt)
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )

    print(
        f"I10: PASS — the {long_horizon.total_signals:,}-signal CompanyYear corpus, full "
        "evaluation-control matrix, and "
        "authoritative PostgreSQL composition passed provider-free validation"
    )
    print(
        "I10 is provider-free infrastructure/composition proof only. No live LLM was selected "
        "or called; formal I11 model qualification remains deferred."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
