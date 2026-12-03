"""Compose an authorized GitHub qualification into Evidence, code graph and Think stages."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

import psycopg
from psycopg import Connection
from pydantic import Field, ValidationError, field_validator, model_validator

from fyralis.app.github_effective_overlay import (
    GitHubEffectiveCodeContextToolV2,
    GitHubEffectiveCodeContextV2,
    GitHubEffectiveOverlaySearchV1,
    issued_evidence_ids_for_turn_v2,
)
from fyralis.app.github_explicit_snapshot_reader import GitHubPostgresSnapshotReaderV1
from fyralis.app.github_overlay_registry import GitHubPullOverlayRegistryV1
from fyralis.app.github_pull_overlay import GitHubPullOverlaySelectorV1
from fyralis.app.github_pull_overlay_composition import (
    GitHubPullOverlayCompositionError,
    GitHubPullOverlayCompositionServiceV1,
    LocalGitExactCheckoutVerifierV1,
    PostgresGitHubPullEvidenceResolverV1,
)
from fyralis.app.github_repository_composition import (
    GitHubMultiRepositoryCompositionReceiptV1,
    GitHubMultiRepositoryCompositionServiceV1,
    GitHubRepositoryCompositionError,
    GitHubRepositoryCompositionInputV1,
    GitHubRepositoryCompositionReceiptV1,
    GitHubRepositoryCompositionServiceV1,
)
from fyralis.app.migrations import load_migration_bundle
from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
    _atomic_receipt,
)
from fyralis.app.source_trial_github import GitHubTrialImporterV1
from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    JINA_CODE_MODEL_DIGEST_V1,
    JINA_CODE_MODEL_DIMENSIONS_V1,
    CodeIndexAuthorityV1,
    CodeIndexBuildReceiptV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexIntegrityError,
    CodeIndexServiceV1,
    PinnedJinaCodeEmbedderV1,
    derive_code_index_generation_id_v1,
)
from fyralis.connectors import (
    GitHubInstallationAuthorityV1,
    GitHubPullCodeContextCustodyReceiptV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    TrialFileCustody,
)
from fyralis.connectors.runtime import TrialCustodyConflict
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    AccessLabel,
    Contract,
    EvidenceId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.ingestion import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotPayloadV1,
    TrustedGitHubAuthorityV1,
    TrustedGitHubRepositoryAccessV1,
    TrustedSourceAuthorityV1,
    adapt_github_snapshot_v1,
    deserialize_normalized_envelope,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    InlineCodeSearchExecutorV2,
    SemanticExecutionConfig,
    SemanticTurnRequest,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_COMMIT = re.compile(r"^[a-f0-9]{40}$")
_STREAM = "normalized.github.local.v1"
_CAPABILITIES = frozenset({"contents", "issues", "metadata", "pull_requests"})
_DATABASE_ENVIRONMENT = re.compile(r"^[A-Z][A-Z0-9_]{0,127}$")
_TERMINAL_JOB_STATUSES = frozenset({"succeeded", "failed", "timed_out", "cancelled"})

GitHubComposeJobStatusV1 = Literal[
    "queued", "running", "succeeded", "failed", "timed_out", "cancelled"
]


class GitHubComposeJobRequestV1(Contract):
    schema_version: Literal["github-compose-job-request-v1"] = "github-compose-job-request-v1"
    qualification_roots: tuple[str, ...]
    repository_roots: tuple[str, ...]
    database_url_environment: str
    output_directory: str
    max_observations: int = Field(ge=1)
    max_evidence: int = Field(ge=1)
    assimilation_batch_size: int = Field(ge=1)
    code_embedding_model_root: str | None
    timeout_seconds: int = Field(ge=60, le=7 * 24 * 60 * 60)
    nice_increment: int = Field(ge=0, le=19)

    @field_validator(
        "qualification_roots",
        "repository_roots",
    )
    @classmethod
    def roots_are_absolute(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or any(not Path(item).is_absolute() for item in value):
            raise ValueError("GitHub compose job roots must be nonempty absolute paths")
        return value

    @field_validator("output_directory")
    @classmethod
    def output_is_absolute(cls, value: str) -> str:
        if not Path(value).is_absolute():
            raise ValueError("GitHub compose job output must be an absolute path")
        return value

    @field_validator("code_embedding_model_root")
    @classmethod
    def model_root_is_absolute(cls, value: str | None) -> str | None:
        if value is not None and not Path(value).is_absolute():
            raise ValueError("GitHub compose job model root must be an absolute path")
        return value

    @field_validator("database_url_environment")
    @classmethod
    def database_environment_is_a_name(cls, value: str) -> str:
        if _DATABASE_ENVIRONMENT.fullmatch(value) is None:
            raise ValueError("database URL environment must be an uppercase variable name")
        return value

    @model_validator(mode="after")
    def paired_roots(self) -> GitHubComposeJobRequestV1:
        if len(self.qualification_roots) != len(self.repository_roots):
            raise ValueError("GitHub compose job roots must be paired")
        return self


class GitHubComposeEmbeddingProgressV1(Contract):
    schema_version: Literal["github-compose-embedding-progress-v1"] = (
        "github-compose-embedding-progress-v1"
    )
    provider_repository_id: int = Field(ge=1)
    generation_id: str = Field(pattern=r"^gix_v1_[a-f0-9]{64}$")
    total_chunks: int = Field(ge=0)
    reused_chunks: int = Field(ge=0)
    completed_chunks: int = Field(ge=0)
    updated_at: str

    @model_validator(mode="after")
    def progress_counts_are_coherent(self) -> GitHubComposeEmbeddingProgressV1:
        if self.reused_chunks > self.completed_chunks or self.completed_chunks > self.total_chunks:
            raise ValueError("embedding progress counts are not coherent")
        return self


class GitHubComposeJobStateV1(Contract):
    schema_version: Literal["github-compose-job-state-v1"] = "github-compose-job-state-v1"
    job_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    attempt: int = Field(ge=1)
    status: GitHubComposeJobStatusV1
    submitted_at: str
    started_at: str | None = None
    finished_at: str | None = None
    worker_pid: int | None = Field(default=None, ge=1)
    worker_start_ticks: int | None = Field(default=None, ge=0)
    child_pid: int | None = Field(default=None, ge=1)
    child_start_ticks: int | None = Field(default=None, ge=0)
    failure_kind: (
        Literal["child_exit", "deadline_exceeded", "operator_cancelled", "worker_lost"] | None
    ) = None
    embedding_progress: GitHubComposeEmbeddingProgressV1 | None = None

    @model_validator(mode="after")
    def lifecycle_is_coherent(self) -> GitHubComposeJobStateV1:
        if (self.worker_pid is None) != (self.worker_start_ticks is None):
            raise ValueError("GitHub compose job worker identity is incomplete")
        if (self.child_pid is None) != (self.child_start_ticks is None):
            raise ValueError("GitHub compose job child identity is incomplete")
        terminal = self.status in _TERMINAL_JOB_STATUSES
        if terminal and (
            self.finished_at is None or self.worker_pid is not None or self.child_pid is not None
        ):
            raise ValueError("terminal GitHub compose job state retains a live process")
        if not terminal and self.finished_at is not None:
            raise ValueError("active GitHub compose job state cannot be finished")
        if self.status == "succeeded" and self.failure_kind is not None:
            raise ValueError("successful GitHub compose job cannot report failure")
        if self.status in {"failed", "timed_out", "cancelled"} and self.failure_kind is None:
            raise ValueError("unsuccessful GitHub compose job requires a failure kind")
        return self


class GitHubOverlayReconciliationReceiptV1(Contract):
    schema_version: Literal["github-overlay-reconciliation-v1"] = "github-overlay-reconciliation-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    open_pulls: tuple[str, ...]
    retired_overlay_count: int = Field(ge=0)
    completed_at: str

    @field_validator("open_pulls")
    @classmethod
    def open_pull_inventory_is_canonical(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if value != tuple(sorted(set(value))) or any(
            re.fullmatch(r"[1-9][0-9]*:[1-9][0-9]*", item) is None for item in value
        ):
            raise ValueError("GitHub open pull inventory is invalid")
        return value


@dataclass(frozen=True)
class GitHubQualificationBundleV1:
    authority: TrustedGitHubAuthorityV1
    descriptor: SourceDescriptor
    code_authority: CodeIndexAuthorityV1
    identity: CodeIndexGenerationIdentityV1
    outputs: tuple[NormalizationOutputV1, ...]
    repository_id: int
    commit_sha: str


@dataclass(frozen=True)
class GitHubCombinedQualificationV1:
    bundles: tuple[GitHubQualificationBundleV1, ...]
    authority: TrustedGitHubAuthorityV1
    descriptor: SourceDescriptor
    code_authority: CodeIndexAuthorityV1
    outputs: tuple[NormalizationOutputV1, ...]
    repository_ids: tuple[int, ...]


def _open_pull_inventory(
    outputs: tuple[NormalizationOutputV1, ...],
) -> tuple[tuple[int, int], ...]:
    states: dict[tuple[int, int], str] = {}
    for output in outputs:
        envelope = deserialize_normalized_envelope(output.payload)
        payload = envelope.root.payload
        if not isinstance(
            payload, EvidenceSnapshotPayloadV1
        ) or not payload.source_item_key.startswith("pull-request/"):
            continue
        attributes = dict(payload.attributes)
        state = attributes.get("github_state")
        number = attributes.get("github_number")
        repository = payload.primary_object_claim.reference_value
        if (
            state not in {"open", "closed"}
            or number is None
            or not number.isascii()
            or not number.isdecimal()
            or number.startswith("0")
            or not repository.isascii()
            or not repository.isdecimal()
            or repository.startswith("0")
        ):
            raise ValueError("GitHub pull inventory contains invalid normalized identity")
        key = (int(repository), int(number))
        previous = states.setdefault(key, state)
        if previous != state:
            raise ValueError("GitHub pull inventory contains conflicting current states")
    return tuple(sorted(key for key, state in states.items() if state == "open"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    doctor = commands.add_parser(
        "doctor",
        help="verify exact local GitHub trial inputs without provider or external model calls",
    )
    doctor.add_argument("--qualification-root", type=Path, action="append", required=True)
    doctor.add_argument("--repository-root", type=Path, action="append", required=True)
    doctor.add_argument("--database-url-env", required=True)
    doctor.add_argument("--code-embedding-model-root", type=Path)

    compose = commands.add_parser(
        "compose", help="import qualified work and build the exact-commit Level-1 graph"
    )
    _add_compose_arguments(compose)
    compose.add_argument("--job-progress-file", type=Path, help=argparse.SUPPRESS)

    background = commands.add_parser(
        "compose-background",
        help="launch the exact compose path as one bounded local background job",
    )
    _add_compose_arguments(background)
    background.add_argument("--job-directory", type=Path, required=True)
    background.add_argument("--timeout-seconds", type=int, required=True)
    background.add_argument("--nice-increment", type=int, default=10)

    progressive = commands.add_parser(
        "compose-progressive-background",
        help="publish lexical code search, then launch the hybrid upgrade in the background",
    )
    progressive.add_argument("--qualification-root", type=Path, action="append", required=True)
    progressive.add_argument("--repository-root", type=Path, action="append", required=True)
    progressive.add_argument("--database-url-env", required=True)
    progressive.add_argument("--lexical-output-directory", type=Path, required=True)
    progressive.add_argument("--hybrid-output-directory", type=Path, required=True)
    progressive.add_argument("--max-observations", type=int, default=2_000_000)
    progressive.add_argument("--max-evidence", type=int, default=5_000_000)
    progressive.add_argument("--assimilation-batch-size", type=int, default=10)
    progressive.add_argument("--code-embedding-model-root", type=Path, required=True)
    progressive.add_argument("--job-directory", type=Path, required=True)
    progressive.add_argument("--timeout-seconds", type=int, required=True)
    progressive.add_argument("--nice-increment", type=int, default=10)

    for name, help_text in (
        ("compose-job-status", "read one local compose job state"),
        ("compose-job-cancel", "cancel one matching local compose process tree"),
        ("compose-job-retry", "retry one terminal local compose job"),
        ("_compose-job-worker", argparse.SUPPRESS),
    ):
        job_command = commands.add_parser(name, help=help_text)
        job_command.add_argument("--job-directory", type=Path, required=True)

    overlay = commands.add_parser(
        "compose-pr-overlay",
        help="build and register one sealed provider-free pull-request head overlay",
    )
    overlay.add_argument("--qualification-root", type=Path, required=True)
    overlay.add_argument("--acquisition-authority", type=Path, required=True)
    overlay.add_argument("--acquisition-authority-sha256", required=True)
    overlay.add_argument("--pull-custody-root", type=Path, required=True)
    overlay.add_argument("--pull-custody-receipt", type=Path, required=True)
    overlay.add_argument("--pull-custody-receipt-sha256", required=True)
    overlay.add_argument("--base-repository-root", type=Path, required=True)
    overlay.add_argument("--head-repository-root", type=Path, required=True)
    overlay.add_argument("--composition-receipt", type=Path, required=True)
    overlay.add_argument("--composition-receipt-sha256", required=True)
    overlay.add_argument("--database-url-env", required=True)
    overlay.add_argument("--output", type=Path, required=True)
    overlay.add_argument("--overlay-output", type=Path, required=True)
    overlay.add_argument("--code-embedding-model-root", type=Path)

    preflight = commands.add_parser(
        "think-preflight", help="freeze the exact ready GitHub Evidence batches"
    )
    preflight.add_argument("--qualification-root", type=Path, action="append", required=True)
    preflight.add_argument("--database-url-env", required=True)
    preflight.add_argument("--import-receipt", type=Path, required=True)
    preflight.add_argument("--import-receipt-sha256", required=True)
    preflight.add_argument("--output", type=Path, required=True)
    preflight.add_argument("--batch-size", type=int, default=10)
    preflight.add_argument("--prompt-character-limit", type=int, default=60_000)

    scripted = commands.add_parser(
        "think-scripted", help="run frozen batches through the no-change model"
    )
    scripted.add_argument("--qualification-root", type=Path, action="append", required=True)
    scripted.add_argument("--database-url-env", required=True)
    scripted.add_argument("--preflight-receipt", type=Path, required=True)
    scripted.add_argument("--preflight-receipt-sha256", required=True)
    scripted.add_argument("--output", type=Path, required=True)
    scripted.add_argument("--batch-limit", type=int, required=True)

    live = commands.add_parser(
        "think-live-codex", help="run frozen batches through the explicit Codex lane"
    )
    live.add_argument("--qualification-root", type=Path, action="append", required=True)
    live.add_argument("--database-url-env", required=True)
    live.add_argument("--preflight-receipt", type=Path, required=True)
    live.add_argument("--preflight-receipt-sha256", required=True)
    live.add_argument("--composition-receipt", type=Path, required=True)
    live.add_argument("--composition-receipt-sha256", required=True)
    live.add_argument("--code-context-journal", type=Path, required=True)
    comparison = live.add_mutually_exclusive_group()
    comparison.add_argument(
        "--evidence-only-control",
        action="store_true",
        help="disable search_code_v2 for an otherwise identical controlled comparison arm",
    )
    comparison.add_argument(
        "--require-code-context",
        action="store_true",
        help="fail the code-enabled evaluation arm unless search_code_v2 is used at least once",
    )
    live.add_argument("--output", type=Path, required=True)
    live.add_argument("--batch-limit", type=int)
    live.add_argument("--acknowledge-external-model-data-egress", action="store_true")
    live.add_argument("--acknowledge-physical-call-ceiling", type=int, required=True)
    live.add_argument("--code-embedding-model-root", type=Path)
    return parser


def _add_compose_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--qualification-root", type=Path, action="append", required=True)
    parser.add_argument("--repository-root", type=Path, action="append", required=True)
    parser.add_argument("--database-url-env", required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--max-observations", type=int, default=2_000_000)
    parser.add_argument("--max-evidence", type=int, default=5_000_000)
    parser.add_argument("--assimilation-batch-size", type=int, default=10)
    parser.add_argument("--code-embedding-model-root", type=Path)


def _external(path: Path, label: str) -> Path:
    if not path.is_absolute():
        raise ValueError(f"{label} must be absolute")
    resolved = path.resolve()
    if resolved == REPOSITORY_ROOT or REPOSITORY_ROOT in resolved.parents:
        raise ValueError(f"{label} must be outside the repository")
    return resolved


def _private_file(path: Path, label: str) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError(f"{label} is missing or has broad permissions")
    raw = path.read_bytes()
    if not raw or len(raw) > 16 * 1024 * 1024:
        raise ValueError(f"{label} size is invalid")
    return raw


def _json_object(raw: bytes, label: str) -> dict[str, Any]:
    def pairs(values: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in values:
            if key in result:
                raise ValueError(f"{label} contains duplicate JSON members")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=pairs)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} is not valid JSON") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _required_object(value: object, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} is invalid")
    return value


def _required_text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is invalid")
    return value


def _required_positive(value: object, label: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"{label} is invalid")
    return value


def _required_nonnegative(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} is invalid")
    return value


def load_qualification_bundle(root: Path) -> GitHubQualificationBundleV1:
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("GitHub qualification root must be an absolute directory")
    receipt = _json_object(
        _private_file(root / "qualification-receipt.json", "GitHub qualification receipt"),
        "GitHub qualification receipt",
    )
    if receipt.get("schema_version") != "github-live-qualification-v1":
        raise ValueError("GitHub qualification receipt version is unsupported")
    authority_value = _required_object(receipt.get("authority"), "GitHub authority")
    repository_value = _required_object(receipt.get("repository"), "GitHub repository")
    claims = _required_object(receipt.get("claims"), "GitHub qualification claims")
    expected_false_claims = {
        "github_write",
        "model_egress",
        "think_activation",
        "database_write",
        "production_qualified",
    }
    if set(claims) != expected_false_claims or any(
        claims.get(name) is not False for name in expected_false_claims
    ):
        raise ValueError("GitHub qualification receipt contains an unsafe claim")

    tenant_id = TenantId(_required_text(authority_value.get("tenant_id"), "GitHub tenant"))
    source_instance_id = SourceInstanceId(
        _required_text(authority_value.get("source_instance_id"), "GitHub source instance")
    )
    connector_installation_id = _required_text(
        authority_value.get("connector_installation_id"), "GitHub connector installation"
    )
    generation = _required_positive(
        authority_value.get("installation_generation"), "GitHub installation generation"
    )
    repository_id = _required_positive(repository_value.get("repository_id"), "GitHub repository")
    repository_ids = authority_value.get("repository_ids")
    if repository_ids != [repository_id]:
        raise ValueError("GitHub qualification must cover exactly the reported Repository")
    permissions = authority_value.get("permissions")
    if not isinstance(permissions, list) or permissions != sorted(_CAPABILITIES):
        raise ValueError("GitHub qualification permissions do not match the read-only profile")
    commit_sha = _required_text(repository_value.get("commit_sha"), "GitHub commit")
    if _COMMIT.fullmatch(commit_sha) is None or repository_value.get("tree_truncated") is not False:
        raise ValueError("GitHub qualification does not contain a complete exact commit tree")

    access = AccessLabel(
        tenant_id=tenant_id,
        required_compartments=frozenset({f"github.repository:{repository_id}"}),
    )
    authority = TrustedGitHubAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=tenant_id,
            source_instance_id=source_instance_id,
            connector_installation_id=connector_installation_id,
            installation_generation=generation,
            source_type="github",
        ),
        allowed_repository_ids=(repository_id,),
        accepted_repository_access=(
            TrustedGitHubRepositoryAccessV1(repository_id=repository_id, access=access),
        ),
    )
    descriptor = SourceDescriptor(
        source_instance_id=source_instance_id,
        tenant_id=tenant_id,
        descriptor_version=1,
        source_type="github",
        semantic_role="github work history",
        authority_notes="exact selected GitHub App Repository",
        freshness_notes="sealed bounded GitHub qualification capture",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    code_authority = CodeIndexAuthorityV1(
        active=True,
        tenant_id=tenant_id,
        source_instance_id=source_instance_id,
        connector_installation_id=connector_installation_id,
        installation_generation=generation,
        allowed_repository_ids=(repository_id,),
    )
    identity = CodeIndexGenerationIdentityV1(
        tenant_id=tenant_id,
        source_instance_id=source_instance_id,
        installation_generation=generation,
        provider_repository_id=repository_id,
        repository_commit_sha=commit_sha,
        branch_role="default",
        file_selection_policy_digest=COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=COCOINDEX_GRAMMAR_PROFILE_V1,
        chunking_policy_digest=COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=None,
        embedding_dimensions=None,
        graph_schema_version=1,
    )

    count = _required_nonnegative(receipt.get("normalized_count"), "GitHub normalized count")
    digests = receipt.get("normalized_digests")
    if (
        not isinstance(digests, list)
        or len(digests) != count
        or digests != sorted(set(digests))
        or any(not isinstance(item, str) or _SHA256.fullmatch(item) is None for item in digests)
    ):
        raise ValueError("GitHub normalized digest inventory is invalid")
    normalized_root = root / "normalized"
    if normalized_root.is_symlink() or not normalized_root.is_dir():
        raise ValueError("GitHub normalized artifact directory is missing")
    stored = {path.name for path in normalized_root.iterdir()}
    expected = {f"{digest}.json" for digest in digests}
    if stored != expected:
        raise ValueError("GitHub qualification has unexpected normalized artifacts")
    outputs: list[NormalizationOutputV1] = []
    for digest in digests:
        payload = _private_file(normalized_root / f"{digest}.json", "GitHub normalized artifact")
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError("GitHub normalized artifact digest does not match")
        envelope = deserialize_normalized_envelope(payload)
        adapted = adapt_github_snapshot_v1(
            envelope,
            authority=authority,
            active_descriptor=descriptor,
        )
        if not isinstance(adapted, AdaptedEvidenceCommandV1):
            raise ValueError("GitHub normalized artifact is not valid under current authority")
        outputs.append(
            NormalizationOutputV1(
                stream_name=_STREAM,
                kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                message_key=adapted.command_basis_digest,
                payload=payload,
            )
        )
    return GitHubQualificationBundleV1(
        authority=authority,
        descriptor=descriptor,
        code_authority=code_authority,
        identity=identity,
        outputs=tuple(outputs),
        repository_id=repository_id,
        commit_sha=commit_sha,
    )


def combine_qualification_bundles(
    bundles: tuple[GitHubQualificationBundleV1, ...],
) -> GitHubCombinedQualificationV1:
    if not bundles:
        raise ValueError("GitHub company trial requires at least one qualification")
    ordered = tuple(sorted(bundles, key=lambda item: item.repository_id))
    repository_ids = tuple(item.repository_id for item in ordered)
    if repository_ids != tuple(sorted(set(repository_ids))):
        raise ValueError("GitHub qualifications must have unique Repository IDs")
    first = ordered[0]
    installation = first.authority.installation
    for item in ordered[1:]:
        if item.authority.installation != installation:
            raise ValueError("GitHub qualifications do not share one installation authority")
        if item.descriptor != first.descriptor:
            raise ValueError("GitHub qualifications do not share one source descriptor")
    accesses = tuple(
        access
        for item in ordered
        for access in item.authority.accepted_repository_access
        if access.repository_id == item.repository_id
    )
    authority = TrustedGitHubAuthorityV1(
        installation=installation,
        allowed_repository_ids=repository_ids,
        accepted_repository_access=accesses,
    )
    code_authority = CodeIndexAuthorityV1(
        active=True,
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        allowed_repository_ids=repository_ids,
    )
    return GitHubCombinedQualificationV1(
        bundles=ordered,
        authority=authority,
        descriptor=first.descriptor,
        code_authority=code_authority,
        outputs=tuple(output for item in ordered for output in item.outputs),
        repository_ids=repository_ids,
    )


def _combined_qualification(roots: list[Path]) -> GitHubCombinedQualificationV1:
    return combine_qualification_bundles(
        tuple(
            load_qualification_bundle(_external(root, "GitHub qualification root"))
            for root in roots
        )
    )


def verify_exact_checkout(repository_root: Path, expected_commit: str) -> str:
    if _COMMIT.fullmatch(expected_commit) is None:
        raise ValueError("expected GitHub commit is invalid")
    if (
        not repository_root.is_absolute()
        or repository_root.is_symlink()
        or not repository_root.is_dir()
    ):
        raise ValueError("GitHub repository root must be an absolute directory")

    def git(*arguments: str) -> str:
        try:
            result = subprocess.run(
                ["git", "-C", str(repository_root), *arguments],
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError("GitHub repository checkout could not be verified") from error
        return result.stdout.strip()

    if Path(git("rev-parse", "--show-toplevel")).resolve() != repository_root.resolve():
        raise ValueError("GitHub repository root is not the checkout root")
    head = git("rev-parse", "--verify", "HEAD")
    if head != expected_commit:
        raise ValueError("GitHub checkout is not at the exact qualified commit")
    if git("status", "--porcelain=v1", "--untracked-files=all"):
        raise ValueError("GitHub code graph requires a clean checkout")
    return head


def _database_url(reference: str) -> str:
    value = os.environ.get(reference)
    if not value:
        raise ValueError("configured database environment variable is absent or blank")
    return value


def _connect(database_url: str) -> Callable[[], Connection[Any]]:
    return lambda: psycopg.connect(database_url)


class _CodeEmbeddingModelV1(Protocol):
    model_digest: str
    dimensions: int

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


_EmbeddingProgressSink = Callable[[CodeIndexGenerationIdentityV1, int, int, int], None]


class _EmbeddingCodeIndexBuilderV1:
    def __init__(
        self,
        service: CodeIndexServiceV1,
        embedding_model: _CodeEmbeddingModelV1,
        progress: _EmbeddingProgressSink | None = None,
    ) -> None:
        self._service = service
        self._embedding_model = embedding_model
        self._progress = progress

    def build(
        self,
        root: Path,
        *,
        identity: CodeIndexGenerationIdentityV1,
        authority: CodeIndexAuthorityV1,
        promote_default: bool = True,
    ) -> CodeIndexBuildReceiptV1:
        progress = self._progress
        return self._service.build(
            root,
            identity=identity,
            authority=authority,
            embedding_model=self._embedding_model,
            embedding_progress=(
                None
                if progress is None
                else lambda total, reused, completed: progress(identity, total, reused, completed)
            ),
            promote_default=promote_default,
        )

    def promote_default_generations(
        self,
        identities: tuple[CodeIndexGenerationIdentityV1, ...],
        *,
        authority: CodeIndexAuthorityV1,
    ) -> None:
        self._service.promote_default_generations(identities, authority=authority)


def _embedding_identity(
    identity: CodeIndexGenerationIdentityV1, *, enabled: bool
) -> CodeIndexGenerationIdentityV1:
    if not enabled:
        return identity
    return CodeIndexGenerationIdentityV1.model_validate(
        identity.model_copy(
            update={
                "embedding_model_digest": JINA_CODE_MODEL_DIGEST_V1,
                "embedding_dimensions": JINA_CODE_MODEL_DIMENSIONS_V1,
            }
        ).model_dump(mode="python"),
        strict=True,
    )


def _code_embedding_model(model_root: Path | None) -> _CodeEmbeddingModelV1 | None:
    if model_root is None:
        return None
    if not model_root.is_absolute() or model_root.is_symlink() or not model_root.is_dir():
        raise ValueError(
            "GitHub code embedding model root must be an absolute nonsymlink directory"
        )
    root = _external(model_root, "GitHub code embedding model root")
    try:
        return PinnedJinaCodeEmbedderV1(root)
    except RuntimeError as error:
        raise ValueError("pinned GitHub code embedding runtime is unavailable") from error


def _code_index_builder(
    connection_factory: Callable[[], Connection[Any]],
    embedding_model: _CodeEmbeddingModelV1 | None,
    progress: _EmbeddingProgressSink | None = None,
) -> CodeIndexServiceV1 | _EmbeddingCodeIndexBuilderV1:
    service = CodeIndexServiceV1(connection_factory)
    return (
        service
        if embedding_model is None
        else _EmbeddingCodeIndexBuilderV1(service, embedding_model, progress)
    )


class _PrivateJsonlJournal:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.parent.chmod(0o700)
        if path.exists() and (path.is_symlink() or path.stat().st_mode & 0o077):
            raise ValueError("GitHub code-context journal has unsafe permissions")

    def append(self, value: object) -> None:
        payload = value.model_dump(mode="json") if hasattr(value, "model_dump") else value
        line = (
            json.dumps(
                payload,
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            + b"\n"
        )
        if len(line) > 256 * 1024:
            raise ValueError("GitHub code-context receipt exceeds its size bound")
        flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        with self._lock:
            descriptor = os.open(self._path, flags, 0o600)
            try:
                view = memoryview(line)
                while view:
                    written = os.write(descriptor, view)
                    if written <= 0:
                        raise OSError("GitHub code-context journal write made no progress")
                    view = view[written:]
                os.fsync(descriptor)
            finally:
                os.close(descriptor)


def _composition_receipt(
    path: Path, expected_digest: str
) -> GitHubRepositoryCompositionReceiptV1 | GitHubMultiRepositoryCompositionReceiptV1:
    raw = _private_file(path, "GitHub composition receipt")
    if (
        _SHA256.fullmatch(expected_digest) is None
        or hashlib.sha256(raw).hexdigest() != expected_digest
    ):
        raise ValueError("GitHub composition receipt digest does not match")
    value = _json_object(raw, "GitHub composition receipt")
    if value.get("schema_version") == "github-multi-repository-composition-v1":
        return GitHubMultiRepositoryCompositionReceiptV1.model_validate_json(raw, strict=True)
    return GitHubRepositoryCompositionReceiptV1.model_validate_json(raw, strict=True)


def _exact_contract_file(path: Path, expected_digest: str, label: str) -> bytes:
    raw = _private_file(path, label)
    if (
        _SHA256.fullmatch(expected_digest) is None
        or hashlib.sha256(raw).hexdigest() != expected_digest
    ):
        raise ValueError(f"{label} digest does not match")
    return raw


def _github_evidence_repository_ids(
    connection_factory: Callable[[], Connection[Any]],
    bundle: GitHubCombinedQualificationV1,
) -> dict[EvidenceId, int]:
    installation = bundle.authority.installation
    with connection_factory() as connection, connection.transaction():
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        rows = connection.execute(
            """SELECT item.evidence_id, work.captured_primary_reference
               FROM evidence.items AS item
               JOIN evidence.route_outbox AS route
                 ON route.tenant_id=item.tenant_id AND route.evidence_id=item.evidence_id
               JOIN ingestion.grounding_readiness_work AS work
                 ON work.tenant_id=route.tenant_id AND work.route_event_id=route.event_id
               WHERE item.tenant_id=%s AND item.source_instance_id=%s
                 AND work.primary_object_claim->>'claim_kind'='source_grounded_primary_object'
                 AND work.primary_object_claim->>'object_kind'='repository'
                 AND work.primary_object_claim->>'reference_namespace'='github.repository.id'
                 AND work.primary_object_claim->>'reference_value'=work.captured_primary_reference
               ORDER BY item.evidence_sequence""",
            (str(installation.tenant_id), str(installation.source_instance_id)),
        ).fetchall()
    result: dict[EvidenceId, int] = {}
    for evidence_id_value, repository_value in rows:
        evidence_id = EvidenceId(str(evidence_id_value))
        repository_id = int(repository_value)
        if repository_id not in bundle.authority.allowed_repository_ids:
            raise PermissionError("GitHub Evidence references a Repository outside current access")
        existing = result.get(evidence_id)
        if existing is not None and existing != repository_id:
            raise PermissionError("GitHub Evidence has conflicting Repository authority")
        result[evidence_id] = repository_id
    if not result:
        raise ValueError("GitHub V2 code context requires imported Evidence")
    return result


def _v2_code_search_factory(
    connection_factory: Callable[[], Connection[Any]],
    *,
    bundle: GitHubCombinedQualificationV1,
    composition: GitHubRepositoryCompositionReceiptV1 | GitHubMultiRepositoryCompositionReceiptV1,
    principal: PrincipalContext,
    embedding_model: _CodeEmbeddingModelV1 | None = None,
) -> Callable[[SemanticTurnRequest], InlineCodeSearchExecutorV2]:
    code_products = (
        (composition,)
        if isinstance(composition, GitHubRepositoryCompositionReceiptV1)
        else composition.repositories
    )
    if embedding_model is not None and any(
        not item.code_embedding_enabled or not item.code_embedding_complete
        for item in code_products
    ):
        raise ValueError("hybrid code search requires complete vectors for every Repository")
    evidence_repository_ids = _github_evidence_repository_ids(connection_factory, bundle)
    registry = GitHubPullOverlayRegistryV1(connection_factory)
    overlays = registry.active_overlays(bundle.code_authority)
    selector = GitHubPullOverlaySelectorV1(
        github_authority_reader=lambda: bundle.authority,
        code_authority_reader=lambda: bundle.code_authority,
        principal=principal,
        evidence_repository_ids=evidence_repository_ids,
        default_compositions=(composition,)
        if isinstance(composition, GitHubRepositoryCompositionReceiptV1)
        else composition,
        overlays=overlays,
        pull_base_identities=registry.active_pull_base_identities(bundle.code_authority),
    )
    context = GitHubEffectiveCodeContextV2(
        selector=selector,
        search=GitHubEffectiveOverlaySearchV1(
            GitHubPostgresSnapshotReaderV1(
                CodeIndexServiceV1(connection_factory),
                authority_reader=lambda: bundle.code_authority,
                embedding_model=embedding_model,
            )
        ),
        semantic_search_enabled=embedding_model is not None,
    )
    known_evidence_ids = tuple(evidence_repository_ids)

    def for_turn(request: SemanticTurnRequest) -> InlineCodeSearchExecutorV2:
        issued = issued_evidence_ids_for_turn_v2(request, known_evidence_ids)
        return GitHubEffectiveCodeContextToolV2(
            context,
            issued_evidence_ids=issued,
        ).search

    return for_turn


def _compose(args: argparse.Namespace) -> None:
    input_bundles = tuple(
        load_qualification_bundle(_external(root, "GitHub qualification root"))
        for root in args.qualification_root
    )
    input_repository_roots = tuple(
        _external(item, "GitHub repository root") for item in args.repository_root
    )
    if len(input_repository_roots) != len(input_bundles):
        raise ValueError("GitHub qualification and repository-root counts differ")
    for repository_root, bundle in zip(input_repository_roots, input_bundles, strict=True):
        verify_exact_checkout(repository_root, bundle.commit_sha)
    roots_by_repository = {
        bundle.repository_id: root
        for bundle, root in zip(input_bundles, input_repository_roots, strict=True)
    }
    combined = combine_qualification_bundles(input_bundles)
    repository_roots = tuple(roots_by_repository[item] for item in combined.repository_ids)
    output = _external(args.output_directory, "GitHub company-trial output")
    output.mkdir(parents=True, exist_ok=True)
    output.chmod(0o700)
    overlay_reconciliation_path = output / "overlay-reconciliation-receipt.json"
    if overlay_reconciliation_path.exists():
        raise ValueError("GitHub overlay reconciliation receipt already exists")
    connection_factory = _connect(_database_url(args.database_url_env))
    embedding_model = _code_embedding_model(args.code_embedding_model_root)
    embedding_progress = _embedding_progress_sink(getattr(args, "job_progress_file", None))
    identities_by_repository = {
        bundle.repository_id: _embedding_identity(
            bundle.identity,
            enabled=embedding_model is not None,
        )
        for bundle in combined.bundles
    }
    service = GitHubRepositoryCompositionServiceV1(
        GitHubTrialImporterV1(connection_factory),
        _code_index_builder(connection_factory, embedding_model, embedding_progress),
    )
    limits = TrialImportLimitsV1(
        max_observations=args.max_observations,
        max_evidence=args.max_evidence,
        assimilation_batch_size=args.assimilation_batch_size,
    )
    receipt: GitHubRepositoryCompositionReceiptV1 | GitHubMultiRepositoryCompositionReceiptV1
    if len(combined.bundles) == 1:
        bundle = combined.bundles[0]
        receipt = service.run(
            bundle.outputs,
            repository_root=repository_roots[0],
            authority=bundle.authority,
            code_authority=bundle.code_authority,
            active_descriptor=bundle.descriptor,
            identity=identities_by_repository[bundle.repository_id],
            work_receipt_path=output / "work-import-receipt.json",
            composition_receipt_path=output / "repository-composition-receipt.json",
            limits=limits,
        )
    else:
        receipt = GitHubMultiRepositoryCompositionServiceV1(
            GitHubTrialImporterV1(connection_factory),
            _code_index_builder(connection_factory, embedding_model, embedding_progress),
        ).run(
            combined.outputs,
            repositories=tuple(
                GitHubRepositoryCompositionInputV1(
                    root,
                    identities_by_repository[bundle.repository_id],
                )
                for root, bundle in zip(repository_roots, combined.bundles, strict=True)
            ),
            authority=combined.authority,
            code_authority=combined.code_authority,
            active_descriptor=combined.descriptor,
            work_receipt_path=output / "work-import-receipt.json",
            composition_receipt_path=output / "repository-composition-receipt.json",
            limits=limits,
        )
    open_pulls = _open_pull_inventory(combined.outputs)
    retired_overlays = GitHubPullOverlayRegistryV1(connection_factory).reconcile(
        combined.code_authority,
        open_pulls=open_pulls,
    )
    _atomic_receipt(
        overlay_reconciliation_path,
        GitHubOverlayReconciliationReceiptV1(
            tenant_id=combined.code_authority.tenant_id,
            source_instance_id=combined.code_authority.source_instance_id,
            connector_installation_id=combined.code_authority.connector_installation_id,
            installation_generation=combined.code_authority.installation_generation,
            open_pulls=tuple(f"{repository}:{pull}" for repository, pull in open_pulls),
            retired_overlay_count=retired_overlays,
            completed_at=_now(),
        ),
    )
    code_total_files = (
        receipt.code_total_files
        if isinstance(receipt, GitHubRepositoryCompositionReceiptV1)
        else sum(item.code_total_files for item in receipt.repositories)
    )
    code_parsed_files = (
        receipt.code_parsed_files
        if isinstance(receipt, GitHubRepositoryCompositionReceiptV1)
        else sum(item.code_parsed_files for item in receipt.repositories)
    )
    print(
        "GitHub work and code composed: "
        f"evidence={receipt.work_evidence_count} files={code_total_files} "
        f"parsed={code_parsed_files} retired_overlays={retired_overlays} "
        f"hybrid_search={embedding_model is not None} model_calls=0"
    )


def _doctor(args: argparse.Namespace) -> dict[str, object]:
    input_bundles = tuple(
        load_qualification_bundle(_external(root, "GitHub qualification root"))
        for root in args.qualification_root
    )
    input_repository_roots = tuple(
        _external(item, "GitHub repository root") for item in args.repository_root
    )
    if len(input_repository_roots) != len(input_bundles):
        raise ValueError("GitHub qualification and repository-root counts differ")
    for repository_root, bundle in zip(input_repository_roots, input_bundles, strict=True):
        verify_exact_checkout(repository_root, bundle.commit_sha)
    combined = combine_qualification_bundles(input_bundles)
    connection_factory = _connect(_database_url(args.database_url_env))
    migration_bundle = load_migration_bundle()
    expected_migrations = {
        (component.name, migration): migration_bundle.file_digests[migration]
        for component in migration_bundle.components
        for migration in component.migrations
    }
    with connection_factory() as connection, connection.transaction():
        connection.execute("SET TRANSACTION READ ONLY")
        applied_rows = connection.execute(
            """SELECT component, migration_id, checksum
               FROM fyralis_migrations.applied_migrations"""
        ).fetchall()
        vector = connection.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()
    applied_migrations = {
        (str(component), str(migration)): str(checksum)
        for component, migration, checksum in applied_rows
    }
    if applied_migrations != expected_migrations:
        raise ValueError("GitHub company-trial database does not match the migration bundle")
    if vector != ("0.8.6",):
        raise ValueError("GitHub company-trial database has an unqualified pgvector version")
    embedding_model = _code_embedding_model(args.code_embedding_model_root)
    return {
        "schema_version": "github-company-trial-doctor-v1",
        "status": "ready",
        "tenant_id": str(combined.authority.installation.tenant_id),
        "source_instance_id": str(combined.authority.installation.source_instance_id),
        "installation_generation": combined.authority.installation.installation_generation,
        "repository_count": len(combined.bundles),
        "repository_commits": {
            str(bundle.repository_id): bundle.commit_sha for bundle in combined.bundles
        },
        "database_ready": True,
        "migration_set_digest": migration_bundle.migration_set_digest,
        "pgvector_version": vector[0],
        "requested_code_search_mode": "hybrid" if embedding_model is not None else "lexical",
        "github_requests": 0,
        "external_model_calls": 0,
    }


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _new_job_state(
    *,
    job_id: str,
    attempt: int,
    status: GitHubComposeJobStatusV1,
    worker_pid: int | None,
    worker_start_ticks: int | None,
    child_pid: int | None = None,
    child_start_ticks: int | None = None,
    failure_kind: Literal["child_exit", "deadline_exceeded", "operator_cancelled", "worker_lost"]
    | None = None,
) -> GitHubComposeJobStateV1:
    timestamp = _now()
    return GitHubComposeJobStateV1(
        job_id=job_id,
        attempt=attempt,
        status=status,
        submitted_at=timestamp,
        started_at=timestamp if status == "running" else None,
        finished_at=timestamp if status in _TERMINAL_JOB_STATUSES else None,
        worker_pid=worker_pid,
        worker_start_ticks=worker_start_ticks,
        child_pid=child_pid,
        child_start_ticks=child_start_ticks,
        failure_kind=failure_kind,
    )


def _write_job_contract(path: Path, value: Contract, *, replace: bool) -> None:
    raw = (
        json.dumps(
            value.model_dump(mode="json"),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    if path.is_symlink():
        raise ValueError("GitHub compose job contract cannot be a symbolic link")
    if path.exists() and not replace:
        if path.read_bytes() != raw:
            raise ValueError("GitHub compose job contract path already contains different bytes")
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _embedding_progress_sink(path: Path | None) -> _EmbeddingProgressSink | None:
    if path is None:
        return None
    target = _external(path, "GitHub compose embedding progress")
    if (
        not target.parent.is_dir()
        or target.parent.is_symlink()
        or target.parent.stat().st_mode & 0o077
    ):
        raise ValueError("GitHub compose embedding progress parent custody is invalid")

    def report(
        identity: CodeIndexGenerationIdentityV1,
        total: int,
        reused: int,
        completed: int,
    ) -> None:
        _write_job_contract(
            target,
            GitHubComposeEmbeddingProgressV1(
                provider_repository_id=identity.provider_repository_id,
                generation_id=derive_code_index_generation_id_v1(identity),
                total_chunks=total,
                reused_chunks=reused,
                completed_chunks=completed,
                updated_at=_now(),
            ),
            replace=True,
        )

    return report


def _validated_job_directory(path: Path, *, must_exist: bool) -> Path:
    if not path.is_absolute() or path.is_symlink():
        raise ValueError("GitHub compose job directory must be an absolute nonsymlink path")
    resolved = path.resolve()
    if resolved == REPOSITORY_ROOT or REPOSITORY_ROOT in resolved.parents:
        raise ValueError("GitHub compose job directory must be outside the repository")
    if must_exist:
        if not resolved.is_dir() or resolved.stat().st_mode & 0o077:
            raise ValueError("GitHub compose job directory is missing or has broad permissions")
    elif resolved.exists():
        raise ValueError("GitHub compose job directory already exists")
    return resolved


def _load_job_request(job_directory: Path) -> GitHubComposeJobRequestV1:
    path = job_directory / "request.json"
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_mode & 0o077
        or path.stat().st_size > 256 * 1024
    ):
        raise ValueError("GitHub compose job request custody is invalid")
    return GitHubComposeJobRequestV1.model_validate_json(path.read_bytes(), strict=True)


def _load_job_state(job_directory: Path) -> GitHubComposeJobStateV1:
    path = job_directory / "state.json"
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_mode & 0o077
        or path.stat().st_size > 64 * 1024
    ):
        raise ValueError("GitHub compose job state custody is invalid")
    return GitHubComposeJobStateV1.model_validate_json(path.read_bytes(), strict=True)


def _load_job_progress(
    job_directory: Path, attempt: int
) -> GitHubComposeEmbeddingProgressV1 | None:
    path = job_directory / f"progress-{attempt}.json"
    if not path.exists():
        return None
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_mode & 0o077
        or path.stat().st_size > 64 * 1024
    ):
        raise ValueError("GitHub compose embedding progress custody is invalid")
    return GitHubComposeEmbeddingProgressV1.model_validate_json(path.read_bytes(), strict=True)


def _process_start_ticks(pid: int) -> int:
    raw = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    try:
        value = raw.rsplit(")", 1)[1].split()[19]
        ticks = int(value)
    except (IndexError, ValueError) as error:
        raise ValueError("local process identity is unavailable") from error
    if ticks < 0:
        raise ValueError("local process identity is invalid")
    return ticks


def _process_matches(pid: int, start_ticks: int) -> bool:
    try:
        return _process_start_ticks(pid) == start_ticks
    except (OSError, ValueError):
        return False


def _compose_job_request(args: argparse.Namespace) -> GitHubComposeJobRequestV1:
    qualifications = tuple(
        str(_external(path, "GitHub qualification root")) for path in args.qualification_root
    )
    repositories = tuple(
        str(_external(path, "GitHub repository root")) for path in args.repository_root
    )
    model_root = (
        None
        if args.code_embedding_model_root is None
        else str(_external(args.code_embedding_model_root, "GitHub code embedding model root"))
    )
    request = GitHubComposeJobRequestV1(
        qualification_roots=qualifications,
        repository_roots=repositories,
        database_url_environment=args.database_url_env,
        output_directory=str(_external(args.output_directory, "GitHub company-trial output")),
        max_observations=args.max_observations,
        max_evidence=args.max_evidence,
        assimilation_batch_size=args.assimilation_batch_size,
        code_embedding_model_root=model_root,
        timeout_seconds=args.timeout_seconds,
        nice_increment=args.nice_increment,
    )
    _database_url(request.database_url_environment)
    return request


def _compose_command(
    request: GitHubComposeJobRequestV1, *, progress_path: Path | None = None
) -> list[str]:
    command = [sys.executable, str(Path(__file__).resolve()), "compose"]
    for qualification, repository in zip(
        request.qualification_roots, request.repository_roots, strict=True
    ):
        command.extend(("--qualification-root", qualification))
        command.extend(("--repository-root", repository))
    command.extend(
        (
            "--database-url-env",
            request.database_url_environment,
            "--output-directory",
            request.output_directory,
            "--max-observations",
            str(request.max_observations),
            "--max-evidence",
            str(request.max_evidence),
            "--assimilation-batch-size",
            str(request.assimilation_batch_size),
        )
    )
    if request.code_embedding_model_root is not None:
        command.extend(("--code-embedding-model-root", request.code_embedding_model_root))
    if progress_path is not None:
        command.extend(("--job-progress-file", str(progress_path)))
    return command


def _spawn_job_worker(job_directory: Path) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "_compose-job-worker",
            "--job-directory",
            str(job_directory),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )


def _launch_background_compose(args: argparse.Namespace) -> GitHubComposeJobStateV1:
    job_directory = _validated_job_directory(args.job_directory, must_exist=False)
    request = _compose_job_request(args)
    job_directory.mkdir(parents=True, mode=0o700)
    job_directory.chmod(0o700)
    _write_job_contract(job_directory / "request.json", request, replace=False)
    initial = _new_job_state(
        job_id=secrets.token_hex(16),
        attempt=1,
        status="queued",
        worker_pid=None,
        worker_start_ticks=None,
    )
    _write_job_contract(job_directory / "state.json", initial, replace=False)
    process = _spawn_job_worker(job_directory)
    try:
        start_ticks = _process_start_ticks(process.pid)
    except (OSError, ValueError):
        process.terminate()
        raise ValueError("GitHub compose worker did not expose a stable process identity") from None
    queued = initial.model_copy(
        update={"worker_pid": process.pid, "worker_start_ticks": start_ticks}
    )
    queued = GitHubComposeJobStateV1.model_validate(queued.model_dump(mode="python"), strict=True)
    _write_job_contract(job_directory / "state.json", queued, replace=True)
    return queued


def _compose_progressive_background(args: argparse.Namespace) -> GitHubComposeJobStateV1:
    lexical_output = _external(args.lexical_output_directory, "GitHub lexical company-trial output")
    hybrid_output = _external(args.hybrid_output_directory, "GitHub hybrid company-trial output")
    if lexical_output == hybrid_output:
        raise ValueError("GitHub lexical and hybrid outputs must be separate")

    shared = vars(args)
    lexical_args = argparse.Namespace(
        **{
            **shared,
            "output_directory": lexical_output,
            "code_embedding_model_root": None,
            "job_progress_file": None,
        }
    )
    _compose(lexical_args)

    hybrid_args = argparse.Namespace(
        **{
            **shared,
            "output_directory": hybrid_output,
        }
    )
    return _launch_background_compose(hybrid_args)


def _await_worker_registration(job_directory: Path) -> GitHubComposeJobStateV1:
    deadline = time.monotonic() + 5.0
    pid = os.getpid()
    ticks = _process_start_ticks(pid)
    while time.monotonic() < deadline:
        state = _load_job_state(job_directory)
        if state.worker_pid == pid and state.worker_start_ticks == ticks:
            return state
        time.sleep(0.01)
    raise ValueError("GitHub compose worker registration timed out")


def _terminal_job_state(
    state: GitHubComposeJobStateV1,
    *,
    status: Literal["succeeded", "failed", "timed_out", "cancelled"],
    failure_kind: Literal["child_exit", "deadline_exceeded", "operator_cancelled", "worker_lost"]
    | None,
) -> GitHubComposeJobStateV1:
    return GitHubComposeJobStateV1.model_validate(
        state.model_copy(
            update={
                "status": status,
                "finished_at": _now(),
                "worker_pid": None,
                "worker_start_ticks": None,
                "child_pid": None,
                "child_start_ticks": None,
                "failure_kind": failure_kind,
            }
        ).model_dump(mode="python"),
        strict=True,
    )


def _run_compose_job_worker(job_directory: Path) -> int:
    job_directory = _validated_job_directory(job_directory, must_exist=True)
    request = _load_job_request(job_directory)
    state = _await_worker_registration(job_directory)
    if state.status != "queued":
        raise ValueError("GitHub compose worker requires queued state")
    _database_url(request.database_url_environment)
    os.nice(request.nice_increment)
    running = GitHubComposeJobStateV1.model_validate(
        state.model_copy(update={"status": "running", "started_at": _now()}).model_dump(
            mode="python"
        ),
        strict=True,
    )
    _write_job_contract(job_directory / "state.json", running, replace=True)
    process = subprocess.Popen(
        _compose_command(request, progress_path=job_directory / f"progress-{state.attempt}.json"),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=False,
        close_fds=True,
    )
    child_ticks = _process_start_ticks(process.pid)
    running = GitHubComposeJobStateV1.model_validate(
        running.model_copy(
            update={"child_pid": process.pid, "child_start_ticks": child_ticks}
        ).model_dump(mode="python"),
        strict=True,
    )
    _write_job_contract(job_directory / "state.json", running, replace=True)
    try:
        return_code = process.wait(timeout=request.timeout_seconds)
    except subprocess.TimeoutExpired:
        previous_handler = signal.signal(signal.SIGTERM, signal.SIG_IGN)
        try:
            os.killpg(os.getpgrp(), signal.SIGTERM)
        finally:
            signal.signal(signal.SIGTERM, previous_handler)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            if _process_matches(process.pid, child_ticks):
                os.kill(process.pid, signal.SIGKILL)
        terminal = _terminal_job_state(
            running, status="timed_out", failure_kind="deadline_exceeded"
        )
        _write_job_contract(job_directory / "state.json", terminal, replace=True)
        return 78
    current = _load_job_state(job_directory)
    if current.status == "cancelled":
        return 78
    terminal = _terminal_job_state(
        running,
        status="succeeded" if return_code == 0 else "failed",
        failure_kind=None if return_code == 0 else "child_exit",
    )
    _write_job_contract(job_directory / "state.json", terminal, replace=True)
    return 0 if return_code == 0 else 78


def _job_status(
    job_directory: Path, *, include_embedding_progress: bool = True
) -> GitHubComposeJobStateV1:
    job_directory = _validated_job_directory(job_directory, must_exist=True)
    state = _load_job_state(job_directory)
    if (
        state.status not in _TERMINAL_JOB_STATUSES
        and state.worker_pid is not None
        and state.worker_start_ticks is not None
        and not _process_matches(state.worker_pid, state.worker_start_ticks)
    ):
        if (
            state.child_pid is not None
            and state.child_start_ticks is not None
            and _process_matches(state.child_pid, state.child_start_ticks)
        ):
            with suppress(ProcessLookupError):
                os.kill(state.child_pid, signal.SIGTERM)
        state = _terminal_job_state(state, status="failed", failure_kind="worker_lost")
        _write_job_contract(job_directory / "state.json", state, replace=True)
    progress = (
        _load_job_progress(job_directory, state.attempt) if include_embedding_progress else None
    )
    if progress is None:
        return state
    return GitHubComposeJobStateV1.model_validate(
        state.model_copy(update={"embedding_progress": progress}).model_dump(mode="python"),
        strict=True,
    )


def _cancel_job(job_directory: Path) -> GitHubComposeJobStateV1:
    job_directory = _validated_job_directory(job_directory, must_exist=True)
    state = _job_status(job_directory, include_embedding_progress=False)
    if state.status in _TERMINAL_JOB_STATUSES:
        raise ValueError("only an active GitHub compose job can be cancelled")
    terminal = _terminal_job_state(state, status="cancelled", failure_kind="operator_cancelled")
    _write_job_contract(job_directory / "state.json", terminal, replace=True)
    if (
        state.worker_pid is not None
        and state.worker_start_ticks is not None
        and _process_matches(state.worker_pid, state.worker_start_ticks)
    ):
        with suppress(ProcessLookupError):
            os.killpg(state.worker_pid, signal.SIGTERM)
    return terminal


def _retry_job(job_directory: Path) -> GitHubComposeJobStateV1:
    job_directory = _validated_job_directory(job_directory, must_exist=True)
    request = _load_job_request(job_directory)
    previous = _job_status(job_directory, include_embedding_progress=False)
    if previous.status not in _TERMINAL_JOB_STATUSES:
        raise ValueError("only a terminal GitHub compose job can be retried")
    _database_url(request.database_url_environment)
    queued = _new_job_state(
        job_id=previous.job_id,
        attempt=previous.attempt + 1,
        status="queued",
        worker_pid=None,
        worker_start_ticks=None,
    )
    _write_job_contract(job_directory / "state.json", queued, replace=True)
    process = _spawn_job_worker(job_directory)
    try:
        start_ticks = _process_start_ticks(process.pid)
    except (OSError, ValueError):
        process.terminate()
        failed = _terminal_job_state(queued, status="failed", failure_kind="worker_lost")
        _write_job_contract(job_directory / "state.json", failed, replace=True)
        raise ValueError("GitHub compose worker did not expose a stable process identity") from None
    queued = GitHubComposeJobStateV1.model_validate(
        queued.model_copy(
            update={"worker_pid": process.pid, "worker_start_ticks": start_ticks}
        ).model_dump(mode="python"),
        strict=True,
    )
    _write_job_contract(job_directory / "state.json", queued, replace=True)
    return queued


def _print_job_state(state: GitHubComposeJobStateV1) -> None:
    print(state.model_dump_json())


def _compose_pr_overlay(args: argparse.Namespace) -> None:
    bundle = load_qualification_bundle(
        _external(args.qualification_root, "GitHub qualification root")
    )
    acquisition = GitHubInstallationAuthorityV1.model_validate_json(
        _exact_contract_file(
            _external(args.acquisition_authority, "GitHub acquisition authority"),
            args.acquisition_authority_sha256,
            "GitHub acquisition authority",
        ),
        strict=True,
    )
    custody_receipt = GitHubPullCodeContextCustodyReceiptV1.model_validate_json(
        _exact_contract_file(
            _external(args.pull_custody_receipt, "GitHub pull custody receipt"),
            args.pull_custody_receipt_sha256,
            "GitHub pull custody receipt",
        ),
        strict=True,
    )
    composition = _composition_receipt(
        _external(args.composition_receipt, "GitHub composition receipt"),
        args.composition_receipt_sha256,
    )
    if not isinstance(composition, GitHubRepositoryCompositionReceiptV1):
        raise ValueError("GitHub PR overlay requires one Repository composition receipt")
    if composition.provider_repository_id != bundle.repository_id:
        raise ValueError("GitHub PR overlay qualification and composition differ")
    connection_factory = _connect(_database_url(args.database_url_env))
    embedding_model = _code_embedding_model(args.code_embedding_model_root)
    registry = GitHubPullOverlayRegistryV1(connection_factory)
    result = GitHubPullOverlayCompositionServiceV1(
        index_builder=_code_index_builder(connection_factory, embedding_model),
        overlay_registry=registry,
        evidence_resolver=PostgresGitHubPullEvidenceResolverV1(connection_factory),
        checkout_verifier=LocalGitExactCheckoutVerifierV1(),
    ).run(
        TrialFileCustody(_external(args.pull_custody_root, "GitHub pull custody root")),
        custody_receipt=custody_receipt,
        acquisition_authority=acquisition,
        github_authority_reader=lambda: bundle.authority,
        code_authority_reader=lambda: bundle.code_authority,
        default_composition=composition,
        base_identity=_embedding_identity(
            bundle.identity,
            enabled=embedding_model is not None,
        ),
        base_checkout_root=_external(args.base_repository_root, "GitHub base checkout"),
        head_checkout_root=_external(args.head_repository_root, "GitHub head checkout"),
        receipt_path=_external(args.output, "GitHub pull overlay receipt"),
    )
    matches = tuple(
        overlay
        for overlay in registry.active_overlays(bundle.code_authority)
        if overlay.provider_repository_id == result.provider_repository_id
        and overlay.pull_number == result.pull_number
        and overlay.head_generation_id == result.head_generation_id
    )
    if len(matches) != 1:
        raise ValueError("GitHub pull overlay registration cannot be exported exactly")
    _atomic_receipt(
        _external(args.overlay_output, "GitHub pull overlay contract"),
        matches[0],
    )
    print(
        "GitHub PR overlay composed: "
        f"pull={result.pull_number} changed_paths={len(result.changed_paths)} "
        f"indexed_head_paths={len(result.indexed_head_paths)} "
        f"hybrid_search={embedding_model is not None} model_calls=0"
    )


def _think_preflight(args: argparse.Namespace) -> None:
    bundle = _combined_qualification(args.qualification_root)
    output = _external(args.output, "GitHub Think preflight receipt")
    TrialThinkPlannerV1(_connect(_database_url(args.database_url_env))).freeze(
        _external(args.import_receipt, "GitHub import receipt"),
        args.import_receipt_sha256,
        TrialThinkControlsV1(
            assimilation_batch_size=args.batch_size,
            rendered_prompt_character_limit=args.prompt_character_limit,
            semantic_config=SemanticExecutionConfig(
                prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
                protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
            ),
        ),
        output,
        github_authority=bundle.authority,
    )
    print("GitHub Think preflight written: content_logged=false model_calls=0")


def _think_scripted(args: argparse.Namespace) -> None:
    bundle = _combined_qualification(args.qualification_root)
    receipt = TrialScriptedThinkControllerV1(_connect(_database_url(args.database_url_env))).run(
        _external(args.preflight_receipt, "GitHub Think preflight receipt"),
        args.preflight_receipt_sha256,
        _external(args.output, "GitHub scripted Think receipt"),
        batch_limit=args.batch_limit,
        github_authority=bundle.authority,
    )
    print(
        "GitHub scripted Think complete: "
        f"batches={receipt.completed_batches} external_model_calls=0"
    )


def _think_live(args: argparse.Namespace) -> None:
    bundle = _combined_qualification(args.qualification_root)
    connection_factory = _connect(_database_url(args.database_url_env))
    composition = _composition_receipt(
        _external(args.composition_receipt, "GitHub composition receipt"),
        args.composition_receipt_sha256,
    )
    journal = _PrivateJsonlJournal(
        _external(args.code_context_journal, "GitHub code-context journal")
    )
    principal = PrincipalContext(
        tenant_id=bundle.authority.installation.tenant_id,
        principal_id=PrincipalId("source-trial-live-think"),
        compartments=frozenset(
            item
            for access in bundle.authority.accepted_repository_access
            for item in access.access.required_compartments
        ),
        policy_version=1,
    )
    embedding_model = _code_embedding_model(args.code_embedding_model_root)
    if args.evidence_only_control:
        if embedding_model is not None:
            raise ValueError("evidence-only control cannot configure code embeddings")
        provider = CodexCliProvider(CodexCliConfig())
    else:
        code_search_factory = _v2_code_search_factory(
            connection_factory,
            bundle=bundle,
            composition=composition,
            principal=principal,
            embedding_model=embedding_model,
        )
        provider = CodexCliProvider(
            CodexCliConfig(),
            code_search_v2_executor_factory=code_search_factory,
            code_context_receipt_sink=journal.append,
            require_code_search=args.require_code_context,
        )
    receipt = TrialLiveThinkControllerV1(
        connection_factory,
        config=provider.config,
        model=provider,
    ).run(
        _external(args.preflight_receipt, "GitHub Think preflight receipt"),
        args.preflight_receipt_sha256,
        _external(args.output, "GitHub live Think receipt"),
        data_egress_acknowledged=args.acknowledge_external_model_data_egress,
        acknowledged_physical_call_ceiling=args.acknowledge_physical_call_ceiling,
        batch_limit=args.batch_limit,
        github_authority=bundle.authority,
    )
    print(
        "GitHub live Think complete: "
        f"batches={receipt.completed_batches} model_calls={receipt.model_calls_external}"
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "doctor":
            print(json.dumps(_doctor(args), sort_keys=True, separators=(",", ":")))
        elif args.command == "compose":
            _compose(args)
        elif args.command == "compose-background":
            state = _launch_background_compose(args)
            _print_job_state(state)
        elif args.command == "compose-progressive-background":
            state = _compose_progressive_background(args)
            _print_job_state(state)
        elif args.command == "compose-job-status":
            _print_job_state(_job_status(args.job_directory))
        elif args.command == "compose-job-cancel":
            _print_job_state(_cancel_job(args.job_directory))
        elif args.command == "compose-job-retry":
            _print_job_state(_retry_job(args.job_directory))
        elif args.command == "_compose-job-worker":
            return _run_compose_job_worker(args.job_directory)
        elif args.command == "compose-pr-overlay":
            _compose_pr_overlay(args)
        elif args.command == "think-preflight":
            _think_preflight(args)
        elif args.command == "think-scripted":
            _think_scripted(args)
        elif args.command == "think-live-codex":
            _think_live(args)
        else:
            raise ValueError("unsupported GitHub company-trial command")
        return 0
    except (
        OSError,
        CodeIndexIntegrityError,
        GitHubPullOverlayCompositionError,
        GitHubRepositoryCompositionError,
        psycopg.Error,
        TrialSourceImportError,
        TrialCustodyConflict,
        ValidationError,
        ValueError,
    ):
        print("GitHub company trial failed safely")
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
