from __future__ import annotations

import json
from datetime import UTC, datetime
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding_miro_oauth import (
    MiroOAuthCoordinatorV1,
    MiroOAuthError,
    miro_access_token_from_bundle,
)
from fyralis.foundation import FrozenClock


class Response(BytesIO):
    def __enter__(self):  # type: ignore[no-untyped-def]
        return self

    def __exit__(self, *_args):  # type: ignore[no-untyped-def]
        self.close()


@pytest.mark.parametrize("expires_in", [0, 3600])
def test_miro_oauth_uses_one_use_state_and_preserves_refresh_bundle(expires_in: int) -> None:
    coordinator = MiroOAuthCoordinatorV1(
        public_base_url="https://localhost:8790",
        client_id="client-id",
        resolve_client_secret=lambda: "client-secret",
        clock=FrozenClock(datetime(2026, 11, 7, tzinfo=UTC)),
        token_factory=lambda: "one-use-state",
    )
    destination = urlsplit(coordinator.begin())
    query = parse_qs(destination.query)
    assert destination.geturl().startswith("https://miro.com/oauth/authorize?")
    assert query == {
        "client_id": ["client-id"],
        "redirect_uri": ["https://localhost:8790/sources/miro/setup/oauth/callback"],
        "response_type": ["code"],
        "state": ["one-use-state"],
    }

    observed = {}

    def open_request(request, timeout):  # type: ignore[no-untyped-def]
        parsed = urlsplit(request.full_url)
        observed["url"] = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        observed["timeout"] = timeout
        observed["parameters"] = parse_qs(parsed.query)
        observed["body"] = request.data
        return Response(
            json.dumps(
                {
                    "access_token": "access-token",
                    "expires_in": expires_in,
                    "refresh_token": "refresh-token",
                    "team_id": "team-1",
                    "token_type": "bearer",
                    "user_id": "user-1",
                }
            ).encode()
        )

    coordinator._opener.open = open_request  # type: ignore[method-assign]
    grant = coordinator.complete(
        state="one-use-state",
        code="authorization-code",
        callback_client_id="client-id",
        callback_team_id="team-1",
        callback_user_id="user-1",
    )
    assert (grant.team_id, grant.user_id) == ("team-1", "user-1")
    assert miro_access_token_from_bundle(grant.token_bundle).get_secret_value() == "access-token"
    assert observed == {
        "url": "https://api.miro.com/v1/oauth/token",
        "timeout": 30,
        "parameters": {
            "client_id": ["client-id"],
            "client_secret": ["client-secret"],
            "code": ["authorization-code"],
            "grant_type": ["authorization_code"],
            "redirect_uri": ["https://localhost:8790/sources/miro/setup/oauth/callback"],
        },
        "body": None,
    }
    with pytest.raises(MiroOAuthError, match="already used"):
        coordinator.complete(
            state="one-use-state",
            code="replay",
            callback_client_id="client-id",
            callback_team_id="team-1",
            callback_user_id="user-1",
        )


def test_miro_oauth_rejects_changed_callback_client_identity() -> None:
    coordinator = MiroOAuthCoordinatorV1(
        public_base_url="https://localhost:8790",
        client_id="client-id",
        resolve_client_secret=lambda: "client-secret",
        clock=FrozenClock(datetime(2026, 11, 7, tzinfo=UTC)),
        token_factory=lambda: "state",
    )
    coordinator.begin()
    with pytest.raises(MiroOAuthError, match="identity changed"):
        coordinator.complete(
            state="state",
            code="authorization-code",
            callback_client_id="other-client",
            callback_team_id="team-1",
            callback_user_id="user-1",
        )


def test_miro_token_bundle_rejects_plain_or_malformed_credentials() -> None:
    for value in ("plain-token", "{}", '{"schema_version":"wrong"}'):
        with pytest.raises(MiroOAuthError, match="malformed"):
            miro_access_token_from_bundle(SecretStr(value))
