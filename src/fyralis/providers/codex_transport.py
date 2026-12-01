import json
import os
import re
import signal
import subprocess
import time
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path
from tempfile import TemporaryFile
from threading import Event
from uuid import UUID, uuid4

from jsonschema import Draft202012Validator

from fyralis.foundation.pursuit_allowance import PursuitDispatchDenied

_REASONING_EFFORTS = frozenset({"low", "medium", "high", "xhigh"})


_DIAGNOSTIC_HEARTBEAT_SECONDS = 15

class NativeStageTerminal(Event):
    """Completion signal shared with a transport that independently meters its requests."""

    metered = False
    prepare_contact: Callable[[tuple[str, ...], str], tuple[tuple[str, ...], str]] | None = None


native_stage_terminal: ContextVar[NativeStageTerminal | None] = ContextVar(
    "native_stage_terminal", default=None
)

native_assimilation_recovery: ContextVar[bool] = ContextVar(
    "native_assimilation_recovery", default=False
)


class NativeStageComplete(RuntimeError):
    """A durable native terminal closed an independently metered contact."""


def _default_codex_executable() -> str:
    configured = os.environ.get("CODEX_CLI_PATH", "").strip()
    if configured:
        return configured
    for location in (
        "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex",
        "/Applications/ChatGPT.app/Contents/Resources/codex",
    ):
        bundled = Path(location)
        if bundled.is_file() and os.access(bundled, os.X_OK):
            return str(bundled)
    return "codex"


class CodexCliProviderError(RuntimeError):
    """Base failure for the Codex CLI process transport."""

    failure_category = "provider_unclassified"

    def __init__(self, message: str, *, failure_category: str | None = None) -> None:
        super().__init__(message)
        if failure_category is not None:
            self.failure_category = failure_category


class CodexCliUnavailable(CodexCliProviderError):
    """The configured Codex CLI executable could not be started."""

    failure_category = "transport_unavailable"


class CodexCliTimeout(CodexCliProviderError):
    """The Codex CLI did not finish within the configured deadline."""

    failure_category = "transport_timeout"

    def __init__(
        self,
        message: str,
        *,
        failure_category: str | None = None,
        diagnostics: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message, failure_category=failure_category)
        self.diagnostics = diagnostics or {}
        self.usage_settled = False


class CodexCliDeliveryInterrupted(CodexCliProviderError):
    """The qualified gateway settled a response after its CLI stopped receiving it."""

    failure_category = "transport_settled_delivery_interrupted"
    usage_settled = True


class CodexCliInputReservation(PursuitDispatchDenied):
    """A metered host rejected oversized input before contact while allowance remains."""

    def __init__(self, message: str) -> None:
        super().__init__(message, reason="model_limit")
        self.usage_settled = False


class CodexCliExecutionError(CodexCliProviderError):
    """The Codex CLI exited without a usable final response."""

    failure_category = "execution_unclassified"


class CodexCliProtocolError(CodexCliProviderError):
    """The Codex CLI final response violated the Semantic Model contract."""

    failure_category = "protocol_unclassified"

    def __init__(
        self,
        message: str,
        *,
        failure_category: str | None = None,
        diagnostic_response_bytes: bytes | None = None,
    ) -> None:
        super().__init__(message, failure_category=failure_category)
        self.diagnostic_response_bytes = diagnostic_response_bytes


@dataclass(frozen=True)
class CodexCliConfig:
    """Frozen settings for one explicitly selected Codex CLI model lane."""

    model: str = "gpt-6-sol"
    reasoning_effort: str = "medium"
    timeout_seconds: float = 120.0
    executable: str = field(default_factory=_default_codex_executable)
    native_context_characters: int = 100_000
    native_tool_calls: int = 128
    response_bytes: int = 1_000_000
    learning_goal_timeout_seconds: float = 1000.0

    def __post_init__(self) -> None:
        if not self.model.strip():
            raise ValueError("Codex CLI model must be nonempty")
        if self.reasoning_effort not in _REASONING_EFFORTS:
            raise ValueError(
                f"Codex CLI reasoning_effort must be one of {', '.join(sorted(_REASONING_EFFORTS))}"
            )
        if not isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("Codex CLI timeout_seconds must be positive")
        if (not isfinite(self.learning_goal_timeout_seconds)
                or self.learning_goal_timeout_seconds <= 0):
            raise ValueError("Codex CLI learning_goal_timeout_seconds must be positive")
        if not self.executable.strip():
            raise ValueError("Codex CLI executable must be nonempty")
        if self.native_context_characters < 256:
            raise ValueError("Native context target must be at least 256 characters")
        if any(type(value) is not int or value < 1 for value in (
            self.native_tool_calls, self.response_bytes,
        )):
            raise ValueError("Native tool and response limits must be positive integers")


