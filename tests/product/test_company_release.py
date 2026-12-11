"""Release bytes and schema history must agree before a team host accepts traffic."""

import json
import shutil
from pathlib import Path

import pytest


@pytest.fixture
def release_tree(tmp_path):
    for name, content in {
        "pyproject.toml": "# fixture",
        "uv.lock": "# locked",
        "plugins/web/client/package-lock.json": "{}",
        "plugins/web/client/dist/index.html": "<html>release A</html>",
        "plugins/web/client/dist/release-id.json": json.dumps({"release_id": "release-a"}),
        "src/fyralis/__init__.py": "",
        "scripts/serve_company_preview.py": "# launcher",
        "src/fyralis/evidence/signal_types.md": "# source-bound resource",
    }.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    shutil.copytree(Path("migrations"), tmp_path / "migrations")
    return tmp_path


def test_mixed_release_is_rejected_then_corrected_through_native_wrapper(release_tree):
    from scripts.company_release import write_manifest
    from scripts.serve_company_preview import preview_host

    manifest = write_manifest(release_tree, release_id="release-a", source_revision="fixture")
    original = (release_tree / "plugins/web/client/dist/index.html").read_bytes()
    (release_tree / "plugins/web/client/dist/index.html").write_text(
        "<html>foreign release B</html>"
    )
    with pytest.raises(ValueError, match="Release file mismatch"):
        preview_host(
            None,
            release_tree / "plugins/web/client/dist",
            release_manifest=manifest,
            runtime_root=release_tree,
        )
    (release_tree / "plugins/web/client/dist/index.html").write_bytes(original)
    host = preview_host(
        None,
        release_tree / "plugins/web/client/dist",
        release_manifest=manifest,
        runtime_root=release_tree,
    )
    from tests.product.test_browser_product_e2e import invoke

    assert invoke(host, method="GET", path="/")[2] == original


def test_release_rejects_foreign_build_missing_resource_and_changed_runtime(release_tree):
    from scripts.company_release import verify_release, write_manifest

    manifest = write_manifest(release_tree, release_id="release-a", source_revision="fixture")

    def verify():
        return verify_release(
            manifest,
            static_root=release_tree / "plugins/web/client/dist",
            runtime_root=release_tree,
        )

    assert verify().release_id == "release-a"
    for relative in ("scripts/serve_company_preview.py", "src/fyralis/evidence/signal_types.md"):
        p = release_tree / relative
        original = p.read_bytes()
        p.write_bytes(original + b"foreign")
        with pytest.raises(ValueError, match="Release file mismatch"):
            verify()
        p.write_bytes(original)
    with pytest.raises(ValueError, match="runtime root"):
        verify_release(
            manifest, static_root=release_tree / "plugins/web/client/dist", runtime_root=Path.cwd()
        )
    (release_tree / "plugins/web/client/dist/release-id.json").write_text(
        '{"release_id":"release-b"}'
    )
    with pytest.raises(ValueError, match="Frontend release ID"):
        write_manifest(release_tree, release_id="release-a", source_revision="fixture")


def test_release_source_inventory_excludes_private_goal_prototypes(release_tree):
    from scripts.company_release import source_files

    private = release_tree / "plugins/web/client/src/prototypes/goal-landscape/content.json"
    private.parent.mkdir(parents=True)
    private.write_text('{"private_company_context":"must stay local"}')
    ordinary = release_tree / "plugins/web/client/src/app/App.tsx"
    ordinary.parent.mkdir(parents=True)
    ordinary.write_text("export const App = () => null;")
    selected = source_files(release_tree)
    assert private.relative_to(release_tree).as_posix() not in selected
    assert ordinary.relative_to(release_tree).as_posix() in selected


