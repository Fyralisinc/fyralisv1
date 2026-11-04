"""Read original identity support before treating a missing registry link as a pilot failure.

This is an operator inspection tool, not a semantic verifier or identity writer. Receipt files
come from trusted native custody. Explicit Principal, current visibility and frozen source checks
remain mandatory. A matching original is for human review, never automatic merge authority.
"""

import argparse
import hashlib
import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection, sql
from psycopg.rows import dict_row

from fyralis.answering import QuestionReleaseReceipt
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.semantic_loop.investigations import _support_visible


def inspect_support(
    connect: Callable[[], Connection[Any]],
    receipt: QuestionReleaseReceipt,
    principal: PrincipalContext,
    terms: tuple[str, ...],
    *,
    limit: int = 8,
) -> dict[str, Any]:
    if principal != receipt.request.principal:
        raise PermissionError("Review must preserve the saved Question Principal")
    if not terms or any(not term.strip() for term in terms) or not 1 <= limit <= 64:
        raise ValueError("Provide nonempty literal terms and a source limit between 1 and 64")
    contexts = receipt.inputs.contexts
    if not contexts or any(c.snapshot != contexts[0].snapshot for c in contexts):
        raise ValueError("Review requires the Question's exact common input snapshot")
    snapshot = contexts[0].snapshot
    identifiers = receipt.evidence_ids
    visible = EvidenceLedger(connect).visible_ids(principal.tenant_id, identifiers, principal)
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        predicates = sql.SQL(" AND ").join(
            sql.SQL("strpos(lower(content),lower(%s))>0") for _ in terms
        )
        cursor.execute(
            sql.SQL(
                "SELECT evidence_id,content,source_locator,source_created_at "
                "FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s::text[]) "
                "AND evidence_sequence<=%s AND ({}) ORDER BY evidence_sequence,evidence_id "
                "LIMIT %s"
            ).format(predicates),
            (
                str(principal.tenant_id),
                sorted(visible),
                snapshot.evidence_cutoff_sequence,
                *terms,
                limit + 1,
            ),
        )
        candidates = cursor.fetchall()
        selected = candidates[:limit]
        if selected and not _support_visible(
            cursor,
            principal.tenant_id,
            principal,
            tuple(EvidenceId(row["evidence_id"]) for row in selected),
            snapshot,
        ):
            raise PermissionError("Matched source access changed or was absent at the snapshot")
    return {
        "status": "originals_available_for_review" if selected else "unresolved",
        "question_run_id": receipt.request.question_run_id,
        "recorded_input_evidence": len(identifiers),
        "currently_visible_input_evidence": len(visible),
        "current_input_coverage_complete": len(visible) == len(identifiers),
        "truncated": len(candidates) > limit,
        "sources": [
            {**row, "content_sha256": hashlib.sha256(row["content"].encode()).hexdigest()}
            for row in selected
        ],
        "review_required": True,
        "identity_mutation": False,
        "instruction": (
            "Judge the relationship from these originals. No match, missing registry link, "
            "partial input coverage or truncation does not prove a claim false. "
            "Source support and authorization to consolidate Objects are separate checks."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--principal", type=Path, required=True)
    parser.add_argument("--term", action="append", required=True)
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    def connect() -> Connection[Any]:
        return psycopg.connect(
            dbname=args.database,
            options="-c default_transaction_read_only=on -c timezone=UTC "
            "-c statement_timeout=30000 -c lock_timeout=2000",
        )

    raw = args.receipt.read_bytes()
    result = inspect_support(
        connect,
        QuestionReleaseReceipt.model_validate_json(raw),
        PrincipalContext.model_validate_json(args.principal.read_bytes()),
        tuple(args.term),
        limit=args.limit,
    )
    result["receipt_sha256"] = hashlib.sha256(raw).hexdigest()
    with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(result, out, indent=2, default=str)
        out.write("\n")
    print(f"{result['status']}: {len(result['sources'])} original(s); human review required")


if __name__ == "__main__":
    main()
