"""Invocation accounting: measured transport bytes and reported tokens remain distinct."""

from dataclasses import asdict, dataclass
from threading import Lock


def atomic_contact_minimum(stage: str, *, goals: bool, correction: bool = False) -> int:
    """Author-only intake; explicit correction retains one further author contact."""
    return 2 if correction and stage == "atomic-joint-batch" else 1


def stage_contact_minimum(stage: str, *, goals: bool = False, correction: bool = False) -> int:
    """Mandatory remaining stages, not a reservation or a promise of semantic success."""
    if stage == "person-goals-prepare":
        return 2  # An authored personal view cannot be released without independent review.
    return atomic_contact_minimum(stage, goals=goals, correction=correction)


@dataclass
class ConversationUsage:
    physical_calls: int = 0
    media_input_bytes: int = 0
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
    reported_input_calls: int = 0
    in_flight_calls: int = 0
    unknown_input_calls: int = 0


class ConversationAllowanceExceeded(RuntimeError):
    """An invocation allowance refused dispatch before any provider contact."""

    def __init__(
        self, message: str, *, error_code: str = "conversation_allowance_exhausted"
    ) -> None:
        super().__init__(message)
        self.error_code = error_code


@dataclass
class _Invocation:
    reservation: int
    usage_seen: bool = False
    input_reported: bool = False


