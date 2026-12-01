"""A finite processing identity shares existing workers; employee saves remain model-free."""

from types import SimpleNamespace

import pytest

from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import AutomationSettings
from fyralis.foundation import PrincipalContext


def test_reports_only_loop_does_not_start_ordinary_learning_or_work(tenant):
    seen = []
    runtime = SimpleNamespace(
        human_inquiry_worker=SimpleNamespace(
            run_once=lambda p, limit: seen.append(p) or {"status": "completed", "items": []}
        ),
        learning_worker=None,
        work_installation=None,
    )
    principal = PrincipalContext(tenant_id=tenant, principal_id="processor", policy_version=1)
    loop = PilotAutomationLoop(
        runtime,
        principal,
        AutomationSettings(enabled=True, run_work=False),
        authorized=True,
        record=lambda _: None,
        human_reports_only=True,
    )
    assert loop.run_once()["human_replies"]["status"] == "completed"
    loop.close()
    assert loop.run_once()["status"] == "stopped" and seen == [principal]
    runtime.human_inquiry_worker.run_once = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("provider unavailable")
    )
    held = PilotAutomationLoop(
        runtime,
        principal,
        AutomationSettings(enabled=True, run_work=False),
        authorized=True,
        record=lambda _: None,
        human_reports_only=True,
    )
    assert held.run_once()["status"] == "failed"
    assert held.run_once()["status"] == "stopped"


def test_team_processing_scope_requires_explicit_shared_source_cohort():
    from pathlib import Path

    from fyralis.app import GoalHostPolicy
    from scripts.company_host_config import CompanyOperator
    from scripts.company_human_processing import TeamHumanProcessing, validate_processing

    p = PrincipalContext(tenant_id="team", principal_id="processor", policy_version=1)

    def operator(name, compartments=frozenset()):
        return (
            CompanyOperator(
                policy=GoalHostPolicy(
                    principal=p.model_copy(
                        update={"principal_id": name, "compartments": compartments}
                    ),
                    actor_object_id=name,
                    human_report_owner_object_ids=frozenset({"company"}),
                ),
                secret_file=Path("unused"),
            ),
            None,
        )

    config = TeamHumanProcessing(
        principal=p,
        owner_object_ids=frozenset({"company"}),
        automation=AutomationSettings(enabled=True, run_work=False),
    )
    validate_processing(config, (operator("maya"), operator("noor")), tenant="team")
    with pytest.raises(ValueError, match="cohort"):
        validate_processing(
            config, (operator("maya"), operator("noor", frozenset({"private"}))), tenant="team"
        )
    with pytest.raises(ValueError):
        validate_processing(
            config.model_copy(update={"ask_principal_ids": frozenset({"foreign"})}),
            (operator("maya"),),
            tenant="team",
        )


