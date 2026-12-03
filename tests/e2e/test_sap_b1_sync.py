"""Continuous local SAP mutation/recovery through native custody and app reads; no Think."""

import json
import os
import uuid
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

import pytest

from fyralis.app.sap_b1_sync import SapB1SyncRunnerV1
from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    KafkaConfirmedPublisher,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
)
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1
from fyralis.connectors.sap_b1.types import SapB1ConfigV1, SapB1CredentialsV1
from fyralis.foundation import FrozenClock
from fyralis.tools import ToolInvocation
from tests.deployment.test_sap_b1_app_flow_postgres import _query
from tests.deployment.test_sap_b1_demo import demo
from tests.e2e.test_sap_b1_backbone import NOW, approved, native_pipeline, tls
from tests.e2e.test_sap_b1_backbone import pytestmark as pytestmark
from tests.support.erp_synthetic import kafka_config, s3_config
from tests.support.sap_b1_simulator import SapB1Simulator


def test_continuous_sap_mutation_unchanged_restart_pause_and_app(connection_factory, monkeypatch):
    server, client = tls()
    config = kafka_config()
    provision_ingestion_topics_v1(config)
    publisher = KafkaConfirmedPublisher(config)
    try:
        with (
            SapB1Simulator(server, service_path="/proxy/b1s/v2") as service,
            S3RawObjectStore(s3_config()) as objects,
        ):
            binding = SapB1ConfigV1(
                service_root=service.service_root, company_db="FIXTURE_ALPHA", resource="Items"
            )
            state, installation, resource = approved(connection_factory, binding)
            bindings = {
                (str(installation.tenant_id), str(installation.source_instance_id)): (binding,)
            }
            credentials = service.credentials()
            clock = FrozenClock(NOW)
            group = "sap-sync-" + uuid.uuid4().hex
            phase = 0
            trace_root = os.environ.get("FYRALIS_SAP_TRACE_DIRECTORY")

            def ground_pending():
                grounded = demo.ground_pending(connection_factory, installation, clock=clock)
                assert grounded["outbox_consumed"] is False

            def read_current():
                app = demo.read_existing_app(
                    connection_factory, installation, clock=clock, limit=16
                )
                while app["next_after_evidence_id"] is not None:
                    page = demo.read_existing_app(
                        connection_factory,
                        installation,
                        clock=clock,
                        limit=16,
                        after_evidence_id=app["next_after_evidence_id"],
                    )
                    app["originals"].extend(page["originals"])
                    app["next_after_evidence_id"] = page["next_after_evidence_id"]
                return app

            @contextmanager
            def opened(*, after_stage=lambda _: None, stop_before_ground=False):
                nonlocal phase
                phase += 1
                # Stable broker groups coexist with separate immutable per-restart trace receipts.
                with monkeypatch.context() as local:
                    if trace_root:
                        local.setenv(
                            "FYRALIS_SAP_TRACE_DIRECTORY", str(Path(trace_root) / f"phase-{phase}")
                        )
                    with native_pipeline(
                        connection_factory, (installation,), bindings, objects, publisher, group
                    ) as pipeline:

                        def ground():
                            if (
                                stop_before_ground
                                and _query(
                                    connection_factory,
                                    "SELECT count(*) FROM ingestion.grounding_readiness_work WHERE current_state='PENDING_GROUNDING'",
                                )[0][0]
                            ):
                                raise RuntimeError("injected canonical-before-ground restart")
                            ground_pending()

                        executor = SapB1CloudExecutorV1(
                            state,
                            installation,
                            binding,
                            lambda _: SapB1CredentialsV1(
                                credentials["CompanyDB"],
                                credentials["UserName"],
                                credentials["Password"],
                            ),
                            objects,
                            objects,
                            publisher,
                            clock.now,
                            provider_ssl_context=client,
                            after_stage=after_stage,
                        )
                        yield SapB1SyncRunnerV1(
                            (executor,),
                            lambda: demo.drain_sync_deliveries(
                                pipeline, connection_factory, installation, objects
                            ),
                            ground,
                        )

            with opened() as runner:
                first = runner.run_cycle()
            assert first.pages == 4 and first.completed_resources == ("Items",)
            assert state.cursor(installation, resource).cursor_version == 4
            first_app = read_current()
            assert len(first_app["originals"]) == 32
            first_ids = {row["evidence_id"] for row in first_app["originals"]}
            clock = FrozenClock(clock.now() + timedelta(seconds=1))
            with opened() as runner:
                assert runner.run_cycle().pages == 4
            assert len(read_current()["originals"]) == 32
            # Existing snapshots intentionally produce a new observation per fresh capture.
            assert _query(connection_factory, "SELECT count(*) FROM evidence.source_items") == [
                (32,)
            ]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(64,)]
            rows = service.records("FIXTURE_ALPHA", "Items")
            rows[0].update(ItemName="Fabricated explicitly corrected item", UpdateDate="2026-11-27")
            rows.append(dict(rows[0], ItemCode="A-033", ItemName="Fabricated newly added item"))
            rows.extend(
                dict(rows[0], ItemCode=f"A-{index:03}", ItemName=f"Fabricated added item {index}")
                for index in range(34, 130)
            )
            service.replace_records("FIXTURE_ALPHA", "Items", rows)
            changed_pages = (len(rows) + 7) // 8
            clock = FrozenClock(clock.now() + timedelta(seconds=1))

            def crash(stage):
                if stage == "receipt_persisted":
                    raise RuntimeError("injected receipt-before-cursor restart")

            before_cursor = state.cursor(installation, resource).cursor_version
            with (
                pytest.raises(RuntimeError, match="injected receipt-before-cursor"),
                opened(after_stage=crash) as runner,
            ):
                runner.run_cycle()
            assert state.cursor(installation, resource).cursor_version == before_cursor
            contacts = len(service.contacts)
            # Cold consumers recover raw->canonical then deliberately stop before grounding.
            with (
                pytest.raises(RuntimeError, match="injected canonical-before-ground"),
                opened(stop_before_ground=True) as runner,
            ):
                runner.run_cycle()
            assert len(service.contacts) == contacts
            with pytest.raises(RuntimeError, match="native app read unavailable"):
                read_current()
            with opened() as runner:
                recovered = runner.run_cycle()
            assert recovered.pages == changed_pages
            assert (
                len(service.contacts) - contacts == (changed_pages - 1) * 3
            )  # remaining pages, no first-page refetch
            assert (
                state.cursor(installation, resource).cursor_version == before_cursor + changed_pages
            )
            latest = read_current()
            assert len(latest["originals"]) == 129
            actual = {
                json.loads(row["candidate"]["content"])["ItemCode"]: json.loads(
                    row["candidate"]["content"]
                )
                for row in latest["originals"]
            }
            assert actual == {row["ItemCode"]: row for row in rows}
            # Each exact app head has immutable raw custody and an original durable canonical receipt.
            for original in latest["originals"]:
                assert _query(
                    connection_factory,
                    "SELECT current_head_evidence_id FROM evidence.source_items WHERE source_item_key=%s",
                    (original["candidate"]["source_item_key"],),
                ) == [(original["evidence_id"],)]
                receipts = _query(
                    connection_factory,
                    "SELECT raw_lineage FROM ingestion.normalized_delivery_receipts WHERE evidence_id=%s",
                    (original["evidence_id"],),
                )
                assert receipts
                raw = objects.read(receipts[0][0]["raw_object_key"])
                assert json.loads(original["candidate"]["content"]) in json.loads(raw)["value"]
            assert _query(
                connection_factory,
                "SELECT count(*) FROM evidence.items WHERE evidence_id=ANY(%s)",
                (list(first_ids),),
            ) == [(32,)]
            capture = _query(
                connection_factory,
                "SELECT capture_id FROM connector_runtime.raw_capture_attempts ORDER BY cursor_version_before DESC LIMIT 1",
            )[0][0]
            attempt = state.capture_attempt(installation, capture)
            cursor = state.cursor(installation, resource)
            count = _query(
                connection_factory, "SELECT count(*) FROM connector_runtime.raw_capture_attempts"
            )
            lease = state.acquire_next_lease(
                installation,
                owner_id="exact-replay",
                now=clock.now(),
                ttl=timedelta(seconds=60),
                resource_id="Items",
            )
            try:
                replay = state.advance_cursor(installation, lease, capture, now=clock.now())
                assert replay.receipt == attempt.receipt and replay.cursor == cursor
            finally:
                state.release_lease(installation, lease, now=clock.now())
            assert len(service.contacts) - contacts == (changed_pages - 1) * 3
            assert (
                _query(
                    connection_factory,
                    "SELECT count(*) FROM connector_runtime.raw_capture_attempts",
                )
                == count
            )
            ids = tuple(row["evidence_id"] for row in latest["originals"])
            dispatcher, ref, principal = demo.app_dispatcher(
                connection_factory, installation, issued_ids=ids, clock=clock
            )
            request = ToolInvocation(
                command_id="sync-read", tool=ref, arguments_json=json.dumps({"resource_id": ids[0]})
            )
            allowed = dispatcher.invoke(principal, request)
            assert allowed.status == "completed"
            state.set_paused(
                installation,
                paused=True,
                operator_id="sync-operator",
                reason="explicit pause",
                now=clock.now(),
            )
            paused_contacts = len(service.contacts)
            with pytest.raises((AcquisitionStateConflict, RuntimeError)), opened() as runner:
                runner.run_cycle()
            denied = dispatcher.invoke(principal, request)
            assert (
                denied.status == "rejected" and denied.feedback.message and denied.data_json is None
            )
            assert len(service.contacts) == paused_contacts
            assert (
                _query(
                    connection_factory,
                    "SELECT count(*) FROM connector_runtime.raw_capture_attempts",
                )
                == count
            )
            state.set_paused(
                installation,
                paused=False,
                operator_id="sync-operator",
                reason="explicit corrected authority",
                now=clock.now(),
            )
            assert dispatcher.invoke(principal, request).data_json == allowed.data_json
            clock = FrozenClock(clock.now() + timedelta(seconds=1))
            with opened() as runner:
                assert runner.run_cycle().pages == changed_pages
            final_app = read_current()
            assert len(final_app["originals"]) == 129
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(322,)]
            # An empty full snapshot has a durable control outcome; absence is never deletion.
            service.replace_records("FIXTURE_ALPHA", "Items", [])
            clock = FrozenClock(clock.now() + timedelta(seconds=1))
            with opened() as runner:
                empty = runner.run_cycle()
            assert empty.pages == 1 and empty.completed_resources == ("Items",)
            assert read_current()["originals"] == final_app["originals"]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.source_items") == [
                (129,)
            ]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(322,)]
            assert _query(
                connection_factory,
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts WHERE outcome='CONTROL_COMPLETE'",
            ) == [(1,)]
            assert (
                len([contact for contact in service.contacts if contact["operation"] == "Items"])
                == 43
            )
            assert service.active_sessions == 0
            handoff = demo.handoff_inventory(connection_factory, installation)
            assert handoff["tenant_semantic_runs"] == 0
            assert all(
                row["status"] == "pending" and row["attempts"] == 0 for row in handoff["routes"]
            )
            assert _query(connection_factory, "SELECT count(*) FROM semantic_runs.runs") == [(0,)]
            changed_key = next(
                original["candidate"]["source_item_key"]
                for original in latest["originals"]
                if json.loads(original["candidate"]["content"])["ItemCode"] == "A-001"
            )
            _assert_plain_native_sync_page(
                connection_factory,
                state,
                installation,
                binding,
                client,
                service,
                objects,
                publisher,
                group,
                changed_key,
                dict(rows[0], ItemName="Fabricated continuous plain-worker update"),
                monkeypatch,
            )
    finally:
        publisher.close()


