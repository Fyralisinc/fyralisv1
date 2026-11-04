import pytest

from fyralis.connectors.mcp.oauth import (
    McpOAuthDiscoveryError,
    discover_mcp_oauth_metadata_v1,
)


def _metadata(url: str) -> dict[str, object]:
    if url.endswith("oauth-protected-resource"):
        return {
            "resource": "https://mcp.slack.test",
            "authorization_servers": ["https://mcp.slack.test"],
            "bearer_methods_supported": ["header"],
            "scopes_supported": ["channels:history", "groups:history"],
            "resource_name": "Slack API",
            "resource_documentation": "https://api.slack.test",
            "tls_client_certificate_bound_access_tokens": False,
        }
    assert url == "https://mcp.slack.test/.well-known/oauth-authorization-server"
    return {
        "issuer": "https://mcp.slack.test",
        "authorization_endpoint": "https://slack.test/oauth/v2_user/authorize",
        "token_endpoint": "https://slack.test/api/oauth.v2.user.access",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "token_endpoint_auth_methods_supported": ["client_secret_post"],
        "code_challenge_methods_supported": ["S256"],
        "scopes_supported": ["channels:history", "groups:history"],
        "authorization_grant_profiles_supported": [
            "urn:ietf:params:oauth:grant-profile:id-jag"
        ],
    }


def test_discovers_protected_resource_and_authorization_server_metadata() -> None:
    requested: list[str] = []

    def get_json(url: str) -> dict[str, object]:
        requested.append(url)
        return _metadata(url)

    result = discover_mcp_oauth_metadata_v1("https://mcp.slack.test/mcp", get_json=get_json)

    assert requested == [
        "https://mcp.slack.test/.well-known/oauth-protected-resource",
        "https://mcp.slack.test/.well-known/oauth-authorization-server",
    ]
    assert result.authorization_server.authorization_endpoint.endswith("v2_user/authorize")
    assert result.authorization_server.token_endpoint.endswith("oauth.v2.user.access")


def test_rejects_identity_drift_and_non_https_resources() -> None:
    def changed_resource(url: str) -> dict[str, object]:
        value = _metadata(url)
        if url.endswith("oauth-protected-resource"):
            value["resource"] = "https://different.test"
        return value

    with pytest.raises(McpOAuthDiscoveryError, match="identity"):
        discover_mcp_oauth_metadata_v1("https://mcp.slack.test/mcp", get_json=changed_resource)
    with pytest.raises(McpOAuthDiscoveryError, match="HTTPS"):
        discover_mcp_oauth_metadata_v1("http://mcp.slack.test/mcp", get_json=_metadata)
