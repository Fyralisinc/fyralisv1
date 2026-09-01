#!/usr/bin/env python3
"""Verify or transactionally rebuild the derived Object-to-Evidence postings."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import sql

POSTING_COLUMNS = (
    "tenant_id",
    "object_id",
    "evidence_id",
    "evidence_sequence",
    "mention_start",
    "mention_end",
    "binding_id",
    "valid_from_binding_sequence",
    "valid_until_binding_sequence",
)

EXPECTED_POSTINGS = """
WITH versioned AS (
    SELECT decision.tenant_id,
           decision.binding_id,
           decision.evidence_id,
           decision.mention_start,
           decision.mention_end,
           decision.resolution_kind,
           decision.binding_sequence,
           lead(decision.binding_sequence) OVER (
               PARTITION BY decision.tenant_id,
                            decision.evidence_id,
                            decision.mention_start,
                            decision.mention_end
               ORDER BY decision.binding_sequence, decision.binding_id
           ) AS next_binding_sequence
    FROM objects.evidence_binding_decisions AS decision
)
SELECT versioned.tenant_id,
       binding.object_id,
       versioned.evidence_id,
       evidence.evidence_sequence,
       versioned.mention_start,
       versioned.mention_end,
       versioned.binding_id,
       versioned.binding_sequence,
       versioned.next_binding_sequence
FROM versioned
JOIN objects.evidence_binding_objects AS binding
  ON binding.tenant_id = versioned.tenant_id
 AND binding.binding_id = versioned.binding_id
JOIN evidence.items AS evidence
  ON evidence.tenant_id = versioned.tenant_id
 AND evidence.evidence_id = versioned.evidence_id
WHERE versioned.resolution_kind = 'resolved'
  AND (%s::text IS NULL OR versioned.tenant_id = %s)
  AND (%s::bigint IS NULL OR versioned.binding_sequence >= %s)
  AND (%s::bigint IS NULL OR versioned.binding_sequence <= %s)
