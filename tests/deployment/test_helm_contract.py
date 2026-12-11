from __future__ import annotations

import json
import os
import re
from copy import deepcopy
from pathlib import Path

import pytest

import scripts.check_deployment as deployment_checker
from fyralis import __version__
from fyralis.app.commands import ROLE_SPECS, CredentialClass, RuntimeRole
from fyralis.app.release import APPROVED_COMMANDS
from scripts.check_deployment import (
    EXPECTED_HELM_VERSION,
    parse_rendered_documents,
    render_chart,
    validate_rendered_documents,
)

ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / "deploy" / "helm" / "fyralis"
ALL_ROLES = ROOT / "tests" / "deployment" / "fixtures" / "helm" / "all-roles.values.json"


def _json(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _write_values(tmp_path: Path, value: dict[str, object]) -> Path:
    path = tmp_path / "values.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def _assert_closed_schema(value: object) -> None:
    if isinstance(value, dict):
        if value.get("type") == "object":
            assert value.get("additionalProperties") is False
        for nested in value.values():
            _assert_closed_schema(nested)
    elif isinstance(value, list):
        for nested in value:
            _assert_closed_schema(nested)


def test_chart_defaults_are_strict_digest_pinned_and_fully_off() -> None:
    chart = _json(CHART / "Chart.yaml")
    values = _json(CHART / "values.yaml")
    schema = _json(CHART / "values.schema.json")
    validation = _json(CHART / "validation.json")

    assert chart == {
        "apiVersion": "v2",
        "name": "fyralis",
        "description": "Fail-closed Fyralis V1 role-isolation deployment contract",
        "type": "application",
        "version": "0.1.0",
        "appVersion": __version__,
    }
    assert values["image"] == {
        "repository": "ghcr.io/fyralisinc/fyralis",
        "digest": "",
    }
    assert values["gates"] == {
        "sourceIntake": False,
        "routeRelease": False,
        "think": False,
    }
    assert set(values["roles"]) == {
        "webhookApi",
        "pollBackfill",
        "rawNormalizer",
        "evidenceCoordinator",
        "notionAggregate",
        "documentProjection",
        "documentRoutes",
        "identityRepairRedrive",
        "codeIndex",
        "assimilation",
        "reconciliation",
    }
    for role in values["roles"].values():
        assert role["enabled"] is False
        assert role["replicas"] == 0
        assert role["autoscaling"]["enabled"] is False
        assert role["podDisruptionBudget"]["enabled"] is False
        assert role["resources"]["requests"].keys() == {"cpu", "memory"}
        assert role["resources"]["limits"].keys() == {"cpu", "memory"}
    assert values["migration"]["enabled"] is False
    assert values["migration"]["databaseConnectionsPerPod"] == 1
    assert values["migration"]["resources"]["requests"].keys() == {"cpu", "memory"}
    assert values["migration"]["resources"]["limits"].keys() == {"cpu", "memory"}
    assert schema["additionalProperties"] is False
    assert schema["properties"]["image"]["properties"]["repository"] == {
        "const": "ghcr.io/fyralisinc/fyralis"
    }
    assert schema["properties"]["image"]["properties"]["digest"]["pattern"] == (
        "^sha256:[a-f0-9]{64}$"
    )
    _assert_closed_schema(schema)
    assert validation["helmVersion"] == EXPECTED_HELM_VERSION
    assert validation["archiveSha256"]
    assert validation["binarySha256"]

    notion = values["roles"]["notionAggregate"]
    assert notion["enabled"] is False
    assert notion["replicas"] == 0
    assert notion["databaseConnectionsPerPod"] == 1
    assert notion["runtime"] == {
        "sourceOnboardingConfigMapName": "",
        "sourceOnboardingConfigMapKey": "source-onboarding.json",
        "databaseNetwork": {"namespace": "", "podLabel": ""},
        "rawTransportNetwork": {"namespace": "", "podLabel": ""},
        "rawCustodyNetwork": {"namespace": "", "podLabel": ""},
        "rawKafkaBootstrapServers": "",
        "rawKafkaSecurityProtocol": "SSL",
        "rawKafkaSaslMechanism": "PLAIN",
        "rawKafkaSaslUsername": "",
        "rawS3Bucket": "",
        "rawS3EndpointUrl": "",
        "rawS3Region": "",
        "rawS3AddressingStyle": "path",
        "rawS3RetentionClass": "",
        "rawS3ServerSideEncryption": "",
        "rawS3KmsKeyId": "",
        "consumerGroupId": "fyralis-notion-aggregate-v1",
        "databaseConnectTimeoutSeconds": 10,
    }
    assert "notionAggregate" in schema["properties"]["roles"]["required"]
    assert schema["properties"]["roles"]["properties"]["notionAggregate"] == {
        "$ref": "#/$defs/notionAggregateRole"
    }
    normalizer = values["roles"]["rawNormalizer"]
    assert normalizer["databaseConnectionsPerPod"] == 1
    assert normalizer["runtime"]["consumerGroupId"] == ("fyralis-source-normalizer-v1")
    assert schema["properties"]["roles"]["properties"]["rawNormalizer"] == {
        "$ref": "#/$defs/sourceNormalizerRole"
    }
    webhook = values["roles"]["webhookApi"]
    assert webhook["databaseConnectionsPerPod"] == 1
    assert webhook["runtime"]["listenHost"] == "0.0.0.0"
    assert webhook["runtime"]["listenPort"] == 8788
    assert schema["properties"]["roles"]["properties"]["webhookApi"] == {
        "$ref": "#/$defs/sourceWebhookRole"
    }


def test_chart_source_has_no_override_escape_hatch_or_donor_reference() -> None:
    source = "\n".join(path.read_text() for path in sorted(CHART.rglob("*")) if path.is_file())
    from scripts.check_release import approved_notion_state_init_source

    approved = approved_notion_state_init_source(source)
    assert approved is not None
    lowered = source.replace(approved, "", 1).casefold()

    for forbidden in (
        "fyraliscore",
        "services/",
        "lib.shared",
        "lib.observability",
        "extraenv",
        "envfrom",
        "extrasecret",
        "extravolume",
        "extracontainer",
        "hostnetwork",
        "hostpid",
        "hostipc",
        "privileged",
        '"/bin/sh"',
        '"/bin/bash"',
        '"-c"',
        "curl",
        "wget",
        "apt-get",
        "apk add",
        "tdnf install",
    ):
        assert forbidden not in lowered
    assert "standalone think" not in lowered


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_source_onboarding_is_one_tls_isolated_exact_secret_writer(tmp_path: Path) -> None:
    values = {
        "image": {
            "digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        },
        "sourceOnboarding": {
            "enabled": True,
            "replicas": 1,
            "configMapName": "source-onboarding",
            "databaseSecretName": "source-database",
            "passwordHashSecretName": "source-password",
            "tlsSecretName": "source-tls",
            "stateClaimName": "source-state",
            "credentialSecrets": [
                {
                    "name": "source-jira",
                    "key": "credential",
                    "mountPath": "/var/run/secrets/fyralis/sources/jira/credential",
                }
            ],
            "ingressNetwork": {"namespace": "ingress", "podLabel": "gateway"},
            "databaseNetwork": {"namespace": "database", "podLabel": "postgres"},
            "providerNetwork": {"namespace": "egress", "podLabel": "https-proxy"},
        },
    }
    rendered = render_chart(
        Path(os.environ["FYRALIS_HELM"]), CHART, _write_values(tmp_path, values)
    )
    documents = parse_rendered_documents(rendered)

    assert validate_rendered_documents(documents) == []
    by_kind = {}
    for document in documents:
        if document.get("metadata", {}).get("labels", {}).get("fyralis.io/role") == (
            "source-onboarding"
        ):
            by_kind[document["kind"]] = document
    assert set(by_kind) == {
        "Deployment",
        "NetworkPolicy",
        "Role",
        "RoleBinding",
        "Service",
        "ServiceAccount",
    }
    assert not any(document["kind"] == "Secret" for document in documents)
    deployment = by_kind["Deployment"]
    assert deployment["spec"]["replicas"] == 1
    assert deployment["spec"]["strategy"] == {"type": "Recreate"}
    pod = deployment["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is True
    container = pod["containers"][0]
    assert container["command"][0:2] == ["fyralis", "source-onboarding"]
    auth = next(e for e in container["env"] if e["name"] == "FYRALIS_SOURCE_ADMIN_PASSWORD_HASH")
    assert auth["valueFrom"]["secretKeyRef"] == {"name": "source-password", "key": "password-hash"}
    assert not any(
        e["name"] == "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN" for e in container["env"]
    )
    downgraded = deepcopy(documents)
    downgraded_container = next(
        d
        for d in downgraded
        if d["kind"] == "Deployment"
        and d["metadata"]["labels"].get("fyralis.io/role") == "source-onboarding"
    )["spec"]["template"]["spec"]["containers"][0]
    next(
        e for e in downgraded_container["env"] if e["name"] == "FYRALIS_SOURCE_ADMIN_PASSWORD_HASH"
    )["name"] = "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN"
    assert "source-onboarding environment is not exact" in validate_rendered_documents(downgraded)
    assert all(
        mount.get("readOnly") is True
        for mount in container["volumeMounts"]
        if mount["name"] != "state"
    )
    assert by_kind["Role"]["rules"] == [
        {
            "apiGroups": [""],
            "resources": ["secrets"],
            "resourceNames": ["source-jira"],
            "verbs": ["patch"],
        }
    ]


def test_notion_aggregate_chart_contract_is_explicit_and_uses_no_provider_or_model_secret() -> None:
    deployments = (CHART / "templates" / "deployments.yaml").read_text(encoding="utf-8")

    assert '"key" "notionAggregate"' in deployments
    assert '"name" "notion-aggregate"' in deployments
    assert '"commandRole" "evidence-coordinator"' in deployments
    assert 'value: "notion-aggregate"' in deployments
    for name in (
        "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL",
        "FYRALIS_RAW_KAFKA_SASL_MECHANISM",
        "FYRALIS_RAW_KAFKA_SASL_USERNAME",
        "FYRALIS_NOTION_AGGREGATE_CONSUMER_GROUP_ID",
        "FYRALIS_RAW_S3_BUCKET",
        "FYRALIS_RAW_S3_ENDPOINT_URL",
        "FYRALIS_RAW_S3_REGION",
        "FYRALIS_RAW_S3_ADDRESSING_STYLE",
        "FYRALIS_RAW_S3_RETENTION_CLASS",
        "FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION",
        "FYRALIS_RAW_S3_KMS_KEY_ID",
        "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
    ):
        assert name in deployments
    assert "FYRALIS_DATABASE_URL" in deployments
    assert "FYRALIS_RAW_TRANSPORT_CREDENTIAL" in deployments
    notion_definition = deployments.split('"key" "notionAggregate"', 1)[1].split(
        '"key" "documentProjection"', 1
    )[0]
    assert "FYRALIS_SOURCE_CREDENTIAL" not in notion_definition
    assert "FYRALIS_MODEL_CREDENTIAL" not in notion_definition


def test_document_projection_chart_contract_is_independently_supervised() -> None:
    deployments = (CHART / "templates" / "deployments.yaml").read_text(encoding="utf-8")
    network = (CHART / "templates" / "networkpolicies.yaml").read_text(encoding="utf-8")

    assert '"key" "documentProjection"' in deployments
    assert '"name" "document-projection"' in deployments
    assert 'value: "document-projection"' in deployments
    for name in (
        "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD",
        "FYRALIS_SOURCE_ONBOARDING_CONFIG",
        "FYRALIS_DOCUMENT_PROJECTION_CONSUMER_GROUP",
        "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL",
        "FYRALIS_DATABASE_URL",
    ):
        assert name in deployments
    assert "documentProjection.runtime.databaseNetwork" in network
    assert "documentProjection.runtime.normalizedTransportNetwork" in network


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_source_poll_chart_mounts_exact_authority_and_bounded_egress() -> None:
    rendered = render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, ALL_ROLES)
    documents = parse_rendered_documents(rendered)
    selected = [
        item
        for item in documents
        if item.get("metadata", {}).get("labels", {}).get("fyralis.io/role") == "poll-backfill"
    ]
    by_kind = {item["kind"]: item for item in selected}
    assert {"Deployment", "NetworkPolicy", "Role", "RoleBinding", "ServiceAccount"} <= set(by_kind)
    pod = by_kind["Deployment"]["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is True
    assert {item["name"] for item in pod["volumes"]} == {
        "source-onboarding-configuration",
        "source-onboarding-state",
        "source-credential-0",
    }
    container = pod["containers"][0]
    by_name = {item["name"]: item for item in container["env"]}
    assert by_name["FYRALIS_DATABASE_CONNECTIONS_PER_POD"]["value"] == "2"
    assert by_name["FYRALIS_JIRA_BACKFILL_DAYS"]["value"] == "90"
    assert "FYRALIS_MODEL_CREDENTIAL" not in by_name
    assert by_kind["Role"]["rules"] == [
        {
            "apiGroups": [""],
            "resources": ["secrets"],
            "resourceNames": ["fyralis-contract-poll-backfill-source"],
            "verbs": ["patch"],
        }
    ]
    egress = by_kind["NetworkPolicy"]["spec"]["egress"]
    assert len(egress) == 5
    assert by_kind["NetworkPolicy"]["spec"]["ingress"] == []


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_source_normalizer_mounts_read_only_authority_and_bounded_egress() -> None:
    rendered = render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, ALL_ROLES)
    documents = parse_rendered_documents(rendered)
    selected = [
        item
        for item in documents
        if item.get("metadata", {}).get("labels", {}).get("fyralis.io/role") == "raw-normalizer"
    ]
    by_kind = {item["kind"]: item for item in selected}
    pod = by_kind["Deployment"]["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    assert {item["name"] for item in pod["volumes"]} == {
        "source-onboarding-configuration",
        "source-onboarding-state",
    }
    container = pod["containers"][0]
    mounts = {item["name"]: item for item in container["volumeMounts"]}
    assert mounts["source-onboarding-configuration"]["readOnly"] is True
    assert mounts["source-onboarding-state"]["readOnly"] is True
    by_name = {item["name"]: item for item in container["env"]}
    assert by_name["FYRALIS_DATABASE_CONNECTIONS_PER_POD"]["value"] == "1"
    assert by_name["FYRALIS_RAW_NORMALIZER_CONSUMER_GROUP"]["value"] == (
        "fyralis-source-normalizer-v1"
    )
    assert "FYRALIS_SOURCE_CREDENTIAL" not in by_name
    assert len(by_kind["NetworkPolicy"]["spec"]["egress"]) == 5
    assert by_kind["NetworkPolicy"]["spec"]["ingress"] == []


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_github_webhook_role_has_exact_ingress_secret_and_database_authority() -> None:
    rendered = render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, ALL_ROLES)
    documents = parse_rendered_documents(rendered)
    selected = [
        item
        for item in documents
        if item.get("metadata", {}).get("labels", {}).get("fyralis.io/role") == "webhook-api"
    ]
    by_kind = {item["kind"]: item for item in selected}
    pod = by_kind["Deployment"]["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    assert {item["name"] for item in pod["volumes"]} == {
        "source-onboarding-configuration",
        "source-onboarding-state",
        "source-credential-0",
        "source-credential-1",
        "source-credential-2",
        "source-credential-3",
    }
    container = pod["containers"][0]
    mounts = {item["name"]: item for item in container["volumeMounts"]}
    assert mounts["source-onboarding-configuration"]["readOnly"] is True
    assert mounts["source-onboarding-state"]["readOnly"] is True
    assert mounts["source-credential-0"]["readOnly"] is True
    assert mounts["source-credential-1"]["readOnly"] is True
    assert mounts["source-credential-2"]["readOnly"] is True
    assert mounts["source-credential-3"]["readOnly"] is True
    by_name = {item["name"]: item for item in container["env"]}
    assert by_name["FYRALIS_DATABASE_CONNECTIONS_PER_POD"]["value"] == "1"
    assert by_name["FYRALIS_WEBHOOK_LISTEN_PORT"]["value"] == "8788"
    assert "FYRALIS_DATABASE_URL" in by_name
    assert "FYRALIS_SOURCE_CREDENTIAL" not in by_name
    assert "FYRALIS_RAW_CUSTODY_CREDENTIAL" in by_name
    assert "FYRALIS_RAW_TRANSPORT_CREDENTIAL" in by_name
    assert by_kind["Service"]["spec"] == {
        "type": "ClusterIP",
        "selector": {
            "app.kubernetes.io/name": "fyralis",
            "app.kubernetes.io/instance": "fyralis-contract",
            "fyralis.io/role": "webhook-api",
        },
        "ports": [{"name": "http", "port": 80, "targetPort": 8788, "protocol": "TCP"}],
    }
    policy = by_kind["NetworkPolicy"]["spec"]
    assert len(policy["ingress"]) == 1
    assert len(policy["egress"]) == 4


def test_deployment_check_rejects_manifest_changed_during_validation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    manifest = tmp_path / "release-manifest.json"
    wheel = tmp_path / "release.whl"
    sbom = tmp_path / "sbom.json"
    scan = tmp_path / "scan.json"
    values = tmp_path / "values.json"
    helm = tmp_path / "helm"
    for path in (wheel, sbom, scan, values, helm):
        path.write_bytes(b"fixture")
    source_identity = ("a" * 40, "b" * 64)
    manifest.write_text(
        json.dumps(
            {
                "source": {"revision": source_identity[0], "tree_digest": source_identity[1]},
                "locks": {
                    "uv": __import__("hashlib").sha256((ROOT / "uv.lock").read_bytes()).hexdigest()
                },
                "image": {
                    "repository": "ghcr.io/fyralisinc/fyralis",
                    "digest": "sha256:" + "a" * 64,
                },
            }
        ),
        encoding="utf-8",
    )
    calls = 0

    def check_artifacts(*_args: object, **_kwargs: object) -> list[str]:
        nonlocal calls
        calls += 1
        if calls == 1:
            manifest.write_text("{}", encoding="utf-8")
        return []

    monkeypatch.setattr(deployment_checker, "validate_release_manifest", lambda _value: None)
    monkeypatch.setattr(deployment_checker, "verify_signed_release", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(deployment_checker, "check_manifest_artifacts", check_artifacts)
    monkeypatch.setattr(
        deployment_checker, "current_source_identity", lambda _root: source_identity
    )
    monkeypatch.setattr(deployment_checker, "render_chart", lambda *_args, **_kwargs: "")
    monkeypatch.setattr(deployment_checker, "parse_rendered_documents", lambda _rendered: [])
    monkeypatch.setattr(
        deployment_checker,
        "validate_rendered_documents",
        lambda _documents, *, expected_image=None: [],
    )

    result = deployment_checker.main(
        [
            "--helm",
            str(helm),
            "--values",
            str(values),
            "--manifest",
            str(manifest),
            "--signature-bundle",
            str(tmp_path / "manifest.sigstore.json"),
            "--wheel",
            str(wheel),
            "--sbom",
            str(sbom),
            "--scan-report",
            str(scan),
        ]
    )

    assert result == 1


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_pinned_helm_render_proves_role_and_secret_isolation() -> None:
    rendered = render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, ALL_ROLES)
    documents = parse_rendered_documents(rendered)

    assert validate_rendered_documents(documents) == []
    deployments = {
        doc["metadata"]["labels"]["fyralis.io/role"]: doc
        for doc in documents
        if doc["kind"] == "Deployment"
    }
    assert set(deployments) == {role.value for role in RuntimeRole} | {
        "notion-aggregate",
        "document-projection",
        "document-routes",
    }
    assert all(doc["spec"]["replicas"] == 1 for doc in deployments.values())
    assert "think" not in deployments
    assert {
        role
        for role, doc in deployments.items()
        if doc["metadata"]["labels"].get("fyralis.io/think-bearing") == "true"
    } == {RuntimeRole.ASSIMILATION.value, RuntimeRole.RECONCILIATION.value}

    for role, deployment in deployments.items():
        assert deployment["metadata"]["labels"]["app.kubernetes.io/version"] == __version__
        assert (
            deployment["spec"]["template"]["metadata"]["labels"]["app.kubernetes.io/version"]
            == __version__
        )
        container = deployment["spec"]["template"]["spec"]["containers"][0]
        assert " ".join(container["command"]) in APPROVED_COMMANDS
        secret_classes = {
            item["name"].removeprefix("FYRALIS_").removesuffix("_CREDENTIAL").casefold()
            for item in container["env"]
            if item["name"].endswith("_CREDENTIAL")
        }
        if any(item["name"] == "FYRALIS_DATABASE_URL" for item in container["env"]):
            secret_classes.add(CredentialClass.DATABASE.value)
        if role == "notion-aggregate":
            assert secret_classes == {"database", "raw_transport"}
            by_name = {item["name"]: item for item in container["env"]}
            assert container["command"] == ["fyralis", "role", "run", "evidence-coordinator"]
            assert by_name["FYRALIS_ROLE"]["value"] == "evidence-coordinator"
            assert by_name["FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD"]["value"] == ("notion-aggregate")
            assert {
                "AWS_ACCESS_KEY_ID",
                "AWS_SECRET_ACCESS_KEY",
            }.issubset(by_name)
            assert "FYRALIS_SOURCE_CREDENTIAL" not in by_name
            assert "FYRALIS_MODEL_CREDENTIAL" not in by_name
        elif role == "document-routes":
            assert secret_classes == {"database"}
            by_name = {item["name"]: item for item in container["env"]}
            assert by_name["FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD"]["value"] == "document-routes"
            assert by_name["FYRALIS_DATABASE_URL"]["valueFrom"]["secretKeyRef"]["name"].endswith(
                "document-projection-database"
            )
            assert "FYRALIS_SOURCE_CREDENTIAL" not in by_name
            assert "FYRALIS_MODEL_CREDENTIAL" not in by_name
        elif role == "document-projection":
            assert secret_classes == {"database", "normalized_transport"}
            by_name = {item["name"]: item for item in container["env"]}
            assert container["command"] == [
                "fyralis",
                "role",
                "run",
                "evidence-coordinator",
            ]
            assert by_name["FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD"]["value"] == (
                "document-projection"
            )
            assert "FYRALIS_SOURCE_CREDENTIAL" not in by_name
            assert "FYRALIS_MODEL_CREDENTIAL" not in by_name
        elif role == "code-index":
            assert secret_classes == {"database"}
            env = {item["name"]: item for item in container["env"]}
            assert {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"} <= set(env)
            assert "FYRALIS_SOURCE_CREDENTIAL" not in env
            assert "FYRALIS_RAW_CUSTODY_CREDENTIAL" not in env
            assert deployment["spec"]["template"]["spec"]["volumes"][1]["secret"]["secretName"]
        else:
            assert secret_classes == {
                credential.value for credential in ROLE_SPECS[RuntimeRole(role)].credentials
            }

    assert not any(doc["kind"] == "Job" for doc in documents)
    assert (
        validate_rendered_documents(
            documents,
            expected_image=(
                "ghcr.io/fyralisinc/fyralis@"
                "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
            ),
        )
        == []
    )
    assert "release manifest" in " ".join(
        validate_rendered_documents(
            documents,
            expected_image=(
                "ghcr.io/fyralisinc/fyralis@"
                "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
            ),
        )
    )


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_render_can_bind_the_manifest_image_digest() -> None:
    digest = "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    rendered = render_chart(
        Path(os.environ["FYRALIS_HELM"]),
        CHART,
        ALL_ROLES,
        image_digest=digest,
    )
    documents = parse_rendered_documents(rendered)

    assert (
        validate_rendered_documents(
            documents,
            expected_image=f"ghcr.io/fyralisinc/fyralis@{digest}",
        )
        == []
    )


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_default_render_has_no_pods_secrets_jobs_or_autoscalers(tmp_path: Path) -> None:
    values = _write_values(
        tmp_path,
        {
            "image": {
                "digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
            }
        },
    )
    rendered = render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, values)
    documents = parse_rendered_documents(rendered)

    assert validate_rendered_documents(documents) == []
    deployments = [document for document in documents if document["kind"] == "Deployment"]
    assert len(deployments) == len(RuntimeRole) + 3
    assert all(document["spec"]["replicas"] == 0 for document in deployments)
    assert not any(
        document["kind"] in {"Job", "HorizontalPodAutoscaler", "PodDisruptionBudget"}
        for document in documents
    )
    for deployment in deployments:
        environment = deployment["spec"]["template"]["spec"]["containers"][0]["env"]
        assert not any("valueFrom" in item for item in environment)


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_intake_and_think_switches_leave_drain_and_storage_placements_independent(
    tmp_path: Path,
) -> None:
    values = _json(ALL_ROLES)
    values["gates"] = {"sourceIntake": False, "routeRelease": False, "think": False}
    values["migration"] = {"enabled": False}
    rendered = render_chart(
        Path(os.environ["FYRALIS_HELM"]), CHART, _write_values(tmp_path, values)
    )
    documents = parse_rendered_documents(rendered)

    assert validate_rendered_documents(documents) == []
    deployments = {
        document["metadata"]["labels"]["fyralis.io/role"]: document
        for document in documents
        if document["kind"] == "Deployment"
    }
    stopped = {"webhook-api", "poll-backfill", "code-index", "assimilation", "reconciliation"}
    draining = {
        "raw-normalizer",
        "evidence-coordinator",
        "notion-aggregate",
        "document-projection",
        "document-routes",
        "identity-repair-redrive",
    }
    assert {role for role, item in deployments.items() if item["spec"]["replicas"] == 0} == stopped
    assert {role for role, item in deployments.items() if item["spec"]["replicas"] == 1} == draining
    scaled_roles = {
        document["metadata"]["labels"]["fyralis.io/role"]
        for document in documents
        if document["kind"] == "HorizontalPodAutoscaler"
    }
    assert scaled_roles == draining
    coordinator_env = deployments["evidence-coordinator"]["spec"]["template"]["spec"]["containers"][
        0
    ]["env"]
    route_gate = next(
        item for item in coordinator_env if item["name"] == "FYRALIS_ROUTE_RELEASE_ENABLED"
    )
    assert route_gate["value"] == "false"


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
@pytest.mark.parametrize(
    "unsafe",
    [
        {"unexpected": True},
        {"image": {"digest": "latest"}},
        {"roles": {"assimilation": {"extraEnv": []}}},
        {"roles": {"assimilation": {"resources": {"requests": {"cpu": "banana"}}}}},
        {
            "roles": {
                "notionAggregate": {
                    "enabled": True,
                    "runtime": {
                        "rawKafkaSecurityProtocol": "SASL_SSL",
                        "rawKafkaSaslUsername": "",
                    },
                }
            }
        },
        {
            "roles": {
                "notionAggregate": {
                    "enabled": True,
                    "runtime": {"rawS3EndpointUrl": "http://s3.internal"},
                }
            }
        },
        {
            "roles": {
                "notionAggregate": {
                    "enabled": True,
                    "runtime": {
                        "rawS3ServerSideEncryption": "aws:kms",
                        "rawS3KmsKeyId": "",
                    },
                }
            }
        },
    ],
)
def test_helm_schema_rejects_unknown_and_mutable_values(
    tmp_path: Path, unsafe: dict[str, object]
) -> None:
    with pytest.raises(RuntimeError, match="command failed"):
        render_chart(
            Path(os.environ["FYRALIS_HELM"]),
            CHART,
            _write_values(tmp_path, unsafe),
        )


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
@pytest.mark.parametrize("release_name", ["a" * 53, "a" * 49 + "--aa"])
def test_every_generated_name_is_valid_for_a_long_release_name(release_name: str) -> None:
    rendered = render_chart(
        Path(os.environ["FYRALIS_HELM"]),
        CHART,
        ALL_ROLES,
        release_name=release_name,
    )
    documents = parse_rendered_documents(rendered)

    assert validate_rendered_documents(documents) == []
    for document in documents:
        name = document["metadata"]["name"]
        assert len(name) <= 63
        assert re.fullmatch(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?", name)


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_long_release_names_have_disjoint_resources_and_secrets() -> None:
    releases = (
        "a" * 25 + "first" + "a" * 23,
        "a" * 25 + "second" + "a" * 22,
    )
    rendered = [
        parse_rendered_documents(
            render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, ALL_ROLES, release_name=name)
        )
        for name in releases
    ]

    resource_names = [
        {document["metadata"]["name"] for document in documents} for documents in rendered
    ]
    secret_names = []
    for documents in rendered:
        names = set()
        for document in documents:
            if document["kind"] not in {"Deployment", "Job"}:
                continue
            for item in document["spec"]["template"]["spec"]["containers"][0]["env"]:
                if "valueFrom" in item:
                    names.add(item["valueFrom"]["secretKeyRef"]["name"])
        secret_names.append(names)

    assert resource_names[0].isdisjoint(resource_names[1])
    assert secret_names[0].isdisjoint(secret_names[1])


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_chart_rejects_dotted_release_names() -> None:
    with pytest.raises(RuntimeError, match="release names containing dots"):
        render_chart(
            Path(os.environ["FYRALIS_HELM"]),
            CHART,
            ALL_ROLES,
            release_name="fyralis.pilot",
        )


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_deployment_validator_rejects_cross_role_model_credentials() -> None:
    rendered = render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, ALL_ROLES)
    documents = parse_rendered_documents(rendered)
    tampered = deepcopy(documents)
    webhook = next(
        document
        for document in tampered
        if document["kind"] == "Deployment"
        and document["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook["spec"]["template"]["spec"]["containers"][0]["env"].append(
        {
            "name": "FYRALIS_MODEL_CREDENTIAL",
            "valueFrom": {"secretKeyRef": {"name": "forbidden-model", "key": "credential"}},
        }
    )

    violations = validate_rendered_documents(tampered)
    assert any("webhook-api" in violation and "credential" in violation for violation in violations)


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_deployment_validator_rejects_notion_workload_substitution() -> None:
    rendered = render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, ALL_ROLES)
    original = parse_rendered_documents(rendered)
    cases: list[list[dict[str, object]]] = []

    wrong_selector = deepcopy(original)
    notion = next(
        item
        for item in wrong_selector
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "notion-aggregate"
    )
    environment = notion["spec"]["template"]["spec"]["containers"][0]["env"]
    next(item for item in environment if item["name"] == "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD")[
        "value"
    ] = "normalized-delivery"
    cases.append(wrong_selector)

    wrong_command = deepcopy(original)
    notion = next(
        item
        for item in wrong_command
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "notion-aggregate"
    )
    notion["spec"]["template"]["spec"]["containers"][0]["command"][-1] = "notion-aggregate"
    cases.append(wrong_command)

    source_secret = deepcopy(original)
    notion = next(
        item
        for item in source_secret
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "notion-aggregate"
    )
    notion["spec"]["template"]["spec"]["containers"][0]["env"].append(
        {
            "name": "FYRALIS_SOURCE_CREDENTIAL",
            "valueFrom": {"secretKeyRef": {"name": "forbidden-source", "key": "credential"}},
        }
    )
    cases.append(source_secret)

    for documents in cases:
        violations = validate_rendered_documents(documents)
        assert any("notion-aggregate" in violation for violation in violations)


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_notion_ssl_transport_does_not_receive_an_unused_kafka_secret(tmp_path: Path) -> None:
    values = _json(ALL_ROLES)
    runtime = values["roles"]["notionAggregate"]["runtime"]
    runtime["rawKafkaSecurityProtocol"] = "SSL"
    runtime["rawKafkaSaslUsername"] = ""
    rendered = render_chart(
        Path(os.environ["FYRALIS_HELM"]), CHART, _write_values(tmp_path, values)
    )
    documents = parse_rendered_documents(rendered)

    assert validate_rendered_documents(documents) == []
    notion = next(
        item
        for item in documents
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "notion-aggregate"
    )
    names = {item["name"] for item in notion["spec"]["template"]["spec"]["containers"][0]["env"]}
    assert "FYRALIS_RAW_TRANSPORT_CREDENTIAL" not in names


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_deployment_validator_rejects_identity_and_selector_substitution() -> None:
    rendered = render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, ALL_ROLES)
    original = parse_rendered_documents(rendered)
    cases: list[tuple[str, list[dict[str, object]]]] = []

    swapped_accounts = deepcopy(original)
    webhook_account = next(
        item
        for item in swapped_accounts
        if item["kind"] == "ServiceAccount"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    poll_account = next(
        item
        for item in swapped_accounts
        if item["kind"] == "ServiceAccount"
        and item["metadata"]["labels"]["fyralis.io/role"] == "poll-backfill"
    )
    webhook_account["metadata"]["name"], poll_account["metadata"]["name"] = (
        poll_account["metadata"]["name"],
        webhook_account["metadata"]["name"],
    )
    cases.append(("service account", swapped_accounts))

    wrong_network_selector = deepcopy(original)
    webhook_policy = next(
        item
        for item in wrong_network_selector
        if item["kind"] == "NetworkPolicy"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook_policy["spec"]["podSelector"]["matchLabels"] = {}
    cases.append(("network selector", wrong_network_selector))

    wrong_deployment_selector = deepcopy(original)
    webhook_deployment = next(
        item
        for item in wrong_deployment_selector
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook_deployment["spec"]["selector"]["matchLabels"]["fyralis.io/role"] = "poll-backfill"
    cases.append(("deployment selector", wrong_deployment_selector))

    wrong_hpa_target = deepcopy(original)
    webhook_hpa = next(
        item
        for item in wrong_hpa_target
        if item["kind"] == "HorizontalPodAutoscaler"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook_hpa["spec"]["scaleTargetRef"]["name"] = "poll-backfill"
    cases.append(("autoscaler target", wrong_hpa_target))

    wrong_pdb_selector = deepcopy(original)
    webhook_pdb = next(
        item
        for item in wrong_pdb_selector
        if item["kind"] == "PodDisruptionBudget"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook_pdb["spec"]["selector"]["matchLabels"] = {}
    cases.append(("disruption selector", wrong_pdb_selector))

    obsolete_api = deepcopy(original)
    obsolete_deployment = next(item for item in obsolete_api if item["kind"] == "Deployment")
    obsolete_deployment["apiVersion"] = "apps/v1beta1"
    cases.append(("api version", obsolete_api))

    privileged_container = deepcopy(original)
    privileged_deployment = next(
        item for item in privileged_container if item["kind"] == "Deployment"
    )
    privileged_deployment["spec"]["template"]["spec"]["containers"][0]["securityContext"][
        "privileged"
    ] = True
    cases.append(("privileged container", privileged_container))

    extra_execution_path = deepcopy(original)
    extra_deployment = next(item for item in extra_execution_path if item["kind"] == "Deployment")
    extra_deployment["spec"]["template"]["spec"]["initContainers"] = [
        {"name": "unexpected", "image": "example.invalid/sidecar:latest"}
    ]
    extra_deployment["spec"]["template"]["spec"]["volumes"] = [
        {"name": "secret", "secret": {"secretName": "unexpected"}}
    ]
    cases.append(("extra execution path", extra_execution_path))

    invalid_resources = deepcopy(original)
    resource_deployment = next(item for item in invalid_resources if item["kind"] == "Deployment")
    resource_deployment["spec"]["template"]["spec"]["containers"][0]["resources"]["requests"][
        "cpu"
    ] = "banana"
    cases.append(("invalid resource quantity", invalid_resources))

    inconsistent_gate = deepcopy(original)
    coordinator = next(
        item
        for item in inconsistent_gate
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "evidence-coordinator"
    )
    coordinator_env = coordinator["spec"]["template"]["spec"]["containers"][0]["env"]
    route_gate = next(
        item for item in coordinator_env if item["name"] == "FYRALIS_ROUTE_RELEASE_ENABLED"
    )
    route_gate["value"] = "false"
    cases.append(("inconsistent deployment gate", inconsistent_gate))

    extra_probe_handler = deepcopy(original)
    probe_deployment = next(item for item in extra_probe_handler if item["kind"] == "Deployment")
    probe_deployment["spec"]["template"]["spec"]["containers"][0]["readinessProbe"]["httpGet"] = {
        "path": "/ready",
        "port": 8080,
    }
    cases.append(("extra probe handler", extra_probe_handler))

    duplicate_resource_identity = deepcopy(original)
    policies = [item for item in duplicate_resource_identity if item["kind"] == "NetworkPolicy"]
    policies[1]["metadata"]["name"] = policies[0]["metadata"]["name"]
    cases.append(("duplicate resource identity", duplicate_resource_identity))

    coordinated_role_substitution = deepcopy(original)
    for item in coordinated_role_substitution:
        if item["metadata"]["labels"].get("fyralis.io/role") != "webhook-api":
            continue
        if item["kind"] == "Deployment":
            item["spec"]["selector"]["matchLabels"]["fyralis.io/role"] = "poll-backfill"
            item["spec"]["template"]["metadata"]["labels"]["fyralis.io/role"] = "poll-backfill"
        elif item["kind"] == "NetworkPolicy":
            item["spec"]["podSelector"]["matchLabels"]["fyralis.io/role"] = "poll-backfill"
        elif item["kind"] == "PodDisruptionBudget":
            item["spec"]["selector"]["matchLabels"]["fyralis.io/role"] = "poll-backfill"
    cases.append(("coordinated role selector substitution", coordinated_role_substitution))

    inconsistent_release_identity = deepcopy(original)
    webhook = next(
        item
        for item in inconsistent_release_identity
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook["metadata"]["labels"]["app.kubernetes.io/instance"] = "other-release"
    webhook["spec"]["selector"]["matchLabels"]["app.kubernetes.io/instance"] = "other-release"
    webhook["spec"]["template"]["metadata"]["labels"]["app.kubernetes.io/instance"] = (
        "other-release"
    )
    cases.append(("inconsistent release identity", inconsistent_release_identity))

    annotated_service_account = deepcopy(original)
    service_account = next(
        item for item in annotated_service_account if item["kind"] == "ServiceAccount"
    )
    service_account["metadata"]["annotations"] = {
        "eks.amazonaws.com/role-arn": "arn:aws:iam::123456789012:role/unapproved"
    }
    service_account["secrets"] = [{"name": "unapproved"}]
    cases.append(("service account authority expansion", annotated_service_account))

    annotated_pod_template = deepcopy(original)
    deployment = next(item for item in annotated_pod_template if item["kind"] == "Deployment")
    deployment["spec"]["template"]["metadata"]["annotations"] = {"sidecar.istio.io/inject": "true"}
    cases.append(("pod mutation annotation", annotated_pod_template))

    cross_release_secret = deepcopy(original)
    webhook = next(
        item
        for item in cross_release_secret
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    database_credential = next(
        item
        for item in webhook["spec"]["template"]["spec"]["containers"][0]["env"]
        if item["name"] == "FYRALIS_DATABASE_URL"
    )
    database_credential["valueFrom"]["secretKeyRef"]["name"] = (
        "another-release-webhook-api-database"
    )
    cases.append(("cross-release secret", cross_release_secret))

    coordinated_account_substitution = deepcopy(original)
    webhook = next(
        item
        for item in coordinated_account_substitution
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook["spec"]["template"]["spec"]["serviceAccountName"] = "another-release-webhook-api"
    account = next(
        item
        for item in coordinated_account_substitution
        if item["kind"] == "ServiceAccount"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    account["metadata"]["name"] = "another-release-webhook-api"
    cases.append(("coordinated cross-release account", coordinated_account_substitution))

    selector_expression = deepcopy(original)
    webhook_policy = next(
        item
        for item in selector_expression
        if item["kind"] == "NetworkPolicy"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook_policy["spec"]["podSelector"]["matchExpressions"] = [
        {"key": "never", "operator": "Exists"}
    ]
    cases.append(("selector expression", selector_expression))

    scalar_environment_entry = deepcopy(original)
    webhook = next(
        item
        for item in scalar_environment_entry
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook["spec"]["template"]["spec"]["containers"][0]["env"].append("ignored")
    cases.append(("scalar environment entry", scalar_environment_entry))

    expanded_scaling_controls = deepcopy(original)
    webhook = next(
        item
        for item in expanded_scaling_controls
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook["spec"]["paused"] = True
    hpa = next(
        item
        for item in expanded_scaling_controls
        if item["kind"] == "HorizontalPodAutoscaler"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    hpa["spec"]["maxReplicas"] = 100_000
    hpa["spec"]["behavior"] = {"scaleUp": {"selectPolicy": "Max"}}
    budget = next(
        item
        for item in expanded_scaling_controls
        if item["kind"] == "PodDisruptionBudget"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    budget["spec"]["maxUnavailable"] = 100
    cases.append(("expanded scaling controls", expanded_scaling_controls))

    invalid_health_controls = deepcopy(original)
    webhook = next(
        item
        for item in invalid_health_controls
        if item["kind"] == "Deployment"
        and item["metadata"]["labels"]["fyralis.io/role"] == "webhook-api"
    )
    webhook["spec"]["template"]["spec"]["terminationGracePeriodSeconds"] = True
    webhook["spec"]["template"]["spec"]["containers"][0]["readinessProbe"]["timeoutSeconds"] = (
        1_000_000
    )
    cases.append(("invalid health controls", invalid_health_controls))

    duplicate_policy_type = deepcopy(original)
    policy = next(item for item in duplicate_policy_type if item["kind"] == "NetworkPolicy")
    policy["spec"]["policyTypes"] = ["Ingress", "Egress", "Egress"]
    cases.append(("duplicate network policy type", duplicate_policy_type))

    unexpected_top_level = deepcopy(original)
    deployment = next(item for item in unexpected_top_level if item["kind"] == "Deployment")
    deployment["unexpected"] = "unvalidated"
    cases.append(("unexpected top-level field", unexpected_top_level))

    for label, documents in cases:
        assert validate_rendered_documents(documents), label
