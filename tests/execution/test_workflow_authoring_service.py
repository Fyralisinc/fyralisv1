"""Durable native teaching with authored proposals and real local execution, no contacts.

These checks qualify coordinator/journal mechanics. The proposer and Work decisions
are deliberately authored and do not establish live model teaching quality.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from fyralis.app.workflow_authoring import (
    WorkflowAuthoringPolicy,
    WorkflowAuthoringService,
    WorkflowCommand,
    WorkflowOperator,
)
from fyralis.app.workflow_authoring_store import AuthoringConflict
from fyralis.execution import WorkFrame
from fyralis.execution.preparation_contracts import AskPreparationContext, PreparationCommand
from fyralis.execution.workflow_authoring import WorkflowDraft, WorkflowSelection
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.tools import ToolRef, canonical_json
from tests.execution.test_modular_company_preparation import installed_company
from tests.execution.test_workflow_authoring_native import (
    ProposalWorkModel,
    native_gate_company,
    repository_draft,
    repository_profiles,
)
from tests.support.modular_company_workflows import default_seed_abilities


class AuthoredNativeProposal:
    """A generic supplied proposal is reissued using only host-disclosed identities."""

    def __init__(self, *, mistaken_first=False):
        self.mistaken_first = mistaken_first
        self.requests = []
        self.drafts = []
        self.selections = []

    def select(self, request):
        self.selections.append(request)
        assert len(request.candidates) == 1
        assert request.candidates[0].name == "Prepare onboarding handoff"
        return WorkflowSelection(status="no_applicable_method")

    def propose(self, request):
        self.requests.append(request)
        raw = repository_draft(request.provider_object_id).model_dump(mode="json")
        raw.update(draft_id=request.draft_id, digest="")
        raw["base_method"] = (
            request.current_draft.base_method.model_dump(mode="json")
            if request.current_draft and request.current_draft.base_method
            else None
        )
        raw["context"]["sources"] = [
            {
                "reference": example.reference,
                "kind": "instruction",
                "revision": example.revision,
            }
            for example in request.examples
        ]
        if self.mistaken_first and len(self.requests) == 1:
            raw["preparation"]["handoffs"][0]["output_pointer"] = "/unknown_checkout"
        proposal = WorkflowDraft.model_validate_json(canonical_json(raw))
        self.drafts.append(proposal)
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=proposal,
            explanation="Authored generic proposal for local native coordinator qualification.",
            values={"output": request.values["output"] + f".case-{len(self.requests)}.json"}
            if len(self.requests) > 1
            else {},
        )


def installed_authoring(
    connect, directory, tenant, instant, *, mistaken_first=False, max_repairs=2
):
    runtime, host, principal, _, seed, _ = native_gate_company(connect, directory, tenant, instant)
    model = AuthoredNativeProposal(mistaken_first=mistaken_first)
    policy = WorkflowAuthoringPolicy(
        policy_id="native-test-authoring",
        version=1,
        provider_object_id=str(seed.company.object_id),
        operators=(
            WorkflowOperator(
                principal_id=str(principal.principal_id),
                actor_object_id=str(seed.actor.object_id),
                rights=("author", "use", "promote"),
            ),
        ),
        tools=tuple(tool.tool for tool in host.dispatcher.discover(principal)),
        resource_ids=frozenset({"company-files"}),
        profiles=repository_profiles(),
        max_model_calls=4,
        max_repairs=max_repairs,
        expires_at=instant + timedelta(hours=1),
    )
    service = WorkflowAuthoringService(host, runtime, policy=policy, model=model)
    return runtime, host, principal, seed, policy, service, model


def begin(service, principal, identity):
    return service.begin(
        principal,
        PreparationCommand(
            command_id=identity,
            instruction="Prepare a local source packet with fixed syntax and whitespace checks.",
            outcome="A locally checked source packet",
            context=AskPreparationContext(question_run_id=identity),
            values={"branch": "fyralis/" + identity, "output": identity + ".json"},
        ),
    )


def command(frame, identity, operation, **payload):
    return WorkflowCommand(
        command_id=identity,
        expected_revision=frame["revision"],
        operation=operation,
        target_digest=frame.get("review_digest"),
        payload=payload,
    )


def counters(connect):
    with connect() as connection:
        return {
            table: connection.execute(f"SELECT count(*) FROM tool_execution.{table}").fetchone()[0]
            for table in (
                "workflow_authoring_events",
                "work",
                "work_events",
                "work_commands",
                "work_admissions",
                "actions",
                "action_events",
            )
        }


def finish_trial(service, host, principal, frame, model):
    draft = WorkflowDraft.model_validate_json(canonical_json(frame["draft"]))
    host.work.runner.model = ProposalWorkModel(draft)
    approval = command(
        frame, "approve:" + str(frame["revision"]), "approve_trial", values=frame["values"]
    )
    accepted = service.command(principal, frame["authoring_id"], approval)
    assert accepted["phase"] == "trial"
    assert accepted["trial_work"]["request"].get("capability_id") is None
    for _ in range(8):
        work = host.work.tick(principal, accepted["trial_work_id"])
        if work.status in {"completed", "failed", "waiting", "needs_attention", "cancelled"}:
            break
    assert work.status == "completed", work.model_dump_json()
    assert work.tool_calls == 4 and len(work.plan_history) == 1
    assert (
        len(model.requests) + len(model.selections)
        == service.store.read(principal, frame["authoring_id"]).calls_reserved
    )
    confirmed = service.read(principal, frame["authoring_id"])
    assert confirmed["phase"] == "save_review"
    return confirmed, approval, work


def preserve_and_retire_checkouts(connect, directory, principal):
    """Keep compact receipts; remove only these completed-test owned Git checkouts."""
    from fyralis.connectors import RepositoryState, retire_repository_checkout

    with connect() as connection:
        rows = connection.execute("SELECT frame_json FROM tool_execution.work").fetchall()
    frames = [WorkFrame.model_validate_json(row[0]) for row in rows]
    (directory / "workflow-service-proof.json").write_text(
        canonical_json(
            {
                "meaning": (
                    "Authored native coordinator mechanics; no physical model/company contacts"
                ),
                "frames": [frame.model_dump(mode="json") for frame in frames],
                "physical_model_contacts": 0,
            }
        )
    )
    receipts = {}
    for frame in frames:
        for result in frame.results:
            if result.tool.tool_id == "repository.checkout" and result.status == "completed":
                receipt = RepositoryState.model_validate_json(result.data_json)
                receipts[receipt.checkout_id] = receipt
    for receipt in receipts.values():
        path = directory / "checkouts" / receipt.checkout_id
        if path.exists():
            retire_repository_checkout(directory / "checkouts", receipt, principal)
            assert not path.exists()


def test_native_teaching_feedback_correction_trial_replay_and_fresh_saved_read(
    connection_factory, tmp_path, tenant, instant
):
    runtime, host, p, seed, policy, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant, mistaken_first=True
    )
    try:
        started = begin(service, p, "native-correction")
        aid = started["authoring_id"]
        assert started["phase"] == "drafting" and not model.requests
        saved = counters(connection_factory)
        assert service.read(p, aid) == started
        assert counters(connection_factory) == saved and not model.requests
        bad = service.command(p, aid, command(started, "first-proposal", "advance"))
        assert bad["phase"] == "blocked"
        assert any(item["code"] == "invalid_pointer" for item in bad["feedback"])
        assert counters(connection_factory)["work"] == 0
        current = service.command(
            p,
            aid,
            command(
                bad,
                "employee-correction",
                "revise_method",
                message="Use the declared checkout_id output; keep both native checks.",
            ),
        )
        current = service.command(p, aid, command(current, "corrected-proposal", "advance"))
        assert current["phase"] == "review" and not current["feedback"]
        assert current["review_digest"] != bad["review_digest"]
        with pytest.raises(AuthoringConflict, match="changed"):
            service.command(
                p, aid, command(bad, "stale-approval", "approve_trial", values=bad["values"])
            )
        assert counters(connection_factory)["work"] == 0
        completed, approval, work = finish_trial(service, host, p, current, model)
        before = counters(connection_factory)
        calls = len(model.requests)
        assert service.command(p, aid, approval) == completed
        assert service.read(p, aid) == completed
        assert counters(connection_factory) == before and len(model.requests) == calls
        with pytest.raises(AuthoringConflict, match="different saved instruction"):
            service.command(p, aid, approval.model_copy(update={"payload": {"values": {}}}))
        reopened_runtime, reopened_host, reopened_p, _, _, _ = installed_company(
            connection_factory,
            tmp_path,
            tenant,
            instant,
            abilities=(default_seed_abilities()[1],),
            reopen=seed,
        )
        reopened_model = AuthoredNativeProposal()
        reopened = WorkflowAuthoringService(
            reopened_host, reopened_runtime, policy=policy, model=reopened_model
        )
        assert reopened.read(reopened_p, aid) == completed
        assert reopened_host.work.read_saved(reopened_p, work.request.command_id) == work
        assert not reopened_model.requests and counters(connection_factory) == before
        assert runtime is service.runtime
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)


def test_case_correction_keeps_old_trial_custody_and_new_review_admits_fresh_work(
    connection_factory, tmp_path, tenant, instant
):
    _, host, p, _, _, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    try:
        started = begin(service, p, "native-case-history")
        aid = started["authoring_id"]
        reviewed = service.command(p, aid, command(started, "proposal-one", "advance"))
        first, _, prior_work = finish_trial(service, host, p, reviewed, model)
        correction = command(
            first,
            "case-only-correction",
            "revise_case",
            message="For this case, keep the source packet in a separate named output.",
        )
        corrected = service.command(p, aid, correction)
        assert corrected["phase"] == "drafting" and corrected["trial_work_id"] is None
        count = counters(connection_factory)
        assert service.command(p, aid, correction) == corrected
        assert counters(connection_factory) == count
        assert host.work.read_saved(p, prior_work.request.command_id) == prior_work
        current = service.command(p, aid, command(corrected, "proposal-two", "advance"))
        # The authored proposal retains parameter slots and proposes a separate output,
        # never mutating an already admitted Work or replacing its historical file.
        with pytest.raises(AuthoringConflict, match="changed"):
            service.command(
                p,
                aid,
                command(reviewed, "late-old-approval", "approve_trial", values=reviewed["values"]),
            )
        assert counters(connection_factory)["work"] == 1
        request = model.requests[-1]
        assert request.employee_message == correction.payload["message"]
        assert service.store.read(p, aid).correction_scope == "case"
        assert current["draft"]["base_method"] is None
        second, _, fresh_work = finish_trial(service, host, p, current, model)
        assert second["phase"] == "save_review"
        assert fresh_work.request.command_id != prior_work.request.command_id
        assert current["values"]["output"] != first["values"]["output"]
        assert counters(connection_factory)["work"] == 2
        assert host.work.read_saved(p, prior_work.request.command_id) == prior_work
        assert (
            current["revision"] > first["revision"]
            and current["review_digest"] != first["review_digest"]
        )
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)


def test_trial_admission_after_tool_revocation_recovers_same_command_when_exact_grant_restored(
    connection_factory, tmp_path, tenant, instant
):
    _, host, p, _, _, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    try:
        started = begin(service, p, "native-grant-recovery")
        aid = started["authoring_id"]
        reviewed = service.command(p, aid, command(started, "proposal-grant", "advance"))
        verifier = ToolRef(tool_id="repository.check", version=1)
        original = host.authority.grant(p, verifier)
        revoked = original.model_copy(update={"revoked": True})
        host.authority.put_grant(p, revoked, expected=original)
        approval = command(
            reviewed, "approval-before-revocation", "approve_trial", values=reviewed["values"]
        )
        with pytest.raises((PermissionError, ValueError)):
            service.command(p, aid, approval)
        assert counters(connection_factory)["work"] == 0
        calls = len(model.requests)
        host.authority.put_grant(p, original, expected=revoked)
        recovered = service.command(p, aid, approval)
        assert recovered["phase"] == "trial" and recovered["trial_work_id"]
        host.work.runner.model = ProposalWorkModel(model.drafts[-1])
        for _ in range(8):
            work = host.work.tick(p, recovered["trial_work_id"])
            if work.status in {"completed", "failed", "waiting", "needs_attention"}:
                break
        assert work.status == "completed", work.model_dump_json()
        assert len(model.requests) == calls and counters(connection_factory)["work"] == 1
        before = counters(connection_factory)
        assert service.command(p, aid, approval)["trial_work_id"] == recovered["trial_work_id"]
        assert counters(connection_factory) == before
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)


def test_exhausted_compiler_repair_budget_preserves_rejected_receipt_without_another_contact(
    connection_factory, tmp_path, tenant, instant
):
    _, _, p, _, _, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant, mistaken_first=True, max_repairs=0
    )
    started = begin(service, p, "no-compiler-repair-allowance")
    bad = service.command(p, started["authoring_id"], command(started, "bad-plan", "advance"))
    assert bad["phase"] == "blocked" and bad["feedback"]
    before = counters(connection_factory)
    contacts = len(model.requests) + len(model.selections)
    with pytest.raises(ValueError, match="compiler-repair allowance is exhausted"):
        service.command(p, bad["authoring_id"], command(bad, "disallowed-repair", "advance"))
    assert service.read(p, bad["authoring_id"]) == bad
    assert len(model.requests) + len(model.selections) == contacts
    assert counters(connection_factory) == before and before["work"] == 0
