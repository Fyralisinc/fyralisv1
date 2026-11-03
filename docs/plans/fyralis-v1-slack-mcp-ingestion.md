# Fyralis V1 Slack MCP ingestion

- Date: 2026-11-03
- Branch: `feature/slack-mcp-ingestion`, based on `feature/ingestion-via-mcp` at `5249a4c5`.
- Status: live OAuth, catalog discovery, public/private inventory and raw channel custody are
  qualified locally. Slack MCP 1.0.0 returned JSON-wrapped human-readable text with no output
  schema or `structuredContent`; canonical message/thread promotion remains fail-closed pending a
  versioned parser plus cursor/thread qualification.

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
generic MCP initialize -> tools/list -> tools/call -> raw custody V2
            |
            +--> connector_runtime.slack_mcp_observations
            |
            v
strict Slack structured-result qualification
            |
            +-- markdown/no stable IDs --> unsupported_shape (no Evidence)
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
| Message identity | `ts` | Requires exact structured `ts`; markdown dates/links are not treated as identity |
| Message text | `text` | Requires structured `text` |
| Author | Stable `user` ID when present | Preserved when structured user ID exists; hydrated display name alone is not an identity |
| Thread identity | `thread_ts`, root `reply_count`, `conversations.replies` | Read-channel discovery plus read-thread; projection preserves root and ordered replies |
| Edits | `edited.ts`, plus signed edit events | Structured `edited.ts` reuses existing revision logic; MCP polling has no reliable event delivery |
| Deletions | Signed delete events | MCP read absence is inert; no delete is inferred |
| Files | File metadata plus separately custodied bounded text bytes | MCP exposes Read files, but official result schema must be qualified before it can reproduce current file Evidence |
| Access | App/user scopes plus selected channel authority | OAuth user visibility plus selected channel authority; restricted conversations remain compartmented |
| Exact provider bytes | Web API response custody | Exact credential-free logical MCP exchange, tool schema and arguments are custodied |

Potential MCP-only additions are hydrated user/channel names, message permalinks, reactions, richer
rendered text, search results, canvases, lists and file metadata/content. They are retained in the
raw MCP exchange immediately. They are not promoted into canonical attributes until a live
synthetic result proves stable machine-readable fields and lifecycle semantics. This avoids making
human-readable formatting part of message identity.

The current implementation reaches parity for stable structured messages and threads. It does not
claim parity for native signed edit/delete events or separately downloaded file bytes. Those remain
the native path until Slack's runtime MCP result proves the required structured facts.

## Completeness and polling

One thread projection is marked complete only after the read-thread result is fully returned,
custodied, normalized and every root/reply Evidence source item exists. `last_complete_observed_at`
means complete at that observation time, not permanently closed.

The local runner defaults to a 1.25-second interval, at most 48 calls/minute, under Slack's
documented Tier 3 read-channel/read-thread budget of 50+ calls/minute. Production polling should
prioritize active threads, back off on `Retry-After`, and use the same observation identity on retry.
MCP polling is near-live, not live delivery.

## Credential and setup boundary

The operator supplies:

1. an approved internal or Marketplace Slack app capable of Slack MCP;
2. confidential OAuth setup and a user token with the selected conversation history scopes;
   `mcp:connect` is bot-only for Slackbot acting as an MCP client and is not required for this
   outbound Fyralis-to-Slack-MCP path;
3. workspace ID and authorizing user ID; the runner cursor-discovers all visible public/private
   channels, rejects every IM/MPIM resource and derives one compartment per private channel;
4. the runtime-discovered read-channel/read-thread tool names and argument names; and
5. the pinned catalog digest emitted by the discovery command.

The token exists only in `FYRALIS_SLACK_MCP_ACCESS_TOKEN`. It is not stored in configuration,
PostgreSQL, Kafka, MinIO receipts, logs or pgAdmin.

The complete local procedure and inspection SQL are in
`deploy/local/ingestion/README.md` and `slack-mcp.example.json`.

## Significant-change lifecycle

Added:

- Slack MCP call planning/result qualification and operational observation storage;
- thread and thread-member projection tables/store;
- MCP-aware reuse of the governed Slack normalizer;
- a one-shot discovery/inventory/ingestion runner;
- PostgreSQL and pgAdmin local services, example configuration, tests and this document.

Modified:

- the migration manifest/digest and database-access policy/digest;
- governed Slack raw context to accept exact `mcp_tool_call` resources;
- local ingestion documentation and package exports.

Superseded or retired:

- nothing. Native Slack acquisition, signed edit/delete events and file custody remain active.

Deleted:

- nothing.

Preserved deliberately:

- historical migrations and receipts, native Slack paths, raw custody V2, normalized Slack
  envelopes, trusted adapter, Evidence identity/revisions, access overlays and downstream routes.

Deferred behind exact evidence:

- MCP markdown parsing, native file-byte parity, edit/delete event replacement and promotion of
  hydrated/reaction/permalink fields. Removal requires a synthetic live fixture proving stable
  schemas and lifecycle parity; until then the raw exchange is preserved and the native path owns
  those facts.

The first live qualification observed catalog
`c38c1ffffb43e34cf10fa012a264a7eadaa8452bf91229ad5050268187f50a53`, protocol
`2025-06-18`, server `Slack MCP` 1.0.0, `slack_read_channel` and `slack_read_thread`. Six
public-channel calls reached raw custody. Each result had a null/absent structured message payload
and a text block containing a JSON object whose `messages` value was rendered text. Exact message
timestamps, author IDs, reaction/file/thread labels and a terminal pagination sentence were
observed, but no output schema, cursor-bearing page or live thread result was qualified. Therefore
all six observations correctly remain `unsupported_shape`; no Evidence or thread row was created.
