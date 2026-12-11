import json
from pathlib import Path

import pytest

from fyralis.app import GoalHostPolicy
from fyralis.foundation import PrincipalContext
from fyralis.tools import ToolRef
from scripts.company_host_config import CompanyOperator, CompanyOperators
from scripts.company_work_preview import LocalWorkConfig
from scripts.serve_company_work_team import validate_jagadamba_roster


def test_scoped_record_roster_admission(tmp_path):
    def member(name):
        return CompanyOperator(
            policy=GoalHostPolicy(
                principal=PrincipalContext(tenant_id="tenant", principal_id=name, policy_version=1),
                actor_object_id=name + "-person",
            ),
            secret_file=Path("unused"),
            simulated_staff_questions=True,
        )

    roster = CompanyOperators(operators=(member("owner"), member("sales")))
    for name in ("source", "workflow-reports"):
        (tmp_path / name).mkdir()
    config = LocalWorkConfig.model_validate_json(
        json.dumps(
            dict(
                policy_id="p",
                policy_version=1,
                max_model_calls=2,
                max_tool_calls=5,
                deadline="2027-01-01T00:00:00Z",
                workspaces=[
                    dict(resource_id=name, root=str(tmp_path / name))
                    for name in ("source", "workflow-reports")
                ],
                tools=[
                    dict(tool_id=name, version=1)
                    for name in (
                        "records.check",
                        "records.measure",
                        "records.report",
                        "records.verify",
                        "staff.question.send",
                        "staff.question.read",
                    )
                ],
                workflow_record_sources=["source"],
                simulated_staff_recipients=["sales"],
                bindings=[
                    dict(capability_id="test-binding", capability_version=1, binding_version=1)
                ],
                references=[
                    dict(
                        key="source",
                        native_kind="workspace",
                        native_id="source",
                        canonical_id="directory",
                        evidence_id="directory-source",
                        payload_digest="a" * 64,
                        mention=dict(text="source", start=0, end=6),
                    )
                ],
            )
        )
    )
    validate_jagadamba_roster(roster, [config, None])
    web_members = []
    for simulated in roster.operators:
        item = simulated.model_dump(mode="json")
        item.pop("simulated_staff_questions")
        item["web_staff_questions"] = True
        web_members.append(item)
    web_roster = CompanyOperators.model_validate_json(json.dumps({"operators": web_members}))
    settings = config.model_dump(mode="json")
    settings["web_staff_recipients"] = settings.pop("simulated_staff_recipients")
    web_config = LocalWorkConfig.model_validate_json(json.dumps(settings))
    validate_jagadamba_roster(web_roster, [web_config, None])
    assert web_config.staff_resources == {"staff-web:sales"}
    from fyralis.app.staff_preset_runtime import StaffPresetInputs
    from scripts.serve_company_work_team import workflow_importer_setups

    preset = StaffPresetInputs.model_validate_json(
        json.dumps(
            {
                "sources": {
                    name: {"resource_id": "source", "artifact_id": name}
                    for name in ("aged-bills.csv", "bank-allocations.csv")
                },
                "staff": {"sales": "sales"},
            }
        )
    )
    profile = web_config.model_copy(update={"staff_workflow_presets": {"collections": preset}})
    importer = web_roster.operators[1].model_dump(mode="json")
    importer.pop("web_staff_questions")
    importer["workflow_setup_imports"] = ["collections"]
    recipient = CompanyOperator.model_validate_json(json.dumps(importer))
    selected = CompanyOperators(operators=(web_roster.operators[0], recipient))
    importer_config = config.model_copy(
        update={
            "simulated_staff_recipients": (),
            "workflow_record_sources": (),
            "workspaces": (config.workspaces[0],),
            "tools": tuple(
                ToolRef(tool_id=name, version=1) for name in ("artifact.upload", "artifact.preview")
            ),
        }
    )
    import_settings = importer_config.model_dump(mode="json")
    import_settings.update(workflow_import_only=True, bindings=[])
    importer_config = LocalWorkConfig.model_validate_json(json.dumps(import_settings))
    with pytest.raises(ValueError, match="import-only"):
        LocalWorkConfig.model_validate_json(
            json.dumps(
                {
                    **import_settings,
                    "tools": [
                        *import_settings["tools"],
                        {"tool_id": "records.report", "version": 1},
                    ],
                }
            )
        )
    with pytest.raises(ValueError, match="import-only"):
        LocalWorkConfig.model_validate_json(
            json.dumps({**import_settings, "tools": [{"tool_id": "artifact.upload", "version": 1}]})
        )
    mapping = workflow_importer_setups(selected, [profile, importer_config])
    assert mapping[recipient.policy.principal.principal_id]["collections"] == preset.sources
    with pytest.raises(ValueError, match="configured workflow"):
        workflow_importer_setups(selected, [web_config, importer_config])
    with pytest.raises(ValueError, match="source workspace"):
        workflow_importer_setups(selected, [profile, None])
    with pytest.raises(ValueError, match="recipient"):
        validate_jagadamba_roster(roster, [web_config, None])
    with pytest.raises(ValueError, match="recipient"):
        validate_jagadamba_roster(web_roster, [config, None])
    with pytest.raises(ValueError, match="channel"):
        LocalWorkConfig.model_validate_json(
            json.dumps({**settings, "simulated_staff_recipients": ["sales"]})
        )
    with pytest.raises(ValueError, match="limited"):
        validate_jagadamba_roster(
            roster,
            [
                config.model_copy(
                    update={
                        "tools": (ToolRef(tool_id="records.measure", version=1),),
                        "workflow_record_sources": (),
                        "workspaces": (
                            config.workspaces[0].model_copy(update={"resource_id": "erp-invoices"}),
                        ),
                    }
                ),
                None,
            ],
        )
    with pytest.raises(ValueError, match="recipient"):
        validate_jagadamba_roster(
            roster, [config.model_copy(update={"simulated_staff_recipients": ("absent",)}), None]
        )
    with pytest.raises(ValueError, match="limited"):
        validate_jagadamba_roster(
            roster,
            [
                config.model_copy(
                    update={"tools": (ToolRef(tool_id="artifact.write", version=1),)}
                ),
                None,
            ],
        )
    nested = tmp_path / "source" / "report"
    nested.mkdir()
    overlap = config.workspaces[1].model_copy(update={"root": str(nested)})
    with pytest.raises(ValueError, match="separate"):
        validate_jagadamba_roster(
            roster,
            [config.model_copy(update={"workspaces": (config.workspaces[0], overlap)}), None],
        )


