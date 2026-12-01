# Native ingestion live testing closeout — 2026-11-06

## Outcome and claim boundary

Six authorized native source lanes completed bounded live qualification on the current branch:
Slack, GitHub, Notion, Jira, Discord REST and Miro. Figma was explicitly excluded from this
campaign. No Fyralis Think, model, grounding or downstream semantic run was started. PostgreSQL,
Kafka and MinIO data and volumes were preserved; provider credentials remain outside the repository.

The durable qualifying tenants contain 1,258 canonical Evidence rows in the existing sole writer.
This is live-provider proof for the bounded accounts and visible selections below. It is not a
deployed-service, sustained-operation, completeness, incident-rate or production-readiness claim.

## Requirement -> affected paths -> executed proof -> remaining gaps

| Source | Bounded live scope and affected paths | Executed proof | Remaining gaps |
| --- | --- | --- | --- |
| Slack | Native discovery/acquisition, V3 custody, governed normalization, closed control admission, shared coordinator and Evidence ledger | 17 conversations; 35 raw positions; 477 canonical Evidence; provider-off correction replay completed 70 controls and 477 idempotent handoffs with zero new invalid-control or duplicate-Evidence quarantine | Current credential cannot read some file bytes; Events API, sustained operation, deployment and production remain unqualified |
| GitHub | App installation identity, auto-discovered repository inventory, native acquisition/normalization, closed control admission and shared coordinator | One installation with all 13 visible repositories; 220 raw captures; 208 controls plus 673 semantic outcomes; 351 canonical Evidence; zero final-tenant quarantine | Webhook/scheduled operation, grounding, deployment, lifecycle completeness and production remain unqualified |
| Notion | Search discovery, pages and data sources, V3 custody, aggregate replay, document projection and canonical document writer | 119 pages and 12 data sources; 2,601 raw receipts; 49 document heads/revisions, 75 sections and 75 Evidence; 100 source-lane scoped tests | Search is not workspace-completeness proof; absence is not deletion; historical versions, webhooks, relation/formula projection, deployment and production remain unqualified |
| Jira | Account/project discovery, issue/comment acquisition, V3 custody, normalized Ticket/Message admission and shared coordinator | One visible project; 25 raw pages; 24 Ticket plus 120 Message Evidence; zero successful-tenant quarantine | Changelog canonical mapping, richer ADF shapes, sustained lifecycle, deployment and production remain unqualified |
| Discord | Bot/application/guild authority, bounded REST reads, V3 custody, new first-class normalized/control capability, shared coordinator and Evidence ledger | 49 raw pages; 150 normalized envelopes plus 49 controls; 199 durable outcomes; 150 canonical Evidence across 12 access compartments; credential-free replay reproduced all 199 outputs | Gateway supervision/resume, attachment/media custody, deletion and permission narrowing, load, deployment and production remain unqualified |
| Miro | Board discovery/acquisition, V3 custody, native normalization, bounded adapter and shared Evidence writer | One board; 7 raw pages; 61 semantic records plus 7 published controls; 61 canonical Evidence; zero normalized quarantine | Controls were published but not durably consumed by the pipeline worker in this run; history, deletion/revocation, deployment and production remain unqualified |

Detailed source reports:

- [Slack](native-ingestion-slack-live-20261106.md)
- [GitHub](github-native-ingestion-live-qualification-20261106.md)
- [Notion](native-ingestion-notion-live-20261106.md)
- [Jira](native-ingestion-jira-live-qualification-20261106.md)
- [Discord](native-ingestion-discord-live-20261106.md)
- [Miro](native-ingestion-miro-live-20261106.md)

## Correction and preserved-failure accounting

The shared coordinator originally rejected valid Slack and GitHub non-semantic outcomes because it
did not recognize their exact source control schemas. The correction added closed validators for
only `slack-resource-normalization-control-v1` and
`github-resource-normalization-control-v1`, including exact fields and reason vocabularies. A
provider-off Slack replay proved that the original mistaken inputs could receive actionable typed
handling and complete through the native pipeline boundary. The final GitHub rerun likewise
completed all 208 controls.

Historical evidence was not rewritten:

- Slack retains 82 `invalid_control_record` receipts from the pre-correction clusters; two later
  correction clusters each retain 70 `CONTROL_COMPLETE` receipts.
