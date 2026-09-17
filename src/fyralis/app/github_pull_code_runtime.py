"""Disabled local composition for admitted GitHub pull-file code retrieval."""

import json
import os
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal, Protocol

from psycopg import Error as PsycopgError
from pydantic import Field, model_validator

from fyralis.app.github_pull_code_admission import (
    ConnectionFactory,
    GitHubPullCodeAdmissionCommandV1,
    GitHubPullCodeAdmissionConflict,
    GitHubPullCodeAdmissionDecisionV1,
    GitHubPullCodeAdmissionGovernedRecordV1,
    GitHubPullCodeAdmissionIdentityV1,
    GitHubPullCodeDecisionAuthorityV1,
    LocalGitHubPullCodeAdmissionStoreV1,
    PostgresGovernedGitHubPullCodeAdmissionStoreV1,
    github_pull_code_admission_identity_v1,
    query_admitted_github_pull_file_code_v1,
)
from fyralis.app.github_pull_code_identity import (
    GitHubPullCodeOidcConfigV1,
    OidcAuthenticationError,
    OidcJwksV1,
    authenticate_github_pull_code_caller_v1,
    oidc_token_key_id_v1,
)
from fyralis.app.github_pull_file_query import (
    GitHubPullFileCodeQueryResultV1,
    GitHubPullFileCodeReaderV1,
)
from fyralis.app.github_repository_composition import GitHubRepositoryCompositionReceiptV1
from fyralis.code_index import CodeIndexAuthorityV1
from fyralis.connectors import (
    GitHubInstallationAuthorityV1,
    GitHubPullCodeContextCustodyReceiptV1,
    TrialFileCustody,
    replay_github_pull_code_context_v1,
)
from fyralis.foundation import Clock, Contract, PrincipalContext
from fyralis.ingestion import TrustedGitHubAuthorityV1

PositiveInteger = Annotated[int, Field(ge=1)]
_MAX_COMPOSITION_RECEIPT_BYTES_V1 = 1_000_000


class GitHubPullCodeRuntimeConfigurationError(RuntimeError):
    pass


class GitHubPullCodeLocalRuntimeConfigV1(Contract):
    schema_version: Literal["github-pull-code-local-runtime-config-v1"] = (
        "github-pull-code-local-runtime-config-v1"
    )
    enabled: bool = False
    custody_root: Path | None = None
    admission_root: Path | None = None
    composition_receipt_path: Path | None = None
    repository_id: PositiveInteger | None = None
    pull_number: PositiveInteger | None = None
    per_file_chunk_limit: Annotated[int, Field(ge=1, le=10)] = 3
    total_chunk_limit: Annotated[int, Field(ge=1, le=100)] = 25

    @model_validator(mode="after")
    def enabled_configuration_is_complete(self) -> "GitHubPullCodeLocalRuntimeConfigV1":
        if not self.enabled:
            return self
        required = (
            self.custody_root,
            self.admission_root,
            self.composition_receipt_path,
            self.repository_id,
            self.pull_number,
        )
        if any(value is None for value in required):
            raise ValueError("enabled GitHub pull-code runtime paths and identities are required")
        paths = tuple(
            path
            for path in (self.custody_root, self.admission_root, self.composition_receipt_path)
            if path is not None
        )
        if len(paths) != 3 or any(not path.is_absolute() for path in paths):
            raise ValueError("enabled GitHub pull-code runtime paths must be absolute")
        if self.custody_root == self.admission_root:
            raise ValueError("custody and admission roots must be distinct")
        return self


class GitHubPullCodePostgresRuntimeConfigV1(Contract):
    schema_version: Literal["github-pull-code-postgres-runtime-config-v1"] = (
        "github-pull-code-postgres-runtime-config-v1"
    )
    enabled: bool = False
    admission_backend: Literal["postgres_governed_v1"] = "postgres_governed_v1"
    custody_root: Path | None = None
    composition_receipt_path: Path | None = None
    repository_id: PositiveInteger | None = None
    pull_number: PositiveInteger | None = None
    per_file_chunk_limit: Annotated[int, Field(ge=1, le=10)] = 3
    total_chunk_limit: Annotated[int, Field(ge=1, le=100)] = 25

    @model_validator(mode="after")
    def enabled_configuration_is_complete(self) -> "GitHubPullCodePostgresRuntimeConfigV1":
        if not self.enabled:
            return self
        required = (
            self.custody_root,
            self.composition_receipt_path,
            self.repository_id,
            self.pull_number,
        )
        if any(value is None for value in required):
            raise ValueError("enabled PostgreSQL pull-code runtime artifacts are required")
        paths = tuple(
            path for path in (self.custody_root, self.composition_receipt_path) if path is not None
        )
        if len(paths) != 2 or any(not path.is_absolute() for path in paths):
            raise ValueError("enabled PostgreSQL pull-code runtime paths must be absolute")
        return self


