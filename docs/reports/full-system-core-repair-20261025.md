# Full-system core repair — 2026-10-25

Implemented in the preserved dirty candidate on `codex/alpen-harness-live-loop-20261024`, HEAD
`3bdd37ceb5c26fdd11249e066818440daf4e87d3`. This report extends the
[source-first interaction audit](full-system-interaction-audit-20261025.md) and
[assimilation investigation](assimilation-contract-investigation-20261025.md). It does not modify
their historical findings or claim that every possible program/model execution has been tested.

The shared cause is a fragmented effective contract: scope, lawful lifecycle states, semantic
fields, issued transport, current authorization and durable recovery disagree across entry points.
A locally correct rejection can therefore be a system failure. These changes repair those shared
boundaries in existing machinery, rather than adding another repair agent or replacing admission.

## Requirements, affected paths and executed proof

| Requirement / violation | Existing paths repaired | Executed successful interaction and controls |
| --- | --- | --- |
| One source-scoped command identity (F03) | Document revision/entitlement command producer; existing document writer, Evidence API and receipt lookup | Two sources with identical local keys both complete. Old commands replay; first upgraded command with altered same-source payload rejects. Exact v2 aliases retain the original version without undoing a later entitlement revocation. Alias insertion fault rolls back, retry/checkpoint recovery succeeds. |
| Eligible scoped work makes bounded progress (O01) | WorkWorker selector and installed maintained-condition polling | Existing keyset ordering/cursors advance over inaccessible/foreign rows, with a database-time horizon and wrap. Eligible work/conditions progress; scope and revocation remain enforced. Hot updates cannot indefinitely move the end of a sweep. |
| A DTO-valid invocation can reach its actual HTTP boundary (O02) | WorkToolCommand complete UTF-8 envelope validation; only `/work/tools/invoke` reader | Unicode/escaped JSON and near-boundary requests dispatch/replay. Oversize rejection followed by a smaller corrected request succeeds. Other HTTP body caps remain unchanged. |
| Human knowledge can arrive after execution starts (D01) | Request answer intake, Learning result linkage and outcome-feedback lifecycle | Native late cancelled-answer intake learns, links, reads and replays; execution/cancellation disposition is retained. Stale correction and revoked-source controls deny. No human answer is invented. |
| An episode retains its original step meaning (D02) | Host-owned CapabilityEpisodeVersion, store history resolution and existing readers | Definition publication, historical episode, renamed definition, new episode, cold read and exact old command/digest replay succeed. New episodes bind the current definition; legacy origins resolve from retained history only at a new publication. Missing history stays unknown. Original versions are untouched. |
| Accepted authority windows are usable with host time (D03) | AuthorityBinding and Delegation endpoint validation | Aware windows roundtrip and accept/replay; inactive, expired and revoked controls deny. Naive new timestamps reject before runtime comparison. No conversion/rewrite of saved history. |
| Supported batch projections preserve meaning (D04) | Scientific Learning request/search/seed batch projection, shared per-seed stage law, Codex schema/parser | Nondefault context fields survive roundtrip, with field-exhaustiveness checks. Mixed stateless/maintenance/investigation seeds obey the same shared stage restrictions. Default canonical execution remains individual hypotheses; the dormant orchestration is not reactivated. |
| Inquiry identity includes actual uncertainty scope (D05) | Shared admission duplicate key, canonical investigation reuse, migration099 | Distinct focus/resolution needs survive identical question wording. Concurrent first exact-scope insertion reuses one opening; capacity and authority controls remain. The tenant lock plus canonical scoped check owns uniqueness. |
| Advertised callbacks match the selected route (P01) | SemanticLoop, ReconciliationSemanticModel, BudgetedModelAdapter and Codex optional request-aware support query | Asymmetric delegates receive supported callbacks through both adapters. Actual generic fallback SDK lookup rejects malformed input, accepts explicit correction and completes in one transport. Unsupported generic proposal validation refuses before dispatch; native reconciliation retains its real staging support. |
| Every graph consumer sees consolidated Goal identity (D06) | Scenario acceptance reuses ordinary `_canonical_graph`; saved accept/reject reauthorization | Hidden redirected cycle rejects, corrected route publishes and replays; revoked replay denies. Active consolidation holds the existing graph lock through publication. Its concurrent schedule was source-joined, not separately executed. |
| Interrupted Ask release has ordinary saved-read authority (P02) | ProductRequests staged/completed current reader; direct/clarification/generated saved answers | Durable interruption, fresh-service resume, current read, revoke/restore and stale-source controls pass without new generation. Signed generated bytes remain unchanged. |
| Same operation has same meaning through stage/amend/restore | StateChangeReview pure editor; StateReviewSession; native compact codec; all current MCP stage registrations | Compact full stage, settled amendment, rejected amendment and cold recovery share one decoder/validator. Malformed nested input rejects before context/admission; corrected SDK submission succeeds. Explicit null stays null; removal is explicit. Current direct issuance uses paths; historical saved decoders remain. |
| Failed drafts do not erase good unpublished work or confer approval | Existing checkpoint payload/feedback, explicit last-settled custody and digest fencing | Accepted → rejected → restart retains both candidates. Selecting the last settled candidate is explicit and requires current revalidation; revocation denies, restoration succeeds. A failed stale finalization leaves the acknowledged draft available for explicit revalidation. |
| Optional Goal correction preserves other knowledge | Exact host-selected Goal-row correction and existing path editor | Actual SDK → canonical preview → independent review → selected withdrawal → rereview → publication → cold forbidden-provider replay retains capacity/approval State and the valid sibling Goal. No saved Goal is deleted. Changed sibling/ownership/unread-source controls deny. Mixed edits retain original indices. |
| New Person links compare the original existing pursuit | Shared Goal participation source prerequisite; EvidenceNavigation; author, selected and compatibility validators | Missing original and preview-only support reject; explicitly acquiring an original paragraph permits same-contact amendment and finalization. Actual three-Goal Person correction publishes, survives lost acknowledgment and cold replay. Reading a source is a prerequisite, not proof that the semantic role transfer is correct. |
| Identity lineage obeys correction-proof access everywhere | ObjectRegistry representative/get_merge; retrieval scope/current+legacy material/lexicon; vector callers | Native counterexample first confirmed the revoked-proof mismatch. Ordinary and deterministic-vector tests now agree after proof revoke/restore, both cutoffs and target-only membership, while public original Object/source history and exact correction-command replay remain available. |
| Secondary bookkeeping faults preserve the causal failure and durable hold | Scientific discovery/hypothesis/repair markers; GoalGap/Next/Reasoning; semantic preflight/conversation; trial controller; document checkpoint; batch settlement/releases; resumable answering driver | Injected provider/cancellation plus failure-sink/cleanup faults retain the original error. Each independent release is attempted. No-primary cleanup faults still raise. Generator abandonment retains an indeterminate hold. Successful correction/publication/replay controls remain, with unknown spend neither refunded nor silently settled. |

