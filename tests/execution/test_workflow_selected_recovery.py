"""Saved-method preparation corrections retain selection and native issuance custody.

Selector and execution decisions are authored. Actual native admission, Work, files,
grants and recovery execute without model or company contacts.
"""

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.capability_execution import CapabilityExecutionBinding, StepTool
from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.workflow_authoring import (
    WorkflowAuthoringPolicy,
    WorkflowAuthoringService,
    WorkflowOperator,
)
from fyralis.app.workflow_authoring_store import AuthoringFrame
from fyralis.execution import PreparationCommand
from fyralis.execution.preparation_contracts import AskPreparationContext, CapabilityBindingRef
from fyralis.execution.workflow_authoring import WorkflowApplicabilityReason, WorkflowSelection
from fyralis.foundation import EvidenceId
from fyralis.semantic_loop import CapabilityReference
from fyralis.tools import ToolRef
from tests.execution.test_modular_company_preparation import installed_company
from tests.execution.test_workflow_authoring_native import (
    ProposalWorkModel,
    repository_draft,
    repository_profiles,
)
from tests.execution.test_workflow_authoring_service import (
    command,
    counters,
    preserve_and_retire_checkouts,
)
from tests.support.modular_company_workflows import default_seed_abilities


class ApplicableSelector:
    def __init__(self):
        self.selections = []

    def select(self, request):
        self.selections.append(request)
        assert len(request.candidates) == 1
        candidate = request.candidates[0]
        return WorkflowSelection(
            status="applicable",
            selection=candidate.method,
            reasons=(
                WorkflowApplicabilityReason(
                    method=candidate.method,
                    reason="Authored control selects this exact local packet method.",
                    source_refs=candidate.source_refs,
                ),
            ),
        )

    def propose(self, request):
        raise AssertionError("Missing case inputs must not draft another company method")


def packet_ability():
    draft = repository_draft("fixture-provider-replaced-by-native-seed")
    original = default_seed_abilities()[1]
    support = original.definition.steps[0].support
    prototype = original.definition.steps[0]
    definition = original.definition.model_copy(
        update={
            "name": draft.name,
            "outcome": draft.outcome.description,
            "steps": tuple(
                prototype.model_copy(
                    update={"key": step.key, "action": step.action, "support": support}
                )
                for step in draft.method.steps
            ),
        }
    )
    return draft, replace(
        original,
        key="packet",
        definition=definition,
        preparation=draft.preparation,
        step_tools=tuple(
            StepTool(step_key=step.key, tool=tool)
            for step in draft.method.steps
            for tool in step.tools
        ),
        source_text="Authored local packet preparation with explicit branch and output inputs.",
    )


def test_private_catalog_entry_does_not_block_an_authorized_method_or_hide_internal_faults(
    tenant, monkeypatch
):
    from tests.retrieval.conftest import principal

    p = principal(tenant)
    selected = []
    sources = []
    binding = CapabilityExecutionBinding(
        capability=CapabilityReference(capability_id="public-method", version=1),
        version=1,
        step_tools=(StepTool(step_key="read", tool=ToolRef(tool_id="artifact.head", version=1)),),
        demonstrations=(EvidenceId("public-demonstration"),),
    )

    def current(principal, identity):
        if identity == "private-method":
            raise PermissionError("Private company source is not disclosed")

    def source(principal, reference):
        sources.append(reference)
        if reference == "private-example":
            raise PermissionError("Private example is not disclosed")

    def read(principal, reference, version):
        current(principal, reference.capability_id)
        selected.append((reference.capability_id, version))
        return binding

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, query, parameters):
            self.row = (
                (None,) if "max(binding_version)" in query else (binding.model_dump_json(), False)
            )
            return self

        def fetchone(self):
            return self.row

    views = tuple(
        SimpleNamespace(
            needs_review=False,
            record=SimpleNamespace(status="active", capability_id=identity, version=1),
        )
        for identity in (*("private-method" for _ in range(8)), "public-method")
    )
    pages = []

    def catalog_page(*args, offset):
        pages.append(offset)
        return views[offset : offset + 8], (8 if offset == 0 else None)

    activations = tuple(
        (
            "another-employee",
            SimpleNamespace(
                policy_digest="reviewed-policy",
                draft=object(),
                source_ids=(reference,),
                method=SimpleNamespace(binding_version=1),
                authoring_id="activation:" + reference,
            ),
        )
        for reference in ("private-example", "public-example")
    )
    execution = SimpleNamespace(
        capability_reader=lambda principal: principal,
        capabilities=SimpleNamespace(catalog_page=catalog_page),
        _current=current,
        read=read,
    )
    service = WorkflowAuthoringService.__new__(WorkflowAuthoringService)
    service.operator = lambda *args, **kwargs: None
    service.policy = SimpleNamespace(provider_object_id="company")
    service.policy_digest = "reviewed-policy"
    service.host = SimpleNamespace(execution=execution, connect=Connection)
    service.store = SimpleNamespace(
        capability_activations=lambda *args: activations,
        read=lambda *args: SimpleNamespace(method=SimpleNamespace(binding_version=7)),
    )
    service._source = source
    service._binding = lambda *args: binding
    service.materialize_shared_methods(p)
    assert pages == [0, 8]
    assert selected == [("public-method", 7)]
    assert sources == ["private-example", "public-example"]
    with pytest.raises(PermissionError, match="Private company source"):
        execution.read(p, CapabilityReference(capability_id="private-method", version=1), 1)
    with pytest.raises(PermissionError, match="Private example"):
        service._source(p, "private-example")

    def fault(principal, identity):
        raise RuntimeError("Native disclosure database failure")

    monkeypatch.setattr(execution, "_current", fault)
    with pytest.raises(RuntimeError, match="Native disclosure database failure"):
        service.materialize_shared_methods(p)


