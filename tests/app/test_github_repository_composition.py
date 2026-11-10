import hashlib
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest
from psycopg import Connection

from fyralis.app.github_repository_composition import (
    GitHubMultiRepositoryCompositionServiceV1,
    GitHubRepositoryCompositionError,
    GitHubRepositoryCompositionInputV1,
    GitHubRepositoryCompositionServiceV1,
)
from fyralis.app.source_trial import (
    TrialCanonicalImportReceiptV4,
    TrialImportLimitsV1,
    TrialSourceImportError,
)
from fyralis.app.source_trial_github import GitHubTrialImporterV1
from fyralis.code_index import (
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    GO_GRAMMAR_ID_V1,
    JINA_CODE_MODEL_DIGEST_V1,
    JINA_CODE_MODEL_DIMENSIONS_V1,
    MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_GRAMMAR_ID_V1,
    RUST_GRAMMAR_ID_V1,
    CodeIndexAuthorityV1,
    CodeIndexBuildReceiptV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexServiceV1,
    derive_code_index_generation_id_v1,
)
from fyralis.connectors import NormalizationOutputV1
from fyralis.connectors.github import GitHubCollectionV1
from fyralis.foundation import FrozenClock, SourceInstanceId, TenantId
from tests.connectors.test_github_normalization_adapter import (
    descriptor,
    normalized,
    outcome,
    page,
    trusted,
)


def _identity(
    *,
    repository_id: int = 501,
    tenant_id: str = "tenant-synthetic",
    embedding: bool = False,
) -> CodeIndexGenerationIdentityV1:
    return CodeIndexGenerationIdentityV1(
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId("github:synthetic"),
        installation_generation=7,
        provider_repository_id=repository_id,
        repository_commit_sha="a" * 40,
        branch_role="default",
        file_selection_policy_digest=MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=tuple(
            sorted((GO_GRAMMAR_ID_V1, PYTHON_GRAMMAR_ID_V1, RUST_GRAMMAR_ID_V1))
        ),
        chunking_policy_digest=MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=JINA_CODE_MODEL_DIGEST_V1 if embedding else None,
        embedding_dimensions=JINA_CODE_MODEL_DIMENSIONS_V1 if embedding else None,
        graph_schema_version=1,
    )


def _code_authority(
    *, repository_ids: tuple[int, ...] = (501,), tenant_id: str = "tenant-synthetic"
) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=True,
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId("github:synthetic"),
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        allowed_repository_ids=repository_ids,
    )


def _work_receipt(*, repository_ids: tuple[int, ...] = (501,)) -> TrialCanonicalImportReceiptV4:
    return TrialCanonicalImportReceiptV4(
        tenant_id=TenantId("tenant-synthetic"),
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        repository_ids=repository_ids,
        required_compartments=("github.repository:501",),
        access_authority_digest="1" * 64,
        evidence_count=5,
        object_count=4,
        binding_count=10,
        repository_binding_count=5,
        actor_binding_count=5,
        ready_routes=5,
        planned_batches=1,
        assimilation_batch_size=5,
        corpus_digest="2" * 64,
    )


def _zero_work_receipt(
    *, repository_ids: tuple[int, ...] = (501,)
) -> TrialCanonicalImportReceiptV4:
    return TrialCanonicalImportReceiptV4(
        tenant_id=TenantId("tenant-synthetic"),
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        repository_ids=repository_ids,
        required_compartments=tuple(f"github.repository:{item}" for item in repository_ids),
        access_authority_digest="1" * 64,
        evidence_count=0,
        object_count=0,
        binding_count=0,
        repository_binding_count=0,
        actor_binding_count=0,
        ready_routes=0,
        planned_batches=0,
        assimilation_batch_size=5,
        corpus_digest=hashlib.sha256().hexdigest(),
    )


