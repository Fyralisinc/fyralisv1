# Advanced Alpen upgrade and integrated processing — 2026-10-24

Status: native cutover qualified; real-model batch1240 intake and independent maintenance are running.
The user explicitly chose upgrading the advanced dataset before resuming, avoiding replay of
1,239 completed batches. This report is updated at the handoff; preparation is not live proof.

## Requirement and source

Resume prepared batches1240–1313 (74 groups, 2,202 records) with the consolidated system,
independent five-batch Learning and ordinary scoped maintenance. Preserve data, completed work,
charged contacts and other human pauses. Company APIs remain disabled.

The advanced source fyralis_alpen_remaining_20261016_01/OID524493855 uses a dedicated-customer
schema. The consolidated branch uses native tenant tables. Applying its migrations over occupied
customer tables would be invalid. The compatible 1,008-batch preview was rejected as a starting
point because it would replay already completed work.

The optimized current-schema target is fyralis_alpen_integrated_20261024_02/OID564737031,
for tenant-alpen. Keep the source read-only and its original paused bundle unchanged. The private
operation bundle is /Users/rachinkalakheti/fyralis-company-trial-alpen/integrated-resume-20261024-01.
The source bundle is main-continuation-20261018-312 in the same trial directory.

## Affected paths and lifecycle

- Add scripts/upgrade_alpen_customer_storage.py as an offline conversion/qualification command.
  Reuse the frozen source's checked execution-payload, State-block, Goal-version and vector
  decoders. Decode into native tables. The user-authorized storage optimization adds migration098 and
  one tenant-scoped shared-block table; no dedicated-customer runtime is installed.
- Add explicit tenant row/envelope scope and map principal/access lookup digests. Preserve all
  canonical Evidence, Objects, bindings, State/Goal versions and business statements. Inverse
  patches retain source-only historical proposal/acquisition annotations outside native DTOs.
  Original source rows, blocks and accounting remain available in the preserved source.
- Expose the existing SharedIdentityBatchRunner exact-route boundary through run_current.py.
  Prepared groups can contain up to100 sources; the existing unprepared held-source default
  remains1–8. Keep all readiness, membership, authority, publication and replay guards.
- Explicit owner/context/investigation options retain the source campaign's company owner,
  60,000-character bootstrap and100-open-inquiry limits. Other default runtime paths are unchanged.
- A finite private supervisor invokes the same native CLI for intake and independent maintenance.
  Native BackgroundLearningWorker._claim owns the five-batch rule and frozen backlog. Scoped
  feedback/outcome/Goal review, Gap and Next use existing services. There are no company bindings,
  fabricated answers, recurring scheduler, old failed-job resets or external delivery commands.
- Old completed IDs and immutable versions are preserved. Interrupted1240 can cross contracts
  only after proving it has no accepted/rejected proposal, final or draft, archiving its complete
  original session and retaining its one spent plus two remaining contacts.
- Existing hosts, primary dirty checkout/index, old ledgers and other paused datasets are outside
  the write scope. The working target is retained while the migration/run consumes it. Ephemeral
  native-test databases are retired by their exact-OID/zero-client fixture cleanup.

## Executed preparation and failures

The source has26,351 Evidence records,1,239 complete batches and one interrupted batch.
Its2,202 remaining assimilate routes are pending and identity-ready. There are no historical
background Learning jobs in this source; the old work establishes a real research backlog, not
an invented already-learned baseline.

Four initial imports roll back without source writes or model calls. The receipts retain:
missing derived-column handling; vector numeric-representation mismatch; a legitimate null global
change scope; and PostgreSQL's268MiB bulk JSONB array limit on expanded frozen run contexts.
The converter explicitly inventories fields, preserves vectors using native float8 adaptation and
bitwise equality, preserves null global scope, streams large contexts individually and bounds bulk
JSON parameters by UTF-8 bytes. Iteration for large saved roots uses bounded fetch sizes.

