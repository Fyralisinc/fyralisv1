# Fyralis V1 MCP ingestion pipeline

- Date: 2026-11-03
- Status: core implemented locally on `feature/ingestion-via-mcp`; source adapters remain separate.
- Scope: read-only MCP discovery and tool-call custody before source-specific normalization.

## Purpose

The MCP ingestion core is a transport boundary. It gives source connectors one reusable way to:

1. establish a Streamable HTTP MCP session;
2. initialize the protocol and discover every visible tool page;
3. bind a call to an enabled installation, an allowed tool, bounded arguments and a source-owned
   resource identity;
4. retain the discovered tool definition, catalog digest, call arguments and complete logical MCP
   result without credentials;
5. place that exchange into the existing raw-custody V2 object-store and broker path; and
6. let the existing source-specific normalizer, adapter, Evidence ledger and authorization path own
   all provider meaning.

MCP is not a canonical source type. A Slack MCP result enters `fyralis.v1.raw.slack`; a future
source enters its own existing or explicitly added source topic. This keeps source authority,
normalization and lifecycle behavior visible and prevents a generic protocol from claiming semantic
equivalence between unrelated providers.

## Executable boundary

The implementation is under `src/fyralis/connectors/mcp`:

- `types.py` defines enabled installation authority, secret-bearing runtime credentials, discovered
  tool catalogs, deterministic call plans, captured logical exchanges and custody receipts.
- `client.py` owns MCP initialization, paginated `tools/list`, `tools/call`, bearer injection and
  credential-free public failures using the pinned project MCP SDK.
- `pipeline.py` enforces source-topic ownership, allowed tools, optional exact catalog pinning and
  result byte bounds before calling existing `capture_raw_page_v2`.

The core stores no token, authorization header or OAuth secret. The configured credential reference
is authority metadata; the bearer is supplied only to the live client.

```text
installation authority + runtime bearer
        |
        v
MCP initialize -> tools/list (all pages) -> approved tools/call
        |                                      |
        +------ catalog/schema digest ---------+
                                               v
                              mcp-captured-exchange-v1
                                               |
                                               v
                         existing raw custody V2 (S3 + Kafka)
                                               |
                                               v
                            source-specific normalizer/adapter
```

## Identity and replay

`mcp_capture_id_v1` derives the 32-character capture identity from the installation generation,
source resource, tool name, arguments and caller-selected observation time. An exact retry therefore
reuses the same immutable raw object and broker identity. Different bytes under the same identity
fail through the existing custody collision checks.

The observation time is intentionally supplied by the scheduler. A retry must reuse it; generating
a new time means a new observation.

The catalog digest covers the negotiated protocol version, server identity/version, and every
discovered tool definition. An installation may pin that digest. A changed runtime catalog then
fails before custody instead of silently changing the source contract.

## Source adapter contract

A source-specific MCP adapter must provide:

- an authority-bound resource inventory;
- an explicit allowed-tool set and, after qualification, a catalog digest;
- deterministic tool arguments;
- source-specific raw `resource_kind` and `resource_id` values;
- strict parsing of stable provider identifiers and revision fields;
- normalization into the same source contracts used by the native path where semantics match;
- explicit lifecycle and completeness behavior where they differ; and
- provider-free fixtures captured from an approved synthetic account.

Human-readable MCP text may be retained as raw evidence of the call, but it must not be assigned a
canonical provider item identity by guessing. A source adapter that requires stable IDs must require
structured content or another exact machine-readable result supplied by the MCP server.

## Failure behavior

The call fails closed when the installation is disabled, the tool is not allowed, the source topic
does not match the authority, discovery is ambiguous, the pinned catalog changes, the tool returns
an error/non-final result, the result exceeds its byte limit, or raw custody cannot prove the exact
exchange. Public exceptions omit credentials and response bodies.

No MCP call advances a source cursor or creates Evidence by itself. Those effects belong to the
source connector after raw custody succeeds.

## Replacement and cleanup lifecycle

Added:

- the reusable MCP client, contracts, call pipeline, provider-free tests and this plan.

Modified:

- no existing runtime path, schema, migration, topic or source connector on the core branch.

Superseded or retired:

- nothing. Native connector transport remains active and unchanged.

Deleted:

- nothing.

Preserved deliberately:

- raw custody V2, source-specific topics, normalized envelopes, trusted adapters, Evidence
  revision identity, authorization overlays, migrations, receipts and native provider paths.

Later cleanup gate:

- none for the core. A source may retire a native acquisition path only after the MCP adapter proves
  exact semantic/lifecycle parity and the project explicitly chooses replacement.

## Proof

`tests/connectors/test_mcp_ingestion_pipeline.py` proves approved discovery/call custody, exact
exchange replay, immutable object/broker idempotence, disabled/tool/topic/catalog rejection and
bounded-result rejection with no provider credential.
