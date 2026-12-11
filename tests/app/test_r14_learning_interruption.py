"""Bound a mixed Learning backlog, then recover the original published result."""

import asyncio
import json

import pytest

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectKind
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    LearningAssessedCase,
    LearningBudgetPaused,
    LearningDiscoveryOutput,
    LearningHypothesisOutput,
    LearningMeaningAssessment,
    LearningObservation,
    LearningProposal,
    LearningSeedProposal,
    PostgresInvestigationStore,
    PostgresLearningStateWriter,
    PostgresObjectLocalStateStore,
    PostgresScientificLearningLoop,
)
from tests.app.test_database_transactions import host_pools as host_pools
from tests.app.test_r14_assimilation_revision_recovery import pooled_company as pooled_company
from tests.capabilities.test_inquiry_loop import NoModel
from tests.product.test_goal_work_recovery_journey import BrowserRoutes
from tests.retrieval.conftest import commit_evidence, register_object
from tests.support.app_background_learning import _batches
from tests.support.observed_states import _seed_connected_observed_states
from tests.support.semantic_loop_native_learning_effect import capability_review

RELEASES = (
    "Atlas",
    "Beacon",
    "Comet",
    "Delta",
    "Echo",
    "Foxtrot",
    *(f"Project {number}" for number in range(7, 35)),
)
WORKFLOW = "Release Readiness Workflow"
HOLD = "Does the checklist hold releases enrolled in the named manual rollback gate?"
CAUSATION = "Does unassigned rollback ownership cause a hold on every release path?"
FINDING = (
    "The named manual approval gate held Atlas and Beacon pending a rollback owner. "
    "The recorded requirement applies to that gate."
)
UNISSUED = "unissued-learning-stress-observation"


def records():
    rows = (
        ("Atlas", "manual gate held until the change owner named a rollback owner"),
        ("Beacon", "manual gate held until the reviewer named a rollback owner"),
        ("Comet", "automated path passed despite no named rollback owner"),
        ("Delta", "manual checklist waived and held for unrelated test failures"),
        ("Echo", "manual gate accepted a recorded rollback owner"),
        ("Foxtrot", "automated path held on a dependency with a named owner"),
        *(
            (name, f"closeout recorded an unrelated review of deployment wave {index}")
            for index, name in enumerate(RELEASES[6:], start=7)
        ),
    )
    return tuple(
        (
            f"{WORKFLOW} reviewed {name}. The {outcome}.",
            f"{name}: {outcome}.",
            f"{WORKFLOW} recorded {name}: {outcome}.",
        )
        for name, outcome in rows
    )


def project_entry(index):
    return f"learning-runtime-entry-{index}-v1"


