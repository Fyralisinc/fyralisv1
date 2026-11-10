import hashlib
from pathlib import Path

import pytest

from fyralis.code_index import (
    CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    PYTHON_CHUNKING_POLICY_DIGEST_V1,
    PYTHON_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_GRAMMAR_ID_V1,
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeIndexGenerationIdentityV1,
    PythonStructuralAnalyzerV1,
    derive_code_index_generation_id_v1,
    inventory_repository_v1,
    select_code_path_v1,
)


def _generation_id() -> str:
    identity = CodeIndexGenerationIdentityV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        installation_generation=3,
        provider_repository_id=501,
        repository_commit_sha="a" * 40,
        branch_role="default",
        file_selection_policy_digest=CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=PYTHON_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=(PYTHON_GRAMMAR_ID_V1,),
        chunking_policy_digest=PYTHON_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=None,
        embedding_dimensions=None,
        graph_schema_version=1,
    )
    return derive_code_index_generation_id_v1(identity)


def test_python_tree_sitter_analysis_is_deterministic_structural_and_unicode_safe() -> None:
    source = (
        "class CaféLimiter:\n"
        "    def resume(self, checkpoint: str) -> str:\n"
        "        return checkpoint\n\n"
        "def top_level() -> CaféLimiter:\n"
        "    return CaféLimiter()\n"
    ).encode()
    analyzer = PythonStructuralAnalyzerV1()

    first = analyzer.analyze(_generation_id(), "src/résumé.py", source)
    second = analyzer.analyze(_generation_id(), "src/résumé.py", source)

    assert first == second
    assert first.parse_error_digests == ()
    assert {item.qualified_name for item in first.symbols} == {
        "src.résumé.CaféLimiter",
        "src.résumé.CaféLimiter.resume",
        "src.résumé.top_level",
    }
    assert all(item.language == "python" for item in first.symbols)
    assert any(
        edge.relationship is CodeEdgeRelationshipV1.CONTAINS
        and edge.authority is CodeEdgeAuthorityV1.STRUCTURAL_EXACT
        for edge in first.edges
    )
    assert any(
        edge.relationship is CodeEdgeRelationshipV1.NEXT
        and edge.authority is CodeEdgeAuthorityV1.STRUCTURAL_EXACT
        for edge in first.edges
    )
    assert any("checkpoint" in chunk.text for chunk in first.chunks)


def test_python_parse_errors_are_covered_without_claiming_completeness() -> None:
    result = PythonStructuralAnalyzerV1().analyze(
        _generation_id(), "broken.py", b"def broken(:\n    pass\n"
    )

    assert len(result.parse_error_digests) >= 1
    assert result.symbols == ()
    assert result.chunks == ()
    assert result.edges == ()


def test_overload_declarations_keep_distinct_chunks_and_edges() -> None:
    source = (
        b"from typing import overload\n\n"
        b"@overload\n"
        b"def load(value: str) -> str: ...\n\n"
        b"@overload\n"
        b"def load(value: int) -> int: ...\n\n"
        b"def load(value: object) -> object:\n"
        b"    return value\n"
    )

    result = PythonStructuralAnalyzerV1().analyze(_generation_id(), "loader.py", source)

    assert len([item for item in result.symbols if item.qualified_name == "loader.load"]) == 3
    assert len({item.chunk_id for item in result.chunks}) == len(result.chunks)
    assert len({item.edge_id for item in result.edges}) == len(result.edges)
    assert all(item.source != item.target for item in result.edges)


