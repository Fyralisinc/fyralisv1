"""Truthful mounted explanation for a native onboarding contract that cannot verify authority."""

from __future__ import annotations

import html
from collections.abc import Mapping

from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse


class UnavailableSourceOnboardingHttpApp:
    def __init__(self, *, source_key: str, source_name: str, reason: str) -> None:
        if not source_key.strip() or not source_name.strip() or not reason.strip():
            raise ValueError("unavailable source onboarding explanation is incomplete")
        self._source_key = source_key
        self._source_name = source_name
        self._reason = reason

    def allows_unauthenticated(self, _method: str, _path: str) -> bool:
        return False

    def handle(
        self,
        method: str,
        path: str,
        _headers: Mapping[str, str],
        _body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse:
        del csrf_token
        if method != "GET" or path != "/":
            return SourceOnboardingAdminHttpResponse(
                409,
                {"Content-Type": "text/plain; charset=utf-8"},
                b"source onboarding is unavailable\n",
            )
        body = (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Fyralis — {html.escape(self._source_name)} setup</title></head><body>"
            f'<p><a href="/sources/{html.escape(self._source_key, quote=True)}">'
            f"Back to {html.escape(self._source_name)}</a></p>"
            f"<h1>{html.escape(self._source_name)} onboarding is blocked</h1>"
            f"<p>{html.escape(self._reason)}</p>"
            "<p>No credential has been requested or stored.</p></body></html>"
        ).encode()
        return SourceOnboardingAdminHttpResponse(
            200, {"Content-Type": "text/html; charset=utf-8"}, body
        )


__all__ = ["UnavailableSourceOnboardingHttpApp"]
