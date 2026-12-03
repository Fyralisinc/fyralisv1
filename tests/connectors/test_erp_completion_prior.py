"""Same-operation immutable attempt handoff retains native completion owners."""

from __future__ import annotations

import base64
import hashlib
from datetime import timedelta
from typing import Any

import pytest

from fyralis.connectors.erp_synthetic.assignment import ErpCompletionV1
from fyralis.connectors.erp_synthetic.gateway import ErpGatewayMount
from fyralis.connectors.erp_synthetic.synthetic import read_page
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionStateConflict,
    RawCaptureCommandV3,
)
from fyralis.foundation import SourceInstanceId, TenantId
from tests.connectors.test_erp_acquisition_postgres import setup as setup

pytestmark = pytest.mark.postgres


def issued_page(setup: Any) -> tuple[Any, ...]:
    executor, resource, service, calls = setup
    mount = ErpGatewayMount([executor], peer_companies={})
    assignment = mount.issue(company=executor.company_id, resource_id="parties")
    mount.authorize(assignment, company=executor.company_id)
    page = read_page(
        endpoint=service.endpoint,
        company_id=executor.company_id,
        resource_kind=executor.resource_kind,
        lane=assignment.lane,
        cursor_before=assignment.cursor_before,
        installation_generation=assignment.installation_generation,
        resolve_credential=executor.resolve_credential,
        bounds=executor.bounds,
    )
    mount.cancel(assignment)
    command = RawCaptureCommandV3(
        tenant_id=executor.installation.tenant_id,
        source_instance_id=executor.installation.source_instance_id,
        connector_installation_id=executor.installation.connector_installation_id,
        installation_generation=executor.installation.installation_generation,
        capture_id=assignment.capture_id,
        captured_at=assignment.captured_at,
        ingress_kind="erp_synthetic_poll",
        resource_kind=assignment.resource_kind,
        resource_id=assignment.resource_id,
        stream_name="fyralis.v1.raw.erp_synthetic",
    )
    return executor, resource, service, calls, mount, assignment, page, command


def completion(page: Any, assignment: Any) -> ErpCompletionV1:
    return ErpCompletionV1(
        assignment=assignment,
        raw_base64=base64.b64encode(page.raw_response).decode(),
        raw_digest=page.raw_digest,
        raw_length=len(page.raw_response),
        cursor_after=page.envelope.cursor_after,
        cycle_complete=page.envelope.cycle_complete,
    )


def prepare(
    executor: Any, resource: Any, mount: Any, assignment: Any, page: Any, command: Any
) -> Any:
    return executor.state.prepare_capture(
        executor.installation,
        mount._lease(assignment),
        resource,
        command,
        page_digest=page.raw_digest,
        cursor_after=page.envelope.cursor_after,
        cycle_complete=page.envelope.cycle_complete,
        next_eligible_at=executor.clock(),
        now=executor.clock(),
    )


def finish(
    executor: Any, mount: Any, assignment: Any, page: Any, command: Any, **kwargs: Any
) -> Any:
    return executor.complete(
        mount._lease(assignment),
        command,
        page,
        cursor_after=page.envelope.cursor_after,
        cycle_complete=page.envelope.cycle_complete,
        next_eligible_at=executor.clock(),
        **kwargs,
    )


