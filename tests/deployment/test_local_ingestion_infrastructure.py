from __future__ import annotations

import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
STACK = ROOT / "deploy" / "local" / "ingestion"

KAFKA_IMAGE = "apache/kafka@sha256:836cafdad9f4825880d7cf1d5a21202915ae2527bd0ef1c3600c526ed7814d1f"
S3_IMAGE = "rustfs/rustfs@sha256:ed9210d6411d77ffceb70d94b964a3cb7d225983368bc25bebe01e995293dcc2"
S3_INIT_IMAGE = (
    "amazon/aws-cli@sha256:1a491b258590cc66866cd550f592edff80082f44daf1d903820daeca2f4954de"
)
POSTGRES_IMAGE = (
    "pgvector/pgvector:0.8.6-pg16-bookworm@"
    "sha256:eac621400b7b7ff52493883e41e930e3d104695fea5b68cc0c42370cf7880067"
)
SOURCES = (
    "ashby",
    "aws",
    "discord",
    "erp_synthetic",
    "sap_b1",
    "figma",
    "fireflies",
    "github",
    "gmail",
    "google_calendar",
    "google_drive",
    "grafana",
    "hibob",
    "jira",
    "miro",
    "notion",
    "signal",
    "slack",
    "telegram",
    "whatsapp",
)
STAGES = ("raw", "normalized", "control", "dlq")


def _compose() -> dict[str, object]:
    value = yaml.safe_load((STACK / "compose.yaml").read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def test_ingestion_runtime_dependencies_are_optional_and_exactly_pinned() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]

    assert project["optional-dependencies"]["ingestion-runtime"] == [
        "boto3==1.40.61",
        "confluent-kafka==2.14.2",
    ]
    assert not set(project["dependencies"]) & set(
        project["optional-dependencies"]["ingestion-runtime"]
    )

    locked = {
        package["name"]: package["version"]
        for package in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
        if package["name"] in {"boto3", "confluent-kafka"}
    }
    assert locked == {
        "boto3": "1.40.61",
        "confluent-kafka": "2.14.2",
    }


def test_local_stack_uses_immutable_images_explicit_storage_and_loopback_ports() -> None:
    compose = _compose()
    services = compose["services"]
    assert isinstance(services, dict)
    assert set(services) == {"postgres", "kafka", "kafka-init", "s3", "s3-init"}

    assert services["kafka"]["image"] == KAFKA_IMAGE
    assert services["kafka-init"]["image"] == KAFKA_IMAGE
    assert services["s3"]["image"] == S3_IMAGE
    assert services["s3-init"]["image"] == S3_INIT_IMAGE
    assert services["postgres"]["image"] == POSTGRES_IMAGE
    for service in services.values():
        assert re.fullmatch(r"[^:]+/[^@]+@sha256:[a-f0-9]{64}", service["image"])

    assert services["kafka"]["ports"] == ["127.0.0.1:9092:9092"]
    assert services["s3"]["ports"] == [
        "127.0.0.1:9000:9000",
        "127.0.0.1:9001:9001",
    ]
    assert services["kafka"]["volumes"] == ["kafka-data:/var/lib/kafka/data"]
    assert services["s3"]["volumes"] == ["s3-data:/data"]
    assert services["postgres"]["ports"] == ["127.0.0.1:54329:5432"]
    assert services["postgres"]["volumes"] == ["postgres-data:/var/lib/postgresql/data"]
    assert set(compose["volumes"]) == {"postgres-data", "kafka-data", "s3-data"}
    assert "healthcheck" in services["kafka"]
    assert services["s3"]["healthcheck"]["test"][-1] == "http://localhost:9000/health"


def test_local_kafka_is_single_node_kraft_and_never_auto_creates_topics() -> None:
    services = _compose()["services"]
    kafka = services["kafka"]
    environment = kafka["environment"]

    assert environment["KAFKA_PROCESS_ROLES"] == "broker,controller"
    assert environment["KAFKA_AUTO_CREATE_TOPICS_ENABLE"] == "false"
    assert environment["KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR"] == "1"
    assert environment["KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR"] == "1"
    assert environment["KAFKA_TRANSACTION_STATE_LOG_MIN_ISR"] == "1"
    assert "EXTERNAL://localhost:9092" in environment["KAFKA_ADVERTISED_LISTENERS"]

    kafka_init = services["kafka-init"]
    assert kafka_init["depends_on"] == {"kafka": {"condition": "service_healthy"}}
    assert kafka_init["restart"] == "no"
    assert kafka_init["volumes"] == ["./topics.txt:/config/topics.txt:ro"]


def test_local_topic_manifest_is_complete_unique_and_source_isolated() -> None:
    topics = tuple(
        line.strip()
        for line in (STACK / "topics.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    )

    expected = {
        f"fyralis.v1.{stage}.{source}"
        for source in SOURCES
        for stage in STAGES
        if source != "whatsapp" or stage in {"raw", "control", "dlq"}
    }
    assert len(topics) == len(set(topics)) == len(expected)
    assert set(topics) == expected


def test_s3_requires_external_synthetic_credentials_and_initializes_versioned_bucket() -> None:
    services = _compose()["services"]
    s3_environment = services["s3"]["environment"]
    init_environment = services["s3-init"]["environment"]

    required_user = "${FYRALIS_LOCAL_S3_ACCESS_KEY:?set a synthetic local S3 access key}"
    required_password = "${FYRALIS_LOCAL_S3_SECRET_KEY:?set a synthetic local S3 secret key}"
    assert s3_environment == {
        "RUSTFS_ACCESS_KEY": required_user,
        "RUSTFS_SECRET_KEY": required_password,
        "RUSTFS_CONSOLE_ENABLE": "true",
    }
    assert init_environment == {
        "AWS_ACCESS_KEY_ID": required_user,
        "AWS_SECRET_ACCESS_KEY": required_password,
        "AWS_DEFAULT_REGION": "us-east-1",
        "AWS_EC2_METADATA_DISABLED": "true",
        "FYRALIS_LOCAL_RAW_BUCKET": "${FYRALIS_LOCAL_RAW_BUCKET:-fyralis-v1-raw}",
    }
    assert services["s3-init"]["depends_on"] == {"s3": {"condition": "service_healthy"}}
    init_command = " ".join(services["s3-init"]["entrypoint"])
    assert "list-buckets" in init_command
    assert "create-bucket" in init_command
    assert "put-bucket-versioning" in init_command
    assert "get-bucket-versioning" in init_command
    assert "Status=Enabled" in init_command

    source = (STACK / "compose.yaml").read_text(encoding="utf-8").casefold()
    for forbidden in ("minioadmin", "rustfsadmin", "password123"):
        assert forbidden not in source


def test_local_stack_contains_no_application_or_think_runtime() -> None:
    services = _compose()["services"]
    assert not set(services) & {
        "poll-backfill",
        "raw-normalizer",
        "evidence-coordinator",
        "assimilation",
        "reconciliation",
        "think",
    }

    helm_defaults = yaml.safe_load(
        (ROOT / "deploy" / "helm" / "fyralis" / "values.yaml").read_text(encoding="utf-8")
    )
    assert helm_defaults["gates"] == {
        "sourceIntake": False,
        "routeRelease": False,
        "think": False,
    }
    assert all(
        not role["enabled"] and role["replicas"] == 0 for role in helm_defaults["roles"].values()
    )
