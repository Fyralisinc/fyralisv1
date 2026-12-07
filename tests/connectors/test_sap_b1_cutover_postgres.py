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


def declared_rows(resource, *, service_layer=False, richer=False):
    import copy
    from decimal import Decimal
    from pathlib import Path

    path = (
        Path(__file__).parent
        / "fixtures/sap_b1/real_v2"
        / ("service_layer.json" if service_layer else "native.json")
    )
    rows = copy.deepcopy(json.loads(path.read_bytes(), parse_float=Decimal)[resource])
    if richer:
        for row in rows:
            row["U_OperatorNote"] = "approved richer observation"
    return tuple(rows)


def configs_for(native, method, resources=("Items",)):
    from fyralis.connectors import REAL_CONFIG_ADAPTER
    from tests.connectors.test_sap_b1_real_contracts import profile

    return tuple(
        native.config.model_copy(update={"resource": resource})
        if method == "service_layer"
        else REAL_CONFIG_ADAPTER.validate_python(profile(method, resource))
        for resource in resources
    )


def digest_for(config):
    from fyralis.connectors import (
        SapB1ConfigV1,
        sap_b1_authority_digest,
        sap_b1_real_authority_digest,
    )

    return (
        sap_b1_authority_digest(config)
        if isinstance(config, SapB1ConfigV1)
        else sap_b1_real_authority_digest(config)
    )


def run_current_pipeline(native, configs, *, richer=False, drain=True, ground=True):
    from datetime import timedelta

    from fyralis.connectors import (
        RawDeliveryV1,
        SapB1ConfigV1,
        encode_native_extraction_v2,
        sap_b1_canonical_json,
    )
    from fyralis.connectors.sap_b1.types import FINAL_CURSOR

    now = NOW + timedelta(seconds=100 * native.installation.installation_generation)
    raw_deliveries, executors = [], []
    for config in configs:
        resource = native.resource.model_copy(update={"resource_id": config.resource + ":live"})
        native.state.register_resource(resource, now=now)
        if isinstance(config, SapB1ConfigV1):
            native.raw = sap_b1_canonical_json(
                {"value": declared_rows(config.resource, service_layer=True, richer=richer)}
            ).encode()
            executor = replace(native.executor(), config=config, clock=lambda: now)
        else:
            page = encode_native_extraction_v2(
                config, declared_rows(config.resource), "", FINAL_CURSOR, True
            )

            def read(before, check, *, page=page, config=config):
                check()
                assert before == ""
                native.calls.append("cutover:" + config.resource)
                return page

            executor = replace(
                native.executor(), config=config, clock=lambda: now, alternate_page_reader=read
            )
        captured = executor.process_one(resource_id=resource.resource_id)
        raw_deliveries.append(
            RawDeliveryV1(
                stream_name="fyralis.v1.raw.sap_b1",
                partition=captured.receipt.broker_receipt.partition,
                offset=captured.receipt.broker_receipt.offset,
                message=native.broker.messages[-1],
            )
        )
        executors.append(executor)
    return drain_captures(
        native,
        configs,
        raw_deliveries,
        executors=tuple(executors),
        now=now,
        drain=drain,
        ground=ground,
    )