def test_installed_work_checks_source_runtime_and_reviews_before_allowance(
    release_tree, monkeypatch
):
    """Controlled validator inputs exercise release binding without issuing qualification."""
    from scripts import work_system_gate as gate
    from scripts.company_release import (
        WorkQualification,
        manifest_digest,
        verify_release,
        write_manifest,
    )
    from scripts.serve_company_preview import AskCalls

    files = {
        "plugins/web/client/dist/index.html": gate.config_digest(
            release_tree / "plugins/web/client/dist/index.html"
        ),
        "tests/private_native_witness.py": "a" * 64,
    }
    environment = {"@environment": "c" * 64, "@model_cli": "d" * 64}
    monkeypatch.setattr(gate, "environment_manifest", lambda: environment)
    qualification = WorkQualification(
        work_files_sha256=manifest_digest(files),
        goal_files_sha256="e" * 64,
        goal_checkout_sha256="f" * 64,
    )
    release = write_manifest(
        release_tree,
        release_id="release-a",
        source_revision="fixture",
        work_qualification=qualification,
    )
    roster_digest = "b" * 64
    proof = gate.NativeWorkProof(
        run_id="controlled",
        source_manifest=files | environment,
        configuration_sha256=frozenset({roster_digest}),
        checks={name: True for name in gate.REQUIRED},
        evidence={name: "validator fixture" for name in gate.REQUIRED},
    )
    receipt = release_tree / "native.json"
    allowance = release_tree / "allowance"

    def check():
        installed = verify_release(
            release, static_root=release_tree / "plugins/web/client/dist", runtime_root=release_tree
        )
        gate.require_work_proof(
            receipt,
            run_id="controlled",
            configuration_sha256=frozenset({roster_digest}),
            qualification=installed.work_qualification,
        )

    for update in (
        {"run_id": "other"},
        {"configuration_sha256": frozenset({"f" * 64})},
        {
            "source_manifest": proof.source_manifest
            | {"plugins/web/client/dist/index.html": "0" * 64}
        },
        {"source_manifest": proof.source_manifest | {"tests/private_native_witness.py": "0" * 64}},
        {"source_manifest": proof.source_manifest | {"@model_cli": "0" * 64}},
        {"checks": proof.checks | {"goal_completion": False}},
    ):
        receipt.write_text(proof.model_copy(update=update).model_dump_json())
        with pytest.raises(PermissionError):
            AskCalls(allowance, calls=1, before_contact=check)
        assert not allowance.exists()
    receipt.write_text(proof.model_dump_json())
    calls = AskCalls(allowance, calls=1, before_contact=check)
    try:
        assert calls.budget.snapshot()["physical_calls"] == 0
    finally:
        calls.close()


def test_installed_goal_proof_checks_checkout_witnesses_and_original_logs(tmp_path):
    import hashlib

    from scripts import qualify_goal_work_loop as gate
    from scripts.company_release import WorkQualification, manifest_digest

    checkout = "/source/controlled"
    witness = {"tests/recovery.py": "1" * 64}
    qualification = WorkQualification(
        goal_checkout_sha256=hashlib.sha256(checkout.encode()).hexdigest(),
        goal_files_sha256=manifest_digest(witness),
        work_files_sha256="f" * 64,
    )
    log = tmp_path / "pytest.log"
    junit = tmp_path / "junit.xml"
    log.write_bytes(b"controlled validator fixture")
    junit.write_bytes(b"<testsuites />")
    proof = {
        "version": gate.PROOF_VERSION,
        "checkout": checkout,
        "manifest": witness,
        "nodes": list(gate.NODES),
        "runtime": gate.runtime_versions(),
        "passed": True,
        "physical_model_contacts": 0,
        "company_account_contacts": 0,
        "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
        "junit_sha256": hashlib.sha256(junit.read_bytes()).hexdigest(),
    }
    path = tmp_path / "goal.json"
    for update in (
        {"checkout": "/foreign"},
        {"manifest": {}},
        {"junit_sha256": "e" * 64},
        {"physical_model_contacts": 1},
        {"passed": False},
    ):
        path.write_text(json.dumps(proof | update))
        with pytest.raises(PermissionError):
            gate.require_goal_loop_proof(path, qualification=qualification)
    path.write_text(json.dumps(proof))
    assert gate.require_goal_loop_proof(path, qualification=qualification) == proof


