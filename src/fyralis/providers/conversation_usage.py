"""Invocation accounting: measured transport bytes and reported tokens remain distinct."""

from dataclasses import asdict, dataclass
from threading import Lock


@dataclass
class ConversationUsage:
    physical_calls: int = 0
    prompt_bytes: int = 0
    response_schema_bytes: int = 0
    mcp_response_bytes: int = 0
    output_bytes: int = 0
    reported_turns: int = 0
    input_tokens: int | None = None
    cached_input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_output_tokens: int | None = None
    reserved_input_tokens: int = 0


class ConversationAllowanceExceeded(RuntimeError):
    """An invocation allowance refused dispatch before any provider contact."""


class ConversationBudget:
    def __init__(self, *, calls: int, input_bytes: int, input_tokens: int) -> None:
        if min(calls, input_bytes, input_tokens) <= 0:
            raise ValueError("conversation allowances must be positive")
        self.usage = ConversationUsage()
        self._calls, self._bytes, self._tokens = calls, input_bytes, input_tokens
        self._lock = Lock()

    def snapshot(self) -> dict[str, int | None]:
        with self._lock:
            return asdict(self.usage)

    def begin_call(
        self, prompt: str, schema: bytes, *, input_token_reservation: int = 0
    ) -> None:
        with self._lock:
            usage = self.usage
            added = len(prompt.encode()) + len(schema)
            measured = usage.prompt_bytes + usage.response_schema_bytes + usage.mcp_response_bytes
            if (
                usage.physical_calls >= self._calls
                or measured + added > self._bytes
                or (usage.input_tokens is not None and usage.input_tokens >= self._tokens)
                or (usage.input_tokens or 0) + usage.reserved_input_tokens
                + input_token_reservation > self._tokens
            ):
                raise ConversationAllowanceExceeded(
                    "conversation allowance exhausted before next provider call"
                )
            usage.physical_calls += 1
            usage.prompt_bytes += len(prompt.encode())
            usage.response_schema_bytes += len(schema)
            usage.reserved_input_tokens += input_token_reservation

    def record_output(self, value: bytes) -> None:
        with self._lock:
            self.usage.output_bytes += len(value)

    def observe(self, event: dict[str, object]) -> None:
        with self._lock:
            if event.get("event") == "mcp_response_body":
                count = event.get("bytes")
                if type(count) is int and count >= 0:
                    self.usage.mcp_response_bytes += count
            reported = event.get("usage")
            if (
                event.get("cli_event") == "turn.completed"
                or event.get("event") == "provider_completed"
            ) and isinstance(reported, dict):
                reserved = event.get("reserved_input_tokens", 0)
                if type(reserved) is int and reserved >= 0:
                    self.usage.reserved_input_tokens -= min(
                        self.usage.reserved_input_tokens, reserved
                    )
                self.usage.reported_turns += 1
                for field in (
                    "input_tokens",
                    "cached_input_tokens",
                    "output_tokens",
                    "reasoning_output_tokens",
                ):
                    value = reported.get(field)
                    if type(value) is int and value >= 0:
                        setattr(self.usage, field, (getattr(self.usage, field) or 0) + value)