def drain_captures(native, configs, raw_deliveries, *, executors, now, drain=True, ground=True):
    from fyralis.app.sap_b1_runtime import (
        build_sap_b1_evidence_worker_v1,
        build_sap_b1_raw_worker_v1,
    )
    from fyralis.connectors import RawDeliveryV1
    from fyralis.connectors.runtime import InMemoryNormalizationBroker
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import FrozenClock
    from fyralis.ingestion import deserialize_normalized_envelope
    from tests.connectors.test_sap_b1_normalization import authority_and_descriptor
    from tests.deployment.test_sap_b1_demo import demo
    from tests.support.sap_b1_native import QueueConsumer

    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): configs
    }
    normalized = InMemoryNormalizationBroker()
    raw_consumer = QueueConsumer(raw_deliveries)
    raw = build_sap_b1_raw_worker_v1(
        bindings=bindings,
        consumer=raw_consumer,
        objects=native.objects,
        broker=normalized,
        broker_for_delivery=lambda _: normalized,
    )
    assert len(raw.run_bounded(max_messages=len(raw_deliveries))) == len(configs)
    assert len(raw_consumer.commits) == len(configs)
    envelope = deserialize_normalized_envelope(normalized.messages[0].payload)
    _, descriptor = authority_and_descriptor(envelope)
    EvidenceLedger(native.connect).register_source(descriptor)
    if not drain:
        return tuple(executors), normalized.messages, envelope
    consumer = QueueConsumer(
        [
            RawDeliveryV1(
                stream_name=output.stream_name,
                partition=0,
                offset=native.installation.installation_generation * 10000 + index,
                message=output.payload,
            )
            for index, output in enumerate(normalized.messages)
        ]
    )
    worker = build_sap_b1_evidence_worker_v1(
        connect=native.connect,
        authority_connect=native.connect,
        installations=(native.installation,),
        consumer=consumer,
        cluster_id="cutover-native",
        clock=lambda: now,
        bindings=bindings,
    )
    outcomes = worker.run_bounded(max_messages=len(normalized.messages))
    assert all(o.outcome == "EVIDENCE_STORED_PENDING_GROUNDING" for o in outcomes)
    assert len(consumer.commits) == len(normalized.messages)
    if not ground:
        return tuple(executors), outcomes, envelope
    demo.ground_pending(native.connect, native.installation, clock=FrozenClock(now))
    app = demo.read_existing_app(native.connect, native.installation, clock=FrozenClock(now))
    assert app["outbox_consumed"] is False and app["observed_handoff"]["tenant_semantic_runs"] == 0
    return tuple(executors), app, envelope


def assessment_for(native, executors, targets, *, losses=None, richer=False):
    from fyralis.app.sap_b1_cutover import assess_sap_b1_cutover_v2
    from fyralis.connectors import SapB1ConfigV1

    target = targets[0]
    legacy = isinstance(target, SapB1ConfigV1)
    successor = native.installation.model_copy(
        update={
            "installation_generation": native.installation.installation_generation + 1,
            "authority_digest": digest_for(target),
            "credential_reference": target.credential_ref,
            "enabled": False,
        }
    )
    return assess_sap_b1_cutover_v2(
        native.connect,
        executors,
        successor,
        targets,
        {
            c.resource: declared_rows(c.resource, service_layer=legacy, richer=richer)
            for c in targets
        },
        {c.resource: (losses or {}).get(c.resource, ()) for c in targets},
        scope_equivalence_ref="fixture:same-approved-company-scope",
        approval_ref="fixture:reviewed-cutover",
        target_extract_ref="fixture:SL-extract" if legacy else target.stable_extract_id,
        target_cutoff_ref="fixture:SL-cutoff" if legacy else target.cutoff_ref,
        now=NOW,
    )


