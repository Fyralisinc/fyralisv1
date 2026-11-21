from __future__ import annotations

import json
import os
from copy import deepcopy
from io import StringIO
from pathlib import Path

import pytest

import fyralis.app.migrations as migrations
from fyralis.app.cli import main as cli_main
from fyralis.app.migrations import (
    assert_expected_migration_set_digest,
    assert_migration_attempt_id,
    load_migration_bundle,
)
from scripts.check_deployment import (
    migration_attempt_documents,
    parse_rendered_documents,
    render_chart,
    validate_release_rollout_documents,
    validate_rendered_documents,
    write_migration_attempt_documents,
)

ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / "deploy" / "helm" / "fyralis"
FIXTURE = (
    ROOT / "tests" / "deployment" / "fixtures" / "helm" / "migration-attempt-20261116.values.json"
)
HISTORICAL_FIXTURE = (
    ROOT / "tests" / "deployment" / "fixtures" / "helm" / "migration-attempt-v1.values.json"
)
EXPECTED_SET_DIGEST = "bce15e8422d32f5d757d3a2c78111a0897bc4139c91d3950bc6325b8869c5ebe"
HISTORICAL_SET_DIGEST = "fe0847da19706c37e7cf00401fcfe0690e4c0fd38ceefaf1a6e7275a78a8a7b5"


