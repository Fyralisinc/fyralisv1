"""Explicit bounded lab-profile cutover through existing SAP native owners.

Refs attest declared scope/extracts; this does not observe a remote snapshot. No
source client, credential resolver, model route, or new persistence is used here.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from itertools import pairwise
from typing import Any

from psycopg.rows import dict_row

from fyralis.app.sap_b1_authority import ConnectionFactory
from fyralis.app.sap_b1_projection_upgrade import require_v2_to_v3_projection_upgrade
from fyralis.connectors import (
    REAL_CONFIG_ADAPTER,
    AcquisitionCaptureAttemptV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    NormalizationOutputV1,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    SapB1CloudExecutorV1,
    SapB1ConfigV1,
    SapB1DatabaseConfigV2,
    SapB1DiApiConfigV2,
    SapB1Failure,
    SapB1PageV1,
    SapB1RawNormalizerV1,
    SapB1RealConfigV2,
    decode_projected_record_v2,
    deserialize_raw_capture_message,
    guard_acquisition_effects_v1,
    native_record_key_v2,
    raw_broker_message_for_capture_v3,
    read_sap_b1_retained_capture_v1,
    require_projection_compatibility_v2,
    sap_b1_authority_digest,
    sap_b1_canonical_json,
    sap_b1_real_authority_digest,
    service_layer_projection_v2,
)
from fyralis.connectors.sap_b1.extraction_v3 import decode_projected_record_v3
from fyralis.connectors.sap_b1.mapping import REAL_PROFILE_V2, WORKFLOWS_PROFILE_V1
from fyralis.connectors.sap_b1.mapping_v3 import (
    native_record_key_v3,
    require_projection_compatibility_v3,
)
from fyralis.connectors.sap_b1.real_types_v3 import (
    EXPANDED_CONFIG_ADAPTER,
    SapB1DatabaseConfigV3,
    SapB1DiApiConfigV3,
    SapB1ExpandedConfigV3,
    sap_b1_expanded_authority_digest,
)
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG, resource_record_key

type TargetConfig = SapB1ConfigV1 | SapB1RealConfigV2 | SapB1ExpandedConfigV3
MAX_CAPTURES = 256
MAX_BYTES = 16 * 1024 * 1024


def _reference(value: str) -> str:
    if (
        type(value) is not str
        or not 1 <= len(value) <= 512
        or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value)
    ):
        raise ValueError("cutover requires bounded nonblank reference declarations")
    return value


def _digest(config: TargetConfig) -> str:
    return (
        sap_b1_authority_digest(config)
        if isinstance(config, SapB1ConfigV1)
        else sap_b1_expanded_authority_digest(config)
        if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
        else sap_b1_real_authority_digest(config)
    )


def _configs(configs: tuple[object, ...]) -> tuple[TargetConfig, ...]:
    if type(configs) is not tuple or not 1 <= len(configs) <= len(RESOURCE_CATALOG):
        raise ValueError("cutover requires a bounded exact resource profile set")
    checked: list[TargetConfig] = []
    for config in configs:
        if type(config) not in (
            SapB1ConfigV1,
            SapB1DatabaseConfigV2,
            SapB1DiApiConfigV2,
            SapB1DatabaseConfigV3,
            SapB1DiApiConfigV3,
        ):
            raise ValueError("synthetic alternate V1 is not a real-profile cutover format")
        if isinstance(config, SapB1ConfigV1):
            checked.append(
                SapB1ConfigV1.model_validate(config.model_dump(mode="python"), strict=True)
            )
        elif isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3)):
            checked.append(
                EXPANDED_CONFIG_ADAPTER.validate_python(
                    config.model_dump(mode="python"), strict=True
                )
            )
        elif isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2)):
            checked.append(
                REAL_CONFIG_ADAPTER.validate_python(config.model_dump(mode="python"), strict=True)
            )
        else:
            raise ValueError("synthetic alternate V1 is not a real-profile cutover format")
    if (
        len({isinstance(c, SapB1ConfigV1) for c in checked}) != 1
        or len({_digest(c) for c in checked}) != 1
        or len({c.resource for c in checked}) != len(checked)
    ):
        raise ValueError("cutover cannot mix installation profiles, schemas, or resources")
    return tuple(checked)


@dataclass(frozen=True)
class SapB1CutoverAssessmentV2:
    predecessor: AcquisitionInstallationV1
    successor: AcquisitionInstallationV1
    configs: tuple[TargetConfig, ...]
    resources: tuple[AcquisitionResourceV1, ...]
    operator_event_id: int
    resource_state_digest: str
    scope_equivalence_ref: str
    approval_ref: str
    target_extract_ref: str
    target_cutoff_ref: str
    approved_loss_paths: tuple[tuple[str, tuple[str, ...]], ...]
    corpus_membership: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    audit_digest: str = ""


def _audit_digest(value: SapB1CutoverAssessmentV2) -> str:
    payload = {
        "schema_version": "sap-b1-cutover-assessment-v2",
        "predecessor": value.predecessor.model_dump(mode="json"),
        "successor": value.successor.model_dump(mode="json"),
        "configs": [c.model_dump(mode="json") for c in value.configs],
        "resources": [r.model_dump(mode="json") for r in value.resources],
        "operator_event_id": value.operator_event_id,
        "resource_state_digest": value.resource_state_digest,
        "scope_equivalence_ref": value.scope_equivalence_ref,
        "approval_ref": value.approval_ref,
        "target_extract_ref": value.target_extract_ref,
        "target_cutoff_ref": value.target_cutoff_ref,
        "approved_loss_paths": value.approved_loss_paths,
        "corpus_membership": value.corpus_membership,
    }
    return hashlib.sha256(sap_b1_canonical_json(payload).encode()).hexdigest()


def _terminal_output(
    connect: ConnectionFactory, tenant: str, output: NormalizationOutputV1
) -> None:
    digest = hashlib.sha256(output.payload).hexdigest()
    with connect() as connection:
        if output.kind.value == "control":
            row = connection.execute(
                "SELECT 1 FROM ingestion.pipeline_delivery_receipts WHERE stage='control' "
                "AND stream_name=%s AND payload_digest=%s AND outcome='CONTROL_COMPLETE' LIMIT 1",
                (output.stream_name, digest),
            ).fetchone()
            if row is None:
                raise AcquisitionStateConflict(
                    "cutover requires completed retained control delivery"
                )
            return
        rows = connection.execute(
            "SELECT DISTINCT grounding_work_id FROM ingestion.normalized_delivery_receipts "
            "WHERE tenant_id=%s AND stream_name=%s AND normalized_wire_digest=%s AND outcome<>'QUARANTINED'",
            (tenant, output.stream_name, digest),
        ).fetchall()
        for (work,) in rows:
            if work is not None:
                state = connection.execute(
                    "SELECT work.current_state,ready.current_decision "
                    "FROM ingestion.grounding_readiness_work work "
                    "LEFT JOIN evidence.route_readiness ready ON ready.tenant_id=work.tenant_id "
                    "AND ready.route_event_id=work.route_event_id "
                    "WHERE work.tenant_id=%s AND work.grounding_work_id=%s",
                    (tenant, work),
                ).fetchone()
                if state != ("READY_FOR_THINK", "READY_FOR_THINK"):
                    raise AcquisitionStateConflict("cutover requires completed retained grounding")
        if rows:
            return
        # A terminal denial is drained, not affirmative business publication.
        denied = connection.execute(
            "SELECT 1 FROM ingestion.normalized_delivery_receipts "
            "WHERE tenant_id=%s AND stream_name=%s AND normalized_wire_digest=%s AND outcome='QUARANTINED' "
            "UNION ALL SELECT 1 FROM ingestion.pipeline_delivery_receipts "
            "WHERE stage='normalized' AND stream_name=%s AND payload_digest=%s AND outcome='QUARANTINED' LIMIT 1",
            (tenant, output.stream_name, digest, output.stream_name, digest),
        ).fetchone()
        if denied is None:
            raise AcquisitionStateConflict("cutover requires completed retained canonical delivery")


def assess_sap_b1_cutover_v2(
    connect: ConnectionFactory,
    predecessor_executors: tuple[SapB1CloudExecutorV1, ...],
    successor: AcquisitionInstallationV1,
    proposed_configs: tuple[TargetConfig, ...],
    proposed_records_by_resource: dict[str, tuple[dict[str, Any], ...]],
    approved_loss_paths_by_resource: dict[str, tuple[str, ...]],
    *,
    scope_equivalence_ref: str,
    approval_ref: str,
    target_extract_ref: str,
    target_cutoff_ref: str,
    now: datetime,
) -> SapB1CutoverAssessmentV2:
    """Audit retained current-generation history while paused; no partial approval.

    This lab profile refuses >256 captures/16MiB or >512 declared members/resource.
    A paused pending pipeline must be explicitly resumed/drained/paused before retry.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("cutover clock must be aware")
    refs = tuple(
        _reference(r)
        for r in (scope_equivalence_ref, approval_ref, target_extract_ref, target_cutoff_ref)
    )
    if type(predecessor_executors) is not tuple or not 1 <= len(predecessor_executors) <= len(
        RESOURCE_CATALOG
    ):
        raise ValueError("cutover requires exact predecessor executors")
    current_configs = _configs(tuple(e.config for e in predecessor_executors))
    predecessor_executors = tuple(
        replace(e, config=c) for e, c in zip(predecessor_executors, current_configs, strict=True)
    )
    targets = _configs(proposed_configs)
    if any(
        isinstance(c, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
        for c in (*current_configs, *targets)
    ) and any(isinstance(c, SapB1ConfigV1) for c in (*current_configs, *targets)):
        raise SapB1Failure("expanded_service_layer_semantics_unsupported")
    predecessor = predecessor_executors[0].installation
    successor = AcquisitionInstallationV1.model_validate(
        successor.model_dump(mode="python"), strict=True
    )
    if (
        any(
            e.installation != predecessor
            or e.authority_digest != predecessor.authority_digest
            or e.config.credential_ref != predecessor.credential_reference
            for e in predecessor_executors
        )
        or predecessor.source_type != "sap_b1"
        or successor.model_dump(
            exclude={
                "installation_generation",
                "authority_digest",
                "credential_reference",
                "enabled",
            }
        )
        != predecessor.model_dump(
            exclude={
                "installation_generation",
                "authority_digest",
                "credential_reference",
                "enabled",
            }
        )
        or successor.installation_generation <= predecessor.installation_generation
        or successor.enabled is not False
        or successor.authority_digest != _digest(targets[0])
        or successor.credential_reference != targets[0].credential_ref
        or current_configs[0].company_db != targets[0].company_db
        or {c.resource for c in current_configs} != {c.resource for c in targets}
    ):
        raise AcquisitionStateConflict(
            "cutover installation, company, or resource approval differs"
        )
    if isinstance(current_configs[0], SapB1ConfigV1) and isinstance(targets[0], SapB1ConfigV1):
        raise ValueError("real-profile cutover requires a native V2 predecessor or successor")
    if not isinstance(targets[0], SapB1ConfigV1) and (
        refs[2] != targets[0].stable_extract_id or refs[3] != targets[0].cutoff_ref
    ):
        raise ValueError("target extract and cutoff must match approved V2 declarations")
    current_native = not isinstance(current_configs[0], SapB1ConfigV1)
    target_native = not isinstance(targets[0], SapB1ConfigV1)
    if (
        not isinstance(current_configs[0], SapB1ConfigV1)
        and not isinstance(targets[0], SapB1ConfigV1)
        and current_configs[0].profile_version != targets[0].profile_version
        and not (
            isinstance(current_configs[0], (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
            and current_configs[0].profile_version == REAL_PROFILE_V2
            and isinstance(targets[0], (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
        )
    ):
        raise ValueError(
            "cutover across different native projection versions requires reviewed migration"
        )
    native = targets[0] if target_native else current_configs[0]
    profile_version = getattr(native, "profile_version", REAL_PROFILE_V2)
    if current_native != target_native and profile_version == WORKFLOWS_PROFILE_V1:
        raise ValueError("workflow profile cross-format equivalence has not been qualified")
    if current_native != target_native and any(c.resource == "IncomingPayments" for c in targets):
        raise ValueError("payments cross-format allocation identity has not been qualified")
    names = {c.resource for c in targets}
    if (
        type(proposed_records_by_resource) is not dict
        or type(approved_loss_paths_by_resource) is not dict
        or set(proposed_records_by_resource) != names
        or set(approved_loss_paths_by_resource) != names
    ):
        raise ValueError("cutover declarations must cover every exact resource")
    projected: dict[str, tuple[dict[str, Any], ...]] = {}
    membership = []
    total = 0
    for config in targets:
        rows = proposed_records_by_resource[config.resource]
        if type(rows) is not tuple or len(rows) > 512:
            raise ValueError("declared cutover corpus exceeds profile bound")
        checked = []
        for row in rows:
            content = sap_b1_canonical_json(row)
            total += len(content.encode())
            record_limit = (
                config.bounds.max_response_bytes
                if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
                else 65536
            )
            if len(content.encode()) > record_limit or total > MAX_BYTES:
                raise ValueError("declared cutover corpus exceeds byte bound")
            checked.append(
                json.loads(content, parse_float=Decimal)
                if isinstance(config, SapB1ConfigV1)
                else decode_projected_record_v3(config.resource, content)
                if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
                else decode_projected_record_v2(
                    config.resource, content, profile_version=config.profile_version
                )
            )
        projected[config.resource] = (
            tuple(
                service_layer_projection_v2(config.resource, r, profile_version=profile_version)
                for r in checked
            )
            if isinstance(config, SapB1ConfigV1)
            and not any(
                isinstance(c, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3)) for c in current_configs
            )
            else tuple(checked)
        )
        membership.append(
            (
                config.resource,
                tuple(
                    sorted(
                        (
                            (
                                native_record_key_v3(config.resource, r)
                                if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
                                else str(
                                    r[native_record_key_v2(config.resource, config.profile_version)]
                                )
                                if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
                                else resource_record_key(config.resource, r)
                            ),
                            hashlib.sha256(sap_b1_canonical_json(r).encode()).hexdigest(),
                        )
                        for r in checked
                    )
                ),
            )
        )
    state = PostgresAcquisitionState(connect)
    predecessor_executors = tuple(replace(e, state=state) for e in predecessor_executors)
    by_name = {e.config.resource: e for e in predecessor_executors}
    with guard_acquisition_effects_v1(connect, predecessor, exclusive=True):
        token = state.paused_installation_state_v1(predecessor)
        resources = state.registered_resources(predecessor)
        if not resources or len(resources) > 3 * len(RESOURCE_CATALOG):
            raise AcquisitionStateConflict("cutover requires all bounded native resource aliases")
        selected: dict[tuple[str, str], SapB1CloudExecutorV1] = {}
        for resource in resources:
            matches = [
                name
                for name in names
                if (resource.resource_id == name and resource.lane == AcquisitionLaneV1.LIVE)
                or resource.resource_id == name + ":" + resource.lane.value
            ]
            if len(matches) != 1:
                raise AcquisitionStateConflict("cutover has an unapproved native alias")
            selected[(resource.resource_id, resource.lane.value)] = by_name[matches[0]]
        if {e.config.resource for e in selected.values()} != names:
            raise AcquisitionStateConflict("cutover resource grant missing")
        key = (
            predecessor.tenant_id,
            predecessor.source_instance_id,
            predecessor.connector_installation_id,
            predecessor.installation_generation,
        )
        with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT cycle_complete,provider_attempts_for_cursor,lease_owner_id,lease_token_digest,lease_expires_at FROM connector_runtime.ingestion_resources WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s AND installation_generation=%s",
                key,
            )
            if any(
                not r["cycle_complete"]
                or r["provider_attempts_for_cursor"] != 0
                or any(
                    r[f] is not None
                    for f in ("lease_owner_id", "lease_token_digest", "lease_expires_at")
                )
                for r in cursor.fetchall()
            ):
                raise AcquisitionStateConflict("cutover requires complete quiescent native cursors")
            cursor.execute(
                "SELECT capture_id,status FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s AND installation_generation=%s ORDER BY resource_id,lane,cursor_version_before,capture_id LIMIT 257",
                key,
            )
            history = cursor.fetchall()
        if len(history) > MAX_CAPTURES:
            raise AcquisitionStateConflict(
                "cutover retained history exceeds declared lab audit bound"
            )
        if not history or any(r["status"] != "complete" for r in history):
            raise AcquisitionStateConflict("cutover requires completed retained raw custody")
        normalizer = SapB1RawNormalizerV1(
            {(str(predecessor.tenant_id), str(predecessor.source_instance_id)): current_configs}
        )
        cached: dict[str, tuple[RawCaptureCommandV3, SapB1PageV1]] = {}
        previous: dict[tuple[str, str], AcquisitionCaptureAttemptV1] = {}
        size = 0
        for row in history:
            attempt = state.capture_attempt(predecessor, row["capture_id"])
            alias = (attempt.resource_id, attempt.lane.value)
            executor = selected[alias]
            resource = next(r for r in resources if (r.resource_id, r.lane.value) == alias)
            prior = previous.get(alias)
            before = (
                ""
                if prior is not None
                and prior.cycle_complete
                and prior.cursor_version_before + 1 == attempt.cursor_version_before
                else attempt.cursor_before or ""
            )
            command, page = read_sap_b1_retained_capture_v1(
                executor, resource, attempt, expected_cursor_before=before
            )
            previous[alias] = attempt
            cached[attempt.capture_id] = (command, page)
            size += len(page.raw_response)
            if size > MAX_BYTES:
                raise AcquisitionStateConflict(
                    "cutover retained bytes exceed declared lab audit bound"
                )
            receipt = attempt.receipt
            assert isinstance(receipt, RawCustodyReceiptV3)
            wire = raw_broker_message_for_capture_v3(command, receipt.object_receipt)
            if hashlib.sha256(wire).hexdigest() != receipt.raw_message_digest:
                raise AcquisitionStateConflict("cutover retained raw delivery binding differs")
            delivery = RawDeliveryV1(
                stream_name=command.stream_name,
                partition=receipt.broker_receipt.partition,
                offset=receipt.broker_receipt.offset,
                message=wire,
            )
            for output in normalizer(
                deserialize_raw_capture_message(wire), page.raw_response, delivery
            ):
                _terminal_output(connect, str(predecessor.tenant_id), output)
        for resource in resources:
            executor = selected[(resource.resource_id, resource.lane.value)]
            cycle = state.completed_cycle_attempts(predecessor, resource)
            if not 1 <= len(cycle) <= 64:
                raise AcquisitionStateConflict("cutover latest cycle exceeds native bound")
            commands = [cached[a.capture_id][0] for a in cycle]
            if any(b.captured_at < a.captured_at for a, b in pairwise(commands)):
                raise AcquisitionStateConflict("cutover observation time regressed")
            current_rows = tuple(
                record for a in cycle for record in cached[a.capture_id][1].records
            )
            target = next(c for c in targets if c.resource == executor.config.resource)
            if isinstance(
                executor.config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2)
            ) and isinstance(target, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3)):
                require_v2_to_v3_projection_upgrade(
                    executor.config.resource,
                    current_rows,
                    projected[executor.config.resource],
                    approved_loss_paths=approved_loss_paths_by_resource[executor.config.resource],
                )
                continue
            if isinstance(executor.config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3)) or any(
                isinstance(c, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3)) for c in targets
            ):
                require_projection_compatibility_v3(
                    executor.config.resource,
                    current_rows,
                    projected[executor.config.resource],
                    current_format="service_layer"
                    if isinstance(executor.config, SapB1ConfigV1)
                    else "native",
                    approved_loss_paths=approved_loss_paths_by_resource[executor.config.resource],
                )
                continue
            require_projection_compatibility_v2(
                executor.config.resource,
                current_rows,
                projected[executor.config.resource],
                current_format="service_layer"
                if isinstance(executor.config, SapB1ConfigV1)
                else "native",
                approved_loss_paths=approved_loss_paths_by_resource[executor.config.resource],
                profile_version=profile_version,
            )
        if state.paused_installation_state_v1(predecessor) != token:
            raise AcquisitionStateConflict("cutover native state changed during assessment")
    assessment = SapB1CutoverAssessmentV2(
        predecessor=predecessor,
        successor=successor,
        configs=targets,
        resources=resources,
        operator_event_id=token[0],
        resource_state_digest=token[1],
        scope_equivalence_ref=refs[0],
        approval_ref=refs[1],
        target_extract_ref=refs[2],
        target_cutoff_ref=refs[3],
        approved_loss_paths=tuple(sorted(approved_loss_paths_by_resource.items())),
        corpus_membership=tuple(sorted(membership)),
    )
    return replace(assessment, audit_digest=_audit_digest(assessment))


