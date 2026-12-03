# Why the repaired Alpen assimilation exceeded 600 seconds

2026-10-26 follow-up: the [historical recurrence investigation](latency-recurrence-investigation-20261026.md)
confirms the earlier41.577s live tool result and identifies a partial restoration: current exact-request
reuse does not restore compatible Search/document advancement. It also verifies the embedding-versus-
lexical composition difference. The measurements below remain evidence; the follow-up qualifies
the interpretation that the earlier reuse behavior had been fully recovered.

The dominant measured cause is **repeated expensive company-context preparation inside native
tools**. The reuse repair is present and works for an unchanged request. Normal Search, lookup and
identity progress changes that request, however, so a broad preparation runs again. Its lexical
fallback performs a separate State search for each of the 30 trigger records. A late-detected
State-owner mistake then consumes the last opportunity to finish.

This is an investigation of the paused qualification, not a repair or continuation. No model,
embedding or company API is called. The isolated copy is read only; no writer rehearsal, migration,
batch retry, publication, allowance change or database retirement is performed.

## Exact live timeline

Source: saved `batch-1240/events.jsonl`, request, completion, checkpoint and preservation receipts
under `~/.local/share/fyralis/qualifications/nine-regressions-live-20261026-01`.

| Operation | Contact elapsed time | Observed duration |
| --- | --- | ---: |
| First Search, four questions | approximately 12–114s | 101.879s inside the host callback |
| Second Search, four questions | approximately 121–225s | 103.472s inside the host callback |
| Identity lookup for seven sources/nine names | approximately 233–331s | 98.349s CLI-observed tool span |
| Initial State staging | approximately 394–592s | 197.796s CLI-observed tool span |
| Amendment begins | approximately 600s | interrupted by contact deadline |
| CLI killed at deadline | 600.016s | first failure remains the timeout |
| Native server finishes draining | approximately 706s | 106.143s after timeout |

The four completed CLI-observed tool spans total 500.985s, or 83.5% of the contact. Host Search
timers differ slightly because CLI start/completion events are observed through process polling.
The remaining approximately 99 seconds include model inference, startup, delivery and observation
overhead; they are not an inference-only measurement. There is no evidence here of a 600-second
silent model-thinking stall or a 300-second individual-tool timeout.

The command takes 812.252s overall. Its 105.756s before the CLI process starts is outside the
600-second contact deadline; it helps explain elapsed user time but does not subtract from that
contact allowance. Shutdown draining is outside it too. The existing deadline is wall time for
the entire CLI interaction, including waiting for Fyralis tools.

## Read-only reconstruction identifies the expensive work

The diagnostic imports the exact frozen 706-file runtime. It rebuilds the retained pre-identity
session using its saved two Search receipts, 55 State roots, retained handles, principal,
configuration and frozen snapshot. Connections to `fyralis_nine_live_20261026_01` enforce
`default_transaction_read_only=on`, verify OID 572062845 and bound statements at 30 seconds. The
diagnostic has a 420-second overall bound; model entry points reject, and recovery persistence
is disabled. Nothing resumes the batch or changes its durable delivery record.

| Measured native read | Result |
| --- | ---: |
| First saved-context turn | 97.289s / 1,463 SQL executions |
| Preparing State within that turn | 92.631s |
| 30 per-trigger State searches, serial | 87.117s |
| Main lexical candidate SQL, executed 30 times | 56.380s aggregate |
| State graph traversal, five calls | 1.274s |
| History selection, including reads | 2.177s |
| Unchanged turn, fresh authorization/version check | 0.646s / 17 SQL executions |
| First saved evidence Search, retrieval only | 3.515s |
| Second saved evidence Search, retrieval only | 3.564s |

Cold and repeated turns are byte-identical: 14 owner contexts, 47 State entries and 30 Goals.
Provider attempts are zero. History reads do reconstruct overlapping membership, but history is
not the dominant cost in this current reconstruction. The canonical version stamp totals 0.956s
across two calls; it is not the principal explanation either.

These are nested timings: do not add the 92.6, 87.1 and 56.4 seconds. Evidence Retrieval can run
queries concurrently, so summed query duration is not its wall time. The reconstruction is a
current diagnostic sample on the saved context, not an exact decomposition of each historical
Search/stage. It may warm PostgreSQL caches; it supplies no latency distribution or speedup claim.

