"""Shared custody and attribution for authenticated human factual reports."""

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from psycopg import Connection
from psycopg.types.json import Jsonb

from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.evidence import (
    AppendResult,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    SourceInstanceId,
)
from fyralis.objects import (
    AddSourceReferenceRequest,
    ObjectKind,
    ObjectRegistry,
    SourceReferenceInput,
)
from fyralis.retrieval import RetrievalSnapshot


def append_human_report(
    connect: Callable[[], Connection[Any]],
    connection: Connection[Any],
    principal: PrincipalContext,
    grant: GoalDeclarationGrant,
    *,
    clock: Clock,
    kind: Literal[
        "inquiry_answer",
        "clarification",
        "outcome",
        "feedback",
        "capability_clarification",
        "demonstration",
        "capability_operation",
    ],
    command: str,
    text: str,
    attributes: tuple[tuple[str, str], ...],
    evidence_ids: tuple[EvidenceId, ...],
    object_ids: tuple[ObjectId, ...],
    snapshot: RetrievalSnapshot,
    source_locator: str | None = None,
    source_created_at: datetime | None = None,
) -> AppendResult:
    ledger = EvidenceLedger(connect, clock=clock)
    objects = ObjectRegistry(connect, ledger, clock=clock)
    actor = objects.get(principal.tenant_id, grant.actor_object_id, principal)
    if actor is None or actor.kind != ObjectKind.PERSON:
        raise PermissionError("Human report requires an authenticated Person")
    if kind != "inquiry_answer":
        if connection.execute(
            "SELECT 1 FROM unnest(%s::text[]) AS selected(object_id) "
            "WHERE NOT objects.identity_visible(%s,selected.object_id,'',%s) LIMIT 1",
            (
                list({*object_ids, actor.object_id}),
                str(principal.tenant_id),
                sorted(principal.compartments),
            ),
        ).fetchone():
            raise PermissionError("Named-document identity access cannot be preserved")
        if connection.execute(
            "SELECT 1 FROM unnest(%s::text[]) AS source(evidence_id) WHERE NOT ("
            "evidence.document_evidence_visible_at(%s,source.evidence_id,'',%s,%s,%s) AND "
            "evidence.current_document_evidence_visible(%s,source.evidence_id,'',%s)) LIMIT 1",
            (
                list(evidence_ids),
                str(principal.tenant_id),
                sorted(principal.compartments),
                snapshot.document_catalog_version,
                snapshot.document_entitlement_version,
                str(principal.tenant_id),
                sorted(principal.compartments),
            ),
        ).fetchone():
            raise PermissionError("Named-document source access cannot be preserved")
    suffix = {
        "inquiry_answer": "answers",
        "clarification": "clarifications",
        "outcome": "outcomes",
        "feedback": "feedback",
        "capability_clarification": "clarifications",
        "demonstration": "demonstrations",
        "capability_operation": "operations",
    }[kind]
    domain = (
        "inquiry"
        if kind == "inquiry_answer"
        else "company"
        if kind == "demonstration"
        else "capability"
        if kind in {"capability_clarification", "capability_operation"}
        else "goal"
    )
    source = SourceInstanceId(
        "fyralis:human-feedback:v1" if kind == "feedback" else f"fyralis:human-{domain}-{suffix}:v1"
    )
    ledger.register_source(
        SourceDescriptor(
            tenant_id=principal.tenant_id,
            source_instance_id=source,
            descriptor_version=1,
            source_type="human_demonstration"
            if kind == "demonstration"
            else "human_feedback"
            if kind == "feedback"
            else "human_capability_operation"
            if kind == "capability_operation"
            else f"human_{domain}_clarification"
            if kind in {"clarification", "capability_clarification"}
            else "human_goal_outcome",
            semantic_role="human factual response",
            authority_notes="Authenticated work-order declaration/control act; reported "
            "delivery is not "
            "independent measurement or standing company Goal intent."
            if kind == "capability_operation"
            else (
                "Authenticated human response; a source claim, not verified "
                "truth or revised intent."
            ),
            freshness_notes=(
                "Immutable operational declaration tied to exact request terms; not verified performance."
                if kind == "capability_operation"
                else "Immutable scoped demonstration; raw source and correction lineage remain attributed."
                if kind == "demonstration"
                else "Immutable human report; quoted reading context is not verified truth."
                if kind == "feedback"
                else "Immutable reply tied to an issued capability inquiry."
                if kind == "capability_clarification"
                else "Immutable reply tied to one assessment and Goal version."
                if kind == "clarification"
                else "Immutable observation tied to one prospective expectation."
            ),
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    objects.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=principal.tenant_id,
            object_id=actor.object_id,
            source_reference=SourceReferenceInput(
                source_instance_id=source,
                namespace="author",
                value="person-object:" + str(actor.object_id),
            ),
        ),
        command + ":author",
    )
    # Use the ledger's command lock so concurrent retries freeze one publication time.
    connection.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (f"append:{principal.tenant_id}:{command}",),
    )
    prior = connection.execute(
        "SELECT i.source_created_at,i.attributes,i.evidence_id FROM evidence.append_receipts r "
        "JOIN evidence.items i USING (tenant_id,evidence_id) "
        "WHERE r.tenant_id=%s AND r.command_id=%s",
        (str(principal.tenant_id), command),
    ).fetchone()
    if kind == "inquiry_answer":
        basis: str | None
        if prior is None:
            basis = _inquiry_reply_sources(
                connection, ledger, principal, evidence_ids, (*object_ids, actor.object_id)
            )
        else:
            if ledger.get(principal.tenant_id, EvidenceId(prior[2]), principal) is None:
                raise PermissionError("Original signed reply is inaccessible")
            basis = dict(prior[1]).get("inquiry_source_evidence_ids")
        if basis is not None:
            attributes = (*attributes, ("inquiry_source_evidence_ids", basis))
    # This dates the authored report, not the business events described in its text.
    # Keep legacy null timestamps unchanged on exact replay.
    published_at = prior[0] if prior is not None else source_created_at or clock.now()
    candidate = EvidenceCandidate(
        tenant_id=principal.tenant_id,
        source_instance_id=source,
        source_item_key=command,
        revision_key="response-v1",
        kind=EvidenceKind.EVENT,
        content=text,
        source_created_at=published_at,
        author_locator="person-object:" + str(actor.object_id),
        source_locator=source_locator or f"fyralis://{domain}-{suffix}/" + command,
        access=AccessLabel(
            tenant_id=principal.tenant_id,
            required_compartments=principal.compartments | grant.required_compartments,
        ),
        attributes=attributes,
    )
    return ledger.append_for_identity(candidate, command)