class GitHubPullCodeAdmissionReaderV1(Protocol):
    def read(
        self, identity: GitHubPullCodeAdmissionIdentityV1
    ) -> GitHubPullCodeAdmissionDecisionV1: ...


class GitHubPullCodeRuntimeHealthV1(Contract):
    schema_version: Literal["github-pull-code-runtime-health-v1"] = (
        "github-pull-code-runtime-health-v1"
    )
    enabled: bool
    status: Literal["disabled", "admitted", "revoked", "unavailable"]
    admission_active: bool
    decision_generation: PositiveInteger | None
    retrieval_authority: Literal["github_pr_file_generation_exact"] | None

    @model_validator(mode="after")
    def status_is_coherent(self) -> "GitHubPullCodeRuntimeHealthV1":
        if self.status == "disabled" and (
            self.enabled
            or self.admission_active
            or self.decision_generation is not None
            or self.retrieval_authority is not None
        ):
            raise ValueError("disabled GitHub pull-code health cannot expose admission")
        if self.status == "admitted" and (
            not self.enabled
            or not self.admission_active
            or self.decision_generation is None
            or self.retrieval_authority is None
        ):
            raise ValueError("admitted GitHub pull-code health requires an active decision")
        if self.status == "revoked" and (
            not self.enabled
            or self.admission_active
            or self.decision_generation is None
            or self.retrieval_authority is None
        ):
            raise ValueError("revoked GitHub pull-code health requires an inactive decision")
        if self.status == "unavailable" and (
            not self.enabled
            or self.admission_active
            or self.decision_generation is not None
            or self.retrieval_authority is not None
        ):
            raise ValueError("unavailable GitHub pull-code health cannot claim admission")
        return self


class GitHubPullCodeLocalRuntimeV1:
    def __init__(
        self,
        configuration: GitHubPullCodeLocalRuntimeConfigV1 | GitHubPullCodePostgresRuntimeConfigV1,
        *,
        acquisition_authority: GitHubInstallationAuthorityV1,
        github_authority_reader: Callable[[], TrustedGitHubAuthorityV1],
        code_authority_reader: Callable[[], CodeIndexAuthorityV1],
        code_file_reader: GitHubPullFileCodeReaderV1,
        custody: TrialFileCustody | None = None,
        receipt: GitHubPullCodeContextCustodyReceiptV1 | None = None,
        composition: GitHubRepositoryCompositionReceiptV1 | None = None,
        admissions: GitHubPullCodeAdmissionReaderV1 | None = None,
        admission_identity: GitHubPullCodeAdmissionIdentityV1 | None = None,
    ) -> None:
        self._configuration = configuration
        self._acquisition_authority = acquisition_authority
        self._github_authority_reader = github_authority_reader
        self._code_authority_reader = code_authority_reader
        self._code_file_reader = code_file_reader
        self._custody = custody
        self._receipt = receipt
        self._composition = composition
        self._admissions = admissions
        self._admission_identity = admission_identity
        if configuration.enabled and any(
            value is None
            for value in (custody, receipt, composition, admissions, admission_identity)
        ):
            raise GitHubPullCodeRuntimeConfigurationError(
                "enabled GitHub pull-code runtime must be created by validated composition"
            )

    def health(self) -> GitHubPullCodeRuntimeHealthV1:
        if not self._configuration.enabled:
            return GitHubPullCodeRuntimeHealthV1(
                enabled=False,
                status="disabled",
                admission_active=False,
                decision_generation=None,
                retrieval_authority=None,
            )
        if self._admissions is None or self._admission_identity is None:
            raise GitHubPullCodeRuntimeConfigurationError(
                "enabled GitHub pull-code runtime composition is incomplete"
            )
        try:
            decision = self._admissions.read(self._admission_identity)
        except GitHubPullCodeAdmissionConflict:
            return GitHubPullCodeRuntimeHealthV1(
                enabled=True,
                status="unavailable",
                admission_active=False,
                decision_generation=None,
                retrieval_authority=None,
            )
        return GitHubPullCodeRuntimeHealthV1(
            enabled=True,
            status="admitted" if decision.active else "revoked",
            admission_active=decision.active,
            decision_generation=decision.decision_generation,
            retrieval_authority="github_pr_file_generation_exact",
        )

    def query(self, *, principal: PrincipalContext) -> GitHubPullFileCodeQueryResultV1:
        if not self._configuration.enabled:
            raise PermissionError("GitHub pull-code runtime is disabled")
        if (
            self._custody is None
            or self._receipt is None
            or self._composition is None
            or self._admissions is None
        ):
            raise GitHubPullCodeRuntimeConfigurationError(
                "enabled GitHub pull-code runtime composition is incomplete"
            )
        return query_admitted_github_pull_file_code_v1(
            self._custody,
            receipt=self._receipt,
            acquisition_authority=self._acquisition_authority,
            github_authority_reader=self._github_authority_reader,
            code_authority_reader=self._code_authority_reader,
            composition_receipt=self._composition,
            principal=principal,
            code_file_reader=self._code_file_reader,
            admission_reader=self._admissions.read,
            per_file_chunk_limit=self._configuration.per_file_chunk_limit,
            total_chunk_limit=self._configuration.total_chunk_limit,
        )


