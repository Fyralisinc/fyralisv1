# Proposed repair: structured material for continuous Learning

Status: implemented and bounded live-qualified on codex/unified-learning-conversation. Final v3
passes162 provider-free tests, four-pass frozen backlog, no-truncation/no-repeat display checks,
controlled correction of the new output and actual QA/replay. Failed v1/v2 receipts are preserved.
Production still uses standalone Learning; adoption remains separate. See
artifacts/unified-learning-structured-material/report.md.

Current delivery update, 2026-09-13: selection returns the first `MaterialContext` in
`prepared_question`; explicit preparation remains for later questions and material recovery.
The material/index/read meaning below is unchanged. See `fyralis-v1-learning-selection-preparation.md`.


## Outcome and failure to eliminate

The model should choose and read relevant State records, compare them and submit a grounded judgment.
It must not decode a JSON document embedded inside prompt prose, reconstruct a whole packet from pages,
or fetch the same packet to try another extraction expression. Both observed State and the synthesized
finding being reconsidered must be directly readable while retaining their different evidentiary roles.

Live evidence: old interface returned huge packets whose exec displays truncated; model made four
repeat preparations for wrapper inspection, embedded JSON parsing and progressively narrower filtering.
New interface moved the behavior to29 page reads and exhausted32 tool calls without a submission.
This is a delivery and navigation failure, not evidence that the model forgot all prior context.

Offline sizing across unique retained preparation contexts: maximum243,574 prompt characters,
79 distinct observed entries,17,760 characters for an observed index containing version ID/Object ID/
dimension/kind, and1,448 characters for the longest observed statement. These are Rook measurements,
not global guarantees. Use them to prove the small core before extending it.

## 1. Freeze and repair the diagnostic before more provider calls

Preserve current dirty work, original source DBs and all receipts. Record candidate code hashes,
local-main renderer provenance, CLI version, model/effort, selected question, issued histories,
reference/admission boundaries and budgets. Do not change runtime midway through an experiment.

Use corrected exporter handling for stdout=None. Independently retain public tool-call arguments and
client-visible outputs, including exec projection code/truncation markers, in diagnostic-only local
receipts. No hidden reasoning capture or persistent production telemetry subsystem. A completed final
string is insufficient: assert a settled question outcome and distinguish provider reference validation
from actual admission/publication. Test the recorder with a stub before spending model calls.

## 2. Separate stable instructions from structured context

Reuse the current semantic assessment guidance; put it once in the pass-level instructions before
questions are investigated. Extract a shared helper if necessary so standalone renderers and native
instructions cannot drift. Preserve existing renderer bytes where practical and explicitly record any
intentional wrapper revision. Keep per-question inquiry/repair instructions where their applicability
changes; do not lose them by blindly hoisting all text.

Do not return a question_prompt field or a FROZEN HYPOTHESIS CONTEXT string to native tools. Return a
structured object with stable, documented fields. Use actual typed MCP output schemas and a consistent
content/structuredContent representation. The expected model work must not depend on regex parsing,
JSON field ordering, a string marker, or choosing the correct layer of nested JSON.

## 3. Make preparation a compact investigation index

prepare_learning_question(seed_id) prepares trusted runtime context once and returns:
- seed_id, question and why_useful;
- target learned finding (exact ID, owner, dimension, full statement, synthesized kind), when required;
- inquiry question/resolution need when applicable;
- eligible owners including company fallback;
- a complete compact index of already-issued material: immutable entry version ID, Object ID,
  observed/synthesized kind, State question/dimension, and available version metadata;
- existing context-incompleteness flags and remaining Search status.

Deduplicate the index by immutable version identity while preserving which histories contain it and
all supported access/provenance relationships in trusted context. Do not infer event time from sequence
numbers or collapse independent occurrences merely because they involve the same Object. Reuse supplied
names where available; do not add another model call to label the index.

The target is inline so mandatory maintenance never begins with a failed attempt to read its own
conclusion. Other indexed statements are fetched by ID. Metadata is orientation, not observational
support. Do not drop contrary cases or selected historical versions to meet a presentation budget.

Repeated prepare returns the same compact index/current orientation, not a giant packet and not a hard
prohibition on rereading. A repeat is harmless/idempotent, though unnecessary repeats remain measured.

## 4. Replace generic packet pagination with exact record reads

Revise read_learning_material(seed_id, entry_version_ids) to accept a small batch of issued IDs.
Initial proposal: at most6 IDs per call, verified against actual serialized output size before adopting.
Return a consistent entries array of structured records: ID, kind, Object/owner ID, dimension, statement
and available provenance/version metadata. Read observed histories and active synthesized context;
reading a synthesized entry never makes it observed support. Reject arbitrary/unissued/cross-question
IDs without consulting broader storage or widening scope. Re-reading an immutable version returns
identical meaning and does not consume Search or invoke a model.

Remove the full-packet fallback, offset, next_offset and generic raw text response. Exact statements
remain verbatim. Do not split JSON or paraphrase a statement to fit. Bound complete-record replies;
if a batch does not fit, return a complete subset plus explicit remaining requested IDs, with guaranteed
progress. Establish that one maximum-valid entry fits the chosen client-visible response envelope;
if it does not, stop this core gate and resolve that evidenced case before implementation expands.
No silent omission, new storage cap or blanket increase in model context/tool-call budgets.

## 5. Use the same representation after Search

Retain the existing one Search round and retrieval algorithm. Search updates trusted context normally,
then returns only added/changed index records, changed owner/target/inquiry metadata, coverage flags and
compact Search receipt metadata. Use the same material record/index types as preparation and direct reads.
Do not resend nested Search-round histories. Preserve previously issued versions in trusted context.

