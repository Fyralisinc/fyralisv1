"""Seed the bounded F-77 WhatsApp Q&A demo through native Fyralis stores."""

from __future__ import annotations

import argparse
import hashlib
import os
from collections.abc import Callable

import psycopg
from psycopg import Connection

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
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
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    ObjectLocalStateFormationContext,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)
from fyralis.semantic_loop.object_states import (
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)

STATEMENT = "F-77 is blocked by missing security sign-off; Kai owns rollback readiness."
ENTRY_VERSION_ID = "whatsapp-demo-f77-readiness-v1"


def _connection_factory(database: str) -> Callable[[], Connection[tuple[object, ...]]]:
    def connect() -> Connection[tuple[object, ...]]:
        return psycopg.connect(database)

    return connect


def _existing_statement(
    connect: Callable[[], Connection[tuple[object, ...]]], tenant: TenantId
) -> str | None:
    with connect() as connection:
        row = connection.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND entry_version_id=%s",
            (str(tenant), ENTRY_VERSION_ID),
        ).fetchone()
    return None if row is None else str(row[0])


def seed(database: str, tenant_text: str, principal_text: str) -> str:
    connect = _connection_factory(database)
    tenant = TenantId(tenant_text)
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId(principal_text),
        compartments=frozenset(),
        policy_version=1,
    )
    existing = _existing_statement(connect, tenant)
    if existing is not None:
        if existing != STATEMENT:
            raise RuntimeError("Existing F-77 demo State differs from the versioned fixture")
        return "already_seeded"

    source_id = SourceInstanceId("whatsapp-demo-company")
    evidence_ledger = EvidenceLedger(connect)
    evidence_ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source_id,
            descriptor_version=1,
            source_type="synthetic",
            semantic_role="bounded WhatsApp Q&A demo record",
            authority_notes="authoritative only for this fictional F-77 demo",
            freshness_notes="static local qualification fixture",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    support = evidence_ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source_id,
            source_item_key="f77-readiness",
            revision_key="v1",
            kind=EvidenceKind.TICKET,
            content=STATEMENT,
            author_locator="synthetic:whatsapp-demo",
            source_locator="synthetic://whatsapp-demo/f77/readiness/v1",
            access=AccessLabel(tenant_id=tenant, required_compartments=frozenset()),
            attributes=(("fixture", "whatsapp-f77-v1"),),
        ),
        "whatsapp-demo-f77-evidence-v1",
    ).evidence

    objects = ObjectRegistry(connect, evidence_ledger)
    release = objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="F-77",
        ),
        "whatsapp-demo-f77-object-v1",
    ).object
    mention_start = support.candidate.content.index(release.canonical_name)
    objects.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=support.evidence_id,
            mention=Mention(
                text=release.canonical_name,
                start=mention_start,
                end=mention_start + len(release.canonical_name),
            ),
            resolver_version="exact-v1",
            principal=principal,
        ),
        "whatsapp-demo-f77-binding-v1",
    )

    run_id = RunId("whatsapp-demo-f77-assimilate-v1")
    retrieval = PostgresRetrieval(connect)
    context = retrieval.bootstrap(
        tenant,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run_id,
            trigger_evidence_id=support.evidence_id,
        ),
    )
    PostgresRunJournal(connect).begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=run_id,
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    states = PostgresObjectLocalStateStore(connect)
    target = states.load(tenant, principal, context.snapshot, (release.object_id,)).targets[0]
    head = target.current
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="release readiness",
        entry_id="whatsapp-demo-f77-readiness",
        entry_version=1,
        entry_version_id=ENTRY_VERSION_ID,
        statement=STATEMENT,
        basis_evidence_ids=(support.evidence_id,),
        grounded_object_ids=(release.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    states.apply_effects(
        tenant,
        run_id,
        principal,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=release.object_id,
                expected_object_version=release.object_version,
                expected_state_version=0 if head is None else head.state_version,
                expected_prior_effect_digest=None if head is None else head.effect_digest,
                supporting_evidence_ids=(support.evidence_id,),
                grounded_object_ids=(release.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=tuple(
                    sorted(
                        {
                            *(() if head is None else head.active_entry_version_ids),
                            mutation.entry_version_id,
                        }
                    )
                ),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest=hashlib.sha256(
                        b"whatsapp-demo-f77-readiness-v1"
                    ).hexdigest(),
                    model_evidence_ids=(support.evidence_id,),
                    trigger_evidence_ids=(support.evidence_id,),
                ),
            ),
        ),
    )
    if _existing_statement(connect, tenant) != STATEMENT:
        raise RuntimeError("F-77 demo State did not become readable after native admission")
    return "seeded"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", default=os.environ.get("FYRALIS_TENANT_ID"))
    parser.add_argument("--principal", default=os.environ.get("FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID"))
    args = parser.parse_args()
    database = os.environ.get("FYRALIS_DATABASE_URL", "").strip()
    if not database or not args.tenant or not args.principal:
        parser.error("FYRALIS_DATABASE_URL, tenant and principal are required for the demo seed")
    print(seed(database, args.tenant, args.principal))


if __name__ == "__main__":
    main()