def test_known_selection_is_checkpointed_before_post_contact_authority_check(tenant, instant):
    from tests.retrieval.conftest import principal

    p = principal(tenant)
    selected = CapabilityBindingRef(
        capability_id="current-method", capability_version=1, binding_version=1
    )
    original = AuthoringFrame(
        authoring_id="workflow:selection-checkpoint",
        revision=1,
        phase="drafting",
        command=PreparationCommand(
            command_id="selection-checkpoint",
            context=AskPreparationContext(question_run_id="selection-checkpoint"),
            instruction="Prepare the local current packet.",
            outcome="A current saved packet",
        ),
        policy_digest="policy",
        actor_object_id="actor",
        provider_object_id="company",
        instruction_evidence_id="instruction",
        updated_at=instant,
    )
    head = {"frame": original}
    allowed = {"current": False}

    def save(principal, frame, command_id, digest, **updates):
        result = frame.model_copy(update={**updates, "revision": frame.revision + 1})
        head["frame"] = result
        return result

    def authorize(*args, **kwargs):
        if not allowed["current"]:
            raise PermissionError("The source grant changed during the selector contact")

    service = WorkflowAuthoringService.__new__(WorkflowAuthoringService)
    service.policy = SimpleNamespace(max_model_calls=1, max_repairs=0)
    service._save = save
    service._authorize = authorize
    service.model = SimpleNamespace(
        select=lambda request: WorkflowSelection(
            status="applicable",
            selection=selected,
            reasons=(
                WorkflowApplicabilityReason(
                    method=selected, reason="Current packet fits.", source_refs=("current-source",)
                ),
            ),
        )
    )
    service._components = lambda principal: (
        SimpleNamespace(
            method=selected,
            name="Current packet",
            outcome="A current saved packet",
            inputs=(),
            conditions=(),
            exclusions=(),
            unknowns=(),
            source_refs=("current-source",),
        ),
    )
    service.host = SimpleNamespace(
        execution=SimpleNamespace(
            preparation_options=lambda principal: ((selected, "Current packet"),),
            _current=lambda *args: SimpleNamespace(
                record=SimpleNamespace(
                    definition=SimpleNamespace(
                        outcome="A current saved packet",
                        inputs=(),
                        conditions=(),
                        exclusions=(),
                        unknowns=(),
                    )
                )
            ),
        ),
        work=SimpleNamespace(
            prepare_command=lambda principal, prepared: SimpleNamespace(
                request=SimpleNamespace(command_id=prepared.command_id)
            )
        ),
    )
    with pytest.raises(PermissionError, match="grant changed"):
        service._propose(p, original, "advance-selected", "intent")
    checkpoint = head["frame"]
    assert checkpoint.method == selected and checkpoint.stage_result_json
    assert checkpoint.calls_reserved == 1 and checkpoint.stage_command_id == "advance-selected"
    allowed["current"] = True
    restored = service._prepare_selected(p, checkpoint, "advance-selected", "intent")
    assert restored.phase == "trial" and restored.calls_reserved == 1


@pytest.fixture
def selected_method_connections(postgres_database_url):
    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=8, reset=reset_pool_connection
    ) as pool:
        pool.wait()
        yield pool.connection
        assert pool.get_stats().get("requests_errors", 0) == 0


