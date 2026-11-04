# Assimilation latency repair — 2026-09-21

## 2026-09-23 — Direct State/Goal decision output

The user chose to remove the per-source review structure, not merely make it sparse.
The current native, ordinary and rebased generation schemas now ask for direct canonical
`response.objects` State operations, `response.goal_updates`, and compact
`no_change_evidence_handles`. They omit `source_reviews`, comparison prose,
Evidence-only candidates and per-trigger `goal_assessments`. Prompt guidance and
version v123 state that contract. Historical source-review and Goal-assessment
receipts remain readable for replay. The host still validates issued references,
current-trigger Evidence basis, State/Goal admission, authorization, coverage and
publication; it does not demand explanatory text for no-change decisions.

Lifecycle: added direct schema/guidance and direct amendment tests; modified the
native/ordinary/rebased schemas, native prompt, staging repair/read diagnostics, Goal parsing
and the prompt version. Superseded per-source model-authored review rows and Goal
assessment rows in current generation; retired neither historical reader nor
stored receipts. Preserved identity, Search, Investigation, canonical State/Goal
operations, persistence, migrations, configuration and the paused Alpen databases.
No new migration, flag, provider or background worker. The historical reader is
owned by `question_review.normalize` and `goal_wire.parse_assessed`; remove it only
after saved receipt/recovery replay no longer needs it. Current runtime producers
and consumers were searched across provider, workspace, Goal wire, staging and
scripts. A new frozen live comparison must establish semantic parity and latency;
provider-free tests alone cannot establish a speedup or authorize Alpen resume.

Live qualification update: a frozen GPT-6 Sol/medium batch-four pair with
identical legacy identity handling completed 22 routes in both arms. Direct
output took 284.60s versus 349.45s, but it omitted two source-established UI
project identities and their State plus Aaron's security-review State and
continuing Goal. The initial rendered prompt stayed about 138.8K characters;
fewer conversation tokens and turns, not envelope shrinkage, explain the
observed single-pair saving. The semantic gate failed. Preserve the isolated
clones/receipts, stop the larger comparison, keep Alpen v114 paused and treat
v123 as an unqualified local candidate. See
`docs/reports/alpen-direct-decision-live-screen-20260923.md`.

## 2026-09-23 — Historical sparse native review experiment, superseded

The artifact-ledger experiment failed because it kept the full per-source reasoning task and
added another repair dialect. Keep the existing canonical candidate shape, identity tools,
State/Goal admission and publication. Let the native model emit `source_reviews` only for
material State changes or explicit Evidence-only uncertainty; it names every remaining trigger
in the existing `no_change_evidence_handles` field. The host checks exact trigger-set coverage,
rejects duplicate and foreign handles, and derives no-State accounting from explicit
Evidence-only rows. Existing full source reviews remain readable for historical receipts.
The canonical compiler's historical redundant no-change label on an executed change remains
readable; active guidance asks for one representation per source.
Suppress same-session whole-draft reads after rejection; exact source-row reads and full reads
after durable recovery remain available. This is an output/workload hypothesis, not yet a
latency or semantic-quality result.

Lifecycle inventory: add sparse-accounting and draft-read regression tests; modify the native
review guidance/schema/normalizer, prompt version and review tool response. Supersede full
per-trigger model-authored review rows in the active prompt. Preserve the canonical State/Goal
wire, all admission/persistence paths, the v114 paused database, v116-v118 failed clones and
their receipts, and old full-review responses for replay. Retire no active schema or migration;
there is no new flag, dual-write path, background worker or provider. The historical full-row
reader is owned by `question_review.normalize`; remove it only after all replay consumers have
versioned fixtures and no saved historical receipt needs direct reading. No migration or public
API change. Check active provider, coordinator, evaluation, test and documentation consumers
before closing.

