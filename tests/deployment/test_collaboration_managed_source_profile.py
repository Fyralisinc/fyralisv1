"""The local managed profile preserves app custody and separates three static sources."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2] / "deploy/local"
BASE = ROOT / "collaboration"
ROLES = {
    "onboarding",
    "poll",
    "raw",
    "evidence",
    "prethink",
    "webhook",
    "notion-aggregate",
    "document-routes",
    "document-projection",
}


def documents():
    return [
        doc
        for file in ("resources.yaml", "workloads.yaml")
        for doc in yaml.safe_load_all((BASE / file).read_text())
    ]


def index(docs):
    keys = [(doc["kind"], doc["metadata"]["name"]) for doc in docs]
    assert len(keys) == len(set(keys))
    return dict(zip(keys, docs, strict=True))


def pod(docs, role):
    return docs[("Deployment", "collaboration-" + role)]["spec"]["template"]["spec"]


def mounted_secrets(spec):
    volumes = {v["name"]: v for v in spec.get("volumes", [])}
    return {
        volumes[m["name"]]["secret"]["secretName"]: m
        for c in spec["containers"]
        for m in c.get("volumeMounts", [])
        if "secret" in volumes[m["name"]]
    }


def test_nine_role_candidate_preserves_apps_and_separates_three_static_source_credentials():
    docs = index(documents())
    assert {name for kind, name in docs if kind == "Deployment"} == {
        "collaboration-" + r for r in ROLES
    }
    assert not any(kind == "Secret" for kind, _ in docs)
    for role in ROLES:
        deployment = docs[("Deployment", "collaboration-" + role)]
        assert (
            deployment["spec"]["replicas"] == 1
        )  # Prepared static-source profile, never an apply instruction.
        spec = pod(docs, role)
        for c in spec["containers"] + spec.get("initContainers", []):
            assert c["image"] == (
                "fyralis-collaboration-qualification:v49"
                if role in {"onboarding", "poll"} and c["name"] == "role"
                else "fyralis-collaboration-qualification:v47"
                if role == "poll"
                else (
                    "fyralis-collaboration-qualification:v48"
                    if role == "raw"
                    else (
                        "fyralis-collaboration-qualification:v46"
                        if role in {"onboarding", "evidence", "prethink"}
                        else "fyralis-collaboration-qualification:v31"
                    )
                )
            )
        env = {v["name"]: v for v in spec["containers"][0]["env"]}
        assert env["FYRALIS_THINK_ENABLED"]["value"] == "false"
        assert env["FYRALIS_ROUTE_RELEASE_ENABLED"]["value"] == "false"
        secrets = mounted_secrets(spec)
        assert ("fireflies-api-token" in secrets) == (role in {"onboarding", "poll"})
        assert ("fireflies-webhook" in secrets) == (role in {"onboarding", "webhook"})
        for name, owners in {
            "grafana-api-token": {"onboarding", "poll"},
            "figma-api-token": {"onboarding", "poll"},
            "grafana-webhook": {"onboarding", "webhook"},
            "figma-webhook": {"onboarding"},
        }.items():
            assert (name in secrets) == (role in owners)
        for name in {
            "grafana-api-token",
            "grafana-webhook",
            "figma-api-token",
            "figma-webhook",
            "fireflies-api-token",
            "fireflies-webhook",
            "miro-app",
            "miro-token",
            "notion-app",
        } & secrets.keys():
            assert secrets[name]["readOnly"] is True
            assert "subPath" not in secrets[name]
        for c in spec["containers"] + spec.get("initContainers", []):
            for field in c.get("env", []):
                if any(
                    token in field["name"]
                    for token in ("DATABASE_URL", "PASSWORD", "TOKEN", "SECRET", "BOOTSTRAP")
                ):
                    assert "value" not in field
    for role in ("onboarding", "poll"):
        secrets = mounted_secrets(pod(docs, role))
        assert {"miro-app", "miro-token", "notion-app"} <= secrets.keys()
        assert secrets["fireflies-api-token"]["mountPath"] == "/var/run/secrets/fyralis/fireflies"
    for role in ("onboarding", "webhook"):
        assert (
            mounted_secrets(pod(docs, role))["fireflies-webhook"]["mountPath"]
            == "/var/run/secrets/fyralis/fireflies-webhook"
        )
    assert (
        next(m for m in pod(docs, "poll")["containers"][0]["volumeMounts"] if m["name"] == "state")[
            "readOnly"
        ]
        is True
    )


def test_only_onboarding_can_patch_new_static_credentials_and_current_app_roles_are_exact():
    docs = index(documents())
    allowed = {
        "onboarding": {
            "slack-app",
            "jira-publisher-app",
            "jira-token",
            "slack-token",
            "slack-signing-secret",
            "notion-token",
            "notion-webhook-signing",
            "miro-token",
            "fireflies-api-token",
            "fireflies-webhook",
            "grafana-api-token",
            "grafana-webhook",
            "figma-api-token",
            "figma-webhook",
            "discord-bot-token",
            "telegram-app-credentials",
            "ashby-api-token",
            "ashby-webhook",
            "hibob-service-user",
            "hibob-webhook",
        },
        "source-runtime": {"jira-token", "slack-token", "notion-token", "miro-token"},
        "notion-webhook": {"notion-webhook-signing"},
        "onboarding-miro-app": {"miro-app"},
        "onboarding-notion-app": {"notion-app"},
    }
    for name, names in allowed.items():
        rules = docs[("Role", name)]["rules"]
        assert len(rules) == 1 and set(rules[0]["resourceNames"]) == names
        assert rules[0]["apiGroups"] == [""] and rules[0]["resources"] == ["secrets"]
        assert rules[0]["verbs"] == ["patch"]
        subject = "onboarding" if name.startswith("onboarding") else name
        assert docs[("RoleBinding", name)]["subjects"] == [
            {"kind": "ServiceAccount", "name": subject, "namespace": "local-qualification"}
        ]
    assert {name for kind, name in docs if kind == "Role"} == allowed.keys()


def test_evidence_raw_get_credential_is_separate_and_document_roles_have_no_provider_or_s3():
    docs = index(documents())
    for role in ("evidence", "document-projection", "document-routes"):
        spec = pod(docs, role)
        assert spec["automountServiceAccountToken"] is False
        assert not mounted_secrets(spec)
        for c in spec["containers"] + spec.get("initContainers", []):
            assert not c.get("envFrom")
            for e in c.get("env", []):
                allowed_raw_env = (
                    {
                        "AWS_ACCESS_KEY_ID",
                        "AWS_SECRET_ACCESS_KEY",
                        "FYRALIS_RAW_S3_BUCKET",
                        "FYRALIS_RAW_S3_ENDPOINT_URL",
                        "FYRALIS_RAW_S3_REGION",
                        "FYRALIS_RAW_S3_ALLOW_INSECURE_HTTP",
                        "FYRALIS_RAW_S3_RETENTION_CLASS",
                    }
                    if role == "evidence" and c["name"] == "role"
                    else set()
                )
                if e["name"] not in allowed_raw_env:
                    assert not any(
                        word in e["name"]
                        for word in ("S3_", "AWS_", "DWD", "API_TOKEN", "SIGNING_SECRET")
                    )
                if e["name"].startswith("AWS_"):
                    assert e["valueFrom"]["secretKeyRef"] == {
                        "name": "evidence-raw-reader",
                        "key": e["name"],
                    }
                ref = e.get("valueFrom", {}).get("secretKeyRef")
                if ref:
                    allowed = (
                        {
                            "evidence-runtime",
                            "prethink-runtime",
                            "transport-runtime",
                            "evidence-raw-reader",
                        }
                        if role == "evidence"
                        else {"document-routes-runtime", "transport-runtime"}
                    )
                    assert ref["name"] in allowed
                    if ref["name"] == "transport-runtime":
                        assert ref["key"] in {
                            "FYRALIS_KAFKA_CLUSTER_ID",
                            "FYRALIS_RAW_KAFKA_ALLOW_INSECURE_PLAINTEXT",
                            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS",
                            "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL",
                            "LOCAL_KAFKA_IP",
                            "FYRALIS_EVIDENCE_CONSUMER_GROUP",
                            *(allowed_raw_env - {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"}),
                        }
    evidence_env = {e["name"]: e for e in pod(docs, "evidence")["containers"][0]["env"]}
    assert {e for e in evidence_env if e.startswith("AWS_")} == {
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
    }
    assert {e for e in evidence_env if e.startswith("FYRALIS_RAW_S3_")} == {
        "FYRALIS_RAW_S3_BUCKET",
        "FYRALIS_RAW_S3_ENDPOINT_URL",
        "FYRALIS_RAW_S3_REGION",
        "FYRALIS_RAW_S3_ALLOW_INSECURE_HTTP",
        "FYRALIS_RAW_S3_RETENTION_CLASS",
    }
    poll_env = {e["name"]: e for e in pod(docs, "poll")["containers"][0]["env"]}
    assert poll_env["FYRALIS_FIREFLIES_BACKFILL_DAYS"] == {
        "name": "FYRALIS_FIREFLIES_BACKFILL_DAYS",
        "value": "30",
    }
    projection = pod(docs, "document-projection")["containers"][0]
    assert projection["args"] == ["document-projection"]
    env = {e["name"]: e for e in projection["env"]}
    assert (
        env["FYRALIS_DOCUMENT_PROJECTION_CONSUMER_GROUP"]["value"]
        == "fyralis-collaboration-document-projection-v1"
    )
    assert env["FYRALIS_DATABASE_URL"]["valueFrom"]["secretKeyRef"] == {
        "name": "document-routes-runtime",
        "key": "FYRALIS_DATABASE_URL",
    }
    assert pod(docs, "document-routes")["containers"][0]["args"] == ["document-routes"]


@pytest.mark.skipif("FYRALIS_KUBECTL" not in os.environ, reason="requires pinned kubectl kustomize")
def test_base_and_empty_slot_bootstrap_profiles_render_one_shared_managed_spec():
    literal = index(documents())
    for profile, slots in (
        ("collaboration", set()),
        ("collaboration-notion-app-bootstrap", {"notion-app"}),
        (
            "collaboration-chat-hr-bootstrap",
            {
                "discord-bot-token",
                "telegram-app-credentials",
                "ashby-api-token",
                "ashby-webhook",
                "hibob-service-user",
                "hibob-webhook",
            },
        ),
        ("collaboration-miro-app-bootstrap", {"notion-app", "miro-app", "miro-token"}),
    ):
        rendered = index(
            list(
                yaml.safe_load_all(
                    subprocess.check_output(
                        [os.environ["FYRALIS_KUBECTL"], "kustomize", str(ROOT / profile)]
                    )
                )
            )
        )
        assert {name for kind, name in rendered if kind == "Secret"} == slots
        for key, value in literal.items():
            assert rendered[key] == value
        for name in slots:
            assert rendered[("Secret", name)].get("data") == {}
        for role in ROLES:
            spec = pod(rendered, role)
            for c in spec["containers"] + spec.get("initContainers", []):
                names = [m["name"] for m in c.get("volumeMounts", [])]
                assert len(names) == len(set(names))


def test_evidence_keeps_approved_consumer_group_checkpoint_identity_without_default_fallback():
    docs = index(documents())
    evidence = pod(docs, "evidence")["containers"][0]
    env = {field["name"]: field for field in evidence["env"]}
    for name in (
        "FYRALIS_EVIDENCE_CONSUMER_GROUP",
        "FYRALIS_KAFKA_CLUSTER_ID",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL",
        "FYRALIS_RAW_KAFKA_ALLOW_INSECURE_PLAINTEXT",
    ):
        assert env[name] == {
            "name": name,
            "valueFrom": {"secretKeyRef": {"name": "transport-runtime", "key": name}},
        }
    assert not evidence.get("envFrom")
    projection_env = {
        e["name"]: e for e in pod(docs, "document-projection")["containers"][0]["env"]
    }
    assert projection_env["FYRALIS_DOCUMENT_PROJECTION_CONSUMER_GROUP"]["value"] == (
        "fyralis-collaboration-document-projection-v1"
    )
