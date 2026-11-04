# Outcome source-to-feedback canary — 2026-09-17

Status: **synthetic live story passed with operator-assisted recovery; semantic merge gate met**. Candidate branch
`codex/outcome-feedback`, starting HEAD `1eac9f68`. No company database changes.

## What executed

The scripted production-service story passed through source discovery/identity/State/Goal,
Gap/Search, Next, no-model acceptance, attributed HTTP observation, injected post-commit crash,
no-call recovery, three-layer assessment, feedback Gap/Next, attributed correction, reopening,
immutable assessment history and no-call replay. Final scripted run used 15 simulated calls.
Ten focused provider tests and one source integration regression passed. Architecture/public
contracts and changed-file lint/format checks pass. No broad suite was run.

Live original source ingestion and Gap/Search completed. The initial Next then proposed
“Establish whether the self-service deployment workflow was rolled out…” as a new Goal while
claiming inquiry reuse. This is a factual Question, not an independently tracked operating outcome.
The canary rejected it before acceptance. We did not weaken the Action fixture gate or accept it.

Active Next guidance/schema descriptions now use `goal-next-v6`, distinguishing Questions from
Goals and future outcome checks from prerequisites for feasible prospective work. All four active
version references were updated. No heuristic classifier, schema migration or new abstraction.
Live retry reused the initial database, ingestion and Gap with no repeated model calls; Search
completed, but its answer call failed with HTTP 503. A further explicit retry lost its response
stream. No final v6 answer exists. Runtime prompt line wrapping was cleaned afterward; final
hashes are in the review artifact and have no live semantic qualification.

## Usage and limits

Eight physical calls were attempted; six reported usage: **175,886 input, 71,808 cached input,
6,950 output**. Cached tokens are included in reported input. Calls seven and eight returned no
usage; these totals are a lower bound, not an assertion of zero provider work on those attempts.
The user approved raising the input threshold from 240,000 to 500,000. The hard limit remains 16;
a later request for 20 is unanswered at closeout. We stopped for repeated provider failures,
not exhaustion. No background retry or extra paid campaign is running.

Batch capacity remains 20; each of three isolated source phases contains one item. Learning at
five batches is not due. This is a synthetic single-story canary, not full-company, width-20,
Learning or production qualification. The candidate intentionally differs from local-main
prompt/runtime bytes; both hashes are retained in each attempt.

## Preserved evidence and continuation

- `artifacts/goal-outcome-story-scripted-20260917-01/`: harness model-version failure.
- `...scripted-20260917-02/`: future fixture clock conflicted with real worker leases.
- `...scripted-20260917-03/` and `...-04/`: passing historical July/August fixture.
- `...live-20260917-01/`: semantic classification failure; immutable original result.
- `...live-20260917-02/`: v6 continuation and HTTP 503 failure.
- `...live-20260917-03/`: disconnected-stream failure.
- `artifacts/goal-outcome-story-review-20260917-01/review.json`: separate adjudication.

The live directories share the same disposable local database. Resume with `--resume-from`
pointing at live-03 and a fresh receipt directory; this carries cumulative usage, uses the saved
DB and a new Next command while preserving failed receipts. The current runner retains the
16-call cap. Do not raise it without approval. Live observation/evaluation/correction stages
remain unexecuted. Review their semantics before any merge.

## Lifecycle and records

Added the scenario, bounded runner, review/report and migration preparation runbook. Modified
the source fixture helper, scripted models and active Next prompt producers/consumers. Retired
v5 as the active prompt profile; preserved every historical migration, receipt and old run.
No storage/configuration/scheduler changes or compatibility layer. Current/journey, plan and
decisions record the failure and narrow repair; learnings records fixture clock coherence.
Existing outcome follow-on TODOs remain unchanged because no new subsystem was deferred.

Company migration instructions are prepared in
[the runbook](../runbooks/outcome-feedback-migration.md); application remains unperformed.

## Further authorized continuation — 2026-09-17

On “continue,” resumed from live-03 into live-04 with the same 16-call / 500,000-input limits.
Calls nine/ten returned; Next proposed inquiry reuse as Action and omitted both expectation and
exemption. Admission rejected it as `protocol_correction_exhausted`; no acceptance occurred.
Both supplied schema and prompt allowed Questions, so no missing Question branch was found.

Saved-request inspection found no assessment time in the Next question, while this fixture's
selected work is scheduled for the following day. The production question now includes the
application clock time and freezes it with the original request; active Next profile is v7.
This repairs an evidenced temporal-context omission; it does not prove that omission alone
caused the model's wrong classification. Eleven focused provider/replay tests pass, including
a clock advance after preparation. No additional abstraction, schema or migration was added.

