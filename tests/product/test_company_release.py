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

    private = release_tree / 'web/src/prototypes/goal-landscape/content.json'
    private.parent.mkdir(parents=True)
    private.write_text('{"private_company_context":"must stay local"}')
    ordinary = release_tree / 'web/src/app/App.tsx'
    ordinary.parent.mkdir(parents=True)
    ordinary.write_text('export const App = () => null;')
    selected = source_files(release_tree)
    assert private.relative_to(release_tree).as_posix() not in selected
    assert ordinary.relative_to(release_tree).as_posix() in selected