ProcessRunner = Callable[[tuple[str, ...], str, Path, float], subprocess.CompletedProcess[str]]


ToolProcessRunner = Callable[
    [tuple[str, ...], str, Path, float, dict[str, str], Callable[[], None]],
    subprocess.CompletedProcess[str],
]


def _command(
    config: CodexCliConfig,
    workspace: Path,
    schema_path: Path,
    response_path: Path,
    *,
    without_tools: bool = False,
) -> tuple[str, ...]:
    return (
        config.executable,
        "exec",
        "--ephemeral",
        "--json",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--color",
        "never",
        "--disable" if without_tools else "--enable",
        "code_mode",
        "--disable" if without_tools else "--enable",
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
        config.model,
        "--config",
        f'model_reasoning_effort="{config.reasoning_effort}"',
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
    *,
    child_environment: dict[str, str] | None = None,
    diagnostic_sink: Callable[[dict[str, object]], None] | None = None,
    abort: Callable[[], None] | None = None,
    interaction_sink: Callable[[dict[str, object]], None] | None = None,
) -> subprocess.CompletedProcess[str]:
    # CLI events are observations, not backend request receipts. Retain only bounded,
    # credential-redacted error text. Authorized content uses the separate opt-in sink.
    # Persisted metadata is bounded; communicate still buffers the raw streams in memory.
    started = time.monotonic()
    call_id = str(uuid4())
    stage = (
        Path(command[command.index("--output-schema") + 1]).name
        if "--output-schema" in command
        else "unspecified"
    )
    tail: deque[dict[str, object]] = deque(maxlen=32)
    event_count = 0
    offset = 0
    last_heartbeat = started
    conversation_id: str | None = None
    terminal_emitted = False
    turn_completed, turn_failed = False, False
    completion_returncode: int | None = None
    response_path: Path | None = None
    response_validator: Draft202012Validator | None = None
    initial_response_stamp: tuple[int, int, int] | None = None

    def response_stamp() -> tuple[int, int, int] | None:
        try:
            assert response_path is not None
            stat = response_path.stat()
            return stat.st_ino, stat.st_mtime_ns, stat.st_size
        except OSError:
            return None

    if "--output-schema" in command and "--output-last-message" in command:
        response_path = workspace / command[command.index("--output-last-message") + 1]
        schema_path = workspace / command[command.index("--output-schema") + 1]
        response_validator = Draft202012Validator(json.loads(schema_path.read_text()))
        initial_response_stamp = response_stamp()

    def completed_response() -> bytes | None:
        # Provider completion and a fresh, schema-valid artifact are both required.
        # Native admission/authority and unknown-usage accounting remain with callers.
        if (
            not turn_completed
            or turn_failed
            or response_validator is None
            or response_path is None
            or response_stamp() == initial_response_stamp
        ):
            return None
        try:
            raw = response_path.read_bytes()
            if response_validator.is_valid(json.loads(raw)):
                return raw
        except (OSError, ValueError):
            pass
        return None

    def emit(kind: str, **fields: object) -> None:
        if diagnostic_sink is not None:
            diagnostic_sink(
                {
                    "call_id": call_id,
                    "stage": stage,
                    "observed_at": datetime.now(UTC).isoformat(),
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                    "event": kind,
                    **fields,
                }
            )

    def record_interaction(kind: str, **fields: object) -> None:
        if interaction_sink is not None:
            with suppress(Exception):
                interaction_sink(
                    {
                        "event": kind,
                        "call_id": call_id,
                        "stage": stage,
                        "observed_at": datetime.now(UTC).isoformat(),
                        **fields,
                    }
                )

    record_interaction("native_request", prompt=prompt)

    def observe(output: str | bytes | None) -> None:
        nonlocal offset, event_count, conversation_id, turn_completed, turn_failed
        raw = _output_bytes(output)
        end = raw.rfind(b"\n") + 1
        for line in raw[offset:end].splitlines():
            if interaction_sink is not None:
                try:
                    value = json.loads(line)
                except (ValueError, UnicodeDecodeError):
                    value = None
                if isinstance(value, dict) and value.get("type") == "item.completed":
                    item = value.get("item")
                    if isinstance(item, dict) and item.get("type") in (
                        "agent_message",
                        "mcp_tool_call",
                    ):
                        record_interaction("native_" + str(item["type"]), item=item)
            event = _safe_progress_event(line)
            if event is None:
                continue
            if event["cli_event"] == "turn.started":
                turn_completed, turn_failed = False, False
            elif event["cli_event"] == "turn.failed":
                turn_failed = True
            elif event["cli_event"] == "turn.completed":
                turn_completed = True
            if event.get("cli_event") == "thread.started":
                with suppress(ValueError, TypeError, KeyError):
                    conversation_id = str(UUID(str(event["thread_id"])))
            event_count += 1
            tail.append({"elapsed_seconds": round(time.monotonic() - started, 3), **event})
            if event_count <= 128 or event.get("cli_event") == "turn.completed":
                emit("cli_progress", **event)
        offset = end

    # A polling communicate(None) cannot finish partially written pipe input.
    # Give the child a complete private stream with EOF before polling output.
    with TemporaryFile(mode="w+", encoding="utf-8", dir=workspace) as prompt_input:
        prompt_input.write(prompt)
        prompt_input.seek(0)
        try:
            process = subprocess.Popen(
                command,
                stdin=prompt_input,
                cwd=workspace,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,
                env=None if child_environment is None else {**os.environ, **child_environment},
            )
        except BaseException as error:
            with suppress(Exception):
                emit("process_interrupted", error_type=type(error).__name__)
            raise
    try:
        emit("process_started", timeout_seconds=timeout_seconds, pid=process.pid)
        while True:
            if abort is not None:
                abort()
            remaining = timeout_seconds - (time.monotonic() - started)
            try:
                stdout, stderr = process.communicate(timeout=max(0, min(1.0, remaining)))
                observe(stdout)
                if abort is not None:
                    abort()
                emit(
                    "process_completed",
                    returncode=process.returncode,
                    cli_event_count=event_count,
                    cli_event_tail=list(tail),
                    **_output_diagnostics(stdout, stderr),
                )
                terminal_emitted = True
                break
            except subprocess.TimeoutExpired as error:
                observe(error.output)
                final = completed_response()
                if (
                    final is not None
                    and process.poll() in (None, 0)
                    and time.monotonic() - started < timeout_seconds
                ):
                    if abort is not None:
                        abort()
                    # Inference ended. Reap this process group even if CLI shutdown or
                    # an inherited output pipe is lingering; do not repeat the request.
                    stdout, stderr = _terminate_process_group(process)
                    observe(stdout)
                    if abort is not None:
                        abort()
                    if completed_response() != final:
                        raise CodexCliProtocolError(
                            "Codex CLI final response changed during terminal cleanup"
                        ) from None
                    completion_returncode = 0
                    emit(
                        "process_completed",
                        returncode=0,
                        cleanup_returncode=process.returncode,
                        completion_source="validated_terminal_response",
                        cli_event_count=event_count,
                        cli_event_tail=list(tail),
                        **_output_diagnostics(stdout, stderr),
                    )
                    terminal_emitted = True
                    break
                now = time.monotonic()
                if now - started >= timeout_seconds:
                    stdout, stderr = _terminate_process_group(process)
                    observe(stdout)
                    diagnostics = {
                        "call_id": call_id,
                        "stage": stage,
                        "timeout_seconds": timeout_seconds,
                        "elapsed_seconds": round(time.monotonic() - started, 3),
                        "returncode": process.returncode,
                        "cli_event_count": event_count,
                        "cli_event_tail": list(tail),
                        **_output_diagnostics(stdout, stderr),
                    }
                    emit("process_timeout", diagnostics=diagnostics)
                    terminal_emitted = True
                    raise CodexCliTimeout(
                        f"Codex CLI exceeded the {timeout_seconds:g}s deadline",
                        diagnostics=diagnostics,
                    ) from None
                if now - last_heartbeat >= _DIAGNOSTIC_HEARTBEAT_SECONDS:
                    emit(
                        "process_waiting",
                        process_returncode=process.poll(),
                        cli_event_count=event_count,
                        **_output_diagnostics(error.output, error.stderr),
                    )
                    last_heartbeat = now
    except BaseException as error:
        # Sink failures and cancellation must not leave a billable process running either.
        if process.poll() is None:
            stdout, _ = _terminate_process_group(process)
            # A final reported usage may arrive during shutdown. Preserve it without
            # allowing a failing observer to replace the original interruption.
            with suppress(Exception):
                observe(stdout)
        if not terminal_emitted:
            with suppress(Exception):
                emit(
                    "process_interrupted",
                    error_type=type(error).__name__,
                    cli_event_count=event_count,
                    cli_event_tail=list(tail),
                )
        raise
    # The caller needs only session routing metadata for an exact continuation.
    # Do not return buffered model/tool text as a second response channel.
    routing = (
        json.dumps({"type": "thread.started", "thread_id": conversation_id}) + "\n"
        if conversation_id
        else None
    )
    return subprocess.CompletedProcess(
        command,
        process.returncode if completion_returncode is None else completion_returncode,
        stdout=routing,
        stderr=stderr,
    )