class ConversationBudget:
    def __init__(self, *, calls: int, input_bytes: int, input_tokens: int) -> None:
        if min(calls, input_bytes, input_tokens) <= 0:
            raise ValueError("conversation allowances must be positive")
        self.usage = ConversationUsage()
        self._calls, self._bytes, self._tokens = calls, input_bytes, input_tokens
        self._lock = Lock()
        self._pending: dict[int, _Invocation] = {}
        self._transport_ordinals: dict[str, int] = {}
        # Host-visible context work is diagnostic, never substituted for backend tokens.
        self._contexts: dict[int, int] = {}
        self._context_work = 0
        self._completed_tool_ids: set[tuple[int, str]] = set()
        self._unattributed_context_bytes = 0

    def _hold(self, *, added: int = 0, reservation: int = 0) -> str | None:
        usage = self.usage
        # Old ledgers remain readable, but missing per-call coverage cannot become zero
        # spend. A restarted host also cannot treat an old in-flight process as its own.
        uncovered = (
            usage.physical_calls
            - usage.reported_input_calls
            - (usage.unknown_input_calls + len(self._pending))
        )
        if (
            usage.unknown_input_calls
            or uncovered > 0
            or usage.in_flight_calls != len(self._pending)
            or usage.reported_input_calls > usage.physical_calls
            or usage.reported_input_calls > usage.reported_turns
            or (usage.reported_input_calls and usage.input_tokens is None)
        ):
            return "conversation_unknown_input_usage"
        if usage.physical_calls >= self._calls:
            return "conversation_call_allowance_exhausted"
        measured = usage.prompt_bytes + usage.response_schema_bytes + usage.mcp_response_bytes + usage.media_input_bytes
        if measured + added > self._bytes:
            return "conversation_input_bytes_exhausted"
        if (usage.input_tokens is not None and usage.input_tokens >= self._tokens) or (
            usage.input_tokens or 0
        ) + usage.reserved_input_tokens + reservation > self._tokens:
            return "conversation_input_tokens_exhausted"
        return None

    def _refuse(self, reason: str) -> None:
        message = (
            "conversation input usage is unknown after a charged or interrupted call; "
            "no next provider call dispatched. Preserve receipts and obtain an explicit "
            "accounted handoff; an unrelated usage report cannot settle that call."
            if reason == "conversation_unknown_input_usage"
            else "conversation allowance exhausted before next provider call"
        )
        raise ConversationAllowanceExceeded(message, error_code=reason)

    def snapshot(self) -> dict[str, int | None]:
        with self._lock:
            snapshot = asdict(self.usage)
            # Preserve the historical text-only receipt; media bytes remain an additive field.
            if self.usage.media_input_bytes == 0:
                snapshot.pop("media_input_bytes")
            return snapshot

    def admission_status(self) -> dict[str, object]:
        with self._lock:
            reason = self._hold()
            return {
                "dispatch": "held" if reason else "available",
                "reason": reason,
                "remaining_calls": max(0, self._calls - self.usage.physical_calls),
                "token_enforcement": "reported usage and reservations before dispatch; "
                "backend in-flight inference is not observable or hard-capped",
                "native_context_work": {
                    "scope": "current_host_only",
                    "prior_calls_unmeasured": max(
                        0, self.usage.physical_calls - len(self._contexts)
                    ),
                    "complete": self.usage.physical_calls == len(self._contexts)
                    and not self._unattributed_context_bytes,
                    "delivered_context_bytes": sum(self._contexts.values()),
                    "cumulative_tool_context_bytes": self._context_work,
                    "completed_tool_operations": len(self._completed_tool_ids),
                    "unattributed_context_bytes": self._unattributed_context_bytes,
                    "is_backend_token_usage": False,
                    "meaning": "Initial delivered bytes plus visible context at each completed "
                    "MCP operation. Batched operations may share inference; hidden backend "
                    "overhead is unavailable. This is a work ledger, not a token estimate or cap.",
                },
            }

    def require_calls(self, minimum: int, stage: str) -> None:
        """Feasibility only: never charge, reset, reserve or enlarge an allowance."""
        with self._lock:
            reason = self._hold()
            if reason:
                self._refuse(reason)
            remaining = self._calls - self.usage.physical_calls
            if remaining < minimum:
                raise ConversationAllowanceExceeded(
                    f"{stage} requires at least {minimum} remaining contacts, has {remaining}; "
                    "required workflow and optional correction contacts are separate. "
                    "No contact dispatched; preserve charges and obtain an explicit handoff."
                )

    def begin_call(self, prompt: str, schema: bytes, *, input_token_reservation: int = 0, media_input_bytes: int = 0) -> int:
        if type(input_token_reservation) is not int or input_token_reservation < 0:
            raise ValueError("input token reservation must be a nonnegative integer")
        if type(media_input_bytes) is not int or media_input_bytes < 0:
            raise ValueError("media input bytes must be a nonnegative integer")
        with self._lock:
            usage = self.usage
            added = len(prompt.encode()) + len(schema) + media_input_bytes
            reason = self._hold(added=added, reservation=input_token_reservation)
            if reason:
                self._refuse(reason)
            usage.physical_calls += 1
            usage.media_input_bytes += media_input_bytes
            usage.prompt_bytes += len(prompt.encode())
            usage.response_schema_bytes += len(schema)
            usage.reserved_input_tokens += input_token_reservation
            usage.in_flight_calls += 1
            self._pending[usage.physical_calls] = _Invocation(input_token_reservation)
            self._contexts[usage.physical_calls] = added
            self._context_work += added
            return usage.physical_calls

    def _finish(self, ordinal: int) -> None:
        pending = self._pending.pop(ordinal, None)
        if pending is not None:
            self.usage.in_flight_calls -= 1
            if not pending.input_reported:
                self.usage.unknown_input_calls += 1

    def finish_call(self, ordinal: int) -> None:
        """Settle exactly this charged invocation, including failure/cancellation, once."""
        with self._lock:
            self._finish(ordinal)

    def check_observed_input_bytes(self) -> None:
        """Stop local work when observed bytes or reported tokens exceed allowance.

        This cannot predict backend inference tokens or prevent the packet just observed.
        Native process polling invokes it alongside the existing host abort callback.
        """
        with self._lock:
            if (self.usage.input_tokens or 0) > self._tokens:
                raise ConversationAllowanceExceeded(
                    "Reported native input tokens exceeded the allowance; stop further local "
                    "work and preserve the actual charge. Backend usage may arrive only after "
                    "inference; this is not a streaming hard token ceiling.",
                    error_code="conversation_input_tokens_exhausted",
                )
            measured = (
                self.usage.prompt_bytes
                + self.usage.response_schema_bytes
                + self.usage.mcp_response_bytes
                + self.usage.media_input_bytes
            )
            if measured > self._bytes:
                raise ConversationAllowanceExceeded(
                    "Observed native input bytes exceeded the allowance; stop current local "
                    "work and retain its charge, checkpoints and artifacts.",
                    error_code="conversation_input_bytes_exhausted",
                )

    def _ordinal(self, event: dict[str, object]) -> int | None:
        ordinal = event.get("physical_call_ordinal", event.get("ordinal"))
        call_id = event.get("call_id")
        if "physical_call_ordinal" in event or "ordinal" in event:
            if type(ordinal) is int and 1 <= ordinal <= self.usage.physical_calls:
                if isinstance(call_id, str):
                    self._transport_ordinals[call_id] = ordinal
                return ordinal
            return None  # An explicit invalid identity cannot become an anonymous report.
        if isinstance(call_id, str):
            if call_id in self._transport_ordinals:
                return self._transport_ordinals[call_id]
            # Old sequential transports establish their ID at process start. A foreign
            # completion cannot invent this binding or settle the one remaining call.
            if event.get("event") == "process_started" and len(self._pending) == 1:
                ordinal = next(iter(self._pending))
                self._transport_ordinals[call_id] = ordinal
                return ordinal
            return None
        # Sequential historical adapters have no ordinal. Ambiguous parallel reports
        # cannot settle another call. Current concurrent consumers supply their ordinal.
        if len(self._pending) == 1:
            return next(iter(self._pending))
        return None

    def record_output(self, value: bytes) -> None:
        with self._lock:
            self.usage.output_bytes += len(value)

    def observe(self, event: dict[str, object]) -> None:
        with self._lock:
            ordinal = self._ordinal(event)
            if event.get("event") == "mcp_response_body":
                count = event.get("bytes")
                if type(count) is int and count >= 0:
                    self.usage.mcp_response_bytes += count
                    if ordinal in self._contexts:
                        assert ordinal is not None
                        self._contexts[ordinal] += count
                    else:
                        self._unattributed_context_bytes += count
            tool_id = event.get("tool_call_id")
            if (ordinal in self._contexts and isinstance(tool_id, str)
                    and event.get("cli_event") == "item.completed"
                    and event.get("item_type") == "mcp_tool_call"):
                assert ordinal is not None
                key = (ordinal, tool_id)
                if key not in self._completed_tool_ids:
                    self._completed_tool_ids.add(key)
                    self._context_work += self._contexts[ordinal]
            pending = self._pending.get(ordinal) if ordinal is not None else None
            reported = event.get("usage")
            if (
                (
                    event.get("cli_event") == "turn.completed"
                    or event.get("event") == "provider_completed"
                )
                and isinstance(reported, dict)
                and pending is not None
                and not pending.usage_seen
            ):
                pending.usage_seen = True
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
                if type(reported.get("input_tokens")) is int and reported["input_tokens"] >= 0:
                    pending.input_reported = True
                    self.usage.reported_input_calls += 1
                    # Release only this host-owned reservation, not a provider-supplied
                    # amount that could erase another concurrent request's allowance.
                    self.usage.reserved_input_tokens -= pending.reservation
            if ordinal is not None and event.get("event") in {
                "provider_completed",
                "process_completed",
                "process_timeout",
                "process_interrupted",
            }:
                self._finish(ordinal)
