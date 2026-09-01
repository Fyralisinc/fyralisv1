#!/usr/bin/env python3
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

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
from fyralis.memory import (
    MemoryEditBatch,
    MemoryLedger,
    MemoryRunContext,
    Remember,
    Replace,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    ReconciliationCoverageInput,
    SearchRequest,
    anchors_from_contexts,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]


def _run_i4() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_i4.py")], check=True)


def main() -> int:
    _run_i4()
    database = f"fyralis_i5_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("I5 requires a reachable local PostgreSQL server") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        instant = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("i5-tenant")
        public = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("i5-public"),
            policy_version=1,
        )
        legal = public.model_copy(
            update={
                "principal_id": PrincipalId("i5-legal"),
                "compartments": frozenset({"legal"}),
            }
        )
        evidence_ledger = EvidenceLedger(connect, clock=FrozenClock(instant))

        def append(
            source_name: str,
            item_key: str,
            content: str,
            *,
            compartments: frozenset[str] = frozenset(),
        ) -> Evidence:
            source = SourceInstanceId(source_name)
            evidence_ledger.register_source(
                SourceDescriptor(
                    tenant_id=tenant,
                    source_instance_id=source,
                    descriptor_version=1,
                    source_type="synthetic",
                    semantic_role="operational planning record",
                    authority_notes="authoritative for its attributed plan",
                    freshness_notes="frozen I5 fixture",
                    revision_capability=RevisionCapability.IMMUTABLE_EVENT,
                )
            )
            return evidence_ledger.append(
                EvidenceCandidate(
                    tenant_id=tenant,
                    source_instance_id=source,
                    source_item_key=item_key,
                    revision_key="r1",
                    kind=EvidenceKind.TICKET,
                    content=content,
                    source_locator=f"synthetic://i5/{source_name}/{item_key}",
                    access=AccessLabel(
                        tenant_id=tenant,
                        required_compartments=compartments,
                    ),
                ),
                f"i5-{source_name}-{item_key}",
            ).evidence

        objects = ObjectRegistry(connect, evidence_ledger, clock=FrozenClock(instant))
        atlas = objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name="Atlas",
            ),
            "i5-atlas",
        ).object

        def bind(item: Evidence, viewer: PrincipalContext, command: str) -> None:
            start = item.candidate.content.index("Atlas")
            objects.bind(
                BindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=item.evidence_id,
                    mention=Mention(text="Atlas", start=start, end=start + len("Atlas")),
                    resolver_version="exact-v1",
                    principal=viewer,
                ),
                command,
            )

        old = append("roadmap", "old-date", "Atlas launches on August 9.")
        new = append("roadmap", "new-date", "Atlas launches on August 16.")
        alternative = append(
            "finance",
            "alternate-date",
            "Finance still forecasts the Atlas launch for August 23.",
        )
        hidden = append(
            "legal",
            "private-hold",
            "Atlas has a private legal hold.",
            compartments=frozenset({"legal"}),
        )
        for index, item in enumerate((old, new, alternative)):
            bind(item, public, f"i5-bind-public-{index}")
        bind(hidden, legal, "i5-bind-hidden")

        memory = MemoryLedger(connect, clock=FrozenClock(instant))

        def run_context(run_id: str, viewer: PrincipalContext) -> MemoryRunContext:
            return MemoryRunContext(
                tenant_id=tenant,
                semantic_run_id=RunId(run_id),
                principal=viewer,
                expected_object_registry_version=objects.object_registry_version(tenant),
            )

        created = memory.apply(
            MemoryEditBatch(
                edits=(
                    Remember(
                        meaning="Atlas launches on August 9.",
                        object_ids=(atlas.object_id,),
                        basis_evidence_ids=(old.evidence_id,),
                    ),
                )
            ),
            run_context("i5-remember-old", public),
        )
        predecessor_id = created.created_proposition_ids[0]
        replacement = memory.apply(
            MemoryEditBatch(
                edits=(
                    Replace(
                        target=predecessor_id,
                        expected_target_version=1,
                        meaning="Atlas launches on August 16.",
                        object_ids=(atlas.object_id,),
                        basis_evidence_ids=(new.evidence_id,),
                    ),
                )
            ),
            run_context("i5-replace-date", public),
        )
        memory.apply(
            MemoryEditBatch(
                edits=(
                    Remember(
                        meaning="Atlas has a private legal hold.",
                        object_ids=(atlas.object_id,),
                        basis_evidence_ids=(hidden.evidence_id,),
                    ),
                )
            ),
            run_context("i5-remember-hidden", legal),
        )

        retrieval = PostgresRetrieval(connect)
        context = retrieval.bootstrap(
            tenant,
            public,
            BootstrapRequest(
                mode=BootstrapMode.RECONCILIATION,
                scope_id=RunId("i5-reconciliation"),
                trigger_evidence_id=new.evidence_id,
                previous_evidence_id=old.evidence_id,
                reconciliation_coverage=ReconciliationCoverageInput(
                    scope_id="i5-scope",
                    pending_target_ids=(predecessor_id,),
                    complete=False,
                    note="The predecessor is pending reconciliation.",
                ),
            ),
        )
        assert tuple(item.meaning for item in context.historical_predecessors) == (
            "Atlas launches on August 9.",
        )
        assert tuple(item.meaning for item in context.current_propositions) == (
            "Atlas launches on August 16.",
        )
        historical = context.historical_predecessors[0]
        current = context.current_propositions[0]
        assert historical.superseded_by_handle == current.handle
        assert current.handle.token and replacement.created_proposition_ids[0]
        assert historical.basis_evidence_handles and current.basis_evidence_handles
        assert context.unsettled_reconciliation_coverage.pending_target_handles == (
            historical.handle,
        )
        counter_contents = {
            item.content
            for item in context.visible_evidence
            if item.handle in context.counterevidence_candidates
        }
        assert alternative.candidate.content in counter_contents
        assert all("private legal hold" not in item.content for item in context.visible_evidence)
        assert context.budget_report.consumed_characters <= context.budget_report.max_characters

        later = append("operations", "later-cancellation", "Atlas launch was cancelled later.")
        bind(later, public, "i5-bind-later")
        atlas_handle = next(
            item.handle for item in context.resolved_objects if item.canonical_name == "Atlas"
        )
        request = SearchRequest(
            questions=("Atlas launch forecast cancellation history",),
            snapshot=context.snapshot,
            anchors=anchors_from_contexts(context),
            hard_object_handles=(atlas_handle,),
        )
        first_search = retrieval.search(tenant, public, request)
        second_search = retrieval.search(tenant, public, request)
        assert first_search == second_search
        assert first_search.cutoff == context.snapshot
        assert {item.meaning for item in first_search.results.propositions} == {
            "Atlas launches on August 9.",
            "Atlas launches on August 16.",
        }
        assert alternative.candidate.content in {
            item.content for item in first_search.results.visible_evidence
        }
        assert all(
            "cancelled later" not in item.content for item in first_search.results.visible_evidence
        )
        assert first_search.coverage_limitations.searched_sources
        assert first_search.budget_consumed.consumed_characters <= (
            first_search.budget_consumed.max_characters
        )
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )

    print("I5: PASS — frozen canonical Memory to bounded ContextBundle and SearchResultBundle")
    print("I5 is provider-free Retrieval proof, not live-model quality or production operation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
