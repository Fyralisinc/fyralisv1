# Notion managed connected qualification — 2026-11-15

Status: bounded live delivery and deployed restart passed. The administrator
completed authorization, one-page company-wide selection, canary, approval and activation.
Generation4 is HEALTHY. The actual `FYRALIS-NOTION-LIVE-20261115-N1` paragraph reached canonical
document storage and the current-authorized read, with one resolved DOCUMENT binding. Its document
outbox is published to one pending Evidence route. Sixteen raw objects passed SHA verification.
Think and route release remain false. This is a bounded local page scope, not workspace-wide,
employee-facing, data-source, public webhook or target-cloud certification.

## Requirement, affected paths and proof

| Requirement | Affected paths | Executed proof and current limit |
| --- | --- | --- |
| A usable app before human consent | Protected onboarding-config Client ID; provider-apps secret; native OAuth URL, callback and refresh | Corrected the Slack-only placeholder and missing Notion secret with CAS projection, preserving unrelated keys. Actual pod generated correct provider/ID/callback/state, with secret present and no bootstrap consumption. Human subsequently authorized successfully. |
| Retain consent through mount delay | Native versioned credential issuer, Kubernetes Secret and mounted resolver | Saved generation4/version1 digest matched the mount. Human retried verification without another grant, discovered pages and activated one. |
| Explicit reviewed scope | Page discovery, selection classification, sealed work canary and native activation | Human corrected a missing `company-wide` field and completed native selection/canary/approval/activation. Generic selection error remains a UX improvement; blank classification is not silently widened. |
| Recover when content changes during capture | Page inventory and data-source row/property inventory; V2/V3 replay; sole NotionAggregateWorker | A real opening/closing revision change crashed the worker. Narrow ValueError-compatible NotionCaptureWindowChanged now yields existing NOT_READY without publication. Actual V3/native proof covers later stable publication, acknowledgement failure and restart/idempotence. Semantic conflicts still reject. |
| Distinguish request diagnostics from page semantics | Same-revision page, row and property metadata comparisons | Actual stable raw responses differ only in top-level `request_id`. Validate the optional nonblank bounded string and omit only that top-level diagnostic from semantic comparison. Raw bytes/checksums/inventory digests stay exact; malformed diagnostic and changed semantic fields still reject. Actual V3 native fresh-window replay retains canonical IDs and current reads. |
| Observe post-activation content without minting another grant | Native service assignment; verified V3 closing receipt; page/data-source ingestion; existing adapter and current entitlement | A real post-activation edit failed the old installation-time observation check. Managed service observations now use the exact verified closing receipt time, preserving original assignment, principal, ACL version and labels. No wall clock, manufactured maximum timestamp or adapter guard removal. Native newer-denial/old-window replay, inactive-source and reviewed correction checks pass. |
| Deliver approved complete content through its canonical owner | Raw Notion topic; exact-role aggregate; document normalization/revision; ObjectRegistry binding; current entitlement; source-filtered document route handoff | Live v14: one revision/head/section, exact marker visible through native authorization, one resolved DOCUMENT object/binding, one published document outbox and one pending Evidence route. Source, aggregate and publisher connections are nonowner. Sixteen raw objects pass SHA checks; the read-only observer makes no provider calls or writes. |

## Replacement and preservation

Added a narrow transient capture-window exception and modified only the three evidenced inventory
producers plus their aggregate consumer. The batched correction also changes the existing Notion
page/data-source ingestion service's managed observation timestamp. No broad ValueError catch, alternate canonical writer,
schema, migration, grant, provider request allowance or cadence change. Preserve old ValueError
callers, all historical migrations, failed logs, raw bytes, offsets, credential versions and receipts.
Native fixtures now exercise the original changed-window request and a successful later stable
capture, rather than rejection alone.

The first patch was built as immutable local image v13, digest
`sha256:de2757f61778a847cb7eae826f40d8d8d020f47c520c77b63f96e45fd1ee12b8`;
all 1185 source/script/migration/release inputs matched. Only Notion aggregate and its Kafka proxy
were changed to that image. Seven other roles stayed on v12; onboarding session and source scope
were not reset. V13 preserved the same-revision guard and therefore exposed the separate diagnostic
metadata mismatch; it is not a successful live canonical-delivery checkpoint. It was superseded
by v14, digest `sha256:01880d7de20159f7bbdd3b80ebcd2bbc754d6629f62058468983b2009a86dbc4`,
again with all 1185 build-input hashes matched. Seven other roles remain v12. Forty-two scoped
component cases, two native PostgreSQL gates, Ruff, mypy and whitespace checks pass. Failed real
and native receipts, v12/v13 image snapshots and old raw/offsets remain preserved.

## Remaining gates

Notion data-source discovery, selection and managed composition remain internal work. Signed webhook support must be audited;
actual public delivery awaits the separately deferred domain setup. Representative provider revoke,
refresh, successor recovery, cloud credential/IAM/security and full offered coverage remain distinct
gates. Employee serving stays human-deferred. No all-source readiness merge is claimed.

The initial capture qualifies current page content, not prior Notion revision history. The known
later-denial versus historical-capture replay control is proved; a generic independent manual
denial followed by a new provider attestation is not newly qualified. Before enabling managed Miro,
ingestion/root must align the affected onboarding/poll/raw/Evidence/pre-Think workloads with the
qualified image; Miro remains unconfigured, so this intermediate image split activates no legacy
Miro path.

The deployed aggregate-only restart preserves exact document/head/section/route digests and counts.
Ordinary complete captures advance 14→16; all 16 raw SHA checks pass, and exact N1 remains visible
without another canonical or handoff row. This is bounded observed recovery, not a general loss or
reliability guarantee. See the [executed proof](artifacts/notion-managed-live-prethink-proof-20261115.json)
and [updated source matrix](artifacts/design-partner-source-readiness-20261115-prethink-v11.json).
