from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import urlencode

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
from fyralis.app.source_onboarding_discord import DiscordSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_discord_http import DiscordSourceOnboardingHttpApp
from fyralis.app.source_onboarding_github import GitHubSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_github_http import GitHubSourceOnboardingHttpApp
from fyralis.app.source_onboarding_signal import SignalSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_signal_http import SignalSourceOnboardingHttpApp
from fyralis.connectors.github import GitHubInstallationAuthorityV1
from tests.app.test_source_onboarding_github_discord_signal import (
    _discord_authority,
    _discord_identity,
    _discord_inventory,
    _github_authority,
    _github_inventory,
    _signal_authority,
    _signal_inventory,
)

ORIGIN = "https://fyralis.example"
HEADERS = {"content-type": "application/x-www-form-urlencoded", "origin": ORIGIN}


def _lifecycle(name: str) -> SourceConnectionLifecycleV1:
    return SourceConnectionLifecycleV1(
        connector_installation_id=name, installation_generation=4, canary_item_limit=3
    )


def _post(app, path: str, values: Mapping[str, object] | None = None) -> int:
    body = urlencode(
        {"csrf_token": "csrf-token", "generation": "4"} | dict(values or {}), doseq=True
    ).encode()
    return app.handle("POST", path, HEADERS, body, csrf_token="csrf-token").status


def test_github_mounted_forms_reach_separate_reviewed_activation() -> None:
    stored = {}
    uninstalled: list[GitHubInstallationAuthorityV1] = []
    retired: list[bool] = []
    bridge = GitHubSourceOnboardingBridgeV1(
        lifecycle=_lifecycle("github-atlas"),
        authority_template=_github_authority(),
        verify_installation=_github_inventory,
        run_bounded_canary=lambda authority, limit: 1,
        persist_authority=lambda value: stored.__setitem__(value.enabled, value),
        load_authority=stored.__getitem__,
        uninstall_installation=uninstalled.append,
        retire_credentials=lambda: retired.append(True),
    )
    app = GitHubSourceOnboardingHttpApp(bridge, installation_generation=4, origin=ORIGIN)
    assert _post(app, "/connect") == 303
    page = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
    assert b"atlas/repo-101" in page.body and b"private-key" not in page.body
    assert _post(app, "/selection", {"repository_id": ["101"]}) == 303
    assert _post(app, "/canary") == 303
    assert _post(app, "/ready") == 303
    assert _post(app, "/activate") == 303
    assert stored[True].allowed_repository_ids == (101,)
    connected = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
    assert b"official GitHub API" in connected.body
    assert _post(app, "/disconnect") == 303
    assert uninstalled == [stored[True]]
    assert retired == [True]


def test_discord_mounted_forms_reach_separate_reviewed_activation() -> None:
    stored = {}
    bridge = DiscordSourceOnboardingBridgeV1(
        lifecycle=_lifecycle("discord-atlas"),
        authority_template=_discord_authority(),
        discover_bot=_discord_identity,
        verify_installation=_discord_inventory,
        run_bounded_canary=lambda authority, selected, limit: 1,
        persist_authority=lambda value: stored.__setitem__(value.enabled, value),
        load_authority=stored.__getitem__,
    )
    app = DiscordSourceOnboardingHttpApp(bridge, installation_generation=4, origin=ORIGIN)
    assert _post(app, "/connect") == 303
    server_page = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
    assert b"Atlas Guild" in server_page.body
    assert _post(app, "/guild", {"guild_id": "100000000000000003"}) == 303
    page = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
    assert b"engineering" in page.body and b"DISCORD_BOT_TOKEN" not in page.body
    assert _post(app, "/selection", {"channel_id": ["200000000000000001"]}) == 303
    assert _post(app, "/canary") == 303
    assert _post(app, "/ready") == 303
    assert _post(app, "/activate") == 303
    assert stored[True].excluded_channel_ids == ("200000000000000002",)


def test_signal_mounted_forms_keep_link_secret_process_local_and_activate_scope() -> None:
    stored = {}
    bridge = SignalSourceOnboardingBridgeV1(
        lifecycle=_lifecycle("signal-atlas"),
        authority_template=_signal_authority(),
        start_link=lambda: SecretStr("sgnl://linkdevice?uuid=synthetic"),
        complete_link=_signal_inventory,
        run_bounded_canary=lambda configuration, limit: 1,
        persist_configuration=lambda value: stored.__setitem__(value.authority.enabled, value),
        load_configuration=stored.__getitem__,
    )
    app = SignalSourceOnboardingHttpApp(bridge, installation_generation=4, origin=ORIGIN)
    assert _post(app, "/link") == 303
    pending = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
    assert b"sgnl://linkdevice" in pending.body
    assert _post(app, "/refresh") == 303
    selected = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
    assert b"Atlas Engineering" in selected.body and b"sgnl://" not in selected.body
    assert _post(app, "/selection", {"conversation_id": ["group:alpha"]}) == 303
    assert _post(app, "/canary") == 303
    assert _post(app, "/ready") == 303
    assert _post(app, "/activate") == 303
    assert stored[True].selected_conversation_ids == ("group:alpha",)


def test_all_three_source_apps_reject_bad_origin_csrf_and_stale_generation() -> None:
    github = GitHubSourceOnboardingHttpApp(
        GitHubSourceOnboardingBridgeV1(
            lifecycle=_lifecycle("github-atlas"),
            authority_template=_github_authority(),
            verify_installation=_github_inventory,
            run_bounded_canary=lambda authority, limit: 0,
            persist_authority=lambda value: None,
        ),
        installation_generation=4,
        origin=ORIGIN,
    )
    body = urlencode({"csrf_token": "wrong", "generation": "4"}).encode()
    assert github.handle("POST", "/connect", HEADERS, body, csrf_token="csrf-token").status == 403
    assert (
        github.handle(
            "POST",
            "/connect",
            {**HEADERS, "origin": "https://evil.invalid"},
            body,
            csrf_token="csrf-token",
        ).status
        == 403
    )
    assert _post(github, "/connect", {"generation": "5"}) == 400
