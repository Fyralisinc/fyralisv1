# Source integration comparison

- **Date:** 2026-11-03
- **Decision horizon:** production continuous ingestion, not one-off assistant access
- **Confidence:** current public documentation plus current Fyralis repository evidence

See [research sources](research-sources.md) for the full evidence catalog and
[recommended architecture](recommended-ingestion-architecture.md) for the selected design.

## Decision matrix

Ratings are relative: **High** means credible for governed production use after live qualification;
**Medium** means workable with important gaps; **Low** means experimental or structurally
insufficient. “MCP maturity” rates the server as an assistant integration, not as a sync engine.

| Source | Official MCP | MCP maturity | Historical completeness through MCP | Incremental/delete semantics through MCP | Native production path | Fyralis status | Recommendation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Notion | Yes, hosted | High | Medium | Low | REST API + signed webhooks + reconciliation | Native package; live trial path exists | Native hybrid; MCP optional for interactive use |
| Slack | Yes, hosted | High | Medium | Low | Web API + Events API + bounded history/reconciliation | Native package; live trial path exists | Native hybrid; MCP/RTS optional for search |
| Fireflies | Yes, hosted | Medium | Medium for one user | Low | GraphQL + signed webhooks + polling | Native package; provider-free qualified | Native hybrid; MCP optional for user retrieval |
| Gmail | Yes, Developer Preview | Medium | Medium | Low | Gmail API + Pub/Sub + `historyId` | Native package; provider-free qualified | Native API required |
| Calendar | Yes, Developer Preview | Medium | Medium | Low | Calendar API + watch + `syncToken` | Native package; provider-free qualified | Native API required |
| Drive | Yes, Developer Preview | Medium | Medium | Low | Drive API + changes/watch + reconciliation | Native package; provider-free qualified | Native API required |
| Docs | Yes, Developer Preview | Medium | Medium | Low | Docs API, normally keyed from Drive changes | Covered through Drive document lane; exact live scope pending | Native API under Drive authority |
| Sheets | Yes, Developer Preview | Medium | Medium | Low | Sheets API, normally keyed from Drive changes | Covered through Drive document lane; exact live scope pending | Native API under Drive authority |
| Meet / Gemini notes | No dedicated MCP; Drive/Docs MCP can read generated files | Low for lifecycle | Low/Medium | Low | Meet API + Workspace Events + Drive artifacts | No dedicated connector package | Add native Meet resource handling |
| Telegram | No | Low, community only | Medium with user-client session | Medium only if server implements MTProto state correctly | Official TDLib user-client API | Native package and owner complete provider-free | Keep TDLib; reject community MCP as primary |
| Signal | No | Low, community only | Low/Medium, device-local | Low | No supported server API; unofficial `signal-cli` or local DB | No connector | Defer; opt-in experiment only |
| GitHub | Yes, hosted/local | High | High for exposed toolsets | Low | GitHub App REST/GraphQL + webhooks + reconciliation | Native package; live path exists | Native hybrid; MCP optional for ad hoc access |
| Jira | Yes, hosted Rovo MCP | High | High for exposed toolsets | Low | REST API + webhooks + overlap/reconciliation | Native package; trial path exists | Native hybrid; MCP optional for interactive use |

