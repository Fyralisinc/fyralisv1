"""Compose an authorized GitHub qualification into Evidence, code graph and Think stages."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection
from pydantic import ValidationError

from fyralis.app.github_code_context import GitHubCodeContextCoordinatorV1
from fyralis.app.github_repository_composition import (
    GitHubRepositoryCompositionError,
    GitHubRepositoryCompositionReceiptV1,
    GitHubRepositoryCompositionServiceV1,
)
from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.app.source_trial_github import GitHubTrialImporterV1
from fyralis.code_index import (
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    GO_GRAMMAR_ID_V1,
    MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_GRAMMAR_ID_V1,
    RUST_GRAMMAR_ID_V1,
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexIntegrityError,
    CodeIndexServiceV1,
)
from fyralis.connectors import NormalizationOutputKindV1, NormalizationOutputV1
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    AccessLabel,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.ingestion import (
    AdaptedEvidenceCommandV1,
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
    SemanticExecutionConfig,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_COMMIT = re.compile(r"^[a-f0-9]{40}$")
_STREAM = "normalized.github.local.v1"
_CAPABILITIES = frozenset({"contents", "issues", "metadata", "pull_requests"})


@dataclass(frozen=True)
class GitHubQualificationBundleV1:
    authority: TrustedGitHubAuthorityV1
    descriptor: SourceDescriptor
    code_authority: CodeIndexAuthorityV1
    identity: CodeIndexGenerationIdentityV1
    outputs: tuple[NormalizationOutputV1, ...]
    repository_id: int
    commit_sha: str


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    compose = commands.add_parser(
        "compose", help="import qualified work and build the exact-commit Level-1 graph"
    )
    compose.add_argument("--qualification-root", type=Path, required=True)
    compose.add_argument("--repository-root", type=Path, required=True)
    compose.add_argument("--database-url-env", required=True)
    compose.add_argument("--output-directory", type=Path, required=True)
    compose.add_argument("--max-observations", type=int, default=2_000_000)
    compose.add_argument("--max-evidence", type=int, default=5_000_000)
    compose.add_argument("--assimilation-batch-size", type=int, default=10)

    preflight = commands.add_parser(
        "think-preflight", help="freeze the exact ready GitHub Evidence batches"
    )
    preflight.add_argument("--qualification-root", type=Path, required=True)
    preflight.add_argument("--database-url-env", required=True)
    preflight.add_argument("--import-receipt", type=Path, required=True)
    preflight.add_argument("--import-receipt-sha256", required=True)
    preflight.add_argument("--output", type=Path, required=True)
    preflight.add_argument("--batch-size", type=int, default=10)
    preflight.add_argument("--prompt-character-limit", type=int, default=60_000)

    scripted = commands.add_parser(
        "think-scripted", help="run frozen batches through the no-change model"
    )
    scripted.add_argument("--qualification-root", type=Path, required=True)
    scripted.add_argument("--database-url-env", required=True)
    scripted.add_argument("--preflight-receipt", type=Path, required=True)
    scripted.add_argument("--preflight-receipt-sha256", required=True)
    scripted.add_argument("--output", type=Path, required=True)
    scripted.add_argument("--batch-limit", type=int, required=True)

    live = commands.add_parser(
        "think-live-codex", help="run frozen batches through the explicit Codex lane"
    )
    live.add_argument("--qualification-root", type=Path, required=True)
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
        help="disable search_code for an otherwise identical controlled comparison arm",
    )
    comparison.add_argument(
        "--require-code-context",
        action="store_true",
        help="fail the code-enabled evaluation arm unless search_code is used at least once",
    )
    live.add_argument("--output", type=Path, required=True)
    live.add_argument("--batch-limit", type=int)
    live.add_argument("--acknowledge-external-model-data-egress", action="store_true")
    live.add_argument("--acknowledge-physical-call-ceiling", type=int, required=True)
    return parser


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
        file_selection_policy_digest=MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=tuple(
            sorted((GO_GRAMMAR_ID_V1, PYTHON_GRAMMAR_ID_V1, RUST_GRAMMAR_ID_V1))
        ),
        chunking_policy_digest=MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=None,
        embedding_dimensions=None,
        graph_schema_version=1,
    )

    count = _required_positive(receipt.get("normalized_count"), "GitHub normalized count")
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


def _composition_receipt(path: Path, expected_digest: str) -> GitHubRepositoryCompositionReceiptV1:
    raw = _private_file(path, "GitHub composition receipt")
    if (
        _SHA256.fullmatch(expected_digest) is None
        or hashlib.sha256(raw).hexdigest() != expected_digest
    ):
        raise ValueError("GitHub composition receipt digest does not match")
    return GitHubRepositoryCompositionReceiptV1.model_validate_json(raw, strict=True)


def _compose(args: argparse.Namespace) -> None:
    qualification_root = _external(args.qualification_root, "GitHub qualification root")
    repository_root = _external(args.repository_root, "GitHub repository root")
    output = _external(args.output_directory, "GitHub company-trial output")
    output.mkdir(parents=True, exist_ok=True)
    output.chmod(0o700)
    bundle = load_qualification_bundle(qualification_root)
    verify_exact_checkout(repository_root, bundle.commit_sha)
    connection_factory = _connect(_database_url(args.database_url_env))
    receipt = GitHubRepositoryCompositionServiceV1(
        GitHubTrialImporterV1(connection_factory),
        CodeIndexServiceV1(connection_factory),
    ).run(
        bundle.outputs,
        repository_root=repository_root,
        authority=bundle.authority,
        code_authority=bundle.code_authority,
        active_descriptor=bundle.descriptor,
        identity=bundle.identity,
        work_receipt_path=output / "work-import-receipt.json",
        composition_receipt_path=output / "repository-composition-receipt.json",
        limits=TrialImportLimitsV1(
            max_observations=args.max_observations,
            max_evidence=args.max_evidence,
            assimilation_batch_size=args.assimilation_batch_size,
        ),
    )
    print(
        "GitHub work and code composed: "
        f"evidence={receipt.work_evidence_count} files={receipt.code_total_files} "
        f"parsed={receipt.code_parsed_files} model_calls=0"
    )


def _think_preflight(args: argparse.Namespace) -> None:
    bundle = load_qualification_bundle(
        _external(args.qualification_root, "GitHub qualification root")
    )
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
    bundle = load_qualification_bundle(
        _external(args.qualification_root, "GitHub qualification root")
    )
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
    bundle = load_qualification_bundle(
        _external(args.qualification_root, "GitHub qualification root")
    )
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
    if args.evidence_only_control:
        provider = CodexCliProvider(CodexCliConfig())
    else:
        coordinator = GitHubCodeContextCoordinatorV1(
            CodeIndexServiceV1(connection_factory),
            github_authority_reader=lambda: bundle.authority,
            code_authority_reader=lambda: bundle.code_authority,
            compositions=(composition,),
            principal=principal,
            receipt_sink=journal.append,
        )
        provider = CodexCliProvider(
            CodexCliConfig(),
            code_search_executor=coordinator.search,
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
        if args.command == "compose":
            _compose(args)
        elif args.command == "think-preflight":
            _think_preflight(args)
        elif args.command == "think-scripted":
            _think_scripted(args)
        else:
            _think_live(args)
        return 0
    except (
        OSError,
        CodeIndexIntegrityError,
        GitHubRepositoryCompositionError,
        psycopg.Error,
        TrialSourceImportError,
        ValidationError,
        ValueError,
    ):
        print("GitHub company trial failed safely")
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
