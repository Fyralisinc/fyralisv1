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


@pytest.mark.parametrize(
    "failure", [None, "identity", "mounts", "permission", "empty_credential", "moved"]
)
def test_native_recovery_preflight_precedes_mutation_and_corrected_retry(
    tmp_path, monkeypatch, failure
):
    import base64
    import copy
    import json
    import sys
    from types import SimpleNamespace

    import boto3

    from scripts import recover_local_onboarding_transport as recovery

    original = {
        "Id": "original-object-store",
        "State": {"Running": True},
        "Mounts": [{"Type": "volume", "Name": "original", "Destination": "/data"}],
        "NetworkSettings": {"Networks": {"kind": {"IPAddress": "172.21.0.2"}}},
    }
    identity = tmp_path / "identity.json"
    identity.write_text(
        json.dumps({"object_container_id": original["Id"], "mounts": original["Mounts"]})
    )
    stored = values()
    for name in ("local-runtime", "local-code-runtime"):
        stored[name] = dict(stored[DATABASE_SECRETS[0]])
    stored["transport-runtime"].update(
        {
            "FYRALIS_RAW_S3_ENDPOINT_URL": "http://172.21.0.10:9000",
            "AWS_ACCESS_KEY_ID": "existing-key",
            "FYRALIS_RAW_S3_BUCKET": "original-bucket",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
        }
    )
    events = []
    mode = [failure]
    inspections = [0]

    def run(command, **kwargs):
        if command[:2] == ["docker", "inspect"]:
            container = copy.deepcopy(original)
            if command[-1] == "fyralis-v1-ingestion-local-s3-1":
                inspections[0] += 1
                if mode[0] == "identity":
                    container["Id"] = "replacement-with-same-name"
                if mode[0] == "mounts":
                    container["Mounts"][0]["Name"] = "different-data"
                if mode[0] == "moved" and inspections[0] > 1:
                    container["NetworkSettings"]["Networks"]["kind"]["IPAddress"] = "172.21.0.9"
            return SimpleNamespace(returncode=0, stdout=json.dumps([container]).encode())
        if "get" in command:
            index = command.index("get")
            if command[index + 1] == "secret":
                data = {
                    k: base64.b64encode(v.encode()).decode()
                    for k, v in stored[command[index + 2]].items()
                }
                result = {"data": data}
            else:
                result = {
                    "items": [
                        {
                            "metadata": {"name": "raw"},
                            "spec": {
                                "template": {
                                    "spec": {
                                        "containers": [
                                            {
                                                "envFrom": [
                                                    {"secretRef": {"name": "transport-runtime"}}
                                                ]
                                            }
                                        ]
                                    }
                                }
                            },
                        },
                        {
                            "metadata": {"name": "code"},
                            "spec": {
                                "template": {
                                    "spec": {
                                        "containers": [
                                            {
                                                "env": [
                                                    {
                                                        "valueFrom": {
                                                            "secretKeyRef": {
                                                                "name": "transport-runtime",
                                                                "key": "FYRALIS_RAW_S3_ENDPOINT_URL",
                                                            }
                                                        }
                                                    }
                                                ]
                                            }
                                        ]
                                    }
                                }
                            },
                        },
                    ]
                }
            return SimpleNamespace(returncode=0, stdout=json.dumps(result).encode())
        events.append(command)
        if "patch" in command:
            patch = json.loads(kwargs["input"])["data"]
            stored[command[command.index("secret") + 1]].update(
                {k: base64.b64decode(v).decode() for k, v in patch.items()}
            )
        return SimpleNamespace(returncode=0, stdout=b"{}")

    class Client:
        def head_bucket(self, *, Bucket):
            assert Bucket == "original-bucket"
            events.append("authenticated-original-head")
            if mode[0] == "permission":
                raise RuntimeError("secret-bearing-provider-error")

        def close(self):
            pass

    def client(service, **kwargs):
        assert kwargs["endpoint_url"] == "http://172.21.0.2:9000"
        assert kwargs["aws_access_key_id"] == "existing-key"
        assert kwargs["aws_secret_access_key"] == "do-not-change"
        return Client()

    monkeypatch.setattr(recovery.subprocess, "run", run)
    monkeypatch.setattr(boto3, "client", client)
    receipt = tmp_path / "receipt.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "recover",
            "--namespace",
            "fyralis-github",
            "--kubeconfig",
            "unused",
            "--receipt",
            str(receipt),
            "--object-store-identity",
            str(identity),
            "--apply",
        ],
    )
    if failure:
        if failure == "empty_credential":
            stored["transport-runtime"]["AWS_ACCESS_KEY_ID"] = ""
        with pytest.raises(RuntimeError) as error:
            recovery.main()
        assert "secret-bearing" not in str(error.value)
        assert not receipt.exists()
        assert not any(isinstance(e, list) for e in events)
        mode[0] = None
        stored["transport-runtime"]["AWS_ACCESS_KEY_ID"] = "existing-key"
        inspections[0] = 0
        events.clear()
    recovery.main()
    assert events[0] == "authenticated-original-head"
    result = json.loads(receipt.read_text())
    assert set(result["affected_deployments"]) == {"raw", "code"}
    assert stored["transport-runtime"]["AWS_SECRET_ACCESS_KEY"] == "do-not-change"
    assert result["object_store_preflight_passed"]
    assert not result["activation_changed"]
    receipt.unlink()
    events.clear()
    recovery.main()
    assert events == ["authenticated-original-head"]
    assert json.loads(receipt.read_text())["changed_infrastructure_fields"] == {}
