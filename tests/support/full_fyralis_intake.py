"""Fresh Jira observations through native Assimilation, Learning, and signed Ask."""

import asyncio
import json
from dataclasses import dataclass
from datetime import timedelta

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.source_trial import TrialImportLimitsV1
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from fyralis.connectors import (
    JiraCloudCaptureClientV1,
    JiraCloudCaptureLimitsV1,
    SourceRuntimeCredentialV1,
    normalize_jira_trial_capture_v2,
)
from fyralis.connectors.runtime import JiraTrialObservationSpoolV2, TrialFileCustody
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, RunId, SourceInstanceId
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningProposal,
    LearningSeedProposal,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from tests.product.test_product_human_feedback import browser
from tests.product.test_unified_ask import ask, request
from tests.support.connectors_jira_trial_capture_normalize import _config, _fixture
from tests.support.connectors_source_http import mock_source
from tests.support.semantic_loop_scientific_learning import ScientificModel

SOURCE = SourceInstanceId("jira:full-fyralis-fixture")
BASELINE_ISSUE = "20001"
PRIOR_REPORT = "The prior comparable audit recorded 19% conversion with manual review."
EXCLUDED_REPORT = "An unrelated noncomparable workflow reported 27% conversion."
MARKER = "Synthetic CRM original:"
LEARNED = (
    "In the two comparable pipeline audits, conversion was below the 25% target "
    "with manual qualification. This comparison does not establish a causal effect."
)


@dataclass(frozen=True)
class IntakeJourney:
    baseline_evidence_id: EvidenceId
    cited_evidence_ids: tuple[EvidenceId, ...]
    learned_entry_version_id: str
    answer: dict


def check_audit_answer(answer, expected):
    """Score the requested two labeled statements with each statement's own original."""
    actual = [
        (segment["text"], tuple(citation["evidence_id"] for citation in segment["citations"]))
        for segment in answer["segments"]
        if segment["factual"]
    ]
    assert actual == expected, (actual, expected)
    assert len(answer["segments"]) == len(expected)
    assert not answer.get("message_receipt")


async def qualify_audit_comparison(app, headers, baseline, prior):
    # The question specifies the answer format. Rates and source IDs stay in the scorer.
    question = (
        "What conversion rates do the current pipeline audit and the prior comparable audit "
        "report? Give exactly two cited statements in order, 'Current audit: N%' and "
        "'Prior audit: N%'. Each statement must cite its own original."
    )
    answer = await ask(
        app,
        headers,
        {
            "request_id": "audit-comparison",
            "question": question,
            "message_text": question,
        },
    )
    status, saved = await request(app, headers, "/ask/" + answer["conversation_id"])
    assert status == 200 and saved["segments"] == answer["segments"]
    expected = [("Current audit: 18%", (baseline,)), ("Prior audit: 19%", (prior,))]
    check_audit_answer(saved, expected)
    for identifier, original_fact in (
        (baseline, "conversion=18%; qualified population=100"),
        (prior, "prior comparable audit recorded 19% conversion"),
    ):
        status, original = await request(app, headers, "/evidence/" + identifier)
        assert status == 200 and original_fact in original["content"]
    return saved


def _jira_issue(issue_id, summary, report, updated, *, created=None):
    issue = json.loads(_fixture("issues_page_1.json"))["issues"][0]
    issue.update(id=issue_id, key=f"SAFE-{int(issue_id) - 20000}")
    issue["fields"].update(
        summary=summary,
        comment={"total": 0},
        created=(created or updated - timedelta(days=7)).isoformat(),
        updated=updated.isoformat(),
        description={
            "type": "doc",
            "version": 1,
            "content": [
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": report}],
                }
            ],
        },
    )
    return issue


def _baseline_report(conversion):
    return (
        f"{MARKER} conversion={conversion}%; qualified population=100; "
        "approved local workflow available. Method: independent pipeline audit."
    )


