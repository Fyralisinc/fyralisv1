import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from fyralis.app.github_pull_code_identity import (
    GitHubPullCodeOidcConfigV1,
    GitHubPullCodeOidcTenantBindingV1,
    OidcAuthenticationError,
    OidcJwksV1,
    OidcRsaJwkV1,
    authenticate_github_pull_code_caller_v1,
    oidc_token_untrusted_issuer_v1,
)
from fyralis.app.github_pull_code_oidc_federation import (
    GitHubPullCodeOidcFederatedDecisionServiceV1,
    GitHubPullCodeOidcFederationConfigV1,
)
from fyralis.app.github_pull_code_oidc_http import (
    GitHubPullCodeOidcHttpConfigV1,
    GitHubPullCodeOidcHttpHandlerV1,
)
from fyralis.foundation import TenantId
from tests.app.test_github_pull_code_oidc_http import _headers, _identity, _request_body
from tests.app.test_github_pull_code_oidc_identity import NOW, _b64url, _token

ISSUER_A = "https://identity-a.synthetic.example/"
ISSUER_B = "https://identity-b.synthetic.example/tenant/b"
AUDIENCE_A = "https://fyralis.synthetic.example/operator-a"
AUDIENCE_B = "fyralis-operator-b"


def _material(issuer: str, audience: str, organization_id: str, tenant_id: str):  # type: ignore[no-untyped-def]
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
    configuration = GitHubPullCodeOidcConfigV1(
        enabled=True,
        issuer=issuer,
        audience=audience,
        tenant_bindings=(
            GitHubPullCodeOidcTenantBindingV1(
                organization_id=organization_id,
                tenant_id=TenantId(tenant_id),
            ),
        ),
    )
    return private_key, jwks, configuration


class _VerifyingService:
    def __init__(self, configuration: GitHubPullCodeOidcConfigV1, jwks: OidcJwksV1) -> None:
        self.configuration = configuration
        self.jwks = jwks
        self.calls: list[str] = []

    def decide(self, identity, command, *, bearer_token):  # type: ignore[no-untyped-def]
        del identity, command
        principal = authenticate_github_pull_code_caller_v1(
            bearer_token,
            configuration=self.configuration,
            jwks=self.jwks,
            now=NOW,
        )
        self.calls.append(str(principal.tenant_id))
        return principal


def _configuration(
    *oidc_configurations: GitHubPullCodeOidcConfigV1,
    enabled: bool = True,
) -> GitHubPullCodeOidcFederationConfigV1:
    return GitHubPullCodeOidcFederationConfigV1(
        enabled=enabled,
        issuer_configurations=oidc_configurations,
    )


def _token_for(
    private_key: object,
    *,
    issuer: str,
    audience: str,
    organization_id: str,
) -> str:
    return _token(
        private_key,
        claims={
            "iss": issuer,
            "aud": audience,
            "sub": "operator-subject",
            "org_id": organization_id,
            "iat": NOW - 30,
            "nbf": NOW - 30,
            "exp": NOW + 300,
        },
    )


def _unverified_token(payload: str) -> str:
    encoded_header = base64.urlsafe_b64encode(b'{"alg":"RS256","kid":"synthetic-key-1"}').rstrip(
        b"="
    )
    encoded_payload = base64.urlsafe_b64encode(payload.encode()).rstrip(b"=")
    return b".".join((encoded_header, encoded_payload, b"not-a-signature")).decode()


def test_federation_configuration_is_disabled_closed_and_requires_unique_enabled_issuers() -> None:
    assert GitHubPullCodeOidcFederationConfigV1().enabled is False
    with pytest.raises(ValidationError, match="required"):
        GitHubPullCodeOidcFederationConfigV1(enabled=True)
    with pytest.raises(ValidationError, match="enabled"):
        _configuration(GitHubPullCodeOidcConfigV1())
    _, _, configuration_a = _material(ISSUER_A, AUDIENCE_A, "org-a", "tenant-a")
    with pytest.raises(ValidationError, match="disabled"):
        _configuration(configuration_a, enabled=False)
    with pytest.raises(ValidationError, match="unique"):
        _configuration(configuration_a, configuration_a)
    with pytest.raises(ValidationError, match="extra"):
        GitHubPullCodeOidcFederationConfigV1.model_validate(
            {"enabled": False, "issuer_from_token": True}, strict=True
        )


def test_registered_issuers_route_to_independent_tenant_verifiers() -> None:
    key_a, jwks_a, configuration_a = _material(ISSUER_A, AUDIENCE_A, "org-a", "tenant-a")
    key_b, jwks_b, configuration_b = _material(ISSUER_B, AUDIENCE_B, "org-b", "tenant-b")
    service_a = _VerifyingService(configuration_a, jwks_a)
    service_b = _VerifyingService(configuration_b, jwks_b)
    federation = GitHubPullCodeOidcFederatedDecisionServiceV1(
        _configuration(configuration_a, configuration_b),
        services=((ISSUER_A, service_a), (ISSUER_B, service_b)),
    )
    identity = _identity()
    body = json.loads(_request_body())
    command = body["command"]

    result_a = federation.decide(
        identity,
        command,
        bearer_token=_token_for(
            key_a,
            issuer=ISSUER_A,
            audience=AUDIENCE_A,
            organization_id="org-a",
        ),
    )
    result_b = federation.decide(
        identity,
        command,
        bearer_token=_token_for(
            key_b,
            issuer=ISSUER_B,
            audience=AUDIENCE_B,
            organization_id="org-b",
        ),
    )

    assert result_a.tenant_id == "tenant-a"
    assert result_b.tenant_id == "tenant-b"
    assert service_a.calls == ["tenant-a"]
    assert service_b.calls == ["tenant-b"]


