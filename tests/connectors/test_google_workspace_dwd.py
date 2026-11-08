from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from email.message import Message
from typing import cast
from urllib.error import HTTPError
from urllib.request import Request

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr, ValidationError

from fyralis.connectors.gmail import (
    GMAIL_READONLY_SCOPE,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailMailboxV1,
    GmailReadOnlyClientV1,
)
from fyralis.connectors.google_calendar import (
    GOOGLE_CALENDAR_READONLY_SCOPES,
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarReadOnlyClientV1,
    GoogleCalendarSelectedCalendarV1,
    GoogleCalendarSubjectV1,
)
from fyralis.connectors.google_drive import (
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveTrustedRootV1,
)
from fyralis.connectors.google_workspace import (
    GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
    GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
    GOOGLE_DRIVE_READONLY_SCOPE,
    GoogleWorkspaceDirectoryClientV1,
    GoogleWorkspaceDwdAuthorityV1,
    GoogleWorkspaceDwdError,
    GoogleWorkspaceDwdKeyReferenceV1,
    GoogleWorkspaceDwdTokenIssuerV1,
    gmail_dwd_client_v1,
    google_calendar_dwd_client_v1,
    google_drive_dwd_client_v1,
    google_workspace_directory_dwd_client_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from fyralis.foundation import AccessLabel, PrincipalId, SourceInstanceId, TenantId


class MutableClock:
    def __init__(self, instant: datetime) -> None:
        self.instant = instant

    def now(self) -> datetime:
        return self.instant


class Response:
    def __init__(self, body: bytes) -> None:
        self._body = body
        self.headers = {"Content-Type": "application/json"}

    def __enter__(self) -> Response:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, limit: int) -> bytes:
        return self._body


class CapturingOpener:
    def __init__(self, responses: Sequence[bytes | Exception]) -> None:
        self.responses = list(responses)
        self.requests: list[Request] = []

    def open(self, request: Request, timeout: int) -> Response:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return Response(response)


def private_key_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def service_account_json(private_key: str) -> SecretStr:
    return SecretStr(
        json.dumps(
            {
                "type": "service_account",
                "project_id": "synthetic-project",
                "private_key_id": "synthetic-key-id",
                "private_key": private_key,
                "client_email": "fyralis-reader@synthetic-project.iam.gserviceaccount.com",
                "client_id": "123456789012345678901",
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
                "client_x509_cert_url": "https://www.googleapis.com/robot/v1/metadata/x509/x",
                "universe_domain": "googleapis.com",
            }
        )
    )


def authority(**changes: object) -> GoogleWorkspaceDwdAuthorityV1:
    values: dict[str, object] = {
        "enabled": True,
        "tenant_id": "tenant-atlas",
        "authority_id": "workspace-dwd-atlas",
        "authority_generation": 1,
        "workspace_domain": "example.com",
        "service_account_email": "fyralis-reader@synthetic-project.iam.gserviceaccount.com",
        "service_account_client_id": "123456789012345678901",
        "key_reference": GoogleWorkspaceDwdKeyReferenceV1(
            secret_id="vault://google/workspace-reader"
        ),
        "token_url": "https://oauth2.googleapis.com/token",
        "allowed_subjects": ("alice@example.com", "bob@example.com"),
        "granted_scopes": tuple(
            sorted(
                (
                    GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
                    GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
                    GMAIL_READONLY_SCOPE,
                    GOOGLE_DRIVE_READONLY_SCOPE,
                    *GOOGLE_CALENDAR_READONLY_SCOPES,
                )
            )
        ),
    }
    values.update(changes)
    return GoogleWorkspaceDwdAuthorityV1.model_validate(values, strict=True)


def test_dwd_authority_is_closed_readonly_and_subject_bounded() -> None:
    value = authority(allowed_subjects=("BOB@example.com", "alice@example.com"))
    assert value.allowed_subjects == ("alice@example.com", "bob@example.com")

    with pytest.raises(ValidationError, match="workspace domain"):
        authority(allowed_subjects=("alice@outside.example",))
    with pytest.raises(ValidationError, match="read-only"):
        authority(granted_scopes=("https://www.googleapis.com/auth/drive",))
    with pytest.raises(ValidationError, match="unique"):
        authority(allowed_subjects=("alice@example.com", "ALICE@example.com"))
    with pytest.raises(ValidationError):
        GoogleWorkspaceDwdAuthorityV1.model_validate(
            {**authority().model_dump(), "unknown": "rejected"}, strict=True
        )


