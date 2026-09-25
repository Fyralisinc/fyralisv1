import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).parents[2]
ARTIFACT_ROOT = ROOT / "tools" / "scip"


def test_pinned_scip_linter_correction_manifest_is_exact_and_complete() -> None:
    manifest = json.loads((ARTIFACT_ROOT / "scip-linter-v0.10.0-fyralis.1.json").read_bytes())

    assert manifest == {
        "artifact_version": "scip-linter-v0.10.0-fyralis.1",
        "build": {
            "expected_linux_amd64_binary_sha256": (
                "0c8e5c2af711abe99c3fe9dbef9a999442ca487f2ffabdc2772fc13f1cae567e"
            ),
            "go_archive_sha256": (
                "d0f743b33e8d8945e6b1f432edd15785c70507121d6e2a723b21285eddf8b57b"
            ),
            "go_version": "go1.26.8",
        },
        "patch": {
            "path": "scip-v0.10.0-global-relationship-pass.patch",
            "sha256": "51ddc5e091be963ccd144b617d638a3bfc9b1afb37f2896cd744f3f5d45eaad1",
        },
        "upstream": {
            "commit_sha": "1c2b6db7e560d5233c944f36e4ac1377cc6963fc",
            "repository": "scip-code/scip",
            "tag": "v0.10.0",
        },
    }
    patch = (ARTIFACT_ROOT / manifest["patch"]["path"]).read_bytes()
    assert hashlib.sha256(patch).hexdigest() == manifest["patch"]["sha256"]


def test_pinned_scip_linter_correction_has_narrow_surface_and_regression() -> None:
    assert "tools/scip/*.patch -whitespace" in (ROOT / ".gitattributes").read_text().splitlines()
    patch = (ARTIFACT_ROOT / "scip-v0.10.0-global-relationship-pass.patch").read_text()

    changed_paths = {
        line.removeprefix("+++ b/") for line in patch.splitlines() if line.startswith("+++ b/")
    }
    assert changed_paths == {"cmd/scip/lint.go", "cmd/scip/lint_test.go"}
    assert "sort.Strings(paths)" in patch
    assert "TestCrossDocumentRelationshipOrderIndependent" in patch
    assert "for iteration := 0; iteration < 256; iteration++" in patch
    assert "SkipLintSymbolParseTest = true" in patch
