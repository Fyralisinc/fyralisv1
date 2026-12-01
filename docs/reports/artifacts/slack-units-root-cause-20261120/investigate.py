"""Replay saved failure facts and existing pure contracts; no provider or database."""

import hashlib
import json
from pathlib import Path

from fyralis.app.shared_identity_batch import (
    _authored_context_snapshot,
    _investigation_review_content,
    _new_unreviewed_investigations,
)
from fyralis.providers.product_ask_cli import parse_product_response
from fyralis.semantic_loop import reconciliation_request
from fyralis.semantic_loop.types import ActivatedInvestigation
from tests.app.test_authored_context_precision import _case
from tests.providers.test_answer_findings import finding_turn

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
SAVED = ROOT / ".fyralis-local/plant-media-qualification-20261120/qualified"


def load(path):
    return json.loads(path.read_text())


files = [
    SAVED / "live-01/slack-capture.json",
    SAVED / "live-01/slack-team-worker.json",
    SAVED / "live-01/slack-team-status.json",
    SAVED / "live-01/failure.json",
    SAVED / "live-01/calls/events.jsonl",
    *(SAVED / f"live-01/calls/call-{n:04d}-request.json" for n in (6, 7, 8)),
    SAVED / "correction-01/calls/call-0005-request.json",
    SAVED / "correction-01/calls/call-0005-response.json",
]
capture, worker, status, failure = map(load, files[:4])
assert capture["context"]["origin"] == "slack"
assert capture["payload"]["owner_object_id"] is None
assert capture["context"].get("owner_object_id") is None
assert capture["payload"]["question_id"] is None
assert worker == {"status": "completed", "items": []}
assert (status["state"], status["understanding_state"]) == ("published", "pending")

requests = [load(p)["prompt"] for p in files[5:8]]
feedback = next(json.loads(line) for line in requests[1].splitlines()
                if line.startswith('{"code":"new_context_requires_review"'))
assert feedback["code"] == "new_context_requires_review"
assert feedback["new_state"] == feedback["new_goals"] == []
inquiry = ActivatedInvestigation.model_validate_json(json.dumps(feedback["new_investigations"][0]))
assert requests[1] == requests[2]
for prompt in requests:
    packet = json.loads(prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n")[1].split(
        "\nBELIEF_RECONCILIATION_REQUEST_JSON_END"
    )[0])
    assert packet["activated_investigations"] == []
assert inquiry.handle.token in requests[1]  # Full inquiry is nevertheless in repair feedback.

events = [json.loads(line) for line in files[4].read_text().splitlines()]
contact = None
settled = {}
for event in events:
    if event["event"] == "native_request":
        contact = event["physical_call_ordinal"]
    if contact in (6, 7, 8) and event["event"] in ("state_review_stage", "state_review_amend"):
        settled[contact] = event["result"].get("settled")
assert settled == {6: True, 7: True, 8: True}

# Existing pure guard: supplying a body as feedback does not enter its authored-view map.
# Adapt the saved inquiry's owner and source navigation to the existing small fixture.
turn, owner, _, output = _case()
inquiry = inquiry.model_copy(update={"focus_object_handles": (owner,),
    "matching_evidence_handles": (turn.context.visible_evidence[0].handle,)})
seen = _authored_context_snapshot(turn)["investigations"]
assert seen == {}
after = reconciliation_request(turn.model_copy(update={"activated_investigations": (inquiry,)}))
assert _new_unreviewed_investigations(after, output, seen)
exact_delivered = {inquiry.handle.token: _investigation_review_content(inquiry)}
assert _new_unreviewed_investigations(after, output, exact_delivered) == []
changed = inquiry.model_copy(update={"working_state": inquiry.working_state + " Later evidence."})
changed_request = reconciliation_request(turn.model_copy(update={"activated_investigations": (changed,)}))
assert _new_unreviewed_investigations(changed_request, output, exact_delivered)

ask_prompt = load(files[8])["prompt"]
ask = json.loads(load(files[9])["text"])["calls"][0]
assert "Preserve original wording, quantities, units" in ask_prompt
assert "16 tons" in ask_prompt and "16 tonnes" not in ask_prompt
bad = next(s for s in ask["segments"] if "initial voice reading estimated" in s["claim"])
assert "16 tonnes" in bad["claim"]

# The typed Ask decoder accepts either wording under the same valid citation.
probe = finding_turn()
voice = probe.context.visible_evidence[0].model_copy(update={"content": "I thought 16 tons were unloaded. That number is unchecked."})
probe = probe.model_copy(update={"context": probe.context.model_copy(update={"visible_evidence": (voice,)})})


def decode(claim):
    return parse_product_response(probe, json.dumps({"calls": [{
        "tool": "answer", "segments": [{"claim": claim, "conditions": [],
        "uncertainty": ["The first account was unchecked and is superseded."],
        "factual": True, "basis": [voice.handle.token]}], "coverage_statement": "Saved report.",
    }]})).calls[0].segments[0]


lossy = decode(bad["claim"])
faithful = decode("The initial voice reading said '16 tons'; its unit was not resolved. The later corrected receipt reads 15.5 metric tonnes.")
assert "16 tonnes" in lossy.text and "'16 tons'" in faithful.text
result = {
    "branch": "codex/multimodal-ingestion-20261111",
    "provider_contacts": 0, "database_connections": 0,
    "runtime_changed": False,
    "saved_slack": {"origin": "slack", "owner": None, "question": None,
        "worker": worker, "media": status["state"], "understanding": status["understanding_state"]},
    "saved_repairs": {"contacts": [6, 7, 8], "all_drafts_settled": True,
        "all_initial_activated_inquiries_empty": True, "full_inquiry_delivered_in_feedback": True,
        "last_two_requests_identical": True, "terminal_failure": failure["type"]},
    "pure_context_guard": {"feedback_body_absent_from_turn_still_rejected": True,
        "same_exact_content_in_review_map_accepted": True, "later_content_change_still_rejected": True,
        "limit": "Existing pure guard only; no native publication/recovery fix is implemented or qualified."},
    "saved_ask": {"preservation_rule_present": True, "input_old_unit": "16 tons",
        "output_old_unit": "16 tonnes", "rewritten_in_first_draft": True},
    "pure_ask_decoder": {"valid_citation_accepts_rewritten_unit": True,
        "faithful_existing_finding_also_accepted": True,
        "limit": "Decoder containment, not semantic verification or proof of prompt efficacy."},
    "sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    "source_sha256": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in (
        "src/fyralis/app/slack_media.py", "src/fyralis/app/media_worker.py",
        "src/fyralis/app/human_inquiry_worker.py", "src/fyralis/app/shared_identity_batch.py",
        "src/fyralis/providers/codex_cli.py", "src/fyralis/providers/product_ask_cli.py",
        "src/fyralis/providers/answer_wire.py", "src/fyralis/semantic_loop/prompts.py",
    )},
}
(OUT / "findings.json").write_text(json.dumps(result, indent=2) + "\n")
print("Confirmed scoped Slack omission, identical context-review retries and first-draft unit rewrite; existing pure contracts replayed. No models or DBs.")
