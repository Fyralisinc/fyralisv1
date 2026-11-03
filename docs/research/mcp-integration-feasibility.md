# Feasibility of continuous multi-source ingestion through MCP

- **Date:** 2026-11-03
- **Decision:** MCP is feasible as an optional interaction/query boundary, but not as Fyralis's
  production continuous-ingestion substrate.
- **Recommended approach:** retain the existing native connector architecture; use provider APIs,
  webhooks, change feeds, and reconciliation for custody and convergence; permit official MCP
  servers only for bounded interactive capabilities that do not claim sync completeness.
- **Scope boundary:** research only. This document does not authorize credentials, live company
  data, provider access, schema changes, deployment, or activation.

## Executive answer

Fyralis should **not** replace its current connector architecture with MCP. The protocol gives a
useful common way to discover and invoke tools and resources, but it does not define the properties
Fyralis requires for continuous evidence ingestion: a stable provider cursor, replay window,
deletion/access-loss semantics, exact raw custody, deterministic source revision, or a completeness
proof. Those properties remain source-specific. This conclusion follows from the current
[MCP protocol model](https://blog.modelcontextprotocol.io/posts/2026-07-28/) and the absence of sync
primitives in the official [Notion](https://developers.notion.com/guides/mcp/mcp-supported-tools),
[Slack](https://docs.slack.dev/ai/slack-mcp-server/),
[Google Workspace](https://developers.google.com/workspace/guides/configure-mcp-servers),
[GitHub](https://github.com/github/github-mcp-server), and
[Atlassian](https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/) tool catalogs.

The practical decision is a hybrid:

1. Keep source acquisition in `fyralis.connectors` and the existing raw-custody → normalization →
   Evidence path.
2. Use native APIs plus webhooks/change feeds where providers publish durable incremental semantics.
3. Treat notifications as wakeups, not sole custody; hydrate and reconcile from the authoritative
   API.
4. If an official MCP is useful for assistant-facing search or bounded operator workflows, place it
   beside—not inside—the canonical sync path.
5. Do not use community Telegram or Signal MCP servers as production trust boundaries.

This is also the simplest path evidenced by the repository. Native packages already exist for all
requested sources except Signal and dedicated Meet lifecycle handling. Replacing them would discard
implemented provider-free proofs while introducing a second set of opaque cursor and revision
semantics.

## What “feasible” means here

A production ingestion path is feasible only if it can prove all of the following for an explicitly
authorized source/resource/access class:

- enumerate or backfill the authorized historical corpus;
- continue from a durable checkpoint after crash/redeploy;
- capture creates, updates, deletes, moves, and access revocation, or detect omissions through
  reconciliation;
- preserve exact provider or transport payloads before advancing custody;
- derive stable source item and revision identities without a model;
- remain inside provider limits with observable lag and bounded retries;
- preserve tenant/principal authority and fail closed when access becomes unknown;
- replay idempotently into `NormalizedEnvelopeV1` and canonical Evidence.

MCP transport success alone proves none of these. A server can expose a custom tool with all of
them, but that tool must be qualified as a source-specific connector contract, not assumed from the
MCP label.

## Protocol-level assessment

### What MCP does well

**Verified:** MCP standardizes negotiated capabilities such as tools and resources and supports
remote streamable HTTP. Current SDKs also describe optional subscriptions and resumability hooks
([MCP capability negotiation](https://csharp.sdk.modelcontextprotocol.io/concepts/capabilities/capabilities.html),
[Go SDK lifecycle](https://go.sdk.modelcontextprotocol.io/protocol/)). This is valuable for:

- interactive search and retrieval from several vendors through one client shape;
- bounded operator tasks and human-confirmed writes;
- exposing Fyralis's own authorized retrieval tools to assistants later;
- fast prototypes where completeness is explicitly not claimed.

### What MCP does not standardize

**Verified:** MCP pagination applies to protocol catalog operations and optional server results; it
does not define Gmail `historyId`, Calendar `syncToken`, Drive change tokens, Telegram `pts`, or
source deletion tombstones ([MCP pagination](https://modelcontextprotocol.io/specification/2025-11-25/server/utilities/pagination)).

**Reasoned:** an MCP-only worker would have to invent per-server checkpoint, revision, and recovery
logic anyway. At that point MCP is merely a transport wrapper around a native connector, with extra
schema/version and availability dependencies. It does not remove the source-specific engineering
that dominates reliable ingestion.

### Raw custody caveat

Official MCP tools may return ranked, summarized, markdown-formatted, or otherwise transformed
content intended for an assistant. Fyralis cannot assume that this equals the provider's raw object.
If an MCP call is ever admitted to canonical acquisition, its exact JSON-RPC request/response,
server identity, tool name, advertised input/output schema, session/auth authority, and timestamp
must be archived before checkpoint advancement. The resulting evidence claim must say “MCP tool
response,” not “complete provider record,” until field parity is proved.

### MCP implementation inventory

Maintenance was checked on 2026-11-03. Hosted vendor services do not expose a public release commit
history in every case; current vendor documentation and endpoints are the maintenance evidence.

| Source | Server and ownership | Deployment | Authentication / scope | Exposed MCP capabilities relevant here | Maintenance / readiness evidence |
| --- | --- | --- | --- | --- | --- |
| Notion | Official vendor-hosted Notion MCP | Remote hosted endpoint | OAuth; MCP tokens for entitled plans; acts within connected principal visibility | Tools for search/read, collaboration, pages, databases/views, files, skills/time workflows | Current official docs; previous open-source server explicitly unmaintained; production-grade assistant use, not sync |
| Slack | Official vendor-hosted Slack MCP | Remote streamable HTTP; registered Slack app constraints | Slack OAuth/user scopes; workspace/admin controls | Search/read and collaboration tools for messages, files, users, channels, threads, canvases and writes | Current official docs; vendor-operated; production-grade assistant use, not event feed |
| Fireflies | Official Fireflies MCP | Remote hosted endpoint | OAuth or bearer/API key depending client; current guide is user-oriented | Transcript list/get/search-oriented tools | Current official guide and API; team-wide support still developing; medium maturity |
| Google Workspace | Official Gmail, Drive, Docs, Sheets, Calendar MCP servers | Separate remote hosted endpoints | OAuth offline access; service account/domain-wide delegation documented | Tools only; app-specific read/search/create/update operations | Official docs updated in 2026; explicitly public Developer Preview |
| Meet/Gemini | No dedicated official MCP | Drive/Docs MCP can access generated files only | Google authority as above | No conference/artifact lifecycle MCP toolset | Native Meet API/Workspace Events are current supported integration surface |
| Telegram | No official server; community `mcp-telegram` and `telegram-mcp` | Self-hosted and, for some projects, remote/community service options | User MTProto session/API credentials | Community tools for chats/messages/media/actions | Community only; several implementations depend on archived GramJS; experimental for Fyralis risk class |
| Signal | No official server; community wrappers around `signal-cli` or Desktop DB | Local/self-hosted | Linked/registered device keys; local Desktop database | Community tools/resources over device-local messages | `signal-cli` active but explicitly unofficial and compatibility-sensitive; MCP wrappers experimental |
| GitHub | Official vendor-maintained `github-mcp-server` | GitHub-hosted remote and self-hosted local; GHES local | OAuth/PAT/GitHub App depending mode; read-only and toolset controls | Repository, issue, PR, discussion, Actions, security and related toolsets | Active official repository/current docs; high assistant-integration maturity |
| Jira | Official vendor-hosted Atlassian Rovo MCP | Remote hosted endpoint | OAuth 2.1; admin-enabled service credential modes | Dynamic Jira tools for search, issues, comments, changelogs, worklogs, attachments, projects, boards/sprints | Current official docs and v2 endpoint; high assistant-integration maturity |

MCP resources/prompts are not the deciding capability in these servers: the relevant vendor data is
primarily exposed as tools. Optional protocol capabilities must be negotiated and do not imply a
business-data subscription.

## Source findings

### Notion

**Official MCP maturity: high for assistant use; low for continuous sync.** Notion operates the
hosted MCP and documents tools for search/read, pages, databases/views, files, comments, and
collaboration. Notion also states that its older open-source MCP server is no longer maintained
([connection guide](https://developers.notion.com/guides/mcp/get-started-with-mcp)).

**Accessible data:** pages, content returned by fetch/search tools, database/data-source records,
comments, users/teamspaces, and files exposed to the connected principal. Exact field parity with
the Data API is **unknown** and must not be inferred from category names.

**History/incremental:** MCP search and fetch can support a bounded backfill, but no documented MCP
tool provides a durable workspace change cursor or complete deletion/access-loss feed. The native
API provides recursive paginated block traversal, while signed webhooks identify changed resources
for subsequent hydration ([block children](https://developers.notion.com/reference/get-block-children),
[webhooks](https://developers.notion.com/reference/webhooks)). Periodic selected-root inventory is
still required for missed events, moves, and access loss.

**Security:** hosted MCP commonly acts with the connecting user's permissions. That is appropriate
for a human assistant and too broad for unattended ingestion unless the user and workspace boundary
is deliberately the installation authority. Prefer a least-privilege integration shared only to
selected roots. Respect documented `Retry-After` behavior and current
[request limits](https://developers.notion.com/reference/request-limits).

**Decision:** keep the native Notion connector. Optional official MCP access may be enabled only for
interactive search/read and must not advance canonical source cursors.

### Slack

**Official MCP maturity: high for assistant use; low for continuous sync.** Slack's hosted MCP
supports message/file/user/channel search, channel and thread reads, and multiple write operations.
It uses the Web API's underlying rate limits and a fixed registered app model
([Slack MCP server](https://docs.slack.dev/ai/slack-mcp-server/)).

**Accessible data:** authorized channel and thread messages, search results, users/channels, files,
canvases, and collaboration actions according to token scopes. Search results are not a completeness
proof and hidden edit/delete records are not returned as ordinary history.

**History/incremental:** `conversations.history` and `conversations.replies` provide paginated
historical reads. The Events API provides message/edit/delete and related events, retries failed
deliveries, and can optionally attempt delayed events for 24 hours; Slack still calls it best effort
([history](https://docs.slack.dev/reference/methods/conversations.history/),
[Events API](https://docs.slack.dev/apis/events-api/),
[message lifecycle](https://docs.slack.dev/reference/events/message/)). Therefore ingestion needs
event dedupe plus overlap polling and reconciliation.

**Scale/rates:** internal customer-built and Marketplace apps retain materially better history/reply
limits than new commercially distributed non-Marketplace apps. Product distribution strategy is a
capacity decision, not just an OAuth detail
([rate-limit change](https://docs.slack.dev/changelog/2025/05/29/rate-limit-changes-for-non-marketplace-apps/)).

**Decision:** keep signed Events API + Web API history/reconciliation. Use MCP or Slack's search
products only for interactive retrieval where ranked results are acceptable.

### Fireflies

**Official MCP maturity: medium.** Fireflies operates a remote MCP with transcript retrieval/search
tools, but its current guide says credentials are per user and team-wide support is still in
development. It also warns that external MCP clients can change zero-data-retention guarantees
([MCP guide](https://guide.fireflies.ai/articles/8272956938-learn-about-the-fireflies-mcp-server-model-context-protocol)).

**Accessible data:** transcripts and transcript lists through the current MCP tools. The GraphQL API
is the broader documented source for sentences, speakers, participants, summaries, action items,
metadata, and transcription-complete webhooks
([API guide](https://guide.fireflies.ai/articles/3737786777-learn-about-fireflies-api)).

**History/incremental:** MCP list/fetch supports bounded history for the connected user but does not
publish a durable team change feed. The existing Fyralis design—signed webhook as wakeup, GraphQL
hydration, date-window polling, and reconciliation—is stronger. API and MCP share plan limits
([current rate limits](https://guide.fireflies.ai/articles/1290523833-learn-about-rate-limits)).

**Decision:** keep GraphQL/webhook native acquisition. MCP is optional for a single user's
interactive retrieval, not a team ingestion backbone.

### Google Workspace: Gmail, Calendar, Drive, Docs, Sheets

**Official MCP maturity: medium and explicitly preview.** Google now hosts separate remote MCP
servers for Gmail, Drive, Docs, Sheets, and Calendar. As of this study they remain in public
Developer Preview. Their documented tools cover read/search and common edits, but omit the durable
sync primitives used by production clients
([configuration and exact tool lists](https://developers.google.com/workspace/guides/configure-mcp-servers)).

**Authentication:** OAuth 2.0 must request offline access to obtain refresh tokens; service-account
requests with domain-wide delegation are also documented. Domain-wide delegation must be approved
per scope and subject because it can span many users. The MCP documentation also warns about
indirect prompt injection.

**Gmail:** use full initial inventory, Pub/Sub wakeups, and `history.list`. History is bounded and an
invalid/expired start ID requires a full resync
([sync](https://developers.google.com/workspace/gmail/api/guides/sync),
[push](https://developers.google.com/workspace/gmail/api/guides/push)). The MCP tools expose search,
message/thread reads, labels, and drafts—not `watch`/history checkpointing.

**Calendar:** use full event sync, `nextSyncToken`, and watch notifications. Incremental results
include deletions; HTTP 410 means clear local state and fully resync
([incremental sync](https://developers.google.com/workspace/calendar/api/guides/sync)). The MCP tool
catalog exposes calendar/event operations—not `syncToken` lifecycle management.

**Drive/Docs/Sheets:** use selected-root inventory, Drive start-page/change tokens, change-channel
wakeups, and separate shared-drive coverage. Drive removal can mean deletion, lost access, or corpus
movement, so current access must fail closed until reconciliation resolves it
([change tracking](https://developers.google.com/workspace/drive/api/guides/manage-changes),
[change semantics](https://developers.google.com/workspace/drive/api/guides/about-changes)). Hydrate
Docs/Sheets through their native APIs when an authorized Drive file changes. The MCP servers expose
read/search/edit operations but not Drive change-log convergence.

**Decision:** native Google APIs are required. Official MCPs can be piloted later for assistant
workflows after they leave preview; they do not replace existing Gmail/Calendar/Drive connectors.

For third-party documents delivered into Drive, file ingestion and business-workflow ingestion are
separate requirements. Docusign publishes envelope and recipient lifecycle events through Connect,
Deel publishes REST/webhook/MCP surfaces for workforce workflows, and Carta publishes product-
specific scoped APIs
([Docusign Connect](https://developers.docusign.com/platform/webhooks/connect/),
[Deel developer docs](https://developer.deel.com/home),
[Carta developer platform](https://docs.carta.com/api-platform/guides/getting-started/introduction/)).
Therefore Drive alone is sufficient only when the file snapshot is the accepted record. If Fyralis
must know signing, contract, employment, approval, cap-table, or revocation state, commission a
separate source assessment for the relevant upstream product and relate its provider object to the
Drive file.

### Google Meet transcripts and Gemini smart notes

There is no dedicated official Meet MCP in Google's current Workspace MCP list. Reading the
generated Drive/Docs file through Drive or Docs MCP loses part of the conference lifecycle and
structured identity.

The Meet API exposes conference records, participants/sessions, recordings, transcripts, granular
transcript entries, and Gemini smart notes. Workspace Events can notify when transcript and smart
note artifacts become available
([Meet overview](https://developers.google.com/workspace/meet/api/guides/overview),
[Meet events](https://developers.google.com/workspace/events/guides/events-meet)). Smart notes are
generated summaries/action items; transcripts are the more detailed speech record. Transcript
entries are available for a limited post-conference period, so early hydration matters.

**Decision:** add native Meet resource handling under the Google installation/authority model and
relate artifacts to their Drive files. Store transcript and Gemini summary as distinct evidence
types with different semantic ceilings.

### Telegram

**Official MCP: none. Community MCP maturity: low for this trust boundary.** Community servers use
MTProto libraries and often act as a user account. Several depend on GramJS, which was archived in
July 2026. They may be useful experiments, but they do not provide Telegram-backed security,
compatibility, or completeness commitments.

**Bot versus user API:** a bot must be added to groups and its visibility depends on privacy/admin
configuration. Bot updates are not a complete existing-history API and have bounded retention
([Bot FAQ](https://core.telegram.org/bots/faq)). That cannot satisfy backfill of 50–100 existing
groups. A consented user-client session through official TDLib can access regular cloud chats
visible to that account.

**Incremental:** Telegram's native update model publishes state and gap-recovery operations using
`pts`/`qts`/`seq` and channel differences
([updates](https://core.telegram.org/api/updates)). The repository already implements the official
TDLib supply-chain/session owner path provider-free. Secret chats remain excluded; selected regular
chats require an allowlist and legal/terms approval.

**Decision:** continue the existing TDLib connector. At 50–100 groups, use one durable account owner,
per-chat backfill checkpoints, bounded media work, and measured flood-wait handling. Do not put a
community MCP between Fyralis and the account session.

### Signal

**Official API/MCP: none. Feasibility: low.** Signal supports linked devices, not a supported
organizational ingestion API. A linked device can receive transferred chats and up to 45 days of
media, can be unlinked by primary-phone or device inactivity, and depends on a primary device
([Signal linked devices](https://support.signal.org/hc/en-us/articles/360007320551-Linked-Devices/)).

`signal-cli` is actively maintained but explicitly unofficial. It requires regular receive activity,
stores cryptographic material locally, and warns that releases older than roughly three months may
stop working with Signal server changes ([signal-cli](https://github.com/AsamK/signal-cli)). Community
MCP servers wrap this client or inspect a local Signal Desktop database; their history is whatever
that device has, not a provider corpus guarantee.

**Decision:** do not promise Signal as a production connector. If business and legal owners still
require it, run an opt-in, local-only experiment with a dedicated linked device and no Think route.
Gate any further work on proof of message/edit/delete/attachment coverage, restart catch-up,
relinking, key custody, consent, and acceptable licensing/terms. A native JSON-RPC adapter to a
pinned `signal-cli` would be simpler and more inspectable than a third-party MCP wrapper, but remains
unsupported by Signal.

### GitHub

**Official MCP maturity: high.** GitHub maintains hosted and local MCP modes with toolsets for
repositories, issues, pull requests, discussions, Actions, and security capabilities; it supports
read-only configuration and GitHub authentication
([official server](https://github.com/github/github-mcp-server)). This is one of the strongest MCP
implementations reviewed.

It still does not replace a GitHub App sync. GitHub Apps provide installation-scoped machine
credentials and granular permissions. Webhooks cover repository/work-item changes and supply a
delivery GUID/signature, but failed webhook deliveries are not automatically redelivered after the
documented attempts; Fyralis must audit/recover and reconcile
([App auth](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/about-authentication-with-a-github-app),
[webhook practices](https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks),
[failed deliveries](https://docs.github.com/en/webhooks/using-webhooks/handling-failed-webhook-deliveries)).

**Decision:** keep GitHub App REST/GraphQL + signed webhooks + reconciliation for canonical work
evidence and code snapshots. Official MCP may serve ad hoc operator/assistant exploration.

### Jira

**Official MCP maturity: high for assistant use.** Atlassian's Rovo MCP supports Jira search and
read operations for issues, comments, changelogs, worklogs, attachments, projects, boards, and
sprints. OAuth 2.1 is primary; administrator-enabled service credentials support some machine uses
([supported tools](https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/),
[auth](https://developer.atlassian.com/cloud/rovo-mcp/guides/authentication-and-authorization/)).

The MCP catalog does not provide a durable Jira change cursor. Jira webhooks cover issue/comment/
worklog lifecycles and can use JQL filters, while ordered JQL overlap polling and periodic inventory
close delivery and access gaps
([webhooks](https://developer.atlassian.com/cloud/jira/software/webhooks/)). Respect `429` and
provider retry guidance ([rate limits](https://developer.atlassian.com/cloud/jira/platform/rate-limiting/)).

**Decision:** keep REST/webhook native ingestion. Rovo MCP is optional for interactive Jira work, not
the semantic authority for Evidence.

## Accessibility boundaries

This table makes “accessible” precise. **Full** means the native recommended path documents the
listed resource, not that every tenant principal can read it.

| Source | Fully accessible with authorized native path | Partial / elevated / different mechanism | Inaccessible or not provable |
| --- | --- | --- | --- |
| Notion | Shared pages, recursive blocks, data sources/databases, properties, comments, users, file references/content | Workspace structure outside shared roots and private content require broader sharing/admin policy; webhooks need API hydration | Content never shared to the integration; complete deletion/access feed through MCP |
| Slack | Public channels visible under token policy, joined/authorized private channels, messages, threads, reactions, users/channels, authorized files | DMs/MPDMs/private channels require user membership and exact scopes; canvases/file content vary by tool/scope/retention | Conversations the app/user cannot access; complete sync from search alone |
| Fireflies | Transcripts and API-exposed meeting metadata, speakers, sentences, summaries, action items | Team-wide coverage and some artifacts depend on plan/principal; MCP currently per-user oriented | Meetings hidden from the credential; complete team change feed through MCP |
| Gmail | Authorized mailbox messages, threads, labels, MIME bodies and attachments | Organization-wide ingestion requires per-user consent or approved domain-wide delegation | Mailboxes/labels/messages outside the subject's authority |
| Calendar | Authorized calendars/events, recurrence, attendees, responses, attachments references, cancellations | Private event detail and secondary calendars follow ACLs; attached Drive objects require Drive auth | Other users' calendars or redacted private details without authority |
| Drive/Docs/Sheets | Selected visible files/folders/shared drives, metadata, content/export, permissions; Docs structure and Sheets values/structure | Large/unsupported formats, revisions, formulas/calculated values, and shortcuts need explicit policy; third-party workflow state needs upstream API | Files lost before capture or outside corpus; DocuSign/Carta/Deel domain state from PDF alone |
| Meet/Gemini | Authorized conference records, participants/sessions, recordings, transcripts/entries, smart notes and generated Drive files | Artifact generation/edition/admin settings and limited entry availability apply; file and structured API are separate views | Artifacts never generated or no longer available; exact speech from summary alone |
| Telegram | Regular cloud chats, history, replies, forwards, edits/deletes, reactions/polls/service events, files visible to consented user session | Group membership/history limits, content protection, forum/media behavior and flood waits; bots require addition/permissions and lack existing-history parity | Secret chats in server-side connector design; chats the user/bot cannot see; protected/unavailable bytes |
| Signal | Messages/groups/attachments actually transferred to or received by the linked unofficial client | Historical range, edit/delete/reaction/group state and attachments require experiment; every path handles private keys | Provider-global history, supported organization API, or completeness guarantee |
| GitHub | Installed repositories and permitted metadata/code/issues/PRs/reviews/comments/discussions/releases/webhook events | Actions, deployments, security data, checks and private code require granular elevated app permissions | Repositories/resources outside app installation or permissions |
| Jira | Authorized projects/issues, fields, comments, changelogs/status/assignments, worklogs, attachments, project/board/sprint metadata | Restricted projects/fields/comments and admin resources require corresponding permission; custom fields need mapping | Site/project content hidden from the principal; complete sync from MCP/JQL search without reconcile |

Source permissions remain authoritative. Fyralis may preserve already captured immutable Evidence for
audit, but its current-access overlay must deny retrieval and Think use when present authority is
revoked or unknown.

## Direct answers

1. **Can all these sources realistically be ingested through MCP?** No. Telegram and Signal have no
   official MCP, Meet has no dedicated official MCP, and the documented vendor MCP toolsets do not
   provide durable source convergence.
2. **Which sources have mature, reliable MCP implementations?** GitHub, Slack, Notion, and
   Atlassian/Jira have mature vendor-operated or vendor-maintained servers for assistant/tool use.
   Fireflies is usable but has principal/team and ZDR qualifications. Google's Workspace MCPs are
   promising but remain Developer Preview. “Mature” here does not mean suitable as a sync engine.
3. **Which sources require native APIs?** All canonical production sources: Notion Data API, Slack
   Web API, Fireflies GraphQL, Gmail/Calendar/Drive/Docs/Sheets/Meet APIs, Telegram TDLib, GitHub
   REST/GraphQL, and Jira REST. Signal has no supported native organizational API and should not be
   claimed as production-ready.
4. **Which sources require webhooks or event subscriptions?** Notion, Slack, Fireflies, Gmail,
   Calendar, Drive, Meet, GitHub, and Jira benefit from their native notification mechanisms for low
   latency. Each still needs hydration and reconciliation. Telegram uses the TDLib/MTProto update
   stream rather than webhooks. Signal's unofficial client receive stream is experimental.
5. **Which sources need hybrid integrations?** Every enabled production source needs a hybrid of
   historical enumeration plus incremental notification/change state plus reconciliation. MCP may
   join only the interactive edge for Notion, Slack, Fireflies, GitHub, and Jira.
6. **Which integrations have significant access or compliance limitations?** Telegram and Signal
   are highest risk because they use human/device sessions and sensitive conversation data. Google
   domain-wide delegation, Slack user/private scopes, Notion user-wide MCP access, private GitHub
   code, Jira restricted projects, Fireflies ZDR, and legal/financial Drive documents also require
   explicit least-privilege and governance approval.
7. **Should Fyralis build a generic MCP ingestion adapter?** No. A generic adapter could archive an
   MCP JSON-RPC response, but it cannot supply provider-specific stable IDs, revisions, deletes,
   permissions, checkpoints, or completeness. Build no canonical MCP writer.
8. **Should Fyralis maintain dedicated source connectors independently of MCP?** Yes. Keep the nine
   current connector packages and add only evidenced source-specific capability, notably Meet
   lifecycle handling. Defer Signal unless an experiment passes its gates.
9. **What is the recommended architecture?** Option C: the existing shared Fyralis ingestion
   framework with source-native adapters, notifications as wakeups, immutable raw custody,
   deterministic normalization, canonical Evidence, fail-closed current access, and optional
   non-authoritative official MCP tools at the assistant edge.
10. **What should be implemented first, and why?** Live-qualify Jira, GitHub, Slack, and Notion
    first because they combine high organizational value with the strongest current repository
    implementation/trial evidence. Next finish Gmail, Calendar, Drive/Docs/Sheets, and Fireflies live
    composition; then add Meet; qualify Telegram under legal/session/scale gates; keep Signal last
    and experimental.

## Confidence and unresolved gates

- **High confidence:** MCP is not a generic durable CDC protocol; native sync remains necessary.
- **High confidence:** official Notion, Slack, Fireflies, Google, GitHub, and Atlassian MCP offerings
  exist with the maturity qualifications described above.
- **Medium confidence:** Telegram can meet the target scale with the existing TDLib architecture.
  Volume and provider/legal qualification are not yet measured live.
- **Low confidence:** Signal can meet production completeness, durability, and support requirements.
- **Unknown:** actual tenant volumes, plan entitlements, customer retention, required private scopes,
  admin consent, and whether upstream document-provider workflow state is in scope.

For the side-by-side scoring, see [source integration comparison](source-integration-comparison.md).
For the implementation shape, see [recommended ingestion architecture](recommended-ingestion-architecture.md)
and [roadmap](integration-implementation-roadmap.md).

