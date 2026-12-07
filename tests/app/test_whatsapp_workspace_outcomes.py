"""Native Work owns execution; durable WhatsApp receipts own only notification custody."""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

import pytest

from fyralis.app.whatsapp_gateway import (
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayStoreV1,
    parse_whatsapp_question_text_v1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionStoreV1,
    final_reply_for_message_v1,
)
from fyralis.app.whatsapp_workspace_outcomes import (
    WhatsAppWorkOutcomeV1,
    WhatsAppWorkspaceOutcomeWorker,
)
from fyralis.connectors import RawDeliveryV1
from fyralis.execution import WorkDecision, WorkWait
from tests.app.test_whatsapp_questions_postgres import Publisher, inbound
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.tools.test_dispatch import NOW, P, request


def linked(connect, work_id, *, event="a", work_version=1, suppress_initial=False):
    message = inbound(event, "Review the daily record", tenant_id=str(P.tenant_id))
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=1,
        message=message.model_dump_json().encode(),
    )
    WhatsAppGatewayStoreV1(connect, tenant_id=str(P.tenant_id)).prepare(message, delivery)
    links = WhatsAppQuestionStoreV1(
        connect,
        tenant_id=str(P.tenant_id),
        installation_id=message.installation_id,
        installation_generation=1,
    )
    row = links.receive(
        message, delivery, parse_whatsapp_question_text_v1(message.text), P, workspace=True
    )
    links.record_workspace_outcome(row, {"work_id": work_id, "work_version": work_version})
    initial = final_reply_for_message_v1(
        message,
        request_id=row["product_ask_request_id"],
        kind="answer",
        text="Work accepted.",
        now=NOW,
    )
    links.stage_reply(message, initial)
    publisher = Publisher()
    if suppress_initial:
        links.suppress_reply(row)
        return links, message, publisher
    from fyralis.connectors import NormalizationOutputKindV1, NormalizationOutputV1

    output = NormalizationOutputV1(
        stream_name="fyralis.v1.control.whatsapp",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=initial.reply_id,
        payload=initial.model_dump_json().encode(),
    )
    links.record_published(initial, publisher.publish_output_confirmed(output))
    publisher.outputs.clear()
    return links, message, publisher


def outcome_worker(links, work, publisher, clock=lambda: NOW):
    return WhatsAppWorkspaceOutcomeWorker(
        store=links,
        work=work,
        publisher=publisher,
        principal=P,
        clock=clock,
        trusted_sender_identity_digest="e" * 64,
    )


def decisions():
    return [
        WorkDecision(
            kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command="read")
        ),
        WorkDecision(kind="complete", evidence_commands=("read",)),
    ]


def test_native_accepted_pending_settled_cold_same_chat_notification(connection_factory):
    work, state, model = service(connection_factory, decisions())
    submitted = work.submit(P, frame(command_id="outcome-native").request)
    links, message, publisher = linked(connection_factory, submitted.request.command_id)
    worker = outcome_worker(links, work, publisher)
    assert worker.run_once(limit=1) == 0 and not model.contexts and not publisher.outputs
    work.tick(P, submitted.request.command_id)
    complete = work.tick(P, submitted.request.command_id)
    assert complete.status == "completed" and len(state["calls"]) == 1
    cold = outcome_worker(links, work, publisher)
    assert cold.run_once(limit=1) == 1
    output, chat_partition = publisher.outputs[-1]
    reply = WhatsAppWorkOutcomeV1.model_validate_json(output.payload, strict=True)
    assert (
        reply.chat_jid == message.chat_jid
        and reply.provider_message_id == message.provider_message_id
    )
    assert (reply.work_id, reply.work_version, reply.work_status) == (
        submitted.request.command_id,
        complete.version,
        "completed",
    )
    assert (
        reply.reply_id
        != hashlib.sha256(b"fyralis-whatsapp-reply-v1\0" + message.event_id.encode()).hexdigest()
    )
    assert chat_partition is not None
    assert outcome_worker(links, work, publisher).run_once(limit=1) == 0
    assert len(publisher.outputs) == 1 and len(state["calls"]) == 1 and len(model.contexts) == 2


@pytest.mark.parametrize("revoked", [False, True])
def test_suppressed_initial_receipt_does_not_orphan_later_authorized_native_outcome(
    connection_factory, revoked
):
    work, state, _ = service(connection_factory, decisions())
    work.submit(P, frame(command_id="suppressed-origin").request)
    links, message, publisher = linked(
        connection_factory, "suppressed-origin", suppress_initial=True
    )
    with connection_factory() as connection:
        original = connection.execute(
            "SELECT reply_payload FROM connector_runtime.whatsapp_product_questions"
        ).fetchone()[0]
    assert outcome_worker(links, work, publisher).run_once() == 0
    work.tick(P, "suppressed-origin")
    done = work.tick(P, "suppressed-origin")
    assert done.status == "completed"
    if revoked:
        state["grant"] = None
    assert outcome_worker(links, work, publisher).run_once() == (0 if revoked else 1)
    assert len(publisher.outputs) == (0 if revoked else 1)
    if not revoked:
        reply = WhatsAppWorkOutcomeV1.model_validate_json(publisher.outputs[0][0].payload)
        assert reply.chat_jid == message.chat_jid and reply.work_version == done.version
    assert outcome_worker(links, work, publisher).run_once() == 0
    with connection_factory() as connection:
        status, retained = connection.execute(
            "SELECT status,reply_payload FROM connector_runtime.whatsapp_product_questions"
        ).fetchone()
    assert status == "terminal_suppressed" and retained == original


