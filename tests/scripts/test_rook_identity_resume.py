"""Exercise the actual source-only runner against PostgreSQL without any provider calls."""

import json
import sys

import psycopg
from psycopg import sql

from fyralis.objects import IdentityOutput
from scripts import run_rook_identity as runner


def test_old_adapter_checkpoint_is_rejected_before_database_access(tmp_path, monkeypatch):
    import pytest

    (tmp_path / "checkpoint.json").write_text(json.dumps({"status": "paused"}))
    monkeypatch.setattr(
        sys, "argv", ["run_rook_identity", "--live", "--limit", "1", "--resume", str(tmp_path)]
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("must not access the preserved database")

    monkeypatch.setattr(runner.psycopg, "connect", forbidden)
    with pytest.raises(RuntimeError, match="immutable Evidence metadata"):
        runner.main()
    assert json.loads((tmp_path / "checkpoint.json").read_text()) == {"status": "paused"}


def test_user_interrupt_records_pause_and_retains_owned_database(monkeypatch):
    class Interrupted:
        model_version = "provider-free-interrupt-control"

        def __init__(self, directory, cap):
            self.calls = 0

        def identify(self, context):
            self.calls += 1
            raise KeyboardInterrupt

    monkeypatch.setattr(runner, "RecordedModel", Interrupted)
    monkeypatch.setattr(sys, "argv", ["run_rook_identity", "--live", "--limit", "2"])
    before = set(runner.Path("artifacts/rook-identity").glob("*/checkpoint.json"))
    try:
        assert runner.main() == 1
        (path,) = set(runner.Path("artifacts/rook-identity").glob("*/checkpoint.json")) - before
        checkpoint = json.loads(path.read_text())
        assert checkpoint["status"] == "paused" and not checkpoint["database_removed"]
        attempt = runner.Path(checkpoint["attempt"]) / "receipt.json"
        assert json.loads(attempt.read_text())["status"] == "paused"
    finally:
        for path in set(runner.Path("artifacts/rook-identity").glob("*/checkpoint.json")) - before:
            name = json.loads(path.read_text())["database"]
            with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
                admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name)))


def test_failed_run_resumes_without_reprocessing_prefix(monkeypatch):
    seen = []

    class Model:
        model_version = "provider-free-resume-test"
        fail = True

        def __init__(self, directory, cap):
            self.directory = directory
            self.calls = 0

        def identify(self, context):
            self.calls += 1
            seen.append(context.trigger.text)
            if "[00:00]" in context.trigger.text and self.fail:
                raise RuntimeError("injected outage")
            return IdentityOutput(proposals=())

    monkeypatch.setattr(runner, "RecordedModel", Model)
    monkeypatch.setattr(sys, "argv", ["run_rook_identity", "--live", "--limit", "3"])
    before = set(runner.Path("artifacts/rook-identity").glob("*/checkpoint.json"))
    # Fail on the second model call, independently of source content.
    identify = Model.identify

    def fail_second(self, context):
        if self.calls == 1 and Model.fail:
            self.calls += 1
            seen.append(context.trigger.text)
            raise RuntimeError("injected outage")
        return identify(self, context)

    monkeypatch.setattr(Model, "identify", fail_second)
    assert runner.main() == 1
    (checkpoint_path,) = (
        set(runner.Path("artifacts/rook-identity").glob("*/checkpoint.json")) - before
    )
    checkpoint = json.loads(checkpoint_path.read_text())
    try:
        assert len(checkpoint["records"]) == 2
        assert checkpoint["database_removed"] is False
        Model.fail = False
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "run_rook_identity",
                "--live",
                "--limit",
                "3",
                "--resume",
                str(checkpoint_path.parent),
            ],
        )
        assert runner.main() == 0
        final = json.loads(checkpoint_path.read_text())
        assert len(final["records"]) == 3
        assert final["model_calls"] == 1
        assert final["total_model_calls"] == 3
        assert final["database_removed"]
        assert all(row["replay_extra_calls"] == 0 for row in final["records"])
        assert len(list(checkpoint_path.parent.glob("attempt-*/receipt.json"))) == 2
        assert len(seen) == 3 and seen[1] == seen[2]
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(checkpoint["database"]))
            )
