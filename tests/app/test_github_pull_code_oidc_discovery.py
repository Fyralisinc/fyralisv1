import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from fyralis.app.github_pull_code_identity import OidcAuthenticationError
from fyralis.app.github_pull_code_oidc_discovery import (
    GitHubPullCodeOidcDiscoveryConfigV1,
    OidcDiscoveryJwksProviderV1,
    OidcHttpResponseV1,
)
from tests.app.test_github_pull_code_oidc_identity import (
    ISSUER,
    NOW,
    _b64url,
    _token,
)

DISCOVERY_URL = ISSUER.rstrip("/") + "/.well-known/openid-configuration"
JWKS_URL = ISSUER.rstrip("/") + "/.well-known/jwks.json"


@pytest.fixture(scope="module")
def signing_material() -> tuple[object, object]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


class _MutableClock:
    def __init__(self) -> None:
        self.instant = datetime.fromtimestamp(NOW, tz=UTC)

    def now(self) -> datetime:
        return self.instant

    def advance(self, seconds: int) -> None:
        self.instant += timedelta(seconds=seconds)


class _ScriptedTransport:
    def __init__(self, responses: list[OidcHttpResponseV1 | Exception]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, int, int]] = []

    def fetch(
        self, url: str, *, timeout_seconds: int, maximum_body_bytes: int
    ) -> OidcHttpResponseV1:
        self.calls.append((url, timeout_seconds, maximum_body_bytes))
        if not self.responses:
            raise AssertionError("unexpected OIDC transport call")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def _response(
    url: str,
    payload: object,
    *,
    status_code: int = 200,
    content_type: str = "application/json",
    final_url: str | None = None,
) -> OidcHttpResponseV1:
    return OidcHttpResponseV1(
        status_code=status_code,
        final_url=final_url or url,
        content_type=content_type,
        body=json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"),
    )


def _discovery(**updates: object) -> dict[str, object]:
    value: dict[str, object] = {
        "issuer": ISSUER,
        "jwks_uri": JWKS_URL,
        "authorization_endpoint": ISSUER + "authorize",
        "token_endpoint": ISSUER + "token",
    }
    value.update(updates)
    return value


def _jwk(private_key: object, kid: str) -> dict[str, object]:
    public = private_key.public_key().public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64url(public.n),
        "e": _b64url(public.e),
        "x5t": "ignored-certificate-thumbprint",
    }


def _config(**updates: object) -> GitHubPullCodeOidcDiscoveryConfigV1:
    values: dict[str, object] = {"enabled": True, "issuer": ISSUER}
    values.update(updates)
    return GitHubPullCodeOidcDiscoveryConfigV1.model_validate(values, strict=True)


def _provider(
    responses: list[OidcHttpResponseV1 | Exception],
    *,
    clock: _MutableClock | None = None,
    configuration: GitHubPullCodeOidcDiscoveryConfigV1 | None = None,
) -> tuple[OidcDiscoveryJwksProviderV1, _ScriptedTransport, _MutableClock]:
    selected_clock = clock or _MutableClock()
    transport = _ScriptedTransport(responses)
    provider = OidcDiscoveryJwksProviderV1(
        configuration or _config(),
        transport=transport,
        clock=selected_clock,
    )
    return provider, transport, selected_clock


def test_discovery_configuration_is_disabled_strict_and_https_only() -> None:
    assert GitHubPullCodeOidcDiscoveryConfigV1().enabled is False
    with pytest.raises(ValidationError, match="required"):
        GitHubPullCodeOidcDiscoveryConfigV1(enabled=True)
    with pytest.raises(ValidationError, match="https"):
        GitHubPullCodeOidcDiscoveryConfigV1(enabled=True, issuer="http://identity.invalid/")
    with pytest.raises(ValidationError, match="extra"):
        GitHubPullCodeOidcDiscoveryConfigV1.model_validate(
            {"enabled": False, "client_secret": "forbidden"}
        )


def test_discovery_fetches_strict_same_origin_jwks_and_caches_current_key(
    signing_material: tuple[object, object],
) -> None:
    private_key, _ = signing_material
    provider, transport, _ = _provider(
        [
            _response(DISCOVERY_URL, _discovery()),
            _response(JWKS_URL, {"keys": [_jwk(private_key, "synthetic-key-1")]}),
        ]
    )

    first = provider.read("synthetic-key-1")
    second = provider.read("synthetic-key-1")

    assert first == second
    assert first.keys[0].kid == "synthetic-key-1"
    assert [call[0] for call in transport.calls] == [DISCOVERY_URL, JWKS_URL]
    assert all(
        call[1:] == (3, 262_144 if call[0] == JWKS_URL else 65_536) for call in transport.calls
    )


def test_unknown_key_refreshes_once_for_rotation_then_authenticates(
    signing_material: tuple[object, object],
) -> None:
    old_private_key, _ = signing_material
    new_private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    provider, transport, _ = _provider(
        [
            _response(DISCOVERY_URL, _discovery()),
            _response(JWKS_URL, {"keys": [_jwk(old_private_key, "synthetic-key-1")]}),
            _response(DISCOVERY_URL, _discovery()),
            _response(JWKS_URL, {"keys": [_jwk(new_private_key, "rotated-key-2")]}),
        ]
    )

    provider.read("synthetic-key-1")
    rotated = provider.read("rotated-key-2")

    assert rotated.keys[0].kid == "rotated-key-2"
    assert len(transport.calls) == 4
    assert _token(new_private_key, kid="rotated-key-2")


