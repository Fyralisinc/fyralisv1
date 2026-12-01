from __future__ import annotations

import unicodedata
from collections.abc import Callable
from typing import Annotated

from pydantic import Field, ValidationError, field_validator

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import Contract

_USER_FIELDS = (
    "kind,id,primaryEmail,name(givenName,familyName,fullName),isAdmin,suspended,archived,"
    "orgUnitPath,emails(address,primary)"
)
_GROUP_FIELDS = "kind,id,email,name,adminCreated"


class GoogleWorkspaceDirectoryError(Exception):
    """Safe Directory failure without credentials or provider content."""


def _email(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value).casefold()
    if (
        len(normalized) > 320
        or normalized.count("@") != 1
        or normalized.startswith("@")
        or normalized.endswith("@")
        or any(character.isspace() or ord(character) < 32 for character in normalized)
    ):
        raise ValueError("Directory email is malformed")
    return normalized


class GoogleWorkspaceDirectoryUserV1(Contract):
    provider_user_id: Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]
    primary_email: Annotated[str, Field(min_length=3, max_length=320)]
    full_name: Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
    is_admin: bool
    suspended: bool
    archived: bool
    org_unit_path: Annotated[str, Field(min_length=1, max_length=1024)]

    @field_validator("primary_email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _email(value)


class GoogleWorkspaceDirectoryInventoryV1(Contract):
    users: tuple[GoogleWorkspaceDirectoryUserV1, ...]
    page_count: Annotated[int, Field(ge=1, le=100_000)]


class GoogleWorkspaceDirectoryGroupV1(Contract):
    provider_group_id: Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]
    primary_email: Annotated[str, Field(min_length=3, max_length=320)]
    display_name: Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
    admin_created: bool

    @field_validator("primary_email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _email(value)


class GoogleWorkspaceDirectoryGroupInventoryV1(Contract):
    groups: tuple[GoogleWorkspaceDirectoryGroupV1, ...]
    page_count: Annotated[int, Field(ge=1, le=100_000)]


class GoogleWorkspaceDirectoryClientV1:
    def __init__(
        self,
        *,
        base_url: str,
        credential: SourceRuntimeCredentialV1,
        customer_id: str,
        expected_domain: str,
        max_pages: int,
        page_size: int,
        http_limits: SourceHttpLimitsV1,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    ) -> None:
        if not customer_id or len(customer_id) > 256 or any(c.isspace() for c in customer_id):
            raise ValueError("Directory customer ID is malformed")
        domain = unicodedata.normalize("NFC", expected_domain).casefold().strip(".")
        if "." not in domain or not domain.isascii():
            raise ValueError("Directory domain is malformed")
        if not 1 <= max_pages <= 100_000 or not 1 <= page_size <= 500:
            raise ValueError("Directory discovery bounds are invalid")
        self._customer_id = customer_id
        self._expected_domain = domain
        self._max_pages = max_pages
        self._page_size = page_size
        self._http = SourceHttpClient(
            base_url=base_url,
            credential=credential,
            credential_refresh=credential_refresh,
            limits=http_limits,
            request_budget=2 * max_pages,
        )

    def __repr__(self) -> str:
        return (
            "GoogleWorkspaceDirectoryClientV1("
            f"customer_id={self._customer_id!r}, credential=**********)"
        )

    def discover_users(self) -> GoogleWorkspaceDirectoryInventoryV1:
        users: list[GoogleWorkspaceDirectoryUserV1] = []
        identifiers: set[str] = set()
        emails: set[str] = set()
        page_token: str | None = None
        seen_tokens: set[str] = set()
        page_count = 0
        while True:
            if page_count >= self._max_pages:
                raise GoogleWorkspaceDirectoryError("Directory discovery page bound exceeded")
            query: dict[str, str | int] = {
                "customer": self._customer_id,
                "maxResults": self._page_size,
                "orderBy": "email",
                "projection": "basic",
                "showDeleted": "false",
                "fields": f"kind,nextPageToken,users({_USER_FIELDS})",
            }
            if page_token is not None:
                query["pageToken"] = page_token
            try:
                response = self._http.get("/admin/directory/v1/users", query=query)
                items, next_token = self._page(response.payload)
            except (SourceHttpError, SourceMalformedResponse) as error:
                raise GoogleWorkspaceDirectoryError("Directory user discovery failed") from error
            page_count += 1
            for item in items:
                if item.provider_user_id in identifiers or item.primary_email in emails:
                    raise GoogleWorkspaceDirectoryError(
                        "Directory returned duplicate user identity"
                    )
                identifiers.add(item.provider_user_id)
                emails.add(item.primary_email)
                users.append(item)
            if next_token is None:
                break
            if next_token in seen_tokens:
                raise GoogleWorkspaceDirectoryError("Directory pagination cycle detected")
            seen_tokens.add(next_token)
            page_token = next_token
        return GoogleWorkspaceDirectoryInventoryV1(
            users=tuple(sorted(users, key=lambda item: item.primary_email)),
            page_count=page_count,
        )

    def discover_groups(self) -> GoogleWorkspaceDirectoryGroupInventoryV1:
        groups: list[GoogleWorkspaceDirectoryGroupV1] = []
        identifiers: set[str] = set()
        emails: set[str] = set()
        page_token: str | None = None
        seen_tokens: set[str] = set()
        page_count = 0
        while True:
            if page_count >= self._max_pages:
                raise GoogleWorkspaceDirectoryError("Directory group discovery page bound exceeded")
            query: dict[str, str | int] = {
                "customer": self._customer_id,
                "maxResults": min(self._page_size, 200),
                "orderBy": "email",
                "fields": f"kind,nextPageToken,groups({_GROUP_FIELDS})",
            }
            if page_token is not None:
                query["pageToken"] = page_token
            try:
                response = self._http.get("/admin/directory/v1/groups", query=query)
                items, next_token = self._group_page(response.payload)
            except (SourceHttpError, SourceMalformedResponse) as error:
                raise GoogleWorkspaceDirectoryError("Directory group discovery failed") from error
            page_count += 1
            for item in items:
                if item.provider_group_id in identifiers or item.primary_email in emails:
                    raise GoogleWorkspaceDirectoryError(
                        "Directory returned duplicate group identity"
                    )
                identifiers.add(item.provider_group_id)
                emails.add(item.primary_email)
                groups.append(item)
            if next_token is None:
                break
            if next_token in seen_tokens:
                raise GoogleWorkspaceDirectoryError("Directory group pagination cycle detected")
            seen_tokens.add(next_token)
            page_token = next_token
        return GoogleWorkspaceDirectoryGroupInventoryV1(
            groups=tuple(sorted(groups, key=lambda item: item.primary_email)),
            page_count=page_count,
        )

    def _group_page(
        self, payload: dict[str, object]
    ) -> tuple[tuple[GoogleWorkspaceDirectoryGroupV1, ...], str | None]:
        if (
            "kind" not in payload
            or not set(payload) <= {"kind", "etag", "groups", "nextPageToken"}
            or payload.get("kind") != "admin#directory#groups"
            or ("groups" in payload and type(payload.get("groups")) is not list)
        ):
            raise GoogleWorkspaceDirectoryError("Directory returned malformed group page")
        next_token = payload.get("nextPageToken")
        if next_token is not None and (
            type(next_token) is not str or not next_token or len(next_token) > 4096
        ):
            raise GoogleWorkspaceDirectoryError("Directory returned malformed group page token")
        raw_groups = payload.get("groups", [])
        assert isinstance(raw_groups, list)
        if len(raw_groups) > min(self._page_size, 200):
            raise GoogleWorkspaceDirectoryError("Directory group page exceeded configured size")
        return tuple(self._group(item) for item in raw_groups), next_token

    def _group(self, raw: object) -> GoogleWorkspaceDirectoryGroupV1:
        required = {"kind", "id", "email", "name", "adminCreated"}
        if (
            type(raw) is not dict
            or set(raw) != required
            or raw.get("kind") != "admin#directory#group"
        ):
            raise GoogleWorkspaceDirectoryError("Directory returned malformed group fields")
        email = raw.get("email")
        if type(email) is not str:
            raise GoogleWorkspaceDirectoryError("Directory returned malformed group email")
        normalized_email = _email(email)
        if normalized_email.rsplit("@", 1)[1] != self._expected_domain:
            raise GoogleWorkspaceDirectoryError("Directory group is outside configured domain")
        try:
            return GoogleWorkspaceDirectoryGroupV1(
                provider_group_id=raw["id"],
                primary_email=normalized_email,
                display_name=raw["name"],
                admin_created=raw["adminCreated"],
            )
        except (ValidationError, ValueError, TypeError) as error:
            raise GoogleWorkspaceDirectoryError("Directory returned malformed group") from error

    def _page(
        self, payload: dict[str, object]
    ) -> tuple[tuple[GoogleWorkspaceDirectoryUserV1, ...], str | None]:
        if (
            not {"kind", "users"} <= set(payload)
            or not set(payload) <= {"kind", "etag", "users", "nextPageToken"}
            or payload.get("kind") != "admin#directory#users"
            or type(payload.get("users")) is not list
        ):
            raise GoogleWorkspaceDirectoryError("Directory returned malformed user page")
        next_token = payload.get("nextPageToken")
        if next_token is not None and (
            type(next_token) is not str or not next_token or len(next_token) > 4096
        ):
            raise GoogleWorkspaceDirectoryError("Directory returned malformed page token")
        raw_users = payload["users"]
        assert isinstance(raw_users, list)
        if len(raw_users) > self._page_size:
            raise GoogleWorkspaceDirectoryError("Directory page exceeded configured page size")
        return tuple(self._user(item) for item in raw_users), next_token

    def _user(self, raw: object) -> GoogleWorkspaceDirectoryUserV1:
        required = {
            "kind",
            "id",
            "primaryEmail",
            "name",
            "isAdmin",
            "suspended",
            "archived",
            "orgUnitPath",
            "emails",
        }
        if (
            type(raw) is not dict
            or set(raw) != required
            or raw.get("kind") != "admin#directory#user"
        ):
            raise GoogleWorkspaceDirectoryError("Directory returned malformed user fields")
        name = raw.get("name")
        emails = raw.get("emails")
        if (
            type(name) is not dict
            or set(name) != {"givenName", "familyName", "fullName"}
            or type(emails) is not list
            or not emails
        ):
            raise GoogleWorkspaceDirectoryError("Directory returned malformed user identity")
        primary = raw.get("primaryEmail")
        if type(primary) is not str:
            raise GoogleWorkspaceDirectoryError("Directory returned malformed primary email")
        normalized_primary = _email(primary)
        primary_rows = [
            item
            for item in emails
            if type(item) is dict
            and set(item) == {"address", "primary"}
            and item.get("primary") is True
        ]
        primary_address = primary_rows[0].get("address") if len(primary_rows) == 1 else None
        if type(primary_address) is not str or _email(primary_address) != normalized_primary:
            raise GoogleWorkspaceDirectoryError("Directory primary email assertion is invalid")
        if normalized_primary.rsplit("@", 1)[1] != self._expected_domain:
            raise GoogleWorkspaceDirectoryError("Directory user is outside configured domain")
        try:
            return GoogleWorkspaceDirectoryUserV1(
                provider_user_id=raw["id"],
                primary_email=normalized_primary,
                full_name=name["fullName"],
                is_admin=raw["isAdmin"],
                suspended=raw["suspended"],
                archived=raw["archived"],
                org_unit_path=raw["orgUnitPath"],
            )
        except (ValidationError, ValueError, TypeError) as error:
            raise GoogleWorkspaceDirectoryError("Directory returned malformed user") from error
