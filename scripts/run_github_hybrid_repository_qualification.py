"""Qualify exact-snapshot hybrid code retrieval on a retained public Repository."""

from __future__ import annotations

import argparse
import json
import os
import resource
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol

import psycopg
from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.app.github_effective_overlay import (
    GitHubEffectiveCodeContextV2,
    GitHubEffectiveOverlaySearchV1,
)
from fyralis.app.github_explicit_snapshot_reader import GitHubPostgresSnapshotReaderV1
from fyralis.app.github_pull_overlay import (
    GitHubCodeSnapshotSelectionV1,
    GitHubPullOverlaySelectionResultV1,
)
from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    JINA_CODE_MODEL_DIGEST_V1,
    JINA_CODE_MODEL_DIMENSIONS_V1,
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexServiceV1,
    PinnedJinaCodeEmbedderV1,
)
from fyralis.code_index.public_qualification import qualify_public_repository_tree_v1
from fyralis.foundation import Contract, EvidenceId, SourceInstanceId, TenantId
from fyralis.semantic_loop import InlineCodeSearchNeedV2, InlineCodeSearchRequestV2
from scripts.run_cocoindex_repository_qualification import (
    REPOSITORY_ROOT,
    _atomic_write,
    _baseline_graph,
    _repository_from_graph,
)

PositiveInteger = Annotated[int, Field(ge=1)]
Probability = Annotated[float, Field(ge=0, le=1)]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
_TENANT_ID = TenantId("tenant-hybrid-repository-qualification")
_INSTALLATION_ID = "installation-hybrid-repository-qualification"
_PROBE_EVIDENCE_ID = EvidenceId("e-public-hybrid-qualification")


class HybridRepositoryQualificationError(RuntimeError):
    pass


class CodeEmbeddingModelV1(Protocol):
    model_digest: str
    dimensions: int

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


class HybridRepositoryIdentityV1(Contract):
    repository_id: PositiveInteger
    full_name: Annotated[str, Field(pattern=r"^[^/\s]+/[^/\s]+$")]
    commit_sha: CommitSha


class HybridRetrievalProbeV1(Contract):
    repository_id: PositiveInteger
    name: Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[a-z0-9_]+$")]
    category: Literal["control", "semantic"]
    question: Annotated[str, Field(min_length=1, max_length=512)]
    expected_path: Annotated[str, Field(min_length=1, max_length=1_000)]


class HybridQualificationClaimsV1(Contract):
    provider_contacted: Literal[False]
    external_model_or_think_invoked: Literal[False]
    company_data_used: Literal[False]
    production_qualified: Literal[False]


class HybridQualificationFixtureV1(Contract):
    schema_version: Literal["github-hybrid-repository-qualification-v1"]
    repositories: Annotated[tuple[HybridRepositoryIdentityV1, ...], Field(min_length=1)]
    probes: Annotated[tuple[HybridRetrievalProbeV1, ...], Field(min_length=2)]
    result_limit: Annotated[int, Field(ge=1, le=24)]
    minimum_control_recall: Probability
    minimum_semantic_recall: Probability
    require_no_hybrid_recall_regression: bool
    claims: HybridQualificationClaimsV1

    @model_validator(mode="after")
    def inventory_is_exact(self) -> HybridQualificationFixtureV1:
        repository_ids = tuple(item.repository_id for item in self.repositories)
        if repository_ids != tuple(sorted(set(repository_ids))):
            raise ValueError("hybrid fixture Repository inventory must be unique and sorted")
        if any(item.repository_id not in repository_ids for item in self.probes):
            raise ValueError("hybrid fixture probe references an unknown Repository")
        if any(
            {item.category for item in self.probes if item.repository_id == repository_id}
            != {"control", "semantic"}
            for repository_id in repository_ids
        ):
            raise ValueError("each hybrid Repository requires control and semantic probes")
        names = tuple(item.name for item in self.probes)
        if len(names) != len(set(names)):
            raise ValueError("hybrid fixture probe names must be unique")
        return self