@pytest.mark.parametrize("operator", ("", "  ", 7))
def test_cutover_operator_refusal_has_no_mutation_and_same_assessment_corrects(
    native: Native, operator
):
    from fyralis.app.sap_b1_cutover import activate_sap_b1_cutover_v2

    current = configs_for(native, "database")
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": digest_for(current[0]),
            "credential_reference": current[0].credential_ref,
        }
    )
    native.advance_generation()
    executors, _, _ = run_current_pipeline(native, current)
    pause(native)
    assessment = assessment_for(native, executors, configs_for(native, "service_layer"))
    before = native.state.paused_installation_state_v1(native.installation)
    with pytest.raises((ValueError, TypeError, AttributeError)):
        activate_sap_b1_cutover_v2(native.connect, assessment, operator_id=operator, now=NOW)
    with native.connect() as connection:
        row = connection.execute(
            "SELECT installation_generation,enabled,paused FROM connector_runtime.ingestion_installations WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone()
    print(
        "CUTOVER_OPERATOR_OBSERVATION "
        + json.dumps(
            {
                "operator_type": type(operator).__name__,
                "generation": row[0],
                "expected_predecessor_generation": native.installation.installation_generation,
                "enabled": row[1],
                "paused": row[2],
            }
        )
    )
    assert row == (native.installation.installation_generation, True, True)
    assert native.state.paused_installation_state_v1(native.installation) == before
    enabled = activate_sap_b1_cutover_v2(
        native.connect, assessment, operator_id="fixture-operator", now=NOW
    )
    assert (
        enabled.enabled
        and enabled.installation_generation == native.installation.installation_generation + 1
    )


@pytest.mark.parametrize("stage", ("after_disabled_registration", "after_enable_before_resume"))
def test_cutover_interrupted_activation_remains_disabled_or_paused_with_old_history(
    native: Native, stage, monkeypatch
):
    from fyralis.app.sap_b1_cutover import activate_sap_b1_cutover_v2

    current = configs_for(native, "database")
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": digest_for(current[0]),
            "credential_reference": current[0].credential_ref,
        }
    )
    native.advance_generation()
    executors, _, _ = run_current_pipeline(native, current)
    pause(native)
    assessment = assessment_for(native, executors, configs_for(native, "service_layer"))
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)
    token = native.state.paused_installation_state_v1(native.installation)
    with monkeypatch.context() as fault:
        if stage == "after_disabled_registration":

            def fail(*args, **kwargs):
                raise RuntimeError("injected disabled successor interruption")

            fault.setattr(PostgresAcquisitionState, "register_resource", fail)
        else:
            original = PostgresAcquisitionState.set_paused

            def fail(self, installation, **kwargs):
                if kwargs["paused"] is False:
                    raise RuntimeError("injected enabled but paused interruption")
                return original(self, installation, **kwargs)

            fault.setattr(PostgresAcquisitionState, "set_paused", fail)
        with pytest.raises(RuntimeError, match="interruption"):
            activate_sap_b1_cutover_v2(
                native.connect, assessment, operator_id="fixture-operator", now=NOW
            )
    with native.connect() as connection:
        current_row = connection.execute(
            "SELECT installation_generation,enabled,paused FROM connector_runtime.ingestion_installations WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone()
        print(
            "CUTOVER_STAGING_OBSERVATION "
            + json.dumps(
                {
                    "stage": stage,
                    "current_generation": current_row[0],
                    "predecessor_generation": native.installation.installation_generation,
                }
            )
        )
        assert current_row == (native.installation.installation_generation, True, True)
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.ingestion_resources WHERE connector_installation_id=%s AND installation_generation=%s",
            (
                native.installation.connector_installation_id,
                assessment.successor.installation_generation,
            ),
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.raw_capture_attempts WHERE connector_installation_id=%s AND installation_generation=%s",
            (
                native.installation.connector_installation_id,
                native.installation.installation_generation,
            ),
        ).fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (2,)
    assert native.state.paused_installation_state_v1(native.installation) == token
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)
    corrected = activate_sap_b1_cutover_v2(
        native.connect, assessment, operator_id="fixture-operator", now=NOW
    )
    assert (
        corrected.enabled
        and corrected.installation_generation == assessment.successor.installation_generation
    )
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)


