import json

import pytest

from fyralis.providers import CodexCliProvider
from fyralis.semantic_loop import INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION, RunCapability
from scripts import run_current
from tests.support.app_shared_identity_batch import TwoSources, staged


@pytest.mark.parametrize("goals", (False, True))
def test_inspect_exposes_resolved_selection_without_database_or_provider(
    monkeypatch, capsys, goals
):
    def forbidden(*args, **kwargs):
        raise AssertionError("inspection must not contact external dependencies")

    monkeypatch.setattr(run_current.psycopg, "connect", forbidden)
    monkeypatch.setattr(run_current, "_run_process", forbidden)
    assert run_current.main(["inspect", *(["--goals"] if goals else [])]) == 0
    config = json.loads(capsys.readouterr().out)
    assert config["semantic_config"]["prompt_version"] == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
    assert config["normal_write_capabilities"] == sorted(
        ["search", "object_state", *(["goal"] if goals else [])]
    )
    assert config["goal_contract_version"] == ("goal-v1" if goals else None)
    assert config["embeddings"] == "disabled"
    assert config["learning"].startswith("standalone frontier and seeds")


@pytest.mark.parametrize("goals", (False, True))
def test_command_uses_shared_identity_service_and_replays(
    connection_factory, postgres_database_url, tenant, tmp_path, monkeypatch, goals
):
    _, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern. Its delivery milestone is August 7.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    model = TwoSources()

    class Provider(CodexCliProvider):
        def reconcile_identity_batch(self, *args, **kwargs):
            assert (RunCapability.GOAL in args[0].capabilities) == goals
            return model.reconcile_identity_batch(*args)

    monkeypatch.setattr(run_current, "CodexCliProvider", Provider)
    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    arguments = [
        "assimilate",
        "--authorize-live",
        "--tenant",
        str(tenant),
        "--principal",
        str(viewer.principal_id),
    ]
    if goals:
        arguments.append("--goals")
    for compartment in viewer.compartments:
        arguments += ["--compartment", compartment]
    for source in ids:
        arguments += ["--source", str(source)]
    for attempt in ("first", "replay"):
        output = tmp_path / attempt
        assert run_current.main([*arguments, "--receipts", str(output)]) == 0
        receipt = json.loads((output / "result.json").read_text())
        invocation = json.loads((output / "invocation.json").read_text())
        configuration = json.loads((output / "configuration.json").read_text())
        assert invocation["goals"] == goals
        assert invocation["normal_write_capabilities"] == configuration["normal_write_capabilities"]
        assert ("goal" in configuration["normal_write_capabilities"]) == goals
        assert receipt["acknowledged"]
        assert receipt["replayed"] == (attempt == "replay")
        assert (
            json.loads((output / "configuration.json").read_text())["semantic_config"][
                "prompt_version"
            ]
            == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
        )
    changed = [item for item in arguments if item != "--goals"]
    if not goals:
        changed.append("--goals")
    changed_output = tmp_path / "changed-selection"
    with pytest.raises(ValueError, match="fresh held sources for this capability selection"):
        run_current.main([*changed, "--receipts", str(changed_output)])
    assert not (changed_output / "result.json").exists()
    # The rejected selection change does not damage exact replay of the original contract.
    original_again = tmp_path / "original-again"
    assert run_current.main([*arguments, "--receipts", str(original_again)]) == 0
    assert json.loads((original_again / "result.json").read_text())["replayed"]
    assert model.calls == 1


@pytest.mark.parametrize("action", ("learn", "learning-status", "resume-learning"))
def test_goal_selection_rejects_non_assimilation_actions(action, capsys):
    with pytest.raises(SystemExit) as error:
        run_current.main([action, "--goals"])
    assert error.value.code == 2
    assert "--goals applies only to inspect or assimilate" in capsys.readouterr().err


def test_gap_worker_command_requires_explicit_owner_scope():
    with pytest.raises(SystemExit) as error:
        run_current.main(["refresh-gaps"])
    assert error.value.code == 2


def test_gap_worker_idle_command_is_bounded_and_makes_no_provider_call(
    postgres_database_url,
    tenant,
    tmp_path,
    monkeypatch,
):
    def forbidden(*args, **kwargs):
        raise AssertionError("idle gap worker must not invoke a model")

    monkeypatch.setattr(run_current, "_run_process", forbidden)
    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    receipts = tmp_path / "idle-gap-worker"
    assert (
        run_current.main(
            [
                "refresh-gaps",
                "--authorize-live",
                "--tenant",
                str(tenant),
                "--principal",
                "gap-worker-test",
                "--gap-owner-object-id",
                "known-owner",
                "--max-gap-refreshes",
                "1",
                "--max-calls",
                "2",
                "--receipts",
                str(receipts),
            ]
        )
        == 0
    )
    result = json.loads((receipts / "result.json").read_text())
    assert result["processed"] == result["failed"] == 0
    configuration = json.loads((receipts / "configuration.json").read_text())
    assert configuration["gap_owner_object_ids"] == ["known-owner"]
