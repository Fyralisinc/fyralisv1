from __future__ import annotations

import base64
import json
from pathlib import Path
from urllib.request import Request

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_credential_custody import (
    AtomicKubernetesCredentialPairStoreV1,
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
    SourceOnboardingCredentialEntryV1,
)


def _lifecycle() -> SourceConnectionLifecycleV1:
    return SourceConnectionLifecycleV1(
        connector_installation_id="grafana-acme",
        installation_generation=7,
        canary_item_limit=3,
    )


def test_kubernetes_store_patches_only_the_closed_target_and_returns_opaque_reference() -> None:
    calls: list[tuple[KubernetesSecretTargetV1, bytes]] = []
    target = KubernetesSecretTargetV1(
        namespace="fyralis-system",
        secret_name="fyralis-grafana-source",
    )
    store = KubernetesSourceCredentialStoreV1(
        targets={"grafana": target},
        patch_secret=lambda **values: calls.append(
            (values["target"], values["merge_patch"])
        ),
    )

    reference = store.put(
        source_key="grafana",
        connector_installation_id="grafana-acme",
        installation_generation=7,
        credential=SecretStr("synthetic-provider-token"),
    )

    assert reference.secret_id == (
        "secret://kubernetes/fyralis-system/fyralis-grafana-source/credential"
    )
    assert len(calls) == 1
    called_target, raw_patch = calls[0]
    assert called_target is target
    patch = json.loads(raw_patch)
    assert base64.b64decode(patch["data"]["credential"]) == b"synthetic-provider-token"
    assert patch["metadata"]["annotations"] == {
        "fyralis.io/connector-installation-digest": (
            "e892e1cb4875e50bea76c37f1084b4774019bd37523244c762f2b0bafce99d6e"
        ),
        "fyralis.io/installation-generation": "7",
        "fyralis.io/source": "grafana",
    }
    assert b"synthetic-provider-token" not in raw_patch


def test_atomic_pair_store_custodies_provider_generated_pair_in_one_patch() -> None:
    calls: list[tuple[KubernetesSecretTargetV1, bytes]] = []
    private_key = KubernetesSecretTargetV1(
        namespace="fyralis-system",
        secret_name="github-atlas-app",
        secret_key="private-key.pem",
    )
    webhook = KubernetesSecretTargetV1(
        namespace="fyralis-system",
        secret_name="github-atlas-app",
        secret_key="webhook-secret",
    )
    store = AtomicKubernetesCredentialPairStoreV1(
        first_target=private_key,
        second_target=webhook,
        patch_secret=lambda **values: calls.append(
            (values["target"], values["merge_patch"])
        ),
    )

    references = store.put(
        source_key="github",
        connector_installation_id="github-atlas",
        installation_generation=2,
        first_credential=SecretStr("generated-private-key"),
        second_credential=SecretStr("generated-webhook-secret"),
    )

    assert tuple(item.secret_id for item in references) == (
        "secret://kubernetes/fyralis-system/github-atlas-app/private-key.pem",
        "secret://kubernetes/fyralis-system/github-atlas-app/webhook-secret",
    )
    assert len(calls) == 1
    target, raw = calls[0]
    assert target == private_key
    patch = json.loads(raw)
    assert base64.b64decode(patch["data"]["private-key.pem"]) == b"generated-private-key"
    assert base64.b64decode(patch["data"]["webhook-secret"]) == (
        b"generated-webhook-secret"
    )
    assert b"generated-private-key" not in raw
    assert b"generated-webhook-secret" not in raw


def test_atomic_pair_store_rejects_non_atomic_targets_and_hides_transport_secrets() -> None:
    first = KubernetesSecretTargetV1(
        namespace="fyralis", secret_name="github-one", secret_key="private-key.pem"
    )
    second = KubernetesSecretTargetV1(
        namespace="fyralis", secret_name="github-two", secret_key="webhook-secret"
    )
    with pytest.raises(ValueError, match="one Secret"):
        AtomicKubernetesCredentialPairStoreV1(
            first_target=first,
            second_target=second,
            patch_secret=lambda **_: None,
        )

    def fail(**_: object) -> None:
        raise RuntimeError("generated-private-key generated-webhook-secret")

    store = AtomicKubernetesCredentialPairStoreV1(
        first_target=first,
        second_target=second.__class__(
            namespace="fyralis",
            secret_name="github-one",
            secret_key="webhook-secret",
        ),
        patch_secret=fail,
    )
    with pytest.raises(SourceCredentialCustodyError) as captured:
        store.put(
            source_key="github",
            connector_installation_id="github-atlas",
            installation_generation=2,
            first_credential=SecretStr("generated-private-key"),
            second_credential=SecretStr("generated-webhook-secret"),
        )
    assert "generated-private-key" not in str(captured.value)
    assert "generated-webhook-secret" not in str(captured.value)


