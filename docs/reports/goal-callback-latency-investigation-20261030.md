# Goal callback latency: repeated historical authorization and corpus-wide source resolution

Read-only investigation of saved Alpen cycle64→128. No runtime fix or paid run is performed.
The measured116.424s Gap/Next-preparation and75.610s Next callback are host work. The dominant
reproduced cost is repeatedly reconstructing/authorizing the same historical Learning input,
whose saved source-page checks invoke broad source discovery again.

## Requirement and causal chain

A Goal callback must preserve its complete observed-input authority, current Goal/State/coverage
fences and durable publication/replay, while avoiding rediscovery of unchanged inputs at every
nested service call. Cited inputs alone are insufficient: uncited information already shown to
the shared model remains part of its authorization closure.

The active path is:

`submit_goal_reasoning → GoalReasoningSession.accept → semantic completion → answering release
→ Goal Gap/Next computation → publication → native readback`, plus preparation of the next
question inside the Gap submission. Nested readers independently authorize their dependencies:

`reauthorize_feedback → authorize_completed_input → _completed_input_digest →
_authorize_learning_contexts → capability publication basis → earlier research/source pages →
read_source_page → _resolve_source_read → _exact_source_reads`.

There are three multiplicative causes:

1. **A completed result is authorized by reopening its research provenance.** The next cycle
   includes prior capabilities and prior Goal feedback. The new publication
   explicitly links the previous background-learning run through Goal feedback authorization. One feedback check visits four distinct
   capability publication bases and two completed Learning inputs. The original run has five
   completed research contexts instead of the preceding qualification's one. The selected Next's
   direct capability catalog is actually empty; a catalog/source-lead probe takes0.026s. The
   expensive capability traversal comes through the supplied Learning provenance, not the Goal's
   capability ranking. Keeping the full authority closure is necessary; repeatedly acquiring it
   is the avoidable part.
2. **The existing reuse boundary is below the whole operation.** Capability readers are the same
   instance, and their nested authorization memo works. But each sequential
   `reauthorize_feedback` opens and closes a new root boundary. `GoalNext.reauthorize` checks its
   Question feedback and reads the Gap, which separately checks that Gap's released answer;
   the caller then checks the Next answer. The same history is traversed three times for one
   public Next read. `compute_steps` also calls `gaps.get` again after its first current-input
   check. Reusing within a single helper did not eliminate repetition between helpers.
3. **Page verification repeats discovery before it can reuse a saved page.**
   `_authorize_source_searches_many` calls `read_source_page` for each saved page.
   `read_source_page` calls `_resolve_source_read` before checking `_issued_pages`. Different
   offsets have different page-memo keys, so nine pages cause nine membership resolutions over
   only five distinct resolver inputs. The resolver's combined locator/alias/document OR query
   scans all26,351 Evidence rows and evaluates visibility predicates before finding one or seven
   rows. The retained schema has source-instance/item-key indexes but no locator index that
   serves this lookup; the general OR query does not reduce to the indexed native identity.
   Its stable SQL visibility function performs document-section/head/ACL lookups, so applying it
   over the corpus incurs repeated metadata work. It then reverse-resolves already known handles. The existing saved-body shortcut does
   not prevent this discovery work.

Thus work scales with repeated service boundaries × historical input closure × corpus lookup,
rather than the distinct information and dependencies being checked. This is not evidence that
we need a new cache framework or that permission checks should be removed.

## Executed provider-free proof on the retained head

Use the exact frozen04 runtime reused by05, the retained
`fyralis_learning_gate_6a35f2866e414146`/OID604097669, serial processes, cProfile and SQL timing.
Every probe connection is server-enforced read-only; application queries also pass the existing
write-rejecting ReplayCursor. Model providers and subprocess launches are forbidden in probes.
No database copy is created. These are native read/verification boundaries over post-commit data,
not a mutation replay of the live callback.

