"""Durable authority registration for exact GitHub pull-request code overlays."""

import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection

from fyralis.app.github_pull_overlay import GitHubPullCodeOverlayV1
from fyralis.code_index import CodeIndexAuthorityV1, CodeIndexGenerationIdentityV1
from fyralis.foundation import Clock, SystemClock

ConnectionFactory = Callable[[], Connection[Any]]


class GitHubPullOverlayRegistryV1:
    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def register(
        self, overlay: GitHubPullCodeOverlayV1, *, authority: CodeIndexAuthorityV1
    ) -> GitHubPullCodeOverlayV1:
        overlay = GitHubPullCodeOverlayV1.model_validate(
            overlay.model_dump(mode="python"), strict=True
        )
        authority = CodeIndexAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if (
            not authority.active
            or authority.tenant_id != overlay.tenant_id
            or authority.source_instance_id != overlay.source_instance_id
            or authority.connector_installation_id != overlay.connector_installation_id
            or authority.installation_generation != overlay.installation_generation
            or overlay.provider_repository_id not in authority.allowed_repository_ids
        ):
            raise PermissionError("GitHub pull overlay registration is outside current authority")
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (
                    f"fyralis-code-overlay-v1:{overlay.tenant_id}:{overlay.source_instance_id}:"
                    f"{overlay.provider_repository_id}:{overlay.pull_number}",
                ),
            )
            existing = connection.execute(
                """SELECT head_commit_sha, base_generation_id, evidence_ids, changed_paths,
                          relationship_digest, capture_digest, source_instance_id,
                          connector_installation_id, installation_generation,
                          provider_repository_id,pull_number,provider_pull_request_id,
                          base_commit_sha,active
                   FROM retrieval.code_pull_overlays
                   WHERE tenant_id=%s AND head_generation_id=%s""",
                (str(overlay.tenant_id), overlay.head_generation_id),
            ).fetchone()
            if existing is not None:
                immutable = (
                    overlay.source_instance_id,
                    overlay.connector_installation_id,
                    overlay.installation_generation,
                    overlay.provider_repository_id,
                    overlay.pull_number,
                    overlay.provider_pull_request_id,
                    overlay.base_commit_sha,
                )
                if (
                    existing[0] != overlay.head_commit_sha
                    or existing[3] != list(overlay.changed_paths)
                    or tuple(existing[6:13]) != immutable
                ):
                    raise ValueError("same overlay generation has conflicting registration")
                # A fresh caller witness may renew canonical bindings or reopen the same
                # immutable code graph, but current base/head authority is rechecked below.
            base = connection.execute(
                """SELECT generation_id FROM retrieval.code_index_generations generation
                   WHERE tenant_id=%s AND source_instance_id=%s
                     AND connector_installation_id=%s AND installation_generation=%s
                     AND provider_repository_id=%s AND generation_id=%s
                     AND repository_commit_sha=%s AND (
                       (status='ready' AND identity->>'branch_role'='pull_request_base') OR
                       (status='current' AND identity->>'branch_role'='default' AND EXISTS (
                         SELECT 1 FROM retrieval.code_repository_heads head
                         WHERE head.tenant_id=generation.tenant_id
                           AND head.source_instance_id=generation.source_instance_id
                           AND head.connector_installation_id=generation.connector_installation_id
                           AND head.installation_generation=generation.installation_generation
                           AND head.provider_repository_id=generation.provider_repository_id
                           AND head.current_generation_id=generation.generation_id
                           AND head.visible)))""",
                (
                    str(overlay.tenant_id),
                    overlay.source_instance_id,
                    overlay.connector_installation_id,
                    overlay.installation_generation,
                    overlay.provider_repository_id,
                    overlay.base_generation_id,
                    overlay.base_commit_sha,
                ),
            ).fetchone()
            head = connection.execute(
                """SELECT generation_id FROM retrieval.code_index_generations
                   WHERE tenant_id=%s AND source_instance_id=%s
                     AND connector_installation_id=%s AND installation_generation=%s
                     AND provider_repository_id=%s AND generation_id=%s
                     AND repository_commit_sha=%s AND status='ready'
                     AND identity->>'branch_role'='pull_request_head_overlay'""",
                (
                    str(overlay.tenant_id),
                    overlay.source_instance_id,
                    overlay.connector_installation_id,
                    overlay.installation_generation,
                    overlay.provider_repository_id,
                    overlay.head_generation_id,
                    overlay.head_commit_sha,
                ),
            ).fetchone()
            paths = tuple(
                row[0]
                for row in connection.execute(
                    """SELECT path FROM retrieval.code_generation_files
                   WHERE tenant_id=%s AND generation_id=%s ORDER BY path""",
                    (str(overlay.tenant_id), overlay.head_generation_id),
                ).fetchall()
            )
            if base is None or head is None or not set(paths).issubset(overlay.changed_paths):
                raise PermissionError("GitHub pull overlay graphs do not match registration")
            now = self._clock.now()
            connection.execute(
                """UPDATE retrieval.code_pull_overlays SET active=false, retired_at=%s
                   WHERE tenant_id=%s AND source_instance_id=%s AND provider_repository_id=%s
                     AND pull_number=%s AND active""",
                (
                    now,
                    str(overlay.tenant_id),
                    overlay.source_instance_id,
                    overlay.provider_repository_id,
                    overlay.pull_number,
                ),
            )
            connection.execute(
                """INSERT INTO retrieval.code_pull_overlays (
                   tenant_id, source_instance_id, connector_installation_id,
                   installation_generation, provider_repository_id, pull_number,
                   provider_pull_request_id, base_generation_id, base_commit_sha,
                   head_generation_id, head_commit_sha, evidence_ids, changed_paths,
                   relationship_digest, capture_digest, active, created_at, retired_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,%s,NULL)
                   ON CONFLICT (tenant_id,head_generation_id) DO UPDATE SET
                     base_generation_id=EXCLUDED.base_generation_id,
                     evidence_ids=EXCLUDED.evidence_ids,
                     relationship_digest=EXCLUDED.relationship_digest,
                     capture_digest=EXCLUDED.capture_digest,active=true,retired_at=NULL""",
                (
                    str(overlay.tenant_id),
                    overlay.source_instance_id,
                    overlay.connector_installation_id,
                    overlay.installation_generation,
                    overlay.provider_repository_id,
                    overlay.pull_number,
                    overlay.provider_pull_request_id,
                    overlay.base_generation_id,
                    overlay.base_commit_sha,
                    overlay.head_generation_id,
                    overlay.head_commit_sha,
                    list(overlay.evidence_ids),
                    list(overlay.changed_paths),
                    overlay.relationship_digest,
                    overlay.capture_digest,
                    now,
                ),
            )
        return overlay

    def active_overlays(
        self, authority: CodeIndexAuthorityV1
    ) -> tuple[GitHubPullCodeOverlayV1, ...]:
        """Read only overlays that still match the exact current code authority."""

        authority = CodeIndexAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if not authority.active:
            return ()
        with self._connect() as connection, connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            rows = connection.execute(
                """SELECT tenant_id, source_instance_id, connector_installation_id,
                          installation_generation, provider_repository_id, pull_number,
                          provider_pull_request_id, evidence_ids, base_commit_sha,
                          base_generation_id, head_commit_sha, head_generation_id,
                          relationship_digest, capture_digest, changed_paths
                   FROM retrieval.code_pull_overlays
                   WHERE tenant_id=%s AND source_instance_id=%s
                     AND connector_installation_id=%s AND installation_generation=%s
                     AND provider_repository_id=ANY(%s::bigint[]) AND active
                   ORDER BY provider_repository_id, pull_number""",
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                ),
            ).fetchall()
        return tuple(
            GitHubPullCodeOverlayV1(
                tenant_id=row[0],
                source_instance_id=row[1],
                connector_installation_id=row[2],
                installation_generation=row[3],
                provider_repository_id=row[4],
                pull_number=row[5],
                provider_pull_request_id=row[6],
                evidence_ids=tuple(row[7]),
                base_commit_sha=row[8],
                base_generation_id=row[9],
                head_commit_sha=row[10],
                head_generation_id=row[11],
                relationship_digest=row[12],
                capture_digest=row[13],
                changed_paths=tuple(row[14]),
            )
            for row in rows
        )

    def active_pull_base_identities(
        self,
        authority: CodeIndexAuthorityV1,
    ) -> tuple[CodeIndexGenerationIdentityV1, ...]:
        """Metadata witnesses for the selector; body reads independently recheck registration."""
        authority = CodeIndexAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if not authority.active:
            return ()
        with self._connect() as c:
            rows = c.execute(
                """SELECT DISTINCT g.generation_id,g.identity
                   FROM retrieval.code_index_generations g
                   JOIN retrieval.code_pull_overlays o ON o.tenant_id=g.tenant_id
                     AND o.base_generation_id=g.generation_id
                     AND o.source_instance_id=g.source_instance_id
                     AND o.connector_installation_id=g.connector_installation_id
                     AND o.installation_generation=g.installation_generation
                     AND o.provider_repository_id=g.provider_repository_id
                     AND o.base_commit_sha=g.repository_commit_sha AND o.active
                   WHERE g.tenant_id=%s AND g.source_instance_id=%s
                     AND g.connector_installation_id=%s AND g.installation_generation=%s
                     AND g.provider_repository_id=ANY(%s::bigint[]) AND g.status='ready'
                     AND g.identity->>'branch_role'='pull_request_base'
                   ORDER BY g.generation_id""",
                (
                    authority.tenant_id,
                    authority.source_instance_id,
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                ),
            ).fetchall()
        return tuple(
            CodeIndexGenerationIdentityV1.model_validate_json(json.dumps(r[1])) for r in rows
        )

    def reconcile(
        self,
        authority: CodeIndexAuthorityV1,
        *,
        open_pulls: tuple[tuple[int, int], ...],
    ) -> int:
        authority = CodeIndexAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if open_pulls != tuple(sorted(set(open_pulls))) or any(
            type(repository) is not int or repository < 1 or type(pull) is not int or pull < 1
            for repository, pull in open_pulls
        ):
            raise ValueError("open GitHub pull inventory must be unique, sorted and positive")
        allowed_open = {pair for pair in open_pulls if pair[0] in authority.allowed_repository_ids}
        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            rows = connection.execute(
                """SELECT head_generation_id, connector_installation_id,
                          installation_generation, provider_repository_id, pull_number
                   FROM retrieval.code_pull_overlays
                   WHERE tenant_id=%s AND source_instance_id=%s AND active
                   FOR UPDATE""",
                (str(authority.tenant_id), str(authority.source_instance_id)),
            ).fetchall()
            retire = [
                str(row[0])
                for row in rows
                if not authority.active
                or str(row[1]) != authority.connector_installation_id
                or int(row[2]) != authority.installation_generation
                or (int(row[3]), int(row[4])) not in allowed_open
            ]
            if retire:
                connection.execute(
                    """UPDATE retrieval.code_pull_overlays
                       SET active=false, retired_at=%s
                       WHERE tenant_id=%s AND head_generation_id=ANY(%s::text[]) AND active""",
                    (now, str(authority.tenant_id), retire),
                )
        return len(retire)
