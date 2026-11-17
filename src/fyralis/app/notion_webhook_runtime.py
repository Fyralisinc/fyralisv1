"""One optional Notion webhook setup/custody composition, without provider requests."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from pydantic import SecretStr

from fyralis.app.notion_configuration import notion_configuration_scope_ids_v1
from fyralis.app.notion_event_reconciliation import NotionEventReconcilerV1
from fyralis.app.notion_webhook_setup import NotionWebhookSetupV1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1, SourceSecretReferenceV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_notion_webhook import NotionWebhookCustodyHandlerV1
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretPatch,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
)
from fyralis.app.webhook_ingress import WebhookIngressRequestV1, WebhookIngressResponseV1
from fyralis.connectors.notion.events import Authority
from fyralis.connectors.notion.managed_types import (
    ManagedNotionInstallationConfigV2,
    managed_notion_authority_v2,
)
from fyralis.connectors.notion.types import NotionInstallationAuthorityV1
from fyralis.connectors.runtime import PostgresAcquisitionState, RawObjectStore
from fyralis.foundation import Clock, SystemClock

if TYPE_CHECKING:
    from fyralis.app.source_onboarding_slack_notion_runtime import (
        SlackNotionSourceOnboardingRuntimeConfigV1,
    )

_PREFIX = "/webhooks/notion/setup/"


def _public_origin(origin: str) -> str | None:
    value = urlsplit(origin)
    host = value.hostname
    if value.scheme != "https" or not host or host.rstrip(".").lower() == "localhost":
        return None
    try:
        if not ipaddress.ip_address(host).is_global:
            return None
    except ValueError:
        pass
    return origin


@dataclass(frozen=True)
class NotionWebhookRuntimeV1:
    setup: NotionWebhookSetupV1
    public_base_url: str | None
    handle: Callable[[WebhookIngressRequestV1], WebhookIngressResponseV1]


def compose_notion_webhook_runtime_v1(
    *,
    configuration: SlackNotionSourceOnboardingRuntimeConfigV1,
    tenant_id: str,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    require_operator: Callable[[], None],
    objects: RawObjectStore | None = None,
    acquisition_state: PostgresAcquisitionState | None = None,
    patch_secret: KubernetesSecretPatch | None = None,
    clock: Clock | None = None,
) -> NotionWebhookRuntimeV1 | None:
    webhook = configuration.notion_webhook
    if webhook is None:
        return None
    if objects is not None and acquisition_state is None:
        raise ValueError("Notion webhook reconciliation requires native acquisition state")
    # Lazy import avoids the existing shared onboarding/poll composition import cycle.
    from fyralis.app.source_poll_runtime_environment import load_current_notion_configuration_v1

    oauth_target = configuration.notion_token.target()
    oauth_reference = SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/{oauth_target.namespace}/{oauth_target.secret_name}/{oauth_target.secret_key}"
    )
    signing_reference = SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/{webhook.secret_target.namespace}/{webhook.secret_target.secret_name}/{webhook.secret_target.secret_key}"
    )
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"notion_webhook": webhook.secret_target},
        mount_roots={"notion_webhook": webhook.secret_mount_root},
    )

    def current() -> Authority:
        artifact = load_current_notion_configuration_v1(
            configuration, store=store, tenant_id=tenant_id
        )
        if artifact is None:
            raise ValueError("Notion webhook requires a current approved installation")
        lifecycle = store.load(
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
        )
        if (
            lifecycle is None
            or lifecycle.snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
            or store.latest_generation(
                connector_installation_id=artifact.connector_installation_id,
                minimum_generation=configuration.installation_generation,
            )
            != artifact.installation_generation
            or lifecycle.snapshot.authority_reference != artifact.expected_workspace_identity
            or lifecycle.snapshot.selected_scope_ids != notion_configuration_scope_ids_v1(artifact)
            or lifecycle.snapshot.secret_reference != oauth_reference
        ):
            raise ValueError("Notion webhook native approval is unavailable")
        if isinstance(artifact, ManagedNotionInstallationConfigV2):
            return managed_notion_authority_v2(artifact)
        return NotionInstallationAuthorityV1(
            enabled=artifact.enabled,
            tenant_id=artifact.tenant_id,
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            workspace_id=artifact.expected_workspace_identity,
            selected_pages=artifact.selected_pages,
        )

    def token() -> SecretStr:
        return resolver.resolve(signing_reference)

    reconciliation = (
        NotionEventReconcilerV1(
            acquisition_state,
            credential_reference=oauth_reference.secret_id,
            current_authority=current,
            clock=(clock or SystemClock()).now,
        )
        if acquisition_state is not None
        else None
    )

    setup = NotionWebhookSetupV1(
        state_root=webhook.state_directory,
        load_current_authority=current,
        nonce_store=lambda a: store.oauth_state_store(
            source_key="notion_webhook_bootstrap",
            connector_installation_id=a.connector_installation_id,
            installation_generation=a.installation_generation,
        ),
        credential_store=KubernetesSourceCredentialStoreV1(
            targets={"notion_webhook": webhook.secret_target},
            patch_secret=patch_secret or InClusterKubernetesSecretPatchV1(),
        ),
        resolve_verification_token=token,
        require_operator=require_operator,
        public_base_url=_public_origin(origin),
        clock=clock,
    )

    def handle(request: WebhookIngressRequestV1) -> WebhookIngressResponseV1:
        if (
            not request.path.startswith(_PREFIX)
            or re.fullmatch(r"[A-Za-z0-9_-]{1,1024}", request.path[len(_PREFIX) :]) is None
        ):
            raise ValueError("Notion webhook nonce route is invalid")
        nonce = SecretStr(request.path[len(_PREFIX) :])
        stage = setup.callback_stage(nonce)
        signatures = [v for k, v in request.headers.items() if k.casefold() == "x-notion-signature"]
        if len(signatures) > 1:
            raise ValueError("Notion webhook signature is ambiguous")
        if stage == "pending" and not signatures:
            return setup.receive_verification(nonce, request.body)
        if stage in {"operator_confirmed", "probe_verified"} and signatures:
            return setup.receive_probe(nonce, request.body, signatures[0])
        if stage != "reviewed" or not signatures or objects is None:
            raise ValueError("Notion webhook callback is not ready")
        pins = setup.configured_pins()
        authority = current()
        response = NotionWebhookCustodyHandlerV1(
            tenant_id=tenant_id,
            load_current_authority=current,
            load_lifecycle=lambda a: store.load(
                connector_installation_id=a.connector_installation_id,
                installation_generation=a.installation_generation,
            ),
            latest_generation=lambda connector: store.latest_generation(
                connector_installation_id=connector,
                minimum_generation=configuration.installation_generation,
            ),
            source_secret_reference=oauth_reference,
            resolve_verification_token=token,
            expected_workspace_id=authority.workspace_id,
            expected_integration_id=pins[0],
            expected_subscription_id=pins[1],
            objects=objects,
            reconcile=reconciliation,
        )(request)
        if setup.callback_stage(nonce) != "reviewed" or setup.configured_pins() != pins:
            raise ValueError("Notion webhook setup changed after custody")
        return response

    return NotionWebhookRuntimeV1(
        setup=setup, public_base_url=_public_origin(origin), handle=handle
    )