def test_unknown_key_refresh_is_rate_limited_after_valid_refresh(
    signing_material: tuple[object, object],
) -> None:
    private_key, _ = signing_material
    provider, transport, _ = _provider(
        [
            _response(DISCOVERY_URL, _discovery()),
            _response(JWKS_URL, {"keys": [_jwk(private_key, "synthetic-key-1")]}),
            _response(DISCOVERY_URL, _discovery()),
            _response(JWKS_URL, {"keys": [_jwk(private_key, "synthetic-key-1")]}),
        ]
    )
    provider.read("synthetic-key-1")

    for _ in range(3):
        with pytest.raises(OidcAuthenticationError, match="authentication failed"):
            provider.read("attacker-selected-kid")

    assert len(transport.calls) == 4


def test_concurrent_cache_miss_performs_one_discovery_and_jwks_fetch(
    signing_material: tuple[object, object],
) -> None:
    private_key, _ = signing_material
    provider, transport, _ = _provider(
        [
            _response(DISCOVERY_URL, _discovery()),
            _response(JWKS_URL, {"keys": [_jwk(private_key, "synthetic-key-1")]}),
        ]
    )

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = tuple(executor.map(provider.read, ("synthetic-key-1",) * 16))

    assert all(result == results[0] for result in results)
    assert len(transport.calls) == 2


def test_expired_cache_fails_closed_during_outage_without_serving_stale_key(
    signing_material: tuple[object, object],
) -> None:
    private_key, _ = signing_material
    provider, transport, clock = _provider(
        [
            _response(DISCOVERY_URL, _discovery()),
            _response(JWKS_URL, {"keys": [_jwk(private_key, "synthetic-key-1")]}),
            RuntimeError("synthetic provider location must not escape"),
        ],
        configuration=_config(cache_ttl_seconds=60),
    )
    provider.read("synthetic-key-1")
    clock.advance(61)

    with pytest.raises(OidcAuthenticationError, match="authentication failed") as captured:
        provider.read("synthetic-key-1")

    assert captured.value.__cause__ is None
    assert "provider location" not in str(captured.value)
    assert len(transport.calls) == 3


def test_clock_rollback_discards_cache_and_rate_limits_failed_refresh(
    signing_material: tuple[object, object],
) -> None:
    private_key, _ = signing_material
    provider, transport, clock = _provider(
        [
            _response(DISCOVERY_URL, _discovery()),
            _response(JWKS_URL, {"keys": [_jwk(private_key, "synthetic-key-1")]}),
            RuntimeError("synthetic rollback outage"),
        ]
    )
    provider.read("synthetic-key-1")
    clock.advance(-1)

    for _ in range(2):
        with pytest.raises(OidcAuthenticationError, match="authentication failed"):
            provider.read("synthetic-key-1")

    assert len(transport.calls) == 3


@pytest.mark.parametrize(
    "responses",
    [
        [_response(DISCOVERY_URL, _discovery(), status_code=503)],
        [_response(DISCOVERY_URL, _discovery(), content_type="text/html")],
        [_response(DISCOVERY_URL, _discovery(), final_url=ISSUER + "redirected")],
        [_response(DISCOVERY_URL, _discovery(issuer="https://wrong.invalid/"))],
        [_response(DISCOVERY_URL, _discovery(jwks_uri="https://keys.invalid/jwks.json"))],
        [_response(DISCOVERY_URL, _discovery(jwks_uri="http://identity.synthetic.example/jwks"))],
    ],
)
def test_discovery_metadata_failures_are_rejected_without_jwks_request(
    responses: list[OidcHttpResponseV1],
) -> None:
    provider, transport, _ = _provider(responses)

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        provider.read("synthetic-key-1")

    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"keys": []},
        {"keys": [{"kty": "oct", "kid": "symmetric", "k": "unsafe"}]},
        {"keys": [{"kty": "RSA", "use": "enc", "alg": "RS256", "kid": "wrong"}]},
        {"keys": "not-an-array"},
    ],
)
def test_jwks_without_one_usable_bounded_rs256_key_fails_closed(payload: object) -> None:
    provider, _, _ = _provider(
        [_response(DISCOVERY_URL, _discovery()), _response(JWKS_URL, payload)]
    )

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        provider.read("synthetic-key-1")


def test_duplicate_jwks_key_id_fails_closed(signing_material: tuple[object, object]) -> None:
    private_key, _ = signing_material
    key = _jwk(private_key, "synthetic-key-1")
    provider, _, _ = _provider(
        [_response(DISCOVERY_URL, _discovery()), _response(JWKS_URL, {"keys": [key, key]})]
    )

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        provider.read("synthetic-key-1")


def test_disabled_provider_makes_no_transport_call() -> None:
    provider, transport, _ = _provider([], configuration=GitHubPullCodeOidcDiscoveryConfigV1())

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        provider.read("synthetic-key-1")

    assert transport.calls == []


def test_invalid_required_key_id_makes_no_transport_call() -> None:
    provider, transport, _ = _provider([])

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        provider.read("https://attacker.invalid/key")

    assert transport.calls == []


def test_malformed_or_oversized_provider_response_fails_closed() -> None:
    malformed = OidcHttpResponseV1(
        status_code=200,
        final_url=DISCOVERY_URL,
        content_type="application/json",
        body=b'{"issuer":"first","issuer":"second"}',
    )
    oversized = OidcHttpResponseV1(
        status_code=200,
        final_url=DISCOVERY_URL,
        content_type="application/json",
        body=b"{" + b" " * 65_536 + b"}",
    )
    for response in (malformed, oversized):
        provider, _, _ = _provider([response])
        with pytest.raises(OidcAuthenticationError, match="authentication failed"):
            provider.read("synthetic-key-1")
