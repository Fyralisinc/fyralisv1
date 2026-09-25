"""Disabled-by-default, isolated execution boundary for candidate SCIP indexes."""

import hashlib
import json
import os
import re
import resource
import shutil
import signal
import stat
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator

from fyralis.code_index.gopls_process import WorkspaceTreeLimitsV1, workspace_tree_sha256_v1
from fyralis.code_index.scip import (
    ScipEnrichmentModeV1,
    ScipEnrichmentPolicyV1,
)
from fyralis.foundation import Contract

SCIP_SANDBOX_BINARY_V1 = Path("/usr/bin/bwrap")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")


class ScipRunStatusV1(StrEnum):
    DISABLED = "disabled"
    COMPLETE = "complete"


class ScipRunnerLimitsV1(Contract):
    schema_version: Literal["scip-runner-limits-v1"] = "scip-runner-limits-v1"
    timeout_seconds: int = 900
    cpu_seconds: int = 900
    max_memory_bytes: int = 4 * 1024 * 1024 * 1024
    max_process_output_bytes: int = 8 * 1024 * 1024
    max_index_bytes: int = 512 * 1024 * 1024
    max_json_bytes: int = 1024 * 1024 * 1024
    max_workspace_files: int = 500_000
    max_workspace_file_bytes: int = 512 * 1024 * 1024
    max_workspace_bytes: int = 64 * 1024 * 1024 * 1024

    @field_validator(
        "timeout_seconds",
        "cpu_seconds",
        "max_memory_bytes",
        "max_process_output_bytes",
        "max_index_bytes",
        "max_json_bytes",
        "max_workspace_files",
        "max_workspace_file_bytes",
        "max_workspace_bytes",
    )
    @classmethod
    def limits_are_positive(cls, value: int) -> int:
        if type(value) is not int or value < 1:
            raise ValueError("SCIP runner limits must be positive integers")
        return value

    @model_validator(mode="after")
    def limits_have_hard_ceilings(self) -> "ScipRunnerLimitsV1":
        ceilings = {
            "timeout_seconds": 86_400,
            "cpu_seconds": 86_400,
            "max_memory_bytes": 256 * 1024 * 1024 * 1024,
            "max_process_output_bytes": 128 * 1024 * 1024,
            "max_index_bytes": 16 * 1024 * 1024 * 1024,
            "max_json_bytes": 16 * 1024 * 1024 * 1024,
            "max_workspace_files": 10_000_000,
            "max_workspace_file_bytes": 16 * 1024 * 1024 * 1024,
            "max_workspace_bytes": 10 * 1024 * 1024 * 1024 * 1024,
        }
        if any(getattr(self, name) > ceiling for name, ceiling in ceilings.items()):
            raise ValueError("SCIP runner limit exceeds its hard ceiling")
        return self


