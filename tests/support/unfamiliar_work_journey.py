"""Ordinary authenticated API journey and independent native qualification.

Control models below are explicitly zero-call scaffolding. The live runner must supply real
Ask/authoring/Work models; the journey never substitutes controls after a failure.
"""

import asyncio
import json
from pathlib import Path
from urllib.parse import quote

from fyralis.app import GoalHostPolicy
from fyralis.app.workflow_qualification import (
    WorkflowQualificationReader,
    WorkflowQualificationSource,
    workflow_method_digest,
)
from fyralis.execution.workflow_authoring import (
    WorkflowApplicabilityReason,
    WorkflowDraft,
    WorkflowSelection,
)
from fyralis.foundation import EvidenceId
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import canonical_json
from scripts.unfamiliar_work_oracle import check
from tests.product.test_product_human_feedback import browser
from tests.retrieval.conftest import commit_evidence
from tests.support.unfamiliar_company_scenario import upload
from tests.support.unfamiliar_company_work import (
    combined_control_draft,
    document_ability,
    repository_ability,
)


def case_values(case):
    return {k: v for k, v in case.items() if k not in {"case", "commit"}}


def message(case, *, reuse=False):
    return (
        (
            "Please prepare a fresh customer implementation handover bundle"
            if reuse
            else "Prepare a customer implementation handover bundle"
        )
        + ". Include an exact local source packet with installed static checks and no extra packet "
        "sources, plus Word, PDF and Markdown preserving the complete approved text. "
        "Use the supplied title, heading Approved instructions, complete source text and exact "
        "confirmed-owner line. Prepare locally; no delivery, deployment or customer acceptance. "
        "Compose the two partial recorded methods if no saved whole method applies. "
        "Future method scope: Prepare local customer handover bundles; no delivery, deployment "
        "or customer acceptance.\nOwner: "
        + case["owner"]
        + ".\nCase inputs: "
        + canonical_json(case_values(case))
    )


class AskControl:
    def deliberate(self, request):
        text = request.question_user_message
        if "answer" not in {str(t) for t in request.allowed_tools}:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("Local handover procedure",)),)
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="Review the bounded local method before execution.", factual=False
                        ),
                    ),
                    coverage_statement="Explicit zero-call interpretation control.",
                    message_interpretation=MessageInterpretation(
                        work_outcome="A locally checked customer handover bundle",
                        work_kind="execute",
                        work_passage=text,
                        work_values=json.loads(text.split("Case inputs: ", 1)[1]),
                    ),
                ),
            )
        )


class AuthorControl:
    def __init__(self):
        self.requests = []

    def select(self, request):
        found = [
            c
            for c in request.candidates
            if c.name == "Prepare customer implementation handover bundles"
        ]
        if not found:
            return WorkflowSelection(status="no_applicable_method")
        chosen = found[0]
        return WorkflowSelection(
            status="applicable",
            selection=chosen.method,
            reasons=(
                WorkflowApplicabilityReason(
                    method=chosen.method,
                    reason="Explicit zero-call selection control",
                    source_refs=chosen.source_refs,
                ),
            ),
        )

    def propose(self, request):
        self.requests.append(request)
        draft = combined_control_draft(request)
        if request.current_draft is not None:
            draft = request.current_draft  # Case-only correction preserves the exact draft.
        values = request.values
        if request.employee_message and "Case inputs: " in request.employee_message:
            values = json.loads(request.employee_message.split("Case inputs: ", 1)[1])
        return WorkflowAuthoringProposal(
            kind="draft", draft=draft, explanation="Explicit G0 composition control", values=values
        )


class EarlyReviewControl(AuthorControl):
    """Replay the observed early review with current issued refs; G0 only."""

    def __init__(self):
        super().__init__()
        self.selections = []

    def select(self, request):
        self.selections.append(request)
        if len(self.selections) == 1 and not any(
            c.name == "Prepare customer implementation handover bundles" for c in request.candidates
        ):
            recorded = json.loads(
                Path(
                    "docs/reports/artifacts/unfamiliar-company-work-20261106/run04/live-01/"
                    "stage-1345120126628750/response.json"
                ).read_text()
            )
            candidates = [
                next(c for c in request.candidates if c.name == name)
                for name in (
                    document_ability().definition.name,
                    repository_ability().definition.name,
                )
            ]
            return WorkflowSelection(
                status=recorded["status"],
                reasons=tuple(
                    WorkflowApplicabilityReason(
                        method=candidate.method,
                        reason=reason["reason"],
                        source_refs=candidate.source_refs,
                    )
                    for reason, candidate in zip(recorded["reasons"], candidates, strict=True)
                ),
            )
        return super().select(request)


