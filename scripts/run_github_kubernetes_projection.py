"""Run inside the local qualification pod; never print credential bytes."""

from __future__ import annotations

import json
import secrets
import sys
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr

from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretTargetV1,
)
from fyralis.app.source_onboarding_github_manifest import (
    GitHubAppManifestCustodyV1,
    GitHubAppManifestGrantV1,
    GitHubAppRegistrationContextV1,
)
from fyralis.connectors.github import GitHubAccountTypeV1, GitHubSecretReferenceV1

ROOT = Path("/var/run/secrets/fyralis/github")


def verify() -> None:
    context = GitHubAppRegistrationContextV1.model_validate_json(
        (ROOT / "registration.json").read_bytes(), strict=True
    )
    assert context.connector_installation_id == "github-local-projection"
    key = serialization.load_pem_private_key((ROOT / "private-key.pem").read_bytes(), password=None)
    assert isinstance(key, rsa.RSAPrivateKey)
    assert len((ROOT / "webhook-secret").read_bytes()) >= 32


def main() -> None:
    if "--verify-only" in sys.argv:
        verify()
        print(json.dumps({"restarted_projection_valid": True}))
        return

    def target(key: str) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace="fyralis-github", secret_name="github-app", secret_key=key
        )

    custody = GitHubAppManifestCustodyV1(
        private_key_target=target("private-key.pem"),
        webhook_secret_target=target("webhook-secret"),
        context_target=target("registration.json"),
        patch_secret=InClusterKubernetesSecretPatchV1(),
    )
    for _ in range(2):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode()
        grant = GitHubAppManifestGrantV1(
            github_app_id=1,
            app_slug="synthetic-local",
            app_html_url="https://github.com/apps/synthetic-local",
            owner_id=1,
            owner_login="synthetic-local",
            owner_type=GitHubAccountTypeV1.ORGANIZATION,
            private_key=SecretStr(pem),
            webhook_secret=SecretStr(secrets.token_urlsafe(32)),
        )
        context = GitHubAppRegistrationContextV1(
            connector_installation_id="github-local-projection",
            installation_generation=1,
            github_app_id=grant.github_app_id,
            app_slug=grant.app_slug,
            app_html_url=grant.app_html_url,
            owner_id=grant.owner_id,
            owner_login=grant.owner_login,
            owner_type=grant.owner_type,
            private_key_reference=GitHubSecretReferenceV1(
                secret_id="secret://kubernetes/fyralis-github/github-app/private-key.pem"
            ),
            webhook_secret_reference=GitHubSecretReferenceV1(
                secret_id="secret://kubernetes/fyralis-github/github-app/webhook-secret"
            ),
        )
        custody.put(grant=grant, context=context)
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            if (
                (ROOT / "private-key.pem").read_text() == pem
                and (ROOT / "webhook-secret").read_text() == grant.webhook_secret.get_secret_value()
                and (ROOT / "registration.json").exists()
            ):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Kubernetes credential projection did not converge")
        verify()
    print(
        json.dumps(
            {
                "atomic_custody": True,
                "mounted_projection": True,
                "rotation_projection": True,
                "provider_contacted": False,
            }
        )
    )


if __name__ == "__main__":
    main()