class Research:
    """Drive only the model boundary. Native Learning owns all validation and writes."""

    def __init__(self, *, resume=None):
        self.resume = resume
        self.discoveries = []
        self.provider_sessions = 0
        self.seed_ids = ()
        self.source_pages = ()
        self.rejected_unissued = False

    def run_learning_pass_with_tools(self, discovery, select, prepare, *, resume_seed_ids=None):
        self.provider_sessions += 1
        if resume_seed_ids is not None:
            assert self.resume is not None
            _, narrow = self.resume.seed_ids
            assert resume_seed_ids == (narrow,)
            self.complete_original(prepare(narrow))
            return

        entries = {entry.entry_version_id: entry for entry in discovery.frontier_entries}
        self.discoveries.append(tuple(entries))
        if project_entry(1) not in entries:
            assert select(LearningDiscoveryOutput()) == ()
            return
        assert self.resume is None
        seeds = []
        for ordinal, hypothesis, indices in ((1, CAUSATION, (3, 4)), (2, HOLD, (1, 2))):
            candidates = tuple(entries[project_entry(index)] for index in indices)
            seeds.append(
                LearningSeedProposal(
                    ordinal=ordinal,
                    hypothesis=hypothesis,
                    why_useful="Compare actual hold conditions before advising a new release.",
                    focus_object_ids=tuple(sorted(entry.object_id for entry in candidates)),
                    source_entry_version_ids=tuple(entry.entry_version_id for entry in candidates),
                )
            )
        self.seed_ids = select(LearningDiscoveryOutput(seeds=tuple(seeds)))
        broad, narrow = (prepare(seed_id) for seed_id in self.seed_ids)
        contrast = {
            entry.entry_version_id: entry
            for history in broad.current().trajectories
            for entry in history.entries
        }
        assert "passed despite no named rollback owner" in contrast[project_entry(3)].statement
        assert "unrelated test failures" in contrast[project_entry(4)].statement
        reason = "Automation passed without an owner and the waiver had a different hold cause."
        assert broad.explain is not None
        broad.explain(reason)
        abstained = broad.submit(
            LearningHypothesisOutput(
                decision="no_candidate",
                reason=reason,
                capability_review=capability_review(broad.current()),
            )
        )
        assert abstained["outcome"]["disposition"] == "no_candidate"
        narrow.search(("manual rollback gate held Atlas Beacon",), rationale="Check both holds.")
        assert narrow.read_source is not None and narrow.checkpoint_budget is not None
        self.source_pages = tuple(
            narrow.read_source(f"synthetic://learning-runtime-{index}/readiness/r1")
            for index in (1, 2)
        )
        assert narrow.checkpoint_budget({"tool": "provider_deadline"})["status"] == "budget_paused"
        raise LearningBudgetPaused("Controlled interruption after both original source reads")

    def complete_original(self, question):
        assert self.resume is not None
        context = question.current()
        assert len(context.search_rounds) == 1
        self.source_pages = tuple(
            page.model_dump(mode="json") for page in context.source_read_pages
        )
        assert self.source_pages == self.resume.source_pages
        assert question.explain is not None and question.read_source is not None
        offered = {
            entry.entry_version_id: entry
            for history in context.trajectories
            for entry in history.entries
        }
        cases = tuple(
            LearningAssessedCase(
                scope=f"{name} own release and hold",
                observations=(
                    LearningObservation(
                        entry_version_id=project_entry(index),
                        quote=offered[project_entry(index)].statement,
                    ),
                ),
                grounding=True,
                falsification_test=index == 2,
                counterexample=False,
            )
            for index, name in enumerate(RELEASES[:2], start=1)
        )
        owner = next(
            candidate for candidate in context.owner_candidates if candidate.is_company_fallback
        )
        assessment = LearningMeaningAssessment(
            claim_change="new",
            comparison_unit="One named release enrolled in the manual gate",
            cases=cases,
            case_separation="Atlas and Beacon report separate change events and reviewers.",
            contribution="additional_understanding",
            contribution_explanation="Two separately recorded holds bound the manual rule.",
            related_entry_version_ids=(),
            owner_object_id=owner.object_id,
            owner_reason="The release team owns this cross-project operating record.",
        )
        decision = LearningHypothesisOutput(
            decision="learned_belief",
            proposal=LearningProposal(dimension="manual rollback hold", text=FINDING),
            assessment=assessment,
            reason="Both exact source records describe the same limited manual gate.",
            capability_review=capability_review(context),
        )
        question.explain(decision.reason)
        invalid = decision.model_copy(
            update={
                "assessment": assessment.model_copy(
                    update={"related_entry_version_ids": (UNISSUED,)}
                )
            },
        )
        with pytest.raises(ValueError, match="unissued related State"):
            question.submit(invalid)
        self.rejected_unissued = True
        assert question.submit(decision)["status"] == "accepted"


def observed_state(connect):
    with connect() as connection:
        return connection.execute(
            "SELECT entry_version_id,statement,basis_evidence_ids FROM "
            "semantic_runs.object_local_state_entry_versions WHERE formation_mode='observed' "
            "ORDER BY entry_version_id"
        ).fetchall()


