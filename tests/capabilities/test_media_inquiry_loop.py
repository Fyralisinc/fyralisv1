"""Native source-to-inquiry/Ask/replay proof; authored model outputs, never paid providers."""

import asyncio
import json
from pathlib import Path

import httpx2 as httpx
import pytest

from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_inquiry_qualification import CHECKS, source_files, HumanInquiryDispatchGate
from fyralis.app.human_inquiry_worker import HumanInquiryWorker
from fyralis.app.media_worker import MediaContributionWorker
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.objects import ObjectKind
from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from fyralis.semantic_loop.capability_inquiries import HumanInquiryNeed
from tests.capabilities.test_human_inquiry_loop import HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, NoModel, AnswerIntake, observed
from tests.connectors.test_media_reading_core import (
    audio,
    image,
    FakeMediaTransport,
    FakeSpeechTransport,
)
from tests.retrieval.conftest import principal, register_object

VOICE = (
    "Alpen: a release compatibility check still needed a maintainer. It was not release approval."
)
PHOTO = "Alpen: rollback owner was Priya; build 17 passed. Release approval was not recorded."


class GroupIntake(AnswerIntake):
    company_name = "Alpen"

    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        from fyralis.semantic_loop import reconciliation_request

        packet = reconciliation_request(request, identity_pending=True)
        owner = next(
            o.object.token for o in packet.object_catalog if o.canonical_name == self.company_name
        )
        # Authored fixture starts with an identity-pending card; captions may already be bound.
        pending = next(
            card
            for card in sources
            if any(c.get("object") == owner for c in card["candidate_links"])
        )
        ordered = [pending, *(card for card in sources if card is not pending)]
        result = super().propose_atomic_joint_batch(
            request, ordered, search, lookup, current, **kwargs
        )
        if kwargs["repair_feedback"] is not None:
            return result
        template = result["identity_batch"]["sources"][0]
        result["identity_batch"]["sources"] = []
        import copy

        for card in sources:
            if not any(
                c.get("object") == owner for c in card["candidate_links"]
            ) or self.company_name not in str(card["passages"]):
                result["identity_batch"]["sources"].append(
                    {"source": card["source"], "decisions": {"proposals": []}}
                )
                continue
            row = copy.deepcopy(template)
            row["source"] = card["source"]
            row["decisions"]["proposals"][0]["mention"]["passage"] = card["passages"][0]["handle"]
            row["decisions"]["proposals"][0]["targets"] = [
                next(c["selector"] for c in card["candidate_links"] if c.get("object") == owner)
            ]
            result["identity_batch"]["sources"].append(row)
        if not result["response"]["objects"]:
            return result
        bases = [h.token for h in packet.trigger_evidence_handles]
        belief = result["response"]["objects"][0]["beliefs"][0]
        belief["basis_evidence_handles"] = bases
        belief["current_answer"] = "Machine-derived reports: " + " ".join(
            dict.fromkeys(
                e.content.rsplit("Derived text:", 1)[-1]
                for e in packet.evidence
                if e.handle.token in bases
            )
        )
        return result