def test_unknown_kafka_result_replays_exact_retained_bytes_after_restart(connection_factory):
    work, _, _ = service(connection_factory, decisions())
    submitted = work.submit(P, frame(command_id="outcome-replay").request)
    work.tick(P, submitted.request.command_id)
    work.tick(P, submitted.request.command_id)
    links, _, publisher = linked(connection_factory, submitted.request.command_id)
    original = publisher.publish_output_confirmed
    attempted = []

    def unknown(output, **kwargs):
        attempted.append(output.payload)
        raise RuntimeError("Kafka confirmed outcome was lost")

    publisher.publish_output_confirmed = unknown
    assert outcome_worker(links, work, publisher).run_once(limit=1) == 0
    with connection_factory() as connection:
        retained, published = connection.execute(
            "SELECT reply_payload,published_at FROM connector_runtime.whatsapp_workspace_outcomes"
        ).fetchone()
    assert published is None
    publisher.publish_output_confirmed = original
    assert (
        outcome_worker(links, work, publisher, clock=lambda: NOW + timedelta(days=1)).run_once(
            limit=1
        )
        == 1
    )
    assert publisher.outputs[-1][0].payload == attempted[0]
    assert json.loads(attempted[0]) == retained


def test_prepared_notification_revocation_seals_bytes_without_publication(connection_factory):
    work, state, _ = service(connection_factory, decisions())
    original_grant = state["grant"]
    submitted = work.submit(P, frame(command_id="outcome-revoked").request)
    work.tick(P, submitted.request.command_id)
    work.tick(P, submitted.request.command_id)
    links, _, publisher = linked(connection_factory, submitted.request.command_id)
    worker = outcome_worker(links, work, publisher)
    original = worker._stage

    def stage_then_revoke(source, reply):
        identity = original(source, reply)
        state["grant"] = None
        return identity

    worker._stage = stage_then_revoke
    assert worker.run_once(limit=1) == 0 and not publisher.outputs
    with connection_factory() as connection:
        payload, reason, published = connection.execute(
            "SELECT reply_payload,suppression_reason,published_at FROM connector_runtime.whatsapp_workspace_outcomes"
        ).fetchone()
    assert reason == "native_authority_denied" and published is None
    state["grant"] = original_grant
    assert outcome_worker(links, work, publisher).run_once(limit=1) == 0
    assert not publisher.outputs
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT reply_payload FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone()[0]
            == payload
        )


def test_stale_prepared_wait_notification_is_suppressed_then_current_completion_delivers(
    connection_factory,
):
    work, state, _ = service(
        connection_factory,
        [
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="review",
                    reason="human_decision",
                    question="Name the reviewer",
                    expires_at=NOW + timedelta(minutes=5),
                ),
            ),
            *decisions(),
        ],
    )
    submitted = work.submit(P, frame(command_id="outcome-stale").request)
    waiting = work.tick(P, submitted.request.command_id)
    assert waiting.status == "waiting"
    links, _, publisher = linked(connection_factory, submitted.request.command_id)
    worker = outcome_worker(links, work, publisher)
    original = worker._stage

    def stage_then_reply(source, reply):
        identity = original(source, reply)
        work.control(
            P,
            submitted.request.command_id,
            command_id="review-reply",
            expected_version=waiting.version,
            kind="reply",
            wait_key="review",
            message="Mira",
        )
        return identity

    worker._stage = stage_then_reply
    assert worker.run_once(limit=1) == 0 and not publisher.outputs
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT suppression_reason FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone()[0]
            == "native_version_changed"
        )
    work.tick(P, submitted.request.command_id)
    complete = work.tick(P, submitted.request.command_id)
    assert complete.status == "completed" and len(state["calls"]) == 1
    assert outcome_worker(links, work, publisher).run_once(limit=1) == 1
    assert json.loads(publisher.outputs[-1][0].payload)["work_version"] == complete.version


def test_outcome_shared_fixture_and_exact_identity_contract():
    value = json.loads(Path("tests/fixtures/whatsapp_work_outcome_v1.json").read_text())
    assert WhatsAppWorkOutcomeV1.model_validate_json(json.dumps(value), strict=True)
    for patch in ({"work_version": 4}, {"work_id": "other"}, {"event_id": "c" * 64}):
        with pytest.raises(ValueError):
            WhatsAppWorkOutcomeV1.model_validate_json(json.dumps(value | patch), strict=True)


