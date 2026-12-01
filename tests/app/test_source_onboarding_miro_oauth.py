from __future__ import annotations

import json
from datetime import UTC, datetime
from io import BytesIO
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding_miro_oauth import (
    MiroOAuthCoordinatorV1,
    MiroOAuthError,
    miro_access_token_from_bundle,
    miro_token_bundle_expiration,
)
from fyralis.foundation import FrozenClock


class Response(BytesIO):
    def __enter__(self):  # type: ignore[no-untyped-def]
        return self

    def __exit__(self, *_args):  # type: ignore[no-untyped-def]
        self.close()


def test_miro_oauth_uses_one_use_state_and_preserves_refresh_bundle() -> None:
    expires_in = 3600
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
        "redirect_uri": ["https://localhost:8790/oauth/miro/callback"],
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
            "redirect_uri": ["https://localhost:8790/oauth/miro/callback"],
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


def test_miro_oauth_rejects_non_refreshable_token_response() -> None:
    coordinator = MiroOAuthCoordinatorV1(
        public_base_url="https://localhost:8790",
        client_id="client-id",
        resolve_client_secret=lambda: "client-secret",
        clock=FrozenClock(datetime(2026, 11, 7, tzinfo=UTC)),
        token_factory=lambda: "state",
    )
    coordinator.begin()
    coordinator._opener.open = lambda *_args, **_kwargs: Response(  # type: ignore[method-assign]
        b'{"access_token":"access","expires_in":0,"refresh_token":"refresh",'
        b'"team_id":"team-1","token_type":"bearer","user_id":"user-1"}'
    )
    with pytest.raises(MiroOAuthError, match="selected at creation"):
        coordinator.complete(
            state="state",
            code="authorization-code",
            callback_client_id="client-id",
            callback_team_id="team-1",
            callback_user_id="user-1",
        )


def test_miro_refresh_rotates_pair_and_records_absolute_expiration() -> None:
    now = datetime(2026, 11, 8, 5, 0, tzinfo=UTC)
    coordinator = MiroOAuthCoordinatorV1(
        public_base_url="https://localhost:8790",
        client_id="client-id",
        resolve_client_secret=lambda: "client-secret",
        clock=FrozenClock(now),
    )
    observed: dict[str, object] = {}

    def open_request(request, timeout):  # type: ignore[no-untyped-def]
        observed["query"] = parse_qs(urlsplit(request.full_url).query)
        observed["body"] = parse_qs(request.data.decode())
        observed["content_type"] = request.headers["Content-type"]
        observed["timeout"] = timeout
        return Response(
            b'{"access_token":"successor-access","expires_in":3600,'
            b'"refresh_token":"successor-refresh","token_type":"bearer"}'
        )

    coordinator._opener.open = open_request  # type: ignore[method-assign]
    prior = SecretStr(
        '{"access_token":"prior-access","refresh_token":"prior-refresh",'
        '"schema_version":"miro-oauth-token-bundle-v1","token_type":"Bearer"}'
    )
    successor = coordinator.refresh(prior)

    assert miro_access_token_from_bundle(successor).get_secret_value() == "successor-access"
    assert miro_token_bundle_expiration(successor, now) == now.replace(hour=6)
    assert observed == {
        "query": {},
        "content_type": "application/x-www-form-urlencoded",
        "body": {
            "client_id": ["client-id"],
            "client_secret": ["client-secret"],
            "grant_type": ["refresh_token"],
            "refresh_token": ["prior-refresh"],
        },
        "timeout": 30,
    }