def test_voice_photo_http_to_same_inquiry_ask_correction_and_model_blocked_restart(
    connection_factory, tenant, instant, tmp_path
):
    actors = {}
    learning = HumanLearning()
    calls = []

    class Reader:
        def deliberate(self, turn):
            items = [
                e
                for e in turn.context.visible_evidence
                if "/media/uploads/" in e.source_locator
                or "fyralis://inquiry-answers/" in e.source_locator
            ]
            assert items
            corrections = [e for e in items if "Correction:" in e.content]
            items = corrections or items
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="Maya reports: " + " ".join(e.content for e in items),
                                factual=True,
                                citation_handles=tuple(e.handle for e in items),
                            ),
                        ),
                        coverage_statement="Machine-derived employee account, not independently verified.",
                    ),
                )
            )

    def grant(p, owner):
        return (
            GoalDeclarationGrant(actor_object_id=actors[str(p.principal_id)])
            if str(p.principal_id) in actors
            else None
        )

    from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore

    objects = InMemoryRawObjectStore()

    def compose():
        return compose_runtime(
            connection_factory,
            Reader(),
            identity_model=NoModel(),
            scientific_learning_model=learning,
            semantic_config=CONFIG,
            capability_inquiry_authorizer=grant,
            clock=FrozenClock(instant),
            media_objects=objects,
        )

    app = compose()
    origin = principal(tenant)
    employee = origin.model_copy(update={"principal_id": PrincipalId("engineer")})
    company = register_object(app.objects, tenant, "Alpen", "company", kind=ObjectKind.ORGANIZATION)
    maya = register_object(app.objects, tenant, "Maya", "engineer", kind=ObjectKind.PERSON)
    actors[str(employee.principal_id)] = maya.object_id
    observed(
        app,
        origin,
        company,
        "Alpen: Maya implemented the release. The issue was complete before release.",
        "media-release-context",
        (maya,),
    )
    discovery = app.human_inquiries.discover(origin, "media-discovery")
    question = app.human_inquiries.get_question(employee, discovery.outcomes[0].seed_id)
    api = ProductHumanInquiryHttpApp(
        app.human_inquiries,
        authenticate=lambda h: employee if h.get("authorization") == "Bearer employee" else None,
    )

    async def save(command, corrects=None):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api),
            base_url="http://test",
            headers={"Authorization": "Bearer employee"},
        ) as client:
            for key, content in (("voice", audio()), ("photo", image())):
                response = await client.put(
                    f"/media/uploads/{command}-{key}",
                    content=content,
                    headers={"X-File-Name": "Alpen release"},
                )
                assert response.status_code == 200, response.text
            card = (await client.get("/human-questions/" + question.question_id)).json()
            payload = {
                "command_id": command,
                "kind": "answer",
                "question_id": question.question_id,
                "expected_revision": card["revision"],
                "upload_ids": [command + "-voice", command + "-photo"],
                **({"corrects_submission_id": corrects} if corrects else {}),
            }
            response = await client.post("/media/contributions", json=payload)
            assert response.status_code == 200, response.text
            assert response.json()["state"] == "queued" and response.json()["evidence_ids"] == []
            assert (
                await client.post("/media/contributions", json=payload)
            ).json() == response.json()
            assert (await client.get("/human-questions")).json()["items"] == []
            assert not calls and learning.calls == 1

    asyncio.run(save("media-answer"))
    root = Path(__file__).resolve().parents[2]
    proof = tmp_path / "native-control.json"
    proof.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": source_files(root),
            }
        )
    )

    def factory(**kwargs):
        def reading(request, text):
            calls.append(text)
            return {
                "units": [
                    {
                        "unit": 1,
                        "coverage": "limited",
                        "limitations": ["Authored native fixture"],
                        "fragments": [{"kind": "text", "text": text}],
                    }
                ]
            }

        from fyralis.app.media_reading import CliMediaReader

        return CliMediaReader(
            transport=FakeMediaTransport(lambda r: reading(r, PHOTO)),
            speech=FakeSpeechTransport(lambda r: reading(r, VOICE)),
            **kwargs,
        )

    worker = MediaContributionWorker(
        app.media, native_proof=proof, authorized=True, reader_factory=factory
    )
    assert worker.run_once(origin)["items"][0]["status"] == "published"
    saved = app.media.status(employee, "media-answer")
    assert len(saved.evidence_ids) >= 2 and len(calls) == 2
    intake = GroupIntake()
    runner = SharedIdentityBatchRunner(app, intake, CONFIG)
    human = HumanInquiryWorker(
        app.human_inquiries,
        runner,
        authorized=True,
        dispatch_gate=HumanInquiryDispatchGate(proof, root),
    )
    result = human.run_once(origin)
    assert result["items"][0]["status"] == "complete"
    review = app.media.status(employee, "media-answer")
    assert review.understanding_state == "complete"
    assert all(i["investigation_id"] == question.investigation_id for i in review.current)
    assert any("compatibility check" in str(p) for p in learning.contexts[-1].source_read_pages)
    assert any("Priya" in str(p) for p in learning.contexts[-1].source_read_pages)
    assert learning.calls == 2
    assert learning.contexts[-1].human_need.answered_question == question.question
    assert len(learning.contexts[-1].source_read_pages) >= 2
    from fyralis.answering import QuestionRequest
    from fyralis.foundation import RunId, EvidenceId

    read_request = QuestionRequest(
        tenant_id=tenant,
        principal=origin,
        question_run_id=RunId("media-cited-read"),
        question="What still needed to happen before release?",
        context_evidence_ids=saved.evidence_ids,
        context_object_ids=(company.object_id,),
    )
    released = app.answering.ask_with_receipt(read_request)
    answer = released.answer
    assert "compatibility check" in answer.rendered_text and "Priya" in answer.rendered_text
    citations = tuple(c for segment in answer.segments for c in segment.citations)
    assert set(saved.evidence_ids) <= {c.evidence_id for c in citations}
    for upload in saved.uploads:
        assert app.media.original(origin, upload.upload_id)[1] in (audio(), image())
    # Revoke/restore through the real immutable document entitlement interface.
    from fyralis.evidence import DocumentEntitlement, EntitlementCapability

    photo = app.evidence.get(tenant, saved.evidence_ids[-1], origin)
    document_key = dict(photo.candidate.attributes)["document_key"]
    app.evidence.append_document_entitlement(
        tenant,
        photo.candidate.source_instance_id,
        document_key,
        DocumentEntitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=instant + __import__("datetime").timedelta(seconds=1),
        ),
        "media-acl-withdraw",
    )
    assert app.evidence.get(tenant, photo.evidence_id, origin) is None
    with pytest.raises(PermissionError):
        app.media.original(origin, saved.uploads[0].upload_id)
    with pytest.raises(
        __import__("fyralis.answering", fromlist=["QuestionNotAnswered"]).QuestionNotAnswered
    ):
        app.answering.reauthorize(origin, released, require_current_coverage=False)
    app.evidence.append_document_entitlement(
        tenant,
        photo.candidate.source_instance_id,
        document_key,
        DocumentEntitlement(
            capability=EntitlementCapability.COARSE_ORGANIZATION,
            tenant_visible=True,
            observed_at=instant + __import__("datetime").timedelta(seconds=2),
        ),
        "media-acl-restore",
    )
    app.answering.reauthorize(origin, released, require_current_coverage=False)
    correction_text = "Alpen: Correction: the compatibility check was completed by Priya; release approval is still unknown."
    before_correction = (len(calls), learning.calls)

    async def correct():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api),
            base_url="http://test",
            headers={"Authorization": "Bearer employee"},
        ) as client:
            card = (await client.get("/human-questions/" + question.question_id)).json()
            response = await client.post(
                "/media/contributions",
                json={
                    "command_id": "media-correction",
                    "kind": "answer",
                    "question_id": question.question_id,
                    "expected_revision": card["revision"],
                    "upload_ids": [],
                    "caption": correction_text,
                    "corrects_submission_id": "media-answer",
                },
            )
            assert response.status_code == 200, response.text
            assert response.json()["evidence_ids"] == [] and response.json()["state"] == "queued"

    asyncio.run(correct())
    assert before_correction == (len(calls), learning.calls)
    assert worker.run_once(origin)["items"][0]["status"] == "published"
    assert len(calls) == 2  # Typed clarification needs no repeat perception.
    assert human.run_once(origin)["items"][0]["status"] == "complete"
    corrected = app.media.status(employee, "media-correction")
    assert learning.contexts[-1].human_need.answered_question == question.question
    assert corrected.understanding_state == "complete"
    assert any(correction_text in i["working_state"] for i in corrected.current)
    assert all(i["investigation_id"] == question.investigation_id for i in corrected.current)
    corrected_answer = app.answering.ask(
        QuestionRequest(
            tenant_id=tenant,
            principal=origin,
            question_run_id=RunId("media-corrected-read"),
            question="What is the corrected release account?",
            context_evidence_ids=corrected.evidence_ids,
            context_object_ids=(company.object_id,),
        )
    )
    assert correction_text in corrected_answer.rendered_text
    assert len(calls) == 2 and learning.calls == 3

    # Durable worker replay cannot dispatch either reader or Learning again.
    app = compose()
    before = (len(calls), learning.calls, intake.calls)
    assert (
        MediaContributionWorker(
            app.media,
            native_proof=proof,
            authorized=True,
            reader_factory=lambda **kw: pytest.fail("repeated perception"),
        ).run_once(origin)["items"]
        == []
    )
    assert (
        HumanInquiryWorker(
            app.human_inquiries,
            SharedIdentityBatchRunner(app, NoModel(), CONFIG),
            authorized=True,
            dispatch_gate=HumanInquiryDispatchGate(proof, root),
        ).run_once(origin)["items"]
        == []
    )
    assert (len(calls), learning.calls, intake.calls) == before
