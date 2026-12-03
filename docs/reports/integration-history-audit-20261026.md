# Integration history audit — 2026-10-26

## Conclusion

The lost optimization was part of a wider integration failure. Nine additional behavior
regressions remain in the consolidated working source. Each was implemented on incoming main,
absent from the selected product snapshot, excluded by merge `82b139f6`, and is still absent or
reversed in current wiring. Later consolidations inherited the incomplete snapshot.

This audit does **not** establish a second comparable directory-wide discard among the other
15 merges. It finds more consequences of the same discard and another verification failure:
the previous repair's file-level “replaced” classifications did not preserve all independent
assertions. The earlier repair restored useful performance guarantees, but its closeout was too
broad. The existing preservation gate is insufficient for the findings below.

No application implementation, configuration, migration, Git/index/ref, database, frozen runtime,
budget or human pause was changed. No application model, embedding or company API was called.
Alpen remains stopped. The previously proposed identity repair and live batch 1240 test remain
on hold while this audit is delivered.

## Source and coverage

The working target is
`/Users/rachinkalakheti/.codex/worktrees/requests-harness-integration/fyralisv1`, branch
`codex/alpen-harness-live-loop-20261024`, HEAD `3bdd37ceb5c26fdd11249e066818440daf4e87d3`.
It contains substantial preserved uncommitted repairs. Primary checkout HEAD `09154c36` is an
older ancestor; its later dirty/untracked harness source must not be mistaken for missing work
by comparing HEADs alone. Feature signatures were also checked against primary working files.

The census covers 157 valid refs, 134 distinct ref tips, 117 registered worktrees, 1,405 reachable
commits, and all 16 reachable merges, from August 10 through October 25. Every merge was screened
using base/first-parent/incoming/merged blob maps across runtime, tests, scripts, migrations,
frontend, contracts and configuration. No merge-screen read is missing. A malformed ref name
`refs/heads/codex/outcome-feedback 2` was left untouched; its valid target SHA is already included.
This is a local available-history census, not a fetch or inventory of deleted/unavailable work.

Source-path metadata is complete for all 1,405 commits, including 954 source-touching commits;
the selection screen identifies 223 candidates. All 282 active-ancestry commits are accounted for.
Initial cold-object read bounds and retries remain recorded; the final tree comparison has no
remaining metadata gap. Selected semantic review covers the parent-selection candidates, original
fixes, active consumers, prior consolidation/retirement reports, incremental capability merge,
SQL history and original visible integration commands. It does not read every function in every
experimental branch or prove that every abandoned experiment should be merged.

An AST inventory accounts for 104 affected incoming Python test paths containing 866 old test
functions. It finds 229 old names absent and 79 retained names with changed assertion sets.
Those are **review signals, not 308 defects**: renames, retired protocols and valid replacements
exist. The important finding is that surviving filenames and test names can conceal lost laws.

Evidence: [census](../../artifacts/integration-history-audit-20261026/census.json),
[complete commit census](../../artifacts/integration-history-audit-20261026/all-history-v2.json),
[all merge comparisons](../../artifacts/integration-history-audit-20261026/merge-screen-complete.json),
[complete source-path metadata](../../artifacts/integration-history-audit-20261026/final-source-screen.json),
[assertion inventory](../../artifacts/integration-history-audit-20261026/assertion-inventory.json),
[finding ledger](../../artifacts/integration-history-audit-20261026/findings.json).

## Confirmed current regressions

### H1 — Reading the next section of a document was lost

`17760961` added `read_document_sections`: issued seeds authorize immediate neighboring sections
of the frozen document revision, without a Search round or expanding the intake batch. It
reauthorizes access, persists continuation identity in existing recovery, resumes after restart,
and publishes only the original trigger route. Its native integration test explicitly covers
recovery and revocation.

The tool, session callback and their current provider wiring are absent. General Search is a
different operation with different discovery, allowance and continuation semantics. The previous
manifest incorrectly mapped the document test to inquiry-document authority and context-cache
tests; neither implements this interaction.

Affected boundaries: Evidence/document readers → shared session issuance and recovery → provider
callback → MCP registration → model material → original-route publication. Historical native
assertions and current absence were inspected; no current database workflow was executed.

### H2 — Ordinary end-of-record reads became rejected reads again

`fe0757df` made authorized EOF a normal empty result with length/continuation guidance and no read
credit. An otherwise valid multi-read remained useful when one range reached EOF. Invalid ranges
received safe structured bounds and offset-scope feedback.