- GitHub retains the v3 tenant with 351 Evidence and 208 rejected controls; the v4 qualifying
  tenant has 351 Evidence and 208 completed controls.
- Jira retains the `-02` attempt with 24 Evidence and 120 quarantined comments; the `-03`
  qualifying tenant has all 144 Evidence outcomes.
- Discord retains the earlier 150-row direct-ledger attempt. It is superseded for completeness by
  the coordinator-qualified tenant but remains durable evidence.

Rejection controls remain closed: malformed, extra-field, unauthorized and unknown control records
still quarantine rather than becoming Evidence.

## Durable database inventory

The preserved PostgreSQL service contains the following non-template databases:

| Database | Purpose and durable state |
| --- | --- |
| `fyralis` | Main qualifying database. Final tenants: Slack 477, GitHub 351, Notion 75, Jira 144, Discord 150 and Miro 61 canonical Evidence; total 1,258. Qualifying tenants have zero `semantic_runs.runs`. |
| `fyralis_notion_live_20261106` | Preserved first Notion attempt: 93 raw receipts and zero Evidence. It is not the canonical qualification database. |
| `postgres` | Administrative database; unchanged. |

The Notion run applied the exact repository migrations
`objects/007_identity_discovery.sql`, `objects/008_identity_alias_support.sql` and
`objects/009_identity_reference_support.sql` with their repository checksums so the existing
canonical writer could execute. The pre-existing ledger entry
`semantic_runs/026_inline_search_replay.sql`, which is not in the current manifest, was preserved
unchanged and was neither replayed nor rewritten.

## Significant-change lifecycle accounting

- Added: guarded live qualification runners and content-safe receipts/reports; a first-class
  Discord normalized/control coordinator capability and adapter; exact Slack and GitHub control
  admission; live-shape source handling proved by the bounded accounts.
- Modified: active source discovery, acquisition, normalization and composition only where a live
  provider shape or the native correction path required it; topic registration now includes the
  Discord normalized/control/DLQ streams.
- Superseded: the Discord direct-ledger shortcut for completeness claims, GitHub selected-only
  repository setup for this all-repositories installation, and overly restrictive loopback-only
  provider origins where official HTTPS origins are required.
- Retired/deleted: nothing. No historical receipt, migration, failed-run bundle, source data,
  compatibility evidence or credential store was deleted.
- Deliberately preserved: the sole canonical writer, authorization and publication rejection
  controls, raw custody, existing schemas except the three already-versioned Notion migrations,
  all service volumes, private credentials, and the separately owned model-side MCP transport.
- Left for later: the explicit per-source gaps in the table above, Figma live qualification,
  deployed crash/restart proof and production operation. No temporary feature flag, dual read,
  dual write or fallback path was introduced.

## Verification

- Each source lane ran its focused source, adapter, coordinator and live-runner checks; the Notion
  lane reported 100 scoped tests, Discord 37, Slack 86 with two opt-in skips, GitHub 44, Jira 65
  and Miro 33.
- A final-byte shared selection re-ran all changed Notion tests plus the shared coordinator,
  Discord capability/adapter and topic-manifest boundaries; it passed with one expected opt-in
  skip.
- Strict mypy passed for 82 affected source files. Ruff checks passed; formatting was normalized
  before final recheck. Public JSON artifacts parse, `git diff --check` passes, and a value-based
  credential scan found no configured secret value in reports, scripts, source or tests.

Public content-safe receipt digests:

- Discord coordinator: `408b4c1572c82c46b53bf5fe9c100df587e0c6d998f21b79b8051e24a8e4457a`
- Miro: `5d02774fd81dafa802b153fcd3217a1713bf3b466fc80be58cd75470eefb6032`
- Slack: `5063c183596210aec1225e45441035610c662d3d880f59bd6567db4679181348`
- Notion acquisition: `18a82b6a87934e7e392fb1a3a78f2acc0151e976811d54a1f681460750780527`
- Notion aggregate: `af6ea9e65905e8f3221df9a8ff52a8a2573b8aff74f3209884cefba1dd61792a`
- Notion topology: `8e48ec2da68f40ec560ac5c8796037fca04e42600aea621fa6249ed235df130b`

GitHub and Jira private live receipts remain outside the repository; their source reports record
only content-free counts and digests.
