"""Explicit operational account installation over native clients, grants and dispatch."""

import ipaddress
import os
from collections.abc import Callable
from dataclasses import replace
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceRuntimeCredentialV1,
    validate_trial_base_url,
)
from fyralis.foundation import AccessLabel, Contract, TenantId
from fyralis.tools import ToolBinding, ToolConnection, ToolContext, ToolRejected, ToolResource

Key = Annotated[str, Field(min_length=1, max_length=200)]


class OperationalAccount(Contract):
    provider: Literal["slack", "jira"]
    mode: Literal["simulator", "live"]
    connection_id: Key
    actor_id: Key
    generation: Annotated[int, Field(ge=1)]
    base_url: Annotated[str, Field(max_length=2000)]
    credential: EnvironmentSecretReferenceV1
    authorization_scheme: Literal["Bearer", "Basic"] = "Bearer"
    resource_labels: dict[Key, frozenset[str]] = Field(min_length=1, max_length=256)
    project_issue_types: dict[Key, frozenset[Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]]] = (
        Field(default_factory=dict, max_length=64)
    )

    @model_validator(mode="after")
    def reviewed_scope(self) -> "OperationalAccount":
        validate_trial_base_url(self.base_url)
        if self.mode == "simulator":
            url = urlsplit(self.base_url)
            try:
                local = ipaddress.ip_address(url.hostname or "").is_loopback
            except ValueError:
                local = False
            if not local or url.port is None:
                raise ValueError(
                    "Native simulators require an explicit literal loopback origin and port"
                )
        if self.provider == "slack" and self.project_issue_types:
            raise ValueError("Slack has no Jira issue-type configuration")
        if any(
            not key.startswith("project:") or key not in self.resource_labels or not types
            for key, types in self.project_issue_types.items()
        ):
            raise ValueError("Jira issue types require installed exact project resources")
        return self


def _unqualified_live(account: OperationalAccount) -> None:
    raise PermissionError(
        "Live account construction requires current source-bound qualification and exact operating authority"
    )


def operational_bindings(
    account: OperationalAccount,
    *,
    tenant_id: TenantId,
    read_connection: Callable[[str], ToolConnection | None],
    authorize_live: Callable[[OperationalAccount], None] = _unqualified_live,
) -> tuple[ToolBinding, ...]:
    """Construction registers no connection/grant, and never contacts the provider."""
    expected = read_connection(account.connection_id)
    if expected is None or (
        expected.tenant_id,
        expected.provider,
        expected.actor_id,
        expected.generation,
        expected.active,
    ) != (tenant_id, account.provider, account.actor_id, account.generation, True):
        raise PermissionError(
            "Restore the exact configured native account and generation before constructing its transport"
        )
    if account.mode == "live":
        authorize_live(account)
    raw = os.environ.get(account.credential.variable_name)
    if raw is None or not raw.strip():
        raise ValueError("The configured operational credential reference is unavailable")
    from fyralis.connectors.operations import (
        jira_bindings,
        jira_work_bindings,
        slack_bindings,
        slack_work_bindings,
    )
    from fyralis.connectors.operations.company import OperationalHttpClient

    client = OperationalHttpClient(
        base_url=account.base_url,
        credential=SourceRuntimeCredentialV1(secret=SecretStr(raw)),
        authorization_scheme=account.authorization_scheme,
    )
    labels = {
        key: AccessLabel(tenant_id=tenant_id, required_compartments=value)
        for key, value in account.resource_labels.items()
    }
    if account.provider == "slack":
        bindings = (
            *slack_bindings(account.connection_id, client, labels),
            *slack_work_bindings(account.connection_id, client, labels),
        )
    else:
        bindings = (
            *jira_bindings(account.connection_id, client, labels),
            *jira_work_bindings(
                account.connection_id,
                client,
                labels,
                project_issue_types=account.project_issue_types,
            ),
        )

    def pinned(binding: ToolBinding) -> ToolBinding:
        def resolve(ctx: ToolContext, args: Contract) -> tuple[ToolResource, ...]:
            if ctx.connection != expected:
                raise ToolRejected(
                    "connection_changed",
                    "Rebuild the account transport for its current credential generation.",
                )
            return binding.resolve(ctx, args)

        return replace(binding, resolve=resolve)

    return tuple(pinned(binding) for binding in bindings)
