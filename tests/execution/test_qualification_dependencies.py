from pathlib import Path

from scripts.qualification_dependencies import local_dependencies


def test_gate_covers_relative_import_helpers_and_changes_their_closure(tmp_path):
    def put(name, text):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    start = put("tests/execution/gate.py", "from tests.support.fixture import run\n")
    fixture = put("tests/support/fixture.py", "from .helper import run\n")
    helper = put("tests/support/helper.py", "def run(): pass\n")
    assert {start, fixture, helper} <= local_dependencies(tmp_path, {start})
    # The cache keys exact source contents, not module/path identity or file age.
    another = put("tests/support/new_helper.py", "def run(): pass\n")
    fixture.write_text("from .new_helper import run\n")
    current = local_dependencies(tmp_path, {start})
    assert another in current and helper not in current
    # On a case-insensitive filesystem a class name can alias an existing module filename.
    source = put("tests/support/contract.py", "class Contract: pass\n")
    start.write_text("from tests.support.contract import Contract\n")
    paths = local_dependencies(tmp_path, {start})
    assert source in paths
    assert all(path.name != "Contract.py" for path in paths)


def test_current_app_gate_includes_actual_imported_helpers_excludes_ui_tests():
    import sys

    import tests.execution.test_slack_jira_unseen  # noqa: F401
    from scripts.qualify_slack_jira_app import ROOT, manifest

    source = manifest(ROOT / "does-not-exist-static-probe")
    for module in list(sys.modules.values()):
        name = getattr(module, "__file__", None)
        if not name:
            continue
        path = Path(name).resolve()
        if path.suffix == ".py" and path.is_relative_to(ROOT):
            relative = str(path.relative_to(ROOT))
            if relative.startswith(("src/", "tests/", "fyralis_evaluation/", "scripts/")):
                assert relative in source, relative
    assert "tests/evidence/conftest.py" in source
    assert "src/fyralis/evidence/signal_types.md" in source
    assert "src/fyralis/py.typed" in source
    assert all(
        "plugins/web/client/" + name in source
        for name in ("tsconfig.json", "tsconfig.app.json", "tsconfig.node.json")
    )
    assert "plugins/web/client/src/app/GoalActionHierarchy.test.tsx" not in source


def test_frozen_gate_contains_a_complete_loadable_migration_bundle(tmp_path):
    import shutil

    from fyralis.app.migrations import load_migration_bundle
    from scripts.qualify_slack_jira_app import ROOT, manifest

    source = manifest(ROOT / "does-not-exist-static-probe")
    for name in source:
        if name.startswith("migrations/"):
            target = tmp_path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
    assert load_migration_bundle(tmp_path / "migrations")


def test_build_configuration_drift_blocks_the_allowance(tmp_path, monkeypatch):
    import pytest

    from scripts import qualify_slack_jira_app as app
    from scripts.unfamiliar_work_transport import ModelAllowance

    (tmp_path / "plugins/web/client").mkdir(parents=True)
    config = tmp_path / "plugins/web/client/tsconfig.app.json"
    config.write_text('{"compilerOptions":{"jsx":"react-jsx"}}')
    monkeypatch.setattr(app, "ROOT", tmp_path)
    monkeypatch.setattr(app, "native_manifest", lambda: {})
    source = app.manifest(tmp_path / "static")
    gate = app.AppGate(
        run_id="build-config",
        source_manifest=source,
        checks={name: True for name in app.REQUIRED},
        native_probe={},
    )
    path = tmp_path / "gate.json"
    path.write_text(gate.model_dump_json())
    assert app.require_gate(path, "build-config", source).passed
    config.write_text('{"compilerOptions":{"jsx":"preserve"}}')
    with pytest.raises(ValueError, match="stale"):
        app.require_gate(path, "build-config", app.manifest(tmp_path / "static"))
    with pytest.raises(ValueError, match="stale"):
        ModelAllowance(
            tmp_path,
            path,
            "build-config",
            "gpt-6.1-sol",
            gate_reader=app.require_gate,
            manifest_reader=lambda: app.manifest(tmp_path / "static"),
        )
    assert not (tmp_path / "model-contacts.jsonl").exists()
    assert not (tmp_path / "allowance-opened.json").exists()
