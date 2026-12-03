"""Case-only correction preserves method identity and versions its Evidence custody."""

import json

from fyralis.execution.workflow_authoring import WorkflowDraft
from tests.support.unfamiliar_company_scenario import install, upload
from tests.support.unfamiliar_work_control import CompiledWorkControl
from tests.support.unfamiliar_work_journey import Api, AskControl, AuthorControl, message


def test_unchanged_draft_correction_versions_custody_and_replays_without_model(
    connection_factory, tmp_path
):
    model = AuthorControl()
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
        first = api.advance(api.ask(initial))
        old = scenario.service.store.read(scenario.principal, first["authoring_id"])
        previous = scenario.runtime.evidence.get(
            scenario.principal.tenant_id, old.draft_evidence_id, scenario.principal
        )
        upload(scenario, case)
        corrected = api.command(
            first, "revise_case", message="Correct only this case. " + message(case)
        )
        reviewed = api.command(corrected, "advance")
        assert reviewed["phase"] == "review", reviewed
        current = scenario.service.store.read(scenario.principal, first["authoring_id"])
        assert reviewed["draft"]["digest"] == first["draft"]["digest"]
        assert current.draft_evidence_id != old.draft_evidence_id
        assert reviewed["values"]["owner"] == "Mina"
        assert reviewed["values"]["source_file"] == "A-approved.txt"
        staged = scenario.service.store.read(
            scenario.principal, first["authoring_id"], revision=current.revision - 1
        )
        draft = WorkflowDraft.model_validate_json(json.dumps(reviewed["draft"]))
        count = len(model.requests)
        replayed = scenario.service._proposal_evidence(scenario.principal, staged, draft)
        assert replayed == current.draft_evidence_id and len(model.requests) == count
        item = scenario.runtime.evidence.get(
            scenario.principal.tenant_id, replayed, scenario.principal
        )
        assert json.loads(item.candidate.content)["supporting_sources"] == list(staged.source_ids)
        assert (
            scenario.runtime.evidence.get(
                scenario.principal.tenant_id, old.draft_evidence_id, scenario.principal
            )
            == previous
        )
        trial = api.command(reviewed, "approve_trial", values=reviewed["values"])
        work = scenario.host.work.read_saved(scenario.principal, trial["trial_work_id"])
        assert work.request.command_id == trial["trial_work_id"]
    finally:
        api.close()
