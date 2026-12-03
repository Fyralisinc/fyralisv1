"""Editable defaults preserve native configuration, authority and existing custody."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from fyralis.app.runtime_settings import (
    RuntimeSettings,
    RuntimeSettingsService,
    SettingsConflict,
    SettingsUpdate,
    semantic_fields,
)
from fyralis.foundation import PrincipalContext
from fyralis.semantic_loop import SemanticExecutionConfig


@pytest.fixture
def settings(tmp_path, tenant):
    principal = PrincipalContext(
        tenant_id=tenant, principal_id="settings-manager", policy_version=1
    )
    service = RuntimeSettingsService(tmp_path / "pilot.json", tenant, lambda p: p == principal)
    return service, principal


def test_native_defaults_edit_exact_fields_and_restart_without_dispatch(settings):
    service, principal = settings
    before = service.read(principal)
    assert not service.path.exists()
    original = SemanticExecutionConfig(
        provider_id="retained-provider", model_version="retained-model"
    )
    assert service.active.settings.semantic_config("goals", original) == original.model_copy(
        update={"native_context_characters": 100_000}
    )
    result = service.update(
        principal,
        SettingsUpdate(
            expected_revision=0,
            changes={
                "automation.learning_every_batches": 10,
                "semantics.goals.max_search_rounds": 3,
                "semantics.ask.search_max_characters": 12_000,
                "provider.native_tool_calls": 75,
            },
        ),
    )
    assert result["restart_required"] and result["revision"] == 1
    assert result["active_settings"] == before["settings"]
    assert (
        result["settings"]["semantics"]["learning"] == before["settings"]["semantics"]["learning"]
    )
    restarted = RuntimeSettingsService(service.path, principal.tenant_id, lambda p: p == principal)
    assert not restarted.read(principal)["restart_required"]
    config = restarted.active.settings.semantic_config("goals", original)
    assert config.max_search_rounds == 3 and config.provider_id == original.provider_id
    assert config.model_version == original.model_version
    assert config.search_max_characters == original.search_max_characters
    assert restarted.active.settings.provider.native_tool_calls == 75
    assert (
        restarted.active.settings.semantic_config("ask", original).search_max_characters == 12_000
    )
    assert json.loads(service.path.read_text())["revision"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"semantics.ask.provider_id": 1},
        {"automation.learning_every_batches": 0},
        {"semantics.ask.max_search_rounds": -1},
        {"semantics.ask.search_max_characters": 2},
        {"learning.min_transitions": 64, "learning.max_transitions": 3},
        {"reviewer.enabled": True},
    ],
)
def test_invalid_settings_preserve_file_and_explicit_correction_succeeds(settings, change):
    service, principal = settings
    with pytest.raises(ValueError):
        service.update(principal, SettingsUpdate(expected_revision=0, changes=change))
    assert not service.path.exists()
    corrected = service.update(
        principal, SettingsUpdate(expected_revision=0, changes={"automation.poll_seconds": 2.5})
    )
    assert corrected["settings"]["automation"]["poll_seconds"] == 2.5
    assert corrected["revision"] == 1


def test_manager_and_tenant_scope_and_revision_conflict_keep_other_edits(settings):
    service, principal = settings
    for denied in [
        principal.model_copy(update={"principal_id": "other-operator"}),
        principal.model_copy(update={"tenant_id": "another-company"}),
    ]:
        with pytest.raises(PermissionError):
            service.read(denied)
        with pytest.raises(PermissionError):
            service.update(
                denied, SettingsUpdate(expected_revision=0, changes={"automation.enabled": True})
            )
    assert not service.path.exists()
    first = service.update(
        principal, SettingsUpdate(expected_revision=0, changes={"work.max_tool_calls": 42})
    )
    with pytest.raises(SettingsConflict, match="current revision"):
        service.update(
            principal, SettingsUpdate(expected_revision=0, changes={"provider.timeout_seconds": 60})
        )
    corrected = service.update(
        principal,
        SettingsUpdate(
            expected_revision=first["revision"], changes={"provider.timeout_seconds": 60}
        ),
    )
    assert corrected["settings"]["work"]["max_tool_calls"] == 42
    assert corrected["settings"]["provider"]["timeout_seconds"] == 60


def test_two_managers_share_one_cas_file_and_failed_write_keeps_previous_bytes(
    settings, monkeypatch
):
    service, principal = settings
    other = RuntimeSettingsService(service.path, principal.tenant_id, lambda p: p == principal)

    def update(store):
        try:
            return store.update(
                principal, SettingsUpdate(expected_revision=0, changes={"work.max_tool_calls": 7})
            )["revision"]
        except SettingsConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(update, [service, other]))
    assert sorted(results, key=str) == [1, "conflict"]
    before = service.path.read_bytes()

    def fail(*args):
        raise OSError("configuration storage fault")

    monkeypatch.setattr("fyralis.app.runtime_settings.os.replace", fail)
    with pytest.raises(OSError, match="storage fault"):
        service.update(
            principal, SettingsUpdate(expected_revision=1, changes={"work.max_tool_calls": 8})
        )
    assert service.path.read_bytes() == before
    assert {path.name for path in service.path.parent.glob("pilot.json.*")} == {"pilot.json.lock"}


def test_all_native_numeric_parameters_have_one_definition():
    defaults = SemanticExecutionConfig()
    settings = RuntimeSettings()
    for stage in settings.semantics:
        assert settings.semantic_config(stage, defaults) == defaults.model_copy(
            update={"native_context_characters": 100_000}
        )
        assert settings.semantics[stage] == {
            name: getattr(defaults, name) for name in semantic_fields()
        }