Gate the executable core on exact source coverage, unchanged-route accounting, multi-source
citations, canonical State/Goal admission, rejected-draft correction and fenced recovery.
Then run a single matched 22-Evidence batch on an isolated clone with the same Codex CLI,
`gpt-5.6-sol` medium, 1,200-second timeout and preserved preflight membership. A useful
strict twofold signal requires under 249 seconds for this batch and no material State/Goal
regression. If it passes, obtain the v115 without-ledger/on-demand-identity control and a
five-batch 88-Evidence comparison; full qualification requires under 1,680 seconds for the
five batches with exact routes and acceptable semantic quality. Keep production and its monitor
paused. If the first gate fails, preserve artifacts and redesign the pre-stage workload before
spending on a larger run.

The v119 canary completed the matched 22 records semantically in 354.0 CLI seconds, with
15 source reviews, 17 candidates, seven explicit no-change handles, 11 State effects and three
Goals. It failed the 249-second twofold signal. A v115 control on the same checkpoint reached
its first stage at 197 seconds but omitted all Goals because it left named people unresolved;
after repeated ambiguous-`bridge` repairs and full-draft reads, it was stopped at 419.7
seconds with no publication. These are different model trajectories, not an isolated estimate
of the sparse contract's effect. Both clone databases, preflights and call logs remain intact.
The next bounded test makes source-grounded named-person creation explicit while retaining
host collision checks, and keeps the targeted repair guidance. A separate v121 tool-boundary
change redistributes the old maximum of 64 identity name queries across at most 12 sources
and 12 names per source; it addresses observed 11-name and 10-source validation failures
without raising the total query budget. No schema, migration, provider or production run changes.

Closeout: the v115 control eventually completed after an interrupted snapshot, in 439.3
database seconds with seven State effects and no Goals. v119 sparse completed in 366.4
seconds with 11 State effects and three Goals; v120 sparse plus named-person guidance took
427.1 seconds with 12 State effects and four Goals. Both missed the <249-second gate, so no
five-batch live promotion or production continuation followed. The sparse wire and
named-person guidance were removed from the active v122 checkout. Retain only bounded
identity lookup, compact same-session draft feedback and ambiguity text diagnostics as
focused repairs, without claiming twofold throughput. The report
`docs/reports/alpen-native-latency-repair-qualification-20260923.md` holds receipts and
the proof boundary. Revisit pre-stage work only under a new measured plan; the >2x target
remains unresolved.

## 2026-09-23 — Artifact-aware native semantic transaction

The paused v114 five-batch series spent 3,359.5 seconds on 88 Evidence records; 3,291.4
seconds were inside the native CLI conversation and only 293.6 seconds were measured MCP
execution. The next repair keeps one native CLI session and the existing trusted identity,
Retrieval, State, Goal, Investigation, admission and publication services. The first executable
core is an explicit compact per-Evidence semantic ledger, expanded by the host into the current
canonical staging envelope and checked by its existing validators. Presentation may group only
sections already in the frozen batch under their authorized document/revision; every Evidence
handle, source order, citation and material uncertainty remains explicit. A complete transcript
outside the batch is not pulled in. Identity acceptance must expose any newly relevant State or
Goal context before final semantic judgment; an incomplete preview cannot authorize no-change
or State publication.

Lifecycle inventory: add the small ledger compiler and its focused tests; modify the native
prompt, shared source projection and staged-review adapter only after the core gate; supersede
verbose model-authored structural boilerplate and whole-envelope repair where the ledger is
qualified. Keep historical native prompt contracts and all v114 databases/calls/receipts for
replay. Retire the unqualified rebased runtime only after a replacement passes its existing
semantic/replay obligations and an active-consumer scan. Do not add canonical schemas,
migrations, background workers, a second provider, model downgrade or permanent feature flag.
Version all new prompt/qualification artifacts. Existing preflight remains frozen; any later
cross-batch repacking needs its own preflight and quality gate.

