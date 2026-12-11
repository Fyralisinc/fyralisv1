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
from fyralis.app.aws_authority import (
    CurrentAwsAuthorityV1,
    current_aws_authority_v1,
    load_current_aws_configuration_v1,
)
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_sourceauthority import load_current_discord_selection_v1
from fyralis.app.figma_authority import (
    CurrentApprovedFigmaAuthorityV1,
    FigmaAuthorizationProjector,
    current_figma_authority_v1,
    load_current_figma_configuration_v1,
)
from fyralis.app.github_installation_authority import PostgresGitHubInstallationAuthorityStore
from fyralis.app.grafana_authority import load_current_grafana_configuration_v1
from fyralis.app.grafana_ingestion_capability import (
    CurrentApprovedGrafanaConfigurationV1,
    current_grafana_authority_v1,
)
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.hr_source_authority import (
    HRConfigurationV1,
    current_hr_authority_v1,
    load_current_hr_configuration_v1,
)
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.app.managed_native_chat_authority import (
    CurrentManagedChatAuthorityV2,
    current_managed_chat_authority_v2,
)
from fyralis.app.miro_authority import CurrentApprovedMiroInstallationV1, current_miro_authority_v1
from fyralis.app.settings import load_role_settings
from fyralis.app.slack_installation_authority import (
    PostgresSlackInstallationAuthorityStore,
    trusted_slack_authority_v1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import (
    load_current_miro_configuration_v1,
    load_current_slack_configuration_v1,
)
from fyralis.app.telegram_current import load_current_telegram_native_chat_authority_v2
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
        load_miro_authority: CurrentApprovedMiroInstallationV1 | None = None,
        load_figma_authority: CurrentApprovedFigmaAuthorityV1 | None = None,
        load_grafana_authority: CurrentApprovedGrafanaConfigurationV1 | None = None,
        load_hr_authority: Callable[[], HRConfigurationV1 | None] | None = None,
        load_chat_authority: CurrentManagedChatAuthorityV2 | None = None,
        load_aws_authority: CurrentAwsAuthorityV1 | None = None,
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

        if source_type not in {
            "aws",
            "github",
            "jira",
            "slack",
            "miro",
            "figma",
            "grafana",
            "ashby",
            "hibob",
            "discord",
            "telegram",
        }:
            raise ValueError("managed pre-Think source is not supported")
        if source_type == "miro" and load_miro_authority is None:
            raise ValueError("Miro pre-Think requires the current approved installation loader")
        if source_type == "figma" and load_figma_authority is None:
            raise ValueError("Figma pre-Think requires current approved authority")
        if source_type == "grafana" and load_grafana_authority is None:
            raise ValueError("Grafana pre-Think requires current approved authority")
        if source_type in {"ashby", "hibob"} and load_hr_authority is None:
            raise ValueError("HR pre-Think requires current approved authority")
        if source_type in {"discord", "telegram"} and load_chat_authority is None:
            raise ValueError("Managed chat pre-Think requires current approved authority")
        if source_type == "aws" and load_aws_authority is None:
            raise ValueError("AWS pre-Think requires current approved authority")
        self._aws_authority = load_aws_authority
        self._chat_authority = load_chat_authority
        self._hr_authority = load_hr_authority
        self._miro_authority = load_miro_authority
        self._figma_authority = load_figma_authority
        self._grafana_authority = load_grafana_authority
        self._type = source_type
        self._namespace, self._kind = {
            "aws": ("aws.resource.arn", ObjectKind.OTHER),
            "discord": ("discord.channel.identity.v1", ObjectKind.OTHER),
            "telegram": ("telegram.dialog.identity.v2", ObjectKind.OTHER),
            "ashby": ("ashby.job.id", ObjectKind.DOCUMENT),
            "hibob": ("hibob.employee.id", ObjectKind.DOCUMENT),
            "github": ("github.repository.id", ObjectKind.REPOSITORY),
            "jira": ("jira.project.id", ObjectKind.PROJECT),
            "slack": ("slack.channel.id", ObjectKind.OTHER),
            "miro": ("miro.board.id", ObjectKind.OTHER),
            "figma": ("figma.file.key", ObjectKind.DOCUMENT),
            "grafana": ("grafana.alert.occurrence.identity.v1", ObjectKind.OTHER),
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
        elif self._type == "miro":
            assert self._miro_authority is not None
            miro = self._miro_authority()
            if miro is None:
                return None
            current_miro_authority_v1(self._connect, miro)
            if (
                miro.tenant_id != self._tenant
                or miro.source_instance_id != self._source
                or miro.connector_installation_id != self._connector
                or miro.installation_generation != native["installation_generation"]
            ):
                raise PermissionError("Miro pre-Think loader differs from bound native source")
            access = {board: miro.required_compartments for board in miro.selected_board_ids}
        elif self._type == "figma":
            assert self._figma_authority is not None
            figma = self._figma_authority()
            if figma is None:
                return None
            if (
                figma.tenant_id,
                figma.source_instance_id,
                figma.connector_installation_id,
                figma.installation_generation,
            ) != (self._tenant, self._source, self._connector, native["installation_generation"]):
                raise PermissionError("Figma pre-Think loader differs from bound native source")
            trusted_figma = current_figma_authority_v1(self._connect, figma)
            FigmaAuthorizationProjector(
                self._connect, self._figma_authority
            ).prepare_current_authority(figma)
            access = {
                key: trusted_figma.required_compartments
                for key in trusted_figma.allowed_primary_references
            }
        elif self._type == "grafana":
            assert self._grafana_authority is not None
            grafana = self._grafana_authority()
            if grafana is None:
                return None
            if (
                grafana.tenant_id,
                grafana.source_instance_id,
                grafana.connector_installation_id,
                grafana.installation_generation,
            ) != (self._tenant, self._source, self._connector, native["installation_generation"]):
                raise PermissionError("Grafana pre-Think loader differs from bound native source")
            current_grafana_authority_v1(self._connect, grafana)
            access = {
                f"{item.resource_kind}:{item.resource_uid}": item.required_compartments
                for item in grafana.resource_audiences
            }
        elif self._type in {"discord", "telegram"}:
            assert self._chat_authority is not None
            chat = current_managed_chat_authority_v2(self._connect, self._chat_authority)
            if chat is None:
                return None
            if chat.installation.model_dump(exclude={"active"}) != assertion.model_dump():
                raise PermissionError("Chat pre-Think loader differs from bound native source")
            access = {
                item.reference_value: item.access.required_compartments
                for item in chat.accepted_references
                if item.reference_namespace == self._namespace
            }
        elif self._type in {"ashby", "hibob"}:
            assert self._hr_authority is not None
            hr = self._hr_authority()
            if hr is None:
                return None
            trusted_hr = current_hr_authority_v1(self._connect, hr)
            if (
                hr.tenant_id,
                hr.source_instance_id,
                hr.connector_installation_id,
                hr.installation_generation,
                trusted_hr.installation.source_type,
            ) != (
                self._tenant,
                self._source,
                self._connector,
                native["installation_generation"],
                self._type,
            ):
                raise PermissionError("HR pre-Think loader differs from bound native source")
            # Only accepted source snapshots project primary access. Listing an organization
            # or omitting a record is never authority to admit/remove all provider records.
            with self._connect() as c:
                hr_heads = c.execute(
                    """SELECT reference_value,required_compartments
                       FROM ingestion.scope_authorization_heads
                       WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind='primary'
                         AND reference_namespace=%s AND access_state='allowed'
                         AND installation_generation=%s""",
                    (self._tenant, self._source, self._namespace, hr.installation_generation),
                ).fetchall()
            access = {row[0]: frozenset(row[1]) for row in hr_heads}
        elif self._type == "aws":
            assert self._aws_authority is not None
            aws = self._aws_authority()
            if aws is None:
                return None
            trusted_aws = current_aws_authority_v1(self._connect, aws)
            if trusted_aws.installation.model_dump(exclude={"active"}) != assertion.model_dump():
                raise PermissionError("AWS pre-Think loader differs from bound native source")
            with self._connect() as c:
                heads = c.execute(
                    "SELECT reference_value,required_compartments FROM ingestion.scope_authorization_heads "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind='primary' AND reference_namespace=%s "
                    "AND access_state='allowed' AND installation_generation=%s",
                    (self._tenant, self._source, self._namespace, aws.installation_generation),
                ).fetchall()
            access = {row[0]: frozenset(row[1]) for row in heads}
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
        for repository in (
            []
            if self._type in {"aws", "grafana", "ashby", "hibob", "discord", "telegram"}
            else sorted(approved | {row[0] for row in known})
        ):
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
    load_miro_authority: CurrentApprovedMiroInstallationV1 | None = None,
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
    miro_configurations = tuple(
        item for item in getattr(runtime, "machine_sources", ()) if item.source_key == "miro"
    )
    if len(miro_configurations) > 1:
        raise ValueError("managed pre-Think supports one configured Miro source")
    if (
        not miro_configurations
        and runtime.github is None
        and runtime.jira is None
        and runtime.slack_notion is None
        and runtime.discord is None
        and runtime.telegram is None
        and not any(
            item.source_key in {"aws", "figma", "grafana", "ashby", "hibob"}
            for item in runtime.machine_sources
        )
        and load_miro_authority is None
    ):
        raise ValueError(
            "managed pre-Think requires a configured GitHub, Jira, Slack or Miro source"
        )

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

    if load_miro_authority is None and miro_configurations:

        def current_miro() -> Any:
            return load_current_miro_configuration_v1(
                miro_configurations[0], store=slack_lifecycles, tenant_id=runtime.tenant_id
            )

        load_miro_authority = current_miro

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
            try:
                artifact = load_current_slack_configuration_v1(
                    runtime.slack_notion, store=slack_lifecycles, tenant_id=runtime.tenant_id
                )
            except PermissionError:
                artifact = None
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
        if load_miro_authority is not None:
            try:
                miro = load_miro_authority()
            except PermissionError:
                miro = None
            if miro is not None:
                if miro.tenant_id != runtime.tenant_id:
                    raise PermissionError("Miro approved loader belongs to another tenant")
                bindings.append(
                    (
                        "miro",
                        miro.tenant_id,
                        miro.source_instance_id,
                        miro.connector_installation_id,
                    )
                )
        chat_loaders: dict[str, CurrentManagedChatAuthorityV2] = {}
        if runtime.discord is not None:
            discord_configuration = runtime.discord

            def current_discord() -> Any:
                selected = load_current_discord_selection_v1(
                    discord_configuration, store=slack_lifecycles, tenant_id=runtime.tenant_id
                )
                return None if selected is None else selected.trusted_authority()

            chat_loaders["discord"] = current_discord
        if runtime.telegram is not None:
            telegram_configuration = runtime.telegram

            def current_telegram() -> Any:
                return load_current_telegram_native_chat_authority_v2(
                    telegram_configuration, store=slack_lifecycles, tenant_id=runtime.tenant_id
                )

            chat_loaders["telegram"] = current_telegram
        for kind, loader in chat_loaders.items():
            try:
                trusted = current_managed_chat_authority_v2(source_connection, loader)
            except PermissionError:
                trusted = None
            if trusted is not None:
                installation = trusted.installation
                bindings.append(
                    (
                        kind,
                        installation.tenant_id,
                        installation.source_instance_id,
                        installation.connector_installation_id,
                    )
                )
        for machine in runtime.machine_sources:
            if machine.source_key in {"aws", "figma", "grafana", "ashby", "hibob"}:
                bindings.append(
                    (
                        machine.source_key,
                        runtime.tenant_id,
                        machine.source_instance_id,
                        machine.connector_installation_id,
                    )
                )
        machine_configs: dict[tuple[str, str], Any] = {
            (item.source_key, item.connector_installation_id): item
            for item in runtime.machine_sources
        }

        def machine_loader(kind: str, connector: str) -> Callable[[], Any]:
            configuration = machine_configs[(kind, connector)]

            def load() -> Any:
                if kind == "aws":
                    return load_current_aws_configuration_v1(
                        configuration, store=slack_lifecycles, tenant_id=runtime.tenant_id
                    )
                if kind == "figma":
                    return load_current_figma_configuration_v1(
                        configuration, store=slack_lifecycles, tenant_id=runtime.tenant_id
                    )
                if kind in {"ashby", "hibob"}:
                    return load_current_hr_configuration_v1(
                        configuration, store=slack_lifecycles, tenant_id=runtime.tenant_id
                    )
                return load_current_grafana_configuration_v1(
                    configuration, store=slack_lifecycles, tenant_id=runtime.tenant_id
                )

            return load

        return [
            ManagedSourcePreThinkWorker(
                lambda: psycopg.connect(environment["FYRALIS_DATABASE_URL"], connect_timeout=10),
                tenant_id=TenantId(tenant),
                source_instance_id=SourceInstanceId(source),
                connector_installation_id=connector,
                source_type=kind,
                load_miro_authority=load_miro_authority if kind == "miro" else None,
                load_aws_authority=machine_loader(kind, connector) if kind == "aws" else None,
                load_figma_authority=machine_loader(kind, connector) if kind == "figma" else None,
                load_grafana_authority=machine_loader(kind, connector)
                if kind == "grafana"
                else None,
                load_hr_authority=machine_loader(kind, connector)
                if kind in {"ashby", "hibob"}
                else None,
                load_chat_authority=chat_loaders.get(kind),
                clock=clock,
            )
            for kind, tenant, source, connector in bindings
        ]

    def tick() -> bool:
        for worker in workers():
            try:
                worker.process_one()
            except PermissionError:
                # Missing current discovery or changed authority cannot grant readiness;
                # independent source workers must continue while its control delivery catches up.
                continue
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
