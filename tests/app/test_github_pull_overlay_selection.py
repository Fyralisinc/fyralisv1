import pytest
from pydantic import ValidationError

from fyralis.app.github_pull_overlay import (
    GitHubPullCodeOverlayV1,
    GitHubPullOverlaySelectorV1,
)
from fyralis.app.github_repository_composition import GitHubRepositoryCompositionReceiptV1
from fyralis.code_index import CodeIndexAuthorityV1
from fyralis.foundation import AccessLabel, EvidenceId, PrincipalContext
from fyralis.ingestion import TrustedGitHubAuthorityV1, TrustedGitHubRepositoryAccessV1
from fyralis.semantic_loop import InlineCodeSearchNeedV2, InlineCodeSearchRequestV2
from tests.connectors.test_github_normalization_adapter import trusted


def _code_authority(repositories: tuple[int, ...] = (501, 777)) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=True,
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        allowed_repository_ids=repositories,
    )


def _composition(
    repository: int, generation: str, commit: str
) -> GitHubRepositoryCompositionReceiptV1:
    return GitHubRepositoryCompositionReceiptV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        provider_repository_id=repository,
        repository_commit_sha=commit,
        work_receipt_digest="1" * 64,
        work_corpus_digest="2" * 64,
        work_evidence_count=2,
        work_ready_routes=2,
        code_receipt_digest="3" * 64,
        code_generation_id=generation,
        code_graph_digest="4" * 64,
        code_total_files=1,
        code_selected_files=1,
        code_parsed_files=1,
        code_excluded_files=0,
        code_failed_files=0,
        code_chunk_count=1,
        code_symbol_count=1,
        code_edge_count=1,
        code_tree_sitter_complete=True,
    )


def _github_authority() -> TrustedGitHubAuthorityV1:
    return trusted().model_copy(
        update={
            "allowed_repository_ids": (501, 777),
            "accepted_repository_access": tuple(
                TrustedGitHubRepositoryAccessV1(
                    repository_id=repository_id,
                    access=AccessLabel(
                        tenant_id="tenant-synthetic",
                        required_compartments=frozenset({f"github.repository:{repository_id}"}),
                    ),
                )
                for repository_id in (501, 777)
            ),
        }
    )


def _principal(*repositories: int) -> PrincipalContext:
    return PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id="overlay-test",
        compartments=frozenset(f"github.repository:{item}" for item in repositories),
        policy_version=1,
    )


def _overlay(
    *,
    pull: int = 94,
    evidence: str = "ev_pr_94",
    base_commit: str = "1" * 40,
) -> GitHubPullCodeOverlayV1:
    return GitHubPullCodeOverlayV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        provider_repository_id=501,
        pull_number=pull,
        provider_pull_request_id=94_000 + pull,
        evidence_ids=(EvidenceId(evidence),),
        base_commit_sha=base_commit,
        base_generation_id="gix_v1_" + "a" * 64,
        head_commit_sha=f"{pull % 10}" * 40,
        head_generation_id="gix_v1_" + f"{pull % 10}" * 64,
        relationship_digest="6" * 64,
        capture_digest="7" * 64,
        changed_paths=("src/provider.py",),
    )


def _base() -> GitHubRepositoryCompositionReceiptV1:
    return _composition(501, "gix_v1_" + "a" * 64, "1" * 40)


def _request(question: str, *evidence: str) -> InlineCodeSearchRequestV2:
    return InlineCodeSearchRequestV2(
        needs=(
            InlineCodeSearchNeedV2(
                question=question,
                evidence_ids=tuple(EvidenceId(item) for item in evidence),
            ),
        )
    )


def _selector(*overlays: GitHubPullCodeOverlayV1) -> GitHubPullOverlaySelectorV1:
    return GitHubPullOverlaySelectorV1(
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        principal=_principal(501),
        evidence_repository_ids={
            EvidenceId("ev_default"): 501,
            EvidenceId("ev_pr_94"): 501,
            EvidenceId("ev_pr_95"): 501,
        },
        default_compositions=(_base(),),
        overlays=overlays,
    )


def test_pr_evidence_selects_only_its_exact_unmerged_head_overlay() -> None:
    result = _selector(_overlay()).select(_request("Where is MCP search implemented?", "ev_pr_94"))

    assert result.selections[0].snapshot_kind == "pull_request_head_overlay"
    assert result.selections[0].pull_number == 94
    assert result.selections[0].repository_commit_sha == "4" * 40
    assert result.selections[0].code_generation_id == "gix_v1_" + "4" * 64
    assert result.selections[0].unmerged is True


