"""Jira Cloud OAuth onboarding through the common source lifecycle."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

from pydantic import SecretStr, ValidationError

from fyralis.app.source_connection_catalog import SourceSetupMode
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import (
    TrialOnboardingError,
    build_jira_cloud_trial_configuration,
    write_private_contract,
)
from fyralis.app.source_onboarding_credential_bridge import (
    SourceOnboardingCredentialBridgeV1,
)
from fyralis.app.source_onboarding_credential_custody import (
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_jira_canary import capture_jira_onboarding_canary_v1
from fyralis.app.source_onboarding_jira_oauth import (
    JiraOAuthCoordinatorV1,
    JiraOAuthSiteV1,
    jira_access_token_from_bundle,
)
from fyralis.app.source_onboarding_jira_refresh import JiraOAuthCredentialManagerV1
from fyralis.connectors import (
    JiraAcquisitionError,
    JiraAuthModeV1,
    JiraCloudDiscoveryClientV1,
    JiraCloudDiscoveryConfigV1,
    JiraCloudDiscoveryResultV1,
    JiraCloudTrialInstallationConfigV1,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
    TrialCustodyError,
    jira_cloud_http_route,
)

ResolveSourceSecret = Callable[[SourceSecretReferenceV1], SecretStr]
PersistJiraSetupContext = Callable[[SourceConnectionSnapshotV1, str, str], None]
LoadJiraSetupContext = Callable[[str, int], tuple[str, str] | None]
_MAX_CONFIGURATION_BYTES = 1_048_576


class JiraAdministratorRequiredError(TrialOnboardingError):
    """The authorizing user lacks Jira's global Administer Jira permission."""


class JiraCredentialHandoffBusyError(TrialOnboardingError):
    """An existing credential refresh or expired lease prevents a safe handoff."""


