"""Qualify the opt-in CocoIndex graph profile against an exact retained repository tree."""

from __future__ import annotations

import argparse
import json
import os
import resource
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

import psycopg
from psycopg import Connection
from pydantic import Field, ValidationError

from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexServiceV1,
)
from fyralis.code_index.public_qualification import (
    PublicGitHubRepositoryV1,
    qualify_public_repository_tree_v1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_TENANT_ID = TenantId("tenant-cocoindex-qualification")
_INSTALLATION_ID = "installation-cocoindex-qualification"


class CocoIndexQualificationError(RuntimeError):
    pass


class RepositoryRetrievalProbeV1(Contract):
    name: Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[a-z0-9_]+$")]
    query: Annotated[str, Field(min_length=1, max_length=512)]
    expected_path: Annotated[str, Field(min_length=1, max_length=1_000)]


def _baseline_graph(value: dict[str, Any]) -> dict[str, Any]:
    if (
        value.get("operation") != "public_github_code_graph_qualification"
        or value.get("credential_used") is not False
        or value.get("github_write_performed") is not False
        or value.get("model_or_think_invoked") is not False
    ):
        raise CocoIndexQualificationError(
            "qualification baseline is not an eligible public read-only receipt"
        )
    graph = value.get("graph")
    if not isinstance(graph, dict):
        raise CocoIndexQualificationError("qualification baseline has no graph object")
    repository = graph.get("repository")
    if not isinstance(repository, dict):
        raise CocoIndexQualificationError("qualification baseline has no repository identity")
    return graph


def _repository_from_graph(graph: dict[str, Any]) -> PublicGitHubRepositoryV1:
    value = graph["repository"]
    assert isinstance(value, dict)
    full_name = value.get("full_name")
    if not isinstance(full_name, str) or full_name.count("/") != 1:
        raise CocoIndexQualificationError("qualification baseline repository name is invalid")
    owner, name = full_name.split("/", 1)
    try:
        return PublicGitHubRepositoryV1.model_validate(
            {
                "owner": owner,
                "name": name,
                "repository_id": value.get("repository_id"),
                "commit_sha": value.get("commit_sha"),
            },
            strict=True,
        )
    except ValidationError as error:
        raise CocoIndexQualificationError(
            "qualification baseline repository identity is invalid"
        ) from error


def _identity(repository: PublicGitHubRepositoryV1) -> CodeIndexGenerationIdentityV1:
    return CodeIndexGenerationIdentityV1(
        tenant_id=_TENANT_ID,
        source_instance_id=SourceInstanceId(f"github-public:{repository.full_name}"),
        installation_generation=1,
        provider_repository_id=repository.repository_id,
        repository_commit_sha=repository.commit_sha,
        branch_role="default",
        file_selection_policy_digest=COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=COCOINDEX_GRAMMAR_PROFILE_V1,
        chunking_policy_digest=COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=None,
        embedding_dimensions=None,
        graph_schema_version=1,
    )


def _authority(repository: PublicGitHubRepositoryV1) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=True,
        tenant_id=_TENANT_ID,
        source_instance_id=SourceInstanceId(f"github-public:{repository.full_name}"),
        connector_installation_id=_INSTALLATION_ID,
        installation_generation=1,
        allowed_repository_ids=(repository.repository_id,),
    )


def _graph_metrics(
    connection: Connection[Any], generation_id: str
) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    language_rows = connection.execute(
        """
        SELECT language, count(*)
        FROM retrieval.code_generation_files
        WHERE tenant_id = %s AND generation_id = %s AND NOT excluded
        GROUP BY language ORDER BY language
        """,
        (_TENANT_ID, generation_id),
    ).fetchall()
    exclusion_rows = connection.execute(
        """
        SELECT exclusion_reason, count(*)
        FROM retrieval.code_generation_files
        WHERE tenant_id = %s AND generation_id = %s AND excluded
        GROUP BY exclusion_reason ORDER BY exclusion_reason
        """,
        (_TENANT_ID, generation_id),
    ).fetchall()
    counts = connection.execute(
        """
        SELECT
          (SELECT count(*) FROM retrieval.code_chunks
           WHERE tenant_id = %s AND generation_id = %s),
          (SELECT count(*) FROM retrieval.code_symbols
           WHERE tenant_id = %s AND generation_id = %s),
          (SELECT count(*) FROM retrieval.code_edges
           WHERE tenant_id = %s AND generation_id = %s)
        """,
        (_TENANT_ID, generation_id) * 3,
    ).fetchone()
    assert counts is not None
    return (
        {str(language): int(count) for language, count in language_rows},
        {str(reason): int(count) for reason, count in exclusion_rows},
        {"chunks": int(counts[0]), "symbols": int(counts[1]), "edges": int(counts[2])},
    )


