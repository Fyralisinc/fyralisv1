import json

import psycopg
import pytest

from fyralis.app.runtime_settings import RuntimeSettings, SettingsDocument
from scripts import run_current
from tests.support.goal_ask_correction_loop import environment


def test_configured_goal_watch_expires_without_dispatching_learning_or_models(
    postgres_database_url, tmp_path, monkeypatch
):
    settings = RuntimeSettings()
    settings = settings.model_copy(
        update={
            "automation": settings.automation.model_copy(
                update={
                    "enabled": True,
                    "run_learning": False,
                    "run_work": False,
                    "lifetime_seconds": 1,
                    "poll_seconds": 5,
                }
            )
        }
    )
    path = tmp_path / "pilot.json"
    path.write_text(SettingsDocument(settings=settings).model_dump_json())
    receipts = tmp_path / "watch"
    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    clock, sleeps = [0.0], []
    monkeypatch.setattr(run_current.time, "monotonic", lambda: clock[0])

    def sleep(seconds):
        sleeps.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(run_current.time, "sleep", sleep)

    def forbidden(*args, **kwargs):
        raise AssertionError("Idle Goal maintenance must not contact a provider")

    monkeypatch.setattr(run_current, "_run_process", forbidden)
    assert (
        run_current.main(
            [
                "refresh-gaps",
                "--watch",
                "--authorize-live",
                "--tenant",
                "goal-pilot",
                "--principal",
                "operator",
                "--gap-owner-object-id",
                "owner",
                "--runtime-settings",
                str(path),
                "--receipts",
                str(receipts),
                "--max-calls",
                "1",
            ]
        )
        == 0
    )
    assert sleeps == [1]
    assert json.loads((receipts / "stopped.json").read_text()) == {
        "status": "stopped",
        "reason": "polling_lifetime_elapsed",
    }
    assert len(list(receipts.glob("poll-*.json"))) == 1
    configured = json.loads((receipts / "configuration.json").read_text())
    assert configured["goal_watch_seconds"] == 1 and configured["goal_poll_seconds"] == 5
    assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == 0
    with psycopg.connect(postgres_database_url) as conn:
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.background_learning_jobs"
        ).fetchone() == (0,)


def test_disabled_profile_cannot_start_goal_watch_or_create_a_new_allowance(tmp_path):
    path = tmp_path / "pilot.json"
    path.write_text(SettingsDocument().model_dump_json())
    receipts = tmp_path / "denied"
    with pytest.raises(SystemExit, match="2"):
        run_current.main(
            [
                "refresh-gaps",
                "--watch",
                "--authorize-live",
                "--tenant",
                "goal-pilot",
                "--principal",
                "operator",
                "--gap-owner-object-id",
                "owner",
                "--runtime-settings",
                str(path),
                "--receipts",
                str(receipts),
            ]
        )
    assert not receipts.exists()


def test_native_goal_failure_stops_next_and_explicit_recovery_completes(
    connection_factory, tenant, instant, monkeypatch
):
    env = environment(connection_factory, tenant, instant)
    before = env.protected()
    next_calls = []
    monkeypatch.setattr(
        env.runtime.goal_next, "maintain", lambda *a, **kw: next_calls.append(kw) or (0, 0)
    )
    original = env.model.deliberate

    def broken(_):
        raise RuntimeError("Controlled author failure before assessment publication")

    monkeypatch.setattr(env.model, "deliberate", broken)
    failed = env.runtime.goal_gap_worker.run_once(
        env.viewer, goal_ids=(env.goal.goal_id,), stop_on_failure=True
    )
    assert failed.failed == failed.processed == 1 and not next_calls
    with connection_factory() as conn:
        rows = conn.execute(
            "SELECT refresh_id,status FROM semantic_runs.goal_gap_refreshes "
            "WHERE tenant_id=%s AND refresh_id=canonical_refresh_id",
            (str(tenant),),
        ).fetchall()
    assert len(rows) == 1 and rows[0][1] == "failed"
    monkeypatch.setattr(env.model, "deliberate", original)
    recovered = env.runtime.goal_gaps.refresh(
        env.viewer, env.goal.goal_id, "explicit-author-restored"
    )
    assert recovered.status == "completed"
    assert recovered.refresh_id != rows[0][0]
    assert (
        env.runtime.goal_gaps.inspect_refresh(env.viewer, env.goal.goal_id, rows[0][0]).status
        == "failed"
    )
    current = env.runtime.goal_gaps.get(env.viewer, env.goal.goal_id)
    assert current.current_gap.freshness == "current"
    assert current.current_gap.conditions[0].status == "unknown"
    assert env.protected() == before