def test_dwd_issuer_signs_exact_subject_scope_and_caches_token() -> None:
    now = datetime(2026, 11, 5, 8, 0, tzinfo=UTC)
    clock = MutableClock(now)
    key_json = service_account_json(private_key_pem())
    loads: list[bool] = []
    opener = CapturingOpener(
        [b'{"access_token":"bounded-token","expires_in":3600,"token_type":"Bearer"}']
    )

    def load_key(_: GoogleWorkspaceDwdKeyReferenceV1) -> SecretStr:
        loads.append(True)
        return key_json

    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        authority(),
        key_loader=load_key,
        current_authority=authority,
        clock=clock,
        opener=opener,
    )

    first = issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))
    second = issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))

    assert first == second
    assert first.secret.get_secret_value() == "bounded-token"
    assert loads == [True]
    assert len(opener.requests) == 1
    request = opener.requests[0]
    assert request.data is not None
    request_data = cast(bytes, request.data)
    form = dict(item.split("=", 1) for item in request_data.decode().split("&"))
    from urllib.parse import unquote_plus

    assertion = unquote_plus(form["assertion"])
    header = jwt.get_unverified_header(assertion)
    claims = jwt.decode(assertion, options={"verify_signature": False})
    assert header == {"alg": "RS256", "kid": "synthetic-key-id", "typ": "JWT"}
    assert claims == {
        "aud": "https://oauth2.googleapis.com/token",
        "exp": int((now + timedelta(minutes=50)).timestamp()),
        "iat": int(now.timestamp()),
        "iss": authority().service_account_email,
        "scope": GMAIL_READONLY_SCOPE,
        "sub": "alice@example.com",
    }
    assert form["grant_type"] == "urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Ajwt-bearer"
    assert "bounded-token" not in repr(issuer)
    assert key_json.get_secret_value() not in repr(issuer)


def test_dwd_issuer_refreshes_early_and_supports_explicit_invalidation() -> None:
    clock = MutableClock(datetime(2026, 11, 5, 8, 0, tzinfo=UTC))
    opener = CapturingOpener(
        [
            b'{"access_token":"token-one","expires_in":3600,"token_type":"Bearer"}',
            b'{"access_token":"token-two","expires_in":3600,"token_type":"Bearer"}',
            b'{"access_token":"token-three","expires_in":3600,"token_type":"Bearer"}',
        ]
    )
    current = authority()
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        current,
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=lambda: current,
        clock=clock,
        opener=opener,
    )

    assert (
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,)).secret.get_secret_value()
        == "token-one"
    )
    clock.instant += timedelta(minutes=56)
    assert (
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,)).secret.get_secret_value()
        == "token-two"
    )
    issuer.invalidate("alice@example.com", (GMAIL_READONLY_SCOPE,))
    assert (
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,)).secret.get_secret_value()
        == "token-three"
    )


def test_dwd_issuer_fails_closed_for_subject_scope_key_and_generation() -> None:
    current = authority()
    opener = CapturingOpener([b'{"access_token":"token","expires_in":3600,"token_type":"Bearer"}'])
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        current,
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=lambda: current,
        opener=opener,
    )
    with pytest.raises(GoogleWorkspaceDwdError, match="subject"):
        issuer.credential("mallory@example.com", (GMAIL_READONLY_SCOPE,))
    with pytest.raises(GoogleWorkspaceDwdError, match="scope"):
        issuer.credential("alice@example.com", ("https://www.googleapis.com/auth/drive",))

    current = authority(authority_generation=2)
    with pytest.raises(GoogleWorkspaceDwdError, match="authority changed"):
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))


def test_dwd_issuer_rejects_mismatched_key_and_never_leaks_provider_body() -> None:
    wrong = json.loads(service_account_json(private_key_pem()).get_secret_value())
    wrong["client_email"] = "other@synthetic-project.iam.gserviceaccount.com"
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        authority(),
        key_loader=lambda _: SecretStr(json.dumps(wrong)),
        current_authority=authority,
        opener=CapturingOpener([]),
    )
    with pytest.raises(GoogleWorkspaceDwdError, match="service account"):
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))

    private_key = private_key_pem()
    body_marker = "provider-body-must-not-leak"
    error = HTTPError(
        "https://oauth2.googleapis.com/token",
        400,
        "bad",
        Message(),
        None,
    )
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        authority(),
        key_loader=lambda _: service_account_json(private_key),
        current_authority=authority,
        opener=CapturingOpener([error]),
    )
    with pytest.raises(GoogleWorkspaceDwdError) as caught:
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))
    assert body_marker not in str(caught.value)
    assert private_key not in str(caught.value)


def test_dwd_issuer_rejects_duplicate_token_response_fields() -> None:
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        authority(),
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=authority,
        opener=CapturingOpener(
            [b'{"access_token":"one","access_token":"two","expires_in":3600,"token_type":"Bearer"}']
        ),
    )
    with pytest.raises(GoogleWorkspaceDwdError, match="malformed"):
        issuer.credential("alice@example.com", (GMAIL_READONLY_SCOPE,))


