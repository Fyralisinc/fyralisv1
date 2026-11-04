# Goal dominant host latency repair — 2026-11-02

## Requirement and outcome

Reduce the complete Goal refresh host operation on the same retained Alpen data and identical
work; preserve fresh authorization, frozen inputs, budgets, publication, recovery and human pauses.
The complete scripted native HTTP/MCP comparison passes: **70.353s → 54.692s,22.26% lower**.

| Complete-operation phase | Before | After |
| --- | ---: | ---: |
| Full native refresh POST host |70.353s|54.692s|
| Three successful Search callbacks |20.688s|12.738s|
| Submission/save/Gap→Next handoff callbacks |23.535s|21.558s|
| Original source reads/batches |14.203s|8.568s|

Callback rows are nested within the full operation; do not add them again. Both sides run actual
independent commits, complete Goal→Gap→Next preparation, Search, original acquisition, submission,
publication and native response/readback. Both execute the same17recorded operations, including
one rejected exact Search, and33complete original pages/positions. Saved answers and entire
released input receipts/config/contexts match by exact JSON equality, without normalization.
Canonical cold comparison independently finds zero differences.

This is the complete core Goal HTTP refresh boundary with a scripted author, SQL timing and
main-thread profiling. It is not a fresh model call, total provider/model wall time, outer app
session/static hosting, browser walkthrough or adjacent focus GET measurement. No inference or
LLM reviewer runs. Main-thread profiler overhead is present; child SQL is independently recorded.
Two controlled local A/B pairs establish this workload's lower host time, not production p95 or a
universal ratio. The first pair before overlap was69.218→61.533s; it exposed Search's remaining
sequential work and is preserved intact under private `round1/`.

## Affected paths and exact change

| Violated requirement | Existing owner and consumers | Final change |
| --- | --- | --- |
| Establish source descriptor visibility without reading its entire history | PostgresRetrieval._load_search_lexicons → ordinary/Goal/exact Source Search compiler | Match descriptors first; LATERAL LIMIT1 freshly checks one qualifying Evidence for each descriptor/version. A plain EXISTS decorrelated into the same costly corpus semi-join and was rejected. Same source labels/order, frames, unknown-source behavior, cutoff, compartments and document rights. Retained five descriptors646ms→3.7ms; visible24-record native source requires one permission check. |
| Evaluate document-level rights as sets before ranking | retrieval.execution._evidence_rows → _lexical_evidence_rows, one active caller | Nominate matching content/title document keys; select exact frozen latest heads and entitlements and principal/group grants; reuse authorized section membership. Shared Evidence keeps ANY authorized active membership. Filter before frequencies/ranking; ordinary source/exact paths retain the canonical function. No global unrelated-head scan, changed rank/cap or character limit. Historical function-body tripwire and native equivalence gate bind duplicated set policy. |
| Canonical inquiry novelty admission must not repeat a whole authorization query per candidate | PostgresInvestigationStore.apply_effects → supporting-inquiry publication and shared native callers | Include complete state/seed/input support in the existing candidate SELECT and use existing fresh union authorization per opening. Exact104-row candidate lists match;316→3SQL per opening. No cross-opening reuse across writes; None-principal legacy contract stays unchanged. |
| Independent embedding-free Goal reads need not wait serially | SemanticLoop._search → concrete PostgresStateStore.search_many and raw Retrieval | One bounded read worker overlaps independent State lookup with raw Retrieval. Initial immutable Object/actor mappings determine seeds. Same principal/snapshot/limits, copied request context, original merge and surfaced-error/journal boundaries, worker drained on success/failure. Exact reads, other modes/Product, embeddings, unsupported readers and publication transactions stay sequential. Pool/model limits unchanged. |

No public DTO/schema, migration, model/prompt, user setting, frontend/browser, persistent cache,
worker scheduler or Learning algorithm change. Shared inquiry admission mechanics retain their
existing policy. Four runtime owners changed; four scoped test modules, one named Make gate and
82nd nonremovable preservation obligation added. All81prior assertions, setup and recipes remain;
fixture-file fingerprints were refreshed only after explicit source/recipe behavior review.

## Executed proof and fail-fast decisions