Current `EvidenceNavigation.read` requires `start < len(content)` and raises a generic ValueError.
The MCP adapter returns `evidence_read_rejected`; it no longer has the old structured bounds
contract. At-EOF, past-EOF and mixed valid/EOF probes reproduce the regression. A negative-offset
probe confirms that both versions reject, while only the old version supplies actionable bounds.
This proves read failure and degraded feedback, not that every client aborts the entire batch.

Affected boundaries: `providers/evidence_navigation.py` → `providers/codex_search_mcp.py` →
material delivery/credit. The surviving navigation test filename did not preserve these cases.

### H3 — The retired eight-total-Goal-query limit returned

`81fde240` and `099dea03` separated native queries from staged provider model rounds. Native
queries used the existing shared conversation allowance, with bounded independent queries per
call and durable receipts beyond eight. No new database schema was needed.

Current code again enforces eight total queries in the reader, prior-request validator, journal
ordinal check and runtime tool advertisement. MCP accepts one query rather than the old native
batch envelope, and results advertise `remaining_lookups`. Changing one constant would leave
the other boundaries inconsistent. A pure ninth-query probe succeeds against the incoming
function and rejects against the current function before reading its store.

Affected boundaries: shared runner/wire/MCP → `goal_lookup.py` → `types.py` → `postgres.py` →
runtime advertisement → durable recovery. The old staged allowance is a separate existing
contract and must not be removed accidentally. No allowance or frozen policy was changed here.

### H4 — The retired cumulative Goal-text ceiling returned

`7077e0c7` removed the native cumulative 64,000-character cap after a real Alpen failure, while
retaining page bounds, authorization and shared call limits. Current `goal_lookup.py` again sums
every saved page/history string, counts repeated delivery repeatedly, and rejects above 64,000.

A pure probe with two individually valid 40,000-character pages succeeds in the old reader and
fails in the current reader. This is a synthetic algorithm counterexample, not a company request.
The original text-cap plan/report documents the intended policy; changing it now would require
the normal current-policy and frozen-runtime boundaries.

### H5 — Goal continuation tokens stopped owning their scope

`3bb054df` made the host bind an issued opaque cursor to its saved query, scope, page size and
watermark. Cursor-only continuation was possible; redundant model fields could not reinterpret
the cursor. Reauthorization and unknown/cross-session cursor rejection remained mandatory.

Current wire/domain parsing requires scope again and the reader compares repeated filters for
exact equality. The host binder is absent. The paired probe uses a cursor issued for H1 plus a
redundant currently issued H2 filter: old code binds H1 and reads the original scope; current code
rejects before reading. Authority containment survives, but lawful continuation is brittle again.

Affected boundaries: MCP query → Goal wire/domain decoding → saved receipt/cursor binding →
authorized catalog/page read → restart. The absent saved/generated continuation-sequence tests
were marked replaced by general native recovery tests, which do not preserve this law.

### H6 — Empty supporting State loses its write scope

`ea30c5f0` kept an empty non-direct Object context in the first model packet when current State
was absent or routing selected no entries. Current `_object_local_state_contexts` drops that
target. The reconciliation adapter interprets missing local context as `write_scope="direct"`.

The pure projection probe produces `visible_support_only` in incoming code and no context in
current code. The original `test_empty_support_only_target_keeps_scope_in_first_model_packet`
assertion disappeared inside a surviving test file. A neighboring nonempty-scope test is not an
equivalent replacement.

Affected boundaries: canonical target scope → bounded State selection/projection → reconciliation
packet → admission. Canonical publication still checks the real scope. This is contradictory
model input and a late-rejection risk, not demonstrated unauthorized publication.

### H7 — Reading issued Goal-basis originals again depends on Search

`650a11a0` and `9ff456b0` let navigation narrowly reauthorize and read originals named by issued
Goal basis handles, including handles serialized in JSON, without a new Search round or broad
context refresh. The session reader and navigation callback/Goal-handle collector are gone.

Current issuance records the basis tokens, but navigation reads only records already present in
the Evidence packet. A paired pure probe supplies an issued Goal basis token and an empty packet:
the old narrow callback supplies the original; current navigation rejects. Exact
`evidence:<issued-token>` Search remains an alternative while Search allowance remains. Therefore
the finding is lost direct authorized acquisition, not that all originals are unreadable.