def test_foreign_topic_quarantine_cannot_drain_sap_canonical_then_correct_topic_completes(
    native: Native,
):
    from fyralis.app.evidence_coordinator import PostgresPipelineDeliveryStore
    from fyralis.app.sap_b1_cutover import activate_sap_b1_cutover_v2
    from fyralis.app.sap_b1_runtime import build_sap_b1_evidence_worker_v1
    from fyralis.connectors import RawDeliveryV1
    from fyralis.foundation import FrozenClock
    from tests.deployment.test_sap_b1_demo import demo
    from tests.support.sap_b1_native import QueueConsumer

    current = configs_for(native, "database")
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": digest_for(current[0]),
            "credential_reference": current[0].credential_ref,
        }
    )
    native.advance_generation()
    executors, outputs, _ = run_current_pipeline(native, current, drain=False)
    store = PostgresPipelineDeliveryStore(native.connect, clock=lambda: NOW)
    for index, output in enumerate(outputs):
        store.quarantine(
            RawDeliveryV1(
                stream_name="fyralis.v1.normalized.jira",
                partition=0,
                offset=index,
                message=output.payload,
            ),
            cluster_id="foreign-topic",
            reason="source_topic_mismatch",
        )
    pause(native)
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)
    targets = configs_for(native, "service_layer")
    with pytest.raises(AcquisitionStateConflict, match="canonical"):
        assessment_for(native, executors, targets)
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="fixture",
        reason="explicit correct-topic drain",
        now=NOW,
    )
    consumer = QueueConsumer(
        [
            RawDeliveryV1(stream_name=o.stream_name, partition=0, offset=index, message=o.payload)
            for index, o in enumerate(outputs)
        ]
    )
    worker = build_sap_b1_evidence_worker_v1(
        connect=native.connect,
        authority_connect=native.connect,
        installations=(native.installation,),
        consumer=consumer,
        cluster_id="correct-topic",
        clock=lambda: NOW,
        bindings={
            (
                str(native.installation.tenant_id),
                str(native.installation.source_instance_id),
            ): current
        },
    )
    assert len(worker.run_bounded(max_messages=len(outputs))) == len(outputs)
    demo.ground_pending(native.connect, native.installation, clock=FrozenClock(NOW))
    assert (
        len(
            demo.read_existing_app(native.connect, native.installation, clock=FrozenClock(NOW))[
                "originals"
            ]
        )
        == 2
    )
    pause(native)
    assessment = assessment_for(native, executors, targets)
    assert activate_sap_b1_cutover_v2(
        native.connect, assessment, operator_id="fixture", now=NOW
    ).enabled
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)