The native CLI fixture rejects unready exact membership with zero model contacts, accepts explicit
native readiness correction, publishes once, replays without regeneration and rejects changed
capability selection while preserving the original replay. The current atomic native transport
fixture publishes identity/State/Goal and replays. Offline tests also cover scope translation,
opaque source attributes, unknown scope rejection, negative zero, UTF-8 packet bounds and reversible
historical annotations. These are provider-free mechanics, not live semantic or production proof.

All14 hashed original pause/manifest/progress/batch1240 receipt files still match. The original
advanced database is read-only; all writes so far are limited to the new target and owned artifacts.

## Qualification and live handoff still required

Finish full transformed-row/root equality, native historical-envelope normalization and exact
inverse-archive verification. Exercise native Evidence, Object/State/Goal history, batch reads,
foreign-key integrity, allocators and cross-tenant denial. Qualify the proposal-free1240 handoff
through native begin_or_load with the exact prepared membership and current contract.

Only then dispatch real gpt-6-sol/high: at most221 new intake contacts (1240:2; later73 groups:3 each)
and96 new maintenance contacts. Charge every contact before transport through both provider lanes.
Fresh invocation directories refuse allowance resets; indeterminate/failed invocations stop their
lane. Other lanes remain independent. Save the first real intake publication and native research/
maintenance outcome before claiming live operation. An operating window does not establish broad
semantic reliability, production readiness, real employee replies or external execution.

## Storage optimization

The original Evidence table and indexes measure about131 MB. Source embeddings are599 MB;
source historical runs149 MB plus453 MB of shared blocks. Uncommitted import05 expanded the
native runs table alone to5,633 MB (whole attempted database7,420 MB). Other table-size increases
include rolled-back-attempt bloat, so they are not all logical data growth. The user asks to optimize.
Stop05 before commit, retain its immutable driver/log and original source, and replace the flat
context storage with shared-state-snapshot-v1. The obsolete target had zero committed application rows and was retired after exact OID and
zero application-client checks using ordinary DROP DATABASE. Native autovacuum is distinguished
from application clients; no force-disconnection was used. The compact retirement receipt records
6,442,146,839 bytes allocated immediately before retirement and29,136,642,048 bytes free after it.

Affected runtime producer is PostgresRunJournal.record_object_state_context; consumers are its
idempotent record and snapshot/restart reads. Semantic runtime reauthorization stays in place.
Other runtime runs-table readers use metadata/accounting/outcomes, not State-context JSON.
Offline migration, normalization and native qualification decode the same storage envelope.
No DTO, model prompt, lease, authority, budget, frontend or external company binding changes.

Provider-free checks executed: exact shared-block roundtrip, Unicode/opaque metadata, explicit
empty/omitted fields, repeated Python references, repeated-write sharing, cross-tenant reference
rejection, corruption and missing-block rejection with explicit successful restoration, transaction
rollback and native journal restart/idempotency/conflict/lease guards. Existing selected-history
runtime publication and call-free replay passes through the new codec. Model contacts remain0.
Full real-data optimized import, exact logical hashes, native contracts/authority and actual size
measurement remain pending; this preparation is not a live processing or production claim.

## Optimized import committed

Import06 completes in1,708 seconds with exact declared-transformation equality across every
imported table. The source inventory has130 tables (including archived source-only tables),
1,243 historical runs and1,239 completed batches plus the interrupted batch. All1,243 decoded
native run rows match their expected logical hashes. The current intermediate history footprint
is640,663,552 bytes for runs plus1,186,611,200 bytes for shared blocks, about1.70 GiB combined,
versus the flat attempt's approximately5,633 MiB (5.50 GiB): about69% smaller. The complete
committed working database is approximately3,224 MiB before annotation normalization. This is
a physical storage result; app/native cutover and live processing are still pending.

