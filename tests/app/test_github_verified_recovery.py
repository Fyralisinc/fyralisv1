import json

import pytest

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_github_runtime import compose_github_source_onboarding_runtime_v1
from fyralis.connectors.github.policy import GITHUB_NATIVE_WEBHOOK_EVENTS_V1
from fyralis.foundation import FrozenClock
from tests.app.test_source_onboarding_github_runtime import (
    NOW,
    ORIGIN,
    _config,
    _Opener,
    _post,
    _repositories,
    _token,
    _work_page,
)


def installation(**changes):
    value = {
        "id": 2001,
        "app_id": 1001,
        "account": {"id": 3001, "login": "atlas", "type": "Organization"},
        "repository_selection": "selected",
        "suspended_at": None,
        "permissions": {
            "contents": "read",
            "issues": "read",
            "metadata": "read",
            "pull_requests": "read",
        },
        "events": list(GITHUB_NATIVE_WEBHOOK_EVENTS_V1),
    }
    return json.dumps([{**value, **changes}]).encode()


@pytest.mark.parametrize(
    "denial", ["suspended", "changed_installation", "expired", "scope_removed"]
)
def test_verified_recovery_http_native_reads_new_canary_and_durable_restart(
    connection_factory, tmp_path, denial
):
    config = _config(tmp_path)
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id="tenant-atlas")
    opener = _Opener([_token((501, 902)), _repositories((501, 902)), _token((501,)), _work_page()])

    def compose():
        return compose_github_source_onboarding_runtime_v1(
            config,
            origin=ORIGIN,
            store=store,
            opener=opener,
            clock=FrozenClock(NOW),
            sleep=lambda _: None,
        )

    app = compose()
    for path, fields in [
        ("/connect", {}),
        ("/selection", {"repository_id": "501"}),
        ("/canary", {}),
        ("/ready", {}),
        ("/activate", {}),
    ]:
        _post(app.mounted_app, path, **fields)
    lifecycle = app.binding.lifecycle
    lifecycle.require_action(installation_generation=2)
    old_receipts = lifecycle.receipts
    old_canary = list(config.disabled_authority_path.parent.glob("github-canary-2/**/*"))
    assert old_canary
    # ACTION_REQUIRED construction performs no provider reads or automatic resume.
    app = compose()
    assert not opener.outcomes
    page = app.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Verify existing installation for recovery" in page.body
    bad = {
        "suspended": [installation(suspended_at="2026-11-14T00:00:00Z")],
        "changed_installation": [installation(id=2002)],
        "expired": [(401, b"{}")],
        "scope_removed": [installation(), _token((501, 902)), _repositories((902,))],
    }
    opener.outcomes.extend(bad[denial])
    denied = app.mounted_app.handle(
        "POST",
        "/recover",
        {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
        b"csrf_token=csrf&generation=2",
        csrf_token="csrf",
    )
    assert denied.status == 400
    assert (
        store.load(
            connector_installation_id="github-atlas", installation_generation=2
        ).snapshot.state
        is SourceConnectionStateV1.ACTION_REQUIRED
    )
    opener.outcomes.extend([installation(), _token((501, 902)), _repositories((501, 902))])
    _post(app.mounted_app, "/recover")
    assert app.binding.lifecycle.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
    assert app.binding.lifecycle.snapshot.canary_item_count is None
    # Restart reconstructs the persisted reverified state and original reviewed scope.
    opener.outcomes.extend([_token((501, 902)), _repositories((501, 902))])
    app = compose()
    opener.outcomes.extend([_token((501,)), _work_page()])
    before = len(opener.requests)
    _post(app.mounted_app, "/canary")
    assert any("/issues?" in r.full_url for r in opener.requests[before:])
    assert list(config.disabled_authority_path.parent.glob("github-canary-2-recovery-*"))
    assert app.binding.lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
    _post(app.mounted_app, "/ready")
    reviewed_page = app.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"1,000,000 bytes retain metadata only" in reviewed_page.body
    assert b"GitHub file access documentation" in reviewed_page.body
    _post(app.mounted_app, "/activate")
    restored = store.load(connector_installation_id="github-atlas", installation_generation=2)
    assert restored.snapshot.state is SourceConnectionStateV1.ACTIVE
    assert restored.snapshot.selected_scope_ids == ("501",)
    assert restored.receipts[: len(old_receipts)] == old_receipts
    assert not opener.outcomes
