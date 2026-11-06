# Fireflies MCP ingestion plan

> Superseded on 2026-11-06 by the
> [native ingestion restoration](fyralis-v1-native-ingestion-restoration-plan.md).
> The MCP modules, qualification runner and onboarding preview are retired. This document retains
> the historical qualification contract and failed completeness assumptions as evidence; the gates
> and implementation status below describe the pre-restoration state, not an active runtime.

Status: corrected provider-free core and guarded live-qualification runner implemented; live
provider comparison, activation and ownership transfer remain open.

## Purpose and boundary

Fireflies operates an official Streamable HTTP MCP server at
`https://api.fireflies.ai/mcp`. The qualified stable read profile is exactly:

- `fireflies_get_user` for the authenticated principal;
- `fireflies_get_transcripts` for bounded offset-paged discovery;
- `fireflies_get_transcript` for the human transcript observation; and
- `fireflies_get_summary` for the separately attributed provider summary.

Experimental `fireflies_search` and `fireflies_fetch`, every meeting-management tool and every
write tool are outside authority. The selected profile must advertise `readOnlyHint=true` and match
the reviewed profile digest exactly.

The MCP result is not relabeled as a GraphQL response. Transcript and summary exchanges are stored
separately, then projected only into a typed MCP observation that records which native-comparison
fields are available and unavailable. No missing GraphQL field is fabricated.

## Executable flow

```text
protected installation + official endpoint
                   |
            discover exact catalog
                   |
 fireflies_get_user -> exact custody -> principal fence
                   |
 fireflies_get_transcripts(limit, skip, fromDate, toDate, format=json)
                   |
          exact page custody -> bounded offset progress
                   |
      +------------+-------------+
      |                          |
 fireflies_get_transcript   fireflies_get_summary
      |                          |
      +---- separate exact custody
                   |
       typed MCP observation + field availability
                   |
       content-free receipt + provider-off replay
```

Discovery is bounded by the approved half-open UTC window, existing Fireflies page/transcript/
request ceilings and post-read timestamp validation. A full page advances `skip` by the exact item
count. A full page containing no new transcript identity fails closed. Conflicting duplicate IDs,
out-of-window items, principal mismatch, selected-profile drift and hydration identity mismatch
also fail closed.

## Qualification stages

The source-local runner exposes four stages:

1. `discover` authenticates only far enough to read the MCP catalog and writes the selected profile
   plus digest. It calls no Fireflies data tool.
2. `preflight` requires the reviewed profile digest, custodies `fireflies_get_user` and verifies the
   independently configured principal. It reads no meeting inventory.
3. `capture` additionally requires explicit acknowledgement, exhausts the bounded offset pages,
   custodies transcript and summary independently, seals the capture and writes a content-free
   receipt.
4. `replay-only` constructs no credential or client, verifies the sealed exchanges and reproduces
   the observation files and receipt byte-for-byte.

The runner uses owner-only external storage, rejects symlinks and repository-local output, resolves
the bearer token only from an environment secret reference, disables environment proxy inheritance
and redirects, and bounds timeout, retries, `Retry-After`, pages, transcripts, calls and result
bytes. Raw meeting content never enters the receipt or terminal output.

## Authority, comparison and completeness

- Generic MCP and native Fireflies authority agree on tenant, source instance, installation,
  generation and enabled state.
- Coverage is `principal_accessible`; no team/workspace completeness is claimed.
- Offset exhaustion proves only the visible approved window. Absence is not deletion.
- The comparison hook reports meeting ID, date, title, sentence and summary results separately.
- Webhook lifecycle, deletion and complete access lifecycle remain explicitly unsupported by MCP
  qualification.
- Native GraphQL polling, signed webhooks, access enforcement and canonical projection remain the
  active paths. This work does not schedule or activate MCP.

## Replacement and cleanup lifecycle

Added:

- guarded Fireflies MCP discover/preflight/capture/replay runner;
- typed field-availability and native/MCP comparison records;
- provider-free runner, custody, resume, replay and redaction tests; and
- the MCP qualification runbook.

Modified:

- Fireflies MCP authority, ingestion, exports, tests and this plan.

Superseded and removed now:

- unprefixed `get_user`, `get_transcripts` and `get_transcript` runtime contracts;
- cursor pagination and `nextCursor` assumptions;
- the one-call full-GraphQL transcript assumption; and
- fixture-only claims that the MCP result already equals the native meeting dossier.

No compatibility path retains those false contracts.

Deliberately preserved:

- native GraphQL polling and live qualification;
- signed webhook wake-ups and lifecycle behavior;
- native raw custody, meeting normalization, access policy and Evidence projection;
- all migrations, historical receipts and failed proof; and
- native capability ownership.

No schema, migration, deployed configuration, canonical Evidence, model or Think change occurs.

## Gates

| Gate | Evidence | State |
| --- | --- | --- |
| Corrected provider-free core | Current prefixed tools, split custody, offset paging, field availability, no GraphQL fabrication | Implemented |
| Guarded runner | Discover/preflight/capture/replay, protected files, resume, receipt and redaction tests | Implemented provider-free |
| Live schema/capability | Authorized catalog/result shapes, real pagination/rates and history bounds | Open |
| Native parity | Same account/window field-by-field comparison and provider-off replay | Open |
| Deployment/activation | Supervised scheduling, secrets, health/recovery and owner approval | Open |
| Cleanup/cutover | Capability-level live evidence plus rollback and explicit ownership decision | Open |
