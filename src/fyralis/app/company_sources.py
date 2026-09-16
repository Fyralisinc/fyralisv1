"""One local company snapshot assembled from sealed provider captures."""

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from psycopg import Connection

from fyralis.app.source_trial import (
    CompanySourceImportReceiptV1,
    TrialCanonicalImportReceiptV2,
    TrialCanonicalImportReceiptV3,
    TrialGroundingCatalogV1,
    TrialImportLimitsV1,
    TrialSourceImportError,
    TrialSourceImporterV1,
    TrialThinkPreflightV2,
    _atomic_receipt,
    _digest,
)
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from fyralis.connectors import JiraTrialObservationSpoolV2, TrialObservationSpool
from fyralis.foundation import Clock, EvidenceId

ConnectionFactory = Callable[[], Connection[Any]]


def import_company_sources(
    connect: ConnectionFactory,
    spools: tuple[TrialObservationSpool | JiraTrialObservationSpoolV2, ...],
    output: Path,
    *,
    limits: TrialImportLimitsV1,
    grounding_catalog: TrialGroundingCatalogV1 | None = None,
    clock: Clock | None = None,
) -> CompanySourceImportReceiptV1:
    """Import all inputs before permitting a shared preflight; retain each source receipt."""
    if not spools or limits.assimilation_batch_size < 2:
        raise TrialSourceImportError("company import requires spools and batch size at least two")
    manifests = [spool.verified_manifest() for spool in spools]
    tenants = {manifest.authority.tenant_id for manifest in manifests}
    sources = tuple(sorted(str(manifest.authority.source_instance_id) for manifest in manifests))
    if len(tenants) != 1 or len(set(sources)) != len(sources):
        raise TrialSourceImportError(
            "company inputs require one tenant and unique source instances"
        )
    if sum(manifest.record_count for manifest in manifests) > limits.max_observations:
        raise TrialSourceImportError("company observation bound exceeded")
    input_digest = _digest(
        {
            "adapter_version": "company-sources-v1",
            "captures": sorted(
                (str(m.authority.source_instance_id), m.capture_digest, m.spool_digest)
                for m in manifests
            ),
            "grounding_catalog": (grounding_catalog or TrialGroundingCatalogV1()).digest,
        }
    )
    if output.exists():
        existing = CompanySourceImportReceiptV1.model_validate_json(output.read_bytes())
        if (
            existing.input_digest != input_digest
            or existing.assimilation_batch_size != limits.assimilation_batch_size
        ):
            raise TrialSourceImportError(
                "company receipt already belongs to different inputs or controls"
            )
    ordinary = tuple(spool for spool in spools if isinstance(spool, TrialObservationSpool))
    ordinary_count = (
        TrialSourceImporterV1(connect, clock=clock)._preflight(ordinary, limits)[4]
        if ordinary
        else 0
    )
    jira_count = sum(
        spool.verified_manifest().record_count
        for spool in spools
        if isinstance(spool, JiraTrialObservationSpoolV2)
    )
    if ordinary_count + jira_count > limits.max_evidence:
        raise TrialSourceImportError("company Evidence bound exceeded")
    tenant = next(iter(tenants))
    with connect() as connection:
        started = connection.execute(
            """SELECT 1 FROM evidence.route_outbox r JOIN evidence.items e
               ON e.tenant_id=r.tenant_id AND e.evidence_id=r.evidence_id
               WHERE r.tenant_id=%s AND e.source_instance_id=ANY(%s)
                 AND r.status <> 'pending' LIMIT 1""",
            (str(tenant), list(sources)),
        ).fetchone()
    if started:
        raise TrialSourceImportError("source processing has started; resume Think, not import")
    # Deterministic order, independent of argument order. The Slack/Notion import's audits are
    # scoped to its own Evidence, so Jira may already be present after an interrupted import.
    jira = sorted(
        (spool for spool in spools if isinstance(spool, JiraTrialObservationSpoolV2)),
        key=lambda spool: str(spool.verified_manifest().authority.source_instance_id),
    )
    receipts: list[tuple[TrialCanonicalImportReceiptV2 | TrialCanonicalImportReceiptV3, str]] = []
    if ordinary:
        path = output.with_name(output.stem + ".slack-notion.json")
        receipt = TrialSourceImporterV1(connect, clock=clock).run(
            ordinary, path, limits=limits, grounding_catalog=grounding_catalog
        )
        receipts.append((receipt, hashlib.sha256(path.read_bytes()).hexdigest()))
    for index, spool in enumerate(jira):
        path = output.with_name(output.stem + f".jira-{index}.json")
        jira_receipt = JiraTrialSourceImporterV3(connect, clock=clock).run(
            spool, path, limits=limits
        )
        receipts.append((jira_receipt, hashlib.sha256(path.read_bytes()).hexdigest()))
    expected = sum(receipt.evidence_count for receipt, _ in receipts)
    if expected > limits.max_evidence:
        raise TrialSourceImportError("company Evidence bound exceeded; Think remains disabled")
    with connect() as connection:
        rows = connection.execute(
            """SELECT evidence_id FROM evidence.items WHERE tenant_id=%s
               AND source_instance_id=ANY(%s) ORDER BY evidence_id""",
            (str(tenant), list(sources)),
        ).fetchall()
    if len(rows) != expected:
        raise TrialSourceImportError("company source instances contain unexpected Evidence")
    combined = CompanySourceImportReceiptV1(
        tenant_id=tenant,
        source_instance_ids=sources,
        input_digest=input_digest,
        evidence_ids=tuple(EvidenceId(row[0]) for row in rows),
        import_digests=tuple(digest for _, digest in receipts),
        binding_count=sum(item.binding_count for item, _ in receipts),
        evidence_count=expected,
        assimilation_batch_size=limits.assimilation_batch_size,
        corpus_digest=_digest([item.corpus_digest for item, _ in receipts]),
    )
    _atomic_receipt(output, combined)
    return combined


def company_source_status(
    connect: ConnectionFactory, plan: TrialThinkPreflightV2
) -> dict[str, Any]:
    """Content-free coverage, including terminal workflow failures behind published routes."""
    ids = [event for batch in plan.batches for event in batch.route_event_ids]
    with connect() as connection:
        rows = connection.execute(
            """SELECT r.status, count(*) FROM evidence.route_outbox r
               WHERE tenant_id=%s AND event_id=ANY(%s) GROUP BY r.status""",
            (str(plan.tenant_id), ids),
        ).fetchall()
        batches = connection.execute(
            """SELECT DISTINCT b.batch_id,b.status FROM workflow_assimilation.batches b
               JOIN workflow_assimilation.batch_members m
               ON b.tenant_id=m.tenant_id AND b.batch_id=m.batch_id
               WHERE b.tenant_id=%s AND m.event_id=ANY(%s) ORDER BY b.batch_id""",
            (str(plan.tenant_id), ids),
        ).fetchall()
    counts = {str(status): int(count) for status, count in rows}
    return {
        "tenant_id": str(plan.tenant_id),
        "planned_evidence": plan.evidence_count,
        "routes": counts,
        "missing_routes": plan.evidence_count - sum(counts.values()),
        "batches": [{"batch_id": row[0], "status": row[1]} for row in batches],
        "principal_id": "source-trial-live-think",
        "source_freshness": "sealed_snapshot",
    }
