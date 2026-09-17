# Outcome source-to-feedback canary — 2026-09-17

Status: **live qualification incomplete; merge gate not met**. Candidate branch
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
