from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

JsonGetter = Callable[[str], dict[str, object]]


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class McpOAuthDiscoveryError(ValueError):
    """A safe OAuth metadata discovery failure."""


@dataclass(frozen=True)
class McpProtectedResourceMetadataV1:
    resource: str
    authorization_servers: tuple[str, ...]
    bearer_methods_supported: tuple[str, ...] = ()
    scopes_supported: tuple[str, ...] = ()
    resource_name: str | None = None
    resource_documentation: str | None = None
    tls_client_certificate_bound_access_tokens: bool | None = None


@dataclass(frozen=True)
class McpAuthorizationServerMetadataV1:
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    response_types_supported: tuple[str, ...]
    grant_types_supported: tuple[str, ...]
    token_endpoint_auth_methods_supported: tuple[str, ...]
    code_challenge_methods_supported: tuple[str, ...] = ()
    scopes_supported: tuple[str, ...] = ()
    authorization_grant_profiles_supported: tuple[str, ...] = ()
    registration_endpoint: str | None = None
    revocation_endpoint: str | None = None
    pushed_authorization_request_endpoint: str | None = None
    client_id_metadata_document_supported: bool | None = None

    def __post_init__(self) -> None:
        if "code" not in self.response_types_supported:
            raise ValueError("MCP authorization server does not support authorization codes")
        if "authorization_code" not in self.grant_types_supported:
            raise ValueError("MCP authorization server does not support authorization-code grants")


@dataclass(frozen=True)
class McpOAuthMetadataV1:
    protected_resource: McpProtectedResourceMetadataV1
    authorization_server: McpAuthorizationServerMetadataV1


def discover_mcp_oauth_metadata_v1(
    server_url: str,
    *,
    get_json: JsonGetter | None = None,
) -> McpOAuthMetadataV1:
    """Discover the OAuth authority for one HTTPS MCP resource.

    Slack does not support dynamic client registration. This function discovers endpoints and
    capabilities only; the caller still supplies its pre-registered client identity.
    """
    resource = _https_resource(server_url)
    origin = _https_origin(resource)
    getter = get_json or _get_json
    protected_raw = _first_metadata(
        getter,
        (
            f"{origin}/.well-known/oauth-protected-resource{urlsplit(resource).path}",
            f"{origin}/.well-known/oauth-protected-resource",
        ),
    )
    protected = McpProtectedResourceMetadataV1(
        resource=_required_string(protected_raw, "resource"),
        authorization_servers=_string_tuple(protected_raw, "authorization_servers", required=True),
        bearer_methods_supported=_string_tuple(protected_raw, "bearer_methods_supported"),
        scopes_supported=_string_tuple(protected_raw, "scopes_supported"),
        resource_name=_optional_string(protected_raw, "resource_name"),
        resource_documentation=_optional_string(protected_raw, "resource_documentation"),
        tls_client_certificate_bound_access_tokens=_optional_bool(
            protected_raw, "tls_client_certificate_bound_access_tokens"
        ),
    )
    protected_identity = protected.resource.rstrip("/")
    if protected_identity not in {resource.rstrip("/"), origin}:
        raise McpOAuthDiscoveryError("MCP protected-resource identity does not match the server")
    if len(protected.authorization_servers) != 1:
        raise McpOAuthDiscoveryError("MCP resource did not declare one authorization server")
    authorization_issuer = _https_resource(protected.authorization_servers[0])
    authorization_origin = _https_origin(authorization_issuer)
    authorization_raw = _first_metadata(
        getter,
        (
            f"{authorization_issuer.rstrip('/')}/.well-known/oauth-authorization-server",
            f"{authorization_origin}/.well-known/oauth-authorization-server",
        ),
    )
    authorization = McpAuthorizationServerMetadataV1(
        issuer=_required_string(authorization_raw, "issuer"),
        authorization_endpoint=_required_string(authorization_raw, "authorization_endpoint"),
        token_endpoint=_required_string(authorization_raw, "token_endpoint"),
        response_types_supported=_string_tuple(
            authorization_raw, "response_types_supported", required=True
        ),
        grant_types_supported=_string_tuple(
            authorization_raw, "grant_types_supported", required=True
        ),
        token_endpoint_auth_methods_supported=_string_tuple(
            authorization_raw, "token_endpoint_auth_methods_supported", required=True
        ),
        code_challenge_methods_supported=_string_tuple(
            authorization_raw, "code_challenge_methods_supported"
        ),
        scopes_supported=_string_tuple(authorization_raw, "scopes_supported"),
        authorization_grant_profiles_supported=_string_tuple(
            authorization_raw, "authorization_grant_profiles_supported"
        ),
        registration_endpoint=_optional_string(authorization_raw, "registration_endpoint"),
        revocation_endpoint=_optional_string(authorization_raw, "revocation_endpoint"),
        pushed_authorization_request_endpoint=_optional_string(
            authorization_raw, "pushed_authorization_request_endpoint"
        ),
        client_id_metadata_document_supported=_optional_bool(
            authorization_raw, "client_id_metadata_document_supported"
        ),
    )
    if authorization.issuer.rstrip("/") != authorization_issuer.rstrip("/"):
        raise McpOAuthDiscoveryError("MCP authorization-server identity changed during discovery")
    _https_origin(authorization.authorization_endpoint)
    _https_origin(authorization.token_endpoint)
    for endpoint in (
        authorization.registration_endpoint,
        authorization.revocation_endpoint,
        authorization.pushed_authorization_request_endpoint,
    ):
        if endpoint is not None:
            _https_origin(endpoint)
    return McpOAuthMetadataV1(
        protected_resource=protected,
        authorization_server=authorization,
    )