@pytest.mark.parametrize("media", [False, True])
def test_team_provider_checks_audit_before_reserving_allowance(
    connection_factory, tenant, tmp_path, monkeypatch, media
):
    import json
    from pathlib import Path

    from fyralis.app.human_inquiry_qualification import (
        CHECKS,
        HumanInquiryDispatchGate,
        source_files,
    )
    from scripts.company_human_processing import TeamHumanProcessing, start_processing

    root = Path(__file__).resolve().parents[2]
    proof = tmp_path / "native.json"
    audit = tmp_path / "audit.json"
    sources = source_files(root)
    proof.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": sources,
            }
        )
    )
    audit.write_text(json.dumps({"exit_code": 1, "source_files": sources}))
    config = TeamHumanProcessing(
        principal=PrincipalContext(tenant_id=tenant, principal_id="processor", policy_version=1),
        owner_object_ids=frozenset({"company"}),
        automation=AutomationSettings(enabled=True, run_work=False),
        process_media=media,
    )
    path = tmp_path / "allowance"
    args = dict(
        gate=HumanInquiryDispatchGate(proof, root),
        audit_proof=audit,
        receipts=path,
        max_calls=1,
        resume=False,
        release=SimpleNamespace(release_id="synthetic", source_inventory_digest="native"),
        operators=(),
        model_name="unused",
        effort="medium",
        database="synthetic",
    )
    with pytest.raises(PermissionError, match="audit"):
        start_processing(connection_factory, config, **args)
    assert not path.exists()

    class Provider:
        def __init__(self, config, **kwargs):
            self.runner = kwargs["runner"]

    monkeypatch.setattr("fyralis.providers.product_ask_cli.ProductAskCliProvider", Provider)
    audit.write_text(json.dumps({"exit_code": 0, "source_files": sources}))
    calls, model, loop = start_processing(connection_factory, config, **args)
    audit.write_text(json.dumps({"exit_code": 1, "source_files": sources}))
    with pytest.raises(PermissionError, match="audit"):
        model.runner([], "no contact", tmp_path, 1)
    assert calls.budget.snapshot()["physical_calls"] == 0
    audit.write_text(json.dumps({"exit_code": 0, "source_files": sources}))
    if media:
        from fyralis.providers import (
            CliMediaResult,
            CodexMediaTransport,
            ConversationAllowanceExceeded,
        )

        def native_fake(self, **kwargs):
            self.before_model_turn()
            return CliMediaResult(
                text="{}", model="synthetic", input_tokens=3, output_tokens=1, thread_id="native"
            )

        monkeypatch.setattr(CodexMediaTransport, "read", native_fake)
        reader = loop.runtime.human_inquiry_worker.media_worker.reader_factory()
        original = tmp_path / "original.png"
        original.write_bytes(b"original")
        reader.transport.read(
            prompt="read source",
            schema={"type": "object"},
            files=(("localImage", original),),
            workspace=tmp_path,
        )
        assert calls.budget.snapshot()["physical_calls"] == 1
        assert calls.budget.snapshot()["media_input_bytes"] == 8
        assert calls.budget.snapshot()["input_tokens"] == 3
        schema_file = tmp_path / "schema.json"
        schema_file.write_text("{}")
        with pytest.raises(ConversationAllowanceExceeded):
            model.runner(
                ["--output-schema", str(schema_file)], "same exhausted ledger", tmp_path, 1
            )
        reader.close()
    else:
        assert "process_media" not in config.model_dump(mode="json")
    loop.close()
    with pytest.raises(PermissionError, match="stopped"):
        model.runner([], "no new contact", tmp_path, 1)
    assert calls.budget.snapshot()["physical_calls"] == (1 if media else 0)
    calls.close()


def test_canary_stage_helper_decodes_existing_dict_contract_without_provider():
    from scripts.run_contextual_walkthrough import EmployeeReply, structured

    class Model:
        def _run_structured_stage(self, **kwargs):
            return '{"answer":"Only after grade changes.","limits":"One first-hand account."}'

    answer = structured(Model(), "employee", "withheld notes", EmployeeReply)
    assert answer.answer == "Only after grade changes."


def test_installed_dispatch_proof_does_not_require_shipping_test_fixtures(tmp_path):
    import json
    import shutil
    from pathlib import Path

    from fyralis.app.human_inquiry_qualification import (
        CHECKS,
        HumanInquiryDispatchGate,
        source_files,
    )

    root = Path(__file__).resolve().parents[2]
    from scripts.company_release import source_files as release_files

    installed = source_files(root, installed=True)
    assert set(installed) == set(release_files(root))
    for name in installed:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
    proof = tmp_path / "native.json"
    proof.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": source_files(root),
                "installed_source_files": installed,
            }
        )
    )
    assert not (tmp_path / "tests").exists()
    gate = HumanInquiryDispatchGate(proof, tmp_path, installed=True)
    gate()
    host = tmp_path / "scripts/serve_company_preview.py"
    host.write_text(host.read_text() + "\n# changed installation\n")
    with pytest.raises(PermissionError, match="stale or foreign"):
        gate()


def test_continuation_uses_fresh_remaining_allowance_and_denies_before_reservation(tmp_path):
    import json

    from scripts.run_contextual_walkthrough import PROFILE, BoundedCalls

    class Gate:
        def check(self):
            raise PermissionError("no fresh dispatch proof")

    calls = BoundedCalls(
        tmp_path / "remaining",
        Gate(),
        {**PROFILE, "calls": 6, "input_tokens": 4666046, "input_bytes": 29876421},
    )
    assert json.loads((tmp_path / "remaining/allowance.json").read_text())["calls"] == 6
    with pytest.raises(PermissionError, match="fresh dispatch proof"):
        calls.invoke([], "no provider", tmp_path, 1)
    assert calls.budget.snapshot()["physical_calls"] == 0
    calls.close()
