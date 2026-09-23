"""Authority-rechecking adapter for explicit PostgreSQL code snapshots."""

from collections.abc import Callable
from typing import Protocol

from fyralis.code_index import (
    CodeEdgeV1,
    CodeIndexAuthorityV1,
    CodeIndexServiceV1,
    CodeNodeReferenceV1,
    CodeSearchHitV1,
)


class _CodeEmbeddingModelV1(Protocol):
    model_digest: str
    dimensions: int

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


class GitHubPostgresSnapshotReaderV1:
    def __init__(
        self,
        service: CodeIndexServiceV1,
        *,
        authority_reader: Callable[[], CodeIndexAuthorityV1],
        embedding_model: _CodeEmbeddingModelV1 | None = None,
    ) -> None:
        self._service = service
        self._authority_reader = authority_reader
        self._embedding_model = embedding_model

    def search_semantic_snapshot(
        self,
        query: str,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        if self._embedding_model is None:
            raise RuntimeError("semantic code search is not configured")
        authority = self._authority_reader()
        result = self._service.search_semantic_snapshot(
            query,
            generation_id=generation_id,
            provider_repository_id=provider_repository_id,
            repository_commit_sha=repository_commit_sha,
            include_paths=include_paths,
            exclude_paths=exclude_paths,
            authority=authority,
            embedding_model=self._embedding_model,
            limit=limit,
        )
        if self._authority_reader() != authority:
            raise PermissionError("code snapshot authority changed during semantic read")
        return result

    def search_lexical_snapshot(
        self,
        query: str,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        authority = self._authority_reader()
        result = self._service.search_lexical_snapshot(
            query,
            generation_id=generation_id,
            provider_repository_id=provider_repository_id,
            repository_commit_sha=repository_commit_sha,
            include_paths=include_paths,
            exclude_paths=exclude_paths,
            authority=authority,
            limit=limit,
        )
        if self._authority_reader() != authority:
            raise PermissionError("code snapshot authority changed during explicit read")
        return result

    def search_exact_symbol_chunks_snapshot(
        self,
        query: str,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        authority = self._authority_reader()
        result = self._service.search_exact_symbol_chunks_snapshot(
            query,
            generation_id=generation_id,
            provider_repository_id=provider_repository_id,
            repository_commit_sha=repository_commit_sha,
            include_paths=include_paths,
            exclude_paths=exclude_paths,
            authority=authority,
            limit=limit,
        )
        if self._authority_reader() != authority:
            raise PermissionError("code snapshot authority changed during explicit symbol read")
        return result

    def expand_structural_snapshot(
        self,
        node: CodeNodeReferenceV1,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        limit: int,
    ) -> tuple[CodeEdgeV1, ...]:
        authority = self._authority_reader()
        result = self._service.expand_structural_snapshot(
            node,
            generation_id=generation_id,
            provider_repository_id=provider_repository_id,
            repository_commit_sha=repository_commit_sha,
            include_paths=include_paths,
            exclude_paths=exclude_paths,
            authority=authority,
            limit=limit,
        )
        if self._authority_reader() != authority:
            raise PermissionError("code snapshot authority changed during structural read")
        return result

    def hydrate_nodes_snapshot(
        self,
        nodes: tuple[CodeNodeReferenceV1, ...],
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        authority = self._authority_reader()
        result = self._service.hydrate_nodes_snapshot(
            nodes,
            generation_id=generation_id,
            provider_repository_id=provider_repository_id,
            repository_commit_sha=repository_commit_sha,
            include_paths=include_paths,
            exclude_paths=exclude_paths,
            authority=authority,
            limit=limit,
        )
        if self._authority_reader() != authority:
            raise PermissionError("code snapshot authority changed during node hydration")
        return result
