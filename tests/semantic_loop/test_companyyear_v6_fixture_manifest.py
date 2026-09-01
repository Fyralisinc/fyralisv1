import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "tests/semantic_loop/fixtures/companyyear_v6/manifest.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_companyyear_v6_acceptance_fixture_is_bound_to_preserved_run_bytes() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    bundle = ROOT / manifest["source_bundle"]

    assert len(manifest["unique_pronoun_failures"]) == 4
    assert {item["error_code"] for item in manifest["unique_pronoun_failures"]} == {
        "unknown_object[it]",
        "unknown_object[its]",
    }
    for relative, digest in manifest["source_artifacts"].items():
        assert _sha256(bundle / relative) == digest
    accepted = manifest["accepted_fixture"]
    assert _sha256(ROOT / accepted["path"]) == accepted["sha256"]
