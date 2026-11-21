"""Long Figma quota delays are safe actionable failures, never automatic retry budgets."""

import pytest
from pydantic import SecretStr

from fyralis.connectors.figma import native
from fyralis.connectors.http import SourceHttpLimitsV1
from tests.app.test_figma_grafana_sdk_native_transport_postgres import HttpOpener
from tests.connectors.test_figma_native import authority


@pytest.mark.parametrize("surface", ("file", "discovery", "webhook"))
def test_real_long_quota_headers_remain_distinct_from_credentials_and_short_retry(
    monkeypatch, surface
):
    opener = HttpOpener(
        [
            (
                429,
                {
                    "Retry-After": "353149",
                    "X-Figma-Plan-Tier": "starter",
                    "X-Figma-Rate-Limit-Type": "low",
                    "X-Figma-Upgrade-Link": "https://untrusted.example/token",
                },
                b'{"private":"must not appear"}',
            )
        ]
    )
    monkeypatch.setattr(native, "build_opener", lambda *_: opener)
    with pytest.raises(native.FigmaError) as caught:
        if surface == "file":
            native.FigmaClientV1(authority(enabled=True), lambda _: SecretStr("synthetic")).read(
                native.FigmaReadV1(kind="file", resource_id="Selected", cycle_id="a" * 32)
            )
        elif surface == "discovery":
            native.discover_figma_folders_v1(
                SecretStr("synthetic"), team_ids=("Team",), folder_ids=()
            )
        else:
            native.FigmaWebhookClientV1(SecretStr("synthetic"))._request(
                "/v2/webhooks", method="GET"
            )
    error = caught.value
    assert type(error).__name__ == "FigmaQuotaBlocked"
    assert error.retry_after_seconds == 353149
    assert error.plan_tier == "starter" and error.rate_limit_type == "low"
    assert "quota" in str(error).lower() and "353149" in str(error)
    assert "untrusted" not in str(error) and "private" not in str(error)
    assert not isinstance(error, native.FigmaRetryLater)
    assert SourceHttpLimitsV1().max_retry_after_seconds == 60
    assert len(opener.requests) == 1


@pytest.mark.parametrize(
    "status,value",
    [
        (429, None),
        (429, "-1"),
        (429, "NaN"),
        (429, " 353149"),
        (429, "2678401"),
        (429, "9" * 100),
        (503, "353149"),
    ],
)
def test_invalid_or_excessive_deadline_remains_guarded_not_quota(status, value):
    with pytest.raises(native.FigmaError) as caught:
        native._figma_retry_after(status, value)
    assert type(caught.value) is native.FigmaError


def test_quota_enums_ignore_untrusted_headers_and_existing_short_retry_bound_is_unchanged():
    with pytest.raises(native.FigmaQuotaBlocked) as caught:
        native._figma_retry_after(
            429,
            "353149",
            plan_tier="<script>private</script>",
            rate_limit_type="https://untrusted.example/",
        )
    assert caught.value.plan_tier is caught.value.rate_limit_type is None
    assert "private" not in str(caught.value) and "untrusted" not in str(caught.value)
    assert native._figma_retry_after(429, "60") == 60
    assert native._figma_retry_after(503, None) == 0
    assert SourceHttpLimitsV1().max_retry_after_seconds == 60


@pytest.mark.parametrize("status,header", [(429, "45"), (401, None), (403, None)])
def test_short_retry_and_authentication_errors_keep_their_existing_classification(
    monkeypatch, status, header
):
    opener = HttpOpener([(status, {} if header is None else {"Retry-After": header}, b"{}")])
    monkeypatch.setattr(native, "build_opener", lambda *_: opener)
    with pytest.raises(native.FigmaError) as caught:
        native.FigmaClientV1(authority(enabled=True), lambda _: SecretStr("synthetic")).read(
            native.FigmaReadV1(kind="file", resource_id="Selected", cycle_id="a" * 32)
        )
    assert not isinstance(caught.value, native.FigmaQuotaBlocked)
    if status == 429:
        assert isinstance(caught.value, native.FigmaRetryLater)
        assert caught.value.retry_after_seconds == 45
    else:
        assert type(caught.value) is native.FigmaError
