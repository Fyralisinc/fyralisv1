# Goal catalog and native repair simplification

Status: implemented in the current repository with focused provider-free
proof. The full Alpen run remains user-paused; full-path Goal coverage and
latency effects are not qualified. See the [implementation report](../reports/alpen-repair-core-fix-20260928.md).

2026-09-28. The user authorized fixing the causes found in the paused full
Alpen repair audit. The v149 worker and heartbeat remain paused; this change
does not retry batch 17 or alter any frozen bundle.

## Small executable core

An existing-owner Goal ADD should require an issued owner in the frozen Goal
scope, issued supporting Evidence, access and version checks, and canonical
publication. Reading every earlier Goal is orientation for the model, not a
mechanical condition for a supported write. Remove the hard complete-catalog
admission check and the host's automatic catalog sweep on terminal rejection.
Keep scoped `lookup_goals` available when comparison is useful, and say plainly
that an incomplete catalog cannot prove novelty. Test partial and hidden catalogs
alongside unissued-owner, unsupported-Evidence and publication safeguards.

The native amendment tool should expose the accepted path-replacement shape in
its input schema. Preserve the existing nested `amendment` wire, digest behavior,
legacy belief/source amendments, and canonical revalidation. Do not silently
normalize malformed paths into a different proposed Goal group.

## Lifecycle and proof

- Modify Goal admission, native prompt and MCP amendment schema. Retire the
  `goal_catalog_incomplete` process rejection and native pre-repair owner sweep.
  Advance the native prompt to v142 with unchanged v56 wire; frozen v149 retains
  its v141 reader.
  Preserve Goal lookup, version/history/pagination, source and identity checks,
  publication fences, and historical frozen readers/receipts.
- Update active runtime callers and focused tests. Scan Goal store, lookup,
  provider, State review, app composition, scripts, evaluation adapters and
  public contract snapshots for old completeness requirements. No database
  schema, migration, configuration, feature flag or dual runtime path is added.
- Provider-free tests prove mechanical acceptance and rejection boundaries;
  source-first review of captured proposals assesses the immediate duplicate
  risk. This does not prove live-model Goal coverage or full Alpen quality.
  Any future live continuation needs a newly frozen compatible version and the
  user's explicit instruction to resume the paused run.

For Fireflies transcript quotes, modify only the raw-source locator so a
substantial contiguous passage under one exact speaker label can locate the
speaker when the supplied quotation omits a lead-in. Preserve source offsets,
canonical raw support, explicit occurrence behavior and repeated/wrong-speaker
rejection. Retire a repair for the two captured batch-15 speaker omissions;
Jira/Markdown anchoring and all other identity contracts remain as they were.
