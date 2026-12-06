"""Paused native CAS, then explicit SAP profile cutover through existing owners."""

import json
from dataclasses import replace

import pytest

from fyralis.connectors.runtime import AcquisitionStateConflict, PostgresAcquisitionState
from fyralis.connectors.runtime import acquisition as runtime
from tests.connectors.test_sap_b1_acquisition_postgres import NOW, Native

pytest_plugins = ["tests.connectors.test_sap_b1_acquisition_postgres"]
pytestmark = pytest.mark.postgres


@pytest.fixture(autouse=True)
def cutover_database_identity(connection_factory):
    with connection_factory() as connection:
        name, oid = connection.execute(
            "SELECT datname,oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    print("CUTOVER_DATABASE " + json.dumps({"name": name, "oid": oid}))


def pause(native):
    native.state.set_paused(
        native.installation,
        paused=True,
        operator_id="fixture",
        reason="explicit cutover assessment pause",
        now=NOW,
    )
    return native.state.paused_installation_state_v1(native.installation)


def transition(native, token, *, predecessor=None, enabled=False):
    successor = native.installation.model_copy(
        update={
            "installation_generation": native.installation.installation_generation + 1,
            "enabled": enabled,
        }
    )
    native.state.register_installation(
        successor,
        now=NOW,
        expected_paused_predecessor=predecessor or native.installation,
        expected_operator_event_id=token[0],
        expected_resource_state_digest=token[1],
    )
    return successor


@pytest.mark.parametrize(
    "change",
    ("resume_repause", "alias", "cursor_reset", "enabled", "predecessor", "event", "digest"),
)
def test_cutover_cas_refuses_changed_predecessor_then_exact_corrected_disabled_successor(
    native: Native, change
):
    token = pause(native)
    expected = native.installation
    if change == "resume_repause":
        native.state.set_paused(
            native.installation,
            paused=False,
            operator_id="fixture",
            reason="intervening resume",
            now=NOW,
        )
        pause(native)
    elif change == "alias":
        native.state.register_resource(
            native.resource.model_copy(update={"resource_id": "Items"}), now=NOW
        )
        new = native.state.paused_installation_state_v1(native.installation)
        assert new[0] == token[0] and new[1] != token[1]
    elif change == "cursor_reset":
        native.state.reset_cursor(
            native.installation,
            native.resource,
            expected_cursor_version=0,
            cursor_value=None,
            operator_id="fixture",
            reason="intervening audited reset",
            now=NOW,
        )
        assert native.state.operator_events(native.installation)[-1].event_kind == "cursor_reset"
    elif change == "enabled":
        native.state.register_installation(
            native.installation.model_copy(update={"enabled": False}), now=NOW
        )
    elif change == "predecessor":
        expected = native.installation.model_copy(update={"credential_reference": "secret://other"})
    elif change == "event":
        token = (token[0] + 1, token[1])
    else:
        token = (token[0], "f" * 64)
    with pytest.raises(AcquisitionStateConflict):
        transition(native, token, predecessor=expected)
    with native.connect() as connection:
        assert connection.execute(
            "SELECT installation_generation FROM connector_runtime.ingestion_installations WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone() == (native.installation.installation_generation,)
    if change == "enabled":
        native.state.register_installation(native.installation, now=NOW)
    corrected = native.state.paused_installation_state_v1(native.installation)
    previous_resources = native.state.registered_resources(native.installation)
    successor = transition(native, corrected)
    with native.connect() as connection:
        assert connection.execute(
            "SELECT installation_generation,enabled,paused FROM connector_runtime.ingestion_installations WHERE connector_installation_id=%s",
            (successor.connector_installation_id,),
        ).fetchone() == (successor.installation_generation, False, False)
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.ingestion_resources WHERE connector_installation_id=%s AND installation_generation=%s",
            (successor.connector_installation_id, native.installation.installation_generation),
        ).fetchone() == (len(previous_resources),)
    assert native.calls == [] and native.objects.write_count == native.broker.publish_count == 0


def test_cutover_tokens_are_timezone_stable_and_preconditions_are_closed(native: Native):
    token = pause(native)

    def connect():
        connection = native.connect()
        connection.execute("SET TIME ZONE 'Asia/Kathmandu'")
        connection.commit()
        return connection

    assert (
        PostgresAcquisitionState(connect).paused_installation_state_v1(native.installation) == token
    )
    with pytest.raises(ValueError, match="together"):
        native.state.register_installation(
            native.installation, now=NOW, expected_paused_predecessor=native.installation
        )
    with pytest.raises(ValueError, match="disabled successor"):
        transition(native, token, enabled=True)
    assert native.state.paused_installation_state_v1(native.installation) == token
    assert transition(native, token).enabled is False


def test_default_registration_does_not_query_cutover_tokens(native: Native, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("default registrar must not query cutover state")

    monkeypatch.setattr(runtime, "_paused_installation_token_v1", forbidden)
    native.state.register_installation(
        native.installation.model_copy(update={"enabled": False}), now=NOW
    )
    with native.connect() as connection:
        assert connection.execute(
            "SELECT enabled FROM connector_runtime.ingestion_installations WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone() == (False,)


@pytest.mark.parametrize("version", ("service_layer", "database-v2"))
def test_retained_capture_reader_reuses_exact_custody_and_refuses_corruption_then_corrects(
    native: Native, version
):
    from fyralis.connectors import guard_acquisition_effects_v1
    from fyralis.connectors.sap_b1.coverage import read_sap_b1_retained_capture_v1
    from tests.connectors.test_sap_b1_cached_effects_postgres import prepared

    executor = prepared(native, version)
    captured = executor.process_one(resource_id=native.resource.resource_id)
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)
    pause(native)
    reads = []

    class Reader:
        corrupt = False

        def read(self, key):
            reads.append(key)
            raw = native.objects.read(key)
            return raw + b" " if self.corrupt else raw

    reader = Reader()
    executor = replace(executor, reader=reader)
    with guard_acquisition_effects_v1(native.connect, native.installation, exclusive=True):
        with pytest.raises(AcquisitionStateConflict, match="command binding"):
            read_sap_b1_retained_capture_v1(
                executor,
                native.resource,
                captured.attempt.model_copy(update={"command_digest": "f" * 64}),
                expected_cursor_before="",
            )
        assert reads == []
        reader.corrupt = True
        with pytest.raises(AcquisitionStateConflict, match="raw integrity"):
            read_sap_b1_retained_capture_v1(
                executor, native.resource, captured.attempt, expected_cursor_before=""
            )
        assert len(reads) == 1
        reader.corrupt = False
        command, page = read_sap_b1_retained_capture_v1(
            executor, native.resource, captured.attempt, expected_cursor_before=""
        )
        assert command.capture_id == captured.attempt.capture_id
        assert page.raw_digest == captured.attempt.page_digest
        assert page.cursor_after == captured.attempt.cursor_after
        assert page.raw_response == native.objects.read(captured.receipt.object_receipt.object_key)
    assert len(reads) == 2
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)
