# Fireflies MCP ingestion plan

Status: MCP-1 provider-free executable core implemented; live qualification and activation remain
open.

## Purpose and boundary

Fireflies MCP is an additional read transport for the existing Fireflies meeting architecture. It
does not define a second meeting identity, transcript schema, Evidence adapter or lifecycle model.
The first boundary proves the smallest useful core:

1. bind the official hosted endpoint to one immutable Fireflies installation generation;
2. permit only `get_user`, `get_transcripts` and `get_transcript`;
3. verify the authenticated principal before reading transcript inventory;
4. preserve each exact MCP exchange in timestamped V3 raw custody before parsing it;
5. accept only qualified machine-readable result shapes; and
6. convert a full transcript into the existing GraphQL-shaped capture and meeting dossier.

This boundary is provider-free and disabled from deployed composition. It does not contact
Fireflies, use credentials, activate a source, emit canonical Evidence, change Think, or retire the
native GraphQL/poll/webhook path.

## Executable flow

```text
pinned installation + selected MCP tool profile
                       |
                 discover catalog
                       |
             get_user -> V3 raw custody -> principal fence
                       |
       get_transcripts page(s) -> V3 raw custody -> strict references
                       |
       get_transcript(id) -> V3 raw custody -> strict full transcript
                       |
       existing Fireflies raw-transcript capture and normalizer
                       |
        existing typed meeting dossier and transcript sections
```

The MCP result remains the immutable provider observation. The native-compatible transcript capture
is a deterministic derived projection with lineage to that exchange; it is not mislabeled as the
original provider bytes. Offline replay deserializes the custodied exchange, rebuilds the same
native capture and reproduces the same dossier.

## Authority and completeness

- Generic MCP and native Fireflies authority must agree on tenant, source instance, installation,
  generation and enabled state.
- The endpoint is exactly `https://api.fireflies.ai/mcp` and the selected profile is pinned to the
  three read tools. Any write tool is outside authority.
- MCP coverage is currently limited to the authenticated principal's accessible meetings. It may
  not claim enterprise/team completeness.
- Pagination, transcript count and request count use the existing Fireflies acquisition bounds.
- A repeated cursor, conflicting duplicate reference, principal mismatch, selected schema drift,
  or discovery/hydration identity mismatch fails closed.

The sanitized structured-result contract is a provider-free qualification fixture, not proof of
the current hosted server's exact output schema. A bounded live read must discover and record that
schema before this path can be enabled.

## Replacement and cleanup lifecycle

- Added: Fireflies MCP authority/run contracts, strict acquisition/projection code, provider-free
  tests and this plan.
- Modified: Fireflies package exports and implementation records.
- Superseded: nothing.
- Retired or deleted: nothing.
- Preserved deliberately: GraphQL polling, signed-webhook wake-ups, native raw custody and
  normalization, meeting dossiers, Evidence projection, access behavior, migrations, historical
  receipts and the protected live GraphQL runner.
- No schema, migration, deployed configuration, model, retrieval or Think change occurs.

The native path may be narrowed only after a separately authorized live comparison proves current
tool schemas, historical coverage, visibility, pagination, revisions, rate behavior, restart/load
and semantic parity. Webhooks may remain the lifecycle wake-up even if MCP becomes a snapshot read
transport.

## Gates

| Gate | Evidence | State |
| --- | --- | --- |
| Provider-free core | V3 custody before parsing, principal fence, profile pin, strict result mapping, native-normalizer reuse and offline replay | Implemented |
| Live schema/capability | Authorized principal, current catalog/result shapes, real pagination/rates and accessible-history bounds | Open |
| Native parity | Same meeting/revision semantics, utterances, analyses, visibility and restart/load behavior | Open |
| Deployment | Supervised scheduling, secret rotation, health/recovery and explicit activation | Open |
| Cleanup | Capability-by-capability live parity plus owner approval | Open |
