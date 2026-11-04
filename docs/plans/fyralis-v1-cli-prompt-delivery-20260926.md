# CLI prompt delivery repair — 2026-09-26

## Observed failure and lifecycle

The fresh 18-source v130 call emitted no CLI event/tool result for more than five
minutes. OS sampling shows `codex_exec::resolve_root_prompt` blocked in stdin
`read_to_end`. The host retries `communicate` after one second with input=None;
if the first attempt did not finish writing, subsequent attempts do not register
stdin for writing and the child cannot receive the remaining prompt/EOF.

- Added: delayed-stdin, large-prompt provider-free regression and versioned live
  retry receipts. Preserve the first setup failure and stalled CLI stack/events.
- Modified: the existing CLI transport feeds prompt through a private temporary
  file. Existing stream polling, timeout, abort and process-group cleanup remain.
- Retired: timed pipe input delivery and its first-attempt flag. No fallback path.
- Preserved: command flags, selected model/effort, prompt text/schema, observation
  redaction, lease callbacks, response files, failed databases and production pause.
- Consumers: all providers using codex_transport._run_process; injected/scripted
  runners keep their existing call signature. Focused transport/timeout tests must
  pass before the unchanged 18-source semantic batch is attempted again.
- Contracts, schemas, migrations, configuration: unchanged. No new abstraction,
  feature flag, background task or compatibility path. Temporary file is scoped to
  the transport invocation and removed at exit; no new persisted prompt copy.

Gate: reproduce the delayed-stdin failure without a model call, then deliver every
UTF-8 byte/EOF despite exceeding the first poll. Preserve timeout/cancellation and
child-group cleanup. Resume the same authorized semantic gate with a separate
artifact directory and frozen transport hash. Do not count setup/transport failure
as live semantic rejection or substitute a scripted result for the live gate.

## Live follow-through: Goal lookup completeness

The completed retry rejected its first joint submission with
`goal_catalog_incomplete`. Restoring an earlier scoped lookup unconditionally
marked a freshly loaded complete catalog incomplete, including newly created
owners with no prior Goals. Three redundant empty lookups repaired the flag.

- Modify only lookup/catalog composition: a read within the catalog's already
  covered scope cannot invalidate its completeness at the same watermark.
- Retire the unconditional completeness downgrade for covered reads; preserve
  incomplete, truncated, inaccessible and outside-scope lookup behavior.
- Add focused regression and replay the captured first submission in a separate
  target, with its real Search/lookup prefix and no model invocation.
- Consumers: runtime lookup, restoration and Search scope expansion all use
  `merge_goal_lookup`; canonical ADD admission remains unchanged.
- Contracts, schemas, migrations, configuration and prompts: no change. Preserve
  the original live rejection, subsequent amendment and all failed bundles.
