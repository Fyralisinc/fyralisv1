# Goal → Gap → Next backend — 2026-09-16

Implemented on `codex/goal-gap-next`, based on `f3b3323f`. Backend mechanics pass focused,
provider-free integration checks. **Live semantic qualification is incomplete.** The last live
answer chose the correct Question branch but overstated absence of a recorded launch as proof
that no launch occurred. The final `goal-next-v4` guidance addresses this; it has not had a live
rerun. This is not a production-readiness or full source-to-recovery claim.

No merge, deployment, company-database migration, ingestion rerun, parallel agent, UI, action
executor or automatic Next worker was used. Existing dirty files, company databases and prior
artifacts were preserved. The new migration ran only in disposable test databases. Prepared
canary databases and failed receipts remain available.

## Delivered behavior

An authorized caller can resolve one Question, Action recommendation or Goal proposal from an
active Goal and its current caller-scoped Gap. The resolver uses ordinary QA, authorized State,
Evidence Search, investigation discovery and a bounded related-Goal catalog. It preserves
ability versus availability/access/permission, and distinguishes owner-choice Questions from
factual inquiries. These are semantic instructions, not guarantees that every model answer is good.

The typed result admits only issued references. Recommendation Evidence must also be cited in
released answer segments. Referenced work/capability State must have a declared answer basis;
a capability reference must actually be a rated entry. Ordinary QA and Gap omit the new branch.
Next includes only the current Goal head in its own history projection; ordinary history remains
unchanged. The full prior Gap and related-Goal support are retained for authorization.

`ready`, `no_next` and `insufficient_context` are distinct. A missing/stale Gap or inactive Goal
stops resolution before inference. `no_next` never marks a Goal achieved or closes it.

One operational receipt table freezes inputs before inference and saves the released answer.
Exact command retries reuse that request. Changed command parameters conflict. GET never calls
the model. Completed retries reauthorize the full input closure, including uncited private inputs,
and identify a historical recommendation when its dependencies move. Revoked access withholds it.
A completed semantic journal can recover an interrupted application release without another call.
An indeterminate provider outcome is surfaced and is not automatically retried. A running request
whose provider outcome cannot be established remains inspectable; the API does not guess that it
is safe to repeat work. There is no new lease worker or automatic recovery campaign.

Explicit acceptance uses the saved proposal digest and exact Goal/assessment pins:

- A factual Question enters the existing Investigation admission/reuse rules. The complete input
  closure is retained; if it exceeds the existing eight-source seed contract, admission rejects
  instead of truncating private influences. Inquiry permission is separate from inference permission.
- An owner-choice Question remains a decision request. It creates no factual inquiry or new intent.
- A new Goal uses the existing authenticated, owner-specific declaration service. Its original
  human declaration Evidence, canonical Goal, parent/Gap/Next origin and acceptance receipt commit
  together. A failed origin transaction cannot leave an orphaned child. Normal declaration labels
  retain the caller's scope; named-document-only inputs that those labels cannot represent reject.
- An existing Goal is referenced without creating, reparenting or adopting it again.
- An Action is explicitly `recommendation_only`. Acceptance does not execute work, assign a person,
  submit an external request or create a business task.

Destination writes use short serializable transactions, existing publication/State/inquiry fences,
exact Gap generation/assessment checks and authorized change visibility. Busy fences return a
conflict rather than introduce a competing blocking lock order. No inference occurs inside the
transaction. Each run has one acceptance destination; acceptance commands are unique per principal.
Canonical destination commit is separate from Gap follow-up. A durable `followup_pending` flag
survives enqueue failure, and explicit acceptance replay completes idempotent follow-up. The host
must authorize the existing Gap refresh path and run its existing worker to perform reassessment.
Parent/child lifecycle remains independent. There is no recursive Goal planning call.

## HTTP and host wiring

The mounted authenticated Goal API now exposes:

| Route | Behavior |
| --- | --- |
| `POST /goals/{id}/next/resolve` | Resolve or recover an exact command |
| `GET /goals/{id}/next/runs/{run_id}` | Inspect a saved run; no inference |
| `POST /goals/{id}/next/runs/{run_id}/accept` | Explicitly accept the saved proposal |

Resolve body:

```json
{
  "command_id": "next-001",
  "expected_goal_version_id": "<current-version>",
  "expected_gap_assessment_id": "<current-assessment>"
}
```

Acceptance supplies a new `command_id`, the same expected pins and the returned `proposal_digest`.
It cannot supply edited model output, a principal, compartments or an owner grant. Responses expose
run identity/status, Goal/assessment pins, freshness, released answer, proposal digest and any
acceptance/follow-up receipt. In-progress work returns 202; failed/indeterminate execution returns
a safe failed result with its run identity. Stale acceptance conflicts instead of spending again.

`RuntimeApplication.goal_next` is composed with separate `goal_next_authorizer` and
`goal_next_inquiry_authorizer`, both denied by default. Goal ratification still uses
`goal_declaration_authorizer`. `GoalHostPolicy` exposes `next_owner_object_ids` and
`next_inquiry_owner_object_ids`. `scripts/run_current.py serve-goals` accepts corresponding
`--next-owner-object-id` and `--next-inquiry-owner-object-id` options. Existing declaration and
Gap-refresh owner options remain independent; Next does not silently grant them.

## Proof and limits

