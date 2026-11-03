# Research sources: continuous multi-source ingestion through MCP

- **Research date:** 2026-11-03
- **Scope:** Notion, Slack, Fireflies, Google Workspace, Telegram, Signal, GitHub, Jira,
  MCP protocol behavior, and the Fyralis V1 ingestion architecture
- **Evidence policy:** official provider and protocol documentation is preferred. Community projects
  are evidence only for community implementation maturity, never for provider guarantees.

## How claims are classified

- **Verified** — directly supported by a cited primary source or by current repository code, tests,
  plans, and proof records.
- **Reasoned** — an engineering conclusion derived from two or more verified facts. The derivation is
  stated where the conclusion is used.
- **Assumption** — a planning input that must be measured or confirmed before implementation.
- **Unknown** — no adequate public or repository evidence was found. It is a gate, not a fact to
  silently fill in.

The external sources below were accessed on 2026-11-03. Product behavior and limits can change;
live qualification must re-check them.

## Repository evidence

These are the highest-authority sources for what Fyralis currently implements and has accepted:

- [Ingestion and model architecture](../architecture/fyralis-v1-ingestion-and-model-architecture.md)
  — immutable raw custody, raw and normalized Kafka boundaries, deterministic normalization,
  canonical Evidence, current-access overlays, and process roles.
- [Production-readiness plan](../plans/fyralis-v1-ingestion-production-readiness-plan.md) and
  [Phase 0 implementation map](../plans/fyralis-v1-ingestion-phase0-implementation-map.md) —
  custody acknowledgements, deterministic identity, source authority, recovery, and activation
  gates.
- [Current journey](../learnings/journey.md), [decisions](../learnings/decisions.md),
  [TODOs](../learnings/todo.md), and [learnings](../learnings/learnings.md) — current implementation
  state and open live-provider/deployment gates.
- Source plans for [Slack and Notion](../plans/fyralis-v1-slack-notion-expedited-live-trial-plan.md),
  [Jira](../plans/fyralis-v1-jira-expedited-trial-integration-plan.md),
  [GitHub](../plans/fyralis-v1-github-ingestion-and-code-graph-plan.md),
  [Gmail](../plans/fyralis-v1-gmail-ingestion-plan.md),
  [Google Calendar](../plans/fyralis-v1-google-calendar-ingestion-plan.md),
  [Fireflies](../plans/fyralis-v1-fireflies-ingestion-plan.md), and
  [Telegram](../plans/fyralis-v1-telegram-ingestion-plan.md).
- Current code under `src/fyralis/connectors/` contains `fireflies`, `github`, `gmail`,
  `google_calendar`, `google_drive`, `jira`, `notion`, `slack`, and `telegram` packages. There is no
  Signal connector package as of the research date.

## MCP protocol

