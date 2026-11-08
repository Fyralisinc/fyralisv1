import hashlib
import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path

from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    JiraCloudDiscoveryResultV1,
    JiraCloudTrialInstallationConfigV1,
    NotionDiscoveryResultV1,
    NotionInstallationConfigV1,
    NotionTrialLimitsV1,
    NotionTrustedPageV1,
    SlackDiscoveryResultV1,
    SlackInstallationConfigV1,
    SlackTrialLimitsV1,
    SlackTrustedChannelV1,
    SourceHttpLimitsV1,
    canonical_notion_object_id,
)
from fyralis.connectors.jira import JiraAuthModeV1
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId


class TrialOnboardingError(Exception):
    """Safe trial-onboarding failure without provider credentials."""


def build_slack_trial_configuration(
    inventory: SlackDiscoveryResultV1,
    *,
    selected_conversation_ids: frozenset[str],
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    credential_variable_name: str,
    oldest_timestamp: str,
    base_url: str,
    restricted_compartments: Mapping[str, frozenset[str]] | None = None,
) -> SlackInstallationConfigV1:
    discovered = {item.conversation_id: item for item in inventory.conversations}
    if not selected_conversation_ids or not selected_conversation_ids <= set(discovered):
        raise TrialOnboardingError("selected resource is outside Slack discovery")
    labels = dict(restricted_compartments or {})
    if set(labels) - selected_conversation_ids:
        raise TrialOnboardingError("Slack access label is outside selected scope")
    selected = []
    for conversation_id in sorted(selected_conversation_ids):
        conversation = discovered[conversation_id]
        compartments = labels.get(conversation_id, frozenset())
        if conversation.kind == "public_channel":
            if compartments:
                raise TrialOnboardingError("public Slack channels cannot be restricted here")
        elif not compartments:
            raise TrialOnboardingError(
                "restricted Slack conversations require explicit access compartments"
            )
        selected.append(
            SlackTrustedChannelV1(
                channel_id=conversation.conversation_id,
                display_name=conversation.display_name,
                conversation_kind=conversation.kind,
                access=AccessLabel(
                    tenant_id=TenantId(tenant_id),
                    required_compartments=compartments,
                ),
            )
        )
    return SlackInstallationConfigV1(
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId(source_instance_id),
        connector_installation_id=connector_installation_id,
        installation_generation=installation_generation,
        enabled=False,
        base_url=base_url,
        expected_workspace_id=inventory.workspace_id,
        credential_reference=EnvironmentSecretReferenceV1(variable_name=credential_variable_name),
        allowed_channel_ids=selected_conversation_ids,
        authorized_user_id=inventory.authorizing_user_id,
        selected_conversations=tuple(selected),
        conversation_kinds=frozenset(
            item.kind
            for item in inventory.conversations
            if item.conversation_id in selected_conversation_ids
        ),
        oldest_timestamp=oldest_timestamp,
        http_limits=SourceHttpLimitsV1(),
        limits=SlackTrialLimitsV1(),
    )


def build_notion_trial_configuration(
    inventory: NotionDiscoveryResultV1,
    *,
    selected_page_ids: frozenset[str],
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    credential_variable_name: str,
    base_url: str,
    notion_version: str,
    page_compartments: Mapping[str, frozenset[str]] | None = None,
) -> NotionInstallationConfigV1:
    if not selected_page_ids:
        raise TrialOnboardingError("at least one Notion page must be selected")
    selected_page_ids = frozenset(canonical_notion_object_id(item) for item in selected_page_ids)
    discovered = {item.page_id: item for item in inventory.pages}
    if not selected_page_ids <= set(discovered):
        raise TrialOnboardingError("selected resource is outside Notion discovery")
    labels = {
        canonical_notion_object_id(key): value
        for key, value in (page_compartments or {}).items()
    }
    if set(labels) != set(selected_page_ids):
        raise TrialOnboardingError(
            "every selected Notion page requires an explicit access classification"
        )
    configuration = NotionInstallationConfigV1(
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId(source_instance_id),
        connector_installation_id=connector_installation_id,
        installation_generation=installation_generation,
        enabled=False,
        base_url=base_url,
        expected_workspace_identity=inventory.workspace_identity,
        credential_reference=EnvironmentSecretReferenceV1(variable_name=credential_variable_name),
        allowed_page_ids=selected_page_ids,
        selected_pages=tuple(
            NotionTrustedPageV1(
                page_id=page_id,
                display_name=discovered[page_id].display_name,
                access=AccessLabel(
                    tenant_id=TenantId(tenant_id),
                    required_compartments=labels[page_id],
                ),
            )
            for page_id in sorted(selected_page_ids)
        ),
        notion_version=notion_version,
        http_limits=SourceHttpLimitsV1(),
        limits=NotionTrialLimitsV1(),
    )
    return configuration


def build_jira_cloud_trial_configuration(
    inventory: JiraCloudDiscoveryResultV1,
    *,
    selected_project_ids: frozenset[str],
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    credential_variable_name: str,
    account_email: str | None = None,
) -> JiraCloudTrialInstallationConfigV1:
    discovered = {item.project_id for item in inventory.projects}
    if not selected_project_ids or not selected_project_ids <= discovered:
        raise TrialOnboardingError("selected resource is outside Jira discovery")
    if account_email is not None and hashlib.sha256(
        account_email.encode("utf-8")
    ).hexdigest() != inventory.account_email_digest:
        # Compatibility for the retired token-based operator script. The production OAuth
        # onboarding does not request or persist an email address.
        raise TrialOnboardingError("Jira account email does not match discovery")
    return JiraCloudTrialInstallationConfigV1(
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId(source_instance_id),
        connector_installation_id=connector_installation_id,
        installation_generation=installation_generation,
        enabled=False,
        site_url=inventory.site_url,
        cloud_id=inventory.cloud_id,
        auth_mode=JiraAuthModeV1.OAUTH_BEARER,
        expected_account_id=inventory.account_id,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name=credential_variable_name
        ),
        allowed_project_ids=selected_project_ids,
        http_limits=SourceHttpLimitsV1(),
    )


def write_private_contract(path: Path, value: Contract) -> None:
    payload = value.model_dump(mode="json")
    for unordered_field in (
        "allowed_channel_ids",
        "allowed_page_ids",
        "allowed_project_ids",
        "conversation_kinds",
    ):
        unordered = payload.get(unordered_field)
        if isinstance(unordered, list):
            payload[unordered_field] = sorted(unordered)
    raw = (
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != raw:
            raise TrialOnboardingError("private output path contains different bytes")
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


__all__ = [
    "TrialOnboardingError",
    "build_jira_cloud_trial_configuration",
    "build_notion_trial_configuration",
    "build_slack_trial_configuration",
    "write_private_contract",
]