def test_four_resource_loss_member_refusal_corrected_cutover_and_strictly_newer_sl_rollback(
    native: Native,
):
    from datetime import timedelta
    from decimal import Decimal

    from fyralis.app.sap_b1_cutover import activate_sap_b1_cutover_v2, assess_sap_b1_cutover_v2
    from fyralis.app.sap_b1_ingestion_capability import sap_b1_evidence_registration_v1
    from fyralis.connectors import (
        RawDeliveryV1,
        SapB1Failure,
        SapB1RawNormalizerV1,
        deserialize_raw_capture_message,
    )
    from fyralis.foundation import FrozenClock
    from fyralis.ingestion import serialize_normalized_envelope_v1
    from fyralis.ingestion.outcomes import NormalizedDeliveryV1
    from tests.connectors.test_sap_b1_normalization import authority_and_descriptor
    from tests.deployment.test_sap_b1_demo import demo

    resources = ("Items", "BusinessPartners", "Orders", "Invoices")
    legacy = configs_for(native, "service_layer", resources)
    old_executors, old_app, envelope = run_current_pipeline(native, legacy, richer=True)
    keys = {o["candidate"]["source_item_key"] for o in old_app["originals"]}
    assert len(keys) == 6
    old_installation = native.installation
    _, descriptor = authority_and_descriptor(envelope)
    old_registration = sap_b1_evidence_registration_v1(
        native.connect,
        (old_installation,),
        authority_connect=native.connect,
        clock=lambda: NOW,
        bindings={
            (str(old_installation.tenant_id), str(old_installation.source_instance_id)): legacy
        },
    )
    old_authority = old_registration.authority_loader(envelope.authority_assertion)
    old_wire = native.broker.messages[0]
    old_message = deserialize_raw_capture_message(old_wire)
    old_raw = native.objects.read(old_message.object_key)
    lease = native.state.acquire_next_lease(
        old_installation,
        owner_id="cutover-old-lease",
        now=NOW + timedelta(seconds=101),
        ttl=timedelta(seconds=60),
        resource_id="Items:live",
    )
    pause(native)
    target = configs_for(native, "database", resources)
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)
    with pytest.raises(SapB1Failure, match="projection_loss"):
        assessment_for(native, old_executors, target)
    losses = {resource: ("/U_OperatorNote",) for resource in resources}
    assessed = assessment_for(native, old_executors, target, losses=losses)
    changed = {r: declared_rows(r) for r in resources}
    changed["Items"][0]["AvgPrice"] = Decimal("17")
    with pytest.raises(SapB1Failure, match="incompatible_real_projection"):
        assess_sap_b1_cutover_v2(
            native.connect,
            old_executors,
            assessed.successor,
            target,
            changed,
            losses,
            scope_equivalence_ref=assessed.scope_equivalence_ref,
            approval_ref=assessed.approval_ref,
            target_extract_ref=assessed.target_extract_ref,
            target_cutoff_ref=assessed.target_cutoff_ref,
            now=NOW,
        )
    with pytest.raises(ValueError, match="digest"):
        activate_sap_b1_cutover_v2(
            native.connect,
            replace(assessed, target_cutoff_ref="wrong:cutoff"),
            operator_id="fixture",
            now=NOW,
        )
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)
    # A real resume/re-pause invalidates the assessment even when no source call occurs.
    native.state.set_paused(
        old_installation,
        paused=False,
        operator_id="fixture",
        reason="intervening review resume",
        now=NOW,
    )
    pause(native)
    with pytest.raises(AcquisitionStateConflict, match="changed"):
        activate_sap_b1_cutover_v2(native.connect, assessed, operator_id="fixture", now=NOW)
    assessed = assessment_for(native, old_executors, target, losses=losses)
    native.installation = activate_sap_b1_cutover_v2(
        native.connect, assessed, operator_id="fixture", now=NOW
    )
    native.resource = native.resource.model_copy(
        update={"installation_generation": native.installation.installation_generation}
    )
    assert (
        native.installation.installation_generation == old_installation.installation_generation + 1
    )
    with pytest.raises(AcquisitionStateConflict):
        native.state.assert_lease(old_installation, lease, now=NOW + timedelta(seconds=102))
    with pytest.raises(PermissionError):
        old_registration.coordinator(
            NormalizedDeliveryV1(
                cluster_id="stale-cutover",
                stream_name="fyralis.v1.normalized.sap_b1",
                partition=0,
                offset=1,
                envelope_bytes=serialize_normalized_envelope_v1(envelope),
            ),
            old_authority,
            descriptor,
        )
    with pytest.raises(AcquisitionStateConflict):
        old_executors[0].process_one(resource_id="Items:live")
    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): target
    }
    with pytest.raises(ValueError):
        SapB1RawNormalizerV1(bindings)(
            old_message,
            old_raw,
            RawDeliveryV1(
                stream_name=old_message.stream_name, partition=0, offset=0, message=old_wire
            ),
        )
    with pytest.raises(RuntimeError, match="unavailable"):
        demo.read_existing_app(native.connect, native.installation, clock=FrozenClock(NOW))
    new_executors, new_app, _ = run_current_pipeline(native, target)
    assert {o["candidate"]["source_item_key"] for o in new_app["originals"]} == keys
    assert all(
        "U_OperatorNote" not in json.loads(o["candidate"]["content"]) for o in new_app["originals"]
    )
    pause(native)
    rollback = assessment_for(native, new_executors, legacy, richer=True)
    assert (
        rollback.target_extract_ref == "fixture:SL-extract"
        and rollback.target_cutoff_ref == "fixture:SL-cutoff"
    )
    previous_generation = native.installation.installation_generation
    native.installation = activate_sap_b1_cutover_v2(
        native.connect, rollback, operator_id="fixture-rollback", now=NOW
    )
    native.resource = native.resource.model_copy(
        update={"installation_generation": native.installation.installation_generation}
    )
    assert native.installation.installation_generation == previous_generation + 1
    _, restored, _ = run_current_pipeline(native, legacy, richer=True)
    assert {o["candidate"]["source_item_key"] for o in restored["originals"]} == keys
    assert all(
        json.loads(o["candidate"]["content"])["U_OperatorNote"] == "approved richer observation"
        for o in restored["originals"]
    )
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (18,)
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.raw_capture_attempts"
        ).fetchone() == (12,)
        assert connection.execute(
            "SELECT installation_generation,count(*) FROM connector_runtime.ingestion_resources GROUP BY installation_generation ORDER BY installation_generation"
        ).fetchall() == [(1, 4), (2, 4), (3, 4)]
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE status='published'"
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM semantic_runs.runs").fetchone() == (0,)
    assert restored["outbox_consumed"] is False


