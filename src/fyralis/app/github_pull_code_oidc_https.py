"""Strict credential-free HTTPS transport for OIDC discovery and signing keys."""

import ssl
from typing import Literal
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from fyralis.app.github_pull_code_oidc_discovery import (
    OidcHttpResponseV1,
    _validated_https_url,
)
from fyralis.foundation import Contract

_MAXIMUM_RESPONSE_BYTES_V1 = 1_048_576
_USER_AGENT_V1 = "Fyralis-OIDC-Discovery/1"


class OidcHttpsTransportError(Exception):
    """Content-free OIDC network-boundary failure."""


class GitHubPullCodeOidcHttpsConfigV1(Contract):
    schema_version: Literal["github-pull-code-oidc-https-config-v1"] = (
        "github-pull-code-oidc-https-config-v1"
    )
    enabled: bool = False


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class OidcUrlLibHttpsTransportV1:
    """Perform one bounded verified HTTPS GET without ambient proxy authority."""

    def __init__(
        self,
        configuration: GitHubPullCodeOidcHttpsConfigV1,
        *,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        if type(configuration) is not GitHubPullCodeOidcHttpsConfigV1:
            raise TypeError("OIDC HTTPS transport requires exact configuration")
        self._configuration = GitHubPullCodeOidcHttpsConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        context = ssl_context or ssl.create_default_context()
        if ssl_context is None:
            context.minimum_version = ssl.TLSVersion.TLSv1_2
        if type(context) is not ssl.SSLContext:
            raise TypeError("OIDC HTTPS transport requires an SSL context")
        if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
            raise ValueError("OIDC HTTPS requires certificate and hostname verification")
        if ssl_context is not None and context.minimum_version < ssl.TLSVersion.TLSv1_2:
            raise ValueError("OIDC HTTPS requires TLS 1.2 or newer")
        self._opener = build_opener(
            ProxyHandler({}),
            HTTPSHandler(context=context),
            _NoRedirects(),
        )

    def fetch(
        self, url: str, *, timeout_seconds: int, maximum_body_bytes: int
    ) -> OidcHttpResponseV1:
        try:
            if not self._configuration.enabled:
                raise ValueError("disabled")
            if type(url) is not str:
                raise TypeError("URL")
            _validated_https_url(url)
            if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 10:
                raise ValueError("timeout")
            if (
                type(maximum_body_bytes) is not int
                or not 1 <= maximum_body_bytes <= _MAXIMUM_RESPONSE_BYTES_V1
            ):
                raise ValueError("response bound")
            request = Request(
                url,
                method="GET",
                headers={
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                    "User-Agent": _USER_AGENT_V1,
                },
            )
            with self._opener.open(request, timeout=timeout_seconds) as response:
                lengths = response.headers.get_all("Content-Length", [])
                if len(lengths) > 1:
                    raise ValueError("content length")
                if lengths:
                    length = lengths[0]
                    if not length.isascii() or not length.isdigit():
                        raise ValueError("content length")
                    if int(length) > maximum_body_bytes:
                        raise ValueError("response bound")
                body = response.read(maximum_body_bytes + 1)
                if len(body) > maximum_body_bytes:
                    raise ValueError("response bound")
                content_type = response.headers.get("Content-Type")
                if not content_type:
                    raise ValueError("content type")
                return OidcHttpResponseV1(
                    status_code=response.status,
                    final_url=response.geturl(),
                    content_type=content_type,
                    body=body,
                )
        except Exception:
            raise OidcHttpsTransportError("OIDC HTTPS request failed") from None
