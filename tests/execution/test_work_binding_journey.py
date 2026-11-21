"""Provider-free native app API: actual bad handoffs, correction, effects and saved reuse."""

import json
import os
from pathlib import Path
from urllib.parse import quote

from psycopg import sql

from fyralis.execution import WorkFrame
from scripts.qualify_slack_jira_work import (
    check_mechanics,
    deliver_reply,
    install_event_readers,
    oracle_controls,
)
from tests.support.slack_jira_app import installed, values
from tests.support.slack_jira_simulator import company
from tests.support.slack_jira_unseen import (
    DOCUMENTS,
    EXISTING_ISSUE,
    MESSAGES,
    RECIPIENT_ANSWER,
    REPLY,
    AskControl,
    Control,
    SelectionControl,
)
from tests.support.unfamiliar_work_journey import Api


def test_three_bad_handoffs_complete_through_native_app_api(connection_factory, tmp_path):
    proof = Path(os.environ.get("FYRALIS_WORK_BINDING_OUTPUT", str(tmp_path / "proof")))
    proof.mkdir(parents=True, exist_ok=False)
    receipts, saved = {}, {}

    class BindingControl(SelectionControl):
        def __init__(self):
            self.bindings = []

        def bind(self, request):
            self.bindings.append(request.model_dump(mode="json"))
            return super().bind(request)

    with company(tmp_path, existing_issue=EXISTING_ISSUE) as (state, url):
        state["lose_readback"] = True
        model = BindingControl()

        def reopen(checkpoint=None):
            s = installed(
                connection_factory,
                tmp_path / "files",
                url,
                Control(),
                AskControl(),
                model,
                checkpoint=checkpoint,
                documents=DOCUMENTS,
            )
            install_event_readers(s)
            return s, Api(s)

        s, api = reopen()

        def current(work_id):
            return WorkFrame.model_validate_json(
                json.dumps(api.call("GET", "/work/" + quote(work_id, safe=""))["work"])
            )

        def control(frame, kind, **payload):
            return api.call(
                "POST",
                "/work/" + quote(frame.request.command_id, safe="") + "/control",
                {
                    "command_id": kind + ":" + str(frame.version),
                    "expected_version": frame.version,
                    "kind": kind,
                    **payload,
                },
            )

        def advance(work_id):
            for _ in range(50):
                frame = current(work_id)
                if frame.status not in {"queued", "running"}:
                    return frame
                s.host.work.tick(s.principal, work_id)
            raise AssertionError("Native Work exceeded bounded driver ticks")

        try:
            for letter in "ABC":
                if letter == "C":
                    checkpoint = s.checkpoint
                    api.close()
                    s, api = reopen(checkpoint)
                    for key, old in saved.items():
                        assert current(old.request.command_id) == old, key
                response = api.call(
                    "POST",
                    "/ask",
                    {
                        "request_id": "binding-journey-" + letter,
                        "question": MESSAGES[letter],
                        "message_text": MESSAGES[letter],
                    },
                )
                if response["status"] == "running":
                    response = api.call("GET", "/ask/" + response["conversation_id"] + "/events")
                assert response["status"] == "completed", response
                assert "workflow" in response["message_receipt"], response
                initial = response["message_receipt"]["workflow"]
                assert initial["values"] == (
                    {"permitted_resources": values(letter)["resources"]} if letter == "A" else {}
                )
                selected = api.command(initial, "advance")
                if letter == "C":
                    assert selected["phase"] == "needs_input"
                    assert selected["preparation_feedback"]["inputs"]["slots"]
                    corrected = api.command(
                        selected,
                        "answer",
                        message="Use the exact original permitted case inputs.",
                        values=values(letter),
                    )
                    pinned = selected["method"]
                    selected = api.command(corrected, "advance")
                    assert selected["method"] == pinned and selected["calls_reserved"] == 2
                assert selected["trial_work_id"] and selected["calls_reserved"] == 2
                work_id = selected["trial_work_id"]
                frame = advance(work_id)
                if letter == "A":
                    assert frame.status == "waiting" and frame.wait.reason == "human_decision"
                    assert not state["writes"]
                    control(frame, "reply", wait_key=frame.wait.key, message=RECIPIENT_ANSWER)
                    frame = advance(work_id)
                    assert frame.status == "waiting" and frame.wait.reason == "external_event"
                    deliver_reply(
                        {"output": str(proof)},
                        s,
                        state,
                        work_id=work_id,
                        recipient="UMINAS",
                        reply_text=REPLY,
                    )
                    checkpoint = s.checkpoint
                    api.close()
                    s, api = reopen(checkpoint)
                    frame = advance(work_id)
                elif letter == "B":
                    assert frame.status == "needs_attention" and frame.pending
                    identity = frame.pending.command_id
                    control(frame, "reconcile")
                    frame = current(work_id)
                    assert frame.pending is None
                    assert any(r.command_id == identity for r in frame.results)
                    control(frame, "resume", message="Continue the same confirmed create.")
                    frame = advance(work_id)
                assert frame.status == "completed", frame.model_dump_json()
                assert frame.request.resource_ids == frozenset(values(letter)["resources"])
                assert selected["instruction"] == MESSAGES[letter]
                assert frame.request.instruction_digest
                saved[letter] = frame
                receipts[letter] = {"workflow": selected, "work": frame.model_dump(mode="json")}

            assert (
                saved["B"].request.capability_id,
                saved["B"].request.capability_version,
                saved["B"].request.execution_binding_version,
            ) == (
                saved["C"].request.capability_id,
                saved["C"].request.capability_version,
                saved["C"].request.execution_binding_version,
            )
            assert len(model.bindings) == 3
            assert len([w for w in state["writes"] if w[0] == "/rest/api/3/issue"]) == 1
            assert len([w for w in state["writes"] if w[0].endswith("/comment")]) == 1
            (proof / "native-api-cases.json").write_text(json.dumps(receipts, indent=2) + "\n")
            (proof / "binding-requests.json").write_text(
                json.dumps(model.bindings, indent=2) + "\n"
            )
            (proof / "company-state.json").write_text(json.dumps(state, indent=2) + "\n")
            for letter, frame in saved.items():
                (proof / (letter + "-work.json")).write_text(frame.model_dump_json(indent=2))
            (proof / "A-interventions.json").write_text(
                json.dumps([{"kind": "recipient_correction", "answer": RECIPIENT_ANSWER}])
            )
            (proof / "restart-readback.json").write_text(
                json.dumps({"equal": True, "mode": "fresh service reading the same native store"})
            )
            arguments = {"documents": DOCUMENTS, "recipients": ("UMINAS", "UMINAS", "UMINAR")}
            check_mechanics(proof, state, **arguments)
            oracle_controls(proof, state, **arguments)
            (proof / "result.json").write_text(
                json.dumps(
                    {
                        "cases_completed": list(saved),
                        "actual_native_app_api": True,
                        "browser_verified": False,
                        "physical_provider_contacts": 0,
                        "company_apis_connected": False,
                        "same_method_reused": True,
                        "saved_reopen_readback": True,
                        "semantic_output_acceptance": False,
                    },
                    indent=2,
                )
                + "\n"
            )
        finally:
            try:
                (proof / "company-state.json").write_text(json.dumps(state, indent=2) + "\n")
                native = {}
                with connection_factory() as connection:
                    for name in ("work", "work_events", "actions", "workflow_authoring_events"):
                        native[name] = [
                            row[0]
                            for row in connection.execute(
                                sql.SQL("SELECT row_to_json(t) FROM tool_execution.{} t").format(
                                    sql.Identifier(name)
                                )
                            ).fetchall()
                        ]
                (proof / "native-journals.json").write_text(
                    json.dumps(native, indent=2, default=str) + "\n"
                )
            finally:
                api.close()