Affected boundaries: Goal projection/issuance → navigation → session current authorization →
provider callback → delivered original/material credit. The former success/JSON-support assertions
were grouped under replaced shared-preparation tests without preserving their read behavior.

### H8 — Spent Search allowance became a generic tool error

`237733d6` represented exhausted Search as normal terminal feedback: zero remaining rounds and
“finish using issued context.” Current shared Search raises a generic ValueError; the actual MCP
exception mapping emits `search_memory_rejected` and raises ToolError. The specific normal
exhaustion branch is absent.

Affected boundaries: shared session budget → typed feedback → MCP result/error → remaining model
interaction and qualification. This is static wiring evidence. It does not prove that every model
or client necessarily aborts, or measure current repair frequency.

### H9 — Relevance agreement can be borrowed from another signal

`74b56d96` kept semantic similarity and independent pathway agreement scoped to an information
need. Current runtime flattens discovered entries into global `semantic_entry_version_ids`, then
adds those entries as semantic matches for **every** signal. Discovery results also lack the
original per-need/path attribution needed to justify that extra vote.

The paired pure routing probe gives signal one an Object match and signal two a semantic match.
Old code scores one pathway per need; current code manufactures a two-path agreement for signal
one. The same-name “cannot be borrowed” test survives, but now checks only lexical input and
does not exercise the global semantic-ID argument.

Affected boundaries: State discovery → result representation → runtime projection → per-signal
routing → bounded material selection. Effect depends on discovery being active. This is not a
fresh embedding/recall-quality result. A repair must retain current lexical/contextual routing
and restore correct attribution, rather than replace the entire module with the older snapshot.

## What the other integrations show

- **82b139f6:** 57 clean incoming source/test/config changes were discarded and 112 overlapping
  paths selected from the first parent. These are path-level candidates, not 169 proved defects.
  Original tool input restores whole directories from pre-merge HEAD, including clean incoming
  work, then resolves remaining conflicts. The prior
  [command-level investigation](consolidation-loss-investigation-20261026.md) preserves those
  original visible records. The nine findings above establish additional current consequences.
- **8f4c9f86:** the raw older capability freeze creates 38 parent-selection signals. The relevant
  comparison is its incremental `a8b07329..2c141e75` feature delta. All 55 runtime/test/script/
  migration paths were accounted for; none silently selects the old freeze. All 20 added/modified
  test functions exist at the merge and currently; five have later changed bodies and were
  inspected as evolving current consumers. Combined Ask/human-source/runtime/manifest intersections
  are explicit. No second broad discard was found in this merge.
- **fba6f1eb:** its one overlap is retrieval exports. The merge retains the independent replay
  resolver/payload exports as a union. It is a benign first-parent selection.
- **Other 13 merges:** no clean incoming drop or overlapping exact first-parent selection is
  detected by this screen. Combined edits can still contain implementation mistakes; this is
  not an all-behavior correctness certificate.
- **Manual checkpoints:** reviewed September semantic/perspective fast-forwards, September 16
  selected source-ingestion consolidation and explicit runtime cleanup, October freezes/ports,
  modular harness import, current-inquiry consolidation and later identity/storage integration.
  Their original reports distinguish selected deltas, preserved dirty dependencies, retired paths
  and actual qualification limits. Large change counts alone are not evidence of accidental loss.

All 120 SQL files from incoming main remain byte-identical at the merge, committed target and
working target, and all are named in their corresponding manifests. No checksum/missing-SQL
regression was found in that comparison. All 19 paths in September 16's explicit retired-runtime
manifest remain absent from current execution. These are positive static preservation controls,
not database-upgrade tests.

## Deliberate differences that should not be blindly restored

The dedicated-customer architecture `c060a99c` is a separately qualified isolated branch, not an
ancestor of the selected app. Its report explicitly excludes original-database migration and
deployment. The later compatible Alpen import does not claim to install that whole architecture.

The source-key-only identity writer in `bcecbab2` removed mention locators. Selected product
decisions in `DEC-20261011-FUZZY-RECALL` and October 24's historical-identity read decision explicitly
retain current span-based producers while supporting existing schema014 source-local history.
That is a documented contract reversal, not enough evidence to call it another accidental merge
loss. It does not prove that the latest invalid passage locators were caused by the merge.

