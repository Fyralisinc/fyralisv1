from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import run_company_sources as cli


@pytest.mark.parametrize("command", ["think", "ask"])
def test_model_commands_require_explicit_egress_acknowledgment(command):
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args([command])


def test_company_import_dispatches_all_three_manifest_types(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPANY_TEST_DB", "postgresql:///unused-provider-free")
    supplied = []

    class Custody:
        def __init__(self, path):
            self.path = path

        def verify_sealed(self):
            return SimpleNamespace(source_type=self.path.name)

    monkeypatch.setattr(cli, "TrialFileCustody", Custody)
    monkeypatch.setattr(
        cli, "TrialObservationSpool", lambda path, manifest: ("v1", manifest.source_type)
    )
    monkeypatch.setattr(
        cli, "JiraTrialObservationSpoolV2", lambda path, manifest: ("v2", manifest.source_type)
    )

    def imported(connect, spools, output, **kwargs):
        supplied.extend(spools)
        return SimpleNamespace(evidence_count=3, source_instance_ids=("slack", "notion", "jira"))

    monkeypatch.setattr(cli, "import_company_sources", imported)
    args = [
        "--database-url-env",
        "COMPANY_TEST_DB",
        "import",
        "--output",
        str(tmp_path / "import.json"),
    ]
    for source in ("slack", "notion", "jira"):
        args.extend(["--input", str(tmp_path / source), str(tmp_path / (source + "-spool"))])
    assert cli.main(args) == 0
    assert supplied == [("v1", "slack"), ("v1", "notion"), ("v2", "jira")]


def test_company_data_requires_absolute_external_paths():
    with pytest.raises(ValueError, match="outside the repository"):
        cli._outside_repository(Path("credentials.json"))
    with pytest.raises(ValueError, match="outside the repository"):
        cli._outside_repository(Path(cli.__file__).resolve().parent / "answer.json")


def test_company_preflight_exposes_the_separate_bootstrap_limit():
    args = cli.build_parser().parse_args(
        [
            "preflight",
            "--import-receipt",
            "/tmp/import.json",
            "--import-receipt-sha256",
            "a" * 64,
            "--company-state-owner-object-id",
            "obj_company",
            "--bootstrap-character-limit",
            "90000",
            "--prompt-character-limit",
            "100000",
            "--output",
            "/tmp/preflight.json",
        ]
    )

    assert args.bootstrap_character_limit == 90_000
    assert args.prompt_character_limit == 100_000
    assert args.model == "gpt-6-sol"
    assert args.reasoning_effort == "medium"


def test_company_preflight_freezes_native_lookup_and_actual_model_lane(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPANY_TEST_DB", "postgresql:///unused-provider-free")
    captured = {}

    class Planner:
        def __init__(self, connect):
            del connect

        def freeze(self, import_path, digest, controls, output_path):
            del import_path, digest, output_path
            captured["config"] = controls.semantic_config
            return SimpleNamespace(batches=(object(),), physical_call_ceiling=3)

    monkeypatch.setattr(cli, "TrialThinkPlannerV1", Planner)
    assert (
        cli.main(
            [
                "--database-url-env",
                "COMPANY_TEST_DB",
                "preflight",
                "--import-receipt",
                str(tmp_path / "import.json"),
                "--import-receipt-sha256",
                "a" * 64,
                "--company-state-owner-object-id",
                "obj_company",
                "--output",
                str(tmp_path / "preflight.json"),
            ]
        )
        == 0
    )

    config = captured["config"]
    assert config.provider_id == "codex-cli-v1"
    assert config.model_version == "gpt-6-sol:medium"
    assert config.prompt_version == cli.INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
    assert config.protocol_version == cli.INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
    assert str(config.company_state_owner_object_id) == "obj_company"
