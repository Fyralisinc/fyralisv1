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
        "web/package-lock.json": "{}",
        "web/dist/index.html": "<html>release A</html>",
        "web/dist/release-id.json": json.dumps({"release_id": "release-a"}),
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
    original = (release_tree / "web/dist/index.html").read_bytes()
    (release_tree / "web/dist/index.html").write_text("<html>foreign release B</html>")
    with pytest.raises(ValueError, match="Release file mismatch"):
        preview_host(
            None, release_tree / "web/dist", release_manifest=manifest, runtime_root=release_tree
        )
    (release_tree / "web/dist/index.html").write_bytes(original)
    host = preview_host(
        None, release_tree / "web/dist", release_manifest=manifest, runtime_root=release_tree
    )
    from tests.product.test_browser_product_e2e import invoke

    assert invoke(host, method="GET", path="/")[2] == original


def test_release_rejects_foreign_build_missing_resource_and_changed_runtime(release_tree):
    from scripts.company_release import verify_release, write_manifest

    manifest = write_manifest(release_tree, release_id="release-a", source_revision="fixture")

    def verify():
        return verify_release(
            manifest, static_root=release_tree / "web/dist", runtime_root=release_tree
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
        verify_release(manifest, static_root=release_tree / "web/dist", runtime_root=Path.cwd())
    (release_tree / "web/dist/release-id.json").write_text('{"release_id":"release-b"}')
    with pytest.raises(ValueError, match="Frontend release ID"):
        write_manifest(release_tree, release_id="release-a", source_revision="fixture")


def test_release_source_inventory_excludes_private_goal_prototypes(release_tree):
    from scripts.company_release import source_files

    private = release_tree / "web/src/prototypes/goal-landscape/content.json"
    private.parent.mkdir(parents=True)
    private.write_text('{"private_company_context":"must stay local"}')
    ordinary = release_tree / "web/src/app/App.tsx"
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
        "web/dist/index.html": gate.config_digest(release_tree / "web/dist/index.html"),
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
            release, static_root=release_tree / "web/dist", runtime_root=release_tree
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
        {"source_manifest": proof.source_manifest | {"web/dist/index.html": "0" * 64}},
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