def test_miro_revoke_sends_secrets_in_json_body() -> None:
    coordinator = MiroOAuthCoordinatorV1(
        public_base_url="https://fyralis.example",
        client_id="client-id",
        resolve_client_secret=lambda: "client-secret",
    )
    observed: dict[str, object] = {}

    class NoContent(Response):
        status = 204

        def getcode(self) -> int:
            return self.status

    def open_request(request, timeout):  # type: ignore[no-untyped-def]
        observed["url"] = request.full_url
        observed["headers"] = dict(request.header_items())
        observed["body"] = json.loads(request.data)
        observed["timeout"] = timeout
        return NoContent()

    coordinator._opener.open = open_request  # type: ignore[method-assign]
    coordinator.revoke(
        SecretStr(
            '{"access_token":"access-token","refresh_token":"refresh-token",'
            '"schema_version":"miro-oauth-token-bundle-v1"}'
        )
    )

    assert observed["url"] == "https://api.miro.com/v2/oauth/revoke"
    assert observed["body"] == {
        "accessToken": "access-token",
        "clientId": "client-id",
        "clientSecret": "client-secret",
    }
    assert observed["timeout"] == 30
    assert observed["headers"] == {
        "Accept": "application/json",
        "Content-type": "application/json",
    }


def test_miro_revoke_accepts_already_absent_token_but_rejects_other_failures() -> None:
    coordinator = MiroOAuthCoordinatorV1(
        public_base_url="https://fyralis.example",
        client_id="client-id",
        resolve_client_secret=lambda: "client-secret",
    )
    bundle = SecretStr(
        '{"access_token":"access-token","refresh_token":"refresh-token",'
        '"schema_version":"miro-oauth-token-bundle-v1"}'
    )

    coordinator._opener.open = lambda request, **_kwargs: (_ for _ in ()).throw(  # type: ignore[method-assign]
        HTTPError(request.full_url, 404, "absent", {}, None)
    )
    coordinator.revoke(bundle)

    coordinator._opener.open = lambda request, **_kwargs: (_ for _ in ()).throw(  # type: ignore[method-assign]
        HTTPError(request.full_url, 401, "unauthorized", {}, None)
    )
    with pytest.raises(MiroOAuthError, match="HTTP 401"):
        coordinator.revoke(bundle)


@pytest.mark.parametrize("during", ("exchange", "refresh"))
def test_miro_generation_fence_rechecks_after_provider_response_and_requires_fresh_state(during):
    live, fail_after_response, calls = [True], [False], []

    def validate():
        if not live[0]:
            raise MiroOAuthError("Miro generation is fenced")

    coordinator = MiroOAuthCoordinatorV1(
        public_base_url="https://localhost:8790",
        client_id="client-id",
        resolve_client_secret=lambda: "client-secret",
        validate_current=validate,
    )

    def response(_url, parameters, *, form_body=False):
        calls.append(parameters["grant_type"])
        if fail_after_response[0]:
            live[0] = False
        return {
            "access_token": "access-token",
            "refresh_token": "refresh-token",
            "expires_in": 3600,
            "team_id": "team-1",
            "user_id": "user-1",
            "token_type": "bearer",
        }

    coordinator._token_request = response

    def complete(state):
        return coordinator.complete(
            state=state,
            code="code",
            callback_client_id="client-id",
            callback_team_id=None,
            callback_user_id=None,
        )

    state = parse_qs(urlsplit(coordinator.begin()).query)["state"][0]
    if during == "exchange":
        fail_after_response[0] = True
        with pytest.raises(MiroOAuthError, match="generation is fenced"):
            complete(state)
        live[0] = True
        with pytest.raises(MiroOAuthError, match="already used"):
            complete(state)
    else:
        grant = complete(state)
        fail_after_response[0] = True
        with pytest.raises(MiroOAuthError, match="generation is fenced"):
            coordinator.refresh(grant.token_bundle)
    before = len(calls)
    with pytest.raises(MiroOAuthError, match="generation is fenced"):
        live[0] = False
        coordinator.begin()
    assert len(calls) == before
    live[0], fail_after_response[0] = True, False
    corrected = parse_qs(urlsplit(coordinator.begin()).query)["state"][0]
    assert complete(corrected).team_id == "team-1"