| Native operation | Wall | SQL statements | Connections |
| --- | ---: | ---: | ---: |
| One `reauthorize_feedback` |9.674s|1,273|211|
| One historical released-Next authorization |10.399s|1,380|224|
| Public completed-Next `read` |29.230s|4,152|688|
| Same read under one existing authorization boundary, diagnostic only |11.743s|1,620|272|
| Native Next computation before its model yield |28.012s|included below|included below|
| Native Next computation after supplying its saved answer |28.425s|included below|included below|
| Both computation halves |56.437s|8,359|1,379|
| Selected Goal capability catalog plus source leads |0.026s|4|2|

The shared-boundary diagnostic returns exactly the saved live `GoalNextRun`: answer, proposal,
freshness, pins and replay flag all match its native typed JSON digest. It retains the same
verification methods; it only permits their existing memo to survive the three nested reads.
This proves duplication on unchanged saved data. It does **not** qualify reuse across concurrent
permission changes, a model turn, canonical publication or rollback, and is not an implemented fix.

For the first9.674s probe, SQL execution accounts for8.531s; client CPU is1.018s and connecting
accounts for0.431s. Source-page checking is6.547s inclusive, of which exact locator SQL is5.792s
across nine executions. Prior Goal-feedback authorization is another2.269s inclusive. These two
subtrees are separate; their nested children must not be added again. Connections, Python JSON
processing and Goal catalog ranking are not the dominant measured causes.

Five `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` plans for the actual distinct locator queries take
545–682ms each. Each scans26,351 items and returns1 or7; each reports about136,000 shared-buffer
hits and zero shared-buffer reads. This is expensive repeated logical work with warm data, not
proof of slow disk. The exact query also contains the document revision subquery even for an
ordinary Jira locator. Existing section indexes serve the small matching document subplan; they
do not prevent the outer Evidence scan.

One attempted EXPLAIN was rejected locally by the replay command whitelist because EXPLAIN is
not an allowed replay command. No SQL reached PostgreSQL for that attempt. The diagnostic uses
a separate fixed EXPLAIN over previously accepted SELECT statements, retaining server read-only
mode. That diagnostic correction does not modify a runtime guard. Its original log is retained.

## Relating the probes to116s and76s

The final Next callback runs Question release, the computation tail, save and public readback.
Question release invokes feedback authorization directly and again through its complete receipt
check. The computation tail repeats three expensive feedback roots; final readback repeats
three more. These are **eight root traversals** of largely the same Learning history. The native
computation tail alone reproduces28.425s; final readback reproduces29.230s. Two additional release
checks at the measured per-check cost put this read-side chain around75–77s, consistent with the
saved75.610s callback. This is a causal reproduction of its dominant work, not a per-millisecond
accounting of the historical callback or proof of atomic-save duration.

The Gap callback does more: two Question-release roots, one refresh-consumer root, one
coordinator current-Gap read, two during Next preparation, two during historical Next registration
validation, three in Next's pre-model computation and one in next-question answering preparation.
That is **twelve feedback roots** along the successful code path, plus necessary context
preparation and Gap watch/change routing/publication. At the reproduced per-root cost, repeated
history validation can explain most of116s. The native Next pre-yield28.012s reproduces a material
part of that handoff. Saved traces do not contain complete function/SQL timing inside the live
Gap transaction; its routing/save portion and the exact116.424s residual remain unattributed.
Do not assign that residual to LLM inference, disk, locks or a lost optimization without evidence.

## Why this appeared after earlier fast runs

Frozen04 and05 have exactly the same1,777 runtime files. The14 inspected current implementation/
regression files also match frozen04 exactly. Earlier qualification04 starts with no existing
capabilities and has one completed research context; its callbacks are27.742s and15.189s.
The genuine next cycle starts with five capabilities/four completed contexts and ends with seven
capabilities/five contexts, plus prior Goal feedback. More expensive transitive provenance enters
the same code path. This rules out a code merge between04 and05 as the cause of this comparison.
It does not prove every historical optimization everywhere is present.

The prior under45s achievements apply to measured Assimilation/read/preparation paths. For
example the current held-data binding repair measures44.129s over selected read boundaries and
explicitly excludes writers/startup. Older41.577s evidence is an Assimilation tool-window union
with a different trajectory. Those gains are real within their reported boundaries, but did not
qualify this completed-Learning → Goal publication closure. The45s complete-operation target
remains valid and unproved here; the distinction explains the missed coverage, not an exemption.

