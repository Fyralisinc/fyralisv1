"""Read-only reconciliation of native captures against independently declared controls.

These reports grant no authority and do not infer deletion or a source snapshot from
transport completion. Business publication must repeat its native permission fences.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Literal

from fyralis.connectors.runtime import (
    AcquisitionCaptureAttemptV1,
    AcquisitionCursorV1,
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    RawCaptureCommandV3,
)
from fyralis.connectors.runtime.types import RawCustodyReceiptV3, raw_object_key_v3
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG, resource_record_key

from .acquisition import SapB1CloudExecutorV1
from .alternate_types import SapB1DatabaseConfigV1, SapB1DiApiConfigV1
from .extraction_v2 import native_key_order_for_config_v2
from .extraction_v3 import native_key_order_for_config_v3
from .mapping import native_record_key_v2
from .mapping_v3 import native_key_values_v3, native_record_key_v3
from .normalization import canonical
from .real_types import SapB1DatabaseConfigV2, SapB1DiApiConfigV2
from .real_types_v3 import SapB1DatabaseConfigV3, SapB1DiApiConfigV3
from .resource_catalog import resource_key_values
from .types import SapB1ConfigV1, SapB1Failure, SapB1PageV1

CoverageState = Literal["incomplete", "unreconciled", "verified_under_declared_controls"]


@dataclass(frozen=True)
class SapB1CoverageControlV1:
    installation: AcquisitionInstallationV1
    resource: AcquisitionResourceV1
    expected_scan_start_cursor_version: int
    cutoff: datetime
    stable_extract_window: str | None
    control_reference: str | None
    expected_members: tuple[tuple[str, str], ...] | None

    def __post_init__(self) -> None:
        if not isinstance(self.installation, AcquisitionInstallationV1) or not isinstance(
            self.resource, AcquisitionResourceV1
        ):
            raise ValueError("coverage requires native identity contracts")
        if (
            not isinstance(self.cutoff, datetime)
            or self.cutoff.tzinfo is None
            or self.cutoff.utcoffset() is None
        ):
            raise ValueError("coverage cutoff must be aware")
        if (
            type(self.expected_scan_start_cursor_version) is not int
            or self.expected_scan_start_cursor_version < 0
        ):
            raise ValueError("coverage scan start must be nonnegative")
        if any(
            value is not None and (type(value) is not str or len(value) > 1024)
            for value in (self.stable_extract_window, self.control_reference)
        ):
            raise ValueError("coverage control references must be bounded strings")
        if self.expected_members is not None and (
            type(self.expected_members) is not tuple
            or len(self.expected_members) > 512
            or any(type(entry) is not tuple or len(entry) != 2 for entry in self.expected_members)
            or any(
                type(key) is not str
                or not key
                or len(key) > 65536
                or type(digest) is not str
                or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)
                for key, digest in self.expected_members
            )
            or len({key for key, _ in self.expected_members}) != len(self.expected_members)
        ):
            raise ValueError(
                "coverage membership control must contain bounded unique keys and hashes"
            )


@dataclass(frozen=True)
class SapB1ResourceCoverageV1:
    resource_id: str
    lane: str
    state: CoverageState
    reason: str
    page_count: int = 0
    member_count: int = 0
    scan_start_cursor_version: int | None = None
    scan_end_cursor_version: int | None = None
    membership_digest: str | None = None
    cutoff: datetime | None = None
    observed_from: datetime | None = None
    observed_through: datetime | None = None


@dataclass(frozen=True)
class SapB1CoverageReportV1:
    state: CoverageState
    resources: tuple[SapB1ResourceCoverageV1, ...]
    verified_collection_eligible: bool


def _retained_capture_header_v1(
    executor: SapB1CloudExecutorV1,
    resource: AcquisitionResourceV1,
    attempt: AcquisitionCaptureAttemptV1,
) -> tuple[RawCaptureCommandV3, RawCustodyReceiptV3]:
    command = executor.state.capture_command(executor.installation, attempt.capture_id)
    receipt = attempt.receipt
    if not isinstance(command, RawCaptureCommandV3) or not isinstance(receipt, RawCustodyReceiptV3):
        raise AcquisitionStateConflict("SAP coverage requires original V3 custody")
    expected = (
        executor.installation.tenant_id,
        executor.installation.source_instance_id,
        executor.installation.connector_installation_id,
        executor.installation.installation_generation,
        attempt.capture_id,
        resource.resource_id,
    )
    if (
        (
            command.tenant_id,
            command.source_instance_id,
            command.connector_installation_id,
            command.installation_generation,
            command.capture_id,
            command.resource_id,
        )
        != expected
        or any(getattr(receipt, name) != value for name, value in command.model_dump().items())
        or command.ingress_kind != executor.ingress_kind
        or command.stream_name != "fyralis.v1.raw.sap_b1"
        or command.resource_kind != executor.config.resource.lower()
        or hashlib.sha256(canonical(command.model_dump(mode="json"))).hexdigest()
        != attempt.command_digest
    ):
        raise AcquisitionStateConflict("SAP coverage command binding differs")
    if receipt.object_receipt.content_length > 65536:
        raise AcquisitionStateConflict("SAP coverage raw page bound differs")
    if receipt.object_receipt.object_key != raw_object_key_v3(command):
        raise AcquisitionStateConflict("SAP coverage object binding differs")
    return command, receipt


def _read_retained_page_v1(
    executor: SapB1CloudExecutorV1,
    attempt: AcquisitionCaptureAttemptV1,
    command: RawCaptureCommandV3,
    receipt: RawCustodyReceiptV3,
    *,
    expected_cursor_before: str,
) -> SapB1PageV1:
    raw = executor.reader.read(receipt.object_receipt.object_key)
    digest = hashlib.sha256(raw).hexdigest()
    if (
        receipt.object_receipt.object_key != raw_object_key_v3(command)
        or len(raw) != receipt.object_receipt.content_length
        or digest != receipt.object_receipt.content_digest
        or digest != attempt.page_digest
        or digest != receipt.page_digest
    ):
        raise AcquisitionStateConflict("SAP coverage raw integrity differs")
    page = executor.decode_retained_page(raw, cursor_before=expected_cursor_before)
    if page.cursor_after != attempt.cursor_after or page.cycle_complete != attempt.cycle_complete:
        raise AcquisitionStateConflict("SAP coverage page cursor differs")
    return page


def read_sap_b1_retained_capture_v1(
    executor: SapB1CloudExecutorV1,
    resource: AcquisitionResourceV1,
    attempt: AcquisitionCaptureAttemptV1,
    *,
    expected_cursor_before: str,
) -> tuple[RawCaptureCommandV3, SapB1PageV1]:
    """Read exact native custody under the caller's current authority/audit fence.

    This neither contacts SAP nor grants publication or collection authority.
    """
    command, receipt = _retained_capture_header_v1(executor, resource, attempt)
    return command, _read_retained_page_v1(
        executor, attempt, command, receipt, expected_cursor_before=expected_cursor_before
    )


@dataclass(frozen=True)
class SapB1CoverageVerifierV1:
    executors: tuple[SapB1CloudExecutorV1, ...]

    def verify(self, controls: tuple[SapB1CoverageControlV1, ...]) -> SapB1CoverageReportV1:
        return self._verify(controls)

    def verified_records(
        self, controls: tuple[SapB1CoverageControlV1, ...]
    ) -> dict[AcquisitionResourceV1, tuple[dict[str, Any], ...]]:
        """Return exactly the retained records hashed by a successful coverage verification."""
        batches: dict[AcquisitionResourceV1, tuple[dict[str, Any], ...]] = {}
        report = self._verify(controls, batches)
        return batches if report.verified_collection_eligible else {}

    def _verify(
        self,
        controls: tuple[SapB1CoverageControlV1, ...],
        batches: dict[AcquisitionResourceV1, tuple[dict[str, Any], ...]] | None = None,
    ) -> SapB1CoverageReportV1:
        if (
            type(controls) is not tuple
            or len(controls) > 3 * len(RESOURCE_CATALOG)
            or any(not isinstance(control, SapB1CoverageControlV1) for control in controls)
        ):
            raise ValueError("SAP coverage requires bounded control contracts")
        if not 1 <= len(self.executors) <= len(RESOURCE_CATALOG):
            raise ValueError("SAP coverage requires a bounded resource set")
        if any(
            executor.installation != self.executors[0].installation for executor in self.executors
        ):
            raise AcquisitionStateConflict("SAP coverage requires one exact installation")
        real = tuple(
            e
            for e in self.executors
            if isinstance(
                e.config,
                (
                    SapB1DatabaseConfigV2,
                    SapB1DiApiConfigV2,
                    SapB1DatabaseConfigV3,
                    SapB1DiApiConfigV3,
                ),
            )
        )
        if real and (
            len(real) != len(self.executors) or len({e.authority_digest for e in real}) != 1
        ):
            raise AcquisitionStateConflict("SAP coverage schema bindings differ")
        requested = {control.resource for control in controls} if batches is not None else None

        def registered(executor: SapB1CloudExecutorV1) -> tuple[AcquisitionResourceV1, ...]:
            name = executor.config.resource
            return tuple(
                row
                for row in executor.state.registered_resources(executor.installation)
                if row.resource_id in {name, name + ":live", name + ":backfill"}
                and (requested is None or row in requested)
            )

        selected: list[
            tuple[SapB1CloudExecutorV1, AcquisitionResourceV1, tuple[AcquisitionCursorV1, int]]
        ] = []
        reports: list[SapB1ResourceCoverageV1] = []
        selections: list[tuple[SapB1CloudExecutorV1, tuple[AcquisitionResourceV1, ...]]] = []
        used: set[tuple[AcquisitionInstallationV1, AcquisitionResourceV1]] = set()
        windows: set[tuple[datetime, str | None]] = set()
        for executor in self.executors:
            if (
                executor.installation.source_type != "sap_b1"
                or executor.installation.authority_digest != executor.authority_digest
                or executor.installation.credential_reference != executor.config.credential_ref
            ):
                raise AcquisitionStateConflict("SAP approved configuration differs")
            resources = registered(executor)
            if not resources:
                raise AcquisitionStateConflict("SAP coverage has no approved resource")
            selections.append((executor, resources))
            for resource in resources:
                identity = (executor.installation, resource)
                if identity in used:
                    raise ValueError("SAP coverage resource selected twice")
                used.add(identity)
                status = executor.state.capture_status(
                    executor.installation, resource, now=executor.clock()
                )
                matches = tuple(
                    control
                    for control in controls
                    if control.installation == executor.installation
                    and control.resource == resource
                )
                if len(matches) > 1:
                    raise ValueError("SAP coverage control selected twice")
                control = matches[0] if matches else None
                selected.append((executor, resource, status))
                reports.append(self._resource(executor, resource, status, control, batches))
                if control:
                    windows.add((control.cutoff, control.stable_extract_window))
        if (
            len(used) > 3 * len(RESOURCE_CATALOG)
            or sum(report.page_count for report in reports) > 256
        ):
            raise AcquisitionStateConflict("SAP coverage exceeds native cycle bounds")
        if any(
            not any(
                control.installation == executor.installation and control.resource == resource
                for executor, resource, _ in selected
            )
            for control in controls
        ):
            raise AcquisitionStateConflict("SAP coverage control binding differs")
        for executor, resources in selections:
            current = registered(executor)
            if current != resources:
                raise AcquisitionStateConflict("SAP coverage resource selection changed")
        # Recheck every native authority after ALL raw reads: A may change while B reads.
        for index, (executor, resource, before) in enumerate(selected):
            after = executor.state.capture_status(
                executor.installation, resource, now=executor.clock()
            )
            if after != before:
                reports[index] = replace(
                    reports[index], state="incomplete", reason="native_progress_changed"
                )
        if len(windows) > 1:
            reports = [
                replace(report, state="unreconciled", reason="mixed_control_windows")
                if report.state == "verified_under_declared_controls"
                else report
                for report in reports
            ]
        state: CoverageState = (
            "incomplete"
            if any(report.state == "incomplete" for report in reports)
            else "unreconciled"
            if any(report.state == "unreconciled" for report in reports)
            else "verified_under_declared_controls"
        )
        return SapB1CoverageReportV1(
            state, tuple(reports), state == "verified_under_declared_controls"
        )

    @staticmethod
    def _resource(
        executor: SapB1CloudExecutorV1,
        resource: AcquisitionResourceV1,
        status: tuple[AcquisitionCursorV1, int],
        control: SapB1CoverageControlV1 | None,
        batches: dict[AcquisitionResourceV1, tuple[dict[str, Any], ...]] | None = None,
    ) -> SapB1ResourceCoverageV1:
        cursor, pending = status
        report = SapB1ResourceCoverageV1(
            resource.resource_id, resource.lane.value, "incomplete", "scan_incomplete"
        )
        # A reserved refresh still retains yesterday's terminal cursor until its first CAS.
        if pending or not cursor.cycle_complete:
            return report
        attempts = executor.state.completed_cycle_attempts(executor.installation, resource)
        if not 1 <= len(attempts) <= 64:
            raise AcquisitionStateConflict("SAP coverage page bound differs")
        members: list[tuple[str, str]] = []
        retained: list[dict[str, Any]] = []
        previous: str | int | tuple[str | int, ...] | None = None
        observed: list[datetime] = []
        cursor_before = ""
        config = executor.config
        for attempt in attempts:
            command, receipt = _retained_capture_header_v1(executor, resource, attempt)
            if observed and command.captured_at < observed[-1]:
                return replace(report, state="unreconciled", reason="observation_time_regressed")
            observed.append(command.captured_at)
            try:
                page = _read_retained_page_v1(
                    executor, attempt, command, receipt, expected_cursor_before=cursor_before
                )
            except SapB1Failure:
                return replace(report, state="unreconciled", reason="invalid_raw_page")
            cursor_before = page.cursor_after
            if batches is not None:
                retained.extend(page.records)
            for record in page.records:
                if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2)):
                    key = record[native_record_key_v2(config.resource, config.profile_version)]
                    assert isinstance(key, (str, int))
                else:
                    values = (
                        native_key_values_v3(config.resource, record)
                        if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
                        else resource_key_values(config.resource, record)
                    )
                    key = values[0] if len(values) == 1 else values
                if previous is not None and isinstance(
                    executor.config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3)
                ):
                    if native_key_order_for_config_v3(
                        executor.config, key
                    ) <= native_key_order_for_config_v3(executor.config, previous):
                        return replace(report, state="unreconciled", reason="member_order_differs")
                elif previous is not None and isinstance(
                    executor.config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2)
                ):
                    assert isinstance(key, (str, int)) and isinstance(previous, (str, int))
                    order = native_key_order_for_config_v2(executor.config, key)
                    previous_order = native_key_order_for_config_v2(executor.config, previous)
                    if not (
                        (
                            isinstance(order, bytes)
                            and isinstance(previous_order, bytes)
                            and order > previous_order
                        )
                        or (
                            type(order) is int
                            and type(previous_order) is int
                            and order > previous_order
                        )
                    ):
                        return replace(report, state="unreconciled", reason="member_order_differs")
                elif previous is not None and isinstance(executor.config, SapB1DatabaseConfigV1):
                    from .database import database_key_order

                    if (
                        not isinstance(key, str)
                        or not isinstance(previous, str)
                        or database_key_order(executor.config, key)
                        <= database_key_order(executor.config, previous)
                    ):
                        return replace(report, state="unreconciled", reason="member_order_differs")
                elif previous is not None and isinstance(executor.config, SapB1DiApiConfigV1):
                    from .di_api import di_api_key_order

                    if (
                        not isinstance(key, str)
                        or not isinstance(previous, str)
                        or di_api_key_order(executor.config, key)
                        <= di_api_key_order(executor.config, previous)
                    ):
                        return replace(report, state="unreconciled", reason="member_order_differs")
                elif previous is not None and (
                    type(key) is not type(previous)
                    or (isinstance(key, str) and isinstance(previous, str) and key <= previous)
                    or (isinstance(key, int) and isinstance(previous, int) and key <= previous)
                    or (isinstance(key, tuple) and isinstance(previous, tuple) and key <= previous)
                ):
                    return replace(report, state="unreconciled", reason="member_order_differs")
                previous = key
                members.append(
                    (
                        (
                            native_record_key_v3(executor.config.resource, record)
                            if isinstance(
                                executor.config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3)
                            )
                            else str(
                                record[
                                    native_record_key_v2(config.resource, config.profile_version)
                                ]
                            )
                            if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
                            else resource_record_key(executor.config.resource, record)
                        ),
                        hashlib.sha256(canonical(record)).hexdigest(),
                    )
                )
        report = replace(
            report,
            state="unreconciled",
            reason="independent_controls_missing",
            page_count=len(attempts),
            member_count=len(members),
            scan_start_cursor_version=attempts[0].cursor_version_before,
            scan_end_cursor_version=cursor.cursor_version,
            membership_digest=hashlib.sha256(canonical(members)).hexdigest(),
            observed_from=observed[0],
            observed_through=observed[-1],
        )
        if control is None:
            return report
        report = replace(report, cutoff=control.cutoff)
        if control.expected_scan_start_cursor_version != report.scan_start_cursor_version:
            return replace(report, reason="scan_start_differs")
        if (
            not control.stable_extract_window
            or not control.stable_extract_window.strip()
            or not control.control_reference
            or not control.control_reference.strip()
            or control.expected_members is None
        ):
            return report
        if not isinstance(executor.config, SapB1ConfigV1) and (
            control.stable_extract_window != executor.config.stable_extract_id
            or control.control_reference != executor.config.independent_control_ref
        ):
            return replace(report, reason="extract_control_binding_differs")
        if tuple(members) != control.expected_members:
            return replace(report, reason="membership_or_content_differs")
        if batches is not None:
            batches[resource] = tuple(retained)
        return replace(
            report, state="verified_under_declared_controls", reason="declared_controls_match"
        )
