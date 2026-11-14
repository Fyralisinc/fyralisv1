"""Managed lexical code/PR scheduling over durable native acquisition and index jobs."""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.app.code_index import AuthorityReader, CodeIndexJob, CodeIndexWorker
from fyralis.app.github_code_acquisition import (
    DurableGitHubCodeAcquirer,
    GitHubCodeRevisionSuperseded,
)
from fyralis.app.github_code_custody import GitHubCodeSnapshotCustodyV1, S3CodeSnapshotResolverV1
from fyralis.app.github_code_ingestion import enqueue_github_code_snapshot_v1
from fyralis.app.github_installation_authority import trusted_github_authority_v1
from fyralis.app.github_overlay_registry import GitHubPullOverlayRegistryV1
from fyralis.app.github_pull_overlay import GitHubPullCodeOverlayV1
from fyralis.app.github_pull_overlay_composition import (
    GitHubPullOverlayCompositionError,
    PostgresGitHubPullEvidenceResolverV1,
)
from fyralis.code_index import CodeIndexAuthorityV1, CodeIndexServiceV1
from fyralis.connectors import S3CodeObjectStore
from fyralis.connectors.github.errors import GitHubAcquisitionError, GitHubAcquisitionUnavailable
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
    ) -> None:
        self.connect = connect
        self.acquirer = acquirer
        self.authority_reader = authority_reader
        self.workspace = workspace
        self.clock = clock
        workspace.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.service = CodeIndexServiceV1(connect, clock=clock)
        self.registry = GitHubPullOverlayRegistryV1(connect, clock=clock)
        a = acquirer.configuration.authority
        self.worker = CodeIndexWorker(
            connect,
            self.service,
            snapshot_resolver=S3CodeSnapshotResolverV1(code_objects, cache_root=workspace),
            authority_reader=authority_reader,
            source_instance_id=str(a.source_instance_id),
            shutdown_requested=acquirer.shutdown_requested,
            clock=clock,
        )
        self.custody = GitHubCodeSnapshotCustodyV1(
            code_objects, authority_reader=lambda: self._code()
        )

    def _code(self) -> CodeIndexAuthorityV1:
        a = self.acquirer.current_authority()
        return self.authority_reader(a.tenant_id, str(a.source_instance_id))

    def tick(self, *, maximum_requests: int = 10) -> dict[str, Any]:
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
                        self.acquirer.schedule(
                            repository,
                            pull_number=pull["number"],
                            expected_head_sha=pull["head_sha"],
                        )
            self.registry.reconcile(code, open_pulls=tuple(sorted(open_pulls)))
            fresh_heads = {
                (repository, pull["number"]): pull["head_sha"]
                for repository, row in current.items()
                for pull in row["metadata"]["open_pulls"]
            }
            with self.connect() as c:
                overlays = c.execute(
                    """SELECT head_generation_id,provider_repository_id,pull_number,head_commit_sha
                    FROM retrieval.code_pull_overlays WHERE tenant_id=%s AND
                    source_instance_id=%s AND active""",
                    (a.tenant_id, a.source_instance_id),
                ).fetchall()
                for generation, repository, pull_number, head_sha in overlays:
                    if fresh_heads.get((repository, pull_number)) != head_sha:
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
        if captured:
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
        indexed = self.worker.run_one(
            code.tenant_id,
            worker_id="managed-github-code",
            lease_until=self.clock.now() + timedelta(minutes=5),
        )
        self._register_completed_overlays()
        return {
            "requests_completed": acquired,
            "index_state": None if indexed is None else indexed.state,
        }

    def handoff(self, acquisition_id: str) -> CodeIndexJob:
        root, capture, row = self.acquirer.materialize(acquisition_id, self.workspace)
        try:
            job = enqueue_github_code_snapshot_v1(
                root,
                capture,
                authority=self._code(),
                custody=self.custody,
                worker=self.worker,
                branch_role="pull_request_head_overlay" if row["pull_number"] else "default",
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

    def _register_completed_overlays(self) -> None:
        code = self._code()
        if not code.active:
            return
        with self.connect() as c, c.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(
                """SELECT a.*,j.generation_id FROM retrieval.github_code_acquisitions a
                JOIN retrieval.code_index_jobs j ON j.tenant_id=a.tenant_id AND
                    j.job_id=a.index_job_id
                WHERE a.tenant_id=%s AND a.source_instance_id=%s AND a.installation_generation=%s
                  AND a.pull_number>0 AND a.status='enqueued' AND j.state='COMPLETE'
                  AND NOT EXISTS (SELECT 1 FROM retrieval.code_pull_overlays o
                     WHERE o.tenant_id=a.tenant_id AND o.head_generation_id=j.generation_id)""",
                (code.tenant_id, code.source_instance_id, code.installation_generation),
            ).fetchall()
        for row in rows:
            metadata = row["metadata"]
            with self.connect() as c:
                base = c.execute(
                    """SELECT h.current_generation_id,g.repository_commit_sha
                    FROM retrieval.code_repository_heads h JOIN retrieval.code_index_generations g
                      ON g.tenant_id=h.tenant_id AND g.generation_id=h.current_generation_id
                    WHERE h.tenant_id=%s AND h.source_instance_id=%s AND h.provider_repository_id=%s
                      AND h.installation_generation=%s AND h.visible""",
                    (
                        code.tenant_id,
                        code.source_instance_id,
                        row["repository_id"],
                        code.installation_generation,
                    ),
                ).fetchone()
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