Concurrency inventory includes independent intake and Goal/maintenance snapshot writers. Sort
missing block digests before INSERT to give overlapping writers one uniqueness-lock order. The
native two-connection gate synchronizes their initial misses, freezes opposite entry orders,
commits both views and verifies exact reconstruction and four shared blocks. The same gate fails
against immutable pre-sort v4; the corrected case passes. Keep both receipts. This is provider-free
concurrency proof, not a measured production deadlock frequency.

The first normalization attempt fails before writes because its OID query precedes SET TRANSACTION
ISOLATION LEVEL. Preserve that empty archive/log, move isolation setup before identity queries,
and verify successful full-command setup against an owned native fixture. Corrected normalization02
runs against the committed target with exact inverse-patch archiving; source data remains unchanged.


## Reviewed Goal corrections carried forward

The human explicitly selects the saved reviewed corrections. Exact original 1,679 Goal head
before-images match the advanced source; review digest is
91244ec50fa47463ba172773764650b1d0d0efa21a2af9d79d5917d7b44ff1ad.
Every selected source reference is already present in the upgraded copy. No extra demo control
Evidence, old assessment, title schema, ledger or physical-deletion step is imported.

One atomic native Goal publication adds 1,635 corrective versions: 130 survivor revisions, 40
same-owner/standing supersessions and 1,465 invalidated active extraction records. All original
1,679 IDs and 2,053 versions remain; the target has 3,688 versions, 130 readable active Goals,
13 unchanged excluded active heads and 1,536 closed heads (including 31 original closures).
Invalidation corrects extraction; it does not declare company abandonment or completion. Source,
State, Objects/bindings, inquiries, route/batch/attempt/session roots remain exact. Rehearsal rolls
back, then the exact operations publish; stale-predecessor rejection receives explicit correction
and native success. Fresh native receipt/history/consolidation reads and saved replay pass.

The first rehearsal fixture used Python validation for JSON and was corrected to native JSON
validation. The next rehearsal catches the migration's omitted Goal publication sequence before
committed Goal writes. The converter now discovers owned identities and explicit nextval column
dependencies, advances above imported data and never rewinds allocated numbers. A native allocator
regression and the real Goal publication pass. A slower chunked rehearsal is deliberately stopped
and rolled back; one atomic native group avoids repeating source bootstrap for every 32 operations.
All failed drivers/logs remain in the private bundle.

Affected bounded Goal producers are semantic preview, initial execution and expanded Object scope,
GoalLearningReader orientation and GoalNextService related context. They use the existing active
status filter through PostgresGoalStore.load; default exact/history/catalog reads remain unchanged.
Native review/Gap/feedback/outcome/Next maintenance already selects active heads. The actual Alpen
read previously returned only 2 active Goals in 16 Learning slots; the current native reader returns
16 active Learning Goals and 30 active intake Goals, preserving inaccessible slots. Generic native
prefix, intake/replay, Learning publication/authority/replay, Next reuse and lookup/reopen cases pass.
The earlier Next test still expected two total rows after adding 33 closed fixture heads; preserve
that failure and its corrected passing rerun. A provider-forbidden probe initially replaced the
answering service instead of its model; it is corrected to the actual native service. Another probe
incorrectly assumed all 32 slots must be readable; the correct contract preserves exclusions.
Whole-file lint also reports existing untouched lines in runtime/Goal store/Next tests; scoped new
files and changed consumers plus diff whitespace checks pass. No unrelated formatting is changed.

Historical normalization02 validates all seven initial tables but rolls back when source-local
identity outputs legitimately lack current mandatory mention/quote fields. All 24,149 completed
outputs pass the frozen original contract, remain exact and are bound by command/hash to this target.
All 74 remaining batch namespaces are disjoint. Normalization03 archives only known audit fields,
keeps exact proven original-protocol identity receipts and rejects any changed/unproven/prepared
receipt. It remains active at this entry. Current identity writes retain strict mention/quote guards;
old identity protocols are not claimed executable through the current runtime.

