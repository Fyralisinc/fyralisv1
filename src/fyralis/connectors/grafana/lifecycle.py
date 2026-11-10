from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, model_validator

from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .errors import GrafanaAcquisitionError
from .types import (
    GrafanaAlertOccurrenceV1,
    GrafanaAnnotationRevisionV1,
    GrafanaInstallationConfigV1,
    GrafanaOperationalResourceKindV1,
    GrafanaOperationalResourceRevisionV1,
    grafana_authority_digest_v1,
)

ConnectionFactory = Callable[[], Connection[Any]]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GrafanaLifecycleResourceKindV1(StrEnum):
    ALERT_OCCURRENCE = "alert_occurrence"
    ANNOTATION = "annotation"
    FOLDER = "folder"
    DASHBOARD = "dashboard"
    ALERT_RULE = "alert_rule"


LifecycleState = Literal["firing", "resolved", "active", "deleted"]
LifecycleBasis = Literal["verified_webhook", "custodied_poll", "exact_provider_event"]


class GrafanaLifecycleMutationV1(Contract):
    resource_kind: GrafanaLifecycleResourceKindV1
    resource_id: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    collection_version: Annotated[int, Field(ge=1)]
    lifecycle_state: LifecycleState
    basis: LifecycleBasis
    fact_digest: Sha256Hex
    parent_uid: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")] | None = None

    @model_validator(mode="after")
    def state_matches_resource(self) -> GrafanaLifecycleMutationV1:
        if self.resource_kind is GrafanaLifecycleResourceKindV1.ALERT_OCCURRENCE:
            valid = self.lifecycle_state in {"firing", "resolved"}
            valid = valid and self.basis == "verified_webhook" and self.parent_uid is not None
        else:
            valid = self.lifecycle_state in {"active", "deleted"}
            if self.lifecycle_state == "deleted":
                valid = valid and self.basis == "exact_provider_event"
            else:
                valid = valid and self.basis == "custodied_poll"
            if self.resource_kind is GrafanaLifecycleResourceKindV1.FOLDER:
                valid = valid and self.parent_uid is None
        if not valid:
            if self.lifecycle_state == "deleted" and self.basis != "exact_provider_event":
                raise ValueError("Grafana deletion requires an exact provider event")
            raise ValueError("Grafana resource and lifecycle state are inconsistent")
        return self


class GrafanaLifecycleStateV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: str
    installation_generation: Annotated[int, Field(ge=1)]
    resource_kind: GrafanaLifecycleResourceKindV1
    resource_id: str
    collection_version: Annotated[int, Field(ge=1)]
    lifecycle_state: LifecycleState
    transition_kind: Literal["advanced", "moved"]
    basis: LifecycleBasis
    fact_digest: Sha256Hex
    parent_uid: str | None
    revision_digest: Sha256Hex
    observed_at: datetime

    @model_validator(mode="after")
    def revision_is_exact(self) -> GrafanaLifecycleStateV1:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Grafana lifecycle clock must be timezone-aware")
        mutation = GrafanaLifecycleMutationV1(
            resource_kind=self.resource_kind,
            resource_id=self.resource_id,
            collection_version=self.collection_version,
            lifecycle_state=self.lifecycle_state,
            basis=self.basis,
            fact_digest=self.fact_digest,
            parent_uid=self.parent_uid,
        )
        expected = _digest(
            (
                str(self.tenant_id),
                str(self.source_instance_id),
                self.connector_installation_id,
                self.installation_generation,
                self.resource_kind.value,
                self.resource_id,
                mutation.model_dump(mode="json"),
            )
        )
        if self.revision_digest != expected:
            raise ValueError("Grafana lifecycle revision digest does not match")
        return self


class GrafanaLifecycleStateReceiptV1(Contract):
    current: GrafanaLifecycleStateV1
    disposition: Literal["advanced", "moved", "duplicate", "stale"]


