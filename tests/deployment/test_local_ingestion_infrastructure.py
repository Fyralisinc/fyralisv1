from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
STACK = ROOT / "deploy" / "local" / "ingestion"

KAFKA_IMAGE = "apache/kafka@sha256:836cafdad9f4825880d7cf1d5a21202915ae2527bd0ef1c3600c526ed7814d1f"
MINIO_IMAGE = "minio/minio@sha256:14cea493d9a34af32f524e538b8346cf79f3321eff8e708c1e2960462bd8936e"
MINIO_CLIENT_IMAGE = (
    "minio/mc@sha256:a7fe349ef4bd8521fb8497f55c6042871b2ae640607cf99d9bede5e9bdf11727"
)
POSTGRES_IMAGE = (
    "pgvector/pgvector:0.8.6-pg16-bookworm@sha256:"
    "eac621400b7b7ff52493883e41e930e3d104695fea5b68cc0c42370cf7880067"
)
PGADMIN_IMAGE = (
    "dpage/pgadmin4:9.8@sha256:"
    "d115bcd737940a6cfb61a54439d50de8b850e0782e2363102c9fa761f4022f49"
)
SOURCES = ("github", "google_drive", "jira", "notion", "slack")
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


def test_slack_mcp_example_is_valid_for_pre_discovery_loading() -> None:
    configuration = json.loads((STACK / "slack-mcp.example.json").read_text(encoding="utf-8"))
    tools = configuration["tools"]

    assert tools["read_channel_tool"] != tools["read_thread_tool"]
    assert tools["thread_channel_id_argument"] != tools["thread_timestamp_argument"]
    assert configuration["discover_public_and_private_channels"] is True
    assert configuration["channels"] == []


def test_local_stack_uses_immutable_images_explicit_storage_and_loopback_ports() -> None:
    compose = _compose()
    services = compose["services"]
    assert isinstance(services, dict)
    assert set(services) == {
        "postgres",
        "pgadmin",
        "kafka",
        "kafka-init",
        "minio",
        "minio-init",
    }

    assert services["kafka"]["image"] == KAFKA_IMAGE
    assert services["kafka-init"]["image"] == KAFKA_IMAGE
    assert services["minio"]["image"] == MINIO_IMAGE
    assert services["minio-init"]["image"] == MINIO_CLIENT_IMAGE
    assert services["postgres"]["image"] == POSTGRES_IMAGE
    assert services["pgadmin"]["image"] == PGADMIN_IMAGE
    for service in services.values():
        assert re.fullmatch(r"[^:]+/[^@]+@sha256:[a-f0-9]{64}", service["image"])

    assert services["kafka"]["ports"] == ["127.0.0.1:9092:9092"]
    assert services["postgres"]["ports"] == [
        "127.0.0.1:${FYRALIS_LOCAL_POSTGRES_PORT:-5432}:5432"
    ]
    assert services["pgadmin"]["ports"] == [
        "127.0.0.1:${FYRALIS_LOCAL_PGADMIN_PORT:-5050}:80"
    ]
    assert services["minio"]["ports"] == [
        "127.0.0.1:9000:9000",
        "127.0.0.1:9001:9001",
    ]
    assert services["kafka"]["volumes"] == ["kafka-data:/var/lib/kafka/data"]
    assert services["minio"]["volumes"] == ["minio-data:/data"]
    assert services["postgres"]["volumes"] == ["postgres-data:/var/lib/postgresql/data"]
    assert services["pgadmin"]["volumes"] == [
        "pgadmin-data:/var/lib/pgadmin",
        "./pgadmin-servers.json:/pgadmin4/servers.json:ro",
    ]
    assert set(compose["volumes"]) == {
        "postgres-data",
        "pgadmin-data",
        "kafka-data",
        "minio-data",
    }
    assert "healthcheck" in services["kafka"]
    assert "healthcheck" in services["minio"]
    assert "healthcheck" in services["postgres"]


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

    expected = {f"fyralis.v1.{stage}.{source}" for source in SOURCES for stage in STAGES}
    expected.add("fyralis.v1.raw.fireflies")
    expected.add("fyralis.v1.raw.gmail")
    expected.add("fyralis.v1.raw.google_calendar")
    expected.add("fyralis.v1.raw.telegram")
    assert len(topics) == len(set(topics)) == len(expected)
    assert set(topics) == expected


def test_minio_requires_external_synthetic_credentials_and_initializes_versioned_bucket() -> None:
    services = _compose()["services"]
    minio_environment = services["minio"]["environment"]
    init_environment = services["minio-init"]["environment"]

    required_user = "${FYRALIS_LOCAL_MINIO_ROOT_USER:?set a synthetic local MinIO user}"
    required_password = "${FYRALIS_LOCAL_MINIO_ROOT_PASSWORD:?set a synthetic local MinIO password}"
    assert minio_environment == {
        "MINIO_ROOT_USER": required_user,
        "MINIO_ROOT_PASSWORD": required_password,
    }
    assert init_environment == {
        "FYRALIS_LOCAL_MINIO_ROOT_USER": required_user,
        "FYRALIS_LOCAL_MINIO_ROOT_PASSWORD": required_password,
        "FYRALIS_LOCAL_RAW_BUCKET": "${FYRALIS_LOCAL_RAW_BUCKET:-fyralis-v1-raw}",
    }
    init_command = " ".join(services["minio-init"]["entrypoint"])
    assert "mb --ignore-existing" in init_command
    assert "version enable" in init_command

    source = (STACK / "compose.yaml").read_text(encoding="utf-8").casefold()
    for forbidden in ("minioadmin", "password123", "secret_access_key"):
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