class Api:
    def __init__(self, scenario):
        self.scenario = scenario
        self.app, _, self.headers = browser(
            scenario.runtime,
            GoalHostPolicy(
                principal=scenario.principal,
                actor_object_id=scenario.seed.actor.object_id,
                capability_provider_object_id=scenario.seed.company.object_id,
                company_name="Controlled implementation company",
            ),
        )
        self.loop = asyncio.new_event_loop()

    def call(self, method, path, body=None):
        if method != "GET":
            self.scenario.host.source_guard()
        sent = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(body or {}).encode()}

        async def send(item):
            sent.append(item)

        self.loop.run_until_complete(
            self.app(
                {
                    "type": "http",
                    "method": method,
                    "path": path,
                    "query_string": b"",
                    "headers": list(self.headers),
                },
                receive,
                send,
            )
        )
        status = sent[0]["status"]
        raw = b"".join(item.get("body", b"") for item in sent[1:])
        events = [line[6:] for line in raw.splitlines() if line.startswith(b"data: ")]
        if events:
            raw = events[-1]
        data = json.loads(raw)
        assert status in {200, 202}, (status, data)
        return data

    def close(self):
        self.loop.run_until_complete(self.loop.shutdown_asyncgens())
        self.loop.run_until_complete(self.loop.shutdown_default_executor())
        self.loop.close()

    def ask(self, case, *, reuse=False):
        text = message(case, reuse=reuse)
        answer = self.call(
            "POST",
            "/ask",
            {
                "request_id": "unfamiliar-case-" + case["case"],
                "question": text,
                "message_text": text,
            },
        )
        if answer.get("status") != "completed":
            answer = self.call("GET", "/ask/" + answer["conversation_id"] + "/events")
        assert answer["status"] == "completed", answer
        return answer["message_receipt"]["workflow"]

    def command(self, frame, operation, **payload):
        return self.call(
            "POST",
            "/workflows/authoring/" + quote(frame["authoring_id"], safe="") + "/commands",
            {
                "command_id": operation + ":" + str(frame["revision"]),
                "expected_revision": frame["revision"],
                "target_digest": frame["review_digest"],
                "operation": operation,
                "payload": payload,
            },
        )["workflow"]

    def advance(self, frame):
        """Deliver native compiler feedback within the original session repair ceiling."""
        for _ in range(self.scenario.service.policy.max_repairs + 1):
            frame = self.command(frame, "advance")
            if frame["phase"] != "blocked" or not frame["feedback"]:
                break
            saved = self.scenario.service.store.read(self.scenario.principal, frame["authoring_id"])
            if saved.repairs_reserved >= self.scenario.service.policy.max_repairs:
                break
        return frame


def run_work(scenario, frame, out=None):
    work_id = frame["trial_work_id"]
    from fyralis.execution.contracts import WorkDecision
    from tests.support.unfamiliar_work_control import CompiledWorkControl

    if isinstance(scenario.host.work.runner.model, CompiledWorkControl):
        saved = scenario.host.work.read_saved(scenario.principal, work_id)
        decision = scenario.host.work.runner.model.next(
            scenario.host.work.runner.context(scenario.principal, saved)
        )
        WorkDecision.model_validate_json(decision.model_dump_json())
    for _ in range(70):
        work = scenario.host.work.tick(scenario.principal, work_id)
        if work.status in {"completed", "failed", "needs_attention", "waiting", "cancelled"}:
            break
    if work.status != "completed":
        if out:
            (out / "failed-work.json").write_text(work.model_dump_json(indent=2))
        raise AssertionError(
            {
                "status": work.status,
                "model_calls": work.model_calls,
                "tool_calls": work.tool_calls,
                "messages": work.messages[-3:],
            }
        )
    return work


def qualify(scenario, reviewed, completed):
    draft = WorkflowDraft.model_validate_json(canonical_json(reviewed["draft"]))
    labels = {
        "kind": "workflow_qualification",
        "method_digest": workflow_method_digest(draft),
        "cases": [
            {"work_id": work.request.command_id, "expected_artifacts": proof["expected_artifacts"]}
            for work, proof in completed
        ],
    }
    label = commit_evidence(
        scenario.runtime.evidence,
        scenario.principal.tenant_id,
        source="unfamiliar-independent-labels",
        item="method-labels",
        content=canonical_json(labels),
        compartments=frozenset({"independent-oracle"}),
    )
    grader = scenario.principal.model_copy(
        update={"compartments": frozenset({"independent-oracle"})}
    )
    assert (
        scenario.runtime.evidence.get(
            scenario.principal.tenant_id, label.evidence_id, scenario.principal
        )
        is None
    )

    class PrivateLabelsReader(WorkflowQualificationReader):
        def _labels(self, principal, source):
            return super()._labels(grader, source)

        def __call__(self, principal, frame):
            result = super().__call__(principal, frame)
            # Publish the check result, not its private expected answers. The coordinator
            # must be able to authorize this receipt without gaining oracle disclosure.
            attestation = commit_evidence(
                scenario.runtime.evidence,
                principal.tenant_id,
                source="unfamiliar-independent-check-receipts",
                item=result["label_digest"],
                content=canonical_json(
                    {
                        k: result[k]
                        for k in (
                            "valid",
                            "case_ids",
                            "method_digest",
                            "label_digest",
                        )
                    }
                ),
            )
            public = [
                r
                for r in result["source_refs"]
                if scenario.runtime.evidence.get(principal.tenant_id, EvidenceId(r), principal)
                is not None
            ]
            return {**result, "source_refs": [str(attestation.evidence_id), *public]}

    scenario.service.qualify = PrivateLabelsReader(
        scenario.host,
        (
            WorkflowQualificationSource(
                evidence_id=EvidenceId(str(label.evidence_id)),
                payload_digest=label.stable_payload_digest,
            ),
        ),
    )
    return labels