async def verify_signed_readback(
    connect, clock, locks, principal, owner, entry_id, statement, originals, tmp_path
):
    def signed():
        return BrowserRoutes(
            compose_runtime(connect, NoModel(), clock=clock, session_locks=locks),
            GoalHostPolicy(
                principal=principal,
                actor_object_id=owner.object_id,
                product_goal_owner_object_ids=frozenset({owner.object_id}),
            ),
            tmp_path,
        )

    browser = await asyncio.to_thread(signed)
    code, _, response = await browser.send(
        "POST",
        "/api/ask",
        {
            "request_id": "wide-learning-readback",
            "question": "Read the saved manual release finding.",
            "state_entry_version_id": entry_id,
        },
    )
    if code == 202:
        code, _, response = await browser.send(
            "GET", f"/api/ask/{response['conversation_id']}/events"
        )
    assert code == 200 and response["status"] == "completed", response
    assert response["answer_origin"] == "stored_state"
    assert response["state_entry_version_id"] == entry_id
    (segment,) = response["segments"]
    assert segment["text"] == statement
    assert {citation["evidence_id"] for citation in segment["citations"]} == set(originals)
    cold = await asyncio.to_thread(signed)
    code, _, reopened = await cold.send("GET", f"/api/ask/{response['conversation_id']}")
    assert code == 200 and reopened["segments"] == response["segments"], reopened
    for identifier, original in originals.items():
        code, _, record = await cold.send("GET", f"/api/evidence/{identifier}")
        assert code == 200 and record["content"] == original, record