Gate the compiler on exact trigger coverage, grouped dispositions, multi-source citations,
Goal independence, unissued-handle rejection, canonical staging, current-context refresh and
interruption/replay. Qualify native live behavior on isolated matched pre-batch clones before
changing bulk execution. The five matched batches must complete in less than 1,680 seconds
combined for a strict twofold end-to-end improvement, with no material State/Goal/identity or
source-accounting regression. Compare cached/uncached input, output and repair rounds. Keep
the operator-paused v114 run and monitor paused until a separately authorized continuation.

The first isolated v116 batch-four gate **failed latency**: 885.8 seconds versus the v114
matched 497.5 seconds, despite semantic completion (eight State effects, one Goal, zero partials).
The native transcript had 15 MCP calls and 24,983 output tokens versus 13 and 12,383 in v114.
The first ledger omitted two required no-change reasons; subsequent repairs attempted compact
State candidate and Investigation-group edits that the host rejected, multiplying full-context
model continuations. Preserve the v116 database, preflight, receipt and calls. v117 adds only
the targeted ledger, candidate and Investigation repair shapes evidenced by that trace and
retains the same model, source order, admission and publication. Its fresh one-batch gate is
isolated; a timeout or semantic/latency failure blocks bulk use. Further redesign must be
driven by its trace, not by a claim that initial-prompt compaction alone solves inference time.

The v117 isolated batch-four gate also **failed latency** at about 587 seconds, with 18 tool
calls and 15,684 output tokens. It removed the v116 repair-shape errors but repeatedly used
ambiguous `bridge` language in proposed State; its owner fields were already issued handles.
Canonical language grounding rejected the unresolved referent. Its first
full proposal arrived at 367 seconds, so eliminating the later repairs alone cannot guarantee
the strict 249-second batch-four target. v118 makes the post-identity staging schema current
and restricts State candidate owners to issued writable Object handles; no caller can turn an
Object name into a write target by model assertion. The isolated v118 batch-four gate **failed**
with `CodexCliTimeout` at 400 seconds before any State stage. The saved stream records six
tools: two Object lookups, identity, Search and two Investigation lookups. The 53K-character
initial prompt reduction came almost entirely from the separate on-demand identity change;
the ledger added staging guidance and barely shortened its first semantic proposal. The
required end-to-end latency gain did not occur. The experimental ledger compiler, schema, prompt and tests
were removed from active runtime; the v115 native prompt contract and canonical staging remain.
All three isolated databases, preflights and call artifacts are preserved. Bulk use is blocked;
the operator-paused v114 database and monitor remain paused. See the
[qualification report](../reports/alpen-artifact-ledger-qualification-20260923.md).
The [root-cause audit](../reports/alpen-artifact-ledger-root-cause-20260923.md) shows that the
first State stages across the five baseline batches already consumed 2,656.3 seconds, above
the strict 1,680-second five-batch target. Repair-only changes cannot meet that target;
future work must reduce pre-stage semantic workload and prove quality on frozen records.

## 2026-09-23 — Deliver identity candidates on demand

The saved v114 21-record initial prompt carried 480 distinct Object cards: 45,266
characters of cards plus 8,970 characters of per-source references. Every source
hit the 64-candidate delivery cap. Stop delivering that broad lexical page in
initial shared-batch prompts. Keep source packets, prior bindings, Evidence and
trusted identity validation; mark initial candidate coverage incomplete. Issue
broad candidate IDs only from the existing source-scoped `lookup_objects`
operation; exact visible author and resolved prior-binding IDs remain usable.
Keep its pagination and access/registry fences, and keep the host's creation-name
collision check. The old initial-card delivery, shared-card JSON wrapper and
pagination seeding are retired. Align the rebased workspace's initial-catalog
guidance. Bump only the native prompt contract; retain the old contract for
reading historical receipts. No schema, migration, new tool, flag or production
resume.

Gate: candidate-heavy PostgreSQL lookup and replay, native MCP match/State
continuation, prompt contract and static checks. Compare the exact saved prompt
projection, then use a fresh isolated live parity and latency canary before any
Alpen bulk continuation. Preserve the paused v114 database and every old receipt.