def _inquiry_reply_sources(
    connection: Connection[Any],
    ledger: EvidenceLedger,
    principal: PrincipalContext,
    evidence_ids: tuple[EvidenceId, ...],
    object_ids: tuple[ObjectId, ...],
) -> str:
    """Freeze exact readable source and identity support behind the signed answer."""
    tenant = str(principal.tenant_id)
    viewer = str(principal.principal_id)
    groups = sorted(principal.compartments)
    objects = sorted(set(object_ids))
    with connection.cursor() as cursor:
        if cursor.execute(
            "SELECT 1 FROM unnest(%s::text[]) AS selected(object_id) "
            "WHERE NOT objects.identity_visible(%s,selected.object_id,%s,%s) LIMIT 1",
            (objects, tenant, viewer, groups),
        ).fetchone():
            raise PermissionError("Signed inquiry identity is inaccessible")
        identity_sources = cursor.execute(
            """
            WITH native AS (
                SELECT DISTINCT ON (support.object_id,support.fact_kind) support.evidence_id
                FROM objects.native_identity_support support
                JOIN evidence.items item USING (tenant_id,evidence_id)
                WHERE support.tenant_id=%s AND support.object_id=ANY(%s)
                  AND (support.fact_kind='label'
                      OR (support.fact_kind='object' AND support.fact_key=support.object_id))
                  AND item.access_compartments <@ %s
                  AND evidence.current_document_evidence_visible(
                      support.tenant_id,support.evidence_id,%s,%s
                  )
                ORDER BY support.object_id,support.fact_kind,item.evidence_sequence DESC,
                         support.evidence_id
            )
            SELECT evidence_id FROM native
            UNION
            SELECT unnest(support.evidence_ids)
            FROM objects.identity_definition_support support
            WHERE support.tenant_id=%s AND support.object_id=ANY(%s)
              AND NOT EXISTS (
                  SELECT 1 FROM objects.native_identity_support native
                  WHERE native.tenant_id=support.tenant_id AND native.object_id=support.object_id
                    AND native.fact_kind='object'
              )
            """,
            (tenant, objects, groups, viewer, groups, tenant, objects),
        ).fetchall()
    sources = tuple(sorted(set(evidence_ids) | {EvidenceId(row[0]) for row in identity_sources}))
    if ledger.visible_ids(principal.tenant_id, sources, principal) != frozenset(sources):
        raise PermissionError("Signed inquiry source is inaccessible")
    return json.dumps(sources, separators=(",", ":"))


class GoalClarificationReply(Contract):
    actor_object_id: ObjectId
    evidence_id: EvidenceId
    question_id: str
    text: str
    reported_at: datetime
    request_key: str | None = None


def read_goal_replies(
    connect: Callable[[], Connection[Any]],
    principal: PrincipalContext,
    *,
    goal_id: str,
    goal_version_id: str,
    assessment_id: str,
    question_ids: tuple[str, ...],
) -> tuple[GoalClarificationReply, ...]:
    """Latest own authorized report per issued question, not inferred goal progress.

    The caller first authorizes the Goal and assessment. Read from existing immutable
    Evidence so session lifetime cannot erase a contribution or leak another author's.
    """
    if not question_ids:
        return ()
    with connect() as connection:
        rows = connection.execute(
            "SELECT DISTINCT ON (q->>1) evidence_id FROM evidence.items i "
            "CROSS JOIN LATERAL jsonb_array_elements(i.attributes) q "
            "WHERE tenant_id=%s "
            "AND source_instance_id IN ('fyralis:human-goal-clarifications:v1',"
            "'fyralis:human-feedback:v1') "
            "AND attributes @> %s AND access_compartments <@ %s "
            "AND q->>0='question_id' AND q->>1=ANY(%s) "
            "ORDER BY q->>1,evidence_sequence DESC",
            (
                str(principal.tenant_id),
                Jsonb(
                    [
                        ["authenticated_principal_id", str(principal.principal_id)],
                        ["goal_id", goal_id],
                        ["goal_version_id", goal_version_id],
                        ["assessment_id", assessment_id],
                    ]
                ),
                sorted(principal.compartments),
                list(question_ids),
            ),
        ).fetchall()
    reports = EvidenceLedger(connect).get_many(
        principal.tenant_id, tuple(EvidenceId(row[0]) for row in rows), principal
    )
    return tuple(
        GoalClarificationReply(
            evidence_id=report.evidence_id,
            actor_object_id=ObjectId(dict(report.candidate.attributes)["actor_object_id"]),
            question_id=dict(report.candidate.attributes)["question_id"],
            text=report.candidate.content,
            reported_at=report.candidate.source_created_at or report.recorded_at,
            request_key=dict(report.candidate.attributes).get("request_key") or None,
        )
        for report in reports
    )
