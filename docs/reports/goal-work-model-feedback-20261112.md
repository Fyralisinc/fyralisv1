# Actual Goal trial and native Next feedback repair — 2026-11-12

The approved trial stopped at its first unresolved failure. The actual model assessed the Goal
correctly, but did not reach Work. The newly exposed feedback defect is repaired and its successful
native correction path passes. Autonomous Goal completion and frontend qualification remain pending.

## Executed actual behavior and limits

Used the exact approved19 physical requests/1075 seconds/31 tools with gpt-6.1-sol/medium through
normal qualified adapters and bounded constructor authority. Company accounts stayed disconnected.
The model independently searched twice and correctly assessed18/100 failures against the declared
below-2% target. It distinguished a reported handoff demonstration from actual failure reduction.
Next correctly identified missing factual diagnosis, but represented the inquiry as an Action.
The native guard rejected that branch. The one permitted protocol correction again returned Action;
Next stopped with `protocol_correction_exhausted`. No Work job, write or approval was issued.

Five new physical requests, all known usage;10 cumulative inside24. Two native Search operations,
zero Work tools. Conservative elapsed155 seconds (rounded up from start to closed receipt).
Remaining14 requests/920 seconds/29 tools are CLOSED. Every earlier charge/ledger remains intact.
This report authorizes no transfer, continuation or increase. Receipts:
`artifacts/goal-work-repair-20261112/model-live/`, `model-closed.json`, `model-authorization.json`.

## Requirement → affected paths → evidence

Requirement: a known native rejection must give the model specific, safe feedback so an explicitly
corrected recommendation can complete within the same existing correction limit. Containment alone
is not workflow completion.

The emitted schema offered Question, Action and Goal branches. This was not a missing Question
schema: actual requests4/5 preserve all branches. The Action-as-inquiry guard raised the precise
`goal_next_action_is_read_only_inquiry` error, but CodexCliProvider's broad ValueError handler
converted it to `response:invalid_shape`. The actual retry contained only that generic issue.
AskResponsesProvider had the same masking handler on its direct API path. Standalone parser tests
had checked rejection/correction without traversing those adapter handlers.

Added GoalNextAdmissionError, a ValueError subtype carrying only existing static native rule codes.
All known Next admission rules use that type. Both normal adapters forward those codes into the
existing bounded ProtocolIssue/journal path. Other parser errors remain sanitized. No automatic
semantic relabeling, extra retry, changed approval, budget reset or changed business criterion.
No schema, migration, feature flag, scheduler, frontend or public data-contract change was needed.

The focused gate reproduces the old generic rejection, then proves both CLI/API forwarding and a
native mistaken Action → specific protocol feedback → corrected factual Question → authored
read-only Work → completed policy read/verification. Actual local configuration remains unchanged,
18 cases still fail and the parent Goal remains active. Existing native correction journal/replay
and correction-exhaustion checks pass. These semantic choices are scripted in provider-free proof;
no new model contact was made after the trial stopped.

Evidence: `next-feedback-red.log`, `next-feedback-final.log` (23 checks, no skips),
`next-feedback-proof.json`. The native fixture setup mistakes (wire alias then required focus)
remain in earlier failure logs. They changed no production behavior or spending authority.

Mypy reported10 diagnostics in existing adapter code outside the changed lines; a shadow baseline
with this fix removed produces the identical diagnostics. No unrelated typing repair was attempted.
Changed admission/test lint and scoped whitespace checks pass.

## Readiness, preservation and cleanup

The previous121-check core proof remains immutable evidence for the runtime tested before this
feedback change. It now rejects the changed source before provider dispatch, as required. The
focused source-bound receipt qualifies this correction; it does not replace the full trial gate.
Refresh full source-bound qualification and exact-case preflight before seeking/using any further
paid authority. Actual model correction, subsequent Work/approval/effect/reassessment and frontend
remain unqualified. No further paid run is open.

Preserved all model responses, emitted schemas, frozen native records, known usage and failed-run
receipts. The owned actual-trial database was compacted and retired after fresh exact OID/client
checks; private model homes retired; original37 database OIDs and authentication unchanged. Foreign
local test/human-live databases were observed and left untouched. No company migration, deployment,
commit or push. Current, journey, decisions, learnings and TODO records reflect this result.

Parent implementation: [Goal pursuit recovery](goal-work-repair-20261112.md).
