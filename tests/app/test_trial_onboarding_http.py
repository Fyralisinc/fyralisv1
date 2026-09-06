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
