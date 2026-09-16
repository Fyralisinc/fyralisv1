"""Disabled, snapshot-bound Go definition-navigation core.

The service returns point locations only. It does not create graph edges, persist answers, launch
an analyzer, acquire repositories, or expose source bodies.
"""

import hashlib
import json
import re
import threading
import unicodedata
from collections.abc import Callable
from typing import Literal, Protocol

from pydantic import Field, field_validator

from fyralis.code_index.lsp_session_qualification import lsp_session_cache_key_v1
from fyralis.code_index.manifests import DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1
from fyralis.code_index.selection import MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1
from fyralis.code_index.tree_sitter import (
    GO_GRAMMAR_ID_V1,
    MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_GRAMMAR_ID_V1,
    RUST_GRAMMAR_ID_V1,
)
from fyralis.code_index.types import (
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CommitSha,
    GenerationId,
    PositiveInteger,
    Sha256Hex,
    derive_code_index_generation_id_v1,
)
from fyralis.foundation import Contract

GOPLS_DEFINITION_TOOL_NAME_V1 = "gopls"
GOPLS_DEFINITION_TOOL_VERSION_V1 = "v0.16.2"
GOPLS_DEFINITION_TOOL_BINARY_SHA256_V1 = (
    "671e294bbb52b0aa4880600f017d029cdc22410b3d7dc1f53daf78636568a21a"
)

# Historical exact-repository qualification evidence. It is deliberately not the active generic
# analyzer policy and is retained so the GH-J5 proof remains independently verifiable.
GOPLS_DEFINITION_CONFIGURATION_SHA256_V1 = (
    "676470aac60ad85f53eeea95fd167edd7358a12b0d4e64d8ddca74f73f5e095b"
)
GO_DEFINITION_ANALYZER_POLICY_SHA256_V1 = (
    "d718b4312e67af7bd803007a8776e7a8c1b8867ab705b00eb04c4f57b41dc6ad"
)
GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1 = (
    "a35d619d5647812462018765d1cc158f92a3b89d88642475b0477ce5a884fffc"
)
GOPLS_DEFINITION_TIMEOUT_MS_V1 = 2_000
GOPLS_DEFINITION_MAX_IN_FLIGHT_V1 = 2
GOPLS_DEFINITION_GRAMMAR_PROFILE_V1 = tuple(
    sorted((GO_GRAMMAR_ID_V1, PYTHON_GRAMMAR_ID_V1, RUST_GRAMMAR_ID_V1))
)

_SNAPSHOT_ID_DOMAIN_V1 = b"fyralis-go-definition-snapshot-v1\x00"
_SESSION_CONFIGURATION_DOMAIN_V1 = b"fyralis-go-definition-configuration-v1\x00"
_SESSION_CACHE_DOMAIN_V1 = b"fyralis-go-definition-session-v1\x00"
_REPOSITORY_FULL_NAME = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,98}[A-Za-z0-9])?/"
    r"[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,98}[A-Za-z0-9])?$"
)


def _repository_path(value: str) -> str:
    if (
        value.startswith("/")
        or "\\" in value
        or "\x00" in value
        or any(part in {"", ".", ".."} for part in value.split("/"))
    ):
        raise ValueError("code path must be a normalized repository-relative path")
    return value


def validate_go_repository_full_name_v1(value: str) -> str:
    if type(value) is not str:
        raise TypeError("repository full name must be a string")
    normalized = unicodedata.normalize("NFC", value)
    if normalized != value or _REPOSITORY_FULL_NAME.fullmatch(value) is None:
        raise ValueError("repository full name must be canonical owner/name")
    owner, name = value.split("/", 1)
    if owner in {".", ".."} or name in {".", ".."} or name.endswith(".git"):
        raise ValueError("repository full name must be canonical owner/name")
    return value


