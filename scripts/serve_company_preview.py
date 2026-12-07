#!/usr/bin/env python3
"""Serve existing company records with explicitly admitted product operations."""

import argparse
import asyncio
import fcntl
import hashlib
import json
import logging
import os
import re
from collections.abc import Callable
from pathlib import Path
from threading import Lock, RLock
from typing import Any

import uvicorn
from pydantic import SecretStr

from fyralis.answering.errors import QuestionNotAnswered
from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.migrations import load_migration_bundle
from fyralis.evidence import signal_type_catalog
from fyralis.foundation import (
    ObjectId,
    PrincipalContext,
    PrincipalId,
    PostgresSessionLocks,
    PursuitDispatchDenied,
    TenantId,
)
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import BrowserSessionView, ProductOperatorRouter
from fyralis.providers.codex_transport import CodexCliConfig, CodexCliInputReservation, _run_process
from fyralis.providers.conversation_usage import (
    SETTLED_NATIVE_CLI_DELIVERY_LOSS,
    ConversationAllowanceExceeded,
    ConversationBudget,
    ConversationUsage,
    http_usage,
    settled_http_usage,
    stage_contact_minimum,
    validated_http_usage,
)
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticExecutionConfig,
)
from scripts.browser_origin import https_origin


class NoModel:
    def deliberate(self, request: Any) -> Any:
        raise QuestionNotAnswered("Ask answering has not been enabled in this preview")


def assert_preview_schema(connection: Any) -> None:
    """Reject a mismatched release before saved reads can silently disappear."""
    bundle = load_migration_bundle()
    expected = {
        (component.name, path): bundle.file_digests[path]
        for component in bundle.components
        for path in component.migrations
    }
    applied = {
        (component, path): checksum
        for component, path, checksum in connection.execute(
            "SELECT component,migration_id,checksum FROM fyralis_migrations.applied_migrations"
        )
    }
    if applied != expected:
        raise RuntimeError(
            "Preview schema does not match this runtime. Apply its existing migration "
            "bundle before starting the preview."
        )


def _stateless_learning_questions(body: dict[str, Any]) -> set[str]:
    if (
        body.get("tools") != []
        or body.get("tool_choice") != "none"
        or body.get("store") is not False
        or body.get("stream") is not True
        or any(body.get(key) for key in ("previous_response_id", "conversation", "background"))
    ):
        return set()
    for message in body.get("input", ()):
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        texts = (
            [content]
            if isinstance(content, str)
            else [item.get("text", "") for item in content or () if isinstance(item, dict)]
        )
        for text in texts:
            if not isinstance(text, str):
                continue
            for marker in ("HOST LEARNING INPUT\n", "HOST LEARNING BATCH\n"):
                if marker in text:
                    try:
                        packet, _ = json.JSONDecoder().raw_decode(text.split(marker, 1)[1].lstrip())
                        questions = (
                            [packet] if marker == "HOST LEARNING INPUT\n" else packet["questions"]
                        )
                        names = {row["question"] for row in questions}
                        if len(names) == len(questions) and all(
                            isinstance(n, str) and n for n in names
                        ):
                            return names
                    except (ValueError, TypeError, KeyError):
                        return set()
    return set()


def _unfinished_responses_stream(raw: bytes) -> bool:
    created = []
    for line in raw.splitlines():
        if not line.startswith(b"data: "):
            continue
        try:
            event = json.loads(line[6:])
        except (ValueError, UnicodeError):
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") in {"response.completed", "response.failed", "response.incomplete"}:
            return False
        if event.get("type") == "response.created":
            response = event.get("response")
            if (
                isinstance(response, dict)
                and isinstance(response.get("id"), str)
                and response["id"]
            ):
                created.append(response["id"])
    return len(created) == 1