class GrafanaLifecycleReconciliationPlanV1(Contract):
    mutations: tuple[GrafanaLifecycleMutationV1, ...]
    unconfirmed_missing: tuple[tuple[str, str], ...]


def grafana_acquisition_installation_v1(
    configuration: GrafanaInstallationConfigV1,
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        source_type="grafana",
        authority_digest=grafana_authority_digest_v1(configuration),
        credential_reference=(
            f"secret://environment/{configuration.credential_reference.variable_name}"
        ),
        enabled=configuration.enabled,
        max_concurrent_leases=2,
    )


def grafana_alert_lifecycle_mutation_v1(
    occurrence: GrafanaAlertOccurrenceV1,
) -> GrafanaLifecycleMutationV1:
    return GrafanaLifecycleMutationV1(
        resource_kind=GrafanaLifecycleResourceKindV1.ALERT_OCCURRENCE,
        resource_id=occurrence.occurrence_id,
        collection_version=occurrence.delivery_revision,
        lifecycle_state=occurrence.lifecycle.value,
        basis="verified_webhook",
        fact_digest=occurrence.semantic_revision_digest,
        parent_uid=occurrence.rule_uid,
    )


def grafana_annotation_lifecycle_mutation_v1(
    annotation: GrafanaAnnotationRevisionV1,
) -> GrafanaLifecycleMutationV1:
    return GrafanaLifecycleMutationV1(
        resource_kind=GrafanaLifecycleResourceKindV1.ANNOTATION,
        resource_id=annotation.annotation_id,
        collection_version=annotation.poll_revision,
        lifecycle_state="active",
        basis="custodied_poll",
        fact_digest=annotation.content_digest,
        parent_uid=annotation.dashboard_uid,
    )


def grafana_resource_lifecycle_mutation_v1(
    resource: GrafanaOperationalResourceRevisionV1,
) -> GrafanaLifecycleMutationV1:
    kind = {
        GrafanaOperationalResourceKindV1.FOLDER: GrafanaLifecycleResourceKindV1.FOLDER,
        GrafanaOperationalResourceKindV1.DASHBOARD: GrafanaLifecycleResourceKindV1.DASHBOARD,
        GrafanaOperationalResourceKindV1.ALERT_RULE: GrafanaLifecycleResourceKindV1.ALERT_RULE,
    }[resource.kind]
    return GrafanaLifecycleMutationV1(
        resource_kind=kind,
        resource_id=resource.uid,
        collection_version=resource.poll_revision,
        lifecycle_state="active",
        basis="custodied_poll",
        fact_digest=resource.content_digest,
        parent_uid=resource.folder_uid,
    )


def plan_grafana_lifecycle_reconciliation_v1(
    *,
    previous: tuple[GrafanaLifecycleMutationV1, ...],
    current: tuple[GrafanaLifecycleMutationV1, ...],
    inventory_complete: bool,
    confirmed_deletions: tuple[GrafanaLifecycleMutationV1, ...] = (),
) -> GrafanaLifecycleReconciliationPlanV1:
    """Plan current exact facts; missing inventory items remain inert without a deletion fact."""
    previous_by_id = _unique(previous)
    current_by_id = _unique(current)
    deletions = _unique(confirmed_deletions)
    if any(value.lifecycle_state != "deleted" for value in confirmed_deletions):
        raise ValueError("Grafana confirmed deletions must be exact deleted mutations")
    if current_by_id.keys() & deletions.keys():
        raise ValueError("Grafana resource cannot be current and exactly deleted")
    missing = (
        tuple(
            sorted(
                (kind.value, resource_id)
                for kind, resource_id in previous_by_id.keys() - current_by_id.keys()
                if (kind, resource_id) not in deletions
            )
        )
        if inventory_complete
        else ()
    )
    mutations = tuple(
        sorted(
            (*current, *confirmed_deletions),
            key=lambda item: (item.resource_kind.value, item.resource_id, item.collection_version),
        )
    )
    return GrafanaLifecycleReconciliationPlanV1(
        mutations=mutations,
        unconfirmed_missing=missing,
    )


