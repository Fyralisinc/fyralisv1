"""Provider-free native workflow; operational declarations never substitute for physical proof."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from fyralis.app import compose_runtime
from fyralis.app.capability_requests import (
    CapabilityOperationGrant,
    CapabilityReplyCommand,
    CapabilityReviewCommand,
)
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import PrincipalId, RunId
from fyralis.objects import ObjectKind
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport
from fyralis.semantic_loop import RunCapability
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityEpisode,
    CapabilityGrounding,
    CapabilityPublication,
    CapabilityReference,
)
from fyralis.semantic_loop.capability_inquiries import (
    CapabilityHumanQuestion,
    CapabilityRequestAssessment,
)
from fyralis.semantic_loop.capability_operations import (
    AcceptanceInput,
    CapabilityOperationCommand,
    CapabilityRequestConflict,
    CapabilityRequestTerms,
    CommitmentInput,
    CreateCapabilityRequest,
    DeliveryReportInput,
    ResourceWindow,
)
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningSeedProposal,
    NativeLearningPassOutcome,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedOutcome,
    ScientificLearningSeedRequest,
)
from tests.capabilities.test_inquiry_loop import (
    COMPANY,
    ROLE,
    AnswerIntake,
    PlantLearning,
    observed,
)
from tests.retrieval.conftest import principal, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.semantic_loop_native_learning_effect import capability_review

CONFIRMED = "All execution conditions confirmed."
DELIVERED = "Shipment complete: 120 tonnes delivered, grade release and destination checked."


class OperationalIntake(AnswerIntake):
    """Correct repeated-name locators through the native feedback, preserving attribution."""

    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        feedback = kwargs.get("repair_feedback")
        if feedback and feedback["code"] == "identity_rejected":
            self.calls += 1
            result = json.loads(json.dumps(feedback["rejected_proposal"]))
            for issue in feedback["issues"]:
                selected = result
                for key in issue["path"]:
                    selected = selected[key]
                selected["occurrence"] = 1
            return result
        result = super().propose_atomic_joint_batch(
            request, sources, search, lookup, current, **kwargs
        )
        for obj in result["response"].get("objects", []):
            for belief in obj.get("beliefs", []):
                text = belief["current_answer"]
                if text.startswith("Maya reports: "):
                    belief["current_answer"] = (
                        "Authenticated source reports: " + text[len("Maya reports: ") :]
                    )
                belief["stable_question"] = (
                    "What did this authenticated operational source report? " + str(self.calls)
                )
        return result


class OperationsLearning(PlantLearning):
    """Authored semantics through the actual native issuance/publication/settlement boundary."""

    supports_identity_selectors = True
    supports_atomic_joint_submission = True

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        if request.capability_need is None:
            return super().run_learning_pass_with_tools(request, select, prepare, **options)
        self.calls += 1
        inquiry = next(
            (
                i
                for i in request.resumable_investigations
                if i.investigation_id == request.capability_need.resume_investigation_id
            ),
            None,
        )
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=inquiry.question
                        if inquiry
                        else "Can CementCo fulfill this exact dispatch request?",
                        why_useful="A real commitment needs stock, loading and quality "
                        "conditions, not broad benefits.",
                        focus_object_ids=inquiry.focus_object_ids
                        if inquiry
                        else tuple(sorted({e.object_id for e in request.frontier_entries})),
                        source_entry_version_ids=tuple(
                            e.entry_version_id for e in request.frontier_entries
                        ),
                        resume_investigation_id=inquiry.investigation_id if inquiry else None,
                    ),
                )
            )
        )
        q = prepare(ids[0])
        q.read_capabilities({})
        entries = {e.entry_version_id: e for t in q.current().trajectories for e in t.entries}
        ready = any(CONFIRMED in e.statement for e in entries.values())
        delivery = next((e for e in entries.values() if DELIVERED in e.statement), None)
        current = max((v.record for v in q.current().capability_context), key=lambda r: r.version)
        owner = current.provider_object_id
        role = next(e for e in entries.values() if e.statement == ROLE)
        relevant = delivery or next((e for e in entries.values() if CONFIRMED in e.statement), role)
        quote = DELIVERED if delivery else CONFIRMED if ready else role.statement
        ref = LearningObservation(entry_version_id=relevant.entry_version_id, quote=quote)
        q.explain(
            "Authored mechanical qualification: exact human reports support bounded conditions; "
            "acceptance and reported performance are not independent measurements."
        )
        if delivery:
            publication = CapabilityPublication(
                command_id="reported-delivery",
                changes=(
                    CapabilityChange(
                        key="dispatch",
                        operation="episode",
                        capability_id=current.capability_id,
                        expected_version=current.version,
                        provider_object_id=owner,
                        episode=CapabilityEpisode(
                            key="request-delivery",
                            summary="Attributed dispatch report, not audited performance.",
                            step_status={"dispatch": "reported_done"},
                            support=(ref,),
                        ),
                    ),
                ),
            )
            q.publish_capabilities(publication.model_dump(mode="json"))
        elif ready and request.capability_need.answer_evidence_id:
            definition = current.definition.model_copy(
                update={"conditions": ("Planner confirmed this request allocation and booking.",)}
            )
            q.publish_capabilities(
                CapabilityPublication(
                    command_id="confirmed-conditions",
                    changes=(
                        CapabilityChange(
                            key="dispatch",
                            operation="revise",
                            capability_id=current.capability_id,
                            expected_version=current.version,
                            provider_object_id=owner,
                            definition=definition,
                            assessment=CapabilityGrounding(
                                basis="reported_practice",
                                scope="Current attributed planner confirmation",
                                observations=(ref,),
                                limits=("Not independent performance verification",),
                            ),
                        ),
                    ),
                ).model_dump(mode="json")
            )
        q.explain(
            "Current request conditions are confirmed by an attributed planner response."
            if ready
            else "Current request allocation and loading remain unconfirmed; ask the named planner."
        )
        current = max((v.record for v in q.current().capability_context), key=lambda r: r.version)
        assessment = CapabilityRequestAssessment(
            capability=CapabilityReference(
                capability_id=current.capability_id, version=current.version
            ),
            status="supported" if ready else "unknown",
            summary="Attributed conditions support these request terms."
            if ready
            else "Ask the planner for exact allocation.",
            missing_conditions=() if ready else ("Allocation and booking confirmation",),
            observations=(ref,),
        )
        effect = {
            "decision": "resolve_investigation"
            if ready and q.current().investigation
            else "no_candidate"
            if ready
            else "investigation",
            "reason": "Authored request-specific mechanics; no new scientific generalization.",
            "capability_review": capability_review(q.current()).model_dump(mode="json"),
            "request_assessment": assessment.model_dump(mode="json"),
        }
        if effect["decision"] != "no_candidate":
            effect["observations"] = [ref.model_dump(mode="json")]
        if not ready:
            effect.update(
                next_needed="Obtain request-bound allocation, stock, loading and quality "
                "confirmation.",
                related_entry_version_ids=[],
                novelty_reason="No issued inquiry answers these request terms.",
                human_question=CapabilityHumanQuestion(
                    question="Can you confirm allocation and booking for this request?",
                    condition="Allocation and booking confirmation",
                    recipient_object_id=role.object_id,
                    routing_reason="Named planner responsibility",
                    value={
                        "expected_understanding": "Whether allocation and booking cover this request's exact terms.",
                        "why_it_matters": "Separate a generally available capability from a fulfillable commitment.",
                        "why_ask_now": "The named planner can confirm the missing request-specific conditions before commitment.",
                    },
                    routing_observations=(
                        LearningObservation(
                            entry_version_id=role.entry_version_id, quote=role.statement
                        ),
                    ),
                ).model_dump(mode="json"),
            )
        effect["request_assessment"].pop("capability")
        if q.current().capability_writes:
            effect.pop("capability_review")
        output, issues = decode_learning_effect({"result": effect}, q.current())
        assert not issues, issues
        receipt = q.submit(output)
        if receipt["status"] == "needs_inquiry_review":
            q.lookup_investigations(
                {"question": ids[0], "resolution_need": "Request-bound stock allocation"}
            )
            receipt = q.submit(output)
        assert receipt["status"] == "accepted", receipt


class Clock:
    def __init__(self, at):
        self.at = at

    def now(self):
        return self.at


@pytest.fixture
def operations_env(connection_factory, tenant, instant, monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("Physical provider/process is forbidden")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(OpenAIEmbeddingTransport, "embed", forbidden)
    clock = Clock(instant)
    learning = OperationsLearning()
    actors = {}
    grants = {}
    providers = set()
    origin = principal(tenant)
    planner = origin.model_copy(update={"principal_id": PrincipalId("planner")})
    loader = origin.model_copy(update={"principal_id": PrincipalId("loader")})
    acceptor = origin.model_copy(update={"principal_id": PrincipalId("acceptor")})

    def compose(**options):
        return compose_runtime(
            connection_factory,
            NoModel(),
            identity_model=NoModel(),
            scientific_learning_model=learning,
            semantic_config=CONFIG,
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            clock=clock,
            capability_operation_learning_principal=origin,
            capability_operation_authorizer=lambda p, o: (
                grants.get(str(p.principal_id)) if o in providers else None
            ),
            **options,
        )

    app = compose()
    owner = register_object(app.objects, tenant, "CementCo", "plant", kind=ObjectKind.ORGANIZATION)
    providers.add(owner.object_id)
    for key in ["customer", "Maya", "loader", "acceptor"]:
        actors[key] = register_object(app.objects, tenant, key, key, kind=ObjectKind.PERSON)
    bay = register_object(app.objects, tenant, "Loading bay 1", "bay", kind=ObjectKind.OTHER)
    for person, actor, roles in [
        (origin, "customer", {"request"}),
        (planner, "Maya", {"plan"}),
        (loader, "loader", {"execute"}),
        (acceptor, "acceptor", {"accept"}),
    ]:
        grants[str(person.principal_id)] = CapabilityOperationGrant(
            actor_object_id=actors[actor].object_id,
            roles=frozenset(roles),
            resource_object_ids=frozenset({bay.object_id}) if "plan" in roles else frozenset(),
        )
    stock, _ = observed(app, origin, owner, COMPANY, "stock", (actors["Maya"],))
    private, ctx = observed(app, origin, actors["Maya"], ROLE, "role")
    learning.check_current = lambda: app.capabilities.get(
        origin,
        CapabilityReference(
            capability_id=learning.record.capability_id, version=learning.record.version
        ),
    )
    app.scientific_learning_loop.run_pass_with_tools(
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            principal=origin,
            learning_run_id=RunId("operations-baseline"),
            learning_scope="company",
        ),
        ScientificLearningSeedRequest(
            tenant_id=tenant, principal=origin, learning_scope="company", snapshot=ctx.snapshot
        ),
    )
    terms = CapabilityRequestTerms(
        capability=CapabilityReference(capability_id=learning.record.capability_id, version=1),
        provider_object_id=owner.object_id,
        outcome="Dispatch CementCo cement for this customer",
        quantity=Decimal("120"),
        unit="tonne",
        destination="Customer gate A",
        specification="Grade43 sealed bags",
        deliver_by=instant + timedelta(days=1),
        acceptance_criteria=("Weighbridge quantity", "Grade release"),
    )
    return SimpleNamespace(
        app=app,
        clock=clock,
        learning=learning,
        actors=actors,
        grants=grants,
        origin=origin,
        planner=planner,
        loader=loader,
        acceptor=acceptor,
        owner=owner,
        bay=bay,
        stock=stock,
        private=private,
        terms=terms,
        compose=compose,
        connection_factory=connection_factory,
        tenant=tenant,
        instant=instant,
    )


def test_request_gap_answer_commit_execution_acceptance_and_learning(operations_env):
    app = operations_env.app
    clock = operations_env.clock
    learning = operations_env.learning
    actors = operations_env.actors
    grants = operations_env.grants
    origin = operations_env.origin
    planner = operations_env.planner
    loader = operations_env.loader
    acceptor = operations_env.acceptor
    bay = operations_env.bay
    stock = operations_env.stock
    private = operations_env.private
    terms = operations_env.terms
    compose = operations_env.compose
    connection_factory = operations_env.connection_factory
    instant = operations_env.instant
    create = CreateCapabilityRequest(command_id="request-120", terms=terms)
    receipt = app.capability_requests.create(origin, create)
    r = receipt.request
    assert app.capability_requests.create(origin, create).replayed
    with pytest.raises(CapabilityRequestConflict, match="payload changed"):
        app.capability_requests.create(
            origin,
            create.model_copy(
                update={"terms": terms.model_copy(update={"quantity": Decimal("121")})}
            ),
        )
    rid = r.request_id
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] WHERE "
            "evidence_id=%s",
            (str(private.evidence_id),),
        )
    with pytest.raises(PermissionError):
        app.capability_requests.get(planner, rid)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(private.evidence_id),),
        )
    assert app.capability_requests.get(planner, rid) == r
    r = app.capability_requests.assess(
        planner, rid, CapabilityReviewCommand(command_id="review", expected_version=r.version)
    ).request
    assert (
        r.status == "needs_information"
        and r.assessment.human_question.recipient_object_id == actors["Maya"].object_id
    )
    intake = OperationalIntake()
    runner = SharedIdentityBatchRunner(app, intake, CONFIG)
    answer = CapabilityReplyCommand(
        command_id="planner-answer",
        expected_version=r.version,
        response_text="CementCo: " + CONFIRMED + " 120 tonnes are unallocated for this request; "
        "maintenance is complete, loading/transport are booked and the grade is released.",
    )
    planner_grant = grants[str(planner.principal_id)]
    grants[str(planner.principal_id)] = planner_grant.model_copy(
        update={"roles": frozenset({"execute"})}
    )
    r = app.capability_requests.answer(planner, rid, answer, runner=runner).request
    assert r.status == "ready" and r.assessment.assessment.capability.version == 2
    calls = (learning.calls, intake.calls)
    assert app.capability_requests.answer(planner, rid, answer, runner=runner).replayed
    assert calls == (learning.calls, intake.calls)
    grants[str(planner.principal_id)] = planner_grant
    commit = CommitmentInput(
        assessment_run_id=r.assessment.learning_run_id,
        capability=r.assessment.assessment.capability,
        promised_by=instant + timedelta(hours=20),
        reservation_reference="Paper reservation31",
        inventory_evidence_ids=(stock.evidence_id,),
        resources=(
            ResourceWindow(
                resource_object_id=bay.object_id,
                starts_at=instant + timedelta(hours=2),
                ends_at=instant + timedelta(hours=3),
            ),
        ),
    )

    def op(person, action, **payload):
        nonlocal r
        cmd = CapabilityOperationCommand(
            command_id=f"{action}-{r.version}", expected_version=r.version, action=action, **payload
        )
        r = app.capability_requests.operate(person, rid, cmd).request
        return cmd

    with pytest.raises(PermissionError):
        op(loader, "commit", commitment=commit)
    committed_command = op(planner, "commit", commitment=commit)
    assert app.capability_requests.operate(planner, rid, committed_command).replayed
    op(loader, "start")
    clock.at = instant + timedelta(hours=5)
    report = DeliveryReportInput(
        quantity=Decimal("120"),
        unit="tonne",
        observed_at=instant + timedelta(hours=4),
        completed=True,
        note="CementCo: " + DELIVERED,
        source_evidence_ids=(stock.evidence_id,),
    )
    op(loader, "report", report=report)
    report_id = r.report.evidence_id
    with pytest.raises(PermissionError):
        op(
            loader,
            "accept",
            acceptance=AcceptanceInput(
                report_evidence_id=report_id,
                confirmed_criteria=r.terms.acceptance_criteria,
                destination_confirmed=True,
                specification_confirmed=True,
                note="Checked",
            ),
        )
    op(
        acceptor,
        "accept",
        acceptance=AcceptanceInput(
            report_evidence_id=report_id,
            confirmed_criteria=r.terms.acceptance_criteria,
            destination_confirmed=True,
            specification_confirmed=True,
            note="Customer ticket and quality release checked.",
        ),
    )
    assert r.status == "fulfilled" and r.acceptance.actor_object_id == actors["acceptor"].object_id
    learned = CapabilityReviewCommand(
        command_id="learn-delivery", expected_version=r.version, evidence_id=report_id
    )
    r = app.capability_requests.learn(planner, rid, learned, runner=runner).request
    assert r.status == "fulfilled" and r.feedback.assessment.capability.version == 3
    calls = (learning.calls, intake.calls)
    assert app.capability_requests.learn(planner, rid, learned, runner=runner).replayed
    assert calls == (learning.calls, intake.calls)
    saved = app.capability_requests.history(planner, rid)
    assert len(saved) == r.version and saved[0].terms == terms
    grants.pop(str(loader.principal_id))
    with pytest.raises(PermissionError):
        app.capability_requests.get(loader, rid)
    restored = compose()
    assert restored.capability_requests.get(acceptor, rid) == r


def test_concurrent_commitments_reject_one_booking_then_correct_it_and_reconfirm_changed_inputs(
    operations_env,
):
    e = operations_env
    app = e.app
    observed(
        app,
        e.origin,
        e.owner,
        "Maya confirms CementCo: "
        + CONFIRMED
        + " 240 tonnes are unallocated for two 120 tonne dispatches, with grade release "
        "and carriers confirmed.",
        "two-orders-stock",
        (e.actors["Maya"],),
    )
    requests = []
    for i in range(2):
        r = app.capability_requests.create(
            e.origin, CreateCapabilityRequest(command_id=f"order-{i}", terms=e.terms)
        ).request
        r = app.capability_requests.assess(
            e.planner,
            r.request_id,
            CapabilityReviewCommand(command_id=f"assess-{i}", expected_version=r.version),
        ).request
        requests.append(r)

    def draft(r, i, start=2):
        return CapabilityOperationCommand(
            command_id=f"commit-{i}-{start}",
            expected_version=r.version,
            action="commit",
            commitment=CommitmentInput(
                assessment_run_id=r.assessment.learning_run_id,
                capability=r.assessment.assessment.capability,
                promised_by=e.instant + timedelta(hours=20),
                reservation_reference=f"Allocation-{i}",
                inventory_evidence_ids=(e.stock.evidence_id,),
                resources=(
                    ResourceWindow(
                        resource_object_id=e.bay.object_id,
                        starts_at=e.instant + timedelta(hours=start),
                        ends_at=e.instant + timedelta(hours=start + 1),
                    ),
                ),
            ),
        )

    def race(i):
        try:
            return app.capability_requests.operate(
                e.planner, requests[i].request_id, draft(requests[i], i)
            )
        except CapabilityRequestConflict as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(race, range(2)))
    assert sum(isinstance(r, CapabilityRequestConflict) for r in results) == 1
    loser = next(i for i, r in enumerate(results) if isinstance(r, CapabilityRequestConflict))
    with e.connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.capability_request_versions WHERE action='commit'"
        ).fetchone() == (1,)
    correction = app.capability_requests.operate(
        e.planner, requests[loser].request_id, draft(requests[loser], loser, start=4)
    )
    r = correction.request
    _changed, _ = observed(
        app,
        e.origin,
        e.owner,
        "Maya confirms CementCo: "
        + CONFIRMED
        + " Existing two allocations remain confirmed after the carrier update.",
        "updated-carrier",
        (e.actors["Maya"],),
    )
    with pytest.raises(CapabilityRequestConflict, match="Inputs changed"):
        app.capability_requests.operate(
            e.loader,
            r.request_id,
            CapabilityOperationCommand(
                command_id="stale-start", expected_version=r.version, action="start"
            ),
        )
    r = app.capability_requests.assess(
        e.planner,
        r.request_id,
        CapabilityReviewCommand(command_id="reassess-carrier", expected_version=r.version),
    ).request
    assert r.status == "needs_reconfirmation"
    r = app.capability_requests.operate(
        e.planner,
        r.request_id,
        draft(r, loser, start=4).model_copy(update={"command_id": "reconfirm-after-carrier"}),
    ).request
    r = app.capability_requests.operate(
        e.loader,
        r.request_id,
        CapabilityOperationCommand(
            command_id="confirmed-start", expected_version=r.version, action="start"
        ),
    ).request
    assert r.status == "in_progress"
    with e.connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.capability_request_versions WHERE "
            "command_id='stale-start'"
        ).fetchone() == (0,)
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_entries").fetchone() == (0,)


def test_canonical_review_gate_blocks_commit_then_corrected_assessment_can_commit(
    operations_env, monkeypatch
):
    e = operations_env
    observed(e.app, e.origin, e.owner, "CementCo: " + CONFIRMED, "confirmed-review-gate")
    r = e.app.capability_requests.create(
        e.origin, CreateCapabilityRequest(command_id="review-gate-create", terms=e.terms)
    ).request
    r = e.app.capability_requests.assess(
        e.planner,
        r.request_id,
        CapabilityReviewCommand(command_id="review-gate-ready", expected_version=r.version),
    ).request
    assert r.status == "ready"
    native_current = e.app.capabilities.current
    changed = [True]

    def current(person, identifier):
        view = native_current(person, identifier)
        return (
            view.model_copy(
                update={"needs_review": True, "review_reasons": ("supporting_state_changed",)}
            )
            if changed[0]
            else view
        )

    monkeypatch.setattr(e.app.capabilities, "current", current)

    def commit(record, command):
        return CapabilityOperationCommand(
            command_id=command,
            expected_version=record.version,
            action="commit",
            commitment=CommitmentInput(
                assessment_run_id=record.assessment.learning_run_id,
                capability=record.assessment.assessment.capability,
                promised_by=e.instant + timedelta(hours=20),
                reservation_reference="Canonical review gate test",
                inventory_evidence_ids=(e.stock.evidence_id,),
                resources=(
                    ResourceWindow(
                        resource_object_id=e.bay.object_id,
                        starts_at=e.instant + timedelta(hours=2),
                        ends_at=e.instant + timedelta(hours=3),
                    ),
                ),
            ),
        )

    # Same active capability/version, but the canonical producer requires review.
    with pytest.raises(CapabilityRequestConflict, match="inputs changed"):
        e.app.capability_requests.operate(e.planner, r.request_id, commit(r, "stale-commit"))
    assert e.app.capability_requests.get(e.planner, r.request_id) == r
    r = e.app.capability_requests.assess(
        e.planner,
        r.request_id,
        CapabilityReviewCommand(command_id="review-gate-stale", expected_version=r.version),
    ).request
    assert r.status == "needs_information"
    assert r.assessment.assessment.status == "supported"  # Native meaning is preserved.
    assert "inputs need review" in r.last_reason
    changed[0] = False
    r = e.app.capability_requests.assess(
        e.planner,
        r.request_id,
        CapabilityReviewCommand(command_id="review-gate-corrected", expected_version=r.version),
    ).request
    assert r.status == "ready" and r.last_reason is None
    r = e.app.capability_requests.operate(
        e.planner, r.request_id, commit(r, "corrected-commit")
    ).request
    assert r.status == "committed"


def test_review_new_source_revocation_and_restored_replay(operations_env, monkeypatch):
    e = operations_env
    record = e.app.capability_requests.create(
        e.origin, CreateCapabilityRequest(command_id="private-review-request", terms=e.terms)
    ).request
    added, _ = observed(
        e.app,
        e.origin,
        e.owner,
        "Maya confirms CementCo: "
        + CONFIRMED
        + " This new source supplies the allocation information.",
        "new-review-only-source",
        (e.actors["Maya"],),
    )
    original = e.app.capability_inquiries.review
    revoke = [True]

    def finish_then_revoke(*args, **kwargs):
        result = original(*args, **kwargs)
        if revoke[0]:
            revoke[0] = False
            with e.connection_factory() as c:
                c.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
                    "WHERE evidence_id=%s",
                    (str(added.evidence_id),),
                )
        return result

    monkeypatch.setattr(e.app.capability_inquiries, "review", finish_then_revoke)
    command = CapabilityReviewCommand(
        command_id="private-reviewed-result", expected_version=record.version
    )
    with pytest.raises(PermissionError):
        e.app.capability_requests.assess(e.planner, record.request_id, command)
    assert e.app.capability_requests.get(e.origin, record.request_id).version == record.version
    calls = e.learning.calls
    with e.connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(added.evidence_id),),
        )
    accepted = e.app.capability_requests.assess(e.planner, record.request_id, command)
    assert accepted.request.status == "ready" and e.learning.calls == calls
    # The terms still point to the original capability; this source occurs only in the
    # later request assessment. It must be offered and readable after a fresh composition.
    record = accepted.request
    assert added.evidence_id not in record.evidence_ids
    assert record.assessment.assessment.capability == record.terms.capability
    restored = e.compose().capability_requests
    sources = restored.presentation(e.planner, record)["sources"]
    assert str(added.evidence_id) in {source["evidence_id"] for source in sources}
    assert (
        restored.original_source(e.planner, record.request_id, added.evidence_id)["content"]
        == added.candidate.content
    )
    with e.connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
            "WHERE evidence_id=%s",
            (str(added.evidence_id),),
        )
    with pytest.raises(PermissionError):
        restored.original_source(e.planner, record.request_id, added.evidence_id)
    with e.connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(added.evidence_id),),
        )
    assert (
        restored.original_source(e.planner, record.request_id, added.evidence_id)["content"]
        == added.candidate.content
    )
    assert e.learning.calls == calls


def test_attributed_paper_note_runs_native_intake_and_prospective_reassessment(operations_env):
    from fyralis.semantic_loop.capability_operations import CapabilityNoteInput

    e = operations_env
    record = e.app.capability_requests.create(
        e.origin, CreateCapabilityRequest(command_id="paper-request", terms=e.terms)
    ).request
    note = CapabilityOperationCommand(
        command_id="paper-note",
        expected_version=record.version,
        action="note",
        note=CapabilityNoteInput(
            text=f"CementCo Maya: {CONFIRMED}",
            reference="Qualification paper dispatch book, page 12; Maya's attributed report",
            observed_at=e.clock.now(),
        ),
    )
    record = e.app.capability_requests.operate(e.planner, record.request_id, note).request
    eid = record.evidence_ids[-1]
    assert record.status == "requested" and record.assessment is None
    result = e.app.capability_requests.learn(
        e.planner,
        record.request_id,
        CapabilityReviewCommand(
            command_id="learn-paper", expected_version=record.version, evidence_id=eid
        ),
        runner=SharedIdentityBatchRunner(e.app, OperationalIntake(), e.app.config),
    )
    assert result.request.status == "ready"
    assert result.request.assessment.assessment.status == "supported"
    assert result.request.feedback is None


def test_rejected_native_review_is_not_an_issued_question_and_new_review_can_succeed(
    operations_env, monkeypatch
):
    e = operations_env
    service = e.app.capability_requests
    record = service.create(
        e.origin, CreateCapabilityRequest(command_id="rejected-review-create", terms=e.terms)
    ).request
    inquiry = service._inquiries

    def forbidden(*a, **k):
        raise AssertionError("A rejected native envelope must never decode as an issued question")

    with monkeypatch.context() as patch:
        patch.setattr(
            inquiry,
            "_saved_requests",
            lambda *a: (
                SimpleNamespace(capability_need=service._need(record)),
                SimpleNamespace(principal=e.origin),
            ),
        )
        patch.setattr(inquiry._loop, "completed_input", lambda *a: None)
        patch.setattr(inquiry, "_issued", forbidden)
        patch.setattr(
            inquiry._loop,
            "run_pass_with_tools",
            lambda *a: NativeLearningPassOutcome(
                learning_run_id=RunId("rejected-native-review"),
                outcomes=(
                    ScientificLearningSeedOutcome(
                        tenant_id=e.tenant,
                        seed_id="rejected-seed",
                        disposition="admission_rejected",
                        provider_calls=0,
                        search_count=0,
                        reason="Stale assessment exhausted correction budget",
                        completed_at=e.instant,
                    ),
                ),
            ),
        )
        with pytest.raises(CapabilityRequestConflict, match="Reload current capabilities"):
            service.assess(
                e.planner,
                record.request_id,
                CapabilityReviewCommand(command_id="rejected-native", expected_version=1),
            )
        assert service.get(e.planner, record.request_id) == record
    corrected = service.assess(
        e.planner,
        record.request_id,
        CapabilityReviewCommand(command_id="fresh-corrected-review", expected_version=1),
    ).request
    assert corrected.version == 2 and corrected.assessment.human_question is not None