def _code_receipt(identity: CodeIndexGenerationIdentityV1) -> CodeIndexBuildReceiptV1:
    embedding = identity.embedding_model_digest is not None
    return CodeIndexBuildReceiptV1(
        generation_id=derive_code_index_generation_id_v1(identity),
        status="ready",
        graph_digest="3" * 64,
        total_files=2,
        selected_files=1,
        parsed_files=1,
        excluded_files=1,
        failed_files=0,
        reused_blob_analyses=0,
        analyzed_blobs=1,
        chunk_count=2,
        symbol_count=1,
        edge_count=1,
        embedding_enabled=embedding,
        embedding_complete=embedding,
        embedded_chunks=2 if embedding else 0,
        tree_sitter_complete=True,
        error_digests=(),
    )


def test_zero_work_receipt_rejects_phantom_bindings() -> None:
    values = _zero_work_receipt().model_dump(mode="python")
    values.update({"binding_count": 1, "actor_binding_count": 1})

    with pytest.raises(ValueError, match="every work count"):
        TrialCanonicalImportReceiptV4.model_validate(values, strict=True)


def test_composition_projects_complete_embedding_coverage(tmp_path: Path) -> None:
    identity = _identity(embedding=True)
    service = GitHubRepositoryCompositionServiceV1(
        _Importer(_work_receipt()), _Builder(_code_receipt(identity))
    )

    receipt = service.run(
        _outputs(tmp_path / "normalized"),
        repository_root=tmp_path,
        authority=trusted(),
        code_authority=_code_authority(),
        active_descriptor=descriptor(),
        identity=identity,
        work_receipt_path=tmp_path / "work.json",
        composition_receipt_path=tmp_path / "composition.json",
    )

    assert receipt.code_embedding_enabled is True
    assert receipt.code_embedding_complete is True
    assert receipt.code_embedded_chunks == 2
    assert receipt.code_reused_chunk_embeddings == 0


def test_composition_rejects_missing_vectors_for_embedding_generation(tmp_path: Path) -> None:
    identity = _identity(embedding=True)
    receipt = _code_receipt(identity).model_copy(
        update={
            "embedding_enabled": False,
            "embedding_complete": False,
            "embedded_chunks": 0,
        }
    )
    service = GitHubRepositoryCompositionServiceV1(_Importer(_work_receipt()), _Builder(receipt))

    with pytest.raises(
        GitHubRepositoryCompositionError,
        match="embedding coverage does not match the exact generation",
    ):
        service.run(
            _outputs(tmp_path / "normalized"),
            repository_root=tmp_path,
            authority=trusted(),
            code_authority=_code_authority(),
            active_descriptor=descriptor(),
            identity=identity,
            work_receipt_path=tmp_path / "work.json",
            composition_receipt_path=tmp_path / "composition.json",
        )


def _outputs(root: Path) -> tuple[NormalizationOutputV1, ...]:
    return normalized(
        root,
        (
            outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),
            outcome(page("review_comments.json", GitHubCollectionV1.REVIEW_COMMENTS)),
        ),
    )


class _Importer:
    def __init__(self, receipt: TrialCanonicalImportReceiptV4) -> None:
        self.receipt = receipt
        self.calls = 0

    def run(self, outputs, **kwargs):  # type: ignore[no-untyped-def]
        self.calls += 1
        return self.receipt


class _Builder:
    def __init__(self, receipt: CodeIndexBuildReceiptV1 | BaseException) -> None:
        self.receipt = receipt
        self.calls = 0
        self.promotions: list[tuple[CodeIndexGenerationIdentityV1, ...]] = []

    def build(self, root, **kwargs):  # type: ignore[no-untyped-def]
        self.calls += 1
        assert kwargs["promote_default"] is False
        if isinstance(self.receipt, BaseException):
            raise self.receipt
        return self.receipt

    def promote_default_generations(self, identities, *, authority):  # type: ignore[no-untyped-def]
        del authority
        self.promotions.append(identities)


class _IdentityBuilder:
    def __init__(self) -> None:
        self.identities: list[CodeIndexGenerationIdentityV1] = []
        self.promotions: list[tuple[CodeIndexGenerationIdentityV1, ...]] = []

    def build(  # type: ignore[no-untyped-def]
        self, root, *, identity, authority, promote_default=True
    ):
        del root, authority
        assert promote_default is False
        self.identities.append(identity)
        return _code_receipt(identity)

    def promote_default_generations(self, identities, *, authority):  # type: ignore[no-untyped-def]
        del authority
        self.promotions.append(identities)