def test_pending_raw_refuses_cutover_then_retained_object_recovery_drains_without_source_retry(
    native: Native,
):
    from fyralis.app.sap_b1_cutover import activate_sap_b1_cutover_v2
    from fyralis.connectors import RawDeliveryV1
    from fyralis.connectors.runtime.custody import RawCustodyError
    from tests.connectors.test_sap_b1_cached_effects_postgres import prepared

    executor = prepared(native, "database-v2")
    current = (executor.config,)
    native.broker.fail_publishes = True
    with pytest.raises(RawCustodyError):
        executor.process_one(resource_id="Items:live")
    assert native.objects.write_count == 1 and native.broker.publish_count == 0
    pause(native)
    targets = configs_for(native, "service_layer")
    with pytest.raises(AcquisitionStateConflict, match="quiescent"):
        assessment_for(native, (executor,), targets)
    calls = list(native.calls)
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="fixture",
        reason="explicit retained-object drain",
        now=NOW,
    )
    native.broker.fail_publishes = False

    def forbidden(*args):
        raise AssertionError("pending raw correction must use retained bytes")

    capture = replace(
        executor, alternate_page_reader=forbidden, resolve_credential=forbidden
    ).process_one(resource_id="Items:live")
    assert native.calls == calls and capture.cursor.cursor_version == 1
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.sap_b1",
        partition=capture.receipt.broker_receipt.partition,
        offset=capture.receipt.broker_receipt.offset,
        message=native.broker.messages[-1],
    )
    drain_captures(native, current, (delivery,), executors=(executor,), now=NOW)
    pause(native)
    assessment = assessment_for(native, (executor,), targets)
    assert activate_sap_b1_cutover_v2(
        native.connect, assessment, operator_id="fixture", now=NOW
    ).enabled
    assert native.calls == calls and native.objects.write_count == native.broker.publish_count == 1


def test_pending_grounding_refuses_cutover_then_existing_grounding_completes_without_think(
    native: Native,
):
    from fyralis.app.sap_b1_cutover import activate_sap_b1_cutover_v2
    from fyralis.foundation import FrozenClock
    from tests.deployment.test_sap_b1_demo import demo

    current = configs_for(native, "database")
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": digest_for(current[0]),
            "credential_reference": current[0].credential_ref,
        }
    )
    native.advance_generation()
    executors, _, _ = run_current_pipeline(native, current, ground=False)
    pause(native)
    targets = configs_for(native, "service_layer")
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)
    with pytest.raises(AcquisitionStateConflict, match="grounding"):
        assessment_for(native, executors, targets)
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="fixture",
        reason="explicit grounding drain",
        now=NOW,
    )
    demo.ground_pending(native.connect, native.installation, clock=FrozenClock(NOW))
    app = demo.read_existing_app(native.connect, native.installation, clock=FrozenClock(NOW))
    assert len(app["originals"]) == 2 and app["outbox_consumed"] is False
    assert app["observed_handoff"]["tenant_semantic_runs"] == 0
    pause(native)
    assessment = assessment_for(native, executors, targets)
    assert activate_sap_b1_cutover_v2(
        native.connect, assessment, operator_id="fixture", now=NOW
    ).enabled
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)


