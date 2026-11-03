# Multi-source integration implementation roadmap

- **Date:** 2026-11-03
- **Basis:** [feasibility study](mcp-integration-feasibility.md) and
  [recommended architecture](recommended-ingestion-architecture.md)
- **Status:** proposed sequencing; no implementation or production authorization

## Goal and ordering principle

Qualify the smallest complete native ingestion core before adding sources or assistant-facing MCP
features. “Complete” means authorized historical inventory, restart-safe incremental sync, exact raw
custody, deterministic normalization, deletion/access reconciliation, and a provider-free plus live
proof for one declared resource/access matrix.

Do not create a generic MCP ingestion service, new schema, dual-write path, or new deployment role.
Use the existing connector runtime and process roles. Every phase below can stop independently
without leaving two canonical architectures.

Complexity below is a **reasoned relative estimate** from current repository readiness and provider
semantics, not a schedule or performance claim.

## Prioritization and integration contract

| Class / source | Mechanism | Required authentication | Main native endpoints or MCP tools | Historical strategy | Incremental strategy | Complexity | Critical dependencies | Main risks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Quick win — Jira | REST v3 + webhooks; Rovo MCP optional | OAuth 2.1 or admin-approved service credential; selected site/projects | JQL issue search, issue/changelog/comment/worklog/attachment/project/board/sprint REST resources; Rovo search/read only for interactive work | Ordered JQL plus paginated child resources | Secured webhooks, updated-time/ID overlap, project inventory | Medium | Existing Jira connector; project field/scope contract; webhook endpoint | Custom fields, permission drift, attachment limits, rate quotas |
| Quick win — GitHub | GitHub App REST/GraphQL + webhooks; official MCP optional | GitHub App installation with granular read permissions | Repository/issue/PR/review/comment/discussion/release/Actions/deployment APIs; GitHub MCP corresponding read toolsets for ad hoc access | Per-installation repository/resource pagination; commit-pinned code snapshot | Signed webhooks, failed-delivery audit, updated overlap, inventory | Medium | Existing GitHub connector; app registration; selected repositories | Private-code exposure, webhook loss, force-push/default-branch semantics |
| Quick win — Slack | Web API + Events API; official MCP optional | Internal/Marketplace Slack app OAuth with exact bot/user history scopes | `conversations.list/history/replies`, files/users and event subscriptions; MCP search/channel/thread tools only interactively | Paginated channel/thread backfill with time bounds | Signed events, dedupe, delayed retries, overlap/reconciliation | Medium/High | Existing trial connector; app distribution class; channel policy | Private/DM authority, severe commercial app history limits, hidden lifecycle events |
| Quick win — Notion | Data API + webhooks; official MCP optional | OAuth integration or least-privilege integration token shared to roots | Search/pages/blocks/data sources/comments/users/files; MCP search/fetch only interactively | Selected-root discovery and recursive block/data-source pagination | Signed webhook hydrate; selected-root/access inventory | Medium/High | Existing trial connector; API-version fixtures; root policy | Recursive topology, moves/access loss, expiring files, complex properties |
| Core — Gmail | Gmail API + Pub/Sub | Offline OAuth per mailbox or approved domain-wide delegation | messages/threads/attachments/labels, `users.history.list`, `users.watch` | Full mailbox inventory in explicit scope | Pub/Sub wakeup, history drain, full resync on invalid history ID | Medium | Existing provider-free connector; Google project/Pub/Sub; mailbox authority | Sensitive bodies, bounded history retention, watch renewal, per-user scaling |
| Core — Calendar | Calendar API + watch | Offline OAuth per subject or approved delegation | calendar list, `events.list`, `events.watch` | Full per-calendar event sync | `syncToken`, watch wakeup, full resync on 410 | Medium | Existing provider-free connector; exact calendar scopes | Recurrence/exceptions, cancelled copies, watch expiry, organizer vs attendee truth |
| Core — Drive/Docs/Sheets/PDF | Drive changes/watch + Drive/Docs/Sheets APIs | Offline OAuth or approved delegation; selected corpora | files/list/get/download/export, permissions, changes/startPageToken/list/watch; Docs get; Sheets spreadsheet/values get | Selected-root/shared-drive descendant inventory | Drain Drive changes; hydrate native documents; permission/root reconciliation | High | Existing Drive connector; extraction sandbox; root authority; business owner classification | Access-loss ambiguity, shortcuts/moves, large files/grids, malware, upstream workflow semantics |
| Core — Fireflies | GraphQL + signed webhook | Per-user/team API credential supported by plan | transcripts/user GraphQL resources and transcription-complete webhook; MCP get/search only interactively | Date-window/paginated transcript inventory | Webhook wakeup + hydrate; overlap window and transcript inventory | Medium | Existing provider-free connector; public HTTPS; principal coverage | Team coverage, processing delay/revisions, ZDR impact, shared quotas |
| Complex — Meet/Gemini | Meet API + Workspace Events + Drive | Google OAuth/service authority for selected subjects | conferenceRecords, participants/sessions, recordings, transcripts/entries, smartNotes; Workspace event subscriptions | Recent conference/artifact listing within retention | Artifact-ready events + recent reconciliation + Drive hydration | High | Google authority model; new Meet handling; Calendar/Drive relationships | Limited transcript-entry availability, late artifacts, generated-summary semantic ceiling |
| Complex — Telegram | Official TDLib user client | Dedicated consented user session and Telegram API ID | TDLib chat history/files and update stream; no MCP | Per-chat history traversal from persisted TDLib state | TDLib updates and gap recovery; per-chat checkpoints | High | Existing TDLib owner; legal/terms approval; hardened session store | Account/session compromise, flood waits, protected content, 50–100-group media volume |
| Experimental — Signal | Pinned unofficial `signal-cli` JSON-RPC only if approved | Dedicated linked device/account | receive/JSON-RPC and local device history; no official MCP/API | Device-transferred/local history only | Continuous receive while compatible/linked; no provider replay guarantee | Very high / uncertain | Named business need; legal/security approval; isolated key store | Unsupported client, relinking, server changes, key custody, incomplete history/lifecycle |
| Optional edge — official MCPs | Vendor-hosted MCP outside canonical sync | Separate user OAuth/service mode where vendor supports it | Vendor search/read tools; no cursor authority | None for canonical ingestion | None for canonical ingestion | Low/Medium | Concrete assistant/operator use case; tool allowlist | Prompt injection, data egress/retention, tool schema drift, accidental writes |