Implement the smallest evidenced improvements before broader context or provider changes.
Add durable unpublished staging checkpoints, selective draft reads and targeted correction of
rejected proposals. Reuse the existing batch recovery JSON and fencing. Modify identity creation
so missing novelty lookups run mechanically, returning discovered candidates for model judgment.
Preserve exact evidence, ambiguity, access checks, context validation, atomic publication, old
receipts and databases. Retire the mandatory extra lookup turn and lost rejected-proposal path.
No schema/migration, new agent, provider switch, configuration flag or production resume.

Affected paths: shared batch coordinator, Codex native staging tools and prompt, recovery store
consumer, provider/app tests and qualification artifacts. Existing component providers remain
callable without persistence; production Codex batches use the checkpoint callback. No deprecated
schema or dual-write path. Historical prompt contracts remain readable, not executable.

Gate: targeted corrections cannot finalize rejected proposals, restore never grants authority,
invalid edits preserve valid drafts, stale repair handles reject, canonical validation runs on
all corrected proposals, and fenced recovery survives restart. Identity novelty remains source
scoped and discovered candidates require explicit judgment. Then measure a fresh bounded live
comparison against the frozen23-record baseline, within9 calls/600 seconds per call. Original
Alpen remains paused. Broader context selection/provider replacement require evidence from this
gate rather than simultaneous changes that obscure cause.

Live qualification exposed MCP cleanup masking the primary provider timeout. Preserve the primary
exception and add the cleanup failure as a note/event, so durable retry classification stays correct.
This changes only error propagation and focused provider tests; no schema or transport replacement.

## 2026-09-21 — Reuse frozen bootstrap selection

Add one process-local ContextBundle per shared batch session, reuse the initial bootstrap result,
and replace it when the accepted identity snapshot changes. Reuse existing Retrieval.expose to
reauthorize exact cached members on every reuse; do not cache authorization, State previews,
Search results or Goal lookup state. Existing Search replay remains current in each request.
Retire repeated bootstrap ranking for an unchanged snapshot. No new APIs, schemas, migrations,
configuration, persistence or compatibility path. Preserve commit checks and restart rebuilding.
Gate: real PostgreSQL batch tests count ranking calls, verify identity invalidation and Search
continuity, and prove current access failures are not bypassed. No live model calls.

## 2026-09-21 — Lossless schema delivery reduction

Saved canary request has a digest-only terminal schema carrying unreachable full-submission $defs.
Remove those only when canonical staging is mandatory; retain definitions for direct/fallback
submission. Compact staging schema JSON whitespace at all three producers. Preserve every schema
constraint, semantic instruction, Evidence/State byte and validation path. Bump native/ordinary
prompt contracts; retain v96/v97 as read-only historical receipt contracts. No migration, new tool,
configuration, state selection or timing instrumentation. Offline gate: identical decoded staging
schema, unchanged pre-schema prompt and terminal acceptance/rejection parity. Then one matched
fresh two-record canary (same model/reasoning, one call/300s, no retries); original Alpen paused.

## 2026-09-21 — Ranked, expandable identity candidates

Rank matching canonical labels before the initial64-card delivery limit. Repeated scoped lookups
exclude already delivered candidates and accumulate further pages in existing prepared contexts
and batch recovery JSON. Retire the aggregate128-card ceiling; retain per-name64-card delivery,
access/source checks, registry fencing and incomplete novelty coverage. Add focused overflow,
ranking and restart tests. Candidate IDs are selected through existing label indexes; hydrate
until65 source-authorized matches, so filtered rows cannot block later candidates. Version
prompt contracts as v100/v101 and retain v98/v99 as historical-readable only. No migrations, new model tool or provider; historical receipts stay
immutable and Alpen remains paused. Modify identity reader/service, batch coordinator, tool
description and tests; no new configuration or compatibility branch.

