from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import SecretStr

from fyralis.connectors.google_workspace import (
    GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
    GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
    GoogleWorkspaceDirectoryClientV1,
    GoogleWorkspaceDirectoryError,
)
from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1


@contextmanager
def directory_server(responses: list[dict[str, object]]) -> Iterator[tuple[str, list[str]]]:
    requests: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            requests.append(self.path)
            body = json.dumps(responses.pop(0), separators=(",", ":")).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def user(identifier: str, email: str, *, suspended: bool = False) -> dict[str, object]:
    return {
        "kind": "admin#directory#user",
        "id": identifier,
        "primaryEmail": email,
        "name": {"givenName": "Test", "familyName": "User", "fullName": "Test User"},
        "isAdmin": False,
        "suspended": suspended,
        "archived": False,
        "orgUnitPath": "/",
        "emails": [{"address": email, "primary": True}],
    }


def group(identifier: str, email: str) -> dict[str, object]:
    return {
        "kind": "admin#directory#group",
        "id": identifier,
        "email": email,
        "name": "Test Group",
        "adminCreated": True,
    }


def client(base_url: str, *, max_pages: int = 5) -> GoogleWorkspaceDirectoryClientV1:
    return GoogleWorkspaceDirectoryClientV1(
        base_url=base_url,
        credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
        customer_id="C-synthetic",
        expected_domain="example.com",
        max_pages=max_pages,
        page_size=1,
        http_limits=SourceHttpLimitsV1(max_attempts=1),
    )


def test_directory_discovers_paginated_source_grounded_users() -> None:
    responses = [
        {
            "kind": "admin#directory#users",
            "users": [user("user-1", "alice@example.com")],
            "nextPageToken": "page-two",
        },
        {
            "kind": "admin#directory#users",
            "users": [user("user-2", "bob@example.com", suspended=True)],
        },
    ]
    with directory_server(responses) as (base_url, requests):
        result = client(base_url).discover_users()

    assert [item.primary_email for item in result.users] == [
        "alice@example.com",
        "bob@example.com",
    ]
    assert result.users[1].suspended is True
    assert result.page_count == 2
    assert requests[0].startswith("/admin/directory/v1/users?customer=C-synthetic&maxResults=1&")
    assert "pageToken=page-two" in requests[1]
    assert "projection=basic" in requests[0]
    assert "fields=" in requests[0]


def test_directory_rejects_unknown_fields_cross_domain_and_duplicate_identity() -> None:
    cases = [
        {
            "kind": "admin#directory#users",
            "users": [{**user("user-1", "alice@example.com"), "unknown": True}],
        },
        {
            "kind": "admin#directory#users",
            "users": [user("user-1", "alice@outside.example")],
        },
        {
            "kind": "admin#directory#users",
            "users": [
                user("user-1", "alice@example.com"),
                user("user-1", "bob@example.com"),
            ],
        },
        {
            "kind": "admin#directory#users",
            "users": [
                {
                    **user("user-1", "alice@example.com"),
                    "emails": [{"address": None, "primary": True}],
                }
            ],
        },
    ]
    for response in cases:
        with (
            directory_server([response]) as (base_url, _),
            pytest.raises(GoogleWorkspaceDirectoryError),
        ):
            client(base_url).discover_users()


def test_directory_rejects_pagination_cycles_and_page_bound() -> None:
    cycle = {
        "kind": "admin#directory#users",
        "users": [user("user-1", "alice@example.com")],
        "nextPageToken": "again",
    }
    second_cycle = {
        **cycle,
        "users": [user("user-2", "bob@example.com")],
    }
    with (
        directory_server([cycle, second_cycle]) as (base_url, _),
        pytest.raises(GoogleWorkspaceDirectoryError, match="pagination"),
    ):
        client(base_url).discover_users()

    with (
        directory_server([cycle]) as (base_url, _),
        pytest.raises(GoogleWorkspaceDirectoryError, match="page bound"),
    ):
        client(base_url, max_pages=1).discover_users()


def test_directory_discovers_paginated_company_groups() -> None:
    responses = [
        {
            "kind": "admin#directory#groups",
            "groups": [group("group-1", "engineering@example.com")],
            "nextPageToken": "page-two",
        },
        {
            "kind": "admin#directory#groups",
            "groups": [group("group-2", "sales@example.com")],
        },
    ]
    with directory_server(responses) as (base_url, requests):
        result = client(base_url).discover_groups()

    assert [item.primary_email for item in result.groups] == [
        "engineering@example.com",
        "sales@example.com",
    ]
    assert result.page_count == 2
    assert requests[0].startswith("/admin/directory/v1/groups?customer=C-synthetic&")
    assert "pageToken=page-two" in requests[1]


def test_directory_rejects_duplicate_and_cross_domain_groups() -> None:
    cases = [
        {
            "kind": "admin#directory#groups",
            "groups": [
                group("group-1", "engineering@example.com"),
                group("group-1", "sales@example.com"),
            ],
        },
        {
            "kind": "admin#directory#groups",
            "groups": [group("group-1", "engineering@outside.example")],
        },
    ]
    for response in cases:
        with (
            directory_server([response]) as (base_url, _),
            pytest.raises(GoogleWorkspaceDirectoryError),
        ):
            client(base_url).discover_groups()


def test_directory_scope_is_the_exact_admin_readonly_scope() -> None:
    assert GOOGLE_DIRECTORY_USER_READONLY_SCOPE == (
        "https://www.googleapis.com/auth/admin.directory.user.readonly"
    )
    assert GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE == (
        "https://www.googleapis.com/auth/admin.directory.group.readonly"
    )
