import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence import (
    AppendDisposition,
    AppendResult,
    EvidenceCommandConflict,
    EvidenceLedger,
    EvidencePayloadConflict,
    RouteReadinessPolicy,
    SemanticRoute,
    SourceDescriptor,
    route_event_id,
    stable_payload_digest,
)
from fyralis.ingestion.api import RejectedNormalizedEnvelopeV1
from fyralis.ingestion.bounded_sources import adapt_bounded_source_snapshot_v1
from fyralis.ingestion.commands import derive_evidence_append_command_v1
from fyralis.ingestion.erp_synthetic import (
    TrustedErpSyntheticAuthorityV1,
    adapt_erp_synthetic_snapshot_v1,
)
from fyralis.ingestion.github import adapt_github_snapshot_v1
from fyralis.ingestion.grafana import (
    adapt_grafana_snapshot_v1,
    reconcile_grafana_managed_revision_v2,
)
from fyralis.ingestion.hr_revision import reconcile_hr_managed_revision_v2
from fyralis.ingestion.jira import adapt_jira_snapshot_v1
from fyralis.ingestion.native_chat import (
    adapt_native_chat_snapshot_v1,
    reconcile_telegram_managed_revision_v2,
)
from fyralis.ingestion.outcomes import (
    EvidenceStoredPendingGroundingV1,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    NoRouteCompleteV1,
    QuarantinedIngestionDeliveryV1,
)
from fyralis.ingestion.sap_b1 import (
    SAP_GROUNDING_POLICY,
    SapB1SnapshotAdapterV1,
    TrustedSapB1AuthorityV1,
)
from fyralis.ingestion.slack import adapt_slack_snapshot_v1
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    TrustedBoundedSourceAuthorityV1,
    TrustedGitHubAuthorityV1,
    TrustedGrafanaAuthorityV1,
    TrustedJiraAuthorityV1,
    TrustedNativeChatAuthorityV1,
    TrustedSlackAuthorityV1,
)
from fyralis.ingestion.wire import deserialize_normalized_envelope, normalized_wire_digest

ConnectionFactory = Callable[[], Connection[Any]]
_GROUNDING_POLICIES = {
    "sap_b1": SAP_GROUNDING_POLICY,
    "aws": "aws-resource-v1",
    "jira": "jira-project-v1",
    "github": "github-repository-v1",
    "slack": "slack-channel-v1",
    "miro": "miro-board-v1",
    "figma": "figma-file-v1",
    "grafana": "grafana-occurrence-v1",
}
type TrustedCoordinatorAuthorityV1 = (
    TrustedJiraAuthorityV1
    | TrustedGitHubAuthorityV1
    | TrustedSlackAuthorityV1
    | TrustedGrafanaAuthorityV1
    | TrustedBoundedSourceAuthorityV1
    | TrustedNativeChatAuthorityV1
    | TrustedErpSyntheticAuthorityV1
    | TrustedSapB1AuthorityV1
)


class CoordinatorFaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class IngestionCoordinatorError(Exception):
    pass