Receipts: [cost census](../../artifacts/nine-regressions-live-20261026/deadline-read-only-cost-census.json),
[timeline and owner analysis](../../artifacts/nine-regressions-live-20261026/assimilation-deadline-analysis.json).
The script retains raw SQL only in the private investigation directory.

## Why this happens in the current implementation

### 1. Bounding selected knowledge does not bound the work selecting it

`SemanticLoop._read_initial_object_state` discovers the related owner graph. When the neighborhood
exceeds 20 owners, it calls `object_states.search` separately for every trigger to rank candidates
fairly before hydration. This batch has 30 triggers. The active lexical path repeats its
`identity_objects`, latest heads, membership, candidate, identity visibility and support work
for each question. Returned pages are bounded; their common preparation is repeated.

The earlier membership SQL repair is present: `active_memberships AS MATERIALIZED` prevents the
15.7M intermediate expansion. That fixed an individual query's excessive join work, not the
30-query fanout. This census still spends 56.4s in that candidate SQL and another approximately
30.7s in the State searches' remaining authorization, hydration and ranking work. Smaller query
outputs alone cannot remove this repeated cost.

An operation-local corpus reuse mechanism exists in `state_discovery`, but it serves the embedding
discovery branch. Embeddings are disabled in this qualification; `object_states.search` takes
the lexical SQL branch instead. The operation decorator does not share that branch's corpus.
Company APIs are unrelated to this cost. Production with embeddings would need its own measured
gate; turning them on or contacting them is not part of this investigation.

### 2. The reused unit is too broad for frequent legitimate changes

`_BatchSession._prepare_current_context` reuses a prepared view only when both its current canonical
row-version stamp and complete `SemanticRunRequest` match. This is deliberately conservative.
Search adds a prior receipt and new exposure; exact identity lookup can change State roots;
identity processing changes the snapshot. Those legitimate changes miss the whole-view cache.

The underlying 30 trigger texts have not changed, but changed-input preparation reruns their
State searches. The current cache solves repeated identical reads; it does not solve repeated
common work across changed reads. The read-only 97.3s/0.65s pair confirms this distinction.

Search's callback includes `refresh_context` before it emits completion. Thus the live 102-second
Search tool is not a 102-second evidence query. The replayed evidence retrieval alone takes about
3.5s, while a full context reconstruction takes about 97s. Identity lookup likewise refreshes
context after its candidate reads. This is a strong causal explanation from code and matched
saved-input measurements, not a claim that the historical host recorded those exact subspans.

### 3. Cheap scope errors are discovered after expensive processing

The model used `h_22e763703af8caf73d44bf4d` (Strata bridge) at
`/response/objects/5/object`. The supplied identity catalog names that Object, but the initial
model packet does not issue it as a State target. The dynamic joint schema permits any nonempty
string because Search and joint creation can introduce references after schema issuance.
The prompt correctly states that catalog visibility does not grant State write authority.

Native staging proceeds through current context, identity application and post-identity prepared
context before `resolve_initial_state` checks this owner. The owner is neither a currently issued
State target nor a source-qualified accepted creation. That resolver raises the generic
“joint State requires an accepted new Object with empty State” message. It intercepts the input
before the ordinary decoder's more helpful catalog-versus-State-owner diagnostic can run.

This is not evidence that H6's empty support-only State scope was lost again. Catalog membership
and absent State-target issuance are a different boundary. Nor is it justification to grant write
authority to every catalog Object or infer that absent State is empty.

The State-review wrapper then refreshes the context while assembling feedback; the preview also
restores the Python session after rollback. Rejection therefore still carries substantial work.
The saved trace measures the whole 197.8s stage but does not separate identity application,
post-identity preparation, rollback/restoration and feedback refresh. It would be unsupported to
claim that exactly two 97-second preparations account for it, or that the actual State writers
dominate. This rejection occurs before those State writers.

The model explicitly changes only that owner to the issued Alpen Labs fallback. That amendment
later settles mechanically, and all 12 authored answers survive exactly in the checkpoint.
This is custody and mechanical settlement, not independent semantic approval or publication.

### 4. The time budget is not composed with the tools' actual cost