class ScipRunnerInvocationV1(Contract):
    schema_version: Literal["scip-runner-invocation-v1"] = "scip-runner-invocation-v1"
    language: str
    indexer_arguments: tuple[str, ...]

    @field_validator("language")
    @classmethod
    def language_is_canonical(cls, value: str) -> str:
        if not value or value != value.strip() or value.casefold() != value:
            raise ValueError("SCIP invocation language must be canonical lowercase")
        return value

    @field_validator("indexer_arguments")
    @classmethod
    def arguments_are_safe_strings(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or any(not item or "\x00" in item or "\n" in item for item in value):
            raise ValueError("SCIP indexer arguments must be nonempty single-line strings")
        return value

    @model_validator(mode="after")
    def writes_the_only_admitted_index_path(self) -> "ScipRunnerInvocationV1":
        if "/state/index.scip" not in self.indexer_arguments:
            raise ValueError("SCIP invocation must name the fixed output path /state/index.scip")
        return self


class ScipRunReceiptV1(Contract):
    schema_version: Literal["scip-run-receipt-v1"] = "scip-run-receipt-v1"
    status: ScipRunStatusV1
    language: str
    indexer_matrix_digest: str | None = None
    invocation_sha256: str | None = None
    workspace_tree_sha256: str | None = None
    indexer_binary_sha256: str | None = None
    scip_cli_binary_sha256: str | None = None
    lint_clean: bool = False
    index_sha256: str | None = None
    index_bytes: int = 0
    json_sha256: str | None = None
    json_bytes: int = 0

    @field_validator("language")
    @classmethod
    def language_is_canonical(cls, value: str) -> str:
        if re.fullmatch(r"[a-z][a-z0-9_+.-]*", value) is None:
            raise ValueError("SCIP receipt language must be a canonical lowercase identifier")
        return value

    @field_validator(
        "indexer_matrix_digest",
        "invocation_sha256",
        "workspace_tree_sha256",
        "indexer_binary_sha256",
        "scip_cli_binary_sha256",
        "index_sha256",
        "json_sha256",
    )
    @classmethod
    def optional_digest_is_sha256(cls, value: str | None) -> str | None:
        if value is not None and _SHA256.fullmatch(value) is None:
            raise ValueError("SCIP receipt digest must be lowercase SHA-256")
        return value

    @model_validator(mode="after")
    def status_and_artifacts_are_coherent(self) -> "ScipRunReceiptV1":
        digests = (
            self.indexer_matrix_digest,
            self.invocation_sha256,
            self.workspace_tree_sha256,
            self.indexer_binary_sha256,
            self.scip_cli_binary_sha256,
            self.index_sha256,
            self.json_sha256,
        )
        if self.status is ScipRunStatusV1.DISABLED:
            if any(value is not None for value in digests):
                raise ValueError("disabled SCIP receipt cannot claim artifact digests")
            if self.lint_clean or self.index_bytes != 0 or self.json_bytes != 0:
                raise ValueError("disabled SCIP receipt cannot claim completed artifacts")
        elif (
            any(value is None for value in digests)
            or self.lint_clean is not True
            or self.index_bytes < 1
            or self.json_bytes < 1
        ):
            raise ValueError("complete SCIP receipt requires clean nonempty bound artifacts")
        return self


@dataclass(frozen=True)
class ScipRunArtifactV1:
    receipt: ScipRunReceiptV1
    scip_bytes: bytes | None
    json_bytes: bytes | None


@dataclass(frozen=True)
class ScipProcessResultV1:
    returncode: int
    stdout: bytes
    stderr: bytes


ScipProcessRunnerV1 = Callable[[tuple[str, ...], int, int], ScipProcessResultV1]


def build_scip_sandbox_command_v1(
    *,
    executable_guest_path: str,
    arguments: tuple[str, ...],
    workspace_path: Path,
    state_path: Path,
    indexer_path: Path,
    scip_cli_path: Path,
    writable_state: bool = True,
) -> tuple[str, ...]:
    if executable_guest_path not in {"/tool/indexer", "/tool/scip"}:
        raise ValueError("SCIP sandbox executable is unsupported")
    state_mount = "--bind" if writable_state else "--ro-bind"
    return (
        str(SCIP_SANDBOX_BINARY_V1),
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--cap-drop",
        "ALL",
        "--ro-bind",
        "/usr",
        "/usr",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib64",
        "/lib64",
        "--ro-bind",
        str(indexer_path),
        "/tool/indexer",
        "--ro-bind",
        str(scip_cli_path),
        "/tool/scip",
        "--ro-bind",
        str(workspace_path),
        "/workspace",
        state_mount,
        str(state_path),
        "/state",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
        "--setenv",
        "HOME",
        "/state/home",
        "--setenv",
        "PATH",
        "/usr/bin:/bin",
        "--chdir",
        "/workspace",
        executable_guest_path,
        *arguments,
    )


def run_scip_indexer_v1(
    *,
    policy: ScipEnrichmentPolicyV1,
    invocation: ScipRunnerInvocationV1,
    workspace_path: Path,
    state_parent: Path,
    indexer_path: Path,
    scip_cli_path: Path,
    limits: ScipRunnerLimitsV1 | None = None,
    process_runner: ScipProcessRunnerV1 | None = None,
) -> ScipRunArtifactV1:
    policy = _exact_contract(policy, ScipEnrichmentPolicyV1, context="SCIP policy")
    invocation = _exact_contract(
        invocation, ScipRunnerInvocationV1, context="SCIP runner invocation"
    )
    if policy.mode is ScipEnrichmentModeV1.DISABLED:
        return ScipRunArtifactV1(
            receipt=ScipRunReceiptV1(
                status=ScipRunStatusV1.DISABLED,
                language=invocation.language,
            ),
            scip_bytes=None,
            json_bytes=None,
        )
    limits = (
        ScipRunnerLimitsV1()
        if limits is None
        else _exact_contract(limits, ScipRunnerLimitsV1, context="SCIP runner limits")
    )
    matrix = policy.indexer_matrix
    if matrix is None:  # Contract validation makes this unreachable; retain fail-closed typing.
        raise ValueError("qualified SCIP requires an indexer matrix")
    matching = tuple(item for item in matrix.entries if item.language == invocation.language)
    if len(matching) != 1:
        raise ValueError("qualified SCIP matrix does not own the invocation language")
    spec = matching[0]
    if spec.requires_build_environment:
        raise ValueError("SCIP build-environment mounts are not qualified by this runner version")

    workspace_path = _input_directory(workspace_path, context="workspace")
    state_parent = _private_state_parent(state_parent)
    indexer_path = _executable(indexer_path, context="indexer binary")
    scip_cli_path = _executable(scip_cli_path, context="SCIP CLI binary")
    indexer_digest = _sha256_file(indexer_path)
    cli_digest = _sha256_file(scip_cli_path)
    if indexer_digest != spec.runner_artifact_sha256:
        raise ValueError("SCIP indexer binary digest does not match the matrix")
    if cli_digest != spec.scip_cli_artifact_sha256:
        raise ValueError("SCIP CLI binary digest does not match the matrix")
    workspace_limits = WorkspaceTreeLimitsV1(
        max_files=limits.max_workspace_files,
        max_file_bytes=limits.max_workspace_file_bytes,
        max_total_bytes=limits.max_workspace_bytes,
    )
    workspace_digest = workspace_tree_sha256_v1(workspace_path, limits=workspace_limits)
    invocation_digest = _contract_digest(invocation, domain=b"fyralis-scip-invocation-v1\x00")
    runner = process_runner
    if runner is None:

        def default_runner(
            command: tuple[str, ...], timeout: int, output: int
        ) -> ScipProcessResultV1:
            return _run_process(
                command,
                timeout_seconds=timeout,
                output_limit=output,
                limits=limits,
            )

        runner = default_runner

    run_root = Path(tempfile.mkdtemp(prefix="scip-v1-", dir=state_parent))
    run_root.chmod(0o700)
    state_path = run_root / "state"
    tool_path = run_root / "tools"
    state_path.mkdir(mode=0o700)
    (state_path / "home").mkdir(mode=0o700)
    tool_path.mkdir(mode=0o700)
    indexer_snapshot = tool_path / "indexer"
    cli_snapshot = tool_path / "scip"
    try:
        shutil.copyfile(indexer_path, indexer_snapshot, follow_symlinks=False)
        shutil.copyfile(scip_cli_path, cli_snapshot, follow_symlinks=False)
        indexer_snapshot.chmod(0o500)
        cli_snapshot.chmod(0o500)
        if _sha256_file(indexer_snapshot) != indexer_digest:
            raise ValueError("SCIP indexer changed while creating its private snapshot")
        if _sha256_file(cli_snapshot) != cli_digest:
            raise ValueError("SCIP CLI changed while creating its private snapshot")
        index_command = build_scip_sandbox_command_v1(
            executable_guest_path="/tool/indexer",
            arguments=invocation.indexer_arguments,
            workspace_path=workspace_path,
            state_path=state_path,
            indexer_path=indexer_snapshot,
            scip_cli_path=cli_snapshot,
        )
        indexed = runner(index_command, limits.timeout_seconds, limits.max_process_output_bytes)
        _require_process_success(indexed, stage="SCIP indexer")
        index_path = state_path / "index.scip"
        index_bytes = _bounded_file(index_path, limits.max_index_bytes, context="SCIP index")
        if workspace_tree_sha256_v1(workspace_path, limits=workspace_limits) != workspace_digest:
            raise ValueError("workspace changed during SCIP indexing")

        lint_command = build_scip_sandbox_command_v1(
            executable_guest_path="/tool/scip",
            arguments=("lint", "/state/index.scip"),
            workspace_path=workspace_path,
            state_path=state_path,
            indexer_path=indexer_snapshot,
            scip_cli_path=cli_snapshot,
            writable_state=False,
        )
        linted = runner(lint_command, limits.timeout_seconds, limits.max_process_output_bytes)
        if linted.returncode != 0:
            raise RuntimeError("SCIP lint failed")

        print_command = build_scip_sandbox_command_v1(
            executable_guest_path="/tool/scip",
            arguments=("print", "/state/index.scip"),
            workspace_path=workspace_path,
            state_path=state_path,
            indexer_path=indexer_snapshot,
            scip_cli_path=cli_snapshot,
            writable_state=False,
        )
        printed = runner(print_command, limits.timeout_seconds, limits.max_json_bytes)
        _require_process_success(printed, stage="SCIP JSON conversion")
        if len(printed.stdout) > limits.max_json_bytes:
            raise ValueError("SCIP JSON exceeds configured byte limit")
        try:
            decoded = json.loads(printed.stdout, object_pairs_hook=_reject_duplicate_keys)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("SCIP JSON conversion returned invalid JSON") from error
        if not isinstance(decoded, dict):
            raise ValueError("SCIP JSON conversion must return an object")
        canonical_json = json.dumps(
            decoded,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        if len(canonical_json) > limits.max_json_bytes:
            raise ValueError("canonical SCIP JSON exceeds configured byte limit")
        return ScipRunArtifactV1(
            receipt=ScipRunReceiptV1(
                status=ScipRunStatusV1.COMPLETE,
                language=invocation.language,
                indexer_matrix_digest=policy.indexer_matrix_digest,
                invocation_sha256=invocation_digest,
                workspace_tree_sha256=workspace_digest,
                indexer_binary_sha256=indexer_digest,
                scip_cli_binary_sha256=cli_digest,
                lint_clean=True,
                index_sha256=hashlib.sha256(index_bytes).hexdigest(),
                index_bytes=len(index_bytes),
                json_sha256=hashlib.sha256(canonical_json).hexdigest(),
                json_bytes=len(canonical_json),
            ),
            scip_bytes=index_bytes,
            json_bytes=canonical_json,
        )
    finally:
        shutil.rmtree(run_root, ignore_errors=True)


def _run_process(
    command: tuple[str, ...],
    *,
    timeout_seconds: int,
    output_limit: int,
    limits: ScipRunnerLimitsV1,
) -> ScipProcessResultV1:
    def constrain() -> None:
        os.setsid()
        resource.setrlimit(resource.RLIMIT_CPU, (limits.cpu_seconds, limits.cpu_seconds))
        resource.setrlimit(
            resource.RLIMIT_AS,
            (limits.max_memory_bytes, limits.max_memory_bytes),
        )
        file_limit = max(output_limit, limits.max_index_bytes)
        resource.setrlimit(resource.RLIMIT_FSIZE, (file_limit, file_limit))

    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                close_fds=True,
                preexec_fn=constrain,
            )
        except OSError as error:
            raise RuntimeError("SCIP process could not start") from error
        try:
            returncode = process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired as error:
            with suppress_process_lookup():
                os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                with suppress_process_lookup():
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            raise TimeoutError("SCIP process timed out") from error
        stdout.seek(0)
        stderr.seek(0)
        stdout_bytes = stdout.read(output_limit + 1)
        stderr_bytes = stderr.read(output_limit + 1)
        if len(stdout_bytes) > output_limit or len(stderr_bytes) > output_limit:
            raise RuntimeError("SCIP process output exceeded configured byte limit")
        return ScipProcessResultV1(returncode, stdout_bytes, stderr_bytes)


class suppress_process_lookup:
    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool:
        return isinstance(exc, ProcessLookupError)


def _require_process_success(result: ScipProcessResultV1, *, stage: str) -> None:
    if type(result) is not ScipProcessResultV1:
        raise TypeError("SCIP process runner returned an unsupported result")
    if result.returncode != 0:
        raise RuntimeError(f"{stage} failed")


def _bounded_file(path: Path, limit: int, *, context: str) -> bytes:
    try:
        details = path.stat(follow_symlinks=False)
    except OSError as error:
        raise RuntimeError(f"{context} was not produced") from error
    if not stat.S_ISREG(details.st_mode):
        raise ValueError(f"{context} must be a regular file")
    if details.st_size > limit:
        raise ValueError(f"{context} exceeds configured byte limit")
    return path.read_bytes()


def _input_directory(path: Path, *, context: str) -> Path:
    if not path.is_absolute() or path.is_symlink() or not path.is_dir():
        raise ValueError(f"{context} must be an absolute non-link directory")
    return path.resolve(strict=True)


def _private_state_parent(path: Path) -> Path:
    path = _input_directory(path, context="state parent")
    if path.stat().st_mode & 0o077:
        raise ValueError("state parent must not be accessible by group or other")
    return path


def _executable(path: Path, *, context: str) -> Path:
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError(f"{context} must be an absolute non-link file")
    if not os.access(path, os.X_OK):
        raise ValueError(f"{context} must be executable")
    return path.resolve(strict=True)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"SCIP JSON contains duplicate key: {key}")
        result[key] = value
    return result


def _contract_digest(value: Contract, *, domain: bytes) -> str:
    encoded = json.dumps(
        value.model_dump(mode="json"),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(domain + encoded).hexdigest()


def _exact_contract[ContractT: Contract](
    value: object, expected: type[ContractT], *, context: str
) -> ContractT:
    if type(value) is not expected:
        raise TypeError(f"{context} requires exact {expected.__name__}")
    return expected.model_validate(value.model_dump(mode="python"), strict=True)
