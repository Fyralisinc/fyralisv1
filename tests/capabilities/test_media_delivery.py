"""Finite delivery, original group integrity, correction and durable publication recovery."""

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_inquiry_qualification import CHECKS, source_files
from fyralis.app.media_contributions import MediaSubmission
from fyralis.app.media_worker import MediaContributionWorker
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.objects import ObjectKind
from tests.capabilities.test_human_inquiry_loop import HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, NoModel, observed
from tests.capabilities.test_media_inquiry_loop import GroupIntake
from tests.connectors.test_media_reading_core import (
    audio,
    image,
    pdf,
    FakeMediaTransport,
    FakeSpeechTransport,
)
from tests.retrieval.conftest import principal, register_object


def prepare(
    connection_factory,
    tenant,
    instant,
    tmp_path,
    files=None,
    caption="",
    submit=True,
    operation_grant=False,
):
    actors = {}
    learning = HumanLearning()
    reads = []

    def grant(p, owner):
        from fyralis.app import CapabilityOperationGrant

        grant_type = CapabilityOperationGrant if operation_grant else GoalDeclarationGrant
        return (
            grant_type(actor_object_id=actors[str(p.principal_id)])
            if str(p.principal_id) in actors
            else None
        )

    from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore

    app = compose_runtime(
        connection_factory,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=learning,
        semantic_config=CONFIG,
        capability_inquiry_authorizer=grant,
        clock=FrozenClock(instant),
        media_objects=InMemoryRawObjectStore(),
    )
    origin = principal(tenant)
    employee = origin.model_copy(update={"principal_id": PrincipalId("engineer")})
    company = register_object(app.objects, tenant, "Alpen", "company", kind=ObjectKind.ORGANIZATION)
    maya = register_object(app.objects, tenant, "Maya", "engineer", kind=ObjectKind.PERSON)
    actors[str(employee.principal_id)] = maya.object_id
    observed(
        app,
        origin,
        company,
        "Alpen: Maya implemented a release; approval was unknown.",
        "media-delivery-context",
        (maya,),
    )
    discovered = app.human_inquiries.discover(origin, "delivery-discovery")
    question = app.human_inquiries.get_question(employee, discovered.outcomes[0].seed_id)
    identifiers = []
    for index, data in enumerate(files or (audio(), image())):
        identifier = f"delivery-{index}"
        app.media.capture(employee, identifier, data, title="Alpen source")
        identifiers.append(identifier)
    request = MediaSubmission(
        command_id="delivery",
        kind="answer",
        caption=caption,
        upload_ids=tuple(identifiers),
        question_id=question.question_id,
        expected_revision=app.human_inquiries.card(employee, question.question_id)["revision"],
    )
    if submit:
        app.media.submit(employee, request)
    proof = tmp_path / "native-control.json"
    root = Path(__file__).resolve().parents[2]
    proof.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": source_files(root),
            }
        )
    )

    def reader(**kwargs):
        from fyralis.app.media_reading import CliMediaReader

        def speech(_):
            reads.append("speech")
            return {
                "units": [
                    {
                        "unit": 1,
                        "coverage": "limited",
                        "limitations": ["Authored native case"],
                        "fragments": [
                            {"kind": "text", "text": "Alpen: compatibility remains unconfirmed."}
                        ],
                    }
                ]
            }

        def visual(value):
            reads.append("visual")
            units = []
            for index, _ in enumerate(value["files"], 1):
                fragments = [
                    {
                        "kind": "text",
                        "text": f"Alpen: source page {index} reports a release constraint.",
                    }
                ]
                if len(value["files"]) == 1:
                    fragments = [
                        {"kind": "table", "text": "Alpen: build 17 passed; approval unknown."},
                        {"kind": "table", "text": "Alpen: Priya checks rollback owner."},
                    ]
                units.append(
                    {
                        "unit": index,
                        "coverage": "limited",
                        "limitations": ["Authored native case"],
                        "fragments": fragments,
                    }
                )
            return {"units": units}

        return CliMediaReader(
            transport=FakeMediaTransport(visual), speech=FakeSpeechTransport(speech), **kwargs
        )

    return SimpleNamespace(
        app=app,
        origin=origin,
        employee=employee,
        request=request,
        proof=proof,
        reader=reader,
        reads=reads,
        company=company,
        actors=actors,
        learning=learning,
    )