The v7 retry in live-05 was rejected with “Selected model is at capacity.” We stopped without
changing model or retrying again. Cumulative **11 attempted calls; eight usage reports; 208,237
input, 78,464 cached input, 8,171 output**. Calls 7, 8 and 11 returned no usage. Merge remains
blocked; no company DB changes. Resume from live-05 to preserve cumulative accounting and
reuse source/Gap. The original 16-call cap still applies; requested extensions are unapproved.
New adjudication: `artifacts/goal-outcome-story-review-20260917-02/review.json`.

## Retry, recovered review and real ingestion defect — 2026-09-17

**Current verdict: Next passes live; complete live source-to-feedback flow still fails its gate.**
The user approved 24 calls with the 500,000-input threshold. Live-06 returned a valid v7 Action:
carry out the selected authorized rollout tomorrow, with conditional parent benefit and the
20-opportunity observation horizon. It preserved the distinction between recorded absence and
nonoccurrence. Acceptance froze that expectation without a model call.

Outcome ingestion calls 14/15 exceeded 90 seconds, and call 16 exceeded an announced 180-second
qualification deadline. The native review had 15–23 affected-answer comparisons. One attempt
(live-07) had already settled all 15 reviews before terminal timeout. The one-off artifact adapter
replayed its exact packets and digest through StateReviewSession with zero model calls; it is
operator recovery, not a production retry path. Normal admission then used call 17 for repair.

**Correction to intermediate progress:** State publication did not succeed. The saved batch
was acknowledged but `failed_terminal` / `semantic_repair_exhausted`, with no object_state_receipt.
The harness had only asserted acknowledgement, which is also valid for terminal failures. The
run was interrupted at call 21 when this was detected. The draft review's settlement and injected
`after_state_commit` callback did not establish a successful State write.

Root cause: append_goal_report omitted source_created_at. Existing State had dated support;
revision using only the human report failed object_state_ambiguous_time. The repair prompt did
not repair that missing source metadata and could not legitimately invent it. The human-report
helper now stamps new authored reports with server-known publication time, preserving original
timestamps on replay under the ledger command lock. Legacy nulls remain null; historical Evidence
is never rewritten. This is report publication time, not inferred business-event time.

The fixture now revises dated existing State rather than only adding a new answer, and the
canary requires complete ingestion status. Ten initial focused checks passed, plus an added
legacy-null replay case. The strengthened complete scripted story passes (15 simulated calls).
Changed-file lint/format, targeted typing, architecture and contract checks pass. No broad suite.

Outcome evaluation in live-09 still correctly read original audit Evidence: reported execution
completed, immediate effect supported (24 to 6 days), parent benefit not supported (18 percent
conversion unchanged), no invented alternative cause or universal causal conclusion. It explicitly
warned that semantic processing was incomplete. Preserve this as original-Evidence assessment
proof, not successful State ingestion or completed feedback/correction proof.

Cumulative: **21 attempts, 14 usage reports, 303,706 input / 78,464 cached input / 11,882 output**.
Calls 7, 8, 11, 14, 15, 16 and interrupted 21 have no usage; actual consumption is higher than
reported. Three authorized calls remain. Completing with a new timestamped report needs roughly
ten calls; requested 32 total / 750,000 reported input remains pending. No further calls running.

Resume must explicitly submit a fresh timestamped report with current assessment-head pins and
new command IDs, retaining the original failed report and all previous assessments. Do not blindly
rerun the old report: exact replay deliberately preserves its missing timestamp. Checkpoint reuse
can retain accepted Next and original ingestion. Final correction history must include the prior
assessment as well as the new evaluation/revision; do not force a two-entry count by deleting it.

Evidence: live-06 through live-09; scripted-05 (zero-call complete lineage replay) and scripted-06
(stronger fresh full flow); recovery-01 (manual adapter/receipt); review-03 (new adjudication).
No merge, deployment or company DB migration. The recovery adapter is retained only as an artifact;
no production recovery subsystem or compatibility flag was added. Existing outcome follow-on
TODOs remain unchanged. Current/journey, decisions, learnings and plan document these findings.

## Expanded continuation and two boundary repairs

The user approved continued work with an expanded budget. This continuation uses 32 cumulative
physical calls and a 750,000 reported-input-token threshold, with a 300-second qualification-only
provider deadline. Seven earlier attempts lack usage reports, so totals remain lower bounds.
Batch capacity remains 20; Learning still waits for five completed batches.

