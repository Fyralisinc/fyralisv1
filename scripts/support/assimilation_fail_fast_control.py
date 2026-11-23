"""Finite native transport control for the small assimilation qualification.

Uses the existing durable AskCalls/ConversationBudget machinery. No dispatch on import.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import (
    ConversationAllowanceExceeded,
    stage_contact_minimum,
)
from scripts.serve_company_preview import AskCalls

WAVES: dict[str, dict[str, Any]] = {
    "smoke": {"cases": ("L1", "L2"), "calls": 2, "reported_input_stop": 600_000},
    "breadth": {"cases": ("L3", "L4", "L5", "L6"), "calls": 4, "reported_input_stop": 1_200_000},
}
MAX_CASE_CONTACTS = 1
CAMPAIGN_FLOW = "native-author-only-v1"


class CaseDeadlineExceeded(TimeoutError):
    pass


def save_new(path: Path, value: Any) -> None:
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_frozen(root: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((root / "runtime-manifest.json").read_text())
    runtime = root / "runtime"
    changed = [
        name
        for name, digest in manifest["files"].items()
        if not (runtime / name).is_file() or file_sha(runtime / name) != digest
    ]
    if changed:
        raise RuntimeError("Frozen candidate changed: " + repr(changed))
    if file_sha(root / "oracles.json") != manifest["oracle_sha256"]:
        raise RuntimeError("Frozen semantic oracle changed")
    return manifest


def require_previous_cases(root: Path, case_id: str) -> None:
    for prior in ("L1", "L2", "L3", "L4", "L5", "L6"):
        if prior == case_id:
            return
        path = root / "cases" / prior / "adjudication.json"
        if not path.exists() or json.loads(path.read_text()).get("status") != "pass":
            raise ValueError("Earlier case has not passed source adjudication: " + prior)
    raise ValueError("Unknown case " + case_id)


def first_attempt_receipt(events: list[dict[str, Any]], *, case_id: str) -> dict[str, Any]:
    """Classify actual native submissions separately from physical contact counts."""
    selected = [value for value in events if value.get("case_id") == case_id]
    stages = [value for value in selected if value.get("event") == "state_review_stage"]
    amendments = [value for value in selected if value.get("event") == "state_review_amend"]
    reviews = [
        value for value in selected if value.get("event") == "core_goal_participation_submission"
    ]
    settled = len(stages) == 1 and stages[0].get("result", {}).get("settled") is True
    reviewer_contacts = [
        value
        for value in selected
        if value.get("event") == "process_started"
        and value.get("stage") == "core-goal-participation-review-response.schema.json"
    ]
    rejected = [
        value.get("event")
        for value in selected
        if value.get("event")
        in {"tool_call_rejected", "evidence_read_rejected", "identity_call_rejected"}
        or value.get("result", {}).get("status") == "rejected"
    ]
    return {
        "flow": CAMPAIGN_FLOW,
        "first_attempt_pass": settled
        and not amendments
        and not rejected
        and not reviews
        and not reviewer_contacts,
        "stage_submissions": len(stages),
        "amendments": len(amendments),
        "review_submissions": len(reviews),
        "first_stage_settled": settled,
        "core_reviewer_called": bool(reviews or reviewer_contacts),
        "rejection_events": rejected,
        "definition": (
            "One settled native author stage, no amendments or core reviewer; "
            "semantic adjudication is separate"
        ),
    }


class WaveNativeCalls(AskCalls):
    """One finite author-only case allowance; no core reviewer or paid repair."""

    def __init__(
        self,
        directory: Path,
        *,
        wave: str,
        case_id: str,
        verify: Callable[[], Any],
        deadline_seconds: float = 180,
        runner: Any = _run_process,
    ) -> None:
        if wave not in WAVES or case_id not in WAVES[wave]["cases"]:
            raise ValueError("Case does not belong to its wave")
        self.case_id, self.wave = case_id, wave
        self._verify = verify
        self._deadline = time.monotonic() + deadline_seconds
        self._case_start = time.monotonic()
        if (directory / "closed.json").exists():
            raise ValueError("This allowance is closed; do not reopen it")
        resume = directory.exists()
        policy = {
            "wave": wave,
            "production_flow": CAMPAIGN_FLOW,
            "case_max_physical_calls": MAX_CASE_CONTACTS,
            "calls": WAVES[wave]["calls"],
            "reported_input_stop": WAVES[wave]["reported_input_stop"],
            "base_ledger_input_tokens": 2_000_000,
            "token_enforcement": "Controller stops between contacts; no in-flight hard ceiling",
        }
        path = directory / "campaign-policy.json"
        # Retired reviewer-backed campaigns must fail before opening or touching their ledger.
        if resume and (not path.exists() or json.loads(path.read_text()) != policy):
            raise ValueError(
                "Preserve the original campaign allowance; use a fresh author-only root"
            )
        super().__init__(directory, calls=int(WAVES[wave]["calls"]), runner=runner, resume=resume)
        if not resume:
            save_new(path, policy)
        self.before = self.budget.snapshot()

    def _remaining(self) -> float:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise CaseDeadlineExceeded("Case wall deadline exceeded; preserve draft and usage")
        return remaining

    def _check(self) -> None:
        self._verify()
        self._remaining()
        if (self.directory / "closed.json").exists():
            raise ValueError("Closed allowance cannot dispatch")
        usage = self.budget.snapshot()
        if (
            int(usage["physical_calls"] or 0) - int(self.before["physical_calls"] or 0)
            >= MAX_CASE_CONTACTS
        ):
            raise ConversationAllowanceExceeded(
                "First-attempt case exhausted its single author contact; no paid repair",
                error_code="case_first_attempt_contact_limit",
            )
        if (usage["input_tokens"] or 0) >= WAVES[self.wave]["reported_input_stop"]:
            raise ConversationAllowanceExceeded(
                "Campaign reported-input stop threshold reached; no new dispatch",
                error_code="campaign_reported_input_stop",
            )

    def stage_preflight(self, stage: str) -> None:
        if stage == "core-goal-participation-review":
            raise ValueError("Core Goal model review is retired; preserve historical receipts")
        self._check()
        self.budget.require_calls(stage_contact_minimum(stage, goals=True, correction=False), stage)

    def invoke(
        self,
        command: Any,
        prompt: str,
        workspace: Path,
        timeout: float,
        environment: Any = None,
        abort: Any = None,
    ) -> Any:
        self._check()
        effective = min(timeout, self._remaining())

        def check_abort() -> None:
            self._remaining()
            if abort is not None:
                abort()

        return super().invoke(command, prompt, workspace, effective, environment, check_abort)

    def event(self, value: dict[str, Any]) -> None:
        super().event(
            {
                **value,
                "case_id": self.case_id,
                "case_elapsed_seconds": time.monotonic() - self._case_start,
            }
        )

    def model(self, *, model: str, effort: str) -> CodexCliProvider:
        return CodexCliProvider(
            CodexCliConfig(model=model, reasoning_effort=effort, timeout_seconds=600),
            runner=self.invoke,
            tool_runner=self.invoke,
            mcp_event_sink=self.event,
            mcp_tool_result_sink=self.event,
            stage_preflight=self.stage_preflight,
        )

    def case_usage(self) -> dict[str, Any]:
        now = self.budget.snapshot()
        return {
            "wave": self.wave,
            "case_id": self.case_id,
            "before": self.before,
            "after": now,
            "case_physical_calls": int(now["physical_calls"] or 0)
            - int(self.before["physical_calls"] or 0),
            "elapsed_seconds": time.monotonic() - self._case_start,
        }


def close_wave(directory: Path, *, reason: str) -> dict[str, Any]:
    usage = json.loads((directory / "usage.json").read_text())
    if usage["in_flight_calls"]:
        raise ValueError("Cannot close while a model call remains in flight")
    allowance = json.loads((directory / "allowance.json").read_text())
    receipt = {
        "closed": True,
        "reason": reason,
        "physical_calls": usage["physical_calls"],
        "unused_calls_closed": allowance["calls"] - usage["physical_calls"],
        "unknown_input_calls": usage["unknown_input_calls"],
        "old_allowances_modified": False,
    }
    save_new(directory / "closed.json", receipt)
    return receipt