def test_jagadamba_inventory_keeps_shared_custody_and_excludes_other_sources(release_tree):
    from scripts.company_release import source_files

    retained = {
        "src/fyralis/connectors/runtime/custody.py",
        "src/fyralis/connectors/operations/local_formats.py",
        "src/fyralis/connectors/operations/jagadamba_sales.py",
        "src/fyralis/connectors/operations/jagadamba_profitability.py",
        "src/fyralis/connectors/operations/jagadamba_cash_forecast.py",
        "src/fyralis/connectors/operations/jagadamba_expense_audit.py",
        "src/fyralis/connectors/operations/jagadamba_working_capital.py",
        "src/fyralis/connectors/operations/jagadamba_freight_audit.py",
        "src/fyralis/app/whatsapp_gateway.py",
        "scripts/run_whatsapp_gateway_core.py",
        "plugins/whatsapp/edge/src/index.ts",
        "deploy/local/ingestion/compose.yaml",
    }
    excluded = {
        "src/fyralis/connectors/slack/governed.py",
        "src/fyralis/connectors/jira/client.py",
        "src/fyralis/connectors/operations/slack_work.py",
        "src/fyralis/connectors/operations/company.py",
        "src/fyralis/app/source_onboarding_runtime.py",
        "src/fyralis/app/source_trial_jira.py",
    }
    for name in retained | excluded:
        path = release_tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    assert retained <= set(source_files(release_tree, profile="jagadamba"))
    assert excluded.isdisjoint(source_files(release_tree, profile="jagadamba"))
    assert excluded <= set(source_files(release_tree))


def test_jagadamba_source_includes_the_shaurya_web_workspace():
    from scripts.company_release import source_files
    from scripts.jagadamba_release import PROFILE_SOURCES

    root = Path(__file__).resolve().parents[2]
    selected = set(source_files(root, profile="jagadamba"))
    assert {
        "migrations/manifest.json",
        "migrations/tool_execution/026_staff_case_monitor.sql",
        "migrations/tool_execution/027_staff_question_channels.sql",
        "scripts/company_host_config.py",
        "scripts/serve_company_preview.py",
        "scripts/serve_company_work_team.py",
        "src/fyralis/app/staff_case_monitor.py",
        "src/fyralis/app/staff_questions.py",
        "src/fyralis/product/goals.py",
        "src/fyralis/product/staff_cases.py",
        "src/fyralis/product/workflow_workspace.py",
        "plugins/web/client/src/api/workflowWorkspace.ts",
        "plugins/web/client/src/app/ShauryaNavigation.tsx",
        "plugins/web/client/src/app/WorkflowWorkspace.tsx",
        "plugins/web/client/src/design/shaurya-workspace.css",
        "plugins/web/client/src/design/workflow-workspace.css",
    } <= selected
    assert {
        "scripts/serve_shaurya_demo.py",
        "tests/support/test_shaurya_workspace_browser.py",
        "plugins/web/client/src/app/WorkflowWorkspace.test.tsx",
    }.isdisjoint(selected)
    assert {
        "src/fyralis/app/release_profile.py": "deploy/jagadamba/release_profile.py",
        "plugins/whatsapp/edge/src/release-profile.ts": (
            "deploy/jagadamba/gateway-release-profile.ts"
        ),
    }.items() <= PROFILE_SOURCES.items()
    assert set(PROFILE_SOURCES) <= selected


def test_jagadamba_manifest_checks_archive_and_wheel_connector_inventory(release_tree):
    from zipfile import ZipFile

    from scripts.company_release import verify_release, write_manifest
    from scripts.jagadamba_release import PROFILE_FILES

    for name in (*PROFILE_FILES, "plugins/whatsapp/edge/src/index.ts"):
        path = release_tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    wheel = release_tree / "artifacts/fyralis-0.1.0-py3-none-any.whl"
    wheel.parent.mkdir()

    def build_wheel(*, foreign_source=False):
        with ZipFile(wheel, "w") as archive:
            archive.writestr("fyralis/__init__.py", "foreign" if foreign_source else "")
            archive.write(
                release_tree / "src/fyralis/evidence/signal_types.md",
                "fyralis/evidence/signal_types.md",
            )
            for migration in (release_tree / "migrations").rglob("*"):
                if migration.is_file():
                    name = "fyralis/" + migration.relative_to(release_tree).as_posix()
                    archive.write(migration, name)

    build_wheel(foreign_source=True)
    with pytest.raises(ValueError, match="wheel source differs from the release"):
        write_manifest(
            release_tree, release_id="release-a", source_revision="fixture", profile="jagadamba"
        )
    build_wheel()
    release = write_manifest(
        release_tree, release_id="release-a", source_revision="fixture", profile="jagadamba"
    )

    def verify():
        return verify_release(
            release, static_root=release_tree / "plugins/web/client/dist", runtime_root=release_tree
        )

    assert verify().profile == "jagadamba"
    extra = release_tree / "src/fyralis/connectors/slack/transport.py"
    extra.parent.mkdir(parents=True)
    extra.write_text("")
    with pytest.raises(ValueError, match="release contains an unused source connector"):
        verify()
    extra.unlink()
    with ZipFile(wheel, "a") as archive:
        archive.writestr("fyralis/connectors/jira/transport.py", "")
    with pytest.raises(ValueError, match="wheel contains an unused source connector"):
        verify()
    build_wheel()
    # Rebuilding a wheel changes its timestamp and other bytes. Qualification binds the new bytes.
    release = write_manifest(
        release_tree, release_id="release-a", source_revision="fixture", profile="jagadamba"
    )
    assert verify().profile == "jagadamba"


