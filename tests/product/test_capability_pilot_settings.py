import json
import sys

from fyralis.app.runtime_settings import RuntimeSettings, SettingsDocument
from fyralis.objects import ObjectKind
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.product.test_browser_product_e2e import invoke
from tests.retrieval.conftest import register_object


def test_multi_operator_host_uses_same_profile_and_explicit_manager_grant(
    maintained, tmp_path, monkeypatch
):
    from scripts import serve_capability_pilot as pilot

    fixture, _, reader, goal = maintained
    actor = register_object(
        fixture.objects, reader.tenant_id, "Pilot operator", "operator", kind=ObjectKind.PERSON
    )
    with fixture.connect() as c:
        database = c.info.dbname
    token = tmp_path / "operator.token"
    token.write_text("capability-settings-secret-0123456789")
    config = pilot.Pilot(
        database=database,
        company="Fixture",
        provider_object_id=goal.owner_object_id,
        learning_principal=reader,
        operators=(
            pilot.Operator(
                principal=reader,
                actor_object_id=actor.object_id,
                roles=frozenset({"request"}),
                secret_file=token,
                manage_runtime_settings=True,
            ),
        ),
    )
    config_path = tmp_path / "operators.json"
    config_path.write_text(config.model_dump_json())
    settings = RuntimeSettings()
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(SettingsDocument(settings=settings).model_dump_json())
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>fixture</html>")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pilot",
            "--config",
            str(config_path),
            "--static-root",
            str(static),
            "--runtime-settings",
            str(settings_path),
            "--receipts",
            str(tmp_path / "calls"),
            "--max-calls",
            "2",
        ],
    )
    captured = {}
    original = pilot.compose_runtime

    def compose(connect, provider, **kwargs):
        runtime = original(connect, provider, **kwargs)
        captured.update(runtime=runtime, provider=provider)
        return runtime

    monkeypatch.setattr(pilot, "compose_runtime", compose)
    monkeypatch.setattr(pilot.uvicorn, "run", lambda app, **kwargs: captured.update(host=app))
    pilot.main()
    runtime = captured["runtime"]
    assert runtime.runtime_settings.permitted(reader)
    assert not runtime.runtime_settings.permitted(
        reader.model_copy(update={"principal_id": "other"})
    )
    assert runtime.learning_worker.batches_per_learning == 10
    assert runtime.learning_worker._goal_review is None
    assert captured["provider"].config.timeout_seconds == settings.provider.timeout_seconds
    status, _, body = invoke(
        captured["host"],
        method="POST",
        path="/api/session",
        headers=(
            (b"origin", b"http://127.0.0.1:5176"),
            (b"authorization", ("Bearer " + token.read_text()).encode()),
        ),
    )
    assert status == 201 and json.loads(body)["operations"]["runtime_settings"]
    assert json.loads((tmp_path / "calls" / "usage.json").read_text())["physical_calls"] == 0