class GoDefinitionSnapshotIdentityV1(Contract):
    """Immutable identity of one custody-backed workspace admitted to one analyzer policy."""

    schema_version: Literal[1] = 1
    generation_id: GenerationId
    provider_repository_id: PositiveInteger
    repository_full_name: str = Field(min_length=3, max_length=200)
    repository_commit_sha: CommitSha
    workspace_tree_policy_sha256: Sha256Hex
    workspace_tree_sha256: Sha256Hex
    custody_receipt_sha256: Sha256Hex
    analyzer_policy_sha256: Sha256Hex
    position_encoding: Literal["utf16_code_unit"]

    @field_validator("repository_full_name")
    @classmethod
    def repository_name_is_canonical(cls, value: str) -> str:
        return validate_go_repository_full_name_v1(value)

    @field_validator("workspace_tree_policy_sha256")
    @classmethod
    def workspace_policy_is_qualified(cls, value: str) -> str:
        if value != GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1:
            raise ValueError("workspace-tree policy is outside the qualified matrix")
        return value

    @field_validator("analyzer_policy_sha256")
    @classmethod
    def analyzer_policy_is_qualified(cls, value: str) -> str:
        if value != GO_DEFINITION_ANALYZER_POLICY_SHA256_V1:
            raise ValueError("Go analyzer policy is outside the qualified matrix")
        return value


class GoDefinitionSnapshotAdmissionV1(Contract):
    """Revocable admission of one immutable snapshot; not proof of source authority by itself."""

    schema_version: Literal[1] = 1
    active: bool
    snapshot: GoDefinitionSnapshotIdentityV1