def _json(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _write_values(tmp_path: Path, value: dict[str, object]) -> Path:
    path = tmp_path / "values.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def test_migration_attempt_fixture_is_immutable_and_matches_the_bundle() -> None:
    values = _json(FIXTURE)
    migration = values["migration"]
    assert isinstance(migration, dict)

    assert migration == {
        "enabled": True,
        "attemptId": "0123456789abcdef0123456789abcdef",
        "migrationSetDigest": EXPECTED_SET_DIGEST,
        "databaseNetwork": {
            "namespace": "fyralis-database-proof",
            "podLabel": "fyralis-postgresql-proof",
        },
    }
    assert load_migration_bundle().migration_set_digest == EXPECTED_SET_DIGEST
    historical = _json(HISTORICAL_FIXTURE)
    assert historical["migration"]["migrationSetDigest"] == HISTORICAL_SET_DIGEST


def test_installed_migration_digest_assertion_fails_before_database_work() -> None:
    bundle = load_migration_bundle()

    assert assert_expected_migration_set_digest(EXPECTED_SET_DIGEST, bundle=bundle) == (
        EXPECTED_SET_DIGEST
    )
    with pytest.raises(RuntimeError, match="does not match the installed bundle"):
        assert_expected_migration_set_digest("0" * 64, bundle=bundle)
    with pytest.raises(ValueError, match="64 lowercase hexadecimal"):
        assert_expected_migration_set_digest("latest", bundle=bundle)

    assert assert_migration_attempt_id("0123456789abcdef0123456789abcdef") == (
        "0123456789abcdef0123456789abcdef"
    )
    with pytest.raises(ValueError, match="32 lowercase hexadecimal"):
        assert_migration_attempt_id("manual")


@pytest.mark.parametrize(
    "environment",
    [
        {"FYRALIS_DATABASE_URL": "postgresql://unused"},
        {
            "FYRALIS_DATABASE_URL": "postgresql://unused",
            "FYRALIS_EXPECTED_MIGRATION_SET_DIGEST": EXPECTED_SET_DIGEST,
        },
        {
            "FYRALIS_DATABASE_URL": "postgresql://unused",
            "FYRALIS_MIGRATION_ATTEMPT_ID": "0123456789abcdef0123456789abcdef",
        },
    ],
)
def test_deployment_migration_command_requires_digest_and_attempt_before_database_io(
    environment: dict[str, str],
) -> None:
    stderr = StringIO()

    with pytest.raises(SystemExit, match="2"):
        cli_main(["migrations", "apply"], environ=environment, stderr=stderr)

    assert "FYRALIS_EXPECTED_MIGRATION_SET_DIGEST" in stderr.getvalue()
    assert "FYRALIS_MIGRATION_ATTEMPT_ID" in stderr.getvalue()


def test_deployment_migration_executes_the_same_bundle_whose_digest_was_verified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle = load_migration_bundle()
    applied: list[object] = []

    class ConnectionContext:
        def __enter__(self) -> object:
            return object()

        def __exit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(migrations, "load_migration_bundle", lambda: bundle)
    monkeypatch.setattr(
        migrations,
        "apply_migrations",
        lambda _connection, selected=None: applied.append(selected),
    )
    monkeypatch.setattr("psycopg.connect", lambda _url: ConnectionContext())

    assert (
        cli_main(
            ["migrations", "apply"],
            environ={
                "FYRALIS_DATABASE_URL": "postgresql://unused",
                "FYRALIS_EXPECTED_MIGRATION_SET_DIGEST": bundle.migration_set_digest,
                "FYRALIS_MIGRATION_ATTEMPT_ID": "0123456789abcdef0123456789abcdef",
            },
        )
        == 0
    )
    assert applied == [bundle]


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_migration_attempt_has_unique_auditable_job_and_explicit_cleanup(
    tmp_path: Path,
) -> None:
    helm = Path(os.environ["FYRALIS_HELM"])
    first = parse_rendered_documents(render_chart(helm, CHART, FIXTURE))
    assert validate_rendered_documents(first) == []
    assert validate_release_rollout_documents(first) == [
        "main release render contains migration-attempt resources"
    ]
    selected = migration_attempt_documents(first)

    assert [document["kind"] for document in selected] == [
        "ServiceAccount",
        "NetworkPolicy",
        "Job",
    ]
    job = selected[-1]
    assert job["metadata"]["name"].endswith("migration-0123456789abcdef0123456789abcdef")
    assert job["metadata"]["annotations"] == {
        "fyralis.io/migration-attempt": "0123456789abcdef0123456789abcdef",
        "fyralis.io/migration-set-digest": EXPECTED_SET_DIGEST,
    }
    assert job["spec"]["activeDeadlineSeconds"] == 600
    assert job["spec"]["backoffLimit"] == 0
    assert "ttlSecondsAfterFinished" not in job["spec"]
    assert "helm.sh/hook" not in job["metadata"]["annotations"]
    assert (
        job["spec"]["template"]["metadata"]["labels"]["fyralis.io/migration-attempt"]
        == "0123456789abcdef0123456789abcdef"
    )
    assert job["spec"]["template"]["metadata"]["annotations"] == {
        "fyralis.io/migration-set-digest": EXPECTED_SET_DIGEST
    }

    container = job["spec"]["template"]["spec"]["containers"][0]
    environment = {item["name"]: item for item in container["env"]}
    assert environment["FYRALIS_EXPECTED_MIGRATION_SET_DIGEST"]["value"] == EXPECTED_SET_DIGEST
    assert environment["FYRALIS_MIGRATION_ATTEMPT_ID"]["value"] == (
        "0123456789abcdef0123456789abcdef"
    )

    changed = _json(FIXTURE)
    changed_migration = changed["migration"]
    assert isinstance(changed_migration, dict)
    changed_migration["attemptId"] = "fedcba9876543210fedcba9876543210"
    second = migration_attempt_documents(
        parse_rendered_documents(render_chart(helm, CHART, _write_values(tmp_path, changed)))
    )
    assert selected[0]["metadata"]["name"] == second[0]["metadata"]["name"]
    assert selected[1]["metadata"]["name"] != second[1]["metadata"]["name"]
    assert selected[2]["metadata"]["name"] != second[2]["metadata"]["name"]

    output = tmp_path / "migration-attempt"
    paths = write_migration_attempt_documents(first, output)
    assert [path.name for path in paths] == [
        "00-service-account.yaml",
        "10-network-policy.yaml",
        "20-job.yaml",
    ]
    assert [
        parse_rendered_documents(path.read_text(encoding="utf-8"))[0]["kind"] for path in paths
    ] == ["ServiceAccount", "NetworkPolicy", "Job"]
    with pytest.raises(FileExistsError):
        write_migration_attempt_documents(first, output)


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_migration_network_policy_allows_only_the_named_database_peer() -> None:
    rendered = parse_rendered_documents(
        render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, FIXTURE)
    )
    policy = next(
        document
        for document in migration_attempt_documents(rendered)
        if document["kind"] == "NetworkPolicy"
    )

    assert policy["spec"]["ingress"] == []
    assert (
        policy["spec"]["podSelector"]["matchLabels"]["fyralis.io/migration-attempt"]
        == "0123456789abcdef0123456789abcdef"
    )
    assert policy["spec"]["egress"] == [
        {
            "to": [
                {
                    "namespaceSelector": {
                        "matchLabels": {"kubernetes.io/metadata.name": "fyralis-database-proof"}
                    },
                    "podSelector": {
                        "matchLabels": {"app.kubernetes.io/name": "fyralis-postgresql-proof"}
                    },
                }
            ],
            "ports": [{"protocol": "TCP", "port": 5432}],
        }
    ]


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("attemptId", ""),
        ("attemptId", "not-hex"),
        ("migrationSetDigest", "0" * 63),
        ("migrationSetDigest", "A" * 64),
        ("databaseNetwork", {"namespace": "*", "podLabel": "db"}),
        ("databaseNetwork", {"namespace": "db", "podLabel": ""}),
    ],
)
def test_migration_attempt_schema_rejects_ambiguous_identity_or_network(
    tmp_path: Path, field: str, value: object
) -> None:
    values = _json(FIXTURE)
    migration = values["migration"]
    assert isinstance(migration, dict)
    migration[field] = value

    with pytest.raises(RuntimeError, match="command failed"):
        render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, _write_values(tmp_path, values))


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_validator_rejects_hidden_cleanup_replay_or_migration_widening() -> None:
    original = parse_rendered_documents(
        render_chart(Path(os.environ["FYRALIS_HELM"]), CHART, FIXTURE)
    )
    cases: list[list[dict[str, object]]] = []

    hook = deepcopy(original)
    job = next(document for document in hook if document["kind"] == "Job")
    job["metadata"]["annotations"]["helm.sh/hook"] = "pre-upgrade"
    cases.append(hook)

    ttl = deepcopy(original)
    job = next(document for document in ttl if document["kind"] == "Job")
    job["spec"]["ttlSecondsAfterFinished"] = 1
    cases.append(ttl)

    parallel = deepcopy(original)
    job = next(document for document in parallel if document["kind"] == "Job")
    job["spec"]["parallelism"] = 100
    job["spec"]["backoffLimit"] = 100
    cases.append(parallel)

    widened = deepcopy(original)
    policy = next(
        document
        for document in widened
        if document["kind"] == "NetworkPolicy"
        and document["metadata"]["labels"]["fyralis.io/role"] == "migration"
    )
    policy["spec"]["egress"][0]["to"] = [{"ipBlock": {"cidr": "0.0.0.0/0"}}]
    cases.append(widened)

    runtime_egress = deepcopy(original)
    policy = next(
        document
        for document in runtime_egress
        if document["kind"] == "NetworkPolicy"
        and document["metadata"]["labels"]["fyralis.io/role"] == "assimilation"
    )
    policy["spec"]["egress"] = [{"to": [{"podSelector": {}}]}]
    cases.append(runtime_egress)

    secret_substitution = deepcopy(original)
    job = next(document for document in secret_substitution if document["kind"] == "Job")
    environment = job["spec"]["template"]["spec"]["containers"][0]["env"]
    database = next(item for item in environment if item["name"] == "FYRALIS_DATABASE_URL")
    database["valueFrom"]["secretKeyRef"]["name"] = "unrelated-database"
    cases.append(secret_substitution)

    duplicate_environment = deepcopy(original)
    job = next(document for document in duplicate_environment if document["kind"] == "Job")
    environment = job["spec"]["template"]["spec"]["containers"][0]["env"]
    environment.append(deepcopy(environment[-1]))
    cases.append(duplicate_environment)

    for documents in cases:
        assert validate_rendered_documents(documents)


@pytest.mark.skipif("FYRALIS_HELM" not in os.environ, reason="set FYRALIS_HELM to pinned Helm")
def test_main_validator_rejects_migration_coexisting_with_any_workload_control(
    tmp_path: Path,
) -> None:
    values = _json(FIXTURE)

    cases: list[dict[str, object]] = []
    enabled = deepcopy(values)
    enabled["roles"] = {"assimilation": {"enabled": True, "replicas": 1}}
    enabled_gates = enabled["gates"]
    assert isinstance(enabled_gates, dict)
    enabled_gates["think"] = True
    cases.append(enabled)

    switched = deepcopy(values)
    switched["roles"] = {"assimilation": {"enabled": True}}
    cases.append(switched)

    for value in cases:
        documents = parse_rendered_documents(
            render_chart(
                Path(os.environ["FYRALIS_HELM"]),
                CHART,
                _write_values(tmp_path, value),
            )
        )
        assert any(
            "migration" in item.casefold() for item in validate_rendered_documents(documents)
        )