def test_repeated_qualified_names_keep_lexical_parentage_distinct() -> None:
    source = (
        b"def outer(value: str):\n"
        b"    def inner():\n"
        b"        return value\n"
        b"    return inner()\n\n"
        b"def outer(value: int):\n"
        b"    def inner():\n"
        b"        return value\n"
        b"    return inner()\n"
    )

    result = PythonStructuralAnalyzerV1().analyze(_generation_id(), "nested.py", source)
    outer_ids = {item.symbol_id for item in result.symbols if item.qualified_name == "nested.outer"}
    inner_ids = {
        item.symbol_id for item in result.symbols if item.qualified_name == "nested.outer.inner"
    }
    contains = {
        (item.source.node_key, item.target.node_key)
        for item in result.edges
        if item.relationship is CodeEdgeRelationshipV1.CONTAINS and item.target is not None
    }

    assert len(outer_ids) == 2
    assert len(inner_ids) == 2
    assert {source_id for source_id, target_id in contains if target_id in inner_ids} == outer_ids
    assert not any(
        item.relationship in {CodeEdgeRelationshipV1.NEXT, CodeEdgeRelationshipV1.PREVIOUS}
        and item.source.node_key in inner_ids
        and item.target is not None
        and item.target.node_key in inner_ids
        for item in result.edges
    )


def test_inventory_is_sorted_content_addressed_and_fail_closed(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "ok.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    (tmp_path / "src" / "large.py").write_bytes(b"x" * 65)
    (tmp_path / "README.md").write_text("not executable", encoding="utf-8")
    (tmp_path / "binary.py").write_bytes(b"\x00not-python")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config.py").write_text("secret = True\n", encoding="utf-8")
    (tmp_path / "outside.py").symlink_to("src/ok.py")

    inventory = inventory_repository_v1(tmp_path, _generation_id(), maximum_file_bytes=64)

    assert [item.file.path for item in inventory] == [
        "README.md",
        "binary.py",
        "outside.py",
        "src/large.py",
        "src/ok.py",
    ]
    reasons = {item.file.path: item.file.exclusion_reason for item in inventory}
    assert reasons == {
        "README.md": "unsupported_language",
        "binary.py": "binary_content",
        "outside.py": "symbolic_link",
        "src/large.py": "file_too_large",
        "src/ok.py": None,
    }
    selected = next(item for item in inventory if item.file.path == "src/ok.py")
    assert selected.content == b"def ok():\n    return 1\n"
    assert selected.file.blob_digest == hashlib.sha256(selected.content).hexdigest()
    symlink = next(item for item in inventory if item.file.path == "outside.py")
    assert symlink.file.blob_digest == hashlib.sha256(b"src/ok.py").hexdigest()
    assert all(item.content is None for item in inventory if item.file.excluded)


def test_path_selection_classifies_fifty_thousand_paths_without_universal_language_claim() -> None:
    decisions = tuple(
        select_code_path_v1(f"packages/p{index}/module.py") for index in range(50_000)
    )

    assert len(decisions) == 50_000
    assert all(item.language == "python" and item.exclusion_reason is None for item in decisions)
    unsupported = select_code_path_v1("frontend/app.ts")
    assert unsupported.language is None
    assert unsupported.exclusion_reason == "unsupported_language"


def test_repository_inventory_qualifies_fifty_thousand_synthetic_files(tmp_path: Path) -> None:
    for directory_number in range(100):
        directory = tmp_path / f"package-{directory_number:03d}"
        directory.mkdir()
        for file_number in range(500):
            (directory / f"asset-{file_number:03d}.txt").touch()

    inventory = inventory_repository_v1(tmp_path, _generation_id())

    assert len(inventory) == 50_000
    assert all(item.file.exclusion_reason == "unsupported_language" for item in inventory)
    assert inventory[0].file.path == "package-000/asset-000.txt"
    assert inventory[-1].file.path == "package-099/asset-499.txt"


@pytest.mark.parametrize(
    "path",
    ("../escape.py", "/absolute.py", "src//bad.py", "src\\bad.py", "src/./bad.py"),
)
def test_path_selection_rejects_non_repository_relative_paths(path: str) -> None:
    with pytest.raises(ValueError, match="repository-relative"):
        select_code_path_v1(path)
