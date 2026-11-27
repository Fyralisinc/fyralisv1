"""mTLS dispatch mount for the existing non-Think qualification owner."""

from __future__ import annotations

import contextlib
import hashlib
import json
import ssl
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

from pydantic import SecretStr

from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionLeaseV1,
    AcquisitionStateConflict,
    RawCaptureCommandV3,
)
from fyralis.foundation import SourceInstanceId, TenantId

from .acquisition import ErpCloudExecutorV1
from .assignment import (
    ErpAcknowledgementV1,
    ErpAssignmentV1,
    ErpCompletionV1,
    ErpFailureAcknowledgementV1,
    ErpFailureCompletionV1,
)
from .types import CompanyId, ResourceKind, decode_page


@dataclass
class _Permit:
    guard: AbstractContextManager[Callable[[], None]]
    timer: threading.Timer
    company: str
    installation_id: str


@dataclass
class _CaptureLock:
    lock: threading.Lock
    users: int = 0


class ErpGatewayMount:
    def __init__(self, executors: list[ErpCloudExecutorV1], *, peer_companies: dict[str, str]):
        self.executors = {(e.company_id, e.resource_id or e.resource_kind): e for e in executors}
        self.peer_companies = peer_companies
        self.permits: dict[str, _Permit] = {}
        self.lock = threading.RLock()
        self.issue_lock = threading.Lock()
        self.admission_lock = threading.Lock()
        self.capture_locks: dict[tuple[str, str, int, str], _CaptureLock] = {}
        self.lose_next_ack = False
        self.failure_handler: (
            Callable[[ErpCloudExecutorV1, AcquisitionLeaseV1, str, int], dict[str, Any]] | None
        ) = None
        self.before_complete: Callable[[], None] = lambda: None

    def _executor(
        self, assignment: ErpAssignmentV1, company: str, *, allow_expired: bool = False
    ) -> ErpCloudExecutorV1:
        executor = self.executors.get((company, assignment.resource_id))
        if executor is None:
            raise ValueError("gateway assignment scope rejected")
        assignment.require_local_scope(
            company_id=company, now=executor.clock(), allow_expired=allow_expired
        )
        installation = executor.installation
        if (
            assignment.source_instance_id != installation.source_instance_id
            or assignment.connector_installation_id != installation.connector_installation_id
            or assignment.installation_generation != installation.installation_generation
            or assignment.resource_kind != executor.resource_kind
            or assignment.configuration_reference
            != f"synthetic://{company}/{executor.corpus.profile}"
            or assignment.record_limit != executor.bounds.max_records
            or assignment.payload_limit != executor.bounds.max_payload_bytes
            or assignment.timeout_seconds != executor.bounds.timeout_seconds
        ):
            raise ValueError("gateway assignment authority rejected")
        entry = executor.corpus.entry(
            company, assignment.resource_kind, assignment.lane, assignment.cursor_before
        )
        if assignment.capture_id != entry[
            "capture_id"
        ] or assignment.captured_at != datetime.fromisoformat(
            entry["captured_at"].replace("Z", "+00:00")
        ):
            raise ValueError("gateway capture identity rejected")
        return executor

    @staticmethod
    def _lease(a: ErpAssignmentV1) -> AcquisitionLeaseV1:
        return AcquisitionLeaseV1(
            tenant_id=TenantId(a.tenant_id),
            source_instance_id=SourceInstanceId(a.source_instance_id),
            connector_installation_id=a.connector_installation_id,
            installation_generation=a.installation_generation,
            resource_id=a.resource_id,
            lane=AcquisitionLaneV1(a.lane),
            owner_id=a.lease_owner_id,
            lease_token=SecretStr(a.lease_proof),
            fencing_token=a.fencing_token,
            expires_at=a.expires_at,
        )

    def issue(self, *, company: str, resource_id: str) -> ErpAssignmentV1:
        with self.issue_lock:
            with self.lock:
                if len(self.permits) >= 4:
                    raise ValueError("gateway concurrency reached")
            return self._issue(company=company, resource_id=resource_id)

    def _issue(self, *, company: str, resource_id: str) -> ErpAssignmentV1:
        executor = self.executors[company, resource_id]
        now = executor.clock()
        lease = executor.state.acquire_next_lease(
            executor.installation,
            owner_id="erp-edge",
            now=now,
            ttl=timedelta(seconds=60),
            resource_id=resource_id,
        )
        cursor = executor.state.assert_lease(executor.installation, lease, now=now)
        if cursor.cycle_complete:
            executor.state.release_lease(executor.installation, lease, now=now)
            raise ValueError("synthetic cycle complete")
        before = cursor.cursor_value
        if before is None:
            if cursor.cursor_version != 0:
                raise ValueError("initial cursor version rejected")
            before = executor.corpus.initial_cursor(
                company, executor.resource_kind, lease.lane.value
            )
        entry = executor.corpus.entry(company, executor.resource_kind, lease.lane.value, before)
        return ErpAssignmentV1(
            tenant_id=cast(CompanyId, company),
            source_instance_id=executor.installation.source_instance_id,
            connector_installation_id=executor.installation.connector_installation_id,
            installation_generation=executor.installation.installation_generation,
            resource_kind=cast(ResourceKind, executor.resource_kind),
            resource_id=resource_id,
            lane=lease.lane.value,
            cursor_before=before,
            cursor_version_before=cursor.cursor_version,
            capture_id=entry["capture_id"],
            captured_at=datetime.fromisoformat(entry["captured_at"].replace("Z", "+00:00")),
            fencing_token=lease.fencing_token,
            lease_owner_id=lease.owner_id,
            lease_proof=lease.lease_token.get_secret_value(),
            expires_at=lease.expires_at,
            record_limit=executor.bounds.max_records,
            payload_limit=executor.bounds.max_payload_bytes,
            timeout_seconds=executor.bounds.timeout_seconds,
            configuration_reference=f"synthetic://{company}/{executor.corpus.profile}",
        )

    def cancel(self, assignment: ErpAssignmentV1) -> None:
        with self.lock:
            permit = self.permits.pop(assignment.identity_digest(), None)
            if permit is not None:
                permit.timer.cancel()
                permit.guard.__exit__(None, None, None)

    def abandon(self, assignment: ErpAssignmentV1, *, company: str) -> None:
        executor = self._executor(assignment, company)
        self.cancel(assignment)
        executor.state.release_lease(
            executor.installation, self._lease(assignment), now=executor.clock()
        )

    def authorize(self, assignment: ErpAssignmentV1, *, company: str) -> None:
        executor = self._executor(assignment, company)
        identity = assignment.identity_digest()
        lease = self._lease(assignment)

        def guard() -> AbstractContextManager[Callable[[], None]]:
            return executor.state.guard_leased_io(
                executor.installation,
                lease,
                clock=executor.clock,
                cursor_before=None
                if assignment.cursor_version_before == 0
                else assignment.cursor_before,
                cursor_version_before=assignment.cursor_version_before,
            )

        # Admission may wait on PostgreSQL; it must never hold the permit/cancellation mutex.
        with self.admission_lock:
            self.cancel(assignment)
            with self.lock:
                if (
                    len(self.permits) >= 4
                    or sum(
                        p.company == company
                        and p.installation_id == assignment.connector_installation_id
                        for p in self.permits.values()
                    )
                    >= 2
                ):
                    raise ValueError("gateway concurrency reached")
            executor.state.reserve_provider_attempt(
                executor.installation,
                lease,
                expected_cursor_version=assignment.cursor_version_before,
                now=executor.clock(),
                expected_cursor_before=None
                if assignment.cursor_version_before == 0
                else assignment.cursor_before,
                clock=executor.clock,
            )
            retained = guard()
            retained.__enter__()
            seconds = (assignment.expires_at - executor.clock()).total_seconds()
            timer = threading.Timer(min(60, max(0, seconds)), self.cancel, args=(assignment,))
            timer.daemon = True
            with self.lock:
                self.permits[identity] = _Permit(
                    retained, timer, company, assignment.connector_installation_id
                )
                timer.start()

    def complete(self, completion: ErpCompletionV1, *, company: str) -> ErpAcknowledgementV1:
        a = completion.assignment
        self._executor(a, company, allow_expired=True)
        key = (a.tenant_id, a.connector_installation_id, a.installation_generation, a.capture_id)
        with self.lock:
            if key not in self.capture_locks and len(self.capture_locks) >= 64:
                raise ValueError("bounded gateway capture operation reached capacity")
            capture = self.capture_locks.setdefault(key, _CaptureLock(threading.Lock()))
            capture.users += 1
        try:
            with capture.lock:
                return self._complete(completion, company=company)
        finally:
            with self.lock:
                capture.users -= 1
                if capture.users == 0:
                    del self.capture_locks[key]

    def _complete(self, completion: ErpCompletionV1, *, company: str) -> ErpAcknowledgementV1:
        a = completion.assignment
        executor = self._executor(a, company, allow_expired=True)
        raw = completion.exact_bytes()
        page = decode_page(
            raw,
            company_id=company,
            resource_kind=a.resource_kind,
            cursor_before=a.cursor_before,
            installation_generation=a.installation_generation,
            bounds=executor.bounds,
        )
        command = RawCaptureCommandV3(
            tenant_id=TenantId(a.tenant_id),
            source_instance_id=SourceInstanceId(a.source_instance_id),
            connector_installation_id=a.connector_installation_id,
            installation_generation=a.installation_generation,
            capture_id=a.capture_id,
            captured_at=a.captured_at,
            ingress_kind="erp_synthetic_poll",
            resource_kind=a.resource_kind,
            resource_id=a.resource_id,
            stream_name="fyralis.v1.raw.erp_synthetic",
        )
        try:
            previous = executor.state.capture_attempt(executor.installation, a.capture_id)
        except AcquisitionStateConflict as error:
            if str(error) != "capture attempt is not prepared":
                raise
            previous = None
        if previous is not None and previous.status == "complete":
            if (
                previous.page_digest != completion.raw_digest
                or previous.cursor_after != completion.cursor_after
                or previous.cycle_complete != completion.cycle_complete
                or executor.state.capture_command(executor.installation, a.capture_id) != command
            ):
                raise ValueError("completed capture identity conflict")
            self.cancel(a)
            receipt = previous.receipt
            assert receipt is not None
        else:
            self._executor(a, company)
            self.cancel(a)
            next_at = previous.next_eligible_at if previous is not None else executor.clock()
            result = executor.complete(
                self._lease(a),
                command,
                page,
                cursor_after=completion.cursor_after,
                cycle_complete=completion.cycle_complete,
                next_eligible_at=next_at,
                prior=previous,
            )
            receipt = result.receipt
            with contextlib.suppress(AcquisitionStateConflict):
                executor.state.release_lease(
                    executor.installation, self._lease(a), now=executor.clock()
                )
        return ErpAcknowledgementV1(
            assignment_digest=a.identity_digest(),
            capture_id=a.capture_id,
            raw_digest=receipt.page_digest,
            raw_length=receipt.object_receipt.content_length,
            resource_id=a.resource_id,
            lane=a.lane,
            cycle_complete=completion.cycle_complete,
            installation_generation=a.installation_generation,
            lease_fencing_token=a.fencing_token,
            receipt_digest=hashlib.sha256(receipt.model_dump_json().encode()).hexdigest(),
            object_key=receipt.object_receipt.object_key,
            message_digest=receipt.raw_message_digest,
        )

    def failure(
        self, failure: ErpFailureCompletionV1, *, company: str
    ) -> ErpFailureAcknowledgementV1:
        assignment = failure.assignment
        executor = self._executor(assignment, company)
        self.cancel(assignment)
        lease = self._lease(assignment)
        with executor.state.guard_leased_io(
            executor.installation,
            lease,
            clock=executor.clock,
            cursor_before=None
            if assignment.cursor_version_before == 0
            else assignment.cursor_before,
            cursor_version_before=assignment.cursor_version_before,
        ):
            pass
        if self.failure_handler is None:
            raise ValueError("gateway failure policy is not composed")
        receipt = self.failure_handler(
            executor, lease, failure.outcome, assignment.cursor_version_before
        )
        with contextlib.suppress(AcquisitionStateConflict):
            executor.state.release_lease(executor.installation, lease, now=executor.clock())
        return ErpFailureAcknowledgementV1(
            assignment_digest=assignment.identity_digest(),
            outcome=failure.outcome,
            condition=receipt["condition"],
            state_receipt_digest=hashlib.sha256(
                json.dumps(receipt, sort_keys=True, default=str).encode()
            ).hexdigest(),
        )

    def close(self) -> None:
        with self.lock:
            for permit in list(self.permits.values()):
                permit.timer.cancel()
                permit.guard.__exit__(None, None, None)
            self.permits.clear()


