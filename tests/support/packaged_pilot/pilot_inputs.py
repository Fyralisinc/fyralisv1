"""Fictional local records and chosen answers for exercising the production Ask decoder."""

import json
import subprocess
from pathlib import Path

QUESTION = (
    "What do the records say about CementCo invoice B-042 and its earlier receiving quantity?"
)
FOLLOWUP = (
    "For CementCo B-042, what did Noora correct about the receiving quantity, bill "
    "hold, incident line and payment?"
)
HISTORY = (
    "Unchecked dock note for B-042: 16 tons. The writer did not specify which unit "
    "'tons' referred to. The separate handover target is OPS-100."
)
CORRECTION = (
    "Noora reviewed receiving note R-093 for CementCo B-042: 15.5 metric tonnes "
    "checked. The invoice bills 17.0 metric tonnes. The discrepancy and bill hold "
    "stay open; the incident line is unreadable. Dispatch approval and payment remain "
    "unconfirmed."
)
INSTRUCTION = "Complete this goal."
REPLY = (
    "Noora reported 15.5 metric tonnes for B-042. Keep the bill hold open pending reconciliation."
)
COMMENT = "Mina confirmed: " + REPLY
TITLE = (
    "Record the approved B-042 receiving discrepancy handover on OPS-100 and "
    "independently verify the saved comment."
)
BASELINE = (
    "Controlled handover original for CementCo B-042: ask Mina Reyes, then record her "
    "receiving-check response on OPS-100."
)
HISTORY_ANSWER = (
    "The unchecked B-042 dock note says “16 tons”. It leaves the type of ton unspecified."
    " The original dock note also mentions the separate handover target, OPS-100."
)
CORRECTION_ANSWER = (
    "Noora reported 15.5 metric tonnes checked against 17.0 metric tonnes billed. The "
    "discrepancy and bill hold remain open. The incident line is unreadable; dispatch "
    "approval and payment remain unconfirmed."
)


def native_ask_model(native_class, controlled, stage_log):
    from fyralis.providers.codex_transport import CodexCliConfig

    def runner(command, prompt, workspace, timeout, **kwargs):
        assert (
            "Preserve consequential ambiguous wording from the earlier account literally" in prompt
        )
        assert "State the corrected current claim separately." in prompt
        payload = json.JSONDecoder().raw_decode(prompt.split("QUESTION_RECORDS_JSON\n", 1)[1])[0]
        evidence = payload["record_catalog"]["evidence"]
        stage = (
            "correction"
            if FOLLOWUP in str(payload["context"]["trigger"]["question"])
            else "original"
        )
        originals = [(HISTORY, HISTORY_ANSWER)]
        if stage == "correction":
            originals.append((CORRECTION, CORRECTION_ANSWER))
        if any(not any(source in e["content"] for e in evidence) for source, _ in originals):
            if payload.get("search_coverage"):
                raise AssertionError("Native search did not return the synthetic sources")
            search = {"calls": [{"tool": "search_memory", "questions": ["CementCo B-042"]}]}
            stage_log.append({"stage": stage, "native_search": search["calls"][0]["questions"]})
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(search))
            return subprocess.CompletedProcess(command, 0, "", "")
        segments = []
        for source, claim in originals:
            basis = [e["handle"] for e in evidence if source in e["content"]]
            segments.append(
                dict(factual=True, claim=claim, conditions=[], uncertainty=[], basis=basis)
            )
        stage_log.append({"stage": stage, "native_issued_handles": [s["basis"] for s in segments]})
        wire = {
            "calls": [
                {
                    "tool": "answer",
                    "segments": segments,
                    "coverage_statement": "Attributed to the supplied fixture records.",
                }
            ]
        }
        if "CURRENT_USER_MESSAGE" in payload:
            wire["calls"][0]["message_interpretation"] = {
                "report_kind": "none",
                "report_passages": [],
                "action": None,
            }
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(wire))
        return subprocess.CompletedProcess(command, 0, "", "")

    cli = native_class(
        CodexCliConfig(model="controlled-synthetic"), runner=runner, tool_runner=runner
    )

    class Model(controlled):
        def deliberate(self, request):
            question = str(request.question_user_message or request.context.trigger.question or "")
            if QUESTION in question or FOLLOWUP in question:
                return cli.deliberate(request)
            return super().deliberate(request)

    Model.source, Model.answer, Model.comment = BASELINE, REPLY, COMMENT
    return Model
