"""Native activation/recovery and scoped reuse across employees, with no contacts.

Proposals, selection decisions and qualification labels are explicit test controls.
Native State/Learning, source disclosure, bindings, grants, Work and local files are real.
"""

from __future__ import annotations

import ast
import base64
import json
import os
import subprocess
import sys
from datetime import timedelta

import pytest

from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.workflow_authoring import (
    WorkflowAuthoringPolicy,
    WorkflowAuthoringService,
    WorkflowOperator,
)
from fyralis.app.workflow_authoring_store import AuthoringConflict
from fyralis.execution.preparation_contracts import (
    AskPreparationContext,
    CapabilityBindingRef,
    PreparationCommand,
)
from fyralis.execution.workflow_authoring import (
    WorkflowApplicabilityReason,
    WorkflowDraft,
    WorkflowSelection,
)
from fyralis.foundation import EvidenceId, PrincipalId
from fyralis.objects import ObjectKind
from fyralis.product.artifacts import ArtifactUpload
from fyralis.semantic_loop import CapabilityReference
from fyralis.tools import canonical_json
from tests.execution.test_modular_company_preparation import installed_company
from tests.execution.test_workflow_authoring_native import (
    ProposalWorkModel,
    native_gate_company,
    repository_profiles,
)
from tests.execution.test_workflow_authoring_service import (
    AuthoredNativeProposal,
    begin,
    command,
    counters,
    finish_trial,
    installed_authoring,
    preserve_and_retire_checkouts,
)
from tests.retrieval.conftest import register_object
from tests.support.modular_company_workflows import default_seed_abilities


class AuthoredSharedSelection(AuthoredNativeProposal):
    def __init__(self):
        super().__init__()
        self.reuse_capability = None

    def select(self, request):
        self.selections.append(request)
        if self.reuse_capability is None:
            return WorkflowSelection(status="no_applicable_method")
        chosen = next(
            item
            for item in request.candidates
            if item.method.capability_id == self.reuse_capability
        )
        return WorkflowSelection(
            status="applicable",
            selection=chosen.method,
            reasons=(
                WorkflowApplicabilityReason(
                    method=chosen.method,
                    reason="Authored control chooses this exact current source-packet method.",
                    source_refs=chosen.source_refs,
                ),
            ),
        )


def configure_shared_readers(runtime, host, teacher, actors, provider_object_id):
    """The installed native disclosure boundary, never a shared action principal."""
    runtime.demonstrations.authorize = lambda p, owner: (
        GoalDeclarationGrant(actor_object_id=actors[str(p.principal_id)])
        if owner == provider_object_id and str(p.principal_id) in actors
        else None
    )
    host.execution.capability_reader = lambda p: teacher
    host.execution.disclose_capability = (
        runtime.capability_inquiries.authorize_capability_disclosure
    )


def run_case(host, principal, work_id):
    for _ in range(8):
        frame = host.work.tick(principal, work_id)
        if frame.status in {"completed", "failed", "waiting", "cancelled", "needs_attention"}:
            break
    assert frame.status == "completed", frame.model_dump_json()
    assert frame.tool_calls == 4 and len(frame.plan_history) == 1
    return frame


def preserve_and_retire_shared(connect, directory, principals):
    from fyralis.connectors import RepositoryState, retire_repository_checkout
    from fyralis.execution import WorkFrame

    with connect() as connection:
        rows = connection.execute(
            "SELECT principal_id,frame_json FROM tool_execution.work"
        ).fetchall()
    frames = [(identity, WorkFrame.model_validate_json(raw)) for identity, raw in rows]
    (directory / "workflow-reuse-proof.json").write_text(
        canonical_json(
            {
                "meaning": (
                    "Authored native promotion and cross-employee reuse; no physical model contacts"
                ),
                "frames": [
                    {"principal_id": identity, "frame": frame.model_dump(mode="json")}
                    for identity, frame in frames
                ],
                "physical_model_contacts": 0,
            }
        )
    )
    retired = set()
    for identity, frame in frames:
        for result in frame.results:
            if result.tool.tool_id != "repository.checkout" or result.status != "completed":
                continue
            receipt = RepositoryState.model_validate_json(result.data_json)
            if receipt.checkout_id not in retired:
                retire_repository_checkout(directory / "checkouts", receipt, principals[identity])
                retired.add(receipt.checkout_id)
                assert not (directory / "checkouts" / receipt.checkout_id).exists()


