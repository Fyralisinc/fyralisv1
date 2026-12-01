from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from typing import Protocol

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding_credential_custody import SourceCredentialProjectionPendingError
from fyralis.app.source_transport_recovery import retryable_source_transport_failure
from fyralis.connectors.github.errors import GitHubAcquisitionUnavailable
from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.jira.errors import JiraAcquisitionUnavailable
from fyralis.connectors.miro.errors import MiroAcquisitionUnavailable
from fyralis.connectors.notion.client import NotionAcquisitionUnavailable
from fyralis.connectors.slack.client import SlackAcquisitionUnavailable


class NativeAcquisitionRunnerV1(Protocol):
    """One bounded unit of an already-authorized native acquisition runner."""

    def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None: ...


@dataclass(frozen=True)
class SourceAcquisitionBindingV1:
    lifecycle: SourceConnectionLifecycleV1
    runner: NativeAcquisitionRunnerV1
    confirm_credential_projection: Callable[[], None] | None = None


SourceAcquisitionBindingsV1 = Callable[[], Sequence[SourceAcquisitionBindingV1]]


class SourceActivationSupervisorV1:
    """Runs activated native acquisition without joining it to the onboarding request path."""

    def __init__(
        self,
        bindings: Sequence[SourceAcquisitionBindingV1] | SourceAcquisitionBindingsV1,
        *,
        poll_interval_seconds: float = 1.0,
        retryable_failure: Callable[[Exception], bool] = retryable_source_transport_failure,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if poll_interval_seconds <= 0:
            raise ValueError("source activation poll interval must be positive")
        self._bindings = bindings if callable(bindings) else lambda: tuple(bindings)
        self._poll_interval_seconds = poll_interval_seconds
        self._retryable_failure = retryable_failure
        self._monotonic = monotonic
        self._retries: dict[tuple[str, int], tuple[int, float]] = {}
        self._discovery_retry: tuple[int, float] = (0, 0.0)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._thread_lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    def process_once(self) -> int:
        """Process every currently active binding once and return the attempted count."""

        attempted = 0
        if self._monotonic() < self._discovery_retry[1]:
            return 0
        try:
            bindings = self._bindings()
        except Exception as error:
            if not isinstance(error, SourceCredentialProjectionPendingError) and not (
                self._retryable_failure(error)
            ):
                raise
            self._discovery_retry = self._next_retry(self._discovery_retry[0], error)
            return 0
        self._discovery_retry = (0, 0.0)
        current_keys = {
            (
                b.lifecycle.snapshot.connector_installation_id,
                b.lifecycle.snapshot.installation_generation,
            )
            for b in bindings
        }
        self._retries = {k: v for k, v in self._retries.items() if k in current_keys}
        for binding in bindings:
            snapshot = binding.lifecycle.snapshot
            key = (snapshot.connector_installation_id, snapshot.installation_generation)
            if snapshot.state not in {
                SourceConnectionStateV1.ACTIVE,
                SourceConnectionStateV1.HEALTHY,
            }:
                self._retries.pop(key, None)
                continue
            failures, next_attempt = self._retries.get(key, (0, 0.0))
            if self._monotonic() < next_attempt:
                continue
            attempted += 1
            generation = snapshot.installation_generation
            on_initial_backfill_complete = _initial_backfill_callback(binding.lifecycle, generation)

            try:
                if binding.confirm_credential_projection is not None:
                    binding.confirm_credential_projection()
                binding.runner.process_once(
                    on_initial_backfill_complete=on_initial_backfill_complete
                )
            except Exception as error:
                if isinstance(error, SourceCredentialProjectionPendingError) or (
                    self._retryable_failure(error)
                ):
                    self._retries[key] = self._next_retry(failures, error)
                    continue
                self._retries.pop(key, None)
                if binding.lifecycle.snapshot.state in {
                    SourceConnectionStateV1.ACTIVE,
                    SourceConnectionStateV1.HEALTHY,
                }:
                    logging.getLogger(__name__).error(
                        "Source %s generation %s requires action after %s",
                        snapshot.connector_installation_id,
                        generation,
                        type(error).__name__,
                    )
                    binding.lifecycle.require_action(installation_generation=generation)
            else:
                self._retries.pop(key, None)
        return attempted

    def _next_retry(self, failures: int, error: Exception | None = None) -> tuple[int, float]:
        delay = min(30, 2 ** min(failures, 5))
        if isinstance(
            error,
            (
                SourceHttpUnavailable,
                GitHubAcquisitionUnavailable,
                NotionAcquisitionUnavailable,
                JiraAcquisitionUnavailable,
                MiroAcquisitionUnavailable,
                SlackAcquisitionUnavailable,
            ),
        ):
            delay = max(delay, error.retry_after_seconds)
        return min(failures + 1, 6), self._monotonic() + delay

    def start(self) -> None:
        with self._thread_lock:
            if self.is_running:
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run,
                name="fyralis-source-activation",
                daemon=True,
            )
            self._thread.start()

    def stop(self) -> None:
        with self._thread_lock:
            thread = self._thread
            if thread is None:
                return
            self._stop.set()
        thread.join()
        with self._thread_lock:
            if self._thread is thread:
                self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            # Direct process_once callers receive discovery failures. The long-lived supervisor
            # retries them so one transient artifact/store failure cannot stop every source.
            with suppress(Exception):
                self.process_once()
            self._stop.wait(self._poll_interval_seconds)


def _initial_backfill_callback(
    lifecycle: SourceConnectionLifecycleV1, generation: int
) -> Callable[[], None]:
    recorded = False

    def complete() -> None:
        nonlocal recorded
        if recorded:
            return
        if lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE:
            lifecycle.record_initial_sync_healthy(installation_generation=generation)
        recorded = True

    return complete


__all__ = [
    "NativeAcquisitionRunnerV1",
    "SourceAcquisitionBindingV1",
    "SourceAcquisitionBindingsV1",
    "SourceActivationSupervisorV1",
]
