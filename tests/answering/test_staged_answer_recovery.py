"""Durable staged direct reads resume with the same current authority as saved reads."""

import asyncio
import json
from contextlib import contextmanager

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from fyralis.product.ask import ProductAskHttpApp
from tests.retrieval.conftest import principal, register_object
from tests.support.semantic_loop_state_discovery import seed


class HostLost(BaseException):
    """Injected loss after durable answer staging, outside ordinary failure settlement."""


class NoProvider:
    def deliberate(self, request):
        raise AssertionError("Direct saved/current reads cannot invoke a provider")


def interrupt_after_staging(connect):
    armed = True

    class Connection:
        def __init__(self, value):
            self.value = value

        def __getattr__(self, name):
            return getattr(self.value, name)

        def execute(self, statement, *args, **kwargs):
            nonlocal armed
            if armed and statement.startswith(
                "SELECT status FROM semantic_runs.product_ask_requests"
            ):
                armed = False
                raise HostLost("Host disappeared after staged answer commit")
            return self.value.execute(statement, *args, **kwargs)

    @contextmanager
    def interrupted():
        with connect() as value:
            yield Connection(value)

    return interrupted


def test_durable_direct_answer_current_resume_revocation_restore_and_stale_state(
    connection_factory, tenant, instant, record_property
):
    with connection_factory() as connection:
        database, oid = connection.execute(
            "SELECT current_database(),oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    assert database.startswith("fyralis_test_")
    record_property("owned_database", database)
    record_property("owned_database_oid", str(oid))
    viewer = principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    owner = register_object(registry, tenant, "Vega", "vega-recovery")
    text = "Vega owns release review; compatibility and capacity remain unknown."
    support = seed(connection_factory, ledger, registry, tenant, owner, text)
    version = f"{owner.object_id}-role-v1"

    def service():
        return compose_runtime(connection_factory, NoProvider()).answering

    def stage(key):
        answering = service()
        store = PostgresProductRequests(interrupt_after_staging(connection_factory))
        request = QuestionRequest(
            tenant_id=tenant,
            principal=viewer,
            question_run_id=RunId("staged-" + key),
            question="delivery responsibility",
        )
        store.submit(request, "a" * 64, version)
        with pytest.raises(HostLost, match="after staged answer"):
            store.run(answering, viewer, str(request.question_run_id), lookup_only=True)
        row = PostgresProductRequests(connection_factory).read(viewer, str(request.question_run_id))
        assert row["status"] == "running" and row["answer"] is not None
        assert row["release_receipt"] is None
        return request

    current = stage("current")
    answering = service()  # cold service, store and connection after interruption
    store = answering.product_requests
    answer = store.run(answering, viewer, str(current.question_run_id), lookup_only=True)
    assert answer is not None and answer.segments[0].text == text
    row = store.read(viewer, str(current.question_run_id))
    assert row["status"] == "completed" and row["release_receipt"] is None
    assert store.answer(answering, viewer, row).segments == answer.segments
    assert store.run(answering, viewer, str(current.question_run_id)) is None
    messages = []

    async def send(message):
        messages.append(message)

    asyncio.run(
        ProductAskHttpApp(answering, authenticate=lambda _: viewer)._request_response(
            send, viewer, row
        )
    )
    assert messages[0]["status"] == 200
    assert "compatibility and capacity remain unknown" in json.loads(messages[-1]["body"])["answer"]

    revoked = stage("revoked")
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(support.evidence_id),),
        )
    answering = service()
    store = answering.product_requests
    assert store.run(answering, viewer, str(revoked.question_run_id), lookup_only=True) is None
    denied = store.read(viewer, str(revoked.question_run_id))
    assert denied["status"] == "failed" and denied["answer"] is not None
    with pytest.raises(QuestionNotAnswered, match="no longer current or accessible"):
        store.answer(answering, viewer, row)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(support.evidence_id),),
        )
    assert service().product_requests.answer(service(), viewer, row).segments == answer.segments
    restored = stage("restored")
    answering = service()
    restored_answer = answering.product_requests.run(
        answering, viewer, str(restored.question_run_id), lookup_only=True
    )
    assert restored_answer.segments[0].text == answer.segments[0].text
    assert tuple(c.evidence_id for c in restored_answer.segments[0].citations) == (
        tuple(c.evidence_id for c in answer.segments[0].citations)
    )
    # A rejected interrupted request is retained as failed; restoration never silently resets it.
    assert store.read(viewer, str(revoked.question_run_id))["status"] == "failed"

    stale = stage("stale")
    updated = "Vega owns only scope review; capacity remains unknown pending a dated schedule."
    seed(connection_factory, ledger, registry, tenant, owner, updated, version=2)
    answering = service()
    assert (
        answering.product_requests.run(
            answering, viewer, str(stale.question_run_id), lookup_only=True
        )
        is None
    )
    assert answering.product_requests.read(viewer, str(stale.question_run_id))["status"] == "failed"
    fresh = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("fresh-after-revision"),
        question="delivery responsibility",
    )
    answering.product_requests.submit(fresh, "b" * 64, None)
    result = answering.product_requests.run(answering, viewer, str(fresh.question_run_id))
    assert result.segments[0].text == updated and result.state_entry_version_id.endswith("-v2")
