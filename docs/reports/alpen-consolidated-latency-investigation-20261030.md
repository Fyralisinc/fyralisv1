# Held Alpen continuation: investigate 116.95 seconds of host work

The human explicitly holds new batches. Batch1241 completed mechanically on the exact consolidated
runtime;1242/1243 were never dispatched. No additional model/company call, allowance, database copy,
canonical write, runtime repair or policy change was made during this investigation.

## Requirement and scope

Preserve the previously observed sub60-second complete host operation, identify whether consolidation
lost independent behavior, and account for the actual regression before processing more data.
Use canonical `codex/fyralis-consolidated-20261030`, commit
`dbcbcd38831417cdf21b8b5f9881b35ce2222e7c`: all716 frozen runtime files were compared with actual Git
blob IDs from that published commit and the qualified checkout. The default main checkout remained
on its existing branch/index. Qualified source is in the consolidation-validation checkout.

The private operation root is
`/Users/rachinkalakheti/.local/share/fyralis/qualifications/alpen-consolidated-continuation-20261030-01/main-continuation-20261030-01`.
Its model/tool/source/canonical/quality/timing and complete read-only profile receipts remain local.
Compact receipts are in `artifacts/alpen-consolidated-latency-investigation-20261030`.

## What the live measurements show

Both observers use the same timing definition: complete wrapper/CLI work outside the physical model
process plus the union of known native host handling/accounting inside it. Model-process remainder
is model/transport/idle, not pure inference. Copy/freeze, readback and cold replay are excluded.
The old observer's separately recorded filename-label repair did not change its timing formula or
native dispatch. Preserve that incident instead of assuming the old receipt was a different scope.

| Non-overlapping measured interval | Before | Consolidated | Increase |
| --- | ---: | ---: | ---: |
| Before model process |32.408s|50.370s|17.962s|
| Known host work inside model process |18.943s|23.057s|4.114s|
| After model process |2.116s|43.522s|41.405s|
| Complete non-LLM host work |53.467s|116.949s|63.482s|

Nested phase detail must not be added to the preceding table:

| Phase | Before | Consolidated |
| --- | ---: | ---: |
| Initial context preparation |25.596s|25.348s|
| Initial history selection |17.080s|17.379s|
| Publication admission |1.818s|42.882s|
| Fresh context preparation during admission |none|37.495s|
| History selection inside that fresh preparation |none|25.166s|

Initial preparation did not materially grow. The major new cost is publication's second cold
preparation. Old1241 submitted no identity decisions; new1241 submitted six matches to existing
Objects, no creations. Actual saved initial/final binding cutoffs are61480→61486. These are real
canonical binding changes, not audit-only repetitions.

## Existing execution path, not a demonstrated lost merge

`SharedIdentityBatchRunner._admit_atomic_native` obtains a fresh governed pre-identity context,
applies identity, then calls `_BatchSession.prepare_turn`. Changed snapshot/binding dependencies
make ordinary `advance_identity_context` refuse reuse. `prepare_turn` only attempts the specialized
created-identity path when `created_object_ids` is nonempty. Six ordinary matches leave that tuple
empty, so it calls complete `prepare_identity_context` again.

Fifteen named nomination/preparation/history/admission functions are AST-identical between the old
paid frozen runtime and this frozen runtime. Relevant identity reader and freshness owners also
match. The final consolidation retains incomingdf4eb7d's `shared_identity_batch.py`,
`object_states.py`, full-flow/context-reuse/created-identity assertions and native identity policy
byte-for-byte. The old-to-new run-method difference is one historical author-contract lookup shape;
other run control flow is unchanged. The author instructions add host-owned bookkeeping guidance,
not a new semantic requirement to produce these six matches. These observations do not prove an
exhaustive merge audit, but they do not support blaming a dropped optimization for this path.

## Executed same-data read-only proof

Separate serialized Python processes import the old and consolidated frozen runtimes against
owned OID603662453. PostgreSQL enforces read-only transactions and60-second statement deadlines;
providers are forbidden, session receipts are local, and no route is claimed. Reconstruct actual
saved1241 sources, principal and snapshot, then run nomination→bootstrap→native preparation.
Both processes use the same current post1241 data: this is not an exact counterfactual live run.

| Complete initial read operation | Old | Consolidated |
| --- | ---: | ---: |
| Wall time |30.501s|32.151s|
| Thread CPU |19.875s|20.045s|
| SQL executions |2204|2204|
| Historical owner loads |20|20|
| Candidate historical states |567|567|
| Summed historical summary characters |201,923,857|201,923,857|
| Historical entry memberships processed |324,993|324,993|

