"""Native early applicability review, attributed correction and ordinary continuation."""

import json

from fyralis.execution.workflow_authoring import WorkflowSelection
from tests.support.unfamiliar_company_scenario import install, upload
from tests.support.unfamiliar_work_control import CompiledWorkControl
from tests.support.unfamiliar_work_journey import (
    Api,
    AskControl,
    EarlyReviewControl,
    case_values,
    message,
)


def test_review_before_draft_preserves_reasons_and_accepts_attributed_correction(
    connection_factory, tmp_path
):
    model = EarlyReviewControl()
    scenario = install(
        connection_factory,
        tmp_path / "company",
        CompiledWorkControl(),
        model,
        ask_model=AskControl(),
    )
    case = scenario.cases["A"]
    initial = {
        **case,
        "owner": "Nia",
        "owner_line": "Confirmed owner: Nia.",
        "source_file": "A-old.txt",
        "source_text": "Earlier incomplete guidance. Owner still unconfirmed.",
    }
    upload(scenario, case, old=True)
    api = Api(scenario)
    try:
        held = api.advance(api.ask(initial))
        assert held["phase"] == "needs_input" and held["draft"] is None
        original = scenario.service.store.read(scenario.principal, held["authoring_id"])
        assessment = WorkflowSelection.model_validate_json(original.stage_result_json)
        assert all(reason.reason in held["question"] for reason in assessment.reasons)
        assert len(model.selections) == 1 and not model.requests
        assert original.command.values == case_values(initial)
        upload(scenario, case)
        correction = "For this case correct the source and owner. " + message(case)
        answered = api.command(held, "answer", message=correction)
        saved = scenario.service.store.read(scenario.principal, held["authoring_id"])
        assert answered["phase"] == "drafting" and saved.employee_message == correction
        assert saved.command.instruction == original.command.instruction
        assert saved.command.values == original.command.values  # No host semantic merge.
        assert len(model.selections) == 1 and not model.requests
        reviewed = api.advance(answered)
        assert reviewed["phase"] == "review", reviewed
        assert len(model.selections) == 2 and len(model.requests) == 1
        assert correction in model.selections[-1].instruction
        assert model.requests[-1].employee_message == correction
        assert reviewed["values"] == case_values(case)
        assert reviewed["method"] is None  # No forced selection.
        assert any(
            json.loads(example.content).get("message") == correction
            for example in model.requests[-1].examples
        )
        reread = scenario.service.read(scenario.principal, held["authoring_id"])
        assert reread == reviewed
        assert len(model.selections) == 2 and len(model.requests) == 1
    finally:
        api.close()