def _terminate_process_group(process: subprocess.Popen[str]) -> tuple[str, str]:
    """Terminate the wrapper and every provider child before reporting a timeout."""

    def signal_group(number: int) -> tuple[str, str] | None:
        try:
            os.killpg(process.pid, number)
        except ProcessLookupError:
            pass
        except PermissionError as denied:
            # The CLI can finish while its group signal is being issued. A denied
            # signal is not permission to leave a live or unverified group behind.
            # Accept only an independently reaped normal exit AND an absent group.
            try:
                output = process.communicate(timeout=1)
            except subprocess.TimeoutExpired:
                raise denied from None
            if process.returncode == 0:
                try:
                    os.killpg(process.pid, 0)
                except ProcessLookupError:
                    return output
                except OSError:
                    pass
            raise denied
        return None

    if (reaped := signal_group(signal.SIGTERM)) is not None:
        return reaped
    try:
        return process.communicate(timeout=1)
    except subprocess.TimeoutExpired:
        pass
    if (reaped := signal_group(signal.SIGKILL)) is not None:
        return reaped
    return process.communicate()


def _output_bytes(output: str | bytes | None) -> bytes:
    return output.encode("utf-8") if isinstance(output, str) else output or b""


def _redacted_diagnostic_text(value: str) -> str:
    """Keep a small error excerpt, removing common credential and URL secret forms."""

    value = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", value)
    value = re.sub(r"(?i)\b(?:bearer|basic)\s+\S+", "[redacted authorization]", value)
    value = re.sub(
        r"""(?i)(["']?(?:[\w-]*(?:token|password|secret|api[_-]?key)|authorization|cookie)["']?\s*[:=]\s*)(?:"[^"]*"|'[^']*'|[^\s,;]+)""",
        r"\1[redacted]",
        value,
    )
    value = re.sub(
        r"\b(?:sk-[\w-]+|eyJ[\w-]+\.[\w-]+\.[\w-]+|secret-[\w-]+)\b", "[redacted]", value
    )
    value = re.sub(r"(https?://)[^\s/@]+:[^\s/@]+@", r"\1[redacted]@", value)
    value = re.sub(r"(https?://[^\s?]+)\?[^\s]+", r"\1?[redacted]", value)
    return value[-2_000:]


