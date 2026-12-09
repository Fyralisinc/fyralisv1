"""Source-bound G0 and separately authorized finite real-model unfamiliar-work cases."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from pydantic import Field, model_validator

from fyralis.foundation import Contract

ROOT = Path(__file__).resolve().parents[1]
VERSION = "unfamiliar-company-work-g0-v6"
REQUIRED = frozenset(
    {
        "native_capability_context",
        "native_ask_correction",
        "native_early_review",
        "native_work_identity",
        "carried_authority",
        "proposal_provenance",
        "exact_component_contract",
        "native_full_lifecycle",
        "independent_outputs",
        "live_isolation_and_accounting",
    }
)


def source_file_manifest(root: Path = ROOT) -> dict[str, str]:
    from scripts.qualification_dependencies import local_dependencies

    paths = {
        p
        for name in ("scripts", "tests/execution", "tests/support")
        for p in (root / name).rglob("*.py")
    }
    # Runtime packages also load non-Python resources (for example the signal catalog).
    paths.update(
        p
        for p in (root / "src/fyralis").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )
    for plugin in ("web", "whatsapp", "sap_b1"):
        plugin_root = root / "plugins" / plugin / "python"
        paths.update(
            p
            for p in (plugin_root / "src").rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
        )
        paths.add(plugin_root / "pyproject.toml")
    paths.update(
        root / name
        for name in (
            "AGENTS.md",
            "pyproject.toml",
            "uv.lock",
            "tests/conftest.py",
            "tests/retrieval/conftest.py",
            "tests/capabilities/test_inquiry_loop.py",
            "tests/product/test_product_human_feedback.py",
            "tests/product/test_browser_product_e2e.py",
            "tests/product/test_ask_work_correction.py",
            "tests/providers/test_work_binding.py",
            "docs/reports/artifacts/unfamiliar-company-work-20261106/run03/live-01/stage-1342206251938916/response.json",
            "docs/reports/artifacts/unfamiliar-company-work-20261106/run03/live-01/stage-1342223084786875/response.json",
            "docs/reports/artifacts/unfamiliar-company-work-20261106/run04/live-01/stage-1345120126628750/response.json",
            "scripts/unfamiliar_work_model_catalog.json",
            "docs/plans/unfamiliar-company-work-real-model-20261106.md",
        )
        if (root / name).is_file()
    )
    paths.update((root / "migrations").rglob("*.sql"))
    paths.add(root / "migrations/manifest.json")
    paths.update(local_dependencies(root, {p for p in paths if p.suffix == ".py"}))
    result = {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)
    }
    return result


def environment_manifest() -> dict[str, str]:
    environment = {
        "python": sys.version,
        "environment": sys.prefix,
        "packages": {
            name: importlib.metadata.version(name)
            for name in (
                "mcp",
                "mcp-types",
                "pydantic",
                "psycopg",
                "python-docx",
                "reportlab",
                "pypdf",
                "openpyxl",
            )
        },
    }
    environment_digest = hashlib.sha256(
        json.dumps(environment, sort_keys=True).encode()
    ).hexdigest()
    from fyralis.providers.codex_transport import CodexCliConfig

    executable = Path(CodexCliConfig().executable)
    return {
        "@environment": environment_digest,
        "@model_cli": hashlib.sha256(executable.read_bytes()).hexdigest(),
    }


def source_manifest(root: Path = ROOT) -> dict[str, str]:
    return source_file_manifest(root) | environment_manifest()


class GateCheck(Contract):
    name: str
    status: Literal["pass", "fail", "not_run"]
    evidence: str


class GateReceipt(Contract):
    version: Literal["unfamiliar-company-work-g0-v6"] = VERSION
    run_id: str = Field(min_length=1)
    source_manifest: dict[str, str]
    checks: tuple[GateCheck, ...]
    native_probe: dict[str, Any]
    lifecycle: dict[str, Any]
    physical_provider_contacts: Literal[0] = 0
    live_allowance_opened: Literal[False] = False

    @model_validator(mode="after")
    def complete_inventory(self) -> GateReceipt:
        names = [c.name for c in self.checks]
        if len(names) != len(set(names)) or set(names) != REQUIRED:
            raise ValueError("G0 must name every required gate exactly once")
        return self

    @property
    def passed(self) -> bool:
        return all(c.status == "pass" for c in self.checks)


def require_live_gate(path: Path, run_id: str, manifest: dict[str, str]) -> GateReceipt:
    """Must run before constructing providers or reserving any physical contact."""
    gate = GateReceipt.model_validate_json(path.read_text())
    if gate.run_id != run_id:
        raise ValueError("Foreign G0 run; no provider contact permitted")
    if gate.source_manifest != manifest:
        raise ValueError("Stale G0 source; no provider contact permitted")
    if not gate.passed:
        raise ValueError("G0 failed or incomplete; no provider contact permitted")
    return gate


def execute_owned(run_id: str, directory: Path, *, gate: Path | None = None) -> dict[str, Any]:
    """G0 controls and live inference get separate empty synthetic databases."""
    from scripts.migrate import apply_migrations
    from scripts.unfamiliar_work_cases import child, models
    from scripts.unfamiliar_work_preflight import authority_restoration, model_config
    from scripts.unfamiliar_work_transport import ModelAllowance
    from tests.support.unfamiliar_company_scenario import install
    from tests.support.unfamiliar_work_journey import primary_and_qualification

    zero = gate is None
    directory.mkdir(parents=True, exist_ok=True)
    dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    config = conninfo_to_dict(dsn)
    if config.get("host", "") not in {"", "localhost", "127.0.0.1", "::1"} and not config.get(
        "host", ""
    ).startswith("/"):
        raise ValueError("Only local owned synthetic PostgreSQL is permitted")
    if config.get("hostaddr") not in {None, "127.0.0.1", "::1"}:
        raise ValueError("Non-loopback PostgreSQL hostaddr is forbidden")
    database = "fyralis_unfamiliar_" + ("g0_" if zero else "live_") + uuid4().hex[:12]
    lifecycle = {
        "database": database,
        "full_company_copy": False,
        "interpreter": sys.executable,
        "isolation_reason": "Keep authored G0 target method out of real-model inventory",
    }
    resource_path = directory / "resources.json"
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone()[
            0
        ]
    lifecycle["oid"] = oid
    resource_path.write_text(json.dumps(lifecycle, indent=2))
    owned = make_conninfo(dsn, dbname=database)
    allowance = None
    result = {}
    try:
        with psycopg.connect(owned) as conn:
            apply_migrations(conn)
        with tempfile.TemporaryDirectory(prefix="fyralis-unfamiliar-") as temp:
            spec = {
                "zero_call": zero,
                "database": database,
                "dsn": owned,
                "workspace": temp,
                "output": str(directory.resolve()),
                "model_config": model_config(),
            }
            if not zero:
                assert gate is not None
                allowance = ModelAllowance(directory, gate, run_id, spec["model_config"]["model"])
                spec.update(
                    gate=str(gate.resolve()),
                    run_id=run_id,
                    private=str(allowance.private.resolve()),
                    gateway=allowance.gateway.url,
                    real_deadline=allowance.started + 90 * 60,
                )
            work, author, ask, guard = models(spec)
            scenario = install(
                lambda: psycopg.connect(owned),
                temp,
                work,
                author,
                ask_model=ask,
                source_guard=guard,
            )
            spec["checkpoint"] = scenario.checkpoint
            spec_path = directory / "process-spec.json"
            # Retained public fixture/policy and issued refs; no oracle answers in model inputs.
            (directory / "setup.json").write_text(
                json.dumps(
                    {
                        "checkpoint": scenario.checkpoint,
                        "cases": scenario.cases,
                        "connections": [scenario.host.connection_id],
                        "tool_ids": [b.ref.model_dump(mode="json") for b in scenario.host.bindings],
                        "grants": [
                            scenario.host.authority.grant(scenario.principal, b.ref).model_dump(
                                mode="json"
                            )
                            for b in scenario.host.bindings
                        ],
                        "connection": scenario.host.authority.connection(
                            scenario.principal.tenant_id, scenario.host.connection_id
                        ).model_dump(mode="json"),
                        "resource_roots": {
                            key: str(value[0])
                            for key, value in scenario.host.artifacts.workspaces.items()
                        },
                        "company_apis": "disconnected",
                        "supplied_primitive_methods": 2,
                        "compound_target_supplied": False
                        if not zero
                        else "G0 authored control only",
                    },
                    indent=2,
                )
            )
            setup_path = directory / "setup.json"
            spec["setup_sha256"] = hashlib.sha256(setup_path.read_bytes()).hexdigest()
            spec_path.write_text(json.dumps(spec, indent=2))
            if allowance is not None:
                allowance.freeze_setup(setup_path, spec_path, gate)

            def restoration(scenario, frame):
                proof = authority_restoration(scenario, frame)
                (directory / "authority-restoration.json").write_text(json.dumps(proof, indent=2))

            try:
                activated = primary_and_qualification(
                    scenario, directory, authority_check=restoration if zero else None
                )
                child(spec_path, "reuse")
                child(spec_path, "readback")
                if zero:
                    from fyralis.semantic_loop import CapabilityReference

                    ref = activated["method"]
                    parent = scenario.host.execution.read(
                        scenario.principal,
                        CapabilityReference(
                            capability_id=ref["capability_id"], version=ref["capability_version"]
                        ),
                        ref["binding_version"],
                    )
                    child_ref = parent.components[0]
                    child_binding = scenario.host.execution.read(
                        scenario.principal,
                        CapabilityReference(
                            capability_id=child_ref.capability_id,
                            version=child_ref.capability_version,
                        ),
                        child_ref.binding_version,
                    )
                    scenario.host.execution.retire(scenario.principal, child_binding)
                    try:
                        scenario.host.execution.read(
                            scenario.principal, parent.capability, parent.version
                        )
                    except PermissionError:
                        (directory / "retired-child-gate.json").write_text(
                            json.dumps(
                                {
                                    "passed": True,
                                    "exact_child": child_ref.model_dump(mode="json"),
                                    "parent_read_denied": True,
                                    "no_retirement_reversal": True,
                                },
                                indent=2,
                            )
                        )
                    else:
                        raise AssertionError("Parent bypassed retired exact child binding")
            except BaseException:
                shutil.copytree(temp, directory / "failed-owned-workspace")
                raise
            result = {
                "passed": True,
                "activated": activated["method"],
                "fresh_process_reuse": True,
                "fresh_readonly_readback": True,
            }
    except BaseException as error:
        (directory / "failure.json").write_text(
            json.dumps(
                {
                    "type": type(error).__name__,
                    "message": str(error),
                },
                indent=2,
            )
        )
        raise
    finally:
        if allowance is not None:
            allowance.close()
        # Export failed native custody too; no model call, continuation or policy renewal.
        with psycopg.connect(owned) as conn:
            for table in ("work", "actions", "workflow_authoring_events", "authority_events"):
                rows = conn.execute(
                    sql.SQL("SELECT row_to_json(t) FROM tool_execution.{} t").format(
                        sql.Identifier(table)
                    )
                ).fetchall()
                (directory / (table + "-rows.json")).write_text(
                    json.dumps([r[0] for r in rows], default=str)
                )
        with psycopg.connect(dsn, autocommit=True) as admin:
            current = admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone()
            clients = admin.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (oid,)
            ).fetchone()[0]
            if current != (oid,) or clients:
                raise RuntimeError("Preserve owned database: changed OID or active clients")
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
            lifecycle["absent_after_retirement"] = (
                admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,)).fetchone()
                is None
            )
        lifecycle.update(owned_workspace_removed=True, free_bytes=shutil.disk_usage(ROOT).free)
        resource_path.write_text(json.dumps(lifecycle, indent=2))
    return {**result, "lifecycle": lifecycle}


def zero_call(
    run_id: str, directory: Path, prior_allowances=(), unknown_usage_authorizations=()
) -> GateReceipt:
    from scripts.unfamiliar_work_oracle import negative_controls
    from scripts.unfamiliar_work_preflight import cli_capture, model_config
    from scripts.unfamiliar_work_transport import carry_allowances, network_gate

    manifest = source_manifest()
    print("G0: actual native lifecycle with authored controls; zero paid contacts", flush=True)
    probe = {
        "authorization_root": str(directory.parent.resolve()),
        "model_config": model_config(),
        "cli_capture": cli_capture(directory / "cli-capture"),
        "oracle_controls": negative_controls(),
        "network": network_gate(sys.executable),
        "carried_allowances": carry_allowances(
            prior_allowances, unknown_usage_authorizations=unknown_usage_authorizations
        ),
    }
    # Rerunnable guard and HTTP-accounting assertions, with no external transport.
    import subprocess

    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--noconftest",
            "-q",
            "tests/execution/test_unfamiliar_company_work_qualification.py",
        ],
        check=True,
        env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
        timeout=60,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            "tests/product/test_ask_work_correction.py",
            "tests/execution/test_work_provider.py",
            "tests/providers/test_workflow_authoring.py::test_lone_unrelated_method_can_be_rejected_semantically_without_forced_selection",
            "tests/providers/test_workflow_authoring.py::test_selection_cannot_invent_methods_or_cite_other_methods_metadata",
            "tests/execution/test_workflow_authoring_service.py::test_draft_review_binds_declared_inputs_and_corrects_unknown_proposal",
            "tests/execution/test_unfamiliar_work_clarification.py",
            "tests/execution/test_unfamiliar_work_identity.py",
            "tests/execution/test_workflow_proposal_custody.py",
            "tests/execution/test_workflow_components.py::test_native_component_reference_corrects_compiles_and_preserves_publication",
            "tests/execution/test_workflow_components.py::test_selected_document_method_retains_current_authenticated_owner",
        ],
        check=True,
        env={
            **os.environ,
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "FYRALIS_ASK_CORRECTION_PROOF_DIR": str((directory / "ask-correction").resolve()),
        },
        timeout=600,
    )
    probe["native_ask_correction"] = {
        adapter: json.loads((directory / "ask-correction" / (adapter + ".json")).read_text())
        for adapter in ("codex", "responses")
    }
    assert all(
        p["passed"] and p["required_fields_preserved"]
        for p in probe["native_ask_correction"].values()
    )
    result = execute_owned(run_id, directory)
    correction = json.loads((directory / "source-owner-correction.json").read_text())
    assert correction["operation"] == "answer"
    assert correction["held"]["phase"] == "needs_input"
    assert correction["held"]["draft"] is None
    assert correction["review"]["phase"] == "review"
    probe["native_early_review"] = {"passed": True, "correction": correction}
    work_ids = {}
    for case in "ABC":
        work = json.loads((directory / (case + "-work.json")).read_text())
        constraints = [
            c for c in work["request"]["argument_constraints"] if c["pointer"] == "/work_id"
        ]
        assert len(constraints) == 1
        assert json.loads(constraints[0]["equals_json"]) == work["request"]["command_id"]
        work_ids[case] = work["request"]["command_id"]
    assert len(set(work_ids.values())) == 3
    probe["native_work_identity"] = {"passed": True, "fresh_ids": work_ids}
    probe.update(result)
    if source_manifest() != manifest:
        raise ValueError("Source changed during G0; dispatch remains blocked")
    return GateReceipt(
        run_id=run_id,
        source_manifest=manifest,
        checks=tuple(
            GateCheck(name=name, status="pass", evidence=str(directory.resolve()))
            for name in sorted(REQUIRED)
        ),
        native_probe=probe,
        lifecycle=result["lifecycle"],
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--zero-call", action="store_true")
    mode.add_argument("--run-cases", action="store_true")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--prior-allowance", type=Path, action="append", default=[])
    parser.add_argument("--unknown-usage-authorization", type=Path, action="append", default=[])
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Preserve previous receipts; use a new output path")
    if args.run_cases:
        if args.prior_allowance or args.unknown_usage_authorization:
            parser.error("Prior allowances must be source-bound in G0 before dispatch")
        if args.preflight is None:
            parser.error("--run-cases requires --preflight")
        require_live_gate(args.preflight, args.run_id, source_manifest())
        result = execute_owned(args.run_id, args.output, gate=args.preflight)
        (args.output / "result.json").write_text(json.dumps(result, indent=2))
    else:
        args.output.mkdir(parents=True)
        receipt = zero_call(
            args.run_id, args.output, args.prior_allowance, args.unknown_usage_authorization
        )
        (args.output / "gate.json").write_text(receipt.model_dump_json(indent=2))
        print(
            json.dumps(
                {
                    "passed": receipt.passed,
                    "provider_contacts": 0,
                    "receipt": str(args.output / "gate.json"),
                }
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
