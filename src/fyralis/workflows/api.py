from typing import Protocol

from fyralis.foundation import PrincipalContext, TenantId
from fyralis.retrieval import ReconciliationCoverageInput
from fyralis.workflows.types import (
    AssimilationBatch,
    AssimilationBatchTelemetry,
    AssimilationJob,
    AssimilationTelemetry,
    ReconciliationScope,
    ReconciliationTelemetry,
)


class AssimilationStatusReader(Protocol):
    def get_job(self, tenant_id: TenantId, event_id: str) -> AssimilationJob | None: ...

    def telemetry(self, tenant_id: TenantId) -> AssimilationTelemetry: ...


class AssimilationBatchStatusReader(Protocol):
    def get_batch(self, tenant_id: TenantId, batch_id: str) -> AssimilationBatch | None: ...

    def telemetry(self, tenant_id: TenantId) -> AssimilationBatchTelemetry: ...


class ReconciliationCoverageReader(Protocol):
    """Return access-filtered known semantic incompleteness for trusted answer release.

    The retained name reflects the original reconciliation-only contract; implementations may
    also fold visible assimilation state into the same frozen coverage inputs.
    """

    def get_scope(
        self, tenant_id: TenantId, scope_id: str, principal: PrincipalContext
    ) -> ReconciliationScope | None: ...

    def coverage(
        self, tenant_id: TenantId, principal: PrincipalContext
    ) -> tuple[ReconciliationCoverageInput, ...]: ...

    def telemetry(self, tenant_id: TenantId) -> ReconciliationTelemetry: ...
