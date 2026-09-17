import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from fyralis.app.github_pull_code_admission import (
    GitHubPullCodeAdmissionActionV1,
    GitHubPullCodeAdmissionCommandV1,
    GitHubPullCodeAdmissionConflict,
    GitHubPullCodeAdmissionIdentityV1,
    GitHubPullCodeAdmissionPermissionV1,
    GitHubPullCodeAdmissionReasonV1,
    GitHubPullCodeDecisionAuthorityV1,
    PostgresGovernedGitHubPullCodeAdmissionStoreV1,
    derive_github_pull_code_admission_command_v1,
)
from fyralis.app.github_pull_code_identity import (
    GitHubPullCodeOidcConfigV1,
    GitHubPullCodeOidcTenantBindingV1,
    OidcAuthenticationError,
    OidcJwksV1,
    OidcRsaJwkV1,
    authenticate_github_pull_code_caller_v1,
)
from fyralis.app.github_pull_code_oidc_http import (
    GitHubPullCodeOidcHttpConfigV1,
    GitHubPullCodeOidcHttpHandlerV1,
)
from fyralis.app.github_pull_code_runtime import (
    GitHubPullCodeGovernedDecisionServiceV1,
    GitHubPullCodeOidcDecisionServiceV1,
)
from fyralis.foundation import FrozenClock, PrincipalId, TenantId
from tests.app.test_github_pull_code_oidc_identity import (
    AUDIENCE,
    ISSUER,
    NOW,
    _b64url,
    _token,
)
from tests.app.test_github_pull_code_postgres_composition import _artifacts, _authority

_PATH = "/v1/github/pull-code/admission-decisions"


def _identity() -> GitHubPullCodeAdmissionIdentityV1:
    return GitHubPullCodeAdmissionIdentityV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        repository_id=501,
        pull_number=94,
        provider_pull_request_id=9_004,
        relationship_digest="1" * 64,
        capture_digest="2" * 64,
        custody_receipt_digest="3" * 64,
        composition_receipt_digest="4" * 64,
        code_generation_id="gix_v1_" + "5" * 64,
        repository_commit_sha="6" * 40,
    )


