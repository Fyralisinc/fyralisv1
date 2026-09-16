import json

from fyralis.providers import CodexCliProvider
from fyralis.semantic_loop import INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
from scripts import run_current
from tests.support.app_shared_identity_batch import TwoSources, staged


def test_inspect_exposes_resolved_selection_without_database_or_provider(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("inspection must not contact external dependencies")

    monkeypatch.setattr(run_current.psycopg, "connect", forbidden)
    monkeypatch.setattr(run_current, "_run_process", forbidden)
    assert run_current.main(["inspect"]) == 0
    config = json.loads(capsys.readouterr().out)
    assert config["semantic_config"]["prompt_version"] == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
    assert config["embeddings"] == "disabled"
    assert config["learning"].startswith("standalone frontier and seeds")


def test_command_uses_shared_identity_service_and_replays(
    connection_factory, postgres_database_url, tenant, tmp_path, monkeypatch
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
    for compartment in viewer.compartments:
        arguments += ["--compartment", compartment]
    for source in ids:
        arguments += ["--source", str(source)]
    for attempt in ("first", "replay"):
        output = tmp_path / attempt
        assert run_current.main([*arguments, "--receipts", str(output)]) == 0
        receipt = json.loads((output / "result.json").read_text())
        assert receipt["acknowledged"]
        assert receipt["replayed"] == (attempt == "replay")
        assert (
            json.loads((output / "configuration.json").read_text())["semantic_config"][
                "prompt_version"
            ]
            == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
        )
    assert model.calls == 1
