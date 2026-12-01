"""Authored native tools and real source intake; every physical provider is forbidden."""

import asyncio
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx2
import psycopg
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.app import compose_runtime
from fyralis.app.capability_inquiries import CapabilityHumanAnswer
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.goal_gap_worker import GoalGapChangeRouter
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import FrozenClock, PrincipalId, RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapCondition,
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    SemanticTurnResponse,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
    reconciliation_request,
)
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityGrounding,
    CapabilityPublication,
    CapabilityReference,
    CapabilityReview,
    CapabilityStep,
    CapabilityUse,
    validate_capability_review,
)
from fyralis.semantic_loop.capability_inquiries import (
    CapabilityHumanQuestion,
    CapabilityNeed,
    CapabilityRequestAssessment,
    validate_capability_need_result,
)
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningSeedProposal,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from scripts.migrate import apply_migrations
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.providers_shared_identity_core import final

COMPANY = (
    "CementCo bags and dispatches cement. It has 75 unallocated tonnes tomorrow. "
    "Maya plans its stock and maintenance."
)
ROLE = (
    "Maya is CementCo's production planner and confirms unallocated stock and maintenance timing."
)
FIRST = "CementCo can make 45 extra tonnes only after maintenance; its completion time is unknown."
SECOND = (
    "CementCo maintenance completes at 06:00 tomorrow; 45 extra tonnes are "
    "unallocated after commitments."
)
QUESTION = "Can CementCo provide the extra 45 tonnes tomorrow after existing commitments?"
CONDITION = "Unallocated stock and maintenance timing for the extra 45 tonnes"


@pytest.fixture
def postgres_database_url(tmp_path):
    """One empty owned DB; no full copy and no forced disconnection at retirement."""
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    name = "fyralis_cap_inquiry_" + uuid.uuid4().hex[:12]
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    url = make_conninfo(admin_dsn, dbname=name)
    try:
        with psycopg.connect(url) as connection:
            apply_migrations(connection)
        yield url
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            assert admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone() == (oid,)
            for _ in range(40):
                clients = admin.execute(
                    "SELECT pid FROM pg_stat_activity WHERE datid=%s", (oid,)
                ).fetchall()
                if not clients:
                    break
                time.sleep(0.05)
            assert not clients, clients
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
            assert (
                admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()
                is None
            )
        receipt = {"database": name, "oid": oid, "clients_before_drop": clients, "retired": True}
        (tmp_path / "database-retirement.json").write_text(json.dumps(receipt))
        if os.environ.get("FYRALIS_CAPABILITY_INQUIRY_RECEIPTS"):
            dest = Path(os.environ["FYRALIS_CAPABILITY_INQUIRY_RECEIPTS"])
            dest.mkdir(parents=True, exist_ok=True)
            (dest / (name + "-retirement.json")).write_text(json.dumps(receipt, indent=2))


def observed(app, viewer, obj, text, key, grounded=()):
    ev = commit_evidence(
        app.evidence,
        viewer.tenant_id,
        source="plant-paper",
        item=key,
        content=text,
        attributes=(("native_signal_type", "local_session.transcript.content"),),
    )
    bind_objects(app.objects, ev, (obj, *grounded), viewer)
    ctx = app.retrieval.bootstrap(
        viewer.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(key),
            trigger_evidence_id=ev.evidence_id,
            object_ids=(obj.object_id,),
        ),
    )
    app.journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=viewer.tenant_id,
            semantic_run_id=RunId(key),
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=ctx,
        )
    )
    head = (
        app.object_states.load(viewer.tenant_id, viewer, ctx.snapshot, (obj.object_id,))
        .targets[0]
        .current
    )
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension=key,
        entry_id=key,
        entry_version=1,
        entry_version_id=key + ":1",
        statement=text,
        basis_evidence_ids=(ev.evidence_id,),
        grounded_object_ids=tuple(sorted({obj.object_id, *(g.object_id for g in grounded)})),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    app.object_states.apply_effects(
        viewer.tenant_id,
        RunId(key),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=obj.object_id,
                expected_object_version=obj.object_version,
                expected_state_version=head.state_version if head else 0,
                expected_prior_effect_digest=head.effect_digest if head else None,
                supporting_evidence_ids=(ev.evidence_id,),
                grounded_object_ids=mutation.grounded_object_ids,
                entry_mutations=(mutation,),
                active_entry_version_ids=tuple(
                    sorted((*head.active_entry_version_ids, mutation.entry_version_id))
                )
                if head
                else (mutation.entry_version_id,),
                access_scope_digest=ctx.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="1" * 64,
                    model_evidence_ids=(ev.evidence_id,),
                    trigger_evidence_ids=(ev.evidence_id,),
                ),
            ),
        ),
    )
    return ev, ctx


