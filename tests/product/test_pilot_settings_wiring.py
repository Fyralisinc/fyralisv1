import json
import sys

from fyralis.app.runtime_settings import RuntimeSettings, SettingsDocument
from fyralis.objects import ObjectKind
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.product.test_browser_product_e2e import invoke
from tests.retrieval.conftest import register_object


def test_actual_host_applies_saved_defaults_to_all_stages_and_sealed_allowance(
    maintained, tmp_path, monkeypatch
):
    from scripts import serve_company_preview as preview

    fixture, _, reader, goal = maintained
    actor = register_object(
        fixture.objects, reader.tenant_id, "Pilot manager", "pilot-manager", kind=ObjectKind.PERSON
    )
    settings = RuntimeSettings()
    for stage, rounds in zip(settings.semantics, [1, 2, 3, 4], strict=True):
        settings.semantics[stage]["max_search_rounds"] = rounds
        settings.semantics[stage]["search_max_results"] = 17
    settings = settings.model_copy(
        update={
            "provider": settings.provider.model_copy(
                update={
                    "native_context_characters": 25_000,
                    "native_tool_calls": 41,
                    "timeout_seconds": 73,
                    "response_bytes": 9000,
                    "input_bytes": 900_000,
                    "input_tokens": 90_000,
                }
            ),
            "assimilation": settings.assimilation.model_copy(
                update={"batch_size": 12, "max_attempts": 3}
            ),
        }
    )
    path = tmp_path / "pilot.json"
    path.write_text(SettingsDocument(settings=settings).model_dump_json())
    token = tmp_path / "operator.token"
    token.write_text("pilot-startup-settings-secret-0123456789")
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>fixture</html>")
    with fixture.connect() as c:
        database = c.info.dbname
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "preview",
            "--database",
            database,
            "--tenant",
            str(reader.tenant_id),
            "--principal",
            str(reader.principal_id),
            "--company",
            "Fixture",
            "--static-root",
            str(static),
            "--token-file",
            str(token),
            "--runtime-settings",
            str(path),
            "--manage-runtime-settings",
            "--authorize-ask",
            "--reasoning-effort",
            "high",
            "--authorize-company",
            "--actor-object-id",
            str(actor.object_id),
            "--write-owner-object-id",
            str(goal.owner_object_id),
            "--max-calls",
            "2",
            "--receipts",
            str(tmp_path / "calls"),
        ],
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    captured = {}
    original = preview.compose_runtime

    def compose(connect, model, **kwargs):
        runtime = original(connect, model, **kwargs)
        captured.update(runtime=runtime, model=model)
        return runtime

    monkeypatch.setattr(preview, "compose_runtime", compose)
    monkeypatch.setattr(preview.uvicorn, "run", lambda app, **k: captured.update(host=app))
    preview.main()
    runtime, model = captured["runtime"], captured["model"]
    assert model.config.native_tool_calls == 41 and model.config.timeout_seconds == 73
    assert model.config.response_bytes == 9000
    assert runtime.answering.product_config.max_search_rounds == 2
    assert runtime.goal_gaps._config.max_search_rounds == 3
    assert runtime.learning_worker._loop._config.max_search_rounds == 4
    assert runtime.learning_worker.batches_per_learning == 10
    assert runtime.learning_worker._identity_review is None
    assert runtime.learning_worker._goal_review is None
    assert runtime.runtime_settings.active.settings == settings
    assert runtime.answering.product_config.native_context_characters == 25_000
    assert runtime.assimilation.batch_target_size == 12
    assert runtime.assimilation._max_attempts == 3
    assert runtime.config.max_search_rounds == 1
    assert runtime.learning_worker._loop._config.provider_id == "codex-cli"
    assert runtime.learning_worker._loop._config.model_version == f"{model.config.model}:high"
    assert model.config.reasoning_effort == "high"
    assert runtime.learning_worker.execution_profile["provider"]["native_tool_calls"] == 41
    assert json.loads((tmp_path / "calls" / "allowance.json").read_text()) == {
        "calls": 2,
        "input_bytes": 900_000,
        "input_tokens": 90_000,
    }
    assert json.loads((tmp_path / "calls" / "usage.json").read_text())["physical_calls"] == 0
    # Exercise the composed product route through its actual browser/session wrapper.
    origin = b"http://127.0.0.1:5174"
    status, headers, body = invoke(
        captured["host"],
        method="POST",
        path="/api/session",
        headers=((b"origin", origin), (b"authorization", ("Bearer " + token.read_text()).encode())),
    )
    session = json.loads(body)
    assert status == 201 and session["operations"]["runtime_settings"]
    safe = (
        (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
        (b"origin", origin),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
    )
    status, _, body = invoke(
        captured["host"],
        method="PATCH",
        path="/api/runtime-settings",
        headers=safe,
        body={"expected_revision": 0, "changes": {"semantics.ask.max_search_rounds": 3}},
    )
    assert status == 200 and json.loads(body)["restart_required"]
    assert runtime.answering.product_config.max_search_rounds == 2
    assert runtime.runtime_settings.active.settings.automation.enabled is False