def _dangling_edge_references(connection: Connection[Any], generation_id: str) -> int:
    row = connection.execute(
        """
        WITH nodes(kind, key) AS (
          SELECT 'file', path FROM retrieval.code_generation_files
          WHERE tenant_id = %s AND generation_id = %s
          UNION ALL
          SELECT 'chunk', chunk_id FROM retrieval.code_chunks
          WHERE tenant_id = %s AND generation_id = %s
          UNION ALL
          SELECT 'symbol', symbol_id FROM retrieval.code_symbols
          WHERE tenant_id = %s AND generation_id = %s
        )
        SELECT count(*)
        FROM retrieval.code_edges edge
        WHERE edge.tenant_id = %s AND edge.generation_id = %s
          AND (
            NOT EXISTS (
              SELECT 1 FROM nodes
              WHERE nodes.kind = edge.source_kind AND nodes.key = edge.source_key
            )
            OR (
              edge.target_key IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM nodes
                WHERE nodes.kind = edge.target_kind AND nodes.key = edge.target_key
              )
            )
          )
        """,
        (_TENANT_ID, generation_id) * 4,
    ).fetchone()
    assert row is not None
    return int(row[0])


def qualify_repository_v1(
    *,
    root: Path,
    baseline: dict[str, Any],
    connect: Callable[[], Connection[Any]],
    probes: tuple[RepositoryRetrievalProbeV1, ...],
    maximum_seconds: float,
    maximum_peak_rss_bytes: int,
) -> dict[str, Any]:
    if maximum_seconds <= 0 or maximum_peak_rss_bytes <= 0:
        raise CocoIndexQualificationError("qualification resource bounds must be positive")
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise CocoIndexQualificationError("qualification repository root is not a directory")
    baseline_graph = _baseline_graph(baseline)
    repository = _repository_from_graph(baseline_graph)
    regenerated = qualify_public_repository_tree_v1(root, repository)
    if regenerated != baseline_graph:
        raise CocoIndexQualificationError(
            "qualification repository root does not match the frozen baseline"
        )

    identity = _identity(repository)
    authority = _authority(repository)
    with connect() as connection:
        existing = connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations WHERE tenant_id = %s",
            (str(_TENANT_ID),),
        ).fetchone()
    if existing is None or int(existing[0]) != 0:
        raise CocoIndexQualificationError(
            "qualification database is not clean for the qualification tenant"
        )
    service = CodeIndexServiceV1(connect)
    started = time.monotonic()
    receipt = service.build(root, identity=identity, authority=authority)
    replay = service.build(root, identity=identity, authority=authority)
    elapsed_seconds = time.monotonic() - started
    peak_rss_bytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    if elapsed_seconds > maximum_seconds:
        raise CocoIndexQualificationError("qualification exceeded its elapsed-time bound")
    if peak_rss_bytes > maximum_peak_rss_bytes:
        raise CocoIndexQualificationError("qualification exceeded its peak-memory bound")
    if replay != receipt:
        raise CocoIndexQualificationError("qualification replay was not deterministic")
    if (
        receipt.extraction_profile != "cocoindex_core_v1"
        or receipt.failed_files != 0
        or receipt.syntax_diagnostics_available
        or receipt.selected_files < int(baseline_graph["selected_files"])
        or receipt.symbol_count != int(baseline_graph["symbols"])
    ):
        raise CocoIndexQualificationError(
            "qualification graph did not preserve the frozen coverage requirements"
        )

    with connect() as connection:
        languages, exclusion_reasons, stored = _graph_metrics(connection, receipt.generation_id)
        dangling = _dangling_edge_references(connection, receipt.generation_id)
    if dangling:
        raise CocoIndexQualificationError("qualification graph contains dangling edges")
    if stored != {
        "chunks": receipt.chunk_count,
        "symbols": receipt.symbol_count,
        "edges": receipt.edge_count,
    }:
        raise CocoIndexQualificationError("qualification stored graph counts do not match receipt")

    probe_results: list[dict[str, object]] = []
    for probe in probes:
        hits = service.search_lexical(probe.query, authority=authority, limit=20)
        paths = tuple(dict.fromkeys(hit.path for hit in hits))
        matched = probe.expected_path in paths
        if not matched:
            raise CocoIndexQualificationError(
                f"qualification retrieval probe {probe.name!r} missed its expected path"
            )
        probe_results.append(
            {
                "name": probe.name,
                "query": probe.query,
                "expected_path": probe.expected_path,
                "matched_expected_path": matched,
                "returned_paths": list(paths),
            }
        )

    baseline_counts = {
        key: baseline_graph[key]
        for key in ("total_files", "selected_files", "parsed_files", "chunks", "symbols", "edges")
    }
    cocoindex = {
        "generation_id": receipt.generation_id,
        "graph_digest": receipt.graph_digest,
        "total_files": receipt.total_files,
        "selected_files": receipt.selected_files,
        "parsed_files": receipt.parsed_files,
        "excluded_files": receipt.excluded_files,
        "failed_files": receipt.failed_files,
        "chunk_count": receipt.chunk_count,
        "symbol_count": receipt.symbol_count,
        "edge_count": receipt.edge_count,
        "languages": languages,
        "exclusion_reasons": exclusion_reasons,
        "extraction_profile": receipt.extraction_profile,
        "syntax_diagnostics_available": receipt.syntax_diagnostics_available,
        "symbol_enrichment_eligible_files": receipt.symbol_enrichment_eligible_files,
        "symbol_enrichment_completed_files": receipt.symbol_enrichment_completed_files,
        "symbol_enrichment_failed_files": receipt.symbol_enrichment_failed_files,
    }
    return {
        "schema_version": 1,
        "operation": "cocoindex_repository_qualification",
        "repository": baseline_graph["repository"],
        "baseline_inventory_digest": baseline_graph["inventory_digest"],
        "baseline_verified": True,
        "baseline": baseline_counts,
        "cocoindex": cocoindex,
        "deterministic_replay": True,
        "graph_integrity": {
            "stored_chunks": stored["chunks"],
            "stored_symbols": stored["symbols"],
            "stored_edges": stored["edges"],
            "dangling_edge_references": dangling,
        },
        "retrieval_probes": probe_results,
        "resource_observation": {
            "elapsed_seconds": round(elapsed_seconds, 6),
            "maximum_seconds": maximum_seconds,
            "peak_rss_bytes": peak_rss_bytes,
            "maximum_peak_rss_bytes": maximum_peak_rss_bytes,
        },
        "provider_contacted": False,
        "credential_used": False,
        "model_or_think_invoked": False,
        "production_qualified": False,
    }


