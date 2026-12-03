# Shared Learning source-read contract

2026-11-12. Branch `codex/multimodal-ingestion-20261111`, baseline `925b96ee`.
Implements the correction proposed by the
[recurring-error investigation](source-reference-error-root-cause-20261112.md).
**Implemented and provider-free correction/publication/fresh-process proof passed in both actors.**
No paid models, company-data change or paused-run continuation.

## Requirement and acceptance gate

Schema and resolver agree on supported exact references. Caller-correctable malformed, ambiguous
and unavailable references produce safe actionable feedback across ordinary search, comparable-read
reuse and direct/paged reading in both native and standalone MCP. Explicit correction must discover
an available locator, read its complete pages, publish accepted learning and cold replay. Failed
reads must not become evidence of absence or consume publication correction allowance.

Start with the focused failing native lifecycle regression, then run the same lifecycle for both
actors, existing unavailable/authority/host controls, source identity/work-count and conversation
continuation regressions, and prompt/schema checks. No live models are authorized or needed for
this provider-free proof. Current source-bound model qualification becomes stale after this change;
an old passing receipt must not authorize dispatch on the candidate.

## Lifecycle inventory before runtime changes

- Add one shared exact-reference type/pattern to existing retrieval contracts; narrowly classify
  caller-correctable source-reference errors. Add a shared semantic read-error translator and
  typed model-facing feedback using the existing MCP rejection boundary.
- Modify SearchRequest, both Learning tool schemas, the parser's safe reference errors, ordinary
  search/direct reading/alias reuse, both MCP wrappers and shared Learning prompt instructions.
  Add focused lifecycle regressions and a named family preservation gate.
  The final global consumer scan also identifies Ask's exact-source producer as a concrete
  dependency of the shared request type; its normal input-error/release/replay boundary is covered.
- Supersede the source-miss-only feedback helper with shared source-read feedback. Preserve the
  public `LearningSourceUnavailable` semantic port and historical serialized requests/results;
  there is no temporary compatibility flag or second reader/writer.
- Preserve exact source membership, fresh authorization, snapshot/continuation binding, successful
  alias reuse/work bounds, host/stale/permission failures, admission/publication rules, tool limits,
  allowances, human pauses, original company data and all prior proof artifacts.
- No database table/migration, worker, dependency, configuration, frontend or company-data change.
  Tests use owned empty synthetic fixtures with their existing OID/client-checked retirement.
- Records: this report plus current/journey, the reusable lesson and the resolved behavioral
  decision. TODO changes only if actual recorded work completes or a human agrees to defer it.

## Executed proof and remaining gaps

The initial native regression reproduces the saved `A-197` failure at the real MCP boundary:
schema-valid input, generic error and no structured corrective result. Its
[baseline receipt](artifacts/learning-source-read-contract-20261112/baseline.json) pins the failed log.

The implementation reuses the existing boundaries:

- `retrieval.types.SourceReference` supplies the same grammar and guidance to SearchRequest and,
  through the public `LearningSourceReference` alias, all four native/standalone source argument
  schemas. The parser uses the same pattern. Existing supported locator/key forms are preserved.
  The executable grammar comparison caught a trailing-newline difference between Pydantic and
  JSON Schema; a compiled exact-end pattern now agrees across both and the parser.
- `RetrievalSourceReferenceError` narrowly identifies malformed/ambiguous source addresses while
  retaining `RetrievalHandleError` ancestry. `_learning_source_reads` translates only that class
  and `RetrievalNotFound` at ordinary search, direct/page reads and comparable-read alias reuse.
  It names the affected `source_reads`, `source_locator` or legacy `questions` field.
- The existing MCP contract server delivers typed source feedback as structured content with
  `is_error=true`. Both actor wrappers journal the safe result before returning it. The SDK wraps
  deliberate ToolError once; the contract server unwraps only that expected wrapper. Unknown,
  stale, budget, unauthorized-handle, permission and trusted-host failures are not reclassified.
- Malformed schema inputs use the existing structured argument rejection and issued schema.
  Ambiguous/unavailable inputs use the shared safe codes and correction instruction. No rejected
  locator, private exception text or hidden source candidate is echoed; no broad search silently
  substitutes for an exact read.
- One shared source-reading guide reaches standalone exploration/publication and both native
  phases. It distinguishes labels from addresses, asks for an explicit corrected query/read,
  follows issued continuations and preserves an evidence gap. Scientific prompt advances v82→v83;
  a byte-inverse prompt regression preserves surrounding phase policy exactly.

Only source_reads item pattern/description changed in seven existing public model snapshots.
There is no new serialized State/source-page field, table, migration, dependency, flag, worker or
frontend behavior. Existing successful historical checkpoints remain covered by replay controls.