def test_multi_repository_composition_imports_once_and_builds_each_exact_snapshot(
    tmp_path: Path,
) -> None:
    outputs = (
        *_outputs(tmp_path / "capture-501"),
        *normalized(
            tmp_path / "capture-902",
            (
                outcome(
                    page(
                        "work_items.json",
                        GitHubCollectionV1.WORK_ITEMS,
                        repository_id=902,
                    )
                ),
            ),
        ),
    )
    importer = _Importer(
        _work_receipt(repository_ids=(501, 902)).model_copy(
            update={"required_compartments": ("github.repository:501", "github.repository:902")}
        )
    )
    builder = _IdentityBuilder()
    receipt_path = tmp_path / "multi-composition.json"

    receipt = GitHubMultiRepositoryCompositionServiceV1(importer, builder).run(
        outputs,
        repositories=(
            GitHubRepositoryCompositionInputV1(tmp_path, _identity(repository_id=501)),
            GitHubRepositoryCompositionInputV1(tmp_path, _identity(repository_id=902)),
        ),
        authority=trusted(),
        code_authority=_code_authority(repository_ids=(501, 902)),
        active_descriptor=descriptor(),
        work_receipt_path=tmp_path / "work.json",
        composition_receipt_path=receipt_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )

    assert importer.calls == 1
    assert [item.provider_repository_id for item in builder.identities] == [501, 902]
    assert builder.promotions == [tuple(builder.identities)]
    assert receipt.repository_ids == (501, 902)
    assert tuple(item.provider_repository_id for item in receipt.repositories) == (501, 902)
    assert receipt.work_evidence_count == 5
    assert receipt.link_authority == "repository_scope_only"
    assert receipt_path.stat().st_mode & 0o777 == 0o600


def test_multi_repository_composition_rejects_duplicate_or_unsorted_inputs_before_import(
    tmp_path: Path,
) -> None:
    importer = _Importer(_work_receipt(repository_ids=(501, 902)))
    builder = _IdentityBuilder()
    service = GitHubMultiRepositoryCompositionServiceV1(importer, builder)

    with pytest.raises(ValueError, match="unique and sorted"):
        service.run(
            _outputs(tmp_path / "capture"),
            repositories=(
                GitHubRepositoryCompositionInputV1(tmp_path, _identity(repository_id=902)),
                GitHubRepositoryCompositionInputV1(tmp_path, _identity(repository_id=501)),
            ),
            authority=trusted(),
            code_authority=_code_authority(repository_ids=(501, 902)),
            active_descriptor=descriptor(),
            work_receipt_path=tmp_path / "work.json",
            composition_receipt_path=tmp_path / "composition.json",
        )

    assert importer.calls == 0
    assert builder.identities == []


def test_composition_binds_work_evidence_and_code_generation_at_repository_scope(
    tmp_path: Path,
) -> None:
    identity = _identity()
    importer = _Importer(_work_receipt())
    builder = _Builder(_code_receipt(identity))
    service = GitHubRepositoryCompositionServiceV1(importer, builder)
    receipt_path = tmp_path / "receipts" / "composition.json"

    receipt = service.run(
        _outputs(tmp_path / "capture"),
        repository_root=tmp_path,
        authority=trusted(),
        code_authority=_code_authority(),
        active_descriptor=descriptor(),
        identity=identity,
        work_receipt_path=tmp_path / "receipts" / "work.json",
        composition_receipt_path=receipt_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )

    assert receipt.provider_repository_id == 501
    assert receipt.repository_commit_sha == "a" * 40
    assert receipt.work_evidence_count == 5
    assert receipt.work_ready_routes == 5
    assert receipt.code_generation_id == derive_code_index_generation_id_v1(identity)
    assert receipt.code_selected_files == 1
    assert receipt.code_extraction_profile == "owned_tree_sitter_v1"
    assert receipt.code_syntax_diagnostics_available is True
    assert receipt.link_authority == "repository_scope_only"
    assert importer.calls == builder.calls == 1
    assert receipt_path.stat().st_mode & 0o777 == 0o600
    assert "github.repository:501" not in receipt_path.read_text(encoding="utf-8")

    replay = service.run(
        _outputs(tmp_path / "capture-replay"),
        repository_root=tmp_path,
        authority=trusted(),
        code_authority=_code_authority(),
        active_descriptor=descriptor(),
        identity=identity,
        work_receipt_path=tmp_path / "receipts" / "work.json",
        composition_receipt_path=receipt_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )
    assert replay == receipt


