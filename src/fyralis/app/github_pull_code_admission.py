"""Disabled local admission gate for exact GitHub pull-file code retrieval."""

import fcntl
import hashlib
import json
import os
import stat
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import Field, model_validator

from fyralis.app.github_pull_file_query import (
    GitHubPullFileCodeQueryResultV1,
    GitHubPullFileCodeReaderV1,
    query_github_pull_file_code_v1,
)
from fyralis.app.github_repository_composition import GitHubRepositoryCompositionReceiptV1
from fyralis.code_index import CodeIndexAuthorityV1
from fyralis.connectors import (
    GitHubInstallationAuthorityV1,
    GitHubPullCodeContextCustodyReceiptV1,
    TrialFileCustody,
)
from fyralis.foundation import Contract, PrincipalContext, SourceInstanceId, TenantId
from fyralis.ingestion import TrustedGitHubAuthorityV1

if TYPE_CHECKING:
    from psycopg import Connection

PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
AdmissionId = Annotated[str, Field(pattern=r"^gpca_v1_[a-f0-9]{64}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024)]

_ADMISSION_ID_DOMAIN_V1 = b"fyralis-github-pull-code-admission-v1\x00"
_MAX_DECISION_BYTES_V1 = 1_000_000
ConnectionFactory = Callable[[], "Connection[Any]"]


class GitHubPullCodeAdmissionConflict(RuntimeError):
    pass


class GitHubPullCodeAdmissionIdentityV1(Contract):
    schema_version: Literal["github-pull-code-admission-identity-v1"] = (
        "github-pull-code-admission-identity-v1"
    )
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    repository_id: PositiveInteger
    pull_number: PositiveInteger
    provider_pull_request_id: PositiveInteger
    relationship_digest: Sha256Hex
    capture_digest: Sha256Hex
    custody_receipt_digest: Sha256Hex
    composition_receipt_digest: Sha256Hex
    code_generation_id: GenerationId
    repository_commit_sha: CommitSha
    retrieval_authority: Literal["github_pr_file_generation_exact"] = (
        "github_pr_file_generation_exact"
    )


class GitHubPullCodeAdmissionDecisionV1(Contract):
    schema_version: Literal["github-pull-code-admission-decision-v1"] = (
        "github-pull-code-admission-decision-v1"
    )
    admission_id: AdmissionId
    decision_generation: PositiveInteger
    active: bool
    identity: GitHubPullCodeAdmissionIdentityV1

    @model_validator(mode="after")
    def admission_id_matches_identity(self) -> "GitHubPullCodeAdmissionDecisionV1":
        if self.admission_id != derive_github_pull_code_admission_id_v1(self.identity):
            raise ValueError("GitHub pull code admission ID does not match identity")
        return self


def canonical_github_pull_code_admission_identity_bytes_v1(
    identity: GitHubPullCodeAdmissionIdentityV1,
) -> bytes:
    identity = _validated_identity(identity)
    return _canonical_bytes(identity)


def derive_github_pull_code_admission_id_v1(
    identity: GitHubPullCodeAdmissionIdentityV1,
) -> str:
    return (
        "gpca_v1_"
        + hashlib.sha256(
            _ADMISSION_ID_DOMAIN_V1
            + canonical_github_pull_code_admission_identity_bytes_v1(identity)
        ).hexdigest()
    )


def github_pull_code_admission_identity_v1(
    receipt: GitHubPullCodeContextCustodyReceiptV1,
    composition: GitHubRepositoryCompositionReceiptV1,
) -> GitHubPullCodeAdmissionIdentityV1:
    receipt = _validated_custody_receipt(receipt)
    composition = _validated_composition(composition)
    if (
        receipt.tenant_id != composition.tenant_id
        or receipt.source_instance_id != composition.source_instance_id
        or receipt.connector_installation_id != composition.connector_installation_id
        or receipt.installation_generation != composition.installation_generation
        or receipt.repository_id != composition.provider_repository_id
        or composition.link_authority != "repository_scope_only"
    ):
        raise PermissionError("GitHub pull code admission composition is not aligned with custody")
    return GitHubPullCodeAdmissionIdentityV1(
        tenant_id=receipt.tenant_id,
        source_instance_id=receipt.source_instance_id,
        connector_installation_id=receipt.connector_installation_id,
        installation_generation=receipt.installation_generation,
        repository_id=receipt.repository_id,
        pull_number=receipt.pull_number,
        provider_pull_request_id=receipt.provider_pull_request_id,
        relationship_digest=receipt.relationship_digest,
        capture_digest=receipt.capture_digest,
        custody_receipt_digest=hashlib.sha256(_canonical_bytes(receipt)).hexdigest(),
        composition_receipt_digest=hashlib.sha256(_canonical_bytes(composition)).hexdigest(),
        code_generation_id=composition.code_generation_id,
        repository_commit_sha=composition.repository_commit_sha,
    )


class LocalGitHubPullCodeAdmissionStoreV1:
    """Private single-host decision store; not a production authorization service."""

    def __init__(self, root: Path) -> None:
        absolute_root = root.absolute()
        if root.is_symlink() or absolute_root.parent.resolve() != absolute_root.parent:
            raise GitHubPullCodeAdmissionConflict("admission root cannot be a symbolic link")
        if not root.exists():
            root.mkdir(parents=True, mode=0o700)
        self._root = root.resolve()
        if self._root != absolute_root:
            raise GitHubPullCodeAdmissionConflict("admission root cannot be a symbolic link")
        metadata = self._root.stat()
        if not self._root.is_dir() or metadata.st_uid != os.geteuid():
            raise GitHubPullCodeAdmissionConflict("admission root must be caller-owned")
        if stat.S_IMODE(metadata.st_mode) != 0o700:
            raise GitHubPullCodeAdmissionConflict("admission root must have mode 0700")

    def read(
        self, identity: GitHubPullCodeAdmissionIdentityV1
    ) -> GitHubPullCodeAdmissionDecisionV1:
        identity = _validated_identity(identity)
        admission_id = derive_github_pull_code_admission_id_v1(identity)
        return self._read_decision(admission_id, expected_identity=identity)

    def decide(
        self,
        identity: GitHubPullCodeAdmissionIdentityV1,
        *,
        active: bool,
        expected_decision_generation: int,
    ) -> GitHubPullCodeAdmissionDecisionV1:
        identity = _validated_identity(identity)
        if type(active) is not bool:
            raise TypeError("GitHub pull code admission active state must be a boolean")
        if type(expected_decision_generation) is not int or expected_decision_generation < 0:
            raise ValueError("expected admission decision generation must be non-negative")
        admission_id = derive_github_pull_code_admission_id_v1(identity)
        lock_path = self._root / f"{admission_id}.lock"
        with lock_path.open("a+b") as lock:
            lock_path.chmod(0o600)
            fcntl.flock(lock, fcntl.LOCK_EX)
            decision_path = self._decision_path(admission_id)
            current = (
                self._read_decision(admission_id, expected_identity=identity)
                if decision_path.exists()
                else None
            )
            current_generation = 0 if current is None else current.decision_generation
            if expected_decision_generation != current_generation:
                raise GitHubPullCodeAdmissionConflict(
                    "admission decision generation does not match current state"
                )
            if current is not None and current.active is active:
                return current
            decision = GitHubPullCodeAdmissionDecisionV1(
                admission_id=admission_id,
                decision_generation=current_generation + 1,
                active=active,
                identity=identity,
            )
            self._atomic_write(decision_path, _canonical_bytes(decision) + b"\n")
            return decision

    def _decision_path(self, admission_id: str) -> Path:
        return self._root / f"{admission_id}.json"

    def _read_decision(
        self,
        admission_id: str,
        *,
        expected_identity: GitHubPullCodeAdmissionIdentityV1,
    ) -> GitHubPullCodeAdmissionDecisionV1:
        path = self._decision_path(admission_id)
        try:
            metadata = path.lstat()
        except FileNotFoundError as error:
            raise GitHubPullCodeAdmissionConflict("admission decision is missing") from error
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o600
        ):
            raise GitHubPullCodeAdmissionConflict(
                "admission decision must be caller-owned with mode 0600"
            )
        if metadata.st_size > _MAX_DECISION_BYTES_V1:
            raise GitHubPullCodeAdmissionConflict("admission decision exceeds its size bound")
        raw = path.read_bytes()
        try:
            decision = GitHubPullCodeAdmissionDecisionV1.model_validate_json(raw, strict=True)
        except ValueError as error:
            raise GitHubPullCodeAdmissionConflict("admission decision is malformed") from error
        if raw != _canonical_bytes(decision) + b"\n":
            raise GitHubPullCodeAdmissionConflict("admission decision is not canonical")
        if decision.admission_id != admission_id or decision.identity != expected_identity:
            raise GitHubPullCodeAdmissionConflict("admission decision identity does not match")
        return decision

    def _atomic_write(self, path: Path, content: bytes) -> None:
        descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=self._root)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
            directory = os.open(self._root, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


class PostgresGitHubPullCodeAdmissionStoreV1:
    """Transactional append-only admission history; not a production activation."""

    def __init__(self, connect: ConnectionFactory) -> None:
        if not callable(connect):
            raise TypeError("GitHub pull code admission connection factory must be callable")
        self._connect = connect

    def read(
        self, identity: GitHubPullCodeAdmissionIdentityV1
    ) -> GitHubPullCodeAdmissionDecisionV1:
        identity = _validated_identity(identity)
        admission_id = derive_github_pull_code_admission_id_v1(identity)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT decision_generation, active, decision_json, decision_digest
                FROM connector_runtime.github_pull_code_admission_decisions
                WHERE tenant_id = %s AND admission_id = %s
                ORDER BY decision_generation
                """,
                (str(identity.tenant_id), admission_id),
            ).fetchall()
        history = _postgres_history(rows, expected_identity=identity)
        if not history:
            raise GitHubPullCodeAdmissionConflict("admission decision is missing")
        return history[-1]

    def history(
        self, identity: GitHubPullCodeAdmissionIdentityV1
    ) -> tuple[GitHubPullCodeAdmissionDecisionV1, ...]:
        identity = _validated_identity(identity)
        admission_id = derive_github_pull_code_admission_id_v1(identity)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT decision_generation, active, decision_json, decision_digest
                FROM connector_runtime.github_pull_code_admission_decisions
                WHERE tenant_id = %s AND admission_id = %s
                ORDER BY decision_generation
                """,
                (str(identity.tenant_id), admission_id),
            ).fetchall()
        return _postgres_history(rows, expected_identity=identity)

    def decide(
        self,
        identity: GitHubPullCodeAdmissionIdentityV1,
        *,
        active: bool,
        expected_decision_generation: int,
    ) -> GitHubPullCodeAdmissionDecisionV1:
        identity = _validated_identity(identity)
        if type(active) is not bool:
            raise TypeError("GitHub pull code admission active state must be a boolean")
        if type(expected_decision_generation) is not int or expected_decision_generation < 0:
            raise ValueError("expected admission decision generation must be non-negative")
        admission_id = derive_github_pull_code_admission_id_v1(identity)
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"{identity.tenant_id}:{admission_id}",),
            )
            rows = connection.execute(
                """
                SELECT decision_generation, active, decision_json, decision_digest
                FROM connector_runtime.github_pull_code_admission_decisions
                WHERE tenant_id = %s AND admission_id = %s
                ORDER BY decision_generation
                """,
                (str(identity.tenant_id), admission_id),
            ).fetchall()
            history = _postgres_history(rows, expected_identity=identity)
            current = None if not history else history[-1]
            current_generation = 0 if current is None else current.decision_generation
            if current_generation != expected_decision_generation:
                raise GitHubPullCodeAdmissionConflict(
                    "admission decision generation does not match current state"
                )
            if current is not None and current.active is active:
                return current
            decision = GitHubPullCodeAdmissionDecisionV1(
                admission_id=admission_id,
                decision_generation=current_generation + 1,
                active=active,
                identity=identity,
            )
            raw = _canonical_bytes(decision)
            connection.execute(
                """
                INSERT INTO connector_runtime.github_pull_code_admission_decisions (
                    tenant_id, admission_id, decision_generation, active,
                    decision_json, decision_digest
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    str(identity.tenant_id),
                    admission_id,
                    decision.decision_generation,
                    decision.active,
                    raw,
                    hashlib.sha256(raw).hexdigest(),
                ),
            )
        return decision


def _postgres_history(
    rows: list[tuple[object, ...]],
    *,
    expected_identity: GitHubPullCodeAdmissionIdentityV1,
) -> tuple[GitHubPullCodeAdmissionDecisionV1, ...]:
    decisions = tuple(_postgres_decision(row, expected_identity=expected_identity) for row in rows)
    if any(
        decision.decision_generation != expected_generation
        for expected_generation, decision in enumerate(decisions, start=1)
    ):
        raise GitHubPullCodeAdmissionConflict(
            "admission decision database generation sequence is invalid"
        )
    return decisions


def _postgres_decision(
    row: tuple[object, ...],
    *,
    expected_identity: GitHubPullCodeAdmissionIdentityV1,
) -> GitHubPullCodeAdmissionDecisionV1:
    if len(row) != 4:
        raise GitHubPullCodeAdmissionConflict("admission decision database integrity failed")
    generation, active, stored, digest = row
    raw = bytes(stored) if isinstance(stored, (bytes, bytearray, memoryview)) else b""
    if (
        type(generation) is not int
        or type(active) is not bool
        or type(digest) is not str
        or len(raw) > _MAX_DECISION_BYTES_V1
        or hashlib.sha256(raw).hexdigest() != digest
    ):
        raise GitHubPullCodeAdmissionConflict("admission decision database integrity failed")
    try:
        decision = GitHubPullCodeAdmissionDecisionV1.model_validate_json(raw, strict=True)
    except ValueError as error:
        raise GitHubPullCodeAdmissionConflict(
            "admission decision database integrity failed"
        ) from error
    if (
        raw != _canonical_bytes(decision)
        or decision.identity != expected_identity
        or decision.admission_id != derive_github_pull_code_admission_id_v1(expected_identity)
        or decision.decision_generation != generation
        or decision.active is not active
    ):
        raise GitHubPullCodeAdmissionConflict("admission decision database integrity failed")
    return decision


def query_admitted_github_pull_file_code_v1(
    custody: TrialFileCustody,
    *,
    receipt: GitHubPullCodeContextCustodyReceiptV1,
    acquisition_authority: GitHubInstallationAuthorityV1,
    github_authority_reader: Callable[[], TrustedGitHubAuthorityV1],
    code_authority_reader: Callable[[], CodeIndexAuthorityV1],
    composition_receipt: GitHubRepositoryCompositionReceiptV1,
    principal: PrincipalContext,
    code_file_reader: GitHubPullFileCodeReaderV1,
    admission_reader: Callable[
        [GitHubPullCodeAdmissionIdentityV1], GitHubPullCodeAdmissionDecisionV1
    ],
    per_file_chunk_limit: int,
    total_chunk_limit: int,
) -> GitHubPullFileCodeQueryResultV1:
    identity = github_pull_code_admission_identity_v1(receipt, composition_receipt)
    initial = _validated_decision(admission_reader(identity), expected_identity=identity)
    if not initial.active:
        raise PermissionError("GitHub pull code admission is not active")
    result = query_github_pull_file_code_v1(
        custody,
        receipt=receipt,
        acquisition_authority=acquisition_authority,
        github_authority_reader=github_authority_reader,
        code_authority_reader=code_authority_reader,
        composition_receipt=composition_receipt,
        principal=principal,
        code_file_reader=code_file_reader,
        per_file_chunk_limit=per_file_chunk_limit,
        total_chunk_limit=total_chunk_limit,
    )
    current = _validated_decision(admission_reader(identity), expected_identity=identity)
    if current != initial or not current.active:
        raise PermissionError("GitHub pull code admission changed during query")
    return result


def _canonical_bytes(value: Contract) -> bytes:
    return json.dumps(
        value.model_dump(mode="json"),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _validated_identity(
    value: GitHubPullCodeAdmissionIdentityV1,
) -> GitHubPullCodeAdmissionIdentityV1:
    if type(value) is not GitHubPullCodeAdmissionIdentityV1:
        raise TypeError("GitHub pull code admission requires an exact identity")
    return GitHubPullCodeAdmissionIdentityV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _validated_decision(
    value: GitHubPullCodeAdmissionDecisionV1,
    *,
    expected_identity: GitHubPullCodeAdmissionIdentityV1,
) -> GitHubPullCodeAdmissionDecisionV1:
    if type(value) is not GitHubPullCodeAdmissionDecisionV1:
        raise TypeError("GitHub pull code admission requires an exact decision")
    decision = GitHubPullCodeAdmissionDecisionV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )
    if decision.identity != expected_identity:
        raise PermissionError("GitHub pull code admission identity does not match query")
    return decision


def _validated_custody_receipt(
    value: GitHubPullCodeContextCustodyReceiptV1,
) -> GitHubPullCodeContextCustodyReceiptV1:
    if type(value) is not GitHubPullCodeContextCustodyReceiptV1:
        raise TypeError("GitHub pull code admission requires an exact custody receipt")
    return GitHubPullCodeContextCustodyReceiptV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _validated_composition(
    value: GitHubRepositoryCompositionReceiptV1,
) -> GitHubRepositoryCompositionReceiptV1:
    if type(value) is not GitHubRepositoryCompositionReceiptV1:
        raise TypeError("GitHub pull code admission requires an exact composition receipt")
    return GitHubRepositoryCompositionReceiptV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )
