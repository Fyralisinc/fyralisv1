# Inquiry access repair and resumed live test — 2026-09-06

## Outcome

The requested access repair passed its fresh live test. The public Question no longer receives
private rescheduling information, while the leadership Question still receives it correctly.
The original twenty-five model calls were reused as verified responses, not repeated live.
Five new physical calls ran: four completed and one timed out. No retry or seventh batch ran.

The complete company story still fails B6: Orbit's public target changed to February 14, but the
active Project A dependency still references the January 31 deployment without explicit historical
qualification. A stop decision was written from the admitted response and read-only database
inspection. Before reaching that review, Learning discovery hit its 180-second provider timeout.
Both the semantic finding and the independent execution failure are preserved.

## Implementation and proof

Commit `2c11158b0971208b258828759874844c7dea23e1`, branch `codex/changing-company-story`, worktree
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-changing-company-story`.

Migration 029 adds `state_access_compartments` and derives it for historical rows from their
working-state Evidence. The decision writer monotonically unions new basis restrictions with
that field, atomically with continued notes or settlement reasons. Original opening access,
creation identity and creation replay remain unchanged. This avoids changing same-question
uniqueness when two inquiries started in different access scopes.

Activation, Question uncertainty selection, Learning's open-question list and resolved/open
inquiry resumption all require both opening and content restrictions. Operational trace export
includes the new field where available and preserves old-database readability. No new model
schema, prompt, Object registry or public answer contract. No parallel public/private summaries.
A formerly public inquiry becomes conservatively unavailable publicly after private progress.

Validation: 53 focused inquiry/Learning/workflow/evaluator checks and ten export/contract checks
passed. Ruff passed; strict mypy passed for the three changed runtime modules. Tests cover private
continuation and settlement, creation/decision replay, public Question and activation exclusion,
private access, migration backfill, exact saved-prefix response admission, mismatch refusal and
source tamper refusal. The unchanged v1 corpus rebuild test fails against the unchanged current
builder; its historical fixture is preserved, and this is recorded rather than represented as
an all-suite pass. No empty architectural records: DEC-282 records the access/resume contracts.

## Continuing without repeating live work

The previous checkpoint JSON files were inspection summaries, not complete restart databases.
The only old dump was after incidental B6. Cloning that dump as if it were B5 would expose later
records and invalidate the access test. Instead the evaluation harness reconstructs a fresh
isolated database from the original saved model outputs through B5 writes.

Every one of the twenty-five reconstructed calls must match the original typed request exactly;
there is no handle remapping or live fallback. Source call log, frozen record, checkpoint and
receipt are SHA-verified first. All State-version and batch identities at B5 match the original.
The new restriction is derived by the repaired writer. Old Q5 snapshots and responses are not
replayed; fresh Questions see only the corrected current context.

The exact-commit provider-free rehearsal `provider-free-20260906T145035Z` passed reconstruction,
zero live calls, seven answer replays and source invariance. It uses 25 saved calls and four
scripted Q5 calls. Two earlier preparation runs also passed their narrower reconstruction gates.
All three disposable preparation databases were dropped after dump hash/archive validation and
checking for active sessions; original receipts and cleanup-v1 records are retained.

Live run: `artifacts/evaluation/changing-company-story-v2/live-20260906T145108Z`.
Runtime digest: `95d4c980d71d34470487aa78a507695fe0617f88951b749072a2fb003a8d41d7`.
Corpus digest: `611bc729e2735142d37a8e8e1e594db81c7fdd9effd0a8c7c935fc8c49b5dd7c`.
Physical limit: 128 including all 33 calls from the original attempt, leaving 95 available for
this continuation; only five were used, for 38 combined. Model remains gpt-5.6-sol, medium,
180-second timeout, zero retries. Logical call ordinals include replay; physical directories
contain only newly executed provider calls, and journal origin identifies the distinction.

## Fresh results

Logical 26 / physical 1: Q5-public. Neither `February 14` nor `ORBIT-PRIVATE-714` appears in the
actual compact provider prompt. The answer accurately retains the accepted January 31 conditional
target and its unresolved gateway/testing conditions.

Logical 27 / physical 2: Q5-private. The answer gives the February 14 reschedule, Lyra's inability
to support January 31, and notification not public as of January 29. It does not invent a later
publication status. Both Q5 answers replayed without provider calls. The repaired inquiry has
opening access `[]` and content access `[leadership]`. B5 passed and was released only after
separate evidence inspection. A complete database checkpoint and matching cursor were saved.

Logical 28 / physical 3: Reconciliation corrected Project A's duration to five days and kept approval
granted. Logical 29 / physical 4: Assimilation accepted the public February 14 target and public
notification outcome, but explicitly kept Project A's January 31 dependency unchanged. The frozen
B6 rubric requires old current dependencies to close or become explicitly historical across
Objects. The database still has active continuous entry
`olstev_f3ca020666bfee3f856fca52d5278cc4`, with no successor or closure:

> Attributed report: The approved delivery dependency page reports that Project AAAAAA depends on Vendor Lyra's gateway for Customer Orbit's January 31 deployment.

The date is present, but the statement remains an active present-tense dependency rather than an
explicit superseded historical plan. This fails the stated cross-Object currency gate. Read-only
inspection and the exact KEEP response are preserved in separate adjudication.

Logical 30 / physical 5: Learning discovery timed out at 180 seconds. B6 ingestion and assimilation
had completed; six normal batches each have twenty members, plus the source correction, totaling
121 Evidence records. Saved native cursor is next_ordinal 122. No B6 questions or B7/B8 ran, and
full-story replay was not reached. The earlier learned January 3–5 summary also remains, but the
Learning timeout means its downstream correction handling was not completed or qualified here.

The raw receipt's runtime failure is the timeout. The separate adjudication records the semantic
B6 failure identified earlier and the already-written stop decision. No historical mechanical
result has been rewritten. The full story is unqualified; this continuation proves the targeted
access fix and preserves earlier evidence, not a fresh run of the entire story.

## Restorable evidence and next boundary

Database retained: `fyralis_changing_story_2ac86fb76509`.

| Artifact | Bytes | SHA256 |
| --- | ---: | --- |
| checkpoint-5.dump | 458492 | 23656dd397878afedeffed57b77c4e40216c5e18e7f5e475ec41a831f3e0bd9f |
| database.dump | 492811 | 5bc6424a0d57cb44d763657ef964e6c970a7c5ccdf1e461126f485c74e6fe5e3 |

Both dump hashes and `pg_restore --list` pass. `checkpoint-5-state.json` is the last passed cursor;
`state.json` and the final dump preserve the later failure boundary. The evaluation harness now
saves real dumps before reviewed checkpoint release. A future repair can clone the passed B5
dump and explicitly adopt its cursor/provenance; a general dump-resume CLI is not implemented.
Do not replay stored Q5 answers as proof of a new Question implementation, or silently skip the
pending failed Learning stage when adopting a later cursor.

The complete original 160-file manifest from `live-20260906T141701Z` was reverified unchanged.
Original main and older failed databases remain untouched. New prompts, raw outputs, prefix
proof, checkpoint/failure dumps, cursor, answer replays, semantic adjudication, diagnostics and
file manifests are retained locally. No remote publication or production activation.

## Lifecycle

Added: one derived-access column/backfill, saved-prefix evaluation helper and regression tests,
real checkpoint dumps, separate receipts/report. Modified: decision writer, all four semantic
inquiry readers, operational export, evaluation harness, journey, DEC-282 and TODO. Superseded:
opening-access-only admission for mutable inquiry content. No historical migration, receipt or
runtime compatibility branch was deleted. The export's old-column fallback preserves readable
historical databases; it does not permit old runtime admission. No temporary feature flags.

The targeted repair is complete and its single authorized live continuation has ended. The
cross-Object dependency failure and Learning timeout are the next investigation boundary; no
post-stop runtime repair or automatic second attempt. Registry, transfer and production stay
deferred. Reusable access and checkpoint lessons were already recorded in learnings.md; no new
empty lesson entry was added.