Focused PostgreSQL/backend checks cover real Search and release, no-call replay, authorization
before inference, unassessed/stale inputs, uncited recommendation-basis rejection, durable resolve,
HTTP authentication, inquiry creation/reuse, duplicate/concurrent acceptance, owner-choice and
Action boundaries, `no_next`, `insufficient_context`, declaration denial and atomic child rollback,
child origin, follow-up retry, existing-Goal reuse, cross-principal denial, unchanged Gap text with
a new assessment, private uncited input declassification denial/revocation, and authorized versus
private availability changes. The inquiry created by Next can be linked into a later Gap and
receive an idempotent human factual reply through the existing clarification service. That reply
check proves original Evidence admission, not a new live assimilation/resolution campaign.

A 19-case Next backend selection passed; the final inquiry-reply and indeterminate-result checks
passed separately. The existing host/Gap HTTP and provider selection passed 73 checks; the shared
Gap inquiry/change-visibility regression selection passed seven. Final provider/static results and
candidate hashes are recorded in `artifacts/goal-next-verification-20260916-01/`.
No broad/full test suite was run. Capability scoring/recalibration and source ingestion were not
rerun. The State-version fence is shared across metadata/statement changes, but this change does
not claim a new live confidence-only capability correction qualification.

Twelve prepared semantic stories are frozen in `fyralis_evaluation/goals/next_cases.py`. They are
an evaluation inventory, not twelve passing live cases. Canonical reuse is proved by the database
integration fixtures; a story merely mentioning an existing Goal is not proof of canonical reuse.
The canary records a type check separately from pending semantic review. Type labels and successful
release do not establish that all factual language is supported.

### Live screen and token accounting

The announced allowance was six physical calls, a 120,000 reported-input-token threshold,
600,000 input bytes and 90 seconds per call. No additional calls were made after it was exhausted.
Prepared synthetic Goal/Gap cases used the real QA/Search/release path, not source ingestion.
The manifest pins batch size **20**; no batch was ingested and the five-batch Learning cadence was
unchanged. Consequently these numbers are Next reasoning costs, not a complete ingestion run.

| Receipt | Profile/result | Calls | Input tokens | Output tokens | Reasoning tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| live-01 | Harness constructor mismatch; stopped before provider/database | 0 | 0 | 0 | 0 |
| live-02 | v1: discovery incorrectly returned as Action | 2 | 29,541 | 1,091 | 526 |
| live-03 | v2: same Question/Action boundary failure | 2 | 29,805 | 1,149 | 481 |
| live-04 | v3: Question type and no-call replay pass; factual overstatement on review | 2 | 29,978 | 1,154 | 519 |
| **Total** | **v4 correction not live-rerun** | **6** | **89,324** | **3,394** | **1,526** |

Cached input tokens were zero. Reasoning is the provider-reported output breakdown, not an extra
amount to add to output tokens. Each attempt used one Search expansion and an answer call; exact
replay used zero. The final attempt consumed 29,978 input tokens. No percentage efficiency gain
is claimed without an equivalent baseline. There is no planning pre-call, candidate-by-candidate
query loop, capability backfill or recursive planner.

All four original live bundles are immutable. The later grounding finding is in the separate
`artifacts/goal-next-core-review-20260916-01/review.json`; it does not rewrite the type-check receipt.
The first live usefulness screen was narrower than the planned multi-case semantic gate. Backend
work proceeded after that narrow result; later review found the grounding defect. **G1 semantic
quality therefore remains open**, despite the passing mechanical/backend checks. Do not promote
this branch based on the earlier successful type check. Live Action, Goal, owner-choice and reuse
quality, diverse factual accuracy, final v4 behavior and full source-to-recovery remain unproven.

## Replacement and cleanup account

| Category | Added/modified | Retired/deleted | Preserved |
| --- | --- | --- | --- |
| Runtime | Typed Next profile, resolver/acceptance, composition and existing HTTP host | Duplicate inquiry-opening body and private change-visibility method replaced by shared concrete helpers | QA, Goal, Gap, State, Learning and Investigation authority |
| Contracts | Next context/result/requests/receipts and generated public snapshot | No old public contract removed | Ordinary optional fields omitted when unused |
| Storage | Operational runs and immutable child origins in migration 050; manifest updated | No historical migration edited | Existing canonical ledgers and failed databases |
| Configuration | Separate host-owned spending/inquiry grants and CLI owner allowlists | No legacy flag or temporary dual path | Default denial, batch setting and Learning cadence |
| Tests/proof | Focused integration/wire checks, frozen stories and immutable receipts | No historical tests or receipts removed | Prior live failures and preexisting user artifacts |
| Documentation | Plan status, this report, current/journey, decision and reusable lessons | No history erased | Existing user edits and earlier proof limits |

No temporary compatibility branch, duplicate writer, latest-Next projection, new scheduler or
business-work adapter remains to remove. No UI, action executor or automatic Next scheduling was
built: these are the approved V1 boundary. `todo.md` does not need an empty edit; no new user-agreed
functional deferral was made. The unfinished semantic qualification is recorded above and in the
current-position records as a release blocker, rather than represented as completed work.

Failures during development included a missing migration-manifest entry and test-harness API/
context-selection mistakes; these were corrected before the focused checks passed. A revoked
named-document input originally surfaced a retrieval exception; the Next read boundary now
withholds it as a denied saved input. The meaningful semantic failures and their exact requests,
outputs and corrective prompt versions are retained in the live bundles and separate review.
