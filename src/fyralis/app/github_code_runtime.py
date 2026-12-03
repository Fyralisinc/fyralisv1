"""Native code-index role composition. Think and route release are forbidden."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection

from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.github_code_acquisition import DurableGitHubCodeAcquirer
from fyralis.app.github_code_health import start_github_code_health
from fyralis.app.github_code_ingestion import PostgresGitHubCodeAuthorityReader
from fyralis.app.github_code_scheduler import GitHubCodeScheduler
from fyralis.app.github_installation_authority import PostgresGitHubInstallationAuthorityStore
from fyralis.app.settings import load_role_settings
from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_credential_custody import (
    MountedKubernetesSourceCredentialResolverV1,
)
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import _object_configuration
from fyralis.app.worker import PollingRoleRuntime, RoleProcess
from fyralis.code_index import CodeIndexServiceV1, PinnedJinaCodeEmbedderV1
from fyralis.connectors.github import GitHubCloudAcquisitionConfigV1
from fyralis.connectors.github.acquisition import GitHubRuntimeCredentialV1
from fyralis.connectors.github.auth import (
    GitHubAppPrivateKeyV1,
    GitHubAppTokenExchangeConfigV1,
    GitHubInstallationTokenV1,
    mint_github_installation_token_v1,
)
from fyralis.connectors.github.errors import GitHubAcquisitionError
from fyralis.connectors.github.types import GitHubInstallationAuthorityV1
from fyralis.connectors.runtime import (
    RawObjectStoreUnavailable,
    S3CodeObjectStore,
    S3CodeObjectStoreConfig,
    S3RawObjectStore,
)
from fyralis.foundation import Clock, SourceInstanceId, TenantId
from fyralis.ingestion import AuthorityAssertionV1


def compose_github_code_role_process(
    environment: Mapping[str, str],
    *,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    readiness_probe: bool = False,
) -> RoleProcess:
    settings = load_role_settings(RuntimeRole.CODE_INDEX, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)
    if settings.think_enabled or environment.get("FYRALIS_ROUTE_RELEASE_ENABLED") != "false":
        raise ValueError("managed code requires Think and route release disabled")
    thread_profile = environment.get("FYRALIS_CODE_INFERENCE_THREADS", "2")
    if thread_profile not in ("2", "4"):
        raise ValueError("code inference threads must use the qualified 2 or 4 thread profile")
    inference_threads = int(thread_profile)
    runtime = load_source_onboarding_runtime_config_v1(
        Path(environment["FYRALIS_SOURCE_ONBOARDING_CONFIG"])
    )
    config = runtime.github
    if config is None or config.policy is None:
        raise ValueError("managed code requires guided GitHub policy")
    policy = config.policy
    model_root = environment.get("FYRALIS_CODE_EMBEDDING_MODEL_ROOT", "").strip()
    embedder = None
    if model_root:
        path = Path(model_root)
        if not path.is_absolute() or path.is_symlink() or not path.is_dir():
            raise ValueError("code embedding model root must be an absolute nonsymlink directory")
        if not readiness_probe:
            embedder = PinnedJinaCodeEmbedderV1(path, intra_op_threads=inference_threads)
            print(f"GitHub code model ready: inference_threads={inference_threads}", flush=True)
    requests_per_tick = int(environment.get("FYRALIS_CODE_REQUESTS_PER_TICK", "10"))
    if not 1 <= requests_per_tick <= 1000:
        raise ValueError("code requests per tick must remain between one and 1000")
    database_ca = environment.get("FYRALIS_DATABASE_TLS_ROOT_CERT", "")
    if database_ca:
        ca = Path(database_ca)
        if not ca.is_absolute() or not ca.is_file():
            raise ValueError("code database trust must be a mounted CA file")

    def connect() -> Connection[Any]:
        c = (
            psycopg.connect(
                environment["FYRALIS_DATABASE_URL"],
                connect_timeout=10,
                sslmode="verify-full",
                sslrootcert=database_ca,
            )
            if database_ca
            else psycopg.connect(environment["FYRALIS_DATABASE_URL"], connect_timeout=10)
        )
        try:
            bind_tenant_session(c, str(policy.tenant_id))
        except BaseException:
            c.close()
            raise
        return c

    reader = PostgresGitHubCodeAuthorityReader(
        connect,
        tenant_id=TenantId(policy.tenant_id),
        source_instance_id=SourceInstanceId(policy.source_instance_id),
        connector_installation_id=policy.connector_installation_id,
    )

    def provider() -> GitHubInstallationAuthorityV1 | None:
        with connect() as c:
            row = c.execute(
                """SELECT installation_generation FROM connector_runtime.ingestion_installations
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s""",
                (policy.tenant_id, policy.source_instance_id, policy.connector_installation_id),
            ).fetchone()
        if row is None:
            return None
        return PostgresGitHubInstallationAuthorityStore(connect).load(
            AuthorityAssertionV1(
                tenant_id=TenantId(policy.tenant_id),
                source_instance_id=SourceInstanceId(policy.source_instance_id),
                connector_installation_id=policy.connector_installation_id,
                installation_generation=row[0],
                source_type="github",
            )
        )

    raw_config = _object_configuration(environment)
    raw = S3RawObjectStore(raw_config)
    code_objects = S3CodeObjectStore(
        S3CodeObjectStoreConfig(
            bucket=environment["FYRALIS_CODE_S3_BUCKET"],
            endpoint_url=raw_config.endpoint_url,
            allow_insecure_http=raw_config.allow_insecure_http,
            region=raw_config.region,
            retention_class="code-rebuildable",
            server_side_encryption=raw_config.server_side_encryption,
            kms_key_id=raw_config.kms_key_id,
        )
    )
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"github_private_key": config.private_key_target()},
        mount_roots={"github_private_key": config.private_key_mount_root},
    )

    def active_provider() -> GitHubInstallationAuthorityV1:
        value = provider()
        if value is None or not reader(value.tenant_id, str(value.source_instance_id)).active:
            raise PermissionError("current GitHub code authority is fenced")
        return value

    token: GitHubInstallationTokenV1 | None = None

    def credential() -> GitHubRuntimeCredentialV1:
        nonlocal token
        a = provider()
        if a is None:
            raise PermissionError("GitHub code authority unavailable")
        if (
            token is None
            or token.installation_generation != a.installation_generation
            or token.expires_at <= clock.now() + timedelta(seconds=30)
        ):
            key = resolver.resolve(
                SourceSecretReferenceV1(secret_id=a.credential_private_key_reference.secret_id)
            )
            token = mint_github_installation_token_v1(
                GitHubAppTokenExchangeConfigV1(a, config.http_limits),
                GitHubAppPrivateKeyV1(key),
                current_authority=active_provider,
                clock=clock,
            )
        return token.credential

    def tick() -> bool:
        try:
            a = provider()
            if a is None:
                return True
            code = reader(a.tenant_id, str(a.source_instance_id))
            CodeIndexServiceV1(connect, clock=clock).reconcile_access(code)
            if not code.active:
                return True
            acquirer = DurableGitHubCodeAcquirer(
                connect,
                configuration=GitHubCloudAcquisitionConfigV1(a, config.http_limits),
                credential=credential,
                current_authority=active_provider,
                objects=raw,
                clock=clock,
                shutdown_requested=shutdown_requested,
            )
            scheduler = GitHubCodeScheduler(
                connect,
                acquirer=acquirer,
                authority_reader=reader,
                code_objects=code_objects,
                workspace=Path(environment.get("FYRALIS_CODE_WORKSPACE", "/tmp/fyralis-code")),
                clock=clock,
                embedding_model=embedder,
            )
            scheduler.tick(maximum_requests=requests_per_tick)
        except (GitHubAcquisitionError, PermissionError) as error:
            # Scheduler persisted a content-free code failure. Never reactivate a
            # source or clear its permanent failure as part of a worker restart.
            print("GitHub code fenced:", type(error).__name__, flush=True)
        finally:
            idle_wait()
        return True

    def ready() -> bool:
        try:
            with connect() as c:
                if c.execute("SELECT 1").fetchone() != (1,):
                    return False
            raw.check_ready()
            code_objects.check_ready()
        except (psycopg.OperationalError, RawObjectStoreUnavailable):
            return False
        return readiness()

    health = None
    health_port = environment.get("FYRALIS_CODE_HEALTH_PORT", "")
    if health_port and not readiness_probe:
        port = int(health_port)
        if not 1 <= port <= 65535:
            raise ValueError("code health port must be between 1 and 65535")
        health = start_github_code_health(
            ready,
            alive=lambda: not shutdown_requested(),
            address=("0.0.0.0", port),
        )

    def close() -> None:
        if health is not None:
            health.shutdown()
            health.server_close()
        raw.close()
        code_objects.close()

    return RoleProcess(
        settings=settings,
        runtime=PollingRoleRuntime(
            process_one=tick,
            shutdown_requested=shutdown_requested,
            idle_wait=idle_wait,
            readiness=ready,
            close=close,
        ),
    )
