"""Source-owned Gmail DWD setup; acquisition remains disabled through review."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

from pydantic import SecretStr

from fyralis.app.source_connection_catalog import SourceSetupMode
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_credential_bridge import SourceOnboardingCredentialBridgeV1
from fyralis.connectors import (
    GMAIL_READONLY_SCOPE,
    GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailProfileV1,
    GoogleWorkspaceDwdAuthorityV1,
    GoogleWorkspaceDwdTokenIssuerV1,
    SourceHttpClient,
    google_workspace_directory_dwd_client_v1,
)
from fyralis.connectors import (
    gmail_exact_fields as _exact_fields,
)
from fyralis.connectors import (
    gmail_message_references as _references,
)
from fyralis.connectors import (
    gmail_nonblank_string as _nonblank_string,
)
from fyralis.connectors import (
    gmail_nonnegative_integer as _nonnegative_integer,
)


def probe_disabled_gmail_dwd_v1(
    configuration: GmailInstallationConfigV1,
    issuer: GoogleWorkspaceDwdTokenIssuerV1,
    *,
    item_limit: int,
    assert_current: Callable[[], None],
) -> int:
    """Verify the first selected mailbox and read exactly one bounded reference page."""
    if (
        configuration.enabled
        or configuration.authorization_mode is not GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION
        or configuration.tenant_id != issuer.authority.tenant_id
        or not {mailbox.email_address for mailbox in configuration.selected_mailboxes}
        <= set(issuer.authority.allowed_subjects)
        or type(item_limit) is not int
        or not 1 <= item_limit <= 100
    ):
        raise TrialOnboardingError("Gmail disabled probe configuration is invalid")
    subject = configuration.selected_mailboxes[0].email_address
    scopes = (GMAIL_READONLY_SCOPE,)
    assert_current()
    http = SourceHttpClient(
        base_url=configuration.api_url,
        credential=issuer.credential(subject, scopes),
        credential_refresh=issuer.refreshing_credential(subject, scopes),
        limits=configuration.http_limits,
        request_budget=2 * configuration.http_limits.max_attempts,
    )
    path = f"/gmail/v1/users/{quote(subject, safe='')}"
    raw_profile = http.get(f"{path}/profile").payload
    profile_fields = _exact_fields(
        raw_profile,
        required=frozenset({"emailAddress", "messagesTotal", "threadsTotal", "historyId"}),
        label="profile",
    )
    profile = GmailProfileV1(
        email_address=_nonblank_string(profile_fields["emailAddress"], label="profile email"),
        messages_total=_nonnegative_integer(profile_fields["messagesTotal"], label="messages"),
        threads_total=_nonnegative_integer(profile_fields["threadsTotal"], label="threads"),
        history_id=_nonblank_string(profile_fields["historyId"], label="history"),
    )
    if profile.email_address != subject:
        raise TrialOnboardingError("Gmail probe provider mailbox differs")
    assert_current()
    page_size = min(item_limit, configuration.limits.page_size)
    query: dict[str, str | int | tuple[str, ...]] = {
        "maxResults": page_size,
        "includeSpamTrash": str(configuration.include_spam_trash).lower(),
        "fields": "messages(id,threadId),nextPageToken,resultSizeEstimate",
    }
    if configuration.query is not None:
        query["q"] = configuration.query
    if configuration.label_ids:
        query["labelIds"] = configuration.label_ids
    payload = _exact_fields(
        http.get(f"{path}/messages", query=query).payload,
        required=frozenset({"resultSizeEstimate"}),
        optional=frozenset({"messages", "nextPageToken"}),
        label="message-page",
    )
    _nonnegative_integer(payload["resultSizeEstimate"], label="result size estimate")
    if "nextPageToken" in payload:
        _nonblank_string(payload["nextPageToken"], label="next page token")
    raw_messages = payload.get("messages", [])
    if type(raw_messages) is not list or len(raw_messages) > page_size:
        raise TrialOnboardingError("Gmail probe exceeded its item bound")
    count = len(_references(raw_messages, label="messages"))
    assert_current()
    return count


class GoogleGmailSourceOnboardingBridgeV1:
    """One Gmail installation using deployment-owned Workspace authority and owner mappings."""

    def __init__(
        self,
        *,
        lifecycle: SourceConnectionLifecycleV1,
        authority: GoogleWorkspaceDwdAuthorityV1,
        current_authority: Callable[[], GoogleWorkspaceDwdAuthorityV1],
        resolve_secret: Callable[[SourceSecretReferenceV1], SecretStr],
        configuration: GmailInstallationConfigV1,
        directory_base_url: str,
        directory_customer_id: str,
        administrator_subject: str,
        disabled_configuration_path: Path,
        activation_directory: Path,
        directory_max_pages: int = 10,
        validate_current: Callable[[], None] = lambda: None,
    ) -> None:
        snapshot = lifecycle.snapshot
        if (
            not authority.enabled
            or configuration.enabled
            or configuration.authorization_mode
            is not GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION
            or configuration.tenant_id != authority.tenant_id
            or configuration.connector_installation_id != snapshot.connector_installation_id
            or configuration.installation_generation != snapshot.installation_generation
            or administrator_subject not in authority.allowed_subjects
            or not {GMAIL_READONLY_SCOPE, GOOGLE_DIRECTORY_USER_READONLY_SCOPE}
            <= set(authority.granted_scopes)
        ):
            raise TrialOnboardingError("Gmail setup authority does not match configuration")
        if not disabled_configuration_path.is_absolute() or not activation_directory.is_absolute():
            raise ValueError("Gmail setup paths must be absolute")
        self.lifecycle = lifecycle
        self._validate_current = validate_current
        self._authority = authority
        self._current_authority = current_authority
        self._configuration = configuration
        self._reference = SourceSecretReferenceV1(secret_id=authority.key_reference.secret_id)
        self._issuer = GoogleWorkspaceDwdTokenIssuerV1(
            authority,
            key_loader=lambda reference: resolve_secret(
                SourceSecretReferenceV1(secret_id=reference.secret_id)
            ),
            current_authority=current_authority,
        )
        self._directory_base_url = directory_base_url
        self._customer_id = directory_customer_id
        self._administrator = administrator_subject
        self._directory_max_pages = directory_max_pages
        self._disabled_path = disabled_configuration_path
        self._enabled_path = activation_directory / "gmail-installation.json"
        self._available: tuple[str, ...] = ()
        self._bridge = SourceOnboardingCredentialBridgeV1(
            lifecycle=lifecycle,
            setup_mode=SourceSetupMode.ENTERPRISE_DELEGATION,
            verify_authority=self._verify,
            discover_scope=self._discover,
            select_scope=self._select,
            run_bounded_canary=self._canary,
        )
        if snapshot.selected_scope_ids and snapshot.state not in {
            SourceConnectionStateV1.DISCONNECTED,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }:
            self._assert_current()
            # Restore only the reviewed subset; GET never adopts fresh Directory scope.
            self._available = snapshot.selected_scope_ids
            mapped = {mailbox.email_address for mailbox in configuration.selected_mailboxes}
            if not set(self._available) <= mapped:
                raise TrialOnboardingError("Gmail reviewed mailbox mapping changed")
            self._bridge.restore_discovered_scope(self._available)
            self._read_exact(self._disabled_path, enabled=False)
            if snapshot.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
                self._read_exact(self._enabled_path, enabled=True)

    @property
    def available_mailboxes(self) -> tuple[str, ...]:
        """Active Directory users explicitly approved and mapped by deployment."""
        return self._available

    def connect(self, *, installation_generation: int) -> tuple[str, ...]:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP:
            self._bridge.accept_secret_reference(
                installation_generation=installation_generation, secret_reference=self._reference
            )
        if self.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            self._verify(self._reference)
        else:
            self._bridge.verify_authority(installation_generation=installation_generation)
        return self._bridge.discover(installation_generation=installation_generation)

    def select_mailboxes(
        self, *, installation_generation: int, mailbox_addresses: tuple[str, ...]
    ) -> tuple[str, ...]:
        self._check_generation(installation_generation)
        return self._bridge.select(
            installation_generation=installation_generation, scope_ids=mailbox_addresses
        )

    def run_canary(self, *, installation_generation: int) -> int:
        """Probe the first selected mailbox; this is not whole-scope qualification."""
        self._check_generation(installation_generation)
        return self._bridge.run_canary(installation_generation=installation_generation)

    def mark_ready(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        self._assert_current()
        self._read_exact(self._disabled_path, enabled=False)
        self.lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.READY:
            raise TrialOnboardingError("Gmail canary must be reviewed before activation")
        self._verify(self._reference)
        self._validate_selected()
        configuration = self._read_exact(self._disabled_path, enabled=False)
        self._assert_current()
        write_private_contract(
            self._enabled_path, configuration.model_copy(update={"enabled": True})
        )
        self.lifecycle.activate(installation_generation=installation_generation)

    def _check_generation(self, generation: int) -> None:
        self._validate_current()
        if (
            type(generation) is not int
            or generation != self.lifecycle.snapshot.installation_generation
        ):
            raise SourceConnectionGenerationError("Gmail installation generation differs")

    def _authority_reference(self) -> str:
        # Bind the deployment's explicit owners and filters as well as the DWD authority.
        # A restart must not silently reinterpret a reviewed selection under a new template.
        raw = self._authority.model_dump_json() + "\n" + self._configuration.model_dump_json()
        return "google-dwd-gmail:" + hashlib.sha256(raw.encode()).hexdigest()

    def _assert_current(self) -> None:
        self._validate_current()
        snapshot = self.lifecycle.snapshot
        if (
            self._current_authority() != self._authority
            or snapshot.secret_reference != self._reference
            or (
                snapshot.authority_reference is not None
                and snapshot.authority_reference != self._authority_reference()
            )
        ):
            raise TrialOnboardingError("Google DWD setup authority changed")

    def _verify(self, reference: SourceSecretReferenceV1) -> str:
        self._assert_current()
        if reference != self._reference:
            raise TrialOnboardingError("Google DWD key reference differs")
        try:
            inventory = google_workspace_directory_dwd_client_v1(
                base_url=self._directory_base_url,
                customer_id=self._customer_id,
                administrator_subject=self._administrator,
                issuer=self._issuer,
                max_pages=self._directory_max_pages,
            ).discover_users()
            active = {
                user.primary_email
                for user in inventory.users
                if not user.suspended and not user.archived
            }
            if self._administrator not in active:
                raise TrialOnboardingError("Google DWD administrator is not active")
            mapped = {mailbox.email_address for mailbox in self._configuration.selected_mailboxes}
            self._available = tuple(sorted(active & set(self._authority.allowed_subjects) & mapped))
            if not self._available:
                raise TrialOnboardingError("Google DWD has no active approved Gmail mailbox")
            self._assert_current()
            return self._authority_reference()
        except Exception as error:
            raise TrialOnboardingError("Google DWD Directory verification failed safely") from error

    def _discover(self, reference: SourceSecretReferenceV1, authority: str) -> tuple[str, ...]:
        self._assert_current()
        return self._available

    def _select(self, authority: str, scope: tuple[str, ...]) -> tuple[str, ...]:
        self._verify(self._reference)
        if not set(scope) <= set(self._available):
            raise TrialOnboardingError("Gmail selection is no longer active and approved")
        write_private_contract(self._disabled_path, self._expected(scope, enabled=False))
        return scope

    def _expected(self, scope: tuple[str, ...], *, enabled: bool) -> GmailInstallationConfigV1:
        return self._configuration.model_copy(
            update={
                "enabled": enabled,
                "selected_mailboxes": tuple(
                    mailbox
                    for mailbox in self._configuration.selected_mailboxes
                    if mailbox.email_address in scope
                ),
            }
        )

    def _validate_selected(self) -> None:
        if not set(self.lifecycle.snapshot.selected_scope_ids) <= set(self._available):
            raise TrialOnboardingError("Gmail selected subject is no longer active and approved")

    def _read_exact(self, path: Path, *, enabled: bool) -> GmailInstallationConfigV1:
        self._assert_current()
        try:
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_mode & 0o077
                or path.stat().st_size > 1_048_576
            ):
                raise ValueError("unprotected configuration")
            configuration = GmailInstallationConfigV1.model_validate_json(
                path.read_bytes(), strict=True
            )
            if configuration != self._expected(
                self.lifecycle.snapshot.selected_scope_ids, enabled=enabled
            ):
                raise ValueError("changed configuration")
            return configuration
        except Exception as error:
            raise TrialOnboardingError(
                "Gmail setup configuration does not match reviewed selection"
            ) from error

    def _canary(
        self, reference: SourceSecretReferenceV1, authority: str, scope: tuple[str, ...], limit: int
    ) -> int:
        try:
            self._verify(reference)
            self._validate_selected()
            return probe_disabled_gmail_dwd_v1(
                self._read_exact(self._disabled_path, enabled=False),
                self._issuer,
                item_limit=limit,
                assert_current=self._assert_current,
            )
        except Exception as error:
            raise TrialOnboardingError("Gmail bounded canary failed safely") from error