@pytest.mark.parametrize(
    "crash", ["after_interpretation", "after_document_publication", "after_publication_commit"]
)
def test_native_crash_recovery_reuses_saved_readings_and_publishes_group_once(
    connection_factory, tenant, instant, tmp_path, crash
):
    case = prepare(connection_factory, tenant, instant, tmp_path)
    fired = []

    def fail(stage):
        if stage == crash and not fired:
            fired.append(stage)
            raise RuntimeError("owned synthetic crash")

    worker = MediaContributionWorker(
        case.app.media,
        native_proof=case.proof,
        authorized=True,
        reader_factory=case.reader,
        after_stage=fail,
    )
    with pytest.raises(RuntimeError, match="owned synthetic"):
        worker.run_once(case.origin)
    with connection_factory() as c:
        count = c.execute("SELECT count(*) FROM evidence.document_revisions").fetchone()[0]
    assert count == (2 if crash == "after_publication_commit" else 0)
    result = MediaContributionWorker(
        case.app.media, native_proof=case.proof, authorized=True, reader_factory=case.reader
    ).run_once(case.origin)
    assert len(case.reads) == 2
    saved = case.app.media.status(case.employee, "delivery")
    assert saved.state == "published"
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM evidence.document_revisions").fetchone()[0] == 2
        assert c.execute("SELECT count(*) FROM evidence.document_route_outbox").fetchone()[0] == 2
    assert (
        MediaContributionWorker(
            case.app.media,
            native_proof=case.proof,
            authorized=True,
            reader_factory=lambda **kw: pytest.fail("duplicate perception"),
        ).run_once(case.origin)["items"]
        == []
    )


def test_all_twenty_media_sections_enter_one_native_batch(
    connection_factory, tenant, instant, tmp_path
):
    case = prepare(
        connection_factory, tenant, instant, tmp_path, files=(pdf(8), pdf(8), audio(), image())
    )
    worker = MediaContributionWorker(
        case.app.media, native_proof=case.proof, authorized=True, reader_factory=case.reader
    )
    assert worker.run_once(case.origin)["items"][0]["status"] == "published"
    saved = case.app.media.status(case.employee, "delivery")
    assert len(saved.evidence_ids) == 20
    intake = GroupIntake()
    runner = SharedIdentityBatchRunner(case.app, intake, CONFIG)
    case.app.human_inquiries.ingest_report(case.origin, saved.evidence_ids[0], runner=runner)
    with connection_factory() as c:
        rows = c.execute(
            "SELECT b.batch_id,count(*) FROM workflow_assimilation.batch_members m JOIN workflow_assimilation.batches b USING(tenant_id,batch_id) WHERE m.tenant_id=%s GROUP BY b.batch_id",
            (str(tenant),),
        ).fetchall()
    assert len(rows) == 1 and rows[0][1] == 20
    assert len(case.reads) == 4