def test_native_promotion_recovers_then_use_only_employee_materializes_distinct_local_version(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    runtime, host, teacher, _, seed, upload = native_gate_company(
        connection_factory, tmp_path, tenant, instant
    )
    recipient = teacher.model_copy(update={"principal_id": PrincipalId("workflow-recipient")})
    second_actor = register_object(
        runtime.objects,
        tenant,
        "Second employee",
        "second-workflow-employee",
        kind=ObjectKind.PERSON,
    )
    actors = {
        str(teacher.principal_id): seed.actor.object_id,
        str(recipient.principal_id): second_actor.object_id,
    }
    configure_shared_readers(runtime, host, teacher, actors, seed.company.object_id)
    host.grant_local_tools(teacher, (recipient,), valid_until=instant + timedelta(days=1))
    labels = upload(
        "qualification-labels.json",
        canonical_json(
            {
                "meaning": (
                    "Authored qualification admission fixture, not model or production quality"
                ),
                "cases": [
                    {"id": "clean-source", "source": "answer = 42\n", "syntax_valid": True},
                    {"id": "invalid-source", "source": "def :\n", "syntax_valid": False},
                ],
            }
        ).encode(),
        "application/json",
    )
    policy = WorkflowAuthoringPolicy(
        policy_id="shared-native-authoring",
        version=1,
        provider_object_id=str(seed.company.object_id),
        operators=(
            WorkflowOperator(
                principal_id=str(teacher.principal_id),
                actor_object_id=str(seed.actor.object_id),
                rights=("author", "use", "promote"),
            ),
            WorkflowOperator(
                principal_id=str(recipient.principal_id),
                actor_object_id=str(second_actor.object_id),
                rights=("use",),
            ),
        ),
        tools=tuple(t.tool for t in host.dispatcher.discover(teacher)),
        resource_ids=frozenset({"company-files"}),
        profiles=repository_profiles(),
        max_model_calls=4,
        max_repairs=2,
        expires_at=instant + timedelta(hours=1),
    )
    qualifications = []

    def qualify(p, frame):
        assert p == teacher
        cases = json.loads(host.artifacts.read(p, labels))["cases"]
        for case in cases:
            try:
                ast.parse(case["source"])
                actual = True
            except SyntaxError:
                actual = False
            assert actual is case["syntax_valid"]
        qualifications.append(frame.draft.digest)
        return {
            "valid": True,
            "case_ids": [case["id"] for case in cases],
            "source_refs": [labels.evidence_id],
            "meaning": "Controlled authored native qualification fixture",
        }

    model = AuthoredSharedSelection()
    service = WorkflowAuthoringService(host, runtime, policy=policy, model=model, qualify=qualify)
    try:
        started = begin(service, teacher, "shared-teaching")
        aid = started["authoring_id"]
        reviewed = service.command(teacher, aid, command(started, "propose-shared", "advance"))
        completed, _, teacher_work = finish_trial(service, host, teacher, reviewed, model)
        before_contacts = len(model.requests) + len(model.selections)
        native_publish = host.execution.publish
        fail = {"binding": True}

        def fail_first_binding(p, binding):
            if (
                fail["binding"]
                and p == teacher
                and binding.capability.capability_id != seed.records[0].capability_id
            ):
                fail["binding"] = False
                raise RuntimeError("Controlled loss after meaning publication before binding")
            return native_publish(p, binding)

        monkeypatch.setattr(host.execution, "publish", fail_first_binding)
        save = command(
            completed,
            "save-shared",
            "save_method",
            scope=completed["draft"]["limits"]["scope"],
            trial_work_id=completed["trial_work_id"],
        )
        with pytest.raises(RuntimeError, match="Controlled loss"):
            service.command(teacher, aid, save)
        partial = service.store.read(teacher, aid)
        assert partial.phase == "promotion" and partial.published_capability_id
        assert partial.method is None and partial.qualification_json
        reference = CapabilityReference(
            capability_id=partial.published_capability_id,
            version=partial.published_capability_version,
        )
        with pytest.raises(PermissionError, match="unavailable"):
            host.execution.read(teacher, reference, 1)
        with connection_factory() as connection:
            versions_before = connection.execute(
                "SELECT count(*) FROM semantic_runs.capability_versions"
            ).fetchone()[0]
            batches_before = connection.execute(
                "SELECT count(*) FROM semantic_runs.learning_batches "
                "WHERE learning_scope LIKE 'workflow_authoring:%'"
            ).fetchone()[0]
        assert len(model.requests) + len(model.selections) == before_contacts
        monkeypatch.setattr(host.execution, "publish", native_publish)

        # Recompose the ordinary host and journal reader, with no retained publisher/model state.
        reopened_runtime, reopened_host, reopened_teacher, _, _, _ = installed_company(
            connection_factory,
            tmp_path,
            tenant,
            instant,
            abilities=(default_seed_abilities()[1],),
            reopen=seed,
        )
        configure_shared_readers(
            reopened_runtime, reopened_host, teacher, actors, seed.company.object_id
        )
        reopened_model = AuthoredSharedSelection()
        reopened = WorkflowAuthoringService(
            reopened_host, reopened_runtime, policy=policy, model=reopened_model, qualify=qualify
        )
        resumed = reopened.read(reopened_teacher, aid)
        assert resumed["phase"] == "promotion" and resumed["method"] is None
        reusable = reopened.command(
            reopened_teacher, aid, command(resumed, "recover-promotion", "advance")
        )
        assert reusable["phase"] == "reusable" and reusable["method"]["binding_version"] == 1
        assert qualifications == [reviewed["draft"]["digest"]]
        assert not reopened_model.requests and not reopened_model.selections
        with connection_factory() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM semantic_runs.capability_versions"
                ).fetchone()[0]
                == versions_before
            )
            assert (
                connection.execute(
                    "SELECT count(*) FROM semantic_runs.learning_batches "
                    "WHERE learning_scope LIKE 'workflow_authoring:%'"
                ).fetchone()[0]
                == batches_before
            )
        saved_counts = counters(connection_factory)
        assert reopened.command(teacher, aid, save) == reusable
        assert counters(connection_factory) == saved_counts
        assert (
            reopened_host.work.read_saved(teacher, teacher_work.request.command_id) == teacher_work
        )

        source_binding = reopened_host.execution.read(teacher, reference, 1)
        # A prior operator-local projection has been explicitly retired. Its numeric
        # version remains historical, so this employee's new reviewed projection is v2.
        original_authorize = reopened_host.execution.authorize
        bootstrap = {"allowed": True}
        reopened_host.execution.authorize = lambda p, b: (
            original_authorize(p, b)
            or (bootstrap["allowed"] and p == recipient and b == source_binding)
        )
        retired = reopened_host.execution.publish(recipient, source_binding)
        reopened_host.execution.retire(recipient, retired)
        bootstrap["allowed"] = False
        teaching = reopened.store.read(teacher, aid).teaching_evidence_id
        original_get = reopened_runtime.evidence.get

        def deny_one_source(tenant_id, evidence_id, principal):
            if principal == recipient and evidence_id == EvidenceId(teaching):
                return None
            return original_get(tenant_id, evidence_id, principal)

        # Controlled evidence-access loss crosses the full native disclosure reader.
        with monkeypatch.context() as denied:
            denied.setattr(reopened_runtime.evidence, "get", deny_one_source)
            # Discovery omits inaccessible methods. Explicit access still fails at
            # the original native source boundary; it does not create a replacement.
            reopened.materialize_shared_methods(recipient)
            with pytest.raises(PermissionError):
                reopened_runtime.demonstrations.read(recipient, EvidenceId(teaching))
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT max(binding_version) FROM tool_execution.capability_bindings "
                "WHERE principal_id=%s AND capability_id=%s",
                (str(recipient.principal_id), reference.capability_id),
            ).fetchone() == (1,)
        reopened.materialize_shared_methods(recipient)
        local = reopened_host.execution.read(recipient, reference, 2)
        assert local.version == 2 and source_binding.version == 1
        assert reopened.program_digest(local) == reopened.program_digest(source_binding)
        assert local.demonstration_bases == source_binding.demonstration_bases
        assert not reopened.binding_authorized(
            recipient, local.model_copy(update={"demonstration_bases": ()})
        )
        once = counters(connection_factory)
        reopened.materialize_shared_methods(recipient)
        assert counters(connection_factory) == once
        with pytest.raises(PermissionError):
            reopened.operator(recipient, "author")
        with pytest.raises(PermissionError):
            reopened.operator(recipient, "promote")

        fresh = PreparationCommand(
            command_id="recipient-fresh-case",
            instruction="Please " + reviewed["draft"]["name"] + " for today's separate review.",
            outcome=reviewed["draft"]["outcome"]["description"],
            context=AskPreparationContext(question_run_id="recipient-fresh-case"),
            selection=CapabilityBindingRef(
                capability_id=reference.capability_id,
                capability_version=reference.version,
                binding_version=local.version,
            ),
            values={"branch": "fyralis/recipient-fresh", "output": "recipient-fresh.json"},
        )
        selected = reopened_host.work.prepare_intent_command(recipient, fresh)
        assert selected.selection.binding_version == 2
        accepted = reopened_host.work.prepare_command(recipient, selected)
        assert accepted.request.capability_id == reference.capability_id
        assert accepted.request.execution_binding_version == 2
        assert all(not hasattr(step, "draft_digest") for step in accepted.request.step_bindings)
        reopened_host.work.runner.model = ProposalWorkModel(model.drafts[-1])
        recipient_work = run_case(reopened_host, recipient, accepted.request.command_id)
        assert recipient_work.request != teacher_work.request
        assert reopened_host.artifacts.head(recipient, "company-files", "recipient-fresh.json")
        assert not reopened_model.requests and not reopened_model.selections

        # Natural wording may use the model only for applicability under a use-only
        # session; it cannot draft or promote a replacement when none applies.
        fresh = fresh.model_copy(
            update={
                "command_id": "recipient-natural",
                "context": AskPreparationContext(question_run_id="recipient-natural"),
                "instruction": "Check the current source and give me a separately saved packet.",
                "selection": None,
                "values": {
                    "branch": "fyralis/recipient-natural",
                    "output": "recipient-natural.json",
                },
            }
        )
        start_use = reopened.begin(recipient, fresh)
        assert start_use["selection_only"] and not start_use["can_author"]
        reopened_model.reuse_capability = reference.capability_id
        reused = reopened.command(
            recipient, start_use["authoring_id"], command(start_use, "select-natural", "advance")
        )
        assert reused["phase"] == "trial" and reused["draft"] is None
        assert reused["method"]["binding_version"] == 2
        natural_work = run_case(reopened_host, recipient, reused["trial_work_id"])
        assert natural_work.request.capability_id == reference.capability_id
        assert not reopened_model.requests and len(reopened_model.selections) == 1
    finally:
        preserve_and_retire_shared(
            connection_factory,
            tmp_path,
            {
                str(teacher.principal_id): teacher,
                str(recipient.principal_id): recipient,
            },
        )


