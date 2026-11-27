"""Owned private-provider topology shared by semantic and capacity qualification."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
import uuid
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "fyralis-erp-edge:local-proof"


def docker(*args, timeout=30):
    result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise AssertionError(
            "owned ERP Docker operation failed: " + result.stdout[-2000:] + result.stderr[-1200:]
        )
    return result.stdout.strip()


def wait_json(path, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            try:
                return json.loads(path.read_text())
            except ValueError:
                pass
        time.sleep(0.05)
    raise AssertionError("owned ERP proof process did not become ready")


class PrivateErpTopology:
    def __init__(
        self,
        directory,
        postgres_database_url,
        profile,
        executor_specs,
        initial_concurrency=1,
        hold_completions=False,
        observe_completions=False,
    ):
        self.directory = Path(directory)
        self.database = postgres_database_url
        self.profile = profile
        self.specs = executor_specs
        self.initial_concurrency = initial_concurrency
        self.hold = hold_completions
        self.observe_completions = observe_completions
        self.observe_sql_work = os.environ.get("FYRALIS_ERP_SQL_WORK_OBSERVATION") == "1"
        self.prefix = "erp-private-" + uuid.uuid4().hex[:10]
        self.network = self.prefix + "-network"
        self.gateway_network = os.environ["FYRALIS_ERP_DOCKER_GATEWAY_NETWORK"]
        self.provider = self.prefix + "-provider"
        self.central = self.prefix + "-central"
        self.names = []
        self.workers = {}
        self.tls = Path(os.environ["FYRALIS_ERP_TLS_DIRECTORY"])
        self.uid = f"{os.getuid()}:{os.getgid()}"

    def __enter__(self):
        self.selected_image_id = docker("image", "inspect", "--format={{.Id}}", IMAGE).strip()
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.provider_dir = self.directory / "provider"
        self.provider_dir.mkdir()
        self.central_dir = self.directory / "central"
        self.central_dir.mkdir()
        docker("network", "create", "--internal", self.network)
        try:
            (self.provider_dir / "config.json").write_text(
                json.dumps(
                    {
                        "manifest": f"/corpus/{self.profile}.manifest.json",
                        "certificate": "/provider/server.pem",
                        "private_key": "/provider/server.key",
                        "health_receipt": "/state/health.json",
                        "initial_concurrency": self.initial_concurrency,
                    }
                )
            )
            docker(
                "run",
                "-d",
                "--name",
                self.provider,
                "--network",
                self.network,
                "--network-alias",
                "erp-provider.test",
                "--user",
                self.uid,
                "-v",
                f"{self.provider_dir}:/state",
                "-v",
                f"{ROOT / 'tests/connectors/fixtures/erp_synthetic/v1'}:/corpus:ro",
                "-v",
                f"{self.tls / 'server.pem'}:/provider/server.pem:ro",
                "-v",
                f"{self.tls / 'server.key'}:/provider/server.key:ro",
                IMAGE,
                "provider",
                "/state/config.json",
            )
            self.names.append(self.provider)
            assert self.provider_health()["provider_reads"] == 0
            provider_info = json.loads(docker("inspect", self.provider))[0]
            private_ip = provider_info["NetworkSettings"]["Networks"][self.network]["IPAddress"]
            assert set(provider_info["NetworkSettings"]["Networks"]) == {self.network}
            assert not provider_info["HostConfig"]["PortBindings"]
            dbname = conninfo_to_dict(self.database)["dbname"]
            environment = {
                "PYTHONPATH": "/candidate/src:/candidate",
                "AWS_CA_BUNDLE": "/tls/ca.pem",
                "AWS_ACCESS_KEY_ID": os.environ["AWS_ACCESS_KEY_ID"],
                "AWS_SECRET_ACCESS_KEY": os.environ["AWS_SECRET_ACCESS_KEY"],
                "FYRALIS_TEST_ADMIN_DSN": make_conninfo(
                    os.environ["FYRALIS_ERP_DOCKER_DATABASE_DSN"], dbname=dbname
                ),
                "FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS": os.environ[
                    "FYRALIS_ERP_DOCKER_KAFKA_BOOTSTRAP_SERVERS"
                ],
                "FYRALIS_ERP_S3_ENDPOINT": os.environ["FYRALIS_ERP_DOCKER_S3_ENDPOINT"],
                "FYRALIS_ERP_RAW_BUCKET": os.environ["FYRALIS_ERP_RAW_BUCKET"],
                "FYRALIS_ERP_S3_KMS_KEY_ID": os.environ["FYRALIS_ERP_S3_KMS_KEY_ID"],
            }
            self.environment = self.central_dir / "environment"
            self.environment.write_text(
                "\n".join(f"{key}={value}" for key, value in environment.items()) + "\n"
            )
            self.environment.chmod(0o600)
            self.hold_path = self.central_dir / "hold"
            if self.hold:
                self.hold_path.touch()
            (self.central_dir / "config.json").write_text(
                json.dumps(
                    {
                        "profile": self.profile,
                        "executors": self.specs,
                        "private_provider_ip": private_ip,
                        "ready_receipt": "/proof/ready.json",
                        "completion_hold_path": "/proof/hold" if self.hold else None,
                        "sql_work_observation_path": "/proof/sql-work.jsonl"
                        if self.observe_sql_work
                        else None,
                        "completion_observation_path": "/proof/completion-events.jsonl"
                        if self.observe_completions
                        else None,
                    }
                )
            )
            actual = (ROOT / ".venv/bin/python").resolve().parents[1]
            target = Path(os.readlink(ROOT / ".venv/bin/python")).parents[1]
            docker(
                "run",
                "-d",
                "--name",
                self.central,
                "--network",
                self.gateway_network,
                "--network-alias",
                "erp-gateway.test",
                "--add-host",
                f"erp-provider.test:{private_ip}",
                "--user",
                self.uid,
                "--workdir",
                "/candidate",
                "--entrypoint",
                "/candidate/.venv/bin/python",
                "--env-file",
                str(self.environment),
                "-v",
                f"{ROOT}:/candidate:ro",
                "-v",
                f"{actual}:{target}:ro",
                "-v",
                f"{self.tls}:/tls:ro",
                "-v",
                f"{self.central_dir}:/proof",
                IMAGE,
                "/candidate/tests/support/erp_private_gateway_process.py",
                "/proof/config.json",
            )
            self.names.append(self.central)
            try:
                self.ready = wait_json(self.central_dir / "ready.json")
            except AssertionError:
                raise AssertionError(docker("logs", self.central)) from None
            assert (
                self.ready["central_private_ip_denied"]
                and self.ready["actual_cloud_executor_denied"]
            )
            info = json.loads(docker("inspect", self.central))[0]
            assert set(info["NetworkSettings"]["Networks"]) == {self.gateway_network}
            probe = json.loads(docker("run", "--rm", "--network", "none", IMAGE, "probe"))
            for relative, digest in probe["source_hashes"].items():
                if relative in {
                    "fyralis/__init__.py",
                    "fyralis/connectors/__init__.py",
                    "fyralis/connectors/erp_synthetic/__init__.py",
                }:
                    expected = hashlib.sha256(b"").hexdigest()
                else:
                    expected = hashlib.sha256((ROOT / "src" / relative).read_bytes()).hexdigest()
                assert expected == digest, "edge artifact source differs from candidate"
            assert (
                probe["entrypoint_sha256"]
                == hashlib.sha256(
                    (ROOT / "deploy/local/erp-core/edge/entrypoint.py").read_bytes()
                ).hexdigest()
            ), "edge artifact entrypoint differs from candidate"
            self.probe = probe
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def provider_health(self):
        return wait_json(self.provider_dir / "health.json")

    def wait_provider_reads(self, expected):
        # Provider emits an asynchronous50ms observation; wait for its actual count,
        # never replace it with the expected count or accept an extra read.
        started = time.monotonic()
        deadline = started + 2
        while True:
            health = self.provider_health()
            if health["provider_reads"] >= expected:
                assert health["provider_reads"] == expected
                return {**health, "snapshot_catchup_seconds": time.monotonic() - started}
            if time.monotonic() >= deadline:
                raise AssertionError("provider health snapshot did not reach actual read count")
            time.sleep(0.01)

    def create_worker(self, company_id, resources, workers, max_pages):
        if company_id not in {"synthetic_company_a", "synthetic_company_b"}:
            raise ValueError("unapproved synthetic company")
        name = self.prefix + "-" + company_id
        directory = self.directory / company_id
        directory.mkdir(mode=0o700)
        for filename, value in [("key", b"k" * 32), ("token", f"fabricated-{company_id}".encode())]:
            path = directory / filename
            path.write_bytes(value)
            path.chmod(0o600)
        config = {
            "company_id": company_id,
            "resources": resources,
            "workers": workers,
            "max_pages": max_pages,
            "gateway": "https://erp-gateway.test:8081",
            "ca": "/edge/ca.pem",
            "certificate": "/edge/client.pem",
            "private_key": "/edge/client.key",
            "spool": "/state/spool",
            "spool_key": "/state/key",
            "provider_credential": "/state/token",
            "provider": "https://erp-provider.test:8080/page",
            "configuration_reference": f"synthetic://{company_id}/{self.profile}",
            "events_file": "/state/events.jsonl",
        }
        (directory / "config.json").write_text(json.dumps(config))
        letter = "a" if company_id.endswith("_a") else "b"
        docker(
            "create",
            "--name",
            name,
            "--network",
            self.gateway_network,
            "--user",
            self.uid,
            "-v",
            f"{directory}:/state",
            "-v",
            f"{self.tls / 'ca.pem'}:/edge/ca.pem:ro",
            "-v",
            f"{self.tls / f'client-company-{letter}.pem'}:/edge/client.pem:ro",
            "-v",
            f"{self.tls / f'client-company-{letter}.key'}:/edge/client.key:ro",
            IMAGE,
            "agent",
            "/state/config.json",
        )
        self.names.append(name)
        docker("network", "connect", self.network, name)
        info = json.loads(docker("inspect", name))[0]
        assert set(info["NetworkSettings"]["Networks"]) == {self.network, self.gateway_network}
        assert not any(
            value.startswith(("AWS_", "PG", "FYRALIS_TEST_", "FYRALIS_ERP_"))
            for value in info["Config"]["Env"]
        )
        self.workers[name] = {
            "directory": directory,
            "image": info["Image"],
            "company_id": company_id,
        }
        return name

    def start_workers(self, names):
        docker("start", *names)

    def wait_workers(self, names, timeout=100):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            infos = json.loads(docker("inspect", *names))
            if all(not info["State"]["Running"] for info in infos):
                break
            time.sleep(0.05)
        else:
            raise AssertionError("bounded edge worker drain deadline elapsed")
        result = []
        for name, info in zip(names, infos, strict=True):
            output = docker("logs", name)
            assert info["State"]["ExitCode"] == 0, output
            acknowledgements = [json.loads(line) for line in output.splitlines() if line]
            result.extend(acknowledgements)
        return result

    def events(self, name):
        path = self.workers[name]["directory"] / "events.jsonl"
        if not path.exists():
            return []
        text = path.read_text()
        lines = text.splitlines()
        if not text.endswith("\n"):
            lines = lines[:-1]
        return [json.loads(line) for line in lines if line]

    def kill_worker(self, name):
        assert name in self.workers
        docker("kill", "--signal", "KILL", name)

    def restart_worker(self, name):
        assert name in self.workers
        assert json.loads(docker("inspect", name))[0]["Image"] == self.workers[name]["image"]
        docker("start", name)

    def release_completions(self):
        self.hold_path.unlink(missing_ok=True)

    def pause_gateway(self, seconds=30):
        assert seconds == 30
        docker("pause", self.central)
        started = time.monotonic()
        time.sleep(seconds)
        docker("unpause", self.central)
        return time.monotonic() - started

    def receipt(self):
        receipt = {
            "schema_version": "erp-private-edge-native-v2",
            **self.ready,
            "profile": self.profile,
            "edge_runtime": self.probe["runtime"],
            "source_hashes": self.probe["source_hashes"],
            "entrypoint_sha256": self.probe["entrypoint_sha256"],
            "central_dependencies_absent": self.probe["central_dependencies_absent"],
            "edge_image": next(iter(self.workers.values()))["image"],
            "private_provider_port_published": False,
            "provider_networks": 1,
            "central_networks": 1,
            "edge_networks": 2,
            "provider_health": self.provider_health(),
        }

        if self.observe_sql_work:
            from tests.support.erp_gateway_sql_work import observation_source_hashes

            receipt["native_sql_work_observation"] = {
                "observer_overhead_included": True,
                "statement_boundary": "connection/cursor execute; implicit transaction commands excluded",
                "source_hashes": observation_source_hashes(),
                "routes": [
                    json.loads(line)
                    for line in (self.central_dir / "sql-work.jsonl").read_text().splitlines()
                ],
            }
        return receipt

    def __exit__(self, *_):
        with __import__("contextlib").suppress(Exception):
            docker("unpause", self.central)
        for name in reversed(self.names):
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        docker("network", "rm", self.network)
        (self.central_dir / "environment").unlink(missing_ok=True)
        for name in self.names:
            assert subprocess.run(["docker", "inspect", name], capture_output=True).returncode != 0