def test_pending_empty_control_requires_durable_control_receipt_then_affirmative_empty_cutover(
    native: Native,
):
    from fyralis.app.sap_b1_cutover import activate_sap_b1_cutover_v2, assess_sap_b1_cutover_v2
    from fyralis.app.sap_b1_runtime import (
        build_sap_b1_evidence_worker_v1,
        build_sap_b1_raw_worker_v1,
    )
    from fyralis.connectors import RawDeliveryV1, encode_native_extraction_v2
    from fyralis.connectors.runtime import InMemoryNormalizationBroker
    from fyralis.connectors.sap_b1.types import FINAL_CURSOR
    from tests.connectors.test_sap_b1_cached_effects_postgres import prepared
    from tests.support.sap_b1_native import QueueConsumer

    executor = prepared(native, "database-v2")
    empty = encode_native_extraction_v2(executor.config, (), "", FINAL_CURSOR, True)

    def read(before, check):
        check()
        assert before == ""
        native.calls.append("empty-v2")
        return empty

    executor = replace(executor, alternate_page_reader=read)
    capture = executor.process_one(resource_id="Items:live")
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.sap_b1",
        partition=capture.receipt.broker_receipt.partition,
        offset=capture.receipt.broker_receipt.offset,
        message=native.broker.messages[-1],
    )
    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): (
            executor.config,
        )
    }
    normalized = InMemoryNormalizationBroker()
    raw = build_sap_b1_raw_worker_v1(
        bindings=bindings,
        consumer=QueueConsumer([delivery]),
        objects=native.objects,
        broker=normalized,
        broker_for_delivery=lambda _: normalized,
    )
    assert raw.process_one() is not None
    assert len(normalized.messages) == 1 and normalized.messages[0].kind.value == "control"
    target = configs_for(native, "service_layer")
    successor = native.installation.model_copy(
        update={
            "installation_generation": native.installation.installation_generation + 1,
            "authority_digest": digest_for(target[0]),
            "credential_reference": target[0].credential_ref,
            "enabled": False,
        }
    )

    def assess():
        return assess_sap_b1_cutover_v2(
            native.connect,
            (executor,),
            successor,
            target,
            {"Items": ()},
            {"Items": ()},
            scope_equivalence_ref="fixture:empty-scope",
            approval_ref="fixture:empty-approval",
            target_extract_ref="fixture:empty-extract",
            target_cutoff_ref="fixture:empty-cutoff",
            now=NOW,
        )

    pause(native)
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)
    with pytest.raises(AcquisitionStateConflict, match="control"):
        assess()
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="fixture",
        reason="explicit control drain",
        now=NOW,
    )
    output = normalized.messages[0]
    consumer = QueueConsumer(
        [
            RawDeliveryV1(
                stream_name=output.stream_name, partition=0, offset=0, message=output.payload
            )
        ]
    )
    worker = build_sap_b1_evidence_worker_v1(
        connect=native.connect,
        authority_connect=native.connect,
        installations=(native.installation,),
        consumer=consumer,
        cluster_id="empty-control",
        clock=lambda: NOW,
        bindings=bindings,
    )
    assert worker.process_one().outcome == "CONTROL_COMPLETE" and len(consumer.commits) == 1
    pause(native)
    assert activate_sap_b1_cutover_v2(
        native.connect, assess(), operator_id="fixture", now=NOW
    ).enabled
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)


def test_257_actual_retained_captures_refuse_lab_audit_without_partial_read_or_history_reset(
    native: Native,
):
    from datetime import timedelta

    from tests.connectors.test_sap_b1_cached_effects_postgres import prepared

    executor = prepared(native, "database-v2")
    for index in range(257):
        captured = replace(
            executor, clock=lambda index=index: NOW + timedelta(seconds=index)
        ).process_one(resource_id="Items:live", start_new_cycle=index > 0)
        assert captured.cursor.cursor_version == index + 1
    pause(native)
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)

    class NoRead:
        def read(self, key):
            raise AssertionError("over-bound history must refuse before any partial audit")

    with pytest.raises(AcquisitionStateConflict, match="history exceeds declared lab audit bound"):
        assessment_for(
            native, (replace(executor, reader=NoRead()),), configs_for(native, "service_layer")
        )
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)
    with native.connect() as connection:
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.raw_capture_attempts WHERE installation_generation=%s",
            (native.installation.installation_generation,),
        ).fetchone() == (257,)
        assert connection.execute(
            "SELECT cursor_version,provider_attempts_for_cursor FROM connector_runtime.ingestion_resources WHERE installation_generation=%s",
            (native.installation.installation_generation,),
        ).fetchone() == (257, 0)
