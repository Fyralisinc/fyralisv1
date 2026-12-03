"""Exact component issuance, compiler correction and canonical projection; no paid contacts."""

from datetime import timedelta

from fyralis.app.workflow_authoring import (
    WorkflowAuthoringPolicy,
    WorkflowAuthoringService,
    WorkflowOperator,
)
from fyralis.app.workflow_learning import _definition
from fyralis.execution.workflow_authoring import WorkflowDraft, WorkflowSelection, compile_workflow
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.tools import canonical_json
from tests.execution.test_modular_company_preparation import installed_company
from tests.execution.test_workflow_authoring_native import repository_profiles
from tests.execution.test_workflow_authoring_service import begin, command
from tests.support.unfamiliar_company_work import repository_ability, repository_component_draft


def test_native_component_reference_corrects_compiles_and_preserves_publication(
    connection_factory, tmp_path, tenant, instant
):
    runtime, host, p, _, seed, _ = installed_company(
        connection_factory, tmp_path, tenant, instant, abilities=(repository_ability(),)
    )

    class Model:
        def __init__(self):
            self.requests = []

        def select(self, request):
            self.selection = request
            return WorkflowSelection(status="no_applicable_method")

        def propose(self, request):
            self.requests.append(request)
            draft = repository_component_draft(request)
            if len(self.requests) == 1:
                raw = draft.model_dump(mode="json")
                raw["digest"] = ""
                raw["method"]["steps"][0]["component"]["binding_version"] += 1
                draft = WorkflowDraft.model_validate_json(canonical_json(raw))
            return WorkflowAuthoringProposal(kind="draft", draft=draft, explanation="G0 control")

    model = Model()
    service = WorkflowAuthoringService(
        host,
        runtime,
        policy=WorkflowAuthoringPolicy(
            policy_id="component-native-control",
            version=1,
            provider_object_id=str(seed.company.object_id),
            operators=(
                WorkflowOperator(
                    principal_id=str(p.principal_id),
                    actor_object_id=str(seed.actor.object_id),
                    rights=("author", "use", "promote"),
                ),
            ),
            tools=tuple(t.tool for t in host.dispatcher.discover(p)),
            resource_ids=frozenset({"company-files"}),
            profiles=repository_profiles(),
            max_model_calls=4,
            expires_at=instant + timedelta(hours=1),
        ),
        model=model,
    )
    started = begin(service, p, "component-gate")
    first = service.command(p, started["authoring_id"], command(started, "bad-ref", "advance"))
    assert first["phase"] == "blocked"
    assert any(f["code"] == "invalid_component" for f in first["feedback"])
    corrected = service.command(
        p, started["authoring_id"], command(first, "correct-ref", "advance")
    )
    assert corrected["phase"] == "review", corrected
    request = model.requests[-1]
    assert {c.method for c in request.components} == {c.method for c in model.selection.candidates}
    for candidate in model.selection.candidates:
        component = next(c for c in request.components if c.method == candidate.method)
        assert candidate.outputs and candidate.outputs == component.outputs
    draft = WorkflowDraft.model_validate_json(canonical_json(corrected["draft"]))
    compiled = compile_workflow(
        draft,
        tools=request.tools,
        profiles=repository_profiles(),
        draft_evidence_id="issued-proposal-control",
        components=request.components,
    )
    assert compiled.ok, compiled.feedback
    assert len(compiled.compiled.recipe.step_bindings) == 4
    assert all(
        s.local_step_key.startswith("source::") for s in compiled.compiled.recipe.step_bindings
    )
    definition = _definition(
        draft, LearningObservation(entry_version_id="reviewed-source:1", quote="Reviewed control")
    )
    assert definition.steps[0].component.capability_id == request.components[0].method.capability_id
    assert definition.steps[0].component.version == request.components[0].method.capability_version
    assert definition.handoffs == ()  # Internal transfers remain in the exact child.


def test_native_two_component_journey_qualifies_and_reuses_after_reconstruction(
    connection_factory, tmp_path
):
    from tests.support.unfamiliar_company_scenario import install
    from tests.support.unfamiliar_work_control import CompiledWorkControl
    from tests.support.unfamiliar_work_journey import (
        AskControl,
        AuthorControl,
        primary_and_qualification,
        reuse,
    )

    control = AuthorControl()
    scenario = install(
        connection_factory,
        tmp_path / "company",
        CompiledWorkControl(),
        control,
        ask_model=AskControl(),
    )
    activated = primary_and_qualification(scenario, tmp_path / "proof")
    assert len(activated["draft"]["method"]["steps"]) == 2
    reopened = install(
        connection_factory,
        tmp_path / "company",
        CompiledWorkControl(),
        AuthorControl(),
        checkpoint=scenario.checkpoint,
        ask_model=AskControl(),
    )
    completed = reuse(reopened, tmp_path / "proof")
    assert completed.status == "completed" and len(completed.request.step_bindings) == 9


def test_selected_document_method_retains_current_authenticated_owner(connection_factory, tmp_path):
    from fyralis.connectors.operations.document_handoff import _owner
    from fyralis.execution import PreparationCommand
    from fyralis.execution.preparation_contracts import AskPreparationContext
    from fyralis.execution.workflow_authoring import WorkflowApplicabilityReason
    from tests.support.unfamiliar_company_scenario import install, upload
    from tests.support.unfamiliar_work_control import CompiledWorkControl
    from tests.support.unfamiliar_work_journey import AskControl, case_values, run_work

    class SelectDocument:
        def select(self, request):
            chosen = next(c for c in request.candidates if "source-preserving" in c.name)
            return WorkflowSelection(
                status="applicable",
                selection=chosen.method,
                reasons=(
                    WorkflowApplicabilityReason(
                        method=chosen.method,
                        reason="Document-only control request",
                        source_refs=chosen.source_refs,
                    ),
                ),
            )

    scenario = install(
        connection_factory,
        tmp_path / "owner",
        CompiledWorkControl(),
        SelectDocument(),
        ask_model=AskControl(),
        operator_rights=("use",),
    )
    case = scenario.cases["C"]
    upload(scenario, case)
    started = scenario.service.begin(
        scenario.principal,
        PreparationCommand(
            command_id="current-document-owner",
            context=AskPreparationContext(question_run_id="current-document-owner"),
            instruction="Prepare the three source-preserving documents. Owner: Soren.",
            outcome="Source-preserving documents only",
            values={k: v for k, v in case_values(case).items() if k not in {"branch", "output"}},
        ),
    )
    issued = scenario.service.command(
        scenario.principal, started["authoring_id"], command(started, "select-document", "advance")
    )
    assert issued["phase"] == "trial", str(issued)
    assert issued["selection_only"] and not issued["can_author"] and not issued["can_promote"]
    custody = scenario.host.work.read_source_custody(scenario.principal, issued["trial_work_id"])
    assert _owner(scenario.principal, custody) == "Soren"
    assert run_work(scenario, issued).status == "completed"
