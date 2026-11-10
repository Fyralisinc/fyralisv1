import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from fyralis.code_index import (
    CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeIndexGenerationIdentityV1,
    CodeNodeKindV1,
    CodeRepositoryMappingV1,
    analyze_manifest_dependencies_v1,
    derive_code_index_generation_id_v1,
    derive_dependency_resolver_policy_digest_v1,
    inventory_repository_v1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "manifest_dependencies_v1"


def test_manifest_fixture_is_immutable_and_does_not_authorize_runtime() -> None:
    manifest = json.loads((FIXTURE / "fixture-manifest.json").read_text())

    assert manifest["schema_version"] == "fyralis-manifest-dependency-fixture-v1"
    assert manifest["authorizes_runtime"] is False
    for path, expected in manifest["files"].items():
        assert hashlib.sha256((FIXTURE / path).read_bytes()).hexdigest() == expected


def _mappings() -> tuple[CodeRepositoryMappingV1, ...]:
    return (
        CodeRepositoryMappingV1(
            external_locator="github:fyralisinc/platform-workflows",
            target_provider_repository_id=502,
            approval_reference="catalog-change-17",
        ),
        CodeRepositoryMappingV1(
            external_locator="npm:@fyralis/search",
            target_provider_repository_id=503,
            approval_reference="catalog-change-18",
        ),
    )


def _identity(mappings: tuple[CodeRepositoryMappingV1, ...]) -> CodeIndexGenerationIdentityV1:
    from fyralis.code_index import (
        PYTHON_CHUNKING_POLICY_DIGEST_V1,
        PYTHON_GRAMMAR_BUNDLE_DIGEST_V1,
        PYTHON_GRAMMAR_ID_V1,
    )

    return CodeIndexGenerationIdentityV1(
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
        dependency_resolver_policy_digest=derive_dependency_resolver_policy_digest_v1(mappings),
        embedding_model_digest=None,
        embedding_dimensions=None,
        graph_schema_version=1,
    )


def test_manifest_analysis_is_deterministic_and_maps_only_explicit_catalog_entries(
    tmp_path: Path,
) -> None:
    root = tmp_path / "Café-repository"
    shutil.copytree(FIXTURE, root)
    (root / ".github/workflows/duplicate.yml").unlink()
    mappings = _mappings()
    identity = _identity(mappings)
    generation_id = derive_code_index_generation_id_v1(identity)
    inventory = inventory_repository_v1(root, generation_id)

    first = analyze_manifest_dependencies_v1(
        root,
        generation_id=generation_id,
        inventory=inventory,
        repository_mappings=mappings,
    )
    replay = analyze_manifest_dependencies_v1(
        root,
        generation_id=generation_id,
        inventory=tuple(reversed(inventory)),
        repository_mappings=tuple(reversed(mappings)),
    )

    assert replay == first
    assert first.document_count == 3
    assert {(item.path, item.external_locator) for item in first.declarations} == {
        ("pyproject.toml", "pypi:httpx"),
        ("pyproject.toml", "pypi:psycopg"),
        ("pyproject.toml", "pypi:pytest"),
        ("package.json", "npm:@fyralis/search"),
        ("package.json", "npm:react"),
        ("package.json", "npm:vitest"),
        (".github/workflows/verify.yml", "github:actions/checkout"),
        (".github/workflows/verify.yml", "github:fyralisinc/platform-workflows"),
    }
    assert first.ignored_reference_count == 3
    declared = [
        edge for edge in first.edges if edge.authority is CodeEdgeAuthorityV1.MANIFEST_DECLARED
    ]
    approved = [
        edge for edge in first.edges if edge.authority is CodeEdgeAuthorityV1.CATALOG_APPROVED
    ]
    assert len(declared) == 8
    assert len(approved) == 2
    assert all(edge.relationship is CodeEdgeRelationshipV1.DECLARES_DEPENDENCY for edge in declared)
    assert {
        (edge.source.node_key, edge.target.node_key if edge.target else None) for edge in approved
    } == {
        ("github:fyralisinc/platform-workflows", "github_repository_id:502"),
        ("npm:@fyralis/search", "github_repository_id:503"),
    }
    assert all(edge.source.node_kind is CodeNodeKindV1.EXTERNAL_PACKAGE for edge in approved)
    assert first.mapped_declaration_count == 2
    assert first.unmapped_declaration_count == 6


def test_dependency_policy_digest_binds_exact_approval_and_target() -> None:
    mappings = _mappings()

    assert derive_dependency_resolver_policy_digest_v1(tuple(reversed(mappings))) == (
        derive_dependency_resolver_policy_digest_v1(mappings)
    )
    changed_target = mappings[0].model_copy(update={"target_provider_repository_id": 999})
    changed_approval = mappings[0].model_copy(update={"approval_reference": "catalog-change-19"})
    assert derive_dependency_resolver_policy_digest_v1((changed_target, mappings[1])) != (
        derive_dependency_resolver_policy_digest_v1(mappings)
    )
    assert derive_dependency_resolver_policy_digest_v1((changed_approval, mappings[1])) != (
        derive_dependency_resolver_policy_digest_v1(mappings)
    )
    with pytest.raises(ValueError, match="duplicate"):
        derive_dependency_resolver_policy_digest_v1((mappings[0], mappings[0]))


def test_manifest_analysis_rejects_malformed_or_changed_files(tmp_path: Path) -> None:
    root = tmp_path / "repository"
    shutil.copytree(FIXTURE, root)
    duplicate_workflow = root / ".github/workflows/duplicate.yml"
    duplicate_workflow.unlink()
    identity = _identity(())
    generation_id = derive_code_index_generation_id_v1(identity)
    inventory = inventory_repository_v1(root, generation_id)

    (root / "package.json").write_text('{"dependencies": {}, "dependencies": {}}\n')
    malformed_inventory = inventory_repository_v1(root, generation_id)
    with pytest.raises(ValueError, match="duplicate JSON key"):
        analyze_manifest_dependencies_v1(
            root,
            generation_id=generation_id,
            inventory=malformed_inventory,
            repository_mappings=(),
        )

    shutil.copyfile(FIXTURE / "package.json", root / "package.json")
    shutil.copyfile(FIXTURE / ".github/workflows/duplicate.yml", duplicate_workflow)
    duplicate_inventory = inventory_repository_v1(root, generation_id)
    with pytest.raises(ValueError, match="duplicate YAML key"):
        analyze_manifest_dependencies_v1(
            root,
            generation_id=generation_id,
            inventory=duplicate_inventory,
            repository_mappings=(),
        )

    duplicate_workflow.unlink()
    payload = json.loads((root / "package.json").read_text())
    payload["dependencies"]["new-package"] = "1.0.0"
    (root / "package.json").write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="changed after inventory"):
        analyze_manifest_dependencies_v1(
            root,
            generation_id=generation_id,
            inventory=inventory,
            repository_mappings=(),
        )


