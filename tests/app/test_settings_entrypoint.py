import json

from fyralis.app import compose_runtime
from fyralis.app.runtime_settings import RuntimeSettings, SettingsDocument
from fyralis.semantic_loop import RunCapability
from scripts.run_current import main


def test_maintenance_reads_same_settings_without_dispatch_or_implicit_authorization(
    tmp_path, capsys, monkeypatch
):
    monkeypatch.delenv("FYRALIS_DATABASE_URL", raising=False)
    settings = RuntimeSettings()
    settings.semantics["learning"]["max_search_rounds"] = 2
    path = tmp_path / "pilot.json"
    path.write_text(SettingsDocument(settings=settings).model_dump_json())
    assert main(["inspect", "--tenant", "fixture", "--runtime-settings", str(path)]) == 0
    selection = json.loads(capsys.readouterr().out)
    assert "10-batch trigger" in selection["learning"]
    assert (
        selection["runtime_settings"]["settings"]["semantics"]["learning"]["max_search_rounds"] == 2
    )
    assert (
        selection["conversation_allowances"]["reported_input_tokens"]
        == settings.provider.input_tokens
    )
    assert selection["provider"]["native_tool_calls"] == settings.provider.native_tool_calls
    assert not (tmp_path / "pilot.json.lock").exists()


def test_no_profile_retains_normalized_stage_configuration_without_io():
    def connect():
        raise AssertionError("Composition must not dispatch or access a database")

    runtime = compose_runtime(
        connect,
        object(),
        normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
    )
    assert runtime.answering.product_config == runtime.config
    assert runtime.scientific_learning_loop is None