def _atomic_write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--baseline-receipt", required=True, type=Path)
    parser.add_argument("--probe-fixture", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--database-url-environment", default="FYRALIS_CX3_DATABASE_URL")
    parser.add_argument("--maximum-seconds", type=float, default=300.0)
    parser.add_argument("--maximum-peak-rss-bytes", type=int, default=2_000_000_000)
    return parser


def main() -> int:
    args = _parser().parse_args()
    try:
        database_url = os.environ[args.database_url_environment]
        baseline = json.loads(args.baseline_receipt.read_text(encoding="utf-8"))
        probe_values = json.loads(args.probe_fixture.read_text(encoding="utf-8"))
        if not isinstance(baseline, dict) or not isinstance(probe_values, list):
            raise CocoIndexQualificationError("qualification input JSON has the wrong shape")
        probes = tuple(
            RepositoryRetrievalProbeV1.model_validate(value, strict=True) for value in probe_values
        )
        receipt = qualify_repository_v1(
            root=args.repository_root,
            baseline=baseline,
            connect=lambda: psycopg.connect(database_url),
            probes=probes,
            maximum_seconds=args.maximum_seconds,
            maximum_peak_rss_bytes=args.maximum_peak_rss_bytes,
        )
        output = args.output.resolve()
        if output == REPOSITORY_ROOT or REPOSITORY_ROOT in output.parents:
            raise CocoIndexQualificationError("qualification output must be outside the repository")
        if output.exists():
            raise CocoIndexQualificationError("qualification output already exists")
        _atomic_write(output, receipt)
    except (
        KeyError,
        OSError,
        json.JSONDecodeError,
        ValidationError,
        CocoIndexQualificationError,
    ) as error:
        raise SystemExit(f"CocoIndex qualification failed safely: {error}") from None
    print(
        "CocoIndex repository qualified: "
        f"selected={receipt['cocoindex']['selected_files']} "
        f"chunks={receipt['cocoindex']['chunk_count']} "
        f"probes={len(receipt['retrieval_probes'])} provider_contacted=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
