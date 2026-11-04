import uuid
from datetime import timedelta

from fyralis.evidence import DocumentOutbox, DocumentRouteEvent
from fyralis.foundation import Clock, SystemClock, TenantId


class DocumentRouteCoordinator:
    """Atomically releases aggregate document changes into bounded assimilation work."""

    def __init__(
        self,
        outbox: DocumentOutbox,
        *,
        clock: Clock | None = None,
        lease_duration: timedelta = timedelta(minutes=5),
    ) -> None:
        if lease_duration <= timedelta(0):
            raise ValueError("document route lease duration must be positive")
        self._outbox = outbox
        self._clock = clock or SystemClock()
        self._lease_duration = lease_duration

    def run_once(
        self,
        tenant_id: TenantId,
        worker_id: str,
        *,
        limit: int = 10,
        event_ids: tuple[str, ...] | None = None,
    ) -> tuple[DocumentRouteEvent, ...]:
        if not worker_id.strip():
            raise ValueError("document route worker ID cannot be blank")
        if not 1 <= limit <= 100:
            raise ValueError("document route work limit must be between 1 and 100")
        claim_owner = f"{worker_id}:{uuid.uuid4().hex}"
        selection = {} if event_ids is None else {"event_ids": event_ids}
        events = self._outbox.claim_document_outbox(
            tenant_id,
            claim_owner,
            limit,
            self._clock.now() + self._lease_duration,
            **selection,
        )
        for event in events:
            self._outbox.acknowledge_document_outbox(
                tenant_id,
                event.event_id,
                claim_owner,
            )
        return events