- [MCP specification release 2026-07-28](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
  — current protocol release and core client/server model.
- [MCP Go SDK protocol lifecycle](https://go.sdk.modelcontextprotocol.io/protocol/) — sessions,
  streamable HTTP, resumability considerations, tasks, and subscriptions.
- [MCP capability negotiation](https://csharp.sdk.modelcontextprotocol.io/concepts/capabilities/capabilities.html)
  — tools, resources, prompts, logging, and other capabilities are optional and negotiated.
- [MCP pagination](https://modelcontextprotocol.io/specification/2025-11-25/server/utilities/pagination)
  — pagination for MCP protocol list operations. This is not a vendor business-data cursor.

**Reasoned protocol conclusion:** MCP standardizes discovery and invocation of tools/resources. It
does not standardize provider-specific durable checkpoints, webhook delivery, deletion tombstones,
or replay windows. A particular server may implement such a tool, but clients cannot infer those
semantics merely because the server speaks MCP.

## Notion

- [Notion MCP overview](https://developers.notion.com/guides/mcp/overview) and
  [supported tool categories](https://developers.notion.com/guides/mcp/mcp-supported-tools) —
  official hosted MCP for search/read, collaboration, pages, databases/views, files, skills, and
  calendar-related work.
- [Connect to Notion MCP](https://developers.notion.com/guides/mcp/get-started-with-mcp) — hosted
  endpoint, OAuth/MCP-token connection paths, current limitations, and the notice that the former
  open-source Notion MCP server is no longer maintained.
- [Notion MCP security guidance](https://www.notion.com/help/notion-mcp) — user-permission model,
  workspace controls, and administrator visibility.
- [Notion webhooks](https://developers.notion.com/reference/webhooks) — signed, near-real-time
  notifications that identify changed objects and require API hydration.
- [Retrieve block children](https://developers.notion.com/reference/get-block-children) — recursive,
  paginated block traversal.
- [Notion API request limits](https://developers.notion.com/reference/request-limits) — current API
  and MCP limits and `Retry-After` behavior.

## Slack

- [Official Slack MCP server](https://docs.slack.dev/ai/slack-mcp-server/) — vendor-hosted endpoint,
  OAuth model, scopes, supported search/read/write tools, deployment restrictions, and rate-limit
  relationship to the Web API.
- [Slack Events API](https://docs.slack.dev/apis/events-api/) — signed event delivery, three-second
  acknowledgement, retries, delayed-events option, delivery limits, and failure disabling.
- [`conversations.history`](https://docs.slack.dev/reference/methods/conversations.history/) and
  [Conversations API pagination](https://docs.slack.dev/apis/web-api/using-the-conversations-api/)
  — historical retrieval, time bounds, cursors, access by token type, and pagination behavior.
- [Message events](https://docs.slack.dev/reference/events/message/) and
  [`message_changed`](https://docs.slack.dev/reference/events/message/message_changed/) — message,
  edit, delete, and thread event shapes.
- [Slack Web API rate limits](https://docs.slack.dev/apis/web-api/rate-limits/) and
  [2025 history/replies rate-limit change](https://docs.slack.dev/changelog/2025/05/29/rate-limit-changes-for-non-marketplace-apps/)
  — per-method/workspace limits and the important distinction between internal/Marketplace apps and
  commercially distributed non-Marketplace apps.

## Fireflies

- [Fireflies MCP announcement](https://fireflies.ai/blog/fireflies-mcp-server) — official remote MCP,
  connection modes, and the initial tool surface.
- [Fireflies MCP guide](https://guide.fireflies.ai/articles/8272956938-learn-about-the-fireflies-mcp-server-model-context-protocol)
  — current MCP tools, per-user credentials, team-wide limitation, and zero-data-retention warning
  for external MCP clients.
- [Fireflies API guide](https://guide.fireflies.ai/articles/3737786777-learn-about-fireflies-api)
  — GraphQL access to transcripts, summaries, speakers, sentences, participants, metadata, and
  transcription-complete webhooks.
- [Fireflies rate limits](https://guide.fireflies.ai/articles/1290523833-learn-about-rate-limits)
  — current shared API/MCP limits by plan.

## Google Workspace

- [Configure Google Workspace MCP servers](https://developers.google.com/workspace/guides/configure-mcp-servers)
  — official Gmail, Drive, Docs, Sheets, and Calendar remote MCP endpoints; public Developer Preview
  status; OAuth/service-account setup; and exact tool lists.
- [Gmail synchronize clients](https://developers.google.com/workspace/gmail/api/guides/sync) and
  [push notifications](https://developers.google.com/workspace/gmail/api/guides/push) — initial full
  sync, `historyId`, bounded history retention, Pub/Sub wakeups, and full-resync behavior.
- [Calendar incremental synchronization](https://developers.google.com/workspace/calendar/api/guides/sync)
  and [`events.watch`](https://developers.google.com/workspace/calendar/api/v3/reference/events/watch)
  — `nextSyncToken`, deleted events, token expiry/HTTP 410, and notification channels.
- [Drive change tracking](https://developers.google.com/workspace/drive/api/guides/manage-changes) and
  [change-log semantics](https://developers.google.com/workspace/drive/api/guides/about-changes) —
  page tokens, changes, shared-drive considerations, notification wakeups, and removal ambiguity.
- [Google Workspace Events API](https://developers.google.com/workspace/events) — CloudEvents over
  Pub/Sub for supported Workspace resources.
- [Google Meet REST overview](https://developers.google.com/workspace/meet/api/guides/overview),
  [artifact resource reference](https://developers.google.com/workspace/meet/api/reference/rest/v2),
  and [Meet event subscriptions](https://developers.google.com/workspace/events/guides/events-meet)
  — conference records, participants, recordings, transcripts, transcript entries, smart notes,
  and artifact-ready events.
- [Meet configuration and transcript/smart-note distinction](https://developers.google.com/workspace/meet/api/guides/meeting-spaces-configuration)
  — transcript versus Gemini-generated smart-note semantics.

## Telegram

- [Telegram API overview](https://core.telegram.org/) and
  [obtaining an API ID](https://core.telegram.org/api/obtaining_api_id) — official user-client API
  path and terms obligations.
- [Telegram user authorization](https://core.telegram.org/api/auth) — user-session authorization
  model.
- [Telegram updates](https://core.telegram.org/api/updates) — `pts`/`qts`/`seq` state, gap recovery,
  channel differences, edits, and deletions.
- [Telegram Bot FAQ](https://core.telegram.org/bots/faq) — bot visibility, privacy mode, update
  delivery, and update-retention constraints.
- [TDLib](https://core.telegram.org/tdlib) — official cross-platform Telegram client library.
- Community examples: [mcp-telegram](https://github.com/mcp-telegram/mcp-telegram) and
  [telegram-mcp](https://github.com/petropentsak/telegram-mcp). Both are community software, not
  Telegram commitments.
- [GramJS repository](https://github.com/gram-js/gramjs) — archived in July 2026; relevant because
  several community MCP servers depend on it.

## Upstream systems whose documents may land in Drive

- [Docusign Connect](https://developers.docusign.com/platform/webhooks/connect/) and
  [JSON SIM event model](https://developers.docusign.com/platform/webhooks/connect/json-sim-event-model/)
  — native envelope/recipient/workflow status events, provider IDs, retry behavior, and optional
  document/envelope data. This proves that a Drive PDF is not the only available eSignature record.
- [Deel developer documentation](https://developer.deel.com/home) — official REST, webhook, MCP,
  and CLI surfaces for workforce, contract, payment, timesheet, approval, and related workflows.
- [Carta developer platform](https://docs.carta.com/api-platform/guides/getting-started/introduction/)
  and [OAuth/API access](https://docs.carta.com/api-platform/guides/guides/authorization/) — product-
  specific APIs for authorized equity/investment/CRM data, scoped OAuth, and production-access
  controls. Exact availability depends on the Carta product and customer relationship.

These sources support only the architectural conclusion that upstream domain state can require an
upstream integration. They do not authorize or fully scope a Docusign, Deel, or Carta connector.

## Signal

- [Signal linked devices](https://support.signal.org/hc/en-us/articles/360007320551-Linked-Devices/)
  — device-linking limits, chat/media transfer, inactivity unlinking, and primary-device dependency.
- [signal-cli](https://github.com/AsamK/signal-cli) — explicitly unofficial CLI/JSON-RPC/DBus client,
  linked-device/server use, local key storage, regular receiving requirement, and the need to stay
  within three months of Signal server compatibility.
- [signal-cli changelog](https://github.com/AsamK/signal-cli/blob/master/CHANGELOG.md) — current
  maintenance activity and release history.
- Community examples: [signal-mcp](https://github.com/googlarz/signal-mcp),
  [mcp-signal](https://github.com/Sealjay/mcp-signal), and
  [signaldb-cli](https://github.com/jiridudekusy/signaldb-cli). These combine signal-cli or local
  Signal Desktop storage; none is an official Signal ingestion API.

## GitHub

- [Official GitHub MCP server repository](https://github.com/github/github-mcp-server) and
  [GitHub setup guide](https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp-in-your-ide/set-up-the-github-mcp-server)
  — vendor maintenance, hosted/local modes, authentication, read-only mode, and toolsets.
- [GitHub App authentication](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/about-authentication-with-a-github-app)
  and [permission selection](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app)
  — installation-scoped machine credentials and least privilege.
- [Webhook events and payloads](https://docs.github.com/en/webhooks/webhook-events-and-payloads),
  [webhook best practices](https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks),
  and [failed delivery handling](https://docs.github.com/en/webhooks/using-webhooks/handling-failed-webhook-deliveries)
  — event coverage, signatures, delivery IDs, response timing, and the absence of automatic
  redelivery after all attempts fail.
- [REST pagination](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api),
  [REST best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api),
  and [rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api).

## Jira / Atlassian

- [Atlassian Rovo MCP getting started](https://developer.atlassian.com/cloud/rovo-mcp/guides/getting-started/),
  [supported tools](https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/), and
  [authentication and authorization](https://developer.atlassian.com/cloud/rovo-mcp/guides/authentication-and-authorization/)
  — official endpoint, OAuth 2.1, optional administrator-enabled service credentials, Jira search,
  issue/changelog/comment/worklog/attachment/project/board/sprint tools, and permission enforcement.
- [Jira Software webhooks](https://developer.atlassian.com/cloud/jira/software/webhooks/) — issue,
  comment, worklog, and related event delivery with optional JQL filtering.
- [Jira Cloud REST rate limits](https://developer.atlassian.com/cloud/jira/platform/rate-limiting/) —
  quota/burst behavior, `429`, and retry guidance.

## Evidence gaps that remain explicit

- **Unknown:** actual customer plans, tenant sizes, message/document volumes, retention settings,
  enterprise controls, and available OAuth/admin consent.
- **Unknown:** whether every required Notion/Slack/Fireflies/Jira object is represented without
  loss in each vendor MCP's returned payload. Tool catalogs alone do not prove field completeness.
- **Unknown:** commercial and legal acceptability of a user-account Telegram session for the target
  organizations and group participants.
- **Unknown:** whether Signal ingestion is acceptable under company policy, user consent, Signal's
  terms, and the operational dependency on unofficial clients.
- **Unknown:** whether Drive-delivered DocuSign, Carta, or Deel documents are the authoritative
  business record. Drive exposes the file; upstream workflow status and domain entities require
  separate provider evidence.