The delivered runtime is immutable runtime-integrated-v6 (695 hashed files): v5 storage plus the
bounded active-Goal fix. Native post-commit qualification reads every changed frozen State root plus
boundary samples, reuses the full normalization contract proof instead of revalidating unchanged
huge snapshots, checks all foreign keys, and exercises native Evidence/batch/State/Goal and tenant
boundaries. The finite-cutover.py process then performs the proposal-free1240 handoff and executes
the existing supervisor. Each stage checks exact hashes/OIDs and stops on failure; there is no
scheduler, hidden retry or old allowance reset. Supervisor guards the reviewed baseline and uses
v6 under the unchanged 221 intake/96 maintenance new-contact limits. Company APIs remain disabled.

At this entry, new model calls remain zero; full live processing is pending those native gates.
Fourteen original pause/accounting receipts and source counts remain exact (1,239 completed batches,
1,679 Goal IDs, 2,053 original Goal versions). The retired flat target is still absent. The optimized
target is retained for its active normalization/cutover/run; the original and reviewed demo are
retained as the current recovery/review sources. Free space readback is 29,555,421,184 bytes. No new
full backup or original database deletion is performed. These provider-free corrections and storage
proofs do not establish fresh autonomous Goal quality or production reliability.

Records updated: current, journey, decisions, reusable learnings, this plan and report. The existing
flat-reader cleanup TODO remains accurate; there is no new agreed deferral or completed autonomous
maintenance claim requiring a TODO change.


## Source-local binding cutover repair and capability objective

The user reaffirms that this run should produce evidence-backed reusable capabilities and explicit
unknowns, rather than a batch-count milestone. The objective is recorded in the private
capability-run-objective.json. Use the existing Learning capability review/publication, providers,
programs and constraints; do not force capability creation or fabricate employee answers. The
advanced copy has no inherited capability publications or Requests at this starting point. Earlier
focused real-model/simulated-answer pilot proofs are separate from this broad corpus run.

Normalization03 finishes its first eight contract-table scans but rolls its entire transaction
back at Object command receipts. Migration objects014/retrieval already support 3,168 source-local
bindings; Object DTO/history/invalidation/reconciliation consumers still require text spans. The
minimal repair aligns those paths while retaining strict new-decision admission and permitting
only exact existing-binding invalidation in the trusted contextual route. No new schema, writer,
UI, provider/company binding, scheduler or allowance is added for this repair.

The new native regression proves source-local read, wrong-tenant and support-denied read/restoration,
exact historical receipt translation, rejected creation/wrong anchor followed by successful
invalidation/replay, preserved history and the actual correction event's source-local key. Existing
mention-bound posting/replay, contextual invalidation and full binding-reconciliation checks pass.
Scoped type/lint and diff checks pass. All 59,696 saved Object receipts pass preflight, including
3,168 source-local envelopes requiring only the missing tenant. These are provider-free checks.

Versioned runtime-integrated-v7 contains the five affected Object/workflow consumers over v6.
Normalization04 reuses only03's completed immutable State phase under exact driver/log/archive
hashes, unchanged State contract/codec and original run transaction roots (1,243 import +1 Goal
run). Every changed root is checked against its before/after hash and exact inverse patches again.
Other contract tables are checked afresh. The versioned qualifier and finite-cutover-02 then gate
proposal-free1240 handoff and supervisor-v7, with the same 221 intake/96 maintenance maximum new
contacts. Original cutover failure/logs and all fourteen original pause/accounting file hashes are
preserved. At this entry04 is still running and no new model contact has started.

