"""Explicit historical withholding study with complete originals and current native continuation."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from pydantic import BaseModel, ConfigDict

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    FrozenClock,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import ObjectKind
from fyralis.providers.codex_transport import CodexCliConfig, _run_process
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    HumanInquiryNeed,
    LearningDiscoveryOutput,
    LearningProposal,
    LearningSeedProposal,
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.capabilities import CapabilityChange, CapabilityPublication
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from scripts.run_human_inquiry_live import SEMANTIC, Database
from scripts.serve_company_preview import AskCalls, NoModel
from scripts.support.alpen_inquiry_inputs import (
    current_checkpoint,
    phase_membership,
    review_current,
    verified_packet,
)
from tests.capabilities.test_inquiry_loop import AnswerIntake
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.semantic_loop_native_learning_effect import capability_review

ROOT = Path(__file__).resolve().parents[1]
NATIVE_PROOF = ROOT / "docs/reports/artifacts/learning-from-people-20261109/native-proof.json"
PACKET = Path(
    "/Users/rachinkalakheti/fyralis-capability-inquiry-alpen-20261023-01/source-packet.json"
)
HISTORY = Path(
    "/Users/rachinkalakheti/fyralis-capability-autonomy-partial-alpen-20261023-01/live/discovered-programs.json"
)
PROFILE = dict(
    model="gpt-6-sol",
    reasoning_effort="medium",
    timeout_seconds=240.0,
    learning_goal_timeout_seconds=240.0,
    calls=8,
    input_tokens=5_000_000,
    input_bytes=30_000_000,
    wall_seconds=1500,
)
NOW = datetime(2026, 11, 10, 12, tzinfo=UTC)
TENANT = TenantId("alpen-general-human-inquiry-20261110")
VIEWER = PrincipalContext(
    tenant_id=TENANT, principal_id=PrincipalId("qualification-researcher"), policy_version=1
)
SOURCE = SourceInstanceId("archived-alpen-originals")
SOURCE_CHECK = None
STUDY_KIND = None


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint():
    if STUDY_KIND != "historical_withholding" or SOURCE_CHECK is None:
        raise PermissionError("Explicit historical study kind and source verification required")
    verified_packet(PACKET, SOURCE_CHECK)
    return dict(
        runner=digest(Path(__file__)),
        input_helper=digest(ROOT / "scripts/support/alpen_inquiry_inputs.py"),
        packet=digest(PACKET),
        prior_history=digest(HISTORY),
        native_proof=digest(NATIVE_PROOF),
        source_check=digest(SOURCE_CHECK),
        study_kind=STUDY_KIND,
        profile=PROFILE,
        semantic=SEMANTIC.model_dump(mode="json"),
        tenant=str(TENANT),
    )


class Gate:
    def __init__(self, path):
        self.path = path
        self.native = HumanInquiryDispatchGate(NATIVE_PROOF, ROOT)

    def check(self):
        self.native()
        expected = fingerprint()
        data = json.loads(self.path.read_text())
        if data.get("passed") is not True or data.get("fingerprint") != expected:
            raise PermissionError("Alpen inquiry preflight missing, failed, stale or foreign")
        if not all(
            data.get("checks", {}).get(k) is True
            for k in (
                "exact_inputs",
                "withholding",
                "prior_learning",
                "native_update",
                "same_inquiry",
                "cited_read",
                "cold_replay",
                "dispatch_refusal",
                "complete_membership",
                "current_continuation",
            )
        ):
            raise PermissionError("Alpen inquiry preflight incomplete")


class Calls(AskCalls):
    def __init__(self, directory, gate):
        self.gate = gate
        self.deadline = time.monotonic() + PROFILE["wall_seconds"]
        self.phase = "initial"
        super().__init__(
            directory,
            calls=PROFILE["calls"],
            input_tokens=PROFILE["input_tokens"],
            input_bytes=PROFILE["input_bytes"],
            runner=_run_process,
        )

    def check(self):
        self.gate.check()
        if time.monotonic() >= self.deadline:
            raise TimeoutError("Alpen qualification wall limit")

    def stage_preflight(self, stage):
        self.check()
        return super().stage_preflight(stage)

    def invoke(self, command, prompt, workspace, timeout, environment=None, abort=None):
        self.check()
        self.save(
            "phase-" + str(self.budget.snapshot()["physical_calls"] + 1) + ".json",
            dict(phase=self.phase, prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest()),
        )

        def stop():
            if abort:
                abort()
            if time.monotonic() >= self.deadline:
                raise TimeoutError("Alpen qualification wall limit")

        return super().invoke(
            command,
            prompt,
            workspace,
            min(timeout, self.deadline - time.monotonic()),
            environment,
            stop,
        )


class OwnedDatabase(Database):
    def create(self, label, template=None):
        name, connect = super().create(label, template)
        self.owned[-1]["source"] = (
            "fresh empty database; selected archived real Alpen records; no source database copy"
        )
        save(self.directory / "databases.json", self.owned)
        return name, connect


class Archive:
    def __init__(self, connect):
        self.connect = connect
        self.packet = json.loads(PACKET.read_text())
        self.phases = phase_membership(self.packet)
        self.history = json.loads(HISTORY.read_text())
        self.mapping = dict(objects={}, evidence={}, states={})
        self.clock = FrozenClock(NOW)

    def host(self, model):
        return compose_runtime(
            self.connect,
            model,
            identity_model=model,
            scientific_learning_model=model,
            semantic_config=SEMANTIC,
            clock=self.clock,
        )

    def initial(self):
        app = self.host(NoModel())
        needed = {
            i
            for row in self.packet["states"]
            if row["entry_version_id"] in self.packet["initial_state_ids"]
            for i in [row["object_id"], *row["grounded_object_ids"]]
        }
        needed.add(self.packet["goal"]["owner_object_id"])
        for row in self.packet["objects"]:
            if row["object_id"] in needed:
                self.mapping["objects"][row["object_id"]] = str(
                    register_object(
                        app.objects,
                        TENANT,
                        row["canonical_name"],
                        row["object_id"],
                        kind=ObjectKind(row["object_kind"]),
                    ).object_id
                )
        self.company = ObjectId(self.mapping["objects"][self.packet["goal"]["owner_object_id"]])
        self.add_records(app, later=False)
        for row in self.packet["states"]:
            if row["entry_version_id"] in self.packet["initial_state_ids"]:
                self.restore_state(app, row)
        self.check(app)
        return app

    def original_ids(self, later):
        return self.phases["later" if later else "initial"]

    def candidate(self, row):
        assert not row["access_compartments"], "Do not widen original source visibility"
        return EvidenceCandidate(
            tenant_id=TENANT,
            source_instance_id=SOURCE,
            source_item_key=row["evidence_id"],
            revision_key="archived-original",
            kind=EvidenceKind(row["evidence_kind"]),
            content=row["content"],
            source_created_at=datetime.fromisoformat(row["source_created_at"])
            if row["source_created_at"]
            else None,
            source_updated_at=datetime.fromisoformat(row["source_updated_at"])
            if row["source_updated_at"]
            else None,
            author_locator=row["author_locator"],
            source_locator=row["source_locator"],
            access=AccessLabel(tenant_id=TENANT),
            attributes=(
                *tuple(tuple(a) for a in row["attributes"]),
                ("archived_evidence_id", row["evidence_id"]),
                ("archived_source_instance", row["source_instance_id"]),
            ),
        )

    def add_records(self, app, *, later):
        app.evidence.register_source(
            SourceDescriptor(
                tenant_id=TENANT,
                source_instance_id=SOURCE,
                descriptor_version=1,
                source_type="archived-original",
                semantic_role="Exact original Alpen report",
                authority_notes="Original attributed record, not proof of unreported execution",
                freshness_notes="Controlled evidence withholding; original dates retained",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        ids = []
        for row in sorted(self.packet["sources"], key=lambda r: r["evidence_sequence"]):
            if row["evidence_id"] not in self.original_ids(later):
                continue
            command = "archive:" + row["evidence_id"]
            if later:
                evidence = app.evidence.append_for_identity(self.candidate(row), command).evidence
            else:
                evidence = app.evidence.append(self.candidate(row), command).evidence
                objects = tuple(
                    obj
                    for key, new in self.mapping["objects"].items()
                    if (obj := app.objects.get(TENANT, ObjectId(new), VIEWER)) is not None
                    and obj.canonical_name in row["content"]
                )
                bind_objects(app.objects, evidence, objects, VIEWER)
            self.mapping["evidence"][row["evidence_id"]] = str(evidence.evidence_id)
            ids.append(evidence.evidence_id)
        expected = self.original_ids(later)
        if not expected <= self.mapping["evidence"].keys():
            raise PermissionError("Not all selected phase originals entered native Evidence")
        for row in self.packet["sources"]:
            if row["evidence_id"] not in expected:
                continue
            item = app.evidence.get(
                TENANT, EvidenceId(self.mapping["evidence"][row["evidence_id"]]), VIEWER
            )
            if item is None or (
                item.candidate.content,
                item.candidate.author_locator,
                item.candidate.source_locator,
                dict(item.candidate.attributes).get("slack_thread_timestamp"),
            ) != (
                row["content"],
                row["author_locator"],
                row["source_locator"],
                dict(row["attributes"]).get("slack_thread_timestamp"),
            ):
                raise PermissionError(
                    "Native phase import changed an original or conversation relation"
                )
        return tuple(ids)

    def restore_state(self, app, row):
        owner = app.objects.get(TENANT, ObjectId(self.mapping["objects"][row["object_id"]]), VIEWER)
        run = RunId("archive:" + row["entry_version_id"])
        sources = tuple(
            EvidenceId(self.mapping["evidence"][e])
            for e in self.packet["support_closures"][row["entry_version_id"]]
        )
        context = app.retrieval.bootstrap(
            TENANT,
            VIEWER,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run,
                trigger_evidence_id=sources[0],
                object_ids=(owner.object_id,),
            ),
        )
        app.journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=TENANT,
                semantic_run_id=run,
                principal=VIEWER,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        head = (
            app.object_states.load(TENANT, VIEWER, context.snapshot, (owner.object_id,))
            .targets[0]
            .current
        )
        old = (
            next((e for e in head.active_entries if e.dimension == row["dimension"]), None)
            if head
            else None
        )
        identifier = "restored:" + row["entry_version_id"] + ":1"
        grounds = tuple(ObjectId(self.mapping["objects"][e]) for e in row["grounded_object_ids"])
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="revise" if old else "add",
            entry_id=old.entry_id if old else identifier,
            entry_version=old.entry_version + 1 if old else 1,
            entry_version_id=identifier,
            dimension=row["dimension"],
            statement=row["statement"],
            basis_evidence_ids=sources,
            grounded_object_ids=grounds,
            predecessor_version_id=old.entry_version_id if old else None,
            close_disposition=None,
            close_reason=None,
        )
        active = (
            *tuple(
                e
                for e in (head.active_entry_version_ids if head else ())
                if old is None or e != old.entry_version_id
            ),
            identifier,
        )
        effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=owner.object_id,
            expected_object_version=owner.object_version,
            expected_state_version=head.state_version if head else 0,
            expected_prior_effect_digest=head.effect_digest if head else None,
            supporting_evidence_ids=sources,
            grounded_object_ids=tuple(dict.fromkeys((owner.object_id, *grounds))),
            entry_mutations=(mutation,),
            active_entry_version_ids=active,
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest="1" * 64,
                model_evidence_ids=sources,
                trigger_evidence_ids=sources,
            ),
        )
        app.object_states.apply_effects(TENANT, run, VIEWER, (effect,))
        self.mapping["states"][row["entry_version_id"]] = identifier

    def check(self, app):
        assert not self.original_ids(False) & self.original_ids(True)
        for row in self.packet["sources"]:
            if row["evidence_id"] in self.original_ids(False):
                restored = app.evidence.get(
                    TENANT, EvidenceId(self.mapping["evidence"][row["evidence_id"]]), VIEWER
                )
                assert (
                    restored.candidate.content == row["content"]
                    and restored.candidate.source_locator == row["source_locator"]
                )
        with self.connect() as c:
            states = dict(
                c.execute(
                    "SELECT entry_version_id,statement FROM semantic_runs.object_local_state_entry_versions"
                ).fetchall()
            )
        for row in self.packet["states"]:
            if row["entry_version_id"] in self.mapping["states"]:
                assert states[self.mapping["states"][row["entry_version_id"]]] == row["statement"]
        initial_dates = [
            datetime.fromisoformat(row["source_created_at"])
            for row in self.packet["sources"]
            if row["evidence_id"] in self.original_ids(False)
        ]
        late_dates = [
            datetime.fromisoformat(row["source_created_at"])
            for row in self.packet["sources"]
            if row["evidence_id"] in self.original_ids(True)
        ]
        assert max(initial_dates) < min(late_dates)

    def need(self):
        return HumanInquiryNeed(
            requested_outcome="Understand Alpen company work represented by the available records and choose a worthwhile next evidence step.",
            materiality="Clarifying a consequential uncertainty, decision rationale or effective practice could improve company understanding. Choose what matters from the evidence; no particular question or person is prescribed.",
            source_entry_version_ids=tuple(sorted(self.mapping["states"].values())),
            focus_object_ids=(self.company,),
        )

    def prior_restore(self, app):
        original = self

        class Restore:
            def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
                seed = LearningSeedProposal(
                    ordinal=1,
                    hypothesis="Restore prior model-derived working knowledge unchanged",
                    why_useful="Prior-memory setup only; not a new inquiry or semantic quality result",
                    focus_object_ids=(original.company,),
                    source_entry_version_ids=tuple(
                        sorted(e.entry_version_id for e in request.frontier_entries)
                    ),
                )
                ids = select(LearningDiscoveryOutput(seeds=(seed,)))
                q = prepare(ids[0])
                q.read_capabilities({})
                q.explain(
                    "Exact recorded earlier model outputs; no new semantic judgment is authored by this setup."
                )
                changes = []
                for index, saved in enumerate(original.history):
                    changes.append(
                        CapabilityChange.model_validate_json(
                            json.dumps(
                                dict(
                                    key="prior-" + str(index),
                                    operation="create",
                                    provider_object_id=str(original.company),
                                    definition=saved["definition"],
                                    assessment=saved["assessment"],
                                    episode=saved["episodes"][0] if saved["episodes"] else None,
                                )
                            )
                        )
                    )
                q.publish_capabilities(
                    CapabilityPublication(
                        command_id="restore-prior-history", changes=tuple(changes)
                    ).model_dump(mode="json")
                )
                q.explain(
                    "Prior model-derived working knowledge restored as reported action, not verified ability."
                )
                q.submit(
                    fixture_output(
                        q.current(),
                        decision="no_candidate",
                        reason="Recorded prior-knowledge setup, no fresh semantic conclusion.",
                    )
                )

        setup = self.host(Restore())
        result = setup.human_inquiries.review(VIEWER, self.need(), "restore-prior-history")
        assert result.result.status == "completed"
        return result


class MechanicalLearning:
    model_version = "authored-native-control-v1"

    def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
        inv = next(iter(request.resumable_investigations), None)
        seed = LearningSeedProposal(
            ordinal=1,
            hypothesis=inv.question if inv else "What remains unclear about this company work?",
            why_useful="Authored native lifecycle control, not a live inquiry-quality result",
            focus_object_ids=request.human_need.focus_object_ids,
            source_entry_version_ids=tuple(
                sorted(e.entry_version_id for e in request.frontier_entries)
            ),
            resume_investigation_id=inv.investigation_id if inv else None,
        )
        for identifier in select(LearningDiscoveryOutput(seeds=(seed,))):
            q = prepare(identifier)
            c = q.current()
            entries = {e.entry_version_id: e for t in c.trajectories for e in t.entries}
            person = next(
                p
                for p in c.question_recipients
                if any(
                    e in entries and len(entries[e].statement) <= 2000
                    for e in p.state_entry_version_ids
                )
            )
            entry = next(
                entries[e]
                for e in person.state_entry_version_ids
                if e in entries and len(entries[e].statement) <= 2000
            )
            condition = (
                "A relevant participant or record clarifies the remaining company-work question."
            )
            output = fixture_output(
                c,
                decision="investigation",
                reason="Authored lifecycle account, not an independent semantic result.",
                grounding_trajectory_ids=tuple(
                    t.trajectory_id
                    for t in c.trajectories
                    if any(e.entry_version_id == entry.entry_version_id for e in t.entries)
                ),
                basis_entry_version_ids=(entry.entry_version_id,),
                proposal=LearningProposal(text=seed.hypothesis, resolution_test=condition),
            )
            from fyralis.semantic_loop import CapabilityHumanQuestion, LearningObservation

            output = output.model_copy(
                update={
                    "capability_review": capability_review(c),
                    "human_question": CapabilityHumanQuestion(
                        question="What context would clarify this work?",
                        condition=condition,
                        recipient_object_id=person.object_id,
                        routing_reason="Authored mechanical participant selection only",
                        value={
                            "expected_understanding": "Authored control: the participant's remaining work context.",
                            "why_it_matters": "Authored lifecycle fixture only; autonomous value is not established.",
                            "why_ask_now": "Authored control selects a participant with missing context; not a production contact judgment.",
                        },
                        routing_observations=(
                            LearningObservation(
                                entry_version_id=entry.entry_version_id, quote=entry.statement[:150]
                            ),
                        ),
                    ),
                }
            )
            q.explain(output.reason)
            q.submit(output)


class MechanicalIntake(AnswerIntake):
    def __init__(self, author):
        super().__init__()
        self.company_name = author
        self.no_state_change = True

    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        if kwargs["repair_feedback"] is None:
            from fyralis.providers import IdentityBatchLookup

            found = lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps(
                        {
                            "sources": [
                                {
                                    "source": sources[0]["source"],
                                    "names": [self.company_name],
                                }
                            ]
                        }
                    )
                )
            )
            assert found["sources"][0]["candidates"], found
            candidate = found["sources"][0]["candidates"][0]
            return {
                "identity_batch": {
                    "sources": [
                        {
                            "source": sources[0]["source"],
                            "decisions": {
                                "proposals": [
                                    {
                                        "action": "match",
                                        "mention": {
                                            "text": self.company_name,
                                            "passage": sources[0]["passages"][0]["handle"],
                                        },
                                        "targets": [candidate["selector"]],
                                        "reason": "Authored native no-State-change control for the named entity",
                                    }
                                ]
                            },
                        }
                    ]
                },
                "response": {
                    "kind": "finalize",
                    "objects": [],
                    "open_investigations": [],
                    "investigation_decisions": [],
                },
            }
        return super().propose_atomic_joint_batch(
            request, sources, search, lookup, current, **kwargs
        )


class MechanicalReader:
    def deliberate(self, turn):
        from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse

        e = turn.context.visible_evidence[0]
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(text=e.content, factual=True, citation_handles=(e.handle,)),
                    ),
                    coverage_statement="Authored cited-read control only.",
                ),
            )
        )


def current(app, identifier):
    return (
        [
            r.model_dump(mode="json")
            for r in app.scientific_learning_loop._investigations.read_current(
                VIEWER, (identifier,)
            )
        ]
        if identifier
        else []
    )


def question_request(a, key, *, mechanical=False):
    reader = VIEWER.model_copy(update={"principal_id": PrincipalId("colleague-reader")})
    subjects = tuple(
        ObjectId(a.mapping["objects"][r["object_id"]])
        for r in a.packet["objects"]
        if r["object_id"] in a.mapping["objects"] and r["canonical_name"] in ("Alpen Labs", "Alpen")
    )
    return QuestionRequest(
        tenant_id=TENANT,
        principal=reader,
        question_run_id=RunId(key),
        context_object_ids=subjects,
        context_evidence_ids=(EvidenceId(next(iter(a.mapping["evidence"].values()))),)
        if mechanical
        else (),
        question="Within these historical Alpen records, what is known about release work and deployment status, and what remains unresolved?",
    )


def structured(model, slug, prompt):
    class Grade(BaseModel):
        model_config = ConfigDict(extra="forbid")
        inquiry_grounding: str
        recipient_and_effort: str
        later_record_fit: str
        new_understanding: str
        unsupported_claims: str
        direction_value: str
        conclusion: str

    raw = model._run_structured_stage(
        prompt=prompt, schema=Grade.model_json_schema(), stage_slug=slug, response_label=slug
    )
    return Grade.model_validate_json(raw).model_dump(mode="json")


def create_trial(directory, model):
    directory.mkdir(parents=True, exist_ok=False)
    db = OwnedDatabase(directory)
    name, connect = db.create("archived-real-Alpen-inquiry")
    archive = Archive(connect)
    archive.initial()
    archive.prior_restore(None)
    save(directory / "mapping.json", archive.mapping)
    return db, name, archive, archive.host(model)


def prepare(directory):
    HumanInquiryDispatchGate(NATIVE_PROOF, ROOT)()
    fingerprint()  # Reject partial or unverified inputs before creating any trial.
    model = MechanicalLearning()
    db = None
    result = {}
    try:
        db, name, a, app = create_trial(directory, model)
        need = a.need()
        first = app.human_inquiries.review(VIEWER, need, "first-inquiry")
        assert first.question_id and first.investigation_id
        ids = a.add_records(app, later=True)
        original_later = next(
            r for r in a.packet["sources"] if r["evidence_id"] in a.original_ids(True)
        )
        intake = MechanicalIntake(original_later["author_locator"])
        native = SharedIdentityBatchRunner(app, intake, SEMANTIC).run(VIEWER, ids)
        assert native.acknowledged
        later = need.model_copy(
            update={
                "resume_investigation_id": first.investigation_id,
                "answer_evidence_id": ids[0],
                **({"answer_evidence_ids": ids} if len(ids) > 1 else {}),
            }
        )
        checkpoint = current_checkpoint(app, VIEWER, later)
        save(directory / "continuation-checkpoint.json", checkpoint)
        updated = review_current(app, VIEWER, later, checkpoint, "later-evidence")
        assert updated.investigation_id == first.investigation_id
        reader = a.host(MechanicalReader())
        request = question_request(a, "mechanical-reader", mechanical=True)
        answer = reader.answering.ask(request)
        assert answer.segments[0].citations
        assert reader.answering.ask(request).replayed
        cold_input = directory / "cold-input.json"
        save(
            cold_input,
            dict(
                database=name,
                mapping=a.mapping,
                request=request.model_dump(mode="json"),
                need=need.model_dump(mode="json"),
                later=later.model_dump(mode="json"),
                first=first.model_dump(mode="json"),
                updated=updated.model_dump(mode="json"),
            ),
        )
        cold = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--cold-input",
                str(cold_input.resolve()),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=45,
        )
        (directory / "cold-result.log").write_text(cold.stdout + cold.stderr)
        assert cold.returncode == 0, cold.stdout + cold.stderr
        checks = dict(
            exact_inputs=True,
            withholding=True,
            prior_learning=True,
            native_update=True,
            same_inquiry=True,
            cited_read=True,
            cold_replay=True,
            dispatch_refusal=True,
            complete_membership=True,
            current_continuation=True,
        )
        missing = Gate(directory / "missing.json")
        try:
            missing.check()
            raise AssertionError("Missing proof admitted")
        except (FileNotFoundError, PermissionError):
            pass
        result = dict(passed=True, fingerprint=fingerprint(), checks=checks)
        save(directory / "preflight.json", result)
    finally:
        if db:
            db.retire()
    return result


def cold(path):
    value = json.loads(path.read_text())

    def connect():
        return psycopg.connect(
            dbname=value["database"], application_name="fyralis-alpen-inquiry-cold"
        )

    # Completed replay uses its saved native requests, not a new packet/import or seed restore.
    app = compose_runtime(
        connect,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=NoModel(),
        semantic_config=SEMANTIC,
        clock=FrozenClock(NOW),
    )
    need = HumanInquiryNeed.model_validate_json(json.dumps(value["need"]))
    later = HumanInquiryNeed.model_validate_json(json.dumps(value["later"]))
    first = app.human_inquiries.review(VIEWER, need, "first-inquiry")
    updated = app.human_inquiries.review(VIEWER, later, "later-evidence")
    assert first.result.replayed and updated.result.replayed
    request = QuestionRequest.model_validate_json(json.dumps(value["request"]))
    answer = app.answering.ask(request)
    assert answer.replayed
    print(
        json.dumps(
            dict(
                review_replayed=True,
                answer_replayed=True,
                inquiry=current(app, updated.investigation_id),
            ),
            default=str,
        )
    )


def run(directory, proof):
    gate = Gate(proof)
    gate.check()
    calls = None
    db = None
    receipt = dict(fingerprint=fingerprint(), passed=False)
    try:
        calls = Calls(directory / "calls", gate)
        config = CodexCliConfig(
            **{
                k: v
                for k, v in PROFILE.items()
                if k
                in ("model", "reasoning_effort", "timeout_seconds", "learning_goal_timeout_seconds")
            }
        )
        model = ProductAskCliProvider(
            config,
            runner=calls.invoke,
            tool_runner=calls.invoke,
            mcp_event_sink=calls.event,
            mcp_tool_result_sink=calls.event,
            stage_preflight=calls.stage_preflight,
        )
        # Calls creates its own subdirectory, so create the isolated trial alongside it.
        db, name, a, app = create_trial(directory / "trial", model)
        save(
            directory / "authority.json",
            dict(
                user_request="go for it: execute the Alpen record/State/prior-learning inquiry loop",
                profile=PROFILE,
                source_snapshot=str(PACKET),
                no_employee_contact=True,
                no_old_allowance_or_pause_changes=True,
            ),
        )
        calls.budget.require_calls(6, "Alpen full value loop")
        calls.phase = "first-inquiry"
        need = a.need()
        first = app.human_inquiries.review(VIEWER, need, "first-inquiry")
        receipt["first"] = first.model_dump(mode="json")
        receipt["before_inquiry"] = current(app, first.investigation_id)
        save(directory / "receipt.json", receipt)
        assert first.result.status == "completed", (
            "First inquiry needs native attention; no automatic retry"
        )
        calls.phase = "colleague-before"
        before = app.answering.ask(question_request(a, "before-reading"))
        receipt["before_answer"] = before.model_dump(mode="json")
        save(directory / "receipt.json", receipt)
        ids = a.add_records(app, later=True)
        receipt["later_evidence_ids"] = [str(x) for x in ids]
        calls.phase = "real-later-record-intake"
        intake = SharedIdentityBatchRunner(app, model, SEMANTIC).run(VIEWER, ids)
        assert intake.acknowledged and intake.batch.status == "complete"
        receipt["intake"] = intake.model_dump(mode="json")
        save(directory / "receipt.json", receipt)
        with a.connect() as c:
            row = c.execute(
                "SELECT status FROM semantic_runs.investigations WHERE tenant_id=%s AND investigation_id=%s",
                (str(TENANT), first.investigation_id),
            ).fetchone()
        later = need.model_copy(
            update={
                "resume_investigation_id": first.investigation_id
                if row and row[0] == "open"
                else None,
                "answer_evidence_id": ids[0],
                **({"answer_evidence_ids": ids} if len(ids) > 1 else {}),
            }
        )
        calls.phase = "reconsider-later-evidence"
        checkpoint = current_checkpoint(app, VIEWER, later)
        save(directory / "continuation-checkpoint.json", checkpoint)
        updated = review_current(app, VIEWER, later, checkpoint, "later-evidence")
        receipt["updated"] = updated.model_dump(mode="json")
        receipt["after_inquiry"] = current(app, updated.investigation_id)
        save(directory / "receipt.json", receipt)
        assert updated.result.status == "completed", (
            "Review needs native attention; no automatic retry"
        )
        calls.phase = "colleague-after"
        request = question_request(a, "after-reading")
        answer = app.answering.ask(request)
        receipt["after_answer"] = answer.model_dump(mode="json")
        save(directory / "receipt.json", receipt)
        spent = calls.budget.snapshot()["physical_calls"]
        cold_input = directory / "cold-input.json"
        save(
            cold_input,
            dict(
                database=name,
                mapping=a.mapping,
                request=request.model_dump(mode="json"),
                need=need.model_dump(mode="json"),
                later=later.model_dump(mode="json"),
                first=first.model_dump(mode="json"),
                updated=updated.model_dump(mode="json"),
            ),
        )
        result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--cold-input",
                str(cold_input.resolve()),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=45,
        )
        (directory / "cold-result.log").write_text(result.stdout + result.stderr)
        assert result.returncode == 0, result.stdout + result.stderr
        assert calls.budget.snapshot()["physical_calls"] == spent
        receipt["cold"] = json.loads(result.stdout)
        save(directory / "receipt.json", receipt)
        calls.phase = "independent-value-review"
        late_sources = [r for r in a.packet["sources"] if r["evidence_id"] in a.original_ids(True)]
        initial_states = [
            r["statement"]
            for r in a.packet["states"]
            if r["entry_version_id"] in a.packet["initial_state_ids"]
        ]
        receipt["independent_review"] = structured(
            model,
            "alpen-inquiry-value-review",
            "Independently assess the recorded historical Alpen experiment. You did not author its inquiry. Evaluate whether the actual question was consequential, grounded, neutral, concise and routed to a person supported by dated evidence. Determine whether the later original record actually answers it, only partly addresses it, contradicts it or is irrelevant. The record was not written in response to this question: do not call it an employee reply. Compare the before/after inquiry and colleague answers for new supported understanding and useful directions. Trace factual claims to provided source material. Flag invented causation, artifact continuity, completion, current responsibilities, or universal policy from a single report. Assess uncertainty and any valuable missed question. Do not reward valid JSON, question counts or confident prose. No desired verdict or intended recipient is supplied. State the limitations of a curated historical snapshot and missing real employee effort.\n"
            + json.dumps(
                dict(
                    initial_state=initial_states,
                    initial_originals=[
                        r for r in a.packet["sources"] if r["evidence_id"] in a.original_ids(False)
                    ],
                    prior_knowledge=a.history,
                    later_original=late_sources,
                    observed=receipt,
                ),
                default=str,
            ),
        )
        receipt["passed"] = True
    except BaseException as error:
        receipt["failure"] = dict(
            type=type(error).__name__, message=str(error), traceback=traceback.format_exc()
        )
        raise
    finally:
        if calls:
            receipt["usage"] = calls.budget.snapshot()
            receipt["dispatch"] = calls.budget.admission_status()
            calls.close()
        save(directory / "receipt.json", receipt)
        if db:
            db.retire()
    return receipt


def main():
    global PACKET, SOURCE_CHECK, STUDY_KIND, NATIVE_PROOF
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path)
    parser.add_argument("--cold-input", type=Path)
    parser.add_argument("--packet", type=Path)
    parser.add_argument("--source-check", type=Path)
    parser.add_argument("--native-proof", type=Path)
    parser.add_argument("--study-kind", choices=("historical_withholding",))
    args = parser.parse_args()
    if args.cold_input:
        cold(args.cold_input)
        return
    if not all((args.packet, args.source_check, args.native_proof, args.study_kind)):
        parser.error("Select explicit packet, source-check, native-proof and historical study kind")
    PACKET, SOURCE_CHECK, NATIVE_PROOF, STUDY_KIND = (
        args.packet,
        args.source_check,
        args.native_proof,
        args.study_kind,
    )
    if args.output is None or args.prepare == args.authorize_live:
        parser.error("Choose prepare or authorized live and a fresh output path")
    if args.authorize_live and args.preflight is None:
        parser.error("Live requires source-bound preflight")
    if args.authorize_live and args.output.exists():
        parser.error("Refuse to reopen an existing trial/allowance")
    result = prepare(args.output) if args.prepare else run(args.output, args.preflight)
    print(json.dumps(result, default=str), flush=True)


if __name__ == "__main__":
    main()