class PlantLearning:
    def __init__(self):
        self.calls = 0
        self.events = []
        self.record = None
        self.need_contexts = []

    def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
        self.calls += 1
        if self.record is not None:
            self.check_current()
        handles = LearningHandles()
        handles.issue(request.model_dump(mode="json"))
        selected = []

        def prepared(seed_id):
            q = prepare(seed_id)
            selected.append(q)
            return q

        def runner(command, prompt, workspace, timeout, environment, abort=None):
            assert prompt.count("LEARNING FROM PEOPLE") == 1
            prefix = "mcp_servers.fyralis_search.url="
            url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

            async def drive():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                    ) as client,
                    streamable_http_client(url, http_client=client) as streams,
                    ClientSession(*streams) as session,
                ):
                    await session.initialize()

                    native_choices = {}

                    async def call(name, value):
                        result = await session.call_tool(name, value)
                        assert not result.is_error, result
                        from tests.providers.test_learning_delivery_budget import collect_material

                        packet = await collect_material(session, result)

                        def remember(node):
                            if isinstance(node, dict):
                                native_choices.update(node.get("capability_choices", {}))
                                for child in node.values():
                                    remember(child)
                            elif isinstance(node, list):
                                for child in node:
                                    remember(child)

                        remember(packet)
                        if native_choices:
                            packet["capability_choices"] = dict(native_choices)
                        self.events.append({"tool": name, "result": packet})
                        return packet

                    inquiry = next(iter(request.resumable_investigations), None)
                    proposal = LearningDiscoveryOutput(
                        seeds=(
                            LearningSeedProposal(
                                ordinal=1,
                                hypothesis=inquiry.question if inquiry else QUESTION,
                                why_useful=(
                                    "A dispatch request needs stock and maintenance confirmation."
                                ),
                                focus_object_ids=inquiry.focus_object_ids
                                if inquiry
                                else tuple(sorted({e.object_id for e in request.frontier_entries})),
                                source_entry_version_ids=tuple(
                                    sorted(e.entry_version_id for e in request.frontier_entries)
                                ),
                                resume_investigation_id=inquiry.investigation_id
                                if inquiry
                                else None,
                            ),
                        )
                    )
                    response = await call(
                        "select_learning_questions",
                        {
                            "result": handles.display(
                                proposal.model_dump(
                                    mode="json",
                                    exclude={"seeds": {"__all__": {"ordinal"}}},
                                )
                            )
                        },
                    )
                    seed_id = response["seed_ids"][0]
                    q = selected[0]
                    if request.capability_need:
                        if not request.capability_need.answer_evidence_id:
                            searched = await call(
                                "search_state_history",
                                {
                                    "seed_id": seed_id,
                                    "questions": [QUESTION],
                                    "rationale": "Find the responsibility for this missing input.",
                                },
                            )
                            assert searched["question_recipients"]
                        entry = response["prepared_question"]["index"][0]["entry_version_id"]
                        continuation = None
                        while True:
                            history = await call(
                                "read_learning_history",
                                {
                                    "seed_id": seed_id,
                                    "entry_version_id": entry,
                                    "continuation": continuation,
                                },
                            )
                            assert history["question_recipients"]
                            continuation = history["continuation"]
                            if continuation is None:
                                break
                    if request.capability_need and request.capability_need.answer_evidence_id:
                        assert q.current().source_read_pages
                        assert "capability_answer" in json.dumps(response)
                    await call(
                        "finish_learning_explanation",
                        {
                            "seed_id": seed_id,
                            "explanation": (
                                "Paper and attributed planner reports describe bounded dispatch "
                                "conditions, not verified performance or commitment."
                            ),
                        },
                    )
                    entries = {
                        e.statement: LearningObservation(
                            entry_version_id=e.entry_version_id, quote=e.statement
                        )
                        for t in q.current().trajectories
                        for e in t.entries
                    }
                    owner = next(
                        o.object_id
                        for o in q.current().owner_candidates
                        if o.object_kind == "organization"
                    )
                    person = next(
                        (
                            o.object_id
                            for o in q.current().question_recipients or ()
                            if o.object_name == "Maya"
                        ),
                        None,
                    )
                    later = next((r for text, r in entries.items() if "06:00" in text), None)
                    partial = next(
                        (
                            r
                            for text, r in entries.items()
                            if "45 extra" in text and "unknown" in text
                        ),
                        None,
                    )
                    if request.capability_need is None or partial or later:
                        prior = (
                            max(
                                (
                                    v.record
                                    for v in q.current().capability_context
                                    if v.record.capability_id == self.record.capability_id
                                ),
                                key=lambda r: r.version,
                                default=None,
                            )
                            if self.record
                            else None
                        )
                        definition = CapabilityDefinition(
                            name="Dispatch packaged CementCo cement",
                            outcome="Reported loading and dispatch of packaged cement",
                            inputs=("Cement and dispatch request",),
                            outputs=("Reported dispatch",),
                            conditions=(
                                "Planner confirms unallocated stock and maintenance timing",
                            )
                            if not later
                            else (
                                (
                                    "Planner reports maintenance completion at 06:00 and 45 extra "
                                    "unallocated tonnes"
                                ),
                            ),
                            unknowns=(CONDITION,)
                            if not later
                            else ("Loading and transport confirmation are still required",),
                            steps=(
                                CapabilityStep(
                                    key="dispatch",
                                    action="Plan stock, load and dispatch cement",
                                    role="Production planner and loading crew",
                                    support=(entries[COMPANY],),
                                ),
                            ),
                        )
                        publication = CapabilityPublication(
                            command_id="plant-program",
                            changes=(
                                CapabilityChange(
                                    key="dispatch",
                                    operation="revise" if prior else "create",
                                    capability_id=prior.capability_id if prior else None,
                                    expected_version=prior.version if prior else None,
                                    provider_object_id=owner,
                                    definition=definition,
                                    assessment=CapabilityGrounding(
                                        basis="reported_practice",
                                        scope="Reported operation; output is unverified",
                                        observations=tuple(entries.values()),
                                        limits=("Execution and capacity remain unverified",),
                                    ),
                                ),
                            ),
                        )
                        authored_publication = publication.model_dump(mode="json")
                        authored_publication.pop("command_id")
                        change = authored_publication["changes"][0]
                        change.pop("capability_id")
                        change.pop("expected_version")
                        if prior is not None:
                            issued = await call(
                                "read_learning_capabilities",
                                {
                                    "seed_id": seed_id,
                                    "query": {
                                        "query": "CementCo dispatch",
                                    },
                                },
                            )
                            change["target"] = next(
                                key
                                for key, ref in issued["capability_choices"].items()
                                if ref
                                == {"capability_id": prior.capability_id, "version": prior.version}
                            )
                            change.pop("provider_object_id")
                        result = await call(
                            "publish_learning_capabilities",
                            {
                                "seed_id": seed_id,
                                "publication": handles.display(authored_publication),
                            },
                        )
                        assert result["status"] == "published", result
                        self.record = max(
                            (v.record for v in q.current().capability_context),
                            key=lambda r: r.version,
                        )
                    await call(
                        "finish_learning_explanation",
                        {
                            "seed_id": seed_id,
                            "explanation": (
                                "Keep loading and transport unresolved; use reports within their"
                                " time and quantity; keep the inquiry open while "
                                "timing is missing."
                            ),
                        },
                    )
                    refs = tuple(entries.values())
                    capref = CapabilityReference(
                        capability_id=self.record.capability_id, version=self.record.version
                    )
                    effect = {
                        "decision": "no_candidate",
                        "reason": "Bounded operating description; no scientific belief.",
                        "capability_review": CapabilityReview(
                            disposition="published"
                            if q.current().capability_writes
                            else "retained",
                            reason="Review of the bounded program",
                            observations=(refs[0],),
                            capabilities=(capref,),
                        ).model_dump(mode="json"),
                    }
                    if request.capability_need:
                        self.need_contexts.append(q.current().model_dump(mode="json"))
                        assessment = CapabilityRequestAssessment(
                            capability=capref,
                            status="conditional" if later else "unknown",
                            summary=(
                                "Planner reports 45 tonnes after 06:00; loading and "
                                "transport remain unconfirmed."
                            )
                            if later
                            else "The extra 45 tonnes depend on unconfirmed maintenance timing.",
                            missing_conditions=("Loading and transport confirmation",)
                            if later
                            else (CONDITION,),
                            observations=refs,
                        )
                        effect.update(request_assessment=assessment.model_dump(mode="json"))
                        effect.update(
                            decision="resolve_investigation" if later else "investigation",
                            observations=[r.model_dump(mode="json") for r in refs],
                        )
                        if not later:
                            effect.update(
                                next_needed=(
                                    "Confirm maintenance timing and 45 tonnes remaining after "
                                    "existing commitments."
                                ),
                                related_entry_version_ids=[],
                                novelty_reason="No matching stock inquiry is known.",
                                human_question=CapabilityHumanQuestion(
                                    question=(
                                        "At what time will CementCo maintenance finish tomorrow?"
                                        if q.current().capability_need.answer_evidence_id
                                        else QUESTION
                                    ),
                                    condition=CONDITION,
                                    recipient_object_id=person,
                                    routing_reason="Maya owns stock and maintenance planning",
                                    value={
                                        "expected_understanding": "Maintenance timing and the quantity remaining after existing commitments.",
                                        "why_it_matters": "Determine whether the extra dispatch is feasible without double allocating stock.",
                                        "why_ask_now": "Current planner confirmation is missing from the issued records for tomorrow's dispatch.",
                                    },
                                    routing_observations=(entries[ROLE],),
                                ).model_dump(mode="json"),
                            )
                    authored_effect = json.loads(json.dumps(effect))
                    if q.current().capability_writes:
                        authored_effect.pop("capability_review")
                    else:
                        issued = await call(
                            "read_learning_capabilities",
                            {
                                "seed_id": seed_id,
                                "query": {"query": "CementCo dispatch"},
                            },
                        )
                        authored_effect["capability_review"]["capabilities"] = [
                            next(
                                key
                                for key, ref in issued["capability_choices"].items()
                                if ref == capref.model_dump(mode="json")
                            )
                        ]
                    if "request_assessment" in authored_effect:
                        authored_effect["request_assessment"].pop("capability")
                    if request.capability_need and not later:
                        # Semantic routing errors still receive native correction feedback.
                        bad = json.loads(json.dumps(authored_effect))
                        bad["human_question"]["recipient_object_id"] = owner
                        rejected = await call(
                            "submit_learning_result",
                            {"seed_id": seed_id, "result": handles.display(bad)},
                        )
                        assert rejected["status"] == "rejected", rejected
                        assert "issued Person" in json.dumps(rejected)
                        assert rejected["remaining_corrections"] == 2
                    if request.capability_need and capref.version > 1:
                        stale = json.loads(json.dumps(effect))
                        stale["request_assessment"]["capability"]["version"] = 1
                        stale["capability_review"]["capabilities"] = [
                            {"capability_id": "not-issued", "version": 1}
                        ]
                        # Historical canonical inputs retain the stale-version controls;
                        # fresh authors cannot supply the now host-owned version field.
                        from fyralis.semantic_loop import LearningProposal
                        from fyralis_evaluation.learning_meaning_fixture import fixture_output

                        legacy_output = fixture_output(
                            q.current(),
                            decision="investigation",
                            reason=stale["reason"],
                            grounding_trajectory_ids=tuple(
                                t.trajectory_id for t in q.current().trajectories
                            ),
                            basis_entry_version_ids=tuple(
                                e.entry_version_id
                                for t in q.current().trajectories
                                for e in t.entries
                            ),
                            proposal=LearningProposal(text=QUESTION, resolution_test=CONDITION),
                        ).model_copy(
                            update={
                                "request_assessment": CapabilityRequestAssessment.model_validate_json(
                                    json.dumps(stale["request_assessment"])
                                ),
                                "capability_review": CapabilityReview.model_validate_json(
                                    json.dumps(stale["capability_review"])
                                ),
                            }
                        )
                        issues = []
                        try:
                            validate_capability_review(
                                legacy_output.capability_review,
                                statements={
                                    e.entry_version_id: e.statement
                                    for t in q.current().trajectories
                                    for e in t.entries
                                },
                                views=q.current().capability_context,
                                writes=q.current().capability_writes,
                            )
                        except ValueError as error:
                            issues.append(
                                {"path": "/result/capability_review", "message": str(error)}
                            )
                        try:
                            validate_capability_need_result(q.current(), legacy_output)
                        except ValueError as error:
                            issues.append(
                                {"path": "/result/request_assessment", "message": str(error)}
                            )
                        assert f"version {capref.version}" in json.dumps(issues)
                        assert "received version 1" in json.dumps(issues)
                        assert {i["path"] for i in issues} == {
                            "/result/capability_review",
                            "/result/request_assessment",
                        }
                    accepted = await call(
                        "submit_learning_result",
                        {"seed_id": seed_id, "result": handles.display(authored_effect)},
                    )
                    if accepted["status"] == "needs_inquiry_review":
                        await call(
                            "lookup_investigations",
                            {
                                "seed_id": seed_id,
                                "query": {
                                    "question": QUESTION,
                                    "resolution_need": effect["next_needed"],
                                },
                            },
                        )
                        accepted = await call(
                            "submit_learning_result",
                            {"seed_id": seed_id, "result": handles.display(authored_effect)},
                        )
                    assert accepted["status"] == "accepted", accepted

            asyncio.run(drive())
            Path(command[command.index("--output-last-message") + 1]).write_text(
                '{"status":"completed"}'
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        CodexCliProvider(CodexCliConfig(), tool_runner=runner).run_learning_pass_with_tools(
            request, select, prepared
        )


class AnswerIntake:
    supports_identity_selectors = True
    supports_atomic_joint_submission = True
    company_name = "CementCo"

    def __init__(self):
        self.calls = 0
        self.no_state_change = False

    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        self.calls += 1
        if kwargs["repair_feedback"] is not None:
            feedback = kwargs["repair_feedback"]
            assert feedback["code"] == "new_context_requires_review", feedback
            result = json.loads(json.dumps(feedback["rejected_proposal"]))
            basis = (
                reconciliation_request(request, identity_pending=True)
                .trigger_evidence_handles[0]
                .token
            )
            for item in feedback["new_investigations"]:
                found = kwargs["lookup_investigations"](
                    {"question": item["question"], "resolution_need": item["resolution_need"]}
                )
                matching = next(v for v in found["items"] if v["question"] == item["question"])
                kwargs["lookup_investigations"](
                    {
                        "select_investigation_id": matching["investigation_id"],
                        "evidence_handles": [basis],
                        "reason": "The named planner answer updates this existing "
                        "dispatch inquiry.",
                    }
                )
            current()  # Read the current selected inquiry; feedback IDs alone are not review.
            result["response"]["investigation_decisions"] = [
                {
                    "investigation": item["handle"]["token"],
                    "disposition": "keep_open",
                    "reason": "Keep the inquiry for targeted Learning after intake.",
                    "evidence_handles": [basis],
                    "working_state": "Planner report received; reassess dispatch conditions.",
                    "next_needed": "Reassess stock and maintenance against this request.",
                    "durability": None,
                }
                for item in feedback["new_investigations"]
            ]
            return result
        packet = reconciliation_request(request, identity_pending=True)
        owner = next(
            o.object.token for o in packet.object_catalog if o.canonical_name == self.company_name
        )
        card = sources[0]
        link = next(c for c in card["candidate_links"] if c.get("object") == owner)
        basis = packet.trigger_evidence_handles[0].token
        text = next(e.content for e in packet.evidence if e.handle.token == basis)
        result = {
            "identity_batch": {
                "sources": [
                    {
                        "source": card["source"],
                        "decisions": {
                            "proposals": [
                                {
                                    "action": "match",
                                    "mention": {
                                        "text": self.company_name,
                                        "passage": card["passages"][0]["handle"],
                                    },
                                    "targets": [link["selector"]],
                                    "local_id": None,
                                    "name": None,
                                    "kind": None,
                                    "support": [],
                                    "reason": "Named plant, same dispatch request.",
                                    "author_fallback": False,
                                }
                            ]
                        },
                    }
                ],
                "finish": True,
            },
            **final(owner),
        }
        response = result["response"]
        response.pop("investigation_assessment")
        response.pop("no_change_evidence_handles")
        response["objects"][0]["beliefs"][0].update(
            stable_question="What did the planner report about dispatch? " + str(self.calls),
            current_answer="Maya reports: " + text,
            basis_evidence_handles=[basis],
            contextual_objects=[],
        )
        response["goal_updates"] = []
        if self.no_state_change:
            response["objects"] = []
        return result


class GoalReader:
    def deliberate(self, turn):
        cap = max((v.record for v in turn.capability_context), key=lambda r: r.version)
        source = turn.context.visible_evidence[0]
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=(
                                "Dispatch remains conditional on current loading and transport "
                                "confirmation."
                            ),
                            factual=True,
                            citation_handles=(source.handle,),
                        ),
                    ),
                    coverage_statement="Authored mechanical assessment, no verified production.",
                    goal_gap=GoalGapAnswerDetails(
                        conditions=(
                            GoalGapCondition(
                                label="Dispatch conditions",
                                summary="Loading and transport remain unconfirmed.",
                                status="unknown",
                                basis_evidence=(source.handle,),
                                capability_uses=(
                                    CapabilityUse(
                                        capability=CapabilityReference(
                                            capability_id=cap.capability_id, version=cap.version
                                        ),
                                        step_keys=("dispatch",),
                                        application="Recheck current dispatch conditions",
                                    ),
                                ),
                            ),
                        )
                    ),
                ),
            )
        )


