"""Immutable, principal-scoped capability publications on the existing Learning boundary."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext
from fyralis.semantic_loop.capabilities import (
    CapabilityPublication,
    CapabilityRecord,
    CapabilityReference,
    CapabilityView,
    apply_capability_changes,
    capability_observations,
)
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.object_states import (
    _access_scope_digest,
    _entry_support_closure,
    _question_state_tsquery,
    _support_ancestors,
)

if TYPE_CHECKING:
    from .scientific_learning import LearningHypothesisRequest, ScientificLearningSeedRequest

ConnectionFactory = Callable[[], Connection[Any]]
BasisAuthorizer = Callable[
    [PrincipalContext, dict[str, Any], dict[str, Any], dict[str, Any] | None], None
]


class PostgresCapabilityStore:
    def __init__(self, connect: ConnectionFactory, authorize_basis: BasisAuthorizer) -> None:
        self._connect = connect
        self._authorize_basis = authorize_basis
        self._authorized: ContextVar[set[str] | None] = ContextVar(
            "capability_boundary", default=None
        )
        self._records: ContextVar[
            dict[tuple[str, str, str, int], tuple[CapabilityRecord, int]] | None
        ] = ContextVar("capability_records", default=None)

    @contextmanager
    def authorization_boundary(self) -> Iterator[None]:
        """Deduplicate shared ancestors only within one fresh read/publication boundary."""
        if self._authorized.get() is not None:
            yield
            return
        token = self._authorized.set(set())
        records_token = self._records.set({})
        try:
            yield
        finally:
            self._records.reset(records_token)
            self._authorized.reset(token)

    @staticmethod
    def _basis_digest(
        request: dict[str, Any],
        context: dict[str, Any],
        records: list[dict[str, Any]],
        prefix: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            json.dumps(
                [request, context, records, prefix], sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()

    def _scope(self, principal: PrincipalContext) -> tuple[str, str]:
        return str(principal.tenant_id), _access_scope_digest(principal)

    def current(self, principal: PrincipalContext, capability_id: str) -> CapabilityView:
        """Resolve current meaning before execution while retaining historical reads."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT max(version) FROM semantic_runs.capability_versions "
                "WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s",
                (*self._scope(principal), capability_id),
            ).fetchone()
        if row is None or row[0] is None:
            raise PermissionError("Current capability is absent or inaccessible")
        return self.get(principal, CapabilityReference(capability_id=capability_id, version=row[0]))

    def get(
        self,
        principal: PrincipalContext,
        reference: CapabilityReference,
        *,
        cutoff: int | None = None,
        review: bool = True,
    ) -> CapabilityView:
        with self.authorization_boundary():
            return self._get(principal, reference, cutoff=cutoff, review=review)

    def _get(
        self,
        principal: PrincipalContext,
        reference: CapabilityReference,
        *,
        cutoff: int | None = None,
        review: bool = True,
        _review_stack: frozenset[str] = frozenset(),
    ) -> CapabilityView:
        records = self._records.get()
        assert records is not None
        cached = records.get((*self._scope(principal), reference.capability_id, reference.version))
        if cached is not None and not review:
            record, basis_cutoff = cached
            if cutoff is not None and basis_cutoff > cutoff:
                raise PermissionError("Capability is absent from this authorized snapshot")
            return CapabilityView(record=record)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                (
                    "SELECT v.record,p.* FROM semantic_runs.capability_versions v "
                    "JOIN semantic_runs.capability_publications p "
                    "USING(tenant_id,scope_digest,publication_id) WHERE "
                    "v.tenant_id=%s AND v.scope_digest=%s AND v.capability_id=%s "
                    "AND v.version=%s"
                ),
                (*self._scope(principal), reference.capability_id, reference.version),
            ).fetchone()
        if row is None or (cutoff is not None and row["basis_cutoff"] > cutoff):
            raise PermissionError("Capability is absent from this authorized snapshot")
        # Every read checks the entire original input, including uncited sources and prior reads.
        if (
            self._basis_digest(
                row["request"],
                row["context"],
                row["records"],
                row["conversation_prefix"],
            )
            != row["basis_digest"]
            or row["record"] not in row["records"]
        ):
            raise PermissionError("Capability publication receipt changed")
        authorized = self._authorized.get()
        assert authorized is not None
        if row["publication_id"] not in authorized:
            self._authorize_basis(
                principal, row["request"], row["context"], row["conversation_prefix"]
            )
            authorized.add(row["publication_id"])
        record = CapabilityRecord.model_validate_json(json.dumps(row["record"]))
        for item in row["records"]:
            published = CapabilityRecord.model_validate_json(json.dumps(item))
            records[(*self._scope(principal), published.capability_id, published.version)] = (
                published,
                row["basis_cutoff"],
            )
        if not review:
            return CapabilityView(record=record)
        if record.capability_id in _review_stack:
            return CapabilityView(
                record=record, needs_review=True, review_reasons=("component_cycle",)
            )
        reasons = []
        components: list[tuple[str, CapabilityRecord, CapabilityRecord]] = []
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            basis = {ref.entry_version_id for ref in capability_observations(record.assessment)}
            basis.update(
                ref.entry_version_id for step in record.definition.steps for ref in step.support
            )
            basis.update(
                ref.entry_version_id for edge in record.definition.handoffs for ref in edge.support
            )
            # A record may preserve historical support while explicitly citing its revision.
            # Only a successor outside that reviewed basis makes the record stale.
            stale = cursor.execute(
                (
                    "SELECT 1 FROM "
                    "semantic_runs.object_local_state_entry_versions WHERE "
                    "tenant_id=%s AND predecessor_version_id=ANY(%s) AND "
                    "NOT entry_version_id=ANY(%s) AND "
                    "(%s::bigint IS NULL OR NOT EXISTS(SELECT 1 FROM "
                    "evidence.items e WHERE e.tenant_id=%s AND "
                    "e.evidence_id=ANY(basis_evidence_ids) AND "
                    "e.evidence_sequence>%s)) LIMIT 1"
                ),
                (
                    str(principal.tenant_id),
                    sorted(basis),
                    sorted(basis),
                    cutoff,
                    str(principal.tenant_id),
                    cutoff,
                ),
            ).fetchone()
            if stale:
                reasons.append("supporting_state_changed")
            for step in record.definition.steps:
                if step.component is None:
                    continue
                child_row = cursor.execute(
                    (
                        "SELECT v.record,p.request,p.context FROM "
                        "semantic_runs.capability_versions v JOIN "
                        "semantic_runs.capability_publications p "
                        "USING(tenant_id,scope_digest,publication_id) WHERE "
                        "v.tenant_id=%s AND v.scope_digest=%s AND "
                        "v.capability_id=%s AND (%s::bigint IS NULL OR "
                        "p.basis_cutoff<=%s) ORDER BY version DESC LIMIT 1"
                    ),
                    (*self._scope(principal), step.component.capability_id, cutoff, cutoff),
                ).fetchone()
                prior_row = cursor.execute(
                    (
                        "SELECT record FROM semantic_runs.capability_versions "
                        "WHERE tenant_id=%s AND scope_digest=%s AND "
                        "capability_id=%s AND version=%s"
                    ),
                    (*self._scope(principal), step.component.capability_id, step.component.version),
                ).fetchone()
                if child_row is None or prior_row is None:
                    reasons.append("component_unavailable:" + step.key)
                else:
                    candidate = CapabilityRecord.model_validate_json(
                        json.dumps(child_row["record"])
                    )
                    prior = CapabilityRecord.model_validate_json(json.dumps(prior_row["record"]))
                    components.append((step.key, candidate, prior))
        # Release this read connection before traversing a child. Graph depth must
        # not consume one pooled connection per ancestor or hold nested transactions.
        for step_key, candidate, prior in components:
            child_view = self._get(
                principal,
                CapabilityReference(
                    capability_id=candidate.capability_id, version=candidate.version
                ),
                cutoff=cutoff,
                review=True,
                _review_stack=_review_stack | {record.capability_id},
            )
            child = child_view.record
            if child.definition_version != prior.definition_version or child.status != "active":
                reasons.append("component_definition_changed:" + step_key)
            elif child_view.needs_review:
                reasons.append("component_needs_review:" + step_key)
        return CapabilityView(
            record=record, needs_review=bool(reasons), review_reasons=tuple(reasons)
        )

    def authorize_publication(self, principal: PrincipalContext, publication_id: str) -> None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT records FROM semantic_runs.capability_publications "
                "WHERE tenant_id=%s AND scope_digest=%s AND publication_id=%s",
                (*self._scope(principal), publication_id),
            ).fetchone()
        if row is None:
            raise PermissionError("Capability publication is unavailable")
        record = CapabilityRecord.model_validate_json(json.dumps(row[0][0]))
        self.get(
            principal,
            CapabilityReference(capability_id=record.capability_id, version=record.version),
            review=False,
        )

    def authorize_views(
        self,
        principal: PrincipalContext,
        views: Iterable[CapabilityView],
        *,
        cutoff: int | None = None,
    ) -> None:
        with self.authorization_boundary():
            for view in views:
                actual = self.get(
                    principal,
                    CapabilityReference(
                        capability_id=view.record.capability_id, version=view.record.version
                    ),
                    cutoff=cutoff,
                    review=False,
                )
                if actual.record != view.record:
                    raise PermissionError("Saved capability input changed")

    def _state_evidence_ids(
        self, cursor: Any, principal: PrincipalContext, identifiers: set[str]
    ) -> set[str]:
        rows = cursor.execute(
            (
                "SELECT * FROM semantic_runs.object_local_state_entry_versions "
                "WHERE tenant_id=%s AND entry_version_id=ANY(%s)"
            ),
            (str(principal.tenant_id), sorted(identifiers)),
        ).fetchall()
        ancestors = _support_ancestors(cursor, principal.tenant_id, rows)
        return {
            str(identifier)
            for row in rows
            for identifier in _entry_support_closure(cursor, principal.tenant_id, row, ancestors)[0]
        }

    def source_evidence_ids(
        self, principal: PrincipalContext, views: tuple[CapabilityView, ...]
    ) -> tuple[EvidenceId, ...]:
        """Original source leads for factual use; the complete input is authorized separately."""
        self.authorize_views(principal, views)
        identifiers = {
            ref.entry_version_id
            for view in views
            for ref in (
                *capability_observations(view.record.assessment),
                *(ref for step in view.record.definition.steps for ref in step.support),
                *(ref for edge in view.record.definition.handoffs for ref in edge.support),
                *(ref for episode in view.record.episodes for ref in episode.support),
            )
        }
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return tuple(
                EvidenceId(identifier)
                for identifier in sorted(self._state_evidence_ids(cursor, principal, identifiers))
            )

    def catalog(
        self,
        principal: PrincipalContext,
        provider_ids: Iterable[ObjectId],
        *,
        cutoff: int | None = None,
        limit: int = 8,
        offset: int = 0,
        query: str = "",
    ) -> tuple[CapabilityView, ...]:
        if not isinstance(query, str) or len(query) > 1000:
            raise ValueError("Capability query must be text of at most 1000 characters")
        if not 1 <= limit <= 8 or not 0 <= offset <= 1024:
            raise ValueError("Capability catalog requires limit 1..8 and offset 0..1024")
        with self._connect() as connection:
            rows = connection.execute(
                (
                    "SELECT capability_id,version FROM (SELECT DISTINCT "
                    "ON(v.capability_id) v.capability_id,v.version,v.record FROM "
                    "semantic_runs.capability_versions v JOIN "
                    "semantic_runs.capability_publications p "
                    "USING(tenant_id,scope_digest,publication_id) WHERE "
                    "v.tenant_id=%s AND v.scope_digest=%s AND (%s::bigint IS NULL "
                    "OR p.basis_cutoff<=%s) ORDER BY v.capability_id,v.version "
                    "DESC) heads WHERE record->>'provider_object_id'=ANY(%s) AND "
                    "record->>'status'='active' ORDER BY CASE WHEN %s='' THEN 0 "
                    "ELSE "
                    "ts_rank(to_tsvector('simple',record->'definition'::text),to_"
                    "tsquery('simple',%s)) END DESC,capability_id LIMIT %s OFFSET "
                    "%s"
                ),
                (
                    *self._scope(principal),
                    cutoff,
                    cutoff,
                    [str(p) for p in provider_ids],
                    _question_state_tsquery(query),
                    _question_state_tsquery(query),
                    limit,
                    offset,
                ),
            ).fetchall()
        result = []
        with self.authorization_boundary():
            for identifier, version in rows:
                try:
                    result.append(
                        self.get(
                            principal,
                            CapabilityReference(capability_id=identifier, version=version),
                            cutoff=cutoff,
                        )
                    )
                except (PermissionError, SemanticRunConflict):
                    # A revoked old publication must not prevent a fresh authorized inquiry.
                    continue
        return tuple(result)

    def publish(
        self,
        principal: PrincipalContext,
        request: ScientificLearningSeedRequest,
        context: LearningHypothesisRequest,
        publication: CapabilityPublication,
        *,
        statements: dict[str, str],
        owner_ids: frozenset[ObjectId],
    ) -> tuple[CapabilityRecord, ...]:
        with self.authorization_boundary():
            return self._publish(
                principal, request, context, publication, statements=statements, owner_ids=owner_ids
            )

    def _publish(
        self,
        principal: PrincipalContext,
        request: ScientificLearningSeedRequest,
        context: LearningHypothesisRequest,
        publication: CapabilityPublication,
        *,
        statements: dict[str, str],
        owner_ids: frozenset[ObjectId],
    ) -> tuple[CapabilityRecord, ...]:
        if request.principal != principal:
            raise PermissionError("Capability publication belongs to another principal")
        scope = self._scope(principal)
        identity = json.dumps(
            [*scope, context.seed_id, publication.command_id], separators=(",", ":")
        )
        publication_id = hashlib.sha256(identity.encode()).hexdigest()[:24]
        digest = hashlib.sha256(publication.model_dump_json().encode()).hexdigest()
        # A targeted review retains the requested historical version alongside the current one.
        # Read order must not turn an issued current version back into a stale write basis.
        issued = {
            view.record.capability_id: view.record
            for view in sorted(context.capability_context, key=lambda v: v.record.version)
        }
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (":".join(scope),)
            )
            old = cursor.execute(
                (
                    "SELECT * FROM semantic_runs.capability_publications WHERE "
                    "tenant_id=%s AND scope_digest=%s AND publication_id=%s"
                ),
                (*scope, publication_id),
            ).fetchone()
            if old:
                if old["command_digest"] != digest:
                    raise ValueError("Cannot replace an acknowledged capability publication")
                self._authorize_basis(
                    principal,
                    request.model_dump(mode="json"),
                    context.model_dump(mode="json"),
                    None,
                )
                self._authorize_basis(
                    principal, old["request"], old["context"], old["conversation_prefix"]
                )
                return tuple(
                    CapabilityRecord.model_validate_json(json.dumps(item))
                    for item in old["records"]
                )
            # Reuse the publishers fenced by native Next acceptance/outcome promotion.
            for provider in sorted(
                {str(change.provider_object_id) for change in publication.changes}
            ):
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                    (f"state-object:{principal.tenant_id}:{provider}",),
                )
            active = cursor.execute(
                (
                    "SELECT 1 FROM semantic_runs.learning_seeds s JOIN "
                    "semantic_runs.learning_conversations c "
                    "USING(tenant_id,seed_id) JOIN semantic_runs.learning_passes "
                    "p USING(tenant_id,learning_run_id) JOIN "
                    "semantic_runs.learning_batches b "
                    "USING(tenant_id,learning_run_id) WHERE s.tenant_id=%s AND "
                    "s.seed_id=%s AND s.status='testing' AND p.status='inflight' "
                    "AND p.budget_checkpoint IS NULL AND "
                    "b.contract_version='scientific-learning-v50' AND "
                    "c.issued_context=%s::jsonb FOR UPDATE OF s,c,p"
                ),
                (str(principal.tenant_id), context.seed_id, context.model_dump_json()),
            ).fetchone()
            if active is None:
                raise PermissionError(
                    "Capability publication requires the exact active v50 Learning question"
                )
            batch = cursor.execute(
                (
                    "SELECT b.model_request,s.learning_run_id FROM "
                    "semantic_runs.learning_batches b JOIN "
                    "semantic_runs.learning_seeds s "
                    "USING(tenant_id,learning_run_id) WHERE s.tenant_id=%s AND "
                    "s.seed_id=%s"
                ),
                (str(principal.tenant_id), context.seed_id),
            ).fetchone()
            assert batch is not None
            previous = cursor.execute(
                (
                    "SELECT c.issued_context FROM "
                    "semantic_runs.learning_conversations c JOIN "
                    "semantic_runs.learning_seeds s USING(tenant_id,seed_id) "
                    "WHERE s.tenant_id=%s AND s.learning_run_id=%s AND "
                    "s.seed_id<>%s ORDER BY s.seed_ordinal"
                ),
                (str(principal.tenant_id), batch["learning_run_id"], context.seed_id),
            ).fetchall()
            prefix = {
                "discovery": batch["model_request"],
                "questions": [row["issued_context"] for row in previous],
            }
            self._authorize_basis(
                principal, request.model_dump(mode="json"), context.model_dump(mode="json"), prefix
            )
            identifiers = set(issued) | {
                change.capability_id for change in publication.changes if change.capability_id
            }
            rows = cursor.execute(
                (
                    "SELECT DISTINCT ON(capability_id) record FROM "
                    "semantic_runs.capability_versions WHERE tenant_id=%s AND "
                    "scope_digest=%s AND capability_id=ANY(%s) ORDER BY "
                    "capability_id,version DESC"
                ),
                (*scope, sorted(identifiers)),
            ).fetchall()
            current = {
                record.capability_id: record
                for row in rows
                for record in (CapabilityRecord.model_validate_json(json.dumps(row["record"])),)
            }
            records = apply_capability_changes(
                publication,
                publication_id=publication_id,
                current=current,
                issued=issued,
                statements=statements,
                owner_ids=owner_ids,
            )
            cursor.execute(
                (
                    "INSERT INTO semantic_runs.capability_publications "
                    "(tenant_id,scope_digest,publication_id,command_digest,basis_digest,basis"
                    "_cutoff,request,context,records,conversation_prefix) "
                    "VALUES(%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,%s::jsonb)"
                ),
                (
                    *scope,
                    publication_id,
                    digest,
                    self._basis_digest(
                        request.model_dump(mode="json"),
                        context.model_dump(mode="json"),
                        [record.model_dump(mode="json") for record in records],
                        prefix,
                    ),
                    request.snapshot.evidence_cutoff_sequence,
                    request.model_dump_json(),
                    context.model_dump_json(),
                    json.dumps([record.model_dump(mode="json") for record in records]),
                    json.dumps(prefix),
                ),
            )
            for record in records:
                cursor.execute(
                    (
                        "INSERT INTO semantic_runs.capability_versions "
                        "(tenant_id,scope_digest,capability_id,version,publicatio"
                        "n_id,record) VALUES(%s,%s,%s,%s,%s,%s::jsonb)"
                    ),
                    (
                        *scope,
                        record.capability_id,
                        record.version,
                        publication_id,
                        record.model_dump_json(),
                    ),
                )
            providers = sorted({str(record.provider_object_id) for record in records})
            cursor.execute(
                (
                    "INSERT INTO semantic_runs.goal_gap_changes "
                    "(tenant_id,producer_key,event_kind,access_scope_digest,watch_keys,object"
                    "_ids,required_compartments,origin_run_id) "
                    "VALUES(%s,%s,'learning_capability',%s,%s::jsonb,%s,%s,%s)"
                ),
                (
                    str(principal.tenant_id),
                    "learning.capability:" + publication_id,
                    scope[1],
                    json.dumps([{"kind": "object", "key": provider} for provider in providers]),
                    providers,
                    sorted(principal.compartments),
                    context.seed_id,
                ),
            )
        return records
