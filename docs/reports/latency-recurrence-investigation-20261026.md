# Earlier fast native latency was real; its performance contract was only partly restored

The user's recollection is supported by original receipts. October1 V47 completed batch126 with
41.577s of observed tool-window union, one physical model call, zero repairs/rejections and17/17
route publication. The earlier optimizations were implemented, measured and exercised live.

The current slowdown is partly a recurrence of work those optimizations had eliminated. October23
consolidation removed the incremental preparation implementation. The October26 repair restored
transaction-local preparation and identical-request reuse, but deliberately replaced compatible
Search/document advancement with full preparation. The preservation ledger calls that a replacement
while explicitly disclaiming the old performance claim. Its tests protect the weaker contract.

My preceding report correctly identified current costs, but did not give this partial restoration
enough weight. Saying only that the reuse fix is present obscures the difference between its two
independent guarantees. The earlier data also rules out calling broad-neighborhood ranking itself
a newly introduced feature: that condition already exists in the qualified fast V47 source.

This follow-up is file/Git-only diagnosis. No database, model, embedding, company API or application
run is contacted. Existing frozen runtimes, data, budgets and pauses remain untouched.

## 1. Recover the actual earlier proof

Original bundle:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/incremental-context-live-qualification-20261001-47`.
The selected frozen source files match its manifest and commit `a452a2f1`.

| Earlier V47 receipt | Observed result |
| --- | ---: |
| Tool-window union | 41.577s |
| Two Search tools together | 28.150s |
| Two Goal reads | 0.942s and0.356s |
| Two document reads | 1.126s and1.604s |
| Host outside the provider interaction | 35.944s |
| Runner total | 278.371s |
| Outcome | One model call; zero repairs/rejections;17/17 published |

The41.6s measurement is tool time, not all non-model work. Adding the distinct host-outside-provider
interval gives77.521s of observed host/tool work. Neither metric is a universal SLA or an
inference-only subtraction. That qualification does not negate the earlier success or explain away
the current approximately501s tool result.

There is also a stronger controlled host-only comparison. On the same saved progression, eight
operations—two Search additions, three document additions, three Goal history reads—take54.497s
with fresh reconstruction versus4.070s with incremental advancement, with exact request, turn and
Goal-receipt parity at every step. SQL statements fall6,885→584. Initial preparation, actual
evidence Retrieval, tentative identity writes, MCP transport, publication and model time are
outside that eight-operation measurement. It used cached vectors and forbade providers.

This is concrete evidence of a solved computational problem, not only a previous plan or test count.
See the preserved [implementation](incremental-tool-context-20261001.md) and
[live qualification](incremental-tool-context-live-20261001.md).

## 2. The earlier implementation did more than today's cache

The V47 session checked current authority/canonical row versions, then called
`SemanticLoop.advance_identity_context` when compatible inputs changed. That method:

- Retained the previously authorized State preparation.
- Processed only newly appended Search receipts, including their question-scoped discovery.
- Merged additive document material without rebuilding the initial State graph.
- Preserved coverage metadata, record ordering and the previously requested Goal scope.
- Rejected incompatible changes and fell back to full preparation for changed roots, identity,
  snapshot, configuration, principal or canonical/authority inputs.

It was not unconditional caching of old authority. Its first candidate's coverage and Goal-scope
mistakes were caught by exact parity checks and fixed before V47. Those corrected failures are
retained. Current identity/support/inquiry/rollback contracts have evolved since then, so the old
code still cannot be transplanted unchanged on the strength of those historical tests.

The current `_BatchSession._prepare_current_context` instead requires both a matching canonical
stamp and `cached.request == request`. It copies/rebinds that exact preparation, otherwise calls
`prepare_identity_context` afresh. `advance_identity_context` is absent. Appending even a compatible
Search receipt changes the complete request and therefore rebuilds initial State.

These are different performance guarantees:

1. Repeated identical input does not redo preparation — restored and measured at0.646s.
2. Compatible added input processes only necessary new work — implemented and qualified earlier,
   currently absent as an optimization.

The latest97.289s cold preparation contains87.117s of30 per-trigger State searches. Repeating that
work after adding a few Search results is precisely the kind of multiplication the old advancement
mechanism avoided. No current-data counterfactual assigns an exact fraction of501s to its removal.

## 3. Exact loss and partial-restoration chronology

The audit reads actual Git blobs and the original/current frozen files, not commit ancestry alone.

| Source | Prepared core | Compatible advancement | Repeated tentative-identity reuse | Phase timing hook |
| --- | --- | --- | --- | --- |
| Qualified V47 `a452a2f1` | Present | Present/called | Present | Present |
| Incoming main `18f3b0ec` | Present | Present/called | Present | Present |
| Merge first parent `9a4a2a04` | Absent | Absent | Absent | Absent |
| October23 merge `82b139f6` | Absent | Absent | Absent | Absent |
| Consolidated committed HEAD `3bdd37ce` | Absent | Absent | Absent | Absent |
| Actual frozen current qualification | Restored | Absent | No old equivalent | No old equivalent |

The original directory-wide restore explains the first loss; the
[earlier accountable investigation](consolidation-loss-investigation-20261026.md) preserves its exact
commands and parent comparison. The later repair is a separate choice. Its plan says not to blindly
port append-only deltas; its decision says other changed recipes rebuild; its report says no old
append-delta algorithm is retained. Conservatism preserved correctness, but did not preserve this
independent performance behavior or establish an equally fast replacement.

The reviewed records do not identify a demonstrated current-contract failure proving that the
entire compatible-advancement performance requirement had to be retired. Earlier success does not
prove present safety either. The missing work is adaptation and proof of that requirement under
current contracts, rather than assuming exact-request output parity replaces its computational law.

The old tentative-identity interface differs from today's staged canonical preview. Its absence is
not proof that its old interface must return. The useful requirement is to avoid rebuilding
unchanged post-identity preparation during repeated equivalent validation, while preserving current
authority, newly revealed context, canonical writers, rollback and independent review.

## 4. A second mismatch: the current entry point bypasses the qualified corpus path

V47's qualification explicitly injects `state_embedding_transport=RecordedEmbeddings`. Its saved
log contains31 successful embedding requests,12.873s summed request time. The State-discovery
implementation shares a corpus within the operation, while ranking and selected-result authority
remain per question. The September30 same-context gate measured65.149→15.366s with one corpus
load across26 questions and exact complete-turn equality.

The current frozen `scripts/run_current.py` does not inject a State embedding transport and records
`"embeddings": "disabled"`. This is an actual composition difference, not an inference from
company-API settings. The common corpus helper still exists, but `object_states.search` takes the
lexical SQL branch, which does not use that helper. All30 trigger nominations repeat its common
candidate/identity/support work.

The one-corpus preservation witness constructs `PostgresObjectLocalStateStore` with an embedding
transport. It says nothing about the active transport-free lexical path. Thus a real old optimization
can be present, pass its test, and still be bypassed by the qualification's composition root.

Turning embeddings on without authorization is not a remedy or part of this investigation. The
active fallback needs its own bounded-work proof; a different retrieval mode also needs semantic
quality qualification. There is no evidence that merely restoring embeddings would make this
whole current interaction finish within45s.

## 5. The operation and accumulated knowledge changed too

| Workload/control | V47 | Current paused qualification |
| --- | ---: | ---: |
| Immutable raw Evidence records | 26,351 | 26,351 |
| Saved State-entry versions | 1,405 | 10,275 |
| Saved Goal versions | 319 | 3,688 |
| Trigger records | 17 | 30 |
| State discovery mode | Embedding with shared corpus | Lexical fallback |
| Compatible Search/document advancement | Present | Absent |
| Configured author deadline | 1,200s | 600s |

The same raw-data count supports the user's observation: more raw documents are not the explanation.
State versions grew7.31× and Goal versions11.56×, so broad historical/candidate reconstruction is
more expensive. This amplifies inefficient algorithms; it does not justify discarding history or
claiming that old performance must inevitably disappear.

The operator also changed. V47's seven tools include resolve-and-read, Search, document and Goal
reads; its log does not contain the current full native State-stage tool. Its final publication
phase is3.999s inclusive of nested work. The current stage applies tentative identities, prepares
post-identity context, checks canonical admission, rolls back/restores and assembles feedback
inside the author wait. Even its197.796s rejected stage consumes the contact budget before State
writers execute. This new boundary requires its own preparation-sharing and latency gate.

An old1200s setting cannot explain today's slow tool operations, although a shorter600s budget
changes whether they finish. Neither changing the deadline nor reverting validation is an adequate
fix. The exact old/new full-stage cost on the same current data remains unmeasured.

Other optimizations survive. Current State/head/history readers retain grouped hydration. The
October21 alias-regex `_name_pattern` has an identical AST hash in frozen runtime09 and current706.
The measured membership-materialization fix is present too. This is selective loss/bypass and
added repeated work, not a finding that every performance improvement disappeared.

## 6. Why the preservation gate missed it

The original native interleaving test counts full preparations and permits only its explicit fresh
parity oracles to add them. Compatible Search operations must not add more. The current replacement
test `test_appended_search_preserves_goal_receipts_and_refreshes_the_full_read_recipe` explicitly
expects a second full preparation after Search, while checking exact output and retained receipts.

The preservation manifest records the former test file as `replaced` and states:

> Current conservative exact-request reuse replaces append-only incremental projection: unchanged
> inputs reuse, changes refresh fully and retain exact fresh-result parity. No old append-only
> performance claim.

The existing static checker was executed during this audit and returns success. Its fingerprints
correctly protect the selected current witnesses; those witnesses encode the weaker requirement.
This is an executable counterexample to treating a passing preservation gate as proof that the
original performance guarantee survives. The gate also lacks a lexical-path one-corpus witness.

The earlier `SharedIdentityBatchRunner.measure`/phase hooks are absent from current source. The
recent logs retain whole-tool timing, but not the old preparation/incremental/admission subdivisions.
This is a diagnostic capability loss: it does not cause the slow computation, but makes regression
recognition and attribution harder. No replacement stage-level timing is established by Search's
overall callback timer.

The process failure is therefore specific: behavioral replacement was judged chiefly by correct
final output. The original law also constrained which work could repeat. The latest scale receipt
already reported approximately111–113s cold preparation, but a successful complete current-data
interaction was still not the required gate before live qualification. Test counts, AST fingerprints
and conservative algorithm labels cannot compensate for omitting that requirement.

## 7. Corrected repair objective — no implementation in this investigation

Restore the earlier computational guarantees through current machinery, rather than add a new
cache service or change the model:

1. Preserve authorized prepared State for compatible additive Search/document inputs and process
   only necessary new work, with exact current request/turn/receipt parity. Changed canonical data,
   access, roots, identity, inquiry scope, snapshots and rollback epochs still require valid renewal
   or reconstruction.
2. Share common lexical candidate/identity/support work within a lawful operation. Rank each trigger
   independently and preserve per-need attribution. Cover both actual embedding and lexical
   composition roots; do not substitute an embedding-only fixture for fallback proof.
3. Carry prepared work through current native stage, amendment and final admission only when their
   actual dependencies match. Keep cheap scope diagnostics early and authority/publication strict.
4. Recover stage-level timing/work-count instrumentation using existing diagnostics. Freeze a
   complete saved interaction on current Alpen data, including cold start, both Searches, lookup,
   successful stage, one bounded correction, acknowledgment, review, publication and cold replay.
   Prove knowledge/support/scope parity and repeated-work bounds before any later paid test.
5. Protect the original performance laws in the existing gate. A different implementation may
   replace them only with equivalent work guarantees or a measured complete-operation replacement.
   Preserve denial and safe invalidation controls alongside positive completion.

Historical guarantees are the target, not an unconditional source transplant or a promised45s for
every workload. The exact latency metric should distinguish initial host preparation, tool union
and final host admission, so moving work outside a timer cannot manufacture success.

## Proof and lifecycle

Requirement → affected paths → executed proof → gaps: explain recurrence of previously working
non-model performance → source history, native preparation/advancement, embedding and lexical
composition, staged admission, tests, manifest and timing consumers → original V47/controlled
progression receipts, manifest-matched frozen source, actual merge/HEAD blob matrix, retained regex
hash equality and current static-checker counterexample → no current-contract incremental repair,
matched whole-stage A/B, full semantic parity or production latency claim.

New evidence is in `artifacts/latency-recurrence-investigation-20261026/`: `audit.py`, `audit.json`,
`static-gate-output.txt` and `retained-routing-optimization.json`. The preceding read-only cost
census remains unchanged and is reused rather than rerun. No application tests, source changes,
schema/migration/configuration/timeout changes, model/company calls, data operations or frozen
runtime promotion occur. No mechanism or historical receipt is deleted or superseded silently.

Current/Journey/Learnings record the correction, and a dated qualification note preserves and
limits the earlier conservative-reuse decision. TODO needs no change: no new agreed postponement
or pause release occurs; the existing user-paused isolated copy remains retained. These are
diagnostic records, not completion of the implementation or paused qualification closeout.
