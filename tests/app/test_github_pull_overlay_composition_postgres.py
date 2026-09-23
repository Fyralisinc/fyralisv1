import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest
from psycopg import Connection

from fyralis.app.github_overlay_registry import GitHubPullOverlayRegistryV1
from fyralis.app.github_pull_overlay_composition import (
    GitHubPullOverlayCompositionError,
    GitHubPullOverlayCompositionServiceV1,
    PostgresGitHubPullEvidenceResolverV1,
)
from fyralis.app.github_repository_composition import GitHubRepositoryCompositionReceiptV1
from fyralis.app.source_trial import TrialImportLimitsV1
from fyralis.app.source_trial_github import GitHubTrialImporterV1
from fyralis.code_index import CodeIndexServiceV1, derive_code_index_generation_id_v1
from fyralis.connectors.github import (
    GitHubCollectionV1,
    GitHubPullCodeContextCustodyReceiptV1,
    GitHubPullCodeContextInspectionV1,
    GitHubRawPageV1,
    normalize_github_pull_code_context_responses_v1,
    seal_github_pull_code_context_v1,
)
from fyralis.connectors.runtime import TrialFileCustody
from fyralis.foundation import FrozenClock
from tests.app.test_github_repository_composition import (
    _code_authority,
    _identity,
    _outputs,
)
from tests.connectors.test_github_acquisition_runtime import authority
from tests.connectors.test_github_normalization_adapter import (
    descriptor,
    normalized,
    outcome,
    page,
    trusted,
)

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "github" / "pull_code_context_v1"


class _ExactCheckoutVerifier:
    def __init__(self) -> None:
        self.calls: list[tuple[Path, str]] = []

    def verify(self, root: Path, expected_commit: str) -> str:
        self.calls.append((root, expected_commit))
        return expected_commit


def _sealed_pull(
    tmp_path: Path, *, head_repository_id: int = 501
) -> tuple[TrialFileCustody, GitHubPullCodeContextCustodyReceiptV1]:
    detail = json.loads((FIXTURES / "pull_request.json").read_bytes())
    detail["head"]["repo"]["id"] = head_repository_id
    raw_pull = json.dumps(detail, ensure_ascii=False, sort_keys=True).encode()
    raw_files = (
        (FIXTURES / "pull_files_page_1.json").read_bytes(),
        (FIXTURES / "pull_files_page_2.json").read_bytes(),
    )
    context = normalize_github_pull_code_context_responses_v1(
        authority(),
        repository_id=501,
        pull_number=94,
        raw_pull_response=raw_pull,
        raw_file_responses=raw_files,
    )
    inspection = GitHubPullCodeContextInspectionV1(
        context=context,
        raw_pull_response=raw_pull,
        raw_pull_digest=hashlib.sha256(raw_pull).hexdigest(),
        raw_file_responses=raw_files,
        raw_file_digests=tuple(hashlib.sha256(item).hexdigest() for item in raw_files),
    )
    custody = TrialFileCustody(tmp_path / "pull-custody")
    receipt = seal_github_pull_code_context_v1(
        custody, authority=authority(), inspection=inspection
    )
    return custody, receipt


def _repositories(tmp_path: Path) -> tuple[Path, Path]:
    base = tmp_path / "base"
    head = tmp_path / "head"
    for root in (base, head):
        (root / "src").mkdir(parents=True)
        (root / "docs").mkdir()
    (base / "src" / "café_policy.go").write_text(
        "package policy\nfunc Retry() int { return 1 }\n", encoding="utf-8"
    )
    (base / "src" / "old_name.go").write_text(
        "package policy\nfunc OldName() {}\n", encoding="utf-8"
    )
    (base / "docs" / "obsolete.md").write_text("obsolete\n", encoding="utf-8")
    (base / "src" / "stable.go").write_text("package policy\nfunc Stable() {}\n", encoding="utf-8")
    (head / "src" / "café_policy.go").write_text(
        "package policy\nfunc Retry() int { return 2 }\n", encoding="utf-8"
    )
    (head / "src" / "new_name.go").write_text(
        "package policy\nfunc NewName() {}\n", encoding="utf-8"
    )
    (head / "src" / "stable.go").write_text("package policy\nfunc Stable() {}\n", encoding="utf-8")
    return base, head