The new timestamped republication is explicitly the same audit, not independent corroboration.
Call 22 completed native review, but its two inquiry resolutions omitted durability. The reduced
repair request still advertised Goal tools, and schema generation crashed before transport because
it no longer contained State targets. A diagnostic database copy reproduced the exact exception
with transport prohibited. The existing compact-repair filter now excludes Goal lookup/update.
Its eligibility already excludes Goal calls; valid Goal siblings remain frozen.

Operator recovery copied the disposable database and replayed the saved native output through
production admission. Original database `fyralis_outcome_story_44162c6d40d4` and its failed attempts
remain intact. Recovery database `fyralis_outcome_story_recovery_0917` is explicitly modified for
this diagnostic recovery; this is not proof of automatic retry or uninterrupted execution.
Call 23 repaired only the two inquiry decisions. The recovered source batch is complete with
canonical State and inquiry receipts. See `goal-outcome-story-recovery-20260917-02/` and
`goal-outcome-story-live-20260917-11/`.

Resolution then exposed an authorization bug: historical feedback required its original inquiry
to remain open and unchanged. The existing historical mode now reaches inquiry authorization,
which checks current compartment restrictions and original Evidence access at the saved snapshot.
Current releases still require current inquiry equality. Store conflicts are normalized at the
semantic boundary so changed freshness is reported as historical rather than an HTTP 500.
No persistence, migration, production configuration or new abstraction was added.

Three reduced-repair tests and nine inquiry/history/outcome-service tests passed. Changed-source
mypy, lint/format, architecture and public contract checks passed. Diagnostic HTTP failures in
live12–15 occurred before transport and consumed no model calls. Live16 passed three-layer
assessment and feedback Gap/Next: deployment improvement supported, conversion improvement not
supported in the measured episode, no universal causal conclusion, and reuse of the factual
causal inquiry. Correction and final history/replay checks were still running at this entry.

Call 30 completed correction ingestion normally, with five canonical State revisions. Inspection
confirms the withdrawn rollout/6-day/100-opportunity claims are now unknown, preserving baseline,
prospective target and uncertainty about actual occurrence. It required two review stages and an
amendment over 32 review items; that single call reported 259,392 input / 6,457 output tokens.
The cumulative total is 30 physical calls, 857,654 reported input (427,648 cached), 29,203 output.
The between-call threshold cannot cap an in-flight provider conversation; it blocked final
reassessment before call 31. Seven prior calls still have unknown usage. Requested approval for
1,000,000 reported input while retaining 32 physical calls. Final reassessment/reopening/history
remain unqualified at this entry; no merge or company migration.

The budget-blocked assessment is preserved as failed. A continuation must use a new explicit
assessment command, not overwrite/retry its frozen terminal receipt. The harness accepts that
command in its saved continuation and counts completed assessment history separately from retained
failed attempts. All original failures and database copies remain preserved. No temporary runtime
path was introduced; removed unrelated Goal tools only from compact State/inquiry repairs.

## Final result — semantic gate passed

After explicit approval of the 1,000,000-input threshold, calls 31–32 completed the final assessment
using original Evidence Search. Execution is unknown; immediate and parent effects are inconclusive;
the expectation reopens unchanged. The corrected State also rejected the causal inquiry whose
premise was withdrawn. Three completed assessments remain (including the earlier incomplete-State
assessment), plus the budget-blocked failed attempt. Earlier answers are unchanged/historical.
Exact-command replay used zero additional model calls. Manual review passed in
`artifacts/goal-outcome-story-review-20260917-05/review.json`; live17 contains final receipts.
The scripted08 full story and 12 focused tests passed; static checks passed.

Final campaign totals: **32 physical calls; 891,133 reported input tokens, including 427,648 cached;
30,974 output tokens**. Seven earlier attempts still have unknown usage. No further paid calls.
These are provider-reported model totals, not Codex task usage or dollar charges. The final two
calls used 33,479 input tokens. The earlier 750,000 threshold was crossed inside call 30 and then
blocked subsequent transport until the user raised it; a between-call threshold is not a hard
in-flight token ceiling.

The semantic gate is met for this one synthetic story, including real discovery/binding and
Evidence Search. Audit ingestion needed explicit operator-assisted recovery in a database copy;
correction ingestion completed normally. Saved failures still produce honest incomplete-coverage
warnings. This does not prove uninterrupted automatic recovery, broader company quality, Learning,
deployment or production operation. Company migration remains prepared only. Removed unrelated
Goal tools from compact repairs; preserved all original databases, failed receipts and assessment
history. No temporary compatibility path or new subsystem remains to clean up. Existing automatic
outcome evaluation and experience-indexing deferrals remain unchanged.
