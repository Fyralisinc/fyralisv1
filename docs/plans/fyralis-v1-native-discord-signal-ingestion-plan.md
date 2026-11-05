# Fyralis V1 native Discord and Signal ingestion plan

- **Date:** 2026-11-04
- **Status:** Provider-free acquisition cores and guarded native Discord and Signal qualification
  runners are implemented and locally qualified. Live provider/account-linking, deployment,
  canonical promotion and production operation remain deferred.
- **Supersedes:** only the Discord loopback-MCP-shim and Signal MCP-unavailable implementation
  boundaries in `fyralis-v1-five-mcp-source-integrations-plan.md` and DEC-20261104-556.

## 1. Decision

Discord and Signal are native sources, not MCP sources.

- Discord uses one bot/application authority over the official Discord REST API and Gateway. REST
  provides bounded current-state/backfill observations; Gateway dispatches provide the ongoing
  edit, deletion, reaction, membership, role, channel, thread, scheduled-event, audit and other
  lifecycle horizon. Neither surface alone is complete.
- Signal has no conventional official bot or history API. The only implemented boundary is an
  explicitly unofficial, locally managed `signal-cli` linked device over a Unix socket. It admits
  exact live/sync receive notifications for one owner-approved account and never claims arbitrary
  pre-link history, organization inventory or official Signal support.

Both sources are disabled by default. Exact bounded provider/bridge bytes enter raw V3 custody
before strict parsing. Provider-free fixtures prove contracts, not live compatibility or operation.

## 2. Lifecycle inventory

### Added

- Discord native authority, REST client/exchange contracts, strict message and lifecycle parsing,
  guild snapshot traversal, Gateway cursor/capture, rate/access outcomes, coverage receipt,
  message Evidence bridge, fixtures and focused tests.
- Signal linked-device authority, strict JSON-RPC receive parsing, raw-custody service, event and
  privacy contracts, exact coverage receipt, fixtures and focused tests.
- A disabled-by-default Signal qualification runner/runbook with protected reference-only state,
  exact executable/version checks, supervised manual-subscription Unix socket, fixed privacy flags,
  external capture custody, provider-off replay and a fail-closed interrupted-run boundary.
- One raw-only Signal Kafka topic and local development manifest row.
- One cross-source trust/topic test distinguishing provider MCP sources from native Discord and
  Signal.
- A disabled-by-default Discord official-bot qualification config/runner, protected external file
  custody, REST restart journal, Gateway cursor/frame replay, content-free receipt and runbook.

### Modified

- Discord and Signal package exports now expose only the native boundaries.
- The raw topic catalog admits Signal; Discord retains its existing raw topic.
- Current plan, decision, TODO, journey and learning records describe the native boundary.
- Discord authority can additionally bind an exact admitted channel set. Empty retains the
  provider-free core's current-accessible semantics; live qualification requires a nonempty set.

### Superseded, retired and deleted

- Discord's disabled loopback MCP authority, connector, tool profile, parser fixtures and MCP tests
  are replaced, not retained as a fallback.
- Signal's executable MCP-unavailable placeholder and tests are replaced by the local linked-device
  boundary.
- No active provider runtime or canonical writer is retired because neither old path was deployed.

### Deliberately preserved

- Raw custody V3, immutable Evidence semantics, source authority patterns, historical migrations,
  receipts, failed-run evidence and dated planning/decision history.
- Discord message Evidence identity and per-channel access compartments, now derived from native
  guild authority.
- Every unrelated native and MCP connector.

### No change

- Database schemas and migrations; normalized/control/DLQ topics; installation persistence;
  application/CLI/Helm composition; deployed credential loading; canonical Evidence writers; routes;
  retrieval; models; or Think.

### Deferred

- Discord live bot installation/OAuth, secret rotation, live REST/Gateway schema/permission/rate
  qualification, supervised single-owner deployed Gateway session, load tests, attachment/media
  bytes, complete deletion truth, deployment and canonical promotion. The external qualification
  runner's local journal/cursor is evidence custody, not production runtime persistence.
- Signal live device linking, real bridge/state/socket/supervision compatibility, a provider-backed
  durable receive cursor, schema compatibility monitoring, contact/group inventory RPCs,
  attachment/media reads, canonical Evidence promotion and deployment. The qualification runner
  protects local state/artifacts and supervises a bounded process, but these remain provider-free
  mechanisms until an authorized disposable account run proves the live facts.

No temporary compatibility path remains. Historical prose is evidence, not an active runtime path.

## 3. Discord provider-free core

Authority binds tenant, source/install generation, application, bot user, one guild, exact secret
reference, granted intents, optional exact admitted channels, channel exclusions and hard
call/item/byte/page bounds. The native client can execute only source-generated operations.

The snapshot verifies application, bot and guild identity before broader reads, then captures:

- guild channels and roles;
- guild members when the privileged member intent is granted;
- scheduled events;
- active, public archived, private archived and joined-private archived threads;
- thread-member pages; and
- complete current-accessible message pages for each admitted channel/thread, plus an optional
  bounded 45-day audit-log window.

Every REST body is custodied before parsing. A 403/404 on an optional scoped read becomes an
explicit inaccessible disposition after custody; identity failures still abort. A 429 returns a
typed, finite retry delay for bounded rescheduling. Absence is never deletion.

Gateway capture custodies every raw frame before parsing, fences event families to their granted
intent, verifies bot/guild identity on READY, restricts resume URLs to Discord-controlled hosts and
requires an existing cursor for RESUMED. Sequence regression and same-position byte conflict fail
closed. MESSAGE_CREATE may produce a complete message; partial MESSAGE_UPDATE and every other
admitted event remain lifecycle observations until a full authoritative hydration exists.