def test_recorded_approval_advances_once_and_rejects_other_changes_until_settled(
    connection_factory, tmp_path, tenant, instant
):
    _, host, p, _, _, service, model = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    try:
        started = begin(service, p, "recorded-control")
        aid = started["authoring_id"]
        reviewed = service.command(p, aid, command(started, "propose-recorded", "advance"))
        before = counters(connection_factory)
        with pytest.raises(AuthoringConflict, match="Complete the reviewed trial"):
            service.record_control(
                p,
                aid,
                command_id="premature-chat-save",
                expected_revision=reviewed["revision"],
                target_digest=reviewed["review_digest"],
                operation="save_method",
                passage="Save this method for future cases.",
            )
        assert counters(connection_factory) == before
        recorded = service.record_control(
            p,
            aid,
            command_id="chat-approval",
            expected_revision=reviewed["revision"],
            target_digest=reviewed["review_digest"],
            operation="approve_trial",
            passage="Yes, run this exact plan.",
        )
        assert recorded["pending_control"] and counters(connection_factory)["work"] == 0
        before = counters(connection_factory)
        with pytest.raises(AuthoringConflict, match="recorded instruction"):
            service.record_control(
                p,
                aid,
                command_id="second-chat-approval",
                expected_revision=recorded["revision"],
                target_digest=recorded["review_digest"],
                operation="approve_trial",
                passage="Run this exact plan again.",
            )
        assert service.read(p, aid) == recorded and counters(connection_factory) == before
        with pytest.raises(AuthoringConflict, match="recorded instruction"):
            service.command(
                p,
                aid,
                command(
                    recorded,
                    "duplicate-button-approval",
                    "approve_trial",
                    values=recorded["values"],
                ),
            )
        host.work.runner.model = ProposalWorkModel(model.drafts[-1])
        advance = command(recorded, "continue-recorded", "advance")
        admitted = service.command(p, aid, advance)
        assert admitted["phase"] == "trial" and not admitted["pending_control"]
        assert counters(connection_factory)["work"] == 1
        saved_counts = counters(connection_factory)
        assert service.command(p, aid, advance) == admitted
        assert counters(connection_factory) == saved_counts
        run_case(host, p, admitted["trial_work_id"])
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)