def canonical_go_definition_snapshot_bytes_v1(
    snapshot: GoDefinitionSnapshotIdentityV1,
) -> bytes:
    snapshot = _validated_snapshot(snapshot)
    return json.dumps(
        snapshot.model_dump(mode="json"),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def derive_go_definition_snapshot_id_v1(snapshot: GoDefinitionSnapshotIdentityV1) -> str:
    digest = hashlib.sha256(
        _SNAPSHOT_ID_DOMAIN_V1 + canonical_go_definition_snapshot_bytes_v1(snapshot)
    ).hexdigest()
    return f"gds_v1_{digest}"


def go_definition_session_cache_key_v1(snapshot: GoDefinitionSnapshotIdentityV1) -> str:
    snapshot = _validated_snapshot(snapshot)
    configuration_sha256 = hashlib.sha256(
        _SESSION_CONFIGURATION_DOMAIN_V1 + canonical_go_definition_snapshot_bytes_v1(snapshot)
    ).hexdigest()
    analyzer_key = lsp_session_cache_key_v1(
        language="go",
        tool_name=GOPLS_DEFINITION_TOOL_NAME_V1,
        tool_version=GOPLS_DEFINITION_TOOL_VERSION_V1,
        tool_binary_sha256=GOPLS_DEFINITION_TOOL_BINARY_SHA256_V1,
        repository_id=snapshot.provider_repository_id,
        full_name=snapshot.repository_full_name,
        commit_sha=snapshot.repository_commit_sha,
        configuration_sha256=configuration_sha256,
    )
    return hashlib.sha256(
        _SESSION_CACHE_DOMAIN_V1
        + analyzer_key.encode("ascii")
        + b"\x00"
        + snapshot.generation_id.encode("ascii")
    ).hexdigest()


class GoDefinitionQueryV1(Contract):
    generation_id: GenerationId
    path: str = Field(min_length=1, max_length=4096)
    line: PositiveInteger
    character: int = Field(ge=0, le=1_000_000)
    position_encoding: Literal["utf16_code_unit"] = "utf16_code_unit"

    @field_validator("path")
    @classmethod
    def path_is_repository_relative(cls, value: str) -> str:
        return _repository_path(value)


class LanguageServerDefinitionLocationV1(Contract):
    path: str = Field(min_length=1, max_length=4096)
    line: PositiveInteger
    character: int = Field(ge=0, le=1_000_000)

    @field_validator("path")
    @classmethod
    def path_is_repository_relative(cls, value: str) -> str:
        return _repository_path(value)


class GoDefinitionLocationV1(LanguageServerDefinitionLocationV1):
    generation_id: GenerationId
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    position_encoding: Literal["utf16_code_unit"] = "utf16_code_unit"
    authority: Literal["language_server_exact_definition"]


class GoDefinitionSessionV1(Protocol):
    cache_key_sha256: str

    def definition(
        self, query: GoDefinitionQueryV1, *, timeout_ms: int
    ) -> tuple[LanguageServerDefinitionLocationV1, ...]: ...

    def restart_after_timeout(self, *, expected_cache_key_sha256: str) -> None: ...


class GoDefinitionNavigationServiceV1:
    def __init__(
        self,
        *,
        session: GoDefinitionSessionV1,
        authority_reader: Callable[[], CodeIndexAuthorityV1],
        admission_reader: Callable[[], GoDefinitionSnapshotAdmissionV1],
    ) -> None:
        self._session = session
        self._authority_reader = authority_reader
        self._admission_reader = admission_reader
        self._slots = threading.BoundedSemaphore(GOPLS_DEFINITION_MAX_IN_FLIGHT_V1)

    def expected_cache_key(self, identity: CodeIndexGenerationIdentityV1) -> str:
        identity = validate_go_definition_generation_v1(identity)
        snapshot = self._assert_snapshot_admission(identity)
        return go_definition_session_cache_key_v1(snapshot)

    def navigate(
        self,
        *,
        identity: CodeIndexGenerationIdentityV1,
        query: GoDefinitionQueryV1,
    ) -> GoDefinitionLocationV1 | None:
        identity = validate_go_definition_generation_v1(identity)
        query = _validated_query(query)
        if query.generation_id != derive_code_index_generation_id_v1(identity):
            raise ValueError("definition query generation does not match exact identity")
        snapshot = self._assert_snapshot_admission(identity)
        expected_cache_key = go_definition_session_cache_key_v1(snapshot)
        self._assert_session_identity(expected_cache_key)
        self._assert_authority(identity)
        if not self._slots.acquire(timeout=GOPLS_DEFINITION_TIMEOUT_MS_V1 / 1000):
            raise TimeoutError("definition navigation concurrency wait timed out")
        try:
            self._assert_session_identity(expected_cache_key)
            self._assert_authority(identity)
            self._assert_snapshot_admission(identity, expected=snapshot)
            try:
                answers = self._session.definition(query, timeout_ms=GOPLS_DEFINITION_TIMEOUT_MS_V1)
            except TimeoutError:
                self._session.restart_after_timeout(expected_cache_key_sha256=expected_cache_key)
                self._assert_session_identity(expected_cache_key)
                self._assert_authority(identity)
                self._assert_snapshot_admission(identity, expected=snapshot)
                answers = self._session.definition(query, timeout_ms=GOPLS_DEFINITION_TIMEOUT_MS_V1)
        finally:
            self._slots.release()
        self._assert_session_identity(expected_cache_key)
        self._assert_authority(identity)
        self._assert_snapshot_admission(identity, expected=snapshot)
        validated_answers: list[LanguageServerDefinitionLocationV1] = []
        for answer in answers:
            if type(answer) is not LanguageServerDefinitionLocationV1:
                raise TypeError("definition session must return exact location contracts")
            validated_answers.append(
                LanguageServerDefinitionLocationV1.model_validate(
                    answer.model_dump(mode="python"), strict=True
                )
            )
        if not validated_answers:
            return None
        if len(validated_answers) != 1:
            raise ValueError("definition navigation answer is ambiguous")
        answer = validated_answers[0]
        return GoDefinitionLocationV1(
            generation_id=query.generation_id,
            provider_repository_id=identity.provider_repository_id,
            repository_commit_sha=identity.repository_commit_sha,
            path=answer.path,
            line=answer.line,
            character=answer.character,
            authority="language_server_exact_definition",
        )

    def _assert_session_identity(self, expected_cache_key: str) -> None:
        if self._session.cache_key_sha256 != expected_cache_key:
            raise ValueError("language-server session cache identity does not match generation")

    def _assert_authority(self, identity: CodeIndexGenerationIdentityV1) -> None:
        validate_go_definition_authority_v1(identity, self._authority_reader())

    def _assert_snapshot_admission(
        self,
        identity: CodeIndexGenerationIdentityV1,
        *,
        expected: GoDefinitionSnapshotIdentityV1 | None = None,
    ) -> GoDefinitionSnapshotIdentityV1:
        return validate_go_definition_snapshot_admission_v1(
            identity,
            self._admission_reader(),
            expected=expected,
        )


def _validated_snapshot(value: GoDefinitionSnapshotIdentityV1) -> GoDefinitionSnapshotIdentityV1:
    if type(value) is not GoDefinitionSnapshotIdentityV1:
        raise TypeError("Go definition snapshot serializer requires exact snapshot identity")
    return GoDefinitionSnapshotIdentityV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _validated_admission(value: GoDefinitionSnapshotAdmissionV1) -> GoDefinitionSnapshotAdmissionV1:
    if type(value) is not GoDefinitionSnapshotAdmissionV1:
        raise TypeError("definition navigation requires exact snapshot admission")
    return GoDefinitionSnapshotAdmissionV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def validate_go_definition_generation_v1(
    value: CodeIndexGenerationIdentityV1,
) -> CodeIndexGenerationIdentityV1:
    if type(value) is not CodeIndexGenerationIdentityV1:
        raise TypeError("definition navigation requires exact generation identity")
    identity = CodeIndexGenerationIdentityV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )
    _assert_qualified_generation(identity)
    return identity