class PostgresGrafanaLifecycleState:
    """Immutable Grafana lifecycle revisions plus one monotonic head per exact resource."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def register_configuration(
        self, configuration: GrafanaInstallationConfigV1, *, now: datetime
    ) -> None:
        configuration = GrafanaInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        PostgresAcquisitionState(self._connect).register_installation(
            grafana_acquisition_installation_v1(configuration), now=now
        )

    def apply(
        self,
        configuration: GrafanaInstallationConfigV1,
        mutation: GrafanaLifecycleMutationV1,
        *,
        observed_at: datetime,
    ) -> GrafanaLifecycleStateReceiptV1:
        configuration = GrafanaInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        mutation = GrafanaLifecycleMutationV1.model_validate(
            mutation.model_dump(mode="python"), strict=True
        )
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Grafana lifecycle clock must be timezone-aware")
        key = (
            str(configuration.tenant_id),
            str(configuration.source_instance_id),
            configuration.connector_installation_id,
            configuration.installation_generation,
            mutation.resource_kind.value,
            mutation.resource_id,
        )
        revision_digest = _digest((*key, mutation.model_dump(mode="json")))
        authority = grafana_acquisition_installation_v1(configuration)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            installation = cursor.execute(
                """
                SELECT installation_generation, source_type, authority_digest, enabled
                FROM connector_runtime.ingestion_installations
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                FOR UPDATE
                """,
                key[:3],
            ).fetchone()
            if installation is None or (
                int(installation["installation_generation"])
                != configuration.installation_generation
                or installation["source_type"] != "grafana"
                or installation["authority_digest"] != authority.authority_digest
                or installation["enabled"] is not True
            ):
                raise GrafanaAcquisitionError("Grafana lifecycle authority is not current")
            current = self._current_row(cursor, key, for_update=True)
            if current is not None:
                state = _state(current)
                if mutation.collection_version < state.collection_version:
                    return GrafanaLifecycleStateReceiptV1(current=state, disposition="stale")
                if mutation.collection_version == state.collection_version:
                    if state.revision_digest != revision_digest:
                        raise GrafanaAcquisitionError(
                            "Grafana same collection version has different lifecycle content"
                        )
                    return GrafanaLifecycleStateReceiptV1(current=state, disposition="duplicate")
                if state.lifecycle_state == "resolved" and mutation.lifecycle_state == "firing":
                    return GrafanaLifecycleStateReceiptV1(current=state, disposition="stale")
                if (
                    state.lifecycle_state == mutation.lifecycle_state
                    and state.fact_digest == mutation.fact_digest
                    and state.parent_uid == mutation.parent_uid
                ):
                    return GrafanaLifecycleStateReceiptV1(current=state, disposition="duplicate")
            transition: Literal["advanced", "moved"] = "advanced"
            if (
                current is not None
                and mutation.lifecycle_state == "active"
                and current["parent_uid"] != mutation.parent_uid
            ):
                transition = "moved"
            values = (
                *key,
                mutation.collection_version,
                mutation.lifecycle_state,
                transition,
                mutation.basis,
                mutation.fact_digest,
                mutation.parent_uid,
                revision_digest,
                observed_at,
            )
            cursor.execute(
                """
                INSERT INTO connector_runtime.grafana_lifecycle_revisions (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, resource_kind, resource_id, collection_version,
                    lifecycle_state, transition_kind, basis, fact_digest, parent_uid,
                    revision_digest, observed_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                values,
            )
            cursor.execute(
                """
                INSERT INTO connector_runtime.current_grafana_lifecycle (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, resource_kind, resource_id, collection_version,
                    revision_digest, updated_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, resource_kind, resource_id
                ) DO UPDATE SET collection_version=EXCLUDED.collection_version,
                    revision_digest=EXCLUDED.revision_digest, updated_at=EXCLUDED.updated_at
                """,
                (*key, mutation.collection_version, revision_digest, observed_at),
            )
        return GrafanaLifecycleStateReceiptV1(
            current=GrafanaLifecycleStateV1(
                tenant_id=configuration.tenant_id,
                source_instance_id=configuration.source_instance_id,
                connector_installation_id=configuration.connector_installation_id,
                installation_generation=configuration.installation_generation,
                **mutation.model_dump(mode="python"),
                transition_kind=transition,
                revision_digest=revision_digest,
                observed_at=observed_at,
            ),
            disposition=transition,
        )

    def current(
        self,
        configuration: GrafanaInstallationConfigV1,
        *,
        resource_kind: GrafanaLifecycleResourceKindV1,
        resource_id: str,
    ) -> GrafanaLifecycleStateV1:
        configuration = GrafanaInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        key = (
            str(configuration.tenant_id),
            str(configuration.source_instance_id),
            configuration.connector_installation_id,
            configuration.installation_generation,
            resource_kind.value,
            resource_id,
        )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            authority = grafana_acquisition_installation_v1(configuration)
            installation = cursor.execute(
                """
                SELECT installation_generation, source_type, authority_digest, enabled
                FROM connector_runtime.ingestion_installations
                WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                """,
                key[:3],
            ).fetchone()
            if installation is None or (
                int(installation["installation_generation"])
                != configuration.installation_generation
                or installation["source_type"] != "grafana"
                or installation["authority_digest"] != authority.authority_digest
                or installation["enabled"] is not True
            ):
                raise GrafanaAcquisitionError("Grafana lifecycle authority is not current")
            row = self._current_row(cursor, key, for_update=False)
        if row is None:
            raise GrafanaAcquisitionError("Grafana lifecycle head does not exist")
        return _state(row)

    @staticmethod
    def _current_row(cursor: Any, key: tuple[object, ...], *, for_update: bool) -> Any:
        query = """
            SELECT revision.* FROM connector_runtime.current_grafana_lifecycle AS head
            JOIN connector_runtime.grafana_lifecycle_revisions AS revision
              USING (tenant_id, source_instance_id, connector_installation_id,
                     installation_generation, resource_kind, resource_id,
                     collection_version, revision_digest)
            WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
              AND installation_generation=%s AND resource_kind=%s AND resource_id=%s
        """
        if for_update:
            query += " FOR UPDATE OF head"
        return cursor.execute(query, key).fetchone()


def _unique(
    values: tuple[GrafanaLifecycleMutationV1, ...],
) -> dict[tuple[GrafanaLifecycleResourceKindV1, str], GrafanaLifecycleMutationV1]:
    result: dict[tuple[GrafanaLifecycleResourceKindV1, str], GrafanaLifecycleMutationV1] = {}
    for value in values:
        key = (value.resource_kind, value.resource_id)
        if key in result:
            raise ValueError("Grafana lifecycle inventory contains a duplicate resource")
        result[key] = value
    return result


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _state(row: Any) -> GrafanaLifecycleStateV1:
    return GrafanaLifecycleStateV1(
        tenant_id=row["tenant_id"],
        source_instance_id=row["source_instance_id"],
        connector_installation_id=row["connector_installation_id"],
        installation_generation=row["installation_generation"],
        resource_kind=GrafanaLifecycleResourceKindV1(row["resource_kind"]),
        resource_id=row["resource_id"],
        collection_version=row["collection_version"],
        lifecycle_state=row["lifecycle_state"],
        transition_kind=row["transition_kind"],
        basis=row["basis"],
        fact_digest=row["fact_digest"],
        parent_uid=row["parent_uid"],
        revision_digest=row["revision_digest"],
        observed_at=row["observed_at"],
    )
