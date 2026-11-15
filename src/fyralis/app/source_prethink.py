"""Bounded managed source catalog, grounding and current-authorization processing.

This worker cannot claim batches, release routes or invoke a model.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.github_installation_authority import PostgresGitHubInstallationAuthorityStore
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.app.settings import load_role_settings
from fyralis.app.slack_installation_authority import (
    PostgresSlackInstallationAuthorityStore,
    trusted_slack_authority_v1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import load_current_slack_configuration_v1
from fyralis.app.worker import PollingRoleRuntime, RoleProcess
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import Clock, PrincipalContext, PrincipalId, SourceInstanceId, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest, SourceReferenceInput


class ManagedSourcePreThinkWorker:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        connector_installation_id: str,
        clock: Clock,
        batch_size: int = 10,
        source_type: str = "github",
    ) -> None:
        if not 1 <= batch_size <= 100:
            raise ValueError("pre-Think batch size must be between one and 100")

        def tenant_connection() -> Connection[Any]:
            connection = connect()
            try:
                # Fresh, non-pooled connection: set session scope before a reader can
                # start its REPEATABLE READ transaction, then restore atomic writes.
                connection.autocommit = True
                connection.execute(
                    "SELECT set_config('fyralis.tenant_id', %s, false)", (tenant_id,)
                )
                connection.autocommit = False
            except BaseException:
                connection.close()
                raise
            return connection

        if source_type not in {"github", "jira", "slack"}:
            raise ValueError("managed pre-Think source is not supported")
        self._type = source_type
        self._namespace, self._kind = {
            "github": ("github.repository.id", ObjectKind.REPOSITORY),
            "jira": ("jira.project.id", ObjectKind.PROJECT),
            "slack": ("slack.channel.id", ObjectKind.OTHER),
        }[source_type]
        self._connect = tenant_connection
        self._tenant = tenant_id
        self._source = source_instance_id
        self._connector = connector_installation_id
        self._clock = clock
        self._limit = batch_size
        self._ledger = EvidenceLedger(self._connect, clock=clock)
        self._objects = ObjectRegistry(self._connect, self._ledger, clock=clock)
        self._authorization = AuthorizationCoordinator(self._connect, clock=clock)
        self._grounder = ExactGroundingWorker(
            self._connect,
            self._ledger,
            clock=clock,
            max_workers=1,
            tenant_id=tenant_id,
            source_instance_id=source_instance_id,
        )

    def _version(self, table: str, key: Mapping[str, object], payload: Mapping[str, object]) -> int:
        # Tables/column names are constants at call sites, not provider input.
        where = " AND ".join(f"{name}=%s" for name in key)
        with self._connect() as c, c.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                f"SELECT * FROM {table} WHERE {where}", tuple(key.values())
            ).fetchone()
        if row is None:
            return 1
        return int(row["authority_version"]) + int(any(row[k] != v for k, v in payload.items()))

    def _scope(
        self,
        kind: str,
        namespace: str,
        value: str,
        allowed: bool,
        compartments: frozenset[str] = frozenset(),
        *,
        generation: int,
    ) -> None:
        key = {
            "tenant_id": self._tenant,
            "source_instance_id": self._source,
            "scope_kind": kind,
            "reference_namespace": namespace,
            "reference_value": value,
        }
        payload = {
            "access_state": "allowed" if allowed else "revoked",
            "required_compartments": sorted(compartments),
            "installation_generation": generation,
        }
        with self._connect() as c:
            existing = c.execute(
                """SELECT access_state, installation_generation
                   FROM ingestion.scope_authorization_heads
                   WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind=%s
                     AND reference_namespace=%s AND reference_value=%s""",
                (self._tenant, self._source, kind, namespace, value),
            ).fetchone()
        if existing is not None and existing[1] is not None and existing[1] > generation:
            return  # An in-flight predecessor cannot change successor scope heads.
        if (
            allowed
            and existing is not None
            and existing[0] != "allowed"
            and existing[1] in {None, generation}
        ):
            return  # Explicit denial survives the same grant's projector/restart.
        version = self._version("ingestion.scope_authorization_heads", key, payload)
        self._authorization.record_scope_access(
            ScopeAuthorizationV1.model_validate(
                {
                    **key,
                    **payload,
                    "required_compartments": compartments,
                    "authority_version": version,
                },
                strict=True,
            )
        )

    def process_one(self) -> dict[str, int] | None:
        key: dict[str, Any] = {"tenant_id": self._tenant, "source_instance_id": self._source}
        with self._connect() as c, c.cursor(row_factory=dict_row) as cursor:
            native = cursor.execute(
                """SELECT runtime.*, lifecycle.installation_generation AS lifecycle_generation,
                          lifecycle.snapshot->>'state' AS lifecycle_state
                   FROM connector_runtime.ingestion_installations runtime
                   JOIN LATERAL (
                     SELECT installation_generation,snapshot
                     FROM connector_runtime.source_connection_snapshots
                     WHERE tenant_id=runtime.tenant_id
                       AND connector_installation_id=runtime.connector_installation_id
                     ORDER BY installation_generation DESC LIMIT 1
                   ) lifecycle ON true
                   WHERE runtime.tenant_id=%s AND runtime.source_instance_id=%s
                     AND runtime.connector_installation_id=%s AND runtime.source_type=%s""",
                (self._tenant, self._source, self._connector, self._type),
            ).fetchone()
        if native is None:
            return None  # No managed source is configured; never grant a component-only source.
        active = bool(
            native["enabled"]
            and not native["paused"]
            and native["lifecycle_generation"] == native["installation_generation"]
            and native["lifecycle_state"] in {"active", "healthy"}
        )
        if self._type == "github":
            payload: dict[str, Any] = {
                "connector_installation_id": self._connector,
                "installation_generation": native["installation_generation"],
                "active": active,
            }
            version = self._version("ingestion.installation_authorization_heads", key, payload)
            self._authorization.record_installation(
                InstallationAuthorizationV1(
                    **key,
                    **payload,
                    authority_version=version,
                )
            )
        if not active:
            return None
        if self._type == "github":
            self._scope(
                "installation",
                "connector.installation.id",
                self._connector,
                True,
                generation=native["installation_generation"],
            )
        assertion = AuthorityAssertionV1(
            **key,
            connector_installation_id=self._connector,
            installation_generation=native["installation_generation"],
            source_type=self._type,
        )
        if self._type == "github":
            github = PostgresGitHubInstallationAuthorityStore(self._connect).load(assertion)
            if not github.enabled:
                return None
            access = {
                str(repo): frozenset({f"github.repository:{repo}"})
                for repo in github.allowed_repository_ids
            }
        elif self._type == "jira":
            jira = PostgresJiraInstallationAuthorityStore(self._connect).load(assertion)
            if not jira.installation.active:
                return None
            access = {
                item.project_id: item.access.required_compartments
                for item in jira.accepted_project_access
                if item.project_id in jira.allowed_project_ids
            }
        else:
            slack = trusted_slack_authority_v1(
                PostgresSlackInstallationAuthorityStore(self._connect).load(assertion)
            )
            if not slack.installation.active:
                return None
            access = {
                item.channel_id: item.access.required_compartments
                for item in slack.accepted_channel_access
                if item.channel_id in slack.allowed_channel_ids
            }
        approved = set(access)
        with self._connect() as c:
            known = c.execute(
                """SELECT reference_value FROM ingestion.primary_lifecycle_heads
                   WHERE tenant_id=%s AND source_instance_id=%s
                     AND reference_namespace=%s""",
                (self._tenant, self._source, self._namespace),
            ).fetchall()
        for repository in sorted(approved | {row[0] for row in known}):
            allowed = repository in approved
            if self._type == "github":
                primary_key: dict[str, Any] = {
                    **key,
                    "reference_namespace": self._namespace,
                    "reference_value": repository,
                }
                state: dict[str, Any] = {"lifecycle_state": "active" if allowed else "removed"}
                revision = self._version("ingestion.primary_lifecycle_heads", primary_key, state)
                self._authorization.record_primary_lifecycle(
                    PrimaryLifecycleAuthorizationV1(
                        **primary_key,
                        **state,
                        authority_version=revision,
                    )
                )
                self._scope(
                    "primary",
                    self._namespace,
                    repository,
                    allowed,
                    access[repository] if allowed else frozenset(),
                    generation=native["installation_generation"],
                )
            if allowed:
                self._objects.register(
                    RegisterObjectRequest(
                        tenant_id=self._tenant,
                        kind=self._kind,
                        canonical_name=(
                            f"GitHub repository {repository}"
                            if self._type == "github"
                            else f"{self._type} {self._kind.value} {repository}"
                        ),
                        source_reference=SourceReferenceInput(
                            source_instance_id=self._source,
                            namespace=self._namespace,
                            value=repository,
                        ),
                    ),
                    (
                        f"github-native-repository-v1:{self._source}:{repository}"
                        if self._type == "github"
                        else f"{self._type}-native-primary-v1:{self._source}:{repository}"
                    ),
                )
        grounded = self._grounder.run_batch(
            worker_id=f"{self._type}-prethink:{self._connector}",
            limit=self._limit,
            lease_until=self._clock.now() + timedelta(minutes=1),
        )
        with self._connect() as c, c.cursor(row_factory=dict_row) as cursor:
            work = cursor.execute(
                """SELECT w.*,e.source_item_key,e.revision_order,e.author_locator,
                          source.current_head_evidence_id,
                          EXISTS(SELECT 1 FROM ingestion.normalized_delivery_receipts receipt
                            WHERE receipt.tenant_id=w.tenant_id
                              AND receipt.evidence_id=w.evidence_id
                              AND receipt.grounding_work_id=w.grounding_work_id
                              AND receipt.outcome='EVIDENCE_STORED_PENDING_GROUNDING'
                              AND receipt.validated_authority @> %s::jsonb) AS witnessed
                   FROM ingestion.grounding_readiness_work w
                   JOIN evidence.items e USING(tenant_id,evidence_id)
                   JOIN evidence.source_items source ON source.tenant_id=e.tenant_id
                     AND source.source_instance_id=e.source_instance_id
                     AND source.source_item_key=e.source_item_key
                   WHERE w.tenant_id=%s AND w.source_instance_id=%s
                     AND w.current_state IN ('GROUNDING_COMPLETE_PENDING_AUTHORIZATION',
                                              'ACCESS_PARKED','READY_FOR_THINK')
                   ORDER BY w.updated_at,w.grounding_work_id LIMIT %s""",
                (
                    json.dumps(
                        {
                            **key,
                            "connector_installation_id": self._connector,
                            "installation_generation": native["installation_generation"],
                            "source_type": self._type,
                        }
                    ),
                    self._tenant,
                    self._source,
                    self._limit,
                ),
            ).fetchall()
        ready = 0
        principal = PrincipalContext(
            tenant_id=self._tenant,
            principal_id=PrincipalId(f"{self._type}-ingestion"),
            policy_version=1,
            compartments=frozenset().union(*access.values()),
        )
        for row in work:
            repo = row["primary_object_claim"]["reference_value"]
            if (
                self._type == "github"
                and row["witnessed"]
                and row["current_head_evidence_id"] == row["evidence_id"]
                and repo in approved
                and row["revision_order"] is not None
            ):
                revision = int(row["revision_order"]) + 1
                # Provider lifecycle heads newer than this snapshot must never be resurrected.
                with self._connect() as c:
                    current = c.execute(
                        "SELECT authority_version, lifecycle_state "
                        "FROM ingestion.item_lifecycle_heads "
                        "WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s",
                        (self._tenant, self._source, row["source_item_key"]),
                    ).fetchone()
                if current is None or current[0] < revision:
                    self._authorization.record_item_lifecycle(
                        ItemLifecycleAuthorizationV1(
                            **key,
                            source_item_key=row["source_item_key"],
                            authority_version=revision,
                            lifecycle_state="active",
                        )
                    )
                self._scope(
                    "item",
                    "source.item.key",
                    row["source_item_key"],
                    True,
                    access[repo],
                    generation=native["installation_generation"],
                )
            decision = self._authorization.evaluate(
                tenant_id=self._tenant,
                grounding_work_id=row["grounding_work_id"],
                principal=principal,
            )
            ready += int(decision.decision == "READY_FOR_THINK")
        return {
            "grounded": grounded.completed_pending_authorization,
            "evaluated": len(work),
            "ready": ready,
        }


def compose_managed_prethink_role_process(
    environment: Mapping[str, str],
    *,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    settings = load_role_settings(RuntimeRole.IDENTITY_REPAIR_REDRIVE, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)
    if (
        settings.think_enabled
        or environment.get("FYRALIS_ROUTE_RELEASE_ENABLED", "false") != "false"
    ):
        raise ValueError("Managed pre-Think composition requires Think and route release disabled")
    for name in ("FYRALIS_SOURCE_ONBOARDING_CONFIG", "FYRALIS_DATABASE_URL"):
        if not environment.get(name, "").strip():
            raise ValueError(f"{name} is required for managed pre-Think")
    runtime = load_source_onboarding_runtime_config_v1(
        Path(environment["FYRALIS_SOURCE_ONBOARDING_CONFIG"])
    )
    if runtime.github is None and runtime.jira is None and runtime.slack_notion is None:
        raise ValueError("managed pre-Think requires a configured GitHub, Jira or Slack source")

    def source_connection() -> Connection[Any]:
        connection = psycopg.connect(environment["FYRALIS_DATABASE_URL"], connect_timeout=10)
        try:
            bind_tenant_session(connection, runtime.tenant_id)
        except BaseException:
            connection.close()
            raise
        return connection

    slack_lifecycles = PostgresSourceConnectionStoreV1(
        source_connection, tenant_id=runtime.tenant_id
    )

    def workers() -> list[ManagedSourcePreThinkWorker]:
        # Resolve learned Slack identity from the protected activated artifact each tick.
        # No manual workspace ID and no restart required after OAuth/activation.
        bindings = []
        if runtime.github is not None and runtime.github.policy is not None:
            policy = runtime.github.policy
            bindings.append(
                (
                    "github",
                    policy.tenant_id,
                    policy.source_instance_id,
                    policy.connector_installation_id,
                )
            )
        if runtime.jira is not None:
            bindings.append(
                (
                    "jira",
                    runtime.tenant_id,
                    runtime.jira.source_instance_id,
                    runtime.jira.connector_installation_id,
                )
            )
        if runtime.slack_notion is not None:
            artifact = load_current_slack_configuration_v1(
                runtime.slack_notion,
                store=slack_lifecycles,
                tenant_id=runtime.tenant_id,
            )
            if artifact is not None and artifact.enabled:
                if artifact.tenant_id != runtime.tenant_id:
                    raise PermissionError("Slack activation belongs to another tenant")
                bindings.append(
                    (
                        "slack",
                        artifact.tenant_id,
                        artifact.source_instance_id,
                        artifact.connector_installation_id,
                    )
                )
        return [
            ManagedSourcePreThinkWorker(
                lambda: psycopg.connect(environment["FYRALIS_DATABASE_URL"], connect_timeout=10),
                tenant_id=TenantId(tenant),
                source_instance_id=SourceInstanceId(source),
                connector_installation_id=connector,
                source_type=kind,
                clock=clock,
            )
            for kind, tenant, source, connector in bindings
        ]

    def tick() -> bool:
        for worker in workers():
            worker.process_one()
        idle_wait()
        return True

    def ready() -> bool:
        try:
            with psycopg.connect(
                environment["FYRALIS_DATABASE_URL"], connect_timeout=10
            ) as connection:
                if connection.execute("SELECT 1").fetchone() != (1,):
                    return False
        except psycopg.OperationalError:
            return False
        return readiness()

    return RoleProcess(
        settings=settings,
        runtime=PollingRoleRuntime(
            process_one=tick,
            shutdown_requested=shutdown_requested,
            idle_wait=idle_wait,
            readiness=ready,
        ),
    )
