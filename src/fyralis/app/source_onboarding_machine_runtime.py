"""Concrete deployed composition for native machine-credential source onboarding."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.miro_app_credentials import (
    MiroAppConfigurationError,
    MiroAppCredentialConfigV1,
    MiroAppCredentialStoreV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialManagerV1
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_admin_http import SourceOnboardingMountedApp
from fyralis.app.source_onboarding_ashby import (
    ASHBY_ONBOARDING_FIELDS_V1,
    AshbyMachineCredentialOperationsV1,
)
from fyralis.app.source_onboarding_aws import (
    AWS_ONBOARDING_FIELDS_V1,
    AwsMachineCredentialOperationsV1,
)
from fyralis.app.source_onboarding_aws_http import AwsSourceOnboardingHttpApp
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretPatch,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceCredentialProjectionPendingError,
    SourceCredentialStore,
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_figma import (
    FIGMA_ONBOARDING_FIELDS_V1,
    FigmaMachineCredentialOperationsV1,
)
from fyralis.app.source_onboarding_figma_canary import FigmaPreviewCanaryReceiptV1
from fyralis.app.source_onboarding_fireflies import (
    FIREFLIES_ONBOARDING_FIELDS_V1,
    FirefliesMachineCredentialOperationsV1,
)
from fyralis.app.source_onboarding_fireflies_canary import FirefliesPreviewCanaryReceiptV1
from fyralis.app.source_onboarding_grafana import (
    GRAFANA_ONBOARDING_FIELDS_V1,
    GrafanaMachineCredentialOperationsV1,
)
from fyralis.app.source_onboarding_grafana_canary import GrafanaPreviewCanaryReceiptV1
from fyralis.app.source_onboarding_hibob import (
    HIBOB_ONBOARDING_FIELDS_V1,
    HiBobMachineCredentialOperationsV1,
)
from fyralis.app.source_onboarding_hr_canary import HRPreviewCanaryReceiptV1
from fyralis.app.source_onboarding_machine import (
    MachineCredentialProviderResultV1,
    MachineCredentialSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_machine_http import MachineCredentialSourceOnboardingHttpApp
from fyralis.app.source_onboarding_machine_recovery import (
    MachineCredentialRecoveryStoreV1,
    MachineProviderArtifactStoreV1,
)
from fyralis.app.source_onboarding_miro import (
    MIRO_ONBOARDING_FIELDS_V1,
    MiroMachineCredentialOperationsV1,
)
from fyralis.app.source_onboarding_miro_canary import MiroPreviewCanaryReceiptV1
from fyralis.app.source_onboarding_miro_http import MiroSourceOnboardingHttpApp
from fyralis.app.source_onboarding_miro_oauth import (
    MiroOAuthCoordinatorV1,
    miro_access_token_from_bundle,
    miro_token_bundle_expiration,
)
from fyralis.connectors import (
    AshbyAuthorityV1,
    AwsBootstrapCredentialsV1,
    AwsInstallationV1,
    AwsSdkPort,
    AwsStepV1,
    Boto3AwsSdkV1,
    EnvironmentSecretReferenceV1,
    FigmaAuthorityV1,
    FirefliesInstallationConfigV1,
    GrafanaInstallationConfigV1,
    HiBobInstallationV1,
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    MiroInstallationV1,
    RawBroker,
    RawObjectReader,
    RawObjectStore,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from fyralis.foundation import Contract

_Identifier = Annotated[
    str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
]
_CredentialVariable = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]*$")]
_NativeSecretReference = Annotated[str, Field(pattern=r"^secret-ref:[A-Za-z0-9/_.-]{1,200}$")]


class _CredentialResolver(Protocol):
    def resolve(self, reference: SourceSecretReferenceV1) -> SecretStr: ...


class MachineSourceRuntimeBaseV1(Contract):
    source_instance_id: _Identifier
    connector_installation_id: _Identifier
    installation_generation: int = Field(ge=1)
    canary_item_limit: int = Field(ge=1, le=100)
    secret_namespace: str
    secret_name: str
    secret_key: str = "credential"
    secret_mount_root: Path
    artifact_directory: Path

    @field_validator("secret_mount_root", "artifact_directory")
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("machine onboarding paths must be absolute")
        return value

    def target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.secret_namespace,
            secret_name=self.secret_name,
            secret_key=self.secret_key,
        )

    def artifact_paths(self) -> tuple[Path, Path, Path, Path]:
        return (
            self.artifact_directory / "recovery.json",
            self.artifact_directory / "disabled.json",
            self.artifact_directory / "enabled.json",
            self.artifact_directory / "canary.json",
        )


class FirefliesSourceOnboardingRuntimeConfigV1(MachineSourceRuntimeBaseV1):
    source_key: Literal["fireflies"] = "fireflies"
    credential_variable_name: _CredentialVariable
    webhook_signing_secret_variable_name: _CredentialVariable
    webhook_secret_namespace: str
    webhook_secret_name: str
    webhook_secret_key: str = "webhook-signing-secret"
    webhook_secret_mount_root: Path
    webhook_resend_on_change: bool = True
    api_url: str = "https://api.fireflies.ai"

    @field_validator("webhook_secret_mount_root")
    @classmethod
    def absolute_webhook_mount(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Fireflies webhook secret mount must be absolute")
        return value

    @model_validator(mode="after")
    def distinct_webhook_secret(self) -> FirefliesSourceOnboardingRuntimeConfigV1:
        if self.target() == self.webhook_target() or (
            self.secret_mount_root.resolve() / self.secret_key
            == self.webhook_secret_mount_root.resolve() / self.webhook_secret_key
        ):
            raise ValueError("Fireflies API and webhook credentials must be distinct")
        return self

    def webhook_target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.webhook_secret_namespace,
            secret_name=self.webhook_secret_name,
            secret_key=self.webhook_secret_key,
        )


class GrafanaSourceOnboardingRuntimeConfigV1(MachineSourceRuntimeBaseV1):
    source_key: Literal["grafana"] = "grafana"
    credential_variable_name: _CredentialVariable
    webhook_signing_secret_variable_name: _CredentialVariable
    webhook_secret_namespace: str
    webhook_secret_name: str
    webhook_secret_key: str = "webhook-signing-secret"
    webhook_secret_mount_root: Path

    @field_validator("webhook_secret_mount_root")
    @classmethod
    def absolute_webhook_mount(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Grafana webhook secret mount must be absolute")
        return value

    @model_validator(mode="after")
    def distinct_webhook_secret(self) -> GrafanaSourceOnboardingRuntimeConfigV1:
        if self.target() == self.webhook_target() or (
            self.secret_mount_root.resolve() / self.secret_key
            == self.webhook_secret_mount_root.resolve() / self.webhook_secret_key
        ):
            raise ValueError("Grafana API and webhook credentials must be distinct")
        return self

    def webhook_target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.webhook_secret_namespace,
            secret_name=self.webhook_secret_name,
            secret_key=self.webhook_secret_key,
        )


class _GovernedMachineRuntimeConfigV1(MachineSourceRuntimeBaseV1):
    required_compartments: frozenset[str] = Field(min_length=1)


class AshbySourceOnboardingRuntimeConfigV1(_GovernedMachineRuntimeConfigV1):
    source_key: Literal["ashby"] = "ashby"
    operator_id: _Identifier
    cycle_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    webhook_secret_namespace: str
    webhook_secret_name: str
    webhook_secret_key: str = "webhook-signing-secret"
    webhook_secret_mount_root: Path

    @field_validator("webhook_secret_mount_root")
    @classmethod
    def absolute_webhook_mount(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Ashby webhook secret mount must be absolute")
        return value

    @model_validator(mode="after")
    def distinct_webhook_secret(self) -> AshbySourceOnboardingRuntimeConfigV1:
        if self.target() == self.webhook_target() or (
            self.secret_mount_root.resolve() / self.secret_key
            == self.webhook_secret_mount_root.resolve() / self.webhook_secret_key
        ):
            raise ValueError("Ashby API and webhook credentials must be distinct")
        return self

    def webhook_target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.webhook_secret_namespace,
            secret_name=self.webhook_secret_name,
            secret_key=self.webhook_secret_key,
        )


class FigmaSourceOnboardingRuntimeConfigV1(_GovernedMachineRuntimeConfigV1):
    source_key: Literal["figma"] = "figma"
    operator_id: _Identifier
    cycle_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    webhook_secret_namespace: str
    webhook_secret_name: str
    webhook_secret_key: str = "webhook-passcode"
    webhook_secret_mount_root: Path

    @field_validator("webhook_secret_mount_root")
    @classmethod
    def absolute_webhook_mount(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Figma webhook passcode mount must be absolute")
        return value

    @model_validator(mode="after")
    def distinct_webhook_secret(self) -> FigmaSourceOnboardingRuntimeConfigV1:
        if self.target() == self.webhook_target() or (
            self.secret_mount_root.resolve() / self.secret_key
            == self.webhook_secret_mount_root.resolve() / self.webhook_secret_key
        ):
            raise ValueError("Figma API and webhook credentials must be distinct")
        return self

    def webhook_target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.webhook_secret_namespace,
            secret_name=self.webhook_secret_name,
            secret_key=self.webhook_secret_key,
        )


class HiBobSourceOnboardingRuntimeConfigV1(_GovernedMachineRuntimeConfigV1):
    source_key: Literal["hibob"] = "hibob"
    native_credential_reference: _NativeSecretReference
    run_id: Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,80}$")]
    operator_id: _Identifier
    webhook_secret_namespace: str
    webhook_secret_name: str
    webhook_secret_key: str = "webhook-signing-secret"
    webhook_secret_mount_root: Path

    @field_validator("webhook_secret_mount_root")
    @classmethod
    def absolute_webhook_mount(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("HiBob webhook secret mount must be absolute")
        return value

    @model_validator(mode="after")
    def distinct_webhook_secret(self) -> HiBobSourceOnboardingRuntimeConfigV1:
        if self.target() == self.webhook_target() or (
            self.secret_mount_root.resolve() / self.secret_key
            == self.webhook_secret_mount_root.resolve() / self.webhook_secret_key
        ):
            raise ValueError("HiBob API and webhook credentials must be distinct")
        return self

    def webhook_target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.webhook_secret_namespace,
            secret_name=self.webhook_secret_name,
            secret_key=self.webhook_secret_key,
        )


class MiroSourceOnboardingRuntimeConfigV1(_GovernedMachineRuntimeConfigV1):
    canary_item_limit: int = Field(ge=10, le=100)
    source_key: Literal["miro"] = "miro"
    native_credential_reference: _NativeSecretReference
    run_id: Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,80}$")]
    oauth_client_id: str | None = Field(default=None, min_length=1, max_length=512)
    oauth_client_secret_reference: EnvironmentSecretReferenceV1 | None = None
    oauth_app: MiroAppCredentialConfigV1 | None = None

    @model_validator(mode="after")
    def app_target_is_dedicated(self) -> Self:
        if self.oauth_app is None and (
            self.oauth_client_id is None or self.oauth_client_secret_reference is None
        ):
            raise ValueError("Miro legacy app requires Client ID and protected secret reference")
        if self.oauth_app is not None:
            app = self.oauth_app
            if (
                app.secret_target.namespace != self.secret_namespace
                or app.secret_target.secret_name == self.secret_name
            ):
                raise ValueError("Miro app requires a dedicated Secret in the approved namespace")
            if app.secret_mount_root.resolve() == self.secret_mount_root.resolve():
                raise ValueError("Miro app requires a separate projected mount")
        return self


def miro_runtime_generation_v1(
    configuration: MiroSourceOnboardingRuntimeConfigV1, generation: int
) -> MiroSourceOnboardingRuntimeConfigV1:
    """Preserve the floor and place each reviewed successor in its own artifact directory."""
    if type(generation) is not int or generation < configuration.installation_generation:
        raise ValueError("Miro runtime generation is below its configured floor")
    if generation == configuration.installation_generation:
        return configuration
    return configuration.model_copy(
        update={
            "installation_generation": generation,
            "artifact_directory": configuration.artifact_directory / f"generation-{generation}",
        }
    )


class AwsSourceOnboardingRuntimeConfigV1(_GovernedMachineRuntimeConfigV1):
    source_key: Literal["aws"] = "aws"
    canary_generation: int = Field(ge=1)
    native_credential_reference: _NativeSecretReference
    run_id: Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,80}$")]
    workload_principal_arn: Annotated[
        str,
        Field(pattern=r"^arn:aws:iam::[0-9]{12}:(?:role|user)/[A-Za-z0-9_+=,.@/-]+$"),
    ]
    external_id: Annotated[
        str, Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9+=,.@:/_-]+$")
    ]
    role_name: Annotated[str, Field(pattern=r"^[A-Za-z0-9_+=,.@-]{1,64}$")] = "FyralisReadOnly"

    @model_validator(mode="after")
    def successor_generation(self) -> Self:
        if self.canary_generation + 1 != self.installation_generation:
            raise ValueError("AWS lifecycle generation must succeed its canary generation")
        return self


MachineSourceOnboardingRuntimeConfigV1 = Annotated[
    FirefliesSourceOnboardingRuntimeConfigV1
    | GrafanaSourceOnboardingRuntimeConfigV1
    | AshbySourceOnboardingRuntimeConfigV1
    | HiBobSourceOnboardingRuntimeConfigV1
    | FigmaSourceOnboardingRuntimeConfigV1
    | MiroSourceOnboardingRuntimeConfigV1
    | AwsSourceOnboardingRuntimeConfigV1,
    Field(discriminator="source_key"),
]


class _MountedMachineActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted machine-credential setup route")


class _Closeable(Protocol):
    def close(self) -> None: ...


@dataclass(slots=True)
class MachineOnboardingRawCustodyV1:
    """Existing immutable S3 custody and confirmed Kafka raw publication."""

    objects: RawObjectStore
    reader: RawObjectReader
    broker: RawBroker
    _closeables: tuple[_Closeable, ...] = ()
    _closed: bool = False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for closeable in reversed(self._closeables):
            closeable.close()


def compose_machine_onboarding_raw_custody_v1(
    *,
    s3: S3RawObjectStoreConfig,
    kafka: KafkaRuntimeConfig,
    kafka_sasl_password: str | None = None,
) -> MachineOnboardingRawCustodyV1:
    objects = S3RawObjectStore(s3)
    try:
        broker = KafkaConfirmedPublisher(kafka, sasl_password=kafka_sasl_password)
    except Exception:
        objects.close()
        raise
    return MachineOnboardingRawCustodyV1(
        objects=objects,
        reader=objects,
        broker=broker,
        _closeables=(objects, broker),
    )


@dataclass(frozen=True, slots=True)
class MachineSourceOnboardingRuntimeV1:
    binding: SourceOnboardingBinding
    mounted_app: SourceOnboardingMountedApp


_SOURCE_PRESENTATION = {
    "fireflies": (
        "Fireflies",
        "API key",
        "Create or copy an API key from Fireflies developer settings.",
        "https://app.fireflies.ai/settings/developer-settings",
        FIREFLIES_ONBOARDING_FIELDS_V1,
    ),
    "grafana": (
        "Grafana",
        "Service-account token",
        "Create a read-only service account and token in Grafana.",
        "https://grafana.com/docs/grafana/latest/administration/service-accounts/",
        GRAFANA_ONBOARDING_FIELDS_V1,
    ),
    "ashby": (
        "Ashby",
        "API key",
        "An Organization Admin creates an API key in Admin > Integrations > API Credentials. "
        "Use API version 2026-01-01 and Jobs Read (jobsRead) only. Confidential jobs require "
        "separate access; this connection covers only jobs visible to the key, not recruiting "
        "records or history.",
        "https://developers.ashbyhq.com/reference/authentication",
        ASHBY_ONBOARDING_FIELDS_V1,
    ),
    "hibob": (
        "HiBob",
        "Service-user token",
        "Create a dedicated API service user and permission group. Grant View only on the "
        "employee fields Fyralis may ingest, and set Access data for to the intended active and "
        "inactive company audience. Including inactive employees also requires removing the "
        "Employed-only audience restriction. Sensitive fields requiring Edit permission are "
        "not promised by this read-only setup. Fyralis derives employee IDs and selectable "
        "scalar fields through Bob; provide only the company ID, service-user ID and token. "
        "This connection reads selected current profiles, not employee history.",
        "https://apidocs.hibob.com/docs/api-service-users",
        HIBOB_ONBOARDING_FIELDS_V1,
    ),
    "figma": (
        "Figma",
        "Figma API token",
        (
            "For production, create a read-only plan access token with file_content:read "
            "and folders:read plus webhooks:read and webhooks:write. Fyralis creates and "
            "operates the selected Webhooks V2 subscriptions. Use a personal token only for "
            "qualification. A personal token reads only the authorizing user's visible "
            "selected resources; it does not establish organization coverage. Provider HTTP 429 "
            "quota requires waiting for Retry-After before explicit verification and review; "
            "re-pasting the same token does not restore quota."
        ),
        "https://developers.figma.com/docs/rest-api/plan-access-tokens/",
        FIGMA_ONBOARDING_FIELDS_V1,
    ),
    "miro": (
        "Miro",
        "Access token",
        "Authorize a Miro app to obtain an access token.",
        "https://developers.miro.com/docs/getting-started-with-oauth",
        MIRO_ONBOARDING_FIELDS_V1,
    ),
    "aws": (
        "AWS",
        "Fyralis external ID",
        "Download the generated CloudFormation template, create the stack in the customer AWS "
        "account, then paste only its RoleArn output. Fyralis generates the external ID, discovers "
        "enabled regions, and uses its workload identity; access keys are never requested. "
        "Inventory is limited to tagged "
        "or previously tagged resources returned by the Resource Groups Tagging API; never-tagged "
        "resources are not included.",
        "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_common-scenarios_third-party.html",
        AWS_ONBOARDING_FIELDS_V1,
    ),
}


def compose_machine_source_onboarding_runtime_v1(
    config: MachineSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    raw_custody: MachineOnboardingRawCustodyV1 | None = None,
    patch_secret: KubernetesSecretPatch | None = None,
    aws_sdk: AwsSdkPort | None = None,
    environment: Mapping[str, str] | None = None,
    _dynamic_miro: bool = True,
    _dynamic_machine: bool = True,
    _expected_miro_team_id: str | None = None,
) -> MachineSourceOnboardingRuntimeV1:
    """Compose one exact native machine-credential source and its durable lifecycle."""

    if isinstance(config, MiroSourceOnboardingRuntimeConfigV1) and _dynamic_miro:
        from fyralis.app.source_onboarding_miro_runtime import compose_current_miro_runtime

        return compose_current_miro_runtime(
            config,
            tenant_id=tenant_id,
            origin=origin,
            store=store,
            raw_custody=raw_custody,
            patch_secret=patch_secret,
            aws_sdk=aws_sdk,
            environment=environment,
        )

    if _dynamic_machine and isinstance(
        config,
        (
            FirefliesSourceOnboardingRuntimeConfigV1,
            GrafanaSourceOnboardingRuntimeConfigV1,
            FigmaSourceOnboardingRuntimeConfigV1,
            AshbySourceOnboardingRuntimeConfigV1,
            HiBobSourceOnboardingRuntimeConfigV1,
        ),
    ):
        from fyralis.app.source_onboarding_machine_successor import compose_current_machine_runtime

        return compose_current_machine_runtime(
            config,
            tenant_id=tenant_id,
            origin=origin,
            store=store,
            raw_custody=raw_custody,
            patch_secret=patch_secret,
            aws_sdk=aws_sdk,
            environment=environment,
        )

    if not config.secret_mount_root.is_dir() or (
        isinstance(
            config,
            (
                FirefliesSourceOnboardingRuntimeConfigV1,
                GrafanaSourceOnboardingRuntimeConfigV1,
                FigmaSourceOnboardingRuntimeConfigV1,
                HiBobSourceOnboardingRuntimeConfigV1,
            ),
        )
        and not config.webhook_secret_mount_root.is_dir()
    ):
        raise ValueError("machine onboarding credential mount directory is unavailable")
    target = config.target()
    targets: dict[str, KubernetesSecretTargetV1] = {config.source_key: target}
    mount_roots: dict[str, Path] = {config.source_key: config.secret_mount_root}
    if isinstance(config, FirefliesSourceOnboardingRuntimeConfigV1):
        targets["fireflies_webhook"] = config.webhook_target()
        mount_roots["fireflies_webhook"] = config.webhook_secret_mount_root
    if isinstance(config, GrafanaSourceOnboardingRuntimeConfigV1):
        targets["grafana_webhook"] = config.webhook_target()
        mount_roots["grafana_webhook"] = config.webhook_secret_mount_root
    if isinstance(config, FigmaSourceOnboardingRuntimeConfigV1):
        targets["figma_webhook"] = config.webhook_target()
        mount_roots["figma_webhook"] = config.webhook_secret_mount_root
    if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1):
        targets["hibob_webhook"] = config.webhook_target()
        mount_roots["hibob_webhook"] = config.webhook_secret_mount_root
    mounted_resolver = MountedKubernetesSourceCredentialResolverV1(
        targets=targets,
        mount_roots=mount_roots,
    )
    lifecycle = store.load(
        connector_installation_id=config.connector_installation_id,
        installation_generation=config.installation_generation,
    )
    if lifecycle is None:
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
            canary_item_limit=config.canary_item_limit,
            commit_transition=store.commit_transition,
        )
    elif lifecycle.snapshot.canary_item_limit != config.canary_item_limit:
        raise ValueError("machine onboarding canary bound changed for saved generation")
    fixed_auxiliary_credential = (
        SecretStr(secrets.token_urlsafe(48))
        if (
            isinstance(config, FigmaSourceOnboardingRuntimeConfigV1)
            or (
                isinstance(
                    config,
                    (AshbySourceOnboardingRuntimeConfigV1, HiBobSourceOnboardingRuntimeConfigV1),
                )
                and urlsplit(origin).hostname in {"localhost", "127.0.0.1", "::1"}
            )
        )
        and lifecycle.snapshot.state
        in {SourceConnectionStateV1.SETUP, SourceConnectionStateV1.AUTHORIZATION_READY}
        else None
    )

    patch = patch_secret or InClusterKubernetesSecretPatchV1()
    credential_store: SourceCredentialStore = KubernetesSourceCredentialStoreV1(
        targets={config.source_key: target},
        patch_secret=patch,
    )
    unversioned_credential_store = credential_store
    resolver: _CredentialResolver = mounted_resolver
    store_auxiliary_credential: Callable[[SecretStr], None] | None = None
    store_cleanup_credential: Callable[[SecretStr], None] | None = None
    retire_credentials: Callable[[], None] | None = None
    if isinstance(config, AwsSourceOnboardingRuntimeConfigV1):

        def retire_aws_external_id() -> None:
            credential_store.put(
                source_key="aws",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr(
                    json.dumps(
                        {"external_id": "revoked-" + secrets.token_urlsafe(48)},
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                ),
            )

        retire_credentials = retire_aws_external_id
    if isinstance(config, FirefliesSourceOnboardingRuntimeConfigV1):
        auxiliary_store = KubernetesSourceCredentialStoreV1(
            targets={"fireflies_webhook": config.webhook_target()},
            patch_secret=patch,
        )

        def store_fireflies_webhook_secret(credential: SecretStr) -> None:
            auxiliary_store.put(
                source_key="fireflies_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=credential,
            )

        store_auxiliary_credential = store_fireflies_webhook_secret

        def retire_fireflies_credentials() -> None:
            auxiliary_store.put(
                source_key="fireflies_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )
            unversioned_credential_store.put(
                source_key="fireflies",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )

        retire_credentials = retire_fireflies_credentials
    if isinstance(config, GrafanaSourceOnboardingRuntimeConfigV1):
        auxiliary_store = KubernetesSourceCredentialStoreV1(
            targets={"grafana_webhook": config.webhook_target()},
            patch_secret=patch,
        )

        def store_grafana_webhook_secret(credential: SecretStr) -> None:
            auxiliary_store.put(
                source_key="grafana_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=credential,
            )

        store_auxiliary_credential = store_grafana_webhook_secret

        def retire_grafana_credentials() -> None:
            auxiliary_store.put(
                source_key="grafana_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )
            unversioned_credential_store.put(
                source_key="grafana",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )

        retire_credentials = retire_grafana_credentials
    if isinstance(config, AshbySourceOnboardingRuntimeConfigV1):
        auxiliary_store = KubernetesSourceCredentialStoreV1(
            targets={"ashby_webhook": config.webhook_target()},
            patch_secret=patch,
        )

        def store_ashby_webhook_secret(credential: SecretStr) -> None:
            auxiliary_store.put(
                source_key="ashby_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=credential,
            )

        store_auxiliary_credential = store_ashby_webhook_secret

        def retire_ashby_credentials() -> None:
            auxiliary_store.put(
                source_key="ashby_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )
            unversioned_credential_store.put(
                source_key="ashby",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )

        retire_credentials = retire_ashby_credentials
    if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1):
        auxiliary_store = KubernetesSourceCredentialStoreV1(
            targets={"hibob_webhook": config.webhook_target()},
            patch_secret=patch,
        )

        def store_hibob_webhook_secret(credential: SecretStr) -> None:
            auxiliary_store.put(
                source_key="hibob_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=credential,
            )

        store_auxiliary_credential = store_hibob_webhook_secret

        def retire_hibob_credentials() -> None:
            auxiliary_store.put(
                source_key="hibob_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )
            unversioned_credential_store.put(
                source_key="hibob",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )

        retire_credentials = retire_hibob_credentials
    if isinstance(config, FigmaSourceOnboardingRuntimeConfigV1):
        auxiliary_store = KubernetesSourceCredentialStoreV1(
            targets={"figma_webhook": config.webhook_target()},
            patch_secret=patch,
        )

        def store_figma_webhook_secret(credential: SecretStr) -> None:
            auxiliary_store.put(
                source_key="figma_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=credential,
            )

        store_auxiliary_credential = store_figma_webhook_secret

        def store_figma_cleanup_credential(credential: SecretStr) -> None:
            credential_store.put(
                source_key="figma",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=credential,
            )

        store_cleanup_credential = store_figma_cleanup_credential

        def retire_figma_credentials() -> None:
            auxiliary_store.put(
                source_key="figma_webhook",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )
            unversioned_credential_store.put(
                source_key="figma",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )

        retire_credentials = retire_figma_credentials

    def miro_validate_current() -> None:
        return None

    miro_oauth: MiroOAuthCoordinatorV1 | None = None
    miro_app: MiroAppCredentialStoreV1 | None = None
    credential_manager: SourceOAuthCredentialManagerV1 | None = None
    miro_recovery_scope: ContextVar[SourceConnectionSnapshotV1 | None] = ContextVar(
        "miro_same_scope_recovery", default=None
    )
    if isinstance(config, MiroSourceOnboardingRuntimeConfigV1):
        values = environment or {}
        variable = (
            None
            if config.oauth_client_secret_reference is None
            else config.oauth_client_secret_reference.variable_name
        )
        if config.oauth_app is not None:
            miro_app = MiroAppCredentialStoreV1(
                config.oauth_app,
                tenant_id=tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                origin=origin,
                store=store,
                patch_secret=patch,
            )
        from fyralis.app.source_onboarding_miro_oauth import MiroOAuthError
        from fyralis.app.source_onboarding_miro_runtime import (
            MiroCredentialResolver,
            MiroVersionedCredentialStore,
        )

        def validate_miro_generation() -> None:
            if (
                store.latest_generation(
                    connector_installation_id=config.connector_installation_id,
                    minimum_generation=config.installation_generation,
                )
                != config.installation_generation
            ):
                raise MiroOAuthError("Miro generation is stale; return to current setup")

        def validate_miro_lifecycle() -> None:
            latest = store.latest_generation(
                connector_installation_id=config.connector_installation_id,
                minimum_generation=config.installation_generation,
            )
            saved = store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=latest,
            )
            recovery_snapshot = miro_recovery_scope.get()
            if recovery_snapshot is not None and (
                saved is None or saved.snapshot != recovery_snapshot
            ):
                raise MiroOAuthError("Miro recovery state changed; return to current setup")
            if (
                latest != config.installation_generation
                or (
                    saved is not None
                    and saved.snapshot.state
                    in {
                        SourceConnectionStateV1.DISCONNECTED,
                        SourceConnectionStateV1.PAUSED,
                    }
                )
                or (
                    saved is not None
                    and saved.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
                    and recovery_snapshot is None
                )
            ):
                raise MiroOAuthError("Miro generation is fenced; return to setup and reconnect")

        def validate_miro() -> None:
            validate_miro_lifecycle()
            if miro_app is not None:
                miro_app.load()

        miro_validate_current = validate_miro

        def client_secret() -> str:
            if variable is None or not values.get(variable, "").strip():
                raise MiroOAuthError(
                    "Miro Client secret is missing from the protected deployment reference"
                )
            return values[variable]

        versions = store.credential_version_store(
            source_key="miro",
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
        )
        credential_store = MiroVersionedCredentialStore(
            credential_store,
            versions,
            validate_current=validate_miro,
            source_key="miro",
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
            credential_expiration=miro_token_bundle_expiration,
        )
        resolver = MiroCredentialResolver(
            mounted_resolver.resolve,
            versions,
            validate_current=validate_miro,
        )
        miro_oauth = MiroOAuthCoordinatorV1(
            public_base_url=origin,
            client_id=config.oauth_client_id,
            resolve_client_secret=client_secret if miro_app is None else None,
            app_credentials=None if miro_app is None else miro_app.load,
            validate_current=validate_miro,
            expected_team_id=_expected_miro_team_id,
            states=store.oauth_state_store(
                source_key="miro",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
            ),
        )
        credential_manager = SourceOAuthCredentialManagerV1(
            provider_name="Miro",
            oauth=miro_oauth,
            access_token=miro_access_token_from_bundle,
            token_expiration=miro_token_bundle_expiration,
            versions=versions,
            custody=credential_store,
            resolve_bundle=resolver.resolve,
            secret_reference=SourceSecretReferenceV1(
                secret_id=(
                    f"secret://kubernetes/{target.namespace}/{target.secret_name}/"
                    f"{target.secret_key}"
                )
            ),
            source_key="miro",
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
        )

        def retire_miro_credentials() -> None:
            now = datetime.now(UTC)
            for version in (versions.pending(), versions.active()):
                if version is not None:
                    versions.require_reconnect(version.credential_version, now=now)
            unusable = "revoked-" + secrets.token_urlsafe(48)
            unversioned_credential_store.put(
                source_key="miro",
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential=SecretStr(
                    json.dumps(
                        {
                            "access_token": unusable,
                            "expires_at": (now + timedelta(days=1))
                            .isoformat()
                            .replace("+00:00", "Z"),
                            "expires_in": 86400,
                            "issued_at": now.isoformat().replace("+00:00", "Z"),
                            "refresh_token": "revoked-" + secrets.token_urlsafe(48),
                            "schema_version": "miro-oauth-token-bundle-v1",
                            "token_type": "Bearer",
                        },
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                ),
            )

        retire_credentials = retire_miro_credentials

    def fail_miro_credential(error: Exception) -> None:
        from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialRefreshError
        from fyralis.connectors.http import SourceAuthenticationError

        if not isinstance(config, MiroSourceOnboardingRuntimeConfigV1):
            raise TypeError("Miro credential failure handler requires Miro")
        terminal = isinstance(error, (SourceAuthenticationError, MiroAppConfigurationError)) or (
            isinstance(error, SourceOAuthCredentialRefreshError)
            and versions.active() is None
            and versions.pending() is None
        )
        if terminal and lifecycle.snapshot.state not in {
            SourceConnectionStateV1.SETUP,
            SourceConnectionStateV1.DISCONNECTED,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }:
            lifecycle.require_action(installation_generation=config.installation_generation)

    recovery_path, disabled_path, enabled_path, canary_path = config.artifact_paths()
    artifacts = MachineProviderArtifactStoreV1(
        disabled_path=disabled_path,
        enabled_path=enabled_path,
        canary_path=canary_path,
    )
    machine_guard = None
    if isinstance(
        config,
        (
            FirefliesSourceOnboardingRuntimeConfigV1,
            GrafanaSourceOnboardingRuntimeConfigV1,
            FigmaSourceOnboardingRuntimeConfigV1,
            AshbySourceOnboardingRuntimeConfigV1,
            HiBobSourceOnboardingRuntimeConfigV1,
        ),
    ):
        import hashlib
        import hmac

        from fyralis.app.source_credential_projection import (
            VersionedSourceCredentialResolverV1,
            VersionedSourceCredentialStoreV1,
        )
        from fyralis.app.source_onboarding_machine_successor import (
            CurrentMachineGuard,
            GuardedMachineCredentialStore,
            GuardedMachineResolver,
        )

        machine_guard = CurrentMachineGuard(config, store, lifecycle)
        api_versions = store.credential_version_store(
            source_key=config.source_key,
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
        )
        api_resolver = VersionedSourceCredentialResolverV1(mounted_resolver.resolve, api_versions)

        def prepare_retained_api(reference: SourceSecretReferenceV1) -> None:
            # This path runs only from explicit saved verification, never on app construction.
            if (
                lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORIZATION_READY
                or api_versions.active() is not None
                or api_versions.pending() is not None
                or config.installation_generation <= 1
            ):
                return
            previous = store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation - 1,
            )
            if (
                previous is None
                or previous.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
                or previous.snapshot.secret_reference != reference
            ):
                return
            prior = store.credential_version_store(
                source_key=config.source_key,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation - 1,
            ).active()
            if prior is None:
                return
            mounted = mounted_resolver.resolve(reference)
            digest = hashlib.sha256(mounted.get_secret_value().encode()).hexdigest()
            if not hmac.compare_digest(digest, prior.credential_digest):
                raise SourceCredentialProjectionPendingError(
                    "Saved credential does not match the prior verified projection; "
                    "wait for its mount or explicitly replace the saved credential"
                )
            api_versions.stage_projection(
                mounted, now=datetime.now(UTC), provider_expires_at=prior.provider_expires_at
            )

        resolver = GuardedMachineResolver(
            resolver,
            machine_guard,
            main_credential_resolver=api_resolver,
            prepare_retained=prepare_retained_api,
        )
        credential_store = GuardedMachineCredentialStore(
            VersionedSourceCredentialStoreV1(
                credential_store,
                api_versions,
                source_key=config.source_key,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential_expiration=lambda _credential, _now: None,
            ),
            machine_guard,
        )

        if store_auxiliary_credential is not None:
            store_auxiliary_credential = machine_guard.operation(
                store_auxiliary_credential,
                states={SourceConnectionStateV1.SETUP, SourceConnectionStateV1.AUTHORIZATION_READY},
            )
        if store_cleanup_credential is not None:
            store_cleanup_credential = machine_guard.operation(
                store_cleanup_credential, states={SourceConnectionStateV1.ACTION_REQUIRED}
            )
        if retire_credentials is not None:
            retire_credentials = machine_guard.operation(
                retire_credentials, states={SourceConnectionStateV1.DISCONNECTED}
            )

    operations, disabled_model = _operations(
        config,
        tenant_id=tenant_id,
        resolver=resolver,
        artifacts=artifacts,
        raw_custody=raw_custody,
        aws_sdk=aws_sdk,
        credential_manager=credential_manager,
        origin=origin,
        provisional_figma_webhook_passcode=(
            None
            if lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
            else fixed_auxiliary_credential
        ),
        revoke_miro_token=(miro_oauth.revoke if miro_oauth is not None else None),
        validate_miro_current=miro_validate_current,
    )

    def recover(
        reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
        canary_item_count: int | None,
    ) -> None:
        operations.recover(
            reference,
            values,
            authority_reference,
            scope_ids,
            canary_item_count,
        )
        if _was_activated(lifecycle):
            disabled = artifacts.load_disabled(disabled_model)
            enabled = artifacts.load_enabled(disabled_model)
            updates: dict[str, object] = {"enabled": True}
            if isinstance(config, AwsSourceOnboardingRuntimeConfigV1):
                updates["installation_generation"] = config.installation_generation
            if enabled != disabled.model_copy(update=updates):
                raise ValueError("machine onboarding enabled artifact differs from review")

    def verify_miro_recovery(
        reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> MachineCredentialProviderResultV1:
        if not isinstance(config, MiroSourceOnboardingRuntimeConfigV1):
            raise TypeError("Miro recovery requires Miro configuration")
        if not isinstance(operations, MiroMachineCredentialOperationsV1):
            raise TypeError("Miro recovery requires Miro operations")
        validate_miro_generation()
        saved = store.load(
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
        )
        if (
            saved is None
            or saved.snapshot != lifecycle.snapshot
            or saved.snapshot.state is not SourceConnectionStateV1.ACTION_REQUIRED
        ):
            raise MiroOAuthError("Miro recovery requires its exact current fenced generation")
        token = miro_recovery_scope.set(saved.snapshot)
        try:
            return operations.verify_same_scope(reference, values, authority_reference, scope_ids)
        finally:
            miro_recovery_scope.reset(token)

    bridge = MachineCredentialSourceOnboardingBridgeV1(
        source_key=config.source_key,
        lifecycle=lifecycle,
        credential_entry=SourceOnboardingCredentialEntryV1(
            source_key=config.source_key,
            lifecycle=lifecycle,
            store=credential_store,
            validate_current=None if machine_guard is None else machine_guard.validate,
            resolve_credential=(
                None
                if isinstance(
                    config,
                    (
                        MiroSourceOnboardingRuntimeConfigV1,
                        FirefliesSourceOnboardingRuntimeConfigV1,
                        GrafanaSourceOnboardingRuntimeConfigV1,
                        FigmaSourceOnboardingRuntimeConfigV1,
                        AshbySourceOnboardingRuntimeConfigV1,
                        HiBobSourceOnboardingRuntimeConfigV1,
                    ),
                )
                else resolver.resolve
            ),
        ),
        verify=operations.verify
        if machine_guard is None
        else machine_guard.verify(operations.verify),
        bind_scope=operations.bind_scope
        if machine_guard is None
        else machine_guard.operation(operations.bind_scope),
        run_canary=operations.run_canary
        if machine_guard is None
        else machine_guard.operation(operations.run_canary),
        activate=operations.activate
        if machine_guard is None
        else machine_guard.operation(operations.activate),
        disconnect=(
            (
                operations.disconnect
                if machine_guard is None
                else machine_guard.operation(operations.disconnect)
            )
            if isinstance(
                config,
                (
                    AshbySourceOnboardingRuntimeConfigV1,
                    FigmaSourceOnboardingRuntimeConfigV1,
                    FirefliesSourceOnboardingRuntimeConfigV1,
                    GrafanaSourceOnboardingRuntimeConfigV1,
                    HiBobSourceOnboardingRuntimeConfigV1,
                    AwsSourceOnboardingRuntimeConfigV1,
                    MiroSourceOnboardingRuntimeConfigV1,
                ),
            )
            else None
        ),
        recovery_store=MachineCredentialRecoveryStoreV1(recovery_path),
        recover=recover,
        store_auxiliary_credential=store_auxiliary_credential,
        store_cleanup_credential=store_cleanup_credential,
        retire_credentials=retire_credentials,
        verify_recovery=verify_miro_recovery
        if isinstance(config, MiroSourceOnboardingRuntimeConfigV1)
        else None,
    )
    source_name, credential_label, help_text, help_url, fields = _SOURCE_PRESENTATION[
        config.source_key
    ]
    common_app = MachineCredentialSourceOnboardingHttpApp(
        bridge,
        source_key=config.source_key,
        source_name=source_name,
        credential_label=credential_label,
        credential_help_text=help_text,
        credential_help_url=help_url,
        fields=fields,
        installation_generation=config.installation_generation,
        origin=origin,
        defer_credential_projection=isinstance(
            config,
            (
                FirefliesSourceOnboardingRuntimeConfigV1,
                GrafanaSourceOnboardingRuntimeConfigV1,
                FigmaSourceOnboardingRuntimeConfigV1,
                AshbySourceOnboardingRuntimeConfigV1,
                HiBobSourceOnboardingRuntimeConfigV1,
            ),
        ),
        canary_summary=operations.preview_summary
        if isinstance(
            config,
            (
                FirefliesSourceOnboardingRuntimeConfigV1,
                GrafanaSourceOnboardingRuntimeConfigV1,
                FigmaSourceOnboardingRuntimeConfigV1,
                AshbySourceOnboardingRuntimeConfigV1,
                HiBobSourceOnboardingRuntimeConfigV1,
            ),
        )
        else None,
        validate_canary=operations.validate_canary
        if isinstance(
            config,
            (
                FirefliesSourceOnboardingRuntimeConfigV1,
                GrafanaSourceOnboardingRuntimeConfigV1,
                FigmaSourceOnboardingRuntimeConfigV1,
                AshbySourceOnboardingRuntimeConfigV1,
                HiBobSourceOnboardingRuntimeConfigV1,
            ),
        )
        else None,
        canary_failure=operations.preview_failure
        if isinstance(
            config,
            (
                FirefliesSourceOnboardingRuntimeConfigV1,
                GrafanaSourceOnboardingRuntimeConfigV1,
                FigmaSourceOnboardingRuntimeConfigV1,
                AshbySourceOnboardingRuntimeConfigV1,
                HiBobSourceOnboardingRuntimeConfigV1,
            ),
        )
        else None,
        scope_access_notice=(
            "Every selected Miro board is restricted to these Fyralis access compartments: "
            f"{', '.join(sorted(config.required_compartments))}. Use a separate Miro source "
            "installation when boards require different employee audiences."
            if isinstance(config, MiroSourceOnboardingRuntimeConfigV1)
            else (
                "Bob silently omits employees and fields outside the service user's audience and "
                "field permissions. Select the exact discovered active/inactive workforce plus "
                "root.id, and at most 16 discovered scalar fields. Company-wide coverage is valid "
                "only when the dedicated permission group's Access data for audience includes the "
                "intended active and inactive workforce."
                if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1)
                else (
                    "Select at least one resource type and between one and eight enabled regions. "
                    "Fyralis discovers enabled regions through the reviewed role. The inventory "
                    "contains tagged or previously tagged resources only."
                    if isinstance(config, AwsSourceOnboardingRuntimeConfigV1)
                    else None
                )
            )
        ),
        auxiliary_credential_label=(
            "Webhook passcode"
            if isinstance(config, FigmaSourceOnboardingRuntimeConfigV1)
            else "Webhook signing secret"
            if isinstance(
                config,
                (
                    FirefliesSourceOnboardingRuntimeConfigV1,
                    GrafanaSourceOnboardingRuntimeConfigV1,
                    AshbySourceOnboardingRuntimeConfigV1,
                    HiBobSourceOnboardingRuntimeConfigV1,
                ),
            )
            else None
        ),
        auxiliary_credential_help_text=(
            "Generate a unique secret, paste it here and use the same value with callback "
            f"{origin.rstrip('/')}/webhooks/fireflies. Select Meeting Transcribed and Meeting "
            "Summarized, enable resend when notes change, and send the provider test event. "
            "Fyralis stores this secret separately from the API key."
            if isinstance(config, FirefliesSourceOnboardingRuntimeConfigV1)
            else (
                "Generate a unique HMAC secret, paste it here, and create a Grafana Alerting "
                f"Webhook contact point for {origin.rstrip('/')}/webhooks/grafana. Set the "
                "signature header to X-Grafana-Alerting-Signature and timestamp header to "
                "X-Grafana-Alerting-Signature-Timestamp, then send Grafana's test notification."
                if isinstance(config, GrafanaSourceOnboardingRuntimeConfigV1)
                else (
                    "Generate a unique webhook token and save it here before verification. "
                    "Complete the canary, review and activate bounded polling first. "
                    "After activation, follow the connected page to create provider webhooks "
                    "using this same token; preactivation signed pings are rejected."
                    if isinstance(config, AshbySourceOnboardingRuntimeConfigV1)
                    else (
                        "Fyralis creates paused Webhooks V2 subscriptions for each selected file "
                        "or folder, verifies Figma's passcode on every delivery, and activates "
                        "them only after approval. Events wake bounded REST reconciliation; they "
                        "never become canonical content directly."
                        if isinstance(config, FigmaSourceOnboardingRuntimeConfigV1)
                        else (
                            "In Bob, open Settings > Integrations > Webhooks, add a v2 webhook for "
                            f"{origin.rstrip('/')}/webhooks/hibob, validate the Ping test, "
                            "and select "
                            "Employee created and Employee updated. "
                            "Then copy Bob's generated secret here before verification. "
                            "The initial Ping test is accepted before activation; signed events "
                            "are processed only after approval and activation. "
                            "Fyralis verifies Bob-Signature before custody and uses events only to "
                            "wake a bounded selected-profile API reconciliation."
                            if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1)
                            else None
                        )
                    )
                )
            )
        ),
        auxiliary_credential_help_url=(
            "https://guide.fireflies.ai/articles/4539113610-how-to-integrate-webhooks-with-fireflies"
            if isinstance(config, FirefliesSourceOnboardingRuntimeConfigV1)
            else (
                "https://grafana.com/docs/grafana/latest/alerting/configure-notifications/"
                "manage-contact-points/integrations/webhook-notifier/"
                if isinstance(config, GrafanaSourceOnboardingRuntimeConfigV1)
                else (
                    "https://developers.ashbyhq.com/docs/setting-up-webhooks"
                    if isinstance(config, AshbySourceOnboardingRuntimeConfigV1)
                    else (
                        "https://developers.figma.com/docs/rest-api/webhooks/"
                        if isinstance(config, FigmaSourceOnboardingRuntimeConfigV1)
                        else (
                            "https://apidocs.hibob.com/reference/getting-started-webhooks"
                            if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1)
                            else None
                        )
                    )
                )
            )
        ),
        connected_help_text=(
            (
                "Public provider setup is deferred; bounded polling is active. Configure an "
                "approved public callback origin before creating provider subscriptions. "
                "A later public setup requires reviewed configuration with the matching "
                "provider signing secret."
                if urlsplit(origin).hostname in {"localhost", "127.0.0.1", "::1"}
                else (
                    "Polling is active. Now open Ashby Admin > Integrations > Webhooks and "
                    "create jobCreate and jobUpdate hooks with callback "
                    f"{origin.rstrip('/')}/webhooks/ashby and the token saved before verification. "
                    "Confirm each signed Ping succeeds. If a hook was created disabled before "
                    "activation, enable it and Update to repeat Ping. Events only wake bounded "
                    "jobs reconciliation."
                    if isinstance(config, AshbySourceOnboardingRuntimeConfigV1)
                    else "Polling is active. In Bob Settings > Integrations > Webhooks, confirm "
                    f"the v2 callback {origin.rstrip('/')}/webhooks/hibob passes Ping and uses "
                    "the saved Bob-generated secret. Enable Employee created and Employee "
                    "updated events. Events only wake reconciliation of the selected employee "
                    "IDs and fields; they do not enroll new employees automatically."
                )
            )
            if isinstance(
                config, (AshbySourceOnboardingRuntimeConfigV1, HiBobSourceOnboardingRuntimeConfigV1)
            )
            else None
        ),
        connected_help_url=(
            "https://developers.ashbyhq.com/docs/setting-up-webhooks"
            if isinstance(config, AshbySourceOnboardingRuntimeConfigV1)
            else "https://apidocs.hibob.com/reference/getting-started-webhooks"
            if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1)
            else None
        ),
        fixed_credential=(
            SecretStr(json.dumps({"external_id": config.external_id}))
            if isinstance(config, AwsSourceOnboardingRuntimeConfigV1)
            else None
        ),
        fixed_auxiliary_credential=fixed_auxiliary_credential,
        setup_artifact_url=(
            f"/sources/{config.source_key}/setup/cloudformation-template.json"
            if isinstance(config, AwsSourceOnboardingRuntimeConfigV1)
            else None
        ),
        setup_artifact_label=(
            "Download generated least-privilege CloudFormation template"
            if isinstance(config, AwsSourceOnboardingRuntimeConfigV1)
            else None
        ),
        provider_setup_url=(
            "https://console.aws.amazon.com/cloudformation/home#/stacks/create/template"
            if isinstance(config, AwsSourceOnboardingRuntimeConfigV1)
            else None
        ),
        provider_setup_label=(
            "Open AWS CloudFormation to upload the template"
            if isinstance(config, AwsSourceOnboardingRuntimeConfigV1)
            else None
        ),
        disconnect_help_text=(
            "In Bob Settings > Integrations > Webhooks, delete the v2 webhook for this Fyralis "
            "callback. Then click Disconnect to fence ingestion and retire both local secrets; "
            "afterward revoke or delete the dedicated API service user in Bob."
            if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1)
            else (
                "In Ashby Admin > Integrations > Webhooks, delete the jobCreate and jobUpdate "
                "webhooks for this Fyralis callback. Then click Disconnect to fence ingestion "
                "and retire both local secrets; afterward revoke the dedicated API key in Ashby."
                if isinstance(config, AshbySourceOnboardingRuntimeConfigV1)
                else (
                    "In Fireflies webhook settings, delete this Fyralis callback. Then click "
                    "Disconnect to fence ingestion and retire both local secrets; afterward "
                    "revoke the dedicated Fireflies API key."
                    if isinstance(config, FirefliesSourceOnboardingRuntimeConfigV1)
                    else (
                        "In Grafana Alerting > Contact points, remove or disable the Fyralis "
                        "webhook contact point. Then click Disconnect to fence ingestion and "
                        "retire both local secrets; afterward revoke the service-account token."
                        if isinstance(config, GrafanaSourceOnboardingRuntimeConfigV1)
                        else (
                            "Click Disconnect to fence this reviewed generation and retire its "
                            "external ID. Then delete the generated CloudFormation stack in every "
                            "AWS account where it was installed; the read-only cross-account role "
                            "cannot and must not delete its own customer-owned authority."
                            if isinstance(config, AwsSourceOnboardingRuntimeConfigV1)
                            else (
                                "Click Disconnect to revoke the exact Miro access/refresh token "
                                "pair and fence this generation. Then uninstall the customer-owned "
                                "Fyralis app from the authorized Miro team; token revocation alone "
                                "does not uninstall it."
                                if isinstance(config, MiroSourceOnboardingRuntimeConfigV1)
                                else None
                            )
                        )
                    )
                )
            )
        ),
        disconnect_help_url=(
            "https://apidocs.hibob.com/reference/getting-started-webhooks"
            if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1)
            else (
                "https://developers.ashbyhq.com/docs/setting-up-webhooks"
                if isinstance(config, AshbySourceOnboardingRuntimeConfigV1)
                else (
                    "https://guide.fireflies.ai/articles/4539113610-how-to-integrate-webhooks-with-fireflies"
                    if isinstance(config, FirefliesSourceOnboardingRuntimeConfigV1)
                    else (
                        "https://grafana.com/docs/grafana/latest/alerting/configure-notifications/"
                        "manage-contact-points/integrations/webhook-notifier/"
                        if isinstance(config, GrafanaSourceOnboardingRuntimeConfigV1)
                        else (
                            "https://docs.aws.amazon.com/AWSCloudFormation/latest/"
                            "UserGuide/cfn-console-delete-stack.html"
                            if isinstance(config, AwsSourceOnboardingRuntimeConfigV1)
                            else (
                                "https://developers.miro.com/reference/revoke-token-v2"
                                if isinstance(config, MiroSourceOnboardingRuntimeConfigV1)
                                else None
                            )
                        )
                    )
                )
            )
        ),
    )
    if isinstance(
        config,
        (
            FirefliesSourceOnboardingRuntimeConfigV1,
            GrafanaSourceOnboardingRuntimeConfigV1,
            FigmaSourceOnboardingRuntimeConfigV1,
            AshbySourceOnboardingRuntimeConfigV1,
            HiBobSourceOnboardingRuntimeConfigV1,
        ),
    ) and (urlsplit(origin).hostname in {"localhost", "127.0.0.1", "::1"}):
        common_app._scope_access_notice = (
            "This local deployment uses bounded polling. Public provider webhooks remain "
            "deferred until an approved public callback origin is configured. "
            + (common_app._scope_access_notice or "")
        )
        common_app._auxiliary_credential_help_text = (
            "Fyralis generates a private local verifier; no provider signing secret is needed. "
            "Public provider setup is deferred; current ingestion uses bounded polling. "
            "A later public setup requires reviewed configuration with the matching provider "
            "signing secret."
            if isinstance(
                config, (AshbySourceOnboardingRuntimeConfigV1, HiBobSourceOnboardingRuntimeConfigV1)
            )
            else "Keep this local webhook verifier. "
            "Public provider setup is deferred; current ingestion uses bounded polling."
        )
        if isinstance(config, FigmaSourceOnboardingRuntimeConfigV1):
            common_app._credential_help_text = (
                "Use a read-only Figma plan access token with file_content:read and folders:read. "
                "A personal token reads only the authorizing user's visible selected resources; "
                "it does not establish organization coverage. If API quota is exhausted "
                "(HTTP 429), "
                "wait for Retry-After before explicit verification and review; re-pasting the "
                "same token does not restore quota. This local profile "
                "does not create or enable provider webhook subscriptions."
            )
    mounted_app: Any = common_app
    if isinstance(config, MiroSourceOnboardingRuntimeConfigV1):
        assert miro_oauth is not None
        assert isinstance(operations, MiroMachineCredentialOperationsV1)

        def miro_app_preflight() -> str | None:
            if miro_app is None:
                return None
            try:
                miro_app.load()
            except (MiroAppConfigurationError, SourceCredentialProjectionPendingError) as error:
                return str(error)
            return None

        def reuse_miro_app() -> None:
            if miro_app is None:
                raise MiroAppConfigurationError("Guided Miro app setup is not configured.")
            miro_app.reuse_previous(
                predecessor_generation=config.installation_generation - 1,
                legacy_client_id=config.oauth_client_id,
                legacy_client_secret=(
                    None if variable is None else SecretStr((environment or {}).get(variable, ""))
                ),
            )

        mounted_app = MiroSourceOnboardingHttpApp(
            bridge,
            common_app,
            miro_oauth,
            installation_generation=config.installation_generation,
            origin=origin,
            client_id=config.oauth_client_id,
            validate_current=validate_miro,
            validate_generation=validate_miro_generation,
            client_secret_reference=variable,
            app_preflight=miro_app_preflight,
            app_configure=None if miro_app is None else miro_app.configure,
            app_reuse=None if miro_app is None else reuse_miro_app,
            credential_failure=fail_miro_credential,
            validate_canary=operations.validate_canary,
            preview_receipt=operations.preview_receipt,
            preview_failure=operations.preview_failure,
            reviewed_page_bound=lambda: (
                None
                if not disabled_path.exists()
                else artifacts.load_disabled(MiroInstallationV1).maximum_pages
            ),
        )
    elif isinstance(config, AwsSourceOnboardingRuntimeConfigV1):
        mounted_app = AwsSourceOnboardingHttpApp(
            common_app,
            workload_principal_arn=config.workload_principal_arn,
            external_id=config.external_id,
            role_name=config.role_name,
        )
    return MachineSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(lifecycle, _MountedMachineActions()),
        mounted_app=mounted_app,
    )


def _operations(
    config: MachineSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    resolver: _CredentialResolver,
    artifacts: MachineProviderArtifactStoreV1,
    raw_custody: MachineOnboardingRawCustodyV1 | None,
    aws_sdk: AwsSdkPort | None,
    credential_manager: SourceOAuthCredentialManagerV1 | None,
    origin: str,
    provisional_figma_webhook_passcode: SecretStr | None,
    revoke_miro_token: Callable[[SecretStr], None] | None,
    validate_miro_current: Callable[[], None],
) -> tuple[Any, type[Contract]]:
    if isinstance(config, FirefliesSourceOnboardingRuntimeConfigV1):
        return (
            FirefliesMachineCredentialOperationsV1(
                tenant_id=tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential_variable_name=config.credential_variable_name,
                webhook_signing_secret_variable_name=(config.webhook_signing_secret_variable_name),
                webhook_resend_on_change=config.webhook_resend_on_change,
                api_url=config.api_url,
                resolve_secret=resolver.resolve,
                write_disabled=artifacts.write_disabled,
                write_enabled=artifacts.write_enabled,
                load_disabled=lambda: artifacts.load_disabled(FirefliesInstallationConfigV1),
                canary_directory=config.artifact_directory / "canary-preview",
                load_canary=lambda: artifacts.load_canary(FirefliesPreviewCanaryReceiptV1),
                persist_canary=artifacts.write_canary,
            ),
            FirefliesInstallationConfigV1,
        )
    if isinstance(config, GrafanaSourceOnboardingRuntimeConfigV1):
        return (
            GrafanaMachineCredentialOperationsV1(
                tenant_id=tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                credential_variable_name=config.credential_variable_name,
                webhook_signing_secret_variable_name=(config.webhook_signing_secret_variable_name),
                resolve_secret=resolver.resolve,
                write_disabled=artifacts.write_disabled,
                write_enabled=artifacts.write_enabled,
                load_disabled=lambda: artifacts.load_disabled(GrafanaInstallationConfigV1),
                canary_directory=config.artifact_directory / "canary-preview",
                load_canary=lambda: artifacts.load_canary(GrafanaPreviewCanaryReceiptV1),
                persist_canary=artifacts.write_canary,
            ),
            GrafanaInstallationConfigV1,
        )
    if isinstance(config, AshbySourceOnboardingRuntimeConfigV1):
        return (
            AshbyMachineCredentialOperationsV1(
                tenant_id=tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                required_compartments=config.required_compartments,
                resolve_secret=resolver.resolve,
                write_disabled=artifacts.write_disabled,
                write_enabled=artifacts.write_enabled,
                operator_id=config.operator_id,
                cycle_id=config.cycle_id,
                load_disabled=lambda: artifacts.load_disabled(AshbyAuthorityV1),
                load_canary=lambda: artifacts.load_canary(HRPreviewCanaryReceiptV1),
                persist_canary=artifacts.write_canary,
                canary_directory=config.artifact_directory / "canary-preview",
            ),
            AshbyAuthorityV1,
        )
    if isinstance(config, FigmaSourceOnboardingRuntimeConfigV1):
        return (
            FigmaMachineCredentialOperationsV1(
                tenant_id=tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                required_compartments=config.required_compartments,
                resolve_secret=resolver.resolve,
                write_disabled=artifacts.write_disabled,
                write_enabled=artifacts.write_enabled,
                operator_id=config.operator_id,
                cycle_id=config.cycle_id,
                load_disabled=lambda: artifacts.load_disabled(FigmaAuthorityV1),
                load_canary=lambda: artifacts.load_canary(FigmaPreviewCanaryReceiptV1),
                persist_canary=artifacts.write_canary,
                canary_directory=config.artifact_directory / "canary-preview",
                webhooks_enabled=urlsplit(origin).hostname not in {"localhost", "127.0.0.1", "::1"},
                webhook_endpoint=f"{origin.rstrip('/')}/webhooks/figma",
                webhook_passcode_reference=(
                    f"secret://kubernetes/{config.webhook_secret_namespace}/"
                    f"{config.webhook_secret_name}/{config.webhook_secret_key}"
                ),
                resolve_webhook_passcode=lambda: (
                    resolver.resolve(
                        SourceSecretReferenceV1(
                            secret_id=(
                                f"secret://kubernetes/{config.webhook_secret_namespace}/"
                                f"{config.webhook_secret_name}/{config.webhook_secret_key}"
                            )
                        )
                    )
                    if provisional_figma_webhook_passcode is None
                    else provisional_figma_webhook_passcode
                ),
                resolve_projected_webhook_passcode=lambda: resolver.resolve(
                    SourceSecretReferenceV1(
                        secret_id=(
                            f"secret://kubernetes/{config.webhook_secret_namespace}/"
                            f"{config.webhook_secret_name}/{config.webhook_secret_key}"
                        )
                    )
                ),
            ),
            FigmaAuthorityV1,
        )
    if isinstance(config, HiBobSourceOnboardingRuntimeConfigV1):
        return (
            HiBobMachineCredentialOperationsV1(
                tenant_id=tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                native_credential_reference=config.native_credential_reference,
                required_compartments=config.required_compartments,
                resolve_secret=resolver.resolve,
                write_disabled=artifacts.write_disabled,
                write_enabled=artifacts.write_enabled,
                run_id=config.run_id,
                operator_id=config.operator_id,
                load_disabled=lambda: artifacts.load_disabled(HiBobInstallationV1),
                load_canary=lambda: artifacts.load_canary(HRPreviewCanaryReceiptV1),
                persist_canary=artifacts.write_canary,
                canary_directory=config.artifact_directory / "canary-preview",
            ),
            HiBobInstallationV1,
        )
    if isinstance(config, MiroSourceOnboardingRuntimeConfigV1):
        return (
            MiroMachineCredentialOperationsV1(
                tenant_id=tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                native_credential_reference=config.native_credential_reference,
                required_compartments=config.required_compartments,
                resolve_secret=resolver.resolve,
                write_disabled=artifacts.write_disabled,
                write_enabled=artifacts.write_enabled,
                canary_directory=config.artifact_directory / "canary-previews",
                run_id=config.run_id,
                load_disabled=lambda: artifacts.load_disabled(MiroInstallationV1),
                load_canary=lambda: artifacts.load_canary(MiroPreviewCanaryReceiptV1),
                persist_canary=artifacts.write_canary,
                credential_manager=credential_manager,
                revoke_credential=revoke_miro_token,
                validate_current=validate_miro_current,
            ),
            MiroInstallationV1,
        )
    if not isinstance(config, AwsSourceOnboardingRuntimeConfigV1):
        raise TypeError("unsupported machine onboarding source")
    raw = _required_raw_custody(raw_custody)
    sdk = aws_sdk or Boto3AwsSdkV1()
    return (
        AwsMachineCredentialOperationsV1(
            tenant_id=tenant_id,
            source_instance_id=config.source_instance_id,
            connector_installation_id=config.connector_installation_id,
            canary_generation=config.canary_generation,
            lifecycle_generation=config.installation_generation,
            native_credential_reference=config.native_credential_reference,
            required_compartments=config.required_compartments,
            resolve_bootstrap=lambda reference: _aws_bootstrap(resolver.resolve(reference)),
            sdk=sdk,
            write_disabled=artifacts.write_disabled,
            write_enabled=artifacts.write_enabled,
            objects=raw.objects,
            reader=raw.reader,
            broker=raw.broker,
            run_id=config.run_id,
            load_disabled=lambda: artifacts.load_disabled(AwsInstallationV1),
            load_canary_step=lambda: artifacts.load_canary(AwsStepV1),
            persist_canary_step=artifacts.write_canary,
        ),
        AwsInstallationV1,
    )


def _aws_bootstrap(secret: SecretStr) -> AwsBootstrapCredentialsV1:
    try:
        raw = secret.get_secret_value().encode()
        if not raw or len(raw) > 65_536:
            raise ValueError("invalid byte length")
        value = json.loads(raw)
        if type(value) is not dict or set(value) != {"external_id"}:
            raise ValueError("invalid fields")
        return AwsBootstrapCredentialsV1(
            external_id=SecretStr(str(value["external_id"])),
        )
    except Exception as error:
        raise ValueError("AWS bootstrap credential is invalid") from error


def _required_raw_custody(
    raw_custody: MachineOnboardingRawCustodyV1 | None,
) -> MachineOnboardingRawCustodyV1:
    if raw_custody is None:
        raise ValueError("governed machine onboarding requires raw custody")
    return raw_custody


def _was_activated(lifecycle: SourceConnectionLifecycleV1) -> bool:
    return any(receipt.to_state is SourceConnectionStateV1.ACTIVE for receipt in lifecycle.receipts)


__all__ = [
    "AshbySourceOnboardingRuntimeConfigV1",
    "AwsSourceOnboardingRuntimeConfigV1",
    "Boto3AwsSdkV1",
    "FigmaSourceOnboardingRuntimeConfigV1",
    "FirefliesSourceOnboardingRuntimeConfigV1",
    "GrafanaSourceOnboardingRuntimeConfigV1",
    "HiBobSourceOnboardingRuntimeConfigV1",
    "MachineOnboardingRawCustodyV1",
    "MachineSourceOnboardingRuntimeConfigV1",
    "MachineSourceOnboardingRuntimeV1",
    "MiroSourceOnboardingRuntimeConfigV1",
    "compose_machine_onboarding_raw_custody_v1",
    "compose_machine_source_onboarding_runtime_v1",
]
