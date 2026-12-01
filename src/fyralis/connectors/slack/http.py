"""One Slack-owned authentication retry across transport and finite JSON credential failures."""

from collections.abc import Callable, Mapping

from fyralis.connectors.http import (
    SourceAuthenticationError,
    SourceHttpClient,
    SourceJsonResponseV1,
)

_REFRESHABLE = frozenset({"token_expired", "invalid_auth", "token_revoked"})


def get_with_slack_auth_refresh_v1(
    client: SourceHttpClient,
    path: str,
    *,
    query: Mapping[str, str | int] | None = None,
    assert_current_authority: Callable[[], None] | None = None,
) -> SourceJsonResponseV1:
    """Spend the same client's budget; return only the final attempt's exact response bytes.

    Slack commonly reports credential failure as HTTP 200. Permission, account-inactive, unknown
    and malformed responses never trigger refresh. Without a callback, preserve provider JSON for
    the existing source-owned feedback. The transport's automatic 401 retry is disabled here so a
    mixed HTTP/JSON failure cannot consume a second rotating grant within this operation.
    """
    for attempt in range(2):
        if assert_current_authority is not None:
            assert_current_authority()
        try:
            response = client.get(path, query=query, refresh_on_authentication_failure=False)
        except SourceAuthenticationError:
            if assert_current_authority is not None:
                assert_current_authority()
            if attempt or not client.refresh_credential():
                raise
        else:
            if assert_current_authority is not None:
                assert_current_authority()
            error = response.payload.get("error")
            if (
                attempt
                or response.payload.get("ok") is not False
                or type(error) is not str
                or error not in _REFRESHABLE
            ):
                return response
            if not client.refresh_credential():
                return response
    raise AssertionError("Slack authentication retry bound exhausted")


__all__ = ["get_with_slack_auth_refresh_v1"]
