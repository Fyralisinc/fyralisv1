"""Native Ask correction with actual provider decoders and recorded mistaken outputs; zero calls."""

import json
import os
import subprocess
from pathlib import Path

import httpx2
import pytest

from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from tests.support.modular_company_seed import NoSemanticCalls
from tests.support.unfamiliar_company_scenario import install, upload
from tests.support.unfamiliar_work_journey import Api, AuthorControl

# Original run03 transport bodies remain available in the synthetic company-work archive.
RECORDED = Path(__file__).with_name("fixtures") / "ask_work_recorded_responses.json"


@pytest.mark.parametrize("adapter", ["codex", "responses"])
def test_native_ask_repairs_recorded_passage_and_missing_fields_without_losing_call(
    connection_factory, tmp_path, adapter
):
    requests = []
    outputs = []
    recorded = json.loads(RECORDED.read_text())
    first = recorded["stage-1342206251938916"]
    second = recorded["stage-1342223084786875"]

    def output(prompt):
        payload, _ = json.JSONDecoder().raw_decode(prompt.split("QUESTION_RECORDS_JSON\n", 1)[1])
        assert payload["CURRENT_USER_MESSAGE"] == requests[-1].question_user_message
        assert "work_passage" in prompt and "verbatim" in prompt
        number = len(outputs)
        if number == 0:
            value = first
        else:
            request = requests[-1]
            assert request.repair_scope is not None, "Work repair lost the complete original Answer"
            scope = request.repair_scope
            assert scope.original_ordinals == (1,) and scope.frozen_siblings == ()
            assert scope.issues[0].code == "work_passage_not_verbatim"
            original = scope.invalid_calls[0].message_interpretation
            rendered = payload["repair_scope"]["invalid_calls"][0]["message_interpretation"]
            assert rendered == original.model_dump(mode="json")
            assert (
                original.work_outcome == first["calls"][0]["message_interpretation"]["work_outcome"]
            )
            assert original.work_kind == "execute"
            assert original.work_values["owner"] == "Nia"
            assert original.work_values["source_file"] == "A-old.txt"
            if number == 1:
                value = second  # Actual failed correction must still be rejected, not filled in.
            else:
                assert number == 2
                assert any(i.code.startswith("repair_response_invalid:") for i in scope.issues)
                wire = {**first["calls"][0]["message_interpretation"], **rendered}
                wire["work_passage"] = payload["CURRENT_USER_MESSAGE"]
                wire["work_values"] = [
                    {"key": k, "value_json": json.dumps(v)}
                    for k, v in rendered["work_values"].items()
                ]
                value = json.loads(json.dumps(first))
                value["calls"][0]["message_interpretation"] = wire
        request_for_wire = requests[-1]
        # Translate the archived wire envelope into the issued manufacturing contract.
        # Keep the exact recorded passages and work values through both failed attempts.
        value = json.loads(json.dumps(value))
        call = value["calls"][0]
        for segment in call["segments"]:
            segment["basis"] = segment.pop("state_entry_version_ids") + segment.pop(
                "citation_handles"
            )
            if request_for_wire.question_findings:
                segment["claim"] = segment.pop("text")
                segment.update(conditions=[], uncertainty=[])
        fields = call["message_interpretation"]
        assert fields.pop("workflow_control") is None
        fields["complete_goal"] = False
        outputs.append(value)
        return json.dumps(value)

    def runner(command, prompt, workspace, timeout):
        target = Path(command[command.index("--output-last-message") + 1])
        target.write_text(output(prompt))
        return subprocess.CompletedProcess(command, 0, "", "")

    def respond(request):
        body = json.loads(request.content)
        text = output(body["instructions"] + "\n" + body["input"])
        return httpx2.Response(
            200,
            json={
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": text}],
                    }
                ],
            },
        )

    config = CodexCliConfig(model="gpt-6.1-sol")
    delegate = (
        ProductAskCliProvider(config, runner=runner)
        if adapter == "codex"
        else AskResponsesProvider(
            config,
            invoke=lambda body, send: send(body),
            client=httpx2.Client(transport=httpx2.MockTransport(respond)),
        )
    )

    class NativeProvider:
        def deliberate(self, request):
            requests.append(request)
            return delegate.deliberate(request)

    scenario = install(
        connection_factory,
        tmp_path / "company",
        NoSemanticCalls(),
        AuthorControl(),
        ask_model=NativeProvider(),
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
        frame = api.ask(initial)
        assert len(requests) == 3 and len(outputs) == 3
        assert requests[1].repair_scope.invalid_calls == requests[2].repair_scope.invalid_calls
        assert "complete Answer" in requests[1].instructions
        assert "State revision/closure" not in requests[1].instructions
        saved = scenario.service.store.read(scenario.principal, frame["authoring_id"])
        original = requests[1].repair_scope.invalid_calls[0].message_interpretation
        assert saved.command.outcome == original.work_outcome
        assert saved.command.values == original.work_values
        assert saved.command.instruction == requests[-1].question_user_message
        assert saved.phase == "drafting" and saved.draft is None
        assert (
            api.ask(initial) == frame and len(requests) == 3
        )  # Saved native release, no redispatch.
        if directory := os.environ.get("FYRALIS_ASK_CORRECTION_PROOF_DIR"):
            target = Path(directory)
            target.mkdir(parents=True, exist_ok=True)
            (target / (adapter + ".json")).write_text(
                json.dumps(
                    {
                        "passed": True,
                        "adapter": adapter,
                        "physical_provider_contacts": 0,
                        "basis": (
                            "Recorded bad outputs; authored final correction from serialized scope"
                        ),
                        "provider_turns": len(requests),
                        "required_fields_preserved": True,
                        "second_mistake_rejected": True,
                        "saved_replay_extra_calls": 0,
                        "repair_scopes": [
                            r.repair_scope.model_dump(mode="json") for r in requests[1:]
                        ],
                        "native_authoring_frame": saved.model_dump(mode="json"),
                    },
                    indent=2,
                )
            )
    finally:
        api.close()
        if adapter == "responses":
            delegate.close()