The complete canonical turn, cards and reconciliation projection are exactly equal after replacing
only prompt/protocol version labels. Normalized SHA256 is
`19708e23d10236c8c604df274336a312da95c081af864a3eaf2706f285f2b63b`.
One ordered sample is not a stable latency-rate comparison; equal outputs/work counts and the
unchanged source are the stronger evidence here.

The same new-runtime process then changes only the session's binding snapshot to the actual saved
final cutoff,61486, and runs read-only `prepare_turn` with no created IDs. It does not apply identity
or execute publication. It records one failed advance and one full preparation:48.493s wall,
23.590s thread CPU, including24.225s history work. Historical processing expands to23 owners,
799 candidate states,218,737,288 summary characters and351,921 memberships. All20 previous owner
loads have the same head/count/character/membership counters; additional demand is OL217 states,
Stakely15, and M0zero. This comparison is not a per-body hash proof across the binding change.

Thus the broader source bindings do request some legitimate additional history. The implementation
also cold-processes the large previous history workload again. The small two-window/eight-version/
8000-character result bound does not bound these hundreds of millions of intermediate characters.

## What remains unattributed

About18.204s extra occurred before `prepare_context` (17.962s extra before model contact overall).
The live observer did not split all claims, freshness, nomination, bootstrap and startup work into
SQL/CPU spans, so their exact historical scheduling/I/O/locking contribution cannot be recovered.
Current nomination is2.914s old versus2.636s new, and bootstrap1.888s versus1.822s.
The only changed early read is the historical compatibility lookup: old16/new17 candidates use the
same plan and take37.3/39.5ms warm; the first coldish sample is350ms. The actual saved request is used,
with its already-completed own batch excluded to model the original no-match lookup. None of these
probes reproduces18 seconds. Do not assign that remainder to the merge or claim it is resolved.

## Missed coverage and smallest repair boundary

Existing native `match` coverage targets an already-bound Project Lantern, so its one-preparation
assertion covers audit-only work. The actual widening path permits two full preparations. The strict
scaled45-second path includes object creation, which activates the specialized reuse owner.
Additive binding to a previously read owner is likewise covered alongside creation. This leaves
zero-creation, binding-changing matches with accumulated history outside the strong scale gate.
The gap predates final consolidation and is retained, not evidence that the merge deleted a test.

The smallest next core is governed incremental preparation for changed bindings to existing roots:
freshly authorize sources/owners and discover changed dependencies, retain equal pure historical
and routing derivatives, process newly demanded history, and preserve exact fresh results. Do not
simply remove the creation guard or skip fresh history/authority reads. A repair needs the real
all-existing-match native trajectory, exact fresh/reused output and work bounds, rights/support
changes, same-count historical mutation, transaction rollback, successful publication and cold
replay. No such runtime repair or new production regression test is claimed implemented here.

## Continuation, semantic scope and lifecycle

Saved1240 choices recovered through12 current native calls with0inference;9State/3Goal semantic
rows match retained publication and cold replay preserves history. New1241 publishes30 routes,
13State versions/0Goals in one gpt-6-sol/high contact:1,299,164 input tokens,0unknown/0in-flight calls.
The allowance is closed. Cold replay returns the exact completed batch with0providers and unchanged
scoped roots. Source-level checks preserve attribution/uncertainty in all13answers, but overall
semantic qualification is withheld: a new broad September3 EE-cause question overlaps known State
while omitting its later competing diagnoses/unreconciled qualifications. The previous entry stays
intact; no fabricated source observation or Alchemy-style wrong-target corruption is demonstrated.
This is independent of the latency finding and is not silently repaired through another contact.

All four original paused databases/97 table scopes and1566 protected files are unchanged; all716
frozen files remain preserved. Initial continuation pruning ran dry then apply with0candidates.
Retain only owned `fyralis_workspace_alpen_cb4a81135152`, OID603662453,3,566,492,695bytes,0clients,
as the human-requested held regression investigation/current-data proof copy. Free space recorded
at closeout is53,149,016,064bytes. No worker/automatic continuation is running. Its exact retirement
owner/gate is in the compact retained-copy receipt and TODO; no permanent keeper is declared.

Added only private diagnostic helpers/receipts, compact artifacts and this report/Current/Journey/
Learning/copy-lifecycle records. Runtime, contracts, schemas/migrations, configuration, frontend,
application tests, budgets, original sources and frozen evidence are preserved. No new architecture
or behavioral decision was selected, so Decisions is unchanged. No unrelated tests or paid rerun
were used to fill the remaining timing gap.