Coverage remains explicitly incomplete for provider-wide inventory, history before the admitted
REST/Gateway horizon, deletion truth, inaccessible resources, attachment bodies and voice media.

Primary references:

- Fyraliscore reference at commit `66bfe0095b283b635541247d4bb930122138a123`:
  [Discord ingestion flow](https://github.com/Fyralisinc/fyraliscore/blob/66bfe0095b283b635541247d4bb930122138a123/docs/ingestion/flows/discord-ingestion.md),
  plus its commit-qualified Discord REST client, Gateway client/dispatch/lifecycle/session state,
  leader lock, OAuth, uninstall, planner, fetcher, handler and reconciler modules.
- Discord official [Gateway](https://docs.discord.com/developers/events/gateway),
  [Gateway events](https://docs.discord.com/developers/events/gateway-events),
  [channels and threads](https://docs.discord.com/developers/resources/channel),
  [messages](https://docs.discord.com/developers/resources/message),
  [guilds](https://docs.discord.com/developers/resources/guild),
  [scheduled events](https://docs.discord.com/developers/resources/guild-scheduled-event),
  [audit logs](https://docs.discord.com/developers/resources/audit-log),
  [rate limits](https://docs.discord.com/developers/topics/rate-limits),
  [OAuth2](https://docs.discord.com/developers/topics/oauth2) and
  [webhook events](https://docs.discord.com/developers/events/webhook-events).
- Discord support on [privileged intents](https://support-dev.discord.com/hc/en-us/articles/6207308062871-What-are-Privileged-Intents),
  [bot data visibility](https://support.discord.com/hc/en-us/articles/7933951485975-Visibility-of-Bot-Data-Access)
  and the prohibition on [self-bots](https://support.discord.com/hc/en-us/articles/115002192352-Automated-User-Accounts-Self-Bots).

## 4. Signal provider-free core

Authority binds one consenting account ACI, owner principal, install generation, exact qualified
`signal-cli` 0.14.x version and executable digest, local Unix socket, secret reference to bridge
state, event/run byte limits and privacy policy. The bridge is always labeled unofficial.

Only JSON-RPC `receive` notifications for the authorized account are admitted. Strict replay covers
inbound/sent messages, edits, remote/admin deletes, reactions, quotes, receipts, typing, group
revisions, contact/group sync event kinds, story/call event kinds and attachment metadata. Raw
bytes retain full custody; normalized observations hash attachment locators, exclude attachment
bodies, redact view-once content and do not normalize story content. Attachment downloads and
automatic read receipts must be disabled, while the receipt states that protocol delivery receipts
may still be emitted as a linked-device side effect.

Coverage counts received, unique and replayed event digests exactly. It always reports false for
history backfill, provider inventory, deletion completeness, contact/profile inventory, group
membership inventory and attachment-content capture. The core receipt names the daemon's
non-durable memory window. The qualification runner durably custodies observed bytes but rejects
reuse of an interrupted unsealed root because no provider cursor can prove lossless resumption.
Durable provider-stream restart is not claimed.

Official Signal references establish privacy and linked-device limits, not bridge support:

- [Linked Devices](https://support.signal.org/hc/en-us/articles/360007320551-Linked-Devices),
  [receiving/offline queues](https://support.signal.org/hc/en-us/articles/360027913252-Troubleshoot-receiving-messages),
  [disappearing messages on linked devices](https://support.signal.org/hc/en-us/articles/5532268300186-Disappearing-Messages-with-a-Linked-Device),
  [backup/restore](https://support.signal.org/hc/en-us/articles/360007059752-Backup-and-Restore-Messages),
  [device transfer](https://support.signal.org/hc/en-us/articles/10074659364122-Backups-and-Device-Transfers-on-Signal),
  the [protocol index](https://signal.org/docs/),
  [Sesame multi-device specification](https://signal.org/docs/specifications/sesame/sesame.pdf)
  and [sealed sender](https://signal.org/blog/sealed-sender/).
- The bridge is the independent [signal-cli project](https://github.com/AsamK/signal-cli), with
  [JSON-RPC receive/link/replay documentation](https://github.com/AsamK/signal-cli/blob/master/man/signal-cli-jsonrpc.5.adoc),
  [releases](https://github.com/AsamK/signal-cli/releases),
  [JSON schema source](https://github.com/AsamK/signal-cli/tree/master/src/main/java/org/asamk/signal/json)
  and [changelog](https://github.com/AsamK/signal-cli/blob/master/CHANGELOG.md).

## 5. Provider-free gates

The completed local gate requires:

1. exact raw V3 custody before parsing, including malformed and unsuccessful inputs;
2. strict authority, generation, account/guild, intent and scope fencing;
3. deterministic exact replay and conflicting-byte rejection;
4. pagination/progress, item/call/byte and rate-limit bounds;
5. explicit coverage and permission/restart limitations;
6. replacement audit showing no current Discord/Signal MCP producer or consumer remains;
7. focused and affected shared tests, Ruff, strict mypy, architecture/public-contract checks and
   diff hygiene.
8. for Signal qualification, no state lookup, executable/process/socket construction or receive
   subscription before protected configuration and all acknowledgements; fixed download/read-
   receipt controls; deterministic provider-off replay; and fail-closed interrupted-run reuse.

Passing this gate proves provider-free contract behavior only. Live-provider qualification,
production operation, canonical Evidence promotion and deployed completeness remain separate.
