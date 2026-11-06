# Fyralis V1 Slack MCP ingestion

> Superseded on 2026-11-06 by the native ingestion restoration plan. Historical results below
> remain evidence for their original bounded scope; they do not authorize an active MCP path.
> See [native Slack restoration](../reports/native-ingestion-slack-20261106.md).

- Date: 2026-11-03
- Branch: forward-ported onto `integration/v1-mcp-v3`.
- Status: live OAuth, catalog discovery, public/private inventory, raw channel custody and
  catalog-bound rendered-message promotion are qualified locally. Replaying the six immutable
  captures produced 116 current canonical Evidence heads. A user-approved broad grant then
  custodied all five `slack_read_thread` results; replay added 13 reply heads and five complete
  projections. PostgreSQL now contains 129 current Slack Evidence heads and 18 thread members.
  A loopback onboarding demo now starts from a tenant-facing Connect Slack page,
  discovers Slack's RFC metadata, performs the dedicated user-token flow, stores the token in a
  tenant-namespaced encrypted vault and emits a private token-free worker configuration. A fresh
  live UI consent qualified the full handoff: seven public/zero DM channels produced 149 canonical
  current heads and five complete thread projections (five roots plus 13 replies).
  Operator setup, tenant UX, backend sequencing and the live proof are recorded in
  `docs/runbooks/slack-mcp-tenant-onboarding-v1.md`.

## How Slack follows the MCP pipeline

Slack supplies only source-specific authority, resource selection, tool bindings and result parsing.
The parent MCP core still owns protocol discovery/calls and raw custody.

```text
selected Slack workspace/user/channels
            |
            v
Slack MCP read-channel call plan
            |
            v
generic MCP initialize -> tools/list -> tools/call -> raw custody V3
            |
            +--> connector_runtime.slack_mcp_observations
            |
            v
strict Slack result qualification
            |
            +-- structured messages or qualified catalog-bound rendering
            |
            +-- drift/ambiguity/incomplete page --> unsupported_shape (no Evidence)
            |
            v
existing Slack governed normalizer -> existing trusted Slack adapter
            |
            v
existing evidence.items / source_items revision ledger
            |
            +-- ordinary message: no projection membership
            |
            +-- root with replies -> MCP read-thread -> root/reply membership
                                         |
                                         v
                   evidence.slack_threads + evidence.slack_thread_members
```

The read-channel result discovers roots through `reply_count`; each root receives a separate
read-thread call. The root returned by the thread result is deduplicated through the existing
`channel_id:message_ts` source identity and skipped by the existing thread-page normalizer. Every
reply must carry the requested `thread_ts` or normalization fails.

## Canonical and projection storage

Every message remains an independently revisioned `evidence.items` row. This preserves edits,
deletions, access, authorship, source locators and per-message citations.

`evidence.slack_threads` records the workspace/channel/root identity and the latest complete MCP
thread observation. `evidence.slack_thread_members` references `evidence.source_items`, so retrieval
automatically resolves the current revision without copying message text. Membership is append-only:
poll absence never deletes a reply. A message first observed as ordinary becomes a thread root by
adding projection rows when its first reply appears; its Evidence identity does not move.

`connector_runtime.slack_mcp_observations` is the operational receipt for every MCP call. It retains
the tool/catalog/exchange digests, raw object pointer, observation time and normalization status.
Raw content remains in versioned S3/MinIO custody, not duplicated into this table.

## Native API parity and MCP additions

| Data | Native Slack path today | Slack MCP path |
|---|---|---|
| Channel/conversation identity | Stable channel ID and trusted metadata | Supplied by selected resource authority; returned IDs are cross-checked when present |
| Message identity | `ts` | Exact structured `ts`, or the exact labelled `Message TS` in the qualified Slack MCP 1.0.0 catalog rendering |
| Message text | `text` | Structured `text`, or the bounded rendered segment tied to one qualified timestamp boundary |
| Author | Stable `user` ID when present | Structured user ID or the labelled Slack user ID in the qualified rendering; display name alone is never identity |
| Thread identity | `thread_ts`, root `reply_count`, `conversations.replies` | Read-channel discovery plus read-thread; projection preserves root and ordered replies |
| Edits | `edited.ts`, plus signed edit events | Structured `edited.ts` reuses existing revision logic; MCP polling has no reliable event delivery |
| Deletions | Signed delete events | MCP read absence is inert; no delete is inferred |
| Files | File metadata plus separately custodied bounded text bytes | MCP exposes Read files, but official result schema must be qualified before it can reproduce current file Evidence |
| Access | App/user scopes plus selected channel authority | OAuth user visibility plus selected channel authority; restricted conversations remain compartmented |
| Exact provider bytes | Web API response custody | Exact credential-free logical MCP exchange, tool schema and arguments are custodied |

Potential MCP-only additions are hydrated user/channel names, message permalinks, reactions, richer
rendered text, search results, canvases, lists and file metadata/content. The qualified rendered
segment is preserved as Evidence content, but those additions are not promoted into independent
typed attributes until their exact schemas and lifecycle semantics are proven.

The current implementation reaches canonical message identity/text/authorship for the qualified
channel and thread renderings. It does not yet claim cursor-bearing pagination, native signed
edit/delete parity or separately downloaded file bytes. Those remain later exact-evidence gates.

