#!/usr/bin/env python3
"""Run the independent five-batch Learning consumer against an existing migrated database.

Use the same tenant, principal ID, compartments and policy version as Assimilation. Launch this
process alongside ingestion. Without --watch, check/run once. No implicit final-tail flush.
"""

import argparse
import json
import os
import time

import psycopg

from fyralis.app import compose_runtime
from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--principal", required=True)
    parser.add_argument("--compartment", action="append", default=[])
    parser.add_argument("--policy-version", type=int, default=1)
    parser.add_argument("--fallback-owner-object-id")
    parser.add_argument("--authorize-live", action="store_true", required=True)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=240)
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    database_url = os.environ.get("FYRALIS_DATABASE_URL")
    if not database_url:
        parser.error("Set FYRALIS_DATABASE_URL to the existing migrated database")
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    app = compose_runtime(
        lambda: psycopg.connect(database_url), provider, scientific_learning_model=provider
    )
    assert app.learning_worker is not None
    principal = PrincipalContext(
        tenant_id=TenantId(args.tenant),
        principal_id=PrincipalId(args.principal),
        compartments=frozenset(args.compartment),
        policy_version=args.policy_version,
    )
    while True:
        result = app.learning_worker.run_once(
            principal,
            fallback_owner_object_id=(
                ObjectId(args.fallback_owner_object_id) if args.fallback_owner_object_id else None
            ),
        )
        if not args.watch or result["status"] not in {"busy", "not_due"}:
            print(json.dumps(result, default=str), flush=True)
        if not args.watch:
            return 1 if result["status"] == "failed" else 0
        time.sleep(5)


if __name__ == "__main__":
    raise SystemExit(main())