Five targeted database-native cases and nine pure Event cases pass. They cover source namespace
versions/frozen cutoff/compiler frame equality, current withdrawal→restoration, ordinary exact/
source work, canonical SQL-function document equivalence, principal/group and shared memberships,
frozen heads/revisions, matched-document work bounds, exact inquiry candidates/partial focus,
uncited dependency withdrawal→atomic rollback→same-request correction/replay, true read overlap,
request-context propagation, raw/State failures, worker cleanup and all sequential fallbacks.

Both matched full runs pass, then fresh provider-forbidden cold reads pass. On the owned after
copy, revoke one uncited shared dependency: both complete closures deny, Gap becomes unavailable,
Next rejects access. Restore the exact original rights and fresh-read the exact saved results.
The Next denial currently escapes as `SemanticRunConflict("historical inquiry input is inaccessible")`
instead of mapped GoalNextDenied. This surfaced API-mapping gap is recorded, not weakened or
called a clean HTTP denial contract. Access protection/restoration pass; runtime mapping was not
changed by this latency repair.

Rejected before broad testing:15individual source checks→one batch saved only0.664s; State vector
projection preserved output but caused45million nested-loop comparisons and1.644→11.584s; memory
increases and early raw-rank packing lacked a strong complete-operation gain. No new memory flag,
packing framework or those speculative implementations remain. Read-only component timings were
kept separate from complete measurement. Private harness calibrations (missing JSON header,
runner signature, double budget reservation, invalid dynamic-cap assertion) are preserved with
failures; final same static allocation guard and native eligibility remain enforced. Early failed
startup rows differ between copies, but no company Evidence/State changed; final complete released
inputs/answers, native choices and pages are exact across the matched pair.

Public contract snapshot,82preservation mappings and scoped whitespace checks pass. Runtime
source has zero targeted type findings; its preexisting Ruff findings remain. The new dynamic
mock test harness emits20strict typing findings when checked separately; project Mypy targets
package `fyralis`, and no package gate is claimed to check those mocks. No unrelated whole-suite
or Learning-audit green claim is made.

## Custody, lifecycle and remaining gaps

One consistent pg_dump of the existing pilot fed the before copy; the analyzed idle before copy
fed the after template before any operation. Original owners/SQL ACLs were retained. Source
original/pilot OIDs603662453/608569204remain. Owned comparison OIDs609889167/609983061were checked
with zero clients, normally dropped and independently found absent. The5,929,242,764-byte seed
dump was removed after compact successful/failure/model/tool/cold receipts; full database restore
is no longer retained. Free space at retirement:41,943,576,576bytes. No client was forced off by
our helper; standard CREATE DATABASE handled background maintenance. No company copy remains.

Two source-fixture names/OIDs have final independent absence receipts. Five admission/Search
empty fixtures completed standard exact-OID/zero-client/drop/absence teardown, but their historical
identifiers were not archived; an independent final identity audit cannot be claimed for them.
This documentation gap is preserved rather than inventing a custody receipt or rerunning cases
for count confidence.

All102older ledger files match the prior recorded pins; no old grant/unknown hold was reset.
Alpen's pause hash remains unchanged; no new batches, real provider calls, automatic Learning/
Work, employee contact or reviewer. Source/test bytes match frozen after03. Dirty consolidated
work remains; no branch, merge, commit, running-app restart or serving promotion was made.

Remaining54.692s host is still material. Recorded prose retains its known marketing-versus-research
channel error; output equality does not establish accuracy or fix that wording. Live-model quality,
interactive total latency, broad semantic reliability and production readiness are separate gates.
No temporary compatibility architecture or new agreed deferral requires a TODO edit. Removed now:
source-history scans, native candidate scalar fanout, lexical per-section authorization repetition
and eligible sequential Goal reads. Preserved: complete rights/body/version checks, canonical
function/legacy None contract, frozen history, fences, budgets, atomic publication and recovery.

Current/Journey and material Decisions/Learnings updated; TODO unchanged for the reason above.
[Compact proof](../../artifacts/goal-dominant-latency-repair-20261102/proof-summary.json).
Private evidence: `~/.local/share/fyralis/qualifications/goal-dominant-latency-repair-20261102-01/`.