## 2026-09-21 — Missing-information live qualification

Add a synthetic six-case assay using the existing shared identity/State runner, real PostgreSQL
Retrieval and native provider, isolated from Alpen. Freeze source inputs, expected behavior and
runtime before live calls. Cases cover sufficient update, retrievable approval, unanswered
material gate, bounded Search coverage, conflicting gate/ambiguous speaker and identity expansion.
Offline probes verify delivery and withheld history; separate fresh database for live execution.
Hard six-session limit,300 seconds per session, no automatic retries, stop new calls at1M reported
input tokens (in-flight overshoot possible). Record semantic quality separately from admission,
Search coverage and replay. No runtime/prompt changes planned, no migration to company DB, no
bulk resume; add assay/report/artifacts and lifecycle records only. Historical failures preserved.

Live case1 exposed missing staging schema in non-Goal paths: terminal digest-only schema hides
the required investigation field. Add existing full staging schema to all three producers and
name required fields in malformed-assessment feedback. Version v102/v103, retain v100/v101 as
historical-readable; no semantic gate/schema/migration added. Preserve cancelled run. A harness
serialization bug also requires dataclasses.asdict for ModelCallRecord. Remaining five cases
use a new frozen runtime; do not retry case1 or exceed six calls.

## 2026-09-21 — Tool-round context audit and initial candidate reuse

Audit preserved six-case traces without live calls. Add a reproducible summary of tool purposes,
Search yield and initial candidate repetition. Modify shared-batch candidate delivery to seed its
existing source-scoped pagination ledger from candidates actually supplied in the initial prompt.
Retire re-delivery of the initial candidate page; preserve source authorization, registry fencing,
novelty checks, expandable lookup, durable issued IDs, Evidence and historical receipts. Add a
PostgreSQL regression with both initial-page and lookup-only cases and replay. No new schema,
migration, tool, prompt instruction, provider, configuration, compaction or compatibility path.
Gate: initial candidates remain usable, later pages are disjoint and exhaust all151 matches,
source scope remains separate, and durable replay does not invoke the model. Do not claim token
or latency improvements from offline character counts; Alpen stays paused.

## 2026-09-21 — Avoid namesake-kind starvation

Modify lexical candidate tie-breaking to interleave kinds within the same normalized canonical
name before the compact page boundary; preserve that order through the final source-context rank.
Exact-name and lexical relevance remain ahead of diversity. Add PostgreSQL regression with150
same-kind namesakes plus another kind, in both person/project directions, and full expansion.
Retire opaque-ID-only ordering for these ties; preserve source access checks, all candidates,
novelty coverage and model-owned identity judgments. No kind inference from prose, hard filter,
new model call, API, schema, migration, prompt, configuration or compatibility path. Shared and
prepared identity readers consume the same selection. Historical receipts and Alpen stay unchanged.

## 2026-09-21 — Single live identity-selection qualification

Freeze current runtime and replay the original synthetic identity case in a fresh database using
one GPT-5.6-sol medium session,300-second timeout and no automatic retries. Inspect actual initial
candidate delivery, tool calls, accepted identities, State, registry counts and call-free replay.
Preserve source fixture text and previous receipts; compare reported usage and elapsed time as a
single observation, not a controlled throughput benchmark. Add result artifacts/report/lifecycle
records only. No runtime changes, production database writes or Alpen resume.

## 2026-09-21 — Real Alpen selection canary

Clone paused run5 and reassess the same two immutable Jira/Slack records used in the context and
schema canaries. Freeze current runtime and a fresh preflight. One GPT-5.6-sol medium session,
300-second timeout, physical-call ceiling1; no automatic extra session. Inspect supported State,
proposed Goal standing, Search/uncertainty behavior, exact routes and zero-call replay. Add private
artifacts and public report/lifecycle entries only. No source edits, runtime changes, original DB
migration or bulk resume. Preserve failed receipts if the bounded run fails.
