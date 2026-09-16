import hashlib
import json
from pathlib import Path

import pytest

from fyralis.code_index import (
    SCIP_PYTHON_INDEXER_MATRIX_DIGEST_V1,
    CodeNodeKindV1,
    CodeReferenceV1,
    PythonStructuralAnalyzerV1,
    import_scip_python_json_v1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "scip_python_v1"
GENERATION_ID = "gix_v1_" + "1" * 64
INDEX_SHA256 = "029114332b53890e01d544d0fa8e10079ccfbefaae9b70fba14c5affae63c899"
JSON_SHA256 = "1fc5b0d679d5ca9ebb73756c456e8d7ee74de51434b8f23a0977f432774a8a3e"


def _sources() -> dict[str, str]:
    return {
        path.relative_to(FIXTURE).as_posix(): path.read_text(encoding="utf-8")
        for root in (FIXTURE / "src", FIXTURE / "tests")
        for path in root.rglob("*.py")
    }


def _symbols():
    analyzer = PythonStructuralAnalyzerV1()
    return tuple(
        symbol
        for path, source in sorted(_sources().items())
        for symbol in analyzer.analyze(GENERATION_ID, path, source.encode()).symbols
    )


def test_pinned_scip_fixture_imports_exact_cross_file_references_deterministically() -> None:
    payload = (FIXTURE / "index.json").read_bytes()
    manifest = json.loads((FIXTURE / "manifest.json").read_bytes())
    assert manifest["authorizes_runtime"] is False
    for path, expected in manifest["files"].items():
        assert hashlib.sha256((FIXTURE / path).read_bytes()).hexdigest() == expected
    assert hashlib.sha256((FIXTURE / "index.scip").read_bytes()).hexdigest() == INDEX_SHA256
    assert hashlib.sha256(payload).hexdigest() == JSON_SHA256
    assert SCIP_PYTHON_INDEXER_MATRIX_DIGEST_V1 == (
        "c9f1c9b57162069902771ec76b5f0c4d534346401dee549115dfd5a5b505a87b"
    )

    imported = import_scip_python_json_v1(
        payload,
        index_digest=INDEX_SHA256,
        lint_clean=True,
        generation_id=GENERATION_ID,
        sources=_sources(),
        symbols=_symbols(),
    )

    assert imported.document_count == 4
    assert imported.definition_count == 14
    assert imported.mapped_definition_count == 4
    assert imported.reference_count == 19
    assert imported.resolved_reference_count == 8
    assert imported.unresolved_reference_count == 11
    assert all(reference.authority == "scip_exact" for reference in imported.references)
    assert any(
        reference.path == "src/atlas/worker.py"
        and reference.target is not None
        and reference.target.node_kind is CodeNodeKindV1.SYMBOL
        and reference.symbol_locator.endswith("CheckpointStore#load().")
        for reference in imported.references
    )

    raw = json.loads(payload)
    raw["documents"].reverse()
    for document in raw["documents"]:
        document["occurrences"].reverse()
    replay = import_scip_python_json_v1(
        json.dumps(raw, ensure_ascii=False, separators=(",", ":")).encode(),
        index_digest=INDEX_SHA256,
        lint_clean=True,
        generation_id=GENERATION_ID,
        sources=dict(reversed(tuple(_sources().items()))),
        symbols=tuple(reversed(_symbols())),
    )
    assert replay == imported


def test_scip_import_preserves_pinned_utf16_reference_columns() -> None:
    imported = import_scip_python_json_v1(
        (FIXTURE / "index.json").read_bytes(),
        index_digest=INDEX_SHA256,
        lint_clean=True,
        generation_id=GENERATION_ID,
        sources=_sources(),
        symbols=_symbols(),
    )

    reference = next(
        item
        for item in imported.references
        if item.path == "tests/worker_canary.py"
        and item.start_line == 6
        and item.symbol_locator.endswith("resume_job().")
    )
    assert reference.position_encoding == "utf16_code_unit"
    assert reference.start_character == 20
    assert reference.end_character == 30


def test_scip_import_rejects_unknown_fields_wrong_tool_paths_and_duplicate_keys() -> None:
    payload = json.loads((FIXTURE / "index.json").read_bytes())
    arguments = {
        "index_digest": INDEX_SHA256,
        "lint_clean": True,
        "generation_id": GENERATION_ID,
        "sources": _sources(),
        "symbols": _symbols(),
    }

    with pytest.raises(ValueError, match="clean pinned-CLI lint"):
        import_scip_python_json_v1(
            (FIXTURE / "index.json").read_bytes(), **{**arguments, "lint_clean": False}
        )

    with pytest.raises(ValueError, match="unknown field"):
        import_scip_python_json_v1(json.dumps({**payload, "future": True}).encode(), **arguments)
    payload["metadata"]["toolInfo"]["version"] = "0.6.7"
    with pytest.raises(ValueError, match="tool identity"):
        import_scip_python_json_v1(json.dumps(payload).encode(), **arguments)
    payload = json.loads((FIXTURE / "index.json").read_bytes())
    payload["documents"][0]["relativePath"] = "../outside.py"
    with pytest.raises(ValueError, match="repository-relative"):
        import_scip_python_json_v1(json.dumps(payload).encode(), **arguments)
    with pytest.raises(ValueError, match="duplicate JSON key"):
        import_scip_python_json_v1(b'{"metadata":{},"metadata":{}}', **arguments)


def test_scip_import_rejects_duplicate_global_definitions() -> None:
    payload = json.loads((FIXTURE / "index.json").read_bytes())
    document = next(
        item for item in payload["documents"] if item["relativePath"] == "src/atlas/checkpoint.py"
    )
    definition = next(
        item
        for item in document["occurrences"]
        if item["symbol"].endswith("CheckpointStore#load().") and item["symbolRoles"] & 1
    )
    document["occurrences"].append(definition)

    with pytest.raises(ValueError, match="duplicate global definition"):
        import_scip_python_json_v1(
            json.dumps(payload).encode(),
            index_digest=INDEX_SHA256,
            lint_clean=True,
            generation_id=GENERATION_ID,
            sources=_sources(),
            symbols=_symbols(),
        )


def test_code_reference_contract_rejects_incoherent_targets_and_ranges() -> None:
    imported = import_scip_python_json_v1(
        (FIXTURE / "index.json").read_bytes(),
        index_digest=INDEX_SHA256,
        lint_clean=True,
        generation_id=GENERATION_ID,
        sources=_sources(),
        symbols=_symbols(),
    )
    reference = imported.references[0]

    with pytest.raises(ValueError, match="exactly one target"):
        CodeReferenceV1(
            **{
                **reference.model_dump(),
                "target": None,
                "unresolved_target_locator": None,
            }
        )
    with pytest.raises(ValueError, match="range"):
        CodeReferenceV1(
            **{
                **reference.model_dump(),
                "end_line": reference.start_line - 1,
            }
        )