Global ingestion-count inquiry expiry was deliberately retired by
`DEC-20260920-ALPEN-RECOVERY`; unrelated imports are not inquiry inactivity. The old expiry
implementation/test is not a missing current requirement. Similarly, the company-harness report
explicitly selects the shared capability lineage instead of installing an older parallel
Operating Program store. Old short-handle syntax and staged-only limits must be distinguished
from independent behavior that should have survived under the current wire.

## Why the earlier checks missed these

1. **Selection used snapshot recency instead of independent requirements.** A newer Ask/Learning
   snapshot did not supersede unrelated EOF, continuation, query and scope fixes. Clean changes
   were discarded alongside genuine conflicts.
2. **Later equality used a damaged reference.** Matching an already regressed snapshot, ancestry,
   or a generated public contract cannot prove preservation of its missing behavior.
3. **Replacement was assigned at the wrong granularity.** “Current recovery tests exist” does
   not account for cursor ownership, more-than-eight recovery, direct basis reads or neighboring
   document continuation. Retiring a protocol spelling does not retire those independent laws.
4. **Files and names survived while assertions changed.** Empty-scope coverage vanished inside
   a retained file. The semantic agreement test retained its name while dropping its relevant
   semantic input. A string/name-presence gate misses both cases.
5. **Integration proof favored the new app slice.** Request/harness publication and simulated
   feedback proved useful new boundaries, but did not replay earlier acquisition/pagination
   sequences. The last optimization repair was similarly too narrow to establish full incoming
   preservation. It should not have treated its replacements ledger as resolved evidence.

The core correction is a requirement/assertion preservation ledger against the independent
incoming behavior, with a successful native witness for any claimed replacement. It is not
another canonical store, model reviewer, broad snapshot rewrite or unconditional merge of old
branches. The existing gate can be strengthened after the source-selection decisions are made;
this read-only audit does not change it.

## Executed proof and smallest repair order

The audit executes only stdlib extraction of old/current navigation, Goal lookup, State projection
and routing functions against synthetic values. Eighteen probe records cover ten paired behavior
classes, including ordinary success controls and rejected cases with/without actionable feedback.
No application module, database or provider is loaded. These demonstrate algorithm differences;
they do not qualify SDK/native persistence, model decisions or production incidence.

Reproduce from this worktree with
`python3 artifacts/integration-history-audit-20261026/counterexamples.py` and
`python3 artifacts/integration-history-audit-20261026/additional_counterexamples.py`.
The JSON receipts and exact feature/file hashes are retained in the artifact directory.

Recommended repair sequence, **not implemented**:

1. Restore truthful empty-scope projection and authorized material acquisition: EOF/range feedback,
   direct Goal originals and frozen document continuation, through current authority and recovery.
2. Restore host-owned Goal paging and native query semantics across wire, callback, request,
   journal and recovery; preserve page bounds, shared allowance and staged-provider separation.
3. Restore ordinary Search exhaustion feedback and per-need relevance attribution using the
   existing machinery, retaining current new functionality.
4. Correct the existing preservation dispositions and port the original independent assertions
   to the current wire. Prove actual native acquisition→continuation→correction→publication→cold
   replay, with revocation and budget controls, before a separately authorized real-model gate.

Current identity-locator repair, full accumulated-history staging, first-attempt model completion,
corpus recall and production repair incidence remain unqualified. The nine findings do not explain
every current model mistake or prove that all other history is correct.

## Lifecycle and records

Added only the audit plan, report, scripts and compact static/probe artifacts. Updated current
position/journey and the reusable preservation lesson. No runtime, test, migration, schema,
configuration, frontend, package, AGENTS, preservation gate, ref or index is changed. No new
compatibility path, database copy, worker or cleanup obligation is introduced. Historical reports,
failed attempts and original receipts remain intact. Decisions/TODO need no new architectural or
approved deferred-work entry because this turn implements no replacement or policy choice.

The requirement→affected-path→executed-proof→remaining-gap inventory is the H1–H9 ledger above.
All findings are diagnostic and remain open for repair; the earlier proposed steps do not resume
automatically after this report.

Final custody checks: valid refs and HEAD match the starting census. Tracked status matches the
starting dirty checkout. All 29 files outside the audit records in the prior repair's 32-file
qualification manifest still match exactly, as does primary AGENTS. The three changed files are only
the current/journey/learnings records updated for this audit. This bounded byte comparison does
not claim hashes for every unrelated worktree file. No application test suite was rerun for this
read-only audit. See [closeout](../../artifacts/integration-history-audit-20261026/closeout.json).