class AskCalls:
    """Fresh, bounded preview allowance; every dispatch is reserved before contact."""

    def __init__(
        self,
        directory: Path,
        *,
        calls: int,
        runner: Any = _run_process,
        resume: bool = False,
        input_bytes: int = 20_000_000,
        input_tokens: int = 2_000_000,
        before_contact: Any = lambda: None,
    ) -> None:
        before_contact()
        self.before_contact = before_contact
        self.call_limit, self._closed, self._blocked = calls, False, False
        self.pursuit_gate = self.pursuit_transport = None
        self._http_contacts: dict[str, Any] = {}
        self._http_events: set[int] = set()
        self._learning_retry: tuple[frozenset[str], int] | None = None
        self.budget = ConversationBudget(
            calls=calls, input_bytes=input_bytes, input_tokens=input_tokens
        )
        allowance = {"calls": calls, "input_bytes": input_bytes, "input_tokens": input_tokens}
        if not resume:
            directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        self._lease = os.fdopen(
            os.open(directory / "host.lock", os.O_RDWR | os.O_CREAT, 0o600), "w"
        )
        try:
            fcntl.flock(self._lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if resume:
                if json.loads((directory / "allowance.json").read_text()) != allowance:
                    raise ValueError("Ask restart must preserve the original allowance")
                checkpoint = directory / "accounting.json"
                if not checkpoint.exists():
                    raise ValueError(
                        "Legacy Ask accounting requires explicit receipt reconciliation"
                    )
                saved = json.loads(checkpoint.read_text())
                if saved.get("version") != 1 or not isinstance(saved.get("http_contacts"), dict):
                    raise ValueError("Invalid saved Ask accounting")
                usage = saved["usage"]
                self._http_contacts = saved["http_contacts"]
                if any(v is not None and (type(v) is not int or v < 0) for v in usage.values()):
                    raise ValueError("Invalid saved Ask usage")
                self.budget.usage = ConversationUsage(**usage)
                spent = self.budget.usage.physical_calls
                requests = sorted(directory.glob("call-*-request.json"))
                if (
                    spent > calls
                    or len(requests) != spent
                    or any(
                        not (directory / f"call-{ordinal:04d}-request.json").exists()
                        or not any(
                            (directory / f"call-{ordinal:04d}-{kind}.json").exists()
                            for kind in ("response", "failure")
                        )
                        for ordinal in range(1, spent + 1)
                    )
                ):
                    raise ValueError("Unsettled Ask dispatch; preserve receipts before restart")
        except BaseException:
            self.close()
            raise
        self.directory, self.runner = directory, runner
        self._dispatch_lock, self._receipt_lock = Lock(), RLock()
        if resume:
            try:
                journal = directory / "events.jsonl"
                if journal.exists():
                    self._http_events = {
                        e["ordinal"]
                        for line in journal.read_text().splitlines()
                        if (e := json.loads(line)).get("event") == "provider_completed"
                        and type(e.get("ordinal")) is int
                    }
                known_inputs = known_outputs = known_contacts = held = 0
                for contact, record in self._http_contacts.items():
                    if (
                        not contact.isdigit()
                        or not 1 <= int(contact) <= spent
                        or record.get("state") not in {"reserved", "known", "unknown"}
                        or type(record.get("reserved")) is not int
                        or record["reserved"] < 0
                    ):
                        raise ValueError("Invalid saved HTTP reservation")
                    if record["state"] == "reserved":
                        response = directory / f"call-{int(contact):04d}-failure.json"
                        if not response.exists():
                            response = directory / f"call-{int(contact):04d}-response.json"
                        if not response.exists():
                            raise ValueError(
                                "Unsettled Ask dispatch; preserve receipts before restart"
                            )
                        receipt = json.loads(response.read_text())
                        self.budget.restore_call(
                            int(contact), input_token_reservation=record["reserved"]
                        )
                        self.finish_http(
                            contact,
                            receipt["body"].encode(),
                            receipt["status"],
                            receipt.get("failure"),
                        )
                    elif record["state"] == "unknown":
                        self._blocked = True
                    if record["state"] == "known":
                        receipt = json.loads(
                            (directory / f"call-{int(contact):04d}-response.json").read_text()
                        )
                        raw = receipt["body"].encode()
                        measured = http_usage(raw)
                        fingerprint = hashlib.sha256(
                            json.dumps([receipt["status"], receipt.get("failure")]).encode() + raw
                        ).hexdigest()
                        if (
                            measured is None
                            or measured != validated_http_usage(receipt["usage"])
                            or settled_http_usage(raw, receipt["status"], receipt.get("failure"))
                            is None
                            or not 200 <= receipt["status"] < 300
                            or fingerprint != record.get("fingerprint")
                        ):
                            raise ValueError(
                                "Known HTTP receipt differs from its accounting checkpoint"
                            )
                        if receipt.get("failure") not in (None, SETTLED_NATIVE_CLI_DELIVERY_LOSS):
                            self._blocked = True
                        known_inputs += measured["input_tokens"]
                        known_outputs += measured["output_tokens"]
                        known_contacts += 1
                    else:
                        held += record["reserved"]
                current = self.budget.snapshot()
                if (
                    (current["input_tokens"] or 0) < known_inputs
                    or (current["output_tokens"] or 0) < known_outputs
                    or current["reported_turns"] < known_contacts
                    or current["reserved_input_tokens"] < held
                    or (
                        len(self._http_contacts) == spent
                        and (
                            current["reserved_input_tokens"] != held
                            or (current["input_tokens"] or 0) != known_inputs
                            or (current["output_tokens"] or 0) != known_outputs
                            or current["reported_turns"] != known_contacts
                        )
                    )
                ):
                    raise ValueError("HTTP usage differs from its contact receipts")
                self.save("usage.json", self.budget.snapshot())
            except BaseException:
                self.close()
                raise
        if not resume:
            self.save("allowance.json", allowance)
            self.save_budget()

    def close(self) -> None:
        self._closed = True
        self._lease.close()

    def save(self, name: str, value: Any) -> None:
        with self._receipt_lock:
            if name == "usage.json":
                # One atomic authority for aggregate counters and applied contact identities.
                # usage.json remains the existing read projection, rebuilt after a crash.
                self.save(
                    "accounting.json",
                    {"version": 1, "usage": value, "http_contacts": self._http_contacts},
                )
            path = self.directory / name
            temporary = path.with_suffix(".next")
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, "w") as stream:
                json.dump(value, stream, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)

    def save_budget(self) -> None:
        with self._receipt_lock:
            self.save("usage.json", self.budget.snapshot())
            self.save("budget-status.json", self.budget.admission_status())

    def event(self, value: dict[str, Any]) -> None:
        with self._receipt_lock:
            self.budget.observe(value)
            descriptor = os.open(
                self.directory / "events.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600
            )
            with os.fdopen(descriptor, "a") as stream:
                stream.write(json.dumps(value, sort_keys=True) + "\n")
            self.save_budget()

    def stage_preflight(self, stage: str) -> None:
        # Preview assimilation is State-only. Personal views still require their
        # independent review; conditional semantic corrections are not mandatory minima.
        self.budget.require_calls(stage_contact_minimum(stage), stage)

    def check_host_contact(self) -> None:
        if self._closed or self._blocked or (self.directory / "blocked.json").exists():
            raise PermissionError("The shared host transport is closed or has unknown usage")
        self.before_contact()

    def prepare_learning_stream_retry(self, questions: tuple[str, ...]) -> dict[str, object] | None:
        """Open a bounded continuation for one recorded stateless Learning stream alone."""
        self.before_contact()
        with self._dispatch_lock, self._receipt_lock:
            if self._closed or not self._blocked or self._learning_retry is not None:
                return None
            usage = self.budget.snapshot()
            ordinal = int(usage["physical_calls"] or 0)
            record = self._http_contacts.get(str(ordinal))
            if (
                usage["unknown_input_calls"] != 1
                or usage["in_flight_calls"] != 0
                or ordinal >= self.call_limit
                or not record
                or record["state"] != "unknown"
                or len(self._http_contacts) != ordinal
            ):
                return None
            try:
                blocked = json.loads((self.directory / "blocked.json").read_text())
                receipt = json.loads(
                    (self.directory / f"call-{ordinal:04d}-failure.json").read_text()
                )
                body = json.loads((self.directory / f"call-{ordinal:04d}-request.json").read_text())
            except (OSError, ValueError):
                return None
            requested = _stateless_learning_questions(body)
            if blocked != {"reason": "unknown_model_usage", "ordinal": ordinal} or not (
                requested and requested <= set(questions)
            ):
                return None
            failure = receipt["failure"]
            raw = receipt["body"].encode()
            checksum = hashlib.sha256(raw).hexdigest()
            if (
                receipt["status"] != 200
                or failure not in {"IncompleteRead", "TimeoutError"}
                or receipt["usage"] is not None
                or http_usage(raw) is not None
                or record["fingerprint"]
                != hashlib.sha256(json.dumps([200, failure]).encode() + raw).hexdigest()
                or not _unfinished_responses_stream(raw)
            ):
                return None
            matches = []
            for manifest in (self.directory / "pursuit-http").glob("*/transport.json"):
                transport = json.loads(manifest.read_text())
                if not transport["closed"]:
                    continue
                reserved = [event for event in transport["events"] if event["event"] == "reserved"]
                settled = [event for event in transport["events"] if event["event"] == "settled"]
                if len(reserved) != 1 or len(settled) != 1:
                    continue
                start, finish = reserved[0], settled[0]
                if (
                    start["request_sha256"] == record["request_sha256"]
                    and start["request_id"] == finish["request_id"]
                    and finish["http_status"] == 200
                    and not finish["known"]
                    and finish["failure"] == failure
                    and finish["usage"] is None
                    and finish["response_sha256"] == checksum
                    and (manifest.parent / (finish["request_id"] + ".body")).read_bytes() == raw
                ):
                    matches.append(manifest)
            if len(matches) != 1:
                return None
            self.budget.retain_interrupted_call(record["reserved"])
            self._learning_retry = (frozenset(questions), ordinal)
            self.save_budget()
            return {
                "ordinal": ordinal,
                "response_sha256": checksum,
                "reserved_input_tokens": record["reserved"],
            }

    def check_pursuit_contact(self, pursuit_id: str = "") -> None:
        if self.pursuit_gate is None or self._closed:
            raise PermissionError("Pursuit transport is closed or unqualified")
        self.pursuit_gate()
        if self._learning_retry is None:
            self.check_host_contact()
        else:
            _, ordinal = self._learning_retry
            blocked = json.loads((self.directory / "blocked.json").read_text())
            if blocked != {"reason": "unknown_model_usage", "ordinal": ordinal}:
                raise PermissionError("Learning recovery allowance has a new hold")
            self.before_contact()
        if self.budget.snapshot()["physical_calls"] >= self.call_limit:
            raise PursuitDispatchDenied(
                "The shared host allowance is exhausted", reason="model_limit"
            )

    def configure_pursuits(
        self, config: Any, require_proof: Any, *, auth_source: Path | None = None
    ) -> None:
        from fyralis.providers.qualified_transport import QualifiedPursuitTransport

        require_proof()
        self.pursuit_gate = require_proof
        self.pursuit_transport = QualifiedPursuitTransport(
            model=config.model,
            require_proof=require_proof,
            authorize_contact=self.check_pursuit_contact,
            receipts=self.directory / "pursuit-http",
            auth_source=auth_source or Path.home() / ".codex/auth.json",
            call_timeout=config.timeout_seconds,
            host_reserve=self.reserve_http,
            host_finish=self.finish_http,
        )

    def reserve_http(self, raw: bytes) -> str:
        with self._dispatch_lock, self._receipt_lock:
            self.check_pursuit_contact()
            if self._learning_retry is not None:
                questions, _ = self._learning_retry
                requested = _stateless_learning_questions(json.loads(raw))
                if not requested or not requested <= questions:
                    raise PermissionError(
                        "Interrupted Learning allowance covers only the pending questions"
                    )
            try:
                self.budget.begin_call(raw.decode(), b"{}", input_token_reservation=len(raw) + 1024)
            except ConversationAllowanceExceeded as error:
                if (
                    error.error_code
                    in {
                        "conversation_input_bytes_exhausted",
                        "conversation_input_tokens_exhausted",
                    }
                    and self.budget.admission_status()["dispatch"] == "available"
                    and self.budget.snapshot()["in_flight_calls"] == 0
                ):
                    raise CodexCliInputReservation(str(error)) from error
                raise PursuitDispatchDenied(str(error), reason="model_limit") from error
            ordinal = self.budget.snapshot()["physical_calls"]
            self.save(f"call-{ordinal:04d}-request.json", json.loads(raw))
            self._http_contacts[str(ordinal)] = {
                "state": "reserved",
                "reserved": len(raw) + 1024,
                "request_sha256": hashlib.sha256(raw).hexdigest(),
            }
            self.save("usage.json", self.budget.snapshot())
            return str(ordinal)

    def finish_http(
        self, contact: str, raw: bytes, status: int | None, failure: str | None
    ) -> None:
        usage = http_usage(raw)
        fingerprint = hashlib.sha256(json.dumps([status, failure]).encode() + raw).hexdigest()
        with self._receipt_lock:
            ordinal = int(contact)
            record = self._http_contacts.get(contact)
            if record is None:
                raise ValueError("HTTP completion has no native reservation")
            if record["state"] != "reserved":
                if record.get("fingerprint") != fingerprint:
                    self._blocked = True
                    self.save(
                        "blocked.json", {"reason": "conflicting_http_receipt", "ordinal": ordinal}
                    )
                    raise ValueError("Conflicting HTTP settlement; preserve the original receipt")
                return
            known = settled_http_usage(raw, status, failure) is not None
            receipt = {
                "body": raw.decode(errors="replace"),
                "usage": usage,
                "status": status,
                "failure": failure,
                **({"type": failure} if failure is not None else {}),
            }
            if not known:
                self.budget.finish_call(ordinal)
                self._blocked = True
            self.save(f"call-{ordinal:04d}-{'response' if known else 'failure'}.json", receipt)
            record.update(state="known" if known else "unknown", fingerprint=fingerprint)
            if not known:
                self.save("blocked.json", {"reason": "unknown_model_usage", "ordinal": ordinal})
                self.save_budget()
                return
            self.budget.record_output(raw)
            event = {
                "event": "provider_completed",
                "ordinal": ordinal,
                "usage": usage,
                "reserved_input_tokens": record["reserved"],
            }
            self.budget.observe(event)
            if ordinal not in self._http_events:
                descriptor = os.open(
                    self.directory / "events.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600
                )
                with os.fdopen(descriptor, "a") as stream:
                    stream.write(json.dumps(event, sort_keys=True) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                self._http_events.add(ordinal)
            self.save_budget()
            if failure not in (None, SETTLED_NATIVE_CLI_DELIVERY_LOSS):
                self._blocked = True
                self.save("blocked.json", {"reason": "model_delivery_failed", "ordinal": ordinal})

    def invoke(
        self,
        command: Any,
        prompt: str,
        workspace: Path,
        timeout: float,
        environment: Any = None,
        abort: Any = None,
    ) -> Any:
        from fyralis.providers.pursuit_dispatch import current_pursuit_id

        if current_pursuit_id() is not None:
            self.check_pursuit_contact()
            assert self.pursuit_transport is not None
            return self.pursuit_transport.runner("work_A")(
                command, prompt, workspace, timeout, environment, abort
            )
        ordinal = None
        primary_error: BaseException | None = None
        # Maintenance's CLI process must not block independent Product API dispatch.
        # Both lanes reserve through the same short lock and the same durable allowance.
        try:
            with self._dispatch_lock, self._receipt_lock:
                self.check_host_contact()
                schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
                ordinal = self.budget.begin_call(prompt, schema)
                self.save_budget()
                self.save(
                    f"call-{ordinal:04d}-request.json",
                    {
                        "prompt": prompt,
                        "schema": json.loads(schema),
                        "timeout_seconds": timeout,
                    },
                )
                child_environment = dict(environment or {})
                child_environment["FYRALIS_GOAL_API_TOKEN"] = ""

            def event(value: dict[str, Any]) -> None:
                self.event({**value, "physical_call_ordinal": ordinal})

            def check_abort() -> None:
                if abort is not None:
                    abort()
                self.budget.check_observed_input_bytes()

            return self.runner(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=child_environment,
                abort=check_abort,
                diagnostic_sink=event,
                interaction_sink=event,
            )
        except BaseException as error:
            primary_error = error
            if ordinal is not None:
                try:
                    self.save(
                        f"call-{ordinal:04d}-failure.json",
                        {"type": type(error).__name__, "message": str(error)},
                    )
                except BaseException as receipt_error:
                    error.add_note("Failure receipt also failed: " + type(receipt_error).__name__)
            raise
        finally:
            if ordinal is not None:
                self.budget.finish_call(ordinal)
                try:
                    response = Path(command[command.index("--output-last-message") + 1])
                    if response.exists():
                        output = response.read_bytes()
                        self.budget.record_output(output)
                        self.save(f"call-{ordinal:04d}-response.json", {"text": output.decode()})
                    self.save_budget()
                except BaseException as receipt_error:
                    if primary_error is None:
                        raise
                    primary_error.add_note(
                        "Final call receipt also failed: " + type(receipt_error).__name__
                    )

    def invoke_response(self, body: dict[str, Any], send: Any) -> dict[str, Any]:
        from uuid import uuid4

        from fyralis.providers.pursuit_dispatch import current_dispatch

        scope = current_dispatch()
        if scope is None:
            # Ordinary Ask reports an unsettled charge to its caller as an allowance hold.
            if self.budget.snapshot()["unknown_input_calls"]:
                self.budget.require_calls(1, "Ask")
            return self._invoke_response(body, send)
        self.check_pursuit_contact()
        if scope.require_live_gate is None:
            raise PermissionError("Missing native pursuit proof")
        scope.require_live_gate()
        request_id = "responses:" + uuid4().hex
        scope.reserve(request_id, "model")
        sent = False

        def checked_send(value):
            nonlocal sent
            sent = True
            return send(value)

        try:
            result = self._invoke_response(body, checked_send)
        except BaseException as error:
            scope.settle(request_id, known=not sent, receipt={"provider_dispatched": sent})
            if sent:
                self._blocked = True
                self.save("blocked.json", {"reason": "unknown_model_usage"})
            if not sent and isinstance(error, ConversationAllowanceExceeded):
                raise PursuitDispatchDenied(str(error), reason="model_limit") from error
            raise
        known = validated_http_usage(result.get("usage")) is not None
        scope.settle(
            request_id,
            known=known,
            receipt={"usage": result.get("usage"), "provider_dispatched": True},
        )
        if not known:
            self._blocked = True
            self.save("blocked.json", {"reason": "unknown_model_usage"})
        return result

    def _invoke_response(self, body: dict[str, Any], send: Any) -> dict[str, Any]:
        """Reserve durably under the lock; independent HTTP calls may then overlap."""
        schema = json.dumps(body["text"]["format"]["schema"]).encode()
        # UTF-8 bytes conservatively bound text tokens; include envelope headroom.
        # An indeterminate transport failure retains this reservation across restart.
        reserved = len(json.dumps(body).encode()) + 1024
        with self._dispatch_lock, self._receipt_lock:
            self.check_host_contact()
            ordinal = self.budget.begin_call(
                body.get("instructions", "") + body["input"],
                schema,
                input_token_reservation=reserved,
            )
            self.save(f"call-{ordinal:04d}-request.json", body)
            self._http_contacts[str(ordinal)] = {
                "state": "reserved",
                "reserved": reserved,
                "request_sha256": hashlib.sha256(json.dumps(body).encode()).hexdigest(),
            }
            self.save_budget()
        try:
            result = send(body)
        except BaseException as error:
            try:
                self.finish_http(str(ordinal), b"", None, type(error).__name__)
            except BaseException as receipt_error:
                error.add_note("Failure receipt also failed: " + type(receipt_error).__name__)
            raise
        raw = json.dumps(result).encode()
        try:
            self.finish_http(str(ordinal), raw, 200, None)
            if settled_http_usage(raw, 200, None) is None:
                # The provider did respond. Keep its exact answer alongside the unknown-usage receipt.
                self.save(f"call-{ordinal:04d}-response.json", result)
        finally:
            self.budget.finish_call(ordinal)
        return result


def preview_host(
    product: Any,
    static_root: Path,
    *,
    company_writes: bool = False,
    work_reads: bool = False,
    work_writes: bool = False,
    invoice_writes: bool = False,
    analytics_writes: bool = False,
    settings_writes: bool = False,
    feedback_writes: bool = False,
    human_report_writes: bool = False,
    on_shutdown: Callable[[], None] | None = None,
    release_manifest: Path | None = None,
    runtime_root: Path | None = None,
) -> Any:
    from fyralis.app.jagadamba_analytics import ANALYTICS_RESOURCES

    if release_manifest is not None:
        from scripts.company_release import verify_release

        verify_release(release_manifest, static_root=static_root, runtime_root=runtime_root)
    files = {
        "/": ("index.html", "text/html; charset=utf-8"),
        "/main.js": ("main.js", "text/javascript; charset=utf-8"),
        "/main.css": ("main.css", "text/css; charset=utf-8"),
    }
    for asset in (static_root / "assets").glob("*"):
        content_type = {
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".woff2": "font/woff2",
        }.get(asset.suffix)
        if asset.is_file() and content_type is not None:
            files["/assets/" + asset.name] = ("assets/" + asset.name, content_type)

    # Capture one release before accepting requests. An evicted cloud-backed file
    # must never block the event loop and prevent unrelated API requests.
    static_files = {
        path: ((static_root / name).read_bytes(), content_type)
        for path, (name, content_type) in files.items()
        if (static_root / name).is_file()
    }
    # Portfolio traversals must not occupy every executor worker and DB connection.
    # A single admitted bulk read leaves room for a Goal, original source and Ask.
    bulk_reads = asyncio.Semaphore(1)
    catalog_reads = asyncio.Semaphore(1)
    bulk_paths = {
        "/company/home",
        "/company/projection",
        "/company/cards",
        "/company/personal-goals",
        "/company/review-queue",
        "/company/context",
        "/company/assessment-coverage",
    }

    async def admit_bulk(receive: Any, lane: asyncio.Semaphore) -> bool:
        if not lane.locked():
            await lane.acquire()
            return True

        async def disconnected() -> None:
            while (await receive())["type"] != "http.disconnect":
                await asyncio.sleep(0)

        turn = asyncio.create_task(lane.acquire())
        gone = asyncio.create_task(disconnected())
        claimed = False
        try:
            done, _ = await asyncio.wait((turn, gone), return_when=asyncio.FIRST_COMPLETED)
            if gone in done:
                return False
            claimed = True
            return True
        finally:
            for task in (turn, gone):
                if not task.done():
                    task.cancel()
            await asyncio.gather(turn, gone, return_exceptions=True)
            if not claimed and not turn.cancelled() and turn.exception() is None:
                lane.release()

    async def host(scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":

            async def lifecycle_receive() -> Any:
                message = await receive()
                if message["type"] == "lifespan.shutdown" and on_shutdown is not None:
                    # Reject further borrows before asyncio joins read workers. An
                    # in-use transaction keeps its connection until it returns it.
                    on_shutdown()
                return message

            await product(scope, lifecycle_receive, send)
            return
        path, method = scope["path"], scope["method"]
        if path.startswith("/api/"):
            api_path = path[4:]
            route = api_path.strip("/").split("/")
            admitted_follow_up_share = (
                work_writes
                and method in {"POST", "DELETE"}
                and re.fullmatch(r"/workspace/follow-ups/[0-9a-f]{64}/share", api_path)
            )
            admitted_work_write = (
                work_writes
                and method == "POST"
                and (
                    api_path == "/work"
                    or api_path.startswith("/work/")
                    or api_path == "/artifacts"
                    or api_path.startswith("/artifacts/")
                    or api_path == "/ask/commitments"
                    or api_path == "/workspace/follow-ups/record"
                    or re.fullmatch(
                        r"/workspace/follow-ups/[0-9a-f]{64}/(?:accept|updates)", api_path
                    )
                    or (
                        len(route) == 4
                        and route[:2] == ["workspace", "attention"]
                        and bool(route[2])
                        and route[3] == "read"
                    )
                    or api_path == "/demonstrations"
                    or api_path.startswith("/demonstrations/")
                    or (
                        len(route) == 5
                        and route[0] == "goals"
                        and route[2] == "next"
                        and route[4] == "work"
                        and bool(route[1])
                        and bool(route[3])
                    )
                    or re.fullmatch(
                        r"/goals/[^/]+/pursuits/goal-pursuit:[0-9a-f]{64}/commands", api_path
                    )
                    or (
                        len(route) == 3
                        and route[0] == "capability-requests"
                        and route[2] == "work"
                        and bool(route[1])
                    )
                    or (
                        len(route) == 4
                        and route[:2] == ["workflows", "authoring"]
                        and bool(route[2])
                        and route[3] == "commands"
                    )
                    or re.fullmatch(r"/decisions/work-decision:[0-9a-f]{64}/commit", api_path)
                )
            )
            if (
                not company_writes
                and not admitted_work_write
                and not admitted_follow_up_share
                and not (analytics_writes and method == "POST" and api_path == "/ask/management")
                and not (
                    analytics_writes
                    and method == "POST"
                    and len(route) == 3
                    and route[0] == "analytics"
                    and route[1] in ANALYTICS_RESOURCES
                    and (
                        route[2] in {"import", "preferences"}
                        or (route[1] == "receivables" and route[2] == "promise-preview")
                    )
                )
                and not (
                    invoice_writes
                    and method == "POST"
                    and (
                        api_path
                        in {
                            "/invoices/import",
                            "/invoices/daily",
                            "/invoices/daily/exception",
                        }
                        or re.fullmatch(
                            r"/jagadamba/whatsapp/intake/[^/]+/(review|report)", api_path
                        )
                        or re.fullmatch(r"/invoices/invoice-[0-9a-f]{64}/reconcile", api_path)
                    )
                )
                and not (
                    human_report_writes
                    and method == "POST"
                    and (
                        api_path == "/ask/feedback"
                        or re.fullmatch(r"/jagadamba/whatsapp/intake/[0-9a-f]{64}/report", api_path)
                        or (
                            len(route) == 3
                            and route[0] == "human-questions"
                            and route[2] in {"replies", "actions"}
                        )
                        or (
                            len(route) == 3
                            and route[0] == "human-reports"
                            and route[2] == "reconsider"
                        )
                    )
                )
                and not (feedback_writes and api_path == "/ask/feedback" and method == "POST")
                and not (settings_writes and api_path == "/runtime-settings" and method == "PATCH")
                and method not in {"GET", "HEAD"}
                and api_path != "/session"
                and not (
                    method == "POST"
                    and (
                        api_path in {"/ask", "/ask/threads/draft", "/ask/follow-up-drafts"}
                        or (api_path.startswith("/ask/") and api_path.endswith("/cancel"))
                    )
                )
            ):
                body = json.dumps({"error": "read_only_preview"}).encode()
                await send(
                    {
                        "type": "http.response.start",
                        "status": 403,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
            if not company_writes and api_path == "/session" and method in {"GET", "POST"}:
                messages: list[dict[str, Any]] = []

                async def capture_session(message: dict[str, Any]) -> None:
                    messages.append(message)

                await product({**scope, "path": api_path}, receive, capture_session)
                if messages and 200 <= messages[0].get("status", 0) < 300:
                    body = json.loads(
                        b"".join(message.get("body", b"") for message in messages[1:])
                    )
                    operations = body.get("operations", {})
                    permitted = {
                        "ask",
                        "understanding",
                        "human_attention",
                        "invoices",
                        "shaurya_workspace",
                        "shaurya_workflow_home",
                        "shaurya_morning_brief",
                    }
                    if invoice_writes:
                        permitted.update(("invoice_import", "invoice_review", "invoice_reconcile"))
                    permitted.update(("analytics", "management_brief"))
                    for domain in ANALYTICS_RESOURCES:
                        permitted.add("analytics_" + domain)
                        if analytics_writes:
                            permitted.add("analytics_import_" + domain)
                            permitted.add("analytics_preferences_" + domain)
                    if settings_writes:
                        permitted.add("runtime_settings")
                    if feedback_writes:
                        permitted.add("feedback")
                    if human_report_writes:
                        permitted.add("human_reports")
                    if work_writes:
                        permitted.update(
                            (
                                "work",
                                "decision_commit",
                                "work_navigation",
                                "decisions_navigation",
                                "commitment_tracking",
                                "commitment_review",
                                "simulated_staff_questions",
                                "staff_case_subscriptions",
                                "web_staff_questions",
                                "shaurya_follow_up_issuer",
                            )
                        )
                    body["operations"] = {
                        key: value if key in permitted else False
                        for key, value in operations.items()
                    } | {"company_write": False}
                    if work_reads and operations.get("work"):
                        body["operations"]["work_read"] = True
                    body["goal_owner_options"] = []
                    encoded = (
                        BrowserSessionView.model_validate_json(json.dumps(body))
                        .model_dump_json()
                        .encode()
                    )
                    headers = [
                        (key, value)
                        for key, value in messages[0].get("headers", ())
                        if key.lower() != b"content-length"
                    ]
                    await send(
                        {
                            **messages[0],
                            "headers": [*headers, (b"content-length", str(len(encoded)).encode())],
                        }
                    )
                    await send({"type": "http.response.body", "body": encoded})
                else:
                    for message in messages:
                        await send(message)
                return
            if method == "GET" and (api_path in bulk_paths or api_path == "/goals"):
                lane = catalog_reads if api_path == "/goals" else bulk_reads
                if not await admit_bulk(receive, lane):
                    return
                try:
                    await product({**scope, "path": api_path}, receive, send)
                finally:
                    lane.release()
            else:
                await product({**scope, "path": api_path}, receive, send)
            return
        file = static_files.get(path)
        status = 200 if file and method in {"GET", "HEAD"} else 404
        body = file[0] if file and status == 200 else b"Not found"
        content_type = file[1] if file and status == 200 else "text/plain"
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", content_type.encode()),
                    (b"content-length", str(len(body)).encode()),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": b"" if method == "HEAD" else body})

    return host


def open_company_pools(database: str, application_name: str, *, readonly: bool = False):
    from psycopg_pool import ConnectionPool, NullConnectionPool

    options = "-c statement_timeout=30000"
    if readonly:
        options += " -c default_transaction_read_only=on"
    kwargs = {"dbname": database, "application_name": application_name, "options": options}
    pool = ConnectionPool(
        min_size=2,
        max_size=8,
        reset=reset_pool_connection,
        kwargs=kwargs,
        open=True,
    )
    try:
        pool.wait(timeout=10)
        # A session lock can span inference. Its holder still needs a data checkout.
        locks = NullConnectionPool(
            max_size=8,
            kwargs={**kwargs, "application_name": application_name + "-locks"},
            open=True,
        )
    except BaseException:
        pool.close()
        raise
    return pool, locks


def compose_company_profile(
    connect: Any,
    model: Any,
    policy: GoalHostPolicy,
    *,
    semantic_config: SemanticExecutionConfig,
    goal_gap_config: SemanticExecutionConfig,
    question_embeddings: Any = None,
    scientific_learning_model: Any = None,
    identity_model: Any = None,
    learning_principal: Any = None,
    reviewed_work: Any = None,
    runtime_settings: Any = None,
    learning_semantic_config: Any = None,
    human_intake_model: Any = None,
    human_processing_gate: Any = None,
    human_processing_authorized: bool = False,
    human_processing_owner_object_ids: frozenset[ObjectId] | None = None,
    media_reader_factory: Any = None,
    media_processing_authorized: bool = False,
    human_inquiry_authorizer: Any = None,
    session_locks: PostgresSessionLocks | None = None,
) -> Any:
    """The single and team launcher use exactly the same complete policy wiring."""
    runtime = compose_runtime(
        connect,
        model,
        clock=reviewed_work.clock if reviewed_work else None,
        session_locks=session_locks,
        runtime_settings=runtime_settings,
        learning_semantic_config=learning_semantic_config,
        question_embedding_transport=question_embeddings,
        scientific_learning_model=scientific_learning_model,
        identity_model=identity_model,
        human_intake_model=human_intake_model,
        human_processing_gate=human_processing_gate,
        human_processing_authorized=human_processing_authorized,
        human_processing_owner_object_ids=human_processing_owner_object_ids,
        media_reader_factory=media_reader_factory,
        media_processing_authorized=media_processing_authorized,
        normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE})
        if policy.capability_provider_object_id
        else None,
        capability_inquiry_authorizer=human_inquiry_authorizer
        or (policy.human_inquiry_authorizer if policy.human_report_owner_object_ids else None),
        capability_operation_authorizer=policy.capability_operation_authorizer,
        capability_operation_learning_principal=learning_principal,
        semantic_config=semantic_config,
        goal_gap_config=goal_gap_config,
        goal_gap_reader_authorizer=policy.product_goal_authorizer,
        goal_gap_authorizer=policy.gap_authorizer,
        goal_gap_worker_authorizer=policy.worker_authorizer,
        goal_declaration_authorizer=policy.declaration_authorizer,
        goal_clarification_authorizer=policy.clarification_authorizer,
        goal_graph_authorizer=policy.graph_authorizer,
        goal_graph_reader_authorizer=policy.product_goal_authorizer,
        authority_binding_authorizer=policy.authority_binding_authorizer,
        decision_authorizer=policy.decision_authorizer,
        delegation_authorizer=policy.delegation_authorizer,
        scenario_authorizer=policy.scenario_authorizer,
        goal_outcome_authorizer=policy.outcome_authorizer,
        goal_outcome_observation_authorizer=policy.outcome_observation_authorizer,
        goal_next_authorizer=policy.next_authorizer,
        goal_next_inquiry_authorizer=policy.next_inquiry_authorizer,
        person_goal_owner_object_ids=policy.product_goal_owner_object_ids,
        person_goal_actor_object_id=policy.actor_object_id,
        company_work_installation=reviewed_work.installation if reviewed_work else None,
        demonstration_authorizer=reviewed_work.demonstration_authorizer if reviewed_work else None,
    )
    if reviewed_work is not None:
        reviewed_work.bind(runtime)
    return runtime


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--principal")
    parser.add_argument("--company", required=True)
    parser.add_argument(
        "--actor-object-id", help="Existing canonical Person for this trusted operator session"
    )
    parser.add_argument("--static-root", type=Path, required=True)
    parser.add_argument("--token-file", type=Path)
    parser.add_argument("--operators-config", type=Path)
    parser.add_argument("--release-manifest", type=Path)
    parser.add_argument(
        "--direct-local-access",
        action="store_true",
        help="Open the loopback preview directly using an automatic local browser session",
    )
    parser.add_argument("--port", type=int, default=5174)
    parser.add_argument(
        "--origin",
        type=https_origin,
        help="Public HTTPS origin behind a local reverse proxy; enables Secure cookies",
    )
    parser.add_argument("--authorize-ask", action="store_true")
    parser.add_argument("--authorize-work", action="store_true")
    parser.add_argument("--runtime-settings", type=Path)
    parser.add_argument("--manage-runtime-settings", action="store_true")
    parser.add_argument("--authorize-automation", action="store_true")
    parser.add_argument("--work-config", type=Path)
    parser.add_argument("--goal-loop-proof", type=Path)
    parser.add_argument("--work-proof", type=Path)
    parser.add_argument("--work-proof-run-id")
    parser.add_argument(
        "--work-worker-seconds",
        type=int,
        help="Explicitly poll eligible saved work for 1 to 3600 seconds",
    )
    parser.add_argument(
        "--authorize-company",
        action="store_true",
        help="Enable existing native product writes in the explicitly selected owner scope",
    )
    parser.add_argument("--authorize-human-processing", action="store_true")
    parser.add_argument("--human-inquiry-proof", type=Path)
    parser.add_argument("--team-processing-config", type=Path)
    parser.add_argument("--human-inquiry-audit-proof", type=Path)
    parser.add_argument(
        "--authorize-human-reports",
        action="store_true",
        help="Enable explicitly scoped team factual submissions; models remain separately controlled",
    )
    parser.add_argument("--write-owner-object-id", action="append", default=[])
    parser.add_argument("--capability-provider-object-id")
    parser.add_argument(
        "--capability-role",
        action="append",
        default=[],
        choices=("request", "plan", "execute", "accept"),
    )
    parser.add_argument("--capability-resource-object-id", action="append", default=[])
    parser.add_argument("--capability-learning-principal")
    parser.add_argument("--resume-ask", action="store_true")
    parser.add_argument("--question-embeddings", action="store_true")
    parser.add_argument("--embedding-receipts", type=Path)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--model", default="gpt-6-luna")
    parser.add_argument("--reasoning-effort", default="xhigh")
    parser.add_argument("--timeout-seconds", type=float, default=240)
    args = parser.parse_args()
    human_gate = None
    team_processing = None
    if args.team_processing_config is not None:
        if not (
            args.operators_config
            and args.authorize_human_reports
            and args.authorize_human_processing
            and args.human_inquiry_proof
            and args.human_inquiry_audit_proof
            and args.max_calls
            and args.receipts
        ):
            parser.error(
                "Team processing requires roster, report/processing authority, matching native/audit proofs and a finite fresh allowance"
            )
        if args.max_calls <= 0:
            parser.error("Team processing requires a positive finite --max-calls")
        from scripts.company_human_processing import TeamHumanProcessing

        team_processing = TeamHumanProcessing.model_validate_json(
            args.team_processing_config.read_bytes()
        )
    if args.authorize_human_processing:
        if team_processing is None and not (
            args.authorize_automation
            and args.authorize_ask
            and args.authorize_company
            and args.human_inquiry_proof
        ):
            parser.error(
                "Human processing requires authorized automation, Ask, company scope and --human-inquiry-proof"
            )
        from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate

        human_gate = HumanInquiryDispatchGate(
            args.human_inquiry_proof,
            Path(__file__).resolve().parents[1],
            installed=team_processing is not None,
        )
        human_gate()
    elif args.human_inquiry_proof or args.human_inquiry_audit_proof:
        parser.error(
            "Proof does not authorize human processing; select --authorize-human-processing"
        )
    if args.authorize_human_reports and args.operators_config is None:
        parser.error("--authorize-human-reports requires an explicit team roster")
    if args.manage_runtime_settings and args.runtime_settings is None:
        parser.error("Settings management requires a private --runtime-settings file")
    if args.authorize_automation and (args.runtime_settings is None or not args.authorize_ask):
        parser.error("Automation requires --runtime-settings and explicitly authorized inference")
    if args.operators_config is not None and args.release_manifest is None:
        parser.error("--operators-config requires --release-manifest")
    if args.operators_config is None and (not args.principal or args.token_file is None):
        parser.error("Single-operator mode requires --principal and --token-file")
    release = None
    if args.release_manifest is not None:
        if any(
            (
                args.authorize_ask,
                args.authorize_work,
                args.authorize_company,
                args.question_embeddings,
                args.resume_ask and team_processing is None,
                args.max_calls is not None and team_processing is None,
                args.receipts is not None and team_processing is None,
                args.embedding_receipts is not None,
                args.capability_provider_object_id,
                args.work_config,
                args.work_worker_seconds,
                args.runtime_settings,
                args.manage_runtime_settings,
                args.authorize_automation,
            )
        ):
            parser.error(
                "Verified release keeps models, embeddings, Work and company writes disabled"
            )
        from scripts.company_release import verify_release

        release = verify_release(args.release_manifest, static_root=args.static_root)
        if release.profile == "jagadamba" and args.authorize_work:
            parser.error("Use the reviewed Jagadamba team launcher for authorized Work")
    if args.operators_config is not None:
        if any(
            (
                args.principal,
                args.token_file,
                args.actor_object_id,
                args.direct_local_access,
                args.write_owner_object_id,
                args.capability_role,
                args.capability_resource_object_id,
                args.capability_learning_principal,
            )
        ):
            parser.error(
                "Team config cannot be combined with single-operator identity or grant flags"
            )
        from scripts.company_host_config import CompanyOperators, read_operators

        try:
            roster = CompanyOperators.model_validate_json(args.operators_config.read_bytes())
            operators = read_operators(
                args.operators_config,
                tenant=args.tenant,
                company=args.company,
                allow_human_reports=args.authorize_human_reports,
                roster=roster,
            )
        except (ValueError, OSError) as error:
            parser.error(str(error))
    else:
        operators = ()
    if args.origin is not None and args.direct_local_access:
        parser.error("--origin requires explicit credential login; remove --direct-local-access")
    origin = args.origin or f"http://127.0.0.1:{args.port}"
    if args.authorize_ask:
        if args.max_calls is None or args.max_calls <= 0 or args.receipts is None:
            parser.error("--authorize-ask requires a positive --max-calls and fresh --receipts")
    elif team_processing is None and (
        args.max_calls is not None or args.receipts is not None or args.resume_ask
    ):
        parser.error("Ask allowance requires --authorize-ask")
    work_config = None
    work_config_digest = None
    if args.authorize_work:
        if not args.authorize_ask or not args.actor_object_id or args.work_config is None:
            parser.error(
                "--authorize-work requires authorized Ask, an existing actor and --work-config"
            )
        from scripts.company_work_preview import read_work_config
        from scripts.work_system_gate import require_work_proof

        work_config, work_config_digest = read_work_config(args.work_config)
        if args.work_proof is None or not args.work_proof_run_id:
            parser.error("--authorize-work requires --work-proof and its exact --work-proof-run-id")

        def work_guard() -> None:
            from scripts.work_system_gate import config_digest

            if config_digest(args.work_config) != work_config_digest:
                raise PermissionError(
                    "The reviewed Work configuration changed; dispatch is blocked"
                )
            require_work_proof(
                args.work_proof,
                run_id=args.work_proof_run_id,
                configuration_sha256=frozenset({work_config_digest}),
            )

        work_guard()
        assert args.max_calls is not None
        if work_config.max_model_calls > args.max_calls:
            parser.error(
                "Work per-request model ceiling cannot exceed the existing global allowance"
            )
    elif any(
        (
            args.work_config is not None,
            args.work_worker_seconds is not None,
            args.work_proof is not None,
            args.work_proof_run_id is not None,
        )
    ):
        parser.error("Work configuration and polling require --authorize-work")
    if args.work_worker_seconds is not None and not 1 <= args.work_worker_seconds <= 3600:
        parser.error("Choose a finite --work-worker-seconds between 1 and 3600")
    if args.authorize_company:
        if not args.authorize_ask or not args.actor_object_id or not args.write_owner_object_id:
            parser.error(
                "--authorize-company requires authorized inference, a canonical actor "
                "and explicit --write-owner-object-id scope"
            )
    elif args.write_owner_object_id:
        parser.error("Company write scope requires --authorize-company")

    if args.capability_provider_object_id:
        if not args.authorize_ask or not args.actor_object_id:
            parser.error(
                "Capability operations require a canonical actor and bounded authorized inference"
            )
    elif (
        args.capability_role
        or args.capability_resource_object_id
        or args.capability_learning_principal
    ):
        parser.error("Capability permissions require --capability-provider-object-id")

    pool, lock_pool = open_company_pools(
        args.database,
        "fyralis-company-preview",
        readonly=not (args.authorize_ask or args.authorize_human_reports or team_processing),
    )
    session_locks = PostgresSessionLocks(lock_pool.connection)

    def connect() -> Any:
        return pool.connection()

    if operators:
        assert release is not None
        from scripts.company_host_config import validate_operator_records

        team_calls = automatic = None
        try:
            with connect() as connection:
                assert_preview_schema(connection)
            validate_operator_records(connect, operators)
            signal_type_catalog()
            team_model = None
            if team_processing is not None:
                from scripts.company_human_processing import start_processing, validate_processing

                validate_processing(team_processing, operators, tenant=args.tenant)
                team_calls, team_model, automatic = start_processing(
                    connect,
                    team_processing,
                    session_locks=session_locks,
                    gate=human_gate,
                    audit_proof=args.human_inquiry_audit_proof,
                    receipts=args.receipts,
                    max_calls=args.max_calls,
                    resume=args.resume_ask,
                    release=release,
                    operators=operators,
                    model_name=args.model,
                    effort=args.reasoning_effort,
                    database=args.database,
                )
            profiles = []
            for operator, secret in operators:
                policy = operator.policy
                disabled = SemanticExecutionConfig(provider_id="disabled", model_version="disabled")
                allowed_ask = (
                    team_processing is not None
                    and policy.principal.principal_id in team_processing.ask_principal_ids
                )
                runtime = compose_company_profile(
                    connect,
                    team_model if allowed_ask else NoModel(),
                    policy,
                    session_locks=session_locks,
                    semantic_config=SemanticExecutionConfig(
                        provider_id="codex-cli",
                        model_version=f"{args.model}:{args.reasoning_effort}",
                    )
                    if allowed_ask
                    else disabled,
                    goal_gap_config=disabled,
                )
                profiles.append(
                    (
                        secret,
                        ProductGoalBrowserHttpApp(
                            runtime,
                            bearer_secret=secret,
                            policy=policy,
                            origin=origin,
                            secure_cookie=args.origin is not None,
                            operation_availability={
                                "ask": allowed_ask,
                                "human_reports": args.authorize_human_reports,
                            },
                            require_session_context=True,
                            release_id=release.release_id,
                            shaurya_workspace=roster.shaurya_workspace,
                            shaurya_morning_brief=operator.shaurya_morning_brief,
                            shaurya_follow_up_issuer=operator.shaurya_follow_up_issuer,
                            reporting_timezone=roster.reporting_timezone,
                        ),
                    )
                )

            def close_team() -> None:
                if automatic is not None:
                    automatic.close()
                if team_calls is not None:
                    team_calls.close()
                lock_pool.close(timeout=0)
                pool.close(timeout=0)

            if automatic is not None:
                automatic.start()
            uvicorn.run(
                preview_host(
                    ProductOperatorRouter(tuple(profiles)),
                    args.static_root,
                    human_report_writes=args.authorize_human_reports,
                    on_shutdown=close_team,
                ),
                host="127.0.0.1",
                port=args.port,
                timeout_graceful_shutdown=10,
                access_log=False,
                proxy_headers=False,
                server_header=False,
                log_level="warning",
            )
        finally:
            if automatic is not None:
                automatic.close()
            if team_calls is not None:
                team_calls.close()
            lock_pool.close(timeout=0)
            pool.close()
        return

    with connect() as connection:
        assert_preview_schema(connection)
        if args.actor_object_id is not None:
            actor = connection.execute(
                "SELECT object_kind FROM objects.objects WHERE tenant_id=%s AND object_id=%s",
                (args.tenant, args.actor_object_id),
            ).fetchone()
            if actor is None or actor[0] != "person":
                parser.error("--actor-object-id must identify an existing Person in this tenant")
        owners = frozenset(
            ObjectId(row[0])
            for row in connection.execute(
                "SELECT DISTINCT record->>'owner_object_id' FROM semantic_runs.goal_versions "
                "WHERE tenant_id=%s",
                (args.tenant,),
            )
        )
        write_owners = frozenset(ObjectId(owner) for owner in args.write_owner_object_id)
        if not write_owners <= owners:
            parser.error("Company write owners must be existing Goal owners in this tenant")
    policy = GoalHostPolicy(
        principal=PrincipalContext(
            tenant_id=TenantId(args.tenant),
            principal_id=PrincipalId(args.principal),
            policy_version=1,
        ),
        company_name=args.company,
        actor_object_id=ObjectId(args.actor_object_id) if args.actor_object_id else None,
        capability_provider_object_id=ObjectId(args.capability_provider_object_id)
        if args.capability_provider_object_id
        else None,
        capability_roles=frozenset(args.capability_role),
        capability_resource_object_ids=frozenset(
            ObjectId(x) for x in args.capability_resource_object_id
        ),
        product_goal_owner_object_ids=owners,
        declaration_owner_object_ids=write_owners,
        clarification_owner_object_ids=write_owners,
        refresh_owner_object_ids=write_owners,
        outcome_observation_owner_object_ids=write_owners,
        next_inquiry_owner_object_ids=write_owners,
        graph_owner_object_ids=write_owners,
        authority_binding_owner_object_ids=write_owners,
        decision_owner_object_ids=write_owners,
        delegation_owner_object_ids=write_owners,
        scenario_owner_object_ids=write_owners,
        outcome_owner_object_ids=write_owners if args.authorize_company else owners,
        next_owner_object_ids=write_owners if args.authorize_company else owners,
    )
    runtime_settings = None
    active_settings = None
    if args.runtime_settings is not None:
        from fyralis.app.runtime_settings import (
            ProviderSettings,
            RuntimeSettings,
            RuntimeSettingsService,
            WorkSettings,
        )

        defaults = RuntimeSettings(
            provider=ProviderSettings(timeout_seconds=args.timeout_seconds),
            work=WorkSettings(
                max_model_calls=work_config.max_model_calls,
                max_tool_calls=work_config.max_tool_calls,
            )
            if work_config is not None
            else WorkSettings(),
        )
        runtime_settings = RuntimeSettingsService(
            args.runtime_settings,
            policy.principal.tenant_id,
            lambda p: args.manage_runtime_settings and p == policy.principal,
            defaults=defaults,
        )
        active_settings = runtime_settings.active.settings
    signal_type_catalog()  # Qualify packaged runtime resources before accepting questions.
    model: Any = NoModel()
    if args.authorize_ask:
        assert args.receipts is not None and args.max_calls is not None
        config = CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=active_settings.provider.timeout_seconds
            if active_settings
            else args.timeout_seconds,
            **(
                {
                    "native_context_characters": active_settings.provider.native_context_characters,
                    "native_tool_calls": active_settings.provider.native_tool_calls,
                    "response_bytes": active_settings.provider.response_bytes,
                }
                if active_settings
                else {}
            ),
        )
        host_settings = {
            "database": args.database,
            "tenant": args.tenant,
            "principal": args.principal,
            "actor_object_id": args.actor_object_id,
            "model": config.model,
            "reasoning_effort": args.reasoning_effort,
            "transport": f"codex-cli:{config.reasoning_effort}",
            "timeout_seconds": config.timeout_seconds,
            **(
                {"runtime_settings": active_settings.model_dump(mode="json")}
                if active_settings
                else {}
            ),
            **({"browser_origin": origin} if args.origin is not None else {}),
            **({"work_config_sha256": work_config_digest} if args.authorize_work else {}),
            **(
                {
                    "capability_provider_object_id": args.capability_provider_object_id,
                    "capability_roles": sorted(args.capability_role),
                    "capability_resource_object_ids": sorted(args.capability_resource_object_id),
                    "capability_learning_principal": args.capability_learning_principal
                    or args.principal,
                }
                if args.capability_provider_object_id
                else {}
            ),
            **(
                {"company_write_owner_object_ids": sorted(map(str, write_owners))}
                if args.authorize_company
                else {}
            ),
        }
        if (
            args.resume_ask
            and json.loads((args.receipts / "host.json").read_text()) != host_settings
        ):
            parser.error("Ask restart must preserve database, principal and provider settings")
        calls = AskCalls(
            args.receipts,
            calls=args.max_calls,
            resume=args.resume_ask,
            before_contact=work_guard if args.authorize_work else lambda: None,
            **(
                {
                    "input_bytes": active_settings.provider.input_bytes,
                    "input_tokens": active_settings.provider.input_tokens,
                }
                if active_settings
                else {}
            ),
        )
        if not args.resume_ask:
            calls.save("host.json", host_settings)
        model = ProductAskCliProvider(
            config,
            runner=calls.invoke,
            tool_runner=calls.invoke,
            mcp_event_sink=calls.event,
            mcp_tool_result_sink=calls.event,
            stage_preflight=calls.stage_preflight,
        )
    question_embeddings = None
    if args.question_embeddings:
        if not args.authorize_ask or args.embedding_receipts is None:
            parser.error(
                "Question embeddings require authorized Ask and fresh --embedding-receipts"
            )
        from fyralis.app.embedding_receipts import EmbeddingReceipts
        from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport

        question_embeddings = EmbeddingReceipts(
            OpenAIEmbeddingTransport(timeout_seconds=2),
            args.embedding_receipts,
            resume=args.resume_ask and args.embedding_receipts.exists(),
        )
    reviewed_work = None
    if work_config is not None:
        if work_config.goal_completion_scope is not None:
            if args.goal_loop_proof is None:
                parser.error(
                    "Goal execution requires --goal-loop-proof in addition to the existing Work proof"
                )
            from scripts.qualify_goal_work_loop import require_goal_loop_proof

            calls.configure_pursuits(config, lambda: require_goal_loop_proof(args.goal_loop_proof))
        from fyralis.providers import CodexWorkModel
        from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
        from scripts.company_work_preview import ReviewedCompanyWork

        reviewed_work = ReviewedCompanyWork(
            connect,
            work_config,
            policy,
            CodexWorkModel(config, runner=calls.invoke),
            pursuit_gate=calls.pursuit_gate,
            workflow_authoring_model=CodexWorkflowAuthoringModel(config, runner=calls.invoke)
            if work_config.workflow_authoring
            else None,
        )
    runtime = compose_company_profile(
        connect,
        model,
        policy,
        question_embeddings=question_embeddings,
        scientific_learning_model=model
        if args.authorize_ask and (args.authorize_company or args.capability_provider_object_id)
        else None,
        identity_model=model
        if (args.capability_provider_object_id or (args.authorize_ask and args.authorize_company))
        else None,
        learning_principal=policy.principal.model_copy(
            update={
                "principal_id": PrincipalId(args.capability_learning_principal or args.principal)
            }
        )
        if args.capability_provider_object_id
        else None,
        session_locks=session_locks,
        semantic_config=SemanticExecutionConfig(
            provider_id="codex-cli" if args.authorize_ask else "disabled",
            model_version=f"{args.model}:{args.reasoning_effort}",
            **(
                {
                    "prompt_version": INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
                    "protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
                }
                if args.authorize_ask
                and (args.authorize_company or args.capability_provider_object_id)
                else {}
            ),
        ),
        goal_gap_config=SemanticExecutionConfig(
            provider_id="codex-cli" if args.authorize_ask else "disabled",
            model_version=f"{args.model}:{args.reasoning_effort}",
        ),
        reviewed_work=reviewed_work,
        human_intake_model=model if args.authorize_human_processing else None,
        human_processing_gate=human_gate,
        human_processing_authorized=args.authorize_human_processing,
        runtime_settings=runtime_settings,
        learning_semantic_config=SemanticExecutionConfig(
            provider_id="codex-cli" if args.authorize_ask else "disabled",
            model_version=f"{args.model}:{args.reasoning_effort}",
        )
        if active_settings is not None
        else None,
    )
    if reviewed_work is not None:
        reviewed_work.bind(runtime)
    if runtime.answering._question_index is not None:
        runtime.answering._question_index.warm(policy.principal.tenant_id)
    product = ProductGoalBrowserHttpApp(
        runtime,
        bearer_secret=SecretStr(args.token_file.read_text().strip()),
        policy=policy,
        origin=origin,
        secure_cookie=args.origin is not None,
        operation_availability={"ask": args.authorize_ask},
        direct_local_access=args.direct_local_access,
        require_session_context=release is not None,
        release_id=release.release_id if release is not None else None,
    )
    automatic = None
    if runtime_settings is not None:
        runtime_settings.automation_status = lambda: {
            "status": "disabled" if not active_settings.automation.enabled else "not_authorized"
        }
    if (
        args.authorize_automation
        and active_settings is not None
        and active_settings.automation.enabled
    ):
        from fyralis.app.pilot_worker import PilotAutomationLoop

        if args.work_worker_seconds is not None and active_settings.automation.run_work:
            parser.error("Choose configured automatic Work or the separate legacy Work loop")
        automatic = PilotAutomationLoop(
            runtime,
            policy.principal,
            active_settings.automation,
            authorized=True,
            record=lambda value: calls.save("automation-status.json", value),
        )
        runtime_settings.automation_status = lambda: automatic.last
        automatic.start()
    worker = None
    if args.work_worker_seconds is not None:
        from scripts.company_work_preview import FiniteWorkLoop

        assert reviewed_work is not None
        worker = FiniteWorkLoop(
            reviewed_work.installation,
            policy.principal,
            seconds=args.work_worker_seconds,
            join_timeout=args.timeout_seconds + 30,
        )
        worker.start()

    def shutdown() -> None:
        if automatic is not None:
            automatic.close(
                timeout=(
                    max(config.timeout_seconds, config.learning_goal_timeout_seconds)
                    * active_settings.automation.learning_max_passes_per_cycle
                    + 30
                )
            )
        if worker is not None:
            worker.close()
        lock_pool.close(timeout=0)
        pool.close(timeout=0)

    try:
        uvicorn.run(
            preview_host(
                product,
                args.static_root,
                company_writes=bool(args.authorize_company or args.capability_provider_object_id),
                work_writes=args.authorize_work,
                settings_writes=args.manage_runtime_settings,
                on_shutdown=shutdown,
            ),
            host="127.0.0.1",
            port=args.port,
            timeout_graceful_shutdown=10,
            access_log=False,
            proxy_headers=False,
            server_header=False,
            log_level="warning",
        )
    finally:
        if automatic is not None:
            automatic.close(
                timeout=(
                    max(config.timeout_seconds, config.learning_goal_timeout_seconds)
                    * active_settings.automation.learning_max_passes_per_cycle
                    + 30
                )
            )
        if worker is not None:
            worker.close()
        if question_embeddings is not None:
            question_embeddings.close()
        if args.authorize_ask:
            calls.close()
        lock_pool.close(timeout=0)
        pool.close()


if __name__ == "__main__":
    main()
