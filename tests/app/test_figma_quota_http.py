"""Typed Figma quota feedback is safe even outside the canary callback paths."""

import pytest

from fyralis.connectors.figma import FigmaQuotaBlocked
from tests.app.test_source_onboarding_machine import _app, _post


@pytest.mark.parametrize(
    "path,operation",
    [("/selection", "select"), ("/activate", "activate"), ("/disconnect", "disconnect")],
)
def test_typed_figma_quota_has_safe_feedback_without_source_callback(monkeypatch, path, operation):
    app, _ = _app([])
    app._source_key = "figma"
    app._canary_failure = lambda: "<script>untrusted stale callback</script>"

    def blocked(**_):
        raise FigmaQuotaBlocked(353149, plan_tier="starter", rate_limit_type="low")

    monkeypatch.setattr(app._bridge, operation, blocked)
    values = dict(csrf_token="csrf", generation="2", resource_id="verified-source-scope")
    response = _post(app, path, values)
    assert response.status == 400 and b"353149" in response.body
    assert b"provider quota" in response.body and b"untrusted stale callback" not in response.body

    def unrelated(**_):
        raise ValueError("not quota; private provider text")

    monkeypatch.setattr(app._bridge, operation, unrelated)
    response = _post(app, path, values)
    assert response.status == 400 and b"353149" not in response.body
    assert b"private provider text" not in response.body
