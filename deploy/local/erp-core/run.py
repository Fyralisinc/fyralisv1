#!/usr/bin/env python3
"""Run one command against owned, ephemeral native TLS ingestion infrastructure."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

KAFKA_IMAGE = "apache/kafka@sha256:836cafdad9f4825880d7cf1d5a21202915ae2527bd0ef1c3600c526ed7814d1f"
S3_IMAGE = "rustfs/rustfs@sha256:ed9210d6411d77ffceb70d94b964a3cb7d225983368bc25bebe01e995293dcc2"
PG_IMAGE = "pgvector/pgvector:0.8.6-pg16-bookworm@sha256:eac621400b7b7ff52493883e41e930e3d104695fea5b68cc0c42370cf7880067"


def run(*args: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=45)
    if result.returncode:
        # Arguments/output can contain credentials. Report only the executable/status.
        raise RuntimeError(f"{args[0]} failed with status {result.returncode}")
    return result.stdout.strip()


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def certificates(root: Path) -> None:
    run(
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-days",
        "2",
        "-keyout",
        str(root / "ca.key"),
        "-out",
        str(root / "ca.pem"),
        "-subj",
        "/CN=ERP synthetic test CA",
    )
    run(
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-days",
        "2",
        "-keyout",
        str(root / "edge-ca.key"),
        "-out",
        str(root / "edge-ca.pem"),
        "-subj",
        "/CN=ERP edge clients test CA",
    )
    for name, usage in (
        ("server", "serverAuth,clientAuth"),
        ("client", "clientAuth"),
        ("client-company-a", "clientAuth"),
        ("client-company-b", "clientAuth"),
    ):
        run(
            "openssl",
            "req",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(root / f"{name}.key"),
            "-out",
            str(root / f"{name}.csr"),
            "-subj",
            f"/CN=erp-synthetic-{name}",
        )
        extension = root / f"{name}.ext"
        extension.write_text(
            f"subjectAltName=DNS:localhost,DNS:erp-gateway.test,DNS:erp-provider.test,DNS:erp-kafka.test,DNS:erp-s3.test,DNS:erp-postgres.test,IP:127.0.0.1\nextendedKeyUsage={usage}\n"
        )
        run(
            "openssl",
            "x509",
            "-req",
            "-in",
            str(root / f"{name}.csr"),
            "-CA",
            str(root / ("edge-ca.pem" if name.startswith("client-company-") else "ca.pem")),
            "-CAkey",
            str(root / ("edge-ca.key" if name.startswith("client-company-") else "ca.key")),
            "-CAcreateserial",
            "-days",
            "2",
            "-out",
            str(root / f"{name}.pem"),
            "-extfile",
            str(extension),
        )
    shutil.copyfile(root / "server.pem", root / "rustfs_cert.pem")
    shutil.copyfile(root / "server.key", root / "rustfs_key.pem")
    for path in root.iterdir():
        path.chmod(0o600)


def postgres_dsn(host: str, port: int, password: str, ca: str) -> str:
    """Connect only to this invocation's empty, TLS-verified synthetic cluster."""
    from psycopg.conninfo import make_conninfo

    return make_conninfo(
        host=host,
        port=port,
        dbname="postgres",
        user="erp_synthetic",
        password=password,
        sslmode="verify-full",
        sslrootcert=ca,
    )


