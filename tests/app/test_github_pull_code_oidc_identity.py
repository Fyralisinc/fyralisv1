import base64
import json

import jwt
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.padding import PKCS1v15
from pydantic import ValidationError

from fyralis.app.github_pull_code_identity import (
    GitHubPullCodeOidcConfigV1,
    GitHubPullCodeOidcTenantBindingV1,
    OidcAuthenticationError,
    OidcJwksV1,
    OidcRsaJwkV1,
    authenticate_github_pull_code_caller_v1,
)
from fyralis.foundation import PrincipalContext, TenantId

NOW = 1_800_000_000
ISSUER = "https://identity.synthetic.example/"
AUDIENCE = "https://fyralis.synthetic.example/github-pull-code"


def _b64url(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


@pytest.fixture(scope="module")
def signing_material() -> tuple[object, OidcJwksV1]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private_key.public_key().public_numbers()
    jwks = OidcJwksV1(
        keys=(
            OidcRsaJwkV1(
                kid="synthetic-key-1",
                n=_b64url(public.n),
                e=_b64url(public.e),
            ),
        )
    )
    return private_key, jwks


@pytest.fixture
def configuration() -> GitHubPullCodeOidcConfigV1:
    return GitHubPullCodeOidcConfigV1(
        enabled=True,
        issuer=ISSUER,
        audience=AUDIENCE,
        tenant_bindings=(
            GitHubPullCodeOidcTenantBindingV1(
                organization_id="org_synthetic_atlas",
                tenant_id=TenantId("tenant-synthetic"),
            ),
        ),
    )


def _claims(**updates: object) -> dict[str, object]:
    claims: dict[str, object] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "subject-operator-123",
        "org_id": "org_synthetic_atlas",
        "iat": NOW - 30,
        "nbf": NOW - 30,
        "exp": NOW + 300,
    }
    claims.update(updates)
    return claims


def _token(
    private_key: object,
    *,
    claims: dict[str, object] | None = None,
    kid: str = "synthetic-key-1",
    algorithm: str = "RS256",
    headers: dict[str, object] | None = None,
) -> str:
    merged_headers: dict[str, object] = {"kid": kid, "typ": "JWT"}
    if headers:
        merged_headers.update(headers)
    return jwt.encode(
        claims or _claims(),
        private_key,
        algorithm=algorithm,
        headers=merged_headers,
    )


def _raw_token(
    private_key: object,
    payload: str,
    *,
    header_json: str = '{"alg":"RS256","kid":"synthetic-key-1","typ":"JWT"}',
) -> str:
    header = base64.urlsafe_b64encode(header_json.encode("utf-8")).rstrip(b"=")
    body = base64.urlsafe_b64encode(payload.encode("utf-8")).rstrip(b"=")
    signing_input = header + b"." + body
    signature = private_key.sign(signing_input, PKCS1v15(), hashes.SHA256())
    return b".".join((header, body, base64.urlsafe_b64encode(signature).rstrip(b"="))).decode(
        "ascii"
    )


def _authenticate(
    token: str,
    configuration: GitHubPullCodeOidcConfigV1,
    jwks: OidcJwksV1,
) -> PrincipalContext:
    return authenticate_github_pull_code_caller_v1(
        token,
        configuration=configuration,
        jwks=jwks,
        now=NOW,
    )


def test_verified_oidc_claims_map_to_stable_tenant_bound_principal(
    signing_material: tuple[object, OidcJwksV1],
    configuration: GitHubPullCodeOidcConfigV1,
) -> None:
    private_key, jwks = signing_material

    first = _authenticate(_token(private_key), configuration, jwks)
    second = _authenticate(
        _token(
            private_key,
            claims=_claims(email="changed@example.invalid", name="Changed display name"),
        ),
        configuration,
        jwks,
    )

    assert first == second
    assert first.tenant_id == "tenant-synthetic"
    assert first.principal_id.startswith("oidc_v1_")
    assert first.principal_id != "subject-operator-123"
    assert first.compartments == frozenset()
    assert first.policy_version == 1


def test_benign_nested_provider_claim_does_not_change_identity(
    signing_material: tuple[object, OidcJwksV1],
    configuration: GitHubPullCodeOidcConfigV1,
) -> None:
    private_key, jwks = signing_material
    token = _token(
        private_key,
        claims=_claims(provider_metadata={"amr": ["mfa"], "session": "synthetic"}),
    )

    assert _authenticate(token, configuration, jwks).tenant_id == "tenant-synthetic"


def test_optional_not_before_and_type_header_may_be_absent(
    signing_material: tuple[object, OidcJwksV1],
    configuration: GitHubPullCodeOidcConfigV1,
) -> None:
    private_key, jwks = signing_material
    claims = _claims()
    del claims["nbf"]
    token = _raw_token(
        private_key,
        json.dumps(claims, separators=(",", ":"), sort_keys=True),
        header_json='{"alg":"RS256","kid":"synthetic-key-1"}',
    )

    assert _authenticate(token, configuration, jwks).tenant_id == "tenant-synthetic"


def test_configuration_is_disabled_and_closed_by_default() -> None:
    disabled = GitHubPullCodeOidcConfigV1()
    assert disabled.enabled is False

    with pytest.raises(ValidationError, match="required"):
        GitHubPullCodeOidcConfigV1(enabled=True)
    with pytest.raises(ValidationError, match="https"):
        GitHubPullCodeOidcConfigV1(
            enabled=True,
            issuer="http://identity.invalid/",
            audience=AUDIENCE,
            tenant_bindings=(
                GitHubPullCodeOidcTenantBindingV1(
                    organization_id="org_a",
                    tenant_id=TenantId("tenant-a"),
                ),
            ),
        )
    with pytest.raises(ValidationError, match="extra"):
        GitHubPullCodeOidcConfigV1.model_validate({"enabled": False, "client_secret": "no"})
    with pytest.raises(ValidationError, match="unique"):
        GitHubPullCodeOidcConfigV1(
            enabled=True,
            issuer=ISSUER,
            audience=AUDIENCE,
            tenant_bindings=(
                GitHubPullCodeOidcTenantBindingV1(
                    organization_id="org_a", tenant_id=TenantId("tenant-a")
                ),
                GitHubPullCodeOidcTenantBindingV1(
                    organization_id="org_a", tenant_id=TenantId("tenant-b")
                ),
            ),
        )


@pytest.mark.parametrize(
    "claim_updates",
    [
        {"iss": "https://attacker.invalid/"},
        {"aud": "https://wrong-audience.invalid/"},
        {"exp": NOW - 1},
        {"nbf": NOW + 61},
        {"iat": NOW + 61},
        {"iat": NOW - 901},
        {"sub": ""},
        {"org_id": "org_not_bound"},
        {"org_id": ["org_synthetic_atlas"]},
    ],
)
def test_oidc_authentication_fails_closed_for_invalid_or_unbound_claims(
    signing_material: tuple[object, OidcJwksV1],
    configuration: GitHubPullCodeOidcConfigV1,
    claim_updates: dict[str, object],
) -> None:
    private_key, jwks = signing_material

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        _authenticate(_token(private_key, claims=_claims(**claim_updates)), configuration, jwks)


def test_oidc_authentication_rejects_missing_required_claims(
    signing_material: tuple[object, OidcJwksV1],
    configuration: GitHubPullCodeOidcConfigV1,
) -> None:
    private_key, jwks = signing_material
    for claim in ("iss", "aud", "sub", "org_id", "iat", "exp"):
        claims = _claims()
        del claims[claim]
        with pytest.raises(OidcAuthenticationError, match="authentication failed"):
            _authenticate(_token(private_key, claims=claims), configuration, jwks)


def test_oidc_authentication_rejects_wrong_signature_unknown_key_and_unsafe_header(
    signing_material: tuple[object, OidcJwksV1],
    configuration: GitHubPullCodeOidcConfigV1,
) -> None:
    private_key, jwks = signing_material
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    candidates = (
        _token(other_key),
        _token(private_key, kid="unknown-key"),
        _token(private_key, headers={"jku": "https://attacker.invalid/jwks.json"}),
        _token(private_key, headers={"crit": ["synthetic"]}),
        jwt.encode(
            _claims(),
            "synthetic-shared-secret-long-enough-for-test",
            algorithm="HS256",
            headers={"kid": "synthetic-key-1", "typ": "JWT"},
        ),
    )

    for token in candidates:
        with pytest.raises(OidcAuthenticationError, match="authentication failed"):
            _authenticate(token, configuration, jwks)


def test_oidc_authentication_rejects_duplicate_top_level_claims(
    signing_material: tuple[object, OidcJwksV1],
    configuration: GitHubPullCodeOidcConfigV1,
) -> None:
    private_key, jwks = signing_material
    payload = (
        '{"iss":"https://identity.synthetic.example/",'
        '"aud":"https://fyralis.synthetic.example/github-pull-code",'
        '"sub":"subject-one","sub":"subject-two",'
        '"org_id":"org_synthetic_atlas","iat":1799999970,'
        '"nbf":1799999970,"exp":1800000300}'
    )

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        _authenticate(_raw_token(private_key, payload), configuration, jwks)


def test_oidc_authentication_rejects_disabled_boundary_and_malformed_token(
    signing_material: tuple[object, OidcJwksV1],
    configuration: GitHubPullCodeOidcConfigV1,
) -> None:
    private_key, jwks = signing_material
    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        _authenticate(_token(private_key), GitHubPullCodeOidcConfigV1(), jwks)
    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        _authenticate("not-a-jwt", configuration, jwks)


def test_jwks_is_strict_unique_and_requires_safe_rs256_signing_keys(
    signing_material: tuple[object, OidcJwksV1],
) -> None:
    _, valid_jwks = signing_material
    key = valid_jwks.keys[0]
    with pytest.raises(ValidationError, match="extra"):
        OidcRsaJwkV1.model_validate(
            {**key.model_dump(mode="python"), "x5u": "https://attacker.invalid/key"}
        )
    with pytest.raises(ValidationError, match="unique"):
        OidcJwksV1(keys=(key, key))
    with pytest.raises(ValidationError):
        OidcRsaJwkV1.model_validate({**key.model_dump(mode="python"), "alg": "HS256"})


def test_jwks_rotation_accepts_each_current_unique_key(
    configuration: GitHubPullCodeOidcConfigV1,
) -> None:
    keys = tuple(rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
    jwks = OidcJwksV1(
        keys=tuple(
            OidcRsaJwkV1(
                kid=f"rotated-{index}",
                n=_b64url(key.public_key().public_numbers().n),
                e=_b64url(key.public_key().public_numbers().e),
            )
            for index, key in enumerate(keys)
        )
    )

    principals = tuple(
        _authenticate(_token(key, kid=f"rotated-{index}"), configuration, jwks)
        for index, key in enumerate(keys)
    )
    assert principals[0] == principals[1]


def test_token_is_not_logged_or_exposed_by_authentication_error(
    signing_material: tuple[object, OidcJwksV1],
    configuration: GitHubPullCodeOidcConfigV1,
) -> None:
    private_key, jwks = signing_material
    token = _token(private_key, claims=_claims(aud="wrong"))

    with pytest.raises(OidcAuthenticationError) as captured:
        _authenticate(token, configuration, jwks)

    assert token not in str(captured.value)
    assert "wrong" not in str(captured.value)
    assert captured.value.__cause__ is None