class _MeasuredEmbeddingModel:
    def __init__(self, delegate: CodeEmbeddingModelV1) -> None:
        self._delegate = delegate
        self.model_digest = delegate.model_digest
        self.dimensions = delegate.dimensions
        self.calls = 0
        self.texts = 0
        self.seconds = 0.0

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        started = time.monotonic()
        result = self._delegate.embed(texts)
        self.seconds += time.monotonic() - started
        self.calls += 1
        self.texts += len(texts)
        return result


class _ExactDefaultSelector:
    def __init__(self, selection: GitHubCodeSnapshotSelectionV1) -> None:
        self._selection = selection

    def select(self, request: InlineCodeSearchRequestV2) -> GitHubPullOverlaySelectionResultV1:
        if len(request.needs) != 1 or request.needs[0].evidence_ids != (_PROBE_EVIDENCE_ID,):
            raise PermissionError("hybrid qualification request escaped its frozen Evidence scope")
        return GitHubPullOverlaySelectionResultV1(
            selections=(
                GitHubCodeSnapshotSelectionV1.model_validate(
                    {
                        **self._selection.model_dump(mode="python"),
                        "need_ordinal": 1,
                        "evidence_ids": request.needs[0].evidence_ids,
                    },
                    strict=True,
                ),
            )
        )


def _identity(repository_id: int, commit_sha: str, full_name: str) -> CodeIndexGenerationIdentityV1:
    return CodeIndexGenerationIdentityV1(
        tenant_id=_TENANT_ID,
        source_instance_id=SourceInstanceId(f"github-public:{full_name}"),
        installation_generation=1,
        provider_repository_id=repository_id,
        repository_commit_sha=commit_sha,
        branch_role="default",
        file_selection_policy_digest=COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=COCOINDEX_GRAMMAR_PROFILE_V1,
        chunking_policy_digest=COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=JINA_CODE_MODEL_DIGEST_V1,
        embedding_dimensions=JINA_CODE_MODEL_DIMENSIONS_V1,
        graph_schema_version=1,
    )


def _authority(identity: CodeIndexGenerationIdentityV1) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=True,
        tenant_id=identity.tenant_id,
        source_instance_id=identity.source_instance_id,
        connector_installation_id=_INSTALLATION_ID,
        installation_generation=identity.installation_generation,
        allowed_repository_ids=(identity.provider_repository_id,),
    )


def _rank(paths: tuple[str, ...], expected: str) -> int | None:
    return paths.index(expected) + 1 if expected in paths else None


def _lane_metrics(
    results: list[dict[str, object]], lane: Literal["lexical", "hybrid"]
) -> dict[str, float]:
    values: dict[str, float] = {}
    for category in ("control", "semantic"):
        cases = [item for item in results if item["category"] == category]
        matched = 0
        reciprocal = 0.0
        for item in cases:
            lane_result = item[lane]
            if not isinstance(lane_result, dict):
                raise HybridRepositoryQualificationError(
                    "hybrid qualification lane result is invalid"
                )
            matched += int(bool(lane_result["matched"]))
            rank = lane_result["rank"]
            reciprocal += 0.0 if rank is None else 1.0 / int(str(rank))
        values[f"{category}_recall_at_k"] = matched / len(cases)
        values[f"{category}_mean_reciprocal_rank"] = reciprocal / len(cases)
    return values


