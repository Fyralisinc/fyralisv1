from pathlib import Path

import pytest

from tests.app import test_source_onboarding_telegram_http as fixture


@pytest.mark.parametrize("managed", [False, True])
def test_history_scope_bound_is_reviewed_only_for_managed_setup(
    tmp_path: Path, monkeypatch, managed: bool
) -> None:  # type: ignore[no-untyped-def]
    original = fixture.TelegramSourceOnboardingHttpApp

    def app(*args, **kwargs):  # type: ignore[no-untyped-def]
        if managed:
            kwargs["max_history_items_per_chat"] = 1000
        return original(*args, **kwargs)

    monkeypatch.setattr(fixture, "TelegramSourceOnboardingHttpApp", app)
    application, bridge, activated = fixture._application(tmp_path)
    cookie = fixture._login(application)
    assert fixture._post(application, cookie, "/refresh") == 303

    def reviewed_bound() -> None:
        response = application.handle("GET", "/sources/telegram/setup", {"Cookie": cookie}, b"")
        assert response.status == 200
        assert (b"latest 1,000 messages per selected chat" in response.body) == managed
        assert (b"does not extend into older history" in response.body) == managed

    reviewed_bound()
    assert (
        fixture._post(
            application,
            cookie,
            "/selection",
            {
                "dialog_id": [item.chat_id for item in bridge.snapshot.selected_dialogs],
                "audience_principal_id": "principal:telegram-reader",
                "telegram_terms_acknowledged": "yes",
            },
        )
        == 303
    )
    reviewed_bound()
    for action in ("/canary", "/ready"):
        assert fixture._post(application, cookie, action) == 303
        reviewed_bound()
    assert fixture._post(application, cookie, "/activate") == 303
    assert len(activated) == 1 and activated[0].enabled