def test_reviewed_staff_mount_upload_and_session_survive_restart(
    connection_factory,
    tmp_path,
    instant,
    monkeypatch,
):
    import asyncio

    from fyralis.foundation import FrozenClock
    from scripts.serve_company_preview import NoModel
    from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host

    args = dict(
        clock=FrozenClock(instant),
        ask_model=NoModel(),
        work_model=NoModel(),
        author_model=NoModel(),
        sources=("orders", "receipts"),
        staff=("sales",),
    )
    host = mount_staff_workflow_host(connection_factory, tmp_path, **args)
    assert host.runtime.workflow_authoring is not None
    owner = host.principals["operator"]
    channel = next(
        c.reference
        for c in host.work.references.candidates(owner)
        if c.reference.native_kind == "staff_channel"
    )
    # Preparation labels a resolved native source with the method's chosen slot name.
    chat = channel.model_copy(update={"key": "chat"})
    lookup = host.runtime.evidence.get
    sources_read = []

    def tracked(tenant, evidence_id, principal):
        sources_read.append(str(evidence_id))
        return lookup(tenant, evidence_id, principal)

    with monkeypatch.context() as scoped:
        scoped.setattr(host.runtime.evidence, "get", tracked)
        assert host.work.reference_authorized(owner, chat)
        assert set(sources_read) == {chat.source_reference}
        assert len(sources_read) <= 2
        sources_read.clear()
        assert not host.work.reference_authorized(
            owner, chat.model_copy(update={"native_id": "staff-sim:other"})
        )
        assert not host.work.reference_authorized(host.principals["sales"], chat)
        assert not sources_read
    assert host.work.references.current(owner, chat)
    payload = host.source_payload("orders", "order-list", [{"key": "sample", "balance": 100}])

    async def seed():
        importer = await host.session(IMPORTER)
        posted, _ = await importer(
            "POST", "/api/artifacts", payload.model_dump(mode="json"), status=201
        )
        assert posted["artifact"]["evidence_id"]
        sales = await host.session("sales")
        denied, _ = await sales(
            "POST", "/api/artifacts", payload.model_dump(mode="json"), status=409
        )
        assert denied["error"] == "not_authorized"
        return posted["artifact"]

    captured = asyncio.run(seed())
    remounted = mount_staff_workflow_host(connection_factory, tmp_path, **args)

    async def read():
        owner = await remounted.session("operator")
        body, _ = await owner("GET", "/api/artifacts?resource_id=orders")
        assert body["index"]["artifacts"][0]["sha256"] == captured["sha256"]
        staff = await remounted.session("sales")
        await staff("GET", "/api/artifacts?resource_id=orders", status=403)

    asyncio.run(read())


def test_reduced_jagadamba_sources_import_the_staff_workflow_host(tmp_path):
    import os
    import shutil
    import subprocess
    import sys

    from scripts.company_release import source_files
    from scripts.jagadamba_release import PROFILE_SOURCES

    source = Path(__file__).resolve().parents[2]
    for name in source_files(source, profile="jagadamba"):
        if name.startswith(("src/", "scripts/")):
            dest = tmp_path / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / PROFILE_SOURCES.get(name, name), dest)
    imports = """
from pathlib import Path
import fyralis
from scripts.serve_company_work_team import validate_jagadamba_roster
from fyralis.connectors.operations.workflow_records import workflow_record_bindings
from fyralis.app.staff_question_work import staff_question_bindings
from fyralis.app.staff_cases import StaffCaseService
from fyralis.app.staff_questions import StaffQuestions
from fyralis.product.goals import ProductGoalBrowserHttpApp
assert Path(fyralis.__file__).resolve().is_relative_to(Path.cwd().resolve())
"""
    subprocess.run(
        [sys.executable, "-c", imports],
        cwd=tmp_path,
        check=True,
        env={**os.environ, "PYTHONPATH": str(tmp_path / "src")},
    )
