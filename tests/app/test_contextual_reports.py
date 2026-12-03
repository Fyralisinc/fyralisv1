"""Contextual factual reports traverse the ordinary HTTP/Evidence boundary."""

import asyncio

import httpx2 as httpx
import pytest

from fyralis.app import compose_runtime
from fyralis.app.goal_clarifications import HumanFeedbackRequest
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectKind
from fyralis.product.feedback import ProductFeedbackHttpApp
from fyralis.semantic_loop import goal_digest
from tests.capabilities.test_inquiry_loop import NoModel
from tests.retrieval.conftest import principal, register_object


@pytest.fixture
def reports(connection_factory, tenant, instant):
    actor = None

    def grant(p, owner):
        return GoalDeclarationGrant(actor_object_id=actor.object_id)

    app = compose_runtime(
        connection_factory,
        NoModel(),
        goal_clarification_authorizer=grant,
        capability_inquiry_authorizer=grant,
        clock=FrozenClock(instant),
    )
    actor = register_object(app.objects, tenant, "Operator", "operator", kind=ObjectKind.PERSON)
    first = register_object(app.objects, tenant, "Plant A", "plant-a", kind=ObjectKind.ORGANIZATION)
    second = register_object(
        app.objects, tenant, "Plant B", "plant-b", kind=ObjectKind.ORGANIZATION
    )
    subject = register_object(app.objects, tenant, "Line 2", "line-2", kind=ObjectKind.SYSTEM)
    viewer = principal(tenant)
    http = ProductFeedbackHttpApp(
        app.goal_clarifications,
        authenticate=lambda _: viewer,
        owner_object_ids=frozenset({first.object_id, second.object_id}),
    )
    return app, viewer, first, second, subject, http


def test_contextual_report_save_correction_replay_and_explicit_scope(reports, instant):
    app, viewer, first, second, subject, http = reports

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=http), base_url="http://test"
        ) as client:
            body = dict(
                command_id="explanation",
                text="I check the handover before starting Line 2.",
                owner_object_id=str(second.object_id),
                subject_object_ids=[str(subject.object_id)],
                occurred_at=instant.isoformat(),
            )
            saved = await client.post("/ask/feedback", json=body)
            assert saved.status_code == 201, saved.text
            identifier = saved.json()["evidence_id"]
            assert (await client.post("/ask/feedback", json=body)).json()[
                "evidence_id"
            ] == identifier
            assert (
                await client.post(
                    "/ask/feedback", json={**body, "owner_object_id": str(first.object_id)}
                )
            ).status_code == 409
            denied = await client.post(
                "/ask/feedback",
                json={**body, "command_id": "correct", "owner_object_id": "not-permitted"},
            )
            assert denied.status_code == 403
            correction = await client.post(
                "/ask/feedback",
                json={
                    **body,
                    "command_id": "correct",
                    "kind": "correction",
                    "text": "Correction: I check the maintenance handover, not just production.",
                    "corrects_evidence_id": identifier,
                },
            )
            assert correction.status_code == 201, correction.text
            item = app.evidence.get(viewer.tenant_id, correction.json()["evidence_id"], viewer)
            attrs = dict(item.candidate.attributes)
            assert attrs["corrects_evidence_id"] == identifier
            assert attrs["owner_object_id"] == str(second.object_id)
            assert str(subject.object_id) in attrs["subject_object_ids"]
            assert (
                app.evidence.get(viewer.tenant_id, identifier, viewer).candidate.content
                == body["text"]
            )

    asyncio.run(exercise())


def test_legacy_report_digest_stays_exact(reports):
    app, viewer, first, _, _, _ = reports
    legacy = dict(
        command_id="legacy",
        text="An observation",
        kind="update",
        goal_id=None,
        goal_version_id=None,
        context=None,
    )
    request = HumanFeedbackRequest.model_validate(legacy)
    receipt = app.goal_clarifications.submit_feedback(
        viewer, request, owner_object_ids=frozenset({first.object_id})
    )
    item = app.evidence.get(viewer.tenant_id, receipt["evidence_id"], viewer)
    assert dict(item.candidate.attributes)["feedback_request_digest"] == goal_digest(legacy)
    assert app.goal_clarifications.submit_feedback(
        viewer, request, owner_object_ids=frozenset({first.object_id})
    )["replayed"]


def test_context_options_uses_only_trusted_reporting_scopes(reports):
    from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp

    app, viewer, first, second, subject, _ = reports
    http = ProductHumanInquiryHttpApp(
        app.human_inquiries,
        authenticate=lambda _: viewer,
        report_owner_object_ids=frozenset({first.object_id}),
    )

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=http), base_url="http://test"
        ) as client:
            result = await client.get("/human-reports/context?q=Line")
            assert result.status_code == 200
            assert result.json()["owners"] == [
                {"object_id": str(first.object_id), "name": "Plant A"}
            ]
            assert str(second.object_id) not in str(result.json())
            assert result.json()["subjects"][0]["object_id"] == str(subject.object_id)

    asyncio.run(exercise())
