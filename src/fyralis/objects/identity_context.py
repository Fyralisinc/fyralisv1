"""Access-first source continuity and compact, fallible identity history."""

import re

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence import Evidence, EvidenceReader
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, TenantId
from fyralis.objects.discovery import (
    IdentityCandidate,
    IdentityContext,
    IdentityPriorBinding,
    IdentitySource,
    IdentityValidationError,
    merge_identity_excerpts,
)
from fyralis.objects.payload import normalize_alias
from fyralis.objects.postgres import (
    ConnectionFactory,
    ObjectRegistry,
    _registry_version,
    _support_can_flow,
)
from fyralis.objects.types import ObjectKind, SourceReferenceInput


class IdentityContextReader:
    def __init__(
        self, connect: ConnectionFactory, evidence: EvidenceReader, objects: ObjectRegistry
    ):
        self.connect = connect
        self.evidence = evidence
        self.objects = objects

    def visible_exact_names(self, tenant: TenantId, principal: PrincipalContext) -> tuple[str, ...]:
        """Authorized registry labels for source-side exact matching."""
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT o.normalized_name FROM objects.objects o WHERE o.tenant_id=%s "
                "AND objects.identity_visible(o.tenant_id,o.object_id,%s,%s) "
                "UNION SELECT a.normalized_alias FROM objects.object_aliases a "
                "JOIN objects.objects o ON o.tenant_id=a.tenant_id "
                "AND o.object_id=a.object_id WHERE a.tenant_id=%s "
                "AND objects.identity_visible(o.tenant_id,o.object_id,%s,%s)",
                (
                    str(tenant),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    str(tenant),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                ),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def read(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        trigger_id: EvidenceId,
        context_ids: tuple[EvidenceId, ...],
        as_of_sequence: int | None,
        *,
        candidate_names: tuple[str, ...] | None = None,
        checked_names: tuple[str, ...] = (),
        candidate_ids: tuple[ObjectId, ...] = (),
        exclude_candidate_ids: tuple[ObjectId, ...] = (),
        exact_names_only: bool = False,
    ) -> tuple[IdentityContext, int]:
        trigger = self.evidence.get(tenant, trigger_id, principal)
        if trigger is None:
            raise IdentityValidationError("trigger not visible")
        cutoff = trigger.evidence_sequence if as_of_sequence is None else as_of_sequence
        if len(context_ids) > 8 or len(trigger.candidate.content) > 24000:
            raise IdentityValidationError("identity context budget exceeded")
        with self.connect() as connection, connection.cursor(row_factory=dict_row) as cur:
            available = cur.execute(
                "SELECT COALESCE(max(evidence_sequence),0) AS n FROM evidence.items WHERE "
                "tenant_id=%s",
                (str(tenant),),
            ).fetchone()
            assert available is not None
            if not trigger.evidence_sequence <= cutoff <= available["n"]:
                raise IdentityValidationError("identity as-of cutoff is unavailable")
            version = _registry_version(cur, tenant)
            # Scope through the existing name/alias indexes before hydrating Objects.
            scope_sql = ""
            scope_args: tuple[object, ...] = ()
            if candidate_ids:
                scope_sql = " AND o.object_id=ANY(%s)"
                scope_args = ([str(i) for i in candidate_ids],)
            elif candidate_names is not None:
                scope_sql = (
                    " AND o.object_id IN ("
                    "SELECT object_id FROM objects.objects WHERE tenant_id=%s "
                    "AND normalized_name=ANY(%s) UNION "
                    "SELECT object_id FROM objects.object_aliases WHERE tenant_id=%s "
                    "AND normalized_alias=ANY(%s)"
                    + (
                        ""
                        if exact_names_only
                        else " UNION SELECT object_id FROM objects.objects WHERE tenant_id=%s "
                        "AND to_tsvector('simple',normalized_name) @@ to_tsquery('simple',%s) "
                        "UNION SELECT object_id FROM objects.object_aliases WHERE tenant_id=%s "
                        "AND to_tsvector('simple',normalized_alias) @@ to_tsquery('simple',%s)"
                    )
                    + ")"
                )
                token_query = ""
                if not exact_names_only:
                    token_sets: list[frozenset[str]] = []
                    for terms in sorted(
                        {frozenset(identity_label_terms(name)) for name in candidate_names},
                        key=lambda group: (len(group), sorted(group)),
                    ):
                        if terms and not any(previous <= terms for previous in token_sets):
                            token_sets.append(terms)
                    token_query = " | ".join(
                        "(" + " & ".join(sorted(terms)) + ")" for terms in token_sets
                    )
                scope_args = (
                    str(tenant),
                    list(candidate_names),
                    str(tenant),
                    list(candidate_names),
                    *(
                        (str(tenant), token_query, str(tenant), token_query)
                        if not exact_names_only
                        else ()
                    ),
                )
            rank_args: tuple[object, ...] = ()
            ordering = ""
            if candidate_names is not None and not candidate_ids:
                ordering = (
                    " ORDER BY length(o.normalized_name) DESC, o.object_id LIMIT 65"
                    if exact_names_only
                    else " ORDER BY (o.normalized_name=ANY(%s)) DESC, "
                    "CASE WHEN o.normalized_name=ANY(%s) THEN length(o.normalized_name) "
                    "ELSE 0 END DESC, "
                    "ts_rank_cd(to_tsvector('simple',o.normalized_name), "
                    "to_tsquery('simple',%s)) DESC, "
                    "row_number() OVER (PARTITION BY o.normalized_name,o.object_kind "
                    "ORDER BY o.object_id), o.object_id LIMIT 65"
                )
                rank_args = (
                    ()
                    if exact_names_only
                    else (list(candidate_names), list(candidate_names), token_query)
                )
            rows = (
                []
                if candidate_names == () and not candidate_ids
                else cur.execute(
                    "SELECT o.object_id,o.canonical_name,o.object_kind FROM objects.objects o "
                    "WHERE o.tenant_id=%s "
                    "AND o.created_registry_version<=%s "
                    "AND objects.identity_visible(o.tenant_id,o.object_id,%s,%s) "
                    "AND NOT EXISTS (SELECT 1 FROM objects.object_merges m WHERE "
                    "m.tenant_id=o.tenant_id "
                    "AND m.source_object_id=o.object_id AND "
                    "(m.correction_support IS NULL OR EXISTS "
                    "(SELECT 1 FROM evidence.items ce WHERE ce.tenant_id=m.tenant_id "
                    "AND ce.evidence_id=m.correction_support->>'evidence_id' AND "
                    "ce.evidence_sequence<=%s))) "
                    "AND NOT EXISTS (SELECT 1 FROM objects.identity_definition_support s, "
                    "unnest(s.evidence_ids) sid JOIN evidence.items e ON e.evidence_id=sid "
                    "WHERE s.tenant_id=o.tenant_id AND s.object_id=o.object_id "
                    "AND e.tenant_id=o.tenant_id AND e.evidence_sequence>%s)"
                    + scope_sql
                    + " AND NOT (o.object_id=ANY(%s))"
                    + ordering,
                    (
                        str(tenant),
                        version,
                        str(principal.principal_id),
                        sorted(principal.compartments),
                        cutoff,
                        cutoff,
                        *scope_args,
                        [str(i) for i in exclude_candidate_ids],
                        *rank_args,
                    ),
                ).fetchall()
            )
            candidate_page_truncated = candidate_names is not None and len(rows) >= 65
            cache: dict[EvidenceId, Evidence | None] = {trigger_id: trigger}

            def visible(key: EvidenceId) -> Evidence | None:
                if key not in cache:
                    value = self.evidence.get(tenant, key, principal)
                    if value is not None and (
                        value.evidence_sequence > cutoff
                        or not value.candidate.access.required_compartments
                        <= trigger.candidate.access.required_compartments
                        or not _support_can_flow(cur, tenant, trigger_id, key)
                    ):
                        value = None
                    cache[key] = value
                return cache[key]

            def source(
                value: Evidence,
                *,
                start: int = 0,
                end: int | None = None,
                hints: tuple[IdentityPriorBinding, ...] = (),
            ) -> IdentitySource:
                c = value.candidate
                author = (
                    self.objects.resolve_source_reference(
                        tenant,
                        SourceReferenceInput(
                            source_instance_id=c.source_instance_id,
                            namespace="author",
                            value=c.author_locator,
                        ),
                        principal,
                    )
                    if c.author_locator
                    else None
                )
                if author is not None:
                    author_support = cur.execute(
                        "SELECT unnest(s.evidence_ids) AS evidence_id FROM "
                        "objects.identity_definition_support s WHERE s.tenant_id=%s AND "
                        "s.object_id=%s UNION SELECT unnest(s.evidence_ids) AS evidence_id FROM "
                        "objects.identity_reference_support s JOIN objects.object_source_refs r "
                        "USING (tenant_id,source_reference_id) WHERE r.tenant_id=%s AND "
                        "r.source_instance_id=%s AND r.reference_namespace='author' AND "
                        "r.reference_value=%s",
                        (
                            str(tenant),
                            str(author.object_id),
                            str(tenant),
                            str(c.source_instance_id),
                            c.author_locator,
                        ),
                    ).fetchall()
                    if any(visible(EvidenceId(r["evidence_id"])) is None for r in author_support):
                        author = None
                newer = cur.execute(
                    "SELECT 1 FROM evidence.items WHERE tenant_id=%s AND source_instance_id=%s "
                    "AND source_item_key=%s AND evidence_sequence<=%s AND revision_order>%s "
                    "AND access_compartments <@ %s::text[] AND "
                    "evidence.current_document_evidence_visible("
                    "tenant_id,evidence_id,%s,%s::text[]) LIMIT 1",
                    (
                        str(tenant),
                        str(c.source_instance_id),
                        c.source_item_key,
                        cutoff,
                        c.revision_order,
                        sorted(trigger.candidate.access.required_compartments),
                        str(principal.principal_id),
                        sorted(principal.compartments),
                    ),
                ).fetchone()
                return IdentitySource(
                    evidence_id=value.evidence_id,
                    text=c.content[start:end],
                    source_start=start,
                    author_object_id=None if author is None else author.object_id,
                    source_instance_id=str(c.source_instance_id),
                    source_item_key=c.source_item_key,
                    revision_key=c.revision_key,
                    source_locator=c.source_locator,
                    source_updated_at=c.source_updated_at,
                    attributes=c.attributes,
                    historical=bool(newer) or value.historical_no_semantic_route,
                    prior_bindings=hints,
                )

            sources = []
            for key in dict.fromkeys(context_ids):
                value = visible(key)
                if value is None:
                    raise IdentityValidationError(
                        "context absent, restricted or newer than trigger snapshot"
                    )
                if key != trigger_id:
                    sources.append(source(value))
            c = trigger.candidate
            attrs = dict(c.attributes)
            linked = cur.execute(
                "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s AND "
                "source_instance_id=%s "
                "AND evidence_sequence<=%s AND evidence_id!=%s AND (source_item_key=%s "
                "OR source_item_key=%s OR (%s::jsonb IS NOT NULL AND attributes @> %s::jsonb)) "
                "ORDER BY (source_item_key=%s) DESC, revision_order DESC NULLS LAST, "
                "evidence_sequence DESC LIMIT 8",
                (
                    str(tenant),
                    str(c.source_instance_id),
                    cutoff,
                    str(trigger_id),
                    c.source_item_key,
                    attrs.get("parent_item_id"),
                    Jsonb([["source_container", attrs["source_container"]]])
                    if attrs.get("source_container")
                    else None,
                    Jsonb([["source_container", attrs["source_container"]]])
                    if attrs.get("source_container")
                    else None,
                    c.source_item_key,
                ),
            ).fetchall()
            for row in linked:
                if len(sources) >= 8:
                    break
                key = EvidenceId(row["evidence_id"])
                if key in {s.evidence_id for s in sources}:
                    continue
                value = visible(key)
                if (
                    value is not None
                    and sum(len(s.text) for s in sources)
                    + len(c.content)
                    + len(value.candidate.content)
                    <= 48000
                ):
                    sources.append(source(value))
            if sum(len(s.text) for s in sources) + len(c.content) > 48000:
                raise IdentityValidationError("identity context budget exceeded")

            trigger_source = source(trigger)
            if (
                candidate_names is not None
                and trigger_source.author_object_id is not None
                and trigger_source.author_object_id not in exclude_candidate_ids
            ):
                author_id = str(trigger_source.author_object_id)
                if not any(r["object_id"] == author_id for r in rows):
                    author_row = cur.execute(
                        "SELECT object_id,canonical_name,object_kind FROM objects.objects "
                        "WHERE tenant_id=%s AND object_id=%s "
                        "AND objects.identity_visible(tenant_id,object_id,%s,%s)",
                        (
                            str(tenant),
                            author_id,
                            str(principal.principal_id),
                            sorted(principal.compartments),
                        ),
                    ).fetchone()
                    if author_row is not None:
                        rows = [author_row, *rows]
            candidates = []
            # The ordered candidate query has already checked Object visibility. Hydrate
            # support and visible aliases in bounded pages on this same connection instead
            # of opening a connection and issuing three queries for every candidate.
            for page_start in range(0, len(rows), 128):
                page = rows[page_start : page_start + 128]
                ids = [str(row["object_id"]) for row in page]
                definition_rows = cur.execute(
                    "SELECT object_id,unnest(evidence_ids) AS evidence_id FROM "
                    "objects.identity_definition_support WHERE tenant_id=%s "
                    "AND object_id=ANY(%s)",
                    (str(tenant), ids),
                ).fetchall()
                definitions: dict[str, list[EvidenceId]] = {}
                for definition in definition_rows:
                    definitions.setdefault(str(definition["object_id"]), []).append(
                        EvidenceId(definition["evidence_id"])
                    )
                alias_rows = cur.execute(
                    "SELECT a.object_id,a.alias,proof.evidence_ids FROM "
                    "objects.object_aliases a LEFT JOIN objects.identity_alias_support proof "
                    "ON proof.tenant_id=a.tenant_id AND proof.object_id=a.object_id "
                    "AND proof.normalized_alias=a.normalized_alias "
                    "WHERE a.tenant_id=%s AND a.object_id=ANY(%s) "
                    "AND objects.identity_alias_visible(a.tenant_id,a.object_id,"
                    "a.normalized_alias,%s,%s) "
                    "AND NOT EXISTS (SELECT 1 FROM objects.identity_alias_support s, "
                    "unnest(s.evidence_ids) sid JOIN evidence.items e ON e.evidence_id=sid "
                    "WHERE s.tenant_id=a.tenant_id AND s.object_id=a.object_id "
                    "AND s.normalized_alias=a.normalized_alias AND e.tenant_id=a.tenant_id "
                    "AND e.evidence_sequence>%s) "
                    "ORDER BY a.object_id,a.normalized_alias,a.alias_id",
                    (
                        str(tenant),
                        ids,
                        str(principal.principal_id),
                        sorted(principal.compartments),
                        cutoff,
                    ),
                ).fetchall()
                aliases: dict[str, list[str]] = {}
                for alias in alias_rows:
                    if all(visible(EvidenceId(e)) is not None for e in alias["evidence_ids"] or []):
                        aliases.setdefault(str(alias["object_id"]), []).append(alias["alias"])
                for row in page:
                    object_id = ObjectId(row["object_id"])
                    object_key = str(object_id)
                    if any(visible(e) is None for e in definitions.get(object_key, [])):
                        continue
                    allowed = aliases.get(object_key, [])
                    if (
                        candidate_names is not None
                        and not candidate_ids
                        and object_id != trigger_source.author_object_id
                    ):
                        labels = {
                            normalize_alias(row["canonical_name"]),
                            *(normalize_alias(a) for a in allowed),
                        }
                        if not labels.intersection(candidate_names) and not (
                            not exact_names_only
                            and any(
                                terms <= identity_label_terms(label)
                                for label in labels
                                for terms in token_sets
                            )
                        ):
                            continue
                    candidates.append(
                        IdentityCandidate(
                            object_id=object_id,
                            name=row["canonical_name"],
                            kind=ObjectKind(row["object_kind"]),
                            aliases=tuple(allowed),
                        )
                    )
                    # Ineligible matches must not consume a page and hide later cards.
                    if candidate_names is not None and not candidate_ids and len(candidates) == 65:
                        break
                if candidate_names is not None and not candidate_ids and len(candidates) == 65:
                    break

            # Source-linked identities precede lexical matches; opaque ID is only a stable tie-
            # break.
            linked_ids = {
                r["object_id"]
                for r in cur.execute(
                    "SELECT DISTINCT o.object_id FROM objects.evidence_binding_objects o "
                    "JOIN objects.evidence_binding_decisions b USING (tenant_id,binding_id) "
                    "WHERE o.tenant_id=%s AND b.evidence_id=ANY(%s)",
                    (str(tenant), [str(s.evidence_id) for s in sources]),
                ).fetchall()
            }
            query = normalize_alias(
                " ".join([c.content, *(v for _, v in c.attributes), *(s.text for s in sources)])
            )
            words = set(re.findall(r"[^\W\d_]+|\d+", query))

            # Keep compact SQL tie ordering: one namesake kind must not crowd all
            # other kinds out before the model can distinguish them from source text.
            positions = {item.object_id: index for index, item in enumerate(candidates)}

            def rank(item: IdentityCandidate) -> tuple[int, int, int, str]:
                labels = (item.name, *item.aliases)
                score = max(
                    (
                        10 * int(normalize_alias(n) in query)
                        + len(words & set(re.findall(r"[^\W\d_]+|\d+", normalize_alias(n))))
                        for n in labels
                    ),
                    default=0,
                )
                return (
                    -int(str(item.object_id) in linked_ids),
                    -score,
                    positions[item.object_id] if candidate_names is not None else 0,
                    str(item.object_id),
                )

            candidates.sort(key=rank)
            complete = candidate_names is None and len(candidates) <= 256
            selected = (
                candidates
                if candidate_ids
                else candidates[:64]
                if candidate_names is not None
                else candidates[:256]
            )
            # Each candidate gets its introduction; the most relevant also get two later examples.
            # Excerpts are exact substrings, never concatenated into synthetic source evidence.
            for index, selected_candidate in enumerate(selected if candidate_names is None else ()):
                family = [str(selected_candidate.object_id)]
                pending = list(family)
                while pending:
                    children = cur.execute(
                        "SELECT source_object_id FROM objects.object_merges WHERE tenant_id=%s "
                        "AND target_object_id=ANY(%s) AND (correction_support IS NULL OR EXISTS "
                        "(SELECT 1 FROM evidence.items ce WHERE "
                        "ce.tenant_id=objects.object_merges.tenant_id "
                        "AND ce.evidence_id=correction_support->>'evidence_id' AND "
                        "ce.evidence_sequence<=%s))",
                        (str(tenant), pending, cutoff),
                    ).fetchall()
                    pending = [
                        r["source_object_id"]
                        for r in children
                        if r["source_object_id"] not in family
                    ]
                    family.extend(pending)
                history = cur.execute(
                    "SELECT b.*,e.evidence_sequence FROM objects.evidence_binding_decisions b "
                    "JOIN objects.evidence_binding_objects o USING (tenant_id,binding_id) "
                    "JOIN evidence.items e USING (tenant_id,evidence_id) WHERE b.tenant_id=%s "
                    "AND o.object_id=ANY(%s) AND e.evidence_sequence<=%s AND "
                    "b.resolution_kind='resolved' "
                    "AND NOT EXISTS (SELECT 1 FROM objects.contextual_binding_support s, "
                    "unnest(s.evidence_ids) sid JOIN evidence.items se ON se.evidence_id=sid "
                    "WHERE s.tenant_id=b.tenant_id AND s.binding_id=b.binding_id AND "
                    "se.tenant_id=b.tenant_id "
                    "AND se.evidence_sequence>%s) ORDER BY e.evidence_sequence,b.binding_sequence",
                    (str(tenant), family, cutoff, cutoff),
                ).fetchall()
                choices = history[:1] + (list(reversed(history[1:])) if index < 16 else [])
                excerpts = []
                seen = set()
                corrections = cur.execute(
                    "SELECT correction_support FROM objects.object_merges WHERE tenant_id=%s "
                    "AND source_object_id=ANY(%s) AND correction_support IS NOT NULL "
                    "ORDER BY object_registry_version DESC",
                    (str(tenant), family),
                ).fetchall()
                for correction in corrections:
                    proof = correction["correction_support"]
                    value = visible(EvidenceId(proof["evidence_id"]))
                    if value is not None:
                        quote = proof.get("quote")
                        if quote and quote in value.candidate.content:
                            start = value.candidate.content.index(quote)
                            excerpts.append(source(value, start=start, end=start + len(quote)))
                        else:
                            excerpts.append(source(value))
                        seen.add(value.evidence_id)
                        break
                for h in choices:
                    key = EvidenceId(h["evidence_id"])
                    if key in seen:
                        continue
                    value = visible(key)
                    b = self.objects.get_binding(tenant, h["binding_id"], principal)
                    if value is None or b is None:
                        continue
                    # This is the outcome of the historical decision, not its current validity.
                    # Reporting today's supersession here could leak a later correction across
                    # cutoff.
                    if b.mention is None:
                        assert b.subject is not None
                        label = b.subject
                    else:
                        label = b.mention.text
                    hint = IdentityPriorBinding(
                        mention=label,
                        object_ids=tuple(
                            dict.fromkeys(
                                selected_candidate.object_id if str(o) in family else o
                                for o in b.object_ids
                            )
                        ),
                        status="resolved",
                    )
                    left, right = (
                        (0, len(value.candidate.content))
                        if b.mention is None
                        else (
                            max(0, b.mention.start - 150),
                            min(len(value.candidate.content), b.mention.end + 150),
                        )
                    )
                    excerpts.append(source(value, start=left, end=right, hints=(hint,)))
                    seen.add(key)
                    if len(excerpts) >= (3 if index < 16 else 1):
                        break
                selected[index] = selected_candidate.model_copy(
                    update={"evidence": tuple(excerpts)}
                )
            return merge_identity_excerpts(
                IdentityContext(
                    trigger=trigger_source,
                    context=tuple(sources),
                    candidates=tuple(selected),
                    candidate_coverage_complete=complete,
                    checked_candidate_names=checked_names
                    if not candidate_page_truncated and len(candidates) <= 64
                    else (),
                )
            ), version


def identity_candidate_names(text: str) -> tuple[str, ...]:
    """Cheap candidate hints only. Missing candidates remain discoverable through lookup."""
    words = re.findall(r"[\w@]+(?:[-.][\w]+)*", normalize_alias(text))[:256]
    return tuple(
        dict.fromkeys(
            " ".join(words[start : start + size])
            for size in range(1, 6)
            for start in range(len(words) - size + 1)
        )
    )


def identity_label_terms(text: str) -> set[str]:
    # tsquery grammar characters are excluded; these are candidate terms, not SQL fragments.
    return set(re.findall(r"[^\W_]+", normalize_alias(text)))