The MCP and native conclusions are verified against the official
[Notion](https://developers.notion.com/guides/mcp/mcp-supported-tools),
[Slack](https://docs.slack.dev/ai/slack-mcp-server/),
[Google Workspace](https://developers.google.com/workspace/guides/configure-mcp-servers),
[GitHub](https://github.com/github/github-mcp-server), and
[Atlassian](https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/) catalogs. The
incremental rating is **reasoned**: none of those MCP catalogs exposes the provider checkpoint and
event-recovery primitives used by the corresponding native sync documentation.

## Required capability matrix

“Supported” in backfill/incremental/deletion/attachments refers to the **recommended combined
integration**, not to MCP alone. A limitation is stated wherever MCP cannot supply the capability.

| Source | Official MCP | Best MCP implementation | Native API | Webhooks / Events | Historical backfill | Incremental sync | Deletion detection | Attachments | Authentication | Main limitations | Recommended approach | Feasibility | Research confidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Notion | Yes | [Vendor-hosted Notion MCP](https://developers.notion.com/guides/mcp/overview); former OSS server is unmaintained | Yes, Data API | Yes, signed webhooks | Supported through API; MCP only limited search/fetch | Supported by webhook hydration + inventory; MCP limited | Limited: archive/trash explicit, access loss needs inventory | Supported with expiring download/upload constraints | OAuth; integration token; MCP token where entitled | Recursive blocks, data-source versioning, moves/access loss, tool/API limits; MCP has no change cursor | API + webhook + reconcile; MCP optional | High | High |
| Slack | Yes | [Vendor-hosted Slack MCP](https://docs.slack.dev/ai/slack-mcp-server/) | Yes, Web API | Yes, Events API / Socket Mode | Supported by history/replies; rate class matters | Supported by signed events + overlap | Supported for observed events; reconcile missed events/access | Supported subject to scopes, file retention and byte limits | Slack app OAuth; bot/user tokens; hosted MCP OAuth | Private/DM visibility follows installing principal/app; best-effort events; commercial non-Marketplace history limits | Web API + Events + reconcile; MCP optional | High | High |
| Fireflies | Yes | [Vendor Fireflies MCP](https://fireflies.ai/blog/fireflies-mcp-server) | Yes, GraphQL | Yes, signed transcription webhooks | Supported by GraphQL date windows; MCP limited to connected user | Supported by webhook wakeup + polling; MCP limited | Limited; updates/access need polling and live proof | Limited to artifacts/URLs exposed by API and plan | API key/bearer; OAuth for supported MCP clients | Current MCP team-wide support developing; API/MCP share limits; external MCP affects ZDR claims | GraphQL + webhook + poll; MCP optional | Medium/High | Medium/High |
| Gmail | Yes, preview | [Google Gmail MCP](https://developers.google.com/workspace/guides/configure-mcp-servers) | Yes, Gmail API | Yes, Pub/Sub watch | Supported by full message listing | Supported with `historyId`; MCP has no history tool | Limited: mailbox history exposes changes, expiry requires full resync | Supported through MIME/attachment APIs; MCP tool surface limited | OAuth offline access; delegated service account where approved | Per-mailbox authority; bounded history retention; push is wakeup; preview MCP | Gmail API + Pub/Sub + history | High | High |
| Calendar | Yes, preview | [Google Calendar MCP](https://developers.google.com/workspace/guides/configure-mcp-servers) | Yes, Calendar API | Yes, watch channels | Supported by full event listing | Supported with `syncToken`; MCP has no sync-token tool | Supported in incremental results; 410 requires full resync | Limited to event attachment references; hydrate Drive separately | OAuth offline access; delegated service account where approved | Per-subject/calendar authority, recurring exceptions, watch renewal, token expiry | Calendar API + watch + sync token | High | High |
| Drive | Yes, preview | [Google Drive MCP](https://developers.google.com/workspace/guides/configure-mcp-servers) | Yes, Drive API | Yes, changes watch; some Workspace Events | Supported by selected-root/shared-drive inventory | Supported with change page tokens; MCP has no change-feed tool | Limited: “removed” can be delete, lost access, or corpus move | Supported for binary/exportable content, subject to size/format | OAuth offline access; delegated service account where approved | Root closure, shared drives, shortcuts, permissions; upstream PDF workflow state absent | Drive API + changes/watch + reconcile | High | High |
| Docs | Yes, preview | [Google Docs MCP](https://developers.google.com/workspace/guides/configure-mcp-servers) | Yes, Docs API | Indirect through Drive/Workspace events | Supported for selected Drive documents | Limited directly; hydrate on Drive change | Indirect through Drive lifecycle | Embedded objects/links partly require Drive or export | Same Google OAuth/service account authority | Docs revision/content semantics are not a standalone corpus cursor | Drive authority + Docs API | High | High |
| Sheets | Yes, preview | [Google Sheets MCP](https://developers.google.com/workspace/guides/configure-mcp-servers) | Yes, Sheets API | Indirect through Drive/Workspace events | Supported for selected spreadsheets/ranges | Limited directly; hydrate on Drive change | Indirect through Drive lifecycle | Limited; cell values/structure and linked Drive files are separate | Same Google OAuth/service account authority | Large grids, formulas vs calculated values, and structure require explicit scope; no standalone change feed | Drive authority + Sheets API | High | High |
| Meet / Gemini notes | No dedicated MCP | No dedicated vendor MCP; Drive/Docs MCP can only read generated files | Yes, Meet API | Yes, Workspace Events | Supported within artifact availability/retention | Supported through conference/artifact events + recent reconciliation | Limited to supported conference/artifact lifecycle and access | Supported: recording/transcript/smart-note Drive artifacts | Google OAuth/service account subject to API/admin rules | Transcript entries have limited availability; generated file alone omits structured conference lifecycle | Meet API + Workspace Events + Drive | High | High |
| Telegram | No | Strongest community examples: [mcp-telegram](https://github.com/mcp-telegram/mcp-telegram), [telegram-mcp](https://github.com/petropentsak/telegram-mcp); neither vendor-backed | Yes, MTProto/official TDLib client | Continuous client updates, not webhooks for user sessions | Supported for chats visible to the user account; bots limited | Supported with TDLib/update state and gap recovery | Supported where updates/history expose it; protected/unavailable content remains | Supported subject to content protection, download and flood limits | User session/API ID; bot token is insufficient for existing history | Sensitive human-session credential, terms/consent, flood waits; community dependency risk | Official TDLib native connector | Medium | High on mechanism; medium on live feasibility |
| Signal | No | Community wrappers such as [signal-mcp](https://github.com/googlarz/signal-mcp); unofficial | No supported organizational API; unofficial `signal-cli` | Linked-device receive stream only | Limited to transferred/device-local history | Limited through unofficial continuously receiving client | Uncertain; must prove per message type and device state | Limited to device-received/transferred media | Linked or registered Signal device/account | No official server API, brittle compatibility, cryptographic key custody, relinking/inactivity, consent/compliance | Defer; local experiment only | Low | High on limitation; low on achievable completeness |
| GitHub | Yes | [Vendor-maintained GitHub MCP server](https://github.com/github/github-mcp-server) | Yes, REST/GraphQL | Yes, signed webhooks | Supported by paginated APIs; MCP broad but not a corpus proof | Supported by webhooks + updated overlap/inventory | Supported for webhook/API-visible lifecycle; access loss needs installation reconcile | Supported for release/issue artifacts and repository contents per permission | GitHub App; OAuth/PAT for bounded cases | Failed webhooks need explicit recovery; permissions and code sensitivity; MCP has no durable cursor | GitHub App API + webhook + reconcile; MCP optional | High | High |
| Jira | Yes | [Vendor-hosted Atlassian Rovo MCP](https://developer.atlassian.com/cloud/rovo-mcp/guides/getting-started/) | Yes, Jira REST | Yes, webhooks | Supported by JQL/resource pagination; MCP broad but not a corpus proof | Supported by webhook + ordered overlap | Supported for events observed; inventory handles gaps/access | Supported by REST/MCP tools with permission/size limits | OAuth 2.1; admin-enabled service credential/API token modes | No durable MCP change cursor; permission drift, custom fields, rate quotas | REST + webhooks + JQL reconcile; MCP optional | High | High |

## Data, identity, and sync contract by source

| Source | Required content | Stable source identity | Revision / currentness | Backfill | Incremental and recovery |
| --- | --- | --- | --- | --- | --- |
| Notion | Pages, recursive blocks, databases/data sources, properties, comments, users, file metadata/content | Workspace + page/block/data-source/comment/user ID | `last_edited_time`, archive/trash state, normalized-content digest | Enumerate authorized roots/search; recursively paginate blocks | Webhook as wakeup; hydrate; periodic root inventory catches missed events, moves, and lost access |
| Slack | Channels, memberships, messages, replies, edits/deletes, reactions, files/canvases where authorized, users | Team + channel + message `ts`; file/user IDs; event ID for delivery | Edit timestamp plus digest; delete/access lifecycle event | `conversations.list/history/replies`, paginated and time bounded | Signed Events API; dedupe `event_id`; delayed retry; overlap polling and periodic reconciliation |
| Fireflies | Meeting/transcript metadata, sentences, speakers, participants, summaries, action items, analytics exposed by plan | Tenant/principal + transcript ID; transcript + sentence position/ID | Provider update time if present plus payload digest | GraphQL date windows and pagination | Signed webhook is wakeup; hydrate GraphQL; overlap poll and inventory because webhook payload/tool surface is not the full record |
| Gmail | Messages, MIME bodies, headers, attachments, thread/label membership | Authorized mailbox + message ID; thread ID; attachment ID | `historyId`, message digest, labels as current projection | Full message inventory per selected mailbox | Pub/Sub is wakeup; drain `history.list`; full resync on invalid/expired history ID |
| Calendar | Calendars, events, recurring masters/exceptions, attendees/responses, attachments, cancellations | Authorized subject + calendar ID + event ID; occurrence original start | `etag`, `sequence`, updated time, cancelled state | Full `events.list` with pagination | `syncToken`; watch is wakeup; deleted items included; HTTP 410 triggers full resync |
| Drive/Docs/Sheets | File metadata/content, permissions, selected folders/shared drives, Docs structure, Sheets values/structure, PDFs | Corpus/drive + file ID; document/spreadsheet/sheet IDs | Version/modified time/checksum/permission digest | Inventory selected roots and descendant closure | Drain Drive change logs after watch; reconcile selected roots and shared drives; distinguish deletion from access loss where possible |
| Meet / Gemini | Conference record, participant sessions/attendance, transcript files and entries, recordings, smart notes | Conference-record and artifact resource names | Artifact lifecycle event + resource digest; transcript entry identity | List conference records/artifacts within retention and authority | Workspace Events artifact-ready notifications; hydrate Meet/Drive; reconcile recent conferences |
| Telegram | Chats/topics, messages, replies, edits/deletes, forwards, reactions, polls, service events, allowed media | Connected account + chat ID + message ID; topic/thread ID; file unique ID | Edit date plus content digest; delete/update state | TDLib local database + authorized chat-history traversal | Persist TDLib update state; one owner per account; gap/restart recovery; bounded per-chat backfill |
| Signal | Device-visible conversations, messages, reactions/edits/deletes if exposed, attachments, group state | Linked account/device + sender service ID + sent timestamp + group ID; digest fallback | Envelope timestamp plus digest; exact edit/delete coverage needs proof | At most linked-device/local history actually present | Continuously receive through maintained unofficial client; no supported provider replay contract; reconciliation is device-local only |
| GitHub | Repositories, issues, PRs, reviews/comments, discussions, releases, deployments, selected Actions/security metadata, selected code | Installation + repository/node IDs; issue/PR/comment IDs; commit SHA; webhook delivery GUID | `updated_at`, state, content digest; commit SHA immutable | REST/GraphQL pagination per installation/repository | Signed webhooks; queue quickly; poll by updated window; audit failed deliveries and reconcile inventories |
| Jira | Projects, issues, fields, comments, changelog, worklogs, attachments, boards/sprints | Cloud/site + project/issue/resource ID; issue key is display identity | Issue `updated`, changelog ID, payload digest | JQL ordered by update/ID plus paginated resources | Signed/secured webhooks where available; JQL overlap window; periodic inventory and lifecycle reconciliation |

Provider support for these native flows is documented in the [Notion webhook](https://developers.notion.com/reference/webhooks),
[Slack Events](https://docs.slack.dev/apis/events-api/), [Gmail sync](https://developers.google.com/workspace/gmail/api/guides/sync),
[Calendar sync](https://developers.google.com/workspace/calendar/api/guides/sync),
[Drive changes](https://developers.google.com/workspace/drive/api/guides/manage-changes),
[Telegram updates](https://core.telegram.org/api/updates), [GitHub webhooks](https://docs.github.com/en/webhooks/webhook-events-and-payloads),
and [Jira webhooks](https://developer.atlassian.com/cloud/jira/software/webhooks/) documentation.

## Synchronization operations

No provider reviewed gives Fyralis an end-to-end ingestion latency SLA. “Event-driven” therefore
means low-latency wakeup under normal conditions, not a guaranteed delivery time. Reconciliation
latency is an operator-configured objective to be set after quota and volume measurement.

| Source | Expected latency class | Durable checkpoint | Pagination / backfill | Retry and interruption recovery | Eventual-consistency concern |
| --- | --- | --- | --- | --- | --- |
| Notion | Webhook-driven, documented as typically near real time; inventory slower | Per selected resource/root scan state plus last captured revision; webhook ID only dedupes delivery | Recursive block and data-source cursors | `Retry-After`, bounded retry; replay webhook hydration; resume root inventory | Webhook precedes/identifies API hydration; moves and permissions may lag inventory |
| Slack | Event-driven; history overlap/reconcile slower | Event dedupe ID plus per-conversation bounded high-water mark; API page cursor is not the high-water mark | Conversation/channel/thread cursors and time windows | Fast event ack, Slack retries/delayed events, queue replay, overlap history | Events are best effort; thread replies, edits/deletes and membership require reconciliation |
| Fireflies | Webhook after processing; transcript revisions may appear later | Date-window/skip state plus transcript revision digest; webhook dedupe state | GraphQL date windows/pagination | Verify/queue webhook, backoff shared quota, replay hydration, overlap dates | Meeting analysis and transcript can finish/reprocess asynchronously |
| Gmail | Pub/Sub wakeup; history drain after notification | Per mailbox `historyId` after custody | Full message listing pages; history pages | Backoff/`Retry-After`; renew watch; invalid/expired history ID → full sync | Push contains wakeup/history state, not full message; label/thread projections can change |
| Calendar | Watch wakeup; incremental drain | Per subject/calendar `nextSyncToken` | Event pages with fixed sync parameters | Renew watch; backoff; HTTP 410 → clear and full sync | Recurring master/exception and attendee copies may differ or update separately |
| Drive/Docs/Sheets | Change/watch driven; document hydration/extraction may lag | Per user/shared drive change page token plus selected-root inventory state | File inventory and change pages; Docs/Sheets-specific pagination/ranges | Renew watch; backoff; resume page token; root/shared-drive reconciliation | Removal is ambiguous; permissions, export bytes and native content can settle separately |
| Meet/Gemini | Artifact-ready event driven; generation occurs after conference | Subscription event ID plus conference/artifact resource state | Recent conference/artifact lists and transcript-entry pages | Pub/Sub retry/redelivery handling; recent-conference reconciliation | Transcript, recording and smart note are generated independently and can arrive late |
| Telegram | Update-stream driven while session is healthy | TDLib persisted database/update state plus per-chat backfill checkpoint | Per-chat history pages; media separately queued | Respect flood wait; reconnect session; TDLib/MTProto gap recovery; resume chat page | Media download and reactions/edits can arrive after message; protected content may remain unavailable |
| Signal | Device receive driven, no provider SLA | Unofficial client/device-local receive state; adequacy unknown | Whatever local/transferred history exists | Keep current client; receive continuously; relink manually after device lifecycle failure | Historical completeness and lifecycle event coverage cannot be guaranteed |
| GitHub | Webhook-driven; API reconcile slower | Delivery GUID plus per-resource updated overlap/inventory checkpoint | REST links/GraphQL cursors per installation/repo | Fast webhook queue; audit/redeliver failed delivery; conditional requests and backoff | Some derived checks/security/Actions states settle after primary event |
| Jira | Webhook-driven; JQL overlap/reconcile slower | Webhook dedupe plus `(updated, issue ID)` overlap boundary and inventory state | JQL and resource cursors/tokens | `Retry-After`, jitter, replay queue, overlap JQL | Search indexing, changelog/comment/worklog arrival and permission changes may lag |

## Authentication and security comparison

| Source | Preferred production principal | Least-privilege boundary | Material security concern |
| --- | --- | --- | --- |
| Notion | OAuth integration or approved workspace token | Explicitly shared pages/teamspaces; read capabilities only | Hosted MCP often acts as the connecting user; user-wide visibility is too broad for unattended ingestion |
| Slack | Internal/Marketplace Slack app with bot/user scopes selected by resource need | Channel membership, `*:history`, files/users only when needed | User tokens can expose all public and user-visible private conversations; event endpoint signing and fast ack are mandatory |
| Fireflies | Per-user/team API credential according to supported plan | Principal coverage and meeting visibility | Current MCP guide says team-wide MCP support is still developing; external MCP clients can break Fireflies ZDR guarantees |
| Google | OAuth offline consent per subject, or service account with explicitly approved domain-wide delegation | Separate Gmail/Calendar/Drive/Meet scopes and selected subjects/corpora | Domain-wide delegation is powerful; Workspace MCP is preview and warns about indirect prompt injection |
| Telegram | Dedicated, consented user account/session stored in a hardened secret boundary | Explicit chat allowlist; exclude secret chats and protected content | Session key acts as a human account; participant notice, terms, flood waits, account lockout, and legal approval are gates |
| Signal | If ever approved, dedicated linked device/account | Explicit groups and local-only read path | Unofficial client holds cryptographic keys; device lifecycle and server compatibility can break ingestion |
| GitHub | GitHub App installation token | Repository installation selection and granular permissions | Webhook secret, installation isolation, private code sensitivity, and failed-delivery recovery |
| Jira | OAuth 2.1 or admin-approved service credential for machine use | Site/project/JQL selection and read scopes | User permission drift; attachments/comments may contain restricted data |

## Scale and operational comparison

| Concern | MCP-only | Native API/webhook | Recommended Fyralis behavior |
| --- | --- | --- | --- |
| Durable checkpoint | Server-specific and usually absent from exposed tools | Provider cursor/history/change token where available | Store per installation/resource cursor only after raw custody acknowledgement |
| Missed event recovery | Usually opaque | Documented retry, difference, history, or overlap mechanisms | Treat notifications as wakeups; always retain a backfill/reconcile lane |
| Rate limits | Same provider limits, sometimes with extra tool limits | Direct visibility into headers and method quotas | Central per-provider scheduler; `Retry-After`; jitter; tenant fairness; bounded concurrency |
| Schema/version drift | Tool schemas and transformed responses can change | API versions and fields can change | Pin provider/API version; archive exact raw bytes and headers; fixture replay and contract tests |
| Observability | Tool-call success does not prove corpus convergence | Cursor lag and inventory can be measured | Track event age, cursor age, reconcile drift, permission failures, duplicates, DLQ, and raw-to-Evidence latency |
| Deletion/access revocation | Rarely explicit | Source-specific lifecycle signals plus reconciliation | Preserve immutable Evidence; update current-access/lifecycle overlay fail closed |
| Large backfills | Tool-call overhead and model-oriented payloads | Purpose-built pagination/bulk endpoints | Resource-partitioned workers, sequential pagination per resource, resumable checkpoints |

### Telegram at 50–100 active groups

**Reasoned feasible with constraints**, not proven by group count alone. Use one TDLib session owner per
connected account, persist the TDLib database, partition normalization by chat, and schedule bounded
history traversal per chat. Provider calls must honor Telegram flood-wait responses; do not multiply
sessions merely for throughput. Group count is manageable, but message/media volume is **unknown**
and must be measured in a read-only pilot. Required pilot metrics are messages/day, peak updates/sec,
media bytes/day, initial-history size, flood-wait time, restart catch-up time, deletion/edit lag, and
percentage of protected/unavailable content. The official [updates recovery model](https://core.telegram.org/api/updates)
supports durable gap recovery; it does not guarantee that every historical or protected artifact is
available to the account.

### Drive folders fed by DocuSign, Carta, or Deel

**Reasoned:** Drive ingestion is sufficient only when the requirement is “capture the bytes and
Drive-visible metadata/permissions in these authoritative folders.” A PDF does not reliably encode
the upstream envelope, signer, employment, cap-table, approval, or revocation state. If those domain
states matter, add the upstream provider API/webhook as a separate source and relate its object to the
Drive file by provider ID, filename/metadata, and digest. Whether the current folders are authoritative
is **unknown** and must be confirmed with the business owner. The distinction is supported by
[Docusign Connect's envelope/workflow events](https://developers.docusign.com/platform/webhooks/connect/),
[Deel's REST/webhook/MCP surfaces](https://developer.deel.com/home), and
[Carta's product APIs](https://docs.carta.com/api-platform/guides/getting-started/introduction/).

