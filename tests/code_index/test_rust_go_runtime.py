import hashlib
import json
from pathlib import Path

from fyralis.code_index import (
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    GoStructuralAnalyzerV1,
    RustStructuralAnalyzerV1,
    select_code_path_v1,
)

GENERATION_ID = "gix_v1_" + "a" * 64
FIXTURES = Path(__file__).parent / "fixtures" / "rust_go_v1"


def test_fixture_files_match_the_immutable_manifest() -> None:
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))

    assert manifest["fixture_id"] == "fyralis-code-index-rust-go-v1"
    assert manifest["files"] == {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(FIXTURES.iterdir())
        if path.suffix in {".go", ".rs"}
    }


def test_rust_analysis_is_deterministic_and_preserves_impl_structure() -> None:
    source = (FIXTURES / "consensus.rs").read_bytes()
    analyzer = RustStructuralAnalyzerV1()

    first = analyzer.analyze(GENERATION_ID, "crates/consensus/src/lib.rs", source)
    replay = analyzer.analyze(GENERATION_ID, "crates/consensus/src/lib.rs", source)

    assert first == replay
    assert first.parse_error_digests == ()
    assert {symbol.qualified_name for symbol in first.symbols} >= {
        "crates::consensus::src::lib::BlockVerifier",
        "crates::consensus::src::lib::BlockVerifier::verify",
        "crates::consensus::src::lib::Checkpoint",
        "crates::consensus::src::lib::Checkpoint::height",
        "crates::consensus::src::lib::résumé_height",
    }
    assert {symbol.symbol_kind for symbol in first.symbols} >= {
        "struct",
        "impl",
        "method",
        "trait",
        "function",
    }
    assert all(symbol.language == "rust" for symbol in first.symbols)
    assert all(edge.authority is CodeEdgeAuthorityV1.STRUCTURAL_EXACT for edge in first.edges)
    assert any(edge.relationship is CodeEdgeRelationshipV1.CONTAINS for edge in first.edges)


def test_go_analysis_is_deterministic_and_qualifies_receiver_methods() -> None:
    source = (FIXTURES / "verifier.go").read_bytes()
    analyzer = GoStructuralAnalyzerV1()

    first = analyzer.analyze(GENERATION_ID, "internal/ledger/verifier.go", source)
    replay = analyzer.analyze(GENERATION_ID, "internal/ledger/verifier.go", source)

    assert first == replay
    assert first.parse_error_digests == ()
    assert {symbol.qualified_name for symbol in first.symbols} == {
        "ledger.BlockVerifier",
        "ledger.BlockVerifier.Verify",
        "ledger.NewVerifier",
    }
    assert {symbol.symbol_kind for symbol in first.symbols} == {"type", "method", "function"}
    assert all(symbol.language == "go" for symbol in first.symbols)
    assert all(edge.authority is CodeEdgeAuthorityV1.STRUCTURAL_EXACT for edge in first.edges)


def test_rust_and_go_parse_errors_fail_closed() -> None:
    rust = RustStructuralAnalyzerV1().analyze(GENERATION_ID, "src/lib.rs", b"pub fn broken( {")
    go = GoStructuralAnalyzerV1().analyze(GENERATION_ID, "main.go", b"package main\nfunc broken( {")

    for result in (rust, go):
        assert result.parse_error_digests
        assert result.chunks == ()
        assert result.symbols == ()
        assert result.edges == ()


def test_path_selection_recognizes_only_the_three_qualified_languages() -> None:
    languages = frozenset({"python", "rust", "go"})
    assert select_code_path_v1("src/lib.rs", enabled_languages=languages).language == "rust"
    assert select_code_path_v1("cmd/server/main.go", enabled_languages=languages).language == "go"
    assert select_code_path_v1("tools/check.py", enabled_languages=languages).language == "python"
    assert (
        select_code_path_v1("frontend/app.ts", enabled_languages=languages).exclusion_reason
        == "unsupported_language"
    )
    assert select_code_path_v1("src/lib.rs").exclusion_reason == "unsupported_language"
