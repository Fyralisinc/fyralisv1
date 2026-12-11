"""Durable bounded GitHub Git-object acquisition; no canonical or model writer."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import tempfile
import time
import unicodedata
import uuid
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import timedelta
from pathlib import Path, PurePosixPath
from typing import Any, Protocol
from urllib.parse import quote

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.app.github_code_custody import github_workspace_tree_digest_v1
from fyralis.connectors import (
    GitHubAcquisitionConfigurationV1 as _GitHubAcquisitionConfigurationV1,
)
from fyralis.connectors import (
    GitHubAcquisitionConflict,
    GitHubAcquisitionError,
    GitHubCapabilityV1,
    GitHubInstallationAuthorityV1,
    GitHubNativeCodeSnapshotV1,
    GitHubRuntimeCredentialV1,
    RawCaptureCommandV3,
    RawObjectStore,
    raw_object_key_v3,
)
from fyralis.connectors import (
    GitHubReadOnlyClientV1 as _GitHubReadOnlyClientV1,
)
from fyralis.connectors import (
    assert_current_github_authority as _assert_current_authority,
)
from fyralis.connectors import (
    github_acquisition_object as _object,
)
from fyralis.connectors import (
    github_acquisition_positive_integer as _positive_integer,
)
from fyralis.connectors import (
    github_acquisition_text as _text,
)
from fyralis.connectors import (
    parse_closed_github_json as _closed_json,
)
from fyralis.foundation import Clock

COVERAGE_POLICY = "github-code-coverage-v1:regular-file-metadata;content-at-most-1000000-bytes"
COVERAGE_POLICY_DIGEST = hashlib.sha256(COVERAGE_POLICY.encode()).hexdigest()


def _sha(value: object) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[a-f0-9]{40}", value) is None:
        raise GitHubAcquisitionError("GitHub code SHA is malformed")
    return value


def _path(value: object) -> str:
    path = _text(value, "code path")
    parts = PurePosixPath(path).parts
    if (
        not parts
        or PurePosixPath(path).is_absolute()
        or "/".join(parts) != path
        or any(p in {".", "..", ".git"} for p in parts)
        or "\\" in path
        or "\x00" in path
        or unicodedata.normalize("NFC", path) != path
    ):
        raise GitHubAcquisitionError("GitHub code path is unsafe")
    return path


class GitHubCodeRevisionSuperseded(GitHubAcquisitionConflict):
    """The provider positively identified a closed or changed PR revision."""


class CodeRawObjects(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


class DurableGitHubCodeAcquirer:
    """One committed request per step; PostgreSQL locks fence competing/crashed owners.

    Exact bytes are sealed under deterministic V3 keys before cursor commit. A crash
    in that interval reuses the sealed object without repeating the provider read.
    No filesystem checkpoint is authoritative. Every tick is a new bounded HTTP budget.
    """

    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        configuration: _GitHubAcquisitionConfigurationV1,
        credential: Callable[[], GitHubRuntimeCredentialV1],
        current_authority: Callable[[], GitHubInstallationAuthorityV1],
        objects: CodeRawObjects,
        clock: Clock,
        opener: Any | None = None,
        fault: Callable[[str], None] | None = None,
        shutdown_requested: Callable[[], bool] | None = None,
    ) -> None:
        self.connect = connect
        self.configuration = configuration
        self.credential = credential
        self.current_authority = current_authority
        self.objects = objects
        self.clock = clock
        self.opener = opener
        self.fault = fault or (lambda _stage: None)
        self.shutdown_requested = shutdown_requested or (lambda: False)

    def _authority(self) -> GitHubInstallationAuthorityV1:
        authority = self.current_authority()
        _assert_current_authority(self.configuration.authority, lambda: authority)
        if (
            not authority.enabled
            or GitHubCapabilityV1.CONTENTS not in authority.enabled_capabilities
        ):
            raise PermissionError("managed code contents authority is inactive")
        return authority

    @staticmethod
    def _task(
        c: Connection[Any],
        row: dict[str, Any],
        kind: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
        request_id: str | None = None,
    ) -> None:
        key = request_id or kind + ":" + path + ":" + json.dumps(query or {}, sort_keys=True)
        c.execute(
            """INSERT INTO retrieval.github_code_requests
               (tenant_id,acquisition_id,request_id,kind,path,query,context)
               VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (
                row["tenant_id"],
                row["acquisition_id"],
                key,
                kind,
                path,
                Jsonb(query or {}),
                Jsonb(context or {}),
            ),
        )

    def schedule(
        self,
        repository_id: int,
        *,
        pull_number: int = 0,
        expected_head_sha: str | None = None,
        pull_base: bool = False,
        expected_base_sha: str | None = None,
    ) -> str:
        a = self._authority()
        if repository_id not in a.allowed_repository_ids or pull_number < 0:
            raise PermissionError("code schedule is outside selected repositories")
        if pull_number and GitHubCapabilityV1.PULL_REQUESTS not in a.enabled_capabilities:
            raise PermissionError("PR contents require approved pull-request access")
        if expected_head_sha is not None:
            _sha(expected_head_sha)
        if pull_base:
            if not pull_number or expected_head_sha is None or expected_base_sha is None:
                raise ValueError("PR base requires an exact observed pull head and base")
            _sha(expected_base_sha)
        elif expected_base_sha is not None:
            raise ValueError("expected base belongs only to a PR base capture")
        now = self.clock.now()
        with self.connect() as c, c.cursor(row_factory=dict_row) as cur:
            # Serialize scheduling and handoff per source/repository, without an expiring
            # process-local lock or a second lease protocol.
            c.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (
                    f"github-code:{a.tenant_id}:{a.source_instance_id}:{repository_id}:"
                    f"{pull_number}:{pull_base}",
                ),
            )
            self._authority()  # A predecessor waiting for this lock cannot retire a successor.
            active = cur.execute(
                """SELECT * FROM retrieval.github_code_acquisitions
                   WHERE tenant_id=%s AND source_instance_id=%s AND repository_id=%s
                     AND pull_number=%s AND connector_installation_id=%s
                     AND installation_generation=%s AND pull_base=%s
                   ORDER BY created_at DESC,
                     CASE status WHEN 'acquiring' THEN 0 WHEN 'captured' THEN 0
                       WHEN 'failed' THEN 1 WHEN 'enqueued' THEN 2 ELSE 3 END,
                     acquisition_id DESC LIMIT 1""",
                (
                    a.tenant_id,
                    a.source_instance_id,
                    repository_id,
                    pull_number,
                    a.connector_installation_id,
                    a.installation_generation,
                    pull_base,
                ),
            ).fetchone()
            head_changed = bool(
                active
                and pull_number
                and expected_head_sha is not None
                and (
                    active["metadata"].get("expected_head_sha") != expected_head_sha
                    or active["metadata"].get("expected_base_sha") != expected_base_sha
                )
            )
            if (
                active
                and active["installation_generation"] == a.installation_generation
                and not head_changed
            ):
                if active["status"] in {"acquiring", "captured", "failed"}:
                    return str(active["acquisition_id"])
                if active["next_eligible_at"] > now:
                    return str(active["acquisition_id"])
                if active["index_job_id"]:
                    state = c.execute(
                        "SELECT state,generation_identity->>'embedding_model_digest' "
                        "FROM retrieval.code_index_jobs WHERE tenant_id=%s AND "
                        "job_id=%s",
                        (a.tenant_id, active["index_job_id"]),
                    ).fetchone()
                    if state is None or state[0] != "COMPLETE":
                        if (
                            pull_base
                            or state is None
                            or state[0] not in {"QUEUED", "RUNNING"}
                            or state[1] is None
                        ):
                            return str(active["acquisition_id"])
                        # A vector upgrade must not stop branch/open-PR discovery while its
                        # exact completed lexical snapshot remains available.
                        visible = c.execute(
                            """SELECT 1 FROM retrieval.code_repository_heads h
                            JOIN retrieval.code_index_generations g ON g.tenant_id=h.tenant_id
                              AND g.generation_id=h.current_generation_id
                            WHERE h.tenant_id=%s AND h.source_instance_id=%s
                              AND h.connector_installation_id=%s AND h.installation_generation=%s
                              AND h.provider_repository_id=%s AND h.visible
                              AND g.repository_commit_sha=%s""",
                            (
                                a.tenant_id,
                                a.source_instance_id,
                                a.connector_installation_id,
                                a.installation_generation,
                                repository_id,
                                active["metadata"].get("commit_sha"),
                            ),
                        ).fetchone()
                        if pull_number:
                            visible = c.execute(
                                """SELECT 1 FROM retrieval.code_pull_overlays o
                                   JOIN retrieval.code_index_generations g
                                     ON g.tenant_id=o.tenant_id
                                     AND g.generation_id=o.head_generation_id
                                   WHERE o.tenant_id=%s AND o.source_instance_id=%s
                                     AND o.connector_installation_id=%s
                                     AND o.installation_generation=%s
                                     AND o.provider_repository_id=%s AND o.pull_number=%s
                                     AND o.head_commit_sha=%s AND o.base_commit_sha=%s
                                     AND o.active AND g.status='ready'""",
                                (
                                    a.tenant_id,
                                    a.source_instance_id,
                                    a.connector_installation_id,
                                    a.installation_generation,
                                    repository_id,
                                    pull_number,
                                    active["metadata"].get("commit_sha"),
                                    active["metadata"].get("base_sha"),
                                ),
                            ).fetchone()
                        if visible is None:
                            return str(active["acquisition_id"])
            c.execute(
                """UPDATE retrieval.github_code_acquisitions SET status='superseded',updated_at=%s
                   WHERE tenant_id=%s AND source_instance_id=%s AND repository_id=%s AND
                   pull_number=%s AND pull_base=%s AND connector_installation_id=%s
                     AND installation_generation=%s
                     AND status IN ('acquiring','captured','enqueued')""",
                (
                    now,
                    a.tenant_id,
                    a.source_instance_id,
                    repository_id,
                    pull_number,
                    pull_base,
                    a.connector_installation_id,
                    a.installation_generation,
                ),
            )
            acquisition_id = uuid.uuid4().hex
            metadata = {
                "expected_head_sha": expected_head_sha,
                "expected_base_sha": expected_base_sha,
                "coverage_policy_digest": COVERAGE_POLICY_DIGEST,
            }
            cur.execute(
                """INSERT INTO retrieval.github_code_acquisitions
                   (tenant_id,acquisition_id,source_instance_id,connector_installation_id,
                    installation_generation,repository_id,pull_number,pull_base,status,metadata,
                    created_at,updated_at,next_eligible_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'acquiring',%s,%s,%s,%s) RETURNING *""",
                (
                    a.tenant_id,
                    acquisition_id,
                    a.source_instance_id,
                    a.connector_installation_id,
                    a.installation_generation,
                    repository_id,
                    pull_number,
                    pull_base,
                    Jsonb(metadata),
                    now,
                    now,
                    now,
                ),
            )
            row = cur.fetchone()
            assert row is not None
            self._task(c, row, "repository", f"/repositories/{repository_id}")
            return acquisition_id

    def tick(self, acquisition_id: str, *, maximum_requests: int = 10) -> int:
        if not 1 <= maximum_requests <= min(1000, self.configuration.max_requests):
            raise ValueError("code tick request budget exceeds approved ceiling")
        self._authority()
        client = _GitHubReadOnlyClientV1(
            replace(self.configuration, max_requests=maximum_requests),
            self.credential(),
            sleep=time.sleep,
            opener=self.opener,
        )
        done = 0
        # Limit processed tasks too: cached custody cannot turn a tick into an unbounded loop.
        while done < maximum_requests and not self.shutdown_requested():
            if not self._step(acquisition_id, client):
                break
            done += 1
        return done

    def _step(self, acquisition_id: str, client: _GitHubReadOnlyClientV1) -> bool:
        a = self._authority()
        with self.connect() as c, c.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                """SELECT * FROM retrieval.github_code_acquisitions WHERE tenant_id=%s
                   AND acquisition_id=%s FOR UPDATE SKIP LOCKED""",
                (a.tenant_id, acquisition_id),
            ).fetchone()
            if (
                row is None
                or row["status"] != "acquiring"
                or row["next_eligible_at"] > self.clock.now()
            ):
                return False
            if (
                row["source_instance_id"] != a.source_instance_id
                or row["connector_installation_id"] != a.connector_installation_id
                or row["installation_generation"] != a.installation_generation
                or row["repository_id"] not in a.allowed_repository_ids
            ):
                raise PermissionError("code acquisition predecessor is fenced")
            task = cur.execute(
                """SELECT * FROM retrieval.github_code_requests
                   WHERE tenant_id=%s AND acquisition_id=%s AND completed_at IS NULL
                   ORDER BY CASE kind WHEN 'repository' THEN 0 WHEN 'branch' THEN 1 WHEN
                   'pull' THEN 1
                     WHEN 'open_pulls' THEN 2 WHEN 'pull_files' THEN 2 WHEN 'tree' THEN 3 WHEN
                    'blob' THEN 4 ELSE 5
                   END, request_id
                   LIMIT 1""",
                (a.tenant_id, acquisition_id),
            ).fetchone()
            if task is None:
                reused_job = row["metadata"].get("reuse_index_job_id")
                if reused_job is not None:
                    # Fresh repository/branch/open-PR responses are custodied, but the exact
                    # current snapshot already has a complete index. Do not reacquire bodies.
                    c.execute(
                        """UPDATE retrieval.github_code_acquisitions SET status='enqueued',
                        index_job_id=%s,updated_at=%s,next_eligible_at=%s
                        WHERE tenant_id=%s AND acquisition_id=%s""",
                        (
                            reused_job,
                            self.clock.now(),
                            self.clock.now() + timedelta(minutes=5),
                            a.tenant_id,
                            acquisition_id,
                        ),
                    )
                    return False
                count = c.execute(
                    "SELECT count(*) FILTER (WHERE exclusion_reason IS NULL),count(*),"
                    "coalesce(sum(byte_size),0) FROM retrieval.github_code_files "
                    "WHERE tenant_id=%s AND "
                    "acquisition_id=%s",
                    (a.tenant_id, acquisition_id),
                ).fetchone()
                assert count is not None
                if not count[0]:
                    raise GitHubAcquisitionError(
                        "GitHub code coverage has no files within the content ceiling"
                    )
                c.execute(
                    "UPDATE retrieval.github_code_acquisitions "
                    "SET status='captured',updated_at=%s, "
                    "metadata=metadata || %s "
                    "WHERE tenant_id=%s AND acquisition_id=%s",
                    (
                        self.clock.now(),
                        Jsonb(
                            {
                                "coverage": {
                                    "policy_digest": row["metadata"].get("coverage_policy_digest"),
                                    "inventory_files": count[1],
                                    "inventory_bytes": int(count[2]),
                                    "acquired_files": count[0],
                                    "excluded_files": count[1] - count[0],
                                    "content_complete_for_repository": (
                                        not row["pull_number"] or row["pull_base"]
                                    )
                                    and count[0] == count[1],
                                }
                            }
                        ),
                        a.tenant_id,
                        acquisition_id,
                    ),
                )
                return False
            identity = hashlib.sha256(
                f"{acquisition_id}:{task['request_id']}".encode()
            ).hexdigest()[:32]
            command = RawCaptureCommandV3(
                tenant_id=a.tenant_id,
                source_instance_id=a.source_instance_id,
                connector_installation_id=a.connector_installation_id,
                installation_generation=a.installation_generation,
                capture_id=identity,
                captured_at=row["created_at"],
                ingress_kind="code",
                resource_kind="github.code",
                resource_id=str(row["repository_id"]),
                stream_name="github-code",
            )
            key = raw_object_key_v3(command)
            try:
                raw = self.objects.read(key)
                value = raw if task["kind"] == "blob" else _closed_json(raw)
            except KeyError:
                reused = self._reuse_base_git_object(c, row, task)
                if reused is None:
                    raw, value = client.get(
                        task["path"], task["query"], raw_blob=task["kind"] == "blob"
                    )
                else:
                    raw = reused
                    value = raw if task["kind"] == "blob" else _closed_json(raw)
                digest = hashlib.sha256(raw).hexdigest()
                receipt = self.objects.put_if_absent(key, raw, digest)
                if receipt.object_key != key or receipt.content_digest != digest:
                    raise GitHubAcquisitionConflict("code raw custody receipt changed") from None
            self.fault("after_raw_custody")
            self._authority()
            metadata = dict(row["metadata"])
            self._consume(c, row, task, value, metadata)
            self._authority()
            c.execute(
                """UPDATE retrieval.github_code_requests SET object_key=%s,content_digest=%s,
                   completed_at=%s WHERE tenant_id=%s AND acquisition_id=%s AND request_id=%s""",
                (
                    key,
                    hashlib.sha256(raw).hexdigest(),
                    self.clock.now(),
                    a.tenant_id,
                    acquisition_id,
                    task["request_id"],
                ),
            )
            c.execute(
                "UPDATE retrieval.github_code_acquisitions SET "
                "metadata=%s,updated_at=%s,failure_code=NULL WHERE "
                "tenant_id=%s AND acquisition_id=%s",
                (Jsonb(metadata), self.clock.now(), a.tenant_id, acquisition_id),
            )
            self.fault("before_checkpoint_commit")
        return True

    def _reuse_base_git_object(
        self,
        c: Connection[Any],
        row: dict[str, Any],
        task: dict[str, Any],
    ) -> bytes | None:
        # Only immutable Git objects under the same current installation authority.
        # Mutable repository/pull/commit witnesses still require fresh provider reads.
        if not row["pull_base"] or task["kind"] not in {"tree", "blob"}:
            return None
        prior = c.execute(
            """SELECT r.object_key,r.content_digest FROM retrieval.github_code_requests r
               JOIN retrieval.github_code_acquisitions a USING(tenant_id,acquisition_id)
               WHERE a.tenant_id=%s AND a.source_instance_id=%s
                 AND a.connector_installation_id=%s AND a.installation_generation=%s
                 AND a.repository_id=%s AND r.path=%s AND r.kind=%s
                 AND r.completed_at IS NOT NULL ORDER BY r.completed_at DESC LIMIT 1""",
            (
                row["tenant_id"],
                row["source_instance_id"],
                row["connector_installation_id"],
                row["installation_generation"],
                row["repository_id"],
                task["path"],
                task["kind"],
            ),
        ).fetchone()
        if prior is None:
            return None
        try:
            raw = self.objects.read(prior[0])
        except KeyError:
            return None
        if hashlib.sha256(raw).hexdigest() != prior[1]:
            raise GitHubAcquisitionConflict("reused Git object custody digest changed")
        return raw  # _consume independently verifies the exact Git SHA and blob size.

    def _consume(
        self,
        c: Connection[Any],
        row: dict[str, Any],
        task: dict[str, Any],
        value: object,
        metadata: dict[str, Any],
    ) -> None:
        prefix = f"/repositories/{row['repository_id']}"
        kind = task["kind"]
        if kind == "blob":
            if not isinstance(value, bytes):
                raise GitHubAcquisitionError("GitHub blob response bytes are missing")
            self._blob_response(value, task["context"]["sha"], task["context"]["size"])
            return
        obj: Any = (
            _object(value, "code response") if kind not in {"pull_files", "open_pulls"} else None
        )
        if kind == "repository":
            owner = _object(obj.get("owner"), "repository owner")
            a = self.configuration.authority
            if (
                obj.get("id") != row["repository_id"]
                or owner.get("id") != a.provider_account_id
                or str(owner.get("type")).lower() != a.provider_account_type.value
            ):
                raise GitHubAcquisitionConflict("code repository identity changed")
            if row["pull_number"]:
                self._task(c, row, "pull", f"{prefix}/pulls/{row['pull_number']}")
            else:
                branch = _text(obj.get("default_branch"), "default branch")
                metadata["branch"] = branch
                self._task(c, row, "branch", f"{prefix}/branches/{quote(branch, safe='')}")
                if GitHubCapabilityV1.PULL_REQUESTS in a.enabled_capabilities:
                    metadata["open_pulls"] = []
                    self._task(
                        c,
                        row,
                        "open_pulls",
                        f"{prefix}/pulls",
                        query={"state": "open", "per_page": 100, "page": 1},
                    )
        elif kind == "branch":
            if task["context"].get("pull_commit"):
                if obj.get("sha") != metadata["commit_sha"]:
                    raise GitHubAcquisitionConflict("code pull commit identity changed")
                commit = obj
            else:
                if obj.get("name") != metadata["branch"]:
                    raise GitHubAcquisitionConflict("code branch changed identity")
                commit = _object(obj.get("commit"), "branch commit")
            metadata["commit_sha"] = _sha(commit.get("sha"))
            metadata["tree_sha"] = _sha(
                _object(_object(commit.get("commit"), "commit").get("tree"), "tree").get("sha")
            )
            reused = None
            if not row["pull_number"]:
                reused = c.execute(
                    """SELECT job.job_id,prior.metadata
                    FROM retrieval.github_code_acquisitions prior
                    JOIN retrieval.code_index_jobs job ON job.tenant_id=prior.tenant_id
                      AND job.source_instance_id=prior.source_instance_id
                      AND job.connector_installation_id=prior.connector_installation_id
                      AND job.installation_generation=prior.installation_generation
                      AND job.provider_repository_id=prior.repository_id
                      AND job.repository_commit_sha=prior.metadata->>'commit_sha'
                      AND job.branch_role='default' AND job.state='COMPLETE'
                    JOIN retrieval.code_repository_heads head ON head.tenant_id=job.tenant_id
                      AND head.current_generation_id=job.generation_id AND head.visible
                    WHERE prior.tenant_id=%s AND prior.source_instance_id=%s
                      AND prior.connector_installation_id=%s AND prior.installation_generation=%s
                      AND prior.repository_id=%s AND prior.pull_number=0
                      AND prior.acquisition_id<>%s
                      AND prior.metadata->>'commit_sha'=%s AND prior.metadata->>'tree_sha'=%s
                      AND prior.metadata->>'coverage_policy_digest'=%s
                    ORDER BY prior.created_at DESC LIMIT 1""",
                    (
                        row["tenant_id"],
                        row["source_instance_id"],
                        row["connector_installation_id"],
                        row["installation_generation"],
                        row["repository_id"],
                        row["acquisition_id"],
                        metadata["commit_sha"],
                        metadata["tree_sha"],
                        metadata.get("coverage_policy_digest"),
                    ),
                ).fetchone()
            if reused is not None:
                metadata["reuse_index_job_id"] = reused[0]
                for name in ("coverage", "capture_digest", "workspace_tree_digest"):
                    if name in reused[1]:
                        metadata[name] = reused[1][name]
            else:
                self._task(
                    c,
                    row,
                    "tree",
                    f"{prefix}/git/trees/{metadata['tree_sha']}",
                    context={"directory": ""},
                )
        elif kind in {"pull", "verify_pull"}:
            if obj.get("number") != row["pull_number"]:
                raise GitHubAcquisitionConflict("code pull identity changed")
            if obj.get("state") == "closed":
                raise GitHubCodeRevisionSuperseded("code pull is no longer open")
            if obj.get("state") != "open":
                raise GitHubAcquisitionError("code pull state is malformed")
            head = _object(obj.get("head"), "pull head")
            base = _object(obj.get("base"), "pull base")
            if _object(base.get("repo"), "pull base repository").get("id") != row["repository_id"]:
                raise GitHubAcquisitionConflict("pull base repository changed identity")
            head_sha, base_sha = _sha(head.get("sha")), _sha(base.get("sha"))
            if kind == "verify_pull":
                if (
                    head_sha != metadata.get("pull_head_sha", metadata["commit_sha"])
                    or base_sha != metadata["base_sha"]
                ):
                    raise GitHubCodeRevisionSuperseded("pull changed during exact code capture")
            else:
                if metadata.get("expected_head_sha") not in {None, head_sha}:
                    raise GitHubCodeRevisionSuperseded("scheduled pull head was superseded")
                if row["pull_base"] and metadata["expected_base_sha"] != base_sha:
                    raise GitHubCodeRevisionSuperseded("scheduled pull base was superseded")
                if (
                    _object(head.get("repo"), "pull head repository").get("id")
                    != row["repository_id"]
                ):
                    raise PermissionError(
                        "fork code requires separately approved repository authority"
                    )
                changed_count = obj.get("changed_files")
                if type(changed_count) is not int or not 0 <= changed_count <= 3000:
                    raise GitHubAcquisitionError("pull changed-file count exceeds supported bounds")
                metadata.update(
                    commit_sha=base_sha if row["pull_base"] else head_sha,
                    pull_head_sha=head_sha,
                    base_sha=base_sha,
                    pull_id=_positive_integer(obj.get("id"), "pull ID"),
                    changed_paths=[],
                    changed_files_seen=[],
                    changed_file_count=changed_count,
                )
                if not row["pull_base"]:
                    prior = c.execute(
                        """SELECT j.job_id,a.metadata FROM retrieval.github_code_acquisitions a
                           JOIN retrieval.code_index_jobs j ON j.tenant_id=a.tenant_id
                             AND j.source_instance_id=a.source_instance_id
                             AND j.connector_installation_id=a.connector_installation_id
                             AND j.installation_generation=a.installation_generation
                             AND j.provider_repository_id=a.repository_id AND j.state='COMPLETE'
                             AND j.branch_role='pull_request_head_overlay'
                             AND j.repository_commit_sha=a.metadata->>'commit_sha'
                             AND j.generation_identity->>'pull_context_digest'
                                 =a.metadata->>'pull_context_digest'
                           WHERE a.tenant_id=%s AND a.source_instance_id=%s
                             AND a.connector_installation_id=%s AND a.installation_generation=%s
                             AND a.repository_id=%s AND a.pull_number=%s AND NOT a.pull_base
                             AND a.acquisition_id<>%s AND a.metadata->>'commit_sha'=%s
                             AND a.metadata->>'base_sha'=%s AND a.metadata->>'pull_id'=%s
                             AND a.metadata->>'changed_file_count'=%s
                             AND a.metadata->>'coverage_policy_digest'=%s
                           ORDER BY (j.generation_identity->>'embedding_model_digest' IS NOT NULL)
                             DESC,a.created_at DESC LIMIT 1""",
                        (
                            row["tenant_id"],
                            row["source_instance_id"],
                            row["connector_installation_id"],
                            row["installation_generation"],
                            row["repository_id"],
                            row["pull_number"],
                            row["acquisition_id"],
                            head_sha,
                            base_sha,
                            str(metadata["pull_id"]),
                            str(changed_count),
                            metadata.get("coverage_policy_digest"),
                        ),
                    ).fetchone()
                    if prior is not None:
                        metadata["reuse_index_job_id"] = prior[0]
                        for name in (
                            "coverage",
                            "capture_digest",
                            "workspace_tree_digest",
                            "tree_sha",
                            "changed_paths",
                            "changed_files_seen",
                            "pull_context_digest",
                        ):
                            metadata[name] = prior[1][name]
                        return
                # GitHub's commit endpoint supplies the exact tree of the pinned PR head.
                self._task(
                    c,
                    row,
                    "branch",
                    f"{prefix}/commits/{metadata['commit_sha']}",
                    context={"pull_commit": True},
                )
                if not row["pull_base"]:
                    self._task(
                        c,
                        row,
                        "pull_files",
                        f"{prefix}/pulls/{row['pull_number']}/files",
                        query={"per_page": 100, "page": 1},
                    )
        elif kind == "open_pulls":
            if not isinstance(value, list):
                raise GitHubAcquisitionError("open pull inventory is malformed")
            for item in value:
                pull = _object(item, "open pull")
                number = pull.get("number")
                if type(number) is not int or number < 1 or pull.get("state") != "open":
                    raise GitHubAcquisitionError("open pull inventory identity is malformed")
                metadata["open_pulls"].append(
                    {
                        "number": number,
                        "head_sha": _sha(_object(pull.get("head"), "head").get("sha")),
                    }
                )
            numbers = [p["number"] for p in metadata["open_pulls"]]
            if len(numbers) != len(set(numbers)) or len(numbers) > self.configuration.max_resources:
                raise GitHubAcquisitionError("open pull inventory exceeds bounds or repeats")
            if len(value) == 100:
                if task["query"]["page"] >= self.configuration.max_pages:
                    raise GitHubAcquisitionError("open pull inventory page bound exceeded")
                self._task(
                    c,
                    row,
                    "open_pulls",
                    task["path"],
                    query={"state": "open", "per_page": 100, "page": task["query"]["page"] + 1},
                )
            else:
                metadata["complete_open_inventory"] = True
        elif kind == "pull_files":
            if not isinstance(value, list):
                raise GitHubAcquisitionError("pull changed-file page is malformed")
            seen = metadata["changed_files_seen"]
            paths = set(metadata["changed_paths"])
            for item in value:
                item = _object(item, "changed file")
                name = _path(item.get("filename"))
                if name in seen:
                    raise GitHubAcquisitionConflict("pull changed-file page repeated a file")
                seen.append(name)
                paths.add(name)
                if item.get("status") == "renamed":
                    paths.add(_path(item.get("previous_filename")))
            metadata["changed_paths"] = sorted(paths)
            if len(paths) > 3000 or len(seen) > metadata["changed_file_count"]:
                raise GitHubAcquisitionError("pull changed-file inventory exceeds exact bounds")
            if len(seen) < metadata["changed_file_count"]:
                if len(value) != 100 or task["query"]["page"] >= 30:
                    raise GitHubAcquisitionConflict("pull changed-file inventory is incomplete")
                self._task(
                    c,
                    row,
                    "pull_files",
                    task["path"],
                    query={"per_page": 100, "page": task["query"]["page"] + 1},
                )
        elif kind == "tree":
            sha = task["path"].rsplit("/", 1)[1]
            if (
                obj.get("sha") != sha
                or obj.get("truncated") is not False
                or not isinstance(obj.get("tree"), list)
            ):
                raise GitHubAcquisitionError("code subtree is inconsistent or truncated")
            directory = task["context"]["directory"]
            for item in obj["tree"]:
                item = _object(item, "tree entry")
                name = _path(item.get("path"))
                if "/" in name:
                    raise GitHubAcquisitionError("nonrecursive tree returned nested path")
                path = f"{directory}/{name}" if directory else name
                if (
                    row["pull_number"]
                    and not row["pull_base"]
                    and not any(
                        p == path or p.startswith(path + "/") for p in metadata["changed_paths"]
                    )
                ):
                    continue
                sha = _sha(item.get("sha"))
                if item.get("type") == "tree" and item.get("mode") == "040000":
                    self._task(
                        c,
                        row,
                        "tree",
                        f"{prefix}/git/trees/{sha}",
                        context={"directory": path},
                        request_id="tree:" + path,
                    )
                elif item.get("type") == "blob" and item.get("mode") in {"100644", "100755"}:
                    size = item.get("size")
                    if type(size) is not int or size < 0:
                        raise GitHubAcquisitionError("code file size is malformed")
                    exclusion = "file_too_large" if size > 1000000 else None
                    if (
                        exclusion
                        and metadata.get("coverage_policy_digest") != COVERAGE_POLICY_DIGEST
                    ):
                        raise GitHubAcquisitionError(
                            "legacy code capture requires explicit coverage-policy retry"
                        )
                    c.execute(
                        "INSERT INTO retrieval.github_code_files "
                        "(tenant_id,acquisition_id,path,blob_sha,byte_size,exclusion_reason) "
                        "VALUES (%s,%s,%s,%s,%s,%s)",
                        (row["tenant_id"], row["acquisition_id"], path, sha, size, exclusion),
                    )
                    if exclusion is None:
                        self._task(
                            c,
                            row,
                            "blob",
                            f"{prefix}/git/blobs/{sha}",
                            context={"sha": sha, "size": size},
                        )
                else:
                    raise GitHubAcquisitionError("code symlink/submodule mode is unsupported")
            counts = c.execute(
                "SELECT count(*),coalesce(sum(byte_size),0) FROM retrieval.github_code_files "
                "WHERE tenant_id=%s AND acquisition_id=%s",
                (row["tenant_id"], row["acquisition_id"]),
            ).fetchone()
            tasks = c.execute(
                "SELECT count(*) FROM retrieval.github_code_requests WHERE tenant_id=%s AND "
                "acquisition_id=%s",
                (row["tenant_id"], row["acquisition_id"]),
            ).fetchone()
            assert counts is not None and tasks is not None
            if (
                counts[0] > 100000
                or counts[1] > 2000000000
                or tasks[0] > self.configuration.max_resources
            ):
                raise GitHubAcquisitionError("code inventory exceeds approved bounds")
            if row["pull_number"]:
                self._task(c, row, "verify_pull", f"{prefix}/pulls/{row['pull_number']}")

    @staticmethod
    def _blob_response(raw: bytes, sha: str, size: int) -> bytes:
        # New GETs use raw media. Preserve decoding of already sealed JSON/base64
        # responses so representation changes never require a second provider read.
        if len(raw) == size and hashlib.sha1(f"blob {size}\0".encode() + raw).hexdigest() == sha:
            return raw
        return DurableGitHubCodeAcquirer._blob(_object(_closed_json(raw), "blob"), sha, size)

    @staticmethod
    def _blob(obj: Mapping[str, Any], sha: str, size: int) -> bytes:
        if obj.get("sha") != sha or obj.get("size") != size or obj.get("encoding") != "base64":
            raise GitHubAcquisitionConflict("code blob metadata changed")
        try:
            content = base64.b64decode("".join(obj["content"].split()), validate=True)
        except (KeyError, ValueError, TypeError, AttributeError) as error:
            raise GitHubAcquisitionError("code blob encoding is malformed") from error
        if (
            len(content) != size
            or hashlib.sha1(f"blob {size}\0".encode() + content).hexdigest() != sha
        ):
            raise GitHubAcquisitionConflict("code blob bytes do not match Git SHA")
        return content

    def retry_failed(self, acquisition_id: str, *, requested_by: str) -> str:
        if not requested_by.strip():
            raise ValueError("code retry requires an operator identity")
        a = self._authority()
        with self.connect() as c, c.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                """SELECT * FROM retrieval.github_code_acquisitions
                WHERE tenant_id=%s AND acquisition_id=%s FOR UPDATE""",
                (a.tenant_id, acquisition_id),
            ).fetchone()
            if (
                row is None
                or row["source_instance_id"] != a.source_instance_id
                or row["installation_generation"] != a.installation_generation
            ):
                raise PermissionError("code retry authority is fenced")
            if row["status"] != "failed":
                raise ValueError("only a failed code acquisition can be explicitly retried")
            metadata = dict(row["metadata"])
            metadata["retry"] = {"requested_by": requested_by, "at": self.clock.now().isoformat()}
            c.execute(
                """UPDATE retrieval.github_code_acquisitions SET status='superseded',
                metadata=%s,next_eligible_at=%s,updated_at=%s
                WHERE tenant_id=%s AND acquisition_id=%s""",
                (Jsonb(metadata), self.clock.now(), self.clock.now(), a.tenant_id, acquisition_id),
            )
        return self.schedule(
            row["repository_id"],
            pull_number=row["pull_number"],
            expected_head_sha=metadata.get("expected_head_sha"),
            pull_base=row["pull_base"],
            expected_base_sha=metadata.get("expected_base_sha"),
        )

    def materialize(
        self, acquisition_id: str, parent: Path
    ) -> tuple[Path, GitHubNativeCodeSnapshotV1, dict[str, Any]]:
        a = self._authority()
        with self.connect() as c, c.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                "SELECT * FROM retrieval.github_code_acquisitions WHERE tenant_id=%s AND "
                "acquisition_id=%s",
                (a.tenant_id, acquisition_id),
            ).fetchone()
            if (
                row is None
                or row["status"] not in {"captured", "enqueued"}
                or row["installation_generation"] != a.installation_generation
                or row["source_instance_id"] != a.source_instance_id
                or row["connector_installation_id"] != a.connector_installation_id
                or row["repository_id"] not in a.allowed_repository_ids
            ):
                raise PermissionError("code snapshot is incomplete or fenced")
            files = cur.execute(
                """SELECT f.*,r.object_key,r.content_digest FROM retrieval.github_code_files f
                JOIN retrieval.github_code_requests r ON r.tenant_id=f.tenant_id AND
                   r.acquisition_id=f.acquisition_id
                  AND r.kind='blob' AND r.context->>'sha'=f.blob_sha
                WHERE f.tenant_id=%s AND f.acquisition_id=%s ORDER BY f.path""",
                (a.tenant_id, acquisition_id),
            ).fetchall()
            refs = cur.execute(
                "SELECT request_id,object_key,content_digest FROM "
                "retrieval.github_code_requests WHERE tenant_id=%s AND acquisition_id=%s "
                "ORDER BY request_id",
                (a.tenant_id, acquisition_id),
            ).fetchall()
            inventory = cur.execute(
                "SELECT path,blob_sha,byte_size,exclusion_reason FROM retrieval.github_code_files "
                "WHERE tenant_id=%s AND acquisition_id=%s ORDER BY path",
                (a.tenant_id, acquisition_id),
            ).fetchall()
        root = Path(tempfile.mkdtemp(prefix="snapshot-", dir=parent))
        try:
            for file in files:
                raw = self.objects.read(file["object_key"])
                if hashlib.sha256(raw).hexdigest() != file["content_digest"]:
                    raise GitHubAcquisitionConflict("code raw object digest changed")
                content = self._blob_response(raw, file["blob_sha"], file["byte_size"])
                target = root / _path(file["path"])
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                target.write_bytes(content)
                target.chmod(0o600)
            coverage = row["metadata"].get("coverage_policy_digest")
            manifest = json.dumps(
                {
                    "schema_version": "github-code-coverage-manifest-v1",
                    "policy_digest": coverage,
                    "repository_id": row["repository_id"],
                    "commit_sha": row["metadata"]["commit_sha"],
                    "tree_sha": row["metadata"]["tree_sha"],
                    "pull_number": row["pull_number"],
                    "inventory_scope": "changed_paths" if row["pull_number"] else "repository",
                    "files": inventory,
                    "responses": refs,
                }
                if coverage
                else refs,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
            digest = hashlib.sha256(manifest).hexdigest()
            if coverage:
                command = RawCaptureCommandV3(
                    tenant_id=a.tenant_id,
                    source_instance_id=a.source_instance_id,
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=a.installation_generation,
                    capture_id=hashlib.sha256(f"{acquisition_id}:coverage".encode()).hexdigest()[
                        :32
                    ],
                    captured_at=row["created_at"],
                    ingress_kind="code",
                    resource_kind="github.code.coverage",
                    resource_id=str(row["repository_id"]),
                    stream_name="github-code",
                )
                key = raw_object_key_v3(command)
                receipt = self.objects.put_if_absent(key, manifest, digest)
                if receipt.object_key != key or receipt.content_digest != digest:
                    raise GitHubAcquisitionConflict("code coverage custody receipt changed")
                self._authority()
                with self.connect() as c:
                    c.execute(
                        "UPDATE retrieval.github_code_acquisitions SET metadata=metadata || %s "
                        "WHERE tenant_id=%s AND acquisition_id=%s",
                        (
                            Jsonb(
                                {"coverage_manifest_key": key, "coverage_manifest_digest": digest}
                            ),
                            a.tenant_id,
                            acquisition_id,
                        ),
                    )
            self._authority()
            return (
                root,
                GitHubNativeCodeSnapshotV1(
                    str(a.tenant_id),
                    str(a.source_instance_id),
                    a.connector_installation_id,
                    row["repository_id"],
                    a.installation_generation,
                    row["metadata"]["commit_sha"],
                    row["metadata"]["tree_sha"],
                    len(files),
                    sum(f["byte_size"] for f in files),
                    digest,
                    github_workspace_tree_digest_v1(root),
                ),
                row,
            )
        except BaseException:
            shutil.rmtree(root)
            raise
