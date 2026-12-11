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
from fyralis.providers.codex_transport import CodexCliTimeout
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


def begin(
    service,
    principal,
    identity,
    *,
    instruction="Prepare a local source packet with fixed syntax and whitespace checks.",
):
    return service.begin(
        principal,
        PreparationCommand(
            command_id=identity,
            instruction=instruction,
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


def test_denied_transport_proof_preserves_review_retry(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    from fyralis.providers.codex_transport import CodexCliConfig
    from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
    from fyralis.providers.qualified_transport import QualifiedPursuitTransport
    from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel

    _, _, principal, _, _, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    started = begin(service, principal, "denied-proof-retry")
    workflow_id = started["authoring_id"]

    def reject():
        raise PermissionError("The saved model qualification proof is stale")

    def reject_contact(*_args, **_kwargs):
        pytest.fail("The denied request attempted a model contact")

    receipts = tmp_path / "model-receipts"
    transport = QualifiedPursuitTransport(
        model="synthetic",
        require_proof=reject,
        authorize_contact=reject_contact,
        receipts=receipts,
        auth_source=tmp_path / "must-not-read-auth",
    )
    cli_model = CodexWorkflowAuthoringModel(
        CodexCliConfig(executable="synthetic", model="synthetic"),
        runner=transport.runner("authoring_selection"),
    )
    scope = PursuitDispatch(
        "denied-proof",
        reject_contact,
        reject_contact,
        reject_contact,
        False,
        lambda: None,
    )
    first = command(started, "first-plan", "advance")
    with monkeypatch.context() as denial, pursuit_dispatch(scope):
        denial.setattr(model, "propose", cli_model.propose)
        blocked = service.command(principal, workflow_id, first)
        assert blocked["phase"] == "blocked"
        assert "qualification proof is stale" in blocked["message"]
        assert service.store.read(principal, workflow_id).stage_command_id is None
        assert service.command(principal, workflow_id, first) == blocked
        assert not receipts.exists()

    # Use the installed provider-free proposer after explicitly correcting the fixture setup.
    proposed = service.command(
        principal, workflow_id, command(blocked, "review-after-denial", "advance")
    )
    assert proposed["phase"] == "review"
    assert proposed["review_digest"]
    assert proposed["calls_reserved"] == blocked["calls_reserved"] + 1
    assert len(model.requests) == 1
    assert service.read(principal, workflow_id)["review_digest"] == proposed["review_digest"]


def test_unsettled_proposal_survives_edit_and_saved_read(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    _, _, principal, _, _, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    initial = begin(service, principal, "unsettled-teaching")
    aid = initial["authoring_id"]
    contacts = []

    def timeout(request):
        contacts.append(request)
        raise CodexCliTimeout("Transport closed before the outcome was known")

    monkeypatch.setattr(model, "propose", timeout)
    advance = command(initial, "contact-pending", "advance")
    blocked = service.command(principal, aid, advance)
    held_command = service.store.read(principal, aid).stage_command_id
    assert blocked["phase"] == "blocked"
    assert held_command is not None
    assert service.command(principal, aid, advance) == blocked
    edited = service.command(
        principal, aid, command(blocked, "edit", "revise_method", message="Keep the review.")
    )
    assert service.store.read(principal, aid).stage_command_id == held_command
    assert service.read(principal, aid) == edited
    with pytest.raises(AuthoringConflict, match="unsettled"):
        service.command(principal, aid, command(edited, "new-contact", "advance"))
    assert len(contacts) == 1


def test_recorded_proposal_recovers_after_worker_interrupt_without_an_extra_contact(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    _, _, principal, _, _, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    initial = begin(service, principal, "recover-recorded-proposal")
    aid = initial["authoring_id"]
    resume = service._resume_proposal

    def interrupt(*_):
        raise RuntimeError("The worker ended before compiling the saved proposal")

    with monkeypatch.context() as fault:
        fault.setattr(service, "_resume_proposal", interrupt)
        with pytest.raises(RuntimeError, match="worker ended"):
            service.command(principal, aid, command(initial, "contact", "advance"))
    journal = service.store.read(principal, aid)
    assert journal.stage_command_id is not None and journal.stage_result_json is not None
    assert service._resume_proposal == resume
    reopened = service.read(principal, aid)
    reviewed = service.command(principal, aid, command(reopened, "resume", "advance"))
    assert reviewed["phase"] == "review"
    assert reviewed["calls_reserved"] == journal.calls_reserved
    assert len(model.requests) == 1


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


@pytest.mark.parametrize("legacy_feedback", [False, True], ids=["current", "legacy"])
def test_settled_unsupported_proposal_replaces_stale_feedback_then_corrects_same_request(
    connection_factory, tmp_path, tenant, instant, legacy_feedback
):
    _runtime, _host, p, seed, policy, service, author = installed_authoring(
        connection_factory, tmp_path, tenant, instant, max_repairs=1
    )
    original = author.propose
    contacts = []

    def propose(request):
        contacts.append(request)
        if len(contacts) == 1:
            raise ValueError("Correct the workflow proposal: old selector failure")
        if len(contacts) == 2:
            return WorkflowAuthoringProposal(
                kind="unsupported", explanation="This case needs an installed converter."
            )
        return original(request)

    author.propose = propose
    native_save = service._save
    if legacy_feedback:

        def legacy_save(principal, previous, identity, digest, **updates):
            import json

            if json.loads(updates.get("stage_result_json") or "{}").get("kind") == "unsupported":
                updates["feedback"] = previous.feedback
            return native_save(principal, previous, identity, digest, **updates)

        service._save = legacy_save
    frame = begin(service, p, "fresh-feedback")
    frame = service.command(p, frame["authoring_id"], command(frame, "first", "advance"))
    assert frame["phase"] == "blocked" and frame["feedback"]
    frame = service.command(p, frame["authoring_id"], command(frame, "second", "advance"))
    assert (
        frame["phase"] == "blocked"
        and frame["message"] == "This case needs an installed converter."
    )
    assert bool(frame["feedback"]) == legacy_feedback
    service._save = native_save
    reopened_runtime, reopened_host, _, _, _, _ = installed_company(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        abilities=(default_seed_abilities()[1],),
        reopen=seed,
    )
    reopened = WorkflowAuthoringService(
        reopened_host, reopened_runtime, policy=policy, model=author
    )
    saved = reopened.read(p, frame["authoring_id"])
    assert saved["message"] == frame["message"] and saved["feedback"] == frame["feedback"]
    reserved = reopened.store.read(p, frame["authoring_id"])
    frame = reopened.command(p, frame["authoring_id"], command(saved, "corrected", "advance"))
    assert frame["phase"] == "review" and not frame["feedback"] and len(contacts) == 3
    assert frame["authoring_id"] == saved["authoring_id"]
    completed = reopened.store.read(p, frame["authoring_id"])
    assert completed.calls_reserved == reserved.calls_reserved + 1
    assert completed.repairs_reserved == reserved.repairs_reserved == 1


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


@pytest.mark.parametrize("unknown_proposal", [False, True])
def test_draft_review_binds_declared_inputs_and_corrects_unknown_proposal(
    connection_factory, tmp_path, tenant, instant, unknown_proposal, monkeypatch
):
    _, host, p, _, _, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    propose = model.propose
    source = host.references.candidates(p)[0]
    stale = source.model_copy(
        update={
            "reference": source.reference.model_copy(
                update={
                    "key": "stale-workspace",
                    "native_kind": "stale-workspace",
                    "source_version": "old",
                }
            )
        }
    )
    monkeypatch.setattr(host.references, "candidates", lambda _: (stale, source))

    def supplied(request):
        proposal = propose(request)
        if unknown_proposal and len(model.requests) == 1:
            return proposal.model_copy(update={"values": {"unknown_proposed_input": "wrong"}})
        return proposal

    model.propose = supplied
    try:
        started = service.begin(
            p,
            PreparationCommand(
                command_id="declared-input-review",
                instruction=(
                    "Prepare a local source packet with fixed syntax and whitespace checks."
                ),
                outcome="A locally checked source packet",
                context=AskPreparationContext(question_run_id="declared-input-review"),
                values={
                    "branch": "fyralis/input-review",
                    "output": "input-review.json",
                    "heading": "Approved instructions",
                },
            ),
        )
        aid = started["authoring_id"]
        original = service.store.read(p, aid).command
        reviewed = service.command(p, aid, command(started, "input-proposal", "advance"))
        if unknown_proposal:
            assert reviewed["phase"] == "blocked"
            assert "declared input names" in reviewed["feedback"][0]["message"]
            assert counters(connection_factory)["work"] == 0
            with pytest.raises(AuthoringConflict):
                service.command(p, aid, command(reviewed, "bad-input-approval", "approve_trial"))
            reviewed = service.command(
                p, aid, command(reviewed, "correct-input-proposal", "advance")
            )
            assert any("declared input names" in f for f in model.requests[-1].compiler_feedback)
        assert reviewed["phase"] == "review", reviewed
        assert [
            (ref.reference_kind, ref.connection_id, ref.native_id)
            for ref in model.requests[0].resource_references
        ] == [("workspace", host.connection_id, "company-files")]
        completed, _, work = finish_trial(service, host, p, reviewed, model)
        assert work.status == "completed" and completed["phase"] == "save_review"
        assert set(reviewed["values"]) == {"branch", "output"}
        assert "heading" in started["values"] and "heading" in model.requests[0].values
        saved = service.store.read(p, aid).command
        assert saved.model_dump(exclude={"values"}) == original.model_dump(exclude={"values"})
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)


def test_native_teaching_feedback_correction_trial_replay_and_fresh_saved_read(
    connection_factory, tmp_path, tenant, instant
):
    runtime, host, p, seed, policy, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant, mistaken_first=True
    )
    try:
        instruction = "Complete the most important work for me."
        started = begin(service, p, "native-correction", instruction=instruction)
        aid = started["authoring_id"]
        assert started["phase"] == "drafting" and not model.requests
        saved = counters(connection_factory)
        assert service.read(p, aid) == started
        assert counters(connection_factory) == saved and not model.requests
        bad = service.command(p, aid, command(started, "first-proposal", "advance"))
        assert model.selections[0].requested_outcome == "A locally checked source packet"
        assert model.requests[0].instruction == instruction
        assert model.requests[0].requested_outcome == "A locally checked source packet"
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
        assert model.requests[-1].requested_outcome == model.requests[0].requested_outcome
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


@pytest.mark.parametrize("mode", ["fresh", "legacy-approved", "unissued-input"])
def test_removed_case_slot_recovers_reviewed_trial_without_another_planning_contact(
    connection_factory, tmp_path, tenant, instant, monkeypatch, mode
):
    _runtime, _host, p, seed, policy, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    original = model.propose

    def propose(request):
        result = original(request)
        if len(model.requests) != 1:
            return (
                result.model_copy(update={"values": {**result.values, "unissued": "typo"}})
                if mode == "unissued-input"
                else result
            )
        raw = result.draft.model_dump(mode="json")
        raw["digest"] = ""
        raw["preparation"]["slots"].append(
            {"key": "retired_path", "type": "string", "max_length": 200}
        )
        return result.model_copy(
            update={
                "draft": WorkflowDraft.model_validate_json(canonical_json(raw)),
                "values": {**result.values, "retired_path": "unused-export.json"},
            }
        )

    model.propose = propose
    try:
        frame = begin(service, p, "remove-export-step")
        frame = service.command(p, frame["authoring_id"], command(frame, "first", "advance"))
        assert frame["phase"] == "review" and frame["values"]["retired_path"]
        previous = frame
        frame = service.command(
            p,
            frame["authoring_id"],
            command(
                frame,
                "remove-export",
                "revise_case",
                message="Remove the optional export path; preserve the checked source packet.",
            ),
        )
        if mode in {"legacy-approved", "unissued-input"}:
            # Recreate a review issued before typed review admission. The old writer
            # could retain a removed input or persist an explicitly proposed typo.
            # The durable command, proposal journal, review digest and approval are real.
            def historical_bind(previous_command, inputs, proposal):
                values = proposal.values
                if mode == "legacy-approved":
                    values = {**previous_command.values, **values}
                return PreparationCommand.model_validate(
                    {
                        **previous_command.model_dump(),
                        "values": values,
                    }
                )

            with monkeypatch.context() as patch:
                patch.setattr("fyralis.app.workflow_authoring.bind_values", historical_bind)
                frame = service.command(
                    p, frame["authoring_id"], command(frame, "revised", "advance")
                )
        else:
            frame = service.command(p, frame["authoring_id"], command(frame, "revised", "advance"))
        if mode == "legacy-approved":
            assert frame["values"]["retired_path"] == "unused-export.json"
        else:
            assert "retired_path" not in frame["values"]
        assert frame["phase"] == "review" and not frame["feedback"]
        assert "retired_path" not in {s["key"] for s in frame["draft"]["preparation"]["slots"]}
        assert (
            service.store.read(
                p, frame["authoring_id"], revision=previous["revision"]
            ).command.values["retired_path"]
            == "unused-export.json"
        )
        calls = len(model.requests)
        approval = command(
            frame, "approve:" + str(frame["revision"]), "approve_trial", values=frame["values"]
        )
        if mode == "unissued-input":
            assert frame["values"]["unissued"] == "typo"
            with pytest.raises(ValueError, match="named inputs"):
                service.command(p, frame["authoring_id"], approval)
            assert len(model.requests) == calls == 2 and counters(connection_factory)["work"] == 0
            return
        if mode == "legacy-approved":
            with monkeypatch.context() as patch:
                patch.setattr(
                    service, "_trial_values", lambda current: current.command.values, raising=False
                )
                with pytest.raises(ValueError, match="named inputs"):
                    service.command(p, frame["authoring_id"], approval)
            assert counters(connection_factory)["work"] == 0
        reopened_runtime, reopened_host, _, _, _, _ = installed_company(
            connection_factory,
            tmp_path,
            tenant,
            instant,
            abilities=(default_seed_abilities()[1],),
            reopen=seed,
        )
        cold = WorkflowAuthoringService(reopened_host, reopened_runtime, policy=policy, model=model)
        completed, approval, work = finish_trial(cold, reopened_host, p, frame, model)
        assert len(model.requests) == calls == 2
        assert work.status == "completed" and work.tool_calls == 4
        assert cold.store.read(p, frame["authoring_id"]).command.values == frame["values"]
        before = counters(connection_factory)
        assert cold.command(p, frame["authoring_id"], approval) == completed
        assert counters(connection_factory) == before and len(model.requests) == calls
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


def test_independent_trial_exposes_only_its_own_case_approval(
    connection_factory, tmp_path, tenant, instant
):
    import json

    _, host, p, _, _, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    try:
        started = begin(service, p, "qualification-case-custody")
        aid = started["authoring_id"]
        reviewed = service.command(p, aid, command(started, "proposal", "advance"))
        first, _, original = finish_trial(service, host, p, reviewed, model)
        qualification = command(
            first,
            "independent-case",
            "qualify_case",
            values={"branch": "fyralis/qualification-fresh", "output": "separate-packet.json"},
            expected_artifacts=[
                {
                    "resource_id": "company-files",
                    "artifact_id": "separate-packet.json",
                    "format": "json",
                    "expected_json": '{"held_out":"compared separately"}',
                }
            ],
        )
        qualified = service.command(p, aid, qualification)
        active = qualified["qualification_work"]
        assert active is not None, qualified
        fresh = host.work.read_saved(p, active["request"]["command_id"])
        assert fresh.request.command_id != original.request.command_id
        bodies = [json.loads(value.content_json) for value in fresh.inputs]
        approvals = [
            b
            for b in bodies
            if isinstance(b, dict)
            and b.get("kind")
            in {
                "workflow_trial_approval",
                "workflow_independent_trial_approval",
            }
        ]
        assert [a["approved_values"]["output"] for a in approvals] == ["separate-packet.json"]
        assert "compared separately" not in fresh.model_dump_json()
        assert service.command(p, aid, qualification) == qualified
        assert host.work.read_saved(p, original.request.command_id) == original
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


def test_one_off_long_case_completes_and_future_save_keeps_work_with_actionable_correction(
    connection_factory, tmp_path, tenant, instant
):
    _runtime, host, p, _seed, _policy, service, _model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )

    class CaseProposal(AuthoredNativeProposal):
        def propose(self, request):
            value = super().propose(request)
            if request.employee_message and "shorten future" in request.employee_message:
                return value
            raw = value.draft.model_dump(mode="json")
            raw["outcome"]["description"] = (
                "Prepare the checked local packet. " + "Detailed current-case context. " * 75
            )
            raw["digest"] = ""
            changed = WorkflowDraft.model_validate_json(canonical_json(raw))
            self.drafts[-1] = changed
            return value.model_copy(update={"draft": changed})

    model = CaseProposal()
    service.model = model
    service.qualify = lambda *args: (_ for _ in ()).throw(
        AssertionError("Future qualification must not run")
    )

    def published():
        with connection_factory() as conn:
            return (
                conn.execute("SELECT count(*) FROM semantic_runs.capability_versions").fetchone()[
                    0
                ],
                conn.execute("SELECT count(*) FROM tool_execution.capability_bindings").fetchone()[
                    0
                ],
            )

    before = published()
    try:
        start = begin(service, p, "one-off-long-case")
        proposed = service.command(
            p, start["authoring_id"], command(start, "case-proposal", "advance")
        )
        assert proposed["phase"] == "review" and not proposed["feedback"]
        assert len(proposed["draft"]["outcome"]["description"]) > 2000
        finished, _approval, work = finish_trial(service, host, p, proposed, model)
        assert finished["trial_work"]["status"] == "completed" and finished["method"] is None
        assert (
            published() == before
            and not service.store.read(p, start["authoring_id"]).qualification_json
        )
        saved = service.command(
            p,
            start["authoring_id"],
            command(
                finished, "future-save", "save_method", scope=finished["draft"]["limits"]["scope"]
            ),
        )
        assert saved["phase"] == "save_review" and any(
            f["code"] == "canonical_text_bound" for f in saved["feedback"]
        )
        assert host.work.read_saved(p, work.request.command_id) == work and published() == before
        calls = len(model.requests)
        assert (
            service.command(
                p,
                start["authoring_id"],
                command(
                    finished,
                    "future-save",
                    "save_method",
                    scope=finished["draft"]["limits"]["scope"],
                ),
            )
            == saved
        )
        assert len(model.requests) == calls
        corrected = service.command(
            p,
            start["authoring_id"],
            command(
                saved,
                "future-correction",
                "revise_method",
                message="shorten future descriptions; preserve all original checks and actions.",
            ),
        )
        reviewed = service.command(
            p, start["authoring_id"], command(corrected, "future-review", "advance")
        )
        assert reviewed["phase"] == "review" and not reviewed["feedback"]
        assert published() == before and host.work.read_saved(p, work.request.command_id) == work
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)