def test_kubernetes_store_rejects_unknown_shared_or_unwrapped_credentials() -> None:
    target = KubernetesSecretTargetV1(namespace="fyralis", secret_name="grafana-source")
    with pytest.raises(ValueError, match="must not share"):
        KubernetesSourceCredentialStoreV1(
            targets={"grafana": target, "jira": target},
            patch_secret=lambda **_: None,
        )
    store = KubernetesSourceCredentialStoreV1(
        targets={"grafana": target},
        patch_secret=lambda **_: None,
    )
    values = {
        "connector_installation_id": "grafana-acme",
        "installation_generation": 1,
    }
    with pytest.raises(SourceCredentialCustodyError, match="not configured"):
        store.put(source_key="jira", credential=SecretStr("token"), **values)
    with pytest.raises(TypeError, match="secret-wrapped"):
        store.put(source_key="grafana", credential="token", **values)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="byte length"):
        store.put(source_key="grafana", credential=SecretStr(""), **values)


def test_kubernetes_store_wraps_transport_failure_without_exposing_secret() -> None:
    def fail(**_: object) -> None:
        raise RuntimeError("synthetic-provider-token")

    store = KubernetesSourceCredentialStoreV1(
        targets={
            "grafana": KubernetesSecretTargetV1(
                namespace="fyralis", secret_name="grafana-source"
            )
        },
        patch_secret=fail,
    )
    with pytest.raises(SourceCredentialCustodyError) as failure:
        store.put(
            source_key="grafana",
            connector_installation_id="grafana-acme",
            installation_generation=1,
            credential=SecretStr("synthetic-provider-token"),
        )
    assert "synthetic-provider-token" not in str(failure.value)


def test_credential_entry_stores_before_recording_only_an_opaque_reference() -> None:
    lifecycle = _lifecycle()
    target = KubernetesSecretTargetV1(namespace="fyralis", secret_name="grafana-source")
    store = KubernetesSourceCredentialStoreV1(
        targets={"grafana": target},
        patch_secret=lambda **_: None,
    )
    entry = SourceOnboardingCredentialEntryV1(
        source_key="grafana", lifecycle=lifecycle, store=store
    )

    reference = entry.submit(
        installation_generation=7,
        credential=SecretStr("synthetic-provider-token"),
    )

    assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
    assert lifecycle.snapshot.secret_reference == reference
    assert "synthetic-provider-token" not in lifecycle.snapshot.model_dump_json()
    assert entry.submit(
        installation_generation=7,
        credential=SecretStr("replacement-token"),
    ) == reference
    with pytest.raises(SourceConnectionGenerationError):
        entry.submit(
            installation_generation=8,
            credential=SecretStr("replacement-token"),
        )

    lifecycle.record_authority_verified(
        installation_generation=7,
        authority_reference="grafana-org-1",
    )
    with pytest.raises(ValueError, match="before authority verification"):
        entry.submit(
            installation_generation=7,
            credential=SecretStr("late-replacement-token"),
        )


def test_in_cluster_transport_builds_one_exact_patch_without_reading_response(
    tmp_path: Path,
) -> None:
    token = tmp_path / "token"
    ca = tmp_path / "ca.crt"
    token.write_text("service-account-token\n", encoding="ascii")
    ca.write_text("unused-by-injected-opener", encoding="ascii")
    requests: list[tuple[Request, int]] = []

    def open_request(request: Request, timeout: int) -> int:
        requests.append((request, timeout))
        return 200

    transport = InClusterKubernetesSecretPatchV1(
        token_path=token,
        ca_path=ca,
        timeout_seconds=4,
        open_request=open_request,
    )
    transport(
        target=KubernetesSecretTargetV1(
            namespace="fyralis-system", secret_name="grafana-source"
        ),
        merge_patch=b'{"data":{"credential":"dG9rZW4="}}',
    )

    assert len(requests) == 1
    request, timeout = requests[0]
    assert request.full_url == (
        "https://kubernetes.default.svc/api/v1/namespaces/fyralis-system/"
        "secrets/grafana-source"
    )
    assert request.method == "PATCH"
    assert request.get_header("Authorization") == "Bearer service-account-token"
    assert request.get_header("Content-type") == "application/merge-patch+json"
    assert request.data == b'{"data":{"credential":"dG9rZW4="}}'
    assert timeout == 4


def test_credential_entry_requires_exact_mounted_projection_and_allows_resubmission() -> None:
    lifecycle = _lifecycle()
    mounted = SecretStr("previous-token")
    stores: list[bytes] = []
    store = KubernetesSourceCredentialStoreV1(
        targets={
            "grafana": KubernetesSecretTargetV1(
                namespace="fyralis", secret_name="grafana-source"
            )
        },
        patch_secret=lambda **values: stores.append(values["merge_patch"]),
    )
    entry = SourceOnboardingCredentialEntryV1(
        source_key="grafana",
        lifecycle=lifecycle,
        store=store,
        resolve_credential=lambda _: mounted,
    )
    before = lifecycle.snapshot
    with pytest.raises(SourceCredentialProjectionPendingError, match="resubmit") as failure:
        entry.submit(installation_generation=7, credential=SecretStr("submitted-token-λ"))
    assert "submitted-token" not in str(failure.value)
    assert "previous-token" not in str(failure.value)
    assert lifecycle.snapshot == before

    mounted = SecretStr("submitted-token-λ")
    reference = entry.submit(
        installation_generation=7, credential=SecretStr("submitted-token-λ")
    )
    assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
    assert lifecycle.snapshot.secret_reference == reference
    assert len(stores) == 2
    before = lifecycle.snapshot
    with pytest.raises(SourceCredentialProjectionPendingError, match="resubmit"):
        entry.submit(installation_generation=7, credential=SecretStr("replacement-token"))
    assert lifecycle.snapshot == before
    mounted = SecretStr("replacement-token")
    assert entry.submit(
        installation_generation=7, credential=SecretStr("replacement-token")
    ) == reference
    assert "replacement-token" not in lifecycle.snapshot.model_dump_json()


