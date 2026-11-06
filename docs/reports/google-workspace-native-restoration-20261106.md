# Google Workspace native restoration — 2026-11-06

## Result and bounds

Gmail, Calendar and Drive/Docs/Sheets now expose only their native acquisition paths. The three
source packages and shared Google Workspace DWD package contain no `fyralis.connectors.mcp`
dependency, MCP module or MCP export. Existing native implementations were already authoritative;
restoration removes the additive, non-canonical MCP experiment rather than changing native provider
requests or introducing another writer.

Base: `9dbd7967795ab5fd59be9bb61db3f5bf5c2c3aa6` on
`codex/native-a-google-workspace`. Python: 3.12.3, using the existing repository virtual environment.
No dependency, lockfile or environment installation was changed.

## Lifecycle accounting

- Added: this provider-free closeout record. No runtime, schema, migration, credential,
  configuration, feature flag or compatibility path was added.
- Modified: the three source package export lists; Gmail and Calendar native plans; all three
  source-MCP plans; and the Google MCP runbook's retirement notice.
- Retired/deleted: nine source-local MCP adoption/ingestion/type modules; three Google MCP
  qualification entry points and their Google-only helper; three MCP ingestion test modules and
  the Google MCP helper/runner test; eighteen synthetic MCP-only fixture files.
- Preserved: shared Workspace DWD authority, opaque key references, explicit subject/scope fencing,
  Directory admission, token cache/refresh/one-401 remint and source composition; user-OAuth native
  qualification; Gmail History recovery, MIME, attachment and push semantics; CalendarList, Events,
  ACL, recurrence/cancellation and sync expiry; Drive inventory, permission, content and revision
  fences; Docs first-section-break omitted-zero handling; Sheets and PDF behavior; exact raw
  custody, native deterministic normalization and provider-off replay. Existing canonical/access
  paths, migrations, historical reports, failed bundles and receipts remain unchanged.

The removed synthetic fixtures describe the retired executable experiment, not failed-run or live
custody evidence. Historical source plans and the now-retired runbook retain the design record.

## Executed proof

Before deletion, the focused Gmail/Calendar contracts, Drive native client and shared DWD/Directory
gate passed: **69 tests**. After removal, every Google-family connector, application and native
runner test file was selected with PostgreSQL tests explicitly excluded:

```bash
mapfile -t google_tests < <(rg --files tests/connectors tests/app tests/scripts |
  rg '/test_(gmail|google_calendar|google_drive|google_workspace).*\.py$' | sort)
/home/sarthak/fyralis_with_spammer/fyralisv1/.venv/bin/pytest \
  --historical -m 'not postgres' "${google_tests[@]}"
```

Result: **239 passed, 2 skipped, 140 deselected** in 90.37 seconds. The two explicit skips are the
opt-in Gmail representative-load and Drive mixed-content representative-load gates. The 140
deselected cases require PostgreSQL; no database-backed integration result is claimed.

The passing native runner tests capture through injected providers, remove their synthetic token
variables, reject any replay-time Google client construction and reproduce the exact receipt for
all three sources. DWD tests use synthetic service-account/token material and source-local HTTP
fixtures; Directory selection tests require source-grounded active users. This execution does not
repeat the external spammer qualification and does not contact Google.

Scoped Ruff passes across all four Google packages and four retained native/DWD runner scripts.
Affected strict mypy with `--follow-imports=silent` passes for the three edited source export files
and shared Workspace package (**7 source files**). `git diff --check` passes. No live credentials,
provider calls, models, canonical writes or production activation were used.

## SHARED-SEAM integration obligations

The integration owner must resolve these shared consumers before whole-repository collection and
source-MCP cleanup are complete:

1. Retire `tests/connectors/test_mcp_collaboration_google_adoption.py`, which still imports the
   removed Google adoption modules alongside Slack and Notion. It is outside source-family
   ownership and is intentionally not edited here. Preserve its combined historical proof at
   `tests/fixtures/mcp/adoption/collaboration-google-provider-free-v1.json`.
2. Update the Google rows of `docs/runbooks/mcp-live-qualification-playbook.md`; they still name the
   retired entry points. The Google-specific runbook itself is marked retired in this change.
3. Reconcile shared source capability/adoption registries, composition, global exports and learning
   records at integration. The audit found no other executable consumer of removed Google symbols
   beyond the cross-source adoption test. Do not revive a source-MCP fallback to satisfy it.

The shared connector MCP package, global app/CLI/composition and exports, pyproject/lockfile,
migrations/release manifests, model-side MCP Search and all other source packages were not edited.
Shared journey/decisions/todo/learnings updates are owned by the integration owner. No reusable
native parsing lesson or new source-behavior decision was introduced here; the accepted restoration
decision already governs removal.

Live administrator-approved DWD, DWD Docs/Sheets hydration, deployed watch/authentication,
credential delivery, real quota/revocation and production operation remain their existing external
gates. Provider-free restoration does not establish those outcomes.
