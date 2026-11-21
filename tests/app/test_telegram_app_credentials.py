"""Private generated key survives crashes and reaches only the exact active mount."""

from __future__ import annotations

import base64
import hashlib
import json

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_credential_custody import KubernetesSecretTargetV1
from fyralis.app.source_onboarding_telegram_runtime import TelegramSourceOnboardingRuntimeConfigV1
from fyralis.app.telegram_app_credentials import (
    TelegramAppConfigurationError,
    TelegramAppCredentialConfigV1,
    TelegramAppCredentialStoreV1,
    TelegramAppProjectionPending,
    load_telegram_app_environment_v1,
)
from fyralis.app.telegram_onboarding_runtime import _load_authority
from tests.app.test_source_onboarding_telegram_runtime import _config
from tests.app.test_telegram_current import _installation, _lifecycle


class SimulatedCrash(BaseException):
    pass


class FakePatch:
    def __init__(self, config):
        self.config = config
        self.value = None
        self.calls = 0
        self.fault = None

    def __call__(self, *, target, merge_patch):
        self.calls += 1
        if self.fault == "before_patch":
            raise SimulatedCrash()
        data = json.loads(merge_patch)["data"][target.secret_key]
        self.value = base64.b64decode(data)
        if self.fault == "after_patch":
            raise SimulatedCrash()

    def mount(self, value=None):
        root = self.config.app_credentials.secret_mount_root
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = root / self.config.app_credentials.secret_target.secret_key
        temporary = root / ".projected-new"
        temporary.write_bytes(self.value if value is None else value)
        temporary.chmod(0o440)
        temporary.replace(path)


def guided_config(tmp_path):
    metadata = tmp_path / "metadata"
    metadata.mkdir(mode=0o700)
    config = _config(metadata)
    private = tmp_path / "owner-private"
    private.mkdir(mode=0o700)
    target = KubernetesSecretTargetV1("synthetic", "telegram-app-credentials", "credential")
    values = config.model_dump(mode="json")
    values.update(
        session_root=str(private / "session"),
        session_secret_reference={
            "secret_id": "secret://kubernetes/synthetic/telegram-app-credentials/credential"
        },
        app_credentials=TelegramAppCredentialConfigV1(
            secret_target=target,
            secret_mount_root=tmp_path / "mount",
            staging_directory=private / "app-staging",
        ).model_dump(mode="json"),
    )
    return TelegramSourceOnboardingRuntimeConfigV1.model_validate_json(
        json.dumps(values), strict=True
    )


def app_store(config, store, patch, *, generation=3):
    authority = _load_authority(config.authority_path).model_copy(
        update={"installation_generation": generation}
    )
    return TelegramAppCredentialStoreV1(
        config.app_credentials,
        authority,
        store=store,
        patch_secret=patch,
        session_root=config.session_root,
        predecessor_generation=generation - 1 if generation > 3 else None,
    )


def key_fingerprint(raw):
    value = json.loads(raw)["session_encryption_key"]
    return hashlib.sha256(value.encode()).hexdigest()


