from pathlib import Path

from pydantic import SecretStr

from fyralis.app.trial_onboarding import (
    TrialOnboardingSaveResultV1,
    TrialOnboardingSnapshotV1,
)
from fyralis.app.trial_onboarding_http import (
    TrialOnboardingWebApp,
    build_trial_onboarding_server,
)
from fyralis.connectors.notion import NotionDiscoveredPageV1, NotionDiscoveryResultV1
from fyralis.connectors.slack import (
    SlackDiscoveredConversationV1,
    SlackDiscoveryResultV1,
)


class FakeService:
    def __init__(self) -> None:
        self.begun: list[str] = []
        self.completed: list[tuple[str, str, str]] = []
        self.selected: tuple[frozenset[str], frozenset[str]] | None = None
        self._snapshot = TrialOnboardingSnapshotV1(
            slack=SlackDiscoveryResultV1(
                workspace_id="T-1",
                workspace_name="Acme <Trial>",
                authorizing_user_id="U-1",
                conversations=(
                    SlackDiscoveredConversationV1(
                        conversation_id="D-1",
                        display_name="DM with <Alice>",
                        kind="direct_message",
                        is_member=True,
                    ),
                ),
            ),
            notion=NotionDiscoveryResultV1(
                workspace_identity="N-1",
                workspace_name="Acme",
                pages=(
                    NotionDiscoveredPageV1(
                        page_id="page-1",
                        display_name="Plan & risks",
                        url="https://example.invalid/page",
                    ),
                ),
            ),
        )

    def begin(self, provider: str) -> str:
        self.begun.append(provider)
        return f"https://provider.invalid/authorize?provider={provider}"

    def complete(self, provider: str, *, state: str, code: str) -> TrialOnboardingSnapshotV1:
        self.completed.append((provider, state, code))
        return self._snapshot

    def deny(self, provider: str, *, state: str, error: str) -> None:
        raise AssertionError((provider, state, error))

    def snapshot(self) -> TrialOnboardingSnapshotV1:
        return self._snapshot

    def save_selection(
        self,
        *,
        slack_conversation_ids: frozenset[str],
        notion_page_ids: frozenset[str],
    ) -> TrialOnboardingSaveResultV1:
        self.selected = (slack_conversation_ids, notion_page_ids)
        return TrialOnboardingSaveResultV1(
            slack_configuration_path=Path("/tmp/trial/slack.json"),
            notion_configuration_path=Path("/tmp/trial/notion.json"),
        )


def test_operator_bootstrap_is_one_time_and_ui_escapes_provider_names() -> None:
    service = FakeService()
    app = TrialOnboardingWebApp(
        service,
        public_base_url="https://trial.example",
        operator_access_token=SecretStr("operator-secret"),
        session_token_factory=lambda: "session-secret",
    )

    health = app.handle("GET", "/healthz", {}, b"")
    assert health.status == 200
    assert health.body == b"ok\n"
    assert app.handle("GET", "/", {}, b"").status == 401

    bootstrap = app.handle("GET", "/?access=operator-secret", {}, b"")
    assert bootstrap.status == 303
    assert bootstrap.headers["Location"] == "/"
    assert "operator-secret" not in repr(bootstrap)
    cookie = bootstrap.headers["Set-Cookie"].split(";", 1)[0]
    assert "Secure" in bootstrap.headers["Set-Cookie"]
    assert app.handle("GET", "/?access=operator-secret", {}, b"").status == 401

    home = app.handle("GET", "/", {"Cookie": cookie}, b"")
    assert home.status == 200
    text = home.body.decode()
    assert "Acme &lt;Trial&gt;" in text
    assert "DM with &lt;Alice&gt;" in text
    assert "Plan &amp; risks" in text
    assert "operator-secret" not in text
    assert "session-secret" not in text
    assert '<html lang="en">' in text
    assert text.count("<main>") == text.count("</main>") == 1