def qualify_hybrid_repository_v1(
    *,
    root: Path,
    baseline: dict[str, Any],
    connect: Callable[[], Connection[Any]],
    probes: tuple[HybridRetrievalProbeV1, ...],
    embedding_model: CodeEmbeddingModelV1,
    result_limit: int,
    minimum_control_recall: float,
    minimum_semantic_recall: float,
    maximum_seconds: float,
    maximum_peak_rss_bytes: int,
    require_no_hybrid_recall_regression: bool = True,
) -> dict[str, Any]:
    if not probes or {item.category for item in probes} != {"control", "semantic"}:
        raise HybridRepositoryQualificationError(
            "hybrid qualification requires control and semantic probes"
        )
    if not 1 <= result_limit <= 24:
        raise HybridRepositoryQualificationError("hybrid result limit is invalid")
    if not 0 <= minimum_control_recall <= 1 or not 0 <= minimum_semantic_recall <= 1:
        raise HybridRepositoryQualificationError("hybrid recall threshold is invalid")
    if maximum_seconds <= 0 or maximum_peak_rss_bytes <= 0:
        raise HybridRepositoryQualificationError("hybrid resource bounds must be positive")
    if (
        embedding_model.model_digest != JINA_CODE_MODEL_DIGEST_V1
        or embedding_model.dimensions != JINA_CODE_MODEL_DIMENSIONS_V1
    ):
        raise HybridRepositoryQualificationError("hybrid qualification requires the pinned model")

    started = time.monotonic()
    root = root.resolve(strict=True)
    baseline_graph = _baseline_graph(baseline)
    repository = _repository_from_graph(baseline_graph)
    if qualify_public_repository_tree_v1(root, repository) != baseline_graph:
        raise HybridRepositoryQualificationError(
            "hybrid qualification root does not match the frozen baseline"
        )
    if any(item.repository_id != repository.repository_id for item in probes):
        raise HybridRepositoryQualificationError(
            "hybrid qualification probes do not match the Repository"
        )

    identity = _identity(repository.repository_id, repository.commit_sha, repository.full_name)
    authority = _authority(identity)
    with connect() as connection:
        existing = connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations WHERE tenant_id=%s",
            (str(_TENANT_ID),),
        ).fetchone()
        before_database_bytes = int(
            connection.execute("SELECT pg_database_size(current_database())").fetchone()[0]  # type: ignore[index]
        )
    if existing is None or int(existing[0]) != 0:
        raise HybridRepositoryQualificationError(
            "hybrid qualification database is not clean for the qualification tenant"
        )

    measured = _MeasuredEmbeddingModel(embedding_model)
    service = CodeIndexServiceV1(connect)
    build_started = time.monotonic()
    receipt = service.build(
        root,
        identity=identity,
        authority=authority,
        embedding_model=measured,
    )
    build_seconds = time.monotonic() - build_started
    build_embedding_calls = measured.calls
    build_embedding_texts = measured.texts
    replay_started = time.monotonic()
    replay = service.build(
        root,
        identity=identity,
        authority=authority,
        embedding_model=measured,
    )
    replay_seconds = time.monotonic() - replay_started
    if replay != receipt or measured.texts != build_embedding_texts:
        raise HybridRepositoryQualificationError(
            "hybrid qualification replay was not deterministic and embedding-free"
        )
    if (
        not receipt.embedding_enabled
        or not receipt.embedding_complete
        or receipt.embedded_chunks + receipt.reused_chunk_embeddings != receipt.chunk_count
        or receipt.failed_files != 0
    ):
        raise HybridRepositoryQualificationError(
            "hybrid qualification graph or vector coverage is incomplete"
        )

    selection = GitHubCodeSnapshotSelectionV1(
        need_ordinal=1,
        evidence_ids=(_PROBE_EVIDENCE_ID,),
        provider_repository_id=repository.repository_id,
        repository_commit_sha=repository.commit_sha,
        code_generation_id=receipt.generation_id,
        base_repository_commit_sha=None,
        base_code_generation_id=None,
        snapshot_kind="default_branch",
        pull_number=None,
        unmerged=False,
        changed_paths=(),
    )
    reader = GitHubPostgresSnapshotReaderV1(
        service,
        authority_reader=lambda: authority,
        embedding_model=measured,
    )
    search = GitHubEffectiveOverlaySearchV1(reader)
    selector = _ExactDefaultSelector(selection)
    lexical = GitHubEffectiveCodeContextV2(
        selector=selector,
        search=search,
        semantic_search_enabled=False,
        maximum_excerpts=result_limit,
        maximum_excerpt_characters=60_000,
    )
    hybrid = GitHubEffectiveCodeContextV2(
        selector=selector,
        search=search,
        semantic_search_enabled=True,
        maximum_excerpts=result_limit,
        maximum_excerpt_characters=60_000,
    )

    probe_results: list[dict[str, object]] = []
    lexical_seconds = 0.0
    hybrid_seconds = 0.0
    for probe in probes:
        request = InlineCodeSearchRequestV2(
            needs=(
                InlineCodeSearchNeedV2(
                    question=probe.question,
                    evidence_ids=(_PROBE_EVIDENCE_ID,),
                ),
            )
        )
        lane_values: dict[str, dict[str, object]] = {}
        for name, context in (("lexical", lexical), ("hybrid", hybrid)):
            lane_started = time.monotonic()
            result = context.search(request)
            elapsed = time.monotonic() - lane_started
            if any(
                item.provider_repository_id != repository.repository_id
                or item.repository_commit_sha != repository.commit_sha
                or item.code_generation_id != receipt.generation_id
                for item in result.excerpts
            ):
                raise HybridRepositoryQualificationError(
                    "hybrid qualification returned an excerpt outside the exact snapshot"
                )
            if name == "lexical":
                lexical_seconds += elapsed
            else:
                hybrid_seconds += elapsed
            paths = tuple(dict.fromkeys(item.path for item in result.excerpts))
            matching_routes = tuple(
                sorted(
                    {
                        route
                        for item in result.excerpts
                        if item.path == probe.expected_path
                        for route in item.retrieval_routes
                    }
                )
            )
            lane_values[name] = {
                "matched": probe.expected_path in paths,
                "rank": _rank(paths, probe.expected_path),
                "returned_paths": list(paths),
                "expected_path_routes": list(matching_routes),
                "elapsed_seconds": round(elapsed, 6),
            }
        probe_results.append(
            {
                "name": probe.name,
                "category": probe.category,
                "question": probe.question,
                "expected_path": probe.expected_path,
                **lane_values,
            }
        )

    lexical_metrics = _lane_metrics(probe_results, "lexical")
    hybrid_metrics = _lane_metrics(probe_results, "hybrid")
    no_regression = (
        hybrid_metrics["control_recall_at_k"] >= lexical_metrics["control_recall_at_k"]
        and hybrid_metrics["semantic_recall_at_k"] >= lexical_metrics["semantic_recall_at_k"]
    )
    quality_gate_passed = (
        hybrid_metrics["control_recall_at_k"] >= minimum_control_recall
        and hybrid_metrics["semantic_recall_at_k"] >= minimum_semantic_recall
        and (not require_no_hybrid_recall_regression or no_regression)
    )
    elapsed_seconds = time.monotonic() - started
    peak_rss_bytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    if elapsed_seconds > maximum_seconds:
        raise HybridRepositoryQualificationError("hybrid qualification exceeded its time bound")
    if peak_rss_bytes > maximum_peak_rss_bytes:
        raise HybridRepositoryQualificationError("hybrid qualification exceeded its memory bound")
    with connect() as connection:
        after_database_bytes = int(
            connection.execute("SELECT pg_database_size(current_database())").fetchone()[0]  # type: ignore[index]
        )

    return {
        "schema_version": "github-hybrid-repository-qualification-receipt-v1",
        "operation": "github_hybrid_repository_qualification",
        "repository": {
            "repository_id": repository.repository_id,
            "full_name": repository.full_name,
            "commit_sha": repository.commit_sha,
        },
        "baseline_inventory_digest": baseline_graph["inventory_digest"],
        "baseline_verified": True,
        "graph": {
            "generation_id": receipt.generation_id,
            "graph_digest": receipt.graph_digest,
            "total_files": receipt.total_files,
            "selected_files": receipt.selected_files,
            "parsed_files": receipt.parsed_files,
            "failed_files": receipt.failed_files,
            "chunk_count": receipt.chunk_count,
            "symbol_count": receipt.symbol_count,
            "edge_count": receipt.edge_count,
            "embedding_enabled": receipt.embedding_enabled,
            "embedding_complete": receipt.embedding_complete,
            "embedded_chunks": receipt.embedded_chunks,
            "reused_chunk_embeddings": receipt.reused_chunk_embeddings,
            "model_digest": embedding_model.model_digest,
            "dimensions": embedding_model.dimensions,
        },
        "deterministic_replay": True,
        "exact_snapshot_provenance_verified": True,
        "replay_added_embedding_texts": measured.texts - build_embedding_texts,
        "probes": probe_results,
        "lanes": {
            "lexical": lexical_metrics,
            "hybrid": hybrid_metrics,
        },
        "gate": {
            "result_limit": result_limit,
            "minimum_control_recall": minimum_control_recall,
            "minimum_semantic_recall": minimum_semantic_recall,
            "require_no_hybrid_recall_regression": require_no_hybrid_recall_regression,
            "no_hybrid_recall_regression": no_regression,
        },
        "quality_gate_passed": quality_gate_passed,
        "resource_observation": {
            "elapsed_seconds": round(elapsed_seconds, 6),
            "maximum_seconds": maximum_seconds,
            "build_seconds": round(build_seconds, 6),
            "replay_seconds": round(replay_seconds, 6),
            "lexical_probe_seconds": round(lexical_seconds, 6),
            "hybrid_probe_seconds": round(hybrid_seconds, 6),
            "embedding_seconds": round(measured.seconds, 6),
            "build_embedding_calls": build_embedding_calls,
            "build_embedding_texts": build_embedding_texts,
            "total_embedding_calls": measured.calls,
            "total_embedding_texts": measured.texts,
            "peak_rss_bytes": peak_rss_bytes,
            "maximum_peak_rss_bytes": maximum_peak_rss_bytes,
            "database_growth_bytes": after_database_bytes - before_database_bytes,
        },
        "provider_contacted": False,
        "credential_used": False,
        "company_data_used": False,
        "external_model_or_think_invoked": False,
        "production_qualified": False,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--baseline-receipt", required=True, type=Path)
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--model-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--database-url-environment", default="FYRALIS_CX11_DATABASE_URL")
    parser.add_argument("--maximum-seconds", type=float, default=1_800.0)
    parser.add_argument("--maximum-peak-rss-bytes", type=int, default=4_000_000_000)
    return parser


def main() -> int:
    args = _parser().parse_args()
    try:
        fixture = HybridQualificationFixtureV1.model_validate_json(
            args.fixture.read_bytes(), strict=True
        )
        baseline = json.loads(args.baseline_receipt.read_text(encoding="utf-8"))
        if not isinstance(baseline, dict):
            raise HybridRepositoryQualificationError("hybrid baseline JSON has the wrong shape")
        baseline_graph = _baseline_graph(baseline)
        repository = _repository_from_graph(baseline_graph)
        expected = tuple(
            item for item in fixture.repositories if item.repository_id == repository.repository_id
        )
        if len(expected) != 1 or (
            expected[0].full_name,
            expected[0].commit_sha,
        ) != (repository.full_name, repository.commit_sha):
            raise HybridRepositoryQualificationError(
                "hybrid fixture does not authorize the exact baseline Repository"
            )
        model_root = args.model_root.resolve(strict=True)
        if (
            not args.model_root.is_absolute()
            or args.model_root.is_symlink()
            or not model_root.is_dir()
        ):
            raise HybridRepositoryQualificationError(
                "hybrid model root must be an absolute nonsymlink directory"
            )
        output = args.output.resolve()
        if output == REPOSITORY_ROOT or REPOSITORY_ROOT in output.parents:
            raise HybridRepositoryQualificationError("hybrid output must be outside the Repository")
        if output.exists():
            raise HybridRepositoryQualificationError("hybrid output already exists")
        receipt = qualify_hybrid_repository_v1(
            root=args.repository_root,
            baseline=baseline,
            connect=lambda: psycopg.connect(os.environ[args.database_url_environment]),
            probes=tuple(
                item for item in fixture.probes if item.repository_id == repository.repository_id
            ),
            embedding_model=PinnedJinaCodeEmbedderV1(model_root),
            result_limit=fixture.result_limit,
            minimum_control_recall=fixture.minimum_control_recall,
            minimum_semantic_recall=fixture.minimum_semantic_recall,
            require_no_hybrid_recall_regression=(fixture.require_no_hybrid_recall_regression),
            maximum_seconds=args.maximum_seconds,
            maximum_peak_rss_bytes=args.maximum_peak_rss_bytes,
        )
        _atomic_write(output, receipt)
    except (KeyError, OSError, ValueError, RuntimeError) as error:
        raise SystemExit(f"hybrid Repository qualification failed safely: {error}") from None
    print(
        "Hybrid Repository qualification complete: "
        f"repository={receipt['repository']['full_name']} "
        f"chunks={receipt['graph']['chunk_count']} "
        f"quality_gate_passed={str(receipt['quality_gate_passed']).lower()} "
        "provider_contacted=false external_model_calls=0"
    )
    return 0 if receipt["quality_gate_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