@pytest.mark.parametrize("company_owned_responsibility", [False, True])
def test_gap_question_human_intake_capability_revision_and_reassessment(
    connection_factory, tenant, instant, monkeypatch, tmp_path, company_owned_responsibility
):
    def forbidden(*args, **kwargs):
        raise AssertionError("Physical provider/embedding/process invocation is forbidden")

    local_python_popen = subprocess.Popen
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(OpenAIEmbeddingTransport, "embed", forbidden)
    learning = PlantLearning()
    grant_actor = [None]

    def compose():
        return compose_runtime(
            connection_factory,
            GoalReader(),
            identity_model=NoModel(),
            scientific_learning_model=learning,
            semantic_config=CONFIG,
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            goal_declaration_authorizer=lambda p, o: GoalDeclarationGrant(
                actor_object_id=grant_actor[0]
            ),
            capability_inquiry_authorizer=lambda p, o: GoalDeclarationGrant(
                actor_object_id=grant_actor[0]
            ),
            goal_gap_authorizer=lambda p, g: True,
            goal_gap_reader_authorizer=lambda p, g: True,
            clock=FrozenClock(instant),
        )

    app, viewer = compose(), principal(tenant)
    learning.check_current = lambda: app.capabilities.get(
        viewer,
        CapabilityReference(
            capability_id=learning.record.capability_id, version=learning.record.version
        ),
    )
    owner = register_object(app.objects, tenant, "CementCo", "plant", kind=ObjectKind.ORGANIZATION)
    maya = register_object(app.objects, tenant, "Maya", "planner", kind=ObjectKind.PERSON)
    profile = commit_evidence(
        app.evidence, tenant, source="identity-paper", item="maya-profile", content="Maya"
    )
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), str(maya.object_id), [str(profile.evidence_id)]),
        )
    grant_actor[0] = maya.object_id
    _early, _ = observed(app, viewer, owner, COMPANY, "paper-dispatch", (maya,))
    private, ctx = observed(
        app,
        viewer,
        owner if company_owned_responsibility else maya,
        ROLE,
        "paper-responsibility",
        (maya,) if company_owned_responsibility else (),
    )
    if company_owned_responsibility:
        with connection_factory() as c:
            assert c.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
                "WHERE object_id=%s",
                (str(maya.object_id),),
            ).fetchone() == (0,)
    wrong = register_object(app.objects, tenant, "Maya", "other", kind=ObjectKind.PERSON)
    initial = app.scientific_learning_loop.run_pass_with_tools(
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            principal=viewer,
            learning_run_id=RunId("initial-plant"),
            learning_scope="company",
        ),
        ScientificLearningSeedRequest(
            tenant_id=tenant, principal=viewer, learning_scope="company", snapshot=ctx.snapshot
        ),
    )
    assert initial.status == "completed"
    capref = CapabilityReference(capability_id=learning.record.capability_id, version=1)
    goal = app.goal_declarations.create(
        viewer,
        CreateGoalRequest(
            command_id="dispatch-goal",
            owner_object_id=owner.object_id,
            desired_state="Dispatch 120 tonnes of CementCo cement tomorrow",
        ),
    ).goal
    assert app.goal_gaps.refresh(viewer, goal.goal_id, "first-assessment").status == "completed"
    with connection_factory() as c:
        checkpoint = c.execute(
            "SELECT last_processed_learning_sequence FROM semantic_runs.learning_checkpoints"
        ).fetchall()
        assert c.execute("SELECT count(*) FROM workflow_assimilation.batches").fetchone() == (0,)
    need = CapabilityNeed(
        capability=capref,
        requested_outcome=(
            "Dispatch 120 tonnes tomorrow; 75 tonnes are already unallocated, "
            "leaving 45 extra needed."
        ),
        materiality="An order decision depends on stock and maintenance timing.",
    )
    review = app.capability_inquiries.review(viewer, need, "order-120")
    assert (
        review.assessment.status == "unknown"
        and review.human_question.recipient_object_id == maya.object_id
    )
    assert review.investigation_id and review.question == QUESTION
    context, output = app.capability_inquiries._issued(viewer, review.question_id)
    candidate = next(r for r in context.question_recipients if r.object_id == maya.object_id)
    assert "paper-responsibility:1" in candidate.state_entry_version_ids
    assert not any(r.object_id == wrong.object_id for r in context.question_recipients)
    if company_owned_responsibility:
        assert maya.object_id not in {o.object_id for o in context.owner_candidates}
        with pytest.raises(ValueError, match="issued Person"):
            validate_capability_need_result(
                context.model_copy(update={"question_recipients": None}), output
            )
    else:
        legacy = context.model_copy(update={"question_recipients": None})
        assert "question_recipients" not in legacy.model_dump(mode="json")
        validate_capability_need_result(legacy, output)
    with pytest.raises(ValueError, match="issued Person"):
        validate_capability_need_result(
            context.model_copy(update={"question_recipients": ()}), output
        )
    _, seed_request = app.capability_inquiries._saved_requests(viewer, review.learning_run_id)
    assert not app.scientific_learning_loop._question_recipients(
        seed_request.model_copy(
            update={
                "snapshot": seed_request.snapshot.model_copy(update={"object_cutoff_version": 0})
            }
        ),
        context.trajectories,
    )
    assert not app.scientific_learning_loop._question_recipients(
        seed_request.model_copy(update={"tenant_id": "different-tenant"}), context.trajectories
    )
    for bad_question in (
        output.human_question.model_copy(update={"recipient_object_id": wrong.object_id}),
        output.human_question.model_copy(
            update={
                "routing_observations": (
                    LearningObservation(
                        entry_version_id="paper-responsibility:1", quote="Invented role"
                    ),
                )
            }
        ),
    ):
        with pytest.raises(ValueError):
            validate_capability_need_result(
                context, output.model_copy(update={"human_question": bad_question})
            )
    # Identity authority is independent of the widely visible assignment's authority.
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] WHERE evidence_id=%s",
            (str(profile.evidence_id),),
        )
    # Maya may also be an issued provider choice; either fresh identity boundary must deny.
    with pytest.raises(SemanticRunConflict, match=r"recipient|provider"):
        app.capability_inquiries.get_question(viewer, review.question_id)
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(profile.evidence_id),),
        )
    assert app.capability_inquiries.get_question(viewer, review.question_id)
    reused = app.capability_inquiries.review(viewer, need, "same-need-again")
    assert reused.investigation_id == review.investigation_id
    planner = viewer.model_copy(update={"principal_id": PrincipalId("maya-login")})
    issued = app.capability_inquiries.get_question(planner, review.question_id)
    assert issued.investigation_id == review.investigation_id
    intake = AnswerIntake()
    no_change_answer = app.capability_inquiries.submit_answer(
        planner,
        CapabilityHumanAnswer(
            command_id="planner-awaiting-time",
            question_id=review.question_id,
            response_text="CementCo maintenance timing remains unknown; I will check.",
        ),
    )
    intake.no_state_change = True
    pending = app.capability_inquiries.process_answer(
        viewer, no_change_answer.evidence_id, runner=SharedIdentityBatchRunner(app, intake, CONFIG)
    )
    assert pending.assessment.status == "unknown" and pending.human_question is not None
    assert pending.investigation_id == review.investigation_id
    assert pending.assessment.capability.version == 1
    intake.no_state_change = False
    reply = CapabilityHumanAnswer(
        command_id="planner-1", question_id=review.question_id, response_text=FIRST
    )
    grant_actor[0] = wrong.object_id
    with pytest.raises(PermissionError, match="named recipient"):
        app.capability_inquiries.submit_answer(planner, reply)
    grant_actor[0] = maya.object_id
    saved = app.capability_inquiries.submit_answer(planner, reply)
    assert app.evidence.get(tenant, saved.evidence_id, viewer).candidate.content == FIRST
    assert app.capability_inquiries.submit_answer(planner, reply).replayed
    with pytest.raises(ValueError, match="payload changed"):
        app.capability_inquiries.submit_answer(
            planner, reply.model_copy(update={"response_text": "Different"})
        )
    intake_calls = intake.calls
    with pytest.raises(PermissionError, match="original Learning principal"):
        app.capability_inquiries.process_answer(
            planner, saved.evidence_id, runner=SharedIdentityBatchRunner(app, intake, CONFIG)
        )
    assert intake.calls == intake_calls
    first = app.capability_inquiries.process_answer(
        viewer, saved.evidence_id, runner=SharedIdentityBatchRunner(app, intake, CONFIG)
    )
    assert first.assessment.status == "unknown" and first.human_question is not None
    assert first.investigation_id == review.investigation_id
    assert first.question != review.question
    assert learning.need_contexts[-1]["capability_need"]["answered_question"] == review.question
    assert first.assessment.capability.version == 2
    app = compose()  # new coordinator, no session memory
    followup = app.capability_inquiries.submit_answer(
        viewer,
        CapabilityHumanAnswer(
            command_id="planner-2", question_id=first.question_id, response_text=SECOND
        ),
    )
    last = app.capability_inquiries.process_answer(
        viewer, followup.evidence_id, runner=SharedIdentityBatchRunner(app, intake, CONFIG)
    )
    assert last.assessment.status == "conditional"
    assert learning.need_contexts[-1]["capability_need"]["answered_question"] == first.question
    assert last.assessment.missing_conditions == ("Loading and transport confirmation",)
    assert last.result.outcomes[0].disposition == "inquiry_resolved"
    assert last.assessment.capability.version == 3
    router = GoalGapChangeRouter(connection_factory, capability_reader=app.capabilities)
    router.dispatch(tenant)
    router.deliver(viewer)
    assert app.goal_gaps.get(viewer, goal.goal_id).current_gap.freshness == "stale"
    refreshed = app.goal_gaps.refresh(viewer, goal.goal_id, "after-planner")
    assert refreshed.status == "completed"
    assessment = app.goal_gaps._store.get_assessment(viewer, refreshed.assessment_id)
    assert (
        assessment.released.answer.goal_gap.conditions[0].capability_uses[0].capability.version == 3
    )
    assert app.goal_gaps.get(viewer, goal.goal_id).current_gap.freshness == "current"
    calls = (learning.calls, intake.calls)
    replay = compose().capability_inquiries.process_answer(
        viewer, followup.evidence_id, runner=SharedIdentityBatchRunner(compose(), intake, CONFIG)
    )
    assert replay.result.replayed and (learning.calls, intake.calls) == calls
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT last_processed_learning_sequence FROM semantic_runs.learning_checkpoints"
            ).fetchall()
            == checkpoint
        )
        assert c.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (1,)
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] WHERE evidence_id=%s",
            (private.evidence_id,),
        )
    with pytest.raises((PermissionError, SemanticRunConflict)):
        compose().capability_inquiries.review(viewer, need, "order-120")
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (private.evidence_id,),
        )
    assert compose().capability_inquiries.review(viewer, need, "order-120").result.replayed
    with connection_factory() as connection:
        dsn = connection.info.dsn
    child_code = """
import json, os, subprocess
import psycopg
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.semantic_loop.capability_inquiries import CapabilityNeed
class Blocked:
    def deliberate(self, *a, **k):
        raise AssertionError("No model dispatch on restart")
    def run_learning_pass_with_tools(self, *a, **k):
        raise AssertionError("No Learning dispatch on restart")
def forbidden(*a, **k):
    raise AssertionError("No physical provider process on restart")
subprocess.Popen = forbidden
app = compose_runtime(lambda: psycopg.connect(os.environ["CAP_PROOF_DSN"]),
                      Blocked(), scientific_learning_model=Blocked())
p = PrincipalContext.model_validate_json(os.environ["CAP_PROOF_PRINCIPAL"])
need = CapabilityNeed.model_validate_json(os.environ["CAP_PROOF_NEED"])
r = app.capability_inquiries.review(p, need, os.environ["CAP_PROOF_COMMAND"])
assert r.result.replayed and r.assessment.capability.version == 3
assert r.assessment.status == "conditional"
print(json.dumps({"replayed": True, "capability_version": 3, "model_calls": 0}))
"""
    with monkeypatch.context() as process_scope:
        process_scope.setattr(subprocess, "Popen", local_python_popen)
        child = subprocess.run(
            [sys.executable, "-c", child_code],
            capture_output=True,
            text=True,
            timeout=40,
            env={
                **os.environ,
                "CAP_PROOF_DSN": dsn,
                "CAP_PROOF_PRINCIPAL": viewer.model_dump_json(),
                "CAP_PROOF_NEED": json.dumps(learning.need_contexts[-1]["capability_need"]),
                "CAP_PROOF_COMMAND": "answer:" + str(followup.evidence_id),
                "PYTHONPATH": "src:.",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
    assert child.returncode == 0, child.stderr
    restart = json.loads(child.stdout)
    receipt = {
        "fresh_process": restart,
        "initial": initial.model_dump(mode="json"),
        "gap": review.model_dump(mode="json"),
        "no_state_change_answer": pending.model_dump(mode="json"),
        "first_answer": first.model_dump(mode="json"),
        "reassessment": last.model_dump(mode="json"),
        "physical_provider_calls": 0,
        "scripted_learning_sessions": learning.calls,
        "scripted_intake_sessions": intake.calls,
        "tools": learning.events,
    }
    (tmp_path / "loop.json").write_text(json.dumps(receipt, indent=2))
    if os.environ.get("FYRALIS_CAPABILITY_INQUIRY_RECEIPTS"):
        dest = Path(os.environ["FYRALIS_CAPABILITY_INQUIRY_RECEIPTS"])
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "loop.json").write_text(json.dumps(receipt, indent=2))
