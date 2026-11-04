"""Human-loop continuity at the native inquiry, identity/intake and request boundaries."""

import json
import os
import subprocess
import sys
from datetime import timedelta

import pytest

from fyralis.app.capability_inquiries import CapabilityHumanAnswer, CapabilityInquiryService
from fyralis.app.capability_request_work import RequestWorkCommand, RequestWorkEvidenceCommand
from fyralis.app.capability_requests import CapabilityReviewCommand
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.connectors import normalize_document
from fyralis.execution import WorkInput
from fyralis.foundation import PrincipalId, SourceInstanceId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import CapabilityReference
from tests.capabilities.test_inquiry_loop import observed
from tests.capabilities.test_operations_service import CONFIRMED, OperationalIntake
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.capabilities.test_request_work import assess, install
from tests.retrieval.conftest import evidence_ledger as evidence_ledger
from tests.retrieval.conftest import object_registry as object_registry
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_later_named_answer_learns_after_inquiry_resolution_without_reopening(operations_env):
    e = operations_env
    for number in range(65):
        observed(
            e.app,
            e.origin,
            e.owner,
            f"CementCo office notice number {number}.",
            f"unrelated-office-{number}",
        )
    request = assess(e, "closed-human-followup")
    original = request.assessment
    assert original.human_question.recipient_object_id == e.actors["Maya"].object_id
    intake = OperationalIntake()
    runner = SharedIdentityBatchRunner(e.app, intake, CONFIG)
    first = e.app.capability_inquiries.submit_answer(
        e.planner,
        CapabilityHumanAnswer(
            command_id="first-confirmation",
            question_id=original.question_id,
            response_text="CementCo: " + CONFIRMED + " Allocation and booking confirmed.",
        ),
    )
    completed = e.app.capability_inquiries.process_answer(
        e.origin, first.evidence_id, runner=runner
    )
    assert completed.assessment.status == "supported"
    assert completed.result.outcomes[0].disposition == "inquiry_resolved"
    calls = e.learning.calls, intake.calls
    first_replay = e.compose().capability_inquiries.process_answer(
        e.origin, first.evidence_id, runner=runner
    )
    assert first_replay.result.replayed and first_replay.assessment == completed.assessment
    assert (e.learning.calls, intake.calls) == calls

    with e.connection_factory() as c:
        closed = c.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (original.investigation_id,),
        ).fetchone()
    assert closed == ("resolved",)

    # The already-issued question is still the source's attribution/custody boundary.
    # A new report must not require reopening an already answered scientific inquiry.
    later = e.app.capability_inquiries.submit_answer(
        e.planner,
        CapabilityHumanAnswer(
            command_id="later-confirmation",
            question_id=original.question_id,
            response_text="CementCo: " + CONFIRMED + " Planner has rechecked the booking.",
        ),
    )
    learned = e.app.capability_inquiries.process_answer(e.origin, later.evidence_id, runner=runner)
    assert learned.assessment.status == "supported"
    assert learned.assessment.capability.version == completed.assessment.capability.version + 1
    frontier, _ = e.app.capability_inquiries._saved_requests(e.origin, learned.learning_run_id)
    assert frontier.capability_need.answer_evidence_id == later.evidence_id
    assert frontier.capability_need.resume_investigation_id is None
    assert (
        frontier.capability_need.requested_outcome
        == e.app.capability_requests._need(request).requested_outcome
    )
    with e.connection_factory() as c:
        assert (
            c.execute(
                "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
                (original.investigation_id,),
            ).fetchone()
            == closed
        )
    calls = e.learning.calls, intake.calls
    fresh = e.compose()
    replay = fresh.capability_inquiries.process_answer(
        e.origin, later.evidence_id, runner=SharedIdentityBatchRunner(fresh, intake, CONFIG)
    )
    assert replay.result.replayed and replay.assessment == learned.assessment
    assert (e.learning.calls, intake.calls) == calls