def compose_github_pull_code_local_runtime_v1(
    configuration: GitHubPullCodeLocalRuntimeConfigV1,
    *,
    acquisition_authority: GitHubInstallationAuthorityV1,
    github_authority_reader: Callable[[], TrustedGitHubAuthorityV1],
    code_authority_reader: Callable[[], CodeIndexAuthorityV1],
    code_file_reader: GitHubPullFileCodeReaderV1,
) -> GitHubPullCodeLocalRuntimeV1:
    if type(configuration) is not GitHubPullCodeLocalRuntimeConfigV1:
        raise TypeError("GitHub pull-code runtime requires an exact configuration")
    configuration = GitHubPullCodeLocalRuntimeConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    if not configuration.enabled:
        return GitHubPullCodeLocalRuntimeV1(
            configuration,
            acquisition_authority=acquisition_authority,
            github_authority_reader=github_authority_reader,
            code_authority_reader=code_authority_reader,
            code_file_reader=code_file_reader,
        )

    custody_root = configuration.custody_root
    admission_root = configuration.admission_root
    composition_path = configuration.composition_receipt_path
    repository_id = configuration.repository_id
    pull_number = configuration.pull_number
    if (
        custody_root is None
        or admission_root is None
        or composition_path is None
        or repository_id is None
        or pull_number is None
    ):
        raise GitHubPullCodeRuntimeConfigurationError(
            "enabled GitHub pull-code runtime configuration is incomplete"
        )
    _assert_private_directory(custody_root, label="custody root")
    _assert_private_directory(admission_root, label="admission root")
    _assert_private_regular_file(
        composition_path,
        label="composition receipt",
        maximum_bytes=_MAX_COMPOSITION_RECEIPT_BYTES_V1,
    )
    composition = _load_composition(composition_path)
    admissions = LocalGitHubPullCodeAdmissionStoreV1(admission_root)
    custody = TrialFileCustody(custody_root)
    replay = replay_github_pull_code_context_v1(
        custody,
        authority=acquisition_authority,
        repository_id=repository_id,
        pull_number=pull_number,
    )
    receipt = replay.receipt
    admission_identity = github_pull_code_admission_identity_v1(receipt, composition)
    admissions.read(admission_identity)
    return GitHubPullCodeLocalRuntimeV1(
        configuration,
        acquisition_authority=acquisition_authority,
        github_authority_reader=github_authority_reader,
        code_authority_reader=code_authority_reader,
        code_file_reader=code_file_reader,
        custody=custody,
        receipt=receipt,
        composition=composition,
        admissions=admissions,
        admission_identity=admission_identity,
    )