def signed_kms_key(endpoint: str, environment: dict[str, str], ca: Path) -> str:
    """Use the pinned RustFS native signed KMS Admin API, never write key files ourselves."""
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest
    from botocore.credentials import Credentials

    body = json.dumps(
        {"key_usage": "EncryptDecrypt", "description": "fabricated ERP qualification key"}
    ).encode()
    request = AWSRequest(
        method="POST",
        url=endpoint + "/rustfs/admin/v3/kms/keys",
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-Amz-Content-SHA256": hashlib.sha256(body).hexdigest(),
        },
    )
    SigV4Auth(
        Credentials(environment["AWS_ACCESS_KEY_ID"], environment["AWS_SECRET_ACCESS_KEY"]),
        "s3",
        "us-east-1",
    ).add_auth(request)
    prepared = request.prepare()
    wire = urllib.request.Request(
        prepared.url, data=body, headers=dict(prepared.headers), method="POST"
    )
    try:
        with urllib.request.urlopen(
            wire, context=ssl.create_default_context(cafile=str(ca)), timeout=10
        ) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        # Do not expose request headers, payload or backend response bodies.
        raise RuntimeError(f"RustFS native KMS key creation returned HTTP {error.code}") from None
    key = result.get("key_id")
    if not isinstance(key, str) or not key:
        raise RuntimeError("RustFS native KMS key creation did not return a key ID")
    return key