def test_dwd_composition_binds_gmail_calendar_and_drive_to_selected_subject() -> None:
    token_responses = [
        b'{"access_token":"directory-token","expires_in":3600,"token_type":"Bearer"}',
        b'{"access_token":"gmail-token","expires_in":3600,"token_type":"Bearer"}',
        b'{"access_token":"calendar-token","expires_in":3600,"token_type":"Bearer"}',
        b'{"access_token":"drive-token","expires_in":3600,"token_type":"Bearer"}',
    ]
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        authority(),
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=authority,
        opener=CapturingOpener(token_responses),
    )
    gmail = GmailInstallationConfigV1(
        tenant_id=TenantId("tenant-atlas"),
        source_instance_id=SourceInstanceId("gmail:atlas"),
        connector_installation_id="gmail-atlas",
        installation_generation=1,
        enabled=True,
        credential_reference=EnvironmentSecretReferenceV1(variable_name="SYNTHETIC_GMAIL"),
        authorization_mode=GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        granted_scopes=(GMAIL_READONLY_SCOPE,),
        selected_mailboxes=(
            GmailMailboxV1(
                email_address="alice@example.com", owner_principal_id=PrincipalId("alice")
            ),
        ),
    )
    calendar = GoogleCalendarInstallationConfigV1(
        tenant_id=TenantId("tenant-atlas"),
        source_instance_id=SourceInstanceId("calendar:atlas"),
        connector_installation_id="calendar-atlas",
        installation_generation=1,
        enabled=True,
        credential_reference=EnvironmentSecretReferenceV1(variable_name="SYNTHETIC_CALENDAR"),
        authorization_mode=GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        granted_scopes=GOOGLE_CALENDAR_READONLY_SCOPES,
        selected_subjects=(
            GoogleCalendarSubjectV1(
                email_address="alice@example.com",
                owner_principal_id=PrincipalId("alice"),
                selected_calendars=(
                    GoogleCalendarSelectedCalendarV1(calendar_id="alice@example.com"),
                ),
            ),
        ),
    )
    drive_authority = GoogleDriveInstallationAuthorityV1(
        enabled=True,
        tenant_id=TenantId("tenant-atlas"),
        source_instance_id=SourceInstanceId("drive:atlas"),
        connector_installation_id="drive-atlas",
        installation_generation=1,
        provider_principal_id="permission-id-synthetic",
        selected_roots=(
            GoogleDriveTrustedRootV1(
                root_file_id="root_synthetic",
                display_name="Synthetic root",
                access_ceiling=AccessLabel(tenant_id=TenantId("tenant-atlas")),
            ),
        ),
    )
    drive = GoogleDriveProviderFreeConfigV1(
        authority=drive_authority,
        drive_base_url="https://www.googleapis.com",
        docs_base_url="https://docs.googleapis.com",
        sheets_base_url="https://sheets.googleapis.com",
        http_limits=SourceHttpLimitsV1(max_attempts=1),
    )

    assert isinstance(
        google_workspace_directory_dwd_client_v1(
            base_url="https://admin.googleapis.com",
            customer_id="C-synthetic",
            administrator_subject="alice@example.com",
            issuer=issuer,
        ),
        GoogleWorkspaceDirectoryClientV1,
    )
    assert isinstance(
        gmail_dwd_client_v1(gmail, "alice@example.com", issuer), GmailReadOnlyClientV1
    )
    assert isinstance(
        google_calendar_dwd_client_v1(calendar, "alice@example.com", issuer),
        GoogleCalendarReadOnlyClientV1,
    )
    assert isinstance(
        google_drive_dwd_client_v1(
            drive,
            "alice@example.com",
            issuer,
            current_authority=lambda: drive_authority,
        ),
        GoogleDriveProviderFreeClientV1,
    )

    with pytest.raises(GoogleWorkspaceDwdError, match="selected mailboxes"):
        gmail_dwd_client_v1(gmail, "bob@example.com", issuer)
    with pytest.raises(GoogleWorkspaceDwdError, match="selected subjects"):
        google_calendar_dwd_client_v1(calendar, "bob@example.com", issuer)


def test_dwd_composition_rejects_user_oauth_and_cross_tenant_installations() -> None:
    opener = CapturingOpener([])
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        authority(),
        key_loader=lambda _: service_account_json(private_key_pem()),
        current_authority=authority,
        opener=opener,
    )
    gmail = GmailInstallationConfigV1(
        tenant_id=TenantId("tenant-atlas"),
        source_instance_id=SourceInstanceId("gmail:atlas"),
        connector_installation_id="gmail-atlas",
        installation_generation=1,
        enabled=True,
        credential_reference=EnvironmentSecretReferenceV1(variable_name="SYNTHETIC_GMAIL"),
        authorization_mode=GmailAuthorizationModeV1.USER_OAUTH,
        granted_scopes=(GMAIL_READONLY_SCOPE,),
        selected_mailboxes=(
            GmailMailboxV1(
                email_address="alice@example.com", owner_principal_id=PrincipalId("alice")
            ),
        ),
    )
    with pytest.raises(GoogleWorkspaceDwdError, match="not configured for DWD"):
        gmail_dwd_client_v1(gmail, "alice@example.com", issuer)

    with pytest.raises(GoogleWorkspaceDwdError, match="disabled"):
        gmail_dwd_client_v1(
            gmail.model_copy(
                update={
                    "enabled": False,
                    "authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
                }
            ),
            "alice@example.com",
            issuer,
        )

    cross_tenant = gmail.model_copy(
        update={
            "tenant_id": TenantId("tenant-other"),
            "authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        }
    )
    with pytest.raises(GoogleWorkspaceDwdError, match="tenant differ"):
        gmail_dwd_client_v1(cross_tenant, "alice@example.com", issuer)