def test_credential_entry_resolver_failure_is_safe_and_does_not_advance() -> None:
    lifecycle = _lifecycle()

    def fail(_: SourceSecretReferenceV1) -> SecretStr:
        raise RuntimeError("secret-provider-value")

    entry = SourceOnboardingCredentialEntryV1(
        source_key="grafana",
        lifecycle=lifecycle,
        store=KubernetesSourceCredentialStoreV1(
            targets={
                "grafana": KubernetesSecretTargetV1(
                    namespace="fyralis", secret_name="grafana-source"
                )
            },
            patch_secret=lambda **_: None,
        ),
        resolve_credential=fail,
    )
    with pytest.raises(SourceCredentialProjectionPendingError, match="resubmit") as failure:
        entry.submit(installation_generation=7, credential=SecretStr("submitted-token"))
    assert "secret-provider-value" not in str(failure.value)
    assert failure.value.__suppress_context__
    assert lifecycle.snapshot.state is SourceConnectionStateV1.SETUP


def test_in_cluster_transport_rejects_bad_token_and_non_success_status(tmp_path: Path) -> None:
    token = tmp_path / "token"
    ca = tmp_path / "ca.crt"
    ca.write_text("unused-by-injected-opener", encoding="ascii")
    target = KubernetesSecretTargetV1(namespace="fyralis", secret_name="grafana-source")

    token.write_text("token with spaces", encoding="ascii")
    transport = InClusterKubernetesSecretPatchV1(
        token_path=token,
        ca_path=ca,
        open_request=lambda _request, _timeout: 200,
    )
    with pytest.raises(SourceCredentialCustodyError, match="token is invalid"):
        transport(target=target, merge_patch=b"{}")

    token.write_text("valid-token", encoding="ascii")
    transport = InClusterKubernetesSecretPatchV1(
        token_path=token,
        ca_path=ca,
        open_request=lambda _request, _timeout: 201,
    )
    with pytest.raises(SourceCredentialCustodyError, match="unexpected"):
        transport(target=target, merge_patch=b"{}")


def test_mounted_resolver_accepts_kubernetes_rotation_symlink_inside_closed_root(
    tmp_path: Path,
) -> None:
    root = (tmp_path / "grafana-secret").resolve()
    generation = root / "..2026_11_06"
    generation.mkdir(parents=True)
    (generation / "credential").write_text("rotated-token", encoding="utf-8")
    (root / "..data").symlink_to(generation.name)
    (root / "credential").symlink_to("..data/credential")
    target = KubernetesSecretTargetV1(
        namespace="fyralis", secret_name="grafana-source"
    )
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"grafana": target},
        mount_roots={"grafana": root},
    )

    secret = resolver.resolve(
        SourceSecretReferenceV1(
            secret_id="secret://kubernetes/fyralis/grafana-source/credential"
        )
    )

    assert secret.get_secret_value() == "rotated-token"
    assert "rotated-token" not in repr(secret)


def test_mounted_resolver_rejects_unknown_and_escaping_references(tmp_path: Path) -> None:
    root = (tmp_path / "jira-secret").resolve()
    root.mkdir()
    outside = tmp_path / "outside"
    outside.write_text("outside-token", encoding="utf-8")
    (root / "credential").symlink_to(outside)
    target = KubernetesSecretTargetV1(namespace="fyralis", secret_name="jira-source")
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"jira": target}, mount_roots={"jira": root}
    )

    with pytest.raises(SourceCredentialCustodyError, match="escaped"):
        resolver.resolve(
            SourceSecretReferenceV1(
                secret_id="secret://kubernetes/fyralis/jira-source/credential"
            )
        )
    with pytest.raises(SourceCredentialCustodyError, match="not mounted"):
        resolver.resolve(
            SourceSecretReferenceV1(
                secret_id="secret://kubernetes/fyralis/other-source/credential"
            )
        )


@pytest.mark.parametrize(
    "values",
    [
        {"namespace": "UPPER", "secret_name": "grafana"},
        {"namespace": "fyralis", "secret_name": "bad/name"},
        {"namespace": "fyralis", "secret_name": "grafana", "secret_key": "bad/key"},
    ],
)
def test_kubernetes_target_rejects_invalid_names(values: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        KubernetesSecretTargetV1(**values)