"""


def main() -> int:
    args = _arguments()
    receipt: dict[str, Any]
    try:
        with psycopg.connect(args.database_url) as connection:
            receipt = maintain_postings(
                connection,
                apply=args.apply,
                tenant=args.tenant,
                from_binding_sequence=args.from_binding_sequence,
                through_binding_sequence=args.through_binding_sequence,
            )
    except Exception as error:
        receipt = {
            "schema_version": 1,
            "kind": "evidence_object_postings_maintenance",
            "status": "failed",
            "provider_calls": 0,
            "error_type": type(error).__name__,
            "error_message": str(error),
        }
    receipt["created_at"] = datetime.now(UTC).isoformat()
    receipt["receipt_digest"] = _digest(receipt)
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered)
    print(rendered, end="")
    return 0 if receipt["status"] == "passed" else 1


def maintain_postings(
    connection: psycopg.Connection[tuple[object, ...]],
    *,
    apply: bool,
    tenant: str | None = None,
    from_binding_sequence: int | None = None,
    through_binding_sequence: int | None = None,
) -> dict[str, Any]:
    """Build canonical expected rows, fail on drift, and optionally replace derived rows."""

    scoped = (
        tenant is not None
        or from_binding_sequence is not None
        or through_binding_sequence is not None
    )
    if apply and scoped:
        raise ValueError("--apply rebuilds the complete projection; range filters are verify-only")
    if (
        from_binding_sequence is not None
        and through_binding_sequence is not None
        and from_binding_sequence > through_binding_sequence
    ):
        raise ValueError("from binding sequence must not exceed through binding sequence")

    if apply:
        connection.execute(
            """
            LOCK TABLE objects.evidence_binding_decisions IN SHARE MODE;
            LOCK TABLE objects.evidence_binding_objects IN SHARE MODE;
            LOCK TABLE evidence.items IN SHARE MODE;
            LOCK TABLE objects.evidence_object_postings IN ACCESS EXCLUSIVE MODE
            """
        )
    connection.execute(
        """
        CREATE TEMP TABLE expected_evidence_object_postings
        (LIKE objects.evidence_object_postings INCLUDING DEFAULTS INCLUDING CONSTRAINTS)
        ON COMMIT DROP
        """
    )
    parameters = _scope_parameters(tenant, from_binding_sequence, through_binding_sequence)
    connection.execute(
        "INSERT INTO expected_evidence_object_postings " + EXPECTED_POSTINGS,
        parameters,
    )
    expected_digest = _projection_digest(connection, "expected_evidence_object_postings")
    mismatch = _has_mismatch(
        connection,
        tenant=tenant,
        from_binding_sequence=from_binding_sequence,
        through_binding_sequence=through_binding_sequence,
    )
    before_digest = _projection_digest(
        connection,
        "objects.evidence_object_postings",
        tenant=tenant,
        from_binding_sequence=from_binding_sequence,
        through_binding_sequence=through_binding_sequence,
    )

    if not apply:
        connection.rollback()
        return {
            "schema_version": 1,
            "kind": "evidence_object_postings_maintenance",
            "mode": "verify",
            "status": "failed" if mismatch else "passed",
            "provider_calls": 0,
            "scope": _scope(tenant, from_binding_sequence, through_binding_sequence),
            "expected": expected_digest,
            "actual": before_digest,
            "canonical_parity": not mismatch,
        }

    connection.execute("TRUNCATE objects.evidence_object_postings")
    columns = sql.SQL(", ").join(sql.Identifier(item) for item in POSTING_COLUMNS)
    connection.execute(
        sql.SQL(
            "INSERT INTO objects.evidence_object_postings ({}) "
            "SELECT {} FROM expected_evidence_object_postings"
        ).format(columns, columns)
    )
    if _has_mismatch(connection):
        raise RuntimeError("rebuilt postings disagree with the canonical binding ledger")
    after_digest = _projection_digest(connection, "objects.evidence_object_postings")
    if after_digest != expected_digest:
        raise RuntimeError("rebuilt posting digest disagrees with verified expected rows")
    connection.commit()
    return {
        "schema_version": 1,
        "kind": "evidence_object_postings_maintenance",
        "mode": "rebuild",
        "status": "passed",
        "provider_calls": 0,
        "scope": _scope(None, None, None),
        "before": before_digest,
        "after": after_digest,
        "canonical_parity_before_rebuild": not mismatch,
        "canonical_parity_after_rebuild": True,
    }


def _has_mismatch(
    connection: psycopg.Connection[tuple[object, ...]],
    *,
    tenant: str | None = None,
    from_binding_sequence: int | None = None,
    through_binding_sequence: int | None = None,
) -> bool:
    columns = ", ".join(POSTING_COLUMNS)
    row = connection.execute(
        f"""
        SELECT EXISTS (
            (SELECT {columns} FROM expected_evidence_object_postings
             EXCEPT ALL
             SELECT {columns} FROM objects.evidence_object_postings
             WHERE (%s::text IS NULL OR tenant_id = %s)
               AND (%s::bigint IS NULL OR valid_from_binding_sequence >= %s)
               AND (%s::bigint IS NULL OR valid_from_binding_sequence <= %s))
            UNION ALL
            (SELECT {columns} FROM objects.evidence_object_postings
             WHERE (%s::text IS NULL OR tenant_id = %s)
               AND (%s::bigint IS NULL OR valid_from_binding_sequence >= %s)
               AND (%s::bigint IS NULL OR valid_from_binding_sequence <= %s)
             EXCEPT ALL
             SELECT {columns} FROM expected_evidence_object_postings)
            LIMIT 1
        )
        """,
        _scope_parameters(tenant, from_binding_sequence, through_binding_sequence) * 2,
    ).fetchone()
    assert row is not None
    return bool(row[0])


def _projection_digest(
    connection: psycopg.Connection[tuple[object, ...]],
    relation: str,
    *,
    tenant: str | None = None,
    from_binding_sequence: int | None = None,
    through_binding_sequence: int | None = None,
) -> list[dict[str, Any]]:
    relation_sql = sql.SQL(".").join(sql.Identifier(part) for part in relation.split("."))
    rows = connection.execute(
        sql.SQL(
            """
            SELECT tenant_id,
                   count(*) AS row_count,
                   min(valid_from_binding_sequence) AS first_binding_sequence,
                   max(valid_from_binding_sequence) AS last_binding_sequence,
                   sum((('x' || substr(md5(
                       concat_ws(E'\\x1f', tenant_id, object_id, evidence_id,
                                 evidence_sequence::text, mention_start::text, mention_end::text,
                                 binding_id, valid_from_binding_sequence::text,
                                 coalesce(valid_until_binding_sequence::text, 'open'))
                   ), 1, 16))::bit(64)::bigint)::numeric)::text AS row_digest
            FROM {}
            WHERE (%s::text IS NULL OR tenant_id = %s)
              AND (%s::bigint IS NULL OR valid_from_binding_sequence >= %s)
              AND (%s::bigint IS NULL OR valid_from_binding_sequence <= %s)
            GROUP BY tenant_id
            ORDER BY tenant_id
            """
        ).format(relation_sql),
        _scope_parameters(tenant, from_binding_sequence, through_binding_sequence),
    ).fetchall()
    return [
        {
            "tenant_id": str(row[0]),
            "row_count": cast(int, row[1]),
            "first_binding_sequence": cast(int | None, row[2]),
            "last_binding_sequence": cast(int | None, row[3]),
            "row_digest": str(row[4]),
        }
        for row in rows
    ]


def _scope_parameters(
    tenant: str | None,
    from_binding_sequence: int | None,
    through_binding_sequence: int | None,
) -> tuple[object, ...]:
    return (
        tenant,
        tenant,
        from_binding_sequence,
        from_binding_sequence,
        through_binding_sequence,
        through_binding_sequence,
    )


def _scope(
    tenant: str | None,
    from_binding_sequence: int | None,
    through_binding_sequence: int | None,
) -> dict[str, Any]:
    return {
        "tenant": tenant,
        "from_binding_sequence": from_binding_sequence,
        "through_binding_sequence": through_binding_sequence,
    }


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--tenant")
    parser.add_argument("--from-binding-sequence", type=int)
    parser.add_argument("--through-binding-sequence", type=int)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def _digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(payload).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