def test_policy_digest_is_stable_across_fresh_python_hash_seeds():
    payload = {
        "policy_id": "stable-native-policy",
        "version": 1,
        "provider_object_id": "company",
        "operators": [{"principal_id": "employee", "actor_object_id": "actor", "rights": ["use"]}],
        "tools": [{"tool_id": "installed.verify", "version": 1}],
        "resource_ids": ["archive", "workspace", "reports"],
        "effects": ["read", "write"],
        "profiles": [
            {
                "profile_id": "positive-v1",
                "tool": {"tool_id": "installed.verify", "version": 1},
                "pointer": "/valid",
                "semantics": "Installed independent positive verification",
            }
        ],
        "expires_at": "2026-10-27T00:00:00+00:00",
    }
    code = (
        "import sys; from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy; "
        "from fyralis.app.workflow_authoring_store import intent_digest; "
        "p=WorkflowAuthoringPolicy.model_validate_json(sys.argv[1]); "
        "print(intent_digest(p.model_dump(mode='json')))"
    )
    digests = tuple(
        subprocess.run(
            [sys.executable, "-c", code, json.dumps(payload)],
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        ).stdout.strip()
        for seed in ("1", "2", "7")
    )
    assert len(set(digests)) == 1 and len(digests[0]) == 64


def test_case_exception_cannot_replace_saved_method_and_future_refinement_revises_same_canonical_id(
    connection_factory, tmp_path, tenant, instant
):
    _, host, p, _, _, service, _ = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )

    class AuthoredRefinement(AuthoredSharedSelection):
        def propose(self, request):
            proposal = super().propose(request)
            if not request.employee_message:
                return proposal
            data = proposal.draft.model_dump(mode="json")
            data["digest"] = ""
            data["context"]["applicability"].append(request.employee_message)
            revised = WorkflowDraft.model_validate_json(canonical_json(data))
            self.drafts[-1] = revised
            return proposal.model_copy(update={"draft": revised})

    model = AuthoredRefinement()
    service.model = model
    raw = canonical_json(
        {
            "meaning": "Authored independent syntax labels for native publication mechanics",
            "cases": [
                {"source": "answer = 42\n", "syntax_valid": True},
                {"source": "def :\n", "syntax_valid": False},
            ],
        }
    ).encode()
    labels = host.upload(
        p,
        ArtifactUpload(
            command_id="version-qualification-labels",
            resource_id="company-files",
            artifact_id="version-qualification-labels.json",
            media_type="application/json",
            data_base64=base64.b64encode(raw).decode(),
        ),
        raw,
    )
    qualified = []

    def qualify(principal, frame):
        assert principal == p
        for case in json.loads(host.artifacts.read(p, labels))["cases"]:
            try:
                ast.parse(case["source"])
                valid = True
            except SyntaxError:
                valid = False
            assert valid is case["syntax_valid"]
        qualified.append(frame.draft.digest)
        return {
            "valid": True,
            "case_ids": ["known-clean", "known-invalid"],
            "source_refs": [labels.evidence_id],
            "meaning": "Controlled authored qualification fixture",
        }

    service.qualify = qualify

    def complete_review(frame):
        host.work.runner.model = ProposalWorkModel(
            WorkflowDraft.model_validate_json(canonical_json(frame["draft"]))
        )
        accepted = service.command(
            p,
            frame["authoring_id"],
            command(
                frame,
                "approve-version-" + str(frame["revision"]),
                "approve_trial",
                values=frame["values"],
            ),
        )
        work = run_case(host, p, accepted["trial_work_id"])
        return service.read(p, frame["authoring_id"]), work

    try:
        started = begin(service, p, "versioned-teaching")
        aid = started["authoring_id"]
        initial = service.command(p, aid, command(started, "initial-version-proposal", "advance"))
        first_trial, original_work = complete_review(initial)
        saved = service.command(
            p,
            aid,
            command(
                first_trial,
                "save-version-one",
                "save_method",
                scope=first_trial["draft"]["limits"]["scope"],
                trial_work_id=first_trial["trial_work_id"],
            ),
        )
        first_method = saved["method"]
        assert first_method["capability_version"] == 1
        checkpoint = service.store.read(p, aid)
        assert checkpoint.qualification_json and checkpoint.teaching_evidence_id
        assert checkpoint.consent_evidence_id and checkpoint.published_capability_id

        case = service.command(
            p,
            aid,
            command(
                saved,
                "case-version-exception",
                "revise_case",
                message=(
                    "For this case, clarify that the checks cover "
                    "Python/JSON syntax and whitespace only."
                ),
            ),
        )
        assert case["draft"]["base_method"] == first_method
        reset = service.store.read(p, aid)
        assert all(
            getattr(reset, field) is None
            for field in (
                "qualification_json",
                "teaching_evidence_id",
                "consent_evidence_id",
                "published_capability_id",
                "published_capability_version",
                "reuse_scope",
            )
        )
        case = service.command(p, aid, command(case, "case-version-proposal", "advance"))
        case_done, case_work = complete_review(case)
        before = counters(connection_factory)
        with pytest.raises(AuthoringConflict, match="case-only exception"):
            service.command(
                p,
                aid,
                command(
                    case_done,
                    "save-forbidden-case",
                    "save_method",
                    scope=case_done["draft"]["limits"]["scope"],
                    trial_work_id=case_done["trial_work_id"],
                ),
            )
        assert counters(connection_factory) == before
        current = host.execution.capabilities.current(p, first_method["capability_id"])
        assert current.record.version == 1 and len(qualified) == 1
        assert host.work.read_saved(p, original_work.request.command_id) == original_work

        # Select the already saved method in a fresh ordinary case: this frame has
        # a canonical method and no authored draft. Teaching must recover its exact
        # reviewed basis through native disclosure rather than inventing another capability.
        model.reuse_capability = first_method["capability_id"]
        reuse_command = PreparationCommand(
            command_id="versioned-reuse",
            instruction="Check the source and save a fresh local packet.",
            outcome=initial["draft"]["outcome"]["description"],
            context=AskPreparationContext(question_run_id="versioned-reuse"),
            values={"branch": "fyralis/versioned-reuse", "output": "versioned-reuse.json"},
        )
        reused = service.begin(p, reuse_command)
        reuse_aid = reused["authoring_id"]
        reused = service.command(p, reuse_aid, command(reused, "select-versioned-reuse", "advance"))
        assert reused["draft"] is None and reused["method"] == first_method
        host.work.runner.model = ProposalWorkModel(model.drafts[0])
        reused_work = run_case(host, p, reused["trial_work_id"])
        reused = service.read(p, reuse_aid)
        future_text = (
            "For future cases, describe this packet as local syntax and whitespace evidence only."
        )
        future = service.command(
            p,
            reuse_aid,
            command(
                reused,
                "future-version-refinement",
                "revise_method",
                message=future_text,
            ),
        )
        assert future["draft"]["base_method"] == first_method
        assert future["draft"]["draft_id"] == reuse_aid
        reset = service.store.read(p, reuse_aid)
        assert reset.qualification_json is None and reset.consent_evidence_id is None
        future = service.command(
            p, reuse_aid, command(future, "future-version-proposal", "advance")
        )
        assert future["phase"] == "review", future
        future_done, future_work = complete_review(future)
        revised = service.command(
            p,
            reuse_aid,
            command(
                future_done,
                "save-version-two",
                "save_method",
                scope=future_done["draft"]["limits"]["scope"],
                trial_work_id=future_done["trial_work_id"],
            ),
        )
        assert revised["phase"] == "reusable"
        assert revised["method"]["capability_id"] == first_method["capability_id"]
        assert revised["method"]["capability_version"] == 2
        assert len(qualified) == 2 and qualified[0] != qualified[1]
        current = host.execution.capabilities.current(p, first_method["capability_id"])
        assert future_text in "\n".join(current.record.definition.conditions)
        for previous in (original_work, case_work, reused_work, future_work):
            assert host.work.read_saved(p, previous.request.command_id) == previous
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)