Normalization04 is explicitly cancelled before commit because it rediscovered already archived
metadata corrections. Versioned normalization05 applies those exact patches directly, verifies
each removed value and both root hashes, checks the current typed result once, and reconstructs
the original again. Its original transaction-root gate proves04 left no committed run changes.
All failed/cancelled artifacts remain. No application contract, budget or semantic decision changes
for this operational optimization. The successful native canonical preflight reads three real
source-local bindings, State, the interrupted30-record batch and sixteen scoped active Goals.
Two earlier probe mistakes (unscoped empty Goal selection and a nonexistent exclusion attribute)
are preserved in the preflight receipt; neither required a product change. Actual provider command
construction confirms ignore-user-config/rules, ephemeral read-only execution, disabled apps,
shell, multi-agent and web, with only the native per-pass MCP tools.


## Actual start receipt and remaining proof

Requirement -> preserve the advanced campaign and resume the prepared corpus with real-model
intake, independent five-batch Learning and evidence-backed capability review. Affected paths ->
native journal storage/import, active Goal context, schema014 Object history and support
invalidation/reconciliation, prepared-route CLI, common Goal/Learning workers and finite supervisor.
No duplicate capability system or new company execution binding is added.

Executed proof -> normalization05 commits in858s with zero model/company API contacts. It validates
all3,688 Goal versions,1,244 saved runs,1,239 attempts,1,240 batch/session roots,24,149 identity
receipts and59,696 Object receipts;1,996 older outputs require their exact frozen original protocol.
All231 changed frozen roots are read again and match their normalized hashes. Post-commit typed
readback04 completes before an incorrect operational Goal-owner query fails. Both qualifier and
supervisor now select owners from goal_entries. Versioned05 reuses only that completed read phase
under exact log/runtime/row-transaction roots, then proves133 foreign keys, all26,351 native Evidence,
1,240 native batch histories,3,168 source-local bindings,1,537 State targets,142 Goal samples and
wrong-tenant denial. Every literal supervisor SELECT is compiled against this database before
launch; all six pass. The initial probe's five-query count assumption is retained as a fixture
bookkeeping error. No application schema or policy was changed for those operational corrections.

Proposal-free1240 handoff passes native begin_or_load, preserving all1,239 completed header roots,
the original spent contact, two remaining contacts and the archived old attempt/session. Runtime
v7 and every stage are hash-bound. At2026-10-25T02:40Z, PID96460 has actual gpt-6-sol/high processes,
charged before-contact requests and model-driven native tool responses in both batch-1240 and
learning-0001. The maintenance lane is initially doing Goal review; the first scientific research
pass has not completed. run-start-receipt.json binds process/request/proof hashes and usage.
progress.json and per-invocation ledgers continue to describe this finite run. A model process
starting is not proof of a successful semantic publication.

The fixed scope remains74 groups/2,202 records through1313, at most221 intake and96 maintenance
new contacts. Failed or budget-paused jobs hold without hidden retries or allowance reset. The
native Learning worker owns the five-completed-batch trigger and frozen-backlog continuation.
Required shared-pass capability review can publish, retain or explain insufficient evidence; no
capability or employee answer is forced. Company APIs/apps/shell/web and embeddings are disabled.

At start the working target is3,430,276,119 bytes, the original source2,215,476,247 bytes, and free
space28,601,720,832 bytes. All14 original pause/accounting files remain exact. The target is kept
for its active worker; original/reviewed sources retain their recovery/review use. No extra full
copy or backup is created for this repair. Removed now: no canonical records, pauses, old ledgers,
source migrations or receipts. Superseded/cancelled drivers are out of active dispatch and retained
as evidence. The existing flat-reader cleanup gate remains; no new agreed deferral is introduced.

Remaining proof -> successful first1240 publication, scientific Learning completion, supported
capability/provider/program/limits and correctly surfaced human gaps, then sustained progress.
First model startup/native tool use does not establish autonomous semantic quality, real employee
input, company execution or production reliability. Existing simulated pilot proof remains separate.

Records changed: current position and dated journey, material historical-contract decisions,
reusable preflight lessons, the plan and this report. TODO has no further change for this repair: no
new postponement was agreed and live qualification is still active.