def test_repository_mapping_contract_rejects_untrusted_locator_shapes() -> None:
    for locator in ("React", "github:Owner", "pypi:../escape", "npm:", "github:owner/repo/path"):
        with pytest.raises(ValueError, match="external locator"):
            CodeRepositoryMappingV1(
                external_locator=locator,
                target_provider_repository_id=502,
                approval_reference="catalog-change-17",
            )


def test_pyproject_dependency_requires_valid_pep508_not_only_a_name_prefix(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nname = "invalid"\nversion = "0.1.0"\ndependencies = ["psycopg ???"]\n'
    )
    identity = _identity(())
    generation_id = derive_code_index_generation_id_v1(identity)

    with pytest.raises(ValueError, match="PEP 508"):
        analyze_manifest_dependencies_v1(
            root,
            generation_id=generation_id,
            inventory=inventory_repository_v1(root, generation_id),
            repository_mappings=(),
        )


def test_manifest_analysis_cannot_bypass_inventory_generation_or_size(tmp_path: Path) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    package = root / "package.json"
    package.write_text('{"dependencies":{"react":"1.0.0"}}' + " " * 128)
    identity = _identity(())
    generation_id = derive_code_index_generation_id_v1(identity)
    excluded = inventory_repository_v1(root, generation_id, maximum_file_bytes=64)

    with pytest.raises(ValueError, match="excluded by inventory"):
        analyze_manifest_dependencies_v1(
            root,
            generation_id=generation_id,
            inventory=excluded,
            repository_mappings=(),
        )

    inventory = inventory_repository_v1(root, generation_id)
    wrong_generation = tuple(
        replace(item, file=item.file.model_copy(update={"generation_id": "gix_v1_" + "9" * 64}))
        for item in inventory
    )
    with pytest.raises(ValueError, match="generation"):
        analyze_manifest_dependencies_v1(
            root,
            generation_id=generation_id,
            inventory=wrong_generation,
            repository_mappings=(),
        )