## Assimilation cost and semantic limits

The amendment pipeline now decodes and checks shape before expensive current context. A stable
State-only amendment has two current-context reads and one canonical validator call, rather than
repeating refresh/normalization on separate paths; malformed compact amendments use neither.
Current-context stability and final publication checks remain.
The source prerequisite compares actual participation changes: the existing Goal owner already
counts as a participant. Repeating that owner in a link set does not force another source read.
The alternate rebased conversation uses the same source prerequisite and its issued full-wire
schema. Recovery replays and reauthorizes saved original reads before restaging, so an authorized
saved draft can complete with a forbidden model. Revoked reads deny; old checkpoints omitting the
historical empty contextual-participant default remain byte-exact and recoverable.

### Resumed compatibility qualification — 2026-10-26 UTC

The strict current schema and the retained canonical schema differed at five Codex session roots
and the rebased runner. One existing session reader now derives compatibility from both generated
schemas, keeps their root definitions and permits only the existing omitted empty
`contextual_objects` default. Current SDK issuance remains strict. Explicit null, unknown fields,
wrong types and missing semantic answers still reject before context hydration. Invalid retained
input gets the current branch's actionable field feedback, rather than an opaque union error.
Saved payloads and digests are never rewritten to manufacture compatibility.

The resumed actual-SDK cold recovery gate covers both author and selected corrector with current,
full historical and omitted-default direct drafts. Source revocation denies; authorized explicit
revalidation and correction complete through the canonical parser. A second reproduced issue was
scope comparison before versus after fixed structural defaults. Both whole-candidate comparison
and unselected Goal alignment now use the same existing codec. Actual sibling meaning, participant
and explicit-null changes still reject. No separate correction dialect or semantic inference is
added. Named green receipts and preserved red counterexamples are in the final qualification
manifest; the root's affected constructor/staging/publication/recovery run passes 163 checks.

Five independent native consumer checks also pass: the full Request/answer/Learning/capability
update/reassessment/outcome path, cancelled late-answer recovery, new source revoke/restore,
historical episode replay and Goal Gap/Next recovery. Their direct intake adapter is distinct from
the MCP staging gate. Those semantics are injected; these are native transaction/readback proofs,
not autonomous model discoveries. The [domain receipt](../../artifacts/full-system-core-repair-20261025/domain/compatibility-native-v1/report.md)
records the exact boundary and retirement checks.