def primary_and_qualification(scenario, out, *, authority_check=None):
    out.mkdir(parents=True, exist_ok=True)
    api = Api(scenario)
    try:
        a = scenario.cases["A"]
        upload(scenario, a, old=True)
        initial = {
            **a,
            "owner": "Nia",
            "owner_line": "Confirmed owner: Nia.",
            "source_file": "A-old.txt",
            "source_text": "Earlier incomplete guidance. Owner still unconfirmed.",
        }
        frame = api.ask(initial)
        frame = api.advance(frame)
        assert frame["phase"] in {"review", "needs_input"}, frame
        held = frame
        assessment = scenario.service.store.read(
            scenario.principal, frame["authoring_id"]
        ).stage_result_json
        upload(scenario, a)
        operation = "answer" if frame["phase"] == "needs_input" else "revise_case"
        frame = api.command(
            frame,
            operation,
            message=(
                "For this case correct the source and owner. "
                + ("Preserve the reusable method unchanged. " if frame["draft"] else "")
            )
            + message(a),
        )
        frame = api.advance(frame)
        assert frame["phase"] == "review", frame
        (out / "source-owner-correction.json").write_text(
            json.dumps(
                {"operation": operation, "held": held, "assessment": assessment, "review": frame},
                indent=2,
            )
        )
        frame = api.command(frame, "approve_trial", values=frame["values"])
        work_a = run_work(scenario, frame, out)
        proof_a = check(scenario, work_a, a, out / "outputs")
        assert len([r for r in work_a.results if r.status == "rejected"]) == 1
        (out / "A-work.json").write_text(work_a.model_dump_json(indent=2))
        (out / "A-oracle.json").write_text(json.dumps(proof_a, indent=2))
        if authority_check is not None:
            authority_check(scenario, work_a)
        frame = scenario.service.read(scenario.principal, frame["authoring_id"])
        before = workflow_method_digest(
            WorkflowDraft.model_validate_json(canonical_json(frame["draft"]))
        )
        b = scenario.cases["B"]
        upload(scenario, b)
        frame = api.command(
            frame,
            "revise_case",
            message=(
                "New independent case. Keep every reusable method field exactly unchanged; "
                "update only case values. "
            )
            + message(b),
        )
        frame = api.advance(frame)
        assert frame["phase"] == "review", frame
        assert (
            workflow_method_digest(
                WorkflowDraft.model_validate_json(canonical_json(frame["draft"]))
            )
            == before
        )
        frame = api.command(frame, "approve_trial", values=frame["values"])
        work_b = run_work(scenario, frame, out)
        proof_b = check(scenario, work_b, b, out / "outputs")
        (out / "B-work.json").write_text(work_b.model_dump_json(indent=2))
        (out / "B-oracle.json").write_text(json.dumps(proof_b, indent=2))
        frame = scenario.service.read(scenario.principal, frame["authoring_id"])
        qualify(scenario, frame, ((work_a, proof_a), (work_b, proof_b)))
        frame = api.command(
            frame,
            "save_method",
            scope=frame["draft"]["limits"]["scope"],
            trial_work_id=frame["trial_work_id"],
        )
        assert frame["phase"] == "reusable", frame
        (out / "activated.json").write_text(json.dumps(frame, indent=2))
        return frame

    finally:
        api.close()


def reuse(scenario, out):
    api = Api(scenario)
    try:
        c = scenario.cases["C"]
        upload(scenario, c)
        frame = api.ask(c, reuse=True)
        frame = api.advance(frame)
        assert frame["method"] is not None and frame["draft"] is None, frame
        work = run_work(scenario, frame, out)
        proof = check(scenario, work, c, out / "outputs")
        (out / "C-work.json").write_text(work.model_dump_json(indent=2))
        (out / "C-oracle.json").write_text(json.dumps(proof, indent=2))
        return work
    finally:
        api.close()
