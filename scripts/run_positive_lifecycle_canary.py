#!/usr/bin/env python3
"""Run a deterministic positive Replace/Retire/Support lifecycle qualification."""

import argparse
import hashlib
import json
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.evaluation.reference_memory import (
    ReferenceAdmission,
    ReferenceEvidence,
    ReferenceMemory,
    ReferenceProposition,
)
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
    EvidenceId,
    FrozenClock,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    PropositionId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import (
    MemoryEditBatch,
    MemoryLedger,
    MemoryRunContext,
    Remember,
    Replace,
    Retire,
    Support,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    Object,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    ReconciliationCoverageInput,
    RetrievalBudget,
)
from fyralis.semantic_loop import (
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from scripts.migrate import apply_migrations


def _digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _write_immutable(path: Path, receipt: dict[str, object]) -> None:
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        if path.read_text(encoding="utf-8") != rendered:
            raise RuntimeError(f"refusing to overwrite a differing receipt: {path}") from None


def _run_provider_free() -> dict[str, object]:
    tenant = TenantId("positive-lifecycle-provider-free")
    access = AccessLabel(tenant_id=tenant)
    at = datetime(2026, 8, 13, 13, tzinfo=UTC)
    atlas = ObjectId("object-atlas")
    sales = ObjectId("object-sales")
    evidence_ids = tuple(EvidenceId(f"evidence-{index}") for index in range(1, 7))
    propositions = (
        ReferenceProposition(
            proposition_id=PropositionId("prop-clearance"),
            tenant_id=tenant,
            meaning="Security cleared Atlas for launch.",
            object_ids=frozenset({atlas}),
            access=access,
            basis_evidence_ids=frozenset({evidence_ids[0]}),
            corroborating_evidence_ids=frozenset(),
            version=1,
            created_at=at,
        ),
        ReferenceProposition(
            proposition_id=PropositionId("prop-forecast"),
            tenant_id=tenant,
            meaning="Sales forecasts $21 million ARR for 2027.",
            object_ids=frozenset({sales}),
            access=access,
            basis_evidence_ids=frozenset({evidence_ids[2]}),
            corroborating_evidence_ids=frozenset(),
            version=1,
            created_at=at,
        ),
        ReferenceProposition(
            proposition_id=PropositionId("prop-launch-date"),
            tenant_id=tenant,
            meaning="Atlas launches on November 17.",
            object_ids=frozenset({atlas}),
            access=access,
            basis_evidence_ids=frozenset({evidence_ids[4]}),
            corroborating_evidence_ids=frozenset(),
            version=1,
            created_at=at,
        ),
    )
    memory = ReferenceMemory()
    for proposition in propositions:
        memory.seed(proposition)
    admission = ReferenceAdmission(
        evidence={
            evidence_id: ReferenceEvidence(evidence_id=evidence_id, access=access)
            for evidence_id in evidence_ids
        },
        objects=frozenset({atlas, sales}),
    )
    batch = MemoryEditBatch(
        edits=(
            Replace(
                target=PropositionId("prop-clearance"),
                expected_target_version=1,
                meaning="Security withdrew Atlas launch clearance pending remediation.",
                object_ids=(atlas,),
                basis_evidence_ids=(evidence_ids[1],),
            ),
            Retire(
                target=PropositionId("prop-forecast"),
                expected_target_version=1,
                reason="Sales explicitly withdrew the forecast without a successor estimate.",
                reason_evidence_ids=(evidence_ids[3],),
            ),
            Support(
                target=PropositionId("prop-launch-date"),
                expected_target_version=1,
                corroborating_evidence_ids=(evidence_ids[5],),
            ),
        )
    )
    commit = memory.apply(
        tenant_id=tenant,
        command_id="positive-lifecycle-provider-free-v1",
        at=at,
        batch=batch,
        admission=admission,
    )
    replay = memory.apply(
        tenant_id=tenant,
        command_id="positive-lifecycle-provider-free-v1",
        at=at,
        batch=batch,
        admission=admission,
    )
    clearance = memory.get(PropositionId("prop-clearance"))
    forecast = memory.get(PropositionId("prop-forecast"))
    launch = memory.get(PropositionId("prop-launch-date"))
    successor = memory.get(clearance.superseded_by) if clearance.superseded_by else None
    passed = (
        commit == replay
        and successor is not None
        and successor.meaning == "Security withdrew Atlas launch clearance pending remediation."
        and successor.basis_evidence_ids == frozenset({evidence_ids[1]})
        and forecast.retired_at == at
        and forecast.retirement_evidence_ids == frozenset({evidence_ids[3]})
        and launch.corroborating_evidence_ids == frozenset({evidence_ids[5]})
        and len(memory.current(tenant)) == 2
    )
    return {
        "provider_free": True,
        "physical_model_calls": 0,
        "canonical_engine": "independent-reference-memory",
        "effects": ["replace", "retire", "support"],
        "commit": {
            "batch_digest": commit.batch_digest,
            "created": [str(item) for item in commit.created],
            "affected": [str(item) for item in commit.affected],
        },
        "replay_verified": commit == replay,
        "replace": {
            "predecessor": str(clearance.proposition_id),
            "successor": str(successor.proposition_id) if successor else None,
            "basis": sorted(str(item) for item in successor.basis_evidence_ids)
            if successor
            else [],
        },
        "retire": {
            "target": str(forecast.proposition_id),
            "reason_evidence": sorted(str(item) for item in forecast.retirement_evidence_ids),
        },
        "support": {
            "target": str(launch.proposition_id),
            "corroborating_evidence": sorted(
                str(item) for item in launch.corroborating_evidence_ids
            ),
        },
        "passed": passed,
    }


class _CappedProvider:
    def __init__(self, delegate: CodexCliProvider, cap: int) -> None:
        self._delegate = delegate
        self._cap = cap
        self.calls = 0
        self.requests: list[SemanticTurnRequest] = []
        self.responses: list[SemanticTurnResponse] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if self.calls >= self._cap:
            raise RuntimeError("positive lifecycle physical-call cap exhausted")
        self.calls += 1
        self.requests.append(request)
        response = self._delegate.deliberate(request)
        self.responses.append(response)
        return response


def _append_bound(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    principal: PrincipalContext,
    source: SourceInstanceId,
    object_: Object,
    *,
    item: str,
    revision: int,
    content: str,
) -> Evidence:
    evidence = ledger.append(
        EvidenceCandidate(
            tenant_id=principal.tenant_id,
            source_instance_id=source,
            source_item_key=item,
            revision_key=f"r{revision}",
            predecessor_revision_key=(f"r{revision - 1}" if revision > 1 else None),
            revision_order=revision,
            kind=EvidenceKind.EVENT,
            content=content,
            source_locator=f"synthetic://positive-lifecycle/{item}/r{revision}",
            access=AccessLabel(tenant_id=principal.tenant_id),
        ),
        f"append-{item}-r{revision}",
    ).evidence
    start = content.index(object_.canonical_name)
    registry.bind(
        BindEvidenceRequest(
            tenant_id=principal.tenant_id,
            evidence_id=evidence.evidence_id,
            mention=Mention(
                text=object_.canonical_name,
                start=start,
                end=start + len(object_.canonical_name),
            ),
            resolver_version="exact-v1",
            principal=principal,
        ),
        f"bind-{item}-r{revision}",
    )
    return evidence


def _seed_memory(
    memory: MemoryLedger,
    registry: ObjectRegistry,
    principal: PrincipalContext,
    object_: Object,
    evidence: Evidence,
    meaning: str,
    run_id: str,
) -> PropositionId:
    commit = memory.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning=meaning,
                    object_ids=(object_.object_id,),
                    basis_evidence_ids=(evidence.evidence_id,),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=principal.tenant_id,
            semantic_run_id=RunId(run_id),
            principal=principal,
            expected_object_registry_version=registry.object_registry_version(principal.tenant_id),
        ),
    )
    return commit.created_proposition_ids[0]