def test_code_only_composition_promotes_exact_graph_without_work_evidence(
    tmp_path: Path,
) -> None:
    identity = _identity()
    importer = _Importer(_zero_work_receipt())
    builder = _Builder(_code_receipt(identity))

    receipt = GitHubRepositoryCompositionServiceV1(importer, builder).run(
        (),
        repository_root=tmp_path,
        authority=trusted(),
        code_authority=_code_authority(),
        active_descriptor=descriptor(),
        identity=identity,
        work_receipt_path=tmp_path / "work.json",
        composition_receipt_path=tmp_path / "composition.json",
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )

    assert receipt.work_evidence_count == 0
    assert receipt.work_ready_routes == 0
    assert receipt.code_generation_id == derive_code_index_generation_id_v1(identity)
    assert builder.promotions == [(identity,)]


def test_multi_repository_composition_allows_partial_work_inventory(tmp_path: Path) -> None:
    outputs = _outputs(tmp_path / "capture-501")
    importer = _Importer(_work_receipt(repository_ids=(501,)))
    builder = _IdentityBuilder()

    receipt = GitHubMultiRepositoryCompositionServiceV1(importer, builder).run(
        outputs,
        repositories=(
            GitHubRepositoryCompositionInputV1(tmp_path, _identity(repository_id=501)),
            GitHubRepositoryCompositionInputV1(tmp_path, _identity(repository_id=902)),
        ),
        authority=trusted(),
        code_authority=_code_authority(repository_ids=(501, 902)),
        active_descriptor=descriptor(),
        work_receipt_path=tmp_path / "work.json",
        composition_receipt_path=tmp_path / "composition.json",
    )

    assert receipt.repository_ids == (501, 902)
    assert tuple(item.provider_repository_id for item in receipt.repositories) == (501, 902)


@pytest.mark.parametrize(
    ("identity", "code_authority", "match"),
    [
        (_identity(tenant_id="tenant-other"), _code_authority(), "tenant"),
        (_identity(repository_id=902), _code_authority(repository_ids=(501,)), "Repository"),
        (
            _identity(),
            _code_authority(tenant_id="tenant-other"),
            "authority identities",
        ),
    ],
)
def test_misaligned_authority_fails_before_either_side_effect(
    tmp_path: Path,
    identity: CodeIndexGenerationIdentityV1,
    code_authority: CodeIndexAuthorityV1,
    match: str,
) -> None:
    importer = _Importer(_work_receipt())
    builder = _Builder(_code_receipt(identity))
    service = GitHubRepositoryCompositionServiceV1(importer, builder)

    with pytest.raises((ValueError, PermissionError), match=match):
        service.run(
            _outputs(tmp_path / "capture"),
            repository_root=tmp_path,
            authority=trusted(),
            code_authority=code_authority,
            active_descriptor=descriptor(),
            identity=identity,
            work_receipt_path=tmp_path / "work.json",
            composition_receipt_path=tmp_path / "composition.json",
        )

    assert importer.calls == builder.calls == 0