class IngestionCoordinator:
    """Provider-free normalized delivery to durable Evidence custody handoff."""

    def __init__(
        self,
        connect: ConnectionFactory,
        ledger: EvidenceLedger,
        *,
        clock: Callable[[], datetime],
        source_authority_version: int = 1,
        source_grounding_policy_version: str | None = None,
        accepted_normalizer_version: str = "jira-normalizer-v1",
        fault_injector: CoordinatorFaultInjector | None = None,
        accepted_normalizer_versions: frozenset[str] | None = None,
        sap_b1_adapter: SapB1SnapshotAdapterV1 | None = None,
    ) -> None:
        if (
            source_authority_version < 1
            or (
                source_grounding_policy_version is not None
                and not source_grounding_policy_version.strip()
            )
            or not accepted_normalizer_version.strip()
        ):
            raise ValueError("coordinator policy versions must be explicit and valid")
        if accepted_normalizer_versions is not None and (
            type(accepted_normalizer_versions) is not frozenset
            or not accepted_normalizer_versions
            or any(not isinstance(v, str) or not v.strip() for v in accepted_normalizer_versions)
            or accepted_normalizer_version not in accepted_normalizer_versions
        ):
            raise ValueError("coordinator registered versions must be explicit and valid")
        self._accepted_normalizer_versions = accepted_normalizer_versions or frozenset(
            {accepted_normalizer_version}
        )
        self._connect = connect
        self._ledger = ledger
        self._clock = clock
        self._source_authority_version = source_authority_version
        self._source_grounding_policy_version = source_grounding_policy_version
        self._accepted_normalizer_version = accepted_normalizer_version
        self._fault_injector = fault_injector
        self._sap_b1_adapter = sap_b1_adapter

    def coordinate_jira_v1(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedJiraAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        return self._coordinate_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
            source_type="jira",
        )

    def coordinate_github_v1(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedGitHubAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        return self._coordinate_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
            source_type="github",
        )

    def coordinate_slack_v1(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedSlackAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        return self._coordinate_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
            source_type="slack",
        )

    def coordinate_grafana_v1(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedGrafanaAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        return self._coordinate_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
            source_type="grafana",
        )

    def coordinate_bounded_source_v1(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedBoundedSourceAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        source_type = authority.installation.source_type
        if source_type not in {"ashby", "aws", "figma", "hibob", "miro"}:
            raise ValueError("unsupported bounded source coordinator authority")
        return self._coordinate_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
            source_type=cast(Any, source_type),
        )

    def coordinate_native_chat_v1(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedNativeChatAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        source_type = authority.installation.source_type
        if source_type not in {"telegram", "discord", "signal"}:
            raise ValueError("unsupported native chat coordinator authority")
        return self._coordinate_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
            source_type=cast(Any, source_type),
        )

    def coordinate_sap_b1_v1(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedSapB1AuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        return self._coordinate_v1(
            delivery, authority=authority, active_descriptor=active_descriptor, source_type="sap_b1"
        )

    def coordinate_erp_synthetic_v1(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedErpSyntheticAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        return self._coordinate_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
            source_type="erp_synthetic",
        )

    def _coordinate_v1(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedCoordinatorAuthorityV1,
        active_descriptor: SourceDescriptor,
        source_type: Literal[
            "erp_synthetic",
            "sap_b1",
            "jira",
            "github",
            "slack",
            "grafana",
            "ashby",
            "aws",
            "figma",
            "hibob",
            "miro",
            "telegram",
            "discord",
            "signal",
        ],
    ) -> IngestionDeliveryOutcomeV1:
        try:
            envelope = deserialize_normalized_envelope(delivery.envelope_bytes)
        except ValueError:
            return self._quarantine(
                delivery, authority=authority, reason="invalid_normalized_envelope"
            )
        producer_versions = envelope.producer_versions.model_dump(mode="json")
        raw_lineage = envelope.raw_lineage.model_dump(mode="json")
        if envelope.producer_versions.normalizer_version not in self._accepted_normalizer_versions:
            return self._quarantine(
                delivery,
                authority=authority,
                reason="normalizer_version_mismatch",
                envelope_version=envelope.schema_version,
                raw_lineage=raw_lineage,
                producer_versions=producer_versions,
            )
        if source_type == "sap_b1":
            if self._sap_b1_adapter is None:
                raise IngestionCoordinatorError("SAP snapshot adapter is not composed")
            adapted = self._sap_b1_adapter(
                envelope,
                authority=cast(TrustedSapB1AuthorityV1, authority),
                active_descriptor=active_descriptor,
            )
        elif source_type == "erp_synthetic":
            adapted = adapt_erp_synthetic_snapshot_v1(
                envelope,
                authority=cast(TrustedErpSyntheticAuthorityV1, authority),
                active_descriptor=active_descriptor,
            )
        elif source_type == "jira":
            adapted = adapt_jira_snapshot_v1(
                envelope,
                authority=cast(TrustedJiraAuthorityV1, authority),
                active_descriptor=active_descriptor,
            )
        elif source_type == "github":
            adapted = adapt_github_snapshot_v1(
                envelope,
                authority=cast(TrustedGitHubAuthorityV1, authority),
                active_descriptor=active_descriptor,
            )
        elif source_type == "slack":
            adapted = adapt_slack_snapshot_v1(
                envelope,
                authority=cast(TrustedSlackAuthorityV1, authority),
                active_descriptor=active_descriptor,
            )
        elif source_type == "grafana":
            adapted = adapt_grafana_snapshot_v1(
                envelope,
                authority=cast(TrustedGrafanaAuthorityV1, authority),
                active_descriptor=active_descriptor,
            )
        elif source_type in {"telegram", "discord", "signal"}:
            adapted = adapt_native_chat_snapshot_v1(
                envelope,
                authority=cast(TrustedNativeChatAuthorityV1, authority),
                active_descriptor=active_descriptor,
            )
        else:
            adapted = adapt_bounded_source_snapshot_v1(
                envelope,
                authority=cast(TrustedBoundedSourceAuthorityV1, authority),
                active_descriptor=active_descriptor,
            )
        if isinstance(adapted, RejectedNormalizedEnvelopeV1):
            return self._quarantine(
                delivery,
                authority=authority,
                reason=f"adapter_rejected:{adapted.reason.value}",
                envelope_version=envelope.schema_version,
                raw_lineage=raw_lineage,
                producer_versions=producer_versions,
            )
        if not isinstance(adapted, AdaptedEvidenceCommandV1):
            raise IngestionCoordinatorError("adapter returned an unsupported result")
        if (
            source_type == "grafana"
            and producer_versions.get("normalizer_version") == "grafana-normalizer-v2"
        ):
            adapted = reconcile_grafana_managed_revision_v2(self._connect, adapted)
        if (
            source_type == "telegram"
            and producer_versions.get("normalizer_version") == "telegram-native-v2"
        ):
            adapted = reconcile_telegram_managed_revision_v2(self._connect, adapted)
        if (
            source_type in {"ashby", "hibob"}
            and producer_versions.get("normalizer_version") == f"{source_type}-envelope-v2"
        ):
            adapted = reconcile_hr_managed_revision_v2(
                self._connect, adapted, observed_at=envelope.normalized_at
            )
        command = derive_evidence_append_command_v1(authority.installation, adapted.candidate)
        if (
            str(command.command_id) != adapted.command_id
            or command.command_basis_digest != adapted.command_basis_digest
            or stable_payload_digest(adapted.candidate) != adapted.candidate_digest
        ):
            raise IngestionCoordinatorError("adapter handoff does not match trusted derivation")
        try:
            result = self._ledger.append(
                adapted.candidate,
                adapted.command_id,
                route_readiness_policy=RouteReadinessPolicy.SOURCE_INGESTION_V1,
            )
        except (EvidenceCommandConflict, EvidencePayloadConflict):
            return self._quarantine(
                delivery,
                authority=authority,
                reason="evidence_payload_conflict",
                envelope_version=envelope.schema_version,
                raw_lineage=raw_lineage,
                producer_versions=producer_versions,
                candidate_digest=adapted.candidate_digest,
            )
        if result.disposition == AppendDisposition.DUPLICATE:
            return self._quarantine(
                delivery,
                authority=authority,
                reason="evidence_command_identity_conflict",
                envelope_version=envelope.schema_version,
                raw_lineage=raw_lineage,
                producer_versions=producer_versions,
                candidate_digest=adapted.candidate_digest,
            )
        self._hit("after_evidence_append")
        try:
            return self._complete_handoff(
                delivery=delivery,
                envelope_version=envelope.schema_version,
                raw_lineage=raw_lineage,
                producer_versions=producer_versions,
                authority=authority,
                adapted=adapted,
                command_basis=command.basis.model_dump(mode="json"),
                result=result,
            )
        except IngestionCoordinatorError:
            return self._quarantine(
                delivery,
                authority=authority,
                reason="command_or_handoff_conflict",
                envelope_version=envelope.schema_version,
                raw_lineage=raw_lineage,
                producer_versions=producer_versions,
                candidate_digest=adapted.candidate_digest,
            )

    def _complete_handoff(
        self,
        *,
        delivery: NormalizedDeliveryV1,
        envelope_version: int,
        raw_lineage: dict[str, object],
        producer_versions: dict[str, object],
        authority: TrustedCoordinatorAuthorityV1,
        adapted: AdaptedEvidenceCommandV1,
        command_basis: dict[str, object],
        result: AppendResult,
    ) -> IngestionDeliveryOutcomeV1:
        # Derive the default from the trusted source, never from the normalizer's name
        # or the first source supported by this shared coordinator. Unsupported policies
        # remain explicit and fail closed in grounding, while retaining canonical custody.
        policy = self._grounding_policy_for(
            authority.installation.source_type, producer_versions.get("normalizer_version")
        )
        tenant_id = str(authority.installation.tenant_id)
        evidence_id = str(result.evidence.evidence_id)
        wire_digest = normalized_wire_digest(delivery.envelope_bytes)
        route_id = (
            None
            if result.semantic_route == SemanticRoute.NONE
            else route_event_id(tenant_id, evidence_id, result.semantic_route.value)
        )
        if route_id is not None and result.disposition not in {
            AppendDisposition.INSERTED_INITIAL,
            AppendDisposition.INSERTED_HEAD_ADVANCE,
        }:
            raise IngestionCoordinatorError("routed handoff has inconsistent append outcome")
        if route_id is None and result.disposition not in {
            AppendDisposition.INSERTED_HISTORICAL,
            AppendDisposition.INSERTED_REVISION_GAP,
            AppendDisposition.INSERTED_REVISION_CONFLICT,
        }:
            raise IngestionCoordinatorError("unrouted handoff has inconsistent append outcome")
        now = self._clock()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"ingestion-command:{tenant_id}:{adapted.command_id}",),
            )
            command_values: dict[str, object] = {
                "tenant_id": tenant_id,
                "command_id": adapted.command_id,
                "command_basis": command_basis,
                "command_basis_digest": adapted.command_basis_digest,
                "candidate_digest": adapted.candidate_digest,
                "evidence_id": evidence_id,
                "append_disposition": result.disposition.value,
                "semantic_route": result.semantic_route.value,
                "route_event_id": route_id,
            }
            self._insert_or_compare_command(cursor, command_values, now)
            self._hit("after_command_receipt")
            work_id: str | None = None
            outcome: str
            if route_id is not None:
                self._verify_guarded_route(cursor, tenant_id, route_id, evidence_id)
                self._insert_or_compare_route_readiness(cursor, tenant_id, route_id, now)
                work_id = (
                    f"ground_{hashlib.sha256(f'{tenant_id}:{route_id}'.encode()).hexdigest()[:32]}"
                )
                arrival_access_assertion: dict[str, object] = {
                    "tenant_id": str(adapted.candidate.access.tenant_id),
                    "required_compartments": sorted(adapted.candidate.access.required_compartments),
                }
                if adapted.custody_fence_compartments:
                    arrival_access_assertion = {
                        "tenant_id": str(adapted.candidate.access.tenant_id),
                        "required_compartments": sorted(
                            adapted.candidate.access.required_compartments.difference(
                                adapted.custody_fence_compartments
                            )
                        ),
                        "grounding_entitlement_groups": sorted(adapted.custody_fence_compartments),
                        "custody_fence_compartments": sorted(adapted.custody_fence_compartments),
                    }
                work_values = {
                    "tenant_id": tenant_id,
                    "grounding_work_id": work_id,
                    "evidence_id": evidence_id,
                    "candidate_digest": adapted.candidate_digest,
                    "route_event_id": route_id,
                    "primary_object_claim": adapted.primary_object_claim.model_dump(mode="json"),
                    "captured_primary_reference": adapted.primary_object_claim.reference_value,
                    "arrival_access_assertion": arrival_access_assertion,
                    "source_grounding_policy_version": policy,
                    "source_instance_id": str(authority.installation.source_instance_id),
                    "connector_installation_id": authority.installation.connector_installation_id,
                    "source_descriptor_version": result.evidence.source_descriptor_version,
                    "installation_generation": authority.installation.installation_generation,
                    "source_authority_version": self._source_authority_version,
                    "current_state": "PENDING_GROUNDING",
                    "recovery_pointer": raw_lineage["raw_object_key"],
                    "updated_at": now,
                }
                self._insert_or_compare_work(cursor, work_values, now)
                outcome = "EVIDENCE_STORED_PENDING_GROUNDING"
                self._hit("after_readiness_work")
            else:
                outcome = "NO_ROUTE_COMPLETE"
            delivery_values = {
                "tenant_id": tenant_id,
                "cluster_id": delivery.cluster_id,
                "stream_name": delivery.stream_name,
                "partition_id": delivery.partition,
                "offset_id": delivery.offset,
                "normalized_envelope_version": envelope_version,
                "normalized_wire_digest": wire_digest,
                "raw_lineage": raw_lineage,
                "producer_versions": producer_versions,
                "command_id": adapted.command_id,
                "evidence_id": evidence_id,
                "candidate_digest": adapted.candidate_digest,
                "outcome": outcome,
                "append_disposition": result.disposition.value,
                "route_event_id": route_id,
                "grounding_work_id": work_id,
                "quarantine_reason": None,
                "validated_authority": {
                    **authority.installation.model_dump(mode="json", exclude={"active"}),
                    **(
                        {"authority_digest": authority.authority_digest}
                        if isinstance(
                            authority, (TrustedErpSyntheticAuthorityV1, TrustedSapB1AuthorityV1)
                        )
                        else {}
                    ),
                },
            }
            stored = self._insert_or_compare_delivery(cursor, delivery_values, now)
            self._hit("after_delivery_receipt")
        if outcome == "EVIDENCE_STORED_PENDING_GROUNDING":
            if route_id is None or work_id is None:
                raise IngestionCoordinatorError("routed handoff has inconsistent append outcome")
            return EvidenceStoredPendingGroundingV1(
                outcome="EVIDENCE_STORED_PENDING_GROUNDING",
                tenant_id=authority.installation.tenant_id,
                command_id=adapted.command_id,
                evidence_id=result.evidence.evidence_id,
                candidate_digest=adapted.candidate_digest,
                append_disposition=cast(
                    Literal["inserted_initial", "inserted_head_advance"],
                    result.disposition.value,
                ),
                semantic_route=cast(
                    Literal["assimilate", "reconcile"], result.semantic_route.value
                ),
                route_event_id=route_id,
                route_readiness_policy=RouteReadinessPolicy.SOURCE_INGESTION_V1.value,
                grounding_work_id=work_id,
                readiness_state="PENDING_GROUNDING",
                normalized_wire_digest=wire_digest,
                committed_at=stored["committed_at"],
            )
        return NoRouteCompleteV1(
            outcome="NO_ROUTE_COMPLETE",
            tenant_id=authority.installation.tenant_id,
            command_id=adapted.command_id,
            evidence_id=result.evidence.evidence_id,
            candidate_digest=adapted.candidate_digest,
            append_disposition=cast(
                Literal[
                    "inserted_historical",
                    "inserted_revision_gap",
                    "inserted_revision_conflict",
                ],
                result.disposition.value,
            ),
            normalized_wire_digest=wire_digest,
            committed_at=stored["committed_at"],
        )

    def _quarantine(
        self,
        delivery: NormalizedDeliveryV1,
        *,
        authority: TrustedCoordinatorAuthorityV1,
        reason: str,
        envelope_version: int | None = None,
        raw_lineage: dict[str, object] | None = None,
        producer_versions: dict[str, object] | None = None,
        candidate_digest: str | None = None,
    ) -> QuarantinedIngestionDeliveryV1:
        wire_digest = normalized_wire_digest(delivery.envelope_bytes)
        values = {
            "tenant_id": str(authority.installation.tenant_id),
            "cluster_id": delivery.cluster_id,
            "stream_name": delivery.stream_name,
            "partition_id": delivery.partition,
            "offset_id": delivery.offset,
            "normalized_envelope_version": envelope_version,
            "normalized_wire_digest": wire_digest,
            "raw_lineage": {} if raw_lineage is None else raw_lineage,
            "producer_versions": producer_versions,
            "command_id": None,
            "evidence_id": None,
            "candidate_digest": candidate_digest,
            "outcome": "QUARANTINED",
            "append_disposition": None,
            "route_event_id": None,
            "grounding_work_id": None,
            "quarantine_reason": reason,
            "validated_authority": None,
        }
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            stored = self._insert_or_compare_delivery(cursor, values, self._clock())
        return QuarantinedIngestionDeliveryV1(
            outcome="QUARANTINED",
            tenant_id=authority.installation.tenant_id,
            normalized_wire_digest=wire_digest,
            reason=reason,
            committed_at=stored["committed_at"],
        )

    def _insert_or_compare_command(
        self, cursor: Any, values: dict[str, object], now: datetime
    ) -> None:
        _insert_or_compare(
            cursor,
            table="ingestion.command_receipts",
            values=values,
            identity=("tenant_id", "command_id"),
            now=now,
        )

    def _grounding_policy_for(self, source_type: str, normalizer_version: object = None) -> str:
        configured = self._source_grounding_policy_version
        if configured is not None:
            return configured
        if source_type in {"ashby", "hibob"} and normalizer_version == f"{source_type}-envelope-v2":
            return "ashby-job-v1" if source_type == "ashby" else "hibob-profile-v1"
        if source_type == "discord" and normalizer_version == "discord-native-v2":
            return "discord-channel-v1"
        if source_type == "telegram" and normalizer_version == "telegram-native-v2":
            return "telegram-dialog-v2"
        return _GROUNDING_POLICIES.get(source_type, f"{source_type}-unconfigured-v1")

    def _insert_or_compare_work(
        self, cursor: Any, values: dict[str, object], now: datetime
    ) -> None:
        _insert_or_compare(
            cursor,
            table="ingestion.grounding_readiness_work",
            values=values,
            identity=("tenant_id", "grounding_work_id"),
            now=now,
            created_field="created_at",
            # Exact provider revisions keep one command/evidence identity across installation
            # rotations. A later authorized generation may therefore recapture the same command;
            # preserve the generation that created the grounding work instead of treating the
            # newer observation as a conflicting handoff.
            mutable_fields=(
                "current_state",
                "installation_generation",
                "recovery_pointer",
                "updated_at",
            ),
        )

    def _insert_or_compare_route_readiness(
        self, cursor: Any, tenant_id: str, route_id: str, now: datetime
    ) -> None:
        _insert_or_compare(
            cursor,
            table="evidence.route_readiness",
            values={
                "tenant_id": tenant_id,
                "route_event_id": route_id,
                "readiness_policy": RouteReadinessPolicy.SOURCE_INGESTION_V1.value,
                "current_decision": None,
            },
            identity=("tenant_id", "route_event_id"),
            now=now,
            created_field="created_at",
            extra_insert_values={"updated_at": now},
            mutable_fields=("current_decision", "updated_at"),
        )

    def _insert_or_compare_delivery(
        self, cursor: Any, values: dict[str, object], now: datetime
    ) -> dict[str, Any]:
        return _insert_or_compare(
            cursor,
            table="ingestion.normalized_delivery_receipts",
            values=values,
            identity=("cluster_id", "stream_name", "partition_id", "offset_id"),
            now=now,
            legacy_nullable_fields=("validated_authority",),
        )

    def _verify_guarded_route(
        self, cursor: Any, tenant_id: str, route_id: str, evidence_id: str
    ) -> None:
        cursor.execute(
            """
            SELECT evidence_id, route_readiness_policy
            FROM evidence.route_outbox
            WHERE tenant_id = %s AND event_id = %s
            """,
            (tenant_id, route_id),
        )
        row = cursor.fetchone()
        if (
            row is None
            or row["evidence_id"] != evidence_id
            or row["route_readiness_policy"] != RouteReadinessPolicy.SOURCE_INGESTION_V1.value
        ):
            raise IngestionCoordinatorError(
                "Evidence route is missing its ingestion readiness fence"
            )

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _insert_or_compare(
    cursor: Any,
    *,
    table: str,
    values: dict[str, object],
    identity: tuple[str, ...],
    now: datetime,
    created_field: str = "committed_at",
    extra_insert_values: dict[str, object] | None = None,
    mutable_fields: tuple[str, ...] = (),
    legacy_nullable_fields: tuple[str, ...] = (),
) -> dict[str, Any]:
    stored_values = {**values, created_field: now, **(extra_insert_values or {})}
    columns = tuple(stored_values)
    placeholders = ", ".join(["%s"] * len(columns))
    cursor.execute(
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON CONFLICT ({', '.join(identity)}) DO NOTHING",
        tuple(
            Jsonb(value) if isinstance(value, dict) else value for value in stored_values.values()
        ),
    )
    where = " AND ".join(f"{field} = %s" for field in identity)
    cursor.execute(
        f"SELECT * FROM {table} WHERE {where}",
        tuple(values[field] for field in identity),
    )
    stored = cast(dict[str, Any] | None, cursor.fetchone())
    if stored is None:
        raise IngestionCoordinatorError(f"{table} insert disappeared")
    immutable_values = {
        key: value
        for key, value in values.items()
        if key not in mutable_fields and not (key in legacy_nullable_fields and stored[key] is None)
    }
    comparable = {key: _json_value(stored[key]) for key in immutable_values}
    if comparable != {key: _json_value(value) for key, value in immutable_values.items()}:
        label = "delivery position" if table.endswith("normalized_delivery_receipts") else table
        raise IngestionCoordinatorError(f"{label} already contains a different outcome")
    return stored


def _json_value(value: object) -> object:
    if isinstance(value, dict):
        return json.loads(json.dumps(value, sort_keys=True, separators=(",", ":")))
    return value
