from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from fyralis.entity_resolution.types import (
    LLMEntityResolutionOutput,
    LLMEntityResolutionRequest,
)

_MODEL = "gpt-5.6-luna"
_PROMPT_VERSION = "fyralis-er-codex-luna-v1"
_INSTRUCTIONS = """You resolve exactly one entity mention against an isolated candidate list.
Candidate IDs are opaque local handles. Never infer that separate cases are related.
Select an existing candidate only when the supplied mention, local context, kind, and evidence
reasons strongly support it. Choose new_identity only when no listed candidate is the same entity
and exactly one supplied kind is plausible. Otherwise choose ambiguous or conflict. Return only the
structured response. Deterministic Fyralis gates make the final authoritative decision."""

ProcessRunner = Callable[[tuple[str, ...], str, Path, float], subprocess.CompletedProcess[str]]


class _CodexAdjudicationError(RuntimeError):
    def __init__(self, message: str, *, failure_category: str) -> None:
        super().__init__(message)
        self.failure_category = failure_category


class CodexLunaEntityResolutionAdjudicator:
    """One isolated ER call using Codex login auth and the locked Luna model."""

    def __init__(
        self,
        *,
        executable: str | None = None,
        timeout_seconds: float = 120.0,
        runner: ProcessRunner | None = None,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("Codex ER timeout must be positive")
        self._executable = executable or _find_codex_executable()
        self._timeout_seconds = timeout_seconds
        self._runner = runner or _run_process
        self._schema = _strict_schema(
            LLMEntityResolutionOutput.model_json_schema(mode="validation")
        )
        self._model_digest = _digest(
            {
                "auth": "codex-login",
                "instructions": _INSTRUCTIONS,
                "model": _MODEL,
                "prompt_version": _PROMPT_VERSION,
                "reasoning_effort": "low",
                "schema": self._schema,
            }
        )

    @property
    def model_id(self) -> str:
        return f"codex/{_MODEL}"

    @property
    def model_version(self) -> str:
        return _PROMPT_VERSION

    @property
    def model_digest(self) -> str:
        return self._model_digest

    def adjudicate(
        self,
        request: LLMEntityResolutionRequest,
    ) -> LLMEntityResolutionOutput:
        prompt = f"{_INSTRUCTIONS}\n\nCASE:\n{request.model_dump_json()}"
        with tempfile.TemporaryDirectory(prefix="fyralis-er-codex-") as directory:
            workspace = Path(directory)
            schema_path = workspace / "entity-resolution-output.schema.json"
            response_path = workspace / "entity-resolution-output.json"
            schema_path.write_text(json.dumps(self._schema), encoding="utf-8")
            command = _command(self._executable, workspace, schema_path, response_path)
            try:
                completed = self._runner(
                    command,
                    prompt,
                    workspace,
                    self._timeout_seconds,
                )
            except FileNotFoundError as error:
                raise _CodexAdjudicationError(
                    f"Codex CLI executable {self._executable!r} was not found",
                    failure_category="transport_unavailable",
                ) from error
            except subprocess.TimeoutExpired:
                raise _CodexAdjudicationError(
                    f"Codex ER call exceeded the {self._timeout_seconds:g}s deadline",
                    failure_category="transport_timeout",
                ) from None
            except OSError as error:
                raise _CodexAdjudicationError(
                    "Codex ER process could not be started",
                    failure_category="transport_start_failed",
                ) from error
            if completed.returncode != 0:
                raise _CodexAdjudicationError(
                    f"Codex ER exited with status {completed.returncode}",
                    failure_category="execution_failed",
                )
            try:
                response_bytes = response_path.read_bytes()
            except OSError as error:
                raise _CodexAdjudicationError(
                    "Codex ER completed without a readable final response",
                    failure_category="protocol_missing_response",
                ) from error
            try:
                return LLMEntityResolutionOutput.model_validate_json(response_bytes)
            except ValidationError as error:
                raise _CodexAdjudicationError(
                    "Codex ER response failed contract validation",
                    failure_category="protocol_invalid_response",
                ) from error


def _find_codex_executable() -> str:
    discovered = shutil.which("codex")
    if discovered is not None:
        return discovered
    bundled = Path.home() / ".codex" / "plugins" / ".plugin-appserver" / "codex"
    if bundled.is_file():
        return str(bundled)
    return "codex"


def _command(
    executable: str,
    workspace: Path,
    schema_path: Path,
    response_path: Path,
) -> tuple[str, ...]:
    return (
        executable,
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--color",
        "never",
        "--enable",
        "code_mode",
        "--enable",
        "code_mode_only",
        "--disable",
        "shell_tool",
        "--disable",
        "unified_exec",
        "--disable",
        "apps",
        "--disable",
        "multi_agent",
        "--config",
        'approval_policy="never"',
        "--config",
        'web_search="disabled"',
        "--config",
        'shell_environment_policy.inherit="none"',
        "--model",
        _MODEL,
        "--config",
        'model_reasoning_effort="low"',
        "--cd",
        str(workspace),
        "--output-schema",
        str(schema_path),
        "--output-last-message",
        str(response_path),
        "-",
    )


def _run_process(
    command: tuple[str, ...],
    prompt: str,
    workspace: Path,
    timeout_seconds: float,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        input=prompt,
        cwd=workspace,
        text=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=timeout_seconds,
        check=False,
    )


def _digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _strict_schema(value: object) -> object:
    """Make Pydantic's schema legal for the strict Codex output contract."""

    if isinstance(value, list):
        return [_strict_schema(item) for item in value]
    if not isinstance(value, dict):
        return value
    strict = {key: _strict_schema(item) for key, item in value.items()}
    properties = strict.get("properties")
    if strict.get("type") == "object" and isinstance(properties, dict):
        strict["additionalProperties"] = False
        strict["required"] = list(properties)
    return strict
