"""Native stale-authority failure evidence survives owned database cleanup."""

import hashlib
import json
from pathlib import Path

import psycopg
import pytest

from fyralis.app.erp_synthetic_ingestion_capability import erp_synthetic_evidence_registration_v1
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.connectors.erp_synthetic.normalization import normalize_erp_synthetic_raw_page_v1
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    RawDeliveryV1,
    deliver_raw_message_v1,
)
from scripts.migrate import apply_migrations
from tests.conftest import owned_postgres_database
from tests.support.erp_capacity import RecordedConsumer, canonical_failure_evidence
from tests.support.erp_synthetic import NOW, QueueConsumer, captured_inputs, register

SNAPSHOT = "5e28d58fcb2bfa6972055dd196e62ec4"
CANCEL = "9719c1bc711e6f881053d0825d1d5413"
ITEM = "synthetic_company_b/invoices/invoices-0002"


def test_native_stale_delivery_failure_receipt_survives_cleanup_and_never_masks_fault(
    request, tmp_path, monkeypatch
):
    target = tmp_path / "profile.json"
    failure_path = Path(str(target) + ".failure.json")
    monkeypatch.setenv("FYRALIS_ERP_PROFILE_PROOF_RECEIPT", str(target))
    # Use the existing OID/client-checked owner explicitly, so evidence is checked AFTER DROP.
    with owned_postgres_database(request) as database_url:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect():
            return psycopg.connect(database_url)

        current = register(connect, ("synthetic_company_b",))[0]
        objects, inputs = captured_inputs()
        selected = {entry["capture_id"]: delivery for entry, delivery in inputs}
        broker = InMemoryNormalizationBroker()
        raw_order = []
        for capture_id in (CANCEL, SNAPSHOT):
            delivery = selected[capture_id]
            raw_order.append(
                {
                    "capture_id": capture_id,
                    "partition": delivery.partition,
                    "offset": delivery.offset,
                }
            )
            deliver_raw_message_v1(
                delivery,
                objects=objects,
                broker=broker,
                offsets=QueueConsumer([]),
                normalizer=normalize_erp_synthetic_raw_page_v1,
            )
        # Intentional late-old-snapshot negative; this is not a repaired/ordered consumer.
        deliveries = [
            RawDeliveryV1(
                stream_name=message.stream_name,
                partition=0,
                offset=index,
                message=message.payload,
            )
            for index, message in enumerate(broker.messages)
        ]
        native = QueueConsumer(deliveries)
        canonical = RecordedConsumer(native)
        worker = EvidenceCoordinatorWorker(
            canonical,
            StaticEvidenceCapabilityRegistry(
                (
                    erp_synthetic_evidence_registration_v1(
                        connect, (current,), authority_connect=connect, clock=lambda: NOW
                    ),
                )
            ),
            PostgresPipelineDeliveryStore(connect, clock=lambda: NOW),
            "erp-stale-failure-evidence",
        )
        assert worker.process_one().outcome == "AUTHORITY_TRANSITION_COMPLETE"
        assert len(native.commits) == len(canonical.commits) == 1
        original_errors = []

        def reject_with_evidence():
            with canonical_failure_evidence(
                connect,
                canonical,
                profile="semantic",
                capture_id="0" * 32,  # Observer must identify the actual failed delivery.
                raw_partition=99,
                raw_offset=99,
                raw_delivery_order=raw_order,
            ):
                try:
                    worker.process_one()
                except ValueError as error:
                    original_errors.append(error)
                    raise

        with pytest.raises(ValueError, match="authority version is stale") as first:
            reject_with_evidence()
        assert first.value is original_errors[-1]
        assert len(native.commits) == len(canonical.commits) == 1
        saved = failure_path.read_bytes()
        failure = json.loads(saved)
        assert failure["current_item_lifecycle_head"][:2] == [3, "retracted"]
        assert failure["current_item_access_head"] is None
        assert failure["proposed_version"] == 1 and failure["exception_type"] == "ValueError"
        assert failure["item_identity_sha256"] == hashlib.sha256(ITEM.encode()).hexdigest()
        assert failure["raw_capture_id"] == SNAPSHOT
        assert failure["raw_partition"] == selected[SNAPSHOT].partition
        assert failure["raw_offset"] == selected[SNAPSHOT].offset
        assert failure["normalized_offset"] == 1 and failure["raw_delivery_order"] == raw_order
        for poison in (
            ITEM.encode(),
            b"FAB-INV-0002",
            b"total_minor_units",
            b"secret://",
            b"lease_token",
        ):
            assert poison not in saved
        # Existing immutable evidence and failed filesystem writes must not replace native error.
        native.deliveries.append(deliveries[1])
        with pytest.raises(ValueError, match="authority version is stale") as collision:
            reject_with_evidence()
        assert collision.value is original_errors[-1] and failure_path.read_bytes() == saved
        missing_parent = tmp_path / "missing-parent" / "profile.json"
        monkeypatch.setenv("FYRALIS_ERP_PROFILE_PROOF_RECEIPT", str(missing_parent))
        native.deliveries.append(deliveries[1])
        with pytest.raises(ValueError, match="authority version is stale") as write_failure:
            reject_with_evidence()
        assert write_failure.value is original_errors[-1]
        assert not Path(str(missing_parent) + ".failure.json").exists()
        assert len(native.commits) == len(canonical.commits) == 1
    # The context has verified OID/no-client DROP and catalog absence; metadata is independent.
    assert failure_path.read_bytes() == saved