class ErpGatewayServer:
    def __init__(
        self,
        mount: ErpGatewayMount,
        *,
        certificate: str,
        private_key: str,
        ca: str,
        bind_host: str = "127.0.0.1",
        port: int = 0,
    ):
        self.mount = mount

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: Any) -> None:
                pass

            def do_POST(self) -> None:
                try:
                    self.connection.settimeout(10)
                    certificate = self.connection.getpeercert()
                    names = [
                        value
                        for group in certificate["subject"]
                        for key, value in group
                        if key == "commonName"
                    ]
                    company = mount.peer_companies[names[0]]
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 100000:
                        raise ValueError("gateway body limit")
                    body = json.loads(self.rfile.read(length))
                    if self.path == "/assign":
                        if set(body) != {"resource_id"}:
                            raise ValueError("gateway query rejected")
                        result = mount.issue(
                            company=company, resource_id=body["resource_id"]
                        ).model_dump(mode="json")
                    elif self.path == "/authorize":
                        mount.authorize(
                            ErpAssignmentV1.model_validate_json(json.dumps(body)), company=company
                        )
                        result = {"authorized": True}
                    elif self.path == "/failure":
                        result = mount.failure(
                            ErpFailureCompletionV1.model_validate_json(json.dumps(body)),
                            company=company,
                        ).model_dump(mode="json")
                    elif self.path == "/complete":
                        mount.before_complete()
                        result = mount.complete(
                            ErpCompletionV1.model_validate_json(json.dumps(body)), company=company
                        ).model_dump(mode="json")
                        if mount.lose_next_ack:
                            mount.lose_next_ack = False
                            self.connection.close()
                            return
                    elif self.path == "/cancel":
                        assignment = ErpAssignmentV1.model_validate_json(json.dumps(body))
                        mount.abandon(assignment, company=company)
                        result = {"cancelled": True}
                    else:
                        raise ValueError("gateway route rejected")
                    raw = json.dumps(result, separators=(",", ":")).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                except Exception as error:
                    conditions = {
                        "no acquisition resource is currently eligible": "not_eligible",
                        "installation is rate limited": "not_eligible",
                        "installation is paused": "action_required",
                        "synthetic provider attempt budget exhausted": "attempt_budget_exhausted",
                        "synthetic cycle complete": "resource_complete",
                        "installation generation is no longer current": "stale_assignment",
                    }
                    condition = conditions.get(str(error), "assignment_rejected")
                    raw = json.dumps({"condition": condition}).encode()
                    self.send_response(409)
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)

        self.server = ThreadingHTTPServer((bind_host, port), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certificate, private_key)
        context.load_verify_locations(ca)
        context.verify_mode = ssl.CERT_REQUIRED
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.endpoint = f"https://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> ErpGatewayServer:
        self.thread.start()
        return self

    def __exit__(self, *_: Any) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.mount.close()
        self.thread.join()
