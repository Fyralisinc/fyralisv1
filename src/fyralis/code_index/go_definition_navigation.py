"""Disabled exact-commit Go definition-navigation core.

The service returns point locations only. It does not create graph edges, persist answers, launch
an analyzer, or expose source bodies.
"""

import hashlib
import threading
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
    derive_code_index_generation_id_v1,
)
from fyralis.foundation import Contract

GOPLS_DEFINITION_TOOL_NAME_V1 = "gopls"
GOPLS_DEFINITION_TOOL_VERSION_V1 = "v0.16.2"
GOPLS_DEFINITION_TOOL_BINARY_SHA256_V1 = (
    "671e294bbb52b0aa4880600f017d029cdc22410b3d7dc1f53daf78636568a21a"
)
GOPLS_DEFINITION_CONFIGURATION_SHA256_V1 = (
    "676470aac60ad85f53eeea95fd167edd7358a12b0d4e64d8ddca74f73f5e095b"
)
GOPLS_DEFINITION_REPOSITORY_ID_V1 = 986979814
GOPLS_DEFINITION_REPOSITORY_FULL_NAME_V1 = "alpenlabs/gnark"
GOPLS_DEFINITION_COMMIT_SHA_V1 = "56ce84b08e0e53c3e6324fc51bf5220c7c1f224e"
GOPLS_DEFINITION_TIMEOUT_MS_V1 = 2_000
GOPLS_DEFINITION_MAX_IN_FLIGHT_V1 = 2
GOPLS_DEFINITION_GRAMMAR_PROFILE_V1 = tuple(
    sorted((GO_GRAMMAR_ID_V1, PYTHON_GRAMMAR_ID_V1, RUST_GRAMMAR_ID_V1))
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
    ) -> None:
        self._session = session
        self._authority_reader = authority_reader
        self._slots = threading.BoundedSemaphore(GOPLS_DEFINITION_MAX_IN_FLIGHT_V1)

    @staticmethod
    def expected_cache_key(identity: CodeIndexGenerationIdentityV1) -> str:
        identity = _validated_identity(identity)
        _assert_qualified_generation(identity)
        analyzer_key = lsp_session_cache_key_v1(
            language="go",
            tool_name=GOPLS_DEFINITION_TOOL_NAME_V1,
            tool_version=GOPLS_DEFINITION_TOOL_VERSION_V1,
            tool_binary_sha256=GOPLS_DEFINITION_TOOL_BINARY_SHA256_V1,
            repository_id=identity.provider_repository_id,
            full_name=GOPLS_DEFINITION_REPOSITORY_FULL_NAME_V1,
            commit_sha=identity.repository_commit_sha,
            configuration_sha256=GOPLS_DEFINITION_CONFIGURATION_SHA256_V1,
        )
        generation_id = derive_code_index_generation_id_v1(identity)
        return hashlib.sha256(
            b"fyralis-go-definition-session-v1\x00"
            + analyzer_key.encode("ascii")
            + b"\x00"
            + generation_id.encode("ascii")
        ).hexdigest()

    def navigate(
        self,
        *,
        identity: CodeIndexGenerationIdentityV1,
        query: GoDefinitionQueryV1,
    ) -> GoDefinitionLocationV1 | None:
        identity = _validated_identity(identity)
        _assert_qualified_generation(identity)
        query = _validated_query(query)
        if query.generation_id != derive_code_index_generation_id_v1(identity):
            raise ValueError("definition query generation does not match exact identity")
        expected_cache_key = self.expected_cache_key(identity)
        self._assert_session_identity(expected_cache_key)
        self._assert_authority(identity)
        if not self._slots.acquire(timeout=GOPLS_DEFINITION_TIMEOUT_MS_V1 / 1000):
            raise TimeoutError("definition navigation concurrency wait timed out")
        try:
            self._assert_session_identity(expected_cache_key)
            self._assert_authority(identity)
            try:
                answers = self._session.definition(query, timeout_ms=GOPLS_DEFINITION_TIMEOUT_MS_V1)
            except TimeoutError:
                self._session.restart_after_timeout(expected_cache_key_sha256=expected_cache_key)
                self._assert_session_identity(expected_cache_key)
                self._assert_authority(identity)
                answers = self._session.definition(query, timeout_ms=GOPLS_DEFINITION_TIMEOUT_MS_V1)
        finally:
            self._slots.release()
        self._assert_session_identity(expected_cache_key)
        self._assert_authority(identity)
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
        authority = _validated_authority(self._authority_reader())
        if (
            not authority.active
            or authority.tenant_id != identity.tenant_id
            or authority.source_instance_id != identity.source_instance_id
            or authority.installation_generation != identity.installation_generation
            or identity.provider_repository_id not in authority.allowed_repository_ids
        ):
            raise PermissionError("code-index authority does not cover definition navigation")


def _validated_identity(value: CodeIndexGenerationIdentityV1) -> CodeIndexGenerationIdentityV1:
    if type(value) is not CodeIndexGenerationIdentityV1:
        raise TypeError("definition navigation requires exact generation identity")
    return CodeIndexGenerationIdentityV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _validated_query(value: GoDefinitionQueryV1) -> GoDefinitionQueryV1:
    if type(value) is not GoDefinitionQueryV1:
        raise TypeError("definition navigation requires exact query")
    return GoDefinitionQueryV1.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_authority(value: CodeIndexAuthorityV1) -> CodeIndexAuthorityV1:
    if type(value) is not CodeIndexAuthorityV1:
        raise TypeError("definition navigation requires exact code-index authority")
    return CodeIndexAuthorityV1.model_validate(value.model_dump(mode="python"), strict=True)


def _assert_qualified_generation(identity: CodeIndexGenerationIdentityV1) -> None:
    if (
        identity.provider_repository_id != GOPLS_DEFINITION_REPOSITORY_ID_V1
        or identity.repository_commit_sha != GOPLS_DEFINITION_COMMIT_SHA_V1
        or identity.file_selection_policy_digest
        != MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1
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