Give explicit update semantics: missing fields unchanged, replaced metadata as specified, index entries
merged by immutable ID. Newly found records are immediately readable through the same reader. The model
can assess relevance from the updated index, read selected new entries and submit without preparing again.
If indexing alone proves inadequate in live testing, add a measured small relevant preview there rather
than silently repopulating the full packet. Do not preselect only corroborating observations.

## 6. Keep reasoning, admission and quotation work scoped

Preserve discovery selection, mandatory support-change challenges, case/lineage assessment,
company ownership, current quotation validation and bounded repair, publication, worker cutoffs and
replay. No new mandatory keep decisions or delivery-ack bookkeeping in persisted State.

Exact structured statements remove a copying obstacle but do not prove quotation generation is fixed.
Count first-attempt quotation failures in live tests. Stable source-span selection, if still needed,
is a separate change after the delivery gate, not an untested simultaneous citation redesign.

## 7. Prove the delivery core without a model

Use saved pre/postSearch Rook packets plus representative maximum-valid records. Prove:
- Every previously issued observed/synthesized entry is indexed and readable with exact text;
  mandatory target is directly accessible and learning kind remains explicit.
- Index plus requested records contain the same relevant information as authoritative context;
  no loss of prior historical versions, qualifiers or contrary cases.
- Repeat preparation is compact; direct reads deterministic; batch bounds report leftovers and progress.
- Readers reject unissued IDs; current access, scope and reference checks remain unchanged.
- Search updates reconstruct the current index and issue new readable records without duplicate histories.
- Real MCP listing, typed outputs, strict optional/required arguments and native command allowlist agree.
- Existing admission, quote repair, sibling preservation, replay and worker tests still pass.
- Serialized first preparation, direct reads and Search updates fit the measured client-visible budget;
  no double-encoded JSON or repeated entire histories in any active producer.

A small non-production data view/helper is sufficient; no database schema, migration, plugin, cache
service or new retrieval abstraction. This gate must pass before live requalification.

## 8. Re-run the diagnostic that failed

Use the same frozen Rook maintenance question and source versions with client-visible tracing.
Match the old baseline's model/effort/cutoff, one Search round,32 total tool calls and480s session timeout.
Declare single-question fixed-Search diagnostic limitations; no autonomous retrieval claim.

Acceptance requires: correct target read; exact relevant observed entries retrieved; supported submission
within the existing budget; no required information lost to truncation; no reconstruction of a whole
prompt or regex navigation; no page/prepare loop. Inspect the actual visible trace, not only server bytes.
Count total tools by purpose, exact-repeat reads, rejected lookups, quote repairs, total/uncached input,
output and elapsed time. Lower prepare count alone is not success. A useful core run should need roughly
prepare + a few batched reads + optional Search + a few reads + submit, leaving room for repair.

After the first pass, use three paired trials on the frozen question to check variability. Freeze order,
budgets and comparison artifacts. Do not hide failed attempts, average unsuccessful tasks into a claimed
speedup, or claim population-level superiority from this small screen. Retry timeouts only as separately
labeled fresh attempts, preserving uncertain outcomes and never duplicating writes.

## 9. Expand only after the exact failure gate passes

Exercise a real multi-question native pass on a fresh Rook clone, including cross-project comparison,
mandatory maintenance of a synthesized target, newly discovered contrary support and an unresolved
inquiry. Use actual Search and actual admission/publication. Do not substitute a reference-valid mock
for proof of stored semantic quality. Verify all selected questions settle, accepted siblings survive,
case qualifications are preserved and delivery work leaves sufficient budget for submission/repair.

Then repeat frozen-backlog drainage, isolated correction and downstream QA on fresh clones. Confirm
same-entry correction, unchanged unrelated heads, source fingerprints and call-free recovery. These
follow only after the small tests show semantic value; do not launch the full company run to debug the
basic interface. Explicit default adoption/merge remains a separate decision.

## Replacement and cleanup inventory

Added: small typed native context/index/record projections, focused tests, diagnostic receipts.
Modified: codex_cli.py native prepare/read/Search and wrapper instructions; codex_search_mcp.py tool
signatures/output schemas/strict inputs; native tool allowlist; shared instruction helper only if needed;
native MCP/semantic tests and diagnostic harnesses; relevant qualification docs.
Superseded and removed from active native paths: question_prompt tool field, embedded marker parsing,
raw packet read fallback, offsets/next_offset, observed-only reader restriction, whole nested Search
history delivery, guidance expecting prepare-afterSearch or bulk packet reconstruction.
Preserved: current Learning contracts and authoritative context, standalone and single-question paths,
production selector, migrations/databases, all dirty work and historical failed/successful receipts.
Schemas/migrations/configuration: no persistence change, migration or new feature flag. Ephemeral tool
schema changes are explicit. Tests and artifact readers must follow them. Old diagnostic scripts remain
historical reproductions, not active consumers. No dual-write/read transition or indefinite new compatibility
branch is needed for these non-resumable experimental provider conversations.

Owner: Learning runtime/provider integration. Exact cleanup gate: repository scan of every active native
producer/consumer finds no old packet/offset contract; tests and live acceptance above pass. Existing
standalone/test-adapter cleanup is still tied to explicit default adoption and remains untouched now.

Before implementation, record the accepted behavioral choice in decisions; at completion update journey,
learnings and TODO with actual proof boundaries. This plan alone changes no accepted runtime decision,
no live gate status and no existing implementation.
