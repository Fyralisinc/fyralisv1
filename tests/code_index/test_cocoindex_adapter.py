import hashlib
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_EXTRACTOR_ID_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    COCOINDEX_VERSION_V1,
    CocoIndexChunkingPolicyV1,
    CocoIndexCodeAnalyzerV1,
    CocoIndexStructuralAnalyzerV1,
    CodeChunkExtractionModeV1,
    CodeEdgeRelationshipV1,
    canonical_code_blob_analysis_bytes_v1,
    derive_cocoindex_chunking_policy_digest_v1,
    inventory_repository_v1,
    validate_code_blob_analysis_source_v1,
)

GENERATION_ID = "gix_v1_" + "a" * 64


def test_public_code_index_import_does_not_initialize_cocoindex() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; import fyralis.code_index; "
                "assert not any(name == 'cocoindex' or name.startswith('cocoindex.') "
                "for name in sys.modules)"
            ),
        ],
        check=True,
        env={**os.environ, "COCOINDEX_DISABLE_USAGE_TRACKING": "0"},
    )


def test_adapter_is_deterministic_unicode_exact_and_networkless(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject_network(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("CocoIndex blob analysis attempted network access")

    monkeypatch.setattr(socket.socket, "connect", reject_network)
    monkeypatch.setattr(socket.socket, "connect_ex", reject_network)
    monkeypatch.setenv("COCOINDEX_DISABLE_USAGE_TRACKING", "0")
    source = (
        "// naïve café fixture ☕\n"
        "export function calculateRetry(attempt: number): number {\n"
        "  return Math.min(attempt, 8);\n"
        "}\n\n"
        "export function shouldRetry(status: number): boolean {\n"
        "  return status === 429 || status >= 500;\n"
        "}\n"
    )
    policy = CocoIndexChunkingPolicyV1(
        chunk_size=120,
        min_chunk_size=40,
        chunk_overlap=20,
    )
    analyzer = CocoIndexCodeAnalyzerV1(policy=policy)

    first = analyzer.analyze(filename="src/retry.ts", source=source)
    second = analyzer.analyze(filename="src/retry.ts", source=source)

    assert os.environ["COCOINDEX_DISABLE_USAGE_TRACKING"] == "1"
    assert first.detected_language == "typescript"
    assert first.extraction_mode is CodeChunkExtractionModeV1.SYNTAX_AWARE
    assert first.extractor_id == COCOINDEX_EXTRACTOR_ID_V1
    assert first.extractor_version == COCOINDEX_VERSION_V1
    assert first.chunking_policy_digest == derive_cocoindex_chunking_policy_digest_v1(policy)
    assert first.chunks
    assert canonical_code_blob_analysis_bytes_v1(first) == canonical_code_blob_analysis_bytes_v1(
        second
    )
    validate_code_blob_analysis_source_v1(first, source)
    assert any("calculateRetry" in chunk.text for chunk in first.chunks)
    assert any(chunk.start_byte_offset > chunk.start_char_offset for chunk in first.chunks)


def test_adapter_reports_unknown_language_fallback_and_empty_source() -> None:
    analyzer = CocoIndexCodeAnalyzerV1()
    fallback_source = "alpha section\n\nbeta section\n\ngamma section\n"

    fallback = analyzer.analyze(filename="policy.unknownlang", source=fallback_source)
    detected_without_syntax = analyzer.analyze(filename="policy.zig", source=fallback_source)
    empty = analyzer.analyze(filename="empty.unknownlang", source="")

    assert fallback.detected_language is None
    assert fallback.extraction_mode is CodeChunkExtractionModeV1.SEPARATOR_FALLBACK
    assert fallback.chunks
    validate_code_blob_analysis_source_v1(fallback, fallback_source)
    assert detected_without_syntax.detected_language == "zig"
    assert detected_without_syntax.extraction_mode is CodeChunkExtractionModeV1.SEPARATOR_FALLBACK
    validate_code_blob_analysis_source_v1(detected_without_syntax, fallback_source)
    assert empty.detected_language is None
    assert empty.extraction_mode is CodeChunkExtractionModeV1.SEPARATOR_FALLBACK
    assert empty.source_byte_size == 0
    assert empty.blob_digest == hashlib.sha256(b"").hexdigest()
    assert empty.chunks == ()
    validate_code_blob_analysis_source_v1(empty, "")


def test_generation_adapter_converts_chunks_and_preserves_qualified_symbol_enrichment() -> None:
    source = (
        "class CaféLimiter:\n"
        "    def resume(self, checkpoint: str) -> str:\n"
        "        return checkpoint\n\n"
        "def top_level() -> CaféLimiter:\n"
        "    return CaféLimiter()\n"
    ).encode()
    analyzer = CocoIndexStructuralAnalyzerV1(
        analyzer=CocoIndexCodeAnalyzerV1(
            policy=CocoIndexChunkingPolicyV1(
                chunk_size=80,
                min_chunk_size=30,
                chunk_overlap=10,
            )
        )
    )

    analysis = analyzer.analyze(GENERATION_ID, "src/résumé.py", source)
    replay = analyzer.analyze(GENERATION_ID, "src/résumé.py", source)

    assert analysis == replay
    assert analysis.chunks
    assert {symbol.qualified_name for symbol in analysis.symbols} == {
        "src.résumé.CaféLimiter",
        "src.résumé.CaféLimiter.resume",
        "src.résumé.top_level",
    }
    assert all(chunk.structural_path[0] == "cocoindex" for chunk in analysis.chunks)
    assert any(edge.relationship is CodeEdgeRelationshipV1.NEXT for edge in analysis.edges)
    assert any(
        edge.relationship in {CodeEdgeRelationshipV1.PARENT, CodeEdgeRelationshipV1.CHILD}
        for edge in analysis.edges
    )
    node_keys = (
        {chunk.chunk_id for chunk in analysis.chunks}
        | {symbol.symbol_id for symbol in analysis.symbols}
        | {"src/résumé.py"}
    )
    assert all(
        edge.source.node_key in node_keys
        and (edge.target is None or edge.target.node_key in node_keys)
        for edge in analysis.edges
    )


def test_generation_adapter_supports_new_syntax_language_without_claiming_symbols() -> None:
    source = (
        b"pragma solidity ^0.8.20;\n"
        b"contract RetryVault {\n"
        b"  uint256 public retryLimit = 8;\n"
        b"  function canRetry(uint256 attempt) external view returns (bool) {\n"
        b"    return attempt < retryLimit;\n"
        b"  }\n"
        b"}\n"
    )

    analysis = CocoIndexStructuralAnalyzerV1().analyze(
        GENERATION_ID, "contracts/RetryVault.sol", source
    )

    assert CocoIndexStructuralAnalyzerV1().symbol_enrichment_languages == frozenset(
        {"go", "python", "rust"}
    )
    assert analysis.chunks
    assert analysis.symbols == ()
    assert analysis.parse_error_digests == ()
    assert any("canRetry" in chunk.text for chunk in analysis.chunks)


def test_generation_adapter_keeps_generic_chunks_when_optional_symbol_enrichment_fails() -> None:
    source = b"def incomplete(:\n    pass\n"

    analysis = CocoIndexStructuralAnalyzerV1().analyze(GENERATION_ID, "src/incomplete.py", source)

    assert analysis.chunks
    assert analysis.symbols == ()
    assert analysis.parse_error_digests == ()
    assert analysis.enrichment_error_digests
    assert any("def incomplete" in chunk.text for chunk in analysis.chunks)


def test_cocoindex_inventory_selects_only_exact_syntax_capability(tmp_path: Path) -> None:
    root = tmp_path
    (root / "retry.ts").write_text("export const retryLimit = 8;\n", encoding="utf-8")
    (root / "vault.sol").write_text("contract Vault {}\n", encoding="utf-8")
    (root / "future.zig").write_text("pub fn main() void {}\n", encoding="utf-8")
    (root / "notes.txt").write_text("not code\n", encoding="utf-8")
    analyzer = CocoIndexCodeAnalyzerV1()

    inventory = inventory_repository_v1(
        root,
        GENERATION_ID,
        path_selector=analyzer.select_syntax_path,
    )

    assert {item.file.path: item.file.language for item in inventory} == {
        "future.zig": None,
        "notes.txt": None,
        "retry.ts": "typescript",
        "vault.sol": "solidity",
    }
    assert {
        item.file.path: item.file.exclusion_reason for item in inventory if item.file.excluded
    } == {
        "future.zig": "unsupported_syntax_language",
        "notes.txt": "unsupported_language",
    }
    assert (
        derive_cocoindex_chunking_policy_digest_v1(CocoIndexChunkingPolicyV1())
        == COCOINDEX_CHUNKING_POLICY_DIGEST_V1
    )
    assert len(COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1) == 64
    assert len(COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1) == 64
    assert COCOINDEX_GRAMMAR_PROFILE_V1 == ("cocoindex-core@1.0.23",)


def test_policy_is_strict_bounded_and_digest_sensitive() -> None:
    policy = CocoIndexChunkingPolicyV1(
        chunk_size=2_000,
        min_chunk_size=800,
        chunk_overlap=200,
    )
    changed = policy.model_copy(update={"chunk_overlap": 201})

    assert derive_cocoindex_chunking_policy_digest_v1(policy) != (
        derive_cocoindex_chunking_policy_digest_v1(changed)
    )
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CocoIndexChunkingPolicyV1.model_validate(
            {**policy.model_dump(mode="python"), "tenant_id": "forbidden"},
            strict=True,
        )
    with pytest.raises(ValidationError, match="less than chunk_size"):
        CocoIndexChunkingPolicyV1(chunk_size=100, min_chunk_size=50, chunk_overlap=100)
    with pytest.raises(ValidationError, match="no larger than chunk_size"):
        CocoIndexChunkingPolicyV1(chunk_size=100, min_chunk_size=101, chunk_overlap=10)


def test_adapter_rejects_invalid_inputs_and_dependency_version_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analyzer = CocoIndexCodeAnalyzerV1()

    with pytest.raises(TypeError, match="filename must be exact str"):
        analyzer.analyze(filename=object(), source="x")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="filename must be non-empty"):
        analyzer.analyze(filename=" ", source="x")
    with pytest.raises(ValueError, match="filename contains forbidden"):
        analyzer.analyze(filename="bad\x00.py", source="x")
    with pytest.raises(TypeError, match="source must be exact str"):
        analyzer.analyze(filename="x.py", source=b"x")  # type: ignore[arg-type]

    monkeypatch.setattr(
        "fyralis.code_index.cocoindex_adapter._installed_cocoindex_version",
        lambda: "9.9.9",
    )
    with pytest.raises(RuntimeError, match="version mismatch"):
        analyzer.analyze(filename="x.py", source="x = 1\n")


def test_adapter_fails_clearly_when_optional_dependency_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(_name: str) -> object:
        error = ModuleNotFoundError("No module named 'cocoindex'")
        error.name = "cocoindex"
        raise error

    monkeypatch.setattr("fyralis.code_index.cocoindex_adapter.importlib.import_module", missing)

    with pytest.raises(RuntimeError, match="optional dependency"):
        CocoIndexCodeAnalyzerV1().analyze(filename="x.py", source="x = 1\n")
