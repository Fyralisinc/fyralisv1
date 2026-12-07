"""Content-free observation of real SAP worker results and committed coordinates."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from fyralis.connectors.runtime.types import (
    DurableDeliveryReceiptV1,
    NormalizationDeliveryReceiptV1,
    RawCaptureMessageV3,
    deserialize_raw_capture_message,
)
from fyralis.ingestion.wire import deserialize_normalized_envelope


def _sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else str(value).encode()).hexdigest()


def _coordinates(delivery):
    return {
        "stream_name": delivery.stream_name,
        "partition": delivery.partition,
        "offset": delivery.offset,
        "message_digest": _sha(delivery.message),
    }


def _authority(value):
    return {
        "tenant_sha256": _sha(value.tenant_id),
        "source_instance_sha256": _sha(value.source_instance_id),
        "connector_installation_sha256": _sha(value.connector_installation_id),
        "installation_generation": value.installation_generation,
    }


def _outcome(result):
    if result is None:
        return None
    # Deliberately omit tenant IDs, free-form reasons and every business field.
    allowed = {
        "outcome",
        "command_id",
        "evidence_id",
        "candidate_digest",
        "append_disposition",
        "semantic_route",
        "route_event_id",
        "route_readiness_policy",
        "grounding_work_id",
        "readiness_state",
        "normalized_wire_digest",
        "payload_digest",
        "schema_version",
        "committed_at",
        "record_kind",
    }
    return {key: value for key, value in result.model_dump(mode="json").items() if key in allowed}


class NativeSapTrace:
    """Observe existing RecordedConsumers; never publish, retry or call a provider.

    Persist once per unique pipeline group in its context-manager finally, before
    database retirement. Use status='complete' or 'failed'. No output is written
    when FYRALIS_SAP_TRACE_DIRECTORY is unset.
    """

    def __init__(self, connect, group, *, approved_ingresses=frozenset({"sap_b1_poll"})):
        if (
            type(approved_ingresses) is not frozenset
            or not approved_ingresses
            or not approved_ingresses
            <= {"sap_b1_poll", "sap_b1_database_poll", "sap_b1_di_api_poll"}
        ):
            raise ValueError("SAP trace requires exact registered ingress scope")
        self.approved_ingresses = approved_ingresses
        self.connect = connect
        self.group_sha256 = _sha(group)
        self.raw = []
        self.canonical = []
        self.observation_errors = []
        self.persistence_error_type = None
        self._evidence_keys = set()

    def _raw_metadata(self, delivery, result):
        event = {"delivery": _coordinates(delivery)}
        try:
            message = deserialize_raw_capture_message(delivery.message)
        except ValueError:
            if result is not None and result.outcome != "dlq":
                raise AssertionError("SAP trace invalid raw input lacked DLQ") from None
            event["raw_parse"] = "invalid"
            return event
        if not isinstance(message, RawCaptureMessageV3):
            raise AssertionError("SAP trace requires actual raw V3")
        assert message.stream_name == delivery.stream_name == "fyralis.v1.raw.sap_b1"
        resources = ("Items", "BusinessPartners", "Orders", "Invoices")
        assert message.resource_kind in {value.lower() for value in resources}
        assert message.resource_id in {
            value + suffix for value in resources for suffix in ("", ":live", ":backfill")
        }
        assert message.ingress_kind in self.approved_ingresses
        event.update(
            {
                "authority": _authority(message),
                "capture_id": message.capture_id,
                "captured_at": message.captured_at.isoformat(),
                "resource_kind": message.resource_kind,
                "resource_id": message.resource_id,
                "ingress_kind": message.ingress_kind,
                "object_key": message.object_key,
                "object_content_digest": message.object_content_digest,
                "object_content_length": message.object_content_length,
            }
        )
        return event

    def _canonical_metadata(self, delivery, result):
        event = {"delivery": _coordinates(delivery)}
        if delivery.stream_name == "fyralis.v1.control.sap_b1":
            event["record_stage"] = "control"
            return event
        assert delivery.stream_name == "fyralis.v1.normalized.sap_b1"
        try:
            envelope = deserialize_normalized_envelope(delivery.message)
        except ValueError:
            if result is not None and result.outcome != "QUARANTINED":
                raise AssertionError("SAP trace invalid envelope lacked quarantine") from None
            event["envelope_parse"] = "invalid"
            return event
        assert envelope.authority_assertion.source_type == "sap_b1"
        lineage = envelope.raw_lineage.model_dump(mode="json")
        assert lineage["raw_topic"] == "fyralis.v1.raw.sap_b1"
        assert lineage["raw_object_key"].startswith("raw/v3/")
        event.update(
            {
                "authority": _authority(envelope.authority_assertion),
                "raw_lineage": lineage,
                "producer_versions": envelope.producer_versions.model_dump(mode="json"),
                "record_kind": envelope.record_kind.value,
                "normalized_at": envelope.normalized_at.isoformat(),
                "command_id": envelope.command_id_assertion,
                "source_item_sha256": _sha(envelope.payload.source_item_key),
                "source_locator_sha256": _sha(envelope.payload.source_locator),
                "primary_reference_sha256": _sha(
                    envelope.payload.primary_object_claim.reference_value
                ),
            }
        )
        return event

    def _observe(self, stage, recorded, result, commit_start, *, failed=False):
        delivery = recorded.last_delivery
        if delivery is None:
            raise AssertionError("SAP trace worker result has no actual delivery")
        commits = recorded.commits[commit_start:]
        if stage == "raw":
            event = self._raw_metadata(delivery, result)
            event["result"] = None if result is None else result.model_dump(mode="json")
            event["commit_receipts"] = [receipt.model_dump(mode="json") for receipt in commits]
            self.raw.append(event)
            if not failed:
                actual = NormalizationDeliveryReceiptV1.model_validate(
                    result.model_dump(mode="python"), strict=True
                )
                assert (
                    actual.raw_stream_name,
                    actual.raw_partition,
                    actual.raw_offset,
                    actual.raw_message_digest,
                ) == (
                    delivery.stream_name,
                    delivery.partition,
                    delivery.offset,
                    _sha(delivery.message),
                )
                assert len(commits) == 1 and commits[0] == actual
        else:
            event = self._canonical_metadata(delivery, result)
            event["result"] = _outcome(result)
            if result is not None and getattr(result, "evidence_id", None) is not None:
                self._evidence_keys.add((str(result.tenant_id), str(result.evidence_id)))
            event["commit_receipts"] = [receipt.model_dump(mode="json") for receipt in commits]
            self.canonical.append(event)
            if not failed:
                assert len(commits) == 1
                actual = DurableDeliveryReceiptV1.model_validate(
                    commits[0].model_dump(mode="python"), strict=True
                )
                assert actual.model_dump(mode="json") == {
                    **_coordinates(delivery),
                    "schema_version": "durable-delivery-receipt-v1",
                    "outcome": result.outcome,
                }
                digest = getattr(
                    result, "normalized_wire_digest", getattr(result, "payload_digest", None)
                )
                assert digest == _sha(delivery.message)
        event["worker_failed"] = failed

    def _wrap(self, stage, worker, recorded):
        def process_one():
            start = len(recorded.commits)
            previous = recorded.last_delivery
            try:
                result = worker.process_one()
            except BaseException as error:
                self.observation_errors.append(
                    {"stage": stage, "native_exception_type": type(error).__name__}
                )
                if recorded.last_delivery is not previous:
                    try:
                        self._observe(stage, recorded, None, start, failed=True)
                    except Exception as observation:
                        self.observation_errors.append(
                            {"stage": stage, "trace_exception_type": type(observation).__name__}
                        )
                raise
            if result is not None:
                self._observe(stage, recorded, result, start)
            return result

        return SimpleNamespace(process_one=process_one)

    def wrap_raw_worker(self, worker, recorded_raw):
        return self._wrap("raw", worker, recorded_raw)

    def wrap_canonical_worker(self, worker, recorded_canonical):
        return self._wrap("canonical", worker, recorded_canonical)

    def persist(self, status):
        active_exception = sys.exc_info()[0] is not None
        directory = os.environ.get("FYRALIS_SAP_TRACE_DIRECTORY")
        if not directory:
            return None
        try:
            if status not in {"complete", "failed"}:
                raise ValueError("invalid SAP trace status")
            evidence_keys = sorted(self._evidence_keys)
            stored = []
            database_error = None
            if evidence_keys:
                try:
                    with self.connect() as connection:
                        stored = connection.execute(
                            """SELECT item.tenant_id,item.evidence_id,item.stable_payload_digest
                            FROM evidence.items item JOIN unnest(%s::text[],%s::text[])
                                observed(tenant_id,evidence_id) USING (tenant_id,evidence_id)
                            ORDER BY item.tenant_id,item.evidence_id""",
                            ([key[0] for key in evidence_keys], [key[1] for key in evidence_keys]),
                        ).fetchall()
                    assert [(str(row[0]), str(row[1])) for row in stored] == evidence_keys
                except Exception as error:
                    if not active_exception:
                        raise
                    database_error = type(error).__name__
            payload = {
                "schema_version": "sap-b1-native-trace-v1",
                "status": status,
                "group_sha256": self.group_sha256,
                "raw": self.raw,
                "canonical": self.canonical,
                "observation_errors": self.observation_errors,
                "database_observation_error_type": database_error,
                "stored_evidence": [
                    {
                        "tenant_sha256": _sha(row[0]),
                        "evidence_id": row[1],
                        "stable_payload_digest": row[2],
                    }
                    for row in stored
                ],
                "counts": {
                    "raw_deliveries": len(self.raw),
                    "normalized_publications": sum(
                        len(event.get("result", {}).get("publish_receipts", []))
                        for event in self.raw
                        if event.get("result")
                    ),
                    "canonical_deliveries": len(self.canonical),
                    "durable_commits": sum(
                        len(event["commit_receipts"]) for event in self.canonical
                    ),
                    "stored_evidence": None if database_error else len(stored),
                },
            }
            target_directory = Path(directory)
            target_directory.mkdir(parents=True, exist_ok=True)
            target = target_directory / (self.group_sha256 + ".json")
            with target.open("x") as stream:
                stream.write(json.dumps(payload, sort_keys=True, indent=2) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            return target
        except Exception as error:
            self.persistence_error_type = type(error).__name__
            if active_exception:
                return None
            raise RuntimeError(
                "SAP native trace persistence failed: " + type(error).__name__
            ) from None