def _capture(connect, root, clock, principal, issues):
    config = _config(tenant_id=str(principal.tenant_id), source_instance_id=str(SOURCE))
    limits = JiraCloudCaptureLimitsV1(
        acquisition_workers=1,
        max_issue_pages_per_project=1,
        max_issues=len(issues),
        max_requests=3,
    )
    custody = TrialFileCustody(root / "capture")
    payload = json.dumps({"isLast": True, "nextPageToken": None, "issues": issues}).encode()
    scheduled = [(200, {}, _fixture("myself.json")), (200, {}, payload)]
    with mock_source(scheduled) as (loopback, requests):
        captured = JiraCloudCaptureClientV1(
            config,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-only")),
            limits=limits,
            provider_free_base_url=loopback,
            sleep=lambda _: None,
        ).capture(custody)
        assert [path for path, _ in requests] == ["/rest/api/3/myself", "/rest/api/3/search/jql"]
        assert not scheduled
    assert captured.issue_count == len(issues)
    spool = JiraTrialObservationSpoolV2(root / "spool", custody.verify_sealed())
    normal = normalize_jira_trial_capture_v2(custody, config, spool, limits=limits)
    assert normal.staged == len(issues) and not normal.skip_reasons
    spool.seal(skips=normal.skip_reasons, truncations=normal.truncation_reasons)
    importer = JiraTrialSourceImporterV3(connect, clock=clock)
    bounds = TrialImportLimitsV1(
        max_observations=len(issues), max_evidence=len(issues), cohort_size=len(issues)
    )
    receipt = importer.run(spool, root / "native-import.json", limits=bounds)
    assert receipt.evidence_count == receipt.pending_routes == len(issues)
    assert importer.run(spool, root / "native-replay.json", limits=bounds) == receipt
    assert (root / "native-import.json").read_bytes() == (root / "native-replay.json").read_bytes()
    ledger = EvidenceLedger(connect, clock=clock)
    originals = {}
    for issue in issues:
        key = f"jira:issue:{issue['id']}"
        head = ledger.head(principal.tenant_id, SOURCE, key)
        assert head is not None
        original = ledger.get(principal.tenant_id, head.evidence_id, principal)
        assert original is not None
        originals[issue["id"]] = original
    return originals


class ObservedAuditModel:
    """Translate the captured reports into their attributed, case-specific State."""

    def deliberate(self, turn):
        triggers = set(turn.context.trigger.evidence_handles)
        objects = {item.handle: item for item in turn.context.resolved_objects}
        updates = []
        for evidence in turn.context.visible_evidence:
            if evidence.handle not in triggers:
                continue
            issue_key = evidence.source_locator.rsplit("/", 1)[-1]
            target = next(
                handle
                for handle in evidence.bound_object_handles
                if objects[handle].canonical_name.startswith(issue_key + " ")
            )
            project = next(
                handle
                for handle in evidence.bound_object_handles
                if objects[handle].kind == "project"
            )
            report = evidence.content.split("\n\n")[-1]
            updates.append(
                UpdateObjectStateCall(
                    object=target,
                    add=(
                        StateEntryAdd(
                            dimension="What did the pipeline audit report?",
                            epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                            statement=report,
                            basis_evidence_handles=(evidence.handle,),
                            contextual_objects=(project,),
                        ),
                    ),
                )
            )
        assert len(updates) == len(triggers)
        return SemanticTurnResponse(calls=tuple(updates))


class CompareAudits(ScientificModel):
    def discover_learning(self, request):
        selected = tuple(
            entry
            for entry in request.frontier_entries
            if any(report in entry.statement for report in (MARKER, PRIOR_REPORT, EXCLUDED_REPORT))
        )
        assert len(selected) == 3, [(e.object_name, e.statement) for e in request.frontier_entries]
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis="Compare conversion in manual-qualification audits.",
                    why_useful="The comparison informs the next reviewed intervention.",
                    focus_object_ids=tuple(sorted(entry.object_id for entry in selected)),
                    source_entry_version_ids=tuple(entry.entry_version_id for entry in selected),
                ),
            ),
        )

    def _scientific_output(self, request):
        selected = [
            case
            for case in request.trajectories
            if any(
                text in entry.statement for entry in case.entries for text in (MARKER, PRIOR_REPORT)
            )
        ]
        assert len(selected) == 2
        selected_ids = tuple(case.trajectory_id for case in selected)
        return fixture_output(
            request,
            decision="learned_belief",
            reason="Two matched reports support only a narrow noncausal comparison.",
            grounding_trajectory_ids=selected_ids,
            falsification_trajectory_ids=(selected_ids[1],),
            basis_entry_version_ids=tuple(
                sorted(entry.entry_version_id for case in selected for entry in case.entries)
            ),
            proposal=LearningProposal(
                dimension="conversion in comparable manual-qualification audits",
                text=LEARNED,
            ),
        )


class NoAskModel:
    def deliberate(self, _turn):
        raise AssertionError("Selected stored State must not invoke a model")


