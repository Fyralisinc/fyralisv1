"""Outbound-only synthetic edge executor. No central store clients or credentials."""

from __future__ import annotations

import base64
import contextlib
import json
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .assignment import (
    ErpAcknowledgementV1,
    ErpAssignmentV1,
    ErpCompletionV1,
    ErpFailureAcknowledgementV1,
    ErpFailureCompletionV1,
)
from .spool import EncryptedErpSpool, SpoolFull
from .synthetic import read_page
from .types import ErpBoundsV1, ErpProviderFailure


class EdgeTransportUnavailable(Exception):
    pass


class EdgeGatewayRejected(ValueError):
    def __init__(self, condition: str):
        self.condition = condition
        super().__init__(f"gateway authority or completion rejected: {condition}")


class ErpGatewayClient:
    def __init__(self, endpoint: str, *, ca: str, certificate: str, private_key: str):
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise ValueError("gateway requires authenticated HTTPS endpoint")
        self.endpoint = endpoint.rstrip("/")
        self.context = ssl.create_default_context(cafile=ca)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.load_cert_chain(certificate, private_key)

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        if path not in {"/assign", "/authorize", "/complete", "/cancel", "/failure"}:
            raise ValueError("gateway route rejected")
        raw = json.dumps(body, separators=(",", ":")).encode()
        if len(raw) > 100000:
            raise ValueError("gateway request bound exceeded")
        request = Request(
            self.endpoint + path,
            data=raw,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(
                request, context=self.context, timeout=40 if path == "/complete" else 10
            ) as response:
                raw_response = response.read(100001)
        except HTTPError as error:
            condition = "assignment_rejected"
            try:
                value = json.loads(error.read(2048))
                if value.get("condition") in {
                    "not_eligible",
                    "action_required",
                    "attempt_budget_exhausted",
                    "resource_complete",
                    "stale_assignment",
                    "assignment_rejected",
                }:
                    condition = value["condition"]
            except (ValueError, OSError):
                pass
            raise EdgeGatewayRejected(condition) from None
        except (URLError, OSError):
            raise EdgeTransportUnavailable("gateway transport unavailable") from None
        if len(raw_response) > 100000:
            raise ValueError("gateway response bound exceeded")
        try:
            return cast(dict[str, Any], json.loads(raw_response))
        except ValueError:
            raise EdgeTransportUnavailable("gateway response unavailable") from None


@dataclass
class EdgeProviderConfiguration:
    endpoint: str
    resolve_credential: Callable[[], str]
    ssl_context: ssl.SSLContext | None = None


@dataclass
class ErpEdgeAgent:
    company_id: str
    gateway: ErpGatewayClient
    spool: EncryptedErpSpool
    configurations: dict[str, EdgeProviderConfiguration]
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    after_stage: Callable[[str], None] = lambda _: None

    def _upload(self, completion: ErpCompletionV1) -> ErpAcknowledgementV1:
        response = self.gateway.post("/complete", completion.model_dump(mode="json"))
        acknowledgement = ErpAcknowledgementV1.model_validate(response)
        self.spool.acknowledge(completion, acknowledgement)
        self.after_stage("acknowledged")
        return acknowledgement

    def process_one(self, *, resource_id: str) -> ErpAcknowledgementV1:
        all_pending = self.spool.pending()
        if any(a.tenant_id != self.company_id for a, _ in all_pending):
            raise ValueError("foreign spool assignment rejected")
        pending = [(a, c) for a, c in all_pending if a.resource_id == resource_id]
        if pending:
            assignment, completion = pending[0]
            if assignment.tenant_id != self.company_id:
                raise ValueError("foreign spool assignment rejected")
            # Exact durable response always uploads before any new provider read.
            if completion is not None:
                return self._upload(completion)
        else:
            assignment = ErpAssignmentV1.model_validate_json(
                json.dumps(self.gateway.post("/assign", {"resource_id": resource_id}))
            )
        assignment.require_local_scope(company_id=self.company_id, now=self.clock())
        configuration = self.configurations.get(assignment.configuration_reference)
        if configuration is None or assignment.resource_id != resource_id:
            raise ValueError("edge local configuration scope rejected")
        try:
            self.spool.reserve(assignment)
        except SpoolFull:
            with contextlib.suppress(ValueError, EdgeTransportUnavailable):
                self.gateway.post("/cancel", assignment.model_dump(mode="json"))
            raise
        self.after_stage("reserved")
        authorization = self.gateway.post("/authorize", assignment.model_dump(mode="json"))
        if authorization != {"authorized": True}:
            raise ValueError("edge online authority rejected")
        self.after_stage("authorized")
        spooled = False
        try:
            assignment.require_local_scope(company_id=self.company_id, now=self.clock())

            def credential() -> str:
                assignment.require_local_scope(company_id=self.company_id, now=self.clock())
                value = configuration.resolve_credential()
                assignment.require_local_scope(company_id=self.company_id, now=self.clock())
                self.after_stage("provider_admitted")
                return value

            page = read_page(
                endpoint=configuration.endpoint,
                company_id=self.company_id,
                resource_kind=assignment.resource_kind,
                lane=assignment.lane,
                cursor_before=assignment.cursor_before,
                installation_generation=assignment.installation_generation,
                resolve_credential=credential,
                ssl_context=configuration.ssl_context,
                bounds=ErpBoundsV1(
                    max_records=assignment.record_limit,
                    max_payload_bytes=assignment.payload_limit,
                    timeout_seconds=assignment.timeout_seconds,
                ),
            )
            completion = ErpCompletionV1(
                assignment=assignment,
                raw_base64=base64.b64encode(page.raw_response).decode("ascii"),
                raw_digest=page.raw_digest,
                raw_length=len(page.raw_response),
                cursor_after=page.envelope.cursor_after,
                cycle_complete=page.envelope.cycle_complete,
            )
            self.spool.store(completion)
            spooled = True
            self.after_stage("spooled")
        except ErpProviderFailure as error:
            failure = ErpFailureCompletionV1.model_validate(
                {"assignment": assignment, "outcome": error.kind}
            )
            response = self.gateway.post("/failure", failure.model_dump(mode="json"))
            acknowledgement = ErpFailureAcknowledgementV1.model_validate(response)
            if acknowledgement.outcome != failure.outcome:
                raise ValueError("failure acknowledgement outcome differs") from None
            self.spool.acknowledge_uncaptured_failure(assignment, acknowledgement)
            raise
        except Exception:
            if not spooled:
                with contextlib.suppress(ValueError, EdgeTransportUnavailable):
                    self.gateway.post("/cancel", assignment.model_dump(mode="json"))
            raise
        return self._upload(completion)