def activate_sap_b1_cutover_v2(
    connect: ConnectionFactory,
    assessment: SapB1CutoverAssessmentV2,
    *,
    operator_id: str,
    now: datetime,
) -> AcquisitionInstallationV1:
    """CAS once, stage every grant disabled, then audit enable/resume; retain history."""
    if not isinstance(operator_id, str):
        raise TypeError("operator must be a string")
    if not operator_id.strip():
        raise ValueError("operator cannot be blank")
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("cutover clock must be aware")
    if (
        type(assessment) is not SapB1CutoverAssessmentV2
        or _audit_digest(assessment) != assessment.audit_digest
    ):
        raise ValueError("cutover assessment digest differs")
    _configs(assessment.configs)
    # Existing owners share one backend/transaction; inner transactions are savepoints.
    # No outer advisory guard: the registrar owns its exclusive lock before row CAS.
    with connect() as connection, connection.transaction():
        state = PostgresAcquisitionState(lambda: nullcontext(connection))
        successor = assessment.successor
        state.register_installation(
            successor,
            now=now,
            expected_paused_predecessor=assessment.predecessor,
            expected_operator_event_id=assessment.operator_event_id,
            expected_resource_state_digest=assessment.resource_state_digest,
        )
        for resource in assessment.resources:
            state.register_resource(
                resource.model_copy(
                    update={"installation_generation": successor.installation_generation}
                ),
                now=now,
            )
        reason = "sap-cutover:" + assessment.audit_digest + ":" + assessment.approval_ref
        state.set_paused(successor, paused=True, operator_id=operator_id, reason=reason, now=now)
        enabled = successor.model_copy(update={"enabled": True})
        state.register_installation(enabled, now=now)
        state.set_paused(enabled, paused=False, operator_id=operator_id, reason=reason, now=now)
        return enabled