def run_intake_journey(
    connect,
    root,
    clock,
    principal,
    fallback_owner_object_id,
    *,
    session_locks,
):
    updated = clock.now() - timedelta(days=1)
    originals = _capture(
        connect,
        root,
        clock,
        principal,
        [
            _jira_issue(
                BASELINE_ISSUE,
                "Current pipeline audit",
                _baseline_report(18) + " Current qualification uses manual review."
                " The approved simulator intervention is to apply the local conversion workflow"
                " once in Company files, then read it back. The next audit measures the outcome.",
                updated,
            ),
            _jira_issue(
                "20002",
                "Comparable prior pipeline audit",
                PRIOR_REPORT + " The independent audit used the same 100-opportunity cohort,"
                " the same conversion metric and the same 25% target.",
                updated,
            ),
            _jira_issue(
                "20003",
                "Excluded pipeline audit",
                EXCLUDED_REPORT,
                updated,
            ),
            _jira_issue(
                "20004", "Inbound audit", "Inbound conversion uses a different measure.", updated
            ),
            _jira_issue(
                "20005", "Renewal audit", "Renewal review is outside this cohort.", updated
            ),
        ],
    )
    tenant = principal.tenant_id
    runtime = compose_runtime(
        connect,
        ObservedAuditModel(),
        clock=clock,
        scientific_learning_model=CompareAudits(write=True),
        session_locks=session_locks,
    )
    with connect() as conn:
        rows = conn.execute(
            "SELECT event_id, evidence_id FROM evidence.route_outbox "
            "WHERE tenant_id=%s AND evidence_id=ANY(%s) AND status='pending' AND identity_ready "
            "ORDER BY evidence_id",
            (tenant, [item.evidence_id for item in originals.values()]),
        ).fetchall()
    learning = runtime.learning_worker
    assert learning is not None and len(rows) == 5
    for i, (event_id, evidence_id) in enumerate(rows):
        if i == 4:
            assert learning.run_once(principal)["status"] == "not_due"
        result = runtime.assimilation.run_frozen_batch(
            tenant, principal, "full-fyralis-intake", (event_id,)
        )
        assert result.acknowledged and result.batch.status == "complete", result.batch
        assert tuple(member.evidence_id for member in result.batch.members) == (evidence_id,)
    completed = learning.run_once(principal, fallback_owner_object_id=fallback_owner_object_id)
    assert completed["status"] == "completed", completed
    assert completed["through_batch_count"] == 5
    receipts = [
        entry
        for outcome in completed["seed_outcomes"]
        if outcome["disposition"] == "learned_belief" and outcome["state_write"]
        for entry in outcome["state_write"]["object_state_receipt"]["updates"]
    ]
    assert receipts, completed["seed_outcomes"]
    assert learning.run_once(principal)["status"] == "not_due"
    fresh = compose_runtime(connect, NoAskModel(), clock=clock, session_locks=session_locks)
    fresh_snapshot = fresh.retrieval.bootstrap(
        tenant,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("full-fyralis-learned-read"),
            question="Open the learned pipeline comparison",
        ),
    ).snapshot
    comparable = {originals[key].evidence_id for key in (BASELINE_ISSUE, "20002")}
    all_originals = {original.evidence_id: original for original in originals.values()}
    targets = fresh.object_states.load(
        tenant, principal, fresh_snapshot, tuple(dict.fromkeys(r["object_id"] for r in receipts))
    ).targets
    candidates = [
        entry
        for target in targets
        if target.current is not None
        for entry in target.current.active_entries
        if entry.formation_mode == "synthesized"
        and comparable <= set(entry.basis_evidence_ids) <= all_originals.keys()
    ]
    assert len(candidates) == 1, [
        (entry.statement, entry.basis_evidence_ids) for entry in candidates
    ]
    (learned,) = candidates
    cited = learned.basis_evidence_ids
    assert learned.statement == LEARNED and set(cited) == comparable
    app, _, headers = browser(
        fresh,
        GoalHostPolicy(
            principal=principal, product_goal_owner_object_ids=frozenset({fallback_owner_object_id})
        ),
    )

    async def read():
        answer = await ask(
            app,
            headers,
            {
                "request_id": "full-fyralis-ask",
                "question": "Read the selected pipeline comparison.",
                "state_entry_version_id": learned.entry_version_id,
            },
        )
        assert answer["answer_origin"] == "stored_state"
        (claim,) = answer["segments"]
        assert claim["factual"] and claim["text"] == learned.statement
        assert {citation["evidence_id"] for citation in claim["citations"]} == set(cited)
        for identifier in cited:
            original = all_originals[identifier]
            status, opened = await request(app, headers, f"/evidence/{original.evidence_id}")
            assert status == 200 and opened["content"] == original.candidate.content
        return answer

    return IntakeJourney(
        originals[BASELINE_ISSUE].evidence_id, cited, learned.entry_version_id, asyncio.run(read())
    )
