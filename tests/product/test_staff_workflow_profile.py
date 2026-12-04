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
    connection_factory, tmp_path, instant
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
    assert host.work.reference_authorized(owner, chat)
    assert host.work.references.current(owner, chat)
    assert not host.work.reference_authorized(
        owner, chat.model_copy(update={"native_id": "staff-sim:other"})
    )
    assert not host.work.reference_authorized(host.principals["sales"], chat)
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