## Why earlier gates missed it

The inspected tests contain useful checks, but at narrower boundaries:

- `test_learning_authorization_work.py` proves grouped ancestors/State are checked once inside
  one feedback call, fresh uncited revocation is rejected, and failed nested reuse is discarded.
  It does not bound repeated source scans across the whole Next compute/read call chain.
- The native `test_learning_support_continuity.py` completes Learning → capability → Gap → Next
  and cold replay, but builds one capability in a fresh fixture. It does not start a second
  cycle from a persisted capability-publication graph with prior Goal feedback at Alpen scale.
- The Goal-time reservation test uses a completed SimpleNamespace Goal session and a simulated
  clock. It proves handoff policy, not execution cost of real callbacks.
- Cold replay asserts unchanged data and zero writers/providers, without an end-to-end SQL/work
  ceiling. It faithfully repeats the expensive checks:05's14,084 SQL versus04's1,916 was a
  performance warning, although both met the mechanical replay assertions.

The audit's blind spot was treating local reuse and first-cycle end-to-end success as proof of
multi-cycle end-to-end work bounds. A source/page output-size limit also did not bound database
rows inspected to verify it. No claim is made about uninspected tests or every possible path.

## Smallest proposed correction and gates

No implementation is authorized by this investigation. The evidenced correction can reuse the
existing machinery:

1. Resolve exact locator/document-family candidates using the existing source identity and
   section relations before applying the full snapshot/entitlement/visibility predicates. Where
   an exact locator still lacks a selective lookup, qualify a narrow index with the actual query
   plan; adding an index alone to the unchanged general OR query is not a proved fix. Keep
   alias ambiguity, independent source instances, section-only reads, comments, document
   revisions and full membership/offset checks. Verify a source scope once per unchanged native
   boundary; validate each page's distinct slice without resolving the entire source again.
   Do not replace complete membership checking with checking only emitted rows.
2. Give a complete read-only Goal sub-operation ownership of the existing authorization boundary.
   Internal consumers can reuse its verified closure rather than reenter public readers to get
   already validated values. Clear/recheck at model turns, changed canonical/access dependencies,
   publication epochs and rollback; preserve the terminal writer's fresh fences. Simply wrapping
   a whole model conversation in the boundary would be unsafe.
3. Return the validated publication result internally instead of immediately doing an expensive
   public reread. Standalone public/cold reads still need fresh complete authorization. Preserve
   Goal/State versions, related Goals, coverage, permissions, inquiry dependencies, support and
   atomic save/replay; the diagnostic is not permission to delete those checks.

Before any paid rerun, add a small real native continuation fixture with overlapping publications,
multiple pages of one source and previous Goal feedback. Assert exact output and bounded resolver/
closure work across read → corrected submission → publication → cold replay. Retain tests for
withdrawn uncited support, changed document membership/entitlements, relevant new State, Goal
conflicts and rollback. Add a read-only existing-head profile of these same boundaries; tiny
fixture time alone cannot qualify45s. Only then measure the complete operation on authorized
isolated data. No timeout/budget increase or persistent cache/dependency service is needed.

## Preservation, lifecycle and remaining gaps

Only diagnostic scripts/profiles/receipts, this report/plan and meaningful Current/Journey/
Learnings entries are added. No executable runtime, tests, contract, schema, migration,
configuration, provider, scheduler or frontend is changed or retired. All prior evidence remains.
The existing retained head stays at128 with seven capability versions, stopped, for the declared
pilot/diagnosis consumer; no new owned database or retirement obligation is created.

See `artifacts/goal-callback-latency-investigation-20261030/` for provenance, component profiles,
SQL plans, shared-read parity and the protected-file/head check. The original15,702 protected
files, including old accounting, pause/head receipts and frozen runtime, are checked unchanged.
Probe read-only enforcement preserves data; exact OID/no-client checks confirm the retained head.

Unproved: optimized correction/publication/cold replay (no fix implemented), concurrency-safe
invalidation for a larger boundary, a complete-operation45s result, exact live Gap atomic cost,
terminal token accounting/2M compliance, live model and production behavior. No new model call,
company API, original continuation, budget increase or pause change occurs.