def _run_live(model: str, reasoning_effort: str, timeout_seconds: float) -> dict[str, object]:
    database = f"fyralis_positive_lifecycle_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("positive lifecycle canary requires local PostgreSQL") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        at = datetime(2026, 8, 13, 14, tzinfo=UTC)
        clock = FrozenClock(at)
        tenant = TenantId("positive-lifecycle-live")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("positive-lifecycle-reviewer"),
            policy_version=1,
        )
        evidence = EvidenceLedger(connect, clock=clock)
        registry = ObjectRegistry(connect, evidence, clock=clock)
        memory = MemoryLedger(connect, clock=clock)
        retrieval = PostgresRetrieval(connect)
        journal = PostgresRunJournal(connect, clock=clock)
        provider = _CappedProvider(
            CodexCliProvider(
                CodexCliConfig(
                    model=model,
                    reasoning_effort=reasoning_effort,
                    timeout_seconds=timeout_seconds,
                )
            ),
            cap=6,
        )
        loop = SemanticLoop(
            provider,
            retrieval,
            retrieval,
            TrustedAdmission(evidence, registry),
            memory,
            journal,
        )
        config = SemanticExecutionConfig(
            provider_id="codex-cli-positive-lifecycle",
            model_version=model,
            max_search_rounds=0,
            max_protocol_corrections=1,
            max_semantic_repairs=1,
            max_new_investigations_per_run=0,
        )
        sources = {
            name: SourceInstanceId(f"positive-{name}")
            for name in ("security", "forecast", "customer-success")
        }
        for name, source in sources.items():
            evidence.register_source(
                SourceDescriptor(
                    tenant_id=tenant,
                    source_instance_id=source,
                    descriptor_version=1,
                    source_type="synthetic",
                    semantic_role=f"positive {name} lifecycle fixture",
                    authority_notes="explicit current-state fixture",
                    freshness_notes="frozen live canary",
                    revision_capability=(
                        RevisionCapability.IMMUTABLE_EVENT
                        if name == "customer-success"
                        else RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
                    ),
                )
            )
        atlas = registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas",
            ),
            "register-atlas",
        ).object
        revenue = registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Revenue Plan",
            ),
            "register-revenue-plan",
        ).object
        beacon = registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Beacon",
            ),
            "register-beacon",
        ).object

        replace_old = _append_bound(
            evidence,
            registry,
            principal,
            sources["security"],
            atlas,
            item="atlas-clearance",
            revision=1,
            content="Security cleared Atlas for launch.",
        )
        replace_target = _seed_memory(
            memory,
            registry,
            principal,
            atlas,
            replace_old,
            "Security cleared Atlas for launch.",
            "seed-replace",
        )
        replace_new = _append_bound(
            evidence,
            registry,
            principal,
            sources["security"],
            atlas,
            item="atlas-clearance",
            revision=2,
            content="Security withdrew Atlas launch clearance pending remediation.",
        )
        replace_run = RunId("positive-live-replace")
        replace_context = retrieval.bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.RECONCILIATION,
                scope_id=replace_run,
                trigger_evidence_id=replace_new.evidence_id,
                previous_evidence_id=replace_old.evidence_id,
                object_ids=(atlas.object_id,),
                directly_affected_proposition_ids=(replace_target,),
                reconciliation_coverage=ReconciliationCoverageInput(
                    scope_id="positive-replace-scope",
                    complete=True,
                    note="The source revision has one directly affected current target.",
                ),
                budget=RetrievalBudget(max_results=10, max_characters=20_000),
            ),
        )
        replace_outcome = loop.run(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=replace_run,
                principal=principal,
                mode=RunMode.RECONCILE,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
                context=replace_context,
                config=config,
            )
        )

        retire_old = _append_bound(
            evidence,
            registry,
            principal,
            sources["forecast"],
            revenue,
            item="arr-forecast",
            revision=1,
            content="Revenue Plan forecasts $21 million ARR for 2027.",
        )
        retire_target = _seed_memory(
            memory,
            registry,
            principal,
            revenue,
            retire_old,
            "Revenue Plan forecasts $21 million ARR for 2027.",
            "seed-retire",
        )
        retire_new = _append_bound(
            evidence,
            registry,
            principal,
            sources["forecast"],
            revenue,
            item="arr-forecast",
            revision=2,
            content="Revenue Plan withdrew the ARR forecast and supplied no replacement estimate.",
        )
        retire_run = RunId("positive-live-retire")
        retire_context = retrieval.bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.RECONCILIATION,
                scope_id=retire_run,
                trigger_evidence_id=retire_new.evidence_id,
                previous_evidence_id=retire_old.evidence_id,
                object_ids=(revenue.object_id,),
                directly_affected_proposition_ids=(retire_target,),
                reconciliation_coverage=ReconciliationCoverageInput(
                    scope_id="positive-retire-scope",
                    complete=True,
                    note="The source revision has one directly affected current target.",
                ),
                budget=RetrievalBudget(max_results=10, max_characters=20_000),
            ),
        )
        retire_outcome = loop.run(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=retire_run,
                principal=principal,
                mode=RunMode.RECONCILE,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
                context=retire_context,
                config=config,
            )
        )

        support_base = _append_bound(
            evidence,
            registry,
            principal,
            sources["security"],
            beacon,
            item="beacon-launch-date",
            revision=1,
            content="The authoritative schedule says Beacon launches on November 17.",
        )
        support_target = _seed_memory(
            memory,
            registry,
            principal,
            beacon,
            support_base,
            "Beacon launches on November 17.",
            "seed-support",
        )
        support_evidence = _append_bound(
            evidence,
            registry,
            principal,
            sources["customer-success"],
            beacon,
            item="beacon-confirmation",
            revision=1,
            content="Customer Success independently confirms that Beacon launches on November 17.",
        )
        support_run = RunId("positive-live-support")
        support_context = retrieval.bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=support_run,
                trigger_evidence_id=support_evidence.evidence_id,
                object_ids=(beacon.object_id,),
                budget=RetrievalBudget(max_results=10, max_characters=20_000),
            ),
        )
        support_outcome = loop.run(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=support_run,
                principal=principal,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
                context=support_context,
                config=config,
            )
        )
        replace_predecessor = memory.get(tenant, replace_target, principal)
        retire_predecessor = memory.get(tenant, retire_target, principal)
        supported = memory.get(tenant, support_target, principal)
        if replace_predecessor is None or retire_predecessor is None or supported is None:
            raise RuntimeError("positive lifecycle target disappeared from visible Memory")
        passed = (
            replace_outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
            and replace_predecessor.superseded_by is not None
            and retire_outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
            and retire_predecessor.retired_at is not None
            and support_outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
            and support_evidence.evidence_id in supported.corroborating_evidence_ids
            and provider.calls <= 6
        )
        return {
            "provider_free": False,
            "model": model,
            "reasoning_effort": reasoning_effort,
            "database_was_fresh": True,
            "physical_model_call_cap": 6,
            "physical_model_calls": provider.calls,
            "outcomes": {
                "replace": replace_outcome.model_dump(mode="json"),
                "retire": retire_outcome.model_dump(mode="json"),
                "support": support_outcome.model_dump(mode="json"),
            },
            "replace_successor": str(replace_predecessor.superseded_by),
            "retire_retired_at": retire_predecessor.retired_at.isoformat()
            if retire_predecessor.retired_at
            else None,
            "support_corroboration": sorted(
                str(item) for item in supported.corroborating_evidence_ids
            ),
            "passed": passed,
        }
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=180)
    args = parser.parse_args(argv)
    report = (
        _run_live(args.model, args.reasoning_effort, args.timeout_seconds)
        if args.authorize_live
        else _run_provider_free()
    )
    body: dict[str, object] = {
        "schema_version": 1,
        "kind": "positive_lifecycle_canary",
        "claim_boundary": (
            "The provider-free lane qualifies an independent Memory state machine. The live lane "
            "qualifies only three named current-byte PostgreSQL workflows in a disposable fresh "
            "database; neither is a production claim."
        ),
        "report": report,
        "passed": report["passed"],
    }
    receipt = {**body, "receipt_digest": _digest(body)}
    _write_immutable(args.output, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
