"""Discord bot setup flow mounted behind the authenticated Sources hub."""

from __future__ import annotations

import html
import secrets
from collections.abc import Callable, Mapping
from urllib.parse import parse_qs, urlencode

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionStateV1,
)
from fyralis.app.source_credential_versions import SourceCredentialVersionError
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import (
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_discord import DiscordSourceOnboardingBridgeV1

_FORM = "application/x-www-form-urlencoded"
_DISCORD_READ_ONLY_PERMISSIONS = 1024 | 65536  # View Channels | Read Message History


def discord_bot_install_url_v1(*, application_id: str, guild_id: str | None = None) -> str:
    """Generate the exact least-privilege customer-owned bot installation URL."""

    if (
        not application_id.isascii()
        or not application_id.isdigit()
        or application_id.startswith("0")
        or len(application_id) > 20
    ):
        raise ValueError("Discord application ID is invalid")
    if guild_id is not None and (
        not guild_id.isascii()
        or not guild_id.isdigit()
        or guild_id.startswith("0")
        or len(guild_id) > 20
    ):
        raise ValueError("Discord guild ID is invalid")
    return "https://discord.com/oauth2/authorize?" + urlencode(
        {
            "client_id": application_id,
            **({"disable_guild_select": "true", "guild_id": guild_id} if guild_id else {}),
            "permissions": str(_DISCORD_READ_ONLY_PERMISSIONS),
            "scope": "bot",
        }
    )


class DiscordSourceOnboardingHttpApp:
    def __init__(
        self,
        bridge: DiscordSourceOnboardingBridgeV1,
        *,
        installation_generation: int,
        origin: str | None = None,
        credential_entry: SourceOnboardingCredentialEntryV1 | None = None,
        application_id: str | None = None,
        guild_id: str | None = None,
        validate_current: Callable[[], None] | None = None,
        reconnect: Callable[[], None] | None = None,
    ) -> None:
        self._bridge = bridge
        self._validate_current = validate_current
        self._reconnect = reconnect
        self._generation = installation_generation
        self._origin = origin.rstrip("/") if origin is not None else None
        self._credential_entry = credential_entry
        # Deployment placeholders are not provider-derived installation authority.
        # Keep constructor inputs for callers; links are rendered only after verification.
        del application_id, guild_id

    @staticmethod
    def allows_unauthenticated(method: str, path: str) -> bool:
        del method, path
        return False

    def handle(
        self, method: str, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        if self._validate_current is not None:
            try:
                self._validate_current()
            except (ValueError, TrialOnboardingError, SourceConnectionGenerationError):
                return self._text(400, "Discord generation is stale; return to current setup.\n")
        if method.upper() == "GET" and path == "/":
            return self._html(200, self._page(csrf_token))
        if method.upper() != "POST":
            return self._text(404, "source setup route not found\n")
        if self._origin is not None and headers.get("origin") != self._origin:
            return self._text(403, "request origin rejected\n")
        if headers.get("content-type", "").partition(";")[0].strip().lower() != _FORM:
            return self._text(415, "form content type required\n")
        try:
            form = self._form(body)
            if not secrets.compare_digest(self._one(form, "csrf_token"), csrf_token):
                return self._text(403, "csrf token required\n")
            if int(self._one(form, "generation")) != self._generation:
                raise ValueError("stale generation")
            if path == "/install-link":
                self._fields(
                    form,
                    {"csrf_token", "generation", "application_id"}
                    | ({"guild_id"} if "guild_id" in form else set()),
                )
                if self._bridge.lifecycle.snapshot.state not in {
                    SourceConnectionStateV1.SETUP,
                    SourceConnectionStateV1.AUTHORIZATION_READY,
                }:
                    raise ValueError("installation preparation is no longer available")
                url = discord_bot_install_url_v1(
                    application_id=self._one(form, "application_id"),
                    guild_id=self._one(form, "guild_id") if "guild_id" in form else None,
                )
                return self._html(
                    200,
                    self._document(
                        "<h1>Install your Discord bot</h1><p>These entered IDs are not verified. "
                        "Check the application and server in Discord before approving "
                        "installation. "
                        "This link requests only View Channels and Read Message History.</p>"
                        f'<p><a href="{html.escape(url, quote=True)}" target="_blank" '
                        'rel="noopener noreferrer">Install in the chosen server</a></p>'
                        '<p><a href="/sources/discord/setup">Return to setup and verify the bot '
                        "token</a>. Creating this link has not saved credentials, "
                        "selected channels "
                        "or activated ingestion.</p>"
                    ),
                )
            self._apply(path, form)
        except (SourceCredentialProjectionPendingError, SourceCredentialVersionError):
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "The saved bot token is waiting for its mounted projection. Wait for it to "
                        "reach this deployment, then resubmit the same token to verify. "
                        "No provider "
                        "read or source activation has started."
                    ),
                ),
            )
        except (
            SourceCredentialCustodyError,
            SourceConnectionGenerationError,
            TrialOnboardingError,
            TypeError,
            ValueError,
            PermissionError,
        ):
            return self._html(
                400,
                self._page(
                    csrf_token,
                    failure=(
                        "Canary could not verify a readable selected-channel message. Check View "
                        "Channel, Read Message History and Message Content access for this bot; "
                        "confirm an existing text message is readable in the selected channel, "
                        "then retry the canary."
                        if path == "/canary"
                        else (
                            "Use the bot token for the reviewed Discord application and confirm "
                            "the same bot remains installed in the reviewed server, "
                            "then verify again."
                            if path == "/connect"
                            else (
                                "Choose the reviewed server for this Discord connection."
                                if path == "/guild"
                                else (
                                    "Enter the numeric Application ID from General Information "
                                    "and optionally Server ID from Copy Server ID, "
                                    "then create the link again."
                                    if path == "/install-link"
                                    else "Discord setup failed safely."
                                )
                            )
                        )
                    ),
                ),
            )
        return self._redirect("/sources/discord/setup")

    def _apply(self, path: str, form: Mapping[str, list[str]]) -> None:
        if path == "/reconnect":
            self._fields(form, {"csrf_token", "generation"})
            if self._reconnect is None:
                raise ValueError("Discord reconnect is unavailable")
            self._reconnect()
        elif path == "/connect":
            expected = {"csrf_token", "generation"}
            if self._credential_entry is not None:
                expected.add("bot_token")
            self._fields(form, expected)
            if self._credential_entry is not None:
                self._credential_entry.submit(
                    installation_generation=self._generation,
                    credential=SecretStr(self._one(form, "bot_token")),
                )
            self._bridge.connect(installation_generation=self._generation)
        elif path == "/guild":
            self._fields(form, {"csrf_token", "generation", "guild_id"})
            self._bridge.select_guild(
                installation_generation=self._generation,
                guild_id=self._one(form, "guild_id"),
            )
        elif path == "/selection":
            self._fields(form, {"csrf_token", "generation", "channel_id"})
            self._bridge.select_channels(
                installation_generation=self._generation,
                channel_ids=tuple(form.get("channel_id", ())),
            )
        elif path == "/canary":
            self._fields(form, {"csrf_token", "generation"})
            self._bridge.run_canary(installation_generation=self._generation)
        elif path == "/ready":
            self._fields(form, {"csrf_token", "generation"})
            self._bridge.mark_ready(installation_generation=self._generation)
        elif path == "/activate":
            self._fields(form, {"csrf_token", "generation"})
            self._bridge.activate(installation_generation=self._generation)
        else:
            raise ValueError("unsupported action")

    def _page(self, csrf: str, *, failure: str | None = None) -> str:
        snapshot = self._bridge.lifecycle.snapshot
        inventory = self._bridge.inventory
        install_url = (
            discord_bot_install_url_v1(
                application_id=inventory.application_id, guild_id=inventory.guild_id
            )
            if inventory is not None
            else None
        )
        error = f'<p class="error">{html.escape(failure)}</p>' if failure else ""
        if snapshot.state is SourceConnectionStateV1.SETUP:
            if self._credential_entry is None:
                content = self._step(
                    "Connect Discord",
                    "Install the configured least-privilege bot in the approved guild, then "
                    "verify the application, bot and guild.",
                    "/connect",
                    "Verify Discord bot installation",
                    csrf,
                )
            else:
                install = (
                    '<p><a class="button" href="'
                    + html.escape(install_url, quote=True)
                    + '" target="_blank" rel="noopener noreferrer">Install the read-only bot '
                    "in the approved server</a></p>"
                    if install_url is not None
                    else ""
                )
                content = (
                    "<h1>Connect Discord</h1>"
                    "<p>Fyralis uses a customer-owned Discord application so its bot token stays "
                    "inside this deployment. Complete these steps, then provide only the bot "
                    "token for protected deployment Secret custody.</p>"
                    "<h2>1. Create your application</h2><ol><li>Open the "
                    '<a href="https://discord.com/developers/applications" target="_blank" '
                    'rel="noopener noreferrer">Discord Developer Portal</a>, choose '
                    "New Application "
                    "and give it a name, or open an application your organization manages. "
                    "Keep this same application throughout setup. Copy its Application ID from "
                    "General Information.</li>"
                    "<li>On Bot, enable only Message Content under Privileged "
                    "Gateway Intents. Verified apps need approval; Discord may also require "
                    "Privileged Intent access review above 10,000 unique users.</li>"
                    "<li>In the same application's Installation page, use Guild Install with the "
                    "bot scope and only View Channels and Read Message History. A server member "
                    "with Manage Server authorizes installation. Do not grant the bot "
                    "Administrator. Private channels require explicit bot access; this does not "
                    "grant Fyralis employees access.</li>"
                    "<li>On Bot, use Reset Token to obtain a token if needed. "
                    "Resetting invalidates "
                    "the previous token; coordinate this if the app already runs elsewhere. "
                    "Copy the bot token, then submit it below. Fyralis "
                    "validates "
                    "the application, bot and server, then tests Message Content and a selected "
                    "channel body before "
                    "activation.</li></ol>"
                    "<h2>2. Install in your server</h2><p>Use the Discord Provided Link on "
                    "the app's Installation page, or enter its Application ID below to generate "
                    "a read-only link. Discord shows a server picker, so Server ID is optional. "
                    "To preselect a server, enable Developer Mode and use Copy Server ID. "
                    "Your account needs Manage Server; the bot itself does not.</p>"
                    f"{self._install_link_form(csrf)}"
                    f"{install}"
                    "<h2>3. Verify your bot</h2>"
                    '<form method="post" action="/sources/discord/setup/connect">'
                    f"{self._hidden(csrf)}"
                    '<label>Bot token<input name="bot_token" type="password" '
                    'autocomplete="new-password" required></label>'
                    "<button>Store token and verify Discord</button></form>"
                    '<p><a href="https://discord.com/developers/docs/topics/oauth2#bots" '
                    'target="_blank" rel="noopener noreferrer">Open Discord bot installation '
                    "documentation</a>.</p>"
                )
        elif snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
            identity = self._bridge.identity
            if identity is None:
                return self._document(
                    error + "<h1>Verify Discord bot</h1><p>Provide the reviewed "
                    "bot token to refresh installed-server discovery. If this new bot has not "
                    "joined your server yet, install it first using the same application's ID "
                    "from the Developer Portal and your Server ID.</p>"
                    f"{self._install_link_form(csrf)}"
                    '<form method="post" action="/sources/discord/setup/connect">'
                    f'{self._hidden(csrf)}<label>Bot token<input name="bot_token" type="password" '
                    'autocomplete="new-password" required></label>'
                    "<button>Verify bot</button></form>"
                )
            choices = "".join(
                '<label class="resource"><input type="radio" name="guild_id" '
                f'value="{html.escape(item.guild_id, quote=True)}" required> '
                f"{html.escape(item.name)}</label>"
                for item in identity.guilds
            )
            content = (
                "<h1>Select Discord server</h1>"
                "<p>Choose the server whose channels Fyralis may review. If your server is "
                "missing, confirm the bot is installed there with the same application and "
                "refresh verification using its bot token. Server administrator access alone "
                "does not give the bot channel access.</p>"
                '<form method="post" action="/sources/discord/setup/guild">'
                f"{self._hidden(csrf)}{choices}<button>Verify server and discover channels</button>"
                "</form>"
            )
        elif snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            inventory = self._bridge.inventory
            if inventory is None:
                raise ValueError("Discord inventory unavailable")
            choices = "".join(
                '<label class="resource"><input type="checkbox" name="channel_id" '
                f'value="{html.escape(item.channel_id, quote=True)}"> '
                f"{html.escape(item.name)} · {html.escape(item.kind)}</label>"
                for item in inventory.channels
            )
            content = (
                f"<h1>Select channels in {html.escape(inventory.guild_name)}</h1>"
                '<p><a href="'
                + html.escape(install_url or "", quote=True)
                + '" target="_blank" rel="noopener noreferrer">Review this verified bot '
                "installation</a>. Select only channels approved for ingestion. Selecting a "
                "forum or media channel also permits the disabled canary to read a bounded "
                "sample from its accessible threads.</p>"
                '<form method="post" action="/sources/discord/setup/selection">'
                f"{self._hidden(csrf)}{choices}<button>Save disabled channel scope</button></form>"
            )
        elif snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED:
            content = self._step(
                "Discord scope saved",
                "Run one bounded native message canary while disabled.",
                "/canary",
                "Run bounded canary",
                csrf,
            )
        elif snapshot.state is SourceConnectionStateV1.CANARY_PASSED:
            content = self._step(
                "Discord canary passed",
                f"The disabled canary returned {snapshot.canary_item_count} item(s).",
                "/ready",
                "Approve this result",
                csrf,
            )
        elif snapshot.state is SourceConnectionStateV1.READY:
            content = self._step(
                "Discord is ready",
                "Activation enables only this reviewed bot, guild, channel scope and generation.",
                "/activate",
                "Activate Discord",
                csrf,
            )
        elif snapshot.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            content = "<h1>Discord connected</h1><p>Initial native acquisition may now run.</p>"
        else:
            content = "<h1>Discord needs attention</h1><p>Review it from the Sources hub.</p>"
        if self._reconnect is not None and snapshot.state in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
        }:
            content += self._step(
                "Review a replacement connection",
                "Retire this generation locally and review the same bot application and server "
                "again. Its existing bot installation stays in Discord.",
                "/reconnect",
                "Reconnect and review",
                csrf,
            )
        return self._document(error + content)

    def _step(self, title: str, copy: str, action: str, label: str, csrf: str) -> str:
        return (
            f"<h1>{html.escape(title)}</h1><p>{html.escape(copy)}</p>"
            f'<form method="post" action="/sources/discord/setup{action}">'
            f"{self._hidden(csrf)}<button>{html.escape(label)}</button></form>"
        )

    def _hidden(self, csrf: str) -> str:
        return (
            f'<input type="hidden" name="csrf_token" '
            f'value="{html.escape(csrf, quote=True)}">'
            f'<input type="hidden" name="generation" value="{self._generation}">'
        )

    @staticmethod
    def _form(body: bytes) -> dict[str, list[str]]:
        if len(body) > 131_072:
            raise ValueError("form too large")
        return parse_qs(
            body.decode(), keep_blank_values=False, strict_parsing=True, max_num_fields=2000
        )

    @staticmethod
    def _one(form: Mapping[str, list[str]], name: str) -> str:
        values = form.get(name)
        if values is None or len(values) != 1 or not values[0]:
            raise ValueError("invalid field")
        return values[0]

    @staticmethod
    def _fields(form: Mapping[str, list[str]], expected: set[str]) -> None:
        if set(form) != expected:
            raise ValueError("unexpected form fields")

    def _install_link_form(self, csrf: str) -> str:
        return (
            '<form method="post" action="/sources/discord/setup/install-link">'
            f'{self._hidden(csrf)}<label>Application ID<input name="application_id" '
            'inputmode="numeric" maxlength="20" required></label>'
            '<label>Server ID (optional)<input name="guild_id" inputmode="numeric" '
            'maxlength="20"></label><button>Create read-only installation link</button></form>'
        )

    @staticmethod
    def _document(content: str) -> str:
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>Fyralis — Discord setup</title></head><body>"
            '<p><a href="/sources/discord">Back to Discord</a></p>' + content + "</body></html>"
        )

    @staticmethod
    def _html(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=status, headers={"Content-Type": "text/html; charset=utf-8"}, body=value.encode()
        )

    @staticmethod
    def _text(status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=status,
            headers={"Content-Type": "text/plain; charset=utf-8"},
            body=value.encode(),
        )

    @staticmethod
    def _redirect(location: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status=303, headers={"Location": location}, body=b""
        )


__all__ = ["DiscordSourceOnboardingHttpApp", "discord_bot_install_url_v1"]
