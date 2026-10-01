# Alpen failure detection and recovery

Alpen is paused at V62, after completed batch 152 and failed preparation at 153.
These commands do not imply permission to resume. Use the repository-owned worker
for future runs; do not edit historical workers, databases, receipts or manifests.

## Cheap checks first

Run in the committed checkout, with the qualification extra:

```sh
PYTHONPATH=src:. uv run --extra qualification python -m scripts.alpen_recovery diagnose /absolute/failed-bundle
PYTHONPATH=src:. uv run --extra qualification python -m scripts.alpen_recovery plan /absolute/failed-bundle
PYTHONPATH=src:. uv run --extra qualification python -m scripts.alpen_recovery replay /absolute/saved-suite/suite.json
PYTHONPATH=src:. uv run --extra qualification python -m scripts.alpen_recovery gate --receipt /absolute/new-gate.json
```

`diagnose` reads metadata and repair selectors, never judges model answers.
`plan` adds read-only database route and durable-draft checks. They do not clone,
call models, mutate canonical data or launch workers. Inspect the specific failure,
fix an evidenced defect, and run its focused test before the full gate. The full
gate runs focused regressions first, static boundaries second and the remaining
integration checks last, failing immediately within each stage. The receipt binds
passing results to hashes of the runtime that will be copied.

`replay` takes `cases`, each with a name, readable_evidence handles, and previous,
repair, feedback and expected artifacts. Each artifact has path and sha256. This
only tests local edit application and exact comparison. It does not substitute
for canonical admission or authorize a write. Keep real-source fixtures outside
Git with their original receipt/database provenance.

## Explicit preparation and launch

After a user authorizes continuation, export the existing embedding credential
into OPENAI_API_KEY without printing it. The worker intentionally does not read a
hardcoded developer-home credentials file. Prepare with:

```sh
PYTHONPATH=src:. uv run --extra qualification python -m scripts.alpen_recovery prepare /absolute/failed-bundle /absolute/new-sibling-bundle --database new_unique_database --gate-receipt /absolute/new-gate.json --through-batch 153
```

The example limits the next run to batch 153 while retaining the entire frozen
remaining plan. Omit `--through-batch` only when the full continuation is authorized.
Preparation never launches. It rejects live workers (including orphan children),
uncommitted/untracked runtime code, stale proof, insufficient disk, existing
destinations, missing routes and partial/noncontiguous publication. PostgreSQL
clones the preserved source directly, without canonical edits. Clone receipts and
hash checks remain even if preparation fails. No automatic cleanup deletes data.

If an unchanged raw response must be replayed, pass `--replay-spec` with a JSON
object containing `request` (saved prompt/schema file), `response` (saved bytes),
`response_sha256`, and `stage`. Use `--first-batch-call-cap 0` for deterministic
replay; use 1 only when an explicitly justified localized review is allowed.
Existing durable drafts recover through the normal runner and are revalidated.
The runner stops if raw replay input differs, rather than guessing compatibility.

Launch only when authorized:

```sh
PYTHONPATH=src:. uv run --extra qualification python -m scripts.alpen_recovery launch /absolute/new-sibling-bundle
```

This freezes imports to the bundle's runtime. One supervisor lock covers the
worker lifetime; worker.pid names the supervisor. SIGTERM to that PID is forwarded
to the child for cleanup. A second launch is rejected. Every physical embedding
attempt counts toward the same 64-call/500,000-input-token batch limits; at most
three attempts per embedding request. The semantic cap remains one physical call,
and the worker saves repair input before blocking a second call.

Failure writes recovery-summary.json immediately. Worker exits produce a local
macOS notification and notifications.jsonl; missing/disabled desktop notification
support does not alter the batch outcome. A supervisor catches unexpected exits
and records unexpected-exit.json. The scheduled monitor remains a fallback and
must be deliberately updated/resumed for the new bundle. Provider silence still
uses the existing deadline; lack of visible events alone does not prove a hang.

New worker embedding receipts are attempt events, rather than one row per logical
request. Count `embedding_attempt_started` events (or read the cumulative
`physical_calls`) for spend; do not count every JSONL line as a call. Started and
completed events share their attempt number, and completed events contain safe
error/retryability diagnostics. Historical receipt formats remain unchanged.

The runtime inventory includes package resources, including the signal catalog and
migration manifest. After copying, preparation loads those resources in a fresh
process rooted at the frozen tree before creating a database or invoking providers.
Hash equality alone does not establish that an inventory is complete. V62's failed
incomplete copy remains preserved; use a new gate receipt for corrected code.