Staging starts with approximately 205.6s left. It returns rejection with 7.782s left. The model
starts its amendment at approximately 600s and the CLI is terminated. Assimilation does not expose
the elapsed/remaining-time orientation that the combined Learning path has. Its static tool timeout
is `min(300s, 0.8 * configured_contact_timeout)`, not the contact's remaining time.

The host accepts a callback just before expiry and drains its synchronous work after killing the
CLI. That preserves the late checkpoint, but cannot return it to the killed model or finish the
required terminal acknowledgment. No independent participation review or publication begins.
Increasing a deadline alone would leave the expensive repeated operations and late error intact.

## Why the previous hardening did not prevent it

The prior repair proved current authority, exact hot-cache reuse, correction, native publication
and recovery on component/native fixtures. Its accumulated-data record already showed approximately
111–113s for a fresh preparation. The whole-stage replay rejected old identity locators before
post-identity State admission. It did not establish a successful Alpen-scale stage, correction,
terminal acknowledgment and publication within the deadline.

I proceeded to the authorized live qualification while that performance gate remained open. This
failure exposes that known gap. It is incorrect to equate the passing consolidation/correctness
gate with deadline-safe assimilation. The old merge loss was real, but those restored mechanisms
are now present; blaming their absence again would miss this current failure.

The deepest engineering cause is that computational work is bounded at the wrong level. Individual
results, permissions and tool counts are governed, but the total common work performed by a normal
batch interaction is not. Correctness safeguards, cache invalidation and writer rehearsal compose
into several near-100-second operations without a successful integrated cost gate.

## Smallest repair direction and required proof — not implemented here

1. Reuse the existing operation-scoped preparation machinery for the lexical path: share common
   candidate/identity/support preparation within a lawful snapshot, then rank each trigger
   independently. Preserve per-need attribution, source visibility, quantities and complete
   selected answers. Do not flatten all questions into one broad OR query or delete knowledge.
2. Reuse unchanged authorized subwork across Search/lookup refresh only where inputs and authority
   demonstrably match. Keep changed identities, roots, access and rollback invalidation explicit;
   do not reuse an old whole-view approval across them.
3. Report already-detectable catalog-owner/scope mistakes before expensive native identity and
   State preparation, with exact paths and legal acquisition/correction options. Keep final
   canonical authority and accepted-new-Object validation unchanged.
4. Measure disjoint native prepare/identity/preflight/rollback/restore/feedback spans and compose
   tool dispatch with actual remaining contact time. A bounded correction needs acknowledgment
   headroom; cancellation/checkpointing must preserve the original failure and draft.
5. Before another paid call, prove the complete saved Alpen interaction with providers forbidden:
   Search, lookup, valid stage, one permitted owner correction, acknowledgment, independent review,
   atomic publication and cold replay. Check exact knowledge and authority parity plus physical
   work counts and complete-operation latency. A fast cached repeat or rejection-only gate is
   insufficient. A later separately authorized model test qualifies model behavior, not broad
   production reliability.

No new store, schema, worker, durable cache, provider, retry policy or model change is established
as necessary. Final implementation choice must follow the smallest successful measured core.

## Requirement → paths → proof → remaining gaps

Requirement: explain the deadline without changing authority, knowledge, pauses or allowances.
Paths: real CLI transport, MCP Search/lookup/stage, native session cache, State lexical discovery,
identity admission, owner decoding, rollback/recovery and shutdown.
Executed proof: exact saved timeline/arguments/feedback/checkpoint; frozen-source call graph;
server-read-only native saved-context/search census with providers forbidden and exact repeated
turn equality. Remaining gaps: historical live stage's disjoint subphase durations, lookup's
candidate-versus-refresh split, repaired successful whole-stage latency, independent semantic
review of this unpublished proposal, fresh model and production reliability. No repair is claimed.

Lifecycle: added two investigation scripts, two compact analytic receipts, this report and
meaningful Current/Journey/Learnings/TODO entries. Product code, contracts, schemas, migrations,
configuration, frozen runtimes, original and isolated data, allowances and pause markers are
preserved. No mechanism is superseded or deleted. The user-paused isolated DB remains retained for
the unfinished qualification; retirement remains held with closeout. Decisions need no change:
these are diagnostic findings and a proposed direction, not an adopted runtime design.