The class names indicate rollout order: quick wins reuse the strongest current repository evidence;
core integrations finish provider-free native work; complex sources add lifecycle or client-session
burden; Signal remains experimental/high risk.

## Phase 0 — confirm requirements and authority

**Purpose:** turn the unknowns into explicit installation matrices before credentials or code.

For each target company, record:

- provider plan/edition and tenant identifiers;
- installation principal and approved OAuth/API scopes;
- selected workspaces, mailboxes, calendars, roots/shared drives, repositories/projects, and chats;
- required history horizon, retention, deletion, legal hold, residency, and consent;
- content types, attachment/media byte limits, extraction requirements, and semantic ceiling;
- expected item and byte volume, peak event rate, RPO/RTO, and acceptable sync lag;
- whether DocuSign/Carta/Deel workflow state—not only Drive PDFs—is required;
- whether Telegram user-account ingestion and any Signal experiment pass legal/security review.

**Exit gate:** signed source/resource/access matrix and data-flow review. Any unknown authority stays
disabled.

## Phase 1 — live-qualify the existing highest-value connectors

### 1A. Jira

Use the existing REST/JQL connector with a narrowly selected project. Add/qualify secured webhooks
as wakeups, an updated-time overlap window, attachment handling, lifecycle reconciliation, and
rate-limit behavior. Prove restart, duplicate, changed payload, delete/access loss, and pagination.

**Exit gate:** one live project converges from empty state, survives missed webhook simulation and
restart, and produces the same canonical effect on replay.

### 1B. GitHub

Use a GitHub App installation with minimum repository permissions. Qualify repository/work-item
inventory, signed webhooks, failed-delivery audit/recovery, selected Actions/deployment records, and
the separate commit-pinned code lane.

**Exit gate:** one selected repository passes full backfill, webhook hydration, failed-delivery
recovery, force-push/default-branch change handling, access removal, and deterministic replay.

### 1C. Slack and Notion

Convert the successful controlled trial paths into governed production acquisition without changing
their canonical contracts.

- Slack: app distribution/rate class, exact channel authority, signed events, bounded history and
  thread recovery, membership/access reconciliation, file types, and deletion/edit proof.
- Notion: integration authority, selected-root closure, recursive blocks/data sources/comments,
  file expiry handling, signed webhooks, archive/trash/move/access-loss reconciliation.

