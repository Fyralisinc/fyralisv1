"""Add missing canonical author keys to existing exact native actor identities.

Run on an idle target before freezing a new Think snapshot. Existing receipts,
native keys and Person identities are preserved; registry versions advance.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext, PrincipalId, SourceInstanceId, TenantId
from fyralis.objects import (
    AddSourceReferenceRequest,
    ObjectKind,
    ObjectRegistry,
    SourceReferenceInput,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--database-url-env", default="FYRALIS_DATABASE_URL")
    args = parser.parse_args()
    if not args.output.is_absolute() or args.output.resolve().is_relative_to(
        Path(__file__).resolve().parents[1]
    ):
        raise ValueError("repair receipts require an absolute path outside the repository")
    if args.output.exists():
        raise ValueError("preserve the existing receipt; choose a new output path")
    dsn = os.environ[args.database_url_env]

    def connect() -> Connection[Any]:
        return psycopg.connect(dsn)

    tenant = TenantId(args.tenant)
    principal = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("source-trial-live-think"), policy_version=1
    )
    registry = ObjectRegistry(connect, EvidenceLedger(connect))
    with connect() as connection:
        rows = connection.execute(
            "SELECT source_instance_id,reference_namespace,reference_value "
            "FROM objects.object_source_refs WHERE tenant_id=%s AND "
            "reference_namespace IN ('slack.user.id','notion.user.id','jira.user.id',"
            "'fireflies.user.id') ORDER BY source_instance_id,reference_namespace,reference_value",
            (str(tenant),),
        ).fetchall()
        before_row = connection.execute(
            "SELECT count(*) FROM objects.objects WHERE tenant_id=%s AND object_kind='person'",
            (str(tenant),),
        ).fetchone()
        assert before_row is not None
        people_before = before_row[0]
    added = existing = unavailable = 0
    for source, namespace, value in rows:
        native = SourceReferenceInput(
            source_instance_id=SourceInstanceId(source), namespace=namespace, value=value
        )
        actor = registry.resolve_source_reference(tenant, native, principal)
        if actor is None or actor.kind != ObjectKind.PERSON:
            unavailable += 1
            continue
        canonical = SourceReferenceInput(
            source_instance_id=native.source_instance_id,
            namespace="author",
            value=f"{namespace.removesuffix('.user.id')}:user:{value}",
        )
        current = registry.resolve_source_reference(tenant, canonical, principal)
        if current is not None:
            if current.object_id != actor.object_id:
                raise ValueError("canonical author reference points to a different Person")
            existing += 1
            continue
        key = hashlib.sha256(
            json.dumps([str(tenant), source, namespace, value]).encode()
        ).hexdigest()
        registry.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=tenant, object_id=actor.object_id, source_reference=canonical
            ),
            f"repair-native-author-v1:{key}",
        )
        added += 1
    with connect() as connection:
        after_row = connection.execute(
            "SELECT count(*) FROM objects.objects WHERE tenant_id=%s AND object_kind='person'",
            (str(tenant),),
        ).fetchone()
        assert after_row is not None
        people_after = after_row[0]
    assert people_before == people_after
    receipt = {
        "schema_version": "native-author-reference-repair-v1",
        "tenant_id": str(tenant),
        "native_references": len(rows),
        "canonical_added": added,
        "canonical_existing": existing,
        "unavailable_native_people": unavailable,
        "people_before": people_before,
        "people_after": people_after,
        "object_registry_version": registry.object_registry_version(tenant),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as receipt_file:
        receipt_file.write(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
