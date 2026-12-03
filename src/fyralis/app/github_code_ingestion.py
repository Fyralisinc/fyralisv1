"""Native exact-code intake into the existing durable derived-index owner.

Code is retrieval context, never a second canonical Evidence writer or Think trigger.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from psycopg import Connection

from fyralis.app.code_index import CodeIndexJob, CodeIndexWorker
from fyralis.app.github_code_custody import (
    GitHubCodeSnapshotCustodyV1,
    GitHubCodeSourceReceiptV1,
)
from fyralis.app.github_installation_authority import PostgresGitHubInstallationAuthorityStore
from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
)
from fyralis.connectors.github.code_snapshot import GitHubNativeCodeSnapshotV1
from fyralis.connectors.github.types import GitHubCapabilityV1
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import AuthorityAssertionV1


class PostgresGitHubCodeAuthorityReader:
    """Read current managed lifecycle and immutable provider authority afresh.

    No legacy/trial fallback: absence of a managed lifecycle is not code authority.
    Connections must be fresh and tenant scoped, as for the pre-Think worker.
    """

    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        connector_installation_id: str,
    ) -> None:
        self._connect = connect
        self._tenant = tenant_id
        self._source = source_instance_id
        self._connector = connector_installation_id

    def __call__(self, tenant_id: TenantId, source_instance_id: str) -> CodeIndexAuthorityV1:
        if tenant_id != self._tenant or source_instance_id != self._source:
            raise PermissionError("code authority reader cannot cross its configured source")
        with self._connect() as c:
            row = c.execute(
                """SELECT runtime.installation_generation, runtime.enabled, runtime.paused,
                          lifecycle.installation_generation, lifecycle.snapshot->>'state'
                   FROM connector_runtime.ingestion_installations runtime
                   JOIN LATERAL (
                     SELECT installation_generation, snapshot
                     FROM connector_runtime.source_connection_snapshots
                     WHERE tenant_id=runtime.tenant_id
                       AND connector_installation_id=runtime.connector_installation_id
                     ORDER BY installation_generation DESC LIMIT 1
                   ) lifecycle ON true
                   WHERE runtime.tenant_id=%s AND runtime.source_instance_id=%s
                     AND runtime.connector_installation_id=%s AND runtime.source_type='github'""",
                (self._tenant, self._source, self._connector),
            ).fetchone()
        if row is None:
            raise PermissionError("managed GitHub code authority is unavailable")
        provider = PostgresGitHubInstallationAuthorityStore(self._connect).load(
            AuthorityAssertionV1(
                tenant_id=self._tenant,
                source_instance_id=self._source,
                connector_installation_id=self._connector,
                installation_generation=row[0],
                source_type="github",
            )
        )
        return CodeIndexAuthorityV1(
            tenant_id=self._tenant,
            source_instance_id=self._source,
            connector_installation_id=self._connector,
            installation_generation=provider.installation_generation,
            active=bool(
                provider.enabled
                and GitHubCapabilityV1.CONTENTS in provider.enabled_capabilities
                and row[1]
                and not row[2]
                and row[0] == row[3]
                and row[4] in {"active", "healthy"}
            ),
            allowed_repository_ids=provider.allowed_repository_ids,
        )


def enqueue_github_code_snapshot_v1(
    root: Path,
    capture: GitHubNativeCodeSnapshotV1,
    *,
    authority: CodeIndexAuthorityV1,
    custody: GitHubCodeSnapshotCustodyV1,
    worker: CodeIndexWorker,
    embedding_model_digest: str | None = None,
    embedding_dimensions: int | None = None,
    branch_role: Literal["default", "pull_request_head_overlay", "pull_request_base"] = "default",
    pull_context_digest: str | None = None,
) -> CodeIndexJob:
    """Seal before enqueue; generation, Git identity and authority stay immutable.

    Invoke first without vectors for the lexical baseline, then optionally with the
    pinned vector identity. The existing service promotes only a complete generation;
    a failed vector build leaves the lexical head available.
    """
    if (
        capture.tenant_id != authority.tenant_id
        or capture.source_instance_id != authority.source_instance_id
        or capture.connector_installation_id != authority.connector_installation_id
        or capture.installation_generation != authority.installation_generation
    ):
        raise PermissionError("GitHub code capture belongs to a different source or generation")
    identity = CodeIndexGenerationIdentityV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        installation_generation=capture.installation_generation,
        provider_repository_id=capture.repository_id,
        repository_commit_sha=capture.commit_sha,
        branch_role=branch_role,
        file_selection_policy_digest=COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=COCOINDEX_GRAMMAR_PROFILE_V1,
        chunking_policy_digest=COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=embedding_model_digest,
        embedding_dimensions=embedding_dimensions,
        graph_schema_version=1,
        pull_context_digest=pull_context_digest,
    )
    receipt = GitHubCodeSourceReceiptV1(
        installation_generation=capture.installation_generation,
        provider_repository_id=capture.repository_id,
        repository_commit_sha=capture.commit_sha,
        workspace_tree_digest=capture.workspace_tree_digest,
        upstream_custody_digest=capture.upstream_custody_digest,
    )
    snapshot = custody.capture(root, identity=identity, source_receipt=receipt)
    return worker.enqueue(identity, snapshot=snapshot)