def test_normalized_work_for_another_repository_fails_before_import(
    tmp_path: Path,
) -> None:
    importer = _Importer(_work_receipt())
    builder = _Builder(_code_receipt(_identity(repository_id=902)))
    service = GitHubRepositoryCompositionServiceV1(importer, builder)

    with pytest.raises(PermissionError, match="normalized work Repository"):
        service.run(
            _outputs(tmp_path / "capture"),
            repository_root=tmp_path,
            authority=trusted(),
            code_authority=_code_authority(repository_ids=(501, 902)),
            active_descriptor=descriptor(),
            identity=_identity(repository_id=902),
            work_receipt_path=tmp_path / "work.json",
            composition_receipt_path=tmp_path / "composition.json",
        )

    assert importer.calls == builder.calls == 0


def test_multi_repository_import_receipt_is_rejected_before_code_build(tmp_path: Path) -> None:
    importer = _Importer(_work_receipt(repository_ids=(501, 902)))
    builder = _Builder(_code_receipt(_identity()))
    service = GitHubRepositoryCompositionServiceV1(importer, builder)

    with pytest.raises(GitHubRepositoryCompositionError, match="one Repository"):
        service.run(
            _outputs(tmp_path / "capture"),
            repository_root=tmp_path,
            authority=trusted(),
            code_authority=_code_authority(),
            active_descriptor=descriptor(),
            identity=_identity(),
            work_receipt_path=tmp_path / "work.json",
            composition_receipt_path=tmp_path / "composition.json",
        )

    assert importer.calls == 1
    assert builder.calls == 0


def test_code_failure_emits_no_combined_receipt_and_retry_is_safe(tmp_path: Path) -> None:
    identity = _identity()
    importer = _Importer(_work_receipt())
    builder = _Builder(RuntimeError("synthetic code build failure"))
    service = GitHubRepositoryCompositionServiceV1(importer, builder)
    combined = tmp_path / "composition.json"
    kwargs = {
        "repository_root": tmp_path,
        "authority": trusted(),
        "code_authority": _code_authority(),
        "active_descriptor": descriptor(),
        "identity": identity,
        "work_receipt_path": tmp_path / "work.json",
        "composition_receipt_path": combined,
    }

    with pytest.raises(RuntimeError, match="synthetic code build failure"):
        service.run(_outputs(tmp_path / "capture"), **kwargs)
    assert not combined.exists()

    builder.receipt = _code_receipt(identity)
    receipt = service.run(_outputs(tmp_path / "capture-retry"), **kwargs)
    assert receipt.code_generation_id == derive_code_index_generation_id_v1(identity)
    assert importer.calls == builder.calls == 2


def test_promotion_failure_keeps_the_sealed_replacement_receipt_for_safe_retry(
    tmp_path: Path,
) -> None:
    identity = _identity()

    class PromotionFailingBuilder(_Builder):
        fail = True

        def promote_default_generations(  # type: ignore[no-untyped-def]
            self, identities, *, authority
        ):
            if self.fail:
                raise RuntimeError("synthetic promotion failure")
            super().promote_default_generations(identities, authority=authority)

    builder = PromotionFailingBuilder(_code_receipt(identity))
    service = GitHubRepositoryCompositionServiceV1(_Importer(_work_receipt()), builder)
    composition = tmp_path / "composition.json"
    kwargs = {
        "repository_root": tmp_path,
        "authority": trusted(),
        "code_authority": _code_authority(),
        "active_descriptor": descriptor(),
        "identity": identity,
        "work_receipt_path": tmp_path / "work.json",
        "composition_receipt_path": composition,
    }

    with pytest.raises(RuntimeError, match="synthetic promotion failure"):
        service.run(_outputs(tmp_path / "capture"), **kwargs)
    assert composition.is_file()

    builder.fail = False
    receipt = service.run(_outputs(tmp_path / "capture-retry"), **kwargs)
    assert receipt.code_generation_id == derive_code_index_generation_id_v1(identity)
    assert builder.promotions == [(identity,)]


