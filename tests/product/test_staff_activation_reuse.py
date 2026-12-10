"""Different channel requests must not duplicate an identical reviewed installation."""

import asyncio
from contextlib import contextmanager

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from tests.app.test_whatsapp_workspace_context_timing import Chat
from tests.product.test_record_followups_http import _host
from tests.product.test_staff_workflow_presets import _COMMANDS, _start
from tests.product.test_workspace_actions import configured
from tests.support.sap_six_workflow_scenario import rows, scenario


@contextmanager
def _pool(url):
    pool = ConnectionPool(
        url, min_size=16, max_size=16, num_workers=1, reset=reset_pool_connection, open=True
    )
    try:
        pool.wait()
        yield pool
    finally:
        pool.close(timeout=30)


def test_six_repeated_reviews_reuse_existing_web_installations(postgres_database_url, tmp_path):
    with _pool(postgres_database_url) as pool:
        pool.wait()
        cases = scenario()["cases"]
        host = _host(pool.connection, tmp_path, cases)
        for case in cases.values():
            for file, table in case["fresh"].items():
                host.source("company-records", file, rows(table))
        principal = host.principals[host.owner]
        api = configured(host)
        chat = Chat(pool.connection, principal, api.ask_application, api.workspace_actions)

        async def journey():
            owner = await host.session(host.owner, shaurya_workspace=True)
            installed = []
            for name, command in _COMMANDS.items():
                preview = (await _start(owner, name, request_id="web-" + name))[
                    "staff_case_preview"
                ]
                first = (
                    await owner(
                        "POST", "/api/work/staff-cases/confirm", {"token": preview["token"]}
                    )
                )[0]
                installed.append(first["subscription_id"])
                message = chat.send(command)
                await asyncio.to_thread(chat.drain)
                pending = chat.row(message).outcome["pending_action"]
                assert pending["operation"] == "preset.confirm"
                assert pending["arguments"]["token"] != first["subscription_id"]
                confirmation = chat.send("Confirm")
                await asyncio.to_thread(chat.drain)
                accepted = chat.row(confirmation)
                assert accepted.outcome["action_receipt"]["result"] == first
                published = accepted.published_at
                chat.admit(confirmation)
                await asyncio.to_thread(chat.drain)
                assert chat.row(confirmation).published_at == published
                assert set(host.work.staff_cases.subscriptions(principal)) == set(installed)
            with pool.connection() as db:
                assert db.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)
                assert db.execute(
                    "SELECT count(*) FROM tool_execution.staff_questions"
                ).fetchone() == (0,)

        asyncio.run(journey())


