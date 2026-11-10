import hashlib
import json
from pathlib import Path

import pytest

from fyralis.code_index import (
    SCIP_PYTHON_INDEXER_MATRIX_DIGEST_V1,
    SCIP_PYTHON_INDEXER_SPEC_V1,
    CodeEdgeRelationshipV1,
    CodeNodeKindV1,
    CodeReferenceV1,
    CodeSymbolV1,
    PythonStructuralAnalyzerV1,
    ScipEnrichmentModeV1,
    ScipEnrichmentPolicyV1,
    ScipImportBundleV1,
    ScipIndexerMatrixV1,
    ScipIndexerSpecV1,
    compose_scip_import_bundle_v1,
    derive_scip_indexer_matrix_digest_v1,
    import_scip_json_v1,
    import_scip_python_json_v1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "scip_python_v1"
GENERATION_ID = "gix_v1_" + "1" * 64
INDEX_SHA256 = "029114332b53890e01d544d0fa8e10079ccfbefaae9b70fba14c5affae63c899"
JSON_SHA256 = "1fc5b0d679d5ca9ebb73756c456e8d7ee74de51434b8f23a0977f432774a8a3e"


def _matrix() -> ScipIndexerMatrixV1:
    return ScipIndexerMatrixV1(
        entries=(
            ScipIndexerSpecV1(
                language="rust",
                tool_name="rust-analyzer",
                tool_version="1.90.0",
                runner_artifact_sha256="2" * 64,
                scip_cli_version="0.10.0",
                scip_cli_artifact_sha256="3" * 64,
                position_encoding="utf8_code_unit",
                requires_build_environment=True,
            ),
            ScipIndexerSpecV1(
                language="go",
                tool_name="scip-go",
                tool_version="0.2.7",
                runner_artifact_sha256="4" * 64,
                scip_cli_version="0.10.0",
                scip_cli_artifact_sha256="3" * 64,
                position_encoding="utf8_code_unit",
                requires_build_environment=True,
            ),
        )
    )


def test_scip_policy_is_disabled_by_default_and_binds_a_qualified_matrix() -> None:
    disabled = ScipEnrichmentPolicyV1()
    assert disabled.mode is ScipEnrichmentModeV1.DISABLED
    assert disabled.indexer_matrix is None
    assert disabled.indexer_matrix_digest is None

    matrix = _matrix()
    assert [entry.language for entry in matrix.entries] == ["go", "rust"]
    qualified = ScipEnrichmentPolicyV1(
        mode=ScipEnrichmentModeV1.QUALIFIED,
        indexer_matrix=matrix,
    )
    assert qualified.indexer_matrix_digest == derive_scip_indexer_matrix_digest_v1(matrix)

    with pytest.raises(ValueError, match="qualified SCIP"):
        ScipEnrichmentPolicyV1(mode=ScipEnrichmentModeV1.QUALIFIED)
    with pytest.raises(ValueError, match="disabled SCIP"):
        ScipEnrichmentPolicyV1(indexer_matrix=matrix)


def test_scip_matrix_is_deterministic_and_rejects_ambiguous_language_owners() -> None:
    matrix = _matrix()
    replay = ScipIndexerMatrixV1(entries=tuple(reversed(matrix.entries)))
    assert replay == matrix
    assert derive_scip_indexer_matrix_digest_v1(replay) == derive_scip_indexer_matrix_digest_v1(
        matrix
    )

    with pytest.raises(ValueError, match="one indexer per language"):
        ScipIndexerMatrixV1(entries=(matrix.entries[0], matrix.entries[0]))
    with pytest.raises(ValueError, match="canonical lowercase"):
        ScipIndexerSpecV1(**{**matrix.entries[0].model_dump(), "language": "Rust"})


def test_language_neutral_import_maps_references_and_implementation_edges() -> None:
    payload = (
        Path(__file__).parent / "fixtures" / "scip_rust_go_v1" / "evaluator-index.json"
    ).read_bytes()
    sources = {
        "src/store.rs": "pub trait Store {\n    fn load(&self);\n}\n",
        "src/memory.rs": "// memory\npub struct Memory;\n",
        "src/worker.rs": " " * 29 + "Store\n\n\n" + " " * 10 + "load\n",
    }

    def symbol(identifier: str, path: str, line: int, name: str, kind: str) -> CodeSymbolV1:
        return CodeSymbolV1(
            symbol_id="symbol_v1_" + identifier * 64,
            generation_id=GENERATION_ID,
            language="rust",
            qualified_name=name,
            symbol_kind=kind,
            path=path,
            start_line=line,
            end_line=line,
        )

    imported = import_scip_json_v1(
        payload,
        index_digest=hashlib.sha256(payload).hexdigest(),
        lint_clean=True,
        generation_id=GENERATION_ID,
        sources=sources,
        symbols=(
            symbol("2", "src/store.rs", 1, "Store", "trait"),
            symbol("3", "src/store.rs", 2, "Store.load", "method"),
            symbol("4", "src/memory.rs", 2, "Memory", "struct"),
        ),
        indexer=ScipIndexerSpecV1(
            language="rust",
            tool_name="synthetic-scip",
            tool_version="1.0.0",
            runner_artifact_sha256="5" * 64,
            scip_cli_version="0.10.0",
            scip_cli_artifact_sha256="6" * 64,
            position_encoding="utf8_code_unit",
            requires_build_environment=True,
        ),
    )

    assert imported.language == "rust"
    assert imported.mapped_definition_count == 3
    assert imported.resolved_reference_count == 2
    implementation = [
        edge for edge in imported.edges if edge.relationship is CodeEdgeRelationshipV1.IMPLEMENTS
    ]
    assert len(implementation) == 1
    assert implementation[0].target is not None
    assert implementation[0].target.node_key == "symbol_v1_" + "4" * 64

    with pytest.raises(ValueError, match="tool identity"):
        import_scip_json_v1(
            payload,
            index_digest=hashlib.sha256(payload).hexdigest(),
            lint_clean=True,
            generation_id=GENERATION_ID,
            sources=sources,
            symbols=(),
            indexer=ScipIndexerSpecV1(
                language="rust",
                tool_name="rust-analyzer",
                tool_version="1.0.0",
                runner_artifact_sha256="5" * 64,
                scip_cli_version="0.10.0",
                scip_cli_artifact_sha256="6" * 64,
                position_encoding="utf8_code_unit",
                requires_build_environment=True,
            ),
        )


def test_language_neutral_import_accepts_current_cli_snake_case_json() -> None:
    payload = json.loads(
        (
            Path(__file__).parent / "fixtures" / "scip_rust_go_v1" / "evaluator-index.json"
        ).read_bytes()
    )
    payload["metadata"]["tool_info"] = payload["metadata"].pop("toolInfo")
    payload["metadata"]["project_root"] = payload["metadata"].pop("projectRoot")
    payload["metadata"].pop("textDocumentEncoding")
    payload["metadata"]["text_document_encoding"] = 1
    payload["metadata"]["tool_info"]["arguments"] = ["index"]
    for document in payload["documents"]:
        document["relative_path"] = document.pop("relativePath")
        document["language"] = "rust"
        document["position_encoding"] = 1
        for occurrence in document["occurrences"]:
            occurrence["symbol_roles"] = occurrence.pop("symbolRoles")
            occurrence["TypedRange"] = "diagnostic-only"
        for information in document["symbols"]:
            for relationship in information.get("relationships", []):
                relationship["is_implementation"] = relationship.pop("isImplementation")

    sources = {
        "src/store.rs": "pub trait Store {\n    fn load(&self);\n}\n",
        "src/memory.rs": "// memory\npub struct Memory;\n",
        "src/worker.rs": " " * 29 + "Store\n\n\n" + " " * 10 + "load\n",
    }
    indexer = ScipIndexerSpecV1(
        language="rust",
        tool_name="synthetic-scip",
        tool_version="1.0.0",
        runner_artifact_sha256="5" * 64,
        scip_cli_version="0.10.0",
        scip_cli_artifact_sha256="6" * 64,
        position_encoding="utf8_code_unit",
        requires_build_environment=True,
    )

    imported = import_scip_json_v1(
        json.dumps(payload).encode(),
        index_digest="7" * 64,
        lint_clean=True,
        generation_id=GENERATION_ID,
        sources=sources,
        symbols=(),
        indexer=indexer,
    )

    assert imported.document_count == 3
    assert imported.reference_count == 2

    payload["metadata"]["toolInfo"] = payload["metadata"]["tool_info"]
    with pytest.raises(ValueError, match="ambiguous field spelling"):
        import_scip_json_v1(
            json.dumps(payload).encode(),
            index_digest="7" * 64,
            lint_clean=True,
            generation_id=GENERATION_ID,
            sources=sources,
            symbols=(),
            indexer=indexer,
        )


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


def test_scip_bundle_requires_exactly_one_validated_artifact_per_matrix_language() -> None:
    python_import = import_scip_python_json_v1(
        (FIXTURE / "index.json").read_bytes(),
        index_digest=INDEX_SHA256,
        lint_clean=True,
        generation_id=GENERATION_ID,
        sources=_sources(),
        symbols=_symbols(),
    )
    matrix = ScipIndexerMatrixV1(entries=(SCIP_PYTHON_INDEXER_SPEC_V1,))
    matrix_digest = derive_scip_indexer_matrix_digest_v1(matrix)
    rebound = python_import.__class__(
        **{**python_import.__dict__, "indexer_matrix_digest": matrix_digest}
    )

    bundle = compose_scip_import_bundle_v1(matrix=matrix, imports=(rebound,))

    assert type(bundle) is ScipImportBundleV1
    assert bundle.indexer_matrix_digest == matrix_digest
    assert bundle.document_count == rebound.document_count
    assert bundle.index_digest != rebound.index_digest

    with pytest.raises(ValueError, match="exactly one artifact"):
        compose_scip_import_bundle_v1(matrix=matrix, imports=())
    with pytest.raises(ValueError, match="exactly one artifact"):
        compose_scip_import_bundle_v1(matrix=matrix, imports=(rebound, rebound))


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
