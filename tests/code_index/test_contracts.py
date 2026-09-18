import hashlib
import json
from pathlib import Path
from typing import cast

import pytest
from pydantic import BaseModel, ValidationError

from fyralis.code_index import (
    CodeChunkV1,
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeFileV1,
    CodeGraphCoverageV1,
    CodeIndexAuthorityV1,
    CodeIndexBuildReceiptV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexGenerationStatusV1,
    CodeIndexGenerationV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeSearchHitV1,
    CodeSymbolV1,
    canonical_code_index_generation_identity_bytes_v1,
    derive_code_index_generation_id_v1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "contracts_v1"


def _fixture(name: str) -> dict[str, object]:
    value = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _parse[T: BaseModel](model: type[T], value: object) -> T:
    return model.model_validate_json(json.dumps(value), strict=True)


def test_generation_is_bound_to_exact_authority_commit_and_policy_digests() -> None:
    generation = _parse(CodeIndexGenerationV1, _fixture("generation.json"))

    assert generation.status is CodeIndexGenerationStatusV1.BUILDING
    assert generation.identity.provider_repository_id == 501
    assert generation.identity.repository_commit_sha == "a" * 40
    assert generation.identity.branch_role == "default"
    assert generation.identity.tree_sitter_grammars == ("python@synthetic-v1",)
    assert generation.identity.scip_indexer_matrix_digest is None
    assert generation.identity.embedding_model_digest is None
    assert generation.generation_id == derive_code_index_generation_id_v1(generation.identity)

    value = _fixture("generation.json")
    with pytest.raises(ValidationError, match="does not match"):
        _parse(CodeIndexGenerationV1, {**value, "generation_id": "gix_v1_" + "0" * 64})
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _parse(CodeIndexGenerationV1, {**value, "connection_string": "forbidden"})
    with pytest.raises(ValidationError, match="unique"):
        identity = value["identity"]
        assert isinstance(identity, dict)
        _parse(
            CodeIndexGenerationV1,
            {
                **value,
                "identity": {
                    **identity,
                    "tree_sitter_grammars": ["python@synthetic-v1", "python@synthetic-v1"],
                },
            },
        )


def test_runtime_authority_can_represent_total_repository_revocation() -> None:
    authority = CodeIndexAuthorityV1(
        active=True,
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=3,
        allowed_repository_ids=(),
    )

    assert authority.allowed_repository_ids == ()


def test_search_hit_payload_is_discriminated_by_hit_kind() -> None:
    base = {
        "node_key": "chunk_v1_" + "1" * 64,
        "generation_id": "gix_v1_" + "2" * 64,
        "provider_repository_id": 501,
        "repository_commit_sha": "a" * 40,
        "path": "src/retry.py",
        "start_line": 1,
        "end_line": 2,
    }

    with pytest.raises(ValidationError, match="chunk hit"):
        CodeSearchHitV1(
            **base,
            hit_kind="chunk",
            qualified_name="retry.resume",
            text="def resume(): ...",
        )
    with pytest.raises(ValidationError, match="symbol hit"):
        CodeSearchHitV1(
            **base,
            hit_kind="symbol",
            qualified_name="retry.resume",
            text="def resume(): ...",
        )


def test_generation_identity_bytes_are_deterministic_and_domain_separated() -> None:
    value = _fixture("generation.json")["identity"]
    assert isinstance(value, dict)
    identity = _parse(CodeIndexGenerationIdentityV1, value)
    grammars = cast(list[str], value["tree_sitter_grammars"])
    reordered = _parse(
        CodeIndexGenerationIdentityV1,
        {**value, "tree_sitter_grammars": list(reversed(grammars))},
    )

    assert canonical_code_index_generation_identity_bytes_v1(identity) == (
        canonical_code_index_generation_identity_bytes_v1(reordered)
    )
    assert derive_code_index_generation_id_v1(identity).startswith("gix_v1_")
    changed_commit = identity.model_copy(update={"repository_commit_sha": "b" * 40})
    assert derive_code_index_generation_id_v1(changed_commit) != derive_code_index_generation_id_v1(
        identity
    )
    overlay = CodeIndexGenerationIdentityV1.model_validate(
        {**identity.model_dump(mode="python"), "branch_role": "pull_request_head_overlay"},
        strict=True,
    )
    assert overlay.branch_role == "pull_request_head_overlay"
    assert derive_code_index_generation_id_v1(overlay) != derive_code_index_generation_id_v1(
        identity
    )

    class IdentitySubclass(CodeIndexGenerationIdentityV1):
        pass

    subclass = IdentitySubclass.model_validate(identity.model_dump(mode="python"), strict=True)
    with pytest.raises(TypeError, match="exact CodeIndexGenerationIdentityV1"):
        canonical_code_index_generation_identity_bytes_v1(subclass)

    forged = CodeIndexGenerationIdentityV1.model_construct(
        **{**identity.model_dump(mode="python"), "tenant_id": ""}
    )
    with pytest.raises(ValidationError, match="blank"):
        derive_code_index_generation_id_v1(forged)


def test_file_chunk_and_symbol_spans_are_closed_and_generation_bound() -> None:
    file = CodeFileV1(
        generation_id="gix_v1_" + "1" * 64,
        path="src/retry.py",
        blob_digest="2" * 64,
        language="python",
        byte_size=512,
        excluded=False,
        exclusion_reason=None,
    )
    chunk = CodeChunkV1(
        chunk_id="chunk_v1_" + "3" * 64,
        generation_id=file.generation_id,
        path=file.path,
        structural_path=("class:RateLimiter", "method:resume"),
        start_line=10,
        end_line=24,
        content_digest="4" * 64,
        text="def resume(self):\n    ...",
    )
    symbol = CodeSymbolV1(
        symbol_id="symbol_v1_" + "5" * 64,
        generation_id=file.generation_id,
        language="python",
        qualified_name="retry.RateLimiter.resume",
        symbol_kind="method",
        path=file.path,
        start_line=10,
        end_line=24,
    )

    assert chunk.end_line == symbol.end_line
    with pytest.raises(ValidationError, match="end line"):
        CodeChunkV1(**{**chunk.model_dump(), "end_line": 9})
    with pytest.raises(ValidationError, match="exclusion reason"):
        CodeFileV1(**{**file.model_dump(), "excluded": True})
    for invalid_path in ("/src/retry.py", "../retry.py", "src//retry.py", "src\\retry.py"):
        with pytest.raises(ValidationError, match="repository-relative"):
            CodeFileV1(**{**file.model_dump(), "path": invalid_path})


def test_edges_distinguish_exact_relationships_from_candidates() -> None:
    edge = _parse(CodeEdgeV1, _fixture("edge.json"))

    assert edge.relationship is CodeEdgeRelationshipV1.REFERENCES
    assert edge.authority is CodeEdgeAuthorityV1.SCIP_EXACT
    assert edge.source == CodeNodeReferenceV1(
        node_kind=CodeNodeKindV1.SYMBOL,
        node_key="symbol_v1_" + "7" * 64,
    )
    assert edge.target is not None
    assert edge.unresolved_target_locator is None

    value = _fixture("edge.json")
    with pytest.raises(ValidationError, match="exactly one target"):
        _parse(CodeEdgeV1, {**value, "unresolved_target_locator": "python:retry:unknown"})
    with pytest.raises(ValidationError, match="possible-call"):
        _parse(CodeEdgeV1, {**value, "relationship": "possible_call", "authority": "scip_exact"})
    candidate = _parse(
        CodeEdgeV1,
        {
            **value,
            "relationship": "possible_call",
            "authority": "syntactic_candidate",
            "target": None,
            "unresolved_target_locator": "python:retry:backoff",
        },
    )
    assert candidate.authority is CodeEdgeAuthorityV1.SYNTACTIC_CANDIDATE
    with pytest.raises(ValidationError, match="possible-call"):
        _parse(
            CodeEdgeV1,
            {
                **value,
                "relationship": "possible_call",
                "authority": "semantic_candidate",
                "target": None,
                "unresolved_target_locator": "python:retry:backoff",
            },
        )

    dependency = CodeEdgeV1(
        edge_id="edge_v1_" + "9" * 64,
        generation_id=edge.generation_id,
        source=CodeNodeReferenceV1(
            node_kind=CodeNodeKindV1.FILE,
            node_key="pyproject.toml",
        ),
        relationship=CodeEdgeRelationshipV1.DECLARES_DEPENDENCY,
        target=CodeNodeReferenceV1(
            node_kind=CodeNodeKindV1.EXTERNAL_PACKAGE,
            node_key="pypi:psycopg",
        ),
        unresolved_target_locator=None,
        authority=CodeEdgeAuthorityV1.MANIFEST_DECLARED,
        producer="synthetic-manifest-parser",
        producer_version="v1",
    )
    assert dependency.source.node_kind is CodeNodeKindV1.FILE


def test_coverage_never_turns_partial_analysis_into_complete_analysis() -> None:
    coverage = CodeGraphCoverageV1(
        generation_id="gix_v1_" + "1" * 64,
        total_files=12,
        selected_files=10,
        parsed_files=9,
        excluded_files=2,
        failed_files=1,
        unresolved_references=3,
        tree_sitter_complete=False,
        scip_enabled=False,
        scip_complete=False,
        embedding_enabled=False,
        embedding_complete=False,
        error_digests=("6" * 64,),
    )
    assert coverage.tree_sitter_complete is False

    with pytest.raises(ValidationError, match="file counts"):
        CodeGraphCoverageV1(**{**coverage.model_dump(), "parsed_files": 11})
    with pytest.raises(ValidationError, match="SCIP cannot be complete"):
        CodeGraphCoverageV1(**{**coverage.model_dump(), "scip_complete": True})


def test_build_receipt_distinguishes_extraction_from_syntax_diagnostics() -> None:
    value = {
        "generation_id": "gix_v1_" + "1" * 64,
        "status": "current",
        "graph_digest": "2" * 64,
        "total_files": 1,
        "selected_files": 1,
        "parsed_files": 1,
        "excluded_files": 0,
        "failed_files": 0,
        "reused_blob_analyses": 0,
        "analyzed_blobs": 1,
        "chunk_count": 1,
        "symbol_count": 0,
        "edge_count": 1,
        "tree_sitter_complete": True,
        "error_digests": (),
    }
    owned = CodeIndexBuildReceiptV1.model_validate(value, strict=True)
    cocoindex = CodeIndexBuildReceiptV1.model_validate(
        {
            **value,
            "extraction_profile": "cocoindex_core_v1",
            "syntax_diagnostics_available": False,
        },
        strict=True,
    )

    assert owned.extraction_profile == "owned_tree_sitter_v1"
    assert owned.syntax_diagnostics_available is True
    assert cocoindex.tree_sitter_complete is True
    assert cocoindex.syntax_diagnostics_available is False
    assert cocoindex.symbol_enrichment_eligible_files is None
    assert cocoindex.symbol_enrichment_completed_files is None
    assert cocoindex.symbol_enrichment_failed_files is None
    with pytest.raises(ValidationError, match="does not expose syntax diagnostics"):
        CodeIndexBuildReceiptV1.model_validate(
            {**cocoindex.model_dump(mode="python"), "syntax_diagnostics_available": True},
            strict=True,
        )


def test_build_receipt_validates_optional_symbol_enrichment_coverage() -> None:
    receipt = CodeIndexBuildReceiptV1.model_validate(
        {
            "generation_id": "gix_v1_" + "1" * 64,
            "status": "current",
            "graph_digest": "2" * 64,
            "total_files": 2,
            "selected_files": 2,
            "parsed_files": 2,
            "excluded_files": 0,
            "failed_files": 0,
            "reused_blob_analyses": 0,
            "analyzed_blobs": 2,
            "chunk_count": 2,
            "symbol_count": 1,
            "edge_count": 2,
            "extraction_profile": "cocoindex_core_v1",
            "syntax_diagnostics_available": False,
            "symbol_enrichment_eligible_files": 1,
            "symbol_enrichment_completed_files": 0,
            "symbol_enrichment_failed_files": 1,
            "symbol_enrichment_error_digests": ("3" * 64,),
            "tree_sitter_complete": True,
            "error_digests": (),
        },
        strict=True,
    )

    assert receipt.symbol_enrichment_failed_files == 1
    with pytest.raises(ValidationError, match="enrichment counts"):
        CodeIndexBuildReceiptV1.model_validate(
            {
                **receipt.model_dump(mode="python"),
                "symbol_enrichment_completed_files": 1,
            },
            strict=True,
        )


def test_contract_fixtures_are_immutable_and_contain_no_source_code_or_credentials() -> None:
    manifest = _fixture("manifest.json")
    files = manifest["files"]
    assert isinstance(files, dict)
    for filename, expected_digest in files.items():
        assert isinstance(filename, str)
        assert isinstance(expected_digest, str)
        assert hashlib.sha256((FIXTURES / filename).read_bytes()).hexdigest() == expected_digest

    joined = b"".join((FIXTURES / name).read_bytes() for name in sorted(files))
    assert b"PRIVATE KEY" not in joined
    assert b"ghp_" not in joined
    assert b"def " not in joined


def test_generation_identity_is_immutable() -> None:
    identity = _parse(CodeIndexGenerationIdentityV1, _fixture("generation.json")["identity"])
    with pytest.raises(ValidationError, match="frozen"):
        identity.provider_repository_id = 999
