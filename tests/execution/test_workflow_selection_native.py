"""Native selection must not confuse one unrelated visible method with applicability."""

from types import SimpleNamespace

from fyralis.app.preparation import CompanyWorkPreparation
from fyralis.execution import (
    AskPreparationContext,
    CapabilityBindingRef,
    PreparationCommand,
    PreparationFeedback,
)
from tests.retrieval.conftest import principal


def test_lone_unrelated_candidate_does_not_run(tenant):
    ref = CapabilityBindingRef(capability_id="onboarding", capability_version=1, binding_version=1)
    service = CompanyWorkPreparation.__new__(CompanyWorkPreparation)
    service.workflow_authoring = None
    service.admission = SimpleNamespace(selected_command=lambda p, c: None)
    service.execution = SimpleNamespace(
        preparation_options=lambda p: ((ref, "Onboarding handoff"),)
    )
    service.origins = {"ask": service._ask_origin}
    command = PreparationCommand(
        command_id="q",
        instruction="Reconcile supplier orders and accepted receipts",
        outcome="Supplier exceptions",
        context=AskPreparationContext(question_run_id="q"),
    )
    assert isinstance(service.select_command(principal(tenant), command), PreparationFeedback)
    named = command.model_copy(update={"instruction": "Run Onboarding handoff"})
    assert service.select_command(principal(tenant), named).selection == ref
