"""Managed lexical code/PR scheduling over durable native acquisition and index jobs."""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from contextlib import suppress
from datetime import timedelta
from pathlib import Path
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.app.code_index import (
    AuthorityReader,
    CodeIndexJob,
    CodeIndexSnapshotV1,
    CodeIndexWorker,
)
from fyralis.app.github_code_acquisition import (
    DurableGitHubCodeAcquirer,
    GitHubCodeRevisionSuperseded,
)
from fyralis.app.github_code_custody import (
    GitHubCodeSnapshotCustodyV1,
    GitHubCodeSourceReceiptV1,
    S3CodeSnapshotResolverV1,
)
from fyralis.app.github_code_ingestion import enqueue_github_code_snapshot_v1
from fyralis.app.github_installation_authority import trusted_github_authority_v1
from fyralis.app.github_overlay_registry import GitHubPullOverlayRegistryV1
from fyralis.app.github_pull_overlay import GitHubPullCodeOverlayV1
from fyralis.app.github_pull_overlay_composition import (
    GitHubPullOverlayCompositionError,
    PostgresGitHubPullEvidenceResolverV1,
)
from fyralis.code_index import (
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexServiceV1,
)
from fyralis.code_index.service import CodeEmbeddingModelV1, CodeIndexBuildInterrupted
from fyralis.connectors import S3CodeObjectStore
from fyralis.connectors.github import GitHubInstallationAuthorityV1
from fyralis.connectors.github.errors import GitHubAcquisitionError, GitHubAcquisitionUnavailable
from fyralis.connectors.runtime import RawObjectStoreUnavailable
from fyralis.foundation import Clock


