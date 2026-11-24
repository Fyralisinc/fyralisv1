from __future__ import annotations

from urllib.parse import urlencode

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_google_gmail_http import GoogleGmailSourceOnboardingHttpApp


class Bridge:
    def __init__(self) -> None:
        self.lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id="gmail-atlas",
            installation_generation=7,
            canary_item_limit=2,
        )
        self.available_mailboxes = ("alice@example.com", "unsafe<mail@example.com")
        self.calls: list[tuple[str, object]] = []

    def connect(self, *, installation_generation: int) -> tuple[str, ...]:
        self.calls.append(("connect", installation_generation))
        self.lifecycle.record_authorization_ready(
            installation_generation=installation_generation,
            secret_reference=SourceSecretReferenceV1(secret_id="vault://google/key"),
        )
        self.lifecycle.record_authority_verified(
            installation_generation=installation_generation,
            authority_reference="google-dwd:authority",
        )
        return self.available_mailboxes

    def select_mailboxes(
        self,
        *,
        installation_generation: int,
        mailbox_addresses: tuple[str, ...],
    ) -> tuple[str, ...]:
        self.calls.append(("select", mailbox_addresses))
        self.lifecycle.record_scope_selected(
            installation_generation=installation_generation,
            scope_ids=mailbox_addresses,
        )
        return mailbox_addresses

    def run_canary(self, *, installation_generation: int) -> int:
        self.calls.append(("canary", installation_generation))
        self.lifecycle.record_bounded_canary_passed(
            installation_generation=installation_generation,
            item_count=2,
        )
        return 2

    def mark_ready(self, *, installation_generation: int) -> None:
        self.calls.append(("ready", installation_generation))
        self.lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> None:
        self.calls.append(("activate", installation_generation))
        self.lifecycle.activate(installation_generation=installation_generation)


def _post(
    app: GoogleGmailSourceOnboardingHttpApp,
    action: str,
    fields: dict[str, str | tuple[str, ...]] | None = None,
):
    values: list[tuple[str, str]] = [("csrf_token", "csrf"), ("generation", "7")]
    for name, value in (fields or {}).items():
        if isinstance(value, tuple):
            values.extend((name, item) for item in value)
        else:
            values.append((name, value))
    return app.handle(
        "POST",
        f"/{action}",
        {"content-type": "application/x-www-form-urlencoded", "origin": "https://fyralis.example"},
        urlencode(values).encode(),
        csrf_token="csrf",
    )


def test_google_gmail_forms_drive_explicit_disabled_lifecycle() -> None:
    bridge = Bridge()
    app = GoogleGmailSourceOnboardingHttpApp(
        bridge,  # type: ignore[arg-type]
        installation_generation=7,
        origin="https://fyralis.example",
    )
    assert b"without enabling ingestion" in app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert _post(app, "connect").status == 303
    selection = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Select Gmail mailboxes" in selection.body
    assert b"unsafe&lt;mail@example.com" in selection.body
    assert b"unsafe<mail@example.com" not in selection.body
    assert _post(app, "selection", {"mailbox": ("alice@example.com",)}).status == 303
    assert _post(app, "canary").status == 303
    assert b"2 message reference" in app.handle("GET", "/", {}, b"", csrf_token="csrf").body
    assert _post(app, "ready").status == 303
    assert _post(app, "activate").status == 303
    active = app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Gmail connected" in active.body
    assert b"Calendar and Drive" in active.body
    assert [name for name, _ in bridge.calls] == [
        "connect",
        "select",
        "canary",
        "ready",
        "activate",
    ]


def test_google_gmail_forms_reject_origin_csrf_generation_and_empty_scope() -> None:
    bridge = Bridge()
    app = GoogleGmailSourceOnboardingHttpApp(
        bridge,  # type: ignore[arg-type]
        installation_generation=7,
        origin="https://fyralis.example",
    )
    assert (
        app.handle(
            "POST",
            "/connect",
            {
                "content-type": "application/x-www-form-urlencoded",
                "origin": "https://wrong.example",
            },
            b"csrf_token=csrf&generation=7",
            csrf_token="csrf",
        ).status
        == 403
    )
    assert (
        app.handle(
            "POST",
            "/connect",
            {
                "content-type": "application/x-www-form-urlencoded",
                "origin": "https://fyralis.example",
            },
            b"csrf_token=wrong&generation=7",
            csrf_token="csrf",
        ).status
        == 403
    )
    assert (
        app.handle(
            "POST",
            "/connect",
            {
                "content-type": "application/x-www-form-urlencoded",
                "origin": "https://fyralis.example",
            },
            b"csrf_token=csrf&generation=8",
            csrf_token="csrf",
        ).status
        == 400
    )
    assert _post(app, "connect").status == 303
    assert _post(app, "selection", {"mailbox": ""}).status == 400
    assert bridge.lifecycle.snapshot.selected_scope_ids == ()