def test_activation_alias_keeps_pauses_scope_receipts_and_recovery(
    connection_factory,
    tmp_path,
    monkeypatch,
):
    import copy
    from concurrent.futures import ThreadPoolExecutor
    from datetime import timedelta

    import pytest

    from fyralis.app.staff_case_activation import ActivationReviews
    from fyralis.app.staff_cases import StaffCaseSubscription
    from fyralis.tools import canonical_json

    examples = {name: scenario()["cases"][name] for name in ("orders", "collections")}
    host = _host(connection_factory, tmp_path, examples)
    for example in examples.values():
        for file, table in example["fresh"].items():
            host.source("company-records", file, rows(table))
    principal = host.principals[host.owner]
    actions = configured(host).workspace_actions
    owner = actions.presets

    def preview(request, preset="orders"):
        return actions.execute(principal, "preset.preview", {"preset": preset}, request_id=request)[
            "result"
        ]["token"]

    def confirm(token, request):
        return actions.execute(principal, "preset.confirm", {"token": token}, request_id=request)

    a, b = preview("concurrent-a"), preview("concurrent-b")
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda pair: confirm(*pair), [(a, "a"), (b, "b")]))
    first, second = [r["result"] for r in results]
    assert first == second
    sid = first["subscription_id"]
    assert owner.cases.subscriptions(principal) == (sid,)
    for token, receipt in zip((a, b), results, strict=True):
        actions.authorize(principal, "preset.confirm", {"token": token}, receipt)
        tampered = copy.deepcopy(receipt)
        tampered["result"]["subscription_id"] = "foreign-installation"
        with pytest.raises(PermissionError):
            actions.authorize(principal, "preset.confirm", {"token": token}, tampered)
    # Never resume an existing human pause while acknowledging another review.
    monitor = actions.execute(
        principal, "monitor.read", {"subscription_id": sid}, request_id="monitor"
    )["result"]
    actions.execute(
        principal,
        "monitor.control",
        {
            "subscription_id": sid,
            "expected_revision": monitor["revision"],
            "action": "pause",
        },
        request_id="pause",
    )
    c = preview("while-paused")
    assert confirm(c, "ack-paused")["result"] == first
    assert (
        actions.execute(
            principal, "monitor.read", {"subscription_id": sid}, request_id="still-paused"
        )["result"]["state"]
        == "paused"
    )

    # Different explicitly reviewed rules must remain different installations.
    review = owner.reviews.read(principal, a)
    changed = StaffCaseSubscription.model_validate_json(canonical_json(review.plan)).model_copy(
        update={"max_runs": 19}
    )
    token, _ = owner.reviews.preview(
        principal,
        "changed-rules",
        "installed:orders",
        "Review the changed run limit.",
        lambda: (review.method, changed.model_dump(mode="json")),
    )
    with pytest.raises(PermissionError):
        confirm(token, "changed")
    assert owner.cases.subscriptions(principal) == (sid,)
    # A persisted alias must not drift to the other active installation after a pause.
    assert confirm(b, "replay-paused")["result"] == first
    cold = ActivationReviews(connection_factory, host.work.clock.now)
    assert cold.confirm(principal, b, owner.cases) == (sid, review.method)
    with pytest.raises(PermissionError):
        cold.confirm(host.principals["finance"], b, owner.cases)
    with monkeypatch.context() as patch:
        patch.setattr(cold, "clock", lambda: review.expires_at + timedelta(seconds=1))
        with pytest.raises(PermissionError):
            cold.confirm(principal, b, owner.cases)
    # Lose the response after a native subscription commits but before its alias does.
    lost = preview("lost-ack", "collections")
    lost_method = owner.reviews.read(principal, lost).method
    original = owner.cases.activate_review

    def lose_response(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("Interrupted before the activation acknowledgement was saved")

    with monkeypatch.context() as patch:
        patch.setattr(owner.cases, "activate_review", lose_response)
        with pytest.raises(RuntimeError, match="Interrupted"):
            owner.reviews.confirm(principal, lost, owner.cases)
    before = owner.cases.subscriptions(principal)
    assert len(before) == 2
    assert cold.confirm(principal, lost, owner.cases) == (lost, lost_method)
    assert cold.confirm(principal, lost, owner.cases) == (lost, lost_method)
    assert owner.cases.subscriptions(principal) == before
    with connection_factory() as db:
        assert db.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)


def test_legacy_duplicate_monitors_cannot_resume_together(connection_factory, tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    import pytest

    from fyralis.app import MonitorConflict
    from fyralis.app.staff_cases import StaffCaseSubscription
    from fyralis.tools import canonical_json

    case = scenario()["cases"]["orders"]
    host = _host(connection_factory, tmp_path, {"orders": case})
    for file, table in case["fresh"].items():
        host.source("company-records", file, rows(table))
    principal = host.principals[host.owner]
    actions = configured(host).workspace_actions
    owner = actions.presets
    token = actions.execute(principal, "preset.preview", {"preset": "orders"}, request_id="first")[
        "result"
    ]["token"]
    original = actions.execute(principal, "preset.confirm", {"token": token}, request_id="confirm")[
        "result"
    ]["subscription_id"]
    review = owner.reviews.read(principal, token)
    spec = StaffCaseSubscription.model_validate_json(canonical_json(review.plan))
    # Represent a pre-fix historical installation, preserving raw subscribe semantics.
    owner.cases.subscribe(principal, "legacy-copy", spec, expected_method=review.method)

    def control(sid, action, command, revision):
        return actions.execute(
            principal,
            "monitor.control",
            {
                "subscription_id": sid,
                "action": action,
                "expected_revision": revision,
            },
            request_id=command,
        )

    control("legacy-copy", "pause", "retire-legacy-copy", 0)
    with pytest.raises(MonitorConflict, match="identical workflow"):
        control("legacy-copy", "resume", "bad-resume", 1)
    assert (
        actions.execute(
            principal,
            "monitor.read",
            {"subscription_id": "legacy-copy"},
            request_id="still-paused",
        )["result"]["state"]
        == "paused"
    )
    control(original, "pause", "pause-primary", 0)

    def resume(sid):
        try:
            control(sid, "resume", "race-resume-" + sid, 1)
            return "resumed"
        except MonitorConflict:
            return "blocked"

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(resume, (original, "legacy-copy"))) == ["blocked", "resumed"]
    states = [
        actions.execute(
            principal, "monitor.read", {"subscription_id": sid}, request_id="final-" + sid
        )["result"]["state"]
        for sid in (original, "legacy-copy")
    ]
    assert states.count("paused") == 1
    assert len(owner.cases.subscriptions(principal)) == 2
    with connection_factory() as db:
        assert db.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)