Ask's `_product_source_references` is the other active string-reference producer. Its existing
reader already handles unavailable/ambiguous sources; moving malformed-reference rejection into
SearchRequest initially exposed a raw ValidationError. A focused failing case reproduces that.
Ask now maps only request-construction validation to its existing safe QuestionNotAnswered result,
before retrieval/model contact. It does not catch validation of trusted retrieval results. Five
existing/extended exact-source cases prove ordinary, missing, ambiguous, bounded and malformed
input, explicit correction, cited release, saved replay and access withdrawal/restoration.
[Dependent producer proof](artifacts/learning-source-read-contract-20261112/ask-dependent-final.log).
The similarly named `EvidenceNavigation.source_reads` is a passage-read output, not a producer of
this string-address contract; it remains unchanged.

### Actual successful lifecycle

The same provider-free program exercises the actual current CLI callback wiring, real local MCP
HTTP/SDK, native retrieval and canonical publication for both actors:

1. Reject malformed search and direct-read references through their issued schema, preserving
   current research. Deliver structured safe ambiguity/missing-source feedback through both tools.
2. Exercise legacy exact-read question shorthand, including a late parser error, and both key and
   cross-instance locator ambiguity. Field feedback identifies the actual corrective input.
3. Explicitly discover a real available locator by a distinguishing query; verify that locator
   actually appeared in delivered material before using it for an exact read.
4. After an exact search, attempt an unavailable/ambiguous new reference with the same questions,
   traversing comparable-read reuse in the native actor. Failed attempts leave issued context
   unchanged. The same error contract holds through standalone acquisition.
5. Read all eight originals over multiple issued pages. Verify exact membership and frozen
   snapshot. Native Learning also reads selected State material, finishes its explanation and
   publishes one capability. Both actors publish learned State and acknowledge idempotently.
6. Reconstruct from durable state, then run a truly fresh Python process with every provider path
   blocked. The saved result replays and its State-write receipt matches the original.

Each actor journals five ambiguity outcomes, four unavailable-source outcomes and one late-parser
invalid-reference outcome, in addition to its two schema rejections. All complete explicitly;
these errors do not exhaust or spend the publication correction allowance.
Unavailable originals and genuinely colliding source addresses retain an evidence gap; the
successful corrected read uses a uniquely addressed source actually delivered by discovery.
[Native receipt](artifacts/learning-source-read-contract-20261112/native.json),
[standalone receipt](artifacts/learning-source-read-contract-20261112/standalone.json).

### Checks, preservation and limitations

`make test-learning-source-reads PILOT_PYTHON=.venv/bin/python` is the rerunnable focused gate.
The first complete group yielded **53 passing surrounding checks** and two failures in the new
fresh-process fixture, which initially decoded JSON with the strict Python-value entry point.
Correcting it to `model_validate_json` and adding the late-parser shorthand case yields **two
passing complete lifecycle cases**. The 53 unchanged Learning checks were reused on unchanged Learning runtime:
source availability/private/future/tenant controls; alias identity, bounded work and legacy replay;
complete source/history/conversation continuation; prompt preservation; and trusted-host aborts.
Only an AST-identical indentation correction followed execution. The failed fixture log stays
private with its [compact result/hash](artifacts/learning-source-read-contract-20261112/focused-controls.json).

Final active-path/consolidation, architecture and public-contract checks pass. Focused lint passes.
Targeted typing reports the same preexisting `prepared_question.get` attr-defined error in
`codex_search_mcp.py` as the baseline; no new error was reported across the seven selected modules.
The unrelated semantic package's preexisting reexports/long-line lint issues were not repaired.
[Executed evidence and exact source hashes](artifacts/learning-source-read-contract-20261112/receipt.json).

All 107 existing preservation obligations retain their test bodies, setup, assertions and
rejections. The source-miss helper mapping deliberately moves to shared source-read feedback.
Twenty-four file-level input-pin groups were reviewed against the actual baseline and updated
with an explicit [preservation review](artifacts/learning-source-read-contract-20261112/preservation-review.json).
No old test or gate is removed. A new non-removable source-read correction obligation pins the
complete two-actor lifecycle and schema/fault controls; regular Learning-audit and operation gates
also select the new checks. Unrelated performance/suite results are not claimed anew.

Fifteen recorded owned empty fixture databases are absent on the final catalog check; other
standard fixtures enforce their existing exact-OID/client/drop/absence teardown. No full company
copy was made or original-company database connected. Five protected study/approval/ledger files
remain byte-identical; old live allowances, evidence, pauses and failed receipts remain intact.

Removed now: the miss-only feedback helper and its duplicated translation catches. Preserved as
a supported public port: `LearningSourceUnavailable`, now a subtype of the shared read error.
No temporary dual architecture or agreed cleanup deferral is introduced. Current/journey, the
meaningful decision and reusable lesson are updated; TODO needs no new entry.

**Remaining gaps:** these are authored provider-free correction/publication/recovery proofs.
Autonomous model use of the new feedback, useful inquiry quality under the new prompt, failure
incidence, latency and production operation are unqualified. Existing source-bound live/audit
receipts are stale for this changed candidate. No old allowance was reopened and no fresh paid
execution is authorized by this proof.