class JiraSourceOnboardingBridgeV1:
    """Store, verify, scope, canary and activate one disabled Jira Cloud generation."""

    def __init__(
        self,
        *,
        lifecycle: SourceConnectionLifecycleV1,
        credential_entry: SourceOnboardingCredentialEntryV1,
        resolve_secret: ResolveSourceSecret,
        tenant_id: str,
        source_instance_id: str,
        credential_variable_name: str,
        disabled_configuration_path: Path,
        activation_directory: Path,
        oauth: JiraOAuthCoordinatorV1,
        credential_manager: JiraOAuthCredentialManagerV1 | None = None,
        provider_free_base_url: str | None = None,
        persist_setup_context: PersistJiraSetupContext | None = None,
        load_setup_context: LoadJiraSetupContext | None = None,
        previous_configuration: JiraCloudTrialInstallationConfigV1 | None = None,
        require_current_generation: Callable[[], None] | None = None,
    ) -> None:
        if not disabled_configuration_path.is_absolute():
            raise ValueError("Jira disabled configuration path must be absolute")
        if not activation_directory.is_absolute():
            raise ValueError("Jira activation directory must be absolute")
        self._lifecycle = lifecycle
        self._credential_entry = credential_entry
        self._resolve_secret = resolve_secret
        self._tenant_id = tenant_id
        self._source_instance_id = source_instance_id
        self._credential_variable_name = credential_variable_name
        self._disabled_configuration_path = disabled_configuration_path
        self._activation_directory = activation_directory
        self._oauth = oauth
        self._credential_manager = credential_manager
        self._provider_free_base_url = provider_free_base_url
        self._persist_setup_context = persist_setup_context
        self._load_setup_context = load_setup_context
        self._previous_configuration = previous_configuration
        self._require_current_generation = require_current_generation
        self._site_url: str | None = None
        self._cloud_id: str | None = None
        self._sites: tuple[JiraOAuthSiteV1, ...] = ()
        self._inventory: JiraCloudDiscoveryResultV1 | None = None
        self._bridge = SourceOnboardingCredentialBridgeV1(
            lifecycle=lifecycle,
            # Jira owns the OAuth callback and exchanges the grant before this narrow
            # lifecycle bridge sees anything.  From here onward the bridge handles only
            # the resulting opaque credential reference, exactly like a machine secret.
            setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
            verify_authority=self._verify_authority,
            discover_scope=self._discover_scope,
            select_scope=self._select_scope,
            run_bounded_canary=self._run_bounded_canary,
        )
        self._restore_provider_state()

    @property
    def lifecycle(self) -> SourceConnectionLifecycleV1:
        return self._lifecycle

    @property
    def inventory(self) -> JiraCloudDiscoveryResultV1 | None:
        return self._inventory

    @property
    def sites(self) -> tuple[JiraOAuthSiteV1, ...]:
        return self._sites

    def reusable_token_bundle(self) -> SecretStr:
        self._check_current_generation()
        approved = self._read_configuration()
        active = self._read_configuration(self._activation_directory / "jira-installation.json")
        self._validate_recovered_configuration(active, enabled=True)
        if active.model_copy(update={"enabled": False}) != approved:
            raise TrialOnboardingError("Jira reviewed approval differs from the active artifact")
        reference = self._require_secret_reference()
        if self._credential_manager is not None:
            self._credential_manager.credential()
        return self._resolve_secret(reference)

    def review_current_grant(self, *, token_bundle: SecretStr) -> tuple[str, ...]:
        previous = self._previous_configuration
        if previous is None:
            raise TrialOnboardingError("Jira previous reviewed configuration is unavailable")
        generation = self._lifecycle.snapshot.installation_generation
        if self._lifecycle.snapshot.state is SourceConnectionStateV1.SETUP:
            self.stage_current_grant(token_bundle=token_bundle)
        mounted = self._resolve_secret(self._require_secret_reference())
        if mounted != token_bundle:
            raise TrialOnboardingError("Jira current grant changed during review; retry review")
        self._sites = self._oauth.discover_sites(mounted)
        if not any(
            site.cloud_id == previous.cloud_id and site.site_url == previous.site_url
            for site in self._sites
        ):
            raise TrialOnboardingError("Jira grant no longer exposes the previously approved site")
        return self.select_site(installation_generation=generation, cloud_id=previous.cloud_id)

    def stage_current_grant(self, *, token_bundle: SecretStr) -> None:
        """Custody-only handoff; no provider call may run while the predecessor lease is pinned."""
        generation = self._lifecycle.snapshot.installation_generation
        self._credential_entry.submit(installation_generation=generation, credential=token_bundle)

    def begin_oauth(self, *, installation_generation: int) -> str:
        self._require_generation(installation_generation)
        return self._oauth.begin()

    def deny_oauth(self, *, installation_generation: int, state: str) -> None:
        self._require_generation(installation_generation)
        self._oauth.deny(state=state)

    def complete_oauth(
        self,
        *,
        installation_generation: int,
        state: str,
        code: str,
    ) -> tuple[JiraOAuthSiteV1, ...]:
        self._require_generation(installation_generation)
        grant = self._oauth.complete(state=state, code=code)
        self._sites = grant.sites
        self._inventory = None
        self._credential_entry.submit(
            installation_generation=installation_generation,
            credential=grant.token_bundle,
        )
        return self._sites

    def select_site(
        self,
        *,
        installation_generation: int,
        cloud_id: str,
    ) -> tuple[str, ...]:
        self._require_generation(installation_generation)
        matches = [site for site in self._sites if site.cloud_id == cloud_id]
        if len(matches) != 1:
            raise TrialOnboardingError("selected Jira site is outside OAuth authority")
        site = matches[0]
        JiraCloudDiscoveryConfigV1(
            base_url=self._base_url(site.cloud_id, site.site_url),
            site_url=site.site_url,
            cloud_id=site.cloud_id,
            auth_mode=JiraAuthModeV1.OAUTH_BEARER,
            http_limits=SourceHttpLimitsV1(),
        )
        self._site_url = site.site_url
        self._cloud_id = site.cloud_id
        if self._persist_setup_context is not None:
            self._persist_setup_context(self._lifecycle.snapshot, site.site_url, site.cloud_id)
        self._bridge.verify_authority(installation_generation=installation_generation)
        return self._bridge.discover(installation_generation=installation_generation)

    def select_projects(
        self,
        *,
        installation_generation: int,
        project_ids: tuple[str, ...],
    ) -> tuple[str, ...]:
        return self._bridge.select(
            installation_generation=installation_generation,
            scope_ids=project_ids,
        )

    def run_canary(self, *, installation_generation: int) -> int:
        return self._bridge.run_canary(installation_generation=installation_generation)

    def mark_ready(self, *, installation_generation: int) -> None:
        self._lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> None:
        snapshot = self._lifecycle.snapshot
        if snapshot.state is not SourceConnectionStateV1.READY:
            raise TrialOnboardingError("Jira canary must be reviewed before activation")
        configuration = self._read_configuration()
        if (
            configuration.enabled
            or configuration.installation_generation != installation_generation
            or configuration.expected_account_id != snapshot.authority_reference
        ):
            raise TrialOnboardingError("Jira activation input does not match reviewed authority")
        write_private_contract(
            self._activation_directory / "jira-installation.json",
            configuration.model_copy(update={"enabled": True}),
        )
        self._lifecycle.activate(installation_generation=installation_generation)

    def _verify_authority(self, reference: SourceSecretReferenceV1) -> str:
        if self._site_url is None or self._cloud_id is None:
            raise TrialOnboardingError("Jira connection details are unavailable")
        try:
            credential = self._credential(reference)
            base_url, prefix = jira_cloud_http_route(
                self._base_url(self._cloud_id, self._site_url),
                site_url=self._site_url,
                cloud_id=self._cloud_id,
            )
            permissions = (
                SourceHttpClient(
                    base_url=base_url,
                    credential=credential,
                    limits=SourceHttpLimitsV1(),
                    request_budget=1,
                    credential_refresh=(
                        self._refresh_credential if self._credential_manager is not None else None
                    ),
                )
                .get(f"{prefix}/rest/api/3/mypermissions", query={"permissions": "ADMINISTER"})
                .payload
            )
            granted = permissions.get("permissions")
            administer = granted.get("ADMINISTER") if isinstance(granted, dict) else None
            if not isinstance(administer, dict) or administer.get("havePermission") is not True:
                raise JiraAdministratorRequiredError(
                    "Reconnect Jira with an account that has the Administer Jira permission."
                )
            inventory = JiraCloudDiscoveryClientV1(
                JiraCloudDiscoveryConfigV1(
                    base_url=self._base_url(self._cloud_id, self._site_url),
                    site_url=self._site_url,
                    cloud_id=self._cloud_id,
                    auth_mode=JiraAuthModeV1.OAUTH_BEARER,
                    http_limits=SourceHttpLimitsV1(),
                ),
                credential,
                credential_refresh=(
                    self._refresh_credential if self._credential_manager is not None else None
                ),
            ).discover()
        except SourceCredentialProjectionPendingError:
            raise
        except (
            JiraAcquisitionError,
            SourceHttpError,
            SourceCredentialCustodyError,
            ValidationError,
            ValueError,
        ) as error:
            raise TrialOnboardingError("Jira authority verification failed safely") from error
        previous = self._previous_configuration
        if previous is not None:
            if (
                inventory.account_id != previous.expected_account_id
                or inventory.cloud_id != previous.cloud_id
                or inventory.site_url != previous.site_url
                or not previous.allowed_project_ids
                <= {item.project_id for item in inventory.projects}
            ):
                raise TrialOnboardingError("Jira previous account or project access changed")
            inventory = inventory.model_copy(
                update={
                    "projects": tuple(
                        item
                        for item in inventory.projects
                        if item.project_id in previous.allowed_project_ids
                    )
                }
            )
        self._inventory = inventory
        return inventory.account_id

    def _restore_provider_state(self) -> None:
        snapshot = self._lifecycle.snapshot
        if snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
            # This can mean a crash before verification or a failed provider check. Retrying
            # automatically cannot distinguish those facts, so require explicit resubmission.
            return
        if snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            if self._load_setup_context is None:
                raise TrialOnboardingError("Jira setup context is unavailable after restart")
            context = self._load_setup_context(
                snapshot.connector_installation_id,
                snapshot.installation_generation,
            )
            if context is None:
                raise TrialOnboardingError("Jira setup context is unavailable after restart")
            site_url, cloud_id = context
            JiraCloudDiscoveryConfigV1(
                base_url=self._base_url(cloud_id, site_url),
                site_url=site_url,
                cloud_id=cloud_id,
                auth_mode=JiraAuthModeV1.OAUTH_BEARER,
                http_limits=SourceHttpLimitsV1(),
            )
            self._site_url = site_url
            self._cloud_id = cloud_id
            authority = self._verify_authority(self._require_secret_reference())
            if authority != snapshot.authority_reference:
                raise TrialOnboardingError("Jira recovery authority changed")
            self._bridge.discover(installation_generation=snapshot.installation_generation)
            return
        if snapshot.state in {
            SourceConnectionStateV1.SCOPE_SELECTED,
            SourceConnectionStateV1.CANARY_PASSED,
            SourceConnectionStateV1.READY,
        }:
            configuration = self._read_configuration()
            self._validate_recovered_configuration(configuration, enabled=False)
            self._site_url = configuration.site_url
            self._cloud_id = configuration.cloud_id
            return
        if snapshot.state in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            configuration = self._read_configuration(
                self._activation_directory / "jira-installation.json"
            )
            self._validate_recovered_configuration(configuration, enabled=True)
            self._site_url = configuration.site_url
            self._cloud_id = configuration.cloud_id

    def _require_secret_reference(self) -> SourceSecretReferenceV1:
        reference = self._lifecycle.snapshot.secret_reference
        if reference is None:
            raise TrialOnboardingError("Jira recovery credential reference is unavailable")
        return reference

    def _validate_recovered_configuration(
        self,
        configuration: JiraCloudTrialInstallationConfigV1,
        *,
        enabled: bool,
    ) -> None:
        snapshot = self._lifecycle.snapshot
        if (
            configuration.enabled is not enabled
            or configuration.tenant_id != self._tenant_id
            or configuration.source_instance_id != self._source_instance_id
            or configuration.connector_installation_id != snapshot.connector_installation_id
            or configuration.installation_generation != snapshot.installation_generation
            or configuration.expected_account_id != snapshot.authority_reference
            or configuration.allowed_project_ids != frozenset(snapshot.selected_scope_ids)
            or configuration.credential_reference.variable_name != self._credential_variable_name
        ):
            raise TrialOnboardingError(
                "Jira recovered configuration does not match lifecycle authority"
            )

    def _discover_scope(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
    ) -> tuple[str, ...]:
        inventory = self._require_inventory()
        if inventory.account_id != authority_reference:
            raise TrialOnboardingError("Jira discovery authority changed")
        return tuple(sorted(item.project_id for item in inventory.projects))

    def _select_scope(
        self,
        authority_reference: str,
        project_ids: tuple[str, ...],
    ) -> tuple[str, ...]:
        inventory = self._require_inventory()
        if inventory.account_id != authority_reference:
            raise TrialOnboardingError("Jira selection authority changed")
        configuration = build_jira_cloud_trial_configuration(
            inventory,
            selected_project_ids=frozenset(project_ids),
            tenant_id=self._tenant_id,
            source_instance_id=self._source_instance_id,
            connector_installation_id=self._lifecycle.snapshot.connector_installation_id,
            installation_generation=self._lifecycle.snapshot.installation_generation,
            credential_variable_name=self._credential_variable_name,
        )
        write_private_contract(self._disabled_configuration_path, configuration)
        return project_ids

    def _run_bounded_canary(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        try:
            configuration = self._read_configuration()
            if (
                configuration.enabled
                or configuration.expected_account_id != authority_reference
                or configuration.allowed_project_ids != frozenset(scope_ids)
            ):
                raise TrialOnboardingError("Jira canary input changed after review")

            def current_configuration() -> JiraCloudTrialInstallationConfigV1:
                self._check_current_generation()
                return self._read_configuration()

            # Every explicit attempt gets fresh protected custody; failed raw evidence remains
            # available while a corrected provider page can be retried in the same selected scope.
            root = Path(
                tempfile.mkdtemp(
                    prefix=(
                        f"jira-canary-g{configuration.installation_generation}-"
                        f"r{len(self._lifecycle.receipts)}-"
                    ),
                    dir=self._disabled_configuration_path.parent,
                )
            )
            return capture_jira_onboarding_canary_v1(
                configuration=configuration,
                credential=self._credential(reference),
                root=root,
                current_configuration=current_configuration,
                item_limit=item_limit,
                provider_free_base_url=self._provider_free_base_url,
                credential_refresh=(
                    self._refresh_credential if self._credential_manager is not None else None
                ),
            )
        except (
            JiraAcquisitionError,
            OSError,
            SourceCredentialCustodyError,
            TrialCustodyError,
            ValidationError,
            ValueError,
        ) as error:
            raise TrialOnboardingError("Jira bounded canary failed safely") from error

    def _credential(self, reference: SourceSecretReferenceV1) -> SourceRuntimeCredentialV1:
        self._check_current_generation()
        if self._credential_manager is not None:
            return self._credential_manager.credential()
        secret = jira_access_token_from_bundle(self._resolve_secret(reference))
        if not isinstance(secret, SecretStr):
            raise ValueError("Jira secret resolver returned an invalid credential")
        return SourceRuntimeCredentialV1(secret=secret)

    def _refresh_credential(self) -> SourceRuntimeCredentialV1:
        self._check_current_generation()
        if self._credential_manager is None:
            raise TrialOnboardingError("Jira OAuth credential refresh is unavailable")
        return self._credential_manager.credential(force_refresh=True)

    def _check_current_generation(self) -> None:
        if self._require_current_generation is not None:
            self._require_current_generation()

    def _base_url(self, cloud_id: str, _site_url: str) -> str:
        return self._provider_free_base_url or f"https://api.atlassian.com/ex/jira/{cloud_id}"

    def _require_generation(self, installation_generation: int) -> None:
        if installation_generation != self._lifecycle.snapshot.installation_generation:
            raise TrialOnboardingError("Jira installation generation is stale")

    def _require_inventory(self) -> JiraCloudDiscoveryResultV1:
        if self._inventory is None:
            raise TrialOnboardingError("Jira discovery evidence is unavailable")
        return self._inventory

    def _read_configuration(
        self,
        path: Path | None = None,
    ) -> JiraCloudTrialInstallationConfigV1:
        path = self._disabled_configuration_path if path is None else path
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise TrialOnboardingError("Jira disabled configuration is unavailable")
        stat = path.stat()
        if stat.st_mode & 0o077 or stat.st_size > _MAX_CONFIGURATION_BYTES:
            raise TrialOnboardingError("Jira disabled configuration is not protected")
        try:
            return JiraCloudTrialInstallationConfigV1.model_validate_json(
                path.read_bytes(), strict=True
            )
        except (OSError, ValidationError) as error:
            raise TrialOnboardingError("Jira disabled configuration is malformed") from error


__all__ = [
    "JiraAdministratorRequiredError",
    "JiraCredentialHandoffBusyError",
    "JiraSourceOnboardingBridgeV1",
    "LoadJiraSetupContext",
    "PersistJiraSetupContext",
    "ResolveSourceSecret",
]