def _request_body() -> bytes:
    identity = _identity()
    authority = GitHubPullCodeDecisionAuthorityV1(
        active=True,
        tenant_id=identity.tenant_id,
        source_instance_id=identity.source_instance_id,
        connector_installation_id=identity.connector_installation_id,
        installation_generation=identity.installation_generation,
        principal_id=PrincipalId("operator-synthetic"),
        authority_generation=11,
        allowed_repository_ids=(identity.repository_id,),
        permissions=(GitHubPullCodeAdmissionPermissionV1.ADMIT,),
    )
    command = derive_github_pull_code_admission_command_v1(
        identity,
        authority=authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_decision_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    return _render_request(identity, command)


def _render_request(
    identity: GitHubPullCodeAdmissionIdentityV1,
    command: GitHubPullCodeAdmissionCommandV1,
) -> bytes:
    return json.dumps(
        {
            "schema_version": "github-pull-code-admission-http-request-v1",
            "identity": identity.model_dump(mode="json"),
            "command": command.model_dump(mode="json"),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _headers(
    token: str = "synthetic.jwt.token", *, content_length: int | None = None
) -> tuple[tuple[str, str], ...]:
    values = [
        ("Authorization", f"Bearer {token}"),
        ("Content-Type", "application/json"),
    ]
    if content_length is not None:
        values.append(("Content-Length", str(content_length)))
    return tuple(values)


class _Service:
    def __init__(self, failure: Exception | None = None) -> None:
        self.failure = failure
        self.calls: list[tuple[object, object, str]] = []

    def decide(self, identity, command, *, bearer_token):  # type: ignore[no-untyped-def]
        self.calls.append((identity, command, bearer_token))
        if self.failure is not None:
            raise self.failure
        return object()


def _handle(
    service: _Service,
    *,
    configuration: GitHubPullCodeOidcHttpConfigV1 | None = None,
    method: str = "POST",
    target: str = _PATH,
    headers: Sequence[tuple[str, str]] | None = None,
    body: bytes | None = None,
):  # type: ignore[no-untyped-def]
    selected_body = _request_body() if body is None else body
    selected_headers = _headers(content_length=len(selected_body)) if headers is None else headers
    handler = GitHubPullCodeOidcHttpHandlerV1(
        configuration or GitHubPullCodeOidcHttpConfigV1(enabled=True),
        decisions=service,
    )
    return handler.handle(method, target, selected_headers, selected_body)


def test_http_boundary_is_disabled_and_closed_by_default() -> None:
    assert GitHubPullCodeOidcHttpConfigV1().enabled is False
    with pytest.raises(ValidationError, match="extra"):
        GitHubPullCodeOidcHttpConfigV1.model_validate(
            {"enabled": False, "allow_insecure_http": True}, strict=True
        )


def test_disabled_http_boundary_is_not_found_without_parsing_request() -> None:
    service = _Service()
    response = _handle(
        service,
        configuration=GitHubPullCodeOidcHttpConfigV1(),
        headers=(("Authorization", "Bearer provider-secret"),),
        body=b"not-json",
    )

    assert response.status == 404
    assert response.body == b"not found\n"
    assert service.calls == []
    assert "provider-secret" not in repr(response)


def test_valid_bearer_request_dispatches_exact_contracts_without_echoing_content() -> None:
    service = _Service()
    body = _request_body()

    response = _handle(
        service, headers=_headers("signed-token", content_length=len(body)), body=body
    )

    assert response.status == 204
    assert response.body == b""
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Content-Security-Policy"] == "default-src 'none'"
    assert len(service.calls) == 1
    identity, command, token = service.calls[0]
    assert type(identity) is GitHubPullCodeAdmissionIdentityV1
    assert command.admission_id.startswith("gpca_v1_")
    assert token == "signed-token"
    assert "signed-token" not in repr(response)
    assert "tenant-synthetic" not in repr(response)


@pytest.mark.parametrize(
    "headers",
    [
        (("Content-Type", "application/json"),),
        (("Authorization", "Basic unsafe"), ("Content-Type", "application/json")),
        (("Authorization", "Bearer"), ("Content-Type", "application/json")),
        (
            ("Authorization", "Bearer first.token.value"),
            ("authorization", "Bearer second.token.value"),
            ("Content-Type", "application/json"),
        ),
        (("Authorization", "Bearer token with spaces"), ("Content-Type", "application/json")),
    ],
)
def test_missing_ambiguous_or_malformed_bearer_authentication_is_rejected(
    headers: Sequence[tuple[str, str]],
) -> None:
    service = _Service()

    response = _handle(service, headers=headers)

    assert response.status == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.body == b"authentication required\n"
    assert service.calls == []


@pytest.mark.parametrize(
    ("method", "target", "headers", "body", "status"),
    [
        ("GET", _PATH, (), b"", 405),
        ("POST", _PATH + "?tenant=unsafe", (), b"", 404),
        ("POST", "/v1/other", (), b"", 404),
        ("POST", _PATH, (("Authorization", "Bearer a.b.c"),), b"{}", 415),
        (
            "POST",
            _PATH,
            _headers(content_length=999),
            b"{}",
            400,
        ),
        (
            "POST",
            _PATH,
            (*_headers(), ("Transfer-Encoding", "chunked")),
            b"{}",
            400,
        ),
        (
            "POST",
            _PATH,
            _headers(),
            b'{"schema_version":"github-pull-code-admission-http-request-v1",'
            b'"identity":{},"identity":{},"command":{}}',
            400,
        ),
        ("POST", _PATH, _headers(), b"x" * 65_537, 413),
    ],
)
def test_http_shape_and_body_fail_closed_before_decision_service(
    method: str,
    target: str,
    headers: Sequence[tuple[str, str]],
    body: bytes,
    status: int,
) -> None:
    service = _Service()

    response = _handle(service, method=method, target=target, headers=headers, body=body)

    assert response.status == status
    assert service.calls == []
    assert response.headers["Cache-Control"] == "no-store"


def test_unknown_request_field_is_rejected_before_authentication_service() -> None:
    service = _Service()
    payload = json.loads(_request_body())
    payload["requested_tenant"] = "tenant-attacker-selected"
    body = json.dumps(payload, separators=(",", ":")).encode()

    response = _handle(service, headers=_headers(content_length=len(body)), body=body)

    assert response.status == 400
    assert service.calls == []


@pytest.mark.parametrize(
    ("failure", "status", "body"),
    [
        (
            OidcAuthenticationError("token detail must not escape"),
            401,
            b"authentication required\n",
        ),
        (PermissionError("authority detail must not escape"), 403, b"decision forbidden\n"),
        (
            GitHubPullCodeAdmissionConflict("row detail must not escape"),
            409,
            b"decision conflict\n",
        ),
        (RuntimeError("database path must not escape"), 503, b"decision unavailable\n"),
    ],
)
def test_service_failures_map_to_content_free_http_responses(
    failure: Exception, status: int, body: bytes
) -> None:
    service = _Service(failure)

    response = _handle(service)

    assert response.status == status
    assert response.body == body
    rendered = repr(response)
    assert "must not escape" not in rendered
    assert "synthetic.jwt.token" not in rendered


def test_http_bearer_reaches_verified_identity_and_governed_postgres_append(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    _, _, identity, _ = _artifacts(tmp_path)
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
    oidc = GitHubPullCodeOidcConfigV1(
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
    token = _token(private_key)
    principal = authenticate_github_pull_code_caller_v1(
        token,
        configuration=oidc,
        jwks=jwks,
        now=NOW,
    )
    authority = _authority().model_copy(update={"principal_id": principal.principal_id})
    command = derive_github_pull_code_admission_command_v1(
        identity,
        authority=authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_decision_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    service = GitHubPullCodeOidcDecisionServiceV1(
        GitHubPullCodeGovernedDecisionServiceV1(
            connection_factory,
            authority_reader=lambda: authority,
        ),
        configuration=oidc,
        jwks_issuer=ISSUER,
        jwks_reader=lambda _required_kid: jwks,
        clock=FrozenClock(datetime.fromtimestamp(NOW, tz=UTC)),
    )
    body = _render_request(identity, command)
    handler = GitHubPullCodeOidcHttpHandlerV1(
        GitHubPullCodeOidcHttpConfigV1(enabled=True),
        decisions=service,
    )

    response = handler.handle(
        "POST",
        _PATH,
        _headers(token, content_length=len(body)),
        body,
    )

    assert response.status == 204
    assert (
        PostgresGovernedGitHubPullCodeAdmissionStoreV1(connection_factory)
        .read(identity)
        .decision.active
    )