@pytest.mark.parametrize("check_scope_restoration", [False, True], ids=["positive", "scope"])
def test_missing_case_input_and_lost_issuance_recover_same_selected_method(
    selected_method_connections,
    tmp_path,
    tenant,
    instant,
    monkeypatch,
    check_scope_restoration,
):
    connection_factory = selected_method_connections
    draft, ability = packet_ability()
    runtime, host, p, _, seed, _ = installed_company(
        connection_factory, tmp_path, tenant, instant, abilities=(ability,)
    )
    selector = ApplicableSelector()
    policy = WorkflowAuthoringPolicy(
        policy_id="selected-preparation-recovery",
        version=1,
        provider_object_id=str(seed.company.object_id),
        operators=(
            WorkflowOperator(
                principal_id=str(p.principal_id),
                actor_object_id=str(seed.actor.object_id),
                rights=("use",),
            ),
        ),
        tools=tuple(tool.tool for tool in host.dispatcher.discover(p)),
        resource_ids=frozenset({"company-files"}),
        profiles=repository_profiles(),
        max_model_calls=1,
        expires_at=instant + timedelta(hours=1),
    )
    service = WorkflowAuthoringService(host, runtime, policy=policy, model=selector)

    def start(identity, values):
        return service.begin(
            p,
            PreparationCommand(
                command_id=identity,
                context=AskPreparationContext(question_run_id=identity),
                instruction="Check the source and save a packet for this separate review.",
                outcome=draft.outcome.description,
                values=values,
            ),
        )

    def complete(selected):
        host.work.runner.model = ProposalWorkModel(draft)
        for _ in range(8):
            frame = host.work.tick(p, selected["trial_work_id"])
            if frame.status in {"completed", "failed", "waiting", "needs_attention"}:
                break
        assert frame.status == "completed", frame.model_dump_json()
        assert frame.tool_calls == 4
        assert frame.request.capability_id == seed.records[0].capability_id
        assert len(frame.plan_history) == 1
        return frame

    try:
        initial = start(
            "selected-missing-output",
            {"workspace": "unavailable workspace", "branch": "fyralis/missing-output"},
        )
        aid = initial["authoring_id"]
        select = command(initial, "select-missing-output", "advance")
        pending = service.command(p, aid, select)
        assert pending["phase"] == "needs_input" and "workspace" in pending["question"]
        assert pending["method"]["capability_id"] == seed.records[0].capability_id
        assert pending["draft"] is None and pending["calls_reserved"] == 1
        assert pending["selection_only"] and not pending["can_author"]
        assert counters(connection_factory)["work"] == 0
        assert service.command(p, aid, select) == pending
        named_workspace = service.command(
            p, aid, command(pending, "choose-workspace", "answer", message="Company files")
        )
        pending = service.command(
            p, aid, command(named_workspace, "prepare-with-workspace", "advance")
        )
        assert pending["phase"] == "needs_input" and "output" in pending["question"]
        assert pending["calls_reserved"] == 1 and len(selector.selections) == 1
        answered = service.command(
            p, aid, command(pending, "provide-output", "answer", message="corrected-packet.json")
        )
        assert answered["method"] == pending["method"] and answered["draft"] is None
        selected = service.command(p, aid, command(answered, "prepare-corrected-case", "advance"))
        assert selected["phase"] == "trial" and len(selector.selections) == 1
        assert selected["calls_reserved"] == 1  # No fresh allowance is needed to fill an input.
        first_work = complete(selected)
        assert host.artifacts.head(p, "company-files", "corrected-packet.json")

        initial = start(
            "selected-lost-issuance",
            {"branch": "fyralis/lost-issuance", "output": "recovered-packet.json"},
        )
        aid = initial["authoring_id"]
        select = command(initial, "select-before-issuance-loss", "advance")
        native_prepare = host.work.prepare_command
        lost = {"pending": True}

        def lose_after_prepare(principal, prepared):
            result = native_prepare(principal, prepared)
            if lost["pending"]:
                lost["pending"] = False
                raise RuntimeError("Controlled response loss after native Work issuance")
            return result

        with monkeypatch.context() as lost_response:
            lost_response.setattr(host.work, "prepare_command", lose_after_prepare)
            with pytest.raises(RuntimeError, match="Controlled response loss"):
                service.command(p, aid, select)
        checkpoint = service.store.read(p, aid)
        assert checkpoint.method and checkpoint.stage_result_json
        assert checkpoint.stage_command_id == select.command_id
        before = counters(connection_factory)

        # A fresh installation, service and process-equivalent reader recover the exact
        # issuance; no selector receipt or Work may be re-created.
        runtime, host, p, _, _, _ = installed_company(
            connection_factory, tmp_path, tenant, instant, abilities=(ability,), reopen=seed
        )
        recovered_selector = ApplicableSelector()
        service = WorkflowAuthoringService(host, runtime, policy=policy, model=recovered_selector)
        selected = service.command(p, aid, select)
        assert selected["phase"] == "trial" and not recovered_selector.selections
        assert counters(connection_factory)["work"] == before["work"] == 2
        assert selected["calls_reserved"] == 1
        complete(selected)
        assert host.work.read_saved(p, first_work.request.command_id) == first_work

        if check_scope_restoration:
            initial = start(
                "selected-scope-restored",
                {"branch": "fyralis/restored-scope", "output": "restored-packet.json"},
            )
            aid = initial["authoring_id"]
            with monkeypatch.context() as denied_scope:
                denied_scope.setattr(host.preparation, "host_authority", lambda p, c: None)
                denied = service.command(
                    p, aid, command(initial, "select-before-denial", "advance")
                )
            assert denied["phase"] == "blocked" and denied["draft"] is None
            assert denied["method"] and denied["trial_work_id"] is None
            assert counters(connection_factory)["work"] == 2
            selected = service.command(p, aid, command(denied, "restore-selected-scope", "advance"))
            assert selected["phase"] == "trial" and len(recovered_selector.selections) == 1
            complete(selected)
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)
