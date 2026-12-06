"""Finite polling of existing Work and durable Learning consumers; no intake dispatch."""

from __future__ import annotations

import time
from collections.abc import Callable
from threading import Event, Thread
from typing import Any

from fyralis.app.runtime_settings import AutomationSettings
from fyralis.foundation import ObjectId, PrincipalContext


class PilotAutomationLoop:
    def __init__(
        self,
        runtime: Any,
        principal: PrincipalContext,
        settings: AutomationSettings,
        *,
        authorized: bool,
        record: Callable[[dict[str, Any]], None],
        human_reports_only: bool = False,
        learning_owner_object_id: ObjectId | None = None,
        learning_admission: Callable[[PrincipalContext], None] | None = None,
    ) -> None:
        if not authorized:
            raise PermissionError("Automatic pilot work needs an explicit host grant")
        if not settings.enabled:
            raise ValueError("Automatic pilot work is disabled in the active settings")
        if human_reports_only and (
            settings.run_work
            or not settings.run_learning
            or getattr(runtime, "human_inquiry_worker", None) is None
        ):
            raise ValueError("Reports-only processing requires its installed worker and no Work")
        self.human_reports_only = human_reports_only
        if not human_reports_only and settings.run_learning and runtime.learning_worker is None:
            raise ValueError("Automatic Learning requires its configured native model and worker")
        if (
            not human_reports_only
            and settings.run_learning
            and getattr(runtime.learning_worker, "_goal_review", None) is not None
        ):
            raise ValueError("Automatic Learning requires a worker without a separate reviewer")
        if settings.run_work and runtime.work_installation is None:
            raise ValueError("Automatic Work requires an explicitly installed Work service")
        self.runtime, self.principal, self.settings = runtime, principal, settings
        self.record = record
        self.learning_owner_options = (
            {"fallback_owner_object_id": learning_owner_object_id}
            if learning_owner_object_id is not None
            else {}
        )
        self.learning_admission = learning_admission
        self.stopping = Event()
        self.work = (
            runtime.work_installation.worker(
                principal=lambda tenant, actor: (
                    principal
                    if (tenant, actor) == (principal.tenant_id, principal.principal_id)
                    else None
                )
            )
            if settings.run_work
            else None
        )
        self.last: dict[str, Any] = {"status": "not_started"}
        self.deadline: float | None = None
        self.thread = Thread(target=self._run, name="bounded-pilot-automation", daemon=True)

    def _save(self, result: dict[str, Any]) -> dict[str, Any]:
        self.last = result
        try:
            self.record(result)
        except Exception:
            self.stopping.set()
            self.last = {"status": "failed", "error": "status_record_failed"}
            raise
        return result

    def run_once(self) -> dict[str, Any]:
        if self.stopping.is_set():
            return {"status": "stopped"}
        result: dict[str, Any] = {"status": "running"}
        try:
            if self.work is not None:
                frames = self.work.run_once(limit=1)
                result["work"] = [
                    {"work_id": frame.request.command_id, "status": frame.status}
                    for frame in frames
                ]
                if any(frame.status in {"failed", "needs_attention"} for frame in frames):
                    result["status"] = "needs_attention"
                    self.stopping.set()
                    return self._save(result)
            if self.deadline is not None and time.monotonic() >= self.deadline:
                self.stopping.set()
            if self.settings.run_learning and not self.stopping.is_set():
                human_worker = getattr(self.runtime, "human_inquiry_worker", None)
                if human_worker is not None:
                    result["human_replies"] = human_worker.run_once(self.principal, limit=1)
                if self.human_reports_only:
                    if any(
                        item.get("status") not in {"complete", "blocked"}
                        for item in result["human_replies"].get("items", [])
                    ):
                        result["status"] = "needs_attention"
                        self.stopping.set()
                    return self._save(result)
                if self.learning_admission is not None:
                    self.learning_admission(self.principal)
                    if self.stopping.is_set() or (
                        self.deadline is not None and time.monotonic() >= self.deadline
                    ):
                        self.stopping.set()
                        return self._save(result)
                learning = self.runtime.learning_worker.run_once(
                    self.principal,
                    max_passes=self.settings.learning_max_passes_per_cycle,
                    hold_on_failure=True,
                    **self.learning_owner_options,
                )
                result["learning"] = learning
                ordinary_checkpoint = learning["status"] == "budget_paused" and learning.get(
                    "checkpoint_reason"
                ) in {"question_yield", "time_budget"}
                if not ordinary_checkpoint and learning["status"] not in {
                    "completed",
                    "not_due",
                    "busy",
                    "running",
                    "publication_pending",
                }:
                    result["status"] = "needs_attention"
                    self.stopping.set()
            return self._save(result)
        except Exception as error:
            self.stopping.set()
            return self._save({"status": "failed", "error": type(error).__name__})

    def _run(self) -> None:
        end = time.monotonic() + self.settings.lifetime_seconds
        self.deadline = end
        while not self.stopping.is_set() and time.monotonic() < end:
            self.run_once()
            self.stopping.wait(min(self.settings.poll_seconds, max(0, end - time.monotonic())))
        if self.last.get("status") not in {"failed", "needs_attention"}:
            self._save({"status": "stopped"})

    def start(self) -> None:
        self.thread.start()

    def close(self, timeout: float = 270) -> None:
        self.stopping.set()
        if self.thread.ident is not None:
            self.thread.join(timeout)
            if self.thread.is_alive():
                raise TimeoutError("Current pilot contact is still settling; preserve its receipts")
