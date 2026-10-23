#!/usr/bin/env python3
"""Prepare authorized question/answer vectors outside the interactive request path."""

import argparse
import json
from pathlib import Path

import psycopg

from fyralis.answering.question_index import QuestionIndex
from fyralis.foundation import PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.providers.embedding_receipts import EmbeddingReceipts
from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import PostgresObjectLocalStateStore


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--principal", required=True)
    parser.add_argument("--compartment", action="append", default=[])
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--authorize-embeddings", action="store_true")
    args = parser.parse_args()
    if not args.authorize_embeddings:
        parser.error("Explicit --authorize-embeddings is required")

    def connect():
        return psycopg.connect(dbname=args.database, options="-c statement_timeout=30000")

    principal = PrincipalContext(
        tenant_id=TenantId(args.tenant),
        principal_id=PrincipalId(args.principal),
        compartments=frozenset(args.compartment),
        policy_version=1,
    )
    transport = EmbeddingReceipts(OpenAIEmbeddingTransport(), args.receipts)
    snapshot = PostgresRetrieval(connect).freeze_snapshot(
        principal.tenant_id, principal, RunId("ask-question-index-preparation")
    )
    result = QuestionIndex(connect, transport).prepare(
        principal.tenant_id, principal, snapshot, PostgresObjectLocalStateStore(connect)
    )
    (args.receipts / "preparation.json").write_text(
        json.dumps({"snapshot": snapshot.model_dump(mode="json"), **result}, indent=2) + "\n"
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
