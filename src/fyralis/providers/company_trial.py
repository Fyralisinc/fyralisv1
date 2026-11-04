"""Physical-call accounting for the joint company identity/State conversation."""

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fyralis.foundation import UsageAccounting
from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.providers.codex_transport import CodexCliConfig, _run_process
from fyralis.providers.model_budget import (
    ModelCallRecord,
    PhysicalCallLimitExceeded,
    RenderedPromptLimitExceeded,
)


class CompanyTrialProvider(CodexCliProvider):
    """Count actual CLI invocations, including the joint provider's internal repair."""

    def __init__(
        self,
        config: CodexCliConfig,
        *,
        call_limit: int,
        character_limit: int,
        runner: Any = None,
        record_sink: Any = None,
        artifact_directory: Path | None = None,
        reserve_call: Callable[[], None] | None = None,
    ) -> None:
        self.records: list[ModelCallRecord] = []
        self._call_limit = call_limit
        self._character_limit = character_limit
        self._transport = runner or _run_process
        self._record_sink = record_sink
        self._artifact_directory = artifact_directory
        self._request: Any = None
        self.reserve_call = reserve_call
        self._usage: dict[str, int] = {}
        super().__init__(
            config,
            runner=self._call,
            tool_runner=self._call,
            mcp_tool_result_sink=self._record_tool_result
            if artifact_directory is not None
            else None,
        )

    def reconcile_identity_batch(self, request: Any, *args: Any, **kwargs: Any) -> Any:
        self._request = request
        return super().reconcile_identity_batch(request, *args, **kwargs)

    def propose_atomic_joint_batch(self, request: Any, *args: Any, **kwargs: Any) -> Any:
        self._request = request
        return super().propose_atomic_joint_batch(request, *args, **kwargs)

    def review_atomic_joint_proposal(self, request: Any, *args: Any, **kwargs: Any) -> Any:
        self._request = request
        return super().review_atomic_joint_proposal(request, *args, **kwargs)

    def rebased_identity_turn(
        self, request: Any, prompt: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        self._request = request
        return super().rebased_identity_turn(request, prompt, schema)

    def deliberate(self, request: Any) -> Any:
        self._request = request
        return super().deliberate(request)

    def deliberate_with_search(self, request: Any, *args: Any, **kwargs: Any) -> Any:
        self._request = request
        return super().deliberate_with_search(request, *args, **kwargs)

    def _record_tool_result(self, value: dict[str, object]) -> None:
        # Reuse the existing opt-in tool receipt hook; never record hidden model reasoning.
        self._save("review.jsonl", json.dumps(value) + "\n")

    def _save(self, suffix: str, value: str) -> None:
        if self._artifact_directory is not None:
            self._artifact_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            path = self._artifact_directory / f"call-{len(self.records) + 1:03d}-{suffix}"
            with path.open("a") as stream:
                path.chmod(0o600)
                stream.write(value)

    def _observe(self, event: dict[str, Any]) -> None:
        self._save("events.jsonl", json.dumps(event) + "\n")
        if event.get("cli_event") == "turn.completed" and isinstance(event.get("usage"), dict):
            for key, value in event["usage"].items():
                if type(value) is int and value >= 0:
                    self._usage[key] = self._usage.get(key, 0) + value

    def _call(
        self,
        command: Any,
        prompt: str,
        workspace: Path,
        timeout: float,
        environment: Any = None,
        abort: Any = None,
    ) -> Any:
        if self._request is None:
            raise RuntimeError("company trial semantic request context is missing")
        schema = Path(command[command.index("--output-schema") + 1]).read_text()
        response_path = Path(command[command.index("--output-last-message") + 1])
        size = len(prompt) + len(schema)
        if len(self.records) >= self._call_limit:
            raise PhysicalCallLimitExceeded("company trial physical-call allowance exhausted")
        if size > self._character_limit:
            raise RenderedPromptLimitExceeded(rendered_characters=size, limit=self._character_limit)
        if self.reserve_call is not None:
            self.reserve_call()
        self._save(
            "request.json",
            json.dumps({"prompt": prompt, "schema": json.loads(schema), "timeout_seconds": timeout})
            + "\n",
        )
        self._usage = {}
        started = time.monotonic()
        succeeded = False
        error_type = None
        try:
            result = self._transport(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=environment,
                abort=abort,
                diagnostic_sink=self._observe,
            )
            succeeded = result.returncode == 0
            return result
        except Exception as error:
            error_type = type(error).__name__
            raise
        finally:
            output = response_path.read_text(errors="replace") if response_path.exists() else ""
            self._save("response.json", output)
            usage = self._usage
            record = ModelCallRecord(
                ordinal=len(self.records) + 1,
                semantic_phase=response_path.stem,
                semantic_request_characters=len(self._request.model_dump_json()),
                semantic_run_id=str(self._request.context.snapshot.scope_id),
                rendered_prompt_characters=len(prompt),
                response_schema_characters=len(schema),
                effective_input_characters=size,
                succeeded=succeeded,
                error_type=error_type,
                token_counts_are_estimates="input_tokens" not in usage,
                reported_input_tokens=usage.get("input_tokens"),
                reported_cached_input_tokens=usage.get("cached_input_tokens"),
                reported_output_tokens=usage.get("output_tokens"),
                reported_reasoning_output_tokens=usage.get("reasoning_output_tokens"),
                usage=UsageAccounting(
                    physical_model_calls=1,
                    input_characters=size,
                    output_characters=len(output),
                    input_tokens=usage.get("input_tokens", (size + 3) // 4),
                    output_tokens=usage.get("output_tokens", (len(output) + 3) // 4),
                    latency_milliseconds=int((time.monotonic() - started) * 1000),
                ),
            )
            self.records.append(record)
            if self._record_sink is not None:
                self._record_sink(record)