def test_capability_disclosure_checks_earlier_uncited_original_for_recipient(
    connection_factory, tenant, instant, evidence_ledger, object_registry
):
    """The top publication's own conversation prefix is part of disclosure authority."""

    class EarlierSourceModel(ScientificModel):
        def __init__(self):
            super().__init__()
            self.seed_count = 2
            self.published = None

        def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
            ids = select(self.discover_learning(request))
            assert len(ids) == 2
            for number, identifier in enumerate(ids):
                question = prepare(identifier)
                if number == 0:
                    source = question.read_source("https://docs.example/uncited-earlier")
                    assert source["evidence_ids"]
                question.explain("Bounded reports leave reliability unverified.")
                if number == 1:
                    receipt = question.publish_capabilities(
                        _publication(question.current()).model_dump(mode="json")
                    )
                    assert receipt["status"] == "published", receipt
                    self.published = question.current().capability_writes[-1]
                    question.explain("Publish only bounded reported work, not availability.")
                output = self.test_learning_hypothesis(question.current())
                question.submit(output)

    # Fine-grained named-document authority differs between same-compartment principals.
    # This source is never State support or discovery material, only an earlier native read.
    model = EarlierSourceModel()
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    origin = seed.principal
    recipient = origin.model_copy(update={"principal_id": PrincipalId("named-planner")})
    ledger = _ledger(connection_factory, tenant)
    entitlement = _entitlement(str(origin.principal_id))
    manifest = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, entitlement, document_key="uncited-earlier")),
        "uncited-earlier-revision",
    )
    retrieval = PostgresRetrieval(connection_factory)
    seed = seed.model_copy(
        update={"snapshot": retrieval.freeze_snapshot(tenant, origin, frontier.learning_run_id)}
    )
    result = loop.run_pass_with_tools(frontier, seed)
    assert result.status == "completed" and model.published is not None
    reference = CapabilityReference(
        capability_id=model.published.capability_id, version=model.published.version
    )
    with connection_factory() as c:
        context, prefix = c.execute(
            "SELECT context,conversation_prefix FROM semantic_runs.capability_publications "
            "WHERE tenant_id=%s AND records->0->>'capability_id'=%s",
            (str(tenant), reference.capability_id),
        ).fetchone()
    original_ids = {str(e.evidence_id) for e in manifest.inserted_evidence}
    assert any(identifier in json.dumps(prefix["questions"]) for identifier in original_ids)
    assert all(identifier not in json.dumps(context) for identifier in original_ids)
    assert all(identifier not in json.dumps(prefix["discovery"]) for identifier in original_ids)
    service = CapabilityInquiryService(
        connection_factory, loop=loop, retrieval=retrieval, evidence=evidence_ledger
    )
    assert loop.capabilities.get(origin, reference, review=False)
    assert all(
        evidence_ledger.get(tenant, e.evidence_id, recipient) is None
        for e in manifest.inserted_evidence
    )
    with pytest.raises(PermissionError, match=r"source.*inaccessible"):
        service.authorize_capability_disclosure(origin, recipient, reference)
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "uncited-earlier",
        _entitlement(
            str(origin.principal_id),
            str(recipient.principal_id),
            observed_at=entitlement.observed_at + timedelta(days=1),
        ),
        "allow-named-planner",
    )
    fresh = CapabilityInquiryService(
        connection_factory,
        loop=loop,
        retrieval=PostgresRetrieval(connection_factory),
        evidence=evidence_ledger,
    )
    fresh.authorize_capability_disclosure(origin, recipient, reference)
    assert loop.run_pass_with_tools(frontier, seed).replayed
    with connection_factory() as c:
        dsn = c.info.dsn
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json, sys
import psycopg
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.semantic_loop import CapabilityReference
class NoModel:
    def deliberate(self, *a, **k):
        raise AssertionError('No provider dispatch during cold disclosure')
    def run_learning_pass_with_tools(self, *a, **k):
        raise AssertionError('No provider dispatch during cold disclosure')
data = json.loads(sys.stdin.read())
def connect():
    return psycopg.connect(data['dsn'], options='-c default_transaction_read_only=on')