def _output_diagnostics(
    stdout: str | bytes | None, stderr: str | bytes | None
) -> dict[str, object]:
    raw = _output_bytes(stderr)
    normalized = raw.decode("utf-8", errors="replace").lower()
    return {
        "stdout_bytes": len(_output_bytes(stdout)),
        "stderr_bytes": len(raw),
        "stderr_excerpt": _redacted_diagnostic_text(raw.decode("utf-8", errors="replace")),
        "stderr_category": _failure_category(normalized),
        "stderr_markers": [
            marker
            for marker in (
                "reconnecting",
                "retrying",
                "stream disconnected",
                "timeout",
                "401",
                "429",
                "rate limit",
                "invalid_json_schema",
                "connection",
                "network",
            )
            if _diagnostic_marker_present(normalized, marker)
        ],
        "raw_output_omitted": True,
    }


def _safe_progress_event(line: bytes) -> dict[str, object] | None:
    try:
        value = json.loads(line)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(value, dict):
        return None
    kind = value.get("type")
    if kind not in (
        "thread.started",
        "turn.started",
        "turn.completed",
        "turn.failed",
        "item.started",
        "item.updated",
        "item.completed",
        "error",
    ):
        return None
    result: dict[str, object] = {"cli_event": kind}
    for key in ("thread_id", "request_id", "response_id"):
        identifier = value.get(key)
        if isinstance(identifier, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", identifier):
            result[key] = identifier
    item = value.get("item")
    if isinstance(item, dict):
        if item.get("type") in (
            "agent_message",
            "reasoning",
            "command_execution",
            "file_change",
            "mcp_tool_call",
            "web_search",
            "todo_list",
            "error",
        ):
            result["item_type"] = item["type"]
        if item.get("status") in ("in_progress", "completed", "failed"):
            result["item_status"] = item["status"]
    if isinstance(item, dict) and item.get("type") == "mcp_tool_call":
        for key in ("server", "tool"):
            tool_identity = item.get(key)
            if isinstance(tool_identity, str) and re.fullmatch(
                r"[a-zA-Z0-9_.:/-]{1,160}", tool_identity
            ):
                result["mcp_" + key] = tool_identity
        tool_result = item.get("result")
        structured = (
            tool_result.get("structured_content", tool_result.get("structuredContent"))
            if isinstance(tool_result, dict)
            else None
        )
        if isinstance(structured, dict) and structured.get("status") == "rejected":
            result["submission_status"] = "rejected"
            for key in ("unfinished_source", "pending_sources", "accepted"):
                if key in structured:
                    result[key] = structured[key]
            if isinstance(structured.get("error"), str):
                result["error_message"] = _redacted_diagnostic_text(structured["error"])
        if isinstance(item.get("id"), str):
            result["tool_call_id"] = item["id"]
        error = item.get("error")
        message = error.get("message") if isinstance(error, dict) else error
        if not isinstance(message, str) and item.get("status") == "failed":
            tool_result = item.get("result")
            content = tool_result.get("content") if isinstance(tool_result, dict) else None
            if isinstance(content, list):
                messages = [
                    block.get("text")
                    for block in content
                    if isinstance(block, dict)
                    and block.get("type") == "text"
                    and isinstance(block.get("text"), str)
                ]
                if messages:
                    message = "\n".join(text for text in messages if isinstance(text, str))
        if isinstance(message, str):
            result["error_message"] = _redacted_diagnostic_text(message)
    if kind in ("error", "turn.failed") or (isinstance(item, dict) and item.get("type") == "error"):
        result["error_markers"] = _output_diagnostics(None, line)["stderr_markers"]
        error = item if isinstance(item, dict) and item.get("type") == "error" else value
        nested = error.get("error")
        if isinstance(nested, dict):
            error = nested
        message = error.get("message", error.get("text"))
        if isinstance(message, str):
            result["error_message"] = _redacted_diagnostic_text(message)
    usage = value.get("usage")
    if kind == "turn.completed" and isinstance(usage, dict):
        result["usage"] = {
            key: usage[key]
            for key in (
                "input_tokens",
                "cached_input_tokens",
                "output_tokens",
                "reasoning_output_tokens",
            )
            if type(usage.get(key)) is int and usage[key] >= 0
        }
    return result


def _diagnostic_marker_present(text: str, marker: str) -> bool:
    if marker in ("401", "429"):
        return re.search(r"(?<![\w./-])" + marker + r"(?![\w/-]|\.\d)", text) is not None
    return marker in text


def _failure_category(stderr: str | None) -> str:
    normalized = (stderr or "").lower()
    # Prefer the explicit provider diagnostic; incidental timestamp digits are not HTTP codes.
    if "invalid_json_schema" in normalized or "response schema" in normalized:
        return "response_schema"
    if _diagnostic_marker_present(normalized, "401") or any(
        marker in normalized for marker in ("authentication", "not logged in")
    ):
        return "authentication"
    if any(
        marker in normalized
        for marker in (
            "model_not_found",
            "model is unavailable",
            "requested model is unavailable",
            "unsupported model",
            "does not have access to model",
        )
    ):
        return "model_unavailable"
    if _diagnostic_marker_present(normalized, "429") or "rate limit" in normalized:
        return "rate_limit"
    if any(marker in normalized for marker in ("connection", "network", "request failed")):
        return "network"
    if any(marker in normalized for marker in ("config", "feature", "invalid value")):
        return "configuration"
    return "unclassified"