## Completeness and polling

One thread projection is marked complete only after the read-thread result is fully returned,
custodied, normalized and every root/reply Evidence source item exists. `last_complete_observed_at`
means complete at that observation time, not permanently closed.

The local runner defaults to a 1.25-second interval, at most 48 calls/minute, under Slack's
documented Tier 3 read-channel/read-thread budget of 50+ calls/minute. Production polling should
prioritize active threads, back off on `Retry-After`, and use the same observation identity on retry.
MCP polling is near-live, not live delivery.

## Credential and setup boundary

The browser onboarding path now requires:

1. a fixed client ID/secret for an approved internal or Marketplace Slack app;
2. the exact public callback URL registered in that app; and
3. one local disposable vault passphrase.

The tenant clicks **Connect Slack**. Fyralis discovers the protected-resource and authorization-
server metadata from `https://mcp.slack.com`, intersects Slack's advertised scopes with the exact
four channel scopes, issues one-time state, follows the discovered user authorization/token
endpoints, verifies the returned workspace/user, stores the token under a tenant-derived vault key,
then resolves that reference into the existing MCP client. Channel inventory and complete tool
discovery must succeed before a token-free runner configuration is written.

The lower-level operator escape hatch still accepts:

1. an approved internal or Marketplace Slack app capable of Slack MCP;
2. confidential OAuth setup and a user token with the selected conversation history scopes;
   `mcp:connect` is bot-only for Slackbot acting as an MCP client and is not required for this
   outbound Fyralis-to-Slack-MCP path;
3. workspace ID and authorizing user ID; the runner cursor-discovers all visible public/private
   channels, rejects every IM/MPIM resource and derives one compartment per private channel;
4. the runtime-discovered read-channel/read-thread tool names and argument names; and
5. the pinned catalog digest emitted by the discovery command.

In that escape hatch the token exists only in `FYRALIS_SLACK_MCP_ACCESS_TOKEN`. In browser
onboarding it exists only inside the mode-0600 GPG-encrypted disposable vault. Neither path stores
it in configuration, PostgreSQL, Kafka, MinIO receipts, logs or pgAdmin.

The complete local procedure and inspection SQL are in
`deploy/local/ingestion/README.md` and `slack-mcp.example.json`.

## Significant-change lifecycle

Added:

- Slack MCP call planning/result qualification and operational observation storage;
- thread and thread-member projection tables/store;
- MCP-aware reuse of the governed Slack normalizer;
- a one-shot discovery/inventory/ingestion runner;
- a bounded Kafka/S3 replay command for promoting already custodied calls after parser qualification;
- PostgreSQL and pgAdmin local services, example configuration, tests and this document.
- metadata-driven OAuth discovery, a loopback Connect Slack frontend, tenant-namespaced encrypted
  token handoff and vault-aware local runner configuration.

Modified:

- the migration manifest/digest and database-access policy/digest;
- governed Slack raw context to accept exact `mcp_tool_call` resources;
- local ingestion documentation and package exports.

Superseded or retired:

- environment-only onboarding is superseded for the documented browser demo but remains a local
  escape hatch. Native Slack acquisition, signed edit/delete events and file custody remain active.

Deleted:

- nothing.

Preserved deliberately:

- historical migrations and receipts, native Slack paths, current raw custody V3 plus historical
  V2 readers, normalized Slack
  envelopes, trusted adapter, Evidence identity/revisions, access overlays and downstream routes.

Still gated by exact evidence:

- cursor-bearing rendered pages, native file-byte parity, edit/delete event replacement and typed
  promotion of hydrated/reaction/permalink fields. Native producers remain authoritative until
  each explicit parity gate passes.
- production OAuth state/session persistence, a managed secret-store adapter, refresh-token
  rotation, multi-tenant deployment and scheduled ingestion remain deferred; the loopback UI makes
  no production-readiness claim.

The first live qualification observed catalog
`c38c1ffffb43e34cf10fa012a264a7eadaa8452bf91229ad5050268187f50a53`, protocol
`2025-06-18`, server `Slack MCP` 1.0.0, `slack_read_channel` and `slack_read_thread`. Six
public-channel calls reached raw custody. Each result had a null/absent structured message payload
and a text block containing a JSON object whose `messages` value was rendered text. Exact message
timestamps, author IDs, reaction/file/thread labels and a terminal pagination sentence were
observed, but no output schema, cursor-bearing page or live thread result was qualified. The
catalog/server-bound parser now accepts exactly that complete rendering and rejects drift. Replay
of the original Kafka deliveries and verified MinIO objects normalized all six observations into
116 canonical source items/current Evidence heads across the six channels. The approved broad
grant exposed catalog
`962462e2ef515403deb0c051ff42c090a6a7cb7aefa846ecec525ba2f0a8d747`; Fyralis still invoked only
the configured read-thread tool and rejected DM/MPIM discovery. Five exact thread calls were
custodied. Their separately qualified thread rendering uses explicit parent/reply markers and the
terminal sentence `There are no more messages in this thread.` Replay normalized 13 replies and
projected five complete threads, producing 129 canonical heads and 18 thread members total.
