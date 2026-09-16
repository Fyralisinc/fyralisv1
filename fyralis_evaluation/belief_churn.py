from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Annotated, Any

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field

from fyralis.foundation import Contract, TenantId
from fyralis.semantic_loop import MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE

ConnectionFactory = Callable[[], Connection[Any]]
NonEmpty = Annotated[str, Field(min_length=1)]

_STATUS_PATTERNS = (
    ("in_review", re.compile(r"\bin[ -]review\b")),
    ("follow_up", re.compile(r"\bfollow[ -]?up\b")),
    ("queued", re.compile(r"\bqueu(?:ed|ing)\b")),
    ("blocked", re.compile(r"\bblock(?:ed|ing)?\b")),
    ("complete", re.compile(r"\bcomplet(?:e|ed)\b")),
    ("watched", re.compile(r"\bwatch(?:ed|ing)?\b")),
    ("live", re.compile(r"\blive\b")),
    ("degraded", re.compile(r"\bdegrad(?:ed|ation)\b")),
)


class BeliefVersionObservation(Contract):
    entry_id: NonEmpty
    object_id: NonEmpty
    entry_version: Annotated[int, Field(ge=1)]
    operation: NonEmpty
    dimension: str | None = None
    statement: str | None = None
    basis_sources: tuple[NonEmpty, ...] = ()
    basis_signal_types: tuple[NonEmpty, ...] = ()
    basis_size: Annotated[int, Field(ge=1, le=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE)]


class BeliefLineageChurn(Contract):
    entry_id: NonEmpty
    object_id: NonEmpty
    dimension: str | None = None
    version_count: Annotated[int, Field(ge=1)]
    revision_count: Annotated[int, Field(ge=0)]
    single_evidence_revision_count: Annotated[int, Field(ge=0)]
    maximum_basis_size: Annotated[int, Field(ge=1, le=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE)]
    distinct_sources: tuple[NonEmpty, ...] = ()
    distinct_signal_types: tuple[NonEmpty, ...] = ()
    status_sequence: tuple[NonEmpty, ...] = ()
    oscillation_count: Annotated[int, Field(ge=0)] = 0
    qualification_failures: tuple[NonEmpty, ...] = ()


class BeliefChurnReport(Contract):
    lineage_count: Annotated[int, Field(ge=0)]
    version_count: Annotated[int, Field(ge=0)]
    revision_count: Annotated[int, Field(ge=0)]
    high_churn_lineage_count: Annotated[int, Field(ge=0)]
    lineages: tuple[BeliefLineageChurn, ...] = ()


def load_belief_churn_report(
    connect: ConnectionFactory,
    tenant_id: TenantId,
) -> BeliefChurnReport:
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cursor.execute(
            """
            SELECT entry.entry_id, entry.object_id, entry.entry_version,
                   entry.operation, entry.dimension, entry.statement,
                   entry.basis_evidence_ids
            FROM semantic_runs.object_local_state_entry_versions AS entry
            WHERE entry.tenant_id = %s
              AND entry.formation_mode = 'observed'
            ORDER BY entry.entry_id, entry.entry_version
            """,
            (str(tenant_id),),
        )
        version_rows = cursor.fetchall()
        evidence_ids = tuple(
            sorted(
                {
                    str(evidence_id)
                    for row in version_rows
                    for evidence_id in row["basis_evidence_ids"]
                }
            )
        )
        evidence: dict[str, tuple[str, str]] = {}
        if evidence_ids:
            cursor.execute(
                """
                SELECT evidence_id, source_instance_id, attributes
                FROM evidence.items
                WHERE tenant_id = %s AND evidence_id = ANY(%s)
                """,
                (str(tenant_id), list(evidence_ids)),
            )
            for row in cursor.fetchall():
                attributes = {str(key): str(value) for key, value in row["attributes"]}
                signal_type = attributes.get("native_signal_type") or attributes.get(
                    "native_object_type", "untyped"
                )
                evidence[str(row["evidence_id"])] = (
                    str(row["source_instance_id"]),
                    signal_type,
                )
    observations = tuple(
        BeliefVersionObservation(
            entry_id=str(row["entry_id"]),
            object_id=str(row["object_id"]),
            entry_version=int(row["entry_version"]),
            operation=str(row["operation"]),
            dimension=None if row["dimension"] is None else str(row["dimension"]),
            statement=None if row["statement"] is None else str(row["statement"]),
            basis_sources=tuple(
                sorted(
                    {
                        evidence[str(evidence_id)][0]
                        for evidence_id in row["basis_evidence_ids"]
                        if str(evidence_id) in evidence
                    }
                )
            ),
            basis_signal_types=tuple(
                sorted(
                    {
                        evidence[str(evidence_id)][1]
                        for evidence_id in row["basis_evidence_ids"]
                        if str(evidence_id) in evidence
                    }
                )
            ),
            basis_size=len(row["basis_evidence_ids"]),
        )
        for row in version_rows
    )
    return analyze_belief_churn(observations)


def analyze_belief_churn(
    observations: Iterable[BeliefVersionObservation],
) -> BeliefChurnReport:
    grouped: dict[str, list[BeliefVersionObservation]] = defaultdict(list)
    for item in observations:
        grouped[item.entry_id].append(item)
    lineages: list[BeliefLineageChurn] = []
    for entry_id in sorted(grouped):
        versions = sorted(grouped[entry_id], key=lambda item: item.entry_version)
        revisions = tuple(item for item in versions if item.operation == "revise")
        sources = tuple(sorted({source for item in revisions for source in item.basis_sources}))
        signal_types = tuple(
            sorted({signal_type for item in revisions for signal_type in item.basis_signal_types})
        )
        statuses = _status_sequence(item.statement for item in versions)
        oscillations = sum(
            statuses[index] == statuses[index - 2] != statuses[index - 1]
            for index in range(2, len(statuses))
        )
        failures: list[str] = []
        if len(revisions) > 6 and len(sources) >= 3:
            failures.append("cross_source_revision_churn")
        if oscillations and len(sources) >= 2:
            failures.append("cross_source_status_oscillation")
        lineages.append(
            BeliefLineageChurn(
                entry_id=entry_id,
                object_id=versions[0].object_id,
                dimension=versions[0].dimension,
                version_count=len(versions),
                revision_count=len(revisions),
                single_evidence_revision_count=sum(item.basis_size == 1 for item in revisions),
                maximum_basis_size=max(item.basis_size for item in versions),
                distinct_sources=sources,
                distinct_signal_types=signal_types,
                status_sequence=statuses,
                oscillation_count=oscillations,
                qualification_failures=tuple(failures),
            )
        )
    return BeliefChurnReport(
        lineage_count=len(lineages),
        version_count=sum(item.version_count for item in lineages),
        revision_count=sum(item.revision_count for item in lineages),
        high_churn_lineage_count=sum(bool(item.qualification_failures) for item in lineages),
        lineages=tuple(lineages),
    )


def _status_sequence(statements: Iterable[str | None]) -> tuple[str, ...]:
    statuses: list[str] = []
    for statement in statements:
        if statement is None:
            continue
        normalized = statement.casefold()
        status = next(
            (label for label, pattern in _STATUS_PATTERNS if pattern.search(normalized)),
            None,
        )
        if status is not None and (not statuses or statuses[-1] != status):
            statuses.append(status)
    return tuple(statuses)