app = compose_runtime(connect, NoModel(), scientific_learning_model=NoModel())
origin = PrincipalContext.model_validate_json(json.dumps(data['origin']))
recipient = PrincipalContext.model_validate_json(json.dumps(data['recipient']))
reference = CapabilityReference.model_validate(data['reference'])
app.capability_inquiries.authorize_capability_disclosure(origin, recipient, reference)
print(app.capabilities.get(origin, reference, review=False).record.model_dump_json())
""",
        ],
        input=json.dumps(
            {
                "dsn": dsn,
                "origin": origin.model_dump(mode="json"),
                "recipient": recipient.model_dump(mode="json"),
                "reference": reference.model_dump(mode="json"),
            }
        ),
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTHONPATH": "src:.", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert child.returncode == 0, child.stderr
    assert json.loads(child.stdout) == loop.capabilities.get(
        origin, reference, review=False
    ).record.model_dump(mode="json")


def test_gap_work_stops_after_independent_answer_updates_capability_then_reassesses(operations_env):
    e = operations_env
    services, state, _, _ = install(e)
    record = assess(e, "independent-learning-work")
    bridge = e.app.capability_request_work
    frame = bridge.launch(
        e.planner,
        record.request_id,
        RequestWorkCommand(command_id="old-gap", expected_version=record.version, purpose="gap"),
    )
    item = bridge._context(frame, record.request_id)
    assert bridge.input_is_current(e.planner, item)
    intake = OperationalIntake()
    runner = SharedIdentityBatchRunner(e.app, intake, CONFIG)
    answer = e.app.capability_inquiries.submit_answer(
        e.planner,
        CapabilityHumanAnswer(
            command_id="independent-answer",
            question_id=record.assessment.question_id,
            response_text="CementCo: " + CONFIRMED + " Independent planner confirmation.",
        ),
    )
    learned = e.app.capability_inquiries.process_answer(e.origin, answer.evidence_id, runner=runner)
    assert learned.assessment.capability.version == 2
    assert e.app.capability_requests.get(e.planner, record.request_id) == record
    assert bridge.authorize_input(e.planner, item)  # History remains readable.
    assert not bridge.input_is_current(e.planner, item)
    with pytest.raises(PermissionError, match="Refresh current work inputs"):
        services["work"].tick(e.planner, frame.request.command_id)
    assert not state["calls"]
    assert services["work"].read(e.planner, frame.request.command_id).model_calls == 0
    current = e.app.capability_requests.assess(
        e.planner,
        record.request_id,
        CapabilityReviewCommand(
            command_id="reassess-updated-capability", expected_version=record.version
        ),
    ).request
    assert current.status == "ready" and current.assessment.assessment.capability.version == 2
    assert current.terms == record.terms and current.commitment is None
    calls = e.learning.calls, intake.calls
    assert (
        e.compose(work_factory=services["factory"]).capability_requests.get(
            e.planner, record.request_id
        )
        == current
    )
    assert (e.learning.calls, intake.calls) == calls


def test_work_answer_retries_saved_review_after_resolving_inquiry_and_access_restore(
    operations_env, monkeypatch
):
    e = operations_env
    _, _, inputs, _ = install(e)
    record = assess(e, "work-answer-restore")
    candidate = e.stock.candidate.model_copy(
        update={
            "source_item_key": "original-work-answer",
            "revision_key": "r1",
            "content": "CementCo: " + CONFIRMED + " Captured planner confirms allocation.",
            "author_locator": "person-object:" + str(e.actors["Maya"].object_id),
            "source_locator": "fixture://paper/original-work-answer",
        }
    )
    source = e.app.evidence.append_for_identity(candidate, "capture-work-answer-restore").evidence
    inputs.append(
        WorkInput(
            key="captured-answer",
            kind="evidence",
            reference=str(source.evidence_id),
            version=source.stable_payload_digest,
            content_json=json.dumps({"text": source.candidate.content}),
            access=source.candidate.access,
        )
    )
    frame = e.app.capability_request_work.launch(
        e.planner,
        record.request_id,
        RequestWorkCommand(
            command_id="gather-restored", expected_version=record.version, purpose="gap"
        ),
    )
    original_review = e.app.capability_inquiries.review
    revoke = True

    def review_then_withdraw(*args, **kwargs):
        nonlocal revoke
        review = original_review(*args, **kwargs)
        if revoke:
            revoke = False
            with e.connection_factory() as c:
                c.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                    "WHERE evidence_id=%s",
                    (str(source.evidence_id),),
                )
        return review

    monkeypatch.setattr(e.app.capability_inquiries, "review", review_then_withdraw)
    command = RequestWorkEvidenceCommand(
        command_id="learn-restored-work",
        expected_version=record.version,
        work_id=frame.request.command_id,
        evidence_id=source.evidence_id,
    )
    intake = OperationalIntake()
    runner = SharedIdentityBatchRunner(e.app, intake, CONFIG)
    with pytest.raises(PermissionError):
        e.app.capability_request_work.learn(e.planner, record.request_id, command, runner=runner)
    with e.connection_factory() as c:
        assert c.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (record.assessment.investigation_id,),
        ).fetchone() == ("resolved",)
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(source.evidence_id),),
        )
    calls = e.learning.calls, intake.calls
    assert e.app.capability_requests.get(e.planner, record.request_id) == record
    learned = e.app.capability_request_work.learn(
        e.planner, record.request_id, command, runner=runner
    ).request
    assert learned.status == "ready"
    assert learned.assessment.assessment.capability.version == 2
    assert learned.terms == record.terms and learned.commitment is None
    assert (e.learning.calls, intake.calls) == calls
    assert e.app.capability_request_work.learn(
        e.planner, record.request_id, command, runner=runner
    ).replayed
    assert (e.learning.calls, intake.calls) == calls
