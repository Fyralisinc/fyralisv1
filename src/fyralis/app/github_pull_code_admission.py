"""Disabled local admission gate for exact GitHub pull-file code retrieval."""

import fcntl
import hashlib
import json
import os
import stat
import tempfile
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import Field, field_validator, model_validator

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
from fyralis.foundation import (
    Contract,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.ingestion import TrustedGitHubAuthorityV1

if TYPE_CHECKING:
    from psycopg import Connection

PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
AdmissionId = Annotated[str, Field(pattern=r"^gpca_v1_[a-f0-9]{64}$")]
AdmissionCommandId = Annotated[str, Field(pattern=r"^gpcc_v1_[a-f0-9]{64}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024)]
NonNegativeInteger = Annotated[int, Field(ge=0)]

_ADMISSION_ID_DOMAIN_V1 = b"fyralis-github-pull-code-admission-v1\x00"
_ADMISSION_COMMAND_ID_DOMAIN_V1 = b"fyralis-github-pull-code-admission-command-v1\x00"
_MAX_DECISION_BYTES_V1 = 1_000_000
ConnectionFactory = Callable[[], "Connection[Any]"]


class GitHubPullCodeAdmissionConflict(RuntimeError):
    pass


class GitHubPullCodeAdmissionActionV1(StrEnum):
    ADMIT = "admit"
    REVOKE = "revoke"


class GitHubPullCodeAdmissionPermissionV1(StrEnum):
    ADMIT = "admit"
    REVOKE = "revoke"


class GitHubPullCodeAdmissionReasonV1(StrEnum):
    INITIAL_APPROVAL = "initial_approval"
    SECURITY_REVOCATION = "security_revocation"
    ACCESS_REVOCATION = "access_revocation"
    ARTIFACT_REPLACEMENT = "artifact_replacement"
    OPERATOR_CORRECTION = "operator_correction"


class GitHubPullCodeDecisionAuthorityV1(Contract):
    """Trusted actor scope loaded by the caller, never constructed from a command."""

    schema_version: Literal["github-pull-code-decision-authority-v1"] = (
        "github-pull-code-decision-authority-v1"
    )
    active: bool
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    principal_id: PrincipalId
    authority_generation: PositiveInteger
    allowed_repository_ids: Annotated[tuple[PositiveInteger, ...], Field(min_length=1)]
    permissions: Annotated[tuple[GitHubPullCodeAdmissionPermissionV1, ...], Field(min_length=1)]

    @field_validator("tenant_id", "source_instance_id", "principal_id")
    @classmethod
    def identities_are_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("GitHub pull-code decision authority identity cannot be blank")
        return value

    @field_validator("allowed_repository_ids", "permissions", mode="before")
    @classmethod
    def sets_are_unique_and_sorted(cls, value: object) -> object:
        if isinstance(value, (list, tuple)):
            if len(value) != len(set(value)):
                raise ValueError("GitHub pull-code decision authority values must be unique")
            return tuple(sorted(value))
        return value


class GitHubPullCodeAdmissionCommandV1(Contract):
    schema_version: Literal["github-pull-code-admission-command-v1"] = (
        "github-pull-code-admission-command-v1"
    )
    command_id: AdmissionCommandId
    tenant_id: TenantId
    admission_id: AdmissionId
    actor_principal_id: PrincipalId
    authority_generation: PositiveInteger
    authority_digest: Sha256Hex
    expected_decision_generation: NonNegativeInteger
    action: GitHubPullCodeAdmissionActionV1
    reason: GitHubPullCodeAdmissionReasonV1

    @field_validator("tenant_id", "actor_principal_id")
    @classmethod
    def identities_are_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("GitHub pull-code command identity cannot be blank")
        return value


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


class GitHubPullCodeAdmissionGovernedRecordV1(Contract):
    schema_version: Literal["github-pull-code-admission-governed-record-v1"] = (
        "github-pull-code-admission-governed-record-v1"
    )
    command: GitHubPullCodeAdmissionCommandV1
    authority: GitHubPullCodeDecisionAuthorityV1
    decision: GitHubPullCodeAdmissionDecisionV1

    @model_validator(mode="after")
    def command_authority_and_decision_match(self) -> "GitHubPullCodeAdmissionGovernedRecordV1":
        expected_active = self.command.action is GitHubPullCodeAdmissionActionV1.ADMIT
        if (
            self.command.tenant_id != self.decision.identity.tenant_id
            or self.command.admission_id != self.decision.admission_id
            or self.command.expected_decision_generation + 1 != self.decision.decision_generation
            or self.decision.active is not expected_active
            or self.command.actor_principal_id != self.authority.principal_id
            or self.command.authority_generation != self.authority.authority_generation
            or self.command.authority_digest
            != hashlib.sha256(_canonical_bytes(self.authority)).hexdigest()
            or self.authority.tenant_id != self.decision.identity.tenant_id
            or self.authority.source_instance_id != self.decision.identity.source_instance_id
            or self.authority.connector_installation_id
            != self.decision.identity.connector_installation_id
            or self.authority.installation_generation
            != self.decision.identity.installation_generation
            or self.decision.identity.repository_id not in self.authority.allowed_repository_ids
            or GitHubPullCodeAdmissionPermissionV1(self.command.action.value)
            not in self.authority.permissions
            or not self.authority.active
        ):
            raise ValueError("GitHub pull-code governed record fields do not match")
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


def derive_github_pull_code_admission_command_v1(
    identity: GitHubPullCodeAdmissionIdentityV1,
    *,
    authority: GitHubPullCodeDecisionAuthorityV1,
    action: GitHubPullCodeAdmissionActionV1,
    expected_decision_generation: int,
    reason: GitHubPullCodeAdmissionReasonV1,
) -> GitHubPullCodeAdmissionCommandV1:
    identity = _validated_identity(identity)
    authority = _validated_decision_authority(authority)
    if type(action) is not GitHubPullCodeAdmissionActionV1:
        raise TypeError("GitHub pull-code command requires an exact action")
    if type(reason) is not GitHubPullCodeAdmissionReasonV1:
        raise TypeError("GitHub pull-code command requires an exact reason")
    if type(expected_decision_generation) is not int or expected_decision_generation < 0:
        raise ValueError("expected admission decision generation must be non-negative")
    if action is GitHubPullCodeAdmissionActionV1.ADMIT and reason not in {
        GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
        GitHubPullCodeAdmissionReasonV1.ARTIFACT_REPLACEMENT,
        GitHubPullCodeAdmissionReasonV1.OPERATOR_CORRECTION,
    }:
        raise ValueError("GitHub pull-code admission reason does not permit admission")
    if action is GitHubPullCodeAdmissionActionV1.REVOKE and reason not in {
        GitHubPullCodeAdmissionReasonV1.SECURITY_REVOCATION,
        GitHubPullCodeAdmissionReasonV1.ACCESS_REVOCATION,
        GitHubPullCodeAdmissionReasonV1.ARTIFACT_REPLACEMENT,
        GitHubPullCodeAdmissionReasonV1.OPERATOR_CORRECTION,
    }:
        raise ValueError("GitHub pull-code admission reason does not permit revocation")
    _authorize_decision(identity, authority=authority, action=action)
    values: dict[str, Any] = {
        "schema_version": "github-pull-code-admission-command-v1",
        "tenant_id": str(identity.tenant_id),
        "admission_id": derive_github_pull_code_admission_id_v1(identity),
        "actor_principal_id": str(authority.principal_id),
        "authority_generation": authority.authority_generation,
        "authority_digest": hashlib.sha256(_canonical_bytes(authority)).hexdigest(),
        "expected_decision_generation": expected_decision_generation,
        "action": action,
        "reason": reason,
    }
    command_id = (
        "gpcc_v1_"
        + hashlib.sha256(
            _ADMISSION_COMMAND_ID_DOMAIN_V1 + _canonical_mapping_bytes(values)
        ).hexdigest()
    )
    return GitHubPullCodeAdmissionCommandV1(command_id=command_id, **values)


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


class PostgresGovernedGitHubPullCodeAdmissionStoreV1:
    """Append-only trusted-actor admission history; deliberately uncomposed."""

    def __init__(self, connect: ConnectionFactory) -> None:
        if not callable(connect):
            raise TypeError("GitHub pull-code governance connection factory must be callable")
        self._connect = connect

    def read(
        self, identity: GitHubPullCodeAdmissionIdentityV1
    ) -> GitHubPullCodeAdmissionGovernedRecordV1:
        history = self.history(identity)
        if not history:
            raise GitHubPullCodeAdmissionConflict("admission decision is missing")
        return history[-1]

    def history(
        self, identity: GitHubPullCodeAdmissionIdentityV1
    ) -> tuple[GitHubPullCodeAdmissionGovernedRecordV1, ...]:
        identity = _validated_identity(identity)
        admission_id = derive_github_pull_code_admission_id_v1(identity)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT decision_generation, active, decision_json, decision_digest,
                       command_id, governance_json, governance_digest
                FROM connector_runtime.github_pull_code_admission_decisions
                WHERE tenant_id = %s AND admission_id = %s
                ORDER BY decision_generation
                """,
                (str(identity.tenant_id), admission_id),
            ).fetchall()
        return _postgres_governed_history(rows, expected_identity=identity)

    def decide(
        self,
        identity: GitHubPullCodeAdmissionIdentityV1,
        command: GitHubPullCodeAdmissionCommandV1,
        *,
        authority_reader: Callable[[], GitHubPullCodeDecisionAuthorityV1],
    ) -> GitHubPullCodeAdmissionGovernedRecordV1:
        identity = _validated_identity(identity)
        if not callable(authority_reader):
            raise TypeError("GitHub pull-code governance authority reader must be callable")
        initial_authority = _validated_decision_authority(authority_reader())
        command = _validated_admission_command(
            command, identity=identity, authority=initial_authority
        )
        admission_id = derive_github_pull_code_admission_id_v1(identity)
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"{identity.tenant_id}:{admission_id}",),
            )
            current_authority = _validated_decision_authority(authority_reader())
            if current_authority != initial_authority:
                raise PermissionError("GitHub pull-code decision authority changed during command")
            _validated_admission_command(command, identity=identity, authority=current_authority)
            rows = connection.execute(
                """
                SELECT decision_generation, active, decision_json, decision_digest,
                       command_id, governance_json, governance_digest
                FROM connector_runtime.github_pull_code_admission_decisions
                WHERE tenant_id = %s AND admission_id = %s
                ORDER BY decision_generation
                """,
                (str(identity.tenant_id), admission_id),
            ).fetchall()
            history = _postgres_governed_history(rows, expected_identity=identity)
            for position, existing in enumerate(history):
                if existing.command.command_id == command.command_id:
                    if existing.command != command or existing.authority != current_authority:
                        raise GitHubPullCodeAdmissionConflict(
                            "admission command ID collides with different governance"
                        )
                    if position != len(history) - 1:
                        raise GitHubPullCodeAdmissionConflict(
                            "admission command was superseded by a later decision"
                        )
                    return existing
            current = None if not history else history[-1]
            current_generation = 0 if current is None else current.decision.decision_generation
            if current_generation != command.expected_decision_generation:
                raise GitHubPullCodeAdmissionConflict(
                    "admission decision generation does not match current state"
                )
            active = command.action is GitHubPullCodeAdmissionActionV1.ADMIT
            if current is None and not active:
                raise GitHubPullCodeAdmissionConflict(
                    "admission cannot be revoked before an admission exists"
                )
            if current is not None and current.decision.active is active:
                raise GitHubPullCodeAdmissionConflict(
                    "a new admission command must change the current state"
                )
            decision = GitHubPullCodeAdmissionDecisionV1(
                admission_id=admission_id,
                decision_generation=current_generation + 1,
                active=active,
                identity=identity,
            )
            record = GitHubPullCodeAdmissionGovernedRecordV1(
                command=command,
                authority=current_authority,
                decision=decision,
            )
            decision_raw = _canonical_bytes(decision)
            governance_raw = _canonical_bytes(record)
            connection.execute(
                """
                INSERT INTO connector_runtime.github_pull_code_admission_decisions (
                    tenant_id, admission_id, decision_generation, active,
                    decision_json, decision_digest, command_id,
                    governance_json, governance_digest
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(identity.tenant_id),
                    admission_id,
                    decision.decision_generation,
                    decision.active,
                    decision_raw,
                    hashlib.sha256(decision_raw).hexdigest(),
                    command.command_id,
                    governance_raw,
                    hashlib.sha256(governance_raw).hexdigest(),
                ),
            )
        return record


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


def _postgres_governed_history(
    rows: list[tuple[object, ...]],
    *,
    expected_identity: GitHubPullCodeAdmissionIdentityV1,
) -> tuple[GitHubPullCodeAdmissionGovernedRecordV1, ...]:
    records = tuple(
        _postgres_governed_record(row, expected_identity=expected_identity) for row in rows
    )
    if any(
        record.decision.decision_generation != expected_generation
        for expected_generation, record in enumerate(records, start=1)
    ):
        raise GitHubPullCodeAdmissionConflict(
            "admission decision database generation sequence is invalid"
        )
    return records


def _postgres_governed_record(
    row: tuple[object, ...],
    *,
    expected_identity: GitHubPullCodeAdmissionIdentityV1,
) -> GitHubPullCodeAdmissionGovernedRecordV1:
    if len(row) != 7:
        raise GitHubPullCodeAdmissionConflict("admission governance database integrity failed")
    decision = _postgres_decision(row[:4], expected_identity=expected_identity)
    command_id, stored, digest = row[4:]
    raw = bytes(stored) if isinstance(stored, (bytes, bytearray, memoryview)) else b""
    if (
        type(command_id) is not str
        or type(digest) is not str
        or len(raw) > _MAX_DECISION_BYTES_V1
        or hashlib.sha256(raw).hexdigest() != digest
    ):
        raise GitHubPullCodeAdmissionConflict("admission governance database integrity failed")
    try:
        record = GitHubPullCodeAdmissionGovernedRecordV1.model_validate_json(raw, strict=True)
    except ValueError as error:
        raise GitHubPullCodeAdmissionConflict(
            "admission governance database integrity failed"
        ) from error
    if (
        raw != _canonical_bytes(record)
        or record.command.command_id != command_id
        or record.decision != decision
        or record.decision.identity != expected_identity
    ):
        raise GitHubPullCodeAdmissionConflict("admission governance database integrity failed")
    try:
        _validated_admission_command(
            record.command, identity=expected_identity, authority=record.authority
        )
    except (TypeError, ValueError, PermissionError) as error:
        raise GitHubPullCodeAdmissionConflict(
            "admission governance database integrity failed"
        ) from error
    return record


def _validated_decision_authority(
    value: GitHubPullCodeDecisionAuthorityV1,
) -> GitHubPullCodeDecisionAuthorityV1:
    if type(value) is not GitHubPullCodeDecisionAuthorityV1:
        raise TypeError("GitHub pull-code decision requires exact trusted authority")
    return GitHubPullCodeDecisionAuthorityV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _authorize_decision(
    identity: GitHubPullCodeAdmissionIdentityV1,
    *,
    authority: GitHubPullCodeDecisionAuthorityV1,
    action: GitHubPullCodeAdmissionActionV1,
) -> None:
    permission = GitHubPullCodeAdmissionPermissionV1(action.value)
    if not authority.active:
        raise PermissionError("GitHub pull-code decision authority is inactive")
    if (
        authority.tenant_id != identity.tenant_id
        or authority.source_instance_id != identity.source_instance_id
        or authority.connector_installation_id != identity.connector_installation_id
        or authority.installation_generation != identity.installation_generation
        or identity.repository_id not in authority.allowed_repository_ids
        or permission not in authority.permissions
    ):
        raise PermissionError("GitHub pull-code decision is outside current authority")


def _validated_admission_command(
    value: GitHubPullCodeAdmissionCommandV1,
    *,
    identity: GitHubPullCodeAdmissionIdentityV1,
    authority: GitHubPullCodeDecisionAuthorityV1,
) -> GitHubPullCodeAdmissionCommandV1:
    if type(value) is not GitHubPullCodeAdmissionCommandV1:
        raise TypeError("GitHub pull-code decision requires an exact command")
    command = GitHubPullCodeAdmissionCommandV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )
    expected = derive_github_pull_code_admission_command_v1(
        identity,
        authority=authority,
        action=command.action,
        expected_decision_generation=command.expected_decision_generation,
        reason=command.reason,
    )
    if command != expected:
        raise GitHubPullCodeAdmissionConflict(
            "admission command does not match trusted authority and identity"
        )
    return command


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


def _canonical_mapping_bytes(value: dict[str, Any]) -> bytes:
    return json.dumps(
        value,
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