def test_existing_http_boundary_composes_with_federation_without_tenant_header() -> None:
    key_a, jwks_a, configuration_a = _material(ISSUER_A, AUDIENCE_A, "org-a", "tenant-a")
    service_a = _VerifyingService(configuration_a, jwks_a)
    federation = GitHubPullCodeOidcFederatedDecisionServiceV1(
        _configuration(configuration_a), services=((ISSUER_A, service_a),)
    )
    handler = GitHubPullCodeOidcHttpHandlerV1(
        GitHubPullCodeOidcHttpConfigV1(enabled=True), decisions=federation
    )
    token = _token_for(
        key_a,
        issuer=ISSUER_A,
        audience=AUDIENCE_A,
        organization_id="org-a",
    )
    body = _request_body()

    response = handler.handle(
        "POST",
        "/v1/github/pull-code/admission-decisions",
        _headers(token, content_length=len(body)),
        body,
    )

    assert response.status == 204
    assert service_a.calls == ["tenant-a"]


def test_token_cannot_select_unregistered_issuer_or_service() -> None:
    key_a, jwks_a, configuration_a = _material(ISSUER_A, AUDIENCE_A, "org-a", "tenant-a")
    service_a = _VerifyingService(configuration_a, jwks_a)
    federation = GitHubPullCodeOidcFederatedDecisionServiceV1(
        _configuration(configuration_a), services=((ISSUER_A, service_a),)
    )
    token = _token_for(
        key_a,
        issuer="https://attacker.synthetic.example/",
        audience=AUDIENCE_A,
        organization_id="org-a",
    )

    with pytest.raises(OidcAuthenticationError, match="authentication failed") as captured:
        federation.decide(_identity(), object(), bearer_token=token)

    assert captured.value.__cause__ is None
    assert service_a.calls == []


def test_declared_registered_issuer_cannot_substitute_another_issuers_key() -> None:
    _, jwks_a, configuration_a = _material(ISSUER_A, AUDIENCE_A, "org-a", "tenant-a")
    key_b, _, configuration_b = _material(ISSUER_B, AUDIENCE_B, "org-b", "tenant-b")
    service_a = _VerifyingService(configuration_a, jwks_a)
    service_b = _VerifyingService(configuration_b, OidcJwksV1(keys=jwks_a.keys))
    federation = GitHubPullCodeOidcFederatedDecisionServiceV1(
        _configuration(configuration_a, configuration_b),
        services=((ISSUER_A, service_a), (ISSUER_B, service_b)),
    )
    token = _token_for(
        key_b,
        issuer=ISSUER_A,
        audience=AUDIENCE_A,
        organization_id="org-a",
    )

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        federation.decide(_identity(), object(), bearer_token=token)

    assert service_a.calls == []
    assert service_b.calls == []


@pytest.mark.parametrize(
    "token",
    [
        "not-a-token",
        _unverified_token('{"iss":"https://one.invalid/","iss":"https://two.invalid/"}'),
        _unverified_token('{"iss":"http://identity.invalid/"}'),
        _unverified_token('{"iss":"https://user@identity.invalid/"}'),
        _unverified_token('{"iss":"\\nhttps://identity.invalid/"}'),
        _unverified_token('{"iss":"https://identity.invalid:invalid/"}'),
        _unverified_token('{"iss":123}'),
    ],
)
def test_untrusted_issuer_routing_is_strict_and_content_free(token: str) -> None:
    with pytest.raises(OidcAuthenticationError, match="authentication failed") as captured:
        oidc_token_untrusted_issuer_v1(token)

    assert captured.value.__cause__ is None
    assert "identity.invalid" not in str(captured.value)


def test_disabled_federation_never_calls_registered_service() -> None:
    _, jwks_a, configuration_a = _material(ISSUER_A, AUDIENCE_A, "org-a", "tenant-a")
    service_a = _VerifyingService(configuration_a, jwks_a)
    federation = GitHubPullCodeOidcFederatedDecisionServiceV1(
        GitHubPullCodeOidcFederationConfigV1(), services=()
    )

    with pytest.raises(OidcAuthenticationError, match="authentication failed"):
        federation.decide(_identity(), object(), bearer_token="anything")

    assert service_a.calls == []


def test_federation_requires_exact_service_set_without_fallback() -> None:
    _, jwks_a, configuration_a = _material(ISSUER_A, AUDIENCE_A, "org-a", "tenant-a")
    service_a = _VerifyingService(configuration_a, jwks_a)
    with pytest.raises(ValueError, match="exactly match"):
        GitHubPullCodeOidcFederatedDecisionServiceV1(_configuration(configuration_a), services=())
    with pytest.raises(ValueError, match="unique"):
        GitHubPullCodeOidcFederatedDecisionServiceV1(
            _configuration(configuration_a),
            services=((ISSUER_A, service_a), (ISSUER_A, service_a)),
        )