@contextlib.contextmanager
def infrastructure():
    import boto3
    from botocore.config import Config
    from confluent_kafka.admin import AdminClient

    owner = "fyralis-erp-proof-" + uuid.uuid4().hex[:12]
    root = Path(tempfile.mkdtemp(prefix=owner + "-"))
    owned: list[str] = []
    receipt = {
        "schema_version": "erp-native-tls-infrastructure-v1",
        "images": {"kafka": KAFKA_IMAGE, "s3": S3_IMAGE, "postgres": PG_IMAGE},
        "claim": "synthetic-local-infrastructure-only",
    }
    try:
        network = owner + "-gateway"
        run("docker", "network", "create", "--label", f"fyralis.erp-proof-owner={owner}", network)
        tls = root / "tls"
        tls.mkdir(mode=0o700)
        certificates(tls)
        for directory in ("kafka", "s3", "logs", "kms"):
            (root / directory).mkdir(mode=0o700)
        kafka_port, s3_port, postgres_port = free_port(), free_port(), free_port()
        # Kafka PEM keystore location contains PKCS8 private key plus leaf certificate.
        (tls / "broker.pem").write_bytes(
            (tls / "server.key").read_bytes() + (tls / "server.pem").read_bytes()
        )
        (tls / "broker.pem").chmod(0o600)
        configuration = root / "server.properties"
        configuration.write_text(
            "\n".join(
                [
                    "process.roles=broker,controller",
                    "node.id=1",
                    "controller.quorum.voters=1@localhost:9093",
                    "listeners=EXTERNAL://:9092,INTERNAL://:29092,CONTROLLER://:9093",
                    f"advertised.listeners=EXTERNAL://127.0.0.1:{kafka_port},INTERNAL://erp-kafka.test:29092",
                    "listener.security.protocol.map=EXTERNAL:SSL,INTERNAL:SSL,CONTROLLER:SSL",
                    "inter.broker.listener.name=INTERNAL",
                    "controller.listener.names=CONTROLLER",
                    "ssl.keystore.type=PEM",
                    "ssl.keystore.location=/tls/broker.pem",
                    "ssl.truststore.type=PEM",
                    "ssl.truststore.location=/tls/ca.pem",
                    "ssl.client.auth=required",
                    "log.dirs=/var/lib/kafka/data",
                    "auto.create.topics.enable=false",
                    "num.partitions=3",
                    "offsets.topic.replication.factor=1",
                    "transaction.state.log.replication.factor=1",
                    "transaction.state.log.min.isr=1",
                    "group.initial.rebalance.delay.ms=0",
                    "log.segment.bytes=10485760",
                    "log.retention.bytes=67108864",
                    "log.retention.hours=1",
                    "",
                ]
            )
        )
        configuration.chmod(0o600)
        kafka_name, s3_name = owner + "-kafka", owner + "-s3"
        # Track names before launch, so partial startup still cleans only this invocation's resources.
        owned.append(kafka_name)
        run(
            "docker",
            "run",
            "-d",
            "--pull",
            "never",
            "--name",
            kafka_name,
            "--label",
            f"fyralis.erp-proof-owner={owner}",
            "--network",
            network,
            "--network-alias",
            "erp-kafka.test",
            "--memory",
            "768m",
            "--cpus",
            "1",
            "-p",
            f"127.0.0.1:{kafka_port}:9092",
            "-v",
            f"{tls}:/tls:ro",
            "-v",
            f"{configuration}:/config/server.properties:ro",
            "-v",
            f"{root / 'kafka'}:/var/lib/kafka/data",
            "-e",
            "KAFKA_HEAP_OPTS=-Xms128m -Xmx384m",
            "--entrypoint",
            "/bin/bash",
            KAFKA_IMAGE,
            "-ec",
            "/opt/kafka/bin/kafka-storage.sh format --ignore-formatted -t MkU3OEVBNTcwNTJENDM2Qk -c /config/server.properties >/dev/null && exec /opt/kafka/bin/kafka-server-start.sh /config/server.properties",
        )
        environment = os.environ.copy()
        environment.update(
            AWS_ACCESS_KEY_ID="erp" + secrets.token_hex(10),
            AWS_SECRET_ACCESS_KEY=secrets.token_hex(24),
            AWS_DEFAULT_REGION="us-east-1",
            AWS_EC2_METADATA_DISABLED="true",
            AWS_CA_BUNDLE=str(tls / "ca.pem"),
        )
        rustfs_env = {
            "RUSTFS_ACCESS_KEY": environment["AWS_ACCESS_KEY_ID"],
            "RUSTFS_SECRET_KEY": environment["AWS_SECRET_ACCESS_KEY"],
            "RUSTFS_TLS_PATH": "/tls",
            "RUSTFS_CONSOLE_ENABLE": "false",
            "RUSTFS_CHECK_UPDATE": "false",
            "RUSTFS_KMS_ENABLE": "true",
            "RUSTFS_KMS_BACKEND": "local",
            "RUSTFS_KMS_KEY_DIR": "/kms",
            "RUSTFS_KMS_LOCAL_MASTER_KEY": secrets.token_hex(32),
            "RUSTFS_OBS_LOGGER_LEVEL": "error",
        }
        envfile = root / "rustfs.env"
        envfile.write_text("\n".join(f"{key}={value}" for key, value in rustfs_env.items()) + "\n")
        envfile.chmod(0o600)
        owned.append(s3_name)
        run(
            "docker",
            "run",
            "-d",
            "--pull",
            "never",
            "--name",
            s3_name,
            "--label",
            f"fyralis.erp-proof-owner={owner}",
            "--network",
            network,
            "--network-alias",
            "erp-s3.test",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--memory",
            "512m",
            "--cpus",
            "1",
            "-p",
            f"127.0.0.1:{s3_port}:9000",
            "--env-file",
            str(envfile),
            "-v",
            f"{tls}:/tls:ro",
            "-v",
            f"{root / 's3'}:/data",
            "-v",
            f"{root / 'logs'}:/logs",
            "-v",
            f"{root / 'kms'}:/kms",
            S3_IMAGE,
            "/data",
        )
        endpoint = f"https://127.0.0.1:{s3_port}"
        postgres_password = secrets.token_hex(24)
        pg_env = root / "postgres.env"
        pg_env.write_text(
            f"POSTGRES_USER=erp_synthetic\nPOSTGRES_PASSWORD={postgres_password}\nPOSTGRES_DB=postgres\n"
        )
        pg_env.chmod(0o600)
        postgres_name = owner + "-postgres"
        owned.append(postgres_name)
        run(
            "docker",
            "run",
            "-d",
            "--pull",
            "never",
            "--name",
            postgres_name,
            "--label",
            f"fyralis.erp-proof-owner={owner}",
            "--network",
            network,
            "--network-alias",
            "erp-postgres.test",
            "--memory",
            "512m",
            "--cpus",
            "1",
            "-p",
            f"127.0.0.1:{postgres_port}:5432",
            "--env-file",
            str(pg_env),
            "-v",
            f"{tls}:/tls-input:ro",
            "--entrypoint",
            "/bin/bash",
            PG_IMAGE,
            "-ec",
            "install -d -m 700 -o postgres -g postgres /var/lib/postgresql/tls; "
            "cp /tls-input/server.pem /var/lib/postgresql/tls/server.pem; "
            "cp /tls-input/server.key /var/lib/postgresql/tls/server.key; "
            "chown postgres:postgres /var/lib/postgresql/tls/*; "
            "chmod 600 /var/lib/postgresql/tls/*; "
            "exec /usr/local/bin/docker-entrypoint.sh postgres -c ssl=on "
            "-c ssl_cert_file=/var/lib/postgresql/tls/server.pem "
            "-c ssl_key_file=/var/lib/postgresql/tls/server.key",
        )
        host_pg_dsn = postgres_dsn(
            "127.0.0.1", postgres_port, postgres_password, str(tls / "ca.pem")
        )
        environment.update(
            FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS=f"127.0.0.1:{kafka_port}",
            FYRALIS_ERP_TLS_CA=str(tls / "ca.pem"),
            FYRALIS_ERP_TLS_EDGE_CLIENT_CA=str(tls / "edge-ca.pem"),
            FYRALIS_ERP_TLS_SERVER_CERTIFICATE=str(tls / "server.pem"),
            FYRALIS_ERP_TLS_SERVER_KEY=str(tls / "server.key"),
            FYRALIS_ERP_TLS_CLIENT_CERTIFICATE=str(tls / "client.pem"),
            FYRALIS_ERP_TLS_CLIENT_KEY=str(tls / "client.key"),
            FYRALIS_ERP_TLS_CLIENT_A_CERTIFICATE=str(tls / "client-company-a.pem"),
            FYRALIS_ERP_TLS_CLIENT_A_KEY=str(tls / "client-company-a.key"),
            FYRALIS_ERP_TLS_CLIENT_B_CERTIFICATE=str(tls / "client-company-b.pem"),
            FYRALIS_ERP_TLS_CLIENT_B_KEY=str(tls / "client-company-b.key"),
            FYRALIS_ERP_KAFKA_SSL_CA_LOCATION=str(tls / "ca.pem"),
            FYRALIS_ERP_KAFKA_SSL_CERTIFICATE_LOCATION=str(tls / "client.pem"),
            FYRALIS_ERP_KAFKA_SSL_KEY_LOCATION=str(tls / "client.key"),
            FYRALIS_ERP_S3_ENDPOINT=endpoint,
            FYRALIS_ERP_RAW_BUCKET="erp-synthetic-raw",
            FYRALIS_ERP_DOCKER_GATEWAY_NETWORK=network,
            FYRALIS_ERP_DOCKER_KAFKA_BOOTSTRAP_SERVERS="erp-kafka.test:29092",
            FYRALIS_ERP_DOCKER_S3_ENDPOINT="https://erp-s3.test:9000",
            FYRALIS_ERP_DOCKER_DATABASE_DSN=postgres_dsn(
                "erp-postgres.test", 5432, postgres_password, "/tls/ca.pem"
            ),
            FYRALIS_ERP_TLS_DIRECTORY=str(tls),
            PGSSLMODE="verify-full",
            PGSSLROOTCERT=str(tls / "ca.pem"),
        )
        kafka_config = {
            "bootstrap.servers": f"127.0.0.1:{kafka_port}",
            "security.protocol": "SSL",
            "ssl.ca.location": str(tls / "ca.pem"),
            "ssl.certificate.location": str(tls / "client.pem"),
            "ssl.key.location": str(tls / "client.key"),
            "socket.timeout.ms": 3000,
            "log_level": 0,
        }
        s3 = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name="us-east-1",
            verify=str(tls / "ca.pem"),
            aws_access_key_id=environment["AWS_ACCESS_KEY_ID"],
            aws_secret_access_key=environment["AWS_SECRET_ACCESS_KEY"],
            config=Config(connect_timeout=2, read_timeout=3, retries={"total_max_attempts": 1}),
        )
        deadline = time.monotonic() + 75
        ready = False
        while time.monotonic() < deadline:
            try:
                AdminClient(kafka_config).list_topics(timeout=3)
                s3.list_buckets()
                import psycopg

                with psycopg.connect(host_pg_dsn, connect_timeout=3) as connection:
                    assert connection.execute(
                        "SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()"
                    ).fetchone() == (True,)
                ready = True
                break
            except Exception:
                time.sleep(0.5)
        if not ready:
            states = {
                name.rsplit("-", 1)[-1]: json.loads(run("docker", "inspect", name))[0]["State"][
                    "Status"
                ]
                for name in owned
            }
            raise RuntimeError(f"native TLS infrastructure readiness exceeded 75s; states={states}")
        # Prove trusted TLS and client-certificate enforcement, not merely configured flags.
        tls_context = ssl.create_default_context(cafile=str(tls / "ca.pem"))
        tls_context.load_cert_chain(str(tls / "client.pem"), str(tls / "client.key"))
        with (
            socket.create_connection(("127.0.0.1", kafka_port), timeout=3) as wire,
            tls_context.wrap_socket(wire, server_hostname="127.0.0.1") as secured,
        ):
            receipt["kafka_tls_version"] = secured.version()
        rejected = False
        try:
            with (
                socket.create_connection(("127.0.0.1", kafka_port), timeout=3) as wire,
                ssl.create_default_context(cafile=str(tls / "ca.pem")).wrap_socket(
                    wire, server_hostname="127.0.0.1"
                ) as secured,
            ):
                secured.sendall(b"\x00\x00\x00\x00")
                rejected = secured.recv(1) == b""
        except ssl.SSLError:
            rejected = True
        if not rejected:
            raise RuntimeError("Kafka did not reject a client without a certificate")
        receipt["kafka_client_certificate_required"] = True
        # A gateway identity must not be a usable central broker credential.
        api_versions = struct.pack(">ihhih", 13, 18, 0, 1, 3) + b"erp"
        edge_rejections = []
        for letter in ("a", "b"):
            edge_context = ssl.create_default_context(cafile=str(tls / "ca.pem"))
            edge_context.load_cert_chain(
                str(tls / f"client-company-{letter}.pem"),
                str(tls / f"client-company-{letter}.key"),
            )
            rejected = False
            try:
                with (
                    socket.create_connection(("127.0.0.1", kafka_port), timeout=3) as wire,
                    edge_context.wrap_socket(wire, server_hostname="127.0.0.1") as secured,
                ):
                    secured.sendall(api_versions)
                    rejected = secured.recv(4) == b""
            except ssl.SSLError:
                rejected = True
            if not rejected:
                raise RuntimeError("edge gateway identity was accepted by the native broker")
            edge_rejections.append(letter)
        receipt["edge_client_certificates_rejected_by_kafka"] = edge_rejections
        for service, port in (("kafka", kafka_port), ("s3", s3_port)):
            try:
                with (
                    socket.create_connection(("127.0.0.1", port), timeout=3) as wire,
                    ssl.create_default_context().wrap_socket(wire, server_hostname="127.0.0.1"),
                ):
                    raise RuntimeError(
                        f"{service} accepted its untrusted synthetic server certificate"
                    )
            except ssl.SSLCertVerificationError:
                receipt[f"{service}_untrusted_certificate_rejected"] = True
        key_id = signed_kms_key(endpoint, environment, tls / "ca.pem")
        bucket = environment["FYRALIS_ERP_RAW_BUCKET"]
        s3.create_bucket(Bucket=bucket)
        s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
        payload = b"fabricated ERP native TLS and KMS roundtrip\n"
        s3.put_object(
            Bucket=bucket,
            Key="infrastructure-proof",
            Body=payload,
            ServerSideEncryption="aws:kms",
            SSEKMSKeyId=key_id,
        )
        head = s3.head_object(Bucket=bucket, Key="infrastructure-proof")
        response = s3.get_object(Bucket=bucket, Key="infrastructure-proof")
        recovered = response["Body"].read()
        response["Body"].close()
        if (
            recovered != payload
            or head.get("ServerSideEncryption") != "aws:kms"
            or head.get("SSEKMSKeyId") != key_id
        ):
            raise RuntimeError("RustFS encrypted object PUT/HEAD/GET proof failed")
        storage_files = [path for path in (root / "s3").rglob("*") if path.is_file()]
        if not storage_files or any(payload in path.read_bytes() for path in storage_files):
            raise RuntimeError("RustFS stored the encrypted roundtrip payload as plaintext")
        receipt.update(
            s3_transport="native-https-verified",
            s3_encryption="aws:kms",
            s3_roundtrip_sha256=hashlib.sha256(recovered).hexdigest(),
            s3_roundtrip_bytes=len(recovered),
            s3_stored_plaintext_absent=True,
            kafka_port=kafka_port,
            s3_port=s3_port,
            postgres_transport="native-TLS-verify-full",
            postgres_port=postgres_port,
            isolated_gateway_network=True,
        )
        environment.update(
            FYRALIS_ERP_S3_KMS_KEY_ID=key_id,
            FYRALIS_ERP_S3_SERVER_SIDE_ENCRYPTION="aws:kms",
            FYRALIS_TEST_ADMIN_DSN=host_pg_dsn,
        )
        yield environment, receipt
    finally:
        cleanup = True
        for name in reversed(owned):
            inspected = subprocess.run(
                ["docker", "inspect", name], capture_output=True, text=True, timeout=10
            )
            if inspected.returncode:
                continue
            info = json.loads(inspected.stdout)[0]
            if info["Config"]["Labels"].get("fyralis.erp-proof-owner") != owner:
                cleanup = False
                continue
            result = subprocess.run(
                ["docker", "rm", "-f", "-v", name], capture_output=True, timeout=30
            )
            cleanup = cleanup and result.returncode == 0
        for name in owned:
            remaining = subprocess.run(["docker", "inspect", name], capture_output=True, timeout=10)
            cleanup = cleanup and remaining.returncode != 0
        network_probe = subprocess.run(
            ["docker", "network", "inspect", network], capture_output=True, text=True, timeout=10
        )
        if network_probe.returncode == 0:
            network_info = json.loads(network_probe.stdout)[0]
            if network_info.get("Labels", {}).get("fyralis.erp-proof-owner") != owner:
                cleanup = False
            else:
                network_remove = subprocess.run(
                    ["docker", "network", "rm", network], capture_output=True, timeout=30
                )
                cleanup = cleanup and network_remove.returncode == 0
        if cleanup:
            shutil.rmtree(root)
        else:
            raise RuntimeError(
                "owned infrastructure cleanup incomplete; preserve temporary root for inspection"
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, help="write a content-free JSON receipt")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    receipt = None
    status = 0
    try:
        with infrastructure() as (environment, receipt):
            print(json.dumps(receipt, sort_keys=True), flush=True)
            if command:
                status = subprocess.run(command, env=environment, check=False).returncode
    except Exception as error:
        # Keep operational errors content-free even if an underlying SDK exception carries URLs.
        print(
            f"ERP infrastructure failed: {type(error).__name__}: {error}"
            if isinstance(error, RuntimeError)
            else f"ERP infrastructure failed: {type(error).__name__}",
            file=sys.stderr,
        )
        return 1
    if receipt is not None:
        receipt.update(owned_resources_retired=True, child_exit_code=status)
        if args.receipt:
            args.receipt.parent.mkdir(parents=True, exist_ok=True)
            args.receipt.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