**Exit gate:** selected corpus inventories reconcile to provider counts/digests; events can be lost
deliberately and recovered; current access revokes without deleting Evidence.

**Why first:** repository code and provider-free/live trial evidence already exist. These phases buy
production proof rather than another prototype.

## Phase 2 — finish Google and Fireflies live runners

### 2A. Gmail and Calendar

- Gmail: authorize explicit mailboxes, full-sync pages, persist `historyId`, configure Pub/Sub watch,
  drain history on wakeup, renew watches, and prove 404/full-resync recovery.
- Calendar: authorize explicit calendar subjects, full-sync pages, persist `nextSyncToken`, configure
  watch channels, renew/stop channels, and prove HTTP 410/full-resync recovery.

**Exit gate:** each selected subject passes live initial/incremental/reset/restart/access tests with
no credential or message body in logs/proof artifacts.

### 2B. Drive, Docs, Sheets, and PDFs

Qualify selected-root descendant closure, shared-drive coverage, Drive change tokens, watch renewal,
file moves, shortcuts, permissions, revisions, deletion versus access loss, Google-native export,
and PDF/text extraction limits. Hydrate Docs/Sheets only under Drive authority and preserve both
native structural data and exact exported/raw artifacts where available.

Classify every DocuSign/Carta/Deel folder:

- **file-evidence only:** Drive is the selected authoritative landing corpus; or
- **workflow evidence required:** create a separate future source decision for the upstream API.

**Exit gate:** one selected root and one shared-drive scope converge after moves, permission loss,
content revision, delete, and watch outage. Business owner signs the authority classification.

### 2C. Fireflies

Run the existing GraphQL/webhook connector with a real authorized user/team scope. Prove webhook
signature, delayed processing, date-window overlap, transcript update/reprocessing, participant and
speaker behavior, rate-limit backoff, and access removal.

**Exit gate:** complete provider-free proof is repeated live with redacted receipts, and principal
coverage is documented; no team-wide claim is made if the plan/credential only covers one user.

## Phase 3 — add native Meet and Gemini artifact handling

Extend the Google connector family, not a new generic connector:

1. subscribe to authorized Meet events through Workspace Events;
2. hydrate conference record, participant sessions, attendance, recordings, transcript resource,
   transcript entries, and smart-note resource;
3. capture transcript entries before their documented availability window expires;
4. relate Meet artifacts to Drive files and the Calendar event without merging their identities;
5. preserve transcript and Gemini smart note as separate evidence types;
6. reconcile recent conference records to recover missed events.

**Exit gate:** a controlled meeting produces Calendar, Meet transcript, smart note, and Drive
artifacts with stable relationships; late artifact generation, duplicate events, missing smart note,
and access removal are all proven.

## Phase 4 — Telegram controlled live qualification

Proceed only after legal, terms, privacy, and participant-notice approval.

1. Connect one dedicated user account through the already-pinned official TDLib path.
2. Select a small allowlist, then expand toward 50–100 regular cloud groups only after metrics are
   stable.
3. Exclude secret chats and content that Telegram marks unavailable/protected.
4. Measure daily messages/media bytes, peak update rate, flood waits, initial backfill duration,
   restart catch-up, edit/delete/reaction coverage, and session health.
5. Run one durable session owner; scale downstream per-chat normalization and byte-budgeted media,
   not parallel account sessions.
6. Prove persisted-session restart and update-gap recovery before any model route.

**Exit gate:** approved account and group matrix, stable restart/gap recovery, acceptable flood-wait
and lag metrics, explicit unsupported-content report, and no account/session security incident.

## Phase 5 — Signal go/no-go experiment

Default outcome is **defer**. Run only if Phase 0 records a named business need and legal/security
approval.

The experiment is local-only, read-only, and has no canonical Think route:

- pin a current `signal-cli` version and its transitive native dependencies;
- link a dedicated device/account; isolate its key store and backups;
- inventory exactly what history/media transfers and what arrives only after linking;
- prove regular receive, restart catch-up, update/reaction/edit/delete/group/attachment coverage;
- simulate primary-phone offline and device-inactivity/relink lifecycle;
- review GPL and dependency obligations, terms, consent, incident response, and key rotation.