def _assert_plain_native_sync_page(
    connect,
    state,
    installation,
    binding,
    client,
    service,
    objects,
    publisher,
    group,
    source_item_key,
    record,
    monkeypatch,
):
    """The continuous composition must use native owners without lifetime proof collectors."""
    from fyralis.app.tool_bindings import EvidenceReadOutput
    from fyralis.connectors.runtime import KafkaManualConsumer
    from fyralis.foundation import SystemClock

    clock = SystemClock()
    service.replace_records("FIXTURE_ALPHA", "Items", [record])
    credentials = service.credentials()
    bindings = {(str(installation.tenant_id), str(installation.source_instance_id)): (binding,)}

    def forbidden(*args, **kwargs):
        raise AssertionError("continuous native composition constructed a lifetime proof collector")

    with monkeypatch.context() as local:
        local.setattr("tests.support.erp_capacity.RecordedConsumer", forbidden)
        local.setattr("tests.support.sap_b1_trace.NativeSapTrace", forbidden)
        with demo.native_pipeline(
            connect, installation, bindings, objects, publisher, group, observe=False
        ) as pipeline:
            assert type(pipeline.raw_worker.consumer) is KafkaManualConsumer
            assert type(pipeline.canonical_worker.consumer) is KafkaManualConsumer
            executor = SapB1CloudExecutorV1(
                state,
                installation,
                binding,
                lambda _: SapB1CredentialsV1(
                    credentials["CompanyDB"], credentials["UserName"], credentials["Password"]
                ),
                objects,
                objects,
                publisher,
                clock.now,
                provider_ssl_context=client,
            )
            runner = SapB1SyncRunnerV1(
                (executor,),
                lambda: demo.drain_sync_deliveries(pipeline, connect, installation, objects),
                lambda: demo.ground_pending(connect, installation, clock=clock),
            )
            result = runner.run_cycle()
            assert result.pages == 1 and result.completed_resources == ("Items",)

    head = _query(
        connect,
        "SELECT current_head_evidence_id FROM evidence.source_items WHERE source_item_key=%s",
        (source_item_key,),
    )[0][0]
    dispatcher, ref, principal = demo.app_dispatcher(
        connect, installation, issued_ids=(head,), clock=clock
    )
    read = dispatcher.invoke(
        principal,
        ToolInvocation(
            command_id="plain-native-source-read",
            tool=ref,
            arguments_json=json.dumps({"resource_id": head}),
        ),
    )
    assert read.status == "completed"
    original = EvidenceReadOutput.model_validate_json(read.data_json).evidence
    assert original.evidence_id == head and original.candidate.source_item_key == source_item_key
    assert json.loads(original.candidate.content) == record
    lineage = _query(
        connect,
        "SELECT raw_lineage FROM ingestion.normalized_delivery_receipts WHERE evidence_id=%s",
        (head,),
    )[0][0]
    raw = objects.read(lineage["raw_object_key"])
    assert raw == service.expected_page("FIXTURE_ALPHA", "Items")
    assert json.loads(raw)["value"] == [record]
    assert _query(connect, "SELECT count(*) FROM evidence.items") == [(323,)]
    assert _query(connect, "SELECT count(*) FROM evidence.source_items") == [(129,)]
    assert _query(
        connect,
        "SELECT count(*) FROM ingestion.pipeline_delivery_receipts WHERE outcome='CONTROL_COMPLETE'",
    ) == [(1,)]
    assert len([contact for contact in service.contacts if contact["operation"] == "Items"]) == 44
    handoff = demo.handoff_inventory(connect, installation)
    assert handoff["tenant_semantic_runs"] == 0
    assert all(row["status"] == "pending" and row["attempts"] == 0 for row in handoff["routes"])
    assert service.active_sessions == 0