class GitHubCodeScheduler:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        acquirer: DurableGitHubCodeAcquirer,
        authority_reader: AuthorityReader,
        code_objects: S3CodeObjectStore,
        workspace: Path,
        clock: Clock,
        embedding_model: CodeEmbeddingModelV1 | None = None,
    ) -> None:
        self.connect = connect
        self.acquirer = acquirer
        self.authority_reader = authority_reader
        self.workspace = workspace
        self.clock = clock
        self.embedding_model = embedding_model
        self._acquisition_budget = min(10, acquirer.configuration.max_requests)
        self._next_embedding_acquisition_at = clock.now() + timedelta(seconds=5)
        try:
            workspace.mkdir(parents=True, mode=0o700)
        except FileExistsError:
            pass  # The custody resolver validates existing ownership and permissions.
        else:
            # Kubernetes fsGroup volumes inherit setgid even with mkdir(mode=0700).
            workspace.chmod(0o700)
        self.service = CodeIndexServiceV1(connect, clock=clock)
        self.registry = GitHubPullOverlayRegistryV1(connect, clock=clock)
        a = acquirer.configuration.authority
        self.snapshots = S3CodeSnapshotResolverV1(code_objects, cache_root=workspace)
        self.worker = CodeIndexWorker(
            connect,
            self.service,
            snapshot_resolver=self.snapshots,
            embedding_model=embedding_model,
            authority_reader=authority_reader,
            source_instance_id=str(a.source_instance_id),
            prefer_lexical_jobs=True,
            between_embedding_batches=self._between_embedding_batches,
            shutdown_requested=acquirer.shutdown_requested,
            clock=clock,
        )
        self.custody = GitHubCodeSnapshotCustodyV1(
            code_objects, authority_reader=lambda: self._code()
        )

    def _code(self) -> CodeIndexAuthorityV1:
        a = self.acquirer.current_authority()
        return self.authority_reader(a.tenant_id, str(a.source_instance_id))

    def _between_embedding_batches(
        self,
        identity: CodeIndexGenerationIdentityV1,
        keep_alive: Callable[[], bool] | None = None,
    ) -> bool:
        if self.clock.now() >= self._next_embedding_acquisition_at:
            self._next_embedding_acquisition_at = self.clock.now() + timedelta(seconds=5)
            current_authority = self.acquirer.current_authority

            def leased_authority() -> GitHubInstallationAuthorityV1:
                if keep_alive is not None and not keep_alive():
                    raise CodeIndexBuildInterrupted("index lease changed during code acquisition")
                return current_authority()

            self.acquirer.current_authority = leased_authority
            try:
                # One bounded acquisition step, no snapshot sealing or recursive indexing.
                # The full graph/model already occupy this process's memory budget.
                with suppress(RawObjectStoreUnavailable):
                    self.tick(maximum_requests=self._acquisition_budget, run_index=False)
            finally:
                self.acquirer.current_authority = current_authority
        with self.connect() as c:
            return (
                c.execute(
                    """SELECT 1 FROM retrieval.code_index_jobs
                WHERE tenant_id=%s AND source_instance_id=%s AND installation_generation=%s
                  AND state='QUEUED'
                  AND generation_identity->>'embedding_model_digest' IS NULL
                UNION ALL SELECT 1 FROM retrieval.github_code_acquisitions
                WHERE tenant_id=%s AND source_instance_id=%s AND installation_generation=%s
                  AND status='captured' LIMIT 1""",
                    (
                        str(identity.tenant_id),
                        str(identity.source_instance_id),
                        identity.installation_generation,
                        str(identity.tenant_id),
                        str(identity.source_instance_id),
                        identity.installation_generation,
                    ),
                ).fetchone()
                is not None
            )

    def tick(self, *, maximum_requests: int = 10, run_index: bool = True) -> dict[str, Any]:
        if not 1 <= maximum_requests <= min(1000, self.acquirer.configuration.max_requests):
            raise ValueError("code tick request budget exceeds approved ceiling")
        if run_index:
            self._acquisition_budget = maximum_requests
        a = self.acquirer._authority()
        code = self._code()
        self.service.reconcile_access(code)
        if not code.active:
            return {"active": False}
        for repository in a.allowed_repository_ids:
            self.acquirer.schedule(repository)
        with self.connect() as c, c.cursor(row_factory=dict_row) as cur:
            # Only COMPLETE open inventories may schedule or retire overlays. An
            # interrupted/partial list cannot imply closure or deletion.
            rows = cur.execute(
                """SELECT * FROM retrieval.github_code_acquisitions
                WHERE tenant_id=%s AND source_instance_id=%s AND installation_generation=%s
                  AND pull_number=0
                ORDER BY created_at DESC,
                  CASE status WHEN 'acquiring' THEN 0 WHEN 'captured' THEN 0
                    WHEN 'failed' THEN 1 WHEN 'enqueued' THEN 2 ELSE 3 END,
                  acquisition_id DESC""",
                (a.tenant_id, a.source_instance_id, a.installation_generation),
            ).fetchall()
        current: dict[int, dict[str, Any]] = {}
        for row in rows:
            current.setdefault(row["repository_id"], row)
        if set(current) == set(a.allowed_repository_ids) and all(
            row["metadata"].get("complete_open_inventory") for row in current.values()
        ):
            open_pulls = []
            for repository, row in current.items():
                for pull in row["metadata"]["open_pulls"]:
                    open_pulls.append((repository, pull["number"]))
                    with self.connect() as c:
                        base_ready = c.execute(
                            """SELECT 1 FROM retrieval.code_repository_heads
                            WHERE tenant_id=%s AND source_instance_id=%s AND
                    provider_repository_id=%s
                              AND installation_generation=%s AND visible""",
                            (
                                code.tenant_id,
                                code.source_instance_id,
                                repository,
                                code.installation_generation,
                            ),
                        ).fetchone()
                    if base_ready is not None:
                        acquisition_id = self.acquirer.schedule(
                            repository,
                            pull_number=pull["number"],
                            expected_head_sha=pull["head_sha"],
                        )
                        with self.connect() as c:
                            observed = c.execute(
                                "SELECT metadata,status FROM retrieval.github_code_acquisitions "
                                "WHERE tenant_id=%s AND acquisition_id=%s",
                                (a.tenant_id, acquisition_id),
                            ).fetchone()
                        if (
                            observed is not None
                            and observed[1] == "enqueued"
                            and observed[0].get("commit_sha") == pull["head_sha"]
                            and observed[0].get("base_sha")
                            and self._base_generation(code, repository, observed[0]["base_sha"])
                            is None
                        ):
                            self.acquirer.schedule(
                                repository,
                                pull_number=pull["number"],
                                expected_head_sha=pull["head_sha"],
                                pull_base=True,
                                expected_base_sha=observed[0]["base_sha"],
                            )
            self.registry.reconcile(code, open_pulls=tuple(sorted(open_pulls)))
            fresh_heads = {
                (repository, pull["number"]): pull["head_sha"]
                for repository, row in current.items()
                for pull in row["metadata"]["open_pulls"]
            }
            with self.connect() as c:
                observed_bases = {
                    (repository, number): base_sha
                    for repository, number, base_sha in c.execute(
                        """SELECT DISTINCT ON (repository_id,pull_number)
                        repository_id,pull_number,metadata->>'base_sha'
                        FROM retrieval.github_code_acquisitions
                        WHERE tenant_id=%s AND source_instance_id=%s
                          AND installation_generation=%s AND pull_number>0 AND NOT pull_base
                          AND status IN ('acquiring','captured','enqueued')
                          AND metadata->>'base_sha' IS NOT NULL
                        ORDER BY repository_id,pull_number,created_at DESC""",
                        (a.tenant_id, a.source_instance_id, a.installation_generation),
                    ).fetchall()
                }
                overlays = c.execute(
                    """SELECT head_generation_id,provider_repository_id,pull_number,head_commit_sha,
                    base_commit_sha
                    FROM retrieval.code_pull_overlays WHERE tenant_id=%s AND
                    source_instance_id=%s AND active""",
                    (a.tenant_id, a.source_instance_id),
                ).fetchall()
                for generation, repository, pull_number, head_sha, base_sha in overlays:
                    observed_base = observed_bases.get((repository, pull_number))
                    if fresh_heads.get((repository, pull_number)) != head_sha or (
                        observed_base is not None and observed_base != base_sha
                    ):
                        c.execute(
                            """UPDATE retrieval.code_pull_overlays SET active=false,retired_at=%s
                            WHERE tenant_id=%s AND head_generation_id=%s""",
                            (self.clock.now(), a.tenant_id, generation),
                        )
            # Fence in-flight/queued closed PR work too, preserving its receipts.
            with self.connect() as c:
                active = c.execute(
                    """SELECT acquisition_id,repository_id,pull_number
                    FROM retrieval.github_code_acquisitions
                    WHERE tenant_id=%s AND source_instance_id=%s AND pull_number>0
                      AND status IN ('acquiring','captured','enqueued')""",
                    (a.tenant_id, a.source_instance_id),
                ).fetchall()
                for acquisition_id, repository, pull_number in active:
                    if (repository, pull_number) not in open_pulls:
                        c.execute(
                            "UPDATE retrieval.github_code_acquisitions SET "
                            "status='superseded',updated_at=%s "
                            "WHERE tenant_id=%s AND acquisition_id=%s",
                            (self.clock.now(), a.tenant_id, acquisition_id),
                        )
        with self.connect() as c:
            next_job = c.execute(
                """SELECT acquisition_id FROM retrieval.github_code_acquisitions
                WHERE tenant_id=%s AND source_instance_id=%s AND installation_generation=%s
                  AND status='acquiring' AND next_eligible_at<=%s
                ORDER BY updated_at,acquisition_id LIMIT 1""",
                (a.tenant_id, a.source_instance_id, a.installation_generation, self.clock.now()),
            ).fetchone()
        acquired = 0
        if next_job:
            try:
                acquired = self.acquirer.tick(next_job[0], maximum_requests=maximum_requests)
            except GitHubCodeRevisionSuperseded:
                with self.connect() as c:
                    c.execute(
                        """UPDATE retrieval.github_code_acquisitions SET status='superseded',
                        next_eligible_at=%s,updated_at=%s WHERE tenant_id=%s AND
                    acquisition_id=%s""",
                        (
                            self.clock.now() + timedelta(minutes=5),
                            self.clock.now(),
                            a.tenant_id,
                            next_job[0],
                        ),
                    )
                return {"superseded": True}
            except GitHubAcquisitionUnavailable as error:
                with self.connect() as c:
                    c.execute(
                        """UPDATE retrieval.github_code_acquisitions SET next_eligible_at=%s,
                        failure_code=%s WHERE tenant_id=%s AND acquisition_id=%s""",
                        (
                            self.clock.now() + timedelta(seconds=error.retry_after_seconds),
                            type(error).__name__,
                            a.tenant_id,
                            next_job[0],
                        ),
                    )
                return {"deferred": True}
            except (GitHubAcquisitionError, PermissionError) as error:
                # Faults do not disappear into a retrying process. Exact typed
                # transient exceptions are handled by the runtime before this fence.
                with self.connect() as c:
                    c.execute(
                        "UPDATE retrieval.github_code_acquisitions SET "
                        "status='failed',failure_code=%s,updated_at=%s "
                        "WHERE tenant_id=%s AND acquisition_id=%s",
                        (type(error).__name__, self.clock.now(), a.tenant_id, next_job[0]),
                    )
                raise
        if self.acquirer.shutdown_requested():
            return {"stopping": True}
        with self.connect() as c:
            captured = c.execute(
                """SELECT acquisition_id FROM retrieval.github_code_acquisitions
                WHERE tenant_id=%s AND source_instance_id=%s AND installation_generation=%s
                  AND status='captured' ORDER BY created_at LIMIT 1""",
                (a.tenant_id, a.source_instance_id, a.installation_generation),
            ).fetchone()
        if captured and run_index:
            self.handoff(captured[0])
        with self.connect() as c:
            retries = c.execute(
                """SELECT job_id FROM retrieval.code_index_jobs
                WHERE tenant_id=%s AND source_instance_id=%s AND installation_generation=%s
                  AND state='FAILED' AND last_failure_code IN
                    ('RawObjectStoreUnavailable','OperationalError','InterfaceError')
                  AND updated_at + least(60,power(2,least(attempt_number,6))) * interval '1
                    second' <= %s
                ORDER BY updated_at LIMIT 1""",
                (a.tenant_id, a.source_instance_id, a.installation_generation, self.clock.now()),
            ).fetchall()
        for (job_id,) in retries:
            self.worker.retry(code.tenant_id, job_id, requested_by="managed-transport-recovery")
        if self.embedding_model is not None and run_index:
            self._upgrade_completed_snapshot(code)
        indexed = (
            self.worker.run_one(
                code.tenant_id,
                worker_id="managed-github-code",
                lease_until=self.clock.now() + timedelta(minutes=5),
            )
            if run_index
            else None
        )
        self._register_completed_overlays()
        return {
            "requests_completed": acquired,
            "index_state": None if indexed is None else indexed.state,
        }

    def handoff(self, acquisition_id: str) -> CodeIndexJob:
        root, capture, row = self.acquirer.materialize(acquisition_id, self.workspace)
        try:
            with self.connect() as c:
                head_before = c.execute(
                    """SELECT current_generation_id FROM retrieval.code_repository_heads
                    WHERE tenant_id=%s AND source_instance_id=%s AND provider_repository_id=%s""",
                    (row["tenant_id"], row["source_instance_id"], row["repository_id"]),
                ).fetchone()
            pull_context = None
            if row["pull_number"] and not row["pull_base"]:
                pull_context = self._pull_context_digest(row, capture.workspace_tree_digest)
            job = enqueue_github_code_snapshot_v1(
                root,
                capture,
                authority=self._code(),
                custody=self.custody,
                worker=self.worker,
                branch_role=(
                    "pull_request_base"
                    if row["pull_base"]
                    else "pull_request_head_overlay"
                    if row["pull_number"]
                    else "default"
                ),
                pull_context_digest=pull_context,
                # First-time and changed-head captures publish usable lexical graphs first.
                # Completed visible graphs are upgraded separately using the same custody.
                embedding_model_digest=None,
                embedding_dimensions=None,
            )
            if (
                job.state == "COMPLETE"
                and not row["pull_number"]
                and head_before is not None
                and head_before[0] != job.generation_id
            ):
                with self.connect() as c:
                    value = c.execute(
                        "SELECT generation_identity FROM retrieval.code_index_jobs "
                        "WHERE tenant_id=%s AND job_id=%s",
                        (row["tenant_id"], job.job_id),
                    ).fetchone()
                assert value is not None
                self.service.restore_default_generation(
                    CodeIndexGenerationIdentityV1.model_validate_json(json.dumps(value[0])),
                    authority=self._code(),
                    expected_current_generation_id=head_before[0],
                )
            self.acquirer.fault("after_index_enqueue")
            self.acquirer._authority()
            with self.connect() as c:
                c.execute(
                    """UPDATE retrieval.github_code_acquisitions
                    SET status='enqueued',index_job_id=%s,
                    metadata=metadata || %s,updated_at=%s,next_eligible_at=%s
                    WHERE tenant_id=%s AND acquisition_id=%s
                    AND status='captured'""",
                    (
                        job.job_id,
                        Jsonb(
                            {
                                "capture_digest": capture.upstream_custody_digest,
                                "workspace_tree_digest": capture.workspace_tree_digest,
                                "pull_context_digest": pull_context,
                            }
                        ),
                        self.clock.now(),
                        self.clock.now() + timedelta(minutes=5),
                        row["tenant_id"],
                        acquisition_id,
                    ),
                )
            return job
        finally:
            shutil.rmtree(root)

    def _upgrade_completed_snapshot(self, code: CodeIndexAuthorityV1) -> None:
        assert self.embedding_model is not None
        with self.connect() as c, c.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                """SELECT a.acquisition_id,a.metadata,j.*
                FROM retrieval.github_code_acquisitions a
                JOIN retrieval.code_index_jobs j ON j.tenant_id=a.tenant_id
                  AND j.job_id=a.index_job_id
                LEFT JOIN retrieval.code_repository_heads h ON h.tenant_id=j.tenant_id
                  AND h.current_generation_id=j.generation_id AND h.visible
                LEFT JOIN retrieval.code_pull_overlays o ON o.tenant_id=j.tenant_id
                  AND o.source_instance_id=j.source_instance_id
                  AND (o.head_generation_id=j.generation_id OR o.base_generation_id=j.generation_id)
                  AND o.active
                WHERE a.tenant_id=%s AND a.source_instance_id=%s
                  AND a.connector_installation_id=%s AND a.installation_generation=%s
                  AND (h.current_generation_id IS NOT NULL OR o.head_generation_id IS NOT NULL)
                  AND a.status='enqueued' AND j.state='COMPLETE'
                  AND j.generation_identity->>'embedding_model_digest' IS NULL
                ORDER BY a.created_at DESC LIMIT 1""",
                (
                    code.tenant_id,
                    code.source_instance_id,
                    code.connector_installation_id,
                    code.installation_generation,
                ),
            ).fetchone()
        if row is None:
            return
        identity = CodeIndexGenerationIdentityV1.model_validate_json(
            json.dumps(row["generation_identity"])
        )
        upgraded = identity.model_copy(
            update={
                "embedding_model_digest": self.embedding_model.model_digest,
                "embedding_dimensions": self.embedding_model.dimensions,
            }
        )
        root = self.snapshots.resolve(
            CodeIndexSnapshotV1(
                custody_key=row["custody_key"],
                custody_digest=row["custody_digest"],
                generation_id=row["generation_id"],
            )
        )
        snapshot = self.custody.capture(
            root,
            identity=upgraded,
            source_receipt=GitHubCodeSourceReceiptV1(
                installation_generation=identity.installation_generation,
                provider_repository_id=identity.provider_repository_id,
                repository_commit_sha=identity.repository_commit_sha,
                workspace_tree_digest=row["metadata"]["workspace_tree_digest"],
                upstream_custody_digest=row["metadata"]["capture_digest"],
            ),
        )
        job = self.worker.enqueue(upgraded, snapshot=snapshot)
        if job.state == "SUPERSEDED" and identity.branch_role == "default":
            job = self.worker.retry(
                code.tenant_id,
                job.job_id,
                requested_by="managed-verified-head-revert",
                verified_lexical_head=row["generation_id"],
            )
        self.acquirer._authority()
        with self.connect() as c:
            c.execute(
                """UPDATE retrieval.github_code_acquisitions SET index_job_id=%s,updated_at=%s
                WHERE tenant_id=%s AND acquisition_id=%s AND index_job_id=%s""",
                (
                    job.job_id,
                    self.clock.now(),
                    code.tenant_id,
                    row["acquisition_id"],
                    row["job_id"],
                ),
            )

    @staticmethod
    def _pull_context_digest(row: dict[str, Any], workspace_digest: str) -> str:
        metadata = row["metadata"]
        return hashlib.sha256(
            json.dumps(
                {
                    "pull_number": row["pull_number"],
                    "pull_id": metadata["pull_id"],
                    "base_sha": metadata["base_sha"],
                    "head_sha": metadata["commit_sha"],
                    "changed_paths": sorted(metadata["changed_paths"]),
                    "workspace_tree_digest": workspace_digest,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()

    def _base_generation(
        self,
        code: CodeIndexAuthorityV1,
        repository: int,
        commit: str,
    ) -> tuple[str, str] | None:
        with self.connect() as c:
            return c.execute(
                """SELECT g.generation_id,g.repository_commit_sha
                   FROM retrieval.code_index_generations g
                   WHERE g.tenant_id=%s AND g.source_instance_id=%s
                     AND g.connector_installation_id=%s AND g.installation_generation=%s
                     AND g.provider_repository_id=%s AND g.repository_commit_sha=%s
                     AND ((g.status='ready' AND g.identity->>'branch_role'='pull_request_base')
                       OR (g.status='current' AND g.identity->>'branch_role'='default' AND EXISTS (
                         SELECT 1 FROM retrieval.code_repository_heads h
                         WHERE h.tenant_id=g.tenant_id AND h.current_generation_id=g.generation_id
                           AND h.source_instance_id=g.source_instance_id
                           AND h.provider_repository_id=g.provider_repository_id
                           AND h.connector_installation_id=g.connector_installation_id
                           AND h.installation_generation=g.installation_generation AND h.visible)))
                   ORDER BY (g.status='current') DESC,
                     (g.identity->>'embedding_model_digest' IS NOT NULL) DESC,g.created_at DESC
                   LIMIT 1""",
                (
                    code.tenant_id,
                    code.source_instance_id,
                    code.connector_installation_id,
                    code.installation_generation,
                    repository,
                    commit,
                ),
            ).fetchone()

    def _register_completed_overlays(self) -> None:
        code = self._code()
        if not code.active:
            return
        with self.connect() as c, c.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(
                """SELECT a.*,j.generation_id,j.generation_identity
                FROM retrieval.github_code_acquisitions a
                JOIN retrieval.code_index_jobs j ON j.tenant_id=a.tenant_id AND
                    j.job_id=a.index_job_id
                WHERE a.tenant_id=%s AND a.source_instance_id=%s AND a.installation_generation=%s
                  AND a.pull_number>0 AND NOT a.pull_base
                  AND a.status='enqueued' AND j.state='COMPLETE'
                  """,
                (code.tenant_id, code.source_instance_id, code.installation_generation),
            ).fetchall()
        for row in rows:
            metadata = row["metadata"]
            context = row["generation_identity"].get("pull_context_digest")
            if context is not None and context != self._pull_context_digest(
                row, metadata["workspace_tree_digest"]
            ):
                continue  # A new base/path relationship needs its own exact head graph.

            base = self._base_generation(code, row["repository_id"], metadata["base_sha"])
            if (
                base is None
                or base[1] != metadata["base_sha"]
                or metadata["base_sha"] == metadata["commit_sha"]
            ):
                continue
            try:
                evidence = PostgresGitHubPullEvidenceResolverV1(self.connect).resolve(
                    authority=trusted_github_authority_v1(self.acquirer._authority()),
                    repository_id=row["repository_id"],
                    pull_number=row["pull_number"],
                    provider_pull_request_id=metadata["pull_id"],
                )
            except GitHubPullOverlayCompositionError:
                continue  # Canonical grounding/authorization is independently scheduled.
            with self.connect() as c:
                if not all(
                    result is not None and result[0]
                    for result in [
                        c.execute(
                            "SELECT evidence.current_native_source_authority_valid(%s,%s)",
                            (code.tenant_id, e),
                        ).fetchone()
                        for e in evidence
                    ]
                ):
                    continue
            digest = hashlib.sha256(
                json.dumps(metadata, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
            self.registry.register(
                GitHubPullCodeOverlayV1(
                    tenant_id=code.tenant_id,
                    source_instance_id=str(code.source_instance_id),
                    connector_installation_id=code.connector_installation_id,
                    installation_generation=code.installation_generation,
                    provider_repository_id=row["repository_id"],
                    pull_number=row["pull_number"],
                    provider_pull_request_id=metadata["pull_id"],
                    evidence_ids=evidence,
                    base_commit_sha=base[1],
                    base_generation_id=base[0],
                    head_commit_sha=metadata["commit_sha"],
                    head_generation_id=row["generation_id"],
                    relationship_digest=digest,
                    capture_digest=metadata["capture_digest"],
                    changed_paths=tuple(sorted(metadata["changed_paths"])),
                ),
                authority=self._code(),
            )