def _default_composition(work, code) -> GitHubRepositoryCompositionReceiptV1:  # type: ignore[no-untyped-def]
    return GitHubRepositoryCompositionReceiptV1(
        tenant_id=work.tenant_id,
        source_instance_id=work.source_instance_id,
        connector_installation_id=work.connector_installation_id,
        installation_generation=work.installation_generation,
        provider_repository_id=501,
        repository_commit_sha="a" * 40,
        work_receipt_digest="1" * 64,
        work_corpus_digest=work.corpus_digest,
        work_evidence_count=work.evidence_count,
        work_ready_routes=work.ready_routes,
        code_receipt_digest="2" * 64,
        code_generation_id=code.generation_id,
        code_graph_digest=code.graph_digest,
        code_total_files=code.total_files,
        code_selected_files=code.selected_files,
        code_parsed_files=code.parsed_files,
        code_excluded_files=code.excluded_files,
        code_failed_files=code.failed_files,
        code_chunk_count=code.chunk_count,
        code_symbol_count=code.symbol_count,
        code_edge_count=code.edge_count,
        code_tree_sitter_complete=code.tree_sitter_complete,
    )


def _open_outputs(root: Path, *, provider_issue_id: int = 94001):  # type: ignore[no-untyped-def]
    work = page("work_items.json", GitHubCollectionV1.WORK_ITEMS)
    items = [dict(item) for item in work.items]
    pull = next(item for item in items if isinstance(item.get("pull_request"), dict))
    pull["id"] = provider_issue_id
    pull["state"] = "open"
    raw = json.dumps(items, ensure_ascii=False, sort_keys=True).encode()
    work = GitHubRawPageV1(
        **{
            **work.__dict__,
            "items": tuple(items),
            "raw_response": raw,
            "raw_digest": hashlib.sha256(raw).hexdigest(),
        }
    )
    return normalized(
        root,
        (
            outcome(work),
            outcome(page("review_comments.json", GitHubCollectionV1.REVIEW_COMMENTS)),
        ),
    )


def test_provider_free_composition_builds_only_changed_head_files_and_registers_exact_overlay(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    base_root, head_root = _repositories(tmp_path)
    work = GitHubTrialImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        _open_outputs(tmp_path / "work-capture", provider_issue_id=95001),
        authority=trusted(),
        active_descriptor=descriptor(),
        receipt_path=tmp_path / "work.json",
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )
    index = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    base_identity = _identity()
    base = index.build(base_root, identity=base_identity, authority=_code_authority())
    custody, custody_receipt = _sealed_pull(tmp_path)
    verifier = _ExactCheckoutVerifier()
    registry = GitHubPullOverlayRegistryV1(connection_factory, clock=FrozenClock(instant))
    output = tmp_path / "overlay-composition.json"

    receipt = GitHubPullOverlayCompositionServiceV1(
        index_builder=index,
        overlay_registry=registry,
        evidence_resolver=PostgresGitHubPullEvidenceResolverV1(connection_factory),
        checkout_verifier=verifier,
    ).run(
        custody,
        custody_receipt=custody_receipt,
        acquisition_authority=authority(),
        github_authority_reader=trusted,
        code_authority_reader=_code_authority,
        default_composition=_default_composition(work, base),
        base_identity=base_identity,
        base_checkout_root=base_root,
        head_checkout_root=head_root,
        receipt_path=output,
    )

    assert receipt.status == "ready_registered"
    assert receipt.base_generation_id == base.generation_id
    assert receipt.head_generation_id == derive_code_index_generation_id_v1(
        base_identity.model_copy(
            update={
                "repository_commit_sha": "b" * 40,
                "branch_role": "pull_request_head_overlay",
            }
        )
    )
    assert receipt.changed_paths == (
        "docs/obsolete.md",
        "src/café_policy.go",
        "src/new_name.go",
        "src/old_name.go",
    )
    assert receipt.indexed_head_paths == ("src/café_policy.go", "src/new_name.go")
    assert receipt.evidence_count == 1
    assert receipt.extraction_profile == "owned_tree_sitter_v1"
    assert receipt.syntax_diagnostics_available is True
    assert receipt.symbol_enrichment_eligible_files is None
    assert receipt.symbol_enrichment_completed_files is None
    assert receipt.symbol_enrichment_failed_files is None
    assert receipt.embedding_enabled is False
    assert receipt.embedding_complete is False
    assert receipt.embedded_chunks == 0
    assert receipt.reused_chunk_embeddings == 0
    overlays = registry.active_overlays(_code_authority())
    assert len(overlays) == 1
    assert overlays[0].head_generation_id == receipt.head_generation_id
    assert overlays[0].changed_paths == receipt.changed_paths
    assert tuple(path.name for path, _ in verifier.calls) == ("base", "head", "base", "head")
    assert output.stat().st_mode & 0o777 == 0o600
    assert "Pull request" not in output.read_text(encoding="utf-8")

    replay = GitHubPullOverlayCompositionServiceV1(
        index_builder=index,
        overlay_registry=registry,
        evidence_resolver=PostgresGitHubPullEvidenceResolverV1(connection_factory),
        checkout_verifier=verifier,
    ).run(
        custody,
        custody_receipt=custody_receipt,
        acquisition_authority=authority(),
        github_authority_reader=trusted,
        code_authority_reader=_code_authority,
        default_composition=_default_composition(work, base),
        base_identity=base_identity,
        base_checkout_root=base_root,
        head_checkout_root=head_root,
        receipt_path=output,
    )
    assert replay == receipt

    authority_reads = 0

    def revoked_after_build():
        nonlocal authority_reads
        authority_reads += 1
        return (
            _code_authority()
            if authority_reads == 1
            else _code_authority().model_copy(update={"active": False})
        )

    with pytest.raises(PermissionError, match="changed during overlay build"):
        GitHubPullOverlayCompositionServiceV1(
            index_builder=index,
            overlay_registry=registry,
            evidence_resolver=PostgresGitHubPullEvidenceResolverV1(connection_factory),
            checkout_verifier=verifier,
        ).run(
            custody,
            custody_receipt=custody_receipt,
            acquisition_authority=authority(),
            github_authority_reader=trusted,
            code_authority_reader=revoked_after_build,
            default_composition=_default_composition(work, base),
            base_identity=base_identity,
            base_checkout_root=base_root,
            head_checkout_root=head_root,
            receipt_path=tmp_path / "revoked-must-not-exist.json",
        )
    assert not (tmp_path / "revoked-must-not-exist.json").exists()
    assert registry.active_overlays(_code_authority()) == overlays