def test_caption_and_media_use_one_group_without_changing_identity_admission(
    connection_factory, tenant, instant, tmp_path
):
    case = prepare(
        connection_factory,
        tenant,
        instant,
        tmp_path,
        caption="Alpen: this voice note and photo explain the same release.",
    )
    assert (
        MediaContributionWorker(
            case.app.media, native_proof=case.proof, authorized=True, reader_factory=case.reader
        ).run_once(case.origin)["items"][0]["status"]
        == "published"
    )
    saved = case.app.media.status(case.employee, "delivery")
    case.app.human_inquiries.ingest_report(
        case.origin,
        saved.evidence_ids[0],
        runner=SharedIdentityBatchRunner(case.app, GroupIntake(), CONFIG),
    )
    with connection_factory() as c:
        memberships = c.execute(
            "SELECT count(*) FROM workflow_assimilation.batch_members WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()[0]
    assert memberships == len(saved.evidence_ids)


@pytest.mark.parametrize("flaw", ["missing", "failed", "stale"])
def test_worker_source_gate_refuses_before_perception(
    connection_factory, tenant, instant, tmp_path, flaw
):
    case = prepare(connection_factory, tenant, instant, tmp_path)
    proof = json.loads(case.proof.read_text())
    if flaw == "missing":
        case.proof.unlink()
    else:
        if flaw == "failed":
            proof["checks"]["native_loop"] = False
        else:
            proof["source_files"]["src/fyralis/app/media_worker.py"] = "foreign"
        case.proof.write_text(json.dumps(proof))
    with pytest.raises(PermissionError):
        MediaContributionWorker(
            case.app.media, native_proof=case.proof, authorized=True, reader_factory=case.reader
        ).run_once(case.origin)
    assert case.reads == []
    assert case.app.media.status(case.employee, "delivery").state == "queued"


@pytest.mark.parametrize("failure", ["unknown_usage", "unreadable", "allowance"])
def test_reader_hold_preserves_originals_and_explicit_correction_or_permitted_continuation(
    connection_factory, tenant, instant, tmp_path, failure
):
    from fyralis.providers import ConversationAllowanceExceeded
    from fyralis.ingestion import MediaInterpretation

    case = prepare(connection_factory, tenant, instant, tmp_path)

    def bad_reader(**kwargs):
        reader = case.reader(**kwargs)
        read = reader.read

        def fault(occurrence, original):
            if failure == "allowance":
                raise ConversationAllowanceExceeded("before contact")
            value = read(occurrence, original).model_dump(mode="json")
            if failure == "unknown_usage":
                value["usage"]["input_tokens"] = None
            else:
                for unit in value["units"]:
                    unit.update(coverage="unreadable", fragments=[], limitations=["inaudible"])
            return MediaInterpretation.model_validate_json(json.dumps(value))

        reader.read = fault
        return reader

    done = MediaContributionWorker(
        case.app.media, native_proof=case.proof, authorized=True, reader_factory=bad_reader
    ).run_once(case.origin)
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM evidence.document_revisions").fetchone()[0] == 0
    if failure == "allowance":
        assert done["status"] == "bounded_stop" and case.reads == []
        assert (
            MediaContributionWorker(
                case.app.media, native_proof=case.proof, authorized=True, reader_factory=case.reader
            ).run_once(case.origin)["items"][0]["status"]
            == "published"
        )
    else:
        assert done["items"][0]["status"] == "blocked"
        count = len(case.reads)
        assert (
            MediaContributionWorker(
                case.app.media,
                native_proof=case.proof,
                authorized=True,
                reader_factory=lambda **kw: pytest.fail("blind retry"),
            ).run_once(case.origin)["items"]
            == []
        )
        corrected = case.request.model_copy(
            update={
                "command_id": "explicit-typed-correction",
                "upload_ids": (),
                "caption": "Alpen: typed clarification, approval remains unknown.",
                "corrects_submission_id": "delivery",
                "expected_revision": case.app.human_inquiries.card(
                    case.employee, case.request.question_id
                )["revision"],
            }
        )
        case.app.media.submit(case.employee, corrected)
        assert (
            MediaContributionWorker(
                case.app.media,
                native_proof=case.proof,
                authorized=True,
                reader_factory=lambda **kw: pytest.fail("typed correction requires no perception"),
            ).run_once(case.origin)["items"][0]["status"]
            == "published"
        )
        assert len(case.reads) == count
        assert case.app.media.original(case.employee, "delivery-0")[1] == audio()


@pytest.mark.parametrize("operation_grant", [False, True])
def test_media_report_uses_real_team_composition_and_preserves_human_attribution(
    connection_factory, tenant, instant, tmp_path, operation_grant
):
    from scripts.company_human_processing import TeamHumanProcessing, install_processing
    from scripts.serve_company_preview import compose_company_profile
    from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate
    from fyralis.app.runtime_settings import AutomationSettings
    from tests.retrieval.conftest import principal

    case = prepare(
        connection_factory, tenant, instant, tmp_path, submit=False, operation_grant=operation_grant
    )
    request = MediaSubmission(
        command_id="employee-report",
        kind="report",
        upload_ids=case.request.upload_ids,
        caption="Alpen: compatibility remains unknown.",
        owner_object_id=case.company.object_id,
    )
    case.app.media.submit(case.employee, request, owners=frozenset({case.company.object_id}))
    config = TeamHumanProcessing(
        principal=case.origin,
        owner_object_ids=frozenset({case.company.object_id}),
        automation=AutomationSettings(enabled=True, run_work=False),
        process_media=True,
    )
    if operation_grant:
        native = json.loads(case.proof.read_text())
        native.pop("source_files")
        native["installed_source_files"] = source_files(
            Path(__file__).resolve().parents[2], installed=True
        )
        case.proof.write_text(json.dumps(native))
    runtime, loop = install_processing(
        connection_factory,
        config,
        model=NoModel(),
        gate=HumanInquiryDispatchGate(
            case.proof, Path(__file__).resolve().parents[2], installed=operation_grant
        ),
        compose=compose_company_profile,
        record=lambda _: None,
        media_reader_factory=case.reader,
        human_inquiry_authorizer=case.app.human_inquiries._authorizer,
    )
    # Shared immutable originals are a dependency of the composed single-host store.
    runtime.media.objects = case.app.media.objects
    result = runtime.human_inquiry_worker.media_worker.run_once(case.origin)
    assert result["items"][0]["status"] == "published"
    saved = case.app.media.status(case.employee, "employee-report")
    author = case.app.evidence.get(tenant, saved.evidence_ids[0], case.employee)
    assert dict(author.candidate.attributes)["authenticated_principal_id"] == str(
        case.employee.principal_id
    )
    loop.close()
