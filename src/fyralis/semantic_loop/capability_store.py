"""Immutable, principal-scoped capability publications on the existing Learning boundary."""

from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from threading import RLock
from typing import TYPE_CHECKING, Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext
from fyralis.objects import ObjectPublicationFence
from fyralis.semantic_loop.capabilities import (
    CapabilityEpisodeVersion,
    CapabilityPublication,
    CapabilityPublicationRejected,
    CapabilityRecord,
    CapabilityReference,
    CapabilityView,
    apply_capability_changes,
    bind_legacy_episode_versions,
    capability_observations,
    validate_capability_support,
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

CAPABILITY_PUBLICATION_CONTRACTS = (
    "scientific-learning-v50",
    "scientific-learning-v51",
)

ConnectionFactory = Callable[[], Connection[Any]]
_PreparedBasisAuthorization = Callable[[PrincipalContext], None]
BasisAuthorizer = Callable[
    [PrincipalContext, dict[str, Any], dict[str, Any], dict[str, Any] | None],
    _PreparedBasisAuthorization | None,
]


@dataclass
class _VerifiedReceipt:
    """Private immutable input preparation; never a cached permission decision."""

    stamp: tuple[Any, ...]
    row: dict[str, Any]
    record: CapabilityRecord
    records: dict[tuple[str, int], CapabilityRecord]
    member_fingerprints: dict[tuple[str, int], str]
    authorize: _PreparedBasisAuthorization | None = None


@dataclass
class _FreshReceiptStamps:
    references: dict[tuple[str, int], dict[str, Any] | None]
    publications: dict[str, tuple[Any, ...]]
    prepared: dict[str, _VerifiedReceipt]


class PostgresCapabilityStore:
    def __init__(self, connect: ConnectionFactory, authorize_basis: BasisAuthorizer) -> None:
        self._connect = connect
        self._authorize_basis = authorize_basis
        self._authorized: ContextVar[set[str] | None] = ContextVar(
            "capability_boundary", default=None
        )
        self._records: ContextVar[
            dict[tuple[str, str, str, int], tuple[CapabilityRecord, int, str, str]] | None
        ] = ContextVar("capability_records", default=None)
        self._stamps: ContextVar[dict[tuple[str, ...], _FreshReceiptStamps] | None] = ContextVar(
            "capability_fresh_stamps", default=None
        )
        self._reviews: ContextVar[
            dict[tuple[str, str, str, int, int | None], CapabilityView] | None
        ] = ContextVar("capability_reviews", default=None)
        self._receipts: OrderedDict[tuple[str, str, str, str], _VerifiedReceipt] = OrderedDict()
        self._receipts_lock = RLock()

    def _clear_boundary(self) -> None:
        for value in (
            self._authorized.get(),
            self._records.get(),
            self._stamps.get(),
            self._reviews.get(),
        ):
            if value is not None:
                value.clear()

    @contextmanager
    def authorization_boundary(self) -> Iterator[set[str]]:
        """Deduplicate shared ancestors only within one fresh read/publication boundary."""
        existing = self._authorized.get()
        if existing is not None:
            try:
                yield existing
            except BaseException:
                # A caught nested read/publication failure cannot leave tentative
                # authorization or records available to a subsequent correction.
                self._clear_boundary()
                raise
            return
        checked: set[str] = set()
        token = self._authorized.set(checked)
        records_token = self._records.set({})
        stamps_token = self._stamps.set({})
        reviews_token = self._reviews.set({})
        try:
            yield checked
        finally:
            self._reviews.reset(reviews_token)
            self._stamps.reset(stamps_token)
            self._records.reset(records_token)
            self._authorized.reset(token)

    @staticmethod
    def _receipt_stamp(row: dict[str, Any]) -> tuple[Any, ...]:
        return tuple(
            row[name]
            for name in ("publication_id", "basis_cutoff", "basis_digest", "receipt_fingerprint")
        )

    def _prime_receipt_stamps(
        self, principal: PrincipalContext, references: Iterable[CapabilityReference]
    ) -> _FreshReceiptStamps:
        """Read only this operation's requested frontier; hash each publication once."""
        scopes = self._stamps.get()
        assert scopes is not None
        scope = (*self._scope(principal), principal.model_dump_json())
        fresh = scopes.setdefault(scope, _FreshReceiptStamps({}, {}, {}))
        requested = tuple(
            dict.fromkeys(
                (ref.capability_id, ref.version)
                for ref in references
                if (ref.capability_id, ref.version) not in fresh.references
            )
        )
        if not requested:
            return fresh
        with self._receipts_lock:
            available = {
                key[3]: receipt for key, receipt in self._receipts.items() if key[:3] == scope
            }
        available.update(fresh.prepared)
        members = {member: receipt for receipt in available.values() for member in receipt.records}
        # Hints declare only pure input dependencies. Their current rows still
        # need fresh stamps and the native authorizer still checks every input.
        pending = list(requested)
        needed = []
        seen = set(fresh.references)
        while pending:
            member = pending.pop()
            if member in seen:
                continue
            seen.add(member)
            receipt = members.get(member)
            if receipt is None:
                # A cold reference needs its original wide read, not a preliminary
                # header round trip followed by that same read.
                continue
            needed.append(member)
            pending.extend(
                (ref.capability_id, ref.version)
                for ref in getattr(receipt.authorize, "_capability_references", ())
            )
        if not needed:
            return fresh
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(
                "WITH wanted AS MATERIALIZED (SELECT v.capability_id,v.version,v.publication_id,"
                "encode(sha256(convert_to(v.record::text,'UTF8')),'hex') AS record_fingerprint "
                "FROM semantic_runs.capability_versions v WHERE v.tenant_id=%s AND "
                "v.scope_digest=%s AND (v.capability_id,v.version) IN "
                "(SELECT * FROM unnest(%s::text[],%s::bigint[]))), "
                "receipts AS MATERIALIZED (SELECT p.publication_id,p.basis_cutoff,p.basis_digest,"
                "CASE WHEN p.publication_id=ANY(%s::text[]) THEN NULL ELSE "
                "encode(sha256(convert_to(jsonb_build_array(p.request,p.context,p.records,"
                "p.conversation_prefix)::text,'UTF8')),'hex') END AS receipt_fingerprint "
                "FROM semantic_runs.capability_publications p WHERE p.tenant_id=%s AND "
                "p.scope_digest=%s AND p.publication_id IN (SELECT publication_id FROM wanted)) "
                "SELECT wanted.*,receipts.basis_cutoff,receipts.basis_digest,"
                "receipts.receipt_fingerprint FROM wanted JOIN receipts USING(publication_id)",
                (
                    *scope[:2],
                    [ref[0] for ref in needed],
                    [ref[1] for ref in needed],
                    list(fresh.publications),
                    *scope[:2],
                ),
            ).fetchall()
        for row in rows:
            previous = fresh.publications.get(row["publication_id"])
            if previous is not None:
                if self._receipt_stamp(row)[:3] != previous[:3]:
                    raise SemanticRunConflict(
                        "Capability publication changed during its fresh read"
                    )
                row["receipt_fingerprint"] = previous[3]
            else:
                fresh.publications[row["publication_id"]] = self._receipt_stamp(row)
            fresh.references[(row["capability_id"], row["version"])] = row
            prepared = available.get(row["publication_id"])
            if (
                prepared is not None
                and prepared.stamp == self._receipt_stamp(row)
                and prepared.member_fingerprints.get((row["capability_id"], row["version"]))
                == row["record_fingerprint"]
            ):
                fresh.prepared[row["publication_id"]] = prepared
        for ref in needed:
            fresh.references.setdefault(ref, None)
        return fresh

    def _verified_receipt(
        self, principal: PrincipalContext, reference: CapabilityReference
    ) -> _VerifiedReceipt:
        scope = (*self._scope(principal), principal.model_dump_json())
        fresh = self._prime_receipt_stamps(principal, (reference,))
        member = (reference.capability_id, reference.version)
        header = fresh.references.get(member)
        if member in fresh.references and header is None:
            raise PermissionError("Capability is absent from this authorized snapshot")
        if header is not None:
            key = (*scope, header["publication_id"])
            stamp = self._receipt_stamp(header)
            cached = fresh.prepared.get(header["publication_id"])
            with self._receipts_lock:
                if cached is None:
                    cached = self._receipts.get(key)
                if cached is not None and cached.stamp == stamp:
                    if (
                        cached.member_fingerprints.get((reference.capability_id, reference.version))
                        != header["record_fingerprint"]
                    ):
                        raise PermissionError("Capability publication receipt changed")
                    if key in self._receipts:
                        self._receipts.move_to_end(key)
                    fresh.prepared[header["publication_id"]] = cached
                    return cached
                self._receipts.pop(key, None)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                "SELECT v.record,p.*,encode(sha256(convert_to(v.record::text,'UTF8')),'hex') "
                "AS record_fingerprint,encode(sha256(convert_to(jsonb_build_array(p.request,"
                "p.context,p.records,p.conversation_prefix)::text,'UTF8')),'hex') "
                "AS receipt_fingerprint,(SELECT jsonb_agg(jsonb_build_array("
                "item->>'capability_id',item->'version',"
                "encode(sha256(convert_to(item::text,'UTF8')),'hex'),member.publication_id,"
                "encode(sha256(convert_to(member.record::text,'UTF8')),'hex'))) "
                "FROM jsonb_array_elements(CASE WHEN jsonb_typeof(p.records)='array' "
                "THEN p.records ELSE '[]'::jsonb END) item "
                "LEFT JOIN semantic_runs.capability_versions member ON "
                "member.tenant_id=p.tenant_id AND member.scope_digest=p.scope_digest AND "
                "member.capability_id=item->>'capability_id' AND "
                "member.version=CASE WHEN jsonb_typeof(item->'version')='number' THEN "
                "CASE WHEN (item->>'version')::numeric BETWEEN 1 AND 9223372036854775807 "
                "AND trunc((item->>'version')::numeric)=(item->>'version')::numeric "
                "THEN (item->>'version')::numeric::bigint END END) AS member_fingerprints "
                "FROM semantic_runs.capability_versions v JOIN "
                "semantic_runs.capability_publications p "
                "USING(tenant_id,scope_digest,publication_id) WHERE v.tenant_id=%s "
                "AND v.scope_digest=%s AND v.capability_id=%s AND v.version=%s",
                (*scope[:2], reference.capability_id, reference.version),
            ).fetchone()
        if row is None:
            fresh.references[member] = None
            raise PermissionError("Capability is absent from this authorized snapshot")
        stamp = self._receipt_stamp(row)
        previous = fresh.publications.get(row["publication_id"])
        if (
            header is not None
            and (
                stamp != self._receipt_stamp(header)
                or row["record_fingerprint"] != header["record_fingerprint"]
            )
        ) or (previous is not None and previous != stamp):
            raise SemanticRunConflict("Capability publication changed during its fresh read")
        if (
            self._basis_digest(
                row["request"], row["context"], row["records"], row["conversation_prefix"]
            )
            != row["basis_digest"]
            or row["record"] not in row["records"]
        ):
            raise PermissionError("Capability publication receipt changed")
        members = {
            (record.capability_id, record.version): record
            for value in row["records"]
            for record in (CapabilityRecord.model_validate_json(json.dumps(value)),)
        }
        receipt = _VerifiedReceipt(
            stamp,
            dict(row),
            members[(reference.capability_id, reference.version)],
            members,
            {
                (identifier, version): fingerprint
                for identifier, version, fingerprint, _, _ in row["member_fingerprints"]
            },
        )
        fresh.references[member] = {
            name: row[name]
            for name in (
                "publication_id",
                "basis_cutoff",
                "basis_digest",
                "receipt_fingerprint",
                "record_fingerprint",
            )
        }
        fresh.publications[row["publication_id"]] = stamp
        for identifier, version, _, publication_id, fingerprint in row["member_fingerprints"]:
            sibling = (identifier, version)
            if publication_id is None:
                fresh.references.setdefault(sibling, None)
            elif publication_id == row["publication_id"]:
                basis = fresh.references[member]
                assert basis is not None
                fresh.references.setdefault(
                    sibling,
                    {
                        **basis,
                        "record_fingerprint": fingerprint,
                    },
                )
        fresh.prepared[row["publication_id"]] = receipt
        return receipt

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
            return self._get(principal, reference, cutoff=cutoff, review=review).model_copy(
                deep=True
            )

    def get_many(
        self,
        principal: PrincipalContext,
        references: Iterable[CapabilityReference],
        *,
        cutoff: int | None = None,
        review: bool = True,
    ) -> tuple[CapabilityView, ...]:
        """Read a group's full original input once within this fresh operation."""
        with self.authorization_boundary():
            references = tuple(references)
            self._prime_receipt_stamps(principal, references)
            return tuple(
                self._get(principal, ref, cutoff=cutoff, review=review).model_copy(deep=True)
                for ref in references
            )

    def _get(
        self,
        principal: PrincipalContext,
        reference: CapabilityReference,
        *,
        cutoff: int | None = None,
        review: bool = True,
        _review_stack: set[str] | None = None,
        _review_taint: list[bool] | None = None,
    ) -> CapabilityView:
        records = self._records.get()
        assert records is not None
        fresh = self._prime_receipt_stamps(principal, (reference,))
        member = (reference.capability_id, reference.version)
        header = fresh.references.get(member)
        if member in fresh.references and header is None:
            raise PermissionError("Capability is absent from this authorized snapshot")
        cached = records.get((*self._scope(principal), *member))
        if header is not None and cached is not None and cached[2] == header["publication_id"]:
            record, basis_cutoff, _, member_fingerprint = cached
            if member_fingerprint != header["record_fingerprint"]:
                raise PermissionError("Capability publication receipt changed")
            if cutoff is not None and basis_cutoff > cutoff:
                raise PermissionError("Capability is absent from this authorized snapshot")
        else:
            receipt = self._verified_receipt(principal, reference)
            row = receipt.row
            if cutoff is not None and row["basis_cutoff"] > cutoff:
                raise PermissionError("Capability is absent from this authorized snapshot")
            authorized = self._authorized.get()
            assert authorized is not None
            if row["publication_id"] not in authorized:
                if receipt.authorize is not None:
                    receipt.authorize(principal)
                else:
                    # Until a callback returns a prepared plan, its mutable input
                    # remains private to this attempt, including if it raises.
                    receipt.authorize = self._authorize_basis(
                        principal, row["request"], row["context"], row["conversation_prefix"]
                    )
                    if receipt.authorize is not None:
                        key = (
                            *self._scope(principal),
                            principal.model_dump_json(),
                            row["publication_id"],
                        )
                        with self._receipts_lock:
                            self._receipts[key] = receipt
                            self._receipts.move_to_end(key)
                            while len(self._receipts) > 64:
                                self._receipts.popitem(last=False)
                authorized.add(row["publication_id"])
            member = (reference.capability_id, reference.version)
            record = receipt.records[member]
            records[(*self._scope(principal), *member)] = (
                record,
                row["basis_cutoff"],
                row["publication_id"],
                receipt.member_fingerprints[member],
            )
        if not review:
            return CapabilityView(record=record)
        taint = _review_taint if _review_taint is not None else [False]
        stack = _review_stack if _review_stack is not None else set()
        if record.capability_id in stack:
            taint[0] = True
            return CapabilityView(
                record=record,
                needs_review=True,
                review_reasons=("component_cycle",),
            )
        reviews = self._reviews.get()
        assert reviews is not None
        review_key = (*self._scope(principal), reference.capability_id, reference.version, cutoff)
        if review_key in reviews:
            return reviews[review_key]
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
                        "SELECT v.record FROM "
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
        self._prime_receipt_stamps(
            principal,
            (
                CapabilityReference(
                    capability_id=candidate.capability_id, version=candidate.version
                )
                for _, candidate, _ in components
            ),
        )
        stack.add(record.capability_id)
        try:
            for step_key, candidate, prior in components:
                child_taint = [False]
                child_view = self._get(
                    principal,
                    CapabilityReference(
                        capability_id=candidate.capability_id, version=candidate.version
                    ),
                    cutoff=cutoff,
                    review=True,
                    _review_stack=stack,
                    _review_taint=child_taint,
                )
                taint[0] |= child_taint[0]
                child = child_view.record
                if child.definition_version != prior.definition_version or child.status != "active":
                    reasons.append("component_definition_changed:" + step_key)
                elif child_view.needs_review:
                    reasons.append("component_needs_review:" + step_key)
        finally:
            stack.remove(record.capability_id)
        result = CapabilityView(
            record=record,
            needs_review=bool(reasons),
            review_reasons=tuple(reasons),
        )
        if not taint[0]:
            reviews[review_key] = result
        return result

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
            views = tuple(views)
            references = tuple(
                CapabilityReference(
                    capability_id=view.record.capability_id, version=view.record.version
                )
                for view in views
            )
            self._prime_receipt_stamps(principal, references)
            actuals = tuple(
                self._get(principal, ref, cutoff=cutoff, review=False) for ref in references
            )
            for view, actual in zip(views, actuals, strict=True):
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
        return self.catalog_page(
            principal, provider_ids, cutoff=cutoff, limit=limit, offset=offset, query=query
        )[0]

    def catalog_page(
        self,
        principal: PrincipalContext,
        provider_ids: Iterable[ObjectId],
        *,
        cutoff: int | None = None,
        limit: int = 8,
        offset: int = 0,
        query: str = "",
    ) -> tuple[tuple[CapabilityView, ...], int | None]:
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
                    limit + 1,
                    offset,
                ),
            ).fetchall()
        result = []
        with self.authorization_boundary():
            try:
                self._prime_receipt_stamps(
                    principal,
                    (
                        CapabilityReference(capability_id=identifier, version=version)
                        for identifier, version in rows
                    ),
                )
            except (PermissionError, SemanticRunConflict):
                # Preserve per-row denial filtering if a caller's earlier
                # tentative group changed before this catalog frontier.
                self._clear_boundary()
            for index, (identifier, version) in enumerate(rows):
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
                if len(result) > limit:
                    return tuple(result[:limit]), offset + index
        # A full raw prefix can be underfilled after current authorization. It is
        # not evidence of EOF: advance past the scanned prefix instead of hiding
        # authorized rows beyond it. One page evaluates at most limit+1 records.
        return tuple(result), offset + len(rows) if len(rows) == limit + 1 else None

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
            # A publication is a fresh authority boundary even when invoked from
            # a caller's preceding read group. Never write on its cached decisions.
            self._clear_boundary()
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
            ObjectPublicationFence.acquire(cursor, principal.tenant_id, shared=True)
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
                    raise CapabilityPublicationRejected(
                        "Cannot replace an acknowledged capability publication"
                    )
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
            # The saved-command branch above owns exact replay, including old
            # contexts without today's authored support material. New proposals
            # fail known support-view mistakes before locks/full basis admission.
            validate_capability_support(publication, statements)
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
                    "b.contract_version=ANY(%s) AND "
                    "c.issued_context=%s::jsonb FOR UPDATE OF s,c,p"
                ),
                (
                    str(principal.tenant_id),
                    context.seed_id,
                    list(CAPABILITY_PUBLICATION_CONTRACTS),
                    context.model_dump_json(),
                ),
            ).fetchone()
            if active is None:
                raise PermissionError(
                    "Capability publication requires the exact active Learning question"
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
            for identifier, record in tuple(current.items()):
                if any(
                    not isinstance(episode, CapabilityEpisodeVersion) for episode in record.episodes
                ):
                    history = cursor.execute(
                        "SELECT record FROM semantic_runs.capability_versions WHERE "
                        "tenant_id=%s AND scope_digest=%s AND capability_id=%s "
                        "AND version<=%s ORDER BY version",
                        (*scope, identifier, record.version),
                    ).fetchall()
                    current[identifier] = bind_legacy_episode_versions(
                        record,
                        tuple(
                            CapabilityRecord.model_validate_json(json.dumps(row["record"]))
                            for row in history
                        ),
                    )
            try:
                records = apply_capability_changes(
                    publication,
                    publication_id=publication_id,
                    current=current,
                    issued=issued,
                    statements=statements,
                    owner_ids=owner_ids,
                )
            except ValueError as error:
                # This pure validation has not written any publication rows. Other
                # store/read/commit failures must not masquerade as model input.
                raise CapabilityPublicationRejected(str(error)) from error
            ObjectPublicationFence.check(
                cursor,
                principal.tenant_id,
                [record.model_dump(mode="json") for record in records],
                CapabilityPublicationRejected,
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
        # A caller may already own the boundary. A committed mutation invalidates
        # its earlier decisions before any further readback in that caller.
        self._clear_boundary()
        return records