def test_closed_current_lifecycle_cannot_authorize_a_new_overlay(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    GitHubTrialImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        _outputs(tmp_path / "closed-work-capture"),
        authority=trusted(),
        active_descriptor=descriptor(),
        receipt_path=tmp_path / "closed-work.json",
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )

    with pytest.raises(
        GitHubPullOverlayCompositionError, match="lifecycle Evidence is not current and open"
    ):
        PostgresGitHubPullEvidenceResolverV1(connection_factory).resolve(
            authority=trusted(),
            repository_id=501,
            pull_number=94,
            provider_pull_request_id=94001,
        )


def test_composition_fails_before_build_for_fork_head_or_stale_authority(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    base_root, head_root = _repositories(tmp_path)
    index = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    base_identity = _identity()
    base = index.build(base_root, identity=base_identity, authority=_code_authority())
    custody, custody_receipt = _sealed_pull(tmp_path)
    composition = GitHubRepositoryCompositionReceiptV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        provider_repository_id=501,
        repository_commit_sha="a" * 40,
        work_receipt_digest="1" * 64,
        work_corpus_digest="2" * 64,
        work_evidence_count=1,
        work_ready_routes=1,
        code_receipt_digest="3" * 64,
        code_generation_id=base.generation_id,
        code_graph_digest=base.graph_digest,
        code_total_files=base.total_files,
        code_selected_files=base.selected_files,
        code_parsed_files=base.parsed_files,
        code_excluded_files=base.excluded_files,
        code_failed_files=base.failed_files,
        code_chunk_count=base.chunk_count,
        code_symbol_count=base.symbol_count,
        code_edge_count=base.edge_count,
        code_tree_sitter_complete=base.tree_sitter_complete,
    )
    service = GitHubPullOverlayCompositionServiceV1(
        index_builder=index,
        overlay_registry=GitHubPullOverlayRegistryV1(connection_factory),
        evidence_resolver=PostgresGitHubPullEvidenceResolverV1(connection_factory),
        checkout_verifier=_ExactCheckoutVerifier(),
    )

    with pytest.raises(PermissionError, match="code authority"):
        service.run(
            custody,
            custody_receipt=custody_receipt,
            acquisition_authority=authority(),
            github_authority_reader=trusted,
            code_authority_reader=lambda: _code_authority(repository_ids=(902,)),
            default_composition=composition,
            base_identity=base_identity,
            base_checkout_root=base_root,
            head_checkout_root=head_root,
            receipt_path=tmp_path / "must-not-exist.json",
        )

    assert not (tmp_path / "must-not-exist.json").exists()

    fork_custody, fork_receipt = _sealed_pull(tmp_path / "fork", head_repository_id=777)
    with pytest.raises(PermissionError, match="fork head"):
        service.run(
            fork_custody,
            custody_receipt=fork_receipt,
            acquisition_authority=authority(),
            github_authority_reader=trusted,
            code_authority_reader=_code_authority,
            default_composition=composition,
            base_identity=base_identity,
            base_checkout_root=base_root,
            head_checkout_root=head_root,
            receipt_path=tmp_path / "fork-must-not-exist.json",
        )
    assert not (tmp_path / "fork-must-not-exist.json").exists()
