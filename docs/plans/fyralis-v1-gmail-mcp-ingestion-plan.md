# Fyralis V1 Gmail MCP ingestion plan

> Retired on 2026-11-06 by the native ingestion restoration plan. The design below is historical
> evidence; its executable modules, fixtures, tests and runner are removed. Native Gmail API,
> History, MIME/attachments, user OAuth and shared Workspace DWD remain authoritative. Do not run
> the superseded MCP qualification or activation gates. See the native Gmail plan for lifecycle
> accounting and current proof limits.

- **Date:** 2026-11-04
- **Status:** Provider-free executable core implemented; live provider and deployment remain open
- **Relationship:** Additive authenticated-user snapshot transport for the existing Gmail connector,
  not a replacement for native Gmail history, MIME, attachment, watch or lifecycle handling.

## Purpose and boundary

Google's hosted Gmail MCP server is in Developer Preview. This boundary admits exactly four
documented read tools from `https://gmailmcp.googleapis.com/mcp/v1`:

1. `list_labels` for a bounded label inventory;
2. `search_threads` for an unfiltered or trusted-label-derived bounded mailbox snapshot;
3. `get_thread` to hydrate every discovered thread with full content; and
4. `get_message` to verify every hydrated message independently.

The installation authority binds one existing Gmail `USER_OAUTH` mailbox, its canonical owner
principal, source identity and installation generation to that exact endpoint and selected tool
profile. The mailbox/principal pair is verified during trusted OAuth onboarding and is immutable
input to acquisition; it is never inferred from sender, recipient or body content. Domain-wide
delegation and multi-mailbox acquisition remain native-only. Arbitrary Gmail queries are rejected:
Gmail can return a whole thread when only one message matches, so a thread match cannot prove that
every hydrated message satisfies arbitrary query semantics. Exact source-authorized label IDs are
supported. Fyralis resolves those IDs through the custodied label inventory, derives the provider
query from the resolved names and retains only hydrated messages that independently carry every
selected label ID. A missing label, unsafe label name or thread with no independently matching
message fails closed.

Every exact MCP exchange enters timestamped raw custody V3 before strict result parsing. The run
returns typed labels, threads and messages plus a manifest and custody receipts. It deliberately
does not emit a `NormalizedEnvelope`, write Evidence, alter command IDs, persist source lifecycle,
ground Objects, release routes or invoke Think.

Official references:

- <https://developers.google.com/workspace/gmail/api/guides/mcp>
- <https://developers.google.com/workspace/gmail/api/reference/mcp>

## Executable flow

```text
trusted mailbox/principal + native Gmail installation + pinned MCP read profile
                                  |
                         discover selected tools
                                  |
                    list_labels page(s) -> V3 custody
                                  |
       trusted label IDs -> resolved names -> search_threads page(s) -> V3 custody
                                  |
            get_thread(FULL_CONTENT) each -> V3 custody
                                  |
           get_message(FULL_CONTENT) each -> V3 custody
                                  |
             strict identity/content reconciliation
                                  |
       typed snapshot + query-exhausted, lifecycle-incomplete manifest
```

Cursor loops, page/request/message/result-byte ceilings, repeated identities, selected tool-schema
drift and discovery/hydration disagreement fail closed. The provider result must contain exact
`structuredContent`; text-recovered JSON is retained as derived custody data but is not accepted as
the source contract.

The caller must inject a trusted current-authority reader. Authority is rechecked before and after
catalog discovery, every provider call and every custody write; disable, generation change or any
configuration narrowing stops the run. An ingestion instance is single-use so counters and
captured exchanges cannot leak across cycles.

## Completeness and native ownership

Exhausting `search_threads` proves only that the configured MCP query ended for that authenticated
user at that moment. It does not prove mailbox lifecycle completeness, deletion, permission
revocation or a stable incremental checkpoint. Gmail MCP also exposes `includeTrash`, not the
native connector's combined spam-and-trash behavior, so installations requesting that selection
are rejected from this path. Arbitrary query-filtered installations remain native-only.
Label-filtered snapshots are admitted only through exact selected label IDs and per-message
hydrated label membership; native Gmail remains authoritative for label lifecycle and completeness.

Native Gmail remains authoritative for:

- History API checkpoints and incremental change detection;
- deletion, permission and label lifecycle reconciliation;
- RFC/MIME fidelity, attachment-byte capture and attachment lifecycle;
- watch renewal and wake-up behavior;
- domain-wide delegation or multiple selected mailboxes; and
- canonical normalization, Evidence, grounding and downstream readiness.

There is no dual canonical writer and no temporary compatibility flag. MCP remains a disabled
qualification path until a later capability-by-capability gate proves live value and parity.

## Lifecycle accounting

| Category | This boundary |
| --- | --- |
| Added | Gmail MCP authority and snapshot contracts, strict acquisition core, sanitized immutable fixtures/tests and this plan |
| Modified | Gmail public exports, the shared MCP migration status and repository learning records |
| Superseded/retired/deleted | Nothing |
| Preserved | Native Gmail API client, History/watch/MIME/attachment behavior, custody/history, normalization/Evidence semantics, schemas, migrations, retrieval and Think |
| Deferred | Live Developer Preview catalog/result qualification, OAuth-subject proof, native/MCP comparison, permission/lifecycle/rate/restart/load behavior, deployment and any capability ownership change |

## Gates

| Gate | Required evidence | State |
| --- | --- | --- |
| Provider-free core | Exact profile pin, trusted principal binding, arbitrary-query refusal, trusted label resolution and per-message membership, current-authority fencing, V3 custody before parse, bounded pagination/hydration, strict reconciliation, replay/collision and failure tests | Implemented |
| Live schema and identity | Explicitly authorized mailbox; current discovered catalog/results; independently verified OAuth subject; credential-safe 401/403/429 behavior | Open |
| Native comparison | Same authorized content and stable identities; MIME/attachment differences documented; lifecycle gaps measured | Open |
| Restart and representative load | Resume behavior, rate limits, large threads/messages and deterministic custody under failure | Open |
| Deployment and cleanup | Supervised schedule, secret rotation, health/recovery, explicit activation and owner-approved capability ownership | Open |

The live gate must remain read-only and bounded. Passing it may authorize selected snapshot
capabilities; it cannot by itself retire native history, MIME, attachment, watch or lifecycle paths.
