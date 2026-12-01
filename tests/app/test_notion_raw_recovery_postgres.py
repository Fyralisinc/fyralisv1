"""R1 recovery acceptance: original ordinary bytes survive without another provider read."""

from dataclasses import replace
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.notion_aggregate_worker import PostgresNotionAcquisitionInstallationLoader
from fyralis.app.notion_visibility_observation import (
    NotionCustodyPending,
    load_notion_delivery_custody_v1,
    validate_notion_fenced_delivery_v1,
)
from fyralis.connectors.notion import (
    NotionGovernedAcquisitionWorker,
    NotionResourceClientV1,
    notion_selected_page_resources_v1,
)
from fyralis.connectors.notion.client import NotionAcquisitionError
from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from tests.connectors.test_notion_governed_acquisition import (
    NOW,
    _config,
    _credential,
    _fixture,
    _installation,
)
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize(
    "crash_at", ["prepared", "object", "published", "legacy_published", "legacy_missing"]
)
def test_r1_ordinary_capture_restart_preserves_original_without_refetch(crash_at):
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-synthetic")
            return connection

        with connect() as connection:
            assert connection.execute("SELECT current_user").fetchone() == (
                roles["source-runtime"],
            )

        def aggregate_connect():
            connection = psycopg.connect(
                dsn, user=roles["notion-aggregate"], password=passwords["notion-aggregate"]
            )
            bind_tenant_session(connection, "tenant-synthetic")
            return connection

        state = PostgresAcquisitionState(connect)
        crash = [True]

        class Objects(InMemoryRawObjectStore):
            def put_if_absent(self, key, content, content_digest):
                receipt = super().put_if_absent(key, content, content_digest)
                if crash[0] and crash_at == "object":
                    crash[0] = False
                    raise RuntimeError("R1 object commit acknowledgement lost")
                return receipt

        class Broker(InMemoryRawBroker):
            def publish_confirmed(self, **kwargs):
                receipt = super().publish_confirmed(**kwargs)
                if crash[0] and crash_at in {"published", "legacy_published"}:
                    crash[0] = False
                    self._receipts.clear()  # Kafka permits republish after lost confirmation.
                    raise RuntimeError("R1 broker commit acknowledgement lost")
                return receipt

        objects, broker = Objects(), Broker()
        with mock_source(
            [(200, {}, _fixture("me.json")), (200, {}, _fixture("page.json"))]
            * (2 if crash_at == "legacy_missing" else 1)
        ) as (
            origin,
            requests,
        ):
            config = _config(origin)
            authority = config.authority
            installation = _installation(authority)
            state.register_installation(installation, now=NOW)
            resource = notion_selected_page_resources_v1(installation, authority=authority)[0]
            state.register_resource(resource, now=NOW)

            def after(stage):
                if (
                    crash[0]
                    and crash_at in {"prepared", "legacy_missing"}
                    and stage == "capture_prepared"
                ):
                    crash[0] = False
                    raise RuntimeError("R1 prepared ordinary body lost")

            def client():
                return NotionResourceClientV1(
                    config, _credential(), current_authority=lambda: authority, sleep=lambda _: None
                )

            first = NotionGovernedAcquisitionWorker(
                state=state,
                installation=installation,
                client=client(),
                objects=objects,
                broker=broker,
                owner_id="r1-first",
                after_stage=after,
            )
            with pytest.raises(RuntimeError, match="R1"):
                first.process_one(now=NOW)
            with connect() as connection:
                assert connection.execute(
                    "SELECT count(*) FROM connector_runtime.notion_capture_staging"
                ).fetchone() == (1,)
                if crash_at in {"legacy_published", "legacy_missing"}:
                    connection.execute("DELETE FROM connector_runtime.notion_capture_staging")
            if crash_at in {"published", "legacy_published"}:
                early = RawDeliveryV1(
                    stream_name="fyralis.v1.raw.notion",
                    partition=0,
                    offset=0,
                    message=broker.messages[0],
                )
                message = deserialize_raw_capture_message_v3(early.message)
                with pytest.raises(NotionCustodyPending):
                    load_notion_delivery_custody_v1(connect, early, message, require_complete=True)
                if crash_at == "legacy_published":
                    with pytest.raises(ValueError):
                        validate_notion_fenced_delivery_v1(connect, early, message)
                    with pytest.raises(ValueError):
                        validate_notion_fenced_delivery_v1(
                            connect, early, message, objects=InMemoryRawObjectStore()
                        )
                validate_notion_fenced_delivery_v1(connect, early, message, objects=objects)
                loader = PostgresNotionAcquisitionInstallationLoader(
                    aggregate_connect, expected_tenant_id=installation.tenant_id, objects=objects
                )
                loader.validate_fenced_delivery(early, message)
                with pytest.raises(ValueError):
                    loader.validate_fenced_delivery(
                        early.model_copy(update={"message": early.message + b" "}), message
                    )
                with pytest.raises(ValueError):
                    validate_notion_fenced_delivery_v1(
                        connect, early.model_copy(update={"message": early.message + b" "}), message
                    )
            before = len(requests)
            restarted_client = client()

            def no_fetch(*_args, **_kwargs):
                pytest.fail(
                    "R1 ordinary PREPARED recovery refetched provider instead of original bytes"
                )

            restarted_client.fetch = no_fetch
            if crash_at == "prepared":
                record = state.record_custody

                def verify_receipt_guard(installation, lease, command, receipt, *, now):
                    bad_object = receipt.object_receipt.model_copy(
                        update={"content_length": receipt.object_receipt.content_length + 1}
                    )
                    with pytest.raises(AcquisitionStateConflict, match="staged original"):
                        record(
                            installation,
                            lease,
                            command,
                            receipt.model_copy(update={"object_receipt": bad_object}),
                            now=now,
                        )
                    with connect() as connection:
                        assert connection.execute(
                            "SELECT count(*) FROM connector_runtime.notion_capture_staging"
                        ).fetchone() == (1,)
                    return record(installation, lease, command, receipt, now=now)

                state.record_custody = verify_receipt_guard
            restarted = NotionGovernedAcquisitionWorker(
                state=state,
                installation=installation,
                client=restarted_client,
                objects=objects,
                broker=broker,
                owner_id="r1-restarted",
            )

            def must_resume_before_inventory(_resource):
                pytest.fail("accepted PREPARED capture consulted changed child inventory")

            restarted._current_child = must_resume_before_inventory
            if crash_at == "legacy_missing":
                with pytest.raises(NotionAcquisitionError, match="reconnect required"):
                    restarted.process_one(now=NOW + timedelta(seconds=30))
                assert len(requests) == before
                assert not broker.messages
                # Explicit new generation is a correction, never a rewrite of
                # the immutable unknown old response or its cursor.
                corrected_authority = authority.model_copy(
                    update={"installation_generation": authority.installation_generation + 1}
                )
                corrected_installation = _installation(corrected_authority)
                state.register_installation(corrected_installation, now=NOW + timedelta(seconds=31))
                corrected_resource = notion_selected_page_resources_v1(
                    corrected_installation, authority=corrected_authority
                )[0]
                state.register_resource(corrected_resource, now=NOW + timedelta(seconds=31))
                correction = NotionGovernedAcquisitionWorker(
                    state=state,
                    installation=corrected_installation,
                    client=NotionResourceClientV1(
                        replace(config, authority=corrected_authority),
                        _credential(),
                        current_authority=lambda: corrected_authority,
                        sleep=lambda _: None,
                    ),
                    objects=objects,
                    broker=broker,
                    owner_id="r1-correction",
                ).process_one(now=NOW + timedelta(seconds=31))
                assert correction is not None and correction.attempt.status == "complete"
                assert (
                    correction.receipt.installation_generation
                    == authority.installation_generation + 1
                )
                assert len(requests) == 4
                return
            result = restarted.process_one(now=NOW + timedelta(seconds=30))
            assert result is not None and result.attempt.status == "complete"
            assert len(requests) == before == 2
            assert result.receipt.captured_at == NOW
            assert result.cursor.next_eligible_at == NOW + timedelta(minutes=5)
            assert objects.read(result.receipt.object_receipt.object_key) == _fixture("page.json")

            with connect() as connection:
                assert connection.execute(
                    "SELECT count(*) FROM connector_runtime.notion_capture_staging"
                ).fetchone() == (0,)
            if crash_at in {"published", "legacy_published"}:
                assert len(broker.messages) == 2 and broker.messages[0] == broker.messages[1]
                assert result.receipt.broker_receipt.offset == 1
                assert load_notion_delivery_custody_v1(
                    connect, early, message, require_complete=True
                ).complete
                with pytest.raises(ValueError):
                    load_notion_delivery_custody_v1(
                        connect, early.model_copy(update={"offset": 2}), message
                    )
                with pytest.raises(ValueError):
                    load_notion_delivery_custody_v1(
                        connect, early.model_copy(update={"partition": 1}), message
                    )
            if crash_at == "prepared":
                with psycopg.connect(
                    dsn, user=roles["grafana-runtime"], password=passwords["grafana-runtime"]
                ) as connection:
                    bind_tenant_session(connection, "tenant-synthetic")
                    with pytest.raises(psycopg.errors.InsufficientPrivilege):
                        connection.execute(
                            "SELECT response_body FROM connector_runtime.notion_capture_staging"
                        )
