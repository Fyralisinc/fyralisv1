"""Authority-rechecking adapter for explicit PostgreSQL code snapshots."""

from collections.abc import Callable

from fyralis.code_index import CodeIndexAuthorityV1, CodeIndexServiceV1, CodeSearchHitV1


class GitHubPostgresSnapshotReaderV1:
    def __init__(
        self,
        service: CodeIndexServiceV1,
        *,
        authority_reader: Callable[[], CodeIndexAuthorityV1],
    ) -> None:
        self._service = service
        self._authority_reader = authority_reader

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