def test_changed_code_receipt_for_same_identity_is_rejected_without_combined_receipt(
    tmp_path: Path,
) -> None:
    identity = _identity()
    wrong_identity = identity.model_copy(update={"repository_commit_sha": "b" * 40})
    importer = _Importer(_work_receipt())
    builder = _Builder(_code_receipt(wrong_identity))
    service = GitHubRepositoryCompositionServiceV1(importer, builder)
    combined = tmp_path / "composition.json"

    with pytest.raises(GitHubRepositoryCompositionError, match="generation"):
        service.run(
            _outputs(tmp_path / "capture"),
            repository_root=tmp_path,
            authority=trusted(),
            code_authority=_code_authority(),
            active_descriptor=descriptor(),
            identity=identity,
            work_receipt_path=tmp_path / "work.json",
            composition_receipt_path=combined,
        )

    assert not combined.exists()


def test_code_receipt_profile_must_match_the_exact_generation_identity(tmp_path: Path) -> None:
    identity = _identity()
    mismatched = _code_receipt(identity).model_copy(
        update={
            "extraction_profile": "cocoindex_core_v1",
            "syntax_diagnostics_available": False,
        }
    )
    service = GitHubRepositoryCompositionServiceV1(_Importer(_work_receipt()), _Builder(mismatched))
    combined = tmp_path / "composition.json"

    with pytest.raises(GitHubRepositoryCompositionError, match="profile"):
        service.run(
            _outputs(tmp_path / "capture"),
            repository_root=tmp_path,
            authority=trusted(),
            code_authority=_code_authority(),
            active_descriptor=descriptor(),
            identity=identity,
            work_receipt_path=tmp_path / "work.json",
            composition_receipt_path=combined,
        )

    assert not combined.exists()


def test_existing_combined_receipt_rejects_changed_product_bytes(tmp_path: Path) -> None:
    identity = _identity()
    importer = _Importer(_work_receipt())
    original = _code_receipt(identity)
    builder = _Builder(original)
    service = GitHubRepositoryCompositionServiceV1(importer, builder)
    outputs = _outputs(tmp_path / "capture")
    combined = tmp_path / "composition.json"
    arguments = {
        "repository_root": tmp_path,
        "authority": trusted(),
        "code_authority": _code_authority(),
        "active_descriptor": descriptor(),
        "identity": identity,
        "work_receipt_path": tmp_path / "work.json",
        "composition_receipt_path": combined,
    }
    service.run(outputs, **arguments)  # type: ignore[arg-type]
    builder.receipt = original.model_copy(update={"graph_digest": "4" * 64})

    with pytest.raises(TrialSourceImportError, match="different bytes"):
        service.run(outputs, **arguments)  # type: ignore[arg-type]


def test_concrete_import_and_level1_build_compose_and_replay(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    repository = tmp_path / "repository"
    (repository / "src").mkdir(parents=True)
    (repository / "src" / "checkpoint.py").write_text(
        "def resume(checkpoint: str) -> str:\n    return checkpoint\n",
        encoding="utf-8",
    )
    (repository / "worker.go").write_text(
        "package worker\nfunc Resume() {}\n",
        encoding="utf-8",
    )
    (repository / "lib.rs").write_text(
        "pub fn resume() {}\n",
        encoding="utf-8",
    )
    identity = _identity()
    service = GitHubRepositoryCompositionServiceV1(
        GitHubTrialImporterV1(connection_factory, clock=FrozenClock(instant)),
        CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant)),
    )
    outputs = _outputs(tmp_path / "capture-concrete")
    arguments = {
        "repository_root": repository,
        "authority": trusted(),
        "code_authority": _code_authority(),
        "active_descriptor": descriptor(),
        "identity": identity,
        "work_receipt_path": tmp_path / "work-concrete.json",
        "composition_receipt_path": tmp_path / "composition-concrete.json",
        "limits": TrialImportLimitsV1(assimilation_batch_size=5),
    }

    receipt = service.run(outputs, **arguments)  # type: ignore[arg-type]
    replay = service.run(outputs, **arguments)  # type: ignore[arg-type]

    assert replay == receipt
    assert receipt.work_evidence_count == len(outputs)
    assert receipt.work_ready_routes == len(outputs)
    assert receipt.code_total_files == 3
    assert receipt.code_selected_files == 3
    assert receipt.code_parsed_files == 3
    assert receipt.code_symbol_count == 3
    assert receipt.link_authority == "repository_scope_only"