**Go gate:** all required semantics are evidenced and owners accept the unsupported-client risk and
quarterly-or-faster compatibility burden. Otherwise close the experiment, delete the test linked
device/key material under an approved procedure, preserve only sanitized proof receipts, and record
Signal as unsupported.

## Phase 6 — optional MCP edge, after native convergence

This phase is not required for ingestion. Evaluate one official vendor MCP only if a concrete
assistant/operator use case exists.

Proof requirements:

- separate OAuth client/credential from acquisition;
- read-only tools and explicit tool allowlist;
- no canonical cursor advancement or Evidence writes;
- prompt-injection tests and write-tool denial;
- exact audit of user, server, tool, arguments, response digest, and data egress;
- latency, limit, outage, schema-change, and revocation behavior;
- documented data-retention/subprocessor impact, especially Fireflies ZDR and remote vendors.

**Exit gate:** bounded interactive value is demonstrated without becoming a fallback sync path. If
not, remove the MCP connection; no runtime migration is necessary.

## Cross-cutting verification suite

Every source must pass the applicable cases before activation:

| Gate | Required proof |
| --- | --- |
| Authority | Wrong tenant/principal/resource is rejected; scopes and selected resources are explicit |
| Initial completeness | Paginated corpus count/digest reconciles to an independent provider inventory |
| Incremental | Create/update/delete/access change reaches custody and canonical current state |
| Missed notification | Dropped webhook/watch event is recovered by native cursor or reconciliation |
| Restart | Crash before and after custody/checkpoint boundaries causes no loss or duplicate effect |
| Idempotency | Same source revision replays to the same command/Evidence; same identity/different payload conflicts |
| Cursor reset | Gmail history expiry, Calendar 410, invalid cursor, or equivalent triggers bounded full recovery |
| Rate limit | `429`/flood wait halts the correct quota key and resumes with jitter and no skipped cursor |
| Access | Revocation denies current use while immutable Evidence and audit history remain |
| Large object | Byte ceilings, resumable fetch where supported, extraction failure, and quarantine are visible |
| Secret hygiene | Tokens/session keys/raw sensitive bodies do not appear in logs, metrics, fixtures, or public proof |
| Operations | Lag, retry, drift, DLQ, and reconciliation metrics lead to a tested runbook action |

## Capacity planning inputs

Do not size from source count alone. Measure per installation:

```text
items/day, peak events/second, average and p95 item bytes,
attachment/media bytes/day, initial corpus items/bytes,
API calls/item, provider quota key, permitted backfill window,
normalization CPU/item, extraction CPU+memory/byte, desired sync lag
```

Then size four separately bounded queues: webhook hydration, steady incremental, initial backfill,
and large-object extraction. Kafka partitioning should preserve ordering where the source requires it
(for example installation/resource/chat), not maximize parallelism blindly.

## Rollout order and stop conditions

| Order | Source bundle | Why | Stop condition |
| --- | --- | --- | --- |
| 1 | Jira, GitHub, Slack, Notion | Most current repository implementation/live-trial evidence | Cannot prove lifecycle/access convergence in selected scope |
| 2 | Gmail, Calendar, Drive/Docs/Sheets, Fireflies | Provider-free cores exist; thin live composition remains | Live cursor reset or permission behavior differs from fixtures |
| 3 | Meet/Gemini | Clear native APIs/events; bounded addition to Google family | Artifact identity/retention cannot meet evidence requirement |
| 4 | Telegram | Native owner exists; legal/session/scale uncertainty remains | Approval absent, account instability, unacceptable gaps/flood waits |
| 5 | Signal | Unsupported provider path | Any required semantic or governance gate fails |
| 6 | Optional official MCP edge | Adds assistant convenience, not ingestion completeness | No concrete value or security/data-retention risk exceeds value |

## Records and cleanup

This roadmap proposes no compatibility path or dual writer. The native connector remains sole
semantic authority. Each implemented phase must update `journey.md`; update `decisions.md` only for
a newly resolved material choice; update `todo.md` when work is explicitly deferred/resumed/closed;
and update `learnings.md` only for reusable evidence.

When a pilot ends:

- revoke provider credentials and webhook/watch subscriptions not promoted;
- remove test resources and linked devices through provider-supported flows;
- preserve historical migrations and sanitized failure/proof bundles as evidence;
- remove experimental runtime wiring rather than leaving it disabled indefinitely;
- search all producers and consumers before retiring any contract;
- record what was removed and what remains, with owner and exact cleanup gate.

