"""Restart only the named local GitHub workloads and verify durable replay on their live stores."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.client
import json
import os
import ssl
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any, cast

import psycopg
from confluent_kafka import Consumer, Producer, TopicPartition
from confluent_kafka.admin import AdminClient

from fyralis.connectors.runtime import RawCaptureMessageV3, S3RawObjectStore, S3RawObjectStoreConfig
from scripts.local_kafka_restore_state import committed

ROOT = Path("/home/sarthak/.local/share/fyralis-qualification")
K = [str(ROOT / "bin/kubectl"), "--kubeconfig", str(ROOT / "kubeconfig"), "-n", "fyralis-github"]
ROLES = ("poll", "raw", "evidence", "webhook")
RAW = "fyralis.v1.raw.github"
NORMALIZED = "fyralis.v1.normalized.github"
CONTROL = "fyralis.v1.control.github"


def kubectl(*args: str) -> bytes:
    return subprocess.check_output([*K, *args])


def wait(check: Any, description: str) -> Any:
    deadline = time.monotonic() + 180
    while True:
        result = check()
        if result:
            return result
        if time.monotonic() >= deadline:
            raise TimeoutError(description)
        time.sleep(1)


def pods(role: str) -> list[dict[str, Any]]:
    return cast(
        list[dict[str, Any]],
        json.loads(kubectl("get", "pods", "-l", "app=github-" + role, "-o", "json"))["items"],
    )


def ready_pod(role: str) -> dict[str, Any] | None:
    found = pods(role)
    if len(found) != 1 or found[0]["metadata"].get("deletionTimestamp"):
        return None
    pod = found[0]
    return (
        pod
        if any(
            c["type"] == "Ready" and c["status"] == "True"
            for c in pod["status"].get("conditions", [])
        )
        else None
    )


def snapshot() -> dict[str, Any]:
    with psycopg.connect("postgresql://postgres@127.0.0.1:55439/fyralis_github_local") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")

        def count(query: str) -> int:
            row = db.execute(query).fetchone()
            assert row is not None
            return int(row[0])

        result = {
            "states": db.execute(
                "SELECT installation_generation,snapshot->>'state' "
                "FROM connector_runtime.source_connection_snapshots "
                "ORDER BY installation_generation"
            ).fetchall(),
            "backfill": db.execute(
                "SELECT installation_generation,resource_id,range_start,range_end,cursor_value,"
                "cursor_version,cycle_complete FROM connector_runtime.ingestion_resources "
                "WHERE lane='backfill' ORDER BY installation_generation,resource_id"
            ).fetchall(),
            "predecessor_captures": count(
                "SELECT count(*) FROM connector_runtime.raw_capture_attempts "
                "WHERE installation_generation=1"
            ),
            "canonical": {
                name: count("SELECT count(*) FROM " + table)
                for name, table in (
                    ("items", "evidence.items"),
                    ("appends", "evidence.append_receipts"),
                )
            },
            "normalized_receipts": count(
                "SELECT count(*) FROM ingestion.normalized_delivery_receipts"
            ),
            "controls": count(
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts "
                "WHERE outcome='CONTROL_COMPLETE'"
            ),
            "quarantined": count(
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts "
                "WHERE outcome='QUARANTINED'"
            ),
        }
    return cast(dict[str, Any], json.loads(json.dumps(result, default=str)))


def completed_captures_since(started_at: str) -> int:
    with psycopg.connect("postgresql://postgres@127.0.0.1:55439/fyralis_github_local") as db:
        row = db.execute(
            "SELECT count(*) FROM connector_runtime.raw_capture_attempts "
            "WHERE installation_generation=2 AND status='complete' AND created_at >= %s",
            (started_at,),
        ).fetchone()
        assert row is not None
        return int(row[0])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-directory", type=Path, required=True)
    args = parser.parse_args()
    run = args.run_directory.resolve()
    assert run.parent == ROOT and run.name.startswith("managed-roles-")
    os.umask(0o077)
    cutover = json.loads((run / "baseline.json").read_text())
    baseline = snapshot()
    for key in ("states", "backfill", "predecessor_captures", "canonical"):
        assert baseline[key] == cutover[key], key
    assert baseline["states"] == [[1, "disconnected"], [2, "healthy"]]
    assert not json.loads(
        kubectl("get", "pods", "--field-selector=metadata.name=ingestion", "-o", "json")
    )["items"]
    initial = {role: wait(lambda role=role: ready_pod(role), role) for role in ROLES}
    (run / "initial-managed-pods.json").write_text(json.dumps(initial, indent=2) + "\n")
    restarts = {}
    # Kill the runtime's exact task from the ancestor namespace. No exec-launched worker exists.
    for role, pod in initial.items():
        status = pod["status"]["containerStatuses"][0]
        container_id = status["containerID"].removeprefix("containerd://")
        assert len(container_id) == 64 and all(c in "0123456789abcdef" for c in container_id)
        subprocess.run(
            [
                "docker",
                "exec",
                "fyralis-github-control-plane",
                "ctr",
                "--namespace",
                "k8s.io",
                "tasks",
                "kill",
                "--signal",
                "SIGKILL",
                container_id,
            ],
            check=True,
        )

        def recovered(role: str = role, pod: Any = pod, status: Any = status) -> Any:
            current = ready_pod(role)
            if (
                current
                and current["metadata"]["uid"] == pod["metadata"]["uid"]
                and (
                    current["status"]["containerStatuses"][0]["restartCount"]
                    > status["restartCount"]
                )
            ):
                return current
            return None

        current = wait(recovered, role + " container restart")
        restarts[role] = {
            "same_pod_uid": True,
            "restart_count": current["status"]["containerStatuses"][0]["restartCount"],
            "last_exit_code": current["status"]["containerStatuses"][0]["lastState"]["terminated"][
                "exitCode"
            ],
        }
        (run / "container-restarts.json").write_text(json.dumps(restarts, indent=2) + "\n")
        print(role + " container recovered", flush=True)

    # Keep a durable backlog while consumers are absent; polling remains under its reviewed budget.
    kubectl("scale", "deployment/github-raw", "deployment/github-evidence", "--replicas=0")
    try:
        wait(lambda: not pods("raw") and not pods("evidence"), "consumer shutdown")
        secret = json.loads(kubectl("get", "secret", "transport-runtime", "-o", "json"))
        env = {k: base64.b64decode(v).decode() for k, v in secret["data"].items()}
        for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
            if key in env:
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
        archive = ROOT / "recovery-20261114/transports-f9634eea2613"
        receipt = json.loads((archive / "receipt.json").read_text())
        content = (archive / "broker.jsonl").read_bytes()
        assert hashlib.sha256(content).hexdigest() == receipt["records_archive_sha256"]
        records = [json.loads(line) for line in content.splitlines()]
        work, event = None, None
        try:
            for record in reversed(records):
                if record["topic"] != RAW:
                    continue
                message = RawCaptureMessageV3.model_validate_json(
                    base64.b64decode(record["body"]), strict=True
                )
                if message.installation_generation != 2:
                    continue
                if (
                    not work
                    and message.ingress_kind == "github_poll"
                    and message.resource_kind.endswith("work_items")
                ) or (not event and message.ingress_kind == "github_webhook_wakeup"):
                    value = json.loads(
                        objects.read_verified(
                            message.object_key, expected_digest=message.object_content_digest
                        )
                    )
                    if isinstance(value, list) and value:
                        work = record
                    elif isinstance(value, dict) and value.get("event_name") == "issues":
                        event = value
                if work and event:
                    break
        finally:
            objects.close()
        assert work and event, "archive must contain non-empty work and a native webhook wakeup"
        admin = AdminClient({"bootstrap.servers": "127.0.0.1:19092"})
        metadata = admin.list_topics(timeout=15)
        partitions = [
            (t, p) for t in (RAW, NORMALIZED, CONTROL) for p in metadata.topics[t].partitions
        ]
        group = env.get("FYRALIS_RAW_NORMALIZER_CONSUMER_GROUP", "fyralis-source-normalizer-v1")
        before = committed(admin, group, partitions=partitions)
        producer = Producer({"bootstrap.servers": "127.0.0.1:19092", "enable.idempotence": True})
        appended: list[tuple[str, int, int]] = []

        def acknowledged(error: Any, message: Any) -> None:
            assert error is None
            appended.append((message.topic(), message.partition(), message.offset()))

        for _ in range(3):
            producer.produce(
                RAW,
                partition=work["partition"],
                key=base64.b64decode(work["key"]),
                value=base64.b64decode(work["body"]),
                on_delivery=acknowledged,
            )
        assert producer.flush(30) == 0 and len(appended) == 3
        assert committed(admin, group, partitions=partitions) == before
        webhook_secret = base64.b64decode(
            json.loads(kubectl("get", "secret", "github-app", "-o", "json"))["data"][
                "webhook-secret"
            ]
        )
        body = base64.b64decode(event["body_base64"])
        signature = "sha256=" + hmac.new(webhook_secret, body, hashlib.sha256).hexdigest()
        event_name = event["event_name"]

        def send_signed_webhook() -> int:
            connection = http.client.HTTPSConnection(
                "127.0.0.1",
                18443,
                context=ssl.create_default_context(cafile=str(ROOT / "tls/tls.crt")),
                timeout=30,
            )
            headers = {
                "Content-Type": "application/json",
                "X-GitHub-Event": event_name,
                "X-GitHub-Delivery": str(uuid.uuid4()),
                "X-Hub-Signature-256": signature,
            }
            try:
                connection.request("POST", "/webhooks/github", body=body, headers=headers)
                response = connection.getresponse()
                response.read()
                return response.status
            finally:
                connection.close()

        assert send_signed_webhook() == 204
        print("three raw replays and signed local webhook durably queued", flush=True)
    finally:
        kubectl("scale", "deployment/github-raw", "deployment/github-evidence", "--replicas=1")
    for role in ("raw", "evidence"):
        wait(lambda role=role: ready_pod(role), role + " resumed")
    audit = Consumer(
        {
            "bootstrap.servers": "127.0.0.1:19092",
            "group.id": "managed-replay-audit",
            "enable.auto.commit": False,
        }
    )
    try:

        def drained() -> bool:
            for name, topics in (
                (group, (RAW,)),
                ("github-local-canonical-v1", (NORMALIZED, CONTROL)),
            ):
                positions = committed(admin, name, partitions=partitions)
                for topic, partition in partitions:
                    if (
                        topic in topics
                        and positions.get((topic, partition), 0)
                        != audit.get_watermark_offsets(TopicPartition(topic, partition), timeout=5)[
                            1
                        ]
                    ):
                        return False
            return True

        wait(drained, "managed replay drainage")
    finally:
        audit.close()
    after_replay = snapshot()
    (run / "after-replay.json").write_text(json.dumps(after_replay, indent=2) + "\n")
    assert after_replay["canonical"] == baseline["canonical"]
    assert after_replay["normalized_receipts"] > baseline["normalized_receipts"]
    assert after_replay["controls"] > baseline["controls"]
    assert after_replay["quarantined"] == baseline["quarantined"]
    before_pods = {role: wait(lambda role=role: ready_pod(role), role) for role in ROLES}
    before_replacement = {role: pod["metadata"]["uid"] for role, pod in before_pods.items()}
    # Retain API exit status until inspected; the kubelet still terminates the containers.
    # Without this test-only finalizer, pod/container GC can race the shutdown audit.
    retained = []
    graceful_exits = {}
    marker = "fyralis.local/qualification"
    try:
        for old_pod in before_pods.values():
            name = old_pod["metadata"]["name"]
            previous = old_pod["metadata"].get("finalizers", [])
            assert marker not in previous
            kubectl(
                "patch",
                "pod",
                name,
                "--type=merge",
                "-p",
                json.dumps({"metadata": {"finalizers": [*previous, marker]}}),
            )
            retained.append(name)
        kubectl("delete", "pods", "-l", "fyralis-local-ingestion=true", "--wait=false")
        for role, old_pod in before_pods.items():

            def terminated(old_pod: Any = old_pod) -> Any:
                current = json.loads(
                    kubectl("get", "pod", old_pod["metadata"]["name"], "-o", "json")
                )
                statuses = current["status"].get("containerStatuses", []) + current["status"].get(
                    "initContainerStatuses", []
                )
                if len(statuses) == 2 and all("terminated" in c["state"] for c in statuses):
                    return statuses
                return None

            statuses = wait(terminated, role + " graceful termination")
            exits = {}
            for status in statuses:
                result = status["state"]["terminated"]
                assert result["exitCode"] == 0, (role, status["name"], result["exitCode"])
                exits[status["name"]] = {
                    "exit_code": result["exitCode"],
                    "finished_at": result["finishedAt"],
                }
            assert exits["kafka-proxy"]["finished_at"] >= exits["role"]["finished_at"]
            graceful_exits[role] = exits
        (run / "graceful-exits.json").write_text(json.dumps(graceful_exits, indent=2) + "\n")
    finally:
        for name in retained:
            current = json.loads(kubectl("get", "pod", name, "-o", "json"))
            remaining = [v for v in current["metadata"].get("finalizers", []) if v != marker]
            kubectl(
                "patch",
                "pod",
                name,
                "--type=merge",
                "-p",
                json.dumps({"metadata": {"finalizers": remaining}}),
            )
    replacements = {}
    for role in ROLES:

        def replacement(role: str = role) -> Any:
            current = ready_pod(role)
            if current and current["metadata"]["uid"] != before_replacement[role]:
                return current
            return None

        pod = wait(replacement, role + " pod replacement")
        replacements[role] = {"new_pod_uid": pod["metadata"]["uid"], "automatically_ready": True}
    assert send_signed_webhook() == 204
    wait(lambda: snapshot()["controls"] > after_replay["controls"], "post-replacement webhook")
    poll_pod = wait(lambda: ready_pod("poll"), "replacement poll pod")
    new_captures = wait(
        lambda: completed_captures_since(poll_pod["metadata"]["creationTimestamp"]),
        "provider acquisition after pod replacement",
    )
    final = snapshot()
    for key in ("states", "backfill", "predecessor_captures", "canonical", "quarantined"):
        assert final[key] == baseline[key], key
    report = {
        "scope": "local_managed_workloads_with_live_provider_data_and_local_signed_replay",
        "container_restarts": restarts,
        "pod_replacements": replacements,
        "graceful_pod_exit_metadata": graceful_exits,
        "acknowledged_raw_replays": appended,
        "webhook_http_status": 204,
        "post_replacement_webhook_http_status": 204,
        "provider_poll_captures_after_replacement": new_captures,
        "baseline": baseline,
        "after_replay": after_replay,
        "final": final,
        "old_exec_pod_removed": True,
        "backfill_checkpoints_unchanged": True,
        "production_ha_qualified": False,
        "fresh_provider_webhook_qualified": False,
        "think_enabled": False,
    }
    (run / "receipt.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
