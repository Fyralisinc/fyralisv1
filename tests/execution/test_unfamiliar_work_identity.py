"""Issued Work identity reaches declared verifier arguments, never employee guessing."""

import json

import pytest

from tests.support.unfamiliar_company_scenario import install, upload
from tests.support.unfamiliar_work_control import CompiledWorkControl
from tests.support.unfamiliar_work_journey import Api, AskControl, AuthorControl


@pytest.mark.parametrize("foreign", [False, True])
def test_reviewed_trial_binds_issued_identity_and_rejects_a_foreign_value(
    connection_factory, tmp_path, foreign
):
    class Model(AuthorControl):
        def propose(self, request):
            proposal = super().propose(request)
            return (
                proposal.model_copy(
                    update={"values": {**proposal.values, "work_id": "another-work"}}
                )
                if foreign
                else proposal
            )

    scenario = install(
        connection_factory,
        tmp_path / "company",
        CompiledWorkControl(),
        Model(),
        ask_model=AskControl(),
    )
    case = scenario.cases["A"]
    upload(scenario, case)
    api = Api(scenario)
    try:
        reviewed = api.advance(api.ask(case))
        assert reviewed["phase"] == "review", reviewed
        from fyralis.execution.workflow_authoring import (
            WorkflowDraft,
            canonical_workflow_descriptions,
        )

        draft = WorkflowDraft.model_validate_json(json.dumps(reviewed["draft"]))
        assert "work_id: string; supplied by native issuance, not employee input" in "\n".join(
            canonical_workflow_descriptions(draft).inputs
        )
        if foreign:
            with pytest.raises(AssertionError, match="Preserve the exact native terms for work_id"):
                api.command(reviewed, "approve_trial", values=reviewed["values"])
            with scenario.host.connect() as conn:
                assert conn.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)
            return
        issued = api.command(reviewed, "approve_trial", values=reviewed["values"])
        assert issued["phase"] == "trial"
        work = scenario.host.work.read_saved(scenario.principal, issued["trial_work_id"])
        constraints = [c for c in work.request.argument_constraints if c.pointer == "/work_id"]
        assert len(constraints) == 1
        assert json.loads(constraints[0].equals_json) == work.request.command_id
        assert "work_id" not in reviewed["values"]
        assert scenario.host.work.read_saved(scenario.principal, issued["trial_work_id"]) == work
    finally:
        api.close()


@pytest.mark.parametrize("shape", [{"type": "integer"}, {"type": "string", "many": True}])
def test_native_identity_cannot_be_a_number_or_list(shape):
    from fyralis.execution.preparation_contracts import PreparationSlot

    with pytest.raises(ValueError, match="native work_id slot"):
        PreparationSlot(key="work_id", **shape)