@pytest.mark.parametrize("fault", ["before_patch", "after_patch"])
def test_private_staging_crash_cold_retry_preserves_key_and_waits_exact_mount(
    tmp_path, postgres_database_url, fault
):
    config = guided_config(tmp_path)
    store = PostgresSourceConnectionStoreV1(
        lambda: psycopg.connect(postgres_database_url), tenant_id="tenant-acme"
    )
    patch = FakePatch(config)
    patch.fault = fault
    app = app_store(config, store, patch)
    with pytest.raises(SimulatedCrash):
        app.configure(api_id="12345", api_hash=SecretStr("a" * 32))
    pending = config.app_credentials.staging_directory / "generation-3" / "app.pending.json"
    assert pending.stat().st_mode & 0o777 == 0o600
    original_key = key_fingerprint(pending.read_bytes())
    assert not app.is_ready()
    patch.fault = None
    cold = app_store(config, store, patch)
    cold.configure(api_id="12345", api_hash=SecretStr("a" * 32))
    assert key_fingerprint(patch.value) == original_key
    with pytest.raises(TelegramAppProjectionPending):
        cold.confirm_projection()
    wrong = json.loads(patch.value)
    wrong["api_hash"] = "b" * 32
    patch.mount(json.dumps(wrong).encode())
    with pytest.raises(TelegramAppProjectionPending):
        cold.confirm_projection()
    assert not cold.is_ready()
    patch.mount()
    cold.confirm_projection()
    assert cold.is_ready() and not pending.exists()
    environment = load_telegram_app_environment_v1(
        config.app_credentials, _load_authority(config.authority_path), store=store
    )
    assert (
        hashlib.sha256(environment["FYRALIS_TELEGRAM_SESSION_KEY"].encode()).hexdigest()
        == original_key
    )
    with psycopg.connect(postgres_database_url) as connection:
        rows = connection.execute(
            "SELECT credential_digest,state FROM connector_runtime.source_credential_versions "
            "WHERE source_key='telegram_app'"
        ).fetchall()
    assert len(rows) == 1 and rows[0][1] == "active" and len(rows[0][0]) == 64


def test_explicit_api_correction_and_reviewed_successor_rotation_keep_session_key(
    tmp_path, postgres_database_url
):
    config = guided_config(tmp_path)
    store = PostgresSourceConnectionStoreV1(
        lambda: psycopg.connect(postgres_database_url), tenant_id="tenant-acme"
    )
    patch = FakePatch(config)
    app = app_store(config, store, patch)
    app.configure(api_id="12345", api_hash=SecretStr("a" * 32))
    original_key = key_fingerprint(patch.value)
    app.configure(api_id="45678", api_hash=SecretStr("b" * 32))
    assert key_fingerprint(patch.value) == original_key
    patch.mount()
    app.confirm_projection()
    first = _lifecycle(config, _installation(config, 3), commit_transition=store.commit_transition)
    calls = patch.calls
    with pytest.raises(TelegramAppConfigurationError):
        app.configure(api_id="99999", api_hash=SecretStr("c" * 32))
    assert patch.calls == calls
    first.disconnect(installation_generation=3)
    store.start_successor(connector_installation_id="telegram-acme", predecessor_generation=3)
    successor = app_store(config, store, patch, generation=4)
    successor.configure(api_id="67890", api_hash=SecretStr("c" * 32))
    assert key_fingerprint(patch.value) == original_key
    with pytest.raises(TelegramAppProjectionPending):
        successor.confirm_projection()
    patch.mount()
    successor.confirm_projection()
    second = _lifecycle(config, _installation(config, 4), commit_transition=store.commit_transition)
    second.disconnect(installation_generation=4)
    store.start_successor(connector_installation_id="telegram-acme", predecessor_generation=4)
    reused = app_store(config, store, patch, generation=5)
    reused.reuse_previous()
    assert key_fingerprint(patch.value) == original_key
    patch.mount()
    reused.confirm_projection()
    assert reused.is_ready()


def test_missing_custody_never_regenerates_key_for_existing_encrypted_session(
    tmp_path, postgres_database_url
):
    config = guided_config(tmp_path)
    (config.session_root / "database").mkdir(parents=True, mode=0o700)
    store = PostgresSourceConnectionStoreV1(
        lambda: psycopg.connect(postgres_database_url), tenant_id="tenant-acme"
    )
    patch = FakePatch(config)
    with pytest.raises(TelegramAppConfigurationError, match="never regenerate"):
        app_store(config, store, patch).configure(api_id="12345", api_hash=SecretStr("a" * 32))
    assert patch.calls == 0


@pytest.fixture
def telegram_source_store():
    from fyralis.app.database_access import bind_tenant_session
    from tests.deployment.test_database_access_postgres import _disposable_database

    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            c = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(c, "tenant-acme")
            assert c.info.transaction_status.name == "IDLE"
            return c

        yield PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-acme")
