# Authorized document continuation and tool diagnostics

## Core and lifecycle

Add explicit document revision, section ordinal/count and heading metadata to native
reconciliation. Add `read_document_sections(evidence:[issued handles])`: at most eight
seeds, returning their authorized immediate previous/next sections in the frozen document
revision. It does not search/rerank, spend Search rounds, expand trigger membership, or
publish neighboring routes. Hydrate the selected canonical IDs afresh and retain only
those IDs in existing session recovery JSON; prepare dependent context once per batch of
reads. Ordinary Evidence ranges remain section-local. Full section delivery never claims
full document coverage. Existing document normalization and historical section boundaries
are deliberately preserved.

Modify retrieval, native provider/MCP wiring, session recovery and reconciliation contracts.
Carry explicit document-read handles through SemanticRunRequest and its model-visible
Evidence boundary, so hydration alone cannot silently drop the newly delivered context.
Add the optional section count from existing document revision storage; no migration,
configuration, model change, worker, or compatibility flag. Non-native adapters keep their
existing behavior. Existing source reads and Search remain for their respective purposes.
Supersede generic range feedback with authorized bounds, exact failing path and next action.
Capture private tool requests before execution and terminal results before qualification
stop; safe progress carries identifiers/counts only. Unify rejection counting per request.
Do not change historical receipts or make diagnostics an authorization cache.

## Proof and closeout

Tests cover split-document traversal, current authorization/frozen revision, recovery,
unchanged trigger/routes/Search budget, whole-section versus document scope, mixed invalid
ranges, and a real MCP/process stop retaining the rejected request and specific feedback.
Run focused unit/integration checks before the broader assimilation/static gate. The user
then explicitly authorized one isolated repeat of batch 126 for latency. Preserve model
and reasoning settings, frozen batch membership and one-call/stop-on-rejection rules; do
not resume the broad continuation. Unit tests alone do not establish live model behavior
or whole-batch latency.
Preserve V36 and prior bundles/databases. Update current/journey, decisions for the new
navigation boundary and learnings for the diagnostic gap; no unrelated cleanup or deferral.

## Live follow-up: consistent Investigation expiration

V37 reached cached preparation reuse but final catalog completion included one logically
expired Investigation excluded from the initial catalog. Retire the `before_run` switch:
all lookup paths project expiration consistently. Final publication reuses its checked
PreparedIdentityContext expiration list, avoiding another activation read. Modify runtime,
app wiring, focused tests and safe catalog mismatch diagnostics. No schema, migrations,
configuration or provider contract changes. Preserve canonical expiration writes, true
catalog-change rejection, V37 and all earlier receipts. After focused tests, replay the saved
proposal on a new isolated clone with provider calls forbidden; this is publication recovery
proof and does not substitute for the measured V37 live latency.

V39 replay passed admission but exposed the corresponding writer omission: apply_effects
included projected expiry in its receipt without persisting it before novelty checks.
Modify the existing writer to apply those prepared expirations first in the same transaction;
prove actual writes, rollback and idempotent replay in the catalog composition gate. Preserve
V38 terminal-failure acknowledgement and V39 failed publication. No new persistence schema or
retry policy. Qualification must explicitly reconstruct an outcome-free prepublication
checkpoint in a private clone; ordinary terminal failure acknowledgement is not success.

V40 saved replay succeeded (17/17, zero calls, validation0.235s). Fresh live V41
used document continuation but still requested4200:12000 on3621chars. Retire fatal
nonnegative reads past EOF: return empty end_of_record with exact boundary and guidance,
keep valid sibling reads, never credit empty reads as Evidence. Retain rejection for
invalid types/negative/reversed ranges and fresh authorization/revision checks. Update
native guidance and MCP description; preserve schema and diagnostics. Add unit and real
MCP stop-rule regression before another isolated live latency attempt.
