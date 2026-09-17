"""One-off, explicit recovery of a settled live-model review; not a production retry path."""
import hashlib
import json
from pathlib import Path

from fyralis.providers import CodexCliProvider, IdentityBatchDecisions
from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import question_review, reconciliation_request
from scripts import qualify_goal_outcome_story as runner

source = Path("artifacts/goal-outcome-story-live-20260917-07/events.jsonl")
events = [json.loads(line) for line in source.read_text().splitlines()]
reviews = [e for e in events if e.get("event", "").startswith("state_review_")]
assert len(reviews) == 2 and reviews[-1]["result"]["settled"] is True
run_id = reviews[0]["semantic_run_id"]


class RecoveryProvider(CodexCliProvider):
    def reconcile_identity_batch(self, request, sources, search, apply, lookup, current_turn, **kwargs):
        if str(request.context.snapshot.scope_id) != run_id:
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current_turn, **kwargs
            )
        ready = apply(IdentityBatchDecisions(sources=(), finish=True))
        assert ready.get("state_ready"), ready
        review = StateReviewSession(lambda: reconciliation_request(current_turn()))
        for event in reviews:
            if event["event"] == "state_review_stage":
                packet = review.stage(event["arguments"]["submission"])
            else:
                packet = review.amend(event["arguments"]["amendment"])
            assert packet == event["result"], "Current review differs from saved model review"
        assert packet["settled"]
        final_request = reconciliation_request(current_turn())
        reviewed = review.finalize({"result": {"reviewed_draft": packet["draft_digest"]}})
        payload = question_review.normalize(reviewed, final_request)
        assert payload.pop("identity_batch") is None
        output = _parse_belief_reconciliation_response(final_request, json.dumps(payload).encode())
        receipt = {
            "source": str(source), "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "semantic_run_id": run_id, "draft_digest": packet["draft_digest"],
            "exact_review_replay": True, "model_calls": 0,
            "boundary": "Manual finalization of settled live review after terminal timeout",
        }
        Path("artifacts/goal-outcome-story-recovery-20260917-01/receipt.json").write_text(
            json.dumps(receipt, indent=2) + "\n"
        )
        return output


runner.CodexCliProvider = RecoveryProvider
runner.main()