class GitHubPullCodeGovernedDecisionServiceV1:
    """Provider-free caller-to-governed-store boundary; caller authentication is external."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        authority_reader: Callable[[], GitHubPullCodeDecisionAuthorityV1],
    ) -> None:
        if not callable(authority_reader):
            raise TypeError("GitHub pull-code decision authority reader must be callable")
        self._store = PostgresGovernedGitHubPullCodeAdmissionStoreV1(connect)
        self._authority_reader = authority_reader

    def decide(
        self,
        identity: GitHubPullCodeAdmissionIdentityV1,
        command: GitHubPullCodeAdmissionCommandV1,
        *,
        caller: PrincipalContext,
    ) -> GitHubPullCodeAdmissionGovernedRecordV1:
        if type(caller) is not PrincipalContext:
            raise TypeError("GitHub pull-code decision requires an exact caller principal")
        caller = PrincipalContext.model_validate(caller.model_dump(mode="python"), strict=True)
        authority = self._authority_reader()
        if type(authority) is not GitHubPullCodeDecisionAuthorityV1:
            raise TypeError("GitHub pull-code decision requires exact trusted authority")
        authority = GitHubPullCodeDecisionAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if caller.tenant_id != authority.tenant_id or caller.principal_id != authority.principal_id:
            raise PermissionError("GitHub pull-code decision caller does not match authority")
        return self._store.decide(
            identity,
            command,
            authority_reader=self._authority_reader,
        )


class GitHubPullCodeOidcDecisionServiceV1:
    """Authenticate one bearer assertion before invoking the governed decision service."""

    def __init__(
        self,
        decisions: GitHubPullCodeGovernedDecisionServiceV1,
        *,
        configuration: GitHubPullCodeOidcConfigV1,
        jwks_issuer: str | None,
        jwks_reader: Callable[[str], OidcJwksV1],
        clock: Clock,
    ) -> None:
        if type(decisions) is not GitHubPullCodeGovernedDecisionServiceV1:
            raise TypeError("OIDC decision boundary requires exact governed decision service")
        if type(configuration) is not GitHubPullCodeOidcConfigV1:
            raise TypeError("OIDC decision boundary requires exact configuration")
        if not callable(jwks_reader):
            raise TypeError("OIDC JWKS reader must be callable")
        if not callable(getattr(clock, "now", None)):
            raise TypeError("OIDC decision boundary requires a trusted clock")
        self._decisions = decisions
        self._configuration = GitHubPullCodeOidcConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        if jwks_issuer != self._configuration.issuer:
            raise ValueError("OIDC verifier and signing-key issuer must match")
        self._jwks_reader = jwks_reader
        self._clock = clock

    def decide(
        self,
        identity: GitHubPullCodeAdmissionIdentityV1,
        command: GitHubPullCodeAdmissionCommandV1,
        *,
        bearer_token: str,
    ) -> GitHubPullCodeAdmissionGovernedRecordV1:
        try:
            required_kid = oidc_token_key_id_v1(bearer_token)
            jwks = self._jwks_reader(required_kid)
            instant = self._clock.now()
            if instant.tzinfo is None or instant.utcoffset() is None:
                raise ValueError("clock instant")
        except Exception:
            raise OidcAuthenticationError("OIDC caller authentication failed") from None
        caller = authenticate_github_pull_code_caller_v1(
            bearer_token,
            configuration=self._configuration,
            jwks=jwks,
            now=int(instant.timestamp()),
        )
        return self._decisions.decide(identity, command, caller=caller)


class _GovernedPostgresAdmissionReaderV1:
    def __init__(self, store: PostgresGovernedGitHubPullCodeAdmissionStoreV1) -> None:
        self._store = store

    def read(
        self, identity: GitHubPullCodeAdmissionIdentityV1
    ) -> GitHubPullCodeAdmissionDecisionV1:
        try:
            return self._store.read(identity).decision
        except GitHubPullCodeAdmissionConflict:
            raise
        except PsycopgError as error:
            raise GitHubPullCodeAdmissionConflict(
                "PostgreSQL pull-code governed admission is unavailable"
            ) from error


def compose_github_pull_code_postgres_runtime_v1(
    configuration: GitHubPullCodePostgresRuntimeConfigV1,
    *,
    connect: ConnectionFactory,
    acquisition_authority: GitHubInstallationAuthorityV1,
    github_authority_reader: Callable[[], TrustedGitHubAuthorityV1],
    code_authority_reader: Callable[[], CodeIndexAuthorityV1],
    code_file_reader: GitHubPullFileCodeReaderV1,
) -> GitHubPullCodeLocalRuntimeV1:
    if type(configuration) is not GitHubPullCodePostgresRuntimeConfigV1:
        raise TypeError("PostgreSQL pull-code runtime requires an exact configuration")
    configuration = GitHubPullCodePostgresRuntimeConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    if not configuration.enabled:
        return GitHubPullCodeLocalRuntimeV1(
            configuration,
            acquisition_authority=acquisition_authority,
            github_authority_reader=github_authority_reader,
            code_authority_reader=code_authority_reader,
            code_file_reader=code_file_reader,
        )

    custody_root = configuration.custody_root
    composition_path = configuration.composition_receipt_path
    repository_id = configuration.repository_id
    pull_number = configuration.pull_number
    if (
        custody_root is None
        or composition_path is None
        or repository_id is None
        or pull_number is None
    ):
        raise GitHubPullCodeRuntimeConfigurationError(
            "enabled PostgreSQL pull-code runtime configuration is incomplete"
        )
    _assert_private_directory(custody_root, label="custody root")
    _assert_private_regular_file(
        composition_path,
        label="composition receipt",
        maximum_bytes=_MAX_COMPOSITION_RECEIPT_BYTES_V1,
    )
    composition = _load_composition(composition_path)
    custody = TrialFileCustody(custody_root)
    replay = replay_github_pull_code_context_v1(
        custody,
        authority=acquisition_authority,
        repository_id=repository_id,
        pull_number=pull_number,
    )
    receipt = replay.receipt
    admission_identity = github_pull_code_admission_identity_v1(receipt, composition)
    store = PostgresGovernedGitHubPullCodeAdmissionStoreV1(connect)
    admissions = _GovernedPostgresAdmissionReaderV1(store)
    try:
        admissions.read(admission_identity)
    except GitHubPullCodeAdmissionConflict as error:
        raise GitHubPullCodeRuntimeConfigurationError(
            "PostgreSQL pull-code governed admission is unavailable"
        ) from error
    return GitHubPullCodeLocalRuntimeV1(
        configuration,
        acquisition_authority=acquisition_authority,
        github_authority_reader=github_authority_reader,
        code_authority_reader=code_authority_reader,
        code_file_reader=code_file_reader,
        custody=custody,
        receipt=receipt,
        composition=composition,
        admissions=admissions,
        admission_identity=admission_identity,
    )


def _load_composition(path: Path) -> GitHubRepositoryCompositionReceiptV1:
    raw = path.read_bytes()
    try:
        composition = GitHubRepositoryCompositionReceiptV1.model_validate_json(raw, strict=True)
    except ValueError as error:
        raise GitHubPullCodeRuntimeConfigurationError(
            "GitHub pull-code composition receipt is malformed"
        ) from error
    expected = (
        json.dumps(
            composition.model_dump(mode="json"),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    if raw != expected:
        raise GitHubPullCodeRuntimeConfigurationError(
            "GitHub pull-code composition receipt is not canonical"
        )
    return composition


def _assert_private_directory(path: Path, *, label: str) -> None:
    if path.is_symlink() or path.resolve() != path.absolute():
        raise GitHubPullCodeRuntimeConfigurationError(f"{label} cannot be a symbolic link")
    try:
        metadata = path.stat()
    except FileNotFoundError as error:
        raise GitHubPullCodeRuntimeConfigurationError(f"{label} is missing") from error
    if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.geteuid():
        raise GitHubPullCodeRuntimeConfigurationError(f"{label} must be caller-owned")
    if stat.S_IMODE(metadata.st_mode) != 0o700:
        raise GitHubPullCodeRuntimeConfigurationError(f"{label} must have mode 0700")


def _assert_private_regular_file(path: Path, *, label: str, maximum_bytes: int) -> None:
    if path.resolve() != path.absolute():
        raise GitHubPullCodeRuntimeConfigurationError(f"{label} cannot be a symbolic link")
    try:
        metadata = path.lstat()
    except FileNotFoundError as error:
        raise GitHubPullCodeRuntimeConfigurationError(f"{label} is missing") from error
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.geteuid():
        raise GitHubPullCodeRuntimeConfigurationError(f"{label} must be caller-owned")
    if stat.S_IMODE(metadata.st_mode) != 0o600:
        raise GitHubPullCodeRuntimeConfigurationError(f"{label} must have mode 0600")
    if metadata.st_size > maximum_bytes:
        raise GitHubPullCodeRuntimeConfigurationError(f"{label} exceeds its size bound")
