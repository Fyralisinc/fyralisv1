"""Owned local service fixture; never restart or write an existing service."""

from __future__ import annotations

import json
import socket
import subprocess
import time
import uuid
from pathlib import Path


def _docker(*args):
    return subprocess.check_output(["docker", *args], stderr=subprocess.STDOUT).decode().strip()


class ManagedTransportServices:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(mode=0o700)
        self.nonce = uuid.uuid4().hex[:12]
        self.names = {
            key: f"fyralis-managed-proof-{self.nonce}-{key}" for key in ("pg", "s3", "kafka")
        }
        self.ids = {}
        self.pins = {}
        self.ports = {}
        for key in self.names:
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                self.ports[key] = listener.getsockname()[1]
        self.admin_url = f"postgresql://postgres@127.0.0.1:{self.ports['pg']}/postgres"
        self.endpoint = f"http://127.0.0.1:{self.ports['s3']}"
        self.broker = f"127.0.0.1:{self.ports['kafka']}"
        self.access = "synthetic-proof-access"
        self.secret = "synthetic-proof-secret-" + self.nonce

    def save(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value, indent=2, default=str) + "\n")
        path.chmod(0o600)

    def inspect(self):
        result = {}
        for key, identifier in self.ids.items():
            d = json.loads(_docker("inspect", identifier))[0]
            assert d["Id"] == identifier and d["Name"] == "/" + self.names[key]
            assert d["Config"]["Labels"]["fyralis.owned-proof"] == self.nonce
            result[key] = {
                "id": identifier,
                "image": d["Image"],
                "mounts": sorted(d["Mounts"], key=lambda m: m["Destination"]),
                "running": d["State"]["Running"],
                "started_at": d["State"]["StartedAt"],
                "memory": d["HostConfig"]["Memory"],
                "nano_cpus": d["HostConfig"]["NanoCpus"],
            }
        return result

    def start(self):
        sources = {
            "pg": "fyralis-github-reconnect-proof",
            "s3": "fyralis-v1-ingestion-local-s3-1",
            "kafka": "fyralis-v1-ingestion-local-kafka-1",
        }
        for key, source in sources.items():
            self.pins[key] = json.loads(_docker("inspect", source))[0]["Image"]
        kafka_port = self.ports["kafka"]
        settings = {
            "pg": ("256m", 5432, ["POSTGRES_HOST_AUTH_METHOD=trust"], []),
            "s3": (
                "512m",
                9000,
                [
                    f"RUSTFS_ACCESS_KEY={self.access}",
                    f"RUSTFS_SECRET_KEY={self.secret}",
                    "RUSTFS_CONSOLE_ENABLE=false",
                ],
                ["/data"],
            ),
            "kafka": (
                "512m",
                9092,
                [
                    "KAFKA_NODE_ID=1",
                    "KAFKA_PROCESS_ROLES=broker,controller",
                    "KAFKA_LISTENERS=PLAINTEXT://:9092,CONTROLLER://:9093",
                    f"KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://127.0.0.1:{kafka_port}",
                    "KAFKA_CONTROLLER_QUORUM_VOTERS=1@127.0.0.1:9093",
                    "KAFKA_CONTROLLER_LISTENER_NAMES=CONTROLLER",
                    "KAFKA_INTER_BROKER_LISTENER_NAME=PLAINTEXT",
                    "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP=PLAINTEXT:PLAINTEXT,CONTROLLER:PLAINTEXT",
                    "KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1",
                    "KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR=1",
                    "KAFKA_TRANSACTION_STATE_LOG_MIN_ISR=1",
                    "KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS=0",
                    "KAFKA_AUTO_CREATE_TOPICS_ENABLE=false",
                    "KAFKA_HEAP_OPTS=-Xmx256m -Xms128m",
                    "KAFKA_LOG_DIRS=/tmp/kraft-combined-logs",
                ],
                [],
            ),
        }
        for key, (memory, port, env, command) in settings.items():
            args = [
                "run",
                "-d",
                "--name",
                self.names[key],
                "--label",
                "fyralis.owned-proof=" + self.nonce,
                "--cpus",
                "0.5",
                "--memory",
                memory,
                "--memory-swap",
                memory,
                "-p",
                f"127.0.0.1:{self.ports[key]}:{port}",
            ]
            for value in env:
                args.extend(("-e", value))
            self.ids[key] = _docker(*args, self.pins[key], *command)
        self.wait_ready()
        self.save("services-created.json", self.inspect())

    def wait_ready(self):
        import boto3
        import psycopg
        from botocore.config import Config
        from confluent_kafka.admin import AdminClient

        deadline = time.monotonic() + 90
        last = None
        while time.monotonic() < deadline:
            try:
                with psycopg.connect(self.admin_url, connect_timeout=2) as c:
                    assert c.execute("SELECT 1").fetchone() == (1,)
                sdk = boto3.client(
                    "s3",
                    endpoint_url=self.endpoint,
                    region_name="us-east-1",
                    aws_access_key_id=self.access,
                    aws_secret_access_key=self.secret,
                    config=Config(connect_timeout=1, read_timeout=1, retries={"max_attempts": 0}),
                )
                sdk.list_buckets()
                sdk.close()
                assert (
                    AdminClient({"bootstrap.servers": self.broker})
                    .list_topics(timeout=2)
                    .cluster_id
                )
                return
            except Exception as error:
                last = type(error).__name__
                time.sleep(0.3)
        raise AssertionError(f"Owned services not ready: {last}")

    def restart(self):
        before = self.inspect()
        assert all(v["running"] for v in before.values())
        started = time.monotonic()
        _docker("stop", "--time", "20", *self.ids.values())
        stopped = self.inspect()
        assert all(not v["running"] for v in stopped.values())
        for port in self.ports.values():
            with socket.socket() as client:
                client.settimeout(1)
                assert client.connect_ex(("127.0.0.1", port)) != 0
        _docker("start", *self.ids.values())
        self.wait_ready()
        after = self.inspect()
        for key in before:
            assert after[key]["running"] and after[key]["started_at"] != before[key]["started_at"]
            assert {k: v for k, v in before[key].items() if k not in {"started_at", "running"}} == {
                k: v for k, v in after[key].items() if k not in {"started_at", "running"}
            }
        self.save(
            "service-restart.json",
            {
                "before": before,
                "stopped": stopped,
                "after": after,
                "elapsed_seconds": time.monotonic() - started,
                "scope": "quiesced owned shared services; not live production RTO",
            },
        )

    def finish(self, *, success):
        for key, identifier in self.ids.items():
            self.inspect()  # Recheck exact owned identities before every mutation.
            (self.root / f"{key}-service.log").write_text(_docker("logs", identifier))
        self.save("services-final.json", self.inspect())
        if self.ids:
            _docker("stop", "--time", "20", *self.ids.values())
        if success:
            for identifier in self.ids.values():
                _docker("rm", "-v", identifier)
            remaining = _docker("ps", "-aq", "--filter", "label=fyralis.owned-proof=" + self.nonce)
            assert not remaining
        self.save(
            "service-cleanup.json",
            {
                "success": success,
                "owned_containers_absent": success,
                "failed_fixture_preserved_stopped": not success,
                "ids": self.ids,
            },
        )
