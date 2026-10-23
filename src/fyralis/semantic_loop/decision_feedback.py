"""Publish an authenticated choice as original Evidence in the commit transaction."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.types.json import Jsonb

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, SourceInstanceId
from fyralis.objects import (
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    SourceReferenceInput,
)
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.decisions import Decision
from fyralis.semantic_loop.goals import goal_digest


def append_decision_feedback(
    connection: Connection[Any],
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    decision: Decision,
    *,
    version: int,
    at: datetime,
) -> None:
    """An actor made a choice; the choice does not establish its predicted effects."""
    assert decision.committed_by is not None and decision.chosen_option_id is not None

    @contextmanager
    def borrowed() -> Iterator[Connection[Any]]:
        yield connection

    clock = FrozenClock(at)
    ledger = EvidenceLedger(borrowed, clock=clock)
    objects = ObjectRegistry(borrowed, ledger, clock=clock)
    actor = objects.get(principal.tenant_id, decision.committed_by, principal)
    if actor is None or actor.kind != ObjectKind.PERSON:
        raise PermissionError("Decision attribution requires an authenticated Person")
    # Do not turn access to a named document into a more widely readable event.
    if connection.execute(
        "SELECT 1 FROM unnest(%s::text[]) AS source(evidence_id) WHERE NOT ("
        "evidence.document_evidence_visible_at(%s,source.evidence_id,'',%s,%s,%s) AND "
        "evidence.current_document_evidence_visible(%s,source.evidence_id,'',%s)) LIMIT 1",
        (
            list(decision.basis_evidence_ids),
            str(principal.tenant_id),
            sorted(principal.compartments),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
            str(principal.tenant_id),
            sorted(principal.compartments),
        ),
    ).fetchone():
        raise PermissionError("Decision source access cannot be preserved")
    source = SourceInstanceId("fyralis:human-goal-decisions:v1")
    ledger.register_source(
        SourceDescriptor(
            tenant_id=principal.tenant_id,
            source_instance_id=source,
            descriptor_version=1,
            source_type="human_goal_decision",
            semantic_role="authenticated decision event",
            authority_notes="Records an authorized human choice, not achievement of its effects.",
            freshness_notes="Immutable event tied to a Decision version and its selected option.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    reference = SourceReferenceInput(
        source_instance_id=source, namespace="author", value="person-object:" + str(actor.object_id)
    )
    command = (
        "decision-feedback:"
        + goal_digest([str(principal.tenant_id), decision.decision_id, version])[:32]
    )
    objects.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=principal.tenant_id, object_id=actor.object_id, source_reference=reference
        ),
        command + ":author",
    )
    option = next(o for o in decision.options if o.option_id == decision.chosen_option_id)
    text = (
        f"{actor.canonical_name} chose: {option.description}\n"
        f"Decision: {decision.question}\nWhy a choice was needed: {decision.blocking_reason}\n"
        f"Related goals: {', '.join(decision.related_goal_ids)}.\n"
        "This records the choice. Its execution and effect on the goals are not established."
    )
    appended = ledger.append_for_identity(
        EvidenceCandidate(
            tenant_id=principal.tenant_id,
            source_instance_id=source,
            source_item_key=command,
            revision_key="choice-v1",
            kind=EvidenceKind.EVENT,
            content=text,
            source_created_at=at,
            author_locator=reference.value,
            source_locator="fyralis://decisions/" + decision.decision_id + "/" + str(version),
            access=AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=principal.compartments
            ),
            attributes=(
                ("native_signal_type", "human_goal_decision.event.content"),
                ("authenticated_principal_id", str(principal.principal_id)),
                ("actor_object_id", str(actor.object_id)),
                ("decision_id", decision.decision_id),
                ("decision_version", str(version)),
                ("chosen_option_id", decision.chosen_option_id),
                ("related_goal_ids", ",".join(decision.related_goal_ids)),
                ("response_kind", "authorized_choice_not_goal_achievement"),
            ),
        ),
        command,
    )
    objects.bind(
        BindEvidenceRequest(
            tenant_id=principal.tenant_id,
            evidence_id=appended.evidence.evidence_id,
            mention=Mention(text=actor.canonical_name, start=0, end=len(actor.canonical_name)),
            resolver_version="authenticated-decision-author-v1",
            principal=principal,
            source_reference=reference,
        ),
        command + ":bind-author",
    )
    ledger.release_identity_route(principal.tenant_id, command)
    # Existing views watch their own Goal. The source also travels through normal assimilation.
    connection.execute(
        "INSERT INTO semantic_runs.goal_gap_changes "
        "(tenant_id,producer_key,event_kind,watch_keys,evidence_ids,object_ids,"
        "required_compartments) VALUES (%s,%s,'decision_committed',%s,%s,%s,%s)",
        (
            str(principal.tenant_id),
            command,
            Jsonb([{"kind": "goal", "key": gid} for gid in decision.related_goal_ids]),
            [str(appended.evidence.evidence_id)],
            [str(actor.object_id)],
            sorted(principal.compartments),
        ),
    )