def test_native_outcome_edge_custody_dedup_and_unknown_send(
    postgres_database_url, connection_factory
):
    import os
    import subprocess
    from urllib.parse import quote

    from psycopg.conninfo import conninfo_to_dict

    __tracebackhide__ = True
    params = conninfo_to_dict(postgres_database_url)
    url = (
        "postgresql://"
        + quote(params["user"], safe="")
        + ":"
        + quote(params["password"], safe="")
        + "@"
        + params["host"]
        + ":"
        + params["port"]
        + "/"
        + quote(params["dbname"], safe="")
    )
    env = dict(os.environ, FYRALIS_DATABASE_URL=url)
    result = subprocess.run(
        [
            "node",
            "--test",
            "--test-name-pattern=PostgreSQL edge work reaches DLQ",
            "services/whatsapp-gateway/dist/postgres-custody.test.js",
        ],
        check=False,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_already_delivered_version_is_quiet_and_same_chat_watchers_deduplicate(connection_factory):
    work, _, _ = service(connection_factory, decisions())
    submitted = work.submit(P, frame(command_id="outcome-baseline").request)
    work.tick(P, submitted.request.command_id)
    complete = work.tick(P, submitted.request.command_id)
    links, _, publisher = linked(
        connection_factory,
        submitted.request.command_id,
        work_version=complete.version,
    )
    assert outcome_worker(links, work, publisher).run_once(limit=10) == 0
    assert not publisher.outputs
    linked(connection_factory, submitted.request.command_id, event="b", work_version=1)
    linked(connection_factory, submitted.request.command_id, event="c", work_version=1)
    assert outcome_worker(links, work, publisher).run_once(limit=10) == 1
    assert outcome_worker(links, work, publisher).run_once(limit=10) == 0
    assert len(publisher.outputs) == 1
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone()[0]
            == 1
        )


def test_outcome_migration_replays_and_nonowner_tenant_policy_fails_closed(connection_factory):
    from uuid import uuid4

    from psycopg import errors, sql

    work, _, _ = service(connection_factory, decisions())
    submitted = work.submit(P, frame(command_id="outcome-rls").request)
    work.tick(P, submitted.request.command_id)
    work.tick(P, submitted.request.command_id)
    links, _, publisher = linked(connection_factory, submitted.request.command_id)
    assert outcome_worker(links, work, publisher).run_once(limit=1) == 1
    migration = Path("migrations/connector_runtime/066_whatsapp_workspace_outcomes.sql").read_text()
    role = "whatsapp_outcome_rls_" + uuid4().hex[:12]
    with connection_factory() as connection:
        before = connection.execute(
            "SELECT reply_payload FROM connector_runtime.whatsapp_workspace_outcomes"
        ).fetchall()
        connection.execute(migration)
        connection.execute(migration)
        assert (
            connection.execute(
                "SELECT reply_payload FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchall()
            == before
        )
    with connection_factory() as connection, connection.transaction(force_rollback=True):
        connection.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
        connection.execute(
            sql.SQL("GRANT USAGE ON SCHEMA connector_runtime TO {}").format(sql.Identifier(role))
        )
        connection.execute(
            sql.SQL(
                "GRANT SELECT,UPDATE ON connector_runtime.whatsapp_workspace_outcomes TO {}"
            ).format(sql.Identifier(role))
        )
        connection.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
        connection.execute("SELECT set_config('fyralis.tenant_id','',true)")
        assert (
            connection.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone()[0]
            == 0
        )
        connection.execute("SELECT set_config('fyralis.tenant_id','other-tenant',true)")
        assert (
            connection.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone()[0]
            == 0
        )
        connection.execute("SELECT set_config('fyralis.tenant_id',%s,true)", (str(P.tenant_id),))
        assert (
            connection.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone()[0]
            == 1
        )
        with pytest.raises(errors.InsufficientPrivilege), connection.transaction():
            connection.execute(
                "UPDATE connector_runtime.whatsapp_workspace_outcomes SET tenant_id='other-tenant'"
            )
    with connection_factory() as connection:
        assert (
            connection.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
            is None
        )


def test_foreign_principal_does_not_poll_or_suppress_another_private_origin(connection_factory):
    from fyralis.foundation import PrincipalId

    work, _, _ = service(connection_factory, decisions())
    submitted = work.submit(P, frame(command_id="outcome-private").request)
    work.tick(P, submitted.request.command_id)
    work.tick(P, submitted.request.command_id)
    links, _, publisher = linked(connection_factory, submitted.request.command_id)
    foreign = outcome_worker(links, work, publisher)
    foreign.principal = P.model_copy(update={"principal_id": PrincipalId("other")})
    with connection_factory() as connection:
        before = connection.execute(
            "SELECT workspace_outcome_polled_at FROM connector_runtime.whatsapp_product_questions"
        ).fetchall()
    assert foreign.run_once(limit=10) == 0 and not publisher.outputs
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT workspace_outcome_polled_at FROM connector_runtime.whatsapp_product_questions"
            ).fetchall()
            == before
        )
        assert (
            connection.execute(
                "SELECT count(*) FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchone()[0]
            == 0
        )
    assert outcome_worker(links, work, publisher).run_once(limit=1) == 1
