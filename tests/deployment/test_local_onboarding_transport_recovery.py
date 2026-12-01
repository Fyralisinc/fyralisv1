"""Restart recovery changes addresses, never provider credentials or transport policy."""

import pytest
from psycopg.conninfo import conninfo_to_dict

from scripts.recover_local_onboarding_transport import (
    DATABASE_SECRETS,
    deployment_secret_references,
    transport_updates,
)


def values():
    return {
        **{
            name: {
                "FYRALIS_DATABASE_URL": "postgresql://role:private@172.21.0.4:5432/lab?sslmode=disable"
            }
            for name in DATABASE_SECRETS
        },
        "transport-runtime": {
            "LOCAL_KAFKA_IP": "172.21.0.7",
            "FYRALIS_RAW_S3_ENDPOINT_URL": "http://172.21.0.8:9000",
            "AWS_SECRET_ACCESS_KEY": "do-not-change",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "localhost:19092",
        },
    }


def test_address_drift_correction_and_second_run_noop():
    before = values()
    changed = transport_updates(
        before, database_ip="172.21.0.5", kafka_ip="172.21.0.2", storage_ip="172.21.0.6"
    )
    assert set(changed) == {*DATABASE_SECRETS, "transport-runtime"}
    for name in DATABASE_SECRETS:
        old = conninfo_to_dict(before[name]["FYRALIS_DATABASE_URL"])
        new = conninfo_to_dict(changed[name]["FYRALIS_DATABASE_URL"])
        assert new == {**old, "host": "172.21.0.5"}
    assert changed["transport-runtime"] == {
        "LOCAL_KAFKA_IP": "172.21.0.2",
        "FYRALIS_RAW_S3_ENDPOINT_URL": "http://172.21.0.6:9000",
    }
    for name, fields in changed.items():
        before[name].update(fields)
    assert (
        transport_updates(
            before, database_ip="172.21.0.5", kafka_ip="172.21.0.2", storage_ip="172.21.0.6"
        )
        == {}
    )
    assert before["transport-runtime"]["AWS_SECRET_ACCESS_KEY"] == "do-not-change"
    assert before["transport-runtime"]["FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS"] == "localhost:19092"


def test_public_address_rejected_before_mutation():
    with pytest.raises(ValueError):
        transport_updates(
            values(), database_ip="8.8.8.8", kafka_ip="172.21.0.2", storage_ip="172.21.0.6"
        )


def test_original_github_runtime_credentials_correct_and_replay_without_changes():
    names = ("local-runtime", "local-code-runtime")
    before = values()
    before.update(
        {
            name: {"FYRALIS_DATABASE_URL": before[DATABASE_SECRETS[0]]["FYRALIS_DATABASE_URL"]}
            for name in names
        }
    )
    before["local-code-runtime"]["FYRALIS_DATABASE_URL"] = (
        "host=172.21.0.4 dbname=lab user=code password=private sslmode=disable"
    )
    changed = transport_updates(
        before,
        database_ip="172.21.0.11",
        kafka_ip="172.21.0.3",
        storage_ip="172.21.0.5",
        database_secrets=names,
    )
    assert set(changed) == {*names, "transport-runtime"}
    for name in names:
        assert conninfo_to_dict(changed[name]["FYRALIS_DATABASE_URL"]) == {
            **conninfo_to_dict(before[name]["FYRALIS_DATABASE_URL"]),
            "host": "172.21.0.11",
        }
    for name, fields in changed.items():
        before[name].update(fields)
    assert not transport_updates(
        before,
        database_ip="172.21.0.11",
        kafka_ip="172.21.0.3",
        storage_ip="172.21.0.5",
        database_secrets=names,
    )


def test_all_active_environment_binding_styles_are_restarted():
    assert deployment_secret_references(
        {
            "containers": [
                {
                    "envFrom": [
                        {"secretRef": {"name": "local-runtime"}},
                        {"configMapRef": {"name": "ignored"}},
                    ]
                }
            ],
            "initContainers": [
                {
                    "env": [
                        {
                            "name": "DB",
                            "valueFrom": {
                                "secretKeyRef": {
                                    "name": "local-code-runtime",
                                    "key": "FYRALIS_DATABASE_URL",
                                }
                            },
                        }
                    ]
                }
            ],
        }
    ) == {"local-runtime", "local-code-runtime"}


def test_shared_lab_keeps_its_original_qualification_broker():
    from scripts.recover_local_onboarding_transport import LEGACY_CONTAINERS

    assert LEGACY_CONTAINERS["local-qualification"] == {
        "postgres": "fyralis-onboarding-live-postgres",
        "kafka": "fyralis-github-live-kafka",
        "s3": "fyralis-v1-ingestion-local-s3-1",
    }