def test_authenticated_start_callback_and_origin_checked_selection() -> None:
    service = FakeService()
    app = TrialOnboardingWebApp(
        service,
        public_base_url="https://trial.example",
        operator_access_token=SecretStr("operator-secret"),
        session_token_factory=lambda: "session-secret",
    )
    bootstrap = app.handle("GET", "/?access=operator-secret", {}, b"")
    cookie = bootstrap.headers["Set-Cookie"].split(";", 1)[0]
    auth_headers = {"Cookie": cookie}

    start = app.handle("GET", "/oauth/slack/start", auth_headers, b"")
    assert start.status == 303
    assert start.headers["Location"].startswith("https://provider.invalid/")
    callback = app.handle("GET", "/oauth/slack/callback?state=state&code=code", {}, b"")
    assert callback.status == 303
    assert service.completed == [("slack", "state", "code")]

    body = b"slack=D-1&notion=page-1"
    wrong_origin = app.handle(
        "POST",
        "/selection",
        {**auth_headers, "Origin": "https://evil.invalid"},
        body,
    )
    assert wrong_origin.status == 403
    saved = app.handle(
        "POST",
        "/selection",
        {
            **auth_headers,
            "Origin": "https://trial.example",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        body,
    )
    assert saved.status == 303
    assert service.selected == (frozenset({"D-1"}), frozenset({"page-1"}))


def test_onboarding_server_is_loopback_only() -> None:
    service = FakeService()
    app = TrialOnboardingWebApp(
        service,
        public_base_url="https://trial.example",
        operator_access_token=SecretStr("operator-secret"),
    )
    server = build_trial_onboarding_server(app, host="127.0.0.1", port=0)
    server.server_close()
    try:
        build_trial_onboarding_server(app, host="0.0.0.0", port=0)
    except ValueError as error:
        assert "loopback" in str(error)
    else:
        raise AssertionError("non-loopback bind was accepted")


def test_selection_correction_saved_receipt_revisit_and_idempotent_private_files(tmp_path):
    import json
    from types import SimpleNamespace

    from fyralis.app.trial_onboarding import TrialOnboardingConfigV1, TrialOnboardingService
    from fyralis.app.trial_onboarding_oauth import TrialOAuthSettingsV1
    from fyralis.connectors import EnvironmentSecretReferenceV1
    from fyralis.foundation import TenantId

    configuration = TrialOnboardingConfigV1(
        oauth=TrialOAuthSettingsV1(
            public_base_url="https://trial.example",
            slack_client_id="synthetic-client",
            slack_client_secret_reference=EnvironmentSecretReferenceV1(
                variable_name="TEST_UNUSED_SLACK_SECRET"
            ),
            notion_client_id="synthetic-client",
            notion_client_secret_reference=EnvironmentSecretReferenceV1(
                variable_name="TEST_UNUSED_NOTION_SECRET"
            ),
        ),
        tenant_id=TenantId("tenant-trial"),
        output_directory=tmp_path / "private",
        slack_oldest_timestamp="1.000000",
    )

    # The tested lifecycle starts after discovery. No OAuth, vault or provider is constructed.
    class ReviewedService(TrialOnboardingService):
        def save_selection(self, *, slack_conversation_ids, notion_page_ids):
            # Discovery alone grants no access: the fixture supplies explicit reviewed labels.
            return super().save_selection(
                slack_conversation_ids=slack_conversation_ids,
                notion_page_ids=notion_page_ids,
                slack_restricted_compartments={
                    key: frozenset({"trial-reviewed-slack"}) for key in slack_conversation_ids
                },
                notion_page_compartments={key: frozenset() for key in notion_page_ids},
            )

    service = ReviewedService(configuration, SimpleNamespace(), SimpleNamespace())
    discovered = FakeService().snapshot()
    service._slack, service._notion = discovered.slack, discovered.notion
    service._slack = service._slack.model_copy(
        update={
            "conversations": (
                *service._slack.conversations,
                SlackDiscoveredConversationV1(
                    conversation_id="D-2",
                    display_name="Other discovered conversation",
                    kind="direct_message",
                    is_member=True,
                ),
            )
        }
    )
    app = TrialOnboardingWebApp(
        service,
        public_base_url="https://trial.example",
        operator_access_token=SecretStr("synthetic-operator"),
        session_token_factory=lambda: "synthetic-session",
    )
    bootstrap = app.handle("GET", "/?access=synthetic-operator", {}, b"")
    auth = {"Cookie": bootstrap.headers["Set-Cookie"].split(";", 1)[0]}
    headers = {
        **auth,
        "Origin": "https://trial.example",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    assert (
        app.handle(
            "POST", "/selection", {**headers, "Origin": "https://evil.invalid"}, b"slack=D-1"
        ).status
        == 403
    )
    invalid = app.handle("POST", "/selection", headers, b"slack=unseen")
    assert invalid.status == 400
    assert b"Choose only resources listed" in invalid.body
    assert not configuration.output_directory.exists()
    body = b"slack=D-1&notion=page-1"
    saved = app.handle("POST", "/selection", headers, body)
    assert saved.status == 303
    paths = [
        configuration.output_directory / name
        for name in ("slack-installation.json", "notion-installation.json")
    ]
    before = {path: path.read_bytes() for path in paths}
    for raw in before.values():
        assert json.loads(raw)["enabled"] is False
    assert json.loads(before[paths[0]])["allowed_channel_ids"] == ["D-1"]
    assert json.loads(before[paths[1]])["allowed_page_ids"] == ["page-1"]
    for _ in range(2):
        receipt = app.handle("GET", "/", auth, b"")
        assert receipt.status == 200
        assert b"Disabled trial configurations saved" in receipt.body
        assert b"DM with &lt;Alice&gt;" in receipt.body
        assert b"Plan &amp; risks" in receipt.body
        assert b"slack-installation.json" in receipt.body
        assert b"notion-installation.json" in receipt.body
        assert b"This save has not run source capture, ingestion or activation" in receipt.body
        assert b"Stop this setup service" in receipt.body
        assert b"<form" not in receipt.body
        assert str(tmp_path).encode() not in receipt.body
    assert app.handle("POST", "/selection", headers, body).status == 303
    assert {path: path.read_bytes() for path in paths} == before
    conflict = app.handle("POST", "/selection", headers, b"slack=D-2&notion=page-1")
    assert conflict.status == 400
    assert b"already exists with different selections" in conflict.body
    assert b"DM with &lt;Alice&gt;" in conflict.body
    assert b"Other discovered conversation" not in conflict.body
    assert {path: path.read_bytes() for path in paths} == before
    empty = app.handle("POST", "/selection", headers, b"")
    assert empty.status == 400
    assert b"Disabled trial configurations saved" in empty.body
    assert {path: path.read_bytes() for path in paths} == before
    assert app.handle("POST", "/selection", headers, body).status == 303
    assert app.handle("GET", "/", {}, b"").status == 401


def test_native_partial_selection_corrects_to_private_disabled_configuration(tmp_path):
    import json
    import socket
    from http.client import HTTPConnection, HTTPResponse
    from threading import Thread
    from types import SimpleNamespace

    from fyralis.app.trial_onboarding import TrialOnboardingConfigV1, TrialOnboardingService
    from fyralis.app.trial_onboarding_oauth import TrialOAuthSettingsV1
    from fyralis.connectors import EnvironmentSecretReferenceV1
    from fyralis.foundation import TenantId

    configuration = TrialOnboardingConfigV1(
        oauth=TrialOAuthSettingsV1(
            public_base_url="https://trial.example",
            slack_client_id="synthetic-client",
            slack_client_secret_reference=EnvironmentSecretReferenceV1(
                variable_name="UNUSED_SLACK_SECRET"
            ),
            notion_client_id="synthetic-client",
            notion_client_secret_reference=EnvironmentSecretReferenceV1(
                variable_name="UNUSED_NOTION_SECRET"
            ),
        ),
        tenant_id=TenantId("tenant-trial"),
        output_directory=tmp_path / "private",
        slack_oldest_timestamp="1.000000",
    )
    service = TrialOnboardingService(configuration, SimpleNamespace(), SimpleNamespace())
    # Existing public-channel contract needs no private access-label assumption.
    service._slack = SlackDiscoveryResultV1(
        workspace_id="T-1",
        workspace_name="Trial",
        authorizing_user_id="U-1",
        conversations=(
            SlackDiscoveredConversationV1(
                conversation_id="C-1",
                display_name="Public trial",
                kind="public_channel",
                is_member=True,
            ),
        ),
    )
    app = TrialOnboardingWebApp(
        service,
        public_base_url="https://trial.example",
        operator_access_token=SecretStr("synthetic-operator"),
        session_token_factory=lambda: "synthetic-session",
    )
    body = b"slack=C-1"
    output = configuration.output_directory / "slack-installation.json"
    server = build_trial_onboarding_server(app)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with socket.create_connection(server.server_address, timeout=2) as incomplete_headers:
            incomplete_headers.sendall(
                b"GET /?access=synthetic-operator HTTP/1.0\r\nX-Case: original\r\n"
            )
            incomplete_headers.shutdown(socket.SHUT_WR)
            response = HTTPResponse(incomplete_headers)
            response.begin()
            assert response.status == 400
            feedback = response.read()
            assert (
                b"resend the complete request" in feedback and b"synthetic-operator" not in feedback
            )
        login = HTTPConnection(*server.server_address, timeout=2)
        try:
            login.request("GET", "/?access=synthetic-operator", headers={"X-Case": "original"})
            bootstrap = login.getresponse()
            assert bootstrap.status == 303
            cookie = bootstrap.getheader("Set-Cookie").split(";", 1)[0]
            bootstrap.read()
        finally:
            login.close()
        headers = {
            "Cookie": cookie,
            "Origin": "https://trial.example",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        with socket.create_connection(server.server_address, timeout=2) as partial:
            wire_headers = "".join(f"{key}: {value}\r\n" for key, value in headers.items())
            partial.sendall(
                f"POST /selection HTTP/1.0\r\nContent-Length: {len(body) + 3}\r\n{wire_headers}\r\n".encode()
                + body
            )
            partial.shutdown(socket.SHUT_WR)
            response = HTTPResponse(partial)
            response.begin()
            assert response.status == 400
            assert b"resend the complete request" in response.read()
        assert not output.exists()
        client = HTTPConnection(*server.server_address, timeout=2)
        try:
            client.request("POST", "/selection", body, {"Origin": headers["Origin"]})
            denied = client.getresponse()
            assert denied.status == 401
            denied.read()
            client.request(
                "POST", "/selection", body, {**headers, "Origin": "https://evil.invalid"}
            )
            denied = client.getresponse()
            assert denied.status == 403
            denied.read()
            assert not output.exists()
            client.request("POST", "/selection", body, headers)
            saved = client.getresponse()
            assert saved.status == 303
            saved.read()
            raw = output.read_bytes()
            value = json.loads(raw)
            assert value["enabled"] is False and value["allowed_channel_ids"] == ["C-1"]
            assert output.stat().st_mode & 0o777 == 0o600
            client.request("POST", "/selection", body, headers)
            replay = client.getresponse()
            assert replay.status == 303
            replay.read()
            assert output.read_bytes() == raw
            client.request("GET", "/", headers={"Cookie": headers["Cookie"]})
            receipt = client.getresponse()
            assert (
                receipt.status == 200 and b"Disabled trial configurations saved" in receipt.read()
            )
        finally:
            client.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