def test_jagadamba_team_accepts_reviewed_invoice_tools_and_rejects_other_dispatch():
    from fyralis.app import GoalHostPolicy
    from fyralis.connectors.operations.jagadamba_invoice import (
        ERP_RESOURCE,
        INSPECT_INVOICE,
        REPORT_INVOICE,
        REPORTS_RESOURCE,
        VERIFY_INVOICE,
    )
    from fyralis.foundation import PrincipalContext
    from fyralis.tools import ToolRef
    from scripts.company_host_config import CompanyOperator, CompanyOperators
    from scripts.company_work_preview import LocalWorkConfig
    from scripts.serve_company_work_team import validate_jagadamba_roster

    operator = CompanyOperator(
        policy=GoalHostPolicy(
            principal=PrincipalContext(
                tenant_id="tenant", principal_id="finance", policy_version=1
            ),
            actor_object_id="finance-person",
        ),
        secret_file=Path("unused"),
        invoice_access="import",
    )
    roster = CompanyOperators(operators=(operator,))
    config = LocalWorkConfig.model_validate_json(
        json.dumps(
            {
                "policy_id": "jagadamba-team",
                "policy_version": 1,
                "workspaces": [
                    {"resource_id": ERP_RESOURCE, "root": "/reviewed/erp"},
                    {"resource_id": REPORTS_RESOURCE, "root": "/reviewed/reports"},
                ],
                "tools": [
                    tool.model_dump(mode="json")
                    for tool in (INSPECT_INVOICE, REPORT_INVOICE, VERIFY_INVOICE)
                ],
                "bindings": [
                    {
                        "capability_id": "invoice-report",
                        "capability_version": 1,
                        "binding_version": 1,
                    }
                ],
                "references": [
                    {
                        "key": "workspace",
                        "native_kind": "workspace",
                        "native_id": ERP_RESOURCE,
                        "canonical_id": "synthetic-erp",
                        "evidence_id": "synthetic-erp-source",
                        "payload_digest": "a" * 64,
                        "mention": {"text": "ERP", "start": 0, "end": 3},
                    }
                ],
                "max_model_calls": 6,
                "max_tool_calls": 12,
                "deadline": "2026-12-31T00:00:00Z",
            }
        )
    )
    validate_jagadamba_roster(roster, [config])
    with pytest.raises(ValueError, match="reviewed native workspace"):
        validate_jagadamba_roster(roster, [None])
    with pytest.raises(ValueError, match="does not authorize Goal declarations"):
        invalid = operator.model_copy(
            update={
                "policy": operator.policy.model_copy(
                    update={"declaration_owner_object_ids": frozenset({"finance-person"})}
                )
            }
        )
        validate_jagadamba_roster(CompanyOperators(operators=(invalid,)), [config])
    foreign_tool = ToolRef(tool_id="artifact.write", version=1)
    with pytest.raises(ValueError, match="limited to the reviewed ERP and report tools"):
        validate_jagadamba_roster(
            roster, [config.model_copy(update={"tools": (INSPECT_INVOICE, foreign_tool)})]
        )