def test_non_pr_evidence_selects_the_exact_default_snapshot() -> None:
    result = _selector(_overlay()).select(_request("Where is retry implemented?", "ev_default"))

    assert result.selections[0].snapshot_kind == "default_branch"
    assert result.selections[0].repository_commit_sha == "1" * 40
    assert result.selections[0].pull_number is None
    assert result.selections[0].unmerged is False


def test_unknown_or_mixed_pr_evidence_fails_closed() -> None:
    selector = _selector(_overlay(), _overlay(pull=95, evidence="ev_pr_95"))
    with pytest.raises(PermissionError, match="issued"):
        selector.select(_request("unknown", "ev_unknown"))
    with pytest.raises(PermissionError, match="exactly one pull request"):
        selector.select(_request("mixed", "ev_pr_94", "ev_pr_95"))


def test_overlay_rejects_stale_base_and_current_access_narrowing() -> None:
    with pytest.raises(ValueError, match="base snapshot"):
        _selector(_overlay(base_commit="9" * 40))

    narrowed = _github_authority().model_copy(
        update={
            "accepted_repository_access": (
                TrustedGitHubRepositoryAccessV1(
                    repository_id=501,
                    access=AccessLabel(
                        tenant_id="tenant-synthetic",
                        required_compartments=frozenset({"github.repository:501", "restricted"}),
                    ),
                ),
            )
        }
    )
    selector = GitHubPullOverlaySelectorV1(
        github_authority_reader=lambda: narrowed,
        code_authority_reader=_code_authority,
        principal=_principal(501),
        evidence_repository_ids={EvidenceId("ev_pr_94"): 501},
        default_compositions=(_base(),),
        overlays=(_overlay(),),
    )
    with pytest.raises(PermissionError, match="read"):
        selector.select(_request("restricted", "ev_pr_94"))


def test_overlay_rejects_installation_substitution_and_unsafe_paths() -> None:
    substituted = _overlay().model_copy(update={"installation_generation": 8})
    with pytest.raises(ValueError, match="authority"):
        _selector(substituted)
    with pytest.raises(ValidationError, match="repository-relative"):
        _overlay().model_copy(update={"changed_paths": ("../secret.py",)}).model_validate(
            {
                **_overlay().model_dump(mode="python"),
                "changed_paths": ("../secret.py",),
            },
            strict=True,
        )


def test_v2_request_rejects_duplicate_handles_and_questions() -> None:
    with pytest.raises(ValidationError, match="unique"):
        InlineCodeSearchNeedV2(
            question="duplicate",
            evidence_ids=(EvidenceId("ev_pr_94"), EvidenceId("ev_pr_94")),
        )
    with pytest.raises(ValidationError, match="unique"):
        InlineCodeSearchRequestV2(
            needs=(
                InlineCodeSearchNeedV2(question="same question", evidence_ids=(EvidenceId("a"),)),
                InlineCodeSearchNeedV2(
                    question=" SAME   QUESTION ", evidence_ids=(EvidenceId("b"),)
                ),
            )
        )


def test_exact_detached_base_witness_selects_pr_without_replacing_default():
    from fyralis.code_index import derive_code_index_generation_id_v1
    from tests.code_index.test_postgres_runtime import _identity

    base = _identity("9" * 40).model_copy(
        update={"branch_role": "pull_request_base", "installation_generation": 7}
    )
    overlay = _overlay(base_commit="9" * 40).model_copy(
        update={"base_generation_id": derive_code_index_generation_id_v1(base)}
    )
    selector = GitHubPullOverlaySelectorV1(
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        principal=_principal(501),
        evidence_repository_ids={EvidenceId("ev_pr_94"): 501, EvidenceId("ev_default"): 501},
        default_compositions=(_base(),),
        overlays=(overlay,),
        pull_base_identities=(base,),
    )
    assert (
        selector.select(_request("PR base", "ev_pr_94")).selections[0].base_repository_commit_sha
        == "9" * 40
    )
    assert (
        selector.select(_request("default", "ev_default")).selections[0].repository_commit_sha
        == "1" * 40
    )
    with pytest.raises(ValueError, match="base snapshot"):
        GitHubPullOverlaySelectorV1(
            github_authority_reader=_github_authority,
            code_authority_reader=_code_authority,
            principal=_principal(501),
            evidence_repository_ids={EvidenceId("ev_pr_94"): 501},
            default_compositions=(_base(),),
            overlays=(overlay,),
            pull_base_identities=(base.model_copy(update={"installation_generation": 6}),),
        )