def _validated_query(value: GoDefinitionQueryV1) -> GoDefinitionQueryV1:
    if type(value) is not GoDefinitionQueryV1:
        raise TypeError("definition navigation requires exact query")
    return GoDefinitionQueryV1.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_authority(value: CodeIndexAuthorityV1) -> CodeIndexAuthorityV1:
    if type(value) is not CodeIndexAuthorityV1:
        raise TypeError("definition navigation requires exact code-index authority")
    return CodeIndexAuthorityV1.model_validate(value.model_dump(mode="python"), strict=True)


def validate_go_definition_authority_v1(
    identity: CodeIndexGenerationIdentityV1,
    authority: CodeIndexAuthorityV1,
) -> CodeIndexAuthorityV1:
    identity = validate_go_definition_generation_v1(identity)
    authority = _validated_authority(authority)
    if (
        not authority.active
        or authority.tenant_id != identity.tenant_id
        or authority.source_instance_id != identity.source_instance_id
        or authority.installation_generation != identity.installation_generation
        or identity.provider_repository_id not in authority.allowed_repository_ids
    ):
        raise PermissionError("code-index authority does not cover Go definition work")
    return authority


def validate_go_definition_snapshot_admission_v1(
    identity: CodeIndexGenerationIdentityV1,
    admission: GoDefinitionSnapshotAdmissionV1,
    *,
    expected: GoDefinitionSnapshotIdentityV1 | None = None,
) -> GoDefinitionSnapshotIdentityV1:
    identity = validate_go_definition_generation_v1(identity)
    admission = _validated_admission(admission)
    snapshot = admission.snapshot
    if (
        not admission.active
        or snapshot.generation_id != derive_code_index_generation_id_v1(identity)
        or snapshot.provider_repository_id != identity.provider_repository_id
        or snapshot.repository_commit_sha != identity.repository_commit_sha
        or (expected is not None and snapshot != expected)
    ):
        raise PermissionError("snapshot admission does not cover definition navigation")
    return snapshot


def _assert_qualified_generation(identity: CodeIndexGenerationIdentityV1) -> None:
    if (
        identity.file_selection_policy_digest != MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1
        or identity.tree_sitter_grammar_bundle_digest != MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1
        or identity.tree_sitter_grammars != GOPLS_DEFINITION_GRAMMAR_PROFILE_V1
        or identity.chunking_policy_digest != MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1
        or identity.branch_role != "default"
        or identity.scip_indexer_matrix_digest is not None
        or identity.dependency_resolver_policy_digest != DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1
        or identity.embedding_model_digest is not None
        or identity.embedding_dimensions is not None
        or identity.graph_schema_version != 1
    ):
        raise ValueError("generation is outside the qualified Go definition matrix")