def test_learning_drains_wide_frontier_after_interrupted_research(
    pooled_company, instant, tenant, monkeypatch, tmp_path
):
    class ProviderProcessStopped(BaseException):
        pass

    connect, locks = pooled_company
    clock = FrozenClock(instant)
    app = compose_runtime(connect, NoModel(), clock=clock, session_locks=locks)
    evidence_ledger, object_registry = app.evidence, app.objects

    def worker(model):
        state = PostgresObjectLocalStateStore(connect, clock=clock)
        retrieval = PostgresRetrieval(connect, clock=clock)
        loop = PostgresScientificLearningLoop(
            connect,
            model,
            state,
            PostgresLearningStateWriter(connect, state, clock=clock),
            PostgresInvestigationStore(connect, clock=clock),
            clock=clock,
            retrieval=retrieval,
        )
        return BackgroundLearningWorker(connect, loop, retrieval, clock=clock, session_locks=locks)

    corpus = records()
    principal, _, _, _ = _seed_connected_observed_states(
        connect,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        owner_count=len(RELEASES),
        observed_records=corpus,
    )
    owner = register_object(
        object_registry,
        tenant,
        "Release team",
        "learning-stress-owner",
        kind=ObjectKind.ORGANIZATION,
    )
    initial_observed = observed_state(connect)
    assert len(initial_observed) == 68
    assert len({identifier for _, _, ids in initial_observed for identifier in ids}) == 34

    _batches(connect, principal, 1, 5)
    original = Research()
    first = worker(original).run_once(principal, fallback_owner_object_id=owner.object_id)
    assert first["status"] == "budget_paused", first
    assert first["through_batch_count"] == 5 and len(original.discoveries[0]) == 64
    assert first["learning_pass"]["provider_sessions"] == 1
    assert first["learning_pass"]["paused_seed_ids"] == [original.seed_ids[1]]
    assert [outcome["disposition"] for outcome in first["seed_outcomes"]] == ["no_candidate"]
    job_id = first["job_id"]

    late = commit_evidence(
        evidence_ledger,
        tenant,
        source="learning-stress-late",
        item="readiness",
        content="Late authorized change to the manual gate after job claim.",
        compartments=principal.compartments,
    )
    _batches(connect, principal, 6, 10)
    assert late.evidence_sequence > first["snapshot"]["evidence_cutoff_sequence"]
    resumed = Research(resume=original)
    cold = worker(resumed)

    def stop_after_recovery_commit(*_args, **_kwargs):
        raise ProviderProcessStopped

    with monkeypatch.context() as fault:
        fault.setattr(cold, "_execute", stop_after_recovery_commit)
        with pytest.raises(ProviderProcessStopped):
            cold.resume_failed(principal, job_id)
    assert resumed.provider_sessions == 0
    cold = worker(resumed)
    recovered = cold.run_once(principal, max_passes=1)
    assert recovered["status"] == "running", recovered
    assert recovered["job_id"] == job_id and recovered["snapshot"] == first["snapshot"]
    assert recovered["learning_pass"]["provider_sessions"] == 2
    assert not resumed.discoveries and resumed.rejected_unissued
    broad, learned = recovered["seed_outcomes"]
    assert broad == first["seed_outcomes"][0]
    assert learned["seed_id"] == original.seed_ids[1]
    assert learned["disposition"] == "learned_belief" and learned["search_count"] == 1
    assert recovered["processed_through_sequence"] < first["observed_through_sequence"]

    finishing = Research(resume=original)
    drain = worker(finishing)
    completed = drain.run_once(principal)
    assert completed["status"] == "completed", completed
    assert (
        completed["job_id"] == job_id and completed["seed_outcomes"] == recovered["seed_outcomes"]
    )
    discoveries = (*original.discoveries, *finishing.discoveries)
    assert all(1 <= len(entries) <= 64 for entries in discoveries)
    assert {version for entries in discoveries for version in entries} == {
        version for version, _, _ in initial_observed
    }
    assert completed["processed_through_sequence"] == first["observed_through_sequence"]
    advancing = [
        (item["from_learning_sequence"], item["through_learning_sequence"])
        for item in completed["passes"]
        if item["from_learning_sequence"] < item["through_learning_sequence"]
    ]
    assert advancing == [
        (0, recovered["processed_through_sequence"]),
        (recovered["processed_through_sequence"], first["observed_through_sequence"]),
    ]
    opportunities = [item["frontier"]["subject_opportunities"] for item in completed["passes"]]
    assert all(len(items) <= 4 for items in opportunities)
    assert max(map(len, opportunities)) == 4
    covered = [
        (item["subject_object_id"], version)
        for items in opportunities
        for item in items
        for version in item["source_entry_version_ids"]
    ]
    assert len(set(covered)) == len(covered) and len(covered) >= len(corpus)
    assert observed_state(connect) == initial_observed
    with connect() as connection:
        assert connection.execute(
            "SELECT receipt_id FROM workflow_assimilation.learning_pending_receipts ORDER BY 1"
        ).fetchall() == [(f"batch:batch-{n}",) for n in (10, 6, 7, 8, 9)]
        (publication,) = connection.execute(
            "SELECT entry_version_id,object_id,statement,basis_state_entry_version_ids,"
            "basis_evidence_ids,learning_receipt_digest "
            "FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchall()
        assert connection.execute("SELECT count(*) FROM semantic_runs.searches").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.learning_pending_work"
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM tool_execution.actions").fetchone() == (0,)

    next_job = drain.run_once(principal)
    assert next_job["status"] == "completed" and next_job["job_id"] != job_id
    assert next_job["through_batch_count"] == 10 and next_job["seed_outcomes"] == []
    assert drain.run_once(principal)["status"] == "not_due"
    assert original.provider_sessions == resumed.provider_sessions == 1
    assert finishing.provider_sessions == len(finishing.discoveries) > 1
    entry_id, object_id, statement, basis, originals, digest = publication
    assert object_id == str(owner.object_id) and statement == FINDING
    assert set(basis) == {project_entry(1), project_entry(2)}
    basis_ids = {version: ids[0] for version, _, ids in initial_observed if version in basis}
    assert set(originals) == set(basis_ids.values())
    assert digest == learned["admission_receipt"]["receipt_digest"]
    original_texts = {basis_ids[project_entry(index)]: corpus[index - 1][0] for index in (1, 2)}
    asyncio.run(
        verify_signed_readback(
            connect,
            clock,
            locks,
            principal,
            owner,
            entry_id,
            statement,
            original_texts,
            tmp_path,
        )
    )
    witness = {
        "offered_entries": discoveries,
        "observed_watermark_progress": advancing,
        "subject_opportunities_per_pass": list(map(len, opportunities)),
        "observed_originals": len(corpus),
        "searches": learned["search_count"],
        "same_job_after_restart": recovered["job_id"] == completed["job_id"] == job_id,
        "settled": [item["disposition"] for item in completed["seed_outcomes"]],
        "late_source_sequence": late.evidence_sequence,
        "whole_receipt_counts": [first["through_batch_count"], next_job["through_batch_count"]],
        "publication": statement,
        "basis_entries": sorted(basis),
        "signed_originals": list(original_texts.values()),
        "provider_sessions": [
            original.provider_sessions,
            resumed.provider_sessions,
            finishing.provider_sessions,
        ],
    }
    (tmp_path / "learning-stress.json").write_text(json.dumps(witness, sort_keys=True) + "\n")