@pytest.mark.parametrize("mode", ["default", "known_absent", "prepared"])
def test_prior_handoff_lookup_law_keeps_fresh_position_and_native_custody(
    setup: Any, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    executor, resource, service, calls, mount, assignment, page, command = issued_page(setup)
    kwargs: dict[str, Any] = {}
    if mode == "known_absent":
        kwargs["prior"] = None
    elif mode == "prepared":
        prior = prepare(executor, resource, mount, assignment, page, command)
        # Cached status is deliberately not used as permission or a custody receipt.
        kwargs["prior"] = prior.model_copy(update={"status": "complete"})
    lookups = []
    positions = []
    native_lookup = executor.state.capture_attempt
    native_position = executor.state.leased_resource_position

    def lookup(*args: Any, **kw: Any) -> Any:
        lookups.append(1)
        return native_lookup(*args, **kw)

    def position(*args: Any, **kw: Any) -> Any:
        positions.append(1)
        return native_position(*args, **kw)

    monkeypatch.setattr(executor.state, "capture_attempt", lookup)
    monkeypatch.setattr(executor.state, "leased_resource_position", position)
    try:
        result = finish(executor, mount, assignment, page, command, **kwargs)
        assert len(lookups) == (1 if mode == "default" else 0) and positions == [1]
        assert result.cursor.cursor_version == 1 and result.attempt.status == "complete"
        assert service.reads == 1 and calls == ["credential"]
        assert executor.objects.write_count == executor.broker.publish_count == 1
    finally:
        mount.close()


def test_supplied_prior_exact_identity_denials_then_original_native_completion(setup: Any) -> None:
    executor, resource, service, calls, mount, assignment, page, command = issued_page(setup)
    prior = prepare(executor, resource, mount, assignment, page, command)
    try:
        for update in (
            {"tenant_id": TenantId("synthetic_company_b")},
            {"source_instance_id": SourceInstanceId("erp_synthetic:synthetic_company_b")},
            {"connector_installation_id": "foreign-install"},
            {"installation_generation": 2},
            {"capture_id": "f" * 32},
            {"resource_id": "products"},
            {"lane": AcquisitionLaneV1.BACKFILL},
        ):
            with pytest.raises(AcquisitionStateConflict, match="prior capture scope"):
                finish(
                    executor,
                    mount,
                    assignment,
                    page,
                    command,
                    prior=prior.model_copy(update=update),
                )
            assert executor.state.cursor(executor.installation, resource).cursor_version == 0
            assert executor.objects.write_count == executor.broker.publish_count == 0
        result = finish(executor, mount, assignment, page, command, prior=prior)
        assert result.cursor.cursor_version == 1 and result.attempt.capture_id == prior.capture_id
        assert service.reads == 1 and calls == ["credential"]
        assert executor.objects.write_count == executor.broker.publish_count == 1
    finally:
        mount.close()


def test_gateway_completed_duplicate_keeps_exact_command_and_later_cursor_budget(
    setup: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    executor, resource, service, calls, mount, assignment, page, _ = issued_page(setup)
    accepted = completion(page, assignment)
    try:
        first = mount.complete(accepted, company=executor.company_id)
        lease = executor.state.acquire_next_lease(
            executor.installation,
            owner_id="next-cursor",
            now=executor.clock(),
            ttl=timedelta(seconds=60),
            resource_id="parties",
        )
        executor.state.reserve_provider_attempt(
            executor.installation, lease, expected_cursor_version=1, now=executor.clock()
        )
        expected = executor.state.cursor(executor.installation, resource)
        commands = []
        native_command = executor.state.capture_command

        def command(*args: Any, **kwargs: Any) -> Any:
            commands.append(1)
            return native_command(*args, **kwargs)

        monkeypatch.setattr(executor.state, "capture_command", command)

        def forbidden(*args: Any, **kwargs: Any) -> None:
            pytest.fail("completed gateway duplicate must not reenter executor completion")

        monkeypatch.setattr(executor, "complete", forbidden)
        duplicate = mount.complete(accepted, company=executor.company_id)
        assert duplicate == first and commands == [1]
        assert executor.state.cursor(executor.installation, resource) == expected
        assert (
            executor.state.provider_attempt_count(
                executor.installation, lease, now=executor.clock()
            )
            == 1
        )
        altered = page.raw_response.replace(b"Fabricated", b"Altered", 1)
        assert altered != page.raw_response
        conflict = accepted.model_copy(
            update={
                "raw_base64": base64.b64encode(altered).decode(),
                "raw_digest": hashlib.sha256(altered).hexdigest(),
                "raw_length": len(altered),
            }
        )
        with pytest.raises(ValueError, match="completed capture identity conflict"):
            mount.complete(conflict, company=executor.company_id)
        assert executor.objects.write_count == executor.broker.publish_count == 1
        assert service.reads == 1 and calls == ["credential"]
        executor.state.release_lease(executor.installation, lease, now=executor.clock())
    finally:
        mount.close()
