"""Restore only the local qualification App webhook URL and prove provider-native redelivery."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import jwt
import psycopg
from confluent_kafka import Consumer, TopicPartition

from fyralis.connectors.github import GitHubInstallationAuthorityV1
from fyralis.connectors.runtime import (
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from scripts.qualify_local_github_managed_roles import ROOT, kubectl, ready_pod, snapshot, wait

RAW = "fyralis.v1.raw.github"
CONTROL = "fyralis.v1.control.github"
MARKER = "FYRALIS-G2-LIVE-20261114-A7D3"


def validate_public_origin(origin: str) -> None:
    hostname = urlsplit(origin).hostname or ""
    if (
        origin != f"https://{hostname}"
        or len(hostname) > 253
        or "." not in hostname
        or not re.fullmatch(r"[a-z][a-z0-9-]*", hostname.rsplit(".", 1)[-1])
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", p)
            for p in hostname.split(".")
        )
    ):
        raise ValueError("provide an exact public HTTPS origin without credentials, port or path")


def provider(origin: str) -> dict[str, Any]:
    """Runs inside the managed webhook pod; private key and JWT never leave the pod."""
    root = Path("/var/run/secrets/fyralis/github")
    registration = json.loads((root / "registration.json").read_bytes())
    with psycopg.connect(os.environ["FYRALIS_DATABASE_URL"]) as db:
        row = db.execute(
            "SELECT authority_payload FROM connector_runtime.github_installation_authorities "
            "WHERE connector_installation_id=%s AND installation_generation=%s",
            (registration["connector_installation_id"], registration["installation_generation"]),
        ).fetchone()
        assert row is not None
        authority = GitHubInstallationAuthorityV1.model_validate_json(
            json.dumps(row[0]), strict=True
        )
        state = db.execute(
            "SELECT snapshot->>'state' FROM connector_runtime.source_connection_snapshots "
            "WHERE connector_installation_id=%s AND installation_generation=%s",
            (authority.connector_installation_id, authority.installation_generation),
        ).fetchone()
        assert state == ("healthy",) and authority.enabled
    assert authority.github_app_id == registration["github_app_id"]
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "iat": int((now - timedelta(seconds=60)).timestamp()),
            "exp": int((now + timedelta(minutes=8)).timestamp()),
            "iss": str(authority.github_app_id),
        },
        (root / "private-key.pem").read_bytes(),
        algorithm="RS256",
    )

    def request(path: str, method: str = "GET", data: Any = None) -> tuple[int, Any]:
        req = urllib.request.Request(
            "https://api.github.com" + path,
            data=json.dumps(data).encode() if data is not None else None,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": "Bearer " + token,
                "X-GitHub-Api-Version": authority.github_api_version,
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            content = response.read()
            return response.status, json.loads(content) if content else None

    _, app = request("/app")
    assert app["id"] == authority.github_app_id
    _, previous = request("/app/hook/config")
    assert previous["content_type"] == "json" and str(previous["insecure_ssl"]) == "0"
    _, deliveries = request("/app/hook/deliveries?per_page=30")
    selected = next(
        d
        for d in deliveries
        if d["event"] == "issues"
        and d.get("action") == "edited"
        and d["installation_id"] == authority.provider_installation_id
        and d["repository_id"] in authority.allowed_repository_ids
    )
    endpoint = origin + "/webhooks/github"
    _, updated = request("/app/hook/config", "PATCH", {"url": endpoint})
    assert updated["url"] == endpoint
    _, readback = request("/app/hook/config")
    assert readback["url"] == endpoint and readback["content_type"] == previous["content_type"]
    assert readback["insecure_ssl"] == previous["insecure_ssl"]
    triggered_at = datetime.now(UTC).isoformat()
    status, _ = request(f"/app/hook/deliveries/{selected['id']}/attempts", "POST")
    assert status == 202
    delivery = None
    for _ in range(30):
        _, current = request("/app/hook/deliveries?per_page=30")
        matching = [
            d
            for d in current
            if d["guid"] == selected["guid"]
            and d["id"] != selected["id"]
            and d["delivered_at"] >= triggered_at
        ]
        if matching:
            delivery = matching[0]
            break
        time.sleep(2)
    assert delivery is not None, "provider did not finish the single requested redelivery"
    _, detail = request(f"/app/hook/deliveries/{delivery['id']}")
    assert detail["status_code"] == 204 and detail["url"] == endpoint
    header_names = {name.lower() for name in detail["request"]["headers"]}
    assert "x-hub-signature-256" in header_names
    return {
        "app_id": app["id"],
        "app_slug": app["slug"],
        "app_html_url": app["html_url"],
        "app_homepage": app["external_url"],
        "previous_webhook_url": previous["url"],
        "webhook_url": endpoint,
        "webhook_ssl_verification": readback["insecure_ssl"],
        "content_type": readback["content_type"],
        "redelivery_request_status": status,
        "provider_delivery": {
            k: detail[k]
            for k in (
                "id",
                "guid",
                "delivered_at",
                "redelivery",
                "event",
                "action",
                "status_code",
                "url",
            )
        },
        "provider_signature_header_present": True,
        "generation": authority.installation_generation,
        "installation_id": authority.provider_installation_id,
        "repository_ids": authority.allowed_repository_ids,
        "permissions": app["permissions"],
        "events": app["events"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", required=True)
    parser.add_argument("--provider-stage", action="store_true")
    args = parser.parse_args()
    validate_public_origin(args.origin)
    if args.provider_stage:
        print(json.dumps(provider(args.origin)))
        return
    os.umask(0o077)
    run = ROOT / ("public-ingress-" + uuid.uuid4().hex[:12])
    run.mkdir(mode=0o700)
    baseline = snapshot()
    started = datetime.now(UTC).isoformat()
    (run / "baseline.json").write_text(json.dumps(baseline, indent=2) + "\n")
    assert all(ready_pod(role) for role in ("poll", "raw", "evidence", "webhook"))
    with urllib.request.urlopen(args.origin + "/healthz", timeout=30) as health:
        assert health.status == 200
    consumer = Consumer(
        {
            "bootstrap.servers": "127.0.0.1:19092",
            "group.id": "public-ingress-audit",
            "enable.auto.commit": False,
        }
    )
    metadata = consumer.list_topics(timeout=15)
    starts = {
        (t, p): consumer.get_watermark_offsets(TopicPartition(t, p), timeout=5)[1]
        for t in (RAW, CONTROL)
        for p in metadata.topics[t].partitions
    }
    # Execute this exact qualifier source inside the existing managed container, without rebuilding
    # or launching an ingestion owner. Only sanitized metadata is returned.
    from scripts.qualify_local_github_managed_roles import K

    result = subprocess.run(
        [
            *K,
            "exec",
            "-i",
            "deployment/github-webhook",
            "-c",
            "role",
            "--",
            "python",
            "-",
            "--origin",
            args.origin,
            "--provider-stage",
        ],
        input=Path(__file__).read_bytes(),
        stdout=subprocess.PIPE,
        check=True,
    )
    proof = json.loads(result.stdout)
    (run / "provider.json").write_text(json.dumps(proof, indent=2) + "\n")
    env = {
        k: base64.b64decode(v).decode()
        for k, v in json.loads(kubectl("get", "secret", "transport-runtime", "-o", "json"))[
            "data"
        ].items()
    }
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        os.environ[key] = env[key]
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=env["FYRALIS_RAW_S3_BUCKET"],
            endpoint_url="http://127.0.0.1:9000",
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="raw-30d",
        )
    )

    def new_records(topic: str) -> list[Any]:
        records = []
        for (t, partition), offset in starts.items():
            if t != topic:
                continue
            high = consumer.get_watermark_offsets(TopicPartition(t, partition), timeout=5)[1]
            assert high - offset <= 200, "qualification audit exceeds its reviewed bound"
            if offset == high:
                continue
            consumer.assign([TopicPartition(t, partition, offset)])
            for expected in range(offset, high):
                message = consumer.poll(15)
                assert message is not None and not message.error() and message.offset() == expected
                records.append(message)
        return records

    try:
        guid = proof["provider_delivery"]["guid"]

        def completed_control() -> Any:
            for message in new_records(CONTROL):
                control = json.loads(message.value())
                if control.get("delivery_id") != guid:
                    continue
                with psycopg.connect(
                    "postgresql://postgres@127.0.0.1:55439/fyralis_github_local"
                ) as db:
                    row = db.execute(
                        "SELECT outcome FROM ingestion.pipeline_delivery_receipts "
                        "WHERE stream_name=%s AND partition_id=%s AND offset_id=%s "
                        "AND stage='control'",
                        (CONTROL, message.partition(), message.offset()),
                    ).fetchone()
                if row == ("CONTROL_COMPLETE",):
                    return control, message.partition(), message.offset()
            return None

        control, partition, offset = wait(completed_control, "provider control completion")
        native = None
        for record in new_records(RAW):
            message = RawCaptureMessageV3.model_validate_json(record.value(), strict=True)
            if message.capture_id != control["capture_id"]:
                continue
            content = objects.read_verified(
                message.object_key, expected_digest=message.object_content_digest
            )
            envelope = json.loads(content)
            assert envelope["delivery_id"] == guid
            native = {
                "raw_partition": record.partition(),
                "raw_offset": record.offset(),
                "s3_digest_verified": True,
                "capture_id": message.capture_id,
            }
        assert native is not None

        def marker_lineage() -> Any:
            with psycopg.connect(
                "postgresql://postgres@127.0.0.1:55439/fyralis_github_local"
            ) as db:
                return db.execute(
                    "SELECT r.receipt_payload,n.stream_name,n.partition_id,n.offset_id,"
                    "n.normalized_wire_digest,n.outcome "
                    "FROM connector_runtime.raw_capture_attempts r "
                    "JOIN ingestion.normalized_delivery_receipts n ON n.raw_lineage->>'raw_topic'="
                    "r.receipt_payload->'broker_receipt'->>'stream_name' AND "
                    "(n.raw_lineage->>'partition')::int="
                    "(r.receipt_payload->'broker_receipt'->>'partition')::int "
                    "AND (n.raw_lineage->>'offset')::bigint="
                    "(r.receipt_payload->'broker_receipt'->>'offset')::bigint "
                    "JOIN evidence.items e ON e.evidence_id=n.evidence_id "
                    "AND e.tenant_id=n.tenant_id WHERE r.installation_generation=%s "
                    "AND r.status='complete' AND r.created_at >= %s "
                    "AND e.content::text LIKE %s LIMIT 1",
                    (proof["generation"], started, "%" + MARKER + "%"),
                ).fetchone()

        row = wait(marker_lineage, "fresh provider work through canonical delivery")
        receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(row[0]), strict=True)
        assert (
            hashlib.sha256(objects.read(receipt.object_receipt.object_key)).hexdigest()
            == receipt.page_digest
        )
        for t, p, o, digest in [
            (
                receipt.broker_receipt.stream_name,
                receipt.broker_receipt.partition,
                receipt.broker_receipt.offset,
                receipt.raw_message_digest,
            ),
            (row[1], row[2], row[3], row[4]),
        ]:
            consumer.assign([TopicPartition(t, p, o)])
            record = consumer.poll(15)
            assert record is not None and not record.error() and record.offset() == o
            value = record.value()
            assert value is not None and hashlib.sha256(value).hexdigest() == digest
        assert row[5] == "EVIDENCE_STORED_PENDING_GROUNDING"
        final = snapshot()
        for key in ("states", "backfill", "predecessor_captures", "canonical", "quarantined"):
            assert final[key] == baseline[key], key
        report = {
            "scope": "real_provider_redelivery_through_managed_local_roles",
            "origin": args.origin,
            "provider": proof,
            "native_webhook_custody": native,
            "control_partition": partition,
            "control_offset": offset,
            "control_outcome": "CONTROL_COMPLETE",
            "fresh_marker_lineage_digests_verified": True,
            "canonical_outcome": row[5],
            "baseline": baseline,
            "final": final,
            "think_enabled": False,
            "production_stable_ingress_qualified": False,
        }
        (run / "receipt.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({"private_run_directory": str(run), **report}), flush=True)
    finally:
        consumer.close()
        objects.close()


if __name__ == "__main__":
    main()