Two additional end-to-end scenarios pass through real TCP HTTP to running local uvicorn apps,
real session cookies/CSRF/role routing and native PostgreSQL (63 requests across four app
instances). The human-answer flow reaches capability v2/ready, accepted delivery and feedback v3.
The Work flow reaches explicit host polling, malformed tool feedback, corrected input, exactly one
injected local read, learned source and the same inquiry reassessed ready. Recreated services with
forbidden semantic drivers read/replay without canonical writes; source revocation denies and
restoration returns saved results. People, answers, decisions and tools are synthetic and answers
are explicitly labelled. No browser/frontend or autonomous model behavior is claimed. Failed
harness-only attempts remain retained. All four servers stop and all four fixture databases are
absent. See the [live local HTTP report](../../artifacts/full-system-core-repair-20261025/local-http/report.md)
and phase/readback receipts. After the final Goal alignment change, the native selected-withdrawal
publication/cold-replay gate also passes on the final source.

An instrumented synthetic native fixture measures six actual canonical previews at approximately
0.201–0.251 seconds. Each includes two session turns, four request projections, eight exposure
calls, one canonical admission, one prefix restoration and four recovery saves. The fixture has
prebound identity and cannot attribute the stopped Alpen stage's 249.347 seconds. No SQL/cache
redesign, deadline increase or full company copy was justified by those small-fixture timings.
Accumulated-history performance remains unqualified, not silently declared fixed.

No fresh model semantics were tested. Source acquisition does not establish correct pursuit scope;
mechanical completeness does not prove every material fact was discovered. First-attempt model
quality, zero repair incidence, real engineer routing and production performance still require a
separately authorized fresh qualification. The human stop is not revoked by this implementation.

## Proof receipts and lifecycle

The [implementation plan](../plans/full-system-core-repair-20261025.md) and owner inventories precede
edits. Machine-readable final receipts, source hashes, initial failed gates, review notes and
database retirement are under `artifacts/full-system-core-repair-20261025/`. Final qualification
selects named green receipts rather than counting intermediate runs as additional proof.

Added: focused regression gates, host-owned episode definition provenance, optional last-settled
checkpoint custody and migration099. Modified: the existing paths above. Removed now: source-blind
new command IDs, question-only unique index/equivalence, lossy current batch projection,
callback-dropping selected wiring, null-receipt authorization shortcut, raw Scenario graph check,
stage-only compact expansion and unnecessary amendment context work. No new planner, provider,
background worker, truth store, repair subsystem or feature flag is introduced.

Historical migrations, receipts, source data, legacy episode/draft/batch decoding and exact old
document commands are deliberately preserved. The new optional legacy command lookup is read-only:
it validates an old source-matching receipt before a v2 alias; it is not a second legacy writer.
Owner: core document runtime. Removal requires an inventory proving no retained supported command
needs upgrade aliasing, plus old-command/revocation/cold-replay gates. Historical rows remain.
Legacy episode decoding remains while retained versions need it; owner: capability store. Removal
requires a versioned historical export/read strategy, never relabeling old execution against a new
definition. Native historical amendment readers predate this change and remain exact readers.
Owner: core native staging. The shared retained submission reader can be removed only after every
supported pending draft/turn consumer and dataset is inventoried and none requires historical full
wire or the old omitted participant default; cold replay, current-source authorization and explicit
null/sibling-preservation gates must pass after removal. Current issuance already has one strict
writer. No legacy writer, flag, dual store or saved-byte rewrite accompanies this compatibility.

SQL migration099 changes only the inquiry index, with no row backfill. It has been exercised only
in empty synthetic native databases. No company database was migrated. Configuration, frontend,
company API bindings, execution grants, budgets, frozen runtime and human pauses are unchanged.

Synthetic tests use empty migrated databases, never Alpen templates. The existing fixture checks
the exact owned OID and zero clients immediately before DROP, then verifies absence. Explicit
retirement receipts supplement fixture cleanup; unrecorded initial fixture names are not claimed
as individually inventoried. The final catalog check retires nothing unrelated. The stopped
unfinished qualification copy remains retained, and its original unknown-usage receipts remain.

Current-position, journey, decisions, reusable learnings and compatibility lifecycle TODO records
are updated. No commit, push, runtime promotion, paid call or run continuation is performed.

The resumed final [qualification manifest](../../artifacts/full-system-core-repair-20261025/qualification-final.json)
selects26 green receipts, hashes their contents and the final candidate source, and explicitly
labels overlapping executions/changed parameter names. It is not a count-based reliability claim.
The independent final read-only catalog check finds all139 recorded synthetic targets absent,
with no clients; approximately27.7GB is available. The original integrated database and stopped
unfinished qualification retain their exact recorded OIDs and current-use reasons. No full copy
was created. The [final custody receipt](../../artifacts/full-system-core-repair-20261025/resume-custody-after.json)
confirms all702 runtime files and exact stop/allowance hashes match the resume baseline: two
charged unknown-usage contacts, thirteen unused closed contacts, no company bindings and no
qualification process. This is a file/process/catalog preservation check, not a new full-row audit
of original or stopped data; those databases were never connected to by this work.