def _https_origin(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise McpOAuthDiscoveryError("MCP OAuth URLs must use credential-free HTTPS origins")
    port = f":{parsed.port}" if parsed.port is not None else ""
    return f"https://{parsed.hostname}{port}"


def _https_resource(value: str) -> str:
    parsed = urlsplit(value)
    origin = _https_origin(value)
    if parsed.fragment:
        raise McpOAuthDiscoveryError("MCP OAuth URLs cannot contain fragments")
    path = parsed.path.rstrip("/")
    return f"{origin}{path}"


def _first_metadata(getter: JsonGetter, candidates: tuple[str, ...]) -> dict[str, object]:
    attempted: set[str] = set()
    last_error: Exception | None = None
    for candidate in candidates:
        if candidate in attempted:
            continue
        attempted.add(candidate)
        try:
            return getter(candidate)
        except (McpOAuthDiscoveryError, KeyError, OSError) as error:
            last_error = error
    raise McpOAuthDiscoveryError("MCP OAuth metadata request failed") from last_error


def _required_string(value: dict[str, object], field: str) -> str:
    raw = value.get(field)
    if type(raw) is not str or not raw.strip() or len(raw) > 4096:
        raise McpOAuthDiscoveryError("MCP OAuth metadata omitted a required string")
    return raw


def _optional_string(value: dict[str, object], field: str) -> str | None:
    raw = value.get(field)
    if raw is None:
        return None
    if type(raw) is not str or not raw.strip() or len(raw) > 4096:
        raise McpOAuthDiscoveryError("MCP OAuth metadata contained a malformed string")
    return raw


def _string_tuple(
    value: dict[str, object], field: str, *, required: bool = False
) -> tuple[str, ...]:
    raw = value.get(field)
    if raw is None and not required:
        return ()
    if (
        type(raw) is not list
        or not raw
        or any(type(item) is not str or not item.strip() or len(item) > 4096 for item in raw)
    ):
        raise McpOAuthDiscoveryError("MCP OAuth metadata contained a malformed string array")
    return tuple(raw)


def _optional_bool(value: dict[str, object], field: str) -> bool | None:
    raw = value.get(field)
    if raw is None:
        return None
    if type(raw) is not bool:
        raise McpOAuthDiscoveryError("MCP OAuth metadata contained a malformed boolean")
    return raw


def _get_json(url: str) -> dict[str, object]:
    request = Request(url, headers={"Accept": "application/json"}, method="GET")
    try:
        with build_opener(ProxyHandler({}), _NoRedirects()).open(request, timeout=15) as response:
            body = response.read(1_048_577)
    except OSError as error:
        raise McpOAuthDiscoveryError("MCP OAuth metadata request failed") from error
    if len(body) > 1_048_576:
        raise McpOAuthDiscoveryError("MCP OAuth metadata exceeded the byte bound")
    try:
        value = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise McpOAuthDiscoveryError("MCP OAuth metadata was not valid JSON") from error
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise McpOAuthDiscoveryError("MCP OAuth metadata was not a JSON object")
    return value
